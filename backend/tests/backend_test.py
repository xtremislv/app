"""Backend API test suite for Scrape.Lab content intelligence app.

Covers:
- Health + region detection
- Settings key CRUD
- Analyze with public image URL (Gemini + Claude)
- Analyze with base64 uploaded image
- Analyses listing/get/delete
- Validation (unknown provider, missing url/file, bad mime, threshold, region)
"""
import base64
import io
import os
import time

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://content-intel-24.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"
# Direct localhost API base — used ONLY for oversized-payload tests to bypass edge/CDN body-size limits
LOCAL_API = "http://localhost:8001/api"

# Public image URL with clear visual features (Unsplash coffee maker)
IMAGE_URL = "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?w=800&q=80"


def _make_jpeg_b64() -> str:
    """Build a small non-uniform JPEG with real features (gradient + shapes)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (320, 240), (30, 30, 60))
    d = ImageDraw.Draw(img)
    # gradient stripes for real variance
    for y in range(240):
        d.line([(0, y), (320, y)], fill=(y % 255, (y * 2) % 255, (y * 3) % 255))
    d.rectangle([40, 40, 160, 160], outline=(255, 255, 255), width=4)
    d.ellipse([180, 60, 280, 180], fill=(220, 30, 30))
    d.text((60, 200), "COFFEE", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


@pytest.fixture(scope="session")
def jpeg_b64():
    return _make_jpeg_b64()


@pytest.fixture(scope="session")
def api_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------------- Health ----------------
class TestHealth:
    def test_health(self, api_client):
        r = api_client.get(f"{API}/health", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d.get("status") == "ok"
        assert "time" in d

    def test_health_region(self, api_client):
        r = api_client.get(f"{API}/health/region", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d.get("region") in {"IN", "US", "UK", "GLOBAL"}


# ---------------- Settings ----------------
class TestSettings:
    def test_get_initial(self, api_client):
        r = api_client.get(f"{API}/settings/keys")
        assert r.status_code == 200
        d = r.json()
        for k in ("serpapi_set", "serper_set", "tavily_set"):
            assert k in d

    def test_set_then_clear_serpapi(self, api_client):
        r = api_client.post(f"{API}/settings/keys", json={"provider": "serpapi", "key": "test-abc"})
        assert r.status_code == 200
        r2 = api_client.get(f"{API}/settings/keys")
        assert r2.json()["serpapi_set"] is True
        # clear
        r3 = api_client.post(f"{API}/settings/keys", json={"provider": "serpapi", "key": ""})
        assert r3.status_code == 200
        r4 = api_client.get(f"{API}/settings/keys")
        assert r4.json()["serpapi_set"] is False

    def test_unknown_provider(self, api_client):
        r = api_client.post(f"{API}/settings/keys", json={"provider": "bogus", "key": "x"})
        assert r.status_code == 400


# ---------------- Analyze validation ----------------
class TestAnalyzeValidation:
    def test_missing_url_and_file(self, api_client):
        r = api_client.post(f"{API}/analyze", json={"model_key": "gemini-3-flash-preview"})
        assert r.status_code == 400

    def test_bad_mime(self, api_client, jpeg_b64):
        r = api_client.post(f"{API}/analyze", json={
            "file_b64": jpeg_b64,
            "mime_type": "application/pdf",
            "model_key": "gemini-3-flash-preview",
            "search_provider": "mock",
        })
        assert r.status_code == 400


# ---------------- Analyze full ----------------
class TestAnalyzeImageURL:
    ids: list = []

    def test_gemini_image_url_mock(self, api_client):
        payload = {
            "url": IMAGE_URL,
            "model_key": "gemini-3-flash-preview",
            "region": "IN",
            "confidence_threshold": 0.6,
            "search_provider": "mock",
        }
        r = api_client.post(f"{API}/analyze", json=payload, timeout=180)
        assert r.status_code == 200, r.text[:500]
        d = r.json()
        assert d["frames_count"] >= 1
        assert isinstance(d["frames_thumbnails"], list) and len(d["frames_thumbnails"]) >= 1
        assert d["frames_thumbnails"][0].startswith("data:image/")
        assert isinstance(d["products"], list)
        # Region priority: if any products matched, first link should be region site
        for p in d["products"]:
            assert "confidence" in p
            assert p["match_status"] in {"matched_region", "matched_global", "not_found", "below_threshold"}
            if p["match_status"] == "matched_region" and p["links"]:
                assert any(s in p["links"][0]["source"] for s in ["amazon.in", "flipkart", "myntra", "ajio", "nykaa"])
        assert "id" in d and d["id"], "Response must expose 'id' (not '_id') per iteration 1 fix"
        TestAnalyzeImageURL.ids.append(d["id"])

    def test_claude_image_url(self, api_client):
        payload = {
            "url": IMAGE_URL,
            "model_key": "claude-sonnet-4-6",
            "region": "US",
            "confidence_threshold": 0.6,
            "search_provider": "mock",
        }
        r = api_client.post(f"{API}/analyze", json=payload, timeout=180)
        assert r.status_code == 200, r.text[:500]
        d = r.json()
        assert d["model_key"] == "claude-sonnet-4-6"
        # US region: matched products should have amazon.com/walmart/etc.
        for p in d["products"]:
            if p["match_status"] == "matched_region" and p["links"]:
                assert any(s in p["links"][0]["source"] for s in ["amazon.com", "walmart", "target", "bestbuy"])
        TestAnalyzeImageURL.ids.append(d.get("id") or d.get("_id"))

    def test_uploaded_b64_image(self, api_client, jpeg_b64):
        payload = {
            "file_b64": jpeg_b64,
            "mime_type": "image/jpeg",
            "model_key": "gemini-3-flash-preview",
            "region": "IN",
            "confidence_threshold": 0.6,
            "search_provider": "mock",
        }
        r = api_client.post(f"{API}/analyze", json=payload, timeout=180)
        assert r.status_code == 200, r.text[:500]
        d = r.json()
        assert d["source_type"] == "upload"
        assert d["frames_count"] >= 1
        TestAnalyzeImageURL.ids.append(d.get("id") or d.get("_id"))

    def test_high_threshold_below_threshold(self, api_client):
        payload = {
            "url": IMAGE_URL,
            "model_key": "gemini-3-flash-preview",
            "region": "IN",
            "confidence_threshold": 0.99,
            "search_provider": "mock",
        }
        r = api_client.post(f"{API}/analyze", json=payload, timeout=180)
        assert r.status_code == 200
        d = r.json()
        # Any products should be mostly below_threshold with empty links
        if d["products"]:
            below = [p for p in d["products"] if p["match_status"] == "below_threshold"]
            assert len(below) >= 1
            for p in below:
                assert p["links"] == []
        TestAnalyzeImageURL.ids.append(d.get("id") or d.get("_id"))


# ---------------- Analyses list/get/delete ----------------
class TestAnalysesCRUD:
    def test_list_and_get(self, api_client):
        r = api_client.get(f"{API}/analyses")
        assert r.status_code == 200
        lst = r.json()
        assert isinstance(lst, list)
        if not lst:
            pytest.skip("No analyses to fetch")
        item = lst[0]
        for k in ("id", "source_ref", "products_count", "has_recipe", "sites_count", "created_at"):
            assert k in item
        # fetch full
        r2 = api_client.get(f"{API}/analyses/{item['id']}")
        assert r2.status_code == 200
        full = r2.json()
        assert full.get("id") == item["id"]
        assert "_id" not in full or full.get("_id") == item["id"]

    def test_delete(self, api_client):
        r = api_client.get(f"{API}/analyses")
        lst = r.json()
        if not lst:
            pytest.skip("Nothing to delete")
        aid = lst[-1]["id"]
        r2 = api_client.delete(f"{API}/analyses/{aid}")
        assert r2.status_code == 200
        assert r2.json().get("deleted") == 1
        r3 = api_client.get(f"{API}/analyses/{aid}")
        assert r3.status_code == 404


# ---------------- Security tests (iteration 3) ----------------
class TestSSRFGuards:
    """SEC-001: Validate URL scheme + block non-public IP resolution."""

    def _post(self, api_client, url):
        return api_client.post(f"{API}/analyze", json={
            "url": url, "model_key": "gemini-3-flash-preview",
            "search_provider": "mock", "region": "US", "confidence_threshold": 0.6,
        }, timeout=30)

    def test_block_localhost(self, api_client):
        r = self._post(api_client, "http://127.0.0.1:8001/api/health")
        assert r.status_code == 400
        assert "non-public address" in r.text.lower()

    def test_block_aws_metadata(self, api_client):
        r = self._post(api_client, "http://169.254.169.254/latest/meta-data/")
        assert r.status_code == 400
        assert "non-public address" in r.text.lower()

    def test_block_rfc1918(self, api_client):
        r = self._post(api_client, "http://10.0.0.1/x")
        assert r.status_code == 400
        # 10.0.0.1 is a literal IP (private) — should be caught by _ip_is_public
        assert "non-public address" in r.text.lower()

    def test_block_ipv6_loopback(self, api_client):
        r = self._post(api_client, "http://[::1]/x")
        assert r.status_code == 400
        assert "non-public address" in r.text.lower() or "resolve" in r.text.lower()

    def test_block_file_scheme(self, api_client):
        r = self._post(api_client, "file:///etc/passwd")
        assert r.status_code == 400
        assert "http/https" in r.text.lower()

    def test_block_ftp_scheme(self, api_client):
        r = self._post(api_client, "ftp://example.com/x")
        assert r.status_code == 400
        assert "http/https" in r.text.lower()

    def test_video_host_not_allowlisted(self, api_client):
        r = self._post(api_client, "https://evil.example.com/foo.mp4")
        assert r.status_code == 400
        assert "host not allowed" in r.text.lower()

    def test_youtube_passes_ssrf_check(self, api_client):
        # YouTube host is in VIDEO_HOST_ALLOWLIST → SSRF gate passes.
        # yt-dlp itself may 403 from cloud IPs — accept either 200 (rare) or 400 with a
        # yt-dlp-specific error (NOT the SSRF messages).
        r = self._post(api_client, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        assert r.status_code in (200, 400)
        if r.status_code == 400:
            body = r.text.lower()
            assert "non-public address" not in body
            assert "host not allowed" not in body

    def test_public_image_url_still_works(self, api_client):
        r = self._post(api_client, IMAGE_URL)
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert d["frames_count"] >= 1
        assert d["frames_thumbnails"] and d["frames_thumbnails"][0].startswith("data:image/")


class TestSizeCaps:
    """SEC-004: Server-side base64 length cap = 90MB chars."""

    def test_oversize_base64_rejected(self):
        # ~91 MB of base64 chars — over MAX_BASE64_INPUT_CHARS (90MB)
        oversized = "A" * (91 * 1024 * 1024)
        # Hit localhost directly to bypass possible edge body-size limits
        r = requests.post(f"{LOCAL_API}/analyze", json={
            "file_b64": oversized, "mime_type": "image/jpeg",
            "model_key": "gemini-3-flash-preview", "search_provider": "mock",
        }, timeout=120)
        assert r.status_code == 413, f"expected 413, got {r.status_code}: {r.text[:200]}"
        assert "too large" in r.text.lower()

    def test_normal_sized_upload_ok(self, api_client, jpeg_b64):
        r = api_client.post(f"{API}/analyze", json={
            "file_b64": jpeg_b64, "mime_type": "image/jpeg",
            "model_key": "gemini-3-flash-preview", "search_provider": "mock",
        }, timeout=180)
        assert r.status_code == 200, r.text[:300]


class TestLogRedaction:
    """SEC-002: query-string secrets scrubbed from logs on live-search failure path."""

    def test_serpapi_fake_key_not_in_logs(self, api_client):
        fake = "fake-key-abc123-iter3"
        # store the fake key
        r = api_client.post(f"{API}/settings/keys", json={"provider": "serpapi", "key": fake})
        assert r.status_code == 200
        try:
            # trigger analyze with serpapi provider → live search will fail → fallback path
            r2 = api_client.post(f"{API}/analyze", json={
                "url": IMAGE_URL, "model_key": "gemini-3-flash-preview",
                "region": "IN", "confidence_threshold": 0.6, "search_provider": "serpapi",
            }, timeout=180)
            # Even on live-search failure, analyze should fall back to mock and return 200
            assert r2.status_code == 200, r2.text[:400]
            # Give logs a moment to flush
            time.sleep(1.0)

            import subprocess
            for logfile in ("/var/log/supervisor/backend.err.log", "/var/log/supervisor/backend.out.log"):
                if not os.path.exists(logfile):
                    continue
                out = subprocess.run(
                    ["grep", "-c", fake, logfile],
                    capture_output=True, text=True,
                )
                count = int((out.stdout or "0").strip() or 0)
                assert count == 0, f"Leaked fake key found {count}x in {logfile}"

            # Verify [REDACTED] appears at least once across combined logs
            combined = ""
            for logfile in ("/var/log/supervisor/backend.err.log", "/var/log/supervisor/backend.out.log"):
                if os.path.exists(logfile):
                    try:
                        with open(logfile) as f:
                            combined += f.read()
                    except Exception:
                        pass
            assert "[REDACTED]" in combined, "Expected [REDACTED] marker in backend logs"
        finally:
            api_client.post(f"{API}/settings/keys", json={"provider": "serpapi", "key": ""})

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

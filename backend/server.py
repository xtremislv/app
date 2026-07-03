"""Content Intelligence Scraper — FastAPI backend.

Extracts products, recipes, and site/software mentions from images and videos
(uploaded files or URLs to YouTube/Shorts/Reels) using multimodal LLMs and
returns region-aware shopping links.
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, List, Optional
from urllib.parse import urlparse

import httpx
from bson import ObjectId
from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("scraper")

# -------------------- MongoDB --------------------
mongo_url = os.environ["MONGO_URL"]
mongo_client = AsyncIOMotorClient(mongo_url)
db = mongo_client[os.environ["DB_NAME"]]

# -------------------- Pydantic base --------------------
def _to_str(v: Any) -> str:
    if isinstance(v, ObjectId):
        return str(v)
    return str(v)

PyObjectId = Annotated[str, BeforeValidator(_to_str)]


class BaseDoc(BaseModel):
    model_config = ConfigDict(populate_by_name=True, arbitrary_types_allowed=True)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), alias="_id")

    def to_mongo(self) -> dict:
        d = self.model_dump(by_alias=True)
        return d

    @classmethod
    def from_mongo(cls, doc: dict):
        if doc is None:
            return None
        if "_id" in doc and not isinstance(doc["_id"], str):
            doc["_id"] = str(doc["_id"])
        return cls(**doc)


# -------------------- Data models --------------------
class ProductLink(BaseModel):
    title: str
    url: str
    price: Optional[str] = None
    source: str  # e.g. "amazon.in", "flipkart", "amazon.com"
    thumbnail: Optional[str] = None
    region: str  # "IN" | "US" | "UK" | "GLOBAL"


class Product(BaseModel):
    name: str
    description: str = ""
    brand: Optional[str] = None
    category: Optional[str] = None
    search_keywords: str = ""
    confidence: float = 0.0
    links: List[ProductLink] = Field(default_factory=list)
    match_status: str = "pending"  # "matched_region" | "matched_global" | "not_found" | "below_threshold"


class RecipeIngredient(BaseModel):
    name: str
    quantity: Optional[str] = None


class Recipe(BaseModel):
    title: str
    cuisine: Optional[str] = None
    servings: Optional[str] = None
    prep_time: Optional[str] = None
    cook_time: Optional[str] = None
    ingredients: List[RecipeIngredient] = Field(default_factory=list)
    steps: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)


class SiteSoftware(BaseModel):
    name: str
    kind: str = "website"  # "website" | "app" | "software" | "service"
    description: str = ""
    confidence: float = 0.0
    url: Optional[str] = None
    search_url: Optional[str] = None


class AnalysisRequest(BaseModel):
    url: Optional[str] = None  # YouTube/Shorts/Reels/image URL
    file_b64: Optional[str] = None
    mime_type: Optional[str] = None  # required if file_b64
    model_key: str = "gemini-3-flash-preview"  # or "claude-sonnet-4-6"
    region: str = "IN"  # "IN" | "US" | "UK" | "GLOBAL"
    confidence_threshold: float = 0.75
    search_provider: str = "mock"  # "serpapi" | "serper" | "tavily" | "mock"
    search_api_key: Optional[str] = None
    max_frames: int = 5


class Analysis(BaseDoc):
    source_type: str  # "url" | "upload"
    source_ref: str  # url or filename
    media_kind: str  # "image" | "video"
    model_key: str
    region: str
    confidence_threshold: float
    search_provider: str
    frames_count: int
    frames_thumbnails: List[str] = Field(default_factory=list)  # data URIs, small
    products: List[Product] = Field(default_factory=list)
    recipe: Optional[Recipe] = None
    sites_software: List[SiteSoftware] = Field(default_factory=list)
    status: str = "done"  # "done" | "error"
    error: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class KeySettings(BaseModel):
    serpapi_set: bool = False
    serper_set: bool = False
    tavily_set: bool = False


# -------------------- Constants --------------------
MODEL_MAP = {
    "gemini-3-flash-preview": ("gemini", "gemini-3-flash-preview"),
    "claude-sonnet-4-6": ("anthropic", "claude-sonnet-4-6"),
}

REGION_SITES = {
    "IN": ["amazon.in", "flipkart.com", "myntra.com", "ajio.com", "nykaa.com"],
    "US": ["amazon.com", "walmart.com", "target.com", "bestbuy.com"],
    "UK": ["amazon.co.uk", "argos.co.uk", "currys.co.uk"],
    "GLOBAL": ["amazon.com", "aliexpress.com", "ebay.com"],
}

REGION_TO_GL = {"IN": "in", "US": "us", "UK": "uk", "GLOBAL": "us"}

SYSTEM_PROMPT = (
    "You are a strict content-intelligence extraction engine. You look at video "
    "frames and/or images and extract structured metadata. Reply ONLY with valid "
    "compact JSON, no markdown fences, no commentary. Follow the exact schema."
)

USER_PROMPT = """Analyze the attached frame(s) and extract three categories.

Return ONLY this JSON schema (keys required, values may be empty):

{
  "products": [
    {
      "name": "short product name",
      "description": "1 sentence, factual",
      "brand": "brand or null",
      "category": "electronics|apparel|beauty|home|kitchen|toys|other",
      "search_keywords": "3-8 words optimized for shopping search",
      "confidence": 0.0
    }
  ],
  "recipe": null,
  "sites_software": [
    {
      "name": "site or app name",
      "kind": "website|app|software|service",
      "description": "1 sentence",
      "confidence": 0.0
    }
  ]
}

If the content is a cooking/food video, set "recipe" to:
{
  "title": "recipe title",
  "cuisine": "indian|italian|chinese|american|... or null",
  "servings": "e.g. '4 servings' or null",
  "prep_time": "e.g. '15 min' or null",
  "cook_time": "e.g. '30 min' or null",
  "ingredients": [{"name":"...", "quantity":"1 cup"}],
  "steps": ["step 1 ...", "step 2 ..."],
  "tags": ["quick","vegan"]
}
Otherwise leave "recipe" as null.

Rules:
- Confidence is a float 0-1 reflecting how sure you are the item is really present/mentioned.
- Never invent products or sites that are not visually evident or spoken/text-mentioned.
- Prefer short, searchable product names ("nike air jordan 1 red" > "shoes").
- Extract at most 8 products, 6 sites/software.
"""


# -------------------- SSRF guard --------------------
# Hosts we allow for video downloads via yt-dlp (SEC-001).
VIDEO_HOST_ALLOWLIST = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com",
    "instagram.com", "www.instagram.com",
    "tiktok.com", "www.tiktok.com", "vm.tiktok.com",
}

# Bounds for user-supplied media (SEC-004).
MAX_IMAGE_DOWNLOAD_BYTES = 50 * 1024 * 1024   # 50 MB streamed download cap
MAX_BASE64_INPUT_CHARS = 90 * 1024 * 1024      # ~65 MB decoded (base64 = ~1.33x)
MAX_DECODED_UPLOAD_BYTES = 65 * 1024 * 1024
MAX_HTTP_REDIRECTS = 3

# Regex to redact possible query-string secrets in log messages (SEC-002).
_SECRET_QS_RE = re.compile(
    r"((?:api_key|apikey|key|token|access_token|secret)=)[^&\s\"'<>]+",
    re.IGNORECASE,
)


def _sanitize_log(msg: str) -> str:
    """Redact api-key style values from log strings."""
    return _SECRET_QS_RE.sub(r"\1[REDACTED]", str(msg))[:400]


def _ip_is_public(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_reserved or ip.is_unspecified
    )


def _validate_public_url(url: str, *, allow_hosts: Optional[set] = None) -> str:
    """Parse url, enforce http(s), resolve host, reject non-public IPs.

    Returns the (possibly normalized) URL. Raises HTTPException(400) on rejection.
    """
    try:
        parsed = urlparse(url)
    except ValueError as e:
        raise HTTPException(400, f"Invalid URL: {e}")

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(400, "Only http/https URLs are allowed")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise HTTPException(400, "URL must include a hostname")

    if allow_hosts is not None:
        # Exact match or subdomain of any allowed host
        allowed = any(host == h or host.endswith("." + h) for h in allow_hosts)
        if not allowed:
            raise HTTPException(400, f"Host not allowed for this input type: {host}")

    # Resolve host and reject any non-public IPs
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise HTTPException(400, f"Could not resolve host: {host} ({e})")

    for info in infos:
        sockaddr = info[4]
        ip_str = sockaddr[0]
        if not _ip_is_public(ip_str):
            raise HTTPException(400, f"URL host resolves to non-public address ({ip_str}) — refusing to fetch")

    return url


async def _validate_public_url_async(url: str, *, allow_hosts: Optional[set] = None) -> str:
    return await asyncio.to_thread(_validate_public_url, url, allow_hosts=allow_hosts)


async def _safe_fetch_bytes(url: str, *, timeout: float = 30.0, max_bytes: int = MAX_IMAGE_DOWNLOAD_BYTES) -> tuple[bytes, str]:
    """Fetch a URL with manual redirect handling, re-validating each hop, streaming with a byte cap.

    Returns (content_bytes, final_content_type).
    """
    current = await _validate_public_url_async(url)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for _ in range(MAX_HTTP_REDIRECTS + 1):
            async with client.stream("GET", current) as resp:
                if 300 <= resp.status_code < 400 and "location" in resp.headers:
                    next_url = str(resp.headers["location"])
                    # Resolve relative redirects
                    if next_url.startswith("/"):
                        parsed = urlparse(current)
                        next_url = f"{parsed.scheme}://{parsed.netloc}{next_url}"
                    current = await _validate_public_url_async(next_url)
                    continue

                if resp.status_code != 200:
                    raise HTTPException(400, f"Failed to fetch: HTTP {resp.status_code}")

                # Enforce Content-Length up front if provided
                cl = resp.headers.get("content-length")
                if cl and cl.isdigit() and int(cl) > max_bytes:
                    raise HTTPException(400, f"Remote resource too large ({cl} bytes)")

                chunks: List[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise HTTPException(400, f"Remote resource exceeds size cap ({max_bytes} bytes)")
                    chunks.append(chunk)
                return b"".join(chunks), (resp.headers.get("content-type", "") or "").lower()

    raise HTTPException(400, "Too many redirects")



def _is_video_url(url: str) -> bool:
    lower = url.lower()
    if any(x in lower for x in ["youtube.com/", "youtu.be/", "youtube.com/shorts", "instagram.com/reel", "instagram.com/reels", "instagram.com/p/", "tiktok.com/"]):
        return True
    return any(lower.endswith(ext) for ext in [".mp4", ".mov", ".webm", ".mkv", ".avi"])


def _is_image_url(url: str) -> bool:
    lower = url.split("?")[0].lower()
    return any(lower.endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp", ".gif"])


async def _download_url_to_tmp(url: str) -> tuple[Path, str]:
    """Return (local_path, media_kind='image'|'video').

    All outbound fetches go through _validate_public_url* (SEC-001):
      * scheme must be http/https
      * host must resolve to a public IP (blocks localhost, 169.254.169.254,
        RFC1918, link-local, etc.)
      * video URLs must additionally match VIDEO_HOST_ALLOWLIST
    """
    tmpdir = Path(tempfile.mkdtemp(prefix="scraper_"))
    if _is_video_url(url):
        # Enforce hostname allowlist AND public IP resolution for video URLs.
        await _validate_public_url_async(url, allow_hosts=VIDEO_HOST_ALLOWLIST)

        # Use yt-dlp as a library (avoid PATH issues under supervisor)
        import yt_dlp
        out_tmpl = str(tmpdir / "media.%(ext)s")
        ydl_opts = {
            "format": "mp4/bestvideo[ext=mp4]/best",
            "outtmpl": out_tmpl,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "max_filesize": 150 * 1024 * 1024,
            "retries": 2,
        }

        def _run():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

        try:
            await asyncio.to_thread(_run)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to download video: {_sanitize_log(str(e))}")

        files = [p for p in tmpdir.iterdir() if p.is_file()]
        if not files:
            raise HTTPException(status_code=400, detail="No file downloaded from URL")
        files.sort(key=lambda p: p.stat().st_size, reverse=True)
        return files[0], "video"

    # Image path — validate + fetch with per-hop revalidation, size-capped stream.
    content, content_type = await _safe_fetch_bytes(url, timeout=30.0, max_bytes=MAX_IMAGE_DOWNLOAD_BYTES)
    if "video" in content_type:
        ext = ".mp4"
        kind = "video"
    elif "image" in content_type:
        ext = ".jpg" if "jpeg" in content_type or "jpg" in content_type else ".png"
        kind = "image"
    elif _is_image_url(url):
        ext = ".jpg"
        kind = "image"
    else:
        ext = ".bin"
        kind = "image"
    path = tmpdir / f"media{ext}"
    path.write_bytes(content)
    return path, kind


def _extract_frames(path: Path, kind: str, max_frames: int) -> List[bytes]:
    """Return list of JPEG-encoded frame bytes."""
    import cv2
    frames_bytes: List[bytes] = []
    if kind == "image":
        img = cv2.imread(str(path))
        if img is None:
            # try PIL fallback for webp/gif
            from PIL import Image
            im = Image.open(path).convert("RGB")
            import numpy as np
            img = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
        img = _resize_max(img, 1280)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            frames_bytes.append(buf.tobytes())
        return frames_bytes

    cap = cv2.VideoCapture(str(path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    duration = total / fps if fps > 0 else 0
    n = max(1, min(max_frames, 8))
    if total <= 0:
        # unknown length: sample by time
        step_sec = 2.0
        for i in range(n):
            cap.set(cv2.CAP_PROP_POS_MSEC, i * step_sec * 1000)
            ok, frame = cap.read()
            if not ok:
                break
            frame = _resize_max(frame, 1280)
            ok2, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
            if ok2:
                frames_bytes.append(buf.tobytes())
    else:
        # evenly spaced (skip first/last 5%)
        start = int(total * 0.05)
        end = int(total * 0.95)
        step = max(1, (end - start) // max(1, n))
        for i in range(n):
            idx = min(end, start + i * step)
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                continue
            frame = _resize_max(frame, 1280)
            ok2, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
            if ok2:
                frames_bytes.append(buf.tobytes())
    cap.release()
    logger.info("Extracted %d frames from video (duration=%.1fs)", len(frames_bytes), duration)
    return frames_bytes


def _resize_max(img, max_side: int):
    import cv2
    h, w = img.shape[:2]
    m = max(h, w)
    if m <= max_side:
        return img
    scale = max_side / m
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def _thumbnail_b64(jpg_bytes: bytes) -> str:
    import cv2
    import numpy as np
    arr = np.frombuffer(jpg_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    img = _resize_max(img, 240)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
    if not ok:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


# -------------------- Vision analysis --------------------
async def _vision_extract(frames_jpeg: List[bytes], model_key: str) -> dict:
    from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

    api_key = os.environ.get("EMERGENT_LLM_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="EMERGENT_LLM_KEY not configured on server")

    if model_key not in MODEL_MAP:
        raise HTTPException(status_code=400, detail=f"Unknown model_key: {model_key}")
    provider, model_name = MODEL_MAP[model_key]

    session_id = str(uuid.uuid4())
    chat = LlmChat(
        api_key=api_key,
        session_id=session_id,
        system_message=SYSTEM_PROMPT,
    ).with_model(provider, model_name)

    image_contents = [ImageContent(image_base64=base64.b64encode(f).decode()) for f in frames_jpeg]
    msg = UserMessage(text=USER_PROMPT, file_contents=image_contents)

    try:
        response = await chat.send_message(msg)
    except Exception as e:
        logger.exception("vision call failed")
        raise HTTPException(status_code=502, detail=f"Vision model call failed: {e}")

    text = response if isinstance(response, str) else str(response)
    # extract JSON out (in case model wrapped in fences)
    parsed = _safe_json(text)
    if not parsed:
        # try to salvage
        m = re.search(r"\{[\s\S]+\}", text)
        if m:
            parsed = _safe_json(m.group(0))
    if not parsed:
        raise HTTPException(status_code=502, detail=f"Model did not return JSON. Raw: {text[:400]}")
    return parsed


def _safe_json(s: str):
    s = s.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except Exception:
        return None


# -------------------- Product search --------------------
async def _search_products(product: Product, region: str, provider: str, api_key: Optional[str]) -> tuple[List[ProductLink], str]:
    """Return (links, match_status). Region priority then global fallback."""
    q = (product.search_keywords or product.name).strip()
    if not q:
        return [], "not_found"

    region_sites = REGION_SITES.get(region, REGION_SITES["GLOBAL"])

    if provider == "mock" or not api_key:
        return _mock_search(product, q, region_sites, region)

    try:
        region_links = await _live_search(provider, q, api_key, gl=REGION_TO_GL.get(region, "us"), sites=region_sites)
        if region_links:
            return region_links[:5], "matched_region"
        # Global fallback
        global_links = await _live_search(provider, q, api_key, gl="us", sites=REGION_SITES["GLOBAL"])
        if global_links:
            return global_links[:5], "matched_global"
        return [], "not_found"
    except Exception as e:
        logger.warning("live search failed: %s — falling back to mock", _sanitize_log(e))
        return _mock_search(product, q, region_sites, region)


def _mock_search(product: Product, q: str, region_sites: List[str], region: str) -> tuple[List[ProductLink], str]:
    qslug = re.sub(r"\s+", "+", q)
    links: List[ProductLink] = []
    for site in region_sites[:3]:
        if "amazon" in site:
            url = f"https://www.{site}/s?k={qslug}"
        elif "flipkart" in site:
            url = f"https://www.{site}/search?q={qslug}"
        elif "aliexpress" in site:
            url = f"https://www.{site}/wholesale?SearchText={qslug}"
        elif "ebay" in site:
            url = f"https://www.{site}/sch/i.html?_nkw={qslug}"
        else:
            url = f"https://www.google.com/search?q={qslug}+site%3A{site}"
        links.append(ProductLink(
            title=f"{product.name} — search on {site}",
            url=url,
            source=site,
            region=region,
        ))
    return links, "matched_region"


async def _live_search(provider: str, q: str, api_key: str, gl: str, sites: List[str]) -> List[ProductLink]:
    async with httpx.AsyncClient(timeout=25) as client:
        if provider == "serpapi":
            params = {
                "q": q,
                "engine": "google_shopping",
                "gl": gl,
                "api_key": api_key,
            }
            r = await client.get("https://serpapi.com/search.json", params=params)
            r.raise_for_status()
            data = r.json()
            out: List[ProductLink] = []
            for item in (data.get("shopping_results") or [])[:8]:
                out.append(ProductLink(
                    title=item.get("title", "")[:180],
                    url=item.get("product_link") or item.get("link") or "",
                    price=item.get("price"),
                    source=item.get("source", "shopping"),
                    thumbnail=item.get("thumbnail"),
                    region=gl.upper() if len(gl) == 2 else "GLOBAL",
                ))
            return [x for x in out if x.url]

        if provider == "serper":
            body = {"q": q, "gl": gl}
            r = await client.post("https://google.serper.dev/shopping", json=body, headers={"X-API-KEY": api_key})
            r.raise_for_status()
            data = r.json()
            out = []
            for item in (data.get("shopping") or [])[:8]:
                out.append(ProductLink(
                    title=item.get("title", "")[:180],
                    url=item.get("link") or "",
                    price=item.get("price"),
                    source=item.get("source", "shopping"),
                    thumbnail=item.get("imageUrl"),
                    region=gl.upper() if len(gl) == 2 else "GLOBAL",
                ))
            return [x for x in out if x.url]

        if provider == "tavily":
            # Tavily doesn't do shopping specifically, so restrict to region sites
            include_domains = sites
            body = {
                "api_key": api_key,
                "query": f"buy {q}",
                "search_depth": "basic",
                "include_domains": include_domains,
                "max_results": 8,
            }
            r = await client.post("https://api.tavily.com/search", json=body)
            r.raise_for_status()
            data = r.json()
            out = []
            for item in (data.get("results") or [])[:8]:
                url = item.get("url", "")
                src = ""
                m = re.search(r"https?://(?:www\.)?([^/]+)", url)
                if m:
                    src = m.group(1)
                out.append(ProductLink(
                    title=item.get("title", "")[:180],
                    url=url,
                    source=src,
                    region=gl.upper() if len(gl) == 2 else "GLOBAL",
                ))
            return [x for x in out if x.url]

        raise HTTPException(status_code=400, detail=f"Unknown search provider: {provider}")


# -------------------- Sites/software resolve --------------------
def _site_search_url(name: str) -> str:
    q = re.sub(r"\s+", "+", name.strip())
    return f"https://www.google.com/search?q={q}+official+site"


# -------------------- FastAPI app --------------------
app = FastAPI(title="Content Intelligence Scraper")
api = APIRouter(prefix="/api")


@api.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}


@api.get("/health/region")
async def detect_region(request: Request):
    # Try common CDN headers first
    cf = request.headers.get("cf-ipcountry")
    if cf and cf.upper() in {"IN", "US", "UK", "GB"}:
        return {"region": "UK" if cf.upper() == "GB" else cf.upper(), "source": "header"}
    # ipapi fallback
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            r = await client.get("https://ipapi.co/json/")
            if r.status_code == 200:
                cc = (r.json().get("country_code") or "").upper()
                if cc == "GB":
                    cc = "UK"
                if cc in {"IN", "US", "UK"}:
                    return {"region": cc, "source": "ipapi"}
                return {"region": "GLOBAL", "source": "ipapi"}
    except Exception:
        pass
    return {"region": "GLOBAL", "source": "default"}


# -------------------- Settings (search keys) --------------------
async def _settings_doc() -> dict:
    doc = await db.settings.find_one({"_id": "global"})
    return doc or {"_id": "global"}


@api.get("/settings/keys")
async def get_settings_keys():
    doc = await _settings_doc()
    return KeySettings(
        serpapi_set=bool(doc.get("serpapi_key")),
        serper_set=bool(doc.get("serper_key")),
        tavily_set=bool(doc.get("tavily_key")),
    ).model_dump()


class SetKeyBody(BaseModel):
    provider: str  # "serpapi" | "serper" | "tavily"
    key: str


@api.post("/settings/keys")
async def set_settings_key(body: SetKeyBody):
    provider = body.provider.lower().strip()
    if provider not in {"serpapi", "serper", "tavily"}:
        raise HTTPException(400, "Unknown provider")
    field = f"{provider}_key"
    val = body.key.strip()
    if not val:
        await db.settings.update_one({"_id": "global"}, {"$unset": {field: ""}}, upsert=True)
    else:
        await db.settings.update_one({"_id": "global"}, {"$set": {field: val}}, upsert=True)
    return {"ok": True}


# -------------------- Analyze --------------------
# -------------------- Analyze pipeline helpers --------------------
MAX_FRAMES_TO_MODEL = 6
MAX_PRODUCTS = 8
MAX_SITES = 6
MAX_STEPS = 20
MAX_TAGS = 10
MAX_NAME_LEN = 120
MAX_DESC_LEN = 400
MAX_TITLE_LEN = 200
MAX_STEP_LEN = 500
MAX_KEYWORDS_LEN = 180


async def _resolve_media(req: "AnalysisRequest") -> tuple[Path, str, Path, str, str]:
    """Materialize the input into a local file. Returns (path, kind, tmp_dir, source_ref, source_type)."""
    if req.url:
        path, kind = await _download_url_to_tmp(req.url)
        return path, kind, path.parent, req.url, "url"

    # Server-side size cap for base64 uploads (SEC-004)
    if len(req.file_b64) > MAX_BASE64_INPUT_CHARS:
        raise HTTPException(413, f"Uploaded file too large (base64 length {len(req.file_b64)} > {MAX_BASE64_INPUT_CHARS})")
    try:
        raw = base64.b64decode(req.file_b64, validate=False)
    except Exception as e:
        raise HTTPException(400, f"Invalid base64 payload: {e}")
    if len(raw) > MAX_DECODED_UPLOAD_BYTES:
        raise HTTPException(413, f"Uploaded file too large (decoded {len(raw)} bytes)")

    mime = (req.mime_type or "").lower()
    if mime.startswith("video/"):
        kind, ext = "video", ".mp4"
    elif mime.startswith("image/"):
        kind = "image"
        if "jpeg" in mime or "jpg" in mime:
            ext = ".jpg"
        elif "png" in mime:
            ext = ".png"
        else:
            ext = ".webp"
    else:
        raise HTTPException(400, f"Unsupported mime_type: {mime}")

    tmp_dir = Path(tempfile.mkdtemp(prefix="scraper_"))
    path = tmp_dir / f"upload{ext}"
    path.write_bytes(raw)
    return path, kind, tmp_dir, "uploaded-file", "upload"


def _clamp_conf(v: Any) -> float:
    try:
        return max(0.0, min(1.0, float(v or 0)))
    except (TypeError, ValueError):
        return 0.0


def _resolve_search_key(provider: str, req_key: Optional[str], settings_doc: dict) -> Optional[str]:
    if provider == "mock":
        return None
    return req_key or settings_doc.get(f"{provider}_key")


async def _build_products(products_raw: list, req: "AnalysisRequest", api_key: Optional[str]) -> List[Product]:
    out: List[Product] = []
    for p in products_raw[:MAX_PRODUCTS]:
        prod = Product(
            name=str(p.get("name") or "").strip()[:MAX_NAME_LEN],
            description=str(p.get("description") or "")[:MAX_DESC_LEN],
            brand=(p.get("brand") or None),
            category=(p.get("category") or None),
            search_keywords=str(p.get("search_keywords") or p.get("name") or "").strip()[:MAX_KEYWORDS_LEN],
            confidence=_clamp_conf(p.get("confidence")),
        )
        if not prod.name:
            continue
        if prod.confidence < req.confidence_threshold:
            prod.match_status = "below_threshold"
            out.append(prod)
            continue
        links, status = await _search_products(prod, req.region, req.search_provider, api_key)
        prod.links = links
        prod.match_status = status
        out.append(prod)
    return out


def _build_recipe(recipe_raw: Any) -> Optional[Recipe]:
    if not isinstance(recipe_raw, dict):
        return None
    try:
        ingredients = []
        for item in (recipe_raw.get("ingredients") or []):
            if isinstance(item, dict):
                ingredients.append(RecipeIngredient(**item))
            else:
                ingredients.append(RecipeIngredient(name=str(item)))
        return Recipe(
            title=str(recipe_raw.get("title") or "Untitled Recipe")[:MAX_TITLE_LEN],
            cuisine=(recipe_raw.get("cuisine") or None),
            servings=(recipe_raw.get("servings") or None),
            prep_time=(recipe_raw.get("prep_time") or None),
            cook_time=(recipe_raw.get("cook_time") or None),
            ingredients=ingredients,
            steps=[str(s)[:MAX_STEP_LEN] for s in (recipe_raw.get("steps") or [])][:MAX_STEPS],
            tags=[str(t) for t in (recipe_raw.get("tags") or [])][:MAX_TAGS],
        )
    except Exception as e:  # noqa: BLE001 — never surface parse hiccups to caller
        logger.warning("recipe parse failed: %s", e)
        return None


def _build_sites(sites_raw: list) -> List[SiteSoftware]:
    out: List[SiteSoftware] = []
    for s in sites_raw[:MAX_SITES]:
        name = str(s.get("name") or "").strip()
        if not name:
            continue
        out.append(SiteSoftware(
            name=name[:MAX_NAME_LEN],
            kind=str(s.get("kind") or "website"),
            description=str(s.get("description") or "")[:MAX_DESC_LEN],
            confidence=_clamp_conf(s.get("confidence")),
            search_url=_site_search_url(name),
        ))
    return out


@api.post("/analyze", response_model=Analysis, response_model_by_alias=False)
async def analyze(req: AnalysisRequest):
    if not req.url and not req.file_b64:
        raise HTTPException(400, "Provide either 'url' or 'file_b64' (with mime_type)")

    tmp_dir_holder: Optional[Path] = None
    try:
        path, kind, tmp_dir_holder, source_ref, source_type = await _resolve_media(req)

        frames = _extract_frames(path, kind, req.max_frames)
        if not frames:
            raise HTTPException(422, "Could not extract any frames from the media")

        parsed = await _vision_extract(frames[:MAX_FRAMES_TO_MODEL], req.model_key)

        settings_doc = await _settings_doc()
        api_key = _resolve_search_key(req.search_provider, req.search_api_key, settings_doc)

        products = await _build_products(parsed.get("products") or [], req, api_key)
        recipe = _build_recipe(parsed.get("recipe"))
        sites = _build_sites(parsed.get("sites_software") or [])
        thumbs = [_thumbnail_b64(fr) for fr in frames[:MAX_FRAMES_TO_MODEL]]

        analysis = Analysis(
            source_type=source_type,
            source_ref=source_ref,
            media_kind=kind,
            model_key=req.model_key,
            region=req.region,
            confidence_threshold=req.confidence_threshold,
            search_provider=req.search_provider,
            frames_count=len(frames),
            frames_thumbnails=thumbs,
            products=products,
            recipe=recipe,
            sites_software=sites,
            status="done",
        )

        await db.analyses.insert_one(analysis.to_mongo())
        return analysis
    finally:
        if tmp_dir_holder and tmp_dir_holder.exists():
            shutil.rmtree(tmp_dir_holder, ignore_errors=True)


@api.get("/analyses")
async def list_analyses(limit: int = 30):
    cur = db.analyses.find({}, {"frames_thumbnails": 0}).sort("created_at", -1).limit(limit)
    docs = await cur.to_list(length=limit)
    out = []
    for d in docs:
        out.append({
            "id": d.get("_id"),
            "source_type": d.get("source_type"),
            "source_ref": d.get("source_ref"),
            "media_kind": d.get("media_kind"),
            "model_key": d.get("model_key"),
            "region": d.get("region"),
            "products_count": len(d.get("products") or []),
            "has_recipe": bool(d.get("recipe")),
            "sites_count": len(d.get("sites_software") or []),
            "created_at": d.get("created_at"),
        })
    return out


@api.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: str):
    d = await db.analyses.find_one({"_id": analysis_id})
    if not d:
        raise HTTPException(404, "Not found")
    d["id"] = d.pop("_id")
    return d


@api.delete("/analyses/{analysis_id}")
async def delete_analysis(analysis_id: str):
    res = await db.analyses.delete_one({"_id": analysis_id})
    return {"deleted": res.deleted_count}


app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    # No cookie/credential auth — safe to allow any origin without credentials.
    allow_credentials=False,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def _shutdown():
    mongo_client.close()

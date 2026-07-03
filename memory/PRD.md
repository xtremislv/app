# scrape.lab — Content Intelligence Scraper

## Original Problem Statement
User wants an AI-powered scraper that can analyze/slice any image or video from
YouTube (Shorts + regular), Instagram Reels, or direct image/video files, and
extract:
1. Products (with region-priority shopping links; e.g., India-first then global)
2. Recipes (summarized & organized)
3. Sites & software mentions (with links)

Region priority is dynamic (auto-detect + dropdown override). Confidence
threshold: smart default (0.75) with manual slider (0.5–0.95).

## Architecture
- Backend: FastAPI + MongoDB (Motor). Media processed with yt-dlp (video download),
  OpenCV (keyframe extraction), Pillow (fallback), Emergent Integrations
  (Gemini 3 Flash / Claude Sonnet 4.6 vision).
- Frontend: React 19 + Tailwind + shadcn/ui. Dark "Control Room" aesthetic (Chivo /
  IBM Plex Sans / JetBrains Mono fonts, cyan-500 accent on zinc-950).
- Search: SerpAPI / Serper.dev / Tavily (user provides own key in Settings);
  falls back to mock search links (real store search URLs) when no key set.

## User Personas
- **Casual consumer** — sees a product in a reel, wants to buy locally.
- **Home cook** — spots a recipe on YouTube, wants ingredients + steps organized.
- **Curious viewer** — hears an app/site mentioned, wants the link.

## Core Requirements (static)
- Accept URL or file (image/video) upload
- Extract structured products / recipe / sites via multimodal LLM
- Region-priority shopping search (IN → GLOBAL fallback)
- Confidence threshold (default 0.75, slider)
- Model choice per-analysis (Gemini 3 Flash / Claude Sonnet 4.6)
- Search provider choice (SerpAPI / Serper / Tavily / Mock)
- History of past analyses

## What's Been Implemented — 2026-07-03 (v1.0 MVP)
- ✅ POST /api/analyze — accepts `url` OR `file_b64+mime_type`; runs full pipeline
- ✅ GET /api/analyses (list) + GET /api/analyses/{id} + DELETE
- ✅ Region auto-detect via ipapi (with header fallback)
- ✅ Vision analysis via Emergent Integrations (Gemini 3 Flash + Claude Sonnet 4.6)
- ✅ Structured JSON extraction: products / recipe / sites_software
- ✅ Mock search (region-priority) — real store URLs (amazon.in, flipkart, etc.)
- ✅ Live search providers wired: SerpAPI shopping, Serper shopping, Tavily
- ✅ Settings dialog: save/clear provider API keys (server-side)
- ✅ Confidence threshold filter — below threshold products flagged, search skipped
- ✅ Frontend: Control Room dark UI, dense grid, timeline of extracted frames,
  3-panel results (Products / Recipe / Sites), History
- ✅ File upload (drag/drop or click), URL input
- ✅ Video keyframe extraction (evenly spaced, 5% margin), image direct
- ✅ Frames thumbnails (small data URIs) shown in timeline strip

## Known Limitations
- **YouTube downloads may fail (HTTP 403)** — many cloud/data-center IPs are
  blocked by YouTube. Works on residential/other IPs. Instagram Reels are
  best-effort. File uploads and image URLs are unaffected.
- Real search providers require the user's own API key; without keys, the app
  falls back to mock search links (which still open real store searches).

## P0 — Ready
- Analyze from image URL: ✅
- Analyze from uploaded image: ✅
- Analyze from uploaded video: ✅ (via keyframes)
- Analyze from YouTube: ⚠ IP-dependent
- Region priority: ✅
- Confidence slider: ✅
- Model switch (Gemini/Claude): ✅
- Settings/keys: ✅
- History: ✅

## Backlog (P1 / P2 for future iterations)
- P1: Direct mobile-app share integration (user requested for "later iterations")
- P1: Server-side key rotation & per-user key namespacing (multi-tenant)
- P1: Async job queue + WebSocket progress (for large videos)
- P1: Better recipe metadata via LLM re-prompt when partial
- P1: Fallback YouTube via youtube-dlp proxy or Instagram cookies file
- P2: Auth (Emergent Google) + saved product wishlist
- P2: Chrome extension for one-click analysis
- P2: Streaming SSE progress ("downloading → extracting frames 3/5 → LLM …")

## Next Tasks
1. Onboarding tour (first-time user)
2. Add YouTube "cookies from browser" instruction hint when 403 detected
3. Wire pagination on history if it grows

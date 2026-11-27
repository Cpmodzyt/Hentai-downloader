# Hentai Downloader

Multi-site anime scraper with an HTTP API (FastAPI) and CLI. Searches, browses
and extracts direct MP4/HLS links. **18+ only.**

**Live API:** https://hentai-downloader.vercel.app
**Interactive docs:** https://hentai-downloader.vercel.app/docs

## Supported sites (live status)

| Site | Search | Browse | Links | Notes |
|------|--------|--------|-------|-------|
| [XHeti](https://xheti.tv) | Full (WP REST) | Recent | MP4 2160p/1080p/720p | Needs `Referer` + `Origin` |
| [HentaiPlay](https://hentaiplay.net) | Full | Recent | MP4 | Preferred: `…-RAW.mp4` |
| [WatchHentai](https://watchhentai.net) | Title filter | Recent | MP4 preview (~60 s) | Decodes `whJwSources`; public player exposes only a preview clip |
| [HentaiHaven](https://hentaihaven.xxx) | Best-effort | Recent | HLS `.m3u8` | Native search is restricted for anonymous users |
| [AnimeIDHentai](https://animeidhentai.com) | Full (JSON API) | Recent | Embed + MP4 | CDN blocks server-side downloads (see below) |
| HentaiCity | — | — | — | Domain is parked; reported as unavailable |

### Download caveats

- **XHeti / WatchHentai** require specific `Referer`/`Origin` headers. They are
  included in every `/api/links` response.
- **HentaiHaven** returns HLS playlists. Use `ffmpeg` or `yt-dlp` to download.
- **WatchHentai**'s public player exposes a ~60-second `…-preview.mp4` (≈20–45 MB),
  not the full episode. The full stream is gated behind the site's player/account.
- **AnimeIDHentai** exposes a signed `r2.1hanime.com` MP4, but that CDN rejects
  Vercel/server-side requests with Cloudflare `403`. `/api/download` returns a
  clear `502`; use the returned `embed` URL in a browser instead.
- **HentaiCity** is offline (parked domain), so it always reports as unavailable.

## API

Base URL: `https://hentai-downloader.vercel.app`

| Endpoint | Description |
|----------|-------------|
| `GET /api/sites` | Site list + availability + unavailable reason |
| `GET /api/search` | Search one site or all sites |
| `GET /api/recent` | Recent uploads |
| `GET /api/links` | Extract stream/download links for a page URL |
| `GET /api/download` | Proxy a media file (supports HTTP `Range`) |

### Query parameters

**`/api/search`**

| Param | Default | Description |
|-------|---------|-------------|
| `q` | required | Search query (1–200 chars) |
| `site` | `all` | Site key or `all` |
| `links` | `false` | Also resolve download links (slower) |
| `limit` | `20` | Max results per site (1–100) |

**`/api/recent`**

| Param | Default | Description |
|-------|---------|-------------|
| `site` | `all` | Site key or `all` |
| `page` | `1` | Page number (1–50) |
| `links` | `false` | Also resolve download links |
| `limit` | `20` | Max results per site (1–100) |

**`/api/links`**

| Param | Default | Description |
|-------|---------|-------------|
| `url` | required | Video/series page URL |
| `site` | inferred | Site key; inferred from the URL host when omitted |

**`/api/download`**

| Param | Default | Description |
|-------|---------|-------------|
| `url` | required | Direct media URL (allow-listed hosts only) |
| `site` | inferred | Used to attach the correct `Referer`/`Origin` |

### Examples

```bash
# Site status
curl "https://hentai-downloader.vercel.app/api/sites"

# Search everything
curl "https://hentai-downloader.vercel.app/api/search?q=brandish&site=all&limit=5"

# Search + resolve links in one call
curl "https://hentai-downloader.vercel.app/api/search?q=brandish&site=xheti&links=true&limit=1"

# Recent uploads
curl "https://hentai-downloader.vercel.app/api/recent?site=hentaiplay&limit=5"

# Links for a page
curl "https://hentai-downloader.vercel.app/api/links?site=xheti&url=https://xheti.tv/brandish-1/"

# Range download through the proxy (recommended for large files)
curl -r 0-1048575 \
  "https://hentai-downloader.vercel.app/api/download?site=xheti&url=https://media2.xheti.com/uploads/Brandish/Brandish1.mp4" \
  -o part.bin
```

### Response shape

```json
{
  "site": "xheti",
  "name": "XHeti",
  "results": [
    {
      "title": "Brandish 1",
      "url": "https://xheti.tv/brandish-1/",
      "site": "XHeti",
      "thumbnail": "",
      "links": [
        {
          "quality": "2160p",
          "url": "https://media2.xheti.com/uploads/Brandish/Brandish1.mp4",
          "type": "mp4",
          "headers": {
            "Referer": "https://xheti.tv/",
            "Origin": "https://xheti.tv"
          }
        }
      ]
    }
  ]
}
```

For `site=all`, the response also includes `sites` (per-site result sets) and an
`errors` object for any unavailable/failed site.

## CLI

```bash
uv sync                      # or: pip install -r requirements.txt
python anime_api.py sites
python anime_api.py search xheti "brandish" -n
python anime_api.py search hentaiplay "brandish" --limit 5 --json
python anime_api.py recent hentaiplay -n --limit 10
python anime_api.py links xheti "https://xheti.tv/brandish-1/"
python anime_api.py links hentaihaven "https://hentaihaven.xxx/watch/..." --json
```

`-n` / `--no-links` skips link resolution for faster listings. `--json` prints
machine-readable output.

## Local API

```bash
pip install -r requirements.txt
uvicorn api.index:app --reload --port 8000
# http://127.0.0.1:8000/docs
```

or:

```bash
python main.py
```

## Deploy to Vercel

The project root is deployable as-is. Vercel detects the FastAPI app in
`api/index.py` and maps `/api/*` to it natively — **no rewrite is required**.

```bash
npm i -g vercel
vercel deploy --prod
```

For a new project:

```bash
vercel deploy --prod --yes --project hentai-downloader --create-if-missing
```

`vercel.json` sets `maxDuration` to 60 seconds, memory to 1 GB, and bundles
`sites.py` into the function with `includeFiles`. `requirements.txt` is
installed automatically by Vercel.

If deploying a directory that contains unrelated files, deploy a staging folder
containing only: `api/`, `sites.py`, `requirements.txt`, `vercel.json`.

## How it works

1. `cloudscraper` performs the HTTP requests (Cloudflare-friendly session).
2. Listings are parsed with BeautifulSoup cards/articles — no blanket URL
   regexes that mix titles with unrelated links.
3. Link extraction is DOM/JSON-based:
   - `<video>` / `<source>` tags
   - JSON-LD `contentUrl` / `embedUrl`
   - WordPress REST API (XHeti)
   - JSON search API (AnimeIDHentai)
   - Deobfuscated player payload (WatchHentai)
4. Series pages are expanded into episodes (HentaiHaven, WatchHentai,
   AnimeIDHentai), capped at 12 episodes per request.
5. `site=all` runs sites in parallel with a thread pool; one failing site does
   not break the response.

## Project structure

```
/root
├── api/
│   ├── __init__.py
│   └── index.py       # FastAPI app (Vercel function)
├── sites.py           # Site scrapers (cloudscraper + BeautifulSoup)
├── anime_api.py       # CLI (typer + rich)
├── main.py            # Local uvicorn launcher
├── requirements.txt
├── vercel.json
└── .vercelignore
```

## Limits & security

- `/api/download` only proxies an allow-list of media hosts (no open SSRF).
- Files larger than **100 MB** require a `Range` header; otherwise the endpoint
  returns `413` with a pointer to the direct URL.
- Serverless response size/time limits apply. For large files, prefer the direct
  URL plus the `headers` returned by `/api/links`.
- `/api/download` sends `Cache-Control: no-store` so range requests are never
  served from a full-file cache entry.
- HentaiHaven's search is a best-effort filter over recent catalogue pages
  because its native search is blocked for anonymous users.
- Sites change markup without notice; unavailable sites return a clear error
  instead of silently returning empty results.

## Recent fixes

- Fixed HentaiPlay card parsing that paired titles with the wrong URL.
- Moved XHeti from the dead `.net` domain to `xheti.tv`; added WP REST search.
- Reworked WatchHentai search/cards and added `whJwSources` decoding.
- Added relative-link and series → episode support for HentaiHaven (HLS).
- Added AnimeIDHentai JSON search, `/<id>/<slug>` routing and embed resolution.
- Added the FastAPI API, Vercel config, download proxy and structured errors.
- Correctly reports HentaiCity as unavailable (parked domain).

For personal/educational use only. Respect each site's terms and local law.


## Quick start (local)

```bash
git clone https://github.com/Cpmodzyt/Hentai-downloader.git
cd Hentai-downloader
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# CLI — search and resolve links
python anime_api.py search xheti "query" -n
python anime_api.py links xheti "https://xheti.tv/video-page/"

# Local API (FastAPI) — docs at http://127.0.0.1:8000/docs
python main.py
```

Deploy to Vercel (repo root is the project root):

```bash
npm i -g vercel
vercel deploy --prod --yes
```

No API key or environment variable is required for the public read-only
endpoints. Use the returned `headers` object when downloading from CDNs that
check `Referer` / `Origin`. **18+ only — for personal and educational use.**

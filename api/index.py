"""Vercel entrypoint: JSON API for the multi-site scraper.

Endpoints
---------
GET /api/sites
GET /api/search?q=...&site=all&links=false&limit=20
GET /api/recent?site=all&page=1&links=false&limit=20
GET /api/links?site=xheti&url=...
GET /api/download?url=...&site=xheti
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

# Vercel runs this file from api/; make the repository root importable.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sites import (
    SITES,
    AnimeResult,
    SiteUnavailable,
    get_site,
)

app = FastAPI(
    title="Hentai Downloader API",
    description=(
        "Search, browse and extract stream/download links from six anime "
        "sites. Adult content: 18+ only."
    ),
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

# Hosts we are willing to proxy.  Prevents the /api/download endpoint from
# being used as an open SSRF proxy.
MEDIA_HOSTS = {
    "media2.xheti.com",
    "hentaiplanet.info",
    "hstorage.xyz",
    "octopusmanifest.org",
    "r2.1hanime.com",
    "nhplayer.com",
}

# Host → site key, used when the caller omits ?site=.
HOST_SITE = {
    "xheti.tv": "xheti",
    "hentaiplay.net": "hentaiplay",
    "watchhentai.net": "watchhentai",
    "hentaihaven.xxx": "hentaihaven",
    "animeidhentai.com": "animeidhentai",
    "nhplayer.com": "animeidhentai",
    "r2.1hanime.com": "animeidhentai",
    "media2.xheti.com": "xheti",
    "hentaiplanet.info": "hentaiplay",
    "hstorage.xyz": "watchhentai",
    "octopusmanifest.org": "hentaihaven",
}


def _site_or_404(key: str):
    try:
        site = get_site(key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not site.available:
        raise HTTPException(
            status_code=503,
            detail={
                "site": site.name,
                "available": False,
                "reason": site.unavailable_reason,
            },
        )
    return site


def _result_payload(result: AnimeResult, include_links: bool) -> dict:
    return result.as_dict(include_links=include_links)


def _attach_links(api, results: list[AnimeResult]) -> None:
    """Fetch links for a result page concurrently."""
    if not results:
        return
    with ThreadPoolExecutor(max_workers=min(8, len(results))) as pool:
        futures = {
            pool.submit(api.get_links, result.url): result for result in results
        }
        for future in as_completed(futures):
            result = futures[future]
            try:
                result.links = future.result()
            except Exception:  # noqa: BLE001 - keep the listing usable
                result.links = []


def _run_one(site_key: str, action: str, query: str, page: int, limit: int,
             links: bool) -> dict:
    try:
        api = _site_or_404(site_key)
        if action == "search":
            results = api.search(query)
        else:
            results = api.browse_recent(page)
        results = results[:limit]
        if links:
            _attach_links(api, results)
        return {
            "site": site_key,
            "name": api.name,
            "results": [_result_payload(r, links) for r in results],
        }
    except HTTPException as exc:
        return {
            "site": site_key,
            "error": exc.detail if isinstance(exc.detail, str) else "unavailable",
            "results": [],
        }
    except SiteUnavailable as exc:
        return {"site": site_key, "error": str(exc), "results": []}
    except Exception as exc:  # noqa: BLE001 - one site must not break the API
        return {
            "site": site_key,
            "error": f"{type(exc).__name__}: {exc}",
            "results": [],
        }


def _collect(
    site: str,
    action: str,
    query: str,
    page: int,
    limit: int,
    links: bool,
) -> dict:
    if site.lower() != "all":
        payload = _run_one(site.lower(), action, query, page, limit, links)
        if "error" in payload:
            raise HTTPException(status_code=502, detail=payload["error"])
        return payload

    keys = list(SITES)
    payloads: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        futures = {
            pool.submit(
                _run_one, key, action, query, page, limit, links
            ): key
            for key in keys
        }
        for future in as_completed(futures):
            payloads.append(future.result())

    order = {key: index for index, key in enumerate(keys)}
    payloads.sort(key=lambda item: order.get(item["site"], 999))
    errors = {
        item["site"]: item["error"] for item in payloads if item.get("error")
    }
    results = [result for item in payloads for result in item["results"]]
    return {
        "site": "all",
        "results": results,
        "sites": payloads,
        **({"errors": errors} if errors else {}),
    }


@app.get("/")
def root() -> dict:
    return {
        "name": "Hentai Downloader API",
        "version": "2.0.0",
        "adult": True,
        "endpoints": [
            "/api/sites",
            "/api/search?q=hentai&site=all&links=false&limit=20",
            "/api/recent?site=all&page=1&links=false&limit=20",
            "/api/links?site=xheti&url=https://xheti.tv/brandish-1/",
            "/api/download?site=xheti&url=https://media2.xheti.com/...",
        ],
        "docs": "/docs",
    }


@app.get("/api")
def api_root() -> dict:
    return root()


@app.get("/api/sites")
def api_sites() -> dict:
    return {
        "sites": [
            {
                "key": key,
                "name": cls.name,
                "base_url": cls.base_url,
                "available": cls.available,
                "reason": cls.unavailable_reason or None,
            }
            for key, cls in SITES.items()
        ]
    }


@app.get("/api/search")
def api_search(
    q: str = Query(..., min_length=1, max_length=200),
    site: str = Query("all"),
    links: bool = Query(False),
    limit: int = Query(20, ge=1, le=100),
) -> JSONResponse:
    payload = _collect(site, "search", q, 1, limit, links)
    payload["query"] = q
    return JSONResponse(payload)


@app.get("/api/recent")
def api_recent(
    site: str = Query("all"),
    page: int = Query(1, ge=1, le=50),
    links: bool = Query(False),
    limit: int = Query(20, ge=1, le=100),
) -> JSONResponse:
    return JSONResponse(
        _collect(site, "recent", "", page, limit, links)
    )


@app.get("/api/links")
def api_links(
    url: str = Query(..., min_length=8),
    site: str | None = Query(None),
) -> JSONResponse:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="url must be http(s)")
    key = (site or HOST_SITE.get(parsed.netloc.lower(), "")).lower()
    if not key:
        raise HTTPException(
            status_code=400,
            detail="Unknown host; pass ?site= explicitly",
        )
    api = _site_or_404(key)
    try:
        links = api.get_links(url)
    except SiteUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return JSONResponse(
        {
            "site": key,
            "url": url,
            "count": len(links),
            "links": [link.as_dict() for link in links],
        }
    )


@app.get("/api/download", response_model=None)
def api_download(
    request: Request,
    url: str = Query(..., min_length=8),
    site: str | None = Query(None),
) -> StreamingResponse:
    """Proxy a media URL with the Referer/Origin the CDN requires.

    Note: serverless platforms cap response size/time.  For very large files
    use the direct URL from /api/links together with its ``headers``.
    """
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in MEDIA_HOSTS:
        raise HTTPException(status_code=400, detail="Unsupported media host")

    key = (site or HOST_SITE.get(parsed.netloc.lower(), "")).lower()
    referers = {
        "xheti": ("https://xheti.tv/", "https://xheti.tv"),
        "hentaiplay": ("https://hentaiplay.net/", ""),
        "watchhentai": ("https://watchhentai.net/", "https://watchhentai.net"),
        "hentaihaven": ("https://hentaihaven.xxx/", ""),
        "animeidhentai": ("https://nhplayer.com/", ""),
    }
    referer, origin = referers.get(key, ("", ""))
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept": "*/*",
        "Referer": referer,
    }
    if origin:
        headers["Origin"] = origin
    if request.headers.get("range"):
        headers["Range"] = request.headers["range"]

    import requests  # local import keeps cold start small

    upstream = requests.get(url, headers=headers, stream=True, timeout=60)
    if upstream.status_code >= 400:
        upstream.close()
        if upstream.status_code == 403 and parsed.netloc == "r2.1hanime.com":
            raise HTTPException(
                status_code=502,
                detail=(
                    "This CDN is behind Cloudflare and rejects server-side "
                    "downloads. Use the embed link from /api/links, or open "
                    "the direct URL in a browser."
                ),
            )
        raise HTTPException(
            status_code=502,
            detail=f"Upstream returned {upstream.status_code}",
        )

    size = int(upstream.headers.get("content-length") or 0)
    if (
        upstream.status_code == 200
        and not request.headers.get("range")
        and size > 100 * 1024 * 1024
    ):
        upstream.close()
        raise HTTPException(
            status_code=413,
            detail=(
                "File is larger than 100 MB. Send a Range header or use the "
                "direct URL returned by /api/links."
            ),
        )

    passthrough = {
        name: upstream.headers[name]
        for name in ("content-type", "content-length", "content-range")
        if name in upstream.headers
    }
    passthrough["accept-ranges"] = upstream.headers.get("accept-ranges", "bytes")
    passthrough["cache-control"] = "no-store"
    passthrough["vary"] = "Range"
    if upstream.headers.get("content-disposition"):
        passthrough["content-disposition"] = upstream.headers[
            "content-disposition"
        ]

    def chunks():
        try:
            for chunk in upstream.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    return StreamingResponse(
        chunks(),
        status_code=upstream.status_code,
        headers=passthrough,
        media_type=upstream.headers.get("content-type", "application/octet-stream"),
    )


@app.exception_handler(SiteUnavailable)
async def _site_unavailable(_request: Request, exc: SiteUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})

"""Serve the built frontend from FastAPI (optional, for single-origin deployment).

With FRONTEND_DIST pointing at ``frontend/dist``, the site and its API share
one origin: the session cookie stays same-site (SameSite=Lax works) and no
cross-origin requests are needed. Hashed assets are cached for a year;
index.html is never cached, so a new release is picked up immediately.
Every non-API path returns index.html, so client-side routes such as
/arena/garden-party survive a page reload.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException


# Content types must not depend on the host OS: on Windows, Python reads them
# from the registry, where ".js" is often "text/plain". With the nosniff
# header, browsers then refuse to run the app's scripts.
_TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
          ".json": "application/json", ".html": "text/html", ".woff2": "font/woff2", ".png": "image/png",
          ".webmanifest": "application/manifest+json"}
for _ext, _type in _TYPES.items():
    mimetypes.add_type(_type, _ext)


def mount_frontend(app: FastAPI, dist_dir: str) -> None:
    dist = Path(dist_dir).resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise RuntimeError(f"FRONTEND_DIST has no index.html: {dist}. Run `npm run build` in frontend/ first.")

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", _ImmutableStatic(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise StarletteHTTPException(status_code=404, detail="Not Found")  # unknown API path stays a JSON 404
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist):  # no path traversal out of dist
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


class _ImmutableStatic(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

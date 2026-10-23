"""Reject state-changing API requests sent by pages on other sites (pure ASGI).

Browsers attach an ``Origin`` header to cross-site POST/PUT/PATCH/DELETE
requests. If it is present, it must be one of CORS_ORIGINS or this server's
own origin; otherwise the request is refused with 403 before any route runs.
Requests without ``Origin`` (curl, server-to-server, tests) are not browser
CSRF and pass through; session-authenticated writes still need the CSRF token.
"""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Receive, Scope, Send

UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, allowed_origins: list[str]):
        self.app = app
        self.allowed = {o.rstrip("/") for o in allowed_origins}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in UNSAFE and scope["path"].startswith("/api"):
            headers = {k: v for k, v in scope.get("headers", [])}
            origin = headers.get(b"origin")
            if origin is not None:
                origin_text = origin.decode("latin-1").rstrip("/")
                own = f"{scope.get('scheme', 'http')}://{headers.get(b'host', b'').decode('latin-1')}"
                if origin_text not in self.allowed and origin_text != own:
                    await self._reject(send)
                    return
        await self.app(scope, receive, send)

    async def _reject(self, send: Send) -> None:
        body = json.dumps({"error": {"code": "origin_not_allowed",
                                     "message": "Requests from this site are not allowed."}}).encode()
        await send({"type": "http.response.start", "status": 403,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

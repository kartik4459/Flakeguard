"""Loopback transport, browser origin policy and metadata-only request logging."""
import logging
from ipaddress import ip_address

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware import body_limit
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from .config import frontend_origins, local_authority

log = logging.getLogger("uvicorn.error")
# Starlette exposes no public type for its already-sent 413 signal.
_body_limit_response_sent = getattr(body_limit, "_RequestBodyLimitResponseSent", ())


def loopback(endpoint):
    try:
        return bool(endpoint and ip_address(endpoint[0]).is_loopback)
    except ValueError:
        return False


class LocalAccess:
    def __init__(self, app):
        self.origins = frontend_origins()
        self.app = CORSMiddleware(app, allow_origins=self.origins, allow_methods=["GET", "POST", "DELETE"],
                                  allow_headers=["Authorization", "Content-Type"], expose_headers=["Retry-After"])

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        hosts = headers.getlist("host")
        origins = headers.getlist("origin")
        peer, server = scope.get("client"), scope.get("server")
        if (not loopback(peer) or not loopback(server) or len(hosts) != 1 or not local_authority(hosts[0])):
            return await JSONResponse({"detail": "Local access required."}, 403)(scope, receive, send)
        # Also permit the API's own origin for the local interactive documentation.
        api_host = f"[{server[0]}]" if ":" in server[0] else server[0]
        api_origins = {f"{scope['scheme']}://{host}:{server[1]}" for host in (api_host, "localhost")}
        if ((origins and (len(origins) != 1 or origins[0] not in (*self.origins, *api_origins)))
                or (not origins and headers.get("sec-fetch-site") == "cross-site")):
            return await JSONResponse({"detail": "Browser origin is not allowed."}, 403)(scope, receive, send)

        started = False

        async def response(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                outgoing = MutableHeaders(scope=message)
                outgoing["Cache-Control"] = "no-store"
                outgoing["X-Content-Type-Options"] = "nosniff"
                outgoing["X-Frame-Options"] = "DENY"
                route = getattr(scope.get("route"), "path", "unmatched")
                log.info("event=request route=%s status=%d", route, message["status"])
            await send(message)

        try:
            await self.app(scope, receive, response)
        except _body_limit_response_sent:
            raise
        except Exception:
            # Driver and network exceptions can contain SQL parameters or signed URLs.
            log.error("event=request_failed")
            if started:
                raise RuntimeError("Local response interrupted.") from None
            await JSONResponse({"detail": "Local request failed. Check service health."}, 500)(scope, receive, response)

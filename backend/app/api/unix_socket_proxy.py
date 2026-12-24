"""The client's address when the API is reached over a unix socket.

Some hosts (PythonAnywhere) run the API on a unix socket behind their own proxies. A socket
connection has no peer address, so uvicorn's ProxyHeadersMiddleware (main.py), which believes
X-Forwarded-For only from TRUSTED_PROXIES, leaves the client unknown, and every visitor would
share one rate-limit bucket. On such a host the proxies are the only way in, so the client is
taken a fixed number of entries from the right of X-Forwarded-For (UNIX_SOCKET_PROXY_HOPS): the
entries those proxies appended. Anything further left was written by the client and is ignored.
Connections with a peer address (TCP) are left alone.
"""

import ipaddress

from starlette.types import ASGIApp, Receive, Scope, Send


class UnixSocketProxyMiddleware:
    def __init__(self, app: ASGIApp, hops: int) -> None:
        self.app = app
        self.hops = hops

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self.hops > 0 and not scope.get("client"):
            forwarded_for = _header_list(scope, b"x-forwarded-for")
            if len(forwarded_for) >= self.hops and _is_ip(client := forwarded_for[-self.hops]):
                scope["client"] = (client, 0)
            forwarded_proto = _header_list(scope, b"x-forwarded-proto")
            if forwarded_proto and forwarded_proto[-1].lower() in ("http", "https"):
                scope["scheme"] = forwarded_proto[-1].lower()
        await self.app(scope, receive, send)


def _header_list(scope: Scope, name: bytes) -> list[str]:
    """All comma-separated values of a header, in order, across repeated headers."""
    values = [value.decode("latin-1") for key, value in scope["headers"] if key == name]
    return [part.strip() for part in ",".join(values).split(",") if part.strip()]


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True

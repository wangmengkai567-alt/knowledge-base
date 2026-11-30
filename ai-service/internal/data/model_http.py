"""Account-configured model endpoints connect only to a verified public HTTPS address."""

from __future__ import annotations

import asyncio

import httpx

from internal.biz.tool_types import ToolError
from internal.biz.web_access import resolve_public_url


async def pin_model_address(request: httpx.Request) -> None:
    """Keep the original TLS hostname while connecting to a validated IP."""
    try:
        if request.url.scheme != "https":
            raise httpx.ConnectError("Model endpoints require HTTPS", request=request)
        async with asyncio.timeout(5):
            normalized, addresses = await resolve_public_url(str(request.url))
    except (TimeoutError, ToolError) as exc:
        raise httpx.ConnectError("Model endpoint is not reachable over public HTTPS", request=request) from exc

    original = httpx.URL(normalized)
    request.headers["Host"] = original.netloc.decode("ascii")
    request.extensions["sni_hostname"] = original.host
    request.url = original.copy_with(host=addresses[0])


def model_http_options(public_only: bool) -> dict:
    if public_only:
        return {
            "trust_env": False,
            "follow_redirects": False,
            "event_hooks": {"request": [pin_model_address]},
        }
    return {}

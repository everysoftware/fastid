from fastapi import Request

from fastid.settings.utils import runtime_settings


def extract_client_ip(request: Request) -> str:
    """Resolve client IP from X-Forwarded-For (when behind proxy) or request.client."""
    if runtime_settings.get_bool("core.behind_proxy"):
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first = forwarded.split(",", 1)[0].strip()
            if first:
                return first
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"

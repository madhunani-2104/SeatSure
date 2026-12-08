import hashlib
import ipaddress

from fastapi import Request
from redis import Redis
from redis.exceptions import RedisError
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings


def _remote_or_forwarded_ip(request: Request) -> str:
    settings = get_settings()
    if settings.trust_proxy_headers and _peer_is_trusted_proxy(request):
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            first_hop = forwarded_for.split(",", 1)[0].strip()
            if first_hop:
                return first_hop
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return real_ip
    return get_remote_address(request)


def _peer_is_trusted_proxy(request: Request) -> bool:
    settings = get_settings()
    peer = getattr(request.client, "host", None)
    if not peer:
        return False
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return False

    for raw_cidr in settings.trusted_proxy_cidrs.split(","):
        cidr = raw_cidr.strip()
        if not cidr:
            continue
        try:
            if peer_ip in ipaddress.ip_network(cidr, strict=False):
                return True
        except ValueError:
            continue
    return False


def validate_shared_rate_limit_storage() -> None:
    """Fail startup when configured shared Redis storage is unreachable."""
    settings = get_settings()
    uri = settings.rate_limit_storage_uri.strip()
    if not uri.lower().startswith(("redis://", "rediss://")):
        return
    try:
        client = Redis.from_url(uri, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
    except (RedisError, ValueError) as exc:
        raise RuntimeError(
            "Shared Redis rate-limit storage is unavailable"
        ) from exc


def authenticated_or_ip_key(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    scheme, _, credentials = authorization.partition(" ")
    if scheme.lower() == "bearer" and credentials:
        digest = hashlib.sha256(credentials.encode("utf-8")).hexdigest()
        return f"authenticated:{digest}"
    return f"ip:{_remote_or_forwarded_ip(request)}"


def ip_key(request: Request) -> str:
    return f"ip:{_remote_or_forwarded_ip(request)}"


settings = get_settings()
limiter = Limiter(
    key_func=ip_key,
    storage_uri=settings.rate_limit_storage_uri,
    headers_enabled=True,
)

assistant_limiter = Limiter(
    key_func=authenticated_or_ip_key,
    storage_uri=settings.rate_limit_storage_uri,
    headers_enabled=True,
)

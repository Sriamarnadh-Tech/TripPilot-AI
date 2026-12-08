"""Shared async HTTP plumbing: client, bounded retries, per-host rate limiting."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.core.exceptions import ProviderUnavailableError

logger = logging.getLogger(__name__)

_client: Optional[httpx.AsyncClient] = None
_client_loop_id: Optional[int] = None
_rate_locks: dict[tuple[int, str], asyncio.Lock] = {}
_rate_next_slot: dict[str, float] = {}


def get_http_client() -> httpx.AsyncClient:
    """Return the shared async HTTP client for the current event loop.

    A client is cached per event loop: reusing one client across loops (e.g.,
    test portals or multiple workers) raises cross-loop errors, so the cache
    key includes the running loop's identity. In production there is a single
    loop, so exactly one client is created.
    """
    global _client, _client_loop_id
    loop = asyncio.get_running_loop()
    loop_id = id(loop)
    if _client is None or _client.is_closed or _client_loop_id != loop_id:
        settings = get_settings()
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.http_timeout_seconds),
            follow_redirects=True,
        )
        _client_loop_id = loop_id
    return _client


async def close_http_client() -> None:
    """Dispose the shared HTTP client (application shutdown)."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def acquire_rate_slot(provider_key: str, min_interval_seconds: float) -> None:
    """Reserve the next allowed request slot for a provider (polite throttling).

    Public services such as Nominatim and Overpass publish usage policies with
    maximum request rates; this limiter enforces them. Locks are per event loop
    (asyncio primitives are loop-bound).
    """
    if min_interval_seconds <= 0:
        return
    loop_id = id(asyncio.get_running_loop())
    lock = _rate_locks.setdefault((loop_id, provider_key), asyncio.Lock())
    async with lock:
        now = time.monotonic()
        next_slot = _rate_next_slot.get(provider_key, 0.0)
        wait_for = next_slot - now
        if wait_for > 0:
            await asyncio.sleep(min(wait_for, 30.0))
        _rate_next_slot[provider_key] = time.monotonic() + min_interval_seconds


async def request_with_retries(
    method: str,
    url: str,
    *,
    provider_key: str,
    rate_limit_seconds: float,
    headers: Optional[dict[str, str]] = None,
    params: Optional[dict[str, Any]] = None,
    json_body: Optional[Any] = None,
    timeout_seconds: Optional[float] = None,
    valid_statuses: tuple[int, ...] = (200,),
) -> httpx.Response:
    """Perform an HTTP request with rate limiting and bounded retries.

    Retries apply to connection errors, timeouts, 429, and 5xx responses with
    short exponential backoff. Non-retryable failures raise
    :class:`ProviderUnavailableError`.
    """
    settings = get_settings()
    client = get_http_client()
    max_attempts = settings.http_max_retries + 1
    last_error: Optional[str] = None

    for attempt in range(1, max_attempts + 1):
        await acquire_rate_slot(provider_key, rate_limit_seconds)
        try:
            response = await client.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                timeout=timeout_seconds or settings.http_timeout_seconds,
            )
            if response.status_code in valid_statuses:
                return response
            last_error = f"HTTP {response.status_code}"
            if response.status_code == 429 or response.status_code >= 500:
                await asyncio.sleep(min(0.5 * (2 ** (attempt - 1)), 5.0))
                continue
            # 4xx other than 429: provider rejected the request; do not retry.
            raise ProviderUnavailableError(
                provider_key,
                f"{provider_key} rejected the request ({last_error}).",
            )
        except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as exc:
            last_error = f"{type(exc).__name__}"
            if attempt < max_attempts:
                await asyncio.sleep(min(0.5 * (2 ** (attempt - 1)), 5.0))
                continue

    raise ProviderUnavailableError(
        provider_key,
        f"{provider_key} is unavailable after {max_attempts} attempt(s): {last_error}.",
    )

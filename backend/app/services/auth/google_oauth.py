"""Google OAuth authorization-code flow (enabled only when configured)."""

from __future__ import annotations

import logging
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWKClient

from app.core.config import get_settings
from app.core.exceptions import ValidationError

logger = logging.getLogger(__name__)

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"

_jwk_client: Optional[PyJWKClient] = None


def _get_jwk_client() -> PyJWKClient:
    """Return the cached Google JWKS client."""
    global _jwk_client
    if _jwk_client is None:
        _jwk_client = PyJWKClient(GOOGLE_JWKS_URL)
    return _jwk_client


def build_authorization_url(state: str) -> str:
    """Build the Google OAuth consent screen URL."""
    cfg = get_settings()
    if not cfg.oauth_configured:
        raise ValidationError(
            "Google OAuth is not configured. Set GOOGLE_OAUTH_CLIENT_ID, "
            "GOOGLE_OAUTH_CLIENT_SECRET and GOOGLE_OAUTH_REDIRECT_URI."
        )
    params = {
        "client_id": cfg.google_oauth_client_id,
        "redirect_uri": cfg.google_oauth_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


def exchange_code_for_id_token(code: str) -> dict[str, Any]:
    """Exchange an authorization code for a verified Google ID token.

    Returns:
        The decoded ID-token claims (``sub``, ``email``, optionally ``name``).

    Raises:
        ValidationError: the exchange failed or the ID token is invalid.
    """
    cfg = get_settings()
    if not cfg.oauth_configured:
        raise ValidationError("Google OAuth is not configured.")

    try:
        response = httpx.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": cfg.google_oauth_client_id,
                "client_secret": cfg.google_oauth_client_secret,
                "redirect_uri": cfg.google_oauth_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=cfg.http_timeout_seconds,
        )
        response.raise_for_status()
        token_payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Google token exchange failed: %s", exc)
        raise ValidationError("Google token exchange failed.") from exc

    id_token = token_payload.get("id_token")
    if not id_token:
        raise ValidationError("Google did not return an ID token.")

    try:
        signing_key = _get_jwk_client().get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=cfg.google_oauth_client_id,
            options={"require": ["exp", "sub", "email"]},
        )
    except jwt.PyJWTError as exc:
        logger.warning("Google ID-token verification failed: %s", exc)
        raise ValidationError("Google ID-token verification failed.") from exc

    return claims


"""
Security utilities for Trip Pilot AI.

Provides password hashing, password verification, JWT generation,
and JWT validation.

Security-sensitive configuration is supplied through function arguments.
This module does not contain application-specific secret keys,
expiration periods, or signing algorithm defaults.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import (
    HashingError,
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)


def hash_password(
    password: str,
    password_hasher: PasswordHasher,
) -> str:
    """
    Hash a plaintext password using the configured Argon2 hasher.

    Args:
        password: Plaintext password supplied by the user.
        password_hasher: Configured Argon2 PasswordHasher instance.

    Returns:
        str: Securely hashed password.

    Raises:
        ValueError: If the password is empty.
        HashingError: If password hashing fails.
    """

    if not password:
        raise ValueError("Password cannot be empty.")

    return password_hasher.hash(password)


def verify_password(
    password: str,
    hashed_password: str,
    password_hasher: PasswordHasher,
) -> bool:
    """
    Verify a plaintext password against its stored Argon2 hash.

    Args:
        password: Plaintext password supplied during authentication.
        hashed_password: Previously stored Argon2 password hash.
        password_hasher: Configured Argon2 PasswordHasher instance.

    Returns:
        bool: True if the password matches, otherwise False.
    """

    if not password or not hashed_password:
        return False

    try:
        return password_hasher.verify(
            hashed_password,
            password,
        )
    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
    ):
        return False


def create_jwt_token(
    subject: str,
    token_type: str,
    secret_key: str,
    algorithm: str,
    expires_delta: timedelta,
    additional_claims: dict[str, Any] | None = None,
) -> str:
    """
    Generate a signed JWT with an explicit expiration period.

    Args:
        subject: Unique identifier of the token owner.
        token_type: Purpose of the token, such as access or refresh.
        secret_key: Secret used to sign the JWT.
        algorithm: JWT signing algorithm.
        expires_delta: Token validity duration.
        additional_claims: Optional additional JWT claims.

    Returns:
        str: Encoded JWT.

    Raises:
        ValueError: If required token parameters are invalid.
    """

    if not subject.strip():
        raise ValueError("Token subject cannot be empty.")

    if not token_type.strip():
        raise ValueError("Token type cannot be empty.")

    if not secret_key:
        raise ValueError("JWT secret key cannot be empty.")

    if not algorithm.strip():
        raise ValueError("JWT algorithm cannot be empty.")

    if expires_delta.total_seconds() <= 0:
        raise ValueError("Token expiration must be positive.")

    if additional_claims and {
        "sub",
        "type",
        "jti",
        "iat",
        "exp",
    }.intersection(additional_claims):
        raise ValueError(
            "Additional claims cannot override reserved JWT claims."
        )

    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + expires_delta

    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid4()),
        "iat": issued_at,
        "exp": expires_at,
    }

    if additional_claims:
        payload.update(additional_claims)

    return jwt.encode(
        payload,
        secret_key,
        algorithm=algorithm,
    )


def create_access_token(
    subject: str,
    secret_key: str,
    algorithm: str,
    expires_delta: timedelta,
) -> str:
    """
    Generate a JWT access token for an authenticated user.

    Args:
        subject: Unique identifier of the authenticated user.
        secret_key: Secret used to sign the JWT.
        algorithm: JWT signing algorithm.
        expires_delta: Access-token validity duration.

    Returns:
        str: Encoded access token.
    """

    return create_jwt_token(
        subject=subject,
        token_type="access",
        secret_key=secret_key,
        algorithm=algorithm,
        expires_delta=expires_delta,
    )


def create_refresh_token(
    subject: str,
    secret_key: str,
    algorithm: str,
    expires_delta: timedelta,
) -> str:
    """
    Generate a JWT refresh token for an authenticated user.

    Args:
        subject: Unique identifier of the authenticated user.
        secret_key: Secret used to sign the JWT.
        algorithm: JWT signing algorithm.
        expires_delta: Refresh-token validity duration.

    Returns:
        str: Encoded refresh token.
    """

    return create_jwt_token(
        subject=subject,
        token_type="refresh",
        secret_key=secret_key,
        algorithm=algorithm,
        expires_delta=expires_delta,
    )


def decode_jwt_token(
    token: str,
    secret_key: str,
    algorithm: str,
    expected_token_type: str | None = None,
) -> dict[str, Any]:
    """
    Decode and validate a JWT.

    Verifies its signature, expiration, and required claims.
    Optionally verifies that the token has the expected purpose.

    Args:
        token: Encoded JWT supplied by the client.
        secret_key: Secret used to verify the JWT signature.
        algorithm: Expected JWT signing algorithm.
        expected_token_type: Expected token purpose, if applicable.

    Returns:
        dict[str, Any]: Validated JWT claims.

    Raises:
        ValueError: If the token is invalid or its purpose is incorrect.
    """

    if not token:
        raise ValueError("JWT cannot be empty.")

    if not secret_key:
        raise ValueError("JWT secret key cannot be empty.")

    if not algorithm.strip():
        raise ValueError("JWT algorithm cannot be empty.")

    required_claims = [
        "sub",
        "type",
        "jti",
        "iat",
        "exp",
    ]

    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[algorithm],
            options={
                "require": required_claims,
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
            },
        )
    except jwt.InvalidTokenError as exc:
        raise ValueError("Invalid or expired authentication token.") from exc

    if expected_token_type is not None:
        if payload.get("type") != expected_token_type:
            raise ValueError("Incorrect authentication token type.")

    return payload

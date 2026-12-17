"""Autenticación con un token fijo (cabecera Authorization: Bearer <token>)."""
from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, status

from .config import get_settings


def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = get_settings().api_token
    if not expected:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Falta BI_API_TOKEN en la configuración del servidor.",
        )
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token.strip(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token no válido.")

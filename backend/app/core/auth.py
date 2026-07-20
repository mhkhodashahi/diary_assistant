from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from backend.app.core.config import Settings, get_settings


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str | None = None
    claims: dict[str, Any] | None = None


class SupabaseJwtVerifier:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._jwks: dict[str, Any] | None = None

    async def verify(self, token: str) -> CurrentUser:
        try:
            header = jwt.get_unverified_header(token)
            key = await self._find_key(header.get("kid"))
            claims = jwt.decode(
                token,
                key,
                algorithms=[header.get("alg", "RS256")],
                audience=self._settings.supabase_jwt_audience,
                issuer=self._settings.supabase_jwt_issuer,
            )
        except JWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "auth.invalid_token", "message": "Invalid Supabase token."},
            ) from exc

        user_id = claims.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "auth.missing_subject", "message": "Token has no user subject."},
            )

        return CurrentUser(id=user_id, email=claims.get("email"), claims=claims)

    async def _find_key(self, key_id: str | None) -> dict[str, Any]:
        jwks = await self._get_jwks()
        keys = jwks.get("keys", [])
        for key in keys:
            if key.get("kid") == key_id:
                return key
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "auth.unknown_key", "message": "Token signing key is unknown."},
        )

    async def _get_jwks(self) -> dict[str, Any]:
        if self._jwks is None:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(self._settings.supabase_jwks_url)
                response.raise_for_status()
                self._jwks = response.json()
        return self._jwks


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "auth.required", "message": "Authentication is required."},
        )
    verifier = SupabaseJwtVerifier(settings)
    return await verifier.verify(credentials.credentials)

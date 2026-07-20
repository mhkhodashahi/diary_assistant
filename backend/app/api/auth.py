from typing import Any, Protocol

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


class AuthCredentials(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    refresh_token: str


class SignOutRequest(BaseModel):
    access_token: str | None = None


class AuthUser(BaseModel):
    id: str
    email: str | None = None


class AuthSession(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    expires_at: int | None = None
    token_type: str = "bearer"
    user: AuthUser


class AuthClient(Protocol):
    async def sign_in(self, credentials: AuthCredentials) -> AuthSession: ...

    async def sign_up(self, credentials: AuthCredentials) -> AuthSession: ...

    async def refresh(self, refresh_token: str) -> AuthSession: ...

    async def sign_out(self, access_token: str | None) -> None: ...


class SupabaseAuthClient:
    def __init__(self, settings: Settings):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase Auth.")
        if not settings.supabase_publishable_key:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY is required for Supabase Auth.")
        self._auth_url = f"{settings.supabase_url.rstrip('/')}/auth/v1"
        self._headers = {
            "apikey": settings.supabase_publishable_key,
            "Authorization": f"Bearer {settings.supabase_publishable_key}",
            "Content-Type": "application/json",
        }

    async def sign_in(self, credentials: AuthCredentials) -> AuthSession:
        payload = await self._request(
            "POST",
            "/token?grant_type=password",
            {
                "email": credentials.email,
                "password": credentials.password,
            },
        )
        return self._parse_session(payload)

    async def sign_up(self, credentials: AuthCredentials) -> AuthSession:
        payload = await self._request(
            "POST",
            "/signup",
            {
                "email": credentials.email,
                "password": credentials.password,
            },
        )
        return self._parse_session(payload)

    async def refresh(self, refresh_token: str) -> AuthSession:
        payload = await self._request(
            "POST",
            "/token?grant_type=refresh_token",
            {"refresh_token": refresh_token},
        )
        return self._parse_session(payload)

    async def sign_out(self, access_token: str | None) -> None:
        headers = dict(self._headers)
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        await self._request("POST", "/logout", {}, headers=headers, expect_json=False)

    async def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
        expect_json: bool = True,
    ) -> Any:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.request(
                method,
                f"{self._auth_url}{path}",
                json=payload,
                headers=headers or self._headers,
            )
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "auth.supabase_failed",
                    "message": _extract_error_message(response),
                },
            )
        if not expect_json:
            return None
        return response.json()

    def _parse_session(self, payload: dict[str, Any]) -> AuthSession:
        if not payload.get("access_token") or not payload.get("refresh_token"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "auth.session_missing",
                    "message": "Supabase did not return a login session. Check email confirmation settings.",
                },
            )
        user = payload.get("user") or {}
        return AuthSession(
            access_token=payload["access_token"],
            refresh_token=payload["refresh_token"],
            expires_in=payload.get("expires_in", 0),
            expires_at=payload.get("expires_at"),
            token_type=payload.get("token_type", "bearer"),
            user=AuthUser(id=user.get("id", ""), email=user.get("email")),
        )


def _extract_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text or f"Supabase Auth failed with {response.status_code}."
    return str(payload.get("msg") or payload.get("message") or payload)


def get_auth_client(settings: Settings = Depends(get_settings)) -> AuthClient:
    return SupabaseAuthClient(settings)


@router.post("/sign-in", response_model=AuthSession)
async def sign_in(credentials: AuthCredentials, auth_client: AuthClient = Depends(get_auth_client)) -> AuthSession:
    return await auth_client.sign_in(credentials)


@router.post("/sign-up", response_model=AuthSession, status_code=status.HTTP_201_CREATED)
async def sign_up(credentials: AuthCredentials, auth_client: AuthClient = Depends(get_auth_client)) -> AuthSession:
    return await auth_client.sign_up(credentials)


@router.post("/refresh", response_model=AuthSession)
async def refresh_session(payload: RefreshRequest, auth_client: AuthClient = Depends(get_auth_client)) -> AuthSession:
    return await auth_client.refresh(payload.refresh_token)


@router.post("/sign-out", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(
    payload: SignOutRequest,
    request: Request,
    auth_client: AuthClient = Depends(get_auth_client),
) -> None:
    access_token = payload.access_token
    authorization = request.headers.get("authorization")
    if not access_token and authorization and authorization.lower().startswith("bearer "):
        access_token = authorization[7:]
    await auth_client.sign_out(access_token)

from collections.abc import Iterator

from fastapi.testclient import TestClient

from backend.app.api.auth import AuthCredentials, AuthSession, get_auth_client
from backend.app.main import create_app


class FakeAuthClient:
    def __init__(self) -> None:
        self.signed_out_token: str | None = None

    async def sign_in(self, credentials: AuthCredentials) -> AuthSession:
        return _session_for(credentials.email)

    async def sign_up(self, credentials: AuthCredentials) -> AuthSession:
        return _session_for(credentials.email)

    async def refresh(self, refresh_token: str) -> AuthSession:
        assert refresh_token == "refresh-token"
        return _session_for("owner@example.com", access_token="new-access-token")

    async def sign_out(self, access_token: str | None) -> None:
        self.signed_out_token = access_token


def _session_for(email: str, access_token: str = "access-token") -> AuthSession:
    return AuthSession(
        access_token=access_token,
        refresh_token="refresh-token",
        expires_in=3600,
        expires_at=1_800_000_000,
        user={"id": "owner-user", "email": email},
    )


def _client() -> Iterator[tuple[TestClient, FakeAuthClient]]:
    app = create_app()
    auth_client = FakeAuthClient()
    app.dependency_overrides[get_auth_client] = lambda: auth_client
    with TestClient(app) as test_client:
        yield test_client, auth_client
    app.dependency_overrides.clear()


def test_backend_sign_in_returns_supabase_session() -> None:
    for client, _auth_client in _client():
        response = client.post("/api/auth/sign-in", json={"email": "owner@example.com", "password": "secret"})

    assert response.status_code == 200
    assert response.json()["access_token"] == "access-token"
    assert response.json()["user"]["email"] == "owner@example.com"


def test_backend_sign_up_returns_supabase_session() -> None:
    for client, _auth_client in _client():
        response = client.post("/api/auth/sign-up", json={"email": "new@example.com", "password": "secret"})

    assert response.status_code == 201
    assert response.json()["refresh_token"] == "refresh-token"
    assert response.json()["user"]["email"] == "new@example.com"


def test_backend_refresh_returns_new_session() -> None:
    for client, _auth_client in _client():
        response = client.post("/api/auth/refresh", json={"refresh_token": "refresh-token"})

    assert response.status_code == 200
    assert response.json()["access_token"] == "new-access-token"


def test_backend_sign_out_uses_bearer_token() -> None:
    for client, auth_client in _client():
        response = client.post(
            "/api/auth/sign-out",
            json={},
            headers={"Authorization": "Bearer access-token"},
        )

    assert response.status_code == 204
    assert auth_client.signed_out_token == "access-token"

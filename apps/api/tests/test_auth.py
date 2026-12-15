from __future__ import annotations

from httpx import AsyncClient


async def test_login_creates_user_and_returns_real_id(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": "newuser@test.com"})
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["email"] == "newuser@test.com"
    assert data["user"]["role"] == "user"
    user_id = data["user"]["id"]
    assert len(user_id) == 36
    assert user_id.count("-") == 4
    assert data["access_token"]


async def test_login_existing_user_returns_same_id(client: AsyncClient):
    first = await client.post("/auth/login", json={"email": "same@test.com"})
    second = await client.post("/auth/login", json={"email": "same@test.com"})
    assert first.json()["user"]["id"] == second.json()["user"]["id"]


async def test_login_admin_email_gets_admin_role(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": "admin@admin.com"})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"


async def test_login_invalid_email(client: AsyncClient):
    response = await client.post("/auth/login", json={"email": "not-an-email"})
    assert response.status_code == 422


async def test_me_with_valid_token(client: AsyncClient):
    login_response = await client.post("/auth/login", json={"email": "user@test.com"})
    token = login_response.json()["access_token"]
    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "user@test.com"


async def test_me_with_cookie(client: AsyncClient):
    await client.post("/auth/login", json={"email": "user@test.com"})
    response = await client.get("/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == "user@test.com"


async def test_me_without_token(client: AsyncClient):
    response = await client.get("/auth/me")
    assert response.status_code == 401


async def test_me_with_invalid_token(client: AsyncClient):
    response = await client.get("/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert response.status_code == 401


async def test_logout_clears_cookie(client: AsyncClient):
    await client.post("/auth/login", json={"email": "user@test.com"})
    response = await client.post("/auth/logout")
    assert response.status_code == 200
    assert "auth_token" in response.headers["set-cookie"]

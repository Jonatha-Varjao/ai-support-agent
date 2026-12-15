from __future__ import annotations

from httpx import AsyncClient

from tests.helpers import parse_sse


async def test_chat_creates_handoff_and_admin_manages_it(
    client: AsyncClient,
    auth_headers: dict,
    admin_headers: dict,
):
    chat_response = await client.post(
        "/chat",
        json={"content": "quero falar com um atendente"},
        headers=auth_headers,
    )
    assert chat_response.status_code == 200
    tokens, _, _ = parse_sse(chat_response.text)
    assert "Sua solicitação foi registrada" in tokens

    listed = await client.get("/admin/handoffs", headers=admin_headers)
    assert listed.status_code == 200
    data = listed.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["status"] == "open"
    assert item["user_email"] == "user@test.com"

    filtered = await client.get("/admin/handoffs?status=open", headers=admin_headers)
    assert filtered.json()["total"] == 1
    assert (await client.get("/admin/handoffs?status=closed", headers=admin_headers)).json()["total"] == 0

    detail = await client.get(f"/admin/handoffs/{item['id']}", headers=admin_headers)
    assert detail.status_code == 200

    updated = await client.patch(
        f"/admin/handoffs/{item['id']}", json={"status": "contacted"}, headers=admin_headers
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "contacted"

    deleted = await client.delete(f"/admin/handoffs/{item['id']}", headers=admin_headers)
    assert deleted.status_code == 204
    assert (await client.get(f"/admin/handoffs/{item['id']}", headers=admin_headers)).status_code == 404


async def test_non_admin_cannot_access_handoffs(client: AsyncClient, auth_headers: dict):
    response = await client.get("/admin/handoffs", headers=auth_headers)
    assert response.status_code == 403

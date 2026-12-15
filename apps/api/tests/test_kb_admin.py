from __future__ import annotations

from httpx import AsyncClient


async def test_admin_can_create_and_list_kb_entry(client: AsyncClient, admin_headers: dict):
    response = await client.post(
        "/admin/kb",
        json={"category": "faq", "title": "Test entry", "content": "Test content for the KB."},
        headers=admin_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Test entry"
    assert data["category"] == "faq"
    entry_id = data["id"]

    listed = await client.get("/admin/kb", headers=admin_headers)
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == entry_id

    detail = await client.get(f"/admin/kb/{entry_id}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["has_embedding"] is True


async def test_admin_can_filter_kb_by_category(client: AsyncClient, admin_headers: dict):
    for category in ("faq", "product"):
        response = await client.post(
            "/admin/kb",
            json={"category": category, "title": f"{category} entry", "content": "content"},
            headers=admin_headers,
        )
        assert response.status_code == 201
    response = await client.get("/admin/kb?category=faq", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert all(item["category"] == "faq" for item in data["items"])


async def test_admin_can_update_and_delete_kb_entry(client: AsyncClient, admin_headers: dict):
    created = await client.post(
        "/admin/kb",
        json={"category": "faq", "title": "Old", "content": "Old content"},
        headers=admin_headers,
    )
    entry_id = created.json()["id"]

    updated = await client.patch(
        f"/admin/kb/{entry_id}",
        json={"title": "New", "content": "New content"},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "New"
    assert updated.json()["has_embedding"] is False

    detail = await client.get(f"/admin/kb/{entry_id}", headers=admin_headers)
    assert detail.json()["has_embedding"] is True

    deleted = await client.delete(f"/admin/kb/{entry_id}", headers=admin_headers)
    assert deleted.status_code == 204
    missing = await client.get(f"/admin/kb/{entry_id}", headers=admin_headers)
    assert missing.status_code == 404


async def test_non_admin_cannot_manage_kb(client: AsyncClient, auth_headers: dict):
    response = await client.post(
        "/admin/kb",
        json={"category": "faq", "title": "Test", "content": "Test content"},
        headers=auth_headers,
    )
    assert response.status_code == 403
    assert (await client.get("/admin/kb", headers=auth_headers)).status_code == 403

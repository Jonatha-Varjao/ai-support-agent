from __future__ import annotations

from httpx import AsyncClient

from tests.helpers import create_kb_entry, parse_sse

QUESTION = "Qual é o horário de funcionamento?"


async def test_thread_crud_and_isolation(
    client: AsyncClient,
    auth_headers: dict,
    admin_headers: dict,
):
    await create_kb_entry(
        client,
        admin_headers,
        "Horário de funcionamento",
        "Nosso horário de funcionamento é de segunda a sexta, das 9h às 18h.",
    )
    response = await client.post("/chat", json={"content": QUESTION}, headers=auth_headers)
    _, done, _ = parse_sse(response.text)
    thread_id = done["thread_id"]

    others = await client.post("/auth/login", json={"email": "other@test.com"})
    other_headers = {"Authorization": f"Bearer {others.json()['access_token']}"}
    assert (
        await client.get(f"/threads/{thread_id}/messages", headers=other_headers)
    ).status_code == 404

    renamed = await client.patch(
        f"/threads/{thread_id}", json={"title": "Novo título"}, headers=auth_headers
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Novo título"

    messages = await client.get(f"/threads/{thread_id}/messages?limit=1", headers=auth_headers)
    assert messages.status_code == 200
    assert len(messages.json()) == 1

    deleted = await client.delete(f"/threads/{thread_id}", headers=auth_headers)
    assert deleted.status_code == 204
    listed = await client.get("/threads", headers=auth_headers)
    assert thread_id not in [thread["id"] for thread in listed.json()]
    assert (
        await client.get(f"/threads/{thread_id}/messages", headers=auth_headers)
    ).status_code == 404
    assert (
        await client.delete(f"/threads/{thread_id}", headers=auth_headers)
    ).status_code == 404

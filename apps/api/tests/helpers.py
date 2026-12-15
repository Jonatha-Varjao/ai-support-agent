from __future__ import annotations

import json

from httpx import AsyncClient


def parse_sse(text: str) -> tuple[str, dict | None, list[dict]]:
    events: list[dict] = []
    for block in text.strip().split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line.removeprefix("data: ")))
    tokens = "".join(event["content"] for event in events if event["type"] == "token")
    done = next((event for event in events if event["type"] == "done"), None)
    return tokens, done, events


async def create_kb_entry(
    client: AsyncClient,
    admin_headers: dict,
    title: str,
    content: str,
    category: str = "faq",
) -> str:
    response = await client.post(
        "/admin/kb",
        json={"category": category, "title": title, "content": content},
        headers=admin_headers,
    )
    assert response.status_code == 201
    entry_id = response.json()["id"]
    detail = await client.get(f"/admin/kb/{entry_id}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["has_embedding"] is True
    return entry_id

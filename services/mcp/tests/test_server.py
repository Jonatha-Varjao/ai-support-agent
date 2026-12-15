from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastmcp import Client
from mcp_server.server import mcp


class _FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = (
            b"<!doctype html><html><head><title>Fixture</title></head>"
            b"<body><h1>Fixture Page</h1><p>MCP-FIXTURE-MARKER</p></body></html>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


@pytest.fixture(scope="module")
def fixture_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/page"
    finally:
        server.shutdown()
        server.server_close()


def _payload(result) -> dict:
    if result.structured_content:
        return dict(result.structured_content)
    return json.loads(result.content[0].text)


async def test_web_fetch_real_playwright(fixture_url: str):
    async with Client(mcp) as client:
        result = await client.call_tool("web_fetch", {"url": fixture_url})
    payload = _payload(result)
    assert payload["ok"] is True
    assert "MCP-FIXTURE-MARKER" in payload["markdown"]


async def test_web_fetch_returns_error_for_unreachable_url():
    async with Client(mcp) as client:
        result = await client.call_tool("web_fetch", {"url": "http://127.0.0.1:1/unreachable"})
    payload = _payload(result)
    assert payload["ok"] is False
    assert payload["error"]


async def test_tools_are_registered():
    async with Client(mcp) as client:
        tools = await client.list_tools()
    assert {"web_fetch", "web_search"} <= {tool.name for tool in tools}

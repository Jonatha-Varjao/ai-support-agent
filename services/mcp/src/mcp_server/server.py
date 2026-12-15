from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastmcp import Context, FastMCP
from markdownify import markdownify as md
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

CHROMIUM_ARGS = ["--disable-dev-shm-usage", "--no-sandbox"]


@asynccontextmanager
async def lifespan(_: FastMCP):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        try:
            yield {"browser": browser}
        finally:
            await browser.close()


mcp = FastMCP("Mission Tools", lifespan=lifespan)


async def _fetch_page(browser, url: str, timeout_ms: int, settle_seconds: float = 1.0) -> str:
    page = await browser.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        if settle_seconds:
            await asyncio.sleep(settle_seconds)
        return md(await page.content())
    finally:
        await page.close()


@mcp.tool
async def web_fetch(url: str, ctx: Context) -> dict:
    """Fetch a web page and return its main content as Markdown. Timeout: 20s."""
    browser = ctx.lifespan_context.get("browser")
    if browser is None:
        return {"ok": False, "error": "browser not initialized"}
    try:
        text = await _fetch_page(browser, url, timeout_ms=20_000)
        return {"ok": True, "markdown": text[:50_000]}
    except PlaywrightTimeoutError:
        return {"ok": False, "error": "timeout: page took longer than 20s"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool
async def web_search(query: str, ctx: Context, num_results: int = 5) -> dict:
    """Search Google and return top results with content. Timeout: 30s."""
    browser = ctx.lifespan_context.get("browser")
    if browser is None:
        return {"ok": False, "error": "browser not initialized"}
    try:
        search_page = await browser.new_page()
        try:
            search_url = f"https://www.google.com/search?q={query}&tbs=qdr:d"
            await search_page.goto(search_url, wait_until="domcontentloaded", timeout=20_000)
            await asyncio.sleep(2)
            results = await search_page.evaluate("""() => {
                const items = document.querySelectorAll('div.g');
                return Array.from(items).slice(0, 5).map(item => {
                    const titleEl = item.querySelector('h3');
                    const linkEl = item.querySelector('a');
                    const snippetEl = item.querySelector('div[data-sncf], div.VwiC3b');
                    return {
                        title: titleEl?.textContent || '',
                        url: linkEl?.href || '',
                        snippet: snippetEl?.textContent || '',
                    };
                }).filter(r => r.url && r.title);
            }""")
        finally:
            await search_page.close()

        async def fetch_result(item: dict) -> dict:
            try:
                content = await _fetch_page(browser, item["url"], timeout_ms=15_000)
                return {**item, "content": content[:10_000]}
            except Exception:
                return {**item, "content": ""}

        enriched = await asyncio.gather(*[fetch_result(item) for item in results[:num_results]])
        return {"ok": True, "results": list(enriched)}
    except (PlaywrightTimeoutError, TimeoutError):
        return {"ok": False, "error": "timeout: search took longer than 30s"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def create_app():
    """Return the ASGI app for the MCP server."""
    return mcp.http_app()

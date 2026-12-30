from __future__ import annotations

import httpx
import pytest
from mcp.types import CallToolResult, TextContent
from moss_harness.builtin.tools.web_search._registry import load_web_search_tools
from moss_harness.middleware.conversation_mode import ASK_READ_TOOLS


@pytest.fixture(autouse=True)
def clear_search_env(monkeypatch):
    for name in (
        "TAVILY_API_KEY",
        "BRAVE_API_KEY",
        "GOOGLE_API_KEY",
        "GOOGLE_CSE_ID",
        "MOONSHOT_API_KEY",
        "PARALLEL_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


def test_auto_has_no_configured_providers_without_credentials(monkeypatch):
    monkeypatch.setenv("PARALLEL_API_KEY", " ")
    tools = load_web_search_tools("auto")

    assert tools == []
    assert load_web_search_tools(["websearch"]) == []
    assert load_web_search_tools(["exa"]) == []
    assert "exa_search" not in {tool.name for tool in load_web_search_tools("all")}
    assert "websearch" in ASK_READ_TOOLS


def test_auto_prefers_configured_provider_over_anonymous_parallel(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")

    tools = load_web_search_tools("auto")

    assert [tool.name for tool in tools] == ["tavily_search"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response", [httpx.Response(429), httpx.Response(200, json={"id": 1, "result": None})]
)
async def test_public_search_falls_back_to_anonymous_parallel(monkeypatch, response):
    from moss_harness.builtin.tools.web_search import exa, websearch

    client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _request: response)

    async def parallel(objective, search_queries, *, timeout):
        assert objective == "Python docs"
        assert search_queries == ["Python docs"]
        return CallToolResult(content=[TextContent(type="text", text="https://docs.python.org/")])

    monkeypatch.setattr(exa.httpx, "AsyncClient", lambda: client(transport=transport))
    monkeypatch.setattr(websearch, "request_parallel_search", parallel)
    assert await websearch.websearch.ainvoke({"query": "Python docs"}) == "https://docs.python.org/"


def test_auto_includes_parallel_key_alongside_other_configured_providers(monkeypatch):
    monkeypatch.setenv("PARALLEL_API_KEY", "parallel-test-key")
    monkeypatch.setenv("TAVILY_API_KEY", "tavily-test-key")

    assert [tool.name for tool in load_web_search_tools("auto")] == [
        "tavily_search",
        "parallel_search_web_search",
    ]
    assert load_web_search_tools(False) == []

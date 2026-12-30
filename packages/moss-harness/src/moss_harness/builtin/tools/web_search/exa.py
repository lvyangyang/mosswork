"""Web search through Exa's public, rate-limited MCP endpoint."""

from __future__ import annotations

import json

import anyio
import httpx
from mcp.types import CallToolResult, TextContent

EXA_MCP_URL = "https://mcp.exa.ai/mcp?tools=web_search_exa"


async def exa_search(query: str) -> str:
    """Return source links and excerpts from Exa's anonymous endpoint."""
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "web_search_exa", "arguments": {"query": query, "numResults": 5}},
    }
    try:
        with anyio.fail_after(15):
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    EXA_MCP_URL,
                    headers={"Accept": "application/json, text/event-stream"},
                    json=request,
                )
                response.raise_for_status()
        if response.headers.get("content-type", "").startswith("text/event-stream"):
            messages = (
                json.loads(line.removeprefix("data:").strip())
                for line in response.text.splitlines()
                if line.startswith("data:")
            )
            message = next((item for item in messages if isinstance(item, dict) and item.get("id") == 1), {})
        else:
            message = response.json()
        if not isinstance(message, dict) or message.get("id") != 1:
            raise ValueError("missing MCP response")
        if error := message.get("error"):
            return f"Error: Exa search failed: {error}"
        result = CallToolResult.model_validate(message.get("result"))
    except (httpx.HTTPError, TimeoutError, ValueError) as exc:
        return f"Error: Exa search failed: {exc}"

    excerpts = "\n".join(item.text for item in result.content if isinstance(item, TextContent)).strip()
    if result.isError or not excerpts:
        return f"Error: Exa search failed: {excerpts or 'missing search results'}"
    return excerpts

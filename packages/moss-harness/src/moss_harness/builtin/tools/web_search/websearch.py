"""Web search with anonymous Exa and Parallel backends."""

from __future__ import annotations

from langchain_core.tools import tool

from .exa import exa_search
from .parallel import parallel_result_text, request_parallel_search


@tool
async def websearch(query: str) -> str:
    """Search the public web and return source links and excerpts.

    Send public search terms only. Cite relevant source links in the answer.
    """
    exa_result = await exa_search(query)
    if not exa_result.startswith("Error:"):
        return exa_result

    try:
        parallel_result = await request_parallel_search(query, [query], timeout=20)
    except Exception as exc:
        return f"{exa_result}\nError: Parallel search failed: {exc}"

    excerpts = parallel_result_text(parallel_result)
    if parallel_result.isError or not excerpts:
        return f"{exa_result}\nError: Parallel search failed: {excerpts or 'missing search results'}"
    return excerpts

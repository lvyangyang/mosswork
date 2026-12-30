"""Search failures must carry the provider's reason into the admin error log."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from octop.infra.company_runtime.company_tools import company_web_search
from octop.infra.error_diagnostics import ErrorDiagnostics, log_exception
from octop.infra.errors import MossworkError


async def test_text_failure_reason_reaches_error_log(monkeypatch):
    async def ainvoke(_arguments):
        return "Error: quota exceeded for https://search.test/v1?key=secret-value"

    tool = SimpleNamespace(name="fake_search", ainvoke=ainvoke)
    monkeypatch.setattr(
        "moss_harness.builtin.tools.web_search.load_web_search_tools", lambda _mode: [tool]
    )
    with pytest.raises(MossworkError) as raised:
        await company_web_search.ainvoke({"query": "q"})
    assert "fake_search: Error: quota exceeded" in str(raised.value)
    assert raised.value.details == {"reason": "company_web_search_failed"}
    assert "quota" not in str(raised.value.to_envelope(locale="zh"))

    logger = logging.getLogger("tests.company_search")
    diagnostics = ErrorDiagnostics()
    logger.addHandler(diagnostics)
    try:
        log_exception(logger, "search failed", raised.value)
    finally:
        logger.removeHandler(diagnostics)

    text = diagnostics.snapshot()[0]["text"]
    assert "fake_search: Error: quota exceeded" in text
    assert "secret-value" not in text

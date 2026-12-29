"""Launch composition root must tolerate deferred control-plane bind."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from octop.infra.server import MossworkServer


@pytest.mark.asyncio
async def test_deferred_start_exposes_config_for_listen(tmp_mosswork_home: Path) -> None:
    """``mosswork run`` reads bind host/port from config before the DB is bound."""
    srv = MossworkServer(home=tmp_mosswork_home)
    await srv.start()
    try:
        assert srv.services is None
        cfg = srv.services.config if srv.services is not None else srv.config
        assert cfg is not None
        assert isinstance(cfg.port, int)
        assert cfg.bind_host
    finally:
        await srv.stop()


@pytest.mark.asyncio
async def test_web_releases_lease_before_asgi_shutdown_returns(
    tmp_mosswork_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from octop import launch
    from octop.config import MossworkConfig
    from octop.infra.execution import roles

    cfg = MossworkConfig()
    process = SimpleNamespace(
        start=AsyncMock(),
        stop=AsyncMock(),
        config=cfg,
        services=SimpleNamespace(config=cfg, paths=SimpleNamespace(root=tmp_mosswork_home)),
    )
    monkeypatch.setattr(roles, "WebProcess", lambda *args, **kwargs: process)
    monkeypatch.setenv("MOSSWORK_WORKER_URL", "http://worker:8088")

    async def serve(server):
        app = server.config.app
        async with app.router.lifespan_context(app):
            process.stop.assert_not_awaited()
        process.stop.assert_awaited_once()
        assert app.state.runtime_client.is_closed

    monkeypatch.setattr(launch, "_serve", serve)
    await launch.run_foreground(
        host="127.0.0.1",
        port=8088,
        reload=False,
        workers=1,
        log_level="info",
        ssl_certfile=None,
        ssl_keyfile=None,
        role="web",
    )
    process.stop.assert_awaited_once()

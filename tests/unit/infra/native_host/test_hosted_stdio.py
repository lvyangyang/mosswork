"""The dashboard worker must answer on its real stdout, including on Windows."""

import pytest

from octop.infra.db.migrate import run_migrations
from octop.infra.db.pool import SqlitePool
from octop.infra.native_host.hosted import HostedChats
from octop.infra.utils.paths import PathLayout


@pytest.mark.asyncio
async def test_worker_process_completes_handshake(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MOSSWORK_HOME", str(tmp_path))
    db = SqlitePool(PathLayout(tmp_path).db)
    try:
        run_migrations(db)
    finally:
        db.close()

    chats = HostedChats(tmp_path)
    try:
        await chats._connect()
    finally:
        await chats.close()

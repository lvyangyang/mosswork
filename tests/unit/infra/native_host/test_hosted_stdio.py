"""Exercise a cold dashboard turn through the real ACP subprocess."""

import asyncio
from pathlib import Path

import pytest
from aiohttp import web
from langchain_core.messages import HumanMessage

from octop.infra.db.migrate import run_migrations
from octop.infra.db.pool import SqlitePool
from octop.infra.db.repos.agents import AgentRepo
from octop.infra.db.repos.providers import ProviderRepo
from octop.infra.db.repos.threads import ThreadRepo
from octop.infra.db.repos.users import UserRepo
from octop.infra.native_host.hosted import HostedChats
from octop.infra.utils.paths import PathLayout


@pytest.mark.asyncio
async def test_worker_process_streams_first_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MOSSWORK_HOME", str(tmp_path))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")

    async def completions(_request: web.Request) -> web.Response:
        return web.Response(
            content_type="text/event-stream",
            text=(
                'data: {"id":"test","object":"chat.completion.chunk","created":1,'
                '"model":"mock","choices":[{"index":0,"delta":{"content":"OK"},'
                '"finish_reason":null}]}\n\ndata: [DONE]\n\n'
            ),
        )

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        port = runner.addresses[0][1]
        await _assert_first_turn(tmp_path, port)
    finally:
        await runner.cleanup()


async def _assert_first_turn(home: Path, port: int) -> None:
    db = SqlitePool(PathLayout(home).db)
    try:
        run_migrations(db)
        user = UserRepo(db).create(username="test", role="admin")
        agents = AgentRepo(db)
        agent = agents.create(agent_id="main", user_id=user, name="Test", default_model="stub/mock")
        agents.set_state(agent, "running")
        thread = "test-thread"
        ThreadRepo(db).insert(
            thread_id=thread,
            agent_id=agent,
            user_id=user,
            channel_type="dashboard",
            session_key=thread,
            execution_mode="server",
        )
        ProviderRepo(db).create(
            name="stub",
            kind="openai",
            base_url=f"http://127.0.0.1:{port}/v1",
            api_key="test",
            models_json='[{"id":"mock","input":["text"],"input_override":true}]',
        )
    finally:
        db.close()

    chats = HostedChats(home)
    request = {
        "thread_id": thread,
        "agent_id": agent,
        "user": str(user),
        "source": "dashboard/websocket",
        "messages": [HumanMessage(content="Hello")],
    }
    try:
        async with asyncio.timeout(45):
            tokens = [
                frame["content"]
                async for frame in chats.stream(agent, thread, user, request)
                if frame["type"] == "token"
            ]
    finally:
        await chats.close()
    assert "".join(tokens) == "OK"

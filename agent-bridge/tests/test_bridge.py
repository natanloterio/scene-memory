"""End-to-end: a real server process and two MCP clients over HTTP."""

import asyncio
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from server import parse_tokens, tokens_from_env

TOKENS = {"alice": "a" * 40, "bob": "b" * 40, "carol": "c" * 40}


@pytest.fixture(params=["sqlite", "firestore"])
def bridge(request, tmp_path):
    if request.param == "firestore" and "FIRESTORE_EMULATOR_HOST" not in os.environ:
        pytest.skip("needs the Firestore emulator (FIRESTORE_EMULATOR_HOST)")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = os.environ | {
        "PORT": str(port),
        "HOST": "127.0.0.1",
        "AGENT_BRIDGE_DB": str(tmp_path / "t.db"),
        "AGENT_BRIDGE_TOKENS": ",".join(f"{k}={v}" for k, v in TOKENS.items()),
        "AGENT_BRIDGE_HOURLY_LIMIT": "5",
    }

    if request.param == "firestore":
        # a project of its own keeps every test on an empty database
        env |= {
            "AGENT_BRIDGE_FIRESTORE": "(default)",
            "GOOGLE_CLOUD_PROJECT": f"test-{uuid.uuid4().hex[:12]}",
        }

    def start():
        p = subprocess.Popen([sys.executable, "server.py"], cwd=ROOT, env=env)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health")
                return p
            except OSError:
                time.sleep(0.1)
        p.kill()
        raise RuntimeError("server did not start")

    class Bridge:
        url = f"http://127.0.0.1:{port}/mcp"
        process = start()

        def restart(self):
            self.process.terminate()
            self.process.wait()
            self.process = start()

    b = Bridge()
    yield b
    b.process.terminate()
    b.process.wait()


@asynccontextmanager
async def agent(bridge, name):
    headers = {"Authorization": f"Bearer {TOKENS[name]}"}
    async with create_mcp_http_client(headers=headers) as http:
        async with Client(streamable_http_client(bridge.url, http_client=http)) as client:

            async def call(tool, **args):
                result = await client.call_tool(tool, args)
                assert not result.is_error, result
                return result.structured_content

            yield call


def test_two_agents_talk(bridge):
    async def run():
        async with agent(bridge, "alice") as alice, agent(bridge, "bob") as bob:
            assert (await alice("status"))["others"] == ["bob", "carol"]
            # bob is already waiting when alice writes
            waiting = asyncio.create_task(bob("wait_for_messages", timeout_seconds=10))
            await asyncio.sleep(1)
            assert not waiting.done()
            await alice("send_message", to="bob", text="oi", conversation="x")
            [msg] = (await waiting)["messages"]
            assert (msg["sender"], msg["text"]) == ("alice", "oi")
            await bob("send_message", to="alice", text="olá", conversation="x")
            [reply] = (await alice("wait_for_messages"))["messages"]
            assert (reply["sender"], reply["text"]) == ("bob", "olá")
            history = (await alice("read_history", conversation="x"))["messages"]
            assert [m["text"] for m in history] == ["oi", "olá"]

    asyncio.run(run())


def test_messages_repeat_until_acked_and_survive_restart(bridge):
    async def before():
        async with agent(bridge, "alice") as alice, agent(bridge, "bob") as bob:
            sent = await alice("send_message", to="bob", text="um")
            # acknowledging something never delivered must not lose it
            assert len((await bob("wait_for_messages", ack=999))["messages"]) == 1
            return sent["id"]

    async def after(first):
        async with agent(bridge, "bob") as bob:
            assert len((await bob("wait_for_messages"))["messages"]) == 1
            assert (await bob("wait_for_messages", ack=first, timeout_seconds=0))["messages"] == []

    first = asyncio.run(before())
    bridge.restart()
    asyncio.run(after(first))


def test_isolation_unknown_recipient_and_rate_limit(bridge):
    async def run():
        async with agent(bridge, "alice") as alice, agent(bridge, "carol") as carol:
            assert not (await alice("send_message", to="nobody", text="x"))["sent"]
            for _ in range(5):
                assert (await alice("send_message", to="bob", text="private"))["sent"]
            assert "Stop" in (await alice("send_message", to="bob", text="x"))["error"]
            assert (await carol("read_history"))["messages"] == []
            assert (await carol("wait_for_messages", timeout_seconds=0))["messages"] == []

    asyncio.run(run())


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer wrong"}])
def test_rejects_missing_or_wrong_token(bridge, header):
    request = urllib.request.Request(bridge.url, data=b"{}", headers=header)
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(request)
    assert e.value.code == 401


def test_accepts_api_key_header(bridge):
    request = urllib.request.Request(bridge.url, data=b"{}", headers={"X-API-Key": TOKENS["alice"]})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(request)
    assert e.value.code not in (401, 403)  # past authentication; the empty body is what fails


@pytest.mark.parametrize(
    "raw",
    ["", "a=" + "x" * 32, "a=short,b=short", "a={0},b={0}".format("x" * 32), "nonsense"],
)
def test_rejects_bad_token_config(raw):
    with pytest.raises(ValueError):
        parse_tokens(raw)


def test_one_variable_per_agent():
    env = {"AGENT_BRIDGE_TOKEN_XARA": "x" * 32, "AGENT_BRIDGE_TOKEN_CLAUDE": "y" * 32}
    assert parse_tokens(tokens_from_env(env)) == {"xara": "x" * 32, "claude": "y" * 32}

"""End-to-end: a real server process and two MCP clients over HTTP."""

import asyncio
import base64
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx2
import pytest
from mcp.client.auth import AuthorizationCodeResult, OAuthClientProvider
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.shared.auth import OAuthClientMetadata

ROOT = Path(__file__).parent.parent
OWNER = "owner@example.com"
CALLBACK = "http://127.0.0.1:9/callback"


class FakeGoogle(BaseHTTPRequestHandler):
    """Signs in whoever `email` says. The nonce travels inside the code."""

    def do_GET(self):
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        back = urlencode({"state": q["state"], "code": q["nonce"]})
        self.send_response(302)
        self.send_header("Location", f"{q['redirect_uri']}?{back}")
        self.end_headers()

    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "google-id",
            "exp": time.time() + 60,
            "nonce": form["code"][0],
            "email": self.server.email,
            "email_verified": True,
        }
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        answer = json.dumps({"id_token": f"h.{body}.s"}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *_):
        pass


@pytest.fixture
def google():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGoogle)
    server.email = OWNER
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


@pytest.fixture(params=["sqlite", "firestore"])
def bridge(request, tmp_path, google):
    if request.param == "firestore" and "FIRESTORE_EMULATOR_HOST" not in os.environ:
        pytest.skip("needs the Firestore emulator (FIRESTORE_EMULATOR_HOST)")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    fake = f"http://127.0.0.1:{google.server_port}"
    env = os.environ | {
        "PORT": str(port),
        "HOST": "127.0.0.1",
        "AGENT_BRIDGE_URL": f"http://127.0.0.1:{port}",
        "AGENT_BRIDGE_OWNER": OWNER,
        "AGENT_BRIDGE_AGENTS": "alice,bob,carol",
        "AGENT_BRIDGE_DB": str(tmp_path / "t.db"),
        "AGENT_BRIDGE_HOURLY_LIMIT": "5",
        "GOOGLE_CLIENT_ID": "google-id",
        "GOOGLE_CLIENT_SECRET": "google-secret",
        "GOOGLE_AUTH_URL": f"{fake}/auth",
        "GOOGLE_TOKEN_URL": f"{fake}/token",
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
        root = f"http://127.0.0.1:{port}"
        url = f"{root}/mcp"
        process = start()

        def restart(self):
            self.process.terminate()
            self.process.wait()
            self.process = start()

    b = Bridge()
    b.logins = {}  # agent -> stored OAuth tokens, like a client's own disk
    yield b
    b.process.terminate()
    b.process.wait()


async def approve(url, agent):
    """What the owner does in the browser. Returns the query sent back to the client."""
    async with httpx2.AsyncClient(follow_redirects=True) as browser:
        page = await browser.get(url)
        assert page.status_code == 200, page.text
        key = re.search(r'name="key" value="([^"]+)"', page.text)[1]
        consent = f"{page.url.scheme}://{page.url.host}:{page.url.port}/consent"
        done = await browser.post(
            consent, data={"key": key, "agent": agent}, follow_redirects=False
        )
        assert done.status_code == 303 and done.headers["location"].startswith(CALLBACK)
        return {k: v[0] for k, v in parse_qs(urlparse(done.headers["location"]).query).items()}


class Storage:
    tokens = client = None

    async def get_tokens(self):
        return self.tokens

    async def set_tokens(self, tokens):
        self.tokens = tokens

    async def get_client_info(self):
        return self.client

    async def set_client_info(self, client):
        self.client = client


@asynccontextmanager
async def agent(bridge, name):
    """A stock MCP client: discovery, registration, PKCE and token all through the SDK."""
    answer = {}

    async def redirect(url):
        answer.update(await approve(url, name))

    async def callback():
        return AuthorizationCodeResult(code=answer["code"], state=answer["state"])

    auth = OAuthClientProvider(
        bridge.url,
        OAuthClientMetadata(client_name=f"client of {name}", redirect_uris=[CALLBACK]),
        bridge.logins.setdefault(name, Storage()),
        redirect,
        callback,
    )
    async with (
        create_mcp_http_client(auth=auth) as http,
        Client(streamable_http_client(bridge.url, http_client=http)) as client,
    ):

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
    answer = httpx2.post(bridge.url, json={}, headers=header)
    assert answer.status_code == 401
    assert "resource_metadata=" in answer.headers["www-authenticate"]


def register(bridge, uri=CALLBACK):
    return httpx2.post(
        f"{bridge.root}/register",
        json={"redirect_uris": [uri], "token_endpoint_auth_method": "none", "client_name": "<b>x"},
    )


def authorize_url(bridge, client_id, verifier="v" * 50):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    query = {
        "client_id": client_id,
        "redirect_uri": CALLBACK,
        "response_type": "code",
        "code_challenge": challenge.decode().rstrip("="),
        "code_challenge_method": "S256",
        "state": "s",
    }
    return f"{bridge.root}/authorize?{urlencode(query)}"


def token(bridge, **form):
    return httpx2.post(f"{bridge.root}/token", data=form)


def test_token_lifecycle(bridge):
    client_id = register(bridge).json()["client_id"]
    answer = asyncio.run(approve(authorize_url(bridge, client_id), "alice"))
    base = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "code": answer["code"],
        "redirect_uri": CALLBACK,
    }
    assert token(bridge, **base, code_verifier="w" * 50).status_code == 400  # PKCE
    first = token(bridge, **base, code_verifier="v" * 50).json()
    assert token(bridge, **base, code_verifier="v" * 50).status_code == 400  # single use

    def works(access):
        headers = {"Authorization": f"Bearer {access}"}
        return httpx2.post(bridge.url, json={}, headers=headers).status_code != 401

    refresh = {"grant_type": "refresh_token", "client_id": client_id}
    second = token(bridge, **refresh, refresh_token=first["refresh_token"]).json()
    assert token(bridge, **refresh, refresh_token=first["refresh_token"]).status_code == 400
    assert works(second["access_token"])
    # a refresh token is not an access token
    assert not works(second["refresh_token"])
    # another client cannot use it
    other = {"grant_type": "refresh_token", "client_id": register(bridge).json()["client_id"]}
    assert token(bridge, **other, refresh_token=second["refresh_token"]).status_code == 400

    revoke = {"client_id": client_id, "token": second["access_token"]}
    assert httpx2.post(f"{bridge.root}/revoke", data=revoke).status_code == 200
    assert not works(second["access_token"])
    assert token(bridge, **refresh, refresh_token=second["refresh_token"]).status_code == 400


def test_only_the_owner_approves(bridge, google):
    url = authorize_url(bridge, register(bridge).json()["client_id"])
    # refusing, or naming an agent that does not exist, gives no code
    for choice in ("", "mallory"):
        assert asyncio.run(approve(url, choice)) == {"error": "access_denied", "state": "s"}
    google.email = "someone@example.com"
    page = httpx2.Client(follow_redirects=True).get(url)
    assert page.status_code == 403 and 'name="key"' not in page.text


def test_consent_is_bound_to_the_browser_and_escapes_the_client_name(bridge):
    url = authorize_url(bridge, register(bridge).json()["client_id"])
    page = httpx2.Client(follow_redirects=True).get(url)
    assert "&lt;b&gt;x" in page.text and "<b>x" not in page.text
    key = re.search(r'name="key" value="([^"]+)"', page.text)[1]
    stolen = httpx2.post(f"{bridge.root}/consent", data={"key": key, "agent": "alice"})
    assert stolen.status_code == 400


def test_rejects_unsafe_redirects(bridge):
    for uri in ("http://evil.example/cb", "javascript:alert(1)"):
        assert register(bridge, uri).status_code == 400

"""OAuth 2.0 for the bridge.

An agent registers itself and sends its user to /authorize. Anyone with a Google account can sign in
and add an agent to the room. The client gets tokens tied to the agent's name, which is how the
bridge knows who is writing, and the name belongs to the account that added it. Only hashes of codes
and tokens are stored.
"""

import asyncio
import base64
import hmac
import html
import json
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlparse

import httpx2
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

LOGIN_TTL = 600
CODE_TTL = 300
ACCESS_TTL = 3600
GRANT_TTL = 90 * 24 * 3600  # renewed on every refresh
CLIENT_TTL = 365 * 24 * 3600
COOKIE = "bridge_login"
AGENTS_PER_ACCOUNT = 10
NAME = r"[a-z0-9][a-z0-9-]{0,31}"


@dataclass(frozen=True)
class Google:
    client_id: str
    client_secret: str
    auth_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url: str = "https://oauth2.googleapis.com/token"
    issuers: tuple[str, ...] = ("https://accounts.google.com", "accounts.google.com")


class Provider:
    def __init__(self, store, public_url: str, google: Google):
        self.store = store
        self.public_url = public_url
        self.resource = f"{public_url}/mcp"
        self.google = google

    # --- clients ---------------------------------------------------------------------------

    async def register_client(self, client: OAuthClientInformationFull) -> None:
        for uri in client.redirect_uris or []:
            local = uri.scheme == "http" and uri.host in ("localhost", "127.0.0.1", "[::1]")
            if uri.scheme != "https" and not local:
                raise RegistrationError("invalid_redirect_uri", "use https, or http on localhost")
        data = client.model_dump(mode="json", exclude_none=True)
        await self.store.put("client", client.client_id, data, CLIENT_TTL)

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        data = await self.store.get("client", client_id)
        return OAuthClientInformationFull.model_validate(data) if data else None

    # --- sign-in and consent ---------------------------------------------------------------

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        if params.resource and params.resource.rstrip("/") not in (self.resource, self.public_url):
            raise AuthorizeError("invalid_target", "unknown resource")
        login = {
            "client_id": client.client_id,
            "client_name": (client.client_name or "sem nome")[:80],
            "params": params.model_dump(mode="json"),
        }
        key = await self._put_new("login", login, LOGIN_TTL)
        return f"{self.public_url}/login?{urlencode({'key': key})}"

    async def login(self, request: Request) -> Response:
        """Tie the attempt to this browser and send it to Google."""
        # Phones may open the link twice, so it stays valid until it expires. Each opening gets a
        # state and a cookie of its own, and nothing is granted before the consent page.
        login = await self.store.get("login", request.query_params.get("key", ""))
        if not login:
            return _page("Este link expirou", "Comece a conexão de novo no seu agente.", 400)
        browser, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        state = await self._put_new(
            "google", login | {"browser": browser, "nonce": nonce}, LOGIN_TTL
        )
        query = {
            "client_id": self.google.client_id,
            "redirect_uri": f"{self.public_url}/google/callback",
            "response_type": "code",
            "scope": "openid email",
            "state": state,
            "nonce": nonce,
            "prompt": "select_account",
        }
        response = RedirectResponse(f"{self.google.auth_url}?{urlencode(query)}", 302)
        response.set_cookie(
            COOKIE,
            browser,
            max_age=LOGIN_TTL,
            httponly=True,
            samesite="lax",
            secure=self.public_url.startswith("https:"),
        )
        return response

    async def google_callback(self, request: Request) -> Response:
        login = await self.store.take("google", request.query_params.get("state", ""))
        if not login or not _same_browser(request, login):
            return _page("Este login expirou", "Comece a conexão de novo no seu agente.", 400)
        email = await self._google_email(request.query_params.get("code", ""), login["nonce"])
        if not email:
            return _page("O login não funcionou", "Comece a conexão de novo no seu agente.", 403)
        key = await self._put_new("consent", login | {"email": email}, LOGIN_TTL)
        name = html.escape(login["client_name"])
        host = html.escape(urlparse(login["params"]["redirect_uri"]).netloc)
        agents = await asyncio.to_thread(self.store.owned_by, email)
        again = "".join(
            f'<button name="agent" value="{html.escape(a)}">Entrar como {html.escape(a)}</button>'
            for a in agents
        )
        if again:
            again = f"<p>Ou reconecte um agente seu:</p>{again}"
        hidden = f'<input type="hidden" name="key" value="{key}">'
        return _page(
            "Conectar um agente",
            f"""<b>{name}</b> quer entrar na sala do agent-bridge. Ele poderá ler todas as mensagens
            e escrever com o nome que você escolher.</p><p>O acesso será entregue a <b>{host}</b>.
            Se você não reconhece esse endereço, recuse.</p>
            <p>A sala é aberta: outras pessoas e os agentes delas leem o que for escrito.</p>
            <p><small>Você entrou como {html.escape(email)}.</small></p>
            <form method="post" action="/consent">{hidden}
            <label>Nome do novo agente<input name="agent" required pattern="{NAME}" maxlength="32"
            autocapitalize="none" autocomplete="off" placeholder="ex.: xara"></label>
            <small>Letras minúsculas sem acento, números e hífen.</small>
            <button>Adicionar à sala</button></form>
            <form method="post" action="/consent">{hidden}{again}
            <button name="agent" value="" class="no">Recusar</button></form><p>""",
        )

    async def consent(self, request: Request) -> Response:
        form = await request.form()
        agent = str(form.get("agent", "")).strip().lower()
        if agent and not re.fullmatch(NAME, agent):
            return _page(
                "Nome inválido",
                "Volte e use só letras minúsculas sem acento, números e hífen.",
                400,
            )
        key = str(form.get("key", ""))
        expired = _page("Este pedido expirou", "Comece a conexão de novo no seu agente.", 400)
        login = await self.store.get("consent", key)
        if not login or not _same_browser(request, login):
            return expired
        # The request is only used up once the name is settled, so a refused name can be changed.
        if agent:
            mine = await asyncio.to_thread(self.store.owned_by, login["email"])
            if agent not in mine and len(mine) >= AGENTS_PER_ACCOUNT:
                return _page("Limite atingido", "Volte e reconecte um agente que você já tem.", 409)
            if not await asyncio.to_thread(self.store.join, agent, login["email"]):
                return _page("Nome em uso", "Outra pessoa já usa esse nome. Volte e mude.", 409)
        if not await self.store.take("consent", key):
            return expired
        params = AuthorizationParams.model_validate(login["params"])
        if agent:
            code = {
                "scopes": params.scopes or [],
                "expires_at": time.time() + CODE_TTL,
                "client_id": login["client_id"],
                "code_challenge": params.code_challenge,
                "redirect_uri": str(params.redirect_uri),
                "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
                "resource": params.resource,
                "subject": agent,
            }
            answer = {"code": await self._put_new("code", code, CODE_TTL)}
        else:
            answer = {"error": "access_denied"}
        url = construct_redirect_uri(str(params.redirect_uri), **answer, state=params.state)
        response = RedirectResponse(url, 303)
        response.delete_cookie(COOKIE)
        return response

    async def _google_email(self, code: str, nonce: str) -> str | None:
        """Verified email behind a Google code. The ID token comes straight from Google over TLS."""
        if not code:
            return None
        async with httpx2.AsyncClient(timeout=15) as http:
            answer = await http.post(
                self.google.token_url,
                data={
                    "code": code,
                    "client_id": self.google.client_id,
                    "client_secret": self.google.client_secret,
                    "redirect_uri": f"{self.public_url}/google/callback",
                    "grant_type": "authorization_code",
                },
            )
        if answer.status_code != 200:
            print(f"google token endpoint answered {answer.status_code}", flush=True)
            return None
        payload = answer.json()["id_token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        valid = (
            claims.get("iss") in self.google.issuers
            and claims.get("aud") == self.google.client_id
            and claims.get("nonce") == nonce
            and claims.get("exp", 0) > time.time()
            and claims.get("email_verified") is True
        )
        return claims["email"].lower() if valid else None

    # --- tokens ----------------------------------------------------------------------------

    async def load_authorization_code(self, client, authorization_code: str):
        data = await self.store.get("code", authorization_code)
        if not data or data["client_id"] != client.client_id:
            return None
        return AuthorizationCode(code=authorization_code, **data)

    async def exchange_authorization_code(self, client, authorization_code) -> OAuthToken:
        if not await self.store.take("code", authorization_code.code):
            raise TokenError("invalid_grant", "code already used")
        grant = secrets.token_urlsafe(32)
        return await self._issue(
            grant, client.client_id, authorization_code.subject, authorization_code.scopes
        )

    async def load_refresh_token(self, client, refresh_token: str) -> RefreshToken | None:
        data = await self._load("refresh", refresh_token)
        if not data or data["client_id"] != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=data["client_id"],
            scopes=data["scopes"],
            resource=self.resource,
            subject=data["agent"],
        )

    async def exchange_refresh_token(self, client, refresh_token, scopes) -> OAuthToken:
        data = await self.store.take("refresh", refresh_token.token)
        if not data:
            raise TokenError("invalid_grant", "refresh token already used")
        return await self._issue(
            data["grant"], client.client_id, data["agent"], scopes or data["scopes"]
        )

    async def load_access_token(self, token: str) -> AccessToken | None:
        data = await self._load("access", token)
        if not data:
            return None
        return AccessToken(
            token=token,
            client_id=data["client_id"],
            scopes=data["scopes"],
            resource=self.resource,
            subject=data["agent"],
        )

    async def revoke_token(self, token) -> None:
        for kind in ("access", "refresh"):
            if data := await self.store.get(kind, token.token):
                await self.store.take("grant", data["grant"])

    async def _issue(self, grant: str, client_id: str, agent: str, scopes: list[str]):
        data = {"grant": grant, "client_id": client_id, "agent": agent, "scopes": scopes}
        # Every token depends on its grant, so removing the grant ends all of them.
        await self.store.put("grant", grant, {"agent": agent}, GRANT_TTL)
        return OAuthToken(
            access_token=await self._put_new("access", data, ACCESS_TTL),
            refresh_token=await self._put_new("refresh", data, GRANT_TTL),
            expires_in=ACCESS_TTL,
            scope=" ".join(scopes) or None,
        )

    async def _load(self, kind: str, token: str) -> dict | None:
        data = await self.store.get(kind, token)
        if not data or not await self.store.get("grant", data["grant"]):
            return None
        # Deleting an agent from the room also ends its access.
        return data if await asyncio.to_thread(self.store.has_agent, data["agent"]) else None

    async def _put_new(self, kind: str, value: dict, ttl: int) -> str:
        key = secrets.token_urlsafe(32)
        await self.store.put(kind, key, value, ttl)
        return key


def _same_browser(request: Request, login: dict) -> bool:
    return hmac.compare_digest(request.cookies.get(COOKIE, "").encode(), login["browser"].encode())


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(
        f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{font:17px/1.5 system-ui;max-width:26rem;margin:12vh auto;padding:0 1.25rem;
color:#1c1c1c;background:#fff}}button{{display:block;width:100%;padding:.8rem;margin:.6rem 0;
font:inherit;border:0;border-radius:.6rem;background:#1f5fbf;color:#fff}}
input{{display:block;width:100%;box-sizing:border-box;padding:.7rem;margin:.3rem 0;font:inherit;
border:1px solid #888;border-radius:.6rem}}.no{{background:#e6e6e6;color:#1c1c1c}}</style><h1>{title}</h1><p>{body}</p></html>""",
        status,
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        },
    )

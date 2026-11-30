"""Заглушка OIDC: discovery, authorize (выбор тестового пользователя), token с PKCE, userinfo, jwks, logout.

Запуск: uvicorn oidc_mock.app:app. Переменные: OIDC_MOCK_ISSUER (адрес, видимый браузеру),
OIDC_MOCK_ALLOWED_ORIGINS (через запятую, для CORS консоли).
"""

import html
import os
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse

from oidc_mock.tokens import DEMO_USERS, TokenIssuer, pkce_matches

ISSUER = os.environ.get("OIDC_MOCK_ISSUER", "http://localhost:8090")
issuer = TokenIssuer(ISSUER)


@dataclass(frozen=True)
class PendingCode:
    """Выданный, но ещё не обменянный код авторизации."""

    client_id: str
    redirect_uri: str
    code_challenge: str
    nonce: str | None
    username: str


CODES: dict[str, PendingCode] = {}

app = FastAPI(title="OIDC mock")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin for origin in os.environ.get("OIDC_MOCK_ALLOWED_ORIGINS", "").split(",") if origin],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Заглушка жива."""
    return {"status": "ok"}


@app.get("/.well-known/openid-configuration")
async def discovery() -> dict[str, object]:
    """Документ discovery OIDC."""
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "userinfo_endpoint": f"{ISSUER}/userinfo",
        "jwks_uri": f"{ISSUER}/jwks",
        "end_session_endpoint": f"{ISSUER}/logout",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "code_challenge_methods_supported": ["S256"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "scopes_supported": ["openid", "profile"],
        "token_endpoint_auth_methods_supported": ["none"],
    }


@app.get("/jwks")
async def jwks() -> dict[str, object]:
    """Публичные ключи подписи."""
    return issuer.jwks()


@app.get("/authorize", response_class=HTMLResponse)
async def authorize(request: Request) -> str:
    """Страница выбора тестового пользователя вместо ввода пароля."""
    params = dict(request.query_params)
    if params.get("response_type") != "code" or params.get("code_challenge_method") != "S256":
        raise HTTPException(status_code=400, detail="нужен response_type=code и PKCE S256")
    links = "".join(
        f'<li><a data-user="{name}" href="/authorize/approve?{html.escape(urlencode({**params, "user": name}))}">'
        f"{html.escape(user.name)} — роль {html.escape(', '.join(user.roles))}</a></li>"
        for name, user in DEMO_USERS.items()
    )
    return f"<!doctype html><meta charset=utf-8><title>OIDC mock</title><h1>Вход (заглушка SSO)</h1><ul>{links}</ul>"


@app.get("/authorize/approve")
async def approve(request: Request) -> RedirectResponse:
    """Выдаёт код авторизации выбранному пользователю и возвращает браузер в консоль."""
    params = dict(request.query_params)
    if params.get("user") not in DEMO_USERS:
        raise HTTPException(status_code=400, detail="неизвестный пользователь")
    code = uuid4().hex
    CODES[code] = PendingCode(
        params["client_id"], params["redirect_uri"], params["code_challenge"], params.get("nonce"), params["user"]
    )
    query = urlencode({"code": code, "state": params.get("state", "")})
    return RedirectResponse(f"{params['redirect_uri']}?{query}", status_code=302)


@app.post("/token")
async def token(request: Request) -> dict[str, object]:
    """Обмен кода на токены с проверкой PKCE и redirect_uri."""
    form = {key: values[0] for key, values in parse_qs((await request.body()).decode()).items()}
    pending = CODES.pop(form.get("code", ""), None)
    if pending is None or form.get("grant_type") != "authorization_code":
        raise HTTPException(status_code=400, detail="invalid_grant")
    if form.get("redirect_uri") != pending.redirect_uri or form.get("client_id") != pending.client_id:
        raise HTTPException(status_code=400, detail="invalid_grant")
    if not pkce_matches(form.get("code_verifier", ""), pending.code_challenge):
        raise HTTPException(status_code=400, detail="invalid_grant")
    return issuer.issue(DEMO_USERS[pending.username], pending.client_id, pending.nonce)


@app.get("/userinfo")
async def userinfo(request: Request) -> dict[str, object]:
    """Данные пользователя по access_token."""
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="нужен Bearer-токен")
    claims = issuer.decode(authorization.removeprefix("Bearer "))
    return {key: claims[key] for key in ("sub", "name", "preferred_username", "roles")}


@app.get("/logout")
async def logout(post_logout_redirect_uri: str = "/") -> RedirectResponse:
    """Выход: просто возвращаем браузер обратно."""
    return RedirectResponse(post_logout_redirect_uri, status_code=302)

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

ROLE_HINTS = {
    "viewer": "Только смотрит алерты",
    "operator": "Закрывает алерты и повторяет уведомления",
    "admin": "Видит и настраивает все разделы",
    "auditor": "Видит настройки и журналы, ничего не меняет",
}

# Страница в стиле консоли (frontend/src/index.css), но без общих файлов: заглушка живёт отдельно.
LOGIN_PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Тестовый вход — Alert Hub</title>
<style>
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
  font: 14px/20px "Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif;
  background: light-dark(#f5f6f8, #11171e); color: light-dark(#1b2430, #e3e8ed); }
main { width: 100%; max-width: 420px; padding: 24px; border-radius: 8px;
  border: 1px solid light-dark(#dfe3e8, #2a3541); background: light-dark(#ffffff, #19212a); }
h1 { margin: 0 0 4px; font-size: 20px; line-height: 28px; font-weight: 600; }
p, span { color: light-dark(#5a6675, #98a5b3); }
p { margin: 0 0 16px; }
ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
a { display: block; padding: 10px 12px; border-radius: 6px; color: inherit; text-decoration: none;
  border: 1px solid light-dark(#c4ccd4, #3a4856); }
a:hover { background: light-dark(#f1f3f5, #202a34); }
a:focus-visible { outline: 2px solid light-dark(#0e6a8a, #5bb8d6); outline-offset: 2px; }
b, span { display: block; }
b { font-weight: 600; }
</style>
</head>
<body>
<main>
<h1>Тестовый вход</h1>
<p>Выберите, под кем открыть консоль, пароль не нужен. Эта страница есть только на тестовом стенде:
в рабочей версии здесь будет обычный корпоративный вход.</p>
<ul>{users}</ul>
</main>
</body>
</html>"""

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
    users = "".join(
        f'<li><a data-user="{name}" href="/authorize/approve?{html.escape(urlencode({**params, "user": name}))}">'
        f"<b>{html.escape(user.name)}</b><span>{html.escape(ROLE_HINTS[name])}</span></a></li>"
        for name, user in DEMO_USERS.items()
    )
    return LOGIN_PAGE.replace("{users}", users)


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

"""Ключ подписи и выпуск JWT (RS256) для заглушки OIDC."""

import base64
import hashlib
import time
from dataclasses import dataclass
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

KEY_ID = "oidc-mock-key"
TOKEN_TTL_SEC = 3600


@dataclass(frozen=True)
class DemoUser:
    """Тестовый пользователь консоли с ролью из AGENTS 4, п. 21."""

    username: str
    name: str
    roles: tuple[str, ...]


DEMO_USERS: dict[str, DemoUser] = {
    "viewer": DemoUser("viewer", "Наблюдатель (тест)", ("viewer",)),
    "operator": DemoUser("operator", "Оператор (тест)", ("operator",)),
    "admin": DemoUser("admin", "Администратор (тест)", ("admin",)),
    "auditor": DemoUser("auditor", "Аудитор (тест)", ("auditor",)),
}


class TokenIssuer:
    """Генерирует RSA-ключ при старте и подписывает им id_token и access_token."""

    def __init__(self, issuer: str) -> None:
        self.issuer = issuer
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self) -> dict[str, object]:
        """Публичный ключ в формате JWKS."""
        public_jwk = RSAAlgorithm.to_jwk(self._private_key.public_key(), as_dict=True)
        return {"keys": [{**public_jwk, "kid": KEY_ID, "use": "sig", "alg": "RS256"}]}

    def issue(self, user: DemoUser, client_id: str, nonce: str | None) -> dict[str, object]:
        """Ответ token endpoint с id_token и access_token."""
        now = int(time.time())
        claims: dict[str, object] = {
            "iss": self.issuer,
            "sub": user.username,
            "aud": client_id,
            "iat": now,
            "exp": now + TOKEN_TTL_SEC,
            "name": user.name,
            "preferred_username": user.username,
            "roles": list(user.roles),
        }
        id_claims = {**claims, "nonce": nonce} if nonce else claims
        headers = {"kid": KEY_ID}
        return {
            "access_token": jwt.encode({**claims, "jti": str(uuid4())}, self._private_key, "RS256", headers),
            "id_token": jwt.encode(id_claims, self._private_key, "RS256", headers),
            "token_type": "Bearer",
            "expires_in": TOKEN_TTL_SEC,
            "scope": "openid profile",
        }

    def decode(self, token: str) -> dict[str, object]:
        """Проверяет подпись access_token (для userinfo)."""
        decoded: dict[str, object] = jwt.decode(
            token, self._private_key.public_key(), algorithms=["RS256"], options={"verify_aud": False}
        )
        return decoded


def pkce_matches(code_verifier: str, code_challenge: str) -> bool:
    """Проверка PKCE S256: base64url(sha256(verifier)) == challenge."""
    digest = hashlib.sha256(code_verifier.encode()).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return expected == code_challenge

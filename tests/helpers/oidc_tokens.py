"""Тестовый IdP: RSA-ключ, JWKS через httpx.MockTransport и выпуск токенов консоли (AGENTS 1; 4, п. 21)."""

import json
import time
from dataclasses import dataclass, field

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from alert_hub.adapters.security.jwks_cache import JwksCache
from alert_hub.adapters.security.oidc_verifier import OidcExpectations, OidcTokenVerifier

ISSUER, AUDIENCE, KEY_ID = "https://sso.example.test", "alerthub-console", "key-1"
JWKS_URL = f"{ISSUER}/jwks"


def _private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class TestIdp:
    """Подписывает токены и отдаёт JWKS; jwks_requests — сколько раз API ходил за ключами."""

    __test__ = False
    private_key: rsa.RSAPrivateKey = field(default_factory=_private_key)
    jwks_requests: int = 0

    def token(self, *roles: str, **overrides: object) -> str:
        """access_token пользователя с ролями; overrides меняют claims (exp, aud, iss, kid в заголовке)."""
        now = int(time.time())
        claims: dict[str, object] = {"iss": ISSUER, "aud": AUDIENCE, "sub": "user-1", "iat": now, "exp": now + 600}
        claims["roles"] = list(roles)
        kid = str(overrides.pop("kid", KEY_ID))
        claims.update(overrides)
        return jwt.encode(claims, self.private_key, "RS256", {"kid": kid})

    def verifier(self, refresh_min_interval_sec: float = 60.0) -> OidcTokenVerifier:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self._jwks))
        keys = JwksCache(http, JWKS_URL, refresh_min_interval_sec)
        return OidcTokenVerifier(keys, OidcExpectations(ISSUER, AUDIENCE))

    def _jwks(self, _request: httpx.Request) -> httpx.Response:
        self.jwks_requests += 1
        public = json.loads(RSAAlgorithm.to_jwk(self.private_key.public_key()))
        return httpx.Response(200, json={"keys": [{**public, "kid": KEY_ID, "use": "sig", "alg": "RS256"}]})

"""Настройки доступа к API: вход консоли по OIDC (AGENTS 1; 4, п. 21; NFR-9)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class OidcSettings:
    """Корпоративный SSO для консоли.

    issuer — адрес IdP, как он записан в токенах (видимый браузеру); jwks_url — откуда API читает ключи подписи
    (внутри Docker это другой адрес, чем у браузера); audience — client_id консоли.
    """

    issuer: str
    audience: str
    jwks_url: str
    roles_claim: str = "roles"
    timeout_sec: float = 3.0

    @classmethod
    def from_environment(cls) -> "OidcSettings | None":
        """ALERTHUB_OIDC_ISSUER не задан — вход консоли выключен (None), работают только ключи API."""
        issuer = os.environ.get("ALERTHUB_OIDC_ISSUER", "").strip()
        if not issuer:
            return None
        return cls(
            issuer=issuer,
            audience=os.environ.get("ALERTHUB_OIDC_AUDIENCE", "alerthub-console"),
            jwks_url=os.environ.get("ALERTHUB_OIDC_JWKS_URL", f"{issuer.rstrip('/')}/jwks"),
            roles_claim=os.environ.get("ALERTHUB_OIDC_ROLES_CLAIM", "roles"),
            timeout_sec=float(os.environ.get("ALERTHUB_OIDC_TIMEOUT_SEC", "3")),
        )

"""Настройки доступа к API: вход консоли по OIDC (AGENTS 1; 4, п. 21; NFR-9)."""

import base64
import os
from dataclasses import dataclass

AES_KEY_BYTES = 32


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


@dataclass(frozen=True, slots=True)
class WebhookSettings:
    """Ключи шифрования секретов webhooks и режим разработки (AGENTS 3, п. 8; 4, п. 24; 9.4).

    keys — версия → ключ AES-256 (32 байта); новый ключ — новая версия, старые остаются для расшифровки.
    allow_private_networks — только для локального стенда: разрешает адреса приватных сетей (SSRF-защита выключена).
    """

    keys: dict[int, bytes]
    allow_private_networks: bool = False
    timeout_sec: float = 5.0

    @classmethod
    def from_environment(cls) -> "WebhookSettings | None":
        """ALERTHUB_WEBHOOK_KEYS = «1:<base64>,2:<base64>». Не задано — webhooks выключены (None)."""
        raw = os.environ.get("ALERTHUB_WEBHOOK_KEYS", "").strip()
        if not raw:
            return None
        keys = {}
        for item in raw.split(","):
            version, _, encoded = item.strip().partition(":")
            keys[int(version)] = base64.b64decode(encoded)
        if any(len(key) != AES_KEY_BYTES for key in keys.values()):
            raise ValueError("ALERTHUB_WEBHOOK_KEYS: каждый ключ — 32 байта в base64")
        allow_private = os.environ.get("ALERTHUB_WEBHOOK_ALLOW_PRIVATE_NETWORKS", "").lower() == "true"
        return cls(keys, allow_private, float(os.environ.get("ALERTHUB_WEBHOOK_TIMEOUT_SEC", "5")))

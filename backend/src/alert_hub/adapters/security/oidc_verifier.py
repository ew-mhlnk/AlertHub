"""Проверка access_token корпоративного SSO (OIDC) для входа в консоль (AGENTS 1; 4, п. 21; 9.4).

Проверяются подпись (только RS256: алгоритм не берётся из токена, иначе возможна подмена на none/HS256),
издатель, получатель и срок действия. Роли — из claim, имя которого задаётся настройкой.
"""

from dataclasses import dataclass

import jwt

from alert_hub.adapters.security.jwks_cache import JwksCache
from alert_hub.application.ports.console_tokens import ConsoleUser, InvalidConsoleTokenError
from alert_hub.domain.identity.console_roles import roles_from_claim

ALLOWED_ALGORITHMS = ["RS256"]
CLOCK_SKEW_SEC = 30
"""Допуск расхождения часов с IdP (NTP обязателен, AGENTS 1, но секунды расхождения бывают)."""


@dataclass(frozen=True, slots=True)
class OidcExpectations:
    """Чего ждём от токена: издатель, получатель (client_id консоли) и claim с ролями."""

    issuer: str
    audience: str
    roles_claim: str = "roles"


class OidcTokenVerifier:
    """Реализация ConsoleTokenVerifier."""

    def __init__(self, keys: JwksCache, expectations: OidcExpectations) -> None:
        self._keys = keys
        self._expectations = expectations

    async def verify(self, token: str) -> ConsoleUser:
        """Пользователь из токена; любая ошибка проверки — InvalidConsoleTokenError."""
        try:
            kid = jwt.get_unverified_header(token).get("kid")
        except jwt.PyJWTError as error:
            raise InvalidConsoleTokenError("Токен повреждён") from error
        if not isinstance(kid, str):
            raise InvalidConsoleTokenError("В токене нет kid")
        signing_key = await self._keys.key_for(kid)
        claims = self._decode(token, signing_key.key)
        name = claims.get("name") or claims.get("preferred_username")
        roles = roles_from_claim(claims.get(self._expectations.roles_claim))
        return ConsoleUser(subject=str(claims["sub"]), roles=roles, name=None if name is None else str(name))

    def _decode(self, token: str, key: object) -> dict[str, object]:
        try:
            claims: dict[str, object] = jwt.decode(
                token,
                key,  # type: ignore[arg-type]  # PyJWK.key — ключ cryptography, тип в PyJWT объявлен как Any.
                algorithms=ALLOWED_ALGORITHMS,
                audience=self._expectations.audience,
                issuer=self._expectations.issuer,
                leeway=CLOCK_SKEW_SEC,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as error:
            raise InvalidConsoleTokenError(type(error).__name__) from error
        return claims

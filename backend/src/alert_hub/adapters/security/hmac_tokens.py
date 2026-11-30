"""HMAC-SHA256 секретов: токены ссылок, ключи API, табельные номера (ТЗ 6.2; AGENTS 3, п. 8; 4, п. 17; 9.4).

HMAC с ключом из хранилища секретов, а не голый SHA-256: по утёкшей таблице нельзя перебрать
табельные номера (их мало) или проверить угаданный токен без ключа.
"""

import hashlib
import hmac
import secrets

from alert_hub.application.ports.tokens import IssuedToken

TOKEN_BYTES = 32
"""256 бит случайности (AGENTS 4, п. 17)."""


class HmacTokenHasher:
    """Реализация TokenHasher."""

    def __init__(self, key: str) -> None:
        self._key = key.encode()

    def issue(self) -> IssuedToken:
        """Новый токен для ссылки: в URL-безопасной кодировке, 43 символа."""
        token = secrets.token_urlsafe(TOKEN_BYTES)
        return IssuedToken(token=token, token_hash=self.hash(token))

    def hash(self, secret: str) -> str:
        """Шестнадцатеричный HMAC-SHA256."""
        return hmac.new(self._key, secret.encode(), hashlib.sha256).hexdigest()

"""Порт секретных токенов: одноразовые ссылки, ключи API, хэш табельного номера (ТЗ 6.2; AGENTS 3, п. 8; 9.4)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class IssuedToken:
    """Новый токен: token уходит получателю один раз, в БД сохраняется только token_hash."""

    token: str
    token_hash: str


class TokenHasher(Protocol):
    """HMAC-хэширование секретов ключом из хранилища секретов (NFR-9)."""

    def issue(self) -> IssuedToken:
        """Новый случайный токен (256 бит) и его хэш (AGENTS 4, п. 17)."""
        ...

    def hash(self, secret: str) -> str:
        """Хэш токена, ключа API или табельного номера для поиска в БД."""
        ...

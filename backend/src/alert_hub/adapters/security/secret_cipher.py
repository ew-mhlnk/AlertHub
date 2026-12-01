"""AES-GCM для секретов webhooks: секрет нужен в исходном виде для HMAC, поэтому не хэш (D-3; AGENTS 3, п. 8).

Шифротекст = 12 байт nonce + данные с тегом. Ротация: новый ключ — новая версия, старые остаются для расшифровки.
"""

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from alert_hub.application.ports.webhooks import EncryptedSecret

NONCE_BYTES = 12
ASSOCIATED_DATA = b"alerthub:webhook-secret"


class UnknownKeyVersionError(Exception):
    """Секрет зашифрован ключом, которого нет в настройках."""


class AesGcmSecretCipher:
    """Реализация SecretCipher. Шифрует самым новым ключом."""

    def __init__(self, keys: dict[int, bytes]) -> None:
        self._keys = {version: AESGCM(key) for version, key in keys.items()}
        self._current = max(keys)

    def encrypt(self, secret: str) -> EncryptedSecret:
        """Шифрует текущим ключом со случайным nonce."""
        nonce = os.urandom(NONCE_BYTES)
        sealed = self._keys[self._current].encrypt(nonce, secret.encode(), ASSOCIATED_DATA)
        return EncryptedSecret(nonce + sealed, self._current)

    def decrypt(self, secret: EncryptedSecret) -> str:
        """Расшифровывает ключом версии секрета; подмена шифротекста — исключение cryptography."""
        cipher = self._keys.get(secret.key_version)
        if cipher is None:
            raise UnknownKeyVersionError(f"Нет ключа шифрования версии {secret.key_version}")
        nonce, sealed = secret.ciphertext[:NONCE_BYTES], secret.ciphertext[NONCE_BYTES:]
        return cipher.decrypt(nonce, sealed, ASSOCIATED_DATA).decode()

"""Тестовая БД: адреса под разными ролями и запуск alembic."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
TEST_DATABASE = "alerthub_test"


@dataclass(frozen=True)
class MigratedDatabase:
    """Адреса тестовой БД под разными ролями."""

    admin_url: str
    owner_url: str
    app_url: str

    def migrations_env(self) -> dict[str, str]:
        """Окружение для запуска alembic под ролью-владельцем."""
        return {
            **os.environ,
            "ALERTHUB_MIGRATIONS_DATABASE_URL": self.owner_url.replace("postgresql://", "postgresql+asyncpg://"),
        }


def with_credentials(admin_url: str, user: str, password: str) -> str:
    parts = urlsplit(admin_url)
    host = f"{parts.hostname}:{parts.port or 5432}"
    return urlunsplit((parts.scheme, f"{user}:{password}@{host}", f"/{TEST_DATABASE}", "", ""))


def run_alembic(database: MigratedDatabase, *arguments: str) -> None:
    """Запускает alembic как отдельный процесс — так же, как сервис migrate в Docker Compose."""
    subprocess.run(["alembic", *arguments], cwd=BACKEND_DIR, env=database.migrations_env(), check=True)

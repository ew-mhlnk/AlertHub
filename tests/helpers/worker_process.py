"""Реплика воркера приёма данных в отдельном процессе — для нагрузочного теста (AGENTS 4, п. 30).

Реплики в одном процессе с тестом делили бы одно ядро и один event loop, а в production каждая реплика —
свой процесс. Запуск: python -m helpers.worker_process <app_url> <rabbitmq_url> <pft_url>; останов — SIGTERM.
"""

import asyncio
import signal
import sys

from helpers.database import MigratedDatabase
from helpers.ingestion_stack import build_test_worker

UNUSED_URL = "http://127.0.0.1:9"
"""Документы TmsBridge в нагрузке не запрашиваются."""


async def _run(app_url: str, rabbitmq_url: str, pft_url: str) -> None:
    stop = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
    database = MigratedDatabase(admin_url="", owner_url="", app_url=app_url)
    await build_test_worker(database, rabbitmq_url, pft_url, UNUSED_URL).run(stop)


if __name__ == "__main__":
    asyncio.run(_run(*sys.argv[1:4]))

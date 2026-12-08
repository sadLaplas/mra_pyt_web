"""Проверка SSE с HTTP-сервером и отдельным процессом работника."""

import asyncio
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from src.async_client import AsyncHTTPClient
from src.http_server import create_server


class EventTest(unittest.TestCase):
    """Проверить асинхронный клиент на реальной очереди."""

    def test_sse(self):
        """Получить Output по SSE и проверить журнал отдельного процесса."""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "queue.sqlite"
            root = Path(__file__).resolve().parents[1]
            with create_server(
                ("127.0.0.1", 0), path, backend="sqlite", worker_queue=True,
            ) as server:
                thread = Thread(target=server.serve_forever)
                thread.start()
                try:
                    self.check_worker(server, path, root)
                finally:
                    server.shutdown()
                    thread.join()
                    server.task_pool.shutdown()

    def check_worker(self, server, path, root):
        """Запустить отдельный worker и дождаться двух исходов через SSE."""
        import os

        with subprocess.Popen(
            (sys.executable, "-m", "src.worker", "--database", str(path),
             "--config", str(root / "work3.toml")),
            cwd=path.parent, env={**os.environ, "PYTHONPATH": str(root)},
        ) as worker:
            try:
                host, port = server.server_address
                asyncio.run(self.check_client(f"http://{host}:{port}"))
            finally:
                worker.terminate()
                worker.wait(timeout=5)
        journal = path.with_name("journal.log").read_text(encoding="utf-8")
        for stage in ("executing", "ok", "exception"):
            self.assertIn(f"stage={stage}", journal)

    async def check_client(self, address):
        """Сверить результат успешного и ошибочного задания."""
        async with AsyncHTTPClient(base_url=address, trust_env=False) as api:
            response = await api.post(
                "/private/api/user/make", json=(1, 0, "web"),
                headers={"Accept-Language": "en"},
            )
            response.raise_for_status()
            valid = (1, 0, '{"code":"9638507"}', 1, "new", 0)
            output = await api.execute(valid, wait_seconds=10)
            self.assertEqual(output[3], "ok")
            self.assertTrue(output[2])
            invalid = (2, 0, '{"code":"bad"}', 1, "new", 0)
            output = await api.execute(invalid, wait_seconds=10)
            self.assertEqual(output[3], "exception")
            self.assertTrue(output[4])

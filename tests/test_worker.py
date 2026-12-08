"""Проверка очереди SQLite с реальным CLI генерации."""

from base64 import b64decode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.http_server import create_server, dispatch
from src.sqlite_store import connect_store
from src.worker import execute_task, take_task


class WorkerTest(unittest.TestCase):
    """Проверить сохранение задач и работу процесса очереди."""

    def test_queue(self):
        """Обработать три PNG и ошибку, включая восстановление executing."""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "queue.sqlite"
            with create_server(
                ("127.0.0.1", 0), path, backend="sqlite", worker_queue=True,
            ) as server:
                self.addCleanup(server.task_pool.shutdown)
                self.check_tasks(server, path)

    def check_tasks(self, server, path):
        """Сверить стадии, порядок обработки и содержимое Output."""
        prefix = "/private/api/"
        dispatch(server, "POST", prefix + "user/make", [1, 0, "web"])
        codes = ("1234567", "9638507", "5512345", "bad")
        for key, code in enumerate(codes, start=1):
            body = [key, 0, json.dumps({"code": code}), 1, "new", 0]
            row = dispatch(server, "POST", prefix + "message/make", body)
            self.assertEqual(row[4], "waiting")
        self.assertEqual(server.read_data()["output"], [])
        engine = connect_store(path)
        self.addCleanup(engine.dispose)
        first = take_task(engine, path)
        self.assertEqual(take_task(engine, path), first)
        for key in range(1, len(codes) + 1):
            task = take_task(engine, path)
            self.assertEqual(task[0], key)
            execute_task(engine, path, task)
        self.assertIsNone(take_task(engine, path))
        outputs = server.read_data()["output"]
        self.assertEqual([row[3] for row in outputs], ["ok"] * 3 + [
            "exception",
        ])
        for row in outputs[:-1]:
            self.assertTrue(b64decode(row[2]).startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(outputs[-1][4])

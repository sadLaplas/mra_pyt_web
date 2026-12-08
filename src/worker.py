"""Отдельный процесс для последовательной обработки очереди SQLite."""

from argparse import ArgumentParser
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
import logging
from pathlib import Path
from subprocess import CalledProcessError, SubprocessError
import sys
from time import sleep, time
import tomllib

from sqlalchemy import select
from sqlalchemy.orm import Session

from .sqlite_store import Message, Output, connect_store
from .task_runner import run_task


PENDING = ("waiting", "executing")
TERMINAL = ("ok", "exception")
LOGGER = logging.getLogger(__name__)


@contextmanager
def database_lock(path, suffix=".lock", flags=LOCK_EX):
    """Согласовать операции процессов над одним файлом SQLite."""
    lock_path = Path(str(Path(path).resolve()) + suffix)
    with lock_path.open("a") as stream:
        flock(stream, flags)
        yield


def take_task(engine, path):
    """Найти ожидающую или прерванную задачу и сохранить executing."""
    with database_lock(path), Session(engine) as session, session.begin():
        query = select(Message).where(Message.stage.in_(PENDING))
        task = session.scalar(query.order_by(Message.enqueued, Message.key))
        if task is None:
            return None
        task.stage = "executing"
        return task.key, task.data


def finish_task(engine, path, key, result):
    """Сохранить Output и конечную стадию Message одной транзакцией."""
    stage, response, error = result
    with database_lock(path), Session(engine) as session, session.begin():
        task = session.get(Message, key)
        task.stage = stage
        session.add(Output(
            timestamp=int(time()), response=response, stage=stage,
            error=error, message=key, cache_hit=0,
        ))


def execute_task(engine, path, task):
    """Запустить CLI после фиксации executing и записать исход в журнал."""
    key, payload = task
    LOGGER.info("message=%s stage=executing", key)
    try:
        response = run_task((sys.executable, "-m", "src.ean8"), payload)
        result = ("ok", response, "")
    except CalledProcessError as error:
        result = ("exception", "", (error.stderr or str(error)).strip())
    except (OSError, ValueError, SubprocessError) as error:
        result = ("exception", "", str(error))
    finish_task(engine, path, key, result)
    LOGGER.info("message=%s stage=%s error=%r", key, result[0], result[2])


def run_worker(path, interval):
    """Обрабатывать задачи по одной и ждать N секунд при пустой очереди."""
    with database_lock(path, ".worker.lock", LOCK_EX | LOCK_NB):
        with database_lock(path):
            engine = connect_store(path)
        try:
            while True:
                task = take_task(engine, path)
                if task is None:
                    LOGGER.debug("queue empty, sleep=%s", interval)
                    sleep(interval)
                else:
                    execute_task(engine, path, task)
        finally:
            engine.dispose()


def main():
    """Прочитать интервал опроса из TOML и запустить процесс очереди."""
    parser = ArgumentParser(description="SQLite queue worker")
    parser.add_argument("--database", default="work3.sqlite")
    parser.add_argument("--config", type=Path, default=Path("work3.toml"))
    args = parser.parse_args()
    with args.config.open("rb") as stream:
        interval = tomllib.load(stream)["worker"]["poll_interval"]
    if not 0 < interval < float("inf"):
        parser.error("poll_interval must be finite and positive")
    logging.basicConfig(
        filename="journal.log", encoding="utf-8", level=logging.DEBUG,
        format="%(asctime)s %(process)d %(levelname)s %(message)s",
    )
    try:
        run_worker(args.database, interval)
    except BlockingIOError:
        parser.exit(1, "A worker already uses this database\n")
    except KeyboardInterrupt:
        LOGGER.info("Worker stopped")


if __name__ == "__main__":
    main()

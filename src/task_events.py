"""Поток Server-Sent Events для состояния вычислительного задания."""

from http import HTTPStatus
import json
import re
from time import sleep

from .worker import TERMINAL


EVENT_PATH = re.compile(r"/private/api/message/events/(-?[0-9]+)")
EVENT_INTERVAL = 0.25


def task_state(server, key):
    """Вернуть согласованный снимок стадии и результата задания."""
    with server.store_lock():
        data = server.read_data()
    message = next((row for row in data["message"] if row[0] == key), None)
    if message is None:
        return {"stage": "missing", "output": None}
    output = next((row for row in data["output"] if row[5] == key), None)
    return {"stage": message[4], "output": output}


def stream_events(handler, key):
    """Передавать изменения и завершить поток при конечной стадии."""
    state = task_state(handler.server, key)
    if state["stage"] == "missing":
        handler.send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown task"})
        return
    handler.close_connection = True
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("Connection", "close")
    handler.end_headers()
    previous = None
    try:
        while True:
            frame = ": keepalive\n\n"
            if state != previous:
                frame = "event: status\ndata: " + json.dumps(state) + "\n\n"
            handler.wfile.write(frame.encode("utf-8"))
            handler.wfile.flush()
            if state["stage"] in (*TERMINAL, "missing"):
                return
            previous = state
            sleep(EVENT_INTERVAL)
            state = task_state(handler.server, key)
    except (BrokenPipeError, ConnectionResetError):
        return

"""Асинхронный HTTP-клиент очереди с подпиской на SSE."""

from asyncio import timeout

from httpx import AsyncClient
from httpx_sse import aconnect_sse

from .worker import TERMINAL


class AsyncHTTPClient(AsyncClient):
    """Создавать задания и получать Output по потоку серверных событий."""

    async def execute(self, record, wait_seconds=120):
        """Создать Message, дождаться конечной стадии и вернуть Output."""
        headers = {"Accept-Language": "en"}
        async with timeout(wait_seconds):
            response = await self.post(
                "/private/api/message/make", json=record, headers=headers,
            )
            response.raise_for_status()
            key = response.json()[0]
            return await self.wait_for_output(key, headers)

    async def wait_for_output(self, key, headers):
        """Читать SSE до результата либо сообщить о прерывании потока."""
        path = f"/private/api/message/events/{key}"
        async with aconnect_sse(
            self, "GET", path, headers=headers, timeout=None,
        ) as events:
            events.response.raise_for_status()
            async for event in events.aiter_sse():
                state = event.json()
                if state["stage"] in TERMINAL:
                    return state["output"]
                if state["stage"] == "missing":
                    raise LookupError(f"Task {key} was deleted")
        raise RuntimeError(f"SSE closed before task {key} finished")

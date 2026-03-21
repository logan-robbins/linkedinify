"""Ephemeral WebSocket connection to a Chrome tab via CDP.

Stealth design: connections are short-lived to minimize the window where
CDP detection signals (Runtime.enable side effects) are observable.
Use as a context manager: ``async with CDPConnection(url) as conn:``
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import websockets
from websockets.asyncio.client import ClientConnection

log = logging.getLogger(__name__)


class CDPConnection:
    """Manages an ephemeral CDP WebSocket connection to a single Chrome tab.

    Designed for short-lived connect → act → disconnect cycles to reduce
    CDP detection surface.  Use as an async context manager::

        async with CDPConnection(ws_url) as conn:
            await conn.send("Page.reload")
            html = await conn.send("DOM.getDocument")
    """

    def __init__(self, ws_url: str, reconnect_max_attempts: int = 5) -> None:
        self._ws_url = ws_url
        self._ws: ClientConnection | None = None
        self._msg_id = 0
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._reconnect_max = reconnect_max_attempts
        self._listener_task: asyncio.Task[None] | None = None
        self._runtime_enabled = False

    # -- context manager (preferred) -----------------------------------------

    async def __aenter__(self) -> CDPConnection:
        await self.connect()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    # -- lifecycle -----------------------------------------------------------

    async def connect(self) -> None:
        self._ws = await websockets.connect(self._ws_url, max_size=64 * 1024 * 1024)
        self._runtime_enabled = False
        self._listener_task = asyncio.create_task(self._listen())
        log.info("CDP connected to %s", self._ws_url)

    async def close(self) -> None:
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        if self._ws:
            await self._ws.close()
            self._ws = None
        self._runtime_enabled = False
        log.info("CDP connection closed")

    async def reconnect(self) -> None:
        """Reconnect with exponential backoff."""
        for attempt in range(1, self._reconnect_max + 1):
            delay = min(2**attempt, 30)
            log.warning("Reconnect attempt %d/%d in %ds", attempt, self._reconnect_max, delay)
            await asyncio.sleep(delay)
            try:
                await self.connect()
                return
            except Exception:
                log.exception("Reconnect attempt %d failed", attempt)
        raise ConnectionError(f"Failed to reconnect after {self._reconnect_max} attempts")

    # -- send / receive ------------------------------------------------------

    async def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send a CDP command and wait for its result."""
        if not self._ws:
            raise ConnectionError("Not connected")

        self._msg_id += 1
        msg_id = self._msg_id
        msg = {"id": msg_id, "method": method}
        if params:
            msg["params"] = params

        future: asyncio.Future[dict[str, Any]] = asyncio.get_event_loop().create_future()
        self._pending[msg_id] = future

        try:
            await self._ws.send(json.dumps(msg))
        except websockets.ConnectionClosed:
            self._pending.pop(msg_id, None)
            await self.reconnect()
            return await self.send(method, params)

        try:
            return await asyncio.wait_for(future, timeout=30)
        except asyncio.TimeoutError:
            self._pending.pop(msg_id, None)
            raise TimeoutError(f"CDP command {method} timed out")

    async def _listen(self) -> None:
        """Background task: read messages and resolve pending futures."""
        assert self._ws is not None
        try:
            async for raw in self._ws:
                data = json.loads(raw)
                msg_id = data.get("id")
                if msg_id and msg_id in self._pending:
                    fut = self._pending.pop(msg_id)
                    if "error" in data:
                        fut.set_exception(
                            RuntimeError(f"CDP error: {data['error'].get('message', data['error'])}")
                        )
                    else:
                        fut.set_result(data.get("result", {}))
        except websockets.ConnectionClosed:
            log.warning("WebSocket closed, will reconnect on next command")
            self._ws = None
        except asyncio.CancelledError:
            return

    # -- convenience ---------------------------------------------------------

    async def evaluate(self, expression: str) -> Any:
        """Execute JavaScript in the page context and return the value.

        WARNING: This triggers Runtime.enable (a CDP detection signal).
        Prefer DOM.* commands via ``get_document()``, ``query_selector()``,
        ``get_outer_html()`` when possible.  Use ``evaluate()`` only for
        complex logic that cannot be expressed with DOM commands.
        """
        if not self._runtime_enabled:
            await self.send("Runtime.enable")
            self._runtime_enabled = True
            log.debug("Runtime.enable sent (detection surface increased)")

        result = await self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
            },
        )
        if "exceptionDetails" in result:
            raise RuntimeError(f"JS error: {result['exceptionDetails']}")
        return result.get("result", {}).get("value")

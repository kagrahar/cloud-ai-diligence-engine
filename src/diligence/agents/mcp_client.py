"""Synchronous MCP client used by the agents (R3).

The agent graph runs synchronously; MCP sessions are asynchronous. This client keeps one
ClientSession open on a background event loop and submits tool calls to it. Two transports, both
speaking the MCP protocol end to end:

- stdio: the server runs as a separate process (`python -m diligence.infrastructure.mcp_evidence_server`);
- memory: the server runs in this process over in-memory streams (faster; used by most tests).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import sys
import threading
from typing import Any, AsyncIterator, Callable

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

SessionFactory = Callable[[], Any]


class MCPToolError(RuntimeError):
    """The MCP server returned an error result for a tool call."""


class MCPClient:
    def __init__(self, factory: SessionFactory, transport: str, timeout_seconds: float = 120) -> None:
        self._factory = factory
        self.transport = transport
        self.timeout_seconds = timeout_seconds
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, name=f"mcp-{transport}", daemon=True)
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._session: ClientSession | None = None
        self._closing: asyncio.Event | None = None
        self.tool_names: tuple[str, ...] = ()
        self.calls = 0

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._main())

    async def _main(self) -> None:
        self._closing = asyncio.Event()
        try:
            async with self._factory() as session:
                self._session = session
                listed = await session.list_tools()
                self.tool_names = tuple(tool.name for tool in listed.tools)
                self._ready.set()
                await self._closing.wait()
        except BaseException as error:  # surfaced to the caller of start()/call()
            self._error = error
            self._ready.set()

    def start(self) -> "MCPClient":
        self._thread.start()
        if not self._ready.wait(self.timeout_seconds):
            raise TimeoutError(f"MCP {self.transport} session did not start within {self.timeout_seconds} s")
        if self._error is not None:
            raise RuntimeError(f"MCP {self.transport} session failed to start: {self._error!r}") from self._error
        return self

    def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._session is None:
            raise RuntimeError("MCP session is not open")
        future = asyncio.run_coroutine_threadsafe(self._session.call_tool(tool, arguments), self._loop)
        result = future.result(self.timeout_seconds)
        self.calls += 1
        text = "".join(getattr(item, "text", "") for item in result.content)
        if result.isError:
            raise MCPToolError(text or f"MCP tool {tool} failed")
        payload = result.structuredContent
        if payload is None:
            payload = json.loads(text)
        if set(payload) == {"result"} and isinstance(payload["result"], dict):
            payload = payload["result"]
        return payload

    def close(self) -> None:
        if self._closing is not None and self._thread.is_alive():
            self._loop.call_soon_threadsafe(self._closing.set)
            self._thread.join(self.timeout_seconds)

    def __enter__(self) -> "MCPClient":
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.close()

    @classmethod
    def in_memory(cls, server: Any) -> "MCPClient":
        from mcp.shared.memory import create_connected_server_and_client_session

        return cls(lambda: create_connected_server_and_client_session(server), "memory")

    @classmethod
    def stdio(cls, *, case_id: str, db_path: str | Path, corpus_path: str | Path,
              timeout_seconds: float = 180) -> "MCPClient":
        env = dict(os.environ)
        source = str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = source + os.pathsep + env.get("PYTHONPATH", "")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "diligence.infrastructure.mcp_evidence_server", "--case-id", case_id,
                  "--db", str(db_path), "--corpus", str(corpus_path)],
            env=env,
        )

        @asynccontextmanager
        async def factory() -> AsyncIterator[ClientSession]:
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session

        return cls(factory, "stdio", timeout_seconds)

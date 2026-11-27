"""Zero-dependency HTTP/1.1 ASGI server using h11 + asyncio (fallback when uvicorn is absent)."""

from __future__ import annotations

import asyncio
from typing import Any

import h11


async def _handle_connection(app: Any, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    conn = h11.Connection(h11.SERVER)
    try:
        while True:
            event = conn.next_event()
            if event is h11.NEED_DATA:
                data = await reader.read(65536)
                if not data:
                    break
                conn.receive_data(data)
                continue

            if isinstance(event, h11.Request):
                body_chunks: list[bytes] = []
                while True:
                    ev = conn.next_event()
                    if ev is h11.NEED_DATA:
                        more = await reader.read(65536)
                        if not more:
                            break
                        conn.receive_data(more)
                    elif isinstance(ev, h11.Data):
                        body_chunks.append(bytes(ev.data))
                    elif isinstance(ev, h11.EndOfMessage):
                        break

                raw_target = event.target.decode("ascii")
                path, _, query = raw_target.partition("?")
                headers = [(k.lower(), v) for k, v in event.headers]
                scope = {
                    "type": "http",
                    "asgi": {"version": "3.0"},
                    "http_version": event.http_version.decode("ascii"),
                    "method": event.method.decode("ascii"),
                    "scheme": "http",
                    "path": path,
                    "raw_path": path.encode("ascii"),
                    "query_string": query.encode("ascii"),
                    "headers": headers,
                    "client": writer.get_extra_info("peername"),
                    "server": writer.get_extra_info("sockname"),
                }

                raw_body = b"".join(body_chunks)
                body_sent = False

                async def receive(payload: bytes = raw_body) -> dict[str, Any]:
                    nonlocal body_sent
                    if not body_sent:
                        body_sent = True
                        return {"type": "http.request", "body": payload, "more_body": False}
                    return {"type": "http.disconnect"}

                async def send(message: dict[str, Any]) -> None:
                    if message["type"] == "http.response.start":
                        resp = h11.Response(status_code=message["status"], headers=message.get("headers", []))
                        writer.write(conn.send(resp))
                    elif message["type"] == "http.response.body":
                        chunk = message.get("body", b"")
                        if chunk:
                            writer.write(conn.send(h11.Data(data=chunk)))
                        if not message.get("more_body", False):
                            writer.write(conn.send(h11.EndOfMessage()))
                            await writer.drain()

                await app(scope, receive, send)
                if conn.our_state is h11.DONE and conn.their_state is h11.DONE:
                    conn.start_next_cycle()
                else:
                    break
            elif isinstance(event, h11.ConnectionClosed):
                break
    finally:
        writer.close()


async def serve_asgi(app: Any, host: str = "127.0.0.1", port: int = 8000) -> None:
    """Serve an ASGI 3.0 application until cancelled."""
    server = await asyncio.start_server(lambda r, w: _handle_connection(app, r, w), host, port)
    async with server:
        await server.serve_forever()

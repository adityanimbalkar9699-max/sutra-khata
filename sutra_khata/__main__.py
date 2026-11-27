"""CLI launcher for SutraKhata Voice Munshi (`python -m sutra_khata`)."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util

from sutra_khata.app import app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SutraKhata Voice Munshi server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if importlib.util.find_spec("uvicorn") is not None:
        import uvicorn  # type: ignore[import-not-found]

        uvicorn.run(app, host=args.host, port=args.port)
    else:
        from sutra_khata.asgi_runner import serve_asgi

        print(f"SutraKhata running at http://{args.host}:{args.port} (built-in h11 ASGI server)")
        asyncio.run(serve_asgi(app, host=args.host, port=args.port))


if __name__ == "__main__":
    main()

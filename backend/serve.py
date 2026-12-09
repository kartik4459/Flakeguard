"""Start the single-user loopback API from the repository root."""
import argparse

import uvicorn

from .app.config import load_settings


def main():
    parser = argparse.ArgumentParser(description="Serve FlakeGuard on IPv4 loopback.")
    parser.add_argument("--port", type=int, default=8000)
    port = parser.parse_args().port
    if not 1 <= port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    try:
        load_settings()
    except (ValueError, OSError) as error:
        raise SystemExit(f"FlakeGuard configuration error: {error}") from None
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=port, proxy_headers=False,
                access_log=False, server_header=False, ws="none", limit_concurrency=64)


if __name__ == "__main__":
    main()

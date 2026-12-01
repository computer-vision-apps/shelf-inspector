"""Run the built app in a temporary, project-local test profile."""
import argparse
import tempfile

import uvicorn

from backend.api.app import create_app
from backend.settings import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8130)
    args = parser.parse_args()
    storage = ROOT / ".local"
    storage.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="browser-", dir=storage) as temporary:
        from pathlib import Path

        uvicorn.run(create_app(Path(temporary) / "test.sqlite3"), host="127.0.0.1", port=args.port,
                    proxy_headers=False, limit_concurrency=32, access_log=False)


if __name__ == "__main__":
    main()

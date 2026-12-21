"""Serve the built app with temporary test storage."""
import argparse
import tempfile
from pathlib import Path

import uvicorn

from backend.api.app import create_app
from backend.inspection.shelf import ShelfModels
from backend.settings import ROOT, load_config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8130)
    parser.add_argument("--with-models", action="store_true")
    args = parser.parse_args()
    storage = ROOT / ".local"
    storage.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="browser-", dir=storage) as temporary:
        folder = Path(temporary)
        config = load_config()
        models = None if args.with_models else ShelfModels(folder / "no-models", config.detector_threads,
                                                           config.detector_profile)
        app = create_app(folder / "test.sqlite3", models=models, config=config)
        uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False, limit_concurrency=32,
                    access_log=False)


if __name__ == "__main__":
    main()

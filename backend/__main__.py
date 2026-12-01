"""Start the service: `python -m backend`.

Settings come from environment variables (see docs/deploy.md). By default it serves only this computer on
http://127.0.0.1:8030. `SHELF_MODE=demo` is the only mode that may listen on all interfaces.
"""

import os

import uvicorn

from backend.api.app import create_app
from backend.settings import load_config


def main() -> None:
    config = load_config()
    config.state_dir.mkdir(parents=True, exist_ok=True)
    uvicorn.run(create_app(config=config), host=config.host, port=config.port, access_log=False,
                server_header=False, limit_concurrency=32, timeout_keep_alive=5,
                # In the demo the reverse proxy supplies the visitor address; trust only that proxy.
                proxy_headers=config.demo,
                forwarded_allow_ips=os.environ.get("SHELF_TRUSTED_PROXIES", "127.0.0.1") if config.demo else None)


if __name__ == "__main__":
    main()

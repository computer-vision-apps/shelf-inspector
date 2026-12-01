"""Repository paths and the service configuration read from environment variables."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODEL_DIR = Path(os.environ.get("SHELF_MODEL_DIR", ROOT / "models"))
DETECTOR_THREADS = max(1, min(16, int(os.environ.get("SHELF_DETECTOR_THREADS", "4"))))
# "accurate" runs the detector on 2 x 2 overlapping tiles; "fast" makes one pass over the whole photo.
DETECTOR_PROFILE = os.environ.get("SHELF_DETECTOR_PROFILE", "accurate")
if DETECTOR_PROFILE not in {"accurate", "fast"}:
    raise RuntimeError("SHELF_DETECTOR_PROFILE must be accurate or fast")

JsonDict = dict[str, Any]
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@dataclass(frozen=True)
class ServiceConfig:
    """How the service runs. `local` (default) serves only this computer; `demo` is the public showcase."""

    mode: Literal["local", "demo"] = "local"
    host: str = "127.0.0.1"
    port: int = 8030
    public_origin: str | None = None
    state_dir: Path = ROOT / ".local"
    preview_ttl: int = 24 * 3600
    record_ttl: int = 30 * 24 * 3600
    detector_profile: str = DETECTOR_PROFILE
    detector_threads: int = DETECTOR_THREADS
    analysis_timeout: float = 300.0
    starts_per_visitor: int | None = None  # per 10 minutes, demo only
    sweep_seconds: int = 600

    @property
    def demo(self) -> bool:
        return self.mode == "demo"

    @property
    def public_host(self) -> str | None:
        return urlsplit(self.public_origin).netloc if self.public_origin else None


def _origin(value: str | None) -> str:
    if not value:
        raise RuntimeError("Demo mode needs SHELF_PUBLIC_ORIGIN, such as https://shelf.example.org")
    parts = urlsplit(value)
    if parts.scheme not in {"https", "http"} or not parts.netloc or parts.path not in {"", "/"}:
        raise RuntimeError("SHELF_PUBLIC_ORIGIN must be a scheme and host, such as https://shelf.example.org")
    if parts.scheme == "http" and parts.hostname not in LOOPBACK:
        raise RuntimeError("A public demo must use https; http is only for a local smoke test")
    return f"{parts.scheme}://{parts.netloc}"


def load_config(environ: Mapping[str, str] = os.environ) -> ServiceConfig:
    mode = environ.get("SHELF_MODE", "local")
    host = environ.get("SHELF_HOST", "127.0.0.1")
    port = int(environ.get("SHELF_PORT", "8030"))
    if mode == "local":
        if host not in LOOPBACK:
            raise RuntimeError("Only SHELF_MODE=demo may listen on a non-loopback address")
        return ServiceConfig(host=host, port=port)
    if mode != "demo":
        raise RuntimeError("SHELF_MODE must be local or demo")
    # Demo: short-lived state, the one-pass detector on two threads, and a per-visitor limit.
    return ServiceConfig(
        mode="demo", host=host, port=port, public_origin=_origin(environ.get("SHELF_PUBLIC_ORIGIN")),
        state_dir=Path(environ.get("SHELF_STATE_DIR", "/tmp/shelf-inspector")),  # noqa: S108 - container tmpfs
        preview_ttl=1800, record_ttl=1800, detector_profile=environ.get("SHELF_DETECTOR_PROFILE", "fast"),
        detector_threads=max(1, min(4, int(environ.get("SHELF_DETECTOR_THREADS", "2")))),
        analysis_timeout=float(environ.get("SHELF_ANALYSIS_TIMEOUT", "120")),
        starts_per_visitor=int(environ.get("SHELF_STARTS_PER_VISITOR", "6")), sweep_seconds=60,
    )

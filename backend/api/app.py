"""FastAPI composition: inspection routes, the built web app and the browser boundary."""

import asyncio
import json
import logging
import sqlite3
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from functools import partial
from pathlib import Path
from time import monotonic
from typing import Literal

import cv2
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.staticfiles import StaticFiles

from backend.api.boundary import allowed, owner, read_json, set_owner, visitor
from backend.api.limits import VisitorLimiter
from backend.inspection.catalog import PLANOGRAM
from backend.inspection.contracts import Detector, Review, Submission
from backend.inspection.planogram import available
from backend.inspection.service import Frame, analyze, prepare
from backend.inspection.shelf import SHELF_DETECTOR, ModelsMissing, ShelfModels
from backend.settings import DATA, MODEL_DIR, ROOT, JsonDict, ServiceConfig, load_config
from backend.store.store import Store, StoreError
from backend.vision.media import MAX_BYTES, MediaError

API = "/api/v1/shelf-inspections"
UPLOAD_LIMIT = 2 * 4 * ((MAX_BYTES + 2) // 3) + 4096
LOG = logging.getLogger(__name__)
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
       "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
Role = Literal["before", "after"]
View = Literal["source", "rectified"]


class Runtime:
    """One inspection in flight, at most 20 starts a minute overall and, in the demo, a per-visitor limit."""

    def __init__(self, store: Store, models: ShelfModels | None = None, config: ServiceConfig | None = None) -> None:
        self.config = config or ServiceConfig()
        self.store = store
        self.models = models or ShelfModels(MODEL_DIR, self.config.detector_threads, self.config.detector_profile)
        self.visitors = VisitorLimiter(self.config.starts_per_visitor) if self.config.starts_per_visitor else None
        self.busy = False
        self.recent: deque[float] = deque()
        self.running: asyncio.Task[None] | None = None

    def admit(self) -> None:
        now = monotonic()
        while self.recent and self.recent[0] <= now - 60:
            self.recent.popleft()
        if self.busy or len(self.recent) >= 20:
            raise StoreError("inspection-busy", 429, retry_after=5)
        self.recent.append(now)
        self.busy = True

    async def finish(self, inspection_id: str, frames: list[Frame], detector: Detector, sample: str | None, *,
                     planogram: str = "none") -> None:
        job = asyncio.ensure_future(run_in_threadpool(partial(analyze, frames, detector, sample, models=self.models,
                                                              planogram=planogram)))
        try:
            report, previews = await asyncio.wait_for(asyncio.shield(job), self.config.analysis_timeout)
            await run_in_threadpool(self.store.ready, inspection_id, report, previews)
        except TimeoutError:
            LOG.error("Inspection %s ran past %.0f s", inspection_id, self.config.analysis_timeout)
            await run_in_threadpool(self.store.fail, inspection_id, "analysis-timeout")
            # The worker thread cannot be interrupted; admit nothing new until it has stopped.
            with suppress(Exception):
                await job
        except (cv2.error, ValueError, OSError, sqlite3.Error, ModelsMissing):
            LOG.error("Inspection %s failed during analysis", inspection_id)
            await run_in_threadpool(self.store.fail, inspection_id, "analysis-failed")
        finally:
            self.busy = False

    async def start(self, request: Request, token: str) -> str:
        """Admit, validate and store a new inspection, then analyse it in the background. Returns its id."""
        if self.visitors:
            self.visitors.admit(visitor(request))
        self.admit()
        try:
            submission = await read_json(request, Submission, UPLOAD_LIMIT)
            if submission.before and submission.detector != SHELF_DETECTOR and not submission.aligned_demo_layout:
                raise StoreError("demo-layout-required", 422)
            if submission.detector == SHELF_DETECTOR and not self.models.available:
                raise StoreError("models-missing", 503)
            frames = await run_in_threadpool(prepare, submission)
            inspection_id = await run_in_threadpool(self.store.create, token)
        except BaseException:
            self.busy = False
            raise
        self.running = asyncio.create_task(self.finish(inspection_id, frames, submission.detector,
                                                       submission.sample, planogram=submission.planogram))
        return inspection_id

    async def sweep(self) -> None:
        while True:
            await asyncio.sleep(self.config.sweep_seconds)
            try:
                await run_in_threadpool(self.store.purge)
            except sqlite3.Error:
                LOG.error("Shelf retention sweep failed")


def create_app(database: Path | None = None, models: ShelfModels | None = None,
               config: ServiceConfig | None = None) -> FastAPI:
    config = config or load_config()
    store = Store(database or config.state_dir / "shelf.sqlite3", config.preview_ttl, config.record_ttl)
    runtime = Runtime(store, models, config)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        cv2.setNumThreads(1)
        await run_in_threadpool(store.initialize)
        sweep = asyncio.create_task(runtime.sweep())
        try:
            yield
        finally:
            sweep.cancel()
            with suppress(asyncio.CancelledError):
                await sweep
            if runtime.running:
                await runtime.running

    app = FastAPI(title="Shelf Inspector", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.runtime = runtime
    install_boundary(app, config)
    install_inspections(app, runtime)
    install_pages(app, config)
    return app


def install_boundary(app: FastAPI, config: ServiceConfig) -> None:
    @app.middleware("http")
    async def boundary(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # The liveness probe is the one explicit exception: it reveals nothing and the container checks it locally.
        open_path = request.url.path == "/health/live"
        permitted = open_path or allowed(request, config)
        response = await call_next(request) if permitted else JSONResponse({"code": "forbidden"}, 403)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if config.demo:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.exception_handler(StoreError)
    async def application_error(_request: Request, error: StoreError) -> Response:
        headers = {"Retry-After": str(error.retry_after or 600)} if error.status == 429 else {}
        return JSONResponse({"code": error.code}, error.status, headers=headers)

    @app.exception_handler(MediaError)
    async def media_error(_request: Request, error: MediaError) -> Response:
        return JSONResponse({"code": str(error)}, 422)


def install_inspections(app: FastAPI, runtime: Runtime) -> None:
    store = runtime.store
    secure = runtime.config.demo

    @app.get(API)
    def list_inspections(request: Request) -> list[JsonDict]:
        return store.list_for(owner(request))

    @app.post(API, status_code=202)
    async def start(request: Request) -> Response:
        token = owner(request, create=True)
        inspection_id = await runtime.start(request, token)
        response = JSONResponse({"id": inspection_id, "status": "pending"}, 202,
                                headers={"Location": f"{API}/{inspection_id}"})
        set_owner(response, token, secure)
        return response

    @app.get(API + "/{inspection_id}")
    def inspection(request: Request, inspection_id: str) -> JsonDict:
        return store.read(owner(request), inspection_id)

    @app.patch(API + "/{inspection_id}/findings/{finding_id}")
    async def patch(request: Request, inspection_id: str, finding_id: str) -> JsonDict:
        token = owner(request)
        review = await read_json(request, Review, 2048)
        result: JsonDict = await run_in_threadpool(store.record_review, token, inspection_id, finding_id, review)
        return result

    @app.get(API + "/{inspection_id}/preview/{role}/{kind}")
    def preview(request: Request, inspection_id: str, role: Role, kind: View) -> Response:
        return Response(store.image(owner(request), inspection_id, role, kind), media_type="image/jpeg")

    @app.get(API + "/{inspection_id}/export")
    def export(request: Request, inspection_id: str) -> Response:
        report = store.read(owner(request), inspection_id)
        if report["status"] != "ready":
            raise StoreError("not-ready", 409)
        report.pop("preview_available")
        return JSONResponse(report, headers={"Content-Disposition": 'attachment; filename="shelf-findings.json"'})

    @app.delete(API + "/{inspection_id}", status_code=204)
    def delete(request: Request, inspection_id: str) -> Response:
        store.delete(owner(request), inspection_id)
        return Response(status_code=204)


def real_result(profile: str) -> JsonDict | None:
    """The frozen-test product-detection result for the profile this service runs, if it has been measured."""
    path = DATA / "results" / "products-sku110k-test.json"
    if not path.is_file():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))
    measured: JsonDict | None = report["profiles"].get(profile)
    if measured is None:
        return None
    # Prefer the timing from the separate benchmark on an idle machine (tools.evaluate_products latency).
    timing = DATA / "results" / "latency.json"
    clean = json.loads(timing.read_text(encoding="utf-8")).get("threads_8", {}) if timing.is_file() else {}
    latency = clean.get(profile) if isinstance(clean.get(profile), dict) else measured["latency_seconds"]
    return {"images": report["images"], "boxes": report["boxes"], "profile": profile, **measured,
            "latency_seconds": latency}


def install_pages(app: FastAPI, config: ServiceConfig) -> None:
    @app.get("/health/live")
    def liveness() -> dict[str, str]:
        return {"project": "shelf-inspector", "status": "ok", "mode": config.mode}

    @app.get("/api/v1/catalog")
    def catalog(request: Request) -> JsonDict:
        results = json.loads((DATA / "evaluation-v1.json").read_text(encoding="utf-8"))
        challenge = json.loads((DATA / "challenge-results-v1.json").read_text(encoding="utf-8"))
        models: ShelfModels = request.app.state.runtime.models
        layouts = [{"id": plan.id, "title": plan.title, "note": plan.note} for plan in available().values()]
        return {"planogram": PLANOGRAM, "planograms": layouts, "evaluation": results, "challenge": challenge,
                "real": real_result(models.profile), "models_available": models.available, "mode": config.mode,
                "retention_minutes": config.record_ttl // 60, "preview_retention_minutes": config.preview_ttl // 60}

    @app.get("/api/v1/session")
    def session(request: Request) -> Response:
        token = owner(request, create=True)
        response = Response(status_code=204)
        set_owner(response, token, config.demo)
        return response

    @app.get("/", response_model=None)
    def home() -> Response:
        index = ROOT / "dist" / "index.html"
        return FileResponse(index) if index.is_file() else JSONResponse({"code": "build-ui-first"}, 503)

    @app.get("/shelf-inspector.model.json")
    def content_model() -> Response:
        return FileResponse(ROOT / "public" / "shelf-inspector.model.json", media_type="application/json")

    @app.get("/favicon.ico", include_in_schema=False)
    def empty_icon() -> Response:
        return Response(status_code=204)

    app.mount("/assets", StaticFiles(directory=ROOT / "dist" / "assets", check_dir=False), name="assets")


app = create_app()

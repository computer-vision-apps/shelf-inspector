import base64
import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import uvicorn

from backend.api.app import API, UPLOAD_LIMIT, create_app
from backend.inspection.catalog import scene_manifest
from backend.settings import DATA, ROOT
from backend.store.store import PREVIEW_TTL, RECORD_TTL
from backend.vision.media import decode


class LocalApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".local").mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / ".local")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.application = create_app(Path(cls.temp.name) / "tests.sqlite3")
        listener = socket.socket()
        cls.addClassCleanup(listener.close)
        listener.bind(("127.0.0.1", 0))
        cls.port = listener.getsockname()[1]
        cls.server = uvicorn.Server(uvicorn.Config(cls.application, log_level="error", proxy_headers=False))
        thread = threading.Thread(target=cls.server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(setattr, cls.server, "should_exit", True)
        deadline = time.monotonic() + 5
        while not cls.server.started and time.monotonic() < deadline:
            time.sleep(.01)
        if not cls.server.started:
            raise RuntimeError("HTTP test server startup failed")

    def call(self, path, method="GET", data=None, cookie=None, headers=None):
        request_headers = dict(headers or {})
        if cookie:
            request_headers["Cookie"] = cookie
        if isinstance(data, dict):
            request_headers["Content-Type"] = "application/json"
            data = json.dumps(data).encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=data, headers=request_headers, encode_chunked=True)
            response = conn.getresponse()
            body = response.read()
            if "application/json" in response.getheader("Content-Type", ""):
                body = json.loads(body)
            return response.status, body, dict(response.getheaders())
        finally:
            conn.close()

    def start(self, payload=None, cookie=None):
        status, body, headers = self.call(API, "POST", payload or {"sample": "glare", "detector": "brightness-v1"},
                                          cookie)
        self.assertEqual(status, 202, body)
        cookie = headers["set-cookie"].split(";")[0]
        route = headers["location"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            code, result, _ = self.call(route, cookie=cookie)
            self.assertEqual(code, 200)
            if result["status"] != "pending":
                self.assertEqual(result["status"], "ready", result)
                return route, cookie, result
            time.sleep(.02)
        self.fail("Inspection timed out")

    def test_liveness_and_catalog(self):
        self.assertEqual(self.call("/health/live")[:2],
                         (200, {"project": "shelf-inspector", "status": "ok", "mode": "local"}))
        status, catalog, _ = self.call("/api/v1/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(catalog["planogram"]["id"], "demo-3-v1")
        self.assertEqual(catalog["evaluation"]["held_out_scenes"], 9)
        self.assertEqual((catalog["preview_retention_minutes"], catalog["retention_minutes"]), (1440, 43200))
        self.assertEqual(self.call("/favicon.ico")[0], 204)

    def test_scope_and_same_origin(self):
        route, cookie, _ = self.start()
        self.assertEqual(self.call(route)[0], 404)
        stranger = self.call("/api/v1/session")[2]["set-cookie"].split(";")[0]
        self.assertEqual(self.call(API, cookie=stranger)[1], [])
        self.assertEqual(self.call(API, cookie=cookie)[1][0]["id"], route.split("/")[-1])
        self.assertEqual(self.call(route + "/export", cookie=stranger)[0], 404)
        self.assertEqual(self.call(route + "/preview/before/source", cookie=stranger)[0], 404)
        self.assertEqual(self.call(route, "DELETE", cookie=stranger)[0], 404)
        self.assertEqual(self.call(route, cookie=cookie + "; " + cookie)[0], 400)
        self.assertEqual(self.call(route, cookie=cookie, headers={"Host": "example.invalid"})[0], 403)
        self.assertEqual(self.call(route, cookie=cookie, headers={"Origin": "https://example.invalid"})[0], 403)
        self.assertEqual(self.call(route, cookie=cookie, headers={"Sec-Fetch-Site": "same-site"})[0], 403)

    def test_review_conflict_history_export_and_delete(self):
        route, cookie, report = self.start()
        finding = route + "/findings/before-A1"
        payload = {"version": 0, "action": "correct", "label": "occupied", "reason": "glare", "elapsed_ms": 500}
        self.assertEqual(report["frames"][0]["findings"][0]["prediction"], "gap")
        self.assertEqual(self.call(finding, "PATCH", {**payload, "label": "gap"}, cookie)[0], 422)
        with ThreadPoolExecutor(max_workers=2) as pool:
            edits = list(pool.map(lambda _: self.call(finding, "PATCH", payload, cookie)[0], range(2)))
        self.assertEqual(sorted(edits), [200, 409])
        reloaded = self.call(route, cookie=cookie)[1]
        first = reloaded["frames"][0]["findings"][0]
        self.assertEqual((first["prediction"], first["review"]["label"], first["version"]), ("gap", "occupied", 1))
        self.assertEqual(reloaded["comparison"][0]["before"], "occupied")
        review = {"version": 1, "action": "reject", "reason": "occlusion"}
        self.assertEqual(self.call(finding, "PATCH", review, cookie)[0], 200)
        export = self.call(route + "/export", cookie=cookie)
        self.assertIn("shelf-findings.json", export[2]["content-disposition"])
        self.assertEqual(len(export[1]["frames"][0]["findings"][0]["history"]), 2)
        self.assertNotIn("image", export[1]["frames"][0])
        self.assertEqual(self.call(route, "DELETE", cookie=cookie)[0], 204)
        self.assertEqual(self.call(route, cookie=cookie)[0], 404)

    def test_ordinary_shelf_photo_cannot_use_the_implicit_fixture_layout(self):
        raw = (DATA / "photos" / "coke-shelves.jpg").read_bytes()
        height, width = decode(raw).shape[:2]
        photo = {"image": base64.b64encode(raw).decode(),
                 "corners": [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]]}
        _, _, headers = self.call("/api/v1/session")
        cookie = headers["set-cookie"].split(";")[0]
        refused = self.call(API, "POST", {"before": photo, "authorized": True}, cookie)
        self.assertEqual(refused[:2], (422, {"code": "demo-layout-required"}))
        self.assertEqual(self.call(API, cookie=cookie)[1], [])

    def test_upload_bounds_validation_and_preview(self):
        scene = scene_manifest()["scenes"][0]
        encoded = base64.b64encode((DATA / scene["path"]).read_bytes()).decode()
        photo = {"image": encoded, "corners": scene["corners"]}
        upload = {"authorized": True, "aligned_demo_layout": True, "before": photo}
        self.assertEqual(self.call(API, "POST", {"before": photo})[0], 422)
        self.assertEqual(self.call(API, "POST", {**upload, "before": {**photo, "image": "aaaa"}})[:2],
                         (422, {"code": "invalid-media"}))
        self.assertEqual(self.call(API, "POST", {**upload, "before": {**photo, "corners": [[1, 1]] * 4}})[:2],
                         (422, {"code": "invalid-corners"}))
        rotated = scene["corners"][1:] + scene["corners"][:1]
        self.assertEqual(self.call(API, "POST", {**upload, "before": {**photo, "corners": rotated}})[0], 422)
        self.assertEqual(self.call(API, "POST", b"[]")[0], 415)
        oversized = iter([b" " * 131072] * (UPLOAD_LIMIT // 131072 + 1))
        self.assertEqual(self.call(API, "POST", oversized, headers={"Content-Type": "application/json"})[0], 413)
        route, cookie, report = self.start(upload)
        self.assertEqual(len(report["frames"]), 1)
        status, preview, _ = self.call(route + "/preview/before/rectified", cookie=cookie)
        self.assertEqual((status, preview[:2]), (200, b"\xff\xd8"))
        self.assertEqual(self.call(route + "/preview/after/source", cookie=cookie)[0], 404)

    def test_paired_capture_validation_and_export(self):
        scene = scene_manifest()["scenes"][0]
        encoded = base64.b64encode((DATA / scene["path"]).read_bytes()).decode()
        photo = {"image": encoded, "corners": scene["corners"]}
        first = {**photo, "captured_at": "2026-11-27T08:00:00-06:00"}
        second = {**photo, "captured_at": "2026-11-27T09:00:00-06:00"}
        self.assertEqual(self.call(API, "POST", {"sample": "glare", "before": photo})[0], 422)
        self.assertEqual(self.call(API, "POST", {"authorized": True, "before": second, "after": first})[0], 422)
        self.assertEqual(self.call(API, "POST", {"authorized": True, "before": first, "after": photo})[0], 422)
        self.assertEqual(self.call(API, "POST", {"authorized": True,
                         "before": {**photo, "captured_at": "2026-11-27T08:00:00"}})[0], 422)
        self.assertEqual(self.call(API, "POST", {"authorized": True,
                         "before": {**photo, "image": "!!!?"}})[0], 422)
        route, cookie, report = self.start({"authorized": True, "aligned_demo_layout": True,
                                           "before": first, "after": second})
        self.assertEqual([frame["captured_at"] for frame in report["frames"]],
                         [first["captured_at"], second["captured_at"]])
        self.assertEqual(self.call(route + "/findings/before-A2", "PATCH",
                                   {"version": 0, "action": "correct", "reason": "other"}, cookie)[0], 422)
        self.assertEqual(self.call(route + "/findings/before-z", "PATCH",
                                   {"version": 0, "action": "accept", "reason": "other"}, cookie)[0], 404)
        self.assertEqual(self.call(route + "/findings/before-A2", "PATCH",
                                   {"version": 0, "action": "accept", "reason": "other"}, cookie)[0], 200)
        self.assertEqual(self.call("/", cookie=cookie)[0], 200 if (ROOT / "dist" / "index.html").is_file() else 503)
        self.assertEqual(self.call("/shelf-inspector.model.json")[1]["defaultLocale"], "en")

    def test_versioned_category_and_derived_counts(self):
        route, cookie, report = self.start({"sample": "challenge-upper"})
        self.assertEqual(report["frames"][0]["summary"]["potential_gaps"], 1)
        decision = {"version": 0, "action": "accept", "reason": "confirmed", "observed_category": "pantry"}
        path = route + "/findings/before-"
        self.assertEqual(self.call(path + "A2", "PATCH", decision, cookie)[:2],
                         (422, {"code": "category-requires-occupied"}))
        self.assertEqual(self.call(path + "A3", "PATCH", decision, cookie)[0], 200)
        frame = self.call(route + "/export", cookie=cookie)[1]["frames"][0]
        self.assertEqual(frame["summary"], {"facings": 3, "reviewed": 1, "potential_gaps": 1,
                                           "unresolved": 0, "category_mismatches": 1,
                                           "possibly_misplaced": 0})
        self.assertTrue(frame["findings"][2]["category_mismatch"])
        self.assertEqual(self.call(path + "A3", "PATCH", decision, cookie)[0], 409)
        updated = {"version": 1, "action": "accept", "reason": "confirmed", "observed_category": "drinks"}
        self.assertEqual(self.call(path + "A3", "PATCH", updated, cookie)[0], 200)
        frame = self.call(route, cookie=cookie)[1]["frames"][0]
        self.assertEqual(frame["summary"]["category_mismatches"], 0)
        self.assertEqual([entry["observed_category"] for entry in frame["findings"][2]["history"]],
                         ["pantry", "drinks"])

    def test_retention_and_restart(self):
        route, cookie, report = self.start({"sample": "occlusion"})
        store = self.application.state.runtime.store
        store.purge(report["created"] + PREVIEW_TTL)
        self.assertEqual(self.call(route + "/preview/before/source", cookie=cookie)[0], 404)
        self.assertEqual(self.call(route + "/export", cookie=cookie)[0], 200)
        store.purge(report["created"] + RECORD_TTL)
        self.assertEqual(self.call(route, cookie=cookie)[0], 404)
        token = cookie.split("=")[1]
        pending = store.create(token)
        pending_route = API + "/" + pending
        self.assertEqual(self.call(pending_route + "/export", cookie=cookie)[0], 409)
        self.assertEqual(self.call(pending_route + "/findings/before-A1", "PATCH",
                                   {"version": 0, "action": "accept", "reason": "other"}, cookie)[0], 409)
        store.initialize()
        self.assertEqual(self.call(API + "/" + pending, cookie=cookie)[1]["error"], "interrupted")

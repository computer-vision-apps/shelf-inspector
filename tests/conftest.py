"""Shared test helpers: a local HTTP server around the app and a stand-in product detector."""

import json
import socket
import threading
import time
from functools import cached_property
from http.client import HTTPConnection
from typing import ClassVar

import cv2
import numpy as np
import pytest
import uvicorn

from backend.api.app import create_app
from backend.inspection.shelf import ShelfModels
from backend.settings import ROOT
from backend.vision.matching import Gallery
from backend.vision.owlv2 import RawOutput


class SquareDetector:
    """Stands in for OWLv2: 'detects' bright squares as products, in tile pixels."""

    groups: ClassVar[dict[str, list[int]]] = {"product": [0], "empty": [1]}

    def __init__(self):
        self.calls = []

    def run(self, image):
        self.calls.append(image.shape[:2])
        mask = (cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) > 200).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes = np.asarray([[x, y, x + w, y + h] for x, y, w, h in map(cv2.boundingRect, contours)], float)
        boxes = boxes.reshape(-1, 4)
        logits = np.column_stack([np.full(len(boxes), 3.0), np.full(len(boxes), -5.0)])
        return RawOutput(boxes, logits, np.full(len(boxes), 3.0))


class BrightnessEmbedder:
    """Stands in for DINOv2: bright crops point one way, dark crops the other."""

    def embed(self, crops):
        bright = np.array([float(crop.mean() > 128) for crop in crops])
        return np.stack([bright, 1 - bright], axis=1).astype(np.float32)


class StubModels(ShelfModels):
    """ShelfModels with stand-in detector and embedder, so the real-photo path runs without the ONNX files."""

    @cached_property
    def detector(self):
        return SquareDetector()

    @cached_property
    def embedder(self):
        return BrightnessEmbedder()

    @cached_property
    def gallery(self):
        return Gallery(np.array([[1, 0], [0, 1], [0.6, 0.8], [0, 1]], np.float32),
                       ["household", "drinks", "snacks", "pantry"])

    @property
    def available(self):
        return True


class Client:
    def __init__(self, port):
        self.port = port
        self.cookie = None

    def call(self, path, method="GET", payload=None):
        headers = {"Cookie": self.cookie} if self.cookie else {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode()
        connection = HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
            if response.getheader("Set-Cookie"):
                self.cookie = response.getheader("Set-Cookie").split(";")[0]
            content = json.loads(data) if "json" in (response.getheader("Content-Type") or "") else data
            return response.status, content
        finally:
            connection.close()

    def wait(self, inspection_id, seconds=30):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            status, report = self.call(f"/api/v1/shelf-inspections/{inspection_id}")
            assert status == 200, report
            if report["status"] != "pending":
                return report
            time.sleep(0.05)
        raise AssertionError("inspection did not finish")


def serve(app):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", proxy_headers=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    return server, thread, listener


@pytest.fixture
def shelf_client(tmp_path_factory):
    """A running app whose product detector is the stand-in."""
    (ROOT / ".local").mkdir(exist_ok=True)
    folder = tmp_path_factory.mktemp("shelf")
    app = create_app(folder / "test.sqlite3", StubModels(ROOT / "models", 1, "fast"))
    server, thread, listener = serve(app)
    yield Client(listener.getsockname()[1])
    server.should_exit = True
    thread.join(5)
    listener.close()

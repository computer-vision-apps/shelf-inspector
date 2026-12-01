"""Local SQLite persistence for owned inspections and append-only reviews."""

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import time
from typing import TYPE_CHECKING
from uuid import uuid4

from backend.inspection.service import Previews, compare, summarize
from backend.settings import JsonDict

if TYPE_CHECKING:
    from backend.inspection.contracts import Review

PREVIEW_TTL = 24 * 3600
RECORD_TTL = 30 * PREVIEW_TTL
CAPACITY = 100
SCHEMA_VERSION = 3
MIGRATIONS = Path(__file__).with_name("migrations")


class StoreError(ValueError):
    def __init__(self, code: str, status: int, retry_after: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.retry_after = retry_after


class Store:
    def __init__(self, path: Path, preview_ttl: int = PREVIEW_TTL, record_ttl: int = RECORD_TTL) -> None:
        self.path = path
        self.preview_ttl = preview_ttl
        self.record_ttl = record_ttl

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=2)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in range(SCHEMA_VERSION + 1):
                raise RuntimeError("Unsupported shelf database version")
            for next_version in range(version + 1, SCHEMA_VERSION + 1):
                migration = (MIGRATIONS / f"v{next_version}.sql").read_text(encoding="utf-8")
                for statement in migration.split(";"):
                    if statement.strip():
                        db.execute(statement)
            db.execute("UPDATE inspection SET status='failed', error='interrupted' WHERE status='pending'")
        self.purge()

    def purge(self, clock: int | None = None) -> None:
        now = int(time()) if clock is None else clock
        with self.connect() as db:
            db.execute("DELETE FROM inspection WHERE created <= ?", (now - self.record_ttl,))
            db.execute("DELETE FROM preview WHERE inspection_id IN (SELECT id FROM inspection WHERE created <= ?)",
                       (now - self.preview_ttl,))

    @staticmethod
    def owner_key(owner: str) -> str:
        return hashlib.sha256(owner.encode("ascii")).hexdigest()

    def create(self, owner: str) -> str:
        self.purge()
        inspection_id = uuid4().hex
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM inspection").fetchone()[0] >= CAPACITY:
                raise StoreError("storage-full", 429)
            db.execute("INSERT INTO inspection(id, owner, created, status) VALUES (?, ?, ?, 'pending')",
                       (inspection_id, self.owner_key(owner), int(time())))
        return inspection_id

    def list_for(self, owner: str) -> list[JsonDict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, created, status FROM inspection WHERE owner=? AND created>? "
                "ORDER BY created DESC, rowid DESC",
                (self.owner_key(owner), int(time()) - self.record_ttl),
            )
            return [dict(row) for row in rows]

    def ready(self, inspection_id: str, report: JsonDict, previews: Previews) -> None:
        with self.connect() as db:
            updated = db.execute("UPDATE inspection SET status='ready', report=? WHERE id=? AND status='pending'",
                                 (json.dumps(report, allow_nan=False), inspection_id)).rowcount
            if updated:
                db.executemany("INSERT INTO preview VALUES (?, ?, ?, ?)",
                               [(inspection_id, role, kind, blob) for (role, kind), blob in previews.items()])

    def fail(self, inspection_id: str, code: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE inspection SET status='failed', error=? WHERE id=? AND status='pending'",
                       (code, inspection_id))

    def owned(self, db: sqlite3.Connection, owner: str, inspection_id: str) -> sqlite3.Row:
        row: sqlite3.Row | None = db.execute(
            "SELECT * FROM inspection WHERE id=? AND owner=? AND created>?",
            (inspection_id, self.owner_key(owner), int(time()) - self.record_ttl),
        ).fetchone()
        if row is None:
            raise StoreError("not-found", 404)
        return row

    @staticmethod
    def review_history(db: sqlite3.Connection, inspection_id: str) -> dict[str, list[JsonDict]]:
        rows = db.execute(
            "SELECT finding_id, version, created, action, label, reason, elapsed_ms, observed_category "
            "FROM review_event WHERE inspection_id=? ORDER BY version", (inspection_id,),
        )
        history: dict[str, list[JsonDict]] = {}
        for row in rows:
            event = dict(row)
            history.setdefault(event.pop("finding_id"), []).append(event)
        return history

    def read(self, owner: str, inspection_id: str) -> JsonDict:
        with self.connect() as db:
            db.execute("BEGIN")
            row = self.owned(db, owner, inspection_id)
            history = self.review_history(db, inspection_id)
        report: JsonDict = json.loads(row["report"]) if row["report"] else {}
        for frame in report.get("frames", []):
            for finding in frame["findings"]:
                events = history.get(finding["id"], [])
                latest = events[-1] if events else None
                observed = latest["observed_category"] if latest else None
                finding.update(version=len(events), review=latest, history=events,
                               category_mismatch=observed is not None and observed != finding["category"])
            frame["summary"] = summarize(frame["findings"])
        return {"id": inspection_id, "status": row["status"], "created": row["created"], "error": row["error"],
                "preview_available": row["status"] == "ready" and row["created"] > int(time()) - self.preview_ttl,
                **report, "comparison": compare(report.get("frames", []))}

    def record_review(self, owner: str, inspection_id: str, finding_id: str, review: "Review") -> JsonDict:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self.owned(db, owner, inspection_id)
            if row["status"] != "ready":
                raise StoreError("not-ready", 409)
            finding = next((f for frame in json.loads(row["report"])["frames"]
                            for f in frame["findings"] if f["id"] == finding_id), None)
            if finding is None:
                raise StoreError("not-found", 404)
            version = db.execute("SELECT count(*) FROM review_event WHERE inspection_id=? AND finding_id=?",
                                 (inspection_id, finding_id)).fetchone()[0]
            if review.version != version:
                raise StoreError("review-conflict", 409)
            label = {"accept": finding["prediction"], "reject": "unknown", "correct": review.label}[review.action]
            if review.action == "correct" and label == finding["prediction"]:
                raise StoreError("same-label", 422)
            if review.observed_category is not None and label != "occupied":
                raise StoreError("category-requires-occupied", 422)
            event = (version + 1, int(time()), review.action, label, review.reason, review.elapsed_ms,
                     review.observed_category)
            db.execute(
                "INSERT INTO review_event(inspection_id, finding_id, version, created, action, label, reason, "
                "elapsed_ms, observed_category) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (inspection_id, finding_id, *event),
            )
        return self.read(owner, inspection_id)

    def image(self, owner: str, inspection_id: str, role: str, kind: str) -> bytes:
        with self.connect() as db:
            db.execute("BEGIN")
            row = self.owned(db, owner, inspection_id)
            if row["created"] <= int(time()) - self.preview_ttl:
                raise StoreError("preview-expired", 410)
            preview = db.execute("SELECT jpeg FROM preview WHERE inspection_id=? AND role=? AND kind=?",
                                 (inspection_id, role, kind)).fetchone()
            if preview is None:
                raise StoreError("not-found", 404)
            jpeg: bytes = preview["jpeg"]
            return jpeg

    def delete(self, owner: str, inspection_id: str) -> None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.owned(db, owner, inspection_id)
            db.execute("DELETE FROM inspection WHERE id=?", (inspection_id,))

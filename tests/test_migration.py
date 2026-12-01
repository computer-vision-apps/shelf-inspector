import sqlite3
import tempfile
import unittest
from pathlib import Path
from time import time

from backend.settings import ROOT
from backend.store.store import MIGRATIONS, Store


class MigrationTest(unittest.TestCase):
    def test_version_one_report_and_review_survive_upgrade(self):
        (ROOT / ".local").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / ".local") as temporary:
            store = Store(Path(temporary) / "legacy.sqlite3")
            token = "x" * 43
            with store.connect() as db:
                db.executescript((MIGRATIONS / "v1.sql").read_text(encoding="utf-8"))
                db.execute("INSERT INTO inspection(id,owner,created,status) VALUES(?,?,?,'pending')",
                           ("legacy", store.owner_key(token), int(time())))
                db.execute("INSERT INTO review_event VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           ("legacy", "before-A1", 1, int(time()), "correct", "occupied", "glare", 500))
            report = {"frames": [{"findings": [{"id": "before-A1", "category": "pantry", "prediction": "gap"}]}]}
            store.ready("legacy", report, {("before", "source"): b"preview"})
            store.initialize()
            store.initialize()
            frame = store.read(token, "legacy")["frames"][0]
            first = frame["findings"][0]
            self.assertEqual((first["prediction"], first["review"]["label"], first["version"]),
                             ("gap", "occupied", 1))
            self.assertIsNone(first["review"]["observed_category"])
            self.assertEqual(frame["summary"]["potential_gaps"], 0)
            self.assertEqual(store.image(token, "legacy", "before", "source"), b"preview")
            with store.connect() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
                db.execute("INSERT INTO review_event VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           ("legacy", "before-A1", 2, int(time()), "accept", "occupied", "confirmed", None, "snacks"))
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO review_event VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               ("legacy", "before-A1", 3, int(time()), "accept", "occupied", "confirmed", None, "toys"))
            self.assertEqual(store.read(token, "legacy")["frames"][0]["findings"][0]["version"], 2)
            store.delete(token, "legacy")
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM review_event").fetchone()[0], 0)

    def test_newer_schema_refuses_to_start(self):
        (ROOT / ".local").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / ".local") as temporary:
            store = Store(Path(temporary) / "future.sqlite3")
            with store.connect() as db:
                db.execute("PRAGMA user_version = 99")
            with self.assertRaisesRegex(RuntimeError, "Unsupported shelf database version"):
                store.initialize()

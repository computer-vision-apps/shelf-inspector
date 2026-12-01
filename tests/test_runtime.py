import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.api.app import Runtime
from backend.settings import ROOT
from backend.store.store import Store, StoreError
from backend.vision.facings import BASELINE

TOKEN = "x" * 43


class RuntimeTest(unittest.IsolatedAsyncioTestCase):
    async def test_capacity_and_recovery(self):
        (ROOT / ".local").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / ".local") as tmp:
            store = Store(Path(tmp) / "state.sqlite3")
            store.initialize()
            runtime = Runtime(store)
            runtime.recent.append(-100)
            runtime.admit()
            self.assertEqual(len(runtime.recent), 1)
            with self.assertRaisesRegex(StoreError, "inspection-busy"):
                runtime.admit()
            inspection_id = store.create(TOKEN)
            with patch("backend.api.app.analyze", side_effect=ValueError("bad run")):
                await runtime.finish(inspection_id, [], BASELINE, "glare")
            self.assertFalse(runtime.busy)
            self.assertEqual(store.read(TOKEN, inspection_id)["error"], "analysis-failed")
            with patch("backend.store.store.CAPACITY", 1), self.assertRaisesRegex(StoreError, "storage-full"):
                store.create(TOKEN)
            store.delete(TOKEN, inspection_id)
            self.assertTrue(store.create(TOKEN))

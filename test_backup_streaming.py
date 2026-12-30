import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from store import Store

class StreamingBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.db"
        self.store = Store(self.path)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.store.close)
        self.external = Path(self.tmp.name) / "external"
        self.store.db.execute("REPLACE INTO settings VALUES (?,?)", ("auto_backup_folder", str(self.external)))
        self.store.db.commit()

    def test_streaming_backup(self):
        row = self.store.write("INSERT INTO stop_list(item,date) VALUES(?,?)", ("caf\u00e9\nquoted", "2026-12-30"))
        target = self.path.with_suffix(".backup.json")
        copy = self.external / "growth_system.backup.json"
        streamed = json.loads(target.read_bytes())
        self.assertEqual(json.loads(copy.read_bytes()), streamed)
        expected = self.store.backup()
        self.assertEqual(streamed, expected)
        self.assertEqual(streamed["stop_list"][0]["id"], row)
        self.assertIsNone(self.store.backup(materialize=False))
        self.assertEqual(json.loads(target.read_bytes()), expected)
        before = target.read_bytes()
        with mock.patch("store.json.dumps", side_effect=ValueError("forced")):
            with self.assertRaises(ValueError):
                self.store.backup(materialize=False)
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(copy.read_bytes(), before)

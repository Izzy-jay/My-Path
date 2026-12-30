import unittest
import tempfile
import sqlite3
from pathlib import Path
from store import Store

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_priority_limit_and_required_deliverable(self):
        for n in range(2):
            self.store.add_goal(str(n), "Execution / Build", 1, "Deliverable", "")
        with self.assertRaises(ValueError):
            self.store.add_goal("Third", "Execution / Build", 1, "Deliverable", "")
        with self.assertRaises(ValueError):
            self.store.add_goal("Empty", "Learning / Prep", 1, "", "")
        self.store.add_goal("Override", "Execution / Build", 1, "Deliverable", "", True)
        self.assertEqual(self.store.active_count(), 3)

    def test_ship_requires_proof_and_updates_goal(self):
        goal = self.store.add_goal("Build", "Execution / Build", 1, "Demo", "")
        with self.assertRaises(ValueError):
            self.store.ship("Build", 1, "Demo", "", "Useful", "", "", "", goal)
        self.store.ship("Build", 1, "Demo", "Problem", "Saved 1 hour", "demo.txt", "", "Writing", goal)
        self.assertEqual(self.store.active_count(), 0)
        self.assertEqual(len(self.store.rows("SELECT * FROM shipped")), 1)
        self.assertTrue(self.store.path.with_suffix(".backup.json").exists())

    def test_database_is_copied_before_legacy_schema_migration(self):
        path=Path(self.temp.name)/"legacy.db"
        db=sqlite3.connect(path)
        db.executescript("CREATE TABLE reviews(id INTEGER PRIMARY KEY,date TEXT,answers TEXT); INSERT INTO reviews(date,answers) VALUES('2025-01-01','[]');")
        db.close()
        migrated=Store(path)
        try:
            self.assertTrue(path.with_suffix('.pre-store-migration.db').is_file())
            backup=sqlite3.connect(path.with_suffix('.pre-store-migration.db'))
            try: self.assertNotIn('evidence',{r[1] for r in backup.execute('PRAGMA table_info(reviews)')})
            finally: backup.close()
            self.assertIn('evidence',{r['name'] for r in migrated.db.execute('PRAGMA table_info(reviews)')})
        finally: migrated.close()

if __name__ == "__main__":
    unittest.main()

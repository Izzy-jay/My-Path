import unittest
import tempfile
from pathlib import Path
from store import Store
from study_store import StudyStore, PRACTICE_DEFAULT

class StudyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"test.db")
        self.study=StudyStore(self.store)
        self.track=self.study.track("Writing")
    def tearDown(self):
        self.store.close()
        self.temp.cleanup()
    def chapter(self, title):
        return self.study.chapter(self.track,title,"1–10","Read pages",PRACTICE_DEFAULT,"2026-12-18")
    def test_track_limit(self):
        self.study.track("Drawing")
        with self.assertRaises(ValueError): self.study.track("Third")
        self.study.set_track(self.track,False)
        self.study.track("Third")
        with self.assertRaises(ValueError): self.study.set_track(self.track,True)
    def test_completion_requires_practice_and_proof(self):
        c=self.chapter("One")
        self.study.checklist(c,True,False,"","")
        with self.assertRaises(ValueError):self.study.complete(c)
        self.study.checklist(c,True,True,"","")
        with self.assertRaises(ValueError):self.study.complete(c)
        self.study.checklist(c,True,True,"notes.md","Observed result")
        self.study.complete(c)
        with self.assertRaises(ValueError):self.study.checklist(c,True,False,"notes.md","")
        with self.assertRaises(ValueError):self.study.checklist(c,True,True,"","")
        self.assertIn("notes.md",self.study.markdown(self.track))
    def test_postponement_requires_decision(self):
        c=self.chapter("One")
        self.study.reschedule(c,"2026-12-19",True)
        with self.assertRaises(ValueError):self.study.reschedule(c,"2026-12-20",True)
        self.study.reschedule(c,"2026-12-20",True,"slice")
        row=self.study.rows("SELECT * FROM study_missions WHERE chapter_id=?",(c,))[0]
        self.assertEqual(row["slice_minutes"],30)
        self.assertEqual(row["postponed"],2)
    def test_warning_and_project(self):
        ids=[self.chapter(str(n)) for n in range(3)]
        for c in ids:self.study.checklist(c,True,False,"","")
        self.assertTrue(self.study.warning(self.track))
        self.study.project(self.track,"Report","Markdown report",ids)
        self.assertIn("Markdown report",self.study.markdown(self.track))
        with self.assertRaises(ValueError):self.study.project(self.track,"Duplicate","Report",ids)
        backup=self.store.backup()
        self.assertEqual(len(backup["study_chapters"]),3)

if __name__=="__main__": unittest.main()

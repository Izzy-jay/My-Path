import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from pdf_toc import parse_pdf, parse_manual, extract_pdf
from local_ollama import suggest, request, fallback_practice
from store import Store
from study_store import StudyStore, PRACTICE_DEFAULT


class ImportTests(unittest.TestCase):
    def test_manual(self):
        self.assertEqual(parse_manual("Chapter One | 2\n2.1 Notes | 9"),
                         [("Chapter One", 2), ("2.1 Notes", 9)])
        for text in ("", "Title | 0", "No page", "Title | x"):
            with self.assertRaises(ValueError):
                parse_manual(text)

    def test_import_preserves_guardrail_and_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"test.db")
            try:
                study=StudyStore(store)
                study.track("One")
                study.track("Two")
                with self.assertRaises(ValueError):
                    study.import_track("Three",[("Intro", 3)])
                tid=study.import_track("Three",[("Intro",3),("Next",12)],False)
                rows=study.rows("SELECT * FROM study_chapters WHERE track_id=? ORDER BY chapter_no",(tid,))
                self.assertEqual([(r["chapter_no"],r["start_page"]) for r in rows],[(1,3),(2,12)])
                self.assertEqual(rows[0]["study"],"Read: Intro (p.3)")
                self.assertEqual(rows[0]["practice"],PRACTICE_DEFAULT)
                self.assertEqual(study.rows("SELECT date FROM study_missions WHERE chapter_id=?",
                                            (rows[0]["id"],))[0]["date"],__import__("datetime").date.today().isoformat())
            finally:
                store.close()

    def test_pdf_outline(self):
        try:
            from pypdf import PdfWriter
        except ImportError:
            self.skipTest("pypdf is not installed")
        writer=PdfWriter()
        writer.add_blank_page(width=100,height=100)
        writer.add_blank_page(width=100,height=100)
        parent=writer.add_outline_item("Introduction",0)
        writer.add_outline_item("Section",1,parent=parent)
        data=io.BytesIO()
        writer.write(data)
        data.seek(0)
        self.assertEqual(parse_pdf(data),[("Introduction",1),("Section",2)])

    def test_pdf_heading_fallback(self):
        try:
            import pypdf
        except ImportError:
            self.skipTest("pypdf is not installed")
        reader=Mock()
        reader.is_encrypted=False
        reader.outline=[]
        reader.pages=[Mock(extract_text=Mock(return_value="Chapter 1 Basics\n1.1 Overview\nBody text"))]
        with patch.object(pypdf,"PdfReader",return_value=reader):
            self.assertEqual(parse_pdf("unused"),[("Chapter 1 Basics",1),("1.1 Overview",1)])

    def test_pdf_text_extracts_shared_bookmark_pages_once(self):
        page_one=Mock(extract_text=Mock(return_value="Shared page text"))
        page_two=Mock(extract_text=Mock(return_value="Next page text"))
        reader=Mock(pages=[page_one,page_two])
        with patch("pdf_toc._reader",return_value=reader), patch(
                "pdf_toc._entries",return_value=[("Section A",1),("Section B",1),("Section C",2)]):
            chapters=extract_pdf("unused")
        self.assertEqual(page_one.extract_text.call_count,1)
        self.assertEqual(page_two.extract_text.call_count,1)
        self.assertEqual(chapters[0]["pages"],[{"page":1,"text":"Shared page text"}])
        self.assertEqual(chapters[1]["pages"],[{"page":1,"text":"Shared page text"}])

    def test_ollama_prompt_and_local_url(self):
        with patch("local_ollama.request",return_value={"response":"Practice and deliverable"}) as call:
            self.assertEqual(suggest("http://localhost:11434","llama3","Intro"),"Practice and deliverable")
            payload=call.call_args.args[2]
            self.assertIn("1 objective, 3 concrete steps",payload["prompt"])
            self.assertFalse(payload["stream"])
        for url in ("http://example.com:11434","file:///tmp/test","http://localhost@example.com"):
            with self.assertRaises(ValueError):
                request(url,"/api/tags")
        with patch("local_ollama.request",return_value={"response":chr(96)*3+"sh\necho test"+chr(96)*3}):
            with self.assertRaises(ValueError):
                suggest("http://localhost:11434","llama3","Intro")


if __name__=="__main__":
    unittest.main()

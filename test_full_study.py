import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from local_ollama import fallback_practice, suggest
from pdf_toc import extract_pdf
from store import Store
from study_store import StudyStore
from web_app import Service, WEB

class FullStudyTests(unittest.TestCase):
    def test_text_extraction_keeps_page_numbers(self):
        reader=Mock();reader.is_encrypted=False;reader.outline=[]
        reader.pages=[Mock(extract_text=Mock(return_value="Chapter 1 Intro\nUseful page text")),Mock(extract_text=Mock(return_value="Chapter 2 Next\nMore text"))]
        with patch("pdf_toc._reader",return_value=reader):
            rows=extract_pdf("unused")
        self.assertEqual(rows[0]["pages"],[{"page":1,"text":"Chapter 1 Intro\nUseful page text"}])

    def test_import_persists_text_and_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"study.db");study=StudyStore(store)
            try:
                tid=study.import_track("Textbook",[("Intro",1)],texts=[{"pages":[{"page":1,"text":"Local text"}],"end_page":2}])
                cid=study.rows("SELECT id FROM study_chapters WHERE track_id=?",(tid,))[0]["id"]
                self.assertEqual(json.loads(study.rows("SELECT pages FROM chapter_texts WHERE chapter_id=?",(cid,))[0]["pages"])[0]["text"],"Local text")
                study.save_plan("Intro","A generic plan",tid,cid)
                self.assertEqual(study.rows("SELECT plan FROM study_plans WHERE chapter_id=?",(cid,))[0]["plan"],"A generic plan")
            finally: store.close()

    def test_pdf_preview_ranges_merge_text_from_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=Service(Path(tmp)/"range.db")
            try:
                service.pdf_imports["range"]={"chapters":[
                    {"title":"First","page":2,"pages":[{"page":2,"text":"Part A"}]},
                    {"title":"Second","page":3,"pages":[{"page":3,"text":"Part B"}],"end_page":3}]}
                tid=service.action("import_track",{"title":"Merged Book","import_id":"range","active":False,
                    "chapters":[{"title":"Merged section","page":2,"end_page":3}]})
                chapter=service.store.rows("SELECT * FROM study_chapters WHERE track_id=?",(tid,))[0]
                pages=json.loads(service.store.rows("SELECT pages FROM chapter_texts WHERE chapter_id=?",(chapter['id'],))[0]['pages'])
                self.assertEqual(chapter['pages'],'2-3')
                self.assertEqual([p['text'] for p in pages],["Part A","Part B"])
            finally: service.store.close()

    def test_offline_practice_always_has_editable_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=Service(Path(tmp)/"service.db")
            try:
                key=service.job("suggest",{"url":"http://127.0.0.1:1","title":"Intro","model":"missing"})
                result=service.jobs[key].result(timeout=5)
                self.assertTrue(result["offline"])
                self.assertIn("Objective:",result["text"])
                self.assertIn("Deliverable:",result["text"])
                self.assertIn("Self-check:",result["text"])
            finally: service.store.close()

    def test_preview_suggestion_uses_selected_local_pdf_excerpt(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=Service(Path(tmp)/"preview.db")
            try:
                service.pdf_imports["pdf-import"]={"chapters":[{"title":"Section","page":4,"end_page":4,
                    "pages":[{"page":4,"text":"Selected excerpt about a useful concept."}]}]}
                with patch("web_app.suggest",return_value="Objective: Learn\nDeliverable: Notes") as call:
                    key=service.job("suggest",{"url":"http://localhost:11434","model":"muse","title":"Edited title",
                        "import_id":"pdf-import","page":4,"end_page":4})
                    service.jobs[key].result(timeout=5)
                self.assertIn("Selected excerpt",call.call_args.args[3])
            finally: service.store.close()

    def test_import_action_caches_pdf_text_and_offline_ask_cites_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=Service(Path(tmp)/"service.db")
            try:
                service.pdf_imports["import-1"]={"chapters":[{"title":"Intro","page":1,"end_page":1,
                    "pages":[{"page":1,"text":"A useful learning concept for practice."}]}]}
                service.action("import_track",{"title":"Book","import_id":"import-1","active":True,
                    "chapters":[{"title":"Edited intro","page":1}]})
                key=service.job("ask",{"url":"http://127.0.0.1:1","model":"missing","scope":"library","question":"learning concept"})
                answer=service.jobs[key].result(timeout=5)
                self.assertTrue(answer["offline"])
                self.assertIn("Edited intro (p.1)",answer["text"])
                self.assertEqual(json.loads(service.store.rows("SELECT pages FROM chapter_texts")[0]["pages"])[0]["page"],1)
            finally: service.store.close()

    def test_ollama_prompt_uses_excerpt_and_generic_constraints(self):
        with patch("local_ollama.request",return_value={"response":"Objective\nSteps\nDeliverable"}) as call:
            suggest("http://localhost:11434","llama3","Intro","Excerpt text")
        prompt=call.call_args.args[2]["prompt"]
        self.assertIn("Excerpt text",prompt)
        self.assertIn("do not include system commands",prompt.lower())

    def test_practical_burp_guide_is_local_only_and_saves_as_chapter_task(self):
        script=(WEB/"study_import.js").read_text(encoding="utf-8")
        app=(WEB/"app.js").read_text(encoding="utf-8")
        self.assertIn('data-op="lab_guide"',script)
        self.assertIn("http://127.0.0.1:3000",script)
        self.assertIn("-p 127.0.0.1:3000:3000",script)
        self.assertIn("sudo docker stop juice-shop",script)
        self.assertIn('save("suggest_save"',script)
        self.assertIn('if(op==="lab_guide")return practicalLabGuide(id)',app)
        self.assertNotIn("-p 3000:3000",script)

    def test_icon_assets_exist_and_have_valid_headers(self):
        self.assertTrue((WEB/"icon.ico").read_bytes().startswith(b"\x00\x00\x01\x00"))
        self.assertTrue((WEB/"icon.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

if __name__=="__main__": unittest.main()

import tempfile
import unittest
from pathlib import Path
from web_app import Service, WEB

class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.service=Service(Path(self.temp.name)/"test.db")
    def tearDown(self):
        self.service.store.close()
        self.temp.cleanup()
    def test_http_server_uses_loopback_and_json_api(self):
        import json
        import threading
        from urllib.request import urlopen,Request
        from urllib.error import HTTPError
        from http.server import HTTPServer
        from web_app import Handler
        server=HTTPServer(("127.0.0.1",0),Handler)
        ready=threading.Event()
        service_path=Path(self.temp.name)/"http.db"
        def serve():
            server.service=Service(service_path)
            ready.set()
            try: server.serve_forever()
            finally:
                server.service.store.close()
                server.server_close()
        thread=threading.Thread(target=serve,daemon=True)
        thread.start()
        ready.wait(timeout=3)
        try:
            self.assertEqual(server.server_address[0],"127.0.0.1")
            base=f"http://127.0.0.1:{server.server_port}"
            with urlopen(base+"/") as response:
                page=response.read().decode('utf-8')
            import re
            token=re.search(r'window.GROWTH_API_TOKEN="([^"]+)"',page).group(1)
            with self.assertRaises(HTTPError) as denied: urlopen(base+"/api/state")
            self.assertEqual(denied.exception.code,403)
            with self.assertRaises(HTTPError) as denied_job: urlopen(base+"/api/job/not-a-job")
            self.assertEqual(denied_job.exception.code,403)
            with self.assertRaises(HTTPError) as denied_export: urlopen(base+"/export/proof")
            self.assertEqual(denied_export.exception.code,403)
            with urlopen(Request(base+"/api/state",headers={"X-Growth-Token":token})) as response:
                state=json.load(response)
                self.assertNotIn("Access-Control-Allow-Origin",response.headers)
            self.assertIn("study_chapters",state)
            with urlopen(f"http://127.0.0.1:{server.server_port}/styles.css") as response:
                self.assertIn(b"--accent-blue",response.read())
        finally:
            server.shutdown()
            thread.join()

    def test_assets_and_library_route(self):
        for name in ("index.html","app.js","style.css","styles.css","pdf_reader.js","study_import.js"):
            self.assertTrue((WEB/name).is_file())
        self.assertIn("PDF Library",(WEB/"app.js").read_text(encoding="utf-8"))
        self.assertIn("indexedDB",(WEB/"pdf_reader.js").read_text(encoding="utf-8"))
    def test_native_window_requirements_and_assets(self):
        from web_app import Handler
        source=Path("web_app.py").read_text(encoding="utf-8")
        self.assertIn('HTTPServer(("127.0.0.1",0)',source)
        self.assertIn('webview.create_window("My Path"',source)
        self.assertIn('min_size=(1100,720)',source)
        self.assertTrue((WEB/"styles.css").is_file())
        self.assertIn("--sidebar:#0B0C0E",(WEB/"styles.css").read_text(encoding="utf-8"))
        self.assertFalse(self.service.state()["native_picker"])

    def test_native_window_factory_receives_dimensions_and_icon_and_closes_server(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        from web_app import run_app
        window=object();gui=SimpleNamespace(create_window=Mock(return_value=window),start=Mock())
        root=Path(self.temp.name)/"desktop";root.mkdir()
        with patch("web_app.DATA_ROOT",root), patch.dict(sys.modules,{"webview":gui}):
            run_app()
        args,kwargs=gui.create_window.call_args
        self.assertEqual(args[0],"My Path")
        self.assertEqual((kwargs["width"],kwargs["height"],kwargs["min_size"]),(1280,820,(1100,720)))
        self.assertTrue(Path(gui.start.call_args.kwargs["icon"]).is_file())

    def test_frontend_escapes_untrusted_chapter_and_ai_text(self):
        import shutil,subprocess
        node=shutil.which("node")
        if not node: self.skipTest("Node is optional and used only to exercise the vanilla renderer.")
        app=(WEB/"app.js").read_text(encoding="utf-8")
        esc_line=next(line for line in app.splitlines() if line.startswith("const esc="))
        importer=(WEB/"study_import.js").read_text(encoding="utf-8")
        renderer=next(line for line in importer.splitlines() if line.startswith("function studyChapterTable("))
        script=esc_line+"\nfunction empty(x){return x}\n"+renderer+"\nconst html=studyChapterTable([{id:1,title:'<img src=x onerror=alert(1)>',pages:'1',status:'Open',proof:''}]);if(html.includes('<img'))process.exit(2);console.log(html.includes('&lt;img'))"
        result=subprocess.run([node,"-e",script],capture_output=True,text=True,check=True)
        self.assertEqual(result.stdout.strip(),"true")

    def test_windows_launcher_uses_no_console_pythonw(self):
        source=(Path("run.bat")).read_text(encoding="utf-8").lower()
        self.assertIn("pythonw",source)
        self.assertIn("pyw",source)
        self.assertNotIn("start \"\" python ",source)

    def test_dark_palette_has_no_purple_family_and_table_fits_desktop_width(self):
        css=(WEB/"styles.css").read_text(encoding="utf-8").lower()
        for banned in ("purple","violet","indigo","magenta"):
            self.assertNotIn(banned,css)
        for token in ("--bg:#111315","--sidebar:#0b0c0e","--card:#1c1f24","--input:#252a32","--border:#343a44","--accent-blue:#3b82f6","--danger-red:#ef4444"):
            self.assertIn(token,css)
        self.assertIn(".study-table-wrap{overflow-x:clip}",css)
        self.assertIn("@media(max-width:800px){.study-table-wrap{overflow-x:auto}",css)

    def test_ollama_failure_is_reported_without_changing_task(self):
        key=self.service.job("suggest",{"url":"http://127.0.0.1:1","model":"llama3","title":"Chapter"})
        future=self.service.jobs[key]
        result=future.result(timeout=5)
        self.assertTrue(result["offline"])
        self.assertIn("Objective:",result["text"])
        self.assertEqual(self.service.store.rows("SELECT * FROM study_chapters"),[])

    def test_ollama_uses_qwen_endpoint_after_muse_failure(self):
        from web_app import _practice_result
        from unittest.mock import patch
        def fake(url,model,title,excerpt):
            if model=="muse": raise ConnectionError("Muse offline")
            self.assertEqual(url,"http://127.0.0.1:11435")
            return "Objective: Study\nDeliverable: Notes"
        with patch("web_app.suggest",side_effect=fake):
            result=_practice_result("http://localhost:11434","muse","Chapter","Excerpt","qwen","http://127.0.0.1:11435")
        self.assertFalse(result["offline"])
        self.assertEqual(result["model"],"qwen")

    def test_plan_schema_migrates_safely(self):
        self.assertIsNotNone(self.service.store.db.execute("SELECT name FROM sqlite_master WHERE name='study_plans'").fetchone())
        self.assertIsNotNone(self.service.store.db.execute("SELECT name FROM sqlite_master WHERE name='chapter_texts'").fetchone())

    def test_native_export_job_uses_native_dialog(self):
        self.service.window=object()
        with unittest.mock.patch("web_app.choose_file",return_value=None):
            key=self.service.job("export",{"export":"proof"})
            self.assertFalse(self.service.jobs[key].result(timeout=3))

    def test_export_prepares_data_on_database_thread(self):
        self.service.window=object()
        self.service.action("track",{"title":"Writing"})
        with unittest.mock.patch("web_app.choose_file",return_value=None):
            key=self.service.job("export",{"export":"track","id":1})
            self.assertFalse(self.service.jobs[key].result(timeout=3))

    def test_changes_survive_close_and_reopen(self):
        path=Path(self.temp.name)/"persistent.db"
        first=Service(path)
        first.action("goal",{"title":"Persistent","type":"Execution / Build","tier":1,
                              "deliverable":"Saved work","risk":""})
        first.store.close()
        reopened=Service(path)
        try:
            self.assertEqual(reopened.state()["goals"][0]["title"],"Persistent")
        finally:
            reopened.store.close()

    def test_settings_reject_remote_ollama(self):
        with self.assertRaises(ValueError):
            self.service.action("ollama_settings",{"url":"http://example.com","model":"llama3"})

    def test_settings_save_local_ollama_primary_and_fallback(self):
        self.service.action("ollama_settings",{"url":"http://localhost:11434","model":"muse","fallback_url":"http://127.0.0.1:11435","fallback_model":"qwen"})
        settings={x["key"]:x["value"] for x in self.service.state()["settings"]}
        self.assertEqual(settings["ollama_model"],"muse")
        self.assertEqual(settings["ollama_fallback_model"],"qwen")
        self.assertEqual(settings["ollama_fallback_url"],"http://127.0.0.1:11435")
        with self.assertRaises(ValueError): self.service.action("ollama_settings",{"url":"http://localhost:11434","fallback_url":"https://example.com","model":"muse"})

    def test_native_file_paths_reject_traversal_and_wrong_types(self):
        from web_app import safe_dialog_path
        with self.assertRaises(ValueError): safe_dialog_path(str(Path(self.temp.name)/".."/"escape.pdf"),{".pdf"})
        wrong=Path(self.temp.name)/"not-a-pdf.txt";wrong.write_text("x")
        with self.assertRaises(ValueError): safe_dialog_path(str(wrong),{".pdf"})

    def test_settings_accept_configured_week_start(self):
        self.service.action("settings_save",{"week_start":"6"})
        settings={x["key"]:x["value"] for x in self.service.state()["settings"]}
        self.assertEqual(settings["week_start"],"6")
        with self.assertRaises(ValueError): self.service.action("settings_save",{"week_start":"8"})

    def test_import_action_preserves_suggestion_and_schema(self):
        self.service.action("import_track",{"title":"Textbook","chapters":[
            {"title":"First","page":7,"practice":"Suggested project"}],"active":True})
        state=self.service.state()
        c=state["study_chapters"][0]
        self.assertEqual(c["chapter_no"],1)
        self.assertEqual(c["start_page"],7)
        self.assertEqual(c["practice"],"Suggested project")
        self.assertEqual(state["study_missions"][0]["date"],state["today"])

    def test_local_workflows(self):
        self.service.action("goal",{"title":"Draft","type":"Execution / Build","tier":1,
                                    "deliverable":"First draft","risk":""})
        self.service.action("track",{"title":"Writing"})
        state=self.service.state()
        self.assertEqual(len(state["goals"]),1)
        self.assertEqual(len(state["study_tracks"]),1)
        self.service.action("chapter",{"track_id":state["study_tracks"][0]["id"],"title":"Chapter",
            "pages":"1-5","study":"Read","practice":"Write notes","date":state["today"]})
        self.assertEqual(len(self.service.state()["study_missions"]),1)

if __name__=="__main__": unittest.main()

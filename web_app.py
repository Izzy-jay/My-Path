"""Local browser interface for the existing My Path database."""
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from datetime import date, datetime, timedelta
import json
import mimetypes
import secrets
import shutil
import threading
import webbrowser
import base64
import ctypes
from io import BytesIO
from concurrent.futures import Future
import subprocess
import sys
import os
import zipfile
from instance_lock import InstanceLock
from uuid import uuid4
from pdf_toc import extract_pdf, parse_manual
from local_ollama import request as ollama_request, suggest, plan as ollama_plan, answer as ollama_answer, fallback_practice, review_proof as ollama_review_proof, recall_questions as ollama_recall_questions
from store import Store, TIERS, EXCUSES
from study_store import StudyStore, PRACTICE_DEFAULT, SAFE_LAB_DEFAULT
from campaign_store import CampaignStore

MODULE_ROOT = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", MODULE_ROOT))
    appdata = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    DATA_ROOT = appdata / "GrowthSystem"
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    persistent_db = DATA_ROOT / "growth_system.db"
    bundled_db = ROOT / "growth_system.db"
    if not persistent_db.exists() and bundled_db.is_file():
        shutil.copy2(bundled_db, persistent_db)
else:
    ROOT = MODULE_ROOT
    DATA_ROOT = ROOT
if sys.stdout is None or sys.stderr is None:
    log_stream = (DATA_ROOT / "growth-launch.log").open("a", encoding="utf-8")
    if sys.stdout is None: sys.stdout = log_stream
    if sys.stderr is None: sys.stderr = log_stream
WEB = ROOT / "web"
TOKEN = secrets.token_urlsafe(32)
QUESTIONS = ["What did I finish?", "What did I build?", "What did I learn by doing?",
             "What measurable value did I create?", "What am I deliberately stopping?"]
SCHEMA_VERSION = 2

def _practice_result(url,model,title,excerpt,fallback_model="",fallback_url=""):
    errors=[]
    for endpoint,candidate in [(url,model),(fallback_url or url,fallback_model)]:
        if not candidate: continue
        try: return {"text":suggest(endpoint,candidate,title,excerpt),"offline":False,"model":candidate}
        except Exception as exc: errors.append(str(exc))
    return {"text":fallback_practice(title,excerpt),"offline":True,"warning":"; ".join(errors)}

def _plan_result(url,model,fallback_model,title,excerpt,fallback_url=""):
    errors=[]
    for endpoint,candidate in [(url,model),(fallback_url or url,fallback_model)]:
        if not candidate: continue
        try: return {"text":ollama_plan(endpoint,candidate,title,excerpt),"offline":False,"model":candidate}
        except Exception as exc: errors.append(str(exc))
    text=(f"Chapter Summary\n- Identify the central ideas in {title}.\n- Note how the concepts connect.\n\nLearning Objectives\n- Explain the key concepts in your own words.\n- Apply one concept using safe sample material.\n\nStep-by-step Study & Practice Tasks\n1. Read the assigned section and write a short summary.\n2. Test one idea in a local, isolated practice environment with fictional or sample material.\n3. Record what you did, observed, and would improve.\n\nConcrete Deliverable / Proof-of-Work note\n- Create an editable note with your objective, observations, and one improvement.\n\n3 Self-Check Questions\n1. What is the main idea?\n2. How did you demonstrate it?\n3. What would you improve?")
    return {"text":text,"offline":True,"warning":"; ".join(errors)}

def _rank_context(pages,question):
    import re, math
    tokens=set(re.findall(r"[a-z0-9]{3,}",question.lower()))
    scored=[]
    for page in pages:
        text=page.get("text","")
        lower=text.lower()
        score=sum((1+lower.count(term)) for term in tokens)
        if score: scored.append((score,page))
    return [p for _,p in sorted(scored,key=lambda x:x[0],reverse=True)]

def _answer_result(url,model,fallback_model,question,excerpt,selected,fallback_url=""):
    if not selected: return {"text":"No matching extracted text was found. Try different keywords or select another scope.","offline":True,"sources":[]}
    errors=[]
    for endpoint,candidate in [(url,model),(fallback_url or url,fallback_model)]:
        if not candidate: continue
        try:
            return {"text":ollama_answer(endpoint,candidate,question,excerpt),"offline":False,"model":candidate,
                    "sources":[{"title":p["title"],"page":p["page"],"chapter_id":p["chapter_id"]} for p in selected]}
        except Exception as exc: errors.append(str(exc))
    if errors:
        snippets="\n\n".join(f"{p['title']} (p.{p['page']}): {p['text'][:800]}" for p in selected[:4])
        return {"text":"Ollama is unavailable; here are the closest keyword matches from your local PDF text:\n\n"+snippets,
                "offline":True,"warning":"; ".join(errors),"sources":[{"title":p["title"],"page":p["page"],"chapter_id":p["chapter_id"]} for p in selected]}

def _proof_review_result(url,model,title,excerpt,proof,fallback_model="",fallback_url=""):
    errors=[]
    for endpoint,candidate in [(url,model),(fallback_url or url,fallback_model)]:
        if not candidate: continue
        try: return {"text":ollama_review_proof(endpoint,candidate,title,excerpt,proof),"offline":False,"model":candidate}
        except Exception as exc: errors.append(str(exc))
    return {"text":"Completeness: Check that your note explains the objective and outcome.\nDemonstrable: Include a specific observation or attached artifact.\nImprovement: Compare your result with the chapter objective and add one next step.","offline":True,"warning":"; ".join(errors)}

class BackgroundJobs:
    def __init__(self):
        self.threads=[]
        self.closed=False

    def submit(self,fn):
        if self.closed: raise RuntimeError("Application is closing.")
        future=Future()
        def run():
            if future.set_running_or_notify_cancel():
                try: future.set_result(fn())
                except Exception as exc: future.set_exception(exc)
        thread=threading.Thread(target=run,daemon=True)
        self.threads=[t for t in self.threads if t.is_alive()]
        self.threads.append(thread)
        thread.start()
        return future

    def shutdown(self,**_):
        self.closed=True
        for thread in self.threads:
            thread.join(timeout=0.1)


def system_dialog(kind,filename=""):
    executable=Path(sys.executable)
    if os.name=="nt" and executable.name.lower()=="pythonw.exe":
        executable=executable.with_name("python.exe")
    flags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0
    result=subprocess.run([str(executable),str(ROOT/"native_dialog.py"),kind,filename],
        capture_output=True,text=True,encoding="utf-8",check=True,creationflags=flags)
    return json.loads(result.stdout)


def choose_file(window,kind,filename=""):
    if window is None:
        if getattr(sys, "frozen", False):
            import tkinter as tk
            from tkinter import filedialog
            root=tk.Tk()
            root.withdraw()
            root.attributes("-topmost",True)
            try:
                if kind in ("open","open_zip","open_json"):
                    label,pattern=("My Path backup","*.zip") if kind=="open_zip" else (("JSON files","*.json") if kind=="open_json" else ("PDF files","*.pdf"))
                    return filedialog.askopenfilename(parent=root,filetypes=[(label,pattern)]) or None
                return filedialog.asksaveasfilename(parent=root,initialfile=filename,
                    defaultextension="."+filename.rsplit(".",1)[-1]) or None
            finally:
                root.destroy()
        return system_dialog(kind,filename)
    import webview
    dialog=webview.FileDialog if hasattr(webview,"FileDialog") else None
    opening=kind in ("open","open_zip","open_json")
    mode=(dialog.OPEN if opening else dialog.SAVE) if dialog else (
        webview.OPEN_DIALOG if opening else webview.SAVE_DIALOG)
    options={"allow_multiple":False} if opening else {"save_filename":filename}
    if opening: options["file_types"]=("My Path backup (*.zip)",) if kind=="open_zip" else (("JSON files (*.json)",) if kind=="open_json" else ("PDF files (*.pdf)",))
    paths=window.create_file_dialog(mode,**options)
    if isinstance(paths,str): return paths
    return paths[0] if paths else None

def safe_dialog_path(value, suffixes, must_exist=True):
    raw=Path(value).expanduser()
    if not raw.is_absolute() or ".." in raw.parts:
        raise ValueError("Choose a file using the native file dialog.")
    path=raw.resolve()
    if path.suffix.lower() not in suffixes:
        raise ValueError("Choose a supported file type.")
    if must_exist and (not path.is_file()): raise ValueError("The selected file is unavailable.")
    if not must_exist and (not path.parent.is_dir()): raise ValueError("Choose an existing destination folder.")
    return path


class Service:
    def __init__(self, path):
        self.store = Store(path)
        self.study = StudyStore(self.store)
        self.campaign = CampaignStore(self.store)
        self.pool = BackgroundJobs()
        self.jobs = {}
        self.window = None
        self.browser_mode = False
        self.pdf_imports = {}

    def job(self, kind, values):
        if len(self.jobs)>100:
            self.jobs={k:f for k,f in self.jobs.items() if not f.done()}
        if kind=="native_pdf":
            window=self.window
            def work():
                selected=choose_file(window,"open")
                if not selected: return None
                path=safe_dialog_path(selected,{".pdf"})
                try: return {"title":path.stem,"chapters":extract_pdf(path)}
                except Exception as exc: return {"title":path.stem,"entries":[],"warning":str(exc)}
        elif kind=="native_template":
            window=self.window
            def work():
                selected=choose_file(window,"open_json")
                if not selected: return None
                path=safe_dialog_path(selected,{".json"})
                if path.stat().st_size>2_000_000: raise ValueError("Template file is too large.")
                return {"template_json":path.read_text(encoding="utf-8")}
        elif kind=="export":
            export=values.get("export")
            if export=="backup":
                content=json.dumps(self.store.backup(),indent=2,ensure_ascii=False)
                filename="growth-backup.json"
            elif export=="proof":
                content=self.proof()
                filename="proof_of_work.md"
            elif export=="track":
                tid=int(values["id"])
                content=self.study.markdown(tid)
                filename=self.study.filename(tid)
            elif export=="template":
                tid=int(values["id"])
                content=json.dumps(self.track_template(tid),ensure_ascii=False,indent=2)
                filename="Track_Template.json"
            elif export=="portfolio":
                content=self.portfolio_markdown()
                filename="portfolio.md"
            elif export=="portfolio_html":
                import html
                body=html.escape(self.portfolio_markdown())
                content='<!doctype html><meta charset="utf-8"><title>Portfolio</title><style>body{font:16px system-ui;max-width:900px;margin:40px auto;background:#111315;color:#F1F5F9}pre{white-space:pre-wrap;background:#1C1F24;padding:24px;border:1px solid #343A44;border-radius:12px}</style><pre>'+body+'</pre>'
                filename="portfolio.html"
            elif export=="weekly":
                content=self.weekly_report()
                filename="weekly_ship_report.md"
            elif export=="backup_zip":
                buffer=BytesIO()
                with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr("growth_system.backup.json",json.dumps(self.store.backup(),indent=2,ensure_ascii=False))
                    archive.write(self.store.path,"growth_system.db")
                content=buffer.getvalue();filename="GrowthSystem_Backup.zip"
            else: raise ValueError("Unknown export.")
            window=self.window
            def work():
                selected=choose_file(window,"save",filename)
                if selected:
                    destination=safe_dialog_path(selected,{".json",".zip",".md",".html"},must_exist=False)
                    destination.write_bytes(content) if isinstance(content,bytes) else destination.write_text(content,encoding="utf-8")
                return bool(selected)
        elif kind=="restore_select":
            window=self.window
            def work(): return choose_file(window,"open_zip")
        elif kind in ("test","suggest","models","plan","ask","proof_review","recall_questions"):
            settings={r["key"]:r["value"] for r in self.store.rows("SELECT * FROM settings")}
            url=values.get("url") or settings.get("ollama_url","http://localhost:11434")
            fallback_url=values.get("fallback_url") or settings.get("ollama_fallback_url",url)
            model=values.get("model") or settings.get("ollama_model","llama3")
            fallback_model=values.get("fallback_model") or settings.get("ollama_fallback_model","qwen2.5-coder:3b")
            title=str(values.get("title",""))
            chapter_id=int(values.get("chapter_id") or 0)
            track_id=int(values.get("track_id") or 0)
            context=[]
            scope=values.get("scope","chapter")
            sql="SELECT c.id,c.title,t.title track_title,ct.pages FROM study_chapters c JOIN study_tracks t ON t.id=c.track_id LEFT JOIN chapter_texts ct ON ct.chapter_id=c.id"
            args=()
            if kind in ("suggest","proof_review","recall_questions") and chapter_id<=0:
                chapters=[]
            elif kind in ("suggest","plan","proof_review","recall_questions") and chapter_id:
                sql+=" WHERE c.id=?";args=(chapter_id,)
            elif kind=="plan" and track_id:
                sql+=" WHERE t.id=?";args=(track_id,)
            elif kind=="ask" and scope=="track":
                sql+=" WHERE t.id=?";args=(track_id,)
            elif kind=="ask" and scope=="chapter":
                sql+=" WHERE c.id=?";args=(chapter_id,)
            chapters=self.store.rows(sql,args)
            for ch in chapters:
                try: pages=json.loads(ch["pages"] or "[]")
                except (TypeError,ValueError): pages=[]
                for p in pages:
                    context.append({"title":ch["title"],"track":ch["track_title"],"chapter_id":ch["id"],"page":p.get("page"),"text":p.get("text","")})
            if kind=="suggest" and not context and values.get("import_id"):
                imported=self.pdf_imports.get(str(values["import_id"]),{}).get("chapters",[])
                start=int(values.get("page") or 1);end=int(values.get("end_page") or start)
                for section in imported:
                    for p in section.get("pages",[]):
                        if start<=p.get("page",0)<=end:
                            context.append({"title":section.get("title",title),"track":"","chapter_id":0,
                                "page":p.get("page"),"text":p.get("text","")})
            if kind=="test": work=lambda:ollama_request(url,"/api/tags",timeout=5)
            elif kind=="models": work=lambda:ollama_request(url,"/api/tags",timeout=5)
            elif kind=="suggest":
                excerpt="\n".join(p["text"] for p in context)[:6000]
                work=lambda: _practice_result(url,model,title,excerpt,fallback_model,fallback_url)
            elif kind=="plan":
                excerpt="\n".join(p["text"] for p in context)[:9000]
                plan_title=title or (chapters[0]["title"] if chapters else "Chapter")
                work=lambda: _plan_result(url,model,fallback_model,plan_title,excerpt,fallback_url)
            elif kind=="proof_review":
                excerpt="\n".join(p["text"] for p in context)[:4000]
                proof=str(values.get("proof",""))[:4000]
                work=lambda: _proof_review_result(url,model,title,excerpt,proof,fallback_model,fallback_url)
            elif kind=="recall_questions":
                excerpt="\n".join(p["text"] for p in context)[:4000]
                def work():
                    errors=[]
                    for endpoint,candidate in [(url,model),(fallback_url,fallback_model)]:
                        if not candidate: continue
                        try:
                            raw=ollama_recall_questions(endpoint,candidate,title,excerpt)
                            questions=[__import__('re').sub(r'^\s*(?:[-*]|\d+[.)])\s*','',line).strip() for line in raw.splitlines() if line.strip()]
                            if 3<=len(questions)<=5: return {"questions":questions,"offline":False,"model":candidate}
                            errors.append('Model returned an invalid question set.')
                        except Exception as exc: errors.append(str(exc))
                    raise ValueError('; '.join(errors))
            else:
                question=str(values.get("question","")).strip()
                if not question: raise ValueError("Enter a question.")
                ranked=_rank_context(context,question)
                selected=ranked[:6]
                excerpt="\n\n".join(f"[{p['title']}, p.{p['page']}] {p['text']}" for p in selected)[:12000]
                work=lambda: _answer_result(url,model,fallback_model,question,excerpt,selected,fallback_url)
        else:
            raise ValueError("Unknown background task.")
        key=uuid4().hex
        self.jobs[key]=self.pool.submit(work)
        return key

    def state(self):
        tables = ["goals","shipped","postponements","deep_work","risks","stop_list","reviews",
                  "calendar_tasks","study_tracks","study_chapters","study_missions",
                  "study_projects","study_project_chapters","settings","levels","study_plan",
                  "daily_missions","player_stats","rewards_log","recall_items","inbox"]
        data = {t:self.store.rows("SELECT * FROM "+t) for t in tables}
        excerpts={}
        for row in self.store.rows("SELECT chapter_id,pages FROM chapter_texts"):
            try:
                pages=json.loads(row['pages'] or '[]')
                excerpts[str(row['chapter_id'])]='\n'.join(p.get('text','') for p in pages[:2])[:1800]
            except (TypeError,ValueError): pass
        status={r['key']:r['value'] for r in data['settings'] if r['key'].startswith('track_status_')}
        for t in data['study_tracks']:
            t['campaign_status']=status.get(f"track_status_{t['id']}","Active" if t['active'] else "Queued")
        score,label,days=self.store.diagnostic()
        return dict(data, diagnostic={"score":score,"label":label,"days":days},
                    today=date.today().isoformat(), native_picker=self.window is not None, browser_mode=self.browser_mode, tiers=TIERS, excuses=EXCUSES,
                    questions=QUESTIONS, practice_default=PRACTICE_DEFAULT, safe_lab_default=SAFE_LAB_DEFAULT,
                    onboarding_complete=any(r['key']=='onboarding_complete' and r['value']=='1' for r in data['settings']),
                    chapter_excerpts=excerpts)

    def action(self, name, v):
        s=self.store
        text=lambda key:str(v.get(key,"")).strip()
        number=lambda key:int(v[key])
        today=date.today().isoformat()
        if name=="goal":
            return s.add_goal(text("title"),text("type"),number("tier"),text("deliverable"),
                              text("risk"),bool(v.get("override")))
        if name=="goal_update":
            progress=number("progress")
            if not 0<=progress<=100: raise ValueError("Progress must be between 0 and 100.")
            return s.write("UPDATE goals SET progress=?,risk=? WHERE id=?",(progress,text("risk"),number("id")))
        if name=="goal_edit":
            gid=number("id")
            rows=s.rows("SELECT * FROM goals WHERE id=?",(gid,))
            if not rows: raise ValueError("Goal not found.")
            kind=text("type")
            tier=number("tier")
            progress=number("progress")
            if (kind not in ("Execution / Build","Learning / Prep") or not 1<=tier<=len(TIERS)
                or not 0<=progress<=100 or not text("title") or not text("deliverable")):
                raise ValueError("Check the goal fields.")
            if (rows[0]["status"]=="Active" and kind=="Execution / Build" and
                rows[0]["type"]!=kind and s.active_count()>=2):
                raise ValueError("Pause or ship an active execution priority first.")
            return s.write("UPDATE goals SET title=?,type=?,tier=?,deliverable=?,risk=?,progress=? WHERE id=?",
                (text("title"),kind,tier,text("deliverable"),text("risk"),progress,gid))
        if name=="ship":
            return s.ship(text("title"),number("tier"),text("deliverable"),text("problem"),
                          text("value"),text("proof"),text("risk"),text("skill"),
                          int(v["goal_id"]) if v.get("goal_id") else None)
        if name=="postpone":
            gid=number("id")
            if text("excuse") not in EXCUSES: raise ValueError("Choose an excuse.")
            count=len(s.rows("SELECT id FROM postponements WHERE goal_id=?",(gid,)))+1
            decision=text("decision")
            if count>=2 and decision not in ("date","drop"):
                raise ValueError("Set a hard ship date or drop this goal.")
            hard=date.fromisoformat(text("date")).isoformat() if decision=="date" else None
            with s.db:
                s.db.execute("INSERT INTO postponements(goal_id,excuse,date) VALUES(?,?,?)",(gid,text("excuse"),today))
                s.db.execute("UPDATE goals SET status=?,ship_date=?,reason=? WHERE id=?",
                             ("Dropped" if decision=="drop" else "Active" if hard else "Postponed",hard,text("excuse"),gid))
            s.backup()
            return
        if name=="drop":
            if not text("reason"): raise ValueError("A reason is required.")
            return s.write("UPDATE goals SET status='Dropped',reason=? WHERE id=?",(text("reason"),number("id")))
        if name=="activate":
            gid=number("id")
            goal=s.rows("SELECT * FROM goals WHERE id=?",(gid,))
            if not goal: raise ValueError("Goal not found.")
            if goal[0]["type"]=="Execution / Build" and s.active_count()>=2:
                raise ValueError("Drop or ship an active priority first.")
            return s.write("UPDATE goals SET status='Active' WHERE id=?",(gid,))
        if name=="work":
            minutes=number("minutes")
            if minutes<=0: raise ValueError("Minutes must be positive.")
            return s.write("INSERT INTO deep_work(minutes,type,note,date) VALUES(?,?,?,?)",
                           (minutes,text("type"),text("note"),today))
        if name=="risk":
            level=number("level")
            if not text("action") or not 1<=level<=10: raise ValueError("Enter an action and level 1–10.")
            return s.write("INSERT INTO risks(action,date,level,outcome) VALUES(?,?,?,?)",
                           (text("action"),today,level,text("outcome")))
        if name=="stop":
            if not text("item"): raise ValueError("Enter an item.")
            return s.write("INSERT INTO stop_list(item,date) VALUES(?,?)",(text("item"),today))
        if name=="onboarding_save":
            role=text("role")
            if role not in ("Student","Career Switcher","Self-Taught Builder","Other"): raise ValueError("Choose a learning profile.")
            days=v.get("study_days",[0,1,2,3,4])
            if not isinstance(days,list) or not days or any(int(d) not in range(7) for d in days): raise ValueError("Choose at least one study day.")
            if int(v.get("minutes",45)) not in (30,45,60,90) or text("pace") not in ("Casual","Steady","Hardcore"): raise ValueError("Check the time budget and pace.")
            with s.db:
                prefs={"onboarding_role":role,"onboarding_days":json.dumps(sorted(set(map(int,days)))),"onboarding_minutes":str(int(v.get("minutes",45))),"onboarding_pace":text("pace"),"onboarding_complete":"1"}
                s.db.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",prefs.items())
            s.backup(); return
        if name=="recall_review": return self.campaign.review_recall(number("id"),text("answer"))
        if name=="answer_convert":
            question=text("question")[:500]; answer=text("answer")[:5000]; kind=text("kind")
            if not question or not answer: raise ValueError("A question and answer are required.")
            if kind=="task":
                title=("Study follow-up: "+question)[:120]
                return s.write("INSERT INTO calendar_tasks(title,date,notes) VALUES(?,?,?)",(title,today,answer))
            if kind=="flashcard":
                chapter_id=number("chapter_id")
                if not s.rows("SELECT id FROM study_chapters WHERE id=?",(chapter_id,)): raise ValueError("Choose a cited chapter for this recall card.")
                return s.write("INSERT INTO recall_items(chapter_id,question,answer,due_date) VALUES(?,?,?,?)",
                    (chapter_id,question,answer,today))
            raise ValueError("Choose a task or recall card.")
        if name=="recall_replace":
            questions=v.get('questions',[]);cid=number('chapter_id')
            if not isinstance(questions,list) or not 3<=len(questions)<=5: raise ValueError('Recall question set must contain 3–5 questions.')
            rows=s.rows('SELECT id FROM recall_items WHERE chapter_id=? ORDER BY id',(cid,))
            if not rows: return
            with s.db:
                for i,row in enumerate(rows):
                    if i<len(questions): s.db.execute('UPDATE recall_items SET question=? WHERE id=?',(str(questions[i])[:500],row['id']))
                    else: s.db.execute('UPDATE recall_items SET active=0 WHERE id=?',(row['id'],))
            s.backup();return
        if name=="inbox_add":
            if not text("content"): raise ValueError("Enter a note or question.")
            return s.write("INSERT INTO inbox(content,kind) VALUES(?,?)",(text("content"),text("kind") or "Note"))
        if name=="inbox_convert":
            item=s.rows("SELECT * FROM inbox WHERE id=?",(number("id"),))
            if not item: raise ValueError("Inbox item not found.")
            if text("kind")=="Calendar task":
                s.write("INSERT INTO calendar_tasks(title,date,notes) VALUES(?,?,?)",(item[0]['content'][:120],today,item[0]['content']))
                s.write("UPDATE inbox SET status='Converted' WHERE id=?",(number("id"),));return
            if text("kind")=="Project milestone":
                tid=number('track_id')
                s.write("INSERT INTO study_projects(track_id,title,deliverable) VALUES(?,?,?)",(tid,item[0]['content'][:120],item[0]['content']))
                s.write("UPDATE inbox SET status='Converted' WHERE id=?",(number("id"),));return
            if text("kind")=="Ask AI prompt":
                s.write("UPDATE inbox SET status='Ask AI' WHERE id=?",(number("id"),));return
            raise ValueError('Choose a conversion type.')
        if name=="track_template_import":
            try: template=json.loads(text("template_json"))
            except ValueError: raise ValueError("Template JSON could not be read.")
            if not isinstance(template,dict) or not isinstance(template.get("chapters"),list): raise ValueError("This file is not a My Path track template.")
            chapters=template['chapters']
            entries=[(str(c['title']).strip(),int(c.get('start_page') or 1)) for c in chapters]
            if not entries: raise ValueError("The template contains no chapters.")
            practices=[str(c.get('practice') or PRACTICE_DEFAULT) for c in chapters]
            metadata=template.get('metadata',{}) if isinstance(template.get('metadata',{}),dict) else {}
            tid=self.study.import_track(str(template.get('title') or 'Imported Track'),entries,False,practices,metadata=metadata)
            return tid
        if name=="ship_proof_edit":
            if not text('proof'): raise ValueError('Add a proof link or note.')
            return s.write('UPDATE shipped SET proof=? WHERE id=?',(text('proof'),number('id')))
        if name=="track_template_job": return self.job("export",{"export":"template","id":number("id")})
        if name=="onboarding_reset":
            with s.db: s.db.execute("DELETE FROM settings WHERE key='onboarding_complete'")
            s.backup();return
        if name=="settings_save":
            allowed={"reminders_enabled","reminder_time","grace_day","font_scale","high_contrast","ollama_model","auto_backup_folder","week_start"}
            updates=[(str(k),str(value)) for k,value in v.items() if k in allowed]
            for key,value in updates:
                if key=="reminder_time" and value and not __import__('re').fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value): raise ValueError("Use a 24-hour time such as 09:00.")
                if key=="font_scale" and value not in ("1","1.1","1.2","1.3"): raise ValueError("Choose a supported font scale.")
                if key=="week_start" and value not in tuple(str(i) for i in range(7)): raise ValueError("Choose a day of the week.")
            with s.db: s.db.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",updates)
            s.backup();return
        if name=="restore_zip": return self.restore_zip(text("path"))
        if name=="excuse":
            return s.write("INSERT INTO settings(key,value) VALUES(?,?)",("avoided_excuse_"+datetime.now().isoformat(),text("item")))
        if name=="calendar":
            d=date.fromisoformat(text("date")).isoformat()
            if not text("title"): raise ValueError("Enter an action.")
            return s.write("INSERT INTO calendar_tasks(title,date,notes) VALUES(?,?,?)",(text("title"),d,text("notes")))
        if name=="calendar_update":
            d=date.fromisoformat(text("date")).isoformat()
            if "title" in v:
                if not text("title"): raise ValueError("Enter an action title.")
                return s.write("UPDATE calendar_tasks SET date=?,done=?,title=?,notes=? WHERE id=?",
                    (d,int(bool(v.get("done"))),text("title"),text("notes"),number("id")))
            return s.write("UPDATE calendar_tasks SET date=?,done=? WHERE id=?",(d,int(bool(v.get("done"))),number("id")))
        if name=="review":
            answers=v.get("answers",[])
            if len(answers)!=5: raise ValueError("Five answers are required.")
            evidence={"priorities":s.rows("SELECT title,deliverable FROM goals WHERE status='Active'"),
                      "ships":s.rows("SELECT title,value,proof,date FROM shipped WHERE date>=?",
                                     ((date.today()-timedelta(days=90)).isoformat(),))}
            return s.write("INSERT INTO reviews(date,answers,evidence) VALUES(?,?,?)",
                           (datetime.now().isoformat(timespec="minutes"),json.dumps(answers),json.dumps(evidence)))
        if name=="import_track":
            chapter_data=v.get("chapters",[])
            entries=[(str(c["title"]).strip(),int(c["page"])) for c in chapter_data]
            end_pages=[int(c.get("end_page") or c["page"]) for c in chapter_data]
            active=bool(v.get("active",False))
            if v.get("manual_lines"):
                entries=parse_manual(str(v["manual_lines"]))
                end_pages=[page for _,page in entries]
            extracted=self.pdf_imports.pop(str(v.get("import_id","")),{})
            original=extracted.get("chapters",[])
            texts=[]
            for (_,page),end_page in zip(entries,end_pages):
                pages=[p for section in original for p in section.get("pages",[]) if page<=p.get("page",0)<=end_page]
                texts.append({"pages":pages,"end_page":end_page})
            practices=[str(c.get("practice") or "") for c in chapter_data]
            metadata=v.get("metadata") if isinstance(v.get("metadata"),dict) else {}
            metadata={k:str(metadata.get(k,"")).strip()[:1000] for k in ("study_domain","lab_environment","authorization_note","remediation_focus")}
            metadata["study_domain"]=metadata["study_domain"] or "General"
            return self.study.import_track(text("title"),entries,active,practices or None,texts,metadata)
        if name=="plan_preview": return self.campaign.preview(v)
        if name=="plan_apply": return self.campaign.apply(v)
        if name=="level_reward":
            note=text('note')
            if len(note)>500: raise ValueError('Reward note must be 500 characters or fewer.')
            return s.write('UPDATE levels SET reward_note=? WHERE id=?',(note,number('id')))
        if name=="mission_complete":
            mid=number("id");mission=self.store.rows("SELECT * FROM daily_missions WHERE id=?",(mid,))
            if not mission: raise ValueError("Mission not found.")
            m=mission[0];result=self.campaign.complete(mid,bool(v.get("study_done")),bool(v.get("practice_done")),text("proof"))
            if m['mission_type'] in ("Practice","Boss Project") and m['chapter_id']:
                self.study.checklist(m['chapter_id'],True,True,text("proof"),text("proof"))
                try: self.study.complete(m['chapter_id'])
                except ValueError: pass
            return result
        if name=="track_status":
            tid=number("id"); status=text("status")
            if status not in ("Active","Queued","Paused","Completed"): raise ValueError("Invalid campaign status.")
            if status=="Active": self.study.set_track(tid,True)
            else: s.write("UPDATE study_tracks SET active=0 WHERE id=?",(tid,))
            with s.db: s.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(f"track_status_{tid}",status))
            s.backup(); return
        if name=="track_delete":
            tid=number("id")
            with s.db:
                s.db.execute("DELETE FROM daily_missions WHERE track_id=? AND status<>'Completed'",(tid,))
                s.db.execute("DELETE FROM chapter_texts WHERE chapter_id IN (SELECT id FROM study_chapters WHERE track_id=?)",(tid,))
                s.db.execute("DELETE FROM study_missions WHERE chapter_id IN (SELECT id FROM study_chapters WHERE track_id=?)",(tid,))
                s.db.execute("DELETE FROM study_project_chapters WHERE chapter_id IN (SELECT id FROM study_chapters WHERE track_id=?)",(tid,))
                s.db.execute("DELETE FROM study_projects WHERE track_id=?",(tid,))
                s.db.execute("DELETE FROM study_chapters WHERE track_id=?",(tid,))
                s.db.execute("DELETE FROM levels WHERE track_id=?",(tid,))
                s.db.execute("DELETE FROM study_tracks WHERE id=?",(tid,))
            s.backup();return
        if name=="ollama_settings":
            from urllib.parse import urlsplit
            urls={"ollama_url":text("url"),"ollama_fallback_url":text("fallback_url") or text("url")}
            for value in urls.values():
                p=urlsplit(value)
                if (p.scheme not in ("http","https") or p.hostname not in ("localhost","127.0.0.1","::1")
                    or p.username or p.password or p.query or p.fragment or p.path not in ("","/")):
                    raise ValueError("Use local Ollama URLs for the Muse and Qwen slots.")
                _=p.port
            if not text("model"): raise ValueError("Enter a model name.")
            with s.db:
                s.db.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                    [(key,value) for key,value in urls.items()]+[("ollama_model",text("model")),("ollama_fallback_model",text("fallback_model") or "qwen2.5-coder:3b")])
            s.backup()
            return
        if name=="suggest_save":
            if not text("practice"): raise ValueError("Suggestion is empty.")
            return s.write("UPDATE study_chapters SET practice=? WHERE id=? AND practice=?",
                (text("practice"),number("id"),text("previous")))
        if name=="plan_save": return self.study.save_plan(text("title"),text("plan"),int(v["track_id"]) if v.get("track_id") else None,int(v["chapter_id"]) if v.get("chapter_id") else None)
        if name=="track":
            return self.study.track(text("title"),True,{k:text(k)[:1000] for k in ("study_domain","lab_environment","authorization_note","remediation_focus")})
        if name=="track_edit":
            tid=number("id")
            return s.write("UPDATE study_tracks SET study_domain=?,lab_environment=?,authorization_note=?,remediation_focus=? WHERE id=?",
                (text("study_domain") or "General",text("lab_environment")[:1000],text("authorization_note")[:1000],text("remediation_focus")[:1000],tid))
        if name=="track_active":
            tid=number("id"); active=bool(v.get("active"));self.study.set_track(tid,active)
            with s.db: s.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(f"track_status_{tid}","Active" if active else "Paused"))
            s.backup();return
        if name=="chapter":
            return self.study.chapter(number("track_id"),text("title"),text("pages"),text("study"),text("practice"),text("date"),
                {k:text(k)[:1000] for k in ("study_domain","lab_environment","authorization_note","remediation_focus")})
        if name=="chapter_edit":
            if not all(text(k) for k in ("title","pages","study","practice")): raise ValueError("All fields are required.")
            return s.write("UPDATE study_chapters SET title=?,pages=?,study=?,practice=?,study_domain=?,lab_environment=?,authorization_note=?,remediation_focus=? WHERE id=?",
                           (text("title"),text("pages"),text("study"),text("practice"),text("study_domain") or "General",text("lab_environment"),text("authorization_note"),text("remediation_focus"),number("id")))
        if name=="checklist":
            return self.study.checklist(number("id"),bool(v.get("study_done")),bool(v.get("practice_done")),text("proof"),text("notes"))
        if name=="complete_chapter":
            cid=number("id");self.study.complete(cid);self.campaign.create_recall(cid);return
        if name=="move_chapter":
            return self.study.reschedule(number("id"),text("date"),bool(v.get("postpone")),text("decision") or None)
        if name=="project":
            return self.study.project(number("track_id"),text("title"),text("deliverable"),[int(i) for i in v["chapters"]])
        raise ValueError("Unknown action.")

    def proof(self):
        lines=["# Proof of Work",""]
        for r in self.store.rows("SELECT * FROM shipped ORDER BY date DESC,id DESC"):
            lines.extend(["## "+r["title"],""])
            for key in ("date","deliverable","problem","value","proof","risk","skill"):
                lines.append("- "+key.title()+": "+str(r[key] or ""))
            lines.append("")
        return "\n".join(lines)

    def track_template(self,track_id):
        track=self.store.rows("SELECT * FROM study_tracks WHERE id=?",(track_id,))
        if not track: raise ValueError("Track not found.")
        chapters=self.store.rows("SELECT chapter_no,title,pages,start_page,study,practice FROM study_chapters WHERE track_id=? ORDER BY COALESCE(chapter_no,id),id",(track_id,))
        levels=[{"level_no":i//3+1,"chapter_titles":[c['title'] for c in chapters[i:i+3]]} for i in range(0,len(chapters),3)]
        return {"format":"growth-system-track-template-v1","title":track[0]['title'],
                "metadata":{k:track[0].get(k,'') for k in ("study_domain","lab_environment","authorization_note","remediation_focus")},
                "chapters":chapters,"levels":levels}

    def portfolio_markdown(self):
        stats=self.store.rows("SELECT * FROM player_stats WHERE id=1")[0]
        lines=["# Portfolio Summary","",f"Rank: {stats['title']} · {stats['total_xp']} XP","", "## Shipped work",""]
        for item in self.store.rows("SELECT * FROM shipped ORDER BY date DESC"):
            lines += [f"### {item['title']}",f"- Date: {item['date']}",f"- Deliverable: {item['deliverable']}",f"- Value: {item['value']}",f"- Proof: {item['proof']}",f"- Skills: {item['skill']}",""]
        lines += ["## Calculated risks",""]
        for risk in self.store.rows("SELECT * FROM risks ORDER BY date DESC"):
            lines.append(f"- {risk['date']}: {risk['action']} (discomfort {risk['level']}/10) — {risk['outcome']}")
        return "\n".join(lines)

    def weekly_report(self):
        settings={r['key']:r['value'] for r in self.store.rows("SELECT key,value FROM settings")}
        try: week_start=int(settings.get('week_start','0'))
        except (TypeError,ValueError): week_start=0
        if week_start not in range(7): week_start=0
        start=date.today()-timedelta(days=(date.today().weekday()-week_start)%7)
        end=start+timedelta(days=6)
        ships=self.store.rows("SELECT * FROM shipped WHERE date BETWEEN ? AND ? ORDER BY date",(start.isoformat(),end.isoformat()))
        work=self.store.rows("SELECT * FROM deep_work WHERE date BETWEEN ? AND ? ORDER BY date",(start.isoformat(),end.isoformat()))
        lines=[f"# Weekly Ship Report · {start.isoformat()} to {end.isoformat()}","","## Shipped",""]
        lines += [f"- {x['title']}: {x['value']} · proof: {x['proof']}" for x in ships] or ["- No shipped items recorded this week."]
        lines += ["","## Deep work",f"- {sum(x['minutes'] for x in work if x['type']=='Production / Building')} production minutes","","## Next week's focus","- Choose one concrete deliverable and schedule the next practice session."]
        return "\n".join(lines)

    def restore_zip(self,source):
        src=safe_dialog_path(source,{".zip"})
        if src.stat().st_size>100_000_000: raise ValueError("Backup ZIP is missing or too large.")
        temp=self.store.path.with_suffix('.restore.tmp')
        try:
            with zipfile.ZipFile(src) as archive:
                if len(archive.infolist())>1000: raise ValueError("Backup ZIP contains too many files.")
                corrupt=archive.testzip()
                if corrupt: raise ValueError("Backup ZIP failed its integrity check.")
                if 'growth_system.backup.json' in archive.namelist():
                    json_info=archive.getinfo('growth_system.backup.json')
                    if json_info.file_size>100_000_000: raise ValueError("Backup JSON is too large.")
                    try:
                        backup_json=json.loads(archive.read(json_info))
                        if not isinstance(backup_json,dict): raise ValueError
                    except (ValueError,UnicodeDecodeError): raise ValueError("Backup JSON could not be validated.")
                info=archive.getinfo('growth_system.db')
                if info.file_size>500_000_000: raise ValueError("Database in the backup is too large.")
                with archive.open(info) as incoming,temp.open('wb') as outgoing: shutil.copyfileobj(incoming,outgoing)
            import sqlite3
            check=sqlite3.connect(temp)
            try:
                if check.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError("Backup database failed its integrity check.")
                version=check.execute('PRAGMA user_version').fetchone()[0]
                if version>SCHEMA_VERSION: raise ValueError("This backup was created by a newer My Path version.")
                names={r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {'goals','settings','study_tracks','study_chapters'}.issubset(names): raise ValueError("This ZIP is not a My Path backup.")
            finally: check.close()
            db_path=self.store.path;self.store.backup();self.store.close();self.store.db=None
            shutil.copy2(db_path,db_path.with_suffix('.pre-restore.db'))
            os.replace(temp,db_path)
            self.store=Store(db_path);self.study=StudyStore(self.store);self.campaign=CampaignStore(self.store)
            return
        except Exception as exc:
            temp.unlink(missing_ok=True)
            if getattr(self.store,'db',None) is None:
                self.store=Store(db_path);self.study=StudyStore(self.store);self.campaign=CampaignStore(self.store)
            import sqlite3
            if isinstance(exc,(zipfile.BadZipFile,KeyError,sqlite3.DatabaseError)):
                raise ValueError("The selected ZIP backup is invalid or missing its My Path database.") from exc
            raise

class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type, filename=None):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        if filename: self.send_header("Content-Disposition",'attachment; filename="'+filename+'"')
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, value):
        self.send(status,json.dumps(value,ensure_ascii=False).encode("utf-8"),"application/json; charset=utf-8")

    def do_GET(self):
        path=urlparse(self.path).path
        if (path.startswith("/api/") or path.startswith("/export/")) and self.headers.get("X-Growth-Token")!=TOKEN:
            return self.json(403,{"error":"Request rejected."})
        if path.startswith("/api/job/"):
            key=path.rsplit("/",1)[-1]
            future=self.server.service.jobs.get(key)
            if future is None: return self.json(404,{"error":"Unknown task."})
            if not future.done(): return self.json(200,{"pending":True})
            self.server.service.jobs.pop(key,None)
            try:
                result=future.result()
                if isinstance(result,dict) and "chapters" in result:
                    self.server.service.pdf_imports[key]=result
                    result={"title":result["title"],"import_id":key,
                            "entries":[{"title":c["title"],"page":c["page"],"end_page":c["end_page"]} for c in result["chapters"]]}
                return self.json(200,{"result":result})
            except Exception as exc: return self.json(200,{"error":str(exc)})
        if path=="/api/state": return self.json(200,self.server.service.state())
        if path=="/export/backup":
            return self.send(200,json.dumps(self.server.service.store.backup(),indent=2,ensure_ascii=False).encode(),
                             "application/json","growth-backup.json")
        if path=="/export/proof":
            return self.send(200,self.server.service.proof().encode(),"text/markdown; charset=utf-8","proof_of_work.md")
        if path=="/export/track":
            try:
                tid=int(parse_qs(urlparse(self.path).query)["id"][0])
                return self.send(200,self.server.service.study.markdown(tid).encode(),"text/markdown; charset=utf-8","Proof_of_Work.md")
            except (KeyError,ValueError,IndexError): return self.json(400,{"error":"Track not found."})
        files={"/":"index.html","/app.js":"app.js","/style.css":"style.css","/styles.css":"styles.css","/pdf_reader.js":"pdf_reader.js","/study_import.js":"study_import.js","/icon.png":"icon.png","/icon.ico":"icon.ico"}
        if path not in files: return self.json(404,{"error":"Not found."})
        file=WEB/files[path]
        body=file.read_bytes()
        if path=="/": body=body.replace(b"__GROWTH_API_TOKEN__",TOKEN.encode("ascii"))
        self.send(200,body,(mimetypes.guess_type(file.name)[0] or "text/plain")+"; charset=utf-8")

    def do_POST(self):
        if self.path!="/api/action" or self.headers.get("X-Growth-Token")!=TOKEN:
            return self.json(403,{"error":"Request rejected."})
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=250_000_000: raise ValueError("Invalid request size.")
            payload=json.loads(self.rfile.read(length))
            if payload["action"]=="quit_browser" and self.server.service.browser_mode:
                self.json(200,{"ok":True})
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            if payload["action"]=="job":
                key=self.server.service.job(payload["values"]["kind"],payload["values"])
                return self.json(200,{"key":key})
            result=self.server.service.action(payload["action"],payload.get("values",{}))
            self.json(200,{"ok":True,"result":result})
        except (ValueError,KeyError,TypeError) as exc:
            self.json(400,{"error":str(exc)})

    def log_message(self,format,*args):
        pass

def run_app(browser=False):
    # SQLite is created and used on the server thread.
    server=HTTPServer(("127.0.0.1",0),Handler)
    ready=threading.Event()
    startup_errors=[]
    def serve():
        try:
            server.service=Service(DATA_ROOT/"growth_system.db")
        except Exception as exc:
            startup_errors.append(exc)
            ready.set()
            return
        ready.set()
        try:
            server.serve_forever()
        finally:
            server.service.pool.shutdown(wait=False, cancel_futures=True)
            server.service.store.close()
            server.server_close()
    thread=threading.Thread(target=serve,daemon=True)
    thread.start()
    ready.wait()
    if startup_errors:
        server.server_close()
        raise startup_errors[0]
    server.service.browser_mode=browser
    url=f"http://127.0.0.1:{server.server_port}"
    print("My Path is running at "+url,flush=True)
    try:
        if browser:
            webbrowser.open(url)
            print("Browser mode is running. Press Ctrl+C to stop.",flush=True)
            while thread.is_alive():
                thread.join(1)
        else:
            import webview
            icon=next((str(p) for p in (WEB/"icon.ico",WEB/"icon.png",ROOT/"GrowthSystem.ico") if p.is_file()),None)
            if os.name=="nt":
                try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OpenAI.GrowthSystem.5Year")
                except Exception: pass
            window=webview.create_window("My Path",url,width=1280,height=820,
                min_size=(1100,720),resizable=True,background_color="#111315")
            if window is None:
                raise RuntimeError("Could not create the desktop window.")
            server.service.window=window
            webview.start(**({"icon":icon} if icon else {}))
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        thread.join()
        server.server_close()

def main():
    lock=InstanceLock(DATA_ROOT/".growth-system.lock")
    if not lock.acquire():
        print("My Path is already running.",flush=True)
        if os.name=="nt" and sys.stdout is None:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,"My Path is already running.","My Path",0x40)
        return
    try:
        run_app(browser="--browser" in sys.argv)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        if os.name=="nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,
                "My Path could not start. Check growth-launch.log in the app data folder.\n\n"+str(exc),
                "My Path",0x10)
        else:
            raise
    finally:
        lock.close()

if __name__=="__main__": main()

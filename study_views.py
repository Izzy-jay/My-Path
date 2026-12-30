import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import date, timedelta
from pathlib import Path
from study_store import StudyStore, PRACTICE_DEFAULT
from study_import_views import StudyImportViews

class StudyViews(StudyImportViews):
    def study_init(self):
        self.study = StudyStore(self.store)
        self.study_track = None
        self.study_day = date.today()

    def study_view(self, page):
        self.title(page,"Manual Study Planner","Create your own tracks, chapters and daily practice checklists.")
        tracks=self.study.rows("SELECT * FROM study_tracks ORDER BY id")
        labels=[str(t["id"])+" · "+t["title"]+(" (paused)" if not t["active"] else "") for t in tracks]
        if not any(t["id"]==self.study_track for t in tracks):
            self.study_track=tracks[0]["id"] if tracks else None
        bar=ttk.Frame(page)
        bar.pack(fill="x",pady=5)
        if tracks:
            choice=ttk.Combobox(bar,values=labels,state="readonly",width=38)
            choice.current(next(i for i,t in enumerate(tracks) if t["id"]==self.study_track))
            choice.pack(side="left")
            def select(_):
                self.study_track=tracks[choice.current()]["id"]
                self.refresh()
            choice.bind("<<ComboboxSelected>>",select)
        ttk.Button(bar,text="+ Track",command=lambda:self.run(self.study_new_track)).pack(side="left",padx=5)
        if tracks:
            track=next(t for t in tracks if t["id"]==self.study_track)
            ttk.Button(bar,text="Pause" if track["active"] else "Activate",
                command=lambda:self.run(lambda:self.study.set_track(track["id"],not track["active"]))).pack(side="left")
        self.actions(page,[("Import PDF TOC",self.import_pdf),("Ollama settings",self.ollama_settings),("+ Chapter",self.study_new_chapter),("Create project",self.study_project),
            ("Export track proof",self.study_export)])
        if self.study_track is not None and self.study.warning(self.study_track):
            ttk.Label(page,text="Preparation Trap: three study-only chapters. Complete a practice task.",
                foreground="#B45309").pack(anchor="w",pady=6)
        chapters=self.study.rows("SELECT * FROM study_chapters WHERE track_id=? ORDER BY id",(self.study_track,))
        self.actions(page,[("Edit chapter",lambda:self.study_edit(tree)),("Complete chapter",lambda:self.study_complete(tree))])
        tree=self.table(page,["title","pages","status","suggest"],[dict(c,suggest="Suggest Practice Task") for c in chapters])
        def suggest_cell(event):
            row=tree.identify_row(event.y)
            if row and tree.identify_column(event.x)=="#4":
                tree.selection_set(row)
                self.run(lambda:self.suggest_chapter(tree))
        tree.bind("<ButtonRelease-1>",suggest_cell)
        ttk.Label(page,text="Projects").pack(anchor="w")
        self.table(page,["title","deliverable"],self.study.rows("SELECT * FROM study_projects WHERE track_id=?",(self.study_track,)))

    def study_new_track(self):
        def save(v):
            self.study_track=self.study.track(v["Track title"])
        self.form("New track",[("Track title","",None)],save)

    def study_require_track(self):
        if self.study_track is None: raise ValueError("Create a track first.")

    def study_new_chapter(self):
        self.study_require_track()
        tid=self.study_track
        self.form("New chapter",[("Title","",None),("Page range","",None),("Study task","",None),
            ("Practice task",PRACTICE_DEFAULT,None),("Date YYYY-MM-DD",self.study_day.isoformat(),None)],
            lambda v:self.study.chapter(tid,v["Title"],v["Page range"],v["Study task"],v["Practice task"],v["Date YYYY-MM-DD"]))

    def study_selected(self, tree):
        ids=tree.selection()
        if not ids: raise ValueError("Select a chapter.")
        return int(ids[0])

    def study_edit(self,tree):
        cid=self.study_selected(tree)
        c=self.study.rows("SELECT * FROM study_chapters WHERE id=?",(cid,))[0]
        def save(v):
            if not all(v.values()): raise ValueError("All chapter fields are required.")
            self.store.write("UPDATE study_chapters SET title=?,pages=?,study=?,practice=? WHERE id=?",
                (v["Title"],v["Pages"],v["Study"],v["Practice"],cid))
        self.form("Edit chapter",[("Title",c["title"],None),("Pages",c["pages"],None),
            ("Study",c["study"],None),("Practice",c["practice"],None)],save)

    def study_complete(self,tree):
        self.study.complete(self.study_selected(tree))

    def study_project(self):
        self.study_require_track()
        tid=self.study_track
        chapters=self.study.rows("SELECT c.* FROM study_chapters c LEFT JOIN study_project_chapters p ON p.chapter_id=c.id WHERE c.track_id=? AND p.chapter_id IS NULL AND c.status<>'Dropped' ORDER BY c.id",(tid,))
        win=tk.Toplevel(self.root)
        win.title("Create portfolio project")
        frame=ttk.Frame(win,padding=16)
        frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Select 2–3 chapters").pack(anchor="w")
        choices=[]
        for c in chapters:
            var=tk.BooleanVar()
            ttk.Checkbutton(frame,text=c["title"],variable=var).pack(anchor="w")
            choices.append((c["id"],var))
        entries=[]
        for label in ["Project title","Markdown deliverable"]:
            ttk.Label(frame,text=label).pack(anchor="w",pady=(8,0))
            entry=ttk.Entry(frame,width=55)
            entry.pack(fill="x")
            entries.append(entry)
        def save():
            try:
                self.study.project(tid,entries[0].get(),entries[1].get(),[i for i,v in choices if v.get()])
                win.destroy()
                self.refresh()
            except ValueError as e: messagebox.showerror("Check project",str(e),parent=win)
        ttk.Button(frame,text="Save project",command=save).pack(anchor="e",pady=10)
        win.grab_set()

    def study_export(self):
        self.study_require_track()
        path=filedialog.asksaveasfilename(defaultextension=".md",initialfile=self.study.filename(self.study_track))
        if path: Path(path).write_text(self.study.markdown(self.study_track),encoding="utf-8")

    def missions_view(self,page):
        self.title(page,"Daily Study Checklist","Study and practice are tracked separately.")
        def select(day):
            self.study_day=day
            self.refresh()
        def pick():
            value=simpledialog.askstring("Choose date","YYYY-MM-DD",initialvalue=self.study_day.isoformat())
            if value: select(date.fromisoformat(value))
        self.actions(page,[("< Day",lambda:select(self.study_day-timedelta(days=1))),
            ("Today",lambda:select(date.today())),("Day >",lambda:select(self.study_day+timedelta(days=1))),
            ("Go to date",pick)])
        ttk.Label(page,text=self.study_day.strftime("%A, %B %d, %Y"),style="Title.TLabel").pack(anchor="w")
        missions=self.study.rows("""SELECT m.*,c.title,c.pages,c.study,c.practice,c.proof,c.status,t.title track
            FROM study_missions m JOIN study_chapters c ON c.id=m.chapter_id
            JOIN study_tracks t ON t.id=c.track_id
            WHERE m.date=? AND c.status='Open' AND t.active=1 ORDER BY c.id""",(self.study_day.isoformat(),))
        if not missions: ttk.Label(page,text="No open missions scheduled for this day.").pack(anchor="w",pady=12)
        for m in missions:
            box=ttk.LabelFrame(page,text=m["track"]+" · "+m["title"],padding=10)
            box.pack(fill="x",pady=5)
            ttk.Label(box,text="Pages: "+m["pages"],wraplength=900).pack(anchor="w")
            study=tk.BooleanVar(value=bool(m["study_done"]))
            practice=tk.BooleanVar(value=bool(m["practice_done"]))
            def save_checks(m=m,study=study,practice=practice):
                try:
                    self.study.checklist(m["chapter_id"],study.get(),practice.get(),m["proof"],m["notes"])
                    self.refresh()
                except ValueError as e: messagebox.showerror("Checklist",str(e))
            ttk.Checkbutton(box,text="Study: "+m["study"],variable=study,command=save_checks).pack(anchor="w")
            ttk.Checkbutton(box,text="Practice: "+m["practice"],variable=practice,command=save_checks).pack(anchor="w")
            def proof(m=m):
                self.form("Proof and notes",[("Proof note or path",m["proof"],None),("Notes",m["notes"],None)],
                    lambda v:self.study.checklist(m["chapter_id"],m["study_done"],m["practice_done"],v["Proof note or path"],v["Notes"]))
            def complete(m=m):
                self.study.complete(m["chapter_id"])
            def move(roll=False,m=m):
                self.mission_move(m,roll)
            self.actions(box,[("Proof / notes",proof),("Complete",complete),("Roll over",lambda f=move:f(True)),
                ("Reschedule",lambda f=move:f(False))])
        if any(self.study.warning(t["id"]) for t in self.study.rows("SELECT id FROM study_tracks WHERE active=1")):
            ttk.Label(page,text="Preparation Trap: stop reading and complete a practice task.",
                foreground="#B45309").pack(anchor="w")

    def mission_move(self,m,roll):
        target=(self.study_day+timedelta(days=1)).isoformat()
        if not roll:
            target=simpledialog.askstring("Reschedule","Date YYYY-MM-DD",initialvalue=target)
            if not target:return
        date.fromisoformat(target)
        if m["postponed"]>=1:
            choice=messagebox.askyesnocancel("Practice required",
                "Have you completed a minimum 30-minute practice slice today?\nYes: record slice. No: deliberately drop chapter.")
            if choice is None:return
            if choice:
                minutes=simpledialog.askinteger("Practice slice","Minutes completed (minimum 30)",minvalue=30)
                if minutes is None:return
                self.store.write("UPDATE study_missions SET slice_minutes=slice_minutes+? WHERE chapter_id=?",(minutes,m["chapter_id"]))
                decision="slice"
            else:
                decision="drop"
        else: decision=None
        self.study.reschedule(m["chapter_id"],target,True,decision)
        self.refresh()

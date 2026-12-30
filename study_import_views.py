from datetime import date
from pathlib import Path
from queue import Queue, Empty
from threading import Thread
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from pdf_toc import parse_pdf, parse_manual
from local_ollama import request, suggest
from study_store import PRACTICE_DEFAULT
from theme import BG, INPUT, TEXT, ACCENT, MUTED


class StudyImportViews:
    def study_background(self, work, done, failed, owner=None):
        results=Queue()
        def worker():
            try:
                results.put((True,work()))
            except Exception as exc:
                results.put((False,str(exc)))
        Thread(target=worker,daemon=True).start()
        def poll():
            if owner is not None and not owner.winfo_exists():
                return
            try:
                ok,value=results.get_nowait()
            except Empty:
                self.root.after(100,poll)
                return
            (done if ok else failed)(value)
        self.root.after(100,poll)

    def study_notice(self, text):
        win=tk.Toplevel(self.root)
        win.title("Study Planner")
        win.transient(self.root)
        ttk.Label(win,text=text,wraplength=420,padding=14).pack()
        win.after(8000,win.destroy)

    def ollama_config(self):
        settings={r["key"]:r["value"] for r in self.store.rows(
            "SELECT * FROM settings WHERE key IN ('ollama_url','ollama_model')")}
        return settings.get("ollama_url","http://localhost:11434"),settings.get("ollama_model","llama3")

    def ollama_settings(self):
        url,model=self.ollama_config()
        win=tk.Toplevel(self.root)
        win.title("Ollama settings")
        win.configure(bg=BG)
        win.transient(self.root)
        frame=ttk.Frame(win,padding=18)
        frame.pack(fill="both",expand=True)
        u=tk.StringVar(value=url)
        m=tk.StringVar(value=model)
        for label,var in [("Ollama URL",u),("Model name",m)]:
            ttk.Label(frame,text=label).pack(anchor="w",pady=(7,2))
            ttk.Entry(frame,textvariable=var,width=48).pack(fill="x")
        status=ttk.Label(frame,text="",style="Muted.TLabel",wraplength=420)
        status.pack(anchor="w",pady=8)
        def validate():
            from urllib.parse import urlsplit
            p=urlsplit(u.get().strip())
            if (p.scheme not in ("http","https") or p.hostname not in ("localhost","127.0.0.1","::1")
                or p.username or p.password or p.query or p.fragment or p.path not in ("","/")):
                raise ValueError("Use a local Ollama URL.")
            _=p.port
            if not m.get().strip():
                raise ValueError("Enter a model name.")
        def test():
            try:
                validate()
            except ValueError as exc:
                status.configure(text=str(exc))
                return
            status.configure(text="Testing connection…")
            address=u.get().strip()
            self.study_background(lambda:request(address,"/api/tags",timeout=5),
                lambda _:status.configure(text="Connected to Ollama."),
                lambda e:status.configure(text="Connection warning: "+e),win)
        def save():
            try:
                validate()
                with self.store.db:
                    self.store.db.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                        [("ollama_url",u.get().strip()),("ollama_model",m.get().strip())])
                self.store.backup()
                win.destroy()
            except ValueError as exc:
                status.configure(text=str(exc))
        buttons=ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons,text="Test connection",command=test).pack(side="left")
        ttk.Button(buttons,text="Save",style="Primary.TButton",command=save).pack(side="right")

    def suggest_chapter(self,tree):
        cid=self.study_selected(tree)
        chapter=self.study.rows("SELECT * FROM study_chapters WHERE id=?",(cid,))[0]
        url,model=self.ollama_config()
        def done(value):
            # Preserve changes made while the request was running.
            self.store.write("UPDATE study_chapters SET practice=? WHERE id=? AND practice=?",
                             (value,cid,chapter["practice"]))
            self.refresh()
        self.study_background(lambda:suggest(url,model,chapter["title"]),done,
            lambda e:self.study_notice("Ollama unavailable. Existing practice task retained. "+e),self.root)

    def import_pdf(self):
        filename=filedialog.askopenfilename(parent=self.root,filetypes=[("PDF files","*.pdf")])
        if not filename:
            return
        def parsed(entries):
            if entries:
                self.pdf_preview(Path(filename).stem,entries)
            else:
                manual("No bookmarks or chapter headings were found.")
        def manual(reason):
            messagebox.showwarning("PDF import",reason+" Paste chapter lines to continue.",parent=self.root)
            self.pdf_manual(Path(filename).stem)
        self.study_background(lambda:parse_pdf(filename),parsed,manual,self.root)

    def pdf_manual(self, title):
        win=tk.Toplevel(self.root)
        win.title("Paste chapters")
        win.transient(self.root)
        frame=ttk.Frame(win,padding=16)
        frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Enter one Title | Page per line.").pack(anchor="w")
        box=tk.Text(frame,width=60,height=12,bg=INPUT,fg=TEXT,insertbackground=TEXT)
        box.pack(fill="both",expand=True,pady=8)
        def preview():
            try:
                entries=parse_manual(box.get("1.0","end"))
                win.destroy()
                self.pdf_preview(title,entries)
            except ValueError as exc:
                messagebox.showwarning("Check chapters",str(exc),parent=win)
        ttk.Button(frame,text="Preview",command=preview).pack(anchor="e")

    def pdf_preview(self,title,entries):
        win=tk.Toplevel(self.root)
        win.title("Preview PDF chapters")
        win.transient(self.root)
        frame=ttk.Frame(win,padding=16)
        frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Toggle entries by clicking the first column. Double-click a title to edit.").pack(anchor="w")
        holder=ttk.Frame(frame)
        holder.pack(fill="both",expand=True,pady=8)
        tree=ttk.Treeview(holder,columns=("use","title","page"),show="headings",height=14,selectmode="extended")
        for col,label,width in [("use","Include",70),("title","Title",390),("page","Page",70)]:
            tree.heading(col,text=label)
            tree.column(col,width=width)
        scroll=ttk.Scrollbar(holder,orient="vertical",command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left",fill="both",expand=True)
        scroll.pack(side="right",fill="y")
        for i,(name,page) in enumerate(entries):
            tree.insert("","end",iid=str(i),values=("☑",name,page))
        suggestions={}
        def click(event):
            row=tree.identify_row(event.y)
            if row and tree.identify_column(event.x)=="#1":
                vals=list(tree.item(row,"values"))
                vals[0]="☐" if vals[0]=="☑" else "☑"
                tree.item(row,values=vals)
        def edit(event):
            row=tree.identify_row(event.y)
            if not row or tree.identify_column(event.x)!="#2":
                return
            vals=list(tree.item(row,"values"))
            name=simpledialog.askstring("Edit title","Chapter title",initialvalue=vals[1],parent=win)
            if name and name.strip():
                vals[1]=name.strip()
                tree.item(row,values=vals)
                suggestions.pop(row,None)
        tree.bind("<Button-1>",click,add="+")
        tree.bind("<Double-1>",edit)
        status=ttk.Label(frame,text="",style="Muted.TLabel")
        status.pack(anchor="w")
        def generate():
            selected=[(r,tree.item(r,"values")[1]) for r in tree.selection()
                      if tree.item(r,"values")[0]=="☑"]
            if not selected:
                status.configure(text="Select included rows to suggest tasks.")
                return
            url,model=self.ollama_config()
            status.configure(text="Requesting suggestions…")
            def work():
                results=[]
                for row,name in selected:
                    try:
                        results.append((row,name,suggest(url,model,name),None))
                    except Exception as exc:
                        results.append((row,name,None,str(exc)))
                return results
            def done(results):
                failures=0
                for row,name,value,error in results:
                    if error:
                        failures+=1
                    elif tree.item(row,"values")[1]==name:
                        suggestions[row]=value
                status.configure(text=f"Suggestions ready: {len(results)-failures}. Warnings: {failures}.")
            self.study_background(work,done,lambda e:status.configure(text="Warning: "+e),win)
        def save():
            chosen=[(tree.item(r,"values")[1],int(tree.item(r,"values")[2]),
                     suggestions.get(r,PRACTICE_DEFAULT)) for r in tree.get_children()
                    if tree.item(r,"values")[0]=="☑"]
            if not chosen:
                status.configure(text="Include at least one chapter.")
                return
            active=len(self.study.rows("SELECT id FROM study_tracks WHERE active=1"))<2
            if not active and not messagebox.askyesno("Track limit",
                "Two tracks are active. Import this track paused?",parent=win):
                return
            try:
                self.study_track=self.study.import_track(title,[(n,p) for n,p,_ in chosen],active,
                                                         [s for _,_,s in chosen])
                win.destroy()
                self.refresh()
            except ValueError as exc:
                status.configure(text=str(exc))
        buttons=ttk.Frame(frame)
        buttons.pack(fill="x",pady=(8,0))
        ttk.Button(buttons,text="Suggest Selected with Ollama",command=generate).pack(side="left")
        ttk.Button(buttons,text="Import",style="Primary.TButton",command=save).pack(side="right")

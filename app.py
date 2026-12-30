import tkinter as tk

from tkinter import ttk, messagebox, simpledialog, filedialog

from pathlib import Path

from datetime import date, datetime, timedelta

import json

from store import Store, TIERS, EXCUSES
from study_views import StudyViews
from activity_chart import ActivityChart
from theme import Shell, NAV, apply_theme, card, BG, SIDE, CARD, INPUT, BORDER, TEXT, MUTED, ACCENT, WARN, DANGER, GOOD



ROOT = Path(__file__).resolve().parent

QUESTIONS = ["What did I finish?", "What did I build?", "What did I learn by doing?", "What measurable value did I create?", "What am I deliberately stopping?"]



class App(StudyViews):

    def __init__(self, root):

        self.root = root

        self.store = Store(ROOT / "growth_system.db")
        self.study_init()

        root.title("My Path")

        root.geometry("1280x800")
        root.minsize(1024, 680)
        apply_theme(root)
        self.current_page = "Dashboard"
        self.shell = Shell(root, self.go)
        self.pages = {name:ttk.Frame(self.shell.inner,padding=(26,22)) for name,_ in NAV}
        self.go("Dashboard")
        root.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):

        self.store.close()

        self.root.destroy()



    def go(self, name):
        if name not in self.pages:
            return
        self.pages[self.current_page].pack_forget()
        self.current_page = name
        self.pages[name].pack(fill="both",expand=True)
        self.shell.select(name)
        self.refresh()

    def title(self, page, title, subtitle=""):
        ttk.Label(page,text=title,style="Title.TLabel").pack(anchor="w",pady=(0,3))
        if subtitle:
            ttk.Label(page,text=subtitle,style="Muted.TLabel",wraplength=900).pack(anchor="w",pady=(0,16))

    def actions(self, page, actions):
        bar=ttk.Frame(page)
        bar.pack(fill="x",pady=(8,12))
        row=ttk.Frame(bar)
        row.pack(fill="x")
        used=0
        for index,(label,fn) in enumerate(actions):
            size=len(label)+5
            if used and used+size>70:
                row=ttk.Frame(bar)
                row.pack(fill="x",pady=(5,0))
                used=0
            style="Primary.TButton" if index==0 and (label.startswith(("+","New","Add","Start","Log")) or label=="Save review") else "Danger.TButton" if label in ("Drop","Delete") else "TButton"
            ttk.Button(row,text=label,style=style,cursor="hand2",
                command=lambda f=fn:self.run(f)).pack(side="left",padx=(0,7))
            used+=size

    def run(self, fn):

        try:

            fn()

            self.refresh()

        except (ValueError, OSError, TypeError) as e:

            messagebox.showerror("Could not complete action", str(e))



    def form(self, title, fields, callback):

        win = tk.Toplevel(self.root)

        win.title(title)

        win.transient(self.root)

        win.configure(bg=BG)

        frame = ttk.Frame(win, padding=18)

        frame.pack(fill="both", expand=True)

        values = {}

        for label, default, choices in fields:

            ttk.Label(frame, text=label).pack(anchor="w", pady=(7,2))

            var = tk.StringVar(value=str(default))

            values[label] = var

            widget = ttk.Combobox(frame, textvariable=var, values=choices, state="readonly", width=52) if choices else ttk.Entry(frame, textvariable=var, width=55)

            widget.pack(fill="x")

            if len(values)==1:

                widget.focus_set()

        def submit():

            try:

                callback({k:v.get().strip() for k,v in values.items()})

                win.destroy()

                self.refresh()

            except (ValueError, OSError) as e:

                messagebox.showerror("Check input", str(e), parent=win)

        ttk.Button(frame, text="Save", style="Primary.TButton", command=submit).pack(anchor="e", pady=12)

        win.bind("<Return>", lambda _:submit())

        win.bind("<Escape>", lambda _:win.destroy())

        win.grab_set()



    def table(self, page, columns, rows):
        frame=card(page)
        frame.pack(fill="both",expand=True,pady=(4,12))
        if not rows:
            ttk.Label(frame,text="No entries yet.",style="CardMuted.TLabel").pack(pady=18)
        holder=ttk.Frame(frame)
        holder.pack(fill="both",expand=True)
        tree=ttk.Treeview(holder,columns=columns,show="headings",height=9,selectmode="browse")
        for c in columns:
            tree.heading(c,text=c.replace("_"," ").upper())
            tree.column(c,width=140,minwidth=90,stretch=True)
        tree.tag_configure("even",background=CARD)
        tree.tag_configure("odd",background=INPUT)
        for index,row in enumerate(rows):
            tree.insert("","end",iid=str(row.get("id","")) if "id" in row else "",
                values=[row.get(c,"") for c in columns],tags=("even" if index%2==0 else "odd",))
        vertical=ttk.Scrollbar(holder,orient="vertical",command=tree.yview)
        horizontal=ttk.Scrollbar(holder,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        holder.columnconfigure(0,weight=1)
        holder.rowconfigure(0,weight=1)
        tree.grid(row=0,column=0,sticky="nsew")
        vertical.grid(row=0,column=1,sticky="ns")
        horizontal.grid(row=1,column=0,sticky="ew")
        if not rows: tree.configure(height=1)
        return tree

    def refresh(self):

        name = self.current_page

        page = self.pages[name]

        for child in page.winfo_children():

            child.destroy()

        rows = self.store.rows

        if name == "Dashboard":
            self.dashboard_view(page)
        elif name == "Priorities":

            self.title(page, "Priorities", "Keep two execution goals active. Every goal needs a concrete deliverable.")

            selected = [None]

            def get():

                ids=tree.selection()

                if not ids: raise ValueError("Select a goal first.")

                return rows("SELECT * FROM goals WHERE id=?", (ids[0],))[0]

            def progress():

                g=get()

                self.form("Update progress",[("Progress %",g["progress"],None)],lambda v:self.set_progress(g["id"],int(v["Progress %"])))

            def postpone():

                g=get()

                self.form("Log postponement",[("Excuse",EXCUSES[0],EXCUSES)],lambda v:self.postpone(g["id"],v["Excuse"]))

            def ship():

                g=get()

                self.ship_form(g)

            def drop():

                g=get()

                self.form("Deliberately stop",[("Reason","",None)],lambda v:self.drop(g["id"],v["Reason"]))

            def hard_date():

                g=get()

                self.form("Set hard ship date",[("Date YYYY-MM-DD",date.today().isoformat(),None)],lambda v:self.set_date(g["id"],v["Date YYYY-MM-DD"]))

            self.actions(page,[("New",self.new_goal),("Progress",progress),("Edit",lambda:self.edit_goal(get())),("Postpone",postpone),("Ship",ship),("Drop",drop),("Hard ship date",hard_date)])

            tree=self.table(page,["title","type","tier","status","progress","deliverable","ship_date"],rows("SELECT * FROM goals ORDER BY id DESC"))

        elif name == "Calendar":
            self.calendar_view(page)
        elif name == "Study Planner":
            self.study_view(page)
        elif name == "Daily Checklist":
            self.missions_view(page)
        elif name == "Calendar":
            self.calendar_view(page)
        elif name == "Portfolio":

            self.title(page,"Shipped Portfolio","Weekly ship gate · last 12 weeks")

            monday=date.today()-timedelta(days=date.today().weekday())

            shipdates=[date.fromisoformat(r["date"]) for r in rows("SELECT date FROM shipped")]

            grid=ttk.Frame(page)
            grid.pack(fill="x",pady=8)
            for n in range(11,-1,-1):
                start=monday-timedelta(weeks=n)
                passed=any(start<=d<start+timedelta(days=7) for d in shipdates)
                cell=tk.Label(grid,text=start.strftime("%b %d")+"\n"+("Shipped" if passed else "Empty"),
                    bg="#204579" if passed else "#343A44",fg="#ffffff",padx=8,pady=8)
                cell.grid(row=(11-n)//6,column=(11-n)%6,sticky="nsew",padx=3,pady=3)
                grid.columnconfigure((11-n)%6,weight=1)
            current=any(monday<=d<monday+timedelta(days=7) for d in shipdates)

            ttk.Label(page,text="Current week: "+("PASS" if current else "NEEDS SHIP")).pack(anchor="w",pady=8)

            self.actions(page,[("Add Quick Ship",self.quick_ship),("Export Proof-of-Work Markdown",self.export_md)])

            self.table(page,["title","tier","deliverable","problem","value","proof","date"],rows("SELECT * FROM shipped ORDER BY id DESC"))

        elif name == "Deep Work & Risks":

            self.title(page,"Deep Work & Risks","Only production blocks count toward deep work totals.")

            self.actions(page,[("Start timer",self.timer_form),("Manual block",self.manual_work),("Log risk",self.risk_form),("Log avoided excuse",self.log_excuse)])

            excuses=len(rows("SELECT * FROM settings WHERE key LIKE 'avoided_excuse_%'"))
            ttk.Label(page,text=f"Risks taken: {len(rows('SELECT * FROM risks'))}  |  Comfort excuses avoided: {excuses}").pack(anchor="w")

            self.table(page,["minutes","type","note","date"],rows("SELECT * FROM deep_work ORDER BY id DESC"))

            self.table(page,["action","date","level","outcome"],rows("SELECT * FROM risks ORDER BY id DESC"))

        elif name == "Stopping":

            self.title(page,"Deliberately Stopping","Review postponed and dropped goals and the habits you have chosen to stop.")

            self.actions(page,[("Add stop",self.add_stop),("Reactivate goal",lambda:self.reactivate(tree))])

            tree=self.table(page,["title","status","reason"],rows("SELECT * FROM goals WHERE status IN ('Dropped','Postponed')"))

            self.table(page,["item","date"],rows("SELECT * FROM stop_list ORDER BY id DESC"))

        elif name == "Blueprint":

            self.title(page,"5-Year Compounding Blueprint")

            descriptions=["Learn, then execute.","Build real-world value and first income or users.","Build an owned asset.","Develop repeatable systems and scale.","Double down on what works and increase independence."]

            for i,tier in enumerate(TIERS,1):

                active=rows("SELECT title FROM goals WHERE tier=? AND status='Active'",(i,))

                shipped=rows("SELECT title FROM shipped WHERE tier=?",(i,))

                ttk.Label(page,text=tier+"  ·  "+str(len(shipped))+" shipped",style="Title.TLabel").pack(anchor="w",pady=(10,0))

                ttk.Label(page,text=descriptions[i-1]+" Active: "+(", ".join(x["title"] for x in active) or "None"),wraplength=930).pack(anchor="w")

        elif name == "90-Day Test":
            self.review_view(page)
        elif name == "Settings / Export":
            self.title(page,"Settings / Export","Manage local backups and proof-of-work exports.")
            self.actions(page,[("Backup / Export JSON",self.export_json),
                ("Export Proof-of-Work Markdown",self.export_md)])

    def dashboard_view(self,page):
        from activity_chart import METRICS
        rows=self.store.rows
        today=date.today()
        start=today-timedelta(days=27)
        previous=start-timedelta(days=28)
        ships=rows("SELECT * FROM shipped ORDER BY date DESC")
        work=rows("SELECT date,minutes FROM deep_work WHERE type='Production / Building'")
        score,label,days=self.store.diagnostic()
        weeks={date.fromisoformat(r["date"])-timedelta(days=date.fromisoformat(r["date"]).weekday()) for r in ships}
        monday=today-timedelta(days=today.weekday())
        cursor=monday if monday in weeks else monday-timedelta(days=7)
        streak=0
        while cursor in weeks:
            streak+=1
            cursor-=timedelta(days=7)
        ship_days={}
        work_days={}
        for r in ships: ship_days[r["date"]]=ship_days.get(r["date"],0)+1
        for r in work: work_days[r["date"]]=work_days.get(r["date"],0)+r["minutes"]/60
        dates=[(start+timedelta(days=i)).isoformat() for i in range(28)]
        ship_series=[ship_days.get(d,0) for d in dates]
        work_series=[work_days.get(d,0) for d in dates]
        old_ships=sum(previous.isoformat()<=r["date"]<start.isoformat() for r in ships)
        old_work=sum(r["minutes"]/60 for r in work if previous.isoformat()<=r["date"]<start.isoformat())
        header=ttk.Frame(page)
        header.pack(fill="x",pady=(0,16))
        ttk.Label(header,text="Dashboard",style="Title.TLabel").pack(side="left")
        tk.Label(header,text=today.strftime("%b %d, %Y"),bg=INPUT,fg=MUTED,
            font=("Segoe UI",10),padx=12,pady=7).pack(side="right")
        ttk.Label(page,text="Performance",style="Section.TLabel").pack(anchor="w",pady=(0,9))
        strip=ttk.Frame(page)
        strip.pack(fill="x",pady=(0,14))
        count=self.store.active_count()
        cards=[
            ("Active priorities",f"{count} / 2","Capacity",None,"#3B82F6",lambda:self.go("Priorities")),
            ("Shipped","%g"%sum(ship_series),f"{sum(ship_series)-old_ships:+g} vs prior 28d",ship_series,"#3B82F6",lambda:select_metric(METRICS[0])),
            ("Production",f"{sum(work_series):.1f} h",f"{sum(work_series)-old_work:+.1f} h vs prior 28d",work_series,"#2563EB",lambda:select_metric(METRICS[1])),
            ("Ship streak",f"{streak} wk","Last 4 weeks",[int(monday-timedelta(weeks=i) in weeks) for i in range(3,-1,-1)],"#60A5FA",lambda:self.go("Portfolio")),
            ("Trap risk",f"{score} / 100",label,None,"#EF4444",self.risk_breakdown)
        ]
        def select_metric(metric):
            self.activity_chart.metric.set(metric)
            self.activity_chart.change()
            self.activity_chart.canvas.focus_set()
        for col,(name,value,caption,series,color,action) in enumerate(cards):
            strip.columnconfigure(col,weight=1,uniform="performance")
            tile=card(strip,padding=10)
            tile.grid(row=0,column=col,sticky="nsew",padx=(0,6 if col<4 else 0))
            ttk.Label(tile,text=name,style="Card.TLabel",wraplength=120).pack(anchor="w")
            ttk.Label(tile,text=value,style="Metric.TLabel").pack(anchor="w",pady=(3,0))
            ttk.Label(tile,text=caption,style="CardMuted.TLabel",wraplength=125).pack(anchor="w")
            mini=tk.Canvas(tile,height=32,bg=CARD,highlightthickness=0,cursor="hand2")
            mini.pack(fill="x",pady=(5,0))
            def spark(event,canvas=mini,values=series,tint=color,n=col):
                canvas.delete("all")
                w=max(1,event.width)
                if values:
                    peak=max(1,max(values))
                    pts=[]
                    for i,v in enumerate(values):
                        pts.extend([3+(w-6)*i/max(1,len(values)-1),27-22*v/peak])
                    canvas.create_polygon(3,29,*pts,w-3,29,fill=INPUT,outline="")
                    canvas.create_line(*pts,fill=tint,width=2)
                else:
                    total=2 if n==0 else 100
                    fraction=min(1,count/2 if n==0 else score/100)
                    canvas.create_rectangle(2,14,w-2,19,fill=BORDER,outline="")
                    canvas.create_rectangle(2,14,2+(w-4)*fraction,19,fill=tint,outline="")
            mini.bind("<Configure>",spark)
            tile.configure(takefocus=True,cursor="hand2")
            for widget in [tile,*tile.winfo_children()]:
                widget.bind("<Button-1>",lambda e,fn=action:fn())
            tile.bind("<Return>",lambda e,fn=action:fn())
            tile.bind("<space>",lambda e,fn=action:fn())
            tile.bind("<FocusIn>",lambda e,t=tile:t.configure(style="PlainCard.TFrame"))
            tile.bind("<FocusOut>",lambda e,t=tile:t.configure(style="Card.TFrame"))
        host=card(page,padding=8)
        host.pack(fill="x",pady=(0,12))
        if not hasattr(self,"chart_state"): self.chart_state={}
        self.activity_chart=ActivityChart(host,self.store,self.chart_state)
        self.actions(page,[("+ New Priority",self.new_goal),("Log Ship",self.quick_ship),
            ("Start Deep Work Block",self.timer_form),("Open Today’s Checklist",lambda:self.go("Daily Checklist")),
            ("Open Calendar",lambda:self.go("Calendar")),("Open 90-Day Test",lambda:self.go("90-Day Test"))])
        lower=ttk.Frame(page)
        lower.pack(fill="x",pady=(4,12))
        for col,(heading,query,empty,destination) in enumerate([
            ("In focus","SELECT title FROM goals WHERE status='Active' AND type='Execution / Build' ORDER BY id LIMIT 2","No active priorities yet.","Priorities"),
            ("Recent outcomes","SELECT title FROM shipped ORDER BY date DESC,id DESC LIMIT 3","No shipped artifacts yet.","Portfolio")]):
            lower.columnconfigure(col,weight=1,uniform="lower")
            panel=card(lower)
            panel.grid(row=0,column=col,sticky="nsew",padx=(0,8 if col==0 else 0))
            ttk.Label(panel,text=heading,style="CardTitle.TLabel").pack(anchor="w")
            items=rows(query)
            if not items: ttk.Label(panel,text=empty,style="CardMuted.TLabel").pack(anchor="w",pady=8)
            for item in items:
                ttk.Label(panel,text=item["title"],style="Card.TLabel",wraplength=320).pack(anchor="w",pady=4)
            ttk.Button(panel,text="Open "+destination,command=lambda n=destination:self.go(n)).pack(anchor="w",pady=5)

    def review_view(self,page):
        header=ttk.Frame(page)
        header.pack(fill="x",pady=(0,14))
        heading=ttk.Frame(header)
        heading.pack(side="left",fill="x",expand=True)
        ttk.Label(heading,text="90-Day Ultimate Test",style="Title.TLabel").pack(anchor="w")
        ttk.Label(heading,text="Review outcomes and compare your progress over time.",
            style="Muted.TLabel").pack(anchor="w",pady=(3,0))
        ttk.Button(header,text="+ New Snapshot",style="Primary.TButton",cursor="hand2",
            command=lambda:self.run(self.review_form)).pack(side="right",padx=(7,0))
        ttk.Button(header,text="Compare Snapshots",cursor="hand2",
            command=lambda:self.run(self.compare_reviews)).pack(side="right")
        current=card(page)
        current.pack(fill="x",pady=(0,14))
        ttk.Label(current,text="Current Review",style="CardTitle.TLabel").pack(anchor="w")
        ships=self.store.rows("SELECT title FROM shipped WHERE date>=? ORDER BY date DESC",
            ((date.today()-timedelta(days=90)).isoformat(),))
        suggestion=", ".join(r["title"] for r in ships) or "No shipped artifacts in the last 90 days."
        ttk.Label(current,text="Last 90 days: "+suggestion,style="CardMuted.TLabel",
            wraplength=850).pack(anchor="w",pady=(4,10))
        inputs=[]
        for i,q in enumerate(QUESTIONS):
            ttk.Label(current,text=q,style="Card.TLabel").pack(anchor="w",pady=(5,2))
            field=tk.Text(current,height=2,wrap="word",bg=INPUT,fg=TEXT,insertbackground=TEXT,
                relief="flat",highlightthickness=1,highlightbackground=BORDER,padx=8,pady=5,
                font=("Segoe UI",11))
            field.pack(fill="x")
            draft=getattr(self,"review_draft",None)
            if draft is not None: field.insert("1.0",draft[i])
            elif i==0 and ships: field.insert("1.0",suggestion)
            inputs.append(field)
        def remember(_=None):
            self.review_draft=[field.get("1.0","end").strip() for field in inputs]
        for field in inputs:
            field.bind("<KeyRelease>",remember)
            field.bind("<<Paste>>",lambda _:self.root.after_idle(remember))
        def save():
            evidence={"priorities":self.store.rows("SELECT title,deliverable FROM goals WHERE status='Active'"),
                "ships":self.store.rows("SELECT title,value,proof,date FROM shipped WHERE date>=? ORDER BY date",
                ((date.today()-timedelta(days=90)).isoformat(),))}
            answers=[field.get("1.0","end").strip() for field in inputs]
            self.store.write("INSERT INTO reviews(date,answers,evidence) VALUES(?,?,?)",
                (datetime.now().isoformat(timespec="minutes"),json.dumps(answers),json.dumps(evidence,ensure_ascii=False)))
            self.review_draft=[""]*len(QUESTIONS)
        self.actions(current,[("Save review",save)])
        ttk.Label(page,text="Snapshot History",style="Section.TLabel").pack(anchor="w",pady=(4,4))
        reviews=self.store.rows("SELECT id,date,answers FROM reviews ORDER BY id DESC")
        if reviews:
            history=[{"id":r["id"],"date":r["date"],"finished":json.loads(r["answers"])[0]} for r in reviews]
            self.table(page,["date","finished"],history)
        else:
            empty=card(page)
            empty.pack(fill="x",pady=6)
            ttk.Label(empty,text="No 90-day snapshots yet. Click 'New Snapshot' to record your first review.",
                style="CardMuted.TLabel",anchor="center").pack(fill="x",pady=14)

    def calendar_view(self, page):
        import calendar
        if not hasattr(self, "calendar_day"):
            self.calendar_day = date.today()
        day = self.calendar_day
        self.title(page, "Calendar", "Schedule your own actions and move unfinished work as needed.")
        def select(d):
            self.calendar_day = d
            self.refresh()
        def month_step(delta):
            index = day.year * 12 + day.month - 1 + delta
            select(date(index // 12, index % 12 + 1, 1))
        self.actions(page, [("< Previous month",lambda:month_step(-1)),
            ("Today",lambda:select(date.today())),("Next month >",lambda:month_step(1))])
        ttk.Label(page,text=day.strftime("%B %Y"),style="Title.TLabel").pack(anchor="w")
        grid=ttk.Frame(page)
        grid.pack(fill="x",pady=8)
        tasks=self.store.rows("SELECT * FROM calendar_tasks WHERE date LIKE ?",
            (day.strftime("%Y-%m")+"%",))
        counts={}
        for task in tasks:
            counts[task["date"]]=counts.get(task["date"],0)+1
        for col, label in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]):
            ttk.Label(grid,text=label,anchor="center").grid(row=0,column=col,sticky="ew")
            grid.columnconfigure(col,weight=1)
        for row, week in enumerate(calendar.monthcalendar(day.year,day.month),1):
            for col, number in enumerate(week):
                if not number: continue
                d=date(day.year,day.month,number)
                count=counts.get(d.isoformat(),0)
                label=str(number)+(f" ({count})" if count else "")
                ttk.Button(grid,text=label,command=lambda d=d:select(d)).grid(
                    row=row,column=col,sticky="ew",padx=2,pady=2)
        ttk.Label(page,text=day.strftime("%A, %B %d"),style="Title.TLabel").pack(anchor="w")
        tree=None
        def add():
            def save(v):
                if not v["Action"]: raise ValueError("Enter an action.")
                self.store.write("INSERT INTO calendar_tasks(title,date,notes) VALUES(?,?,?)",
                    (v["Action"],day.isoformat(),v["Notes"]))
            self.form("Schedule action",[("Action","",None),("Notes","",None)],save)
        def selected():
            ids=tree.selection()
            if not ids: raise ValueError("Select an action first.")
            return ids[0]
        def toggle():
            self.store.write("UPDATE calendar_tasks SET done=1-done WHERE id=?",(selected(),))
        def move():
            task_id=selected()
            def save(v):
                target=date.fromisoformat(v["Date"])
                self.store.write("UPDATE calendar_tasks SET date=? WHERE id=?",(target.isoformat(),task_id))
            self.form("Move action",[("Date",(day+timedelta(days=1)).isoformat(),None)],save)
        self.actions(page,[("+ Action",add),("Toggle done",toggle),("Move to date",move)])
        tree=self.table(page,["title","done","notes"],
            self.store.rows("SELECT * FROM calendar_tasks WHERE date=? ORDER BY id",(day.isoformat(),)))

    def calendar_view(self, page):
        import calendar
        if not hasattr(self, "calendar_day"):
            self.calendar_day = date.today()
        day = self.calendar_day
        self.title(page, "Calendar", "Schedule your own actions and move unfinished work as needed.")
        def select(d):
            self.calendar_day = d
            self.refresh()
        def month_step(delta):
            index = day.year * 12 + day.month - 1 + delta
            select(date(index // 12, index % 12 + 1, 1))
        self.actions(page, [("< Previous month",lambda:month_step(-1)),
            ("Today",lambda:select(date.today())),("Next month >",lambda:month_step(1))])
        ttk.Label(page,text=day.strftime("%B %Y"),style="Title.TLabel").pack(anchor="w")
        grid=ttk.Frame(page)
        grid.pack(fill="x",pady=8)
        tasks=self.store.rows("SELECT * FROM calendar_tasks WHERE date LIKE ?",
            (day.strftime("%Y-%m")+"%",))
        counts={}
        for task in tasks:
            counts[task["date"]]=counts.get(task["date"],0)+1
        for col, label in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]):
            ttk.Label(grid,text=label,anchor="center").grid(row=0,column=col,sticky="ew")
            grid.columnconfigure(col,weight=1)
        for row, week in enumerate(calendar.monthcalendar(day.year,day.month),1):
            for col, number in enumerate(week):
                if not number: continue
                d=date(day.year,day.month,number)
                count=counts.get(d.isoformat(),0)
                label=str(number)+(f" ({count})" if count else "")
                ttk.Button(grid,text=label,command=lambda d=d:select(d)).grid(
                    row=row,column=col,sticky="ew",padx=2,pady=2)
        ttk.Label(page,text=day.strftime("%A, %B %d"),style="Title.TLabel").pack(anchor="w")
        tree=None
        def add():
            def save(v):
                if not v["Action"]: raise ValueError("Enter an action.")
                self.store.write("INSERT INTO calendar_tasks(title,date,notes) VALUES(?,?,?)",
                    (v["Action"],day.isoformat(),v["Notes"]))
            self.form("Schedule action",[("Action","",None),("Notes","",None)],save)
        def selected():
            ids=tree.selection()
            if not ids: raise ValueError("Select an action first.")
            return ids[0]
        def toggle():
            self.store.write("UPDATE calendar_tasks SET done=1-done WHERE id=?",(selected(),))
        def move():
            task_id=selected()
            def save(v):
                target=date.fromisoformat(v["Date"])
                self.store.write("UPDATE calendar_tasks SET date=? WHERE id=?",(target.isoformat(),task_id))
            self.form("Move action",[("Date",(day+timedelta(days=1)).isoformat(),None)],save)
        self.actions(page,[("+ Action",add),("Toggle done",toggle),("Move to date",move)])
        tree=self.table(page,["title","done","notes"],
            self.store.rows("SELECT * FROM calendar_tasks WHERE date=? ORDER BY id",(day.isoformat(),)))

    def risk_breakdown(self):
        factors, _ = self.store.diagnostic_details()
        score, label, _ = self.store.diagnostic()
        messagebox.showinfo("Trap risk breakdown",
            label + " - " + str(score) + "/100\n\n" +
            "\n".join(name + ": +" + str(points) for name, points in factors) +
            "\n\nScore is a reflection aid based on your local entries.")

    def new_goal(self):

        def save(v):

            kind=v["Type"]

            if kind=="Learning / Prep":

                n=len(self.store.rows("SELECT id FROM goals WHERE type='Learning / Prep' AND status='Active'"))

                recent=self.store.rows("SELECT id FROM shipped WHERE date>=?",((date.today()-timedelta(days=7)).isoformat(),))

                if n>=2 and not recent and not messagebox.askyesno("Tutorial Hell Lock","Stop reading and execute a deliverable first. Continue adding prep?"): return

            override=False

            if kind=="Execution / Build" and self.store.active_count()>=2:

                override=messagebox.askyesno("Ambition Guardrail","Two execution goals are active. Explicitly override the limit?")

                if not override:return

            self.store.add_goal(v["Title"],kind,TIERS.index(v["Tier"])+1,v["Deliverable"],v["Calculated risk"],override)

        self.form("New priority",[("Title","",None),("Type","Execution / Build",["Execution / Build","Learning / Prep"]),("Tier",TIERS[0],TIERS),("Deliverable","",None),("Calculated risk","",None)],save)



    def edit_goal(self, goal):

        def save(values):

            if not values["Title"] or not values["Deliverable"]:

                raise ValueError("Title and deliverable are required.")

            self.store.write("UPDATE goals SET title=?,deliverable=?,risk=?,tier=? WHERE id=?",

                (values["Title"], values["Deliverable"], values["Calculated risk"],

                 TIERS.index(values["Tier"])+1, goal["id"]))

        self.form("Edit priority", [("Title",goal["title"],None),

            ("Deliverable",goal["deliverable"],None),

            ("Calculated risk",goal["risk"] or "",None),

            ("Tier",TIERS[goal["tier"]-1],TIERS)], save)



    def set_progress(self,id,n):

        if not 0<=n<=100: raise ValueError("Progress must be 0–100.")

        self.store.write("UPDATE goals SET progress=? WHERE id=?",(n,id))



    def postpone(self,id,excuse):

        with self.store.db:

            self.store.db.execute("INSERT INTO postponements(goal_id,excuse,date) VALUES(?,?,?)",(id,excuse,date.today().isoformat()))

            self.store.db.execute("UPDATE goals SET status='Postponed',reason=? WHERE id=?",(excuse,id))

        self.store.backup()

        count=self.store.rows("SELECT count(*) n FROM postponements WHERE goal_id=?",(id,))[0]["n"]

        if count>=2:

            if messagebox.askyesno("Choose a hard ship date","Set a hard ship date? Choose No to deliberately stop."):

                value=simpledialog.askstring("Hard ship date","Enter YYYY-MM-DD")

                if value:self.set_date(id,value)

                else:self.drop(id,"Postponed repeatedly")

            else:self.drop(id,"Postponed repeatedly")



    def set_date(self,id,value):

        date.fromisoformat(value)

        self.store.write("UPDATE goals SET ship_date=?,status=CASE WHEN status='Postponed' THEN 'Active' ELSE status END WHERE id=?",(value,id))



    def drop(self,id,reason):

        if not reason.strip():raise ValueError("A reason is required.")

        self.store.write("UPDATE goals SET status='Dropped',reason=? WHERE id=?",(reason,id))



    def ship_form(self,g=None):

        g=g or {}

        fields=[("Title",g.get("title",""),None),("Tier",TIERS[g.get("tier",1)-1],TIERS),("Deliverable",g.get("deliverable",""),None),("Problem solved","",None),("Measurable value","",None),("Proof link or path","",None),("Risk taken",g.get("risk","") or "",None),("Demonstrable skill","",None)]

        self.form("Ship artifact",fields,lambda v:self.store.ship(v["Title"],TIERS.index(v["Tier"])+1,v["Deliverable"],v["Problem solved"],v["Measurable value"],v["Proof link or path"],v["Risk taken"],v["Demonstrable skill"],g.get("id")))



    def quick_ship(self):self.ship_form()



    def manual_work(self):

        self.form("Production block",[("Minutes","60",None),("Type","Production / Building",["Production / Building","Passive Consumption"]),("Note","",None)],lambda v:self.log_work(int(v["Minutes"]),v["Type"],v["Note"]))



    def log_work(self,minutes,kind,note):

        if minutes<=0:raise ValueError("Minutes must be positive.")

        self.store.write("INSERT INTO deep_work(minutes,type,note,date) VALUES(?,?,?,?)",(minutes,kind,note,date.today().isoformat()))



    def timer_form(self):

        self.form("Start focus block",[("Minutes","60",["60","90"]),("Type","Production / Building",["Production / Building","Passive Consumption"]),("Output note","",None)],lambda v:self.timer(int(v["Minutes"]),v["Type"],v["Output note"]))



    def timer(self,minutes,kind,note):

        import time

        win=tk.Toplevel(self.root)

        win.title("Focus block")

        label=ttk.Label(win,style="Title.TLabel")

        label.pack(padx=35,pady=20)

        end=time.monotonic()+minutes*60

        def tick():

            remaining=max(0,int(end-time.monotonic()+0.99))

            label.config(text=f"{remaining//60:02}:{remaining%60:02}")

            if remaining:win.after(500,tick)

            else:finish()

        def finish():

            self.log_work(minutes,kind,note)

            win.destroy()

            self.refresh()

        ttk.Button(win,text="Cancel block",command=win.destroy).pack(pady=10)

        tick()



    def log_excuse(self):
        def save(values):
            if not values["Excuse avoided"]:
                raise ValueError("Enter the excuse you avoided.")
            self.store.write("INSERT INTO settings(key,value) VALUES(?,?)",
                ("avoided_excuse_"+datetime.now().isoformat(), values["Excuse avoided"]))
        self.form("Log avoided excuse",[("Excuse avoided","",None)],save)

    def risk_form(self):

        def save(v):

            level=int(v["Discomfort 1-10"])

            if not v["Action"] or not 1<=level<=10:raise ValueError("Enter an action and a level from 1 to 10.")

            self.store.write("INSERT INTO risks(action,date,level,outcome) VALUES(?,?,?,?)",(v["Action"],date.today().isoformat(),level,v["Outcome / lesson"]))

        self.form("Log calculated risk",[("Action","",None),("Discomfort 1-10","5",None),("Outcome / lesson","",None)],save)



    def add_stop(self):

        def save(v):

            if not v["Item"]:raise ValueError("Enter an item.")

            self.store.write("INSERT INTO stop_list(item,date) VALUES(?,?)",(v["Item"],date.today().isoformat()))

        self.form("Deliberately stop",[("Item","",None)],save)



    def reactivate(self,tree):

        ids=tree.selection()

        if not ids:raise ValueError("Select a goal.")

        g=self.store.rows("SELECT * FROM goals WHERE id=?",ids)[0]

        if g["type"]=="Execution / Build" and self.store.active_count()>=2:

            raise ValueError("Drop an active execution priority before reactivating.")

        self.store.write("UPDATE goals SET status='Active' WHERE id=?",ids)



    def review_form(self):

        evidence = {

            "priorities": self.store.rows("SELECT title,deliverable FROM goals WHERE status='Active'"),

            "ships": self.store.rows("SELECT title,value,proof,date FROM shipped WHERE date>=? ORDER BY date",

                ((date.today()-timedelta(days=90)).isoformat(),))

        }

        suggestions=", ".join(r["title"] for r in evidence["ships"])

        def save(values):

            self.store.write("INSERT INTO reviews(date,answers,evidence) VALUES(?,?,?)",

                (datetime.now().isoformat(timespec="minutes"),json.dumps([values[q] for q in QUESTIONS]),

                 json.dumps(evidence,ensure_ascii=False)))

        self.form("90-Day Snapshot",[(q,suggestions if i==0 else "",None) for i,q in enumerate(QUESTIONS)],save)



    def compare_reviews(self):

        reviews=self.store.rows("SELECT * FROM reviews ORDER BY id DESC")

        if len(reviews)<2:

            messagebox.showinfo("Compare snapshots","Save at least two snapshots to compare.")

            return

        win=tk.Toplevel(self.root)

        win.title("Compare 90-day snapshots")

        win.geometry("900x580")

        bar=ttk.Frame(win,padding=12)

        bar.pack(fill="x")

        body=ttk.Frame(win,padding=12)

        body.pack(fill="both",expand=True)

        labels=[str(r["id"])+" - "+r["date"] for r in reviews]

        selections=[]

        def render():

            for child in body.winfo_children(): child.destroy()

            for col,selection in enumerate(selections):

                r=reviews[labels.index(selection.get())]

                text=tk.Text(body,wrap="word",width=44,bg="#252A32",fg="#F1F5F9",padx=12,pady=12)

                text.grid(row=0,column=col,sticky="nsew",padx=5)

                body.columnconfigure(col,weight=1)

                body.rowconfigure(0,weight=1)

                lines=[r["date"]]

                for q,a in zip(QUESTIONS,json.loads(r["answers"])):

                    lines.extend(["",q,a or "-"])

                evidence=json.loads(r["evidence"] or "{}")

                lines.extend(["","Active priorities at review"])

                lines.extend(x["title"]+" - "+x["deliverable"] for x in evidence.get("priorities",[]))

                lines.extend(["","Ships in preceding 90 days"])

                lines.extend(x["date"]+" - "+x["title"]+" - "+x["value"] for x in evidence.get("ships",[]))

                text.insert("1.0","\n".join(lines))

                text.config(state="disabled")

        for index in range(2):

            var=tk.StringVar(value=labels[index])

            selections.append(var)

            box=ttk.Combobox(bar,textvariable=var,values=labels,state="readonly",width=28)

            box.pack(side="left",padx=8)

            box.bind("<<ComboboxSelected>>",lambda _:render())

        render()



    def export_json(self):

        path=filedialog.asksaveasfilename(defaultextension=".json",initialfile="growth-backup.json")

        if path:Path(path).write_text(json.dumps(self.store.backup(),indent=2,ensure_ascii=False),encoding="utf-8")



    def export_md(self):

        path=filedialog.asksaveasfilename(defaultextension=".md",initialfile="proof_of_work.md")

        if not path:return

        lines=["# Proof of Work",""]

        for r in self.store.rows("SELECT * FROM shipped ORDER BY date DESC"):

            lines.extend(["## "+r["title"],""])

            for key in ["date","deliverable","problem","value","proof","risk","skill"]:

                lines.append("- "+key.title()+": "+str(r[key] or ""))

            lines.append("")

        Path(path).write_text("\n".join(lines),encoding="utf-8")



if __name__=="__main__":

    root=tk.Tk()

    App(root)

    root.mainloop()


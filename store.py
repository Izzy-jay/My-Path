import sqlite3
from pathlib import Path
from datetime import datetime, date, timedelta
import json

TIERS = ["Year 1 Foundation", "Year 2 Skill/Income", "Year 3 Owned Asset", "Year 4 Systems", "Year 5 Compounding"]
EXCUSES = ["Need another course", "Need certification first", "Wait for savings", "Fear of shipping", "Bored after starting", "Other"]

class Store:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.is_file() and self.path.stat().st_size:
            probe=sqlite3.connect(self.path)
            try:
                old_reviews=probe.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reviews'").fetchone()
                review_columns={r[1] for r in probe.execute("PRAGMA table_info(reviews)")} if old_reviews else set()
            finally: probe.close()
            if old_reviews and "evidence" not in review_columns:
                import shutil
                backup=self.path.with_suffix('.pre-store-migration.db')
                if not backup.exists(): shutil.copy2(self.path,backup)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS goals(id INTEGER PRIMARY KEY, title TEXT NOT NULL, type TEXT NOT NULL, tier INTEGER NOT NULL, deliverable TEXT NOT NULL, risk TEXT, status TEXT DEFAULT 'Active', progress INTEGER DEFAULT 0, ship_date TEXT, reason TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS shipped(id INTEGER PRIMARY KEY, goal_id INTEGER, title TEXT, tier INTEGER, deliverable TEXT, problem TEXT, value TEXT, proof TEXT, risk TEXT, skill TEXT, date TEXT);
        CREATE TABLE IF NOT EXISTS postponements(id INTEGER PRIMARY KEY, goal_id INTEGER, excuse TEXT, date TEXT);
        CREATE TABLE IF NOT EXISTS deep_work(id INTEGER PRIMARY KEY, minutes INTEGER, type TEXT, note TEXT, date TEXT);
        CREATE TABLE IF NOT EXISTS risks(id INTEGER PRIMARY KEY, action TEXT, date TEXT, level INTEGER, outcome TEXT);
        CREATE TABLE IF NOT EXISTS stop_list(id INTEGER PRIMARY KEY, item TEXT, date TEXT);
        CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, date TEXT, answers TEXT);
        CREATE TABLE IF NOT EXISTS calendar_tasks(
            id INTEGER PRIMARY KEY, goal_id INTEGER, title TEXT NOT NULL,
            date TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS calendar_tasks(
            id INTEGER PRIMARY KEY, goal_id INTEGER, title TEXT NOT NULL,
            date TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        """)
        if "evidence" not in {row["name"] for row in self.db.execute("PRAGMA table_info(reviews)")}:
            self.db.execute("ALTER TABLE reviews ADD COLUMN evidence TEXT")
        self.db.commit()

    def rows(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args)]

    def write(self, sql, args=()):
        with self.db:
            cursor = self.db.execute(sql, args)
        self.backup(materialize=False)
        return cursor.lastrowid

    def backup(self, materialize=True):
        tables = ["goals","shipped","postponements","deep_work","risks","stop_list","reviews","settings","calendar_tasks","study_tracks","study_chapters","study_missions","study_projects","study_project_chapters","chapter_texts","study_plans","levels","study_plan","daily_missions","player_stats","rewards_log","recall_items","inbox"]
        existing = {r["name"] for r in self.rows("SELECT name FROM sqlite_master WHERE type='table'")}
        data = None
        target = self.path.with_suffix(".backup.json")
        temp = target.with_suffix(".tmp")
        if materialize:
            data = {t:self.rows("SELECT * FROM " + t) for t in tables if t in existing}
            temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            folder=next((r['value'] for r in data.get('settings',[]) if r['key']=='auto_backup_folder'),"")
        else:
            with temp.open("w", encoding="utf-8") as output:
                output.write("{")
                for table_index, t in enumerate(t for t in tables if t in existing):
                    if table_index: output.write(",")
                    output.write("\n  " + json.dumps(t, ensure_ascii=False) + ": [")
                    for row_index, row in enumerate(self.db.execute("SELECT * FROM " + t)):
                        if row_index: output.write(",")
                        output.write("\n    " + json.dumps(dict(row), ensure_ascii=False))
                    output.write("\n  ]")
                output.write("\n}\n")
            setting = self.db.execute("SELECT value FROM settings WHERE key=?", ("auto_backup_folder",)).fetchone() if "settings" in existing else None
            folder = setting["value"] if setting else ""
        temp.replace(target)
        if folder:
            try:
                destination=Path(folder).expanduser();destination.mkdir(parents=True,exist_ok=True)
                import shutil
                shutil.copy2(target,destination/"growth_system.backup.json")
            except OSError:
                pass
        return data

    def close(self):
        self.db.close()

    def active_count(self):
        return self.rows("SELECT count(*) AS n FROM goals WHERE status='Active' AND type='Execution / Build'")[0]["n"]

    def add_goal(self, title, kind, tier, deliverable, risk, override=False):
        if not title.strip() or not deliverable.strip():
            raise ValueError("Title and concrete deliverable are required.")
        if kind == "Execution / Build" and self.active_count() >= 2 and not override:
            raise ValueError("Two execution priorities are already active.")
        return self.write("INSERT INTO goals(title,type,tier,deliverable,risk) VALUES(?,?,?,?,?)", (title,kind,tier,deliverable,risk))

    def ship(self, title, tier, deliverable, problem, value, proof, risk, skill, goal_id=None):
        if not all(s.strip() for s in [title,deliverable,value,proof]):
            raise ValueError("Title, deliverable, measurable value and proof are required.")
        with self.db:
            self.db.execute("INSERT INTO shipped(goal_id,title,tier,deliverable,problem,value,proof,risk,skill,date) VALUES(?,?,?,?,?,?,?,?,?,?)", (goal_id,title,tier,deliverable,problem,value,proof,risk,skill,date.today().isoformat()))
            if goal_id:
                self.db.execute("UPDATE goals SET status='Shipped',progress=100 WHERE id=?", (goal_id,))
        self.backup()

    def diagnostic_details(self):
        today = date.today()
        goals = self.rows("SELECT * FROM goals")
        ships = self.rows("SELECT * FROM shipped ORDER BY date DESC")
        prep = sum(g["type"] == "Learning / Prep" and g["status"] == "Active" for g in goals)
        dropped = sum(g["status"] == "Dropped" for g in goals)
        postponed = self.rows("SELECT count(*) n FROM postponements")[0]["n"]
        days = (today - date.fromisoformat(ships[0]["date"])).days if ships else None
        factors = [
            ("More than two active execution goals", 25 if self.active_count()>2 else 0),
            ("More than two active prep goals without a recent ship", 25 if prep>2 and (days is None or days>7) else 0),
            ("More than seven days since shipping", 15 if days is not None and days>7 else 0),
            ("Postponements (3 each, up to 15)", min(15,postponed*3)),
            ("Dropped goals (2 each, up to 10)", min(10,dropped*2)),
            ("Low shipped-to-goal ratio", 10 if len(goals)>2 and len(ships)/len(goals)<0.25 else 0)
        ]
        return factors, days

    def diagnostic(self):
        factors, days = self.diagnostic_details()
        score = min(100, sum(points for _,points in factors))
        if score >= 65:
            label = "Danger: Visibility/Planning Over Execution"
        elif factors[1][1]:
            label = "Warning: Preparation Trap"
        elif score >= 25:
            label = "Caution: Overloaded Ambitions"
        else:
            label = "Compounding Mode"
        return score, label, days

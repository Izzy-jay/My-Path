from datetime import date, timedelta
from pathlib import Path
import re
import sqlite3

PRACTICE_DEFAULT = ("Complete a practical exercise for this chapter. "
                    "Note: what you did, what you observed, and what you would improve.")
SAFE_LAB_DEFAULT = ("Use an isolated local practice environment and safe sample material to examine one concept. "
                    "Record scope and authorization, observations, likely root cause, defensive remediation, and one "
                    "improvement in an editable Markdown report. Avoid live targets and operational commands.")

class StudyStore:
    def __init__(self, store):
        self.store = store
        existing=store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_chapters'").fetchone()
        if existing:
            cols={r['name'] for r in store.db.execute("PRAGMA table_info(study_chapters)")}
            tracks_exist=store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_tracks'").fetchone()
            track_cols={r['name'] for r in store.db.execute("PRAGMA table_info(study_tracks)")} if tracks_exist else set()
            required={'chapter_no','start_page','study_domain','lab_environment','authorization_note','remediation_focus'}
            track_required={'study_domain','lab_environment','authorization_note','remediation_focus'}
            if not required.issubset(cols) or (tracks_exist and not track_required.issubset(track_cols)):
                import shutil
                target=store.path.with_suffix('.pre-study-migration.db')
                if not target.exists(): shutil.copy2(store.path,target)
        store.db.executescript("""
        CREATE TABLE IF NOT EXISTS study_tracks(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, active INTEGER DEFAULT 1,
            study_domain TEXT DEFAULT 'General', lab_environment TEXT DEFAULT '',
            authorization_note TEXT DEFAULT '', remediation_focus TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS study_chapters(
            id INTEGER PRIMARY KEY, track_id INTEGER NOT NULL, title TEXT NOT NULL,
            pages TEXT NOT NULL, study TEXT NOT NULL, practice TEXT NOT NULL,
            status TEXT DEFAULT 'Open', proof TEXT DEFAULT '', reason TEXT DEFAULT '',
            study_domain TEXT DEFAULT 'General', lab_environment TEXT DEFAULT '',
            authorization_note TEXT DEFAULT '', remediation_focus TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS study_missions(
            id INTEGER PRIMARY KEY, chapter_id INTEGER NOT NULL UNIQUE,
            date TEXT NOT NULL, study_done INTEGER DEFAULT 0, practice_done INTEGER DEFAULT 0,
            notes TEXT DEFAULT '', postponed INTEGER DEFAULT 0, slice_minutes INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS study_projects(
            id INTEGER PRIMARY KEY, track_id INTEGER NOT NULL, title TEXT NOT NULL,
            deliverable TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS study_project_chapters(
            project_id INTEGER NOT NULL, chapter_id INTEGER NOT NULL UNIQUE,
            PRIMARY KEY(project_id,chapter_id));
        """)
        store.db.executescript("""
        CREATE TABLE IF NOT EXISTS chapter_texts(
            chapter_id INTEGER PRIMARY KEY, pages TEXT NOT NULL DEFAULT '[]',
            start_page INTEGER, end_page INTEGER, updated TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS study_plans(
            id INTEGER PRIMARY KEY, track_id INTEGER, chapter_id INTEGER,
            title TEXT NOT NULL, plan TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        for table, definitions in (("study_chapters",{"chapter_no":"INTEGER","start_page":"INTEGER",
                "study_domain":"TEXT DEFAULT 'General'","lab_environment":"TEXT DEFAULT ''",
                "authorization_note":"TEXT DEFAULT ''","remediation_focus":"TEXT DEFAULT ''"}),
                ("study_tracks",{"study_domain":"TEXT DEFAULT 'General'","lab_environment":"TEXT DEFAULT ''",
                "authorization_note":"TEXT DEFAULT ''","remediation_focus":"TEXT DEFAULT ''"})):
            columns={r["name"] for r in store.db.execute("PRAGMA table_info("+table+")")}
            for name, declaration in definitions.items():
                if name not in columns:
                    store.db.execute("ALTER TABLE "+table+" ADD COLUMN "+name+" "+declaration)
        store.db.commit()

    def rows(self, sql, args=()):
        return self.store.rows(sql, args)

    def transaction(self, fn):
        with self.store.db:
            result = fn(self.store.db)
        self.store.backup()
        return result

    def track(self, title, active=True, metadata=None):
        if not title.strip(): raise ValueError("Track title is required.")
        if active and len(self.rows("SELECT id FROM study_tracks WHERE active=1")) >= 2:
            raise ValueError("Ambition Guardrail: two tracks are already active. Pause one first.")
        metadata=metadata or {}
        return self.store.write("INSERT INTO study_tracks(title,active,study_domain,lab_environment,authorization_note,remediation_focus) VALUES(?,?,?,?,?,?)",
            (title,int(active),metadata.get('study_domain','General'),metadata.get('lab_environment',''),metadata.get('authorization_note',''),metadata.get('remediation_focus','')))

    def set_track(self, track_id, active):
        others=self.rows("SELECT id FROM study_tracks WHERE active=1 AND id<>?",(track_id,))
        if active and len(others)>=2:
            raise ValueError("Pause another track before activating this one.")
        self.store.write("UPDATE study_tracks SET active=? WHERE id=?",(int(active),track_id))

    def chapter(self, track_id, title, pages, study, practice, scheduled, metadata=None):
        if not all(x.strip() for x in [title,pages,study,practice]):
            raise ValueError("Title, pages, study and practice are required.")
        scheduled=date.fromisoformat(scheduled).isoformat()
        metadata=metadata or {}
        if metadata.get('study_domain') in {"Networking","Web App Security","Cryptography","System Administration"} and practice==PRACTICE_DEFAULT:
            practice=SAFE_LAB_DEFAULT
        def save(db):
            if not db.execute("SELECT id FROM study_tracks WHERE id=?",(track_id,)).fetchone():
                raise ValueError("Track not found.")
            cid=db.execute("INSERT INTO study_chapters(track_id,title,pages,study,practice,study_domain,lab_environment,authorization_note,remediation_focus) VALUES(?,?,?,?,?,?,?,?,?)",
                (track_id,title,pages,study,practice,metadata.get('study_domain','General'),metadata.get('lab_environment',''),metadata.get('authorization_note',''),metadata.get('remediation_focus',''))).lastrowid
            db.execute("INSERT INTO study_missions(chapter_id,date) VALUES(?,?)",(cid,scheduled))
            return cid
        return self.transaction(save)

    def import_track(self, title, entries, active=True, practices=None, texts=None, metadata=None):
        if not title.strip() or not entries:
            raise ValueError("A track title and chapters are required.")
        if active and len(self.rows("SELECT id FROM study_tracks WHERE active=1")) >= 2:
            raise ValueError("Pause a track before importing an active track.")
        if any(not name.strip() or not isinstance(page, int) or page < 1
               for name, page in entries):
            raise ValueError("Each chapter needs a title and a positive page number.")
        if practices is not None and len(practices)!=len(entries):
            raise ValueError("Each chapter needs a practice task.")
        if texts is not None and len(texts)!=len(entries):
            raise ValueError("Extracted text must match the imported chapters.")
        metadata=metadata or {}
        default_practice=SAFE_LAB_DEFAULT if metadata.get('study_domain') in {"Networking","Web App Security","Cryptography","System Administration"} else PRACTICE_DEFAULT
        def save(db):
            tid=db.execute("INSERT INTO study_tracks(title,active,study_domain,lab_environment,authorization_note,remediation_focus) VALUES(?,?,?,?,?,?)",
                           (title.strip(),int(active),metadata.get('study_domain','General'),metadata.get('lab_environment',''),metadata.get('authorization_note',''),metadata.get('remediation_focus',''))).lastrowid
            for number, (name, page) in enumerate(entries, 1):
                section_end=(texts[number-1].get('end_page',page) if texts else page)
                page_label=str(page) if section_end<=page else f"{page}-{section_end}"
                cid=db.execute("""INSERT INTO study_chapters
                    (track_id,title,pages,study,practice,chapter_no,start_page,study_domain,lab_environment,authorization_note,remediation_focus)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (tid,name.strip(),page_label,f"Read: {name.strip()} (p.{page})",
                     (practices[number-1].strip() if practices and practices[number-1].strip() else default_practice),number,page,
                     metadata.get('study_domain','General'),metadata.get('lab_environment',''),
                     metadata.get('authorization_note',''),metadata.get('remediation_focus',''))).lastrowid
                db.execute("INSERT INTO study_missions(chapter_id,date) VALUES(?,?)",
                           (cid,date.today().isoformat()))
                if texts and texts[number-1]:
                    extracted=texts[number-1]
                    db.execute("""INSERT INTO chapter_texts(chapter_id,pages,start_page,end_page)
                        VALUES(?,?,?,?)""",
                        (cid,__import__("json").dumps(extracted.get("pages",[]),ensure_ascii=False),
                         page,extracted.get("end_page",page)))
            return tid
        return self.transaction(save)

    def save_plan(self, title, plan, track_id=None, chapter_id=None):
        if not title.strip() or not plan.strip():
            raise ValueError("A plan title and contents are required.")
        if chapter_id is not None and not self.rows("SELECT id FROM study_chapters WHERE id=?",(chapter_id,)):
            raise ValueError("Chapter not found.")
        if track_id is not None and not self.rows("SELECT id FROM study_tracks WHERE id=?",(track_id,)):
            raise ValueError("Track not found.")
        return self.store.write("INSERT INTO study_plans(track_id,chapter_id,title,plan) VALUES(?,?,?,?)",
                                (track_id,chapter_id,title.strip(),plan.strip()))

    def checklist(self, chapter_id, study_done, practice_done, proof, notes):
        if not proof.strip() and self.rows("SELECT id FROM study_chapters WHERE id=? AND status='Completed'",(chapter_id,)):
            raise ValueError("Completed chapters must retain proof.")
        if not practice_done and self.rows("SELECT id FROM study_chapters WHERE id=? AND status='Completed'",(chapter_id,)):
            raise ValueError("Completed chapters must retain practice and proof.")
        self.transaction(lambda db: (
            db.execute("UPDATE study_missions SET study_done=?,practice_done=?,notes=? WHERE chapter_id=?",
                (int(study_done),int(practice_done),notes,chapter_id)),
            db.execute("UPDATE study_chapters SET proof=? WHERE id=?",(proof,chapter_id))
        ))

    def complete(self, chapter_id):
        rows=self.rows("SELECT m.practice_done,c.proof,c.status FROM study_missions m JOIN study_chapters c ON c.id=m.chapter_id WHERE c.id=?",(chapter_id,))
        if not rows or not rows[0]["practice_done"] or not rows[0]["proof"].strip():
            raise ValueError("Practice must be done and a proof note/path attached.")
        if rows[0]["status"]=="Dropped": raise ValueError("Dropped chapters cannot be completed.")
        self.store.write("UPDATE study_chapters SET status='Completed' WHERE id=?",(chapter_id,))

    def reschedule(self, chapter_id, target, postpone=False, decision=None):
        target=date.fromisoformat(target).isoformat()
        row=self.rows("SELECT postponed FROM study_missions WHERE chapter_id=?",(chapter_id,))
        if not row: raise ValueError("Mission not found.")
        count=row[0]["postponed"]+int(postpone)
        if postpone and count>=2 and decision not in ("slice","drop"):
            raise ValueError("Choose a 30-minute practice slice or deliberate drop.")
        def save(db):
            if decision=="drop":
                db.execute("UPDATE study_chapters SET status='Dropped',reason=? WHERE id=?",("Deliberately stopped after postponement",chapter_id))
            elif decision=="slice":
                db.execute("UPDATE study_missions SET date=?,postponed=?,slice_minutes=30 WHERE chapter_id=?",(target,count,chapter_id))
            else:
                db.execute("UPDATE study_missions SET date=?,postponed=? WHERE chapter_id=?",(target,count,chapter_id))
        self.transaction(save)

    def project(self, track_id, title, deliverable, chapter_ids):
        if not title.strip() or not deliverable.strip() or not 2<=len(set(chapter_ids))<=3:
            raise ValueError("Enter a title, Markdown deliverable and select 2–3 chapters.")
        def save(db):
            for cid in chapter_ids:
                row=db.execute("SELECT track_id FROM study_chapters WHERE id=?",(cid,)).fetchone()
                if not row or row["track_id"]!=track_id: raise ValueError("Chapters must belong to the track.")
                if db.execute("SELECT 1 FROM study_project_chapters WHERE chapter_id=?",(cid,)).fetchone():
                    raise ValueError("A chapter already belongs to a project.")
            pid=db.execute("INSERT INTO study_projects(track_id,title,deliverable) VALUES(?,?,?)",(track_id,title,deliverable)).lastrowid
            db.executemany("INSERT INTO study_project_chapters(project_id,chapter_id) VALUES(?,?)",[(pid,cid) for cid in chapter_ids])
            return pid
        return self.transaction(save)

    def warning(self, track_id):
        rows=self.rows("""SELECT m.study_done,m.practice_done,c.status FROM study_chapters c
            JOIN study_missions m ON m.chapter_id=c.id WHERE c.track_id=? AND c.status<>'Dropped' AND (m.study_done=1 OR m.practice_done=1)
            ORDER BY c.id DESC""",(track_id,))
        count=0
        for r in rows:
            if r["study_done"] and not r["practice_done"]: count+=1
            else: break
        return count>=3

    def markdown(self, track_id):
        tracks=self.rows("SELECT * FROM study_tracks WHERE id=?",(track_id,))
        if not tracks: raise ValueError("Track not found.")
        lines=["# Proof of Work - "+tracks[0]["title"],""]
        for c in self.rows("""SELECT c.*,m.practice_done,m.notes FROM study_chapters c
            JOIN study_missions m ON m.chapter_id=c.id WHERE c.track_id=? ORDER BY c.id""",(track_id,)):
            if c["status"]=="Completed":
                lines.extend(["## "+c["title"],"","Pages: "+c["pages"],"Practice: "+c["practice"],
                    "Proof: "+c["proof"],"Notes: "+c["notes"],""])
        for p in self.rows("SELECT * FROM study_projects WHERE track_id=?",(track_id,)):
            lines.extend(["## Project: "+p["title"],"","Deliverable: "+p["deliverable"],""])
        return "\n".join(lines)

    def filename(self, track_id):
        title=self.rows("SELECT title FROM study_tracks WHERE id=?",(track_id,))[0]["title"]
        return "Proof_of_Work_"+(re.sub(r"[^\w -]","_",title).strip() or "Track")+".md"

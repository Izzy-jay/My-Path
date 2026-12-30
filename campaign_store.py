"""Campaign scheduling and progression stored alongside the legacy study planner."""
from datetime import date, timedelta
import json

class CampaignStore:
    def __init__(self, store):
        self.store = store
        self.db = store.db
        # Preserve a pre-migration backup before introducing campaign tables.
        store.backup()
        names={r['name'] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'levels','study_plan','daily_missions','player_stats','rewards_log','recall_items','inbox'}.issubset(names):
            import shutil
            target=store.path.with_suffix('.pre-campaign-migration.db')
            if not target.exists(): shutil.copy2(store.path,target)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS levels(
          id INTEGER PRIMARY KEY, track_id INTEGER NOT NULL, level_no INTEGER NOT NULL,
          title TEXT NOT NULL, difficulty TEXT NOT NULL DEFAULT 'Medium', required_missions INTEGER NOT NULL DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'Locked', reward_note TEXT DEFAULT '', UNIQUE(track_id,level_no));
        CREATE TABLE IF NOT EXISTS study_plan(
          id INTEGER PRIMARY KEY, start_date TEXT NOT NULL, study_days TEXT NOT NULL,
          max_per_day INTEGER NOT NULL, minutes INTEGER NOT NULL, difficulty TEXT NOT NULL,
          mode TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS daily_missions(
          id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL, track_id INTEGER NOT NULL, chapter_id INTEGER,
          level_id INTEGER, date TEXT NOT NULL, mission_type TEXT NOT NULL, title TEXT NOT NULL,
          description TEXT NOT NULL, difficulty TEXT NOT NULL, xp_reward INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'Open', study_done INTEGER NOT NULL DEFAULT 0,
          practice_done INTEGER NOT NULL DEFAULT 0, proof TEXT DEFAULT '', completed_at TEXT,
          preserved INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS ix_daily_missions_date ON daily_missions(date,status);
        CREATE TABLE IF NOT EXISTS player_stats(
          id INTEGER PRIMARY KEY CHECK(id=1), total_xp INTEGER NOT NULL DEFAULT 0,
          streak INTEGER NOT NULL DEFAULT 0, last_study_day TEXT, title TEXT DEFAULT 'Novice');
        INSERT OR IGNORE INTO player_stats(id) VALUES(1);
        CREATE TABLE IF NOT EXISTS rewards_log(
          id INTEGER PRIMARY KEY, mission_id INTEGER, track_id INTEGER, level_id INTEGER,
          xp INTEGER NOT NULL, badge TEXT, reward_note TEXT DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS recall_items(
          id INTEGER PRIMARY KEY, chapter_id INTEGER NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '',
          due_date TEXT NOT NULL, interval_index INTEGER NOT NULL DEFAULT 0,
          last_answer TEXT DEFAULT '', last_reviewed TEXT, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS inbox(
          id INTEGER PRIMARY KEY, content TEXT NOT NULL, kind TEXT DEFAULT 'Note',
          status TEXT DEFAULT 'Open', created TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        recall_cols={r['name'] for r in self.db.execute("PRAGMA table_info(recall_items)")}
        if 'answer' not in recall_cols:
            import shutil
            target=store.path.with_suffix('.pre-recall-migration.db')
            if not target.exists(): shutil.copy2(store.path,target)
            self.db.execute("ALTER TABLE recall_items ADD COLUMN answer TEXT NOT NULL DEFAULT ''")
        self.db.execute("PRAGMA user_version=2")
        self.db.commit()

    def _tracks(self, mode):
        tracks=self.store.rows("SELECT * FROM study_tracks WHERE active=1 ORDER BY id")
        return tracks[:1] if mode=="focus" else tracks

    def _units(self, mode):
        tracks=self._tracks(mode)
        units=[]
        for track in tracks:
            chapters=self.store.rows("SELECT * FROM study_chapters WHERE track_id=? AND status='Open' ORDER BY COALESCE(chapter_no,id),id",(track['id'],))
            for index,ch in enumerate(chapters,1):
                units.append({"track_id":track['id'],"chapter_id":ch['id'],"chapter":ch['title'],"chapter_index":index,
                  "missions":[("Study",f"Study: {ch['title']}",f"Read pages {ch['pages']}; write a short summary and key terms.",10),
                               ("Practice",f"Practice: {ch['title']}",ch['practice'],40)]})
        if mode=="sequential": units.sort(key=lambda u:(u['track_id'],u['chapter_id']))
        elif mode=="interleave":
            grouped={t['id']:[] for t in tracks}
            for u in units: grouped[u['track_id']].append(u)
            units=[]
            while any(grouped.values()):
                for items in grouped.values():
                    if items: units.append(items.pop(0))
        return units

    def preview(self, options):
        start=date.fromisoformat(options.get('start_date') or date.today().isoformat())
        if start<date.today(): raise ValueError('Start date must be today or later.')
        days=sorted(set(int(d) for d in options.get('study_days',[0,1,2,3,4])))
        cap=int(options.get('max_per_day',2)); minutes=int(options.get('minutes',45))
        difficulty=options.get('difficulty','Steady'); mode=options.get('mode','interleave')
        if not days or any(d<0 or d>6 for d in days) or cap not in (1,2) or minutes not in (30,45,60,90) or difficulty not in ('Casual','Steady','Hardcore') or mode not in ('sequential','interleave','focus'):
            raise ValueError('Check the plan days, daily mission limit, time, difficulty, or scheduling mode.')
        kept=self.store.rows("SELECT * FROM daily_missions WHERE status='Completed'")
        old_load=self.store.rows("SELECT date,count(*) AS n FROM daily_missions WHERE status<>'Completed' GROUP BY date")
        overload_resolved=sum(max(0,r['n']-cap) for r in old_load)
        units=self._units(mode); tasks=[]
        if not units: raise ValueError('No open chapters found on active tracks. Activate a track with open chapters first.')
        for u in units:
            for typ,title,desc,xp in u['missions']:
                tasks.append({**u,'level_no':(u['chapter_index']-1)//3+1,'level_title':f"Level {(u['chapter_index']-1)//3+1}: {u['chapter']}",
                  'level_difficulty':'Easy' if difficulty=='Casual' else 'Hard' if difficulty=='Hardcore' else 'Medium',
                  'mission_type':typ,'title':title,'description':desc,'xp_reward':xp})
            # A portfolio boss follows each third chapter in the track.
            same=[x for x in units if x['track_id']==u['track_id']]
            if u['chapter_index']%3==0:
                level_no=(u['chapter_index']-1)//3+1
                tasks.append({**u,'level_no':level_no,'level_title':f"Level {level_no}: {u['chapter']}",'level_difficulty':'Boss',
                  'mission_type':'Boss Project','title':f"Portfolio Boss: {u['chapter']}",
                  'description':'Create a concise portfolio deliverable using the concepts from this level. Attach a proof note or path.', 'xp_reward':150})
        for track_id in dict.fromkeys(u['track_id'] for u in units):
            group=[u for u in units if u['track_id']==track_id]
            if not group: continue
            last=group[-1];track_title=next((t['title'] for t in self._tracks(mode) if t['id']==track_id),'Campaign')
            level_no=(len(group)+2)//3+1
            tasks.append({**last,'level_no':level_no,'level_title':f"Final Boss: {track_title}",'level_difficulty':'Boss',
              'mission_type':'Boss Project','title':f"Final Portfolio Boss: {track_title}",
              'description':'Combine the campaign concepts in a concise educational portfolio project. Include a deliverable and proof note.', 'xp_reward':150})
        # Boss/ship work is added after each five study days, constrained by the same daily cap.
        schedule=[]; cursor=start; day_count=0; on_day=0
        for task in tasks:
            while cursor.weekday() not in days or on_day>=cap:
                if cursor.weekday() in days: day_count+=1
                cursor+=timedelta(days=1);on_day=0
            task['date']=cursor.isoformat();schedule.append(task);on_day+=1
            if on_day>=cap: cursor+=timedelta(days=1);on_day=0;day_count+=1
        grouped={}
        for item in schedule: grouped.setdefault(item['date'],[]).append(item)
        return {"kept":len(kept),"moved":len(self.store.rows("SELECT id FROM daily_missions WHERE status<>'Completed'")),
          "new":len(schedule),"days_affected":len(grouped),"overload_resolved":overload_resolved,
          "days":[{"date":d,"missions":v} for d,v in sorted(grouped.items())],
          "options":{"start_date":start.isoformat(),"study_days":days,"max_per_day":cap,"minutes":minutes,"difficulty":difficulty,"mode":mode}}

    def apply(self, options):
        preview=self.preview(options); opts=preview['options']
        with self.db:
            self.db.execute("UPDATE study_plan SET active=0")
            plan_id=self.db.execute("INSERT INTO study_plan(start_date,study_days,max_per_day,minutes,difficulty,mode) VALUES(?,?,?,?,?,?)",
              (opts['start_date'],json.dumps(opts['study_days']),opts['max_per_day'],opts['minutes'],opts['difficulty'],opts['mode'])).lastrowid
            # Completed missions, their proof, rewards and ids remain untouched.
            self.db.execute("DELETE FROM daily_missions WHERE status<>'Completed'")
            tracks={r['id']:r for r in self.store.rows("SELECT * FROM study_tracks")}
            for item in preview['days']:
                for m in item['missions']:
                    level_no=m['level_no']
                    self.db.execute("INSERT OR IGNORE INTO levels(track_id,level_no,title,difficulty,status) VALUES(?,?,?,?,?)",
                      (m['track_id'],level_no,m['level_title'],m['level_difficulty'],'Active' if level_no==1 else 'Locked'))
                    self.db.execute("UPDATE levels SET title=?,difficulty=? WHERE track_id=? AND level_no=? AND status<>'Completed'",
                      (m['level_title'],m['level_difficulty'],m['track_id'],level_no))
                    level_id=self.db.execute("SELECT id FROM levels WHERE track_id=? AND level_no=?",(m['track_id'],level_no)).fetchone()[0]
                    self.db.execute("INSERT INTO daily_missions(plan_id,track_id,chapter_id,level_id,date,mission_type,title,description,difficulty,xp_reward) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (plan_id,m['track_id'],m['chapter_id'],level_id,item['date'],m['mission_type'],m['title'],m['description'],opts['difficulty'],m['xp_reward']))
            for level in self.db.execute("SELECT id FROM levels").fetchall():
                self.db.execute("UPDATE levels SET required_missions=(SELECT count(*) FROM daily_missions WHERE level_id=?),status=CASE WHEN status='Completed' THEN status WHEN level_no=1 THEN 'Active' ELSE 'Locked' END WHERE id=?",(level['id'],level['id']))
        self.store.backup();return plan_id

    def complete(self, mission_id, study_done, practice_done, proof):
        rows=self.store.rows("SELECT * FROM daily_missions WHERE id=?",(mission_id,))
        if not rows: raise ValueError('Mission not found.')
        m=rows[0]
        if m['status']=='Completed': return {"xp":0,"badge":None,"duplicate":True}
        level=self.store.rows("SELECT status FROM levels WHERE id=?",(m['level_id'],))
        if level and level[0]['status']=='Locked' and m['mission_type']!='Study':
            raise ValueError('Complete practice and proof for the previous level to unlock this mission.')
        if m['mission_type'] in ('Practice','Boss Project') and (not practice_done or not proof.strip()):
            raise ValueError('Practice completion requires a proof note or path.')
        if m['mission_type']=='Study' and not study_done: raise ValueError('Mark the study task complete first.')
        xp=m['xp_reward'] if m['mission_type'] in ('Study','Practice','Boss Project') else 0
        with self.db:
            self.db.execute("UPDATE daily_missions SET study_done=?,practice_done=?,proof=?,status='Completed',completed_at=? WHERE id=?",
              (int(study_done),int(practice_done),proof,date.today().isoformat(),mission_id))
            stats=self.db.execute("SELECT streak,last_study_day FROM player_stats WHERE id=1").fetchone()
            today=date.today(); yesterday=today-timedelta(days=1)
            if stats['last_study_day']!=today.isoformat():
                planned=self.db.execute("SELECT study_days FROM study_plan WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
                try: study_days=set(json.loads(planned['study_days'])) if planned else {0,1,2,3,4}
                except (ValueError,TypeError): study_days={0,1,2,3,4}
                missed=False
                if stats['last_study_day']:
                    cursor=date.fromisoformat(stats['last_study_day'])+timedelta(days=1)
                    while cursor<today:
                        if cursor.weekday() in study_days: missed=True;break
                        cursor+=timedelta(days=1)
                streak=stats['streak']+1 if stats['last_study_day'] and not missed else 1
                self.db.execute("UPDATE player_stats SET streak=?,last_study_day=? WHERE id=1",(streak,today.isoformat()))
            if xp:
                self.db.execute("UPDATE player_stats SET total_xp=total_xp+? WHERE id=1",(xp,))
                reward=self.db.execute("SELECT reward_note FROM levels WHERE id=?",(m['level_id'],)).fetchone()
                if m['mission_type'] in ('Practice','Boss Project'):
                    self.db.execute("INSERT INTO rewards_log(mission_id,track_id,level_id,xp,badge,reward_note) VALUES(?,?,?,?,?,?)",
                      (mission_id,m['track_id'],m['level_id'],xp,'Portfolio Boss' if m['mission_type']=='Boss Project' else 'Practice with proof',reward['reward_note'] if reward else ''))
                total=self.db.execute("SELECT total_xp FROM player_stats WHERE id=1").fetchone()[0]
                rank='Architect' if total>=3000 else 'Practitioner' if total>=1500 else 'Builder' if total>=600 else 'Apprentice' if total>=150 else 'Novice'
                self.db.execute("UPDATE player_stats SET title=? WHERE id=1",(rank,))
            remaining=self.db.execute("SELECT count(*) FROM daily_missions WHERE level_id=? AND status<>'Completed'",(m['level_id'],)).fetchone()[0]
            if not remaining:
                self.db.execute("UPDATE levels SET status='Completed' WHERE id=?",(m['level_id'],))
                self.db.execute("UPDATE levels SET status='Active' WHERE track_id=? AND level_no=(SELECT level_no+1 FROM levels WHERE id=?) AND status='Locked'",(m['track_id'],m['level_id']))
                level_title=self.db.execute("SELECT title FROM levels WHERE id=?",(m['level_id'],)).fetchone()['title']
                if m['mission_type']=='Boss Project' and level_title.startswith('Final Boss:'):
                    self.db.execute("UPDATE study_tracks SET active=0 WHERE id=?",(m['track_id'],))
                    self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(f"track_status_{m['track_id']}",'Completed'))
                    focus=self.db.execute("SELECT mode FROM study_plan WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
                    active_count=self.db.execute("SELECT count(*) FROM study_tracks WHERE active=1").fetchone()[0]
                    if focus and focus['mode']=='focus' and active_count<2:
                        queued=self.db.execute("SELECT t.id FROM study_tracks t LEFT JOIN settings s ON s.key='track_status_'||t.id WHERE t.active=0 AND COALESCE(s.value,'Queued')='Queued' ORDER BY t.id LIMIT 1").fetchone()
                        if queued:
                            self.db.execute("UPDATE study_tracks SET active=1 WHERE id=?",(queued['id'],))
                            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(f"track_status_{queued['id']}",'Active'))
        self.store.backup()
        if m['mission_type'] in ('Practice','Boss Project') and m['chapter_id']:
            self.create_recall(m['chapter_id'])
        return {"xp":xp,"badge":'Portfolio Boss' if m['mission_type']=='Boss Project' else ('Practice with proof' if m['mission_type']=='Practice' else None),
                "reward_note":reward['reward_note'] if xp and m['mission_type'] in ('Practice','Boss Project') and reward else ''}

    def create_recall(self, chapter_id):
        row=self.store.rows("SELECT title FROM study_chapters WHERE id=?",(chapter_id,))
        if not row: return
        title=row[0]['title']
        prompts=[f"In your own words, what is the main idea of {title}?",
          f"What is one objective you can demonstrate from {title}?",
          f"What did you observe while practicing a concept from {title}?",
          f"What would you improve in your next attempt with {title}?"]
        due=date.today()+timedelta(days=1)
        with self.db:
            if self.db.execute("SELECT 1 FROM recall_items WHERE chapter_id=?",(chapter_id,)).fetchone(): return
            self.db.executemany("INSERT INTO recall_items(chapter_id,question,due_date) VALUES(?,?,?)",
              [(chapter_id,q,due.isoformat()) for q in prompts])
        self.store.backup()

    def review_recall(self, item_id, answer):
        if not answer.strip(): raise ValueError('Write a short answer before marking recall reviewed.')
        row=self.store.rows("SELECT interval_index FROM recall_items WHERE id=? AND active=1",(item_id,))
        if not row: raise ValueError('Recall item not found.')
        # Initial recall is due on Day 1; subsequent offsets reach Day 3, 7, and 14.
        intervals=[2,4,7]
        idx=row[0]['interval_index']
        next_due=date.today()+timedelta(days=intervals[min(idx,len(intervals)-1)])
        with self.db:
            self.db.execute("UPDATE recall_items SET last_answer=?,last_reviewed=?,interval_index=interval_index+1,due_date=?,active=? WHERE id=?",
              (answer.strip(),date.today().isoformat(),next_due.isoformat(),int(idx<len(intervals)),item_id))
        self.store.backup()

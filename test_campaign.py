import tempfile
import unittest
import zipfile
from pathlib import Path
from datetime import date, timedelta

from store import Store
from study_store import StudyStore
from campaign_store import CampaignStore
from web_app import Service, _proof_review_result


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/'test.db')
        self.study=StudyStore(self.store)
        self.campaign=CampaignStore(self.store)

    def tearDown(self):
        self.store.close();self.tmp.cleanup()

    def add_track(self,title,n=4,active=True):
        entries=[(f'Chapter {i}',i*10) for i in range(1,n+1)]
        return self.study.import_track(title,entries,active)

    def options(self,**kw):
        v=dict(start_date=date.today().isoformat(),study_days=[0,1,2,3,4],max_per_day=2,minutes=45,difficulty='Steady',mode='interleave');v.update(kw);return v

    def test_multiple_tracks_and_active_limit(self):
        a=self.add_track('A');b=self.add_track('B')
        c=self.add_track('C',active=False)
        self.assertEqual(len(self.store.rows('SELECT id FROM study_tracks')),3)
        with self.assertRaises(ValueError): self.study.set_track(c,True)
        self.study.set_track(a,False);self.study.set_track(c,True)

    def test_schedule_cap_and_completed_missions_preserved(self):
        tid=self.add_track('A',5)
        self.campaign.apply(self.options())
        rows=self.store.rows('SELECT * FROM daily_missions ORDER BY date,id')
        grouped={}
        for r in rows: grouped[r['date']]=grouped.get(r['date'],0)+1
        self.assertTrue(all(n<=2 for n in grouped.values()))
        first=rows[0]
        if first['mission_type']=='Study':
            self.campaign.complete(first['id'],True,False,'')
        else:
            self.campaign.complete(first['id'],True,True,'proof.md')
        before=self.store.rows('SELECT * FROM daily_missions WHERE id=?',(first['id'],))[0]
        self.campaign.apply(self.options(start_date=date.today().isoformat(),mode='sequential'))
        after=self.store.rows('SELECT * FROM daily_missions WHERE id=?',(first['id'],))[0]
        self.assertEqual(before,after)
        grouped={}
        for r in self.store.rows("SELECT date,count(*) n FROM daily_missions WHERE status<>'Completed' GROUP BY date"):
            grouped[r['date']]=r['n']
        self.assertTrue(all(n<=2 for n in grouped.values()))

    def test_study_only_gets_small_xp_but_no_completion_reward(self):
        self.add_track('A',1)
        self.campaign.apply(self.options())
        study=self.store.rows("SELECT * FROM daily_missions WHERE mission_type='Study'")[0]
        practice=self.store.rows("SELECT * FROM daily_missions WHERE mission_type='Practice'")[0]
        self.campaign.complete(study['id'],True,False,'')
        self.assertEqual(self.store.rows('SELECT total_xp FROM player_stats')[0]['total_xp'],10)
        self.assertEqual(len(self.store.rows('SELECT id FROM rewards_log')),0)
        with self.assertRaises(ValueError): self.campaign.complete(practice['id'],True,True,'')
        self.campaign.complete(practice['id'],True,True,'notes.md')
        self.assertEqual(self.store.rows('SELECT total_xp FROM player_stats')[0]['total_xp'],50)
        self.assertEqual(len(self.store.rows('SELECT id FROM rewards_log')),1)

    def test_mission_action_returns_xp_for_visible_reward_toast(self):
        service=Service(Path(self.tmp.name)/'toast.db')
        tid=service.study.import_track('Toast',[('Chapter',1)],True)
        service.campaign.apply(self.options())
        practice=service.store.rows("SELECT * FROM daily_missions WHERE mission_type='Practice'")[0]
        result=service.action('mission_complete',{'id':practice['id'],'study_done':True,'practice_done':True,'proof':'proof.md'})
        self.assertEqual(result['xp'],40)
        self.assertEqual(result['badge'],'Practice with proof')
        service.store.close()

    def test_levels_unlock_and_final_boss_completes_track(self):
        tid=self.add_track('Final level',1)
        self.campaign.apply(self.options())
        study=self.store.rows("SELECT * FROM daily_missions WHERE mission_type='Study'")[0]
        practice=self.store.rows("SELECT * FROM daily_missions WHERE mission_type='Practice'")[0]
        boss=self.store.rows("SELECT * FROM daily_missions WHERE title LIKE 'Final Portfolio Boss:%'")[0]
        self.campaign.complete(study['id'],True,False,'')
        self.campaign.complete(practice['id'],True,True,'practice-proof.md')
        self.assertEqual(self.store.rows("SELECT status FROM levels WHERE level_no=2")[0]['status'],'Active')
        with self.store.db: self.store.db.execute("UPDATE levels SET reward_note='Take a rest day' WHERE id=?",(boss['level_id'],))
        result=self.campaign.complete(boss['id'],True,True,'portfolio.md')
        self.assertEqual(result['xp'],150)
        self.assertEqual(self.store.rows("SELECT reward_note FROM rewards_log WHERE mission_id=?",(boss['id'],))[0]['reward_note'],'Take a rest day')
        self.assertEqual(self.store.rows("SELECT active FROM study_tracks WHERE id=?",(tid,))[0]['active'],0)

    def test_no_overload_when_cap_one(self):
        self.add_track('A',3)
        p=self.campaign.preview(self.options(max_per_day=1))
        self.assertTrue(all(len(d['missions'])<=1 for d in p['days']))

    def test_recall_day_one_three_seven_fourteen(self):
        tid=self.add_track('Recall',1)
        cid=self.store.rows('SELECT id FROM study_chapters WHERE track_id=?',(tid,))[0]['id']
        self.campaign.create_recall(cid)
        items=self.store.rows('SELECT * FROM recall_items ORDER BY id')
        self.assertEqual(len(items),4)
        self.assertEqual(items[0]['due_date'],(date.today()+timedelta(days=1)).isoformat())
        self.campaign.review_recall(items[0]['id'],'A short recalled answer')
        item=self.store.rows('SELECT * FROM recall_items WHERE id=?',(items[0]['id'],))[0]
        self.assertEqual(item['due_date'],(date.today()+timedelta(days=2)).isoformat())

    def test_track_template_round_trip_has_no_pdf_content(self):
        service=Service(Path(self.tmp.name)/'service.db')
        tid=service.study.import_track('Template book',[('Chapter A',1),('Chapter B',2)],False)
        template=service.track_template(tid)
        self.assertEqual(template['format'],'growth-system-track-template-v1')
        self.assertNotIn('pages_text',str(template))
        new_id=service.action('track_template_import',{'template_json':__import__('json').dumps(template)})
        self.assertEqual(len(service.store.rows('SELECT id FROM study_chapters WHERE track_id=?',(new_id,))),2)
        service.store.close()

    def test_safe_lab_metadata_and_answer_conversion(self):
        service=Service(Path(self.tmp.name)/'safety.db')
        tid=service.study.import_track('Local safety',[('Chapter',1)],False,metadata={
            'study_domain':'Web App Security','lab_environment':'Isolated local VM',
            'authorization_note':'Authorized training targets only.','remediation_focus':'Document mitigations.'})
        chapter=service.store.rows('SELECT * FROM study_chapters WHERE track_id=?',(tid,))[0]
        self.assertEqual(chapter['study_domain'],'Web App Security')
        self.assertEqual(chapter['lab_environment'],'Isolated local VM')
        self.assertIn('defensive remediation',chapter['practice'])
        self.assertIn('Markdown report',chapter['practice'])
        task_id=service.action('answer_convert',{'kind':'task','question':'What is validation?','answer':'A concise explanation.'})
        task=service.store.rows('SELECT * FROM calendar_tasks WHERE id=?',(task_id,))[0]
        self.assertIn('validation',task['title'])
        card_id=service.action('answer_convert',{'kind':'flashcard','chapter_id':chapter['id'],
            'question':'What is validation?','answer':'A concise explanation.'})
        card=service.store.rows('SELECT * FROM recall_items WHERE id=?',(card_id,))[0]
        self.assertEqual(card['answer'],'A concise explanation.')
        self.assertEqual(card['due_date'],date.today().isoformat())
        service.store.close()

    def test_onboarding_defaults_and_offline_proof_fallback(self):
        service=Service(Path(self.tmp.name)/'onboarding.db')
        self.assertFalse(service.state()['onboarding_complete'])
        service.action('onboarding_save',{'role':'Student','study_days':[0,1,2,3,4],'minutes':45,'pace':'Steady'})
        self.assertTrue(service.state()['onboarding_complete'])
        result=_proof_review_result('http://ollama.invalid','qwen3:4b','Chapter','excerpt','proof')
        self.assertTrue(result['offline'])
        self.assertIn('Completeness',result['text'])
        service.store.close()

    def test_backup_zip_restore_round_trip(self):
        source=Service(Path(self.tmp.name)/'source.db')
        source.study.import_track('Restored campaign',[('First',1)],False)
        archive=Path(self.tmp.name)/'backup.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z: z.write(source.store.path,'growth_system.db')
        target=Service(Path(self.tmp.name)/'target.db')
        target.restore_zip(str(archive))
        self.assertEqual(target.store.rows("SELECT title FROM study_tracks")[0]['title'],'Restored campaign')
        source.store.close();target.store.close()

    def test_invalid_restore_zip_is_rejected_without_losing_local_data(self):
        service=Service(Path(self.tmp.name)/'restore-safe.db')
        try:
            service.study.import_track('Keep this track',[('Chapter',1)],False)
            bad=Path(self.tmp.name)/'bad.zip';bad.write_bytes(b'not a ZIP archive')
            with self.assertRaises(ValueError): service.restore_zip(str(bad))
            self.assertEqual(service.store.rows('SELECT title FROM study_tracks')[0]['title'],'Keep this track')
        finally: service.store.close()


if __name__=='__main__': unittest.main()

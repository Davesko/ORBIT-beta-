import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from studio import Studio
import publish_hub as hub
import publish_plan as plan


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(Path(self.tmp.name))
        self.addCleanup(self.s.db.close)
        hub.schema(self.s)
        self.now = datetime(2026,11,20,1,30,tzinfo=plan.TZ).timestamp()
        self.a = self.s.rows("SELECT id FROM agents WHERE project='universe' LIMIT 1")[0]['id']

    def test_no_render_has_a_visible_production_explanation(self):
        jid = self.s.enqueue(self.a,'Select','graph',payload=dict(run='run',auto_step='selection'))
        self.s.db.execute("UPDATE jobs SET status='running',started=? WHERE id=?",(self.now,jid))
        failed = self.s.enqueue(self.a,'Render','graph',payload=dict(run='failed-run',auto_step='render'))
        self.s.db.execute("UPDATE jobs SET status='failed',created=?,error='Missing music' WHERE id=?",(self.now,failed))
        self.s.db.commit()
        result = hub.production_diagnostics(self.s,'universe',[],self.now)
        self.assertEqual((result['rendered_today'],result['published_today'],result['failed_runs']),(0,0,1))
        self.assertEqual(result['active'][0]['stage'],'Jelenetszerkesztés')
        self.assertEqual(result['failures'][0]['reason'],'Missing music')

    def test_daily_counts_use_budapest_midnight_and_project_scope(self):
        account = hub.account_add(self.s,'youtube')['id']
        for pid,at in [('universe',self.now-3600),('universe',self.now-7200),('other',self.now)]:
            self.s.db.execute('INSERT INTO social_posts(id,artifact,project,account,platform,status,finished) VALUES(?,?,?,?,?,?,?)',(pid+str(at),'a',pid,account,'youtube','published',at))
        self.s.db.commit()
        result = hub.production_diagnostics(self.s,'universe',[dict(created=self.now,quality=dict(status='not_verified'))],self.now)
        self.assertEqual(result['day'],'2026-11-20')
        self.assertEqual(result['published_today'],1)
        self.assertEqual((result['rendered_today'],result['verified_today']),(1,0))

    def test_missing_required_music_is_visible_before_render(self):
        from autonomous import plan_schema
        plan_schema(self.s)
        self.s.db.execute('INSERT INTO short_runs VALUES(?,?,?,?,?)',('run','universe','topic',json.dumps(dict(style=dict(music_mode='gta6-auto'))),self.now));self.s.db.commit()
        result=hub.production_diagnostics(self.s,'universe',[],self.now)
        self.assertEqual(len(result['configuration_blockers']),1)
        self.assertIn('nincs használható zenefájl',result['configuration_blockers'][0])


class SelectedFrameTests(unittest.TestCase):
    def test_source_verification_samples_only_the_selected_interval(self):
        from autonomous import plan_schema,run_step
        from gta6 import FORMAT
        with tempfile.TemporaryDirectory() as tmp:
            s=Studio(Path(tmp));self.addCleanup(s.db.close);plan_schema(s)
            aid=s.rows("SELECT id FROM agents WHERE project='universe' LIMIT 1")[0]['id']
            s.safe_path('universe','t.json').write_text(json.dumps(dict(segments=[])))
            source=dict(source_video='source.mp4',duration=60,metadata=dict(origin='stream_watch'))
            data=dict(style=dict(FORMAT),source=source,tracks=[dict(source=source,transcript_file='t.json')],visual_analysis=[dict(frames=[dict(seconds=1)])])
            s.db.execute('INSERT INTO short_runs VALUES(?,?,?,?,?)',('run','universe','topic',json.dumps(data),1));s.db.commit()
            jid=s.enqueue(aid,'selection','graph',payload=dict(run='run',auto_step='selection'));job=dict(s.db.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone())
            montage=dict(shots=[dict(source=0,start=15,end=35)],selection='test')
            with patch('gta6.stream_cut',return_value=montage),patch('stream_editor.choose',side_effect=lambda s,j,d,r,rejected=None:d['montage']),patch('clip_quality.ensure',return_value=dict(status='verified')),patch.object(s,'tool',return_value=dict(summary=dict(frames=[dict(seconds=16)]))) as tool:
                run_step(s,job)
            args=tool.call_args.args[2]
            self.assertEqual(args['analysis_mode'],'focus')
            self.assertTrue(all(15<t<35 for t in args['timestamps']))

    def test_export_verification_keeps_explicit_sample_times(self):
        import clip_quality
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'render.mp4';path.write_bytes(b'video')
            calls=[]
            def tool(*args):calls.append(args[2]);return dict(summary=dict(frames=[],partial=True))
            s=SimpleNamespace(safe_path=lambda *a:path,tool=tool)
            clip_quality.render_review(s,dict(project='p',id='j'),dict(style=dict(quality_profile='stream-reference-v1'),render=dict(saved='render.mp4',metadata=dict(duration=30))),{},None)
            self.assertEqual(calls[0]['analysis_mode'],'focus')
            self.assertEqual(len(calls[0]['timestamps']),5)

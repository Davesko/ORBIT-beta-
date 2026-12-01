import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from studio import Studio
import stream_watch as sw
import short_recovery
from media_tools import import_media


class WatchOptimization(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(Path(self.tmp.name)/'orbit')
        self.addCleanup(self.s.db.close)
        self.pid = sw.ensure(self.s)

    def add_moment(self, mid='0123456789abcdef', score=30, status='found'):
        self.s.db.execute("INSERT INTO stream_moments(id,project,channel,at,score,kind,detail,status,created) VALUES(?,?,'xqc',?,?,'funny','{}',?,?)",
                          (mid,self.pid,time.time(),score,status,time.time()))
        self.s.db.commit()

    def test_counts_are_not_limited_by_page_or_filter(self):
        for i in range(137):
            self.add_moment('%016d' % i, 30 if i<3 else 16)
        snap = sw.snapshot(self.s,self.pid,options=dict(status='candidates'))
        self.assertEqual(snap['counts']['today'],137)
        self.assertEqual(snap['counts']['candidates'],3)
        self.assertEqual(snap['pagination']['total'],3)
        self.assertEqual(len(snap['moments']),3)
        snap = sw.snapshot(self.s,self.pid,options=dict(offset=40))
        self.assertEqual(len(snap['moments']),40)
        self.assertEqual(snap['counts']['today'],137)

    def test_collecting_and_processing_are_independent_switches(self):
        cfg=sw.settings(self.s,self.pid)
        with patch.object(sw,'sync_production'),patch.object(sw,'fetch') as fetch:
            sw.advance(self.s,self.pid,dict(cfg,queue_enabled=False),dict(channels={}),time.time())
        fetch.assert_not_called()
        self.assertFalse(cfg['enabled'])
        self.assertTrue(cfg['queue_enabled'])

    def test_low_space_stops_admission_without_deleting_anything(self):
        cfg=sw.settings(self.s,self.pid)
        with patch('stream_watch.shutil.disk_usage',return_value=SimpleNamespace(free=2*1024**3)):
            health=sw.queue_health(self.s,cfg)
        self.assertFalse(health['allowed'])
        self.assertIn('szabad hely',health['reason'])

    def test_stale_probe_or_missing_chat_cannot_claim_active_listening(self):
        sw.save(self.s,self.pid,dict(enabled=True,game='',channels=['xqc']))
        base=sw.folder(self.s,self.pid)
        (base/'live.json').write_text(json.dumps(dict(checked=time.time()-900,channels=[dict(channel='xqc',live=True)])))
        snap=sw.snapshot(self.s,self.pid)
        self.assertEqual(snap['counts']['watching'],0)
        self.assertEqual(snap['channels'][0]['status_label'],'Frissítésre vár')

    def test_retry_import_preserves_sidecar_and_does_not_duplicate_bytes(self):
        source=Path(self.tmp.name)/'source.mp4';source.write_bytes(b'video fixture')
        name=import_media(self.s,self.pid,source)
        local=self.s.safe_path(self.pid,name)
        note=local.with_suffix('.source.json');note.write_text('{"origin":"stream_watch"}')
        self.assertEqual(import_media(self.s,self.pid,source),name)
        other=self.s.create_project('Another')
        second=self.s.safe_path(other,import_media(self.s,other,source))
        self.assertEqual(local.stat().st_ino,second.stat().st_ino)
        self.assertEqual(note.read_text(),'{"origin":"stream_watch"}')
        self.assertEqual(source.read_bytes(),b'video fixture')
        local.unlink()
        self.assertEqual(second.read_bytes(),b'video fixture')

    def test_cache_pruning_never_removes_referenced_media(self):
        from media_tools import prune_unused_blobs
        source=Path(self.tmp.name)/'media.mp4';source.write_bytes(b'unique fixture')
        name=import_media(self.s,self.pid,source)
        blob=next((self.s.root/'media-blobs').glob('*/*.mp4'))
        import os
        old=time.time()-9*86400
        os.utime(blob,(old,old))
        prune_unused_blobs(self.s)
        self.assertTrue(blob.exists())
        self.s.safe_path(self.pid,name).unlink()
        prune_unused_blobs(self.s)
        self.assertFalse(blob.exists())
        self.assertTrue(source.exists())

    def test_invalid_calendar_date_cannot_crash_scheduler(self):
        self.assertEqual(sw.clean(dict(sw.DEFAULT,not_before='2026-02-31'))['not_before'],'')

    def test_continuous_mode_requires_one_source_and_can_use_one_scene(self):
        from short_style import DEFAULT,validated
        style=validated(DEFAULT,dict(continuous_moment=True,source_count=1,min_shots=1))
        self.assertEqual(style['min_shots'],1)
        with self.assertRaises(ValueError):
            validated(DEFAULT,dict(continuous_moment=True,source_count=2,min_shots=1))

    def test_padding_does_not_pull_in_an_unrelated_sentence(self):
        from gta6 import moment_candidates
        track=dict(source=dict(duration=60),transcript=dict(segments=[
            dict(start=0,end=18,text='That was the payoff.'),
            dict(start=20,end=40,text='A different story.')]))
        choices=moment_candidates(track,dict(min_seconds=12,max_seconds=59),5,10,17.5)
        self.assertTrue(any(18<=c['end']<20 for c in choices))
    def test_window_ends_on_complete_sentence_without_22_second_padding(self):
        from gta6 import moment_candidates
        track=dict(source=dict(duration=60),transcript=dict(segments=[
            dict(start=5,end=10,text='You set up the joke.'),
            dict(start=10,end=19,text='And that is the payoff!'),
            dict(start=19,end=25,text='The reaction finishes here.')]))
        candidates=moment_candidates(track,dict(min_seconds=12,max_seconds=40),12,14,18)
        self.assertTrue(candidates)
        best=max(candidates,key=lambda c:c['score'])
        self.assertTrue(best['sentence_end'])
        self.assertTrue(best['reaction_complete'])
        self.assertLess(best['end']-best['start'],22)


class ResumeRender(unittest.TestCase):
    def test_failed_render_resumes_same_run_with_identical_transcript_and_no_new_jobs(self):
        from clip_farm import configure,PROJECT
        from autonomous import start
        with tempfile.TemporaryDirectory() as tmp,patch('language_bridge.translate_many',side_effect=lambda texts,root:list(texts)):
            s=Studio(Path(tmp));self.addCleanup(s.db.close);configure(s)
            run=start(s,PROJECT,'Real event')
            source=s.safe_path(PROJECT,'sources/video.mp4');source.parent.mkdir(parents=True);source.write_bytes(b'fixture')
            transcript=source.with_suffix('.json');transcript.write_text('{"segments":[]}')
            d=json.loads(s.db.execute('SELECT data FROM short_runs WHERE id=?',(run['run'],)).fetchone()[0])
            d.update(origin='watch:0123456789abcdef',tracks=[dict(source=dict(source_video='sources/video.mp4'),transcript_file='sources/video.json')],montage=dict(shots=[]))
            s.db.execute('UPDATE short_runs SET data=? WHERE id=?',(json.dumps(d),run['run']))
            for stage,jid in run['jobs'].items():
                status='failed' if stage=='render' else 'blocked' if stage in ('metadata','verify') else 'done'
                s.db.execute('UPDATE jobs SET status=?,error=? WHERE id=?',(status,'caption timing' if stage=='render' else '',jid))
            s.db.commit()
            sw.schema(s)
            s.db.execute("INSERT INTO stream_moments(id,project,channel,status,production) VALUES('0123456789abcdef','watch','xqc','producing',?)",(run['run'],));s.db.commit()
            sw.sync_production(s,'watch')
            self.assertEqual(s.db.execute('SELECT count(*) FROM short_runs').fetchone()[0],1)
            self.assertEqual(s.db.execute('SELECT status FROM stream_moments').fetchone()[0],'failed')
            out=short_recovery.resume(s,PROJECT,run['jobs']['render'])
            self.assertEqual(out['run'],run['run'])
            self.assertEqual(len(out['jobs']),3)
            self.assertEqual(transcript.read_text(),'{"segments":[]}')
            self.assertEqual(s.db.execute('SELECT count(*) FROM jobs WHERE project=?',(PROJECT,)).fetchone()[0],8)
            self.assertEqual(s.db.execute('SELECT status FROM jobs WHERE id=?',(run['jobs']['transcript'],)).fetchone()[0],'done')
            self.assertTrue(short_recovery.resume(s,PROJECT,run['jobs']['render'])['existing'])


if __name__ == '__main__':
    unittest.main()

import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import clip_retention as retention
import publish_hub
import stream_watch
from clip_farm import PROJECT
from studio import Studio


class Policy(unittest.TestCase):
    def test_best_fresh_clips_replace_weaker_ones_at_capacity(self):
        now=1000000
        clips=[dict(id=str(i),created=now-1000,score=i,protected=False) for i in range(45)]
        removed=retention.choose(clips,40,3,now)
        self.assertEqual({v['id'] for v,_ in removed},{'0','1','2','3','4'})

    def test_scheduled_clips_consume_capacity_and_never_get_deleted(self):
        now=1000000
        clips=[dict(id='p'+str(i),created=0,score=1,protected=True) for i in range(35)]
        clips += [dict(id=str(i),created=now-1000,score=i,protected=False) for i in range(10)]
        removed=retention.choose(clips,40,3,now)
        self.assertEqual(len(removed),5)
        self.assertFalse(any(v['id'].startswith('p') for v,_ in removed))

    def test_an_unscored_newcomer_cannot_evict_an_existing_stronger_clip(self):
        now=1000000
        clips=[dict(id='good',created=now-1000,score=90),dict(id='new',created=now,score=0,_grace=True)]
        self.assertEqual(retention.choose(clips,1,3,now),[])
        clips[1]['_grace']=False
        self.assertEqual([v['id'] for v,_ in retention.choose(clips,1,3,now+200)],['new'])

    def test_quality_pool_keeps_incumbent_on_tie_and_ignores_age(self):
        clips=[dict(id='incumbent',created=0,score=83),dict(id='challenger',created=1000,score=83)]
        losers=lambda: [v['id'] for v,_ in retention.choose(clips,1,1,10**6,quality_only=True)]
        self.assertEqual(losers(),['challenger'])
        clips[1]['score']=84
        self.assertEqual(losers(),['incumbent'])
        clips[1]['_rejected']=True
        self.assertEqual(losers(),['challenger'])

    def test_stale_clips_expire_and_age_reduces_ranking(self):
        now=1000000
        clips=[dict(id='old',created=now-4*86400,score=100),dict(id='aging',created=now-2*86400,score=100),dict(id='new',created=now-1000,score=70)]
        self.assertEqual({v['id'] for v,_ in retention.choose(clips,1,3,now)},{'old','aging'})


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Studio(Path(self.tmp.name));self.addCleanup(self.s.db.close)
        self.s.create_project('CLIP FARM',pid=PROJECT)
        publish_hub.schema(self.s);retention.schema(self.s);stream_watch.schema(self.s)
        self.s.db.execute('CREATE TABLE IF NOT EXISTS short_runs(id TEXT PRIMARY KEY,project TEXT,query TEXT,data TEXT,created REAL)')
        self.now=time.time()
        self.path=self.s.safe_path(PROJECT,'renders/short-123456789abc.mp4');self.path.parent.mkdir(exist_ok=True);self.path.write_bytes(b'old video')
        self.path.with_suffix('.srt').write_text('real captions')
        self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',('a',PROJECT,'clip',str(self.path),'video',self.now-5000,None))
        self.s.db.execute('INSERT INTO short_runs VALUES(?,?,?,?,?)',('run',PROJECT,'clip',json.dumps(dict(render=dict(saved='renders/'+self.path.name))),self.now-5000));self.s.db.commit()
        self.video=dict(id='a',project=PROJECT,score=20,created=self.now-5000)

    def post(self,status,external=''):
        self.s.db.execute('INSERT INTO social_posts(id,artifact,project,account,platform,status,external_id) VALUES(?,?,?,?,?,?,?)',('post','a',PROJECT,'account','youtube',status,external));self.s.db.commit()

    def test_local_removal_preserves_online_publication_receipt_and_run_history(self):
        self.post('published','youtube-id')
        freed=retention.remove(self.s,self.video,'Worse clip',self.now)
        self.assertGreater(freed,0);self.assertFalse(self.path.exists())
        self.assertFalse(self.path.with_suffix('.srt').exists())
        self.assertEqual(self.s.db.execute('SELECT external_id FROM social_posts').fetchone()[0],'youtube-id')
        data=json.loads(self.s.db.execute('SELECT data FROM short_runs').fetchone()[0]);self.assertTrue(data['retention']['retired'])
        self.assertEqual(len(list((self.s.root/'clip-retention-staging').glob('*'))),0)

    def test_scheduled_or_uncertain_upload_is_protected_on_final_recheck(self):
        for status,external in [('scheduled',''),('uploading',''),('failed','uncertain-id')]:
            self.s.db.execute('DELETE FROM social_posts');self.s.db.commit();self.post(status,external)
            self.assertEqual(retention.remove(self.s,self.video,'Worse clip',self.now),0)
            self.assertTrue(self.path.exists())

    def test_database_failure_restores_the_original_files(self):
        self.s.db.execute("CREATE TRIGGER refuse_retirement BEFORE INSERT ON clip_retention_events BEGIN SELECT RAISE(ABORT,'blocked'); END")
        self.s.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):retention.remove(self.s,self.video,'Worse clip',self.now)
        self.assertEqual(self.path.read_bytes(),b'old video')
        self.assertEqual(self.path.with_suffix('.srt').read_text(),'real captions')

    def test_rejected_watch_raw_removed_only_after_all_provenance_checks(self):
        mid='abc';raw='sources/moments/live.mp4';copy='inputs/media/copied.mp4'
        paths=[self.s.safe_path('universe',raw),self.s.safe_path(PROJECT,copy)]
        for path in paths:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'clip')
        note=dict(origin='stream_watch',moment=mid)
        paths[0].with_suffix('.source.json').write_text(json.dumps(note))
        data=dict(origin='watch:'+mid,local_sources=[dict(source_video=copy)],style=dict(caption_position='facecam-seam'),editorial_quality=dict(rejected=True))
        self.s.db.execute('UPDATE short_runs SET data=? WHERE id=?',(json.dumps(data),'run'))
        self.s.db.execute("INSERT INTO stream_moments(id,project,channel,status,file,production,at) VALUES(?,?,?,'failed',?,'run',0)",(mid,'universe','channel',raw))
        self.s.db.commit()
        stream_watch.release_losing_media(self.s,'universe')
        self.assertTrue(all(path.is_file() for path in paths))
        paths[1].with_suffix('.source.json').write_text(json.dumps(note))
        stream_watch.release_losing_media(self.s,'universe')
        self.assertFalse(any(path.exists() for path in paths))
        self.assertEqual(tuple(self.s.db.execute('SELECT status,file FROM stream_moments WHERE id=?',(mid,)).fetchone()),('retired',None))

    def test_manual_file_or_other_project_cannot_be_purged(self):
        with self.assertRaises(ValueError):retention._render_path(self.s,'universe',str(self.path))
        manual=self.path.with_name('my-music-video.mp4');manual.write_bytes(b'owned')
        with self.assertRaises(ValueError):retention._render_path(self.s,PROJECT,str(manual))
        self.assertTrue(manual.exists())

    def test_interrupted_cleanup_restores_an_uncommitted_render(self):
        folder=self.s.root/'clip-retention-staging'/'interrupted';folder.mkdir(parents=True)
        manifest=dict(artifact='a',files=[dict(source=str(self.path),name=self.path.name)])
        (folder/'manifest.json').write_text(json.dumps(manifest));os.replace(self.path,folder/self.path.name)
        retention.recover_staging(self.s)
        self.assertEqual(self.path.read_bytes(),b'old video')

    def test_retention_removes_loser_and_its_raw_media_before_admitting_winner(self):
        from publish_plan import eligible
        raw='sources/moments/loser.mp4'
        copied='inputs/media/loser.mp4'
        raw_files=[self.s.safe_path('universe',raw),self.s.safe_path(PROJECT,copied)]
        for path in raw_files:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'raw')
            path.with_suffix('.source.json').write_text(json.dumps(dict(origin='stream_watch',moment='loser')))
        loser=dict(render=dict(saved='renders/'+self.path.name),origin='watch:loser',complete=True,local_sources=[dict(source_video=copied)])
        self.s.db.execute('UPDATE short_runs SET data=? WHERE id=?',(json.dumps(loser),'run'))
        self.s.db.execute("INSERT INTO stream_moments(id,project,channel,status,file,production,at) VALUES('loser','universe','streamer','produced',?,'run',0)",(raw,))
        winner_path=self.path.with_name('short-abcdef123456.mp4')
        winner_path.write_bytes(b'new')
        self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',('b',PROJECT,'winner',str(winner_path),'video',self.now-200,None))
        winner=dict(render=dict(saved='renders/'+winner_path.name),complete=True,retention_pending=True)
        self.s.db.execute('INSERT INTO short_runs VALUES(?,?,?,?,?)',('winner',PROJECT,'clip',json.dumps(winner),self.now-200))
        self.s.db.commit()
        candidates=[self.video,dict(id='b',project=PROJECT,score=90,created=self.now-200)]
        self.assertFalse(eligible(dict(hidden=False,score=90,retention_pending=True),40))
        with patch.object(publish_hub,'videos',return_value=candidates):
            result=retention.tick(self.s,dict(keep_max_videos=1),now=self.now,force=True)
        self.assertEqual(result['removed'],1)
        self.assertFalse(self.path.exists())
        self.assertTrue(winner_path.exists())
        self.assertIsNone(self.s.db.execute("SELECT json_extract(data,'$.retention_pending') FROM short_runs WHERE id='winner'").fetchone()[0])
        stream_watch.release_losing_media(self.s,'universe')
        self.assertFalse(any(path.exists() for path in raw_files))


if __name__=='__main__':unittest.main()

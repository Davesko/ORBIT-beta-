import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import clip_farm
import highlight_fallback as archive
import stream_watch
from studio import Studio


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s=Studio(Path(tmp.name))
        self.addCleanup(self.s.db.close)
        clip_farm.configure(self.s)
        self.pid=stream_watch.ensure(self.s)
        self.cfg=stream_watch.save(self.s,self.pid,dict(enabled=True,channels=['kaicenat','yt:ishowspeed']))
        self.now=time.time()

    def jobs(self):
        return self.s.rows("SELECT * FROM jobs WHERE json_extract(payload,'$.highlight_watch') IS NOT NULL")

    def test_admission_and_cooldown(self):
        self.s.db.execute("INSERT INTO stream_moments(id,project,channel,status,at,vod,start,score) VALUES('peak',?,'kaicenat','found',?,'vod',0,90)",(self.pid,self.now))
        self.s.db.commit()
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now)
        self.assertFalse(self.jobs())
        self.s.db.execute("UPDATE stream_moments SET status='dismissed'")
        self.s.db.commit()
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now)
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now+1)
        self.assertEqual(len(self.jobs()),1)
        self.s.db.execute("UPDATE jobs SET status='done'")
        self.s.db.commit()
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now+15)
        self.assertEqual(len(self.jobs()),1)
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now+31)
        self.assertEqual(len(self.jobs()),2)

    def test_search_to_real_production_queue(self):
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now)
        items=[dict(id='twc:Moment'+str(i),title='Chase '+str(i),duration=25,view_count=i*100,
                    categories=['Grand Theft Auto VI'],timestamp=self.now) for i in range(5)]
        def runtime(s,request,timeout):
            if request['operation']=='twitch_clips':return dict(candidates=items+items)
            if request['operation']=='search':raise ValueError('YouTube offline')
            return next(m for m in items if m['id']==request['video_id'])
        with patch('gta6.runtime',side_effect=runtime), patch('highlight_fallback.web_moments',return_value=([],[])):
            clip_farm.run_research(self.s,self.jobs()[0])
        data=json.loads(self.s.rows('SELECT data FROM short_runs')[0]['data'])
        self.assertTrue(data['retention_pending'])
        self.assertEqual(data['style']['source_count'],5)
        self.assertFalse(data['style']['continuous_moment'])
        source=data['source_bundle']['sources']
        self.assertEqual([x['id'] for x in source],[x['id'] for x in reversed(items)])
        self.assertEqual(source[0]['window']['duration'],25)
        clip_farm.run_research(self.s,self.jobs()[0])
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM short_runs').fetchone()[0],1)
        self.s.db.execute("UPDATE jobs SET status='done'")
        self.s.db.execute("UPDATE short_runs SET data=json_set(data,'$.complete',1)")
        self.s.db.commit()
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now+2)
        self.assertEqual(len(self.jobs()),2)

    def test_discovery_hands_off_new_broadcaster_and_timestamp(self):
        vid='abcdefghijk'
        hit=dict(id=vid,title='GTA 6 gameplay',at=180,web_page='https://example.org/news')
        meta=dict(id=vid,title='GTA 6 gameplay',channel='New creator',channel_follower_count=1000001,
                  duration=800,timestamp=self.now,categories=['Gaming'])
        def runtime(s,request,timeout):
            return meta if request['operation']=='probe' else dict(candidates=[])
        with patch('gta6.runtime',side_effect=runtime), patch('highlight_fallback.web_moments',return_value=([hit],[])):
            found,_,_=archive.discover(self.s,self.cfg,1,lambda _:None)
        self.assertEqual(found[0]['window'],dict(start=165,duration=90))
        self.assertEqual(found[0]['discovery_page'],hit['web_page'])
        self.assertEqual(found[0]['channel'],'New creator')

    def test_live_arrival_during_search_yields_before_handoff(self):
        from execution_queue import DeferredExecution
        archive.enqueue_idle(self.s,self.pid,self.cfg,self.now)
        job=self.jobs()[0]
        def discovery(s,cfg,index,stage):
            stage('web')
            self.fail('priority check failed')
        with patch.object(archive,'busy',side_effect=[False,True]), patch.object(archive,'discover',side_effect=discovery):
            with self.assertRaises(DeferredExecution):
                archive.research(self.s,job,json.loads(job['payload']))
        self.assertFalse(self.s.rows('SELECT id FROM short_runs'))

    def test_montage_uses_only_available_tracks(self):
        track=dict(source=dict(duration=30),transcript=dict(segments=[]))
        for count in (1,2,3,5):
            edit=archive.montage([track]*count,{})
            self.assertEqual([s['source'] for s in edit['shots']],list(reversed(range(count))))
            self.assertLessEqual(edit['duration'],60)
            self.assertGreaterEqual(edit['duration'],10)

class RankedEditTests(unittest.TestCase):
    def test_dead_air_cut_keeps_rank_and_speech(self):
        from montage import countdown_graphics
        shots=[dict(source=i,start=0,end=7) for i in reversed(range(5))]
        words=[dict(start=0,end=2),dict(start=4,end=7)]
        tracks=[dict(transcript=dict(segments=[dict(words=words)])) for _ in shots]
        paced=archive.pace_highlights(shots,tracks,[])
        self.assertEqual(len(paced),10)
        self.assertEqual(paced[0]['end'],2.15)
        self.assertEqual(paced[1]['start'],3.84)
        labels=countdown_graphics(paced,[90]*len(paced))
        self.assertIn('0:00:00.00,0:00:01.90',labels)
        self.assertIn('TOP 5 MOMENTS',labels)
        self.assertEqual([line.split('}#')[-1] for line in labels.splitlines() if '}#' in line],list('5544332211'))

class GtaOnlyTests(unittest.TestCase):
    def test_conflicting_source_category_or_other_game_rejects_even_with_gta_title(self):
        from gta6 import DEFAULT
        for title,category in [('GTA VI','Minecraft'),('GTA V RP','Grand Theft Auto VI'),('LMAO','Gaming')]:
            self.assertFalse(archive.gta_source(dict(title=title,categories=[category],duration=30),DEFAULT))

    def test_countdown_identifies_game(self):
        from montage import countdown_graphics
        self.assertIn('TOP 3 GTA 6 MOMENTS',countdown_graphics([dict(source=i) for i in range(3)],[90]*3,True))

class WebDiscoveryTests(unittest.TestCase):
    def test_article_embeds_and_direct_results_share_identity_and_timestamp(self):
        page='https://example.org/gameplay'
        direct='https://www.youtube.com/watch?v=abcdefghijk'
        results=dict(results=[dict(url=page),dict(url=direct)])
        with patch('research.search',return_value=results), patch('public_web.fetch',return_value=('<iframe src="https://www.youtube-nocookie.com/embed/abcdefghijk?start=75"></iframe>',page)):
            found,errors=archive.web_moments(None,0,'kaicenat',lambda _:None)
        self.assertFalse(errors)
        self.assertEqual([(v['id'],v['at'],v['web_page']) for v in found],[('abcdefghijk',75,page)])
        self.assertIsNone(archive.media_link('https://kick.com.evil.example/kai/clips/clip_abcdef'))
        self.assertEqual(archive.media_link('https://kick.com/kai?clip=clip_abcdef'),('kick:kai:clip_abcdef',0))

    def test_original_channel_metadata(self):
        self.assertEqual(archive.web_creator(dict(id='abcdefghijk',channel='Speed',uploader_id='@IShowSpeed'),[]),'Speed')
        self.assertIsNone(archive.web_creator(dict(id='abcdefghijk',channel='IShowSpeed',uploader_id='@fan123'),[]))
        self.assertIsNone(archive.web_creator(dict(id='twc:abcdef',channel='smallchannel',uploader_id='kaicenat'),[]))
        self.assertEqual(archive.web_creator(dict(channel='New creator',channel_follower_count=1700000),[]),'New creator')

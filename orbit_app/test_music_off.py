import json
import unittest
from unittest.mock import patch
import test_production_quality as fixtures
import test_publication as publications
import production_quality
from publish_score import compute


class MusicOffTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.PublicationBoundaryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.seed_run()

    def configure(self, mode='off', review='verified'):
        f=self.fixture
        f.data.update(style=dict(quality_profile='stream-reference-v1',music_mode=mode),reference_review=dict(status=review))
        f.save_run()
        return production_quality.inspect(f.s,'universe',f.path,verify_bytes=True)

    def test_original_audio_can_pass_without_a_background_track(self):
        self.assertEqual(self.configure()['status'],'verified')

    def test_music_off_does_not_bypass_actual_export_review(self):
        self.assertEqual(self.configure(review='needs_review')['status'],'not_verified')

    def test_explicit_music_requirement_still_blocks_without_track(self):
        self.assertEqual(self.configure(mode='gta6-auto')['status'],'not_verified')

    def test_priority_does_not_penalize_explicitly_disabled_music(self):
        run=dict(complete=True,decode='passed',captions=True,layout='stack',quality_profile='stream-reference-v1',music_mode='off',reference_review=dict(status='verified'))
        self.assertGreater(compute('clip',dict(short=True,duration=30),'A genuine moment',run,None)['score'],39)
        run['reference_review']['status']='needs_review'
        self.assertLess(compute('clip',dict(short=True,duration=30),'A genuine moment',run,None)['score'],40)

    def test_renderer_never_requests_a_music_asset_when_disabled(self):
        from autonomous import run_step
        f=publications.PublicationTests();f.setUp();self.addCleanup(f.doCleanups)
        d=f.data();d['style'].update(music_mode='off',quality_profile='stream-reference-v1')
        d['transcript']='source.json';d['tracks'][0]['transcript_file']='source.json';d['tracks'][0]['source']['duration']=12
        f.s.safe_path('universe','source.json').write_text(json.dumps(dict(segments=[dict(start=0,end=12,text='Actual source speech.')])))
        f.s.db.execute('INSERT INTO short_runs VALUES(?,?,?,?,?)',('run','universe','topic',json.dumps(d),1));f.s.db.commit()
        f.s.enqueue(f.a,'render','graph',payload=dict(run='run',auto_step='render'));job=f.s.claim(('graph',))
        with patch('stream_music.select',side_effect=AssertionError('Music must remain disabled')),patch.object(f.s,'tool',return_value=dict(saved='renders/new.mp4')) as tool:
            run_step(f.s,job)
        args=tool.call_args.args[2]
        self.assertEqual(tool.call_args.args[1],'render_short')
        self.assertNotIn('music_plan',args)
        self.assertEqual(args['segments'][0]['source_video'],'source.mp4')

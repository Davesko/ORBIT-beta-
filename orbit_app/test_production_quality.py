import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from studio import Studio
import publish_hub as hub
import production_quality as quality
from autonomous import plan_schema


class PublicationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(Path(self.tmp.name))
        self.addCleanup(self.s.db.close)
        hub.schema(self.s)
        plan_schema(self.s)
        self.path = self.s.safe_path('universe', 'renders/a.mp4')
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_bytes(b'video')
        self.manifest = dict(width=1080, height=1920, duration=30, bytes=5, quality=dict(full_decode='passed'))
        self.path.with_suffix('.json').write_text(json.dumps(self.manifest))
        self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)', ('vid', 'universe', 'a.mp4', str(self.path), 'video', time.time(), 'render'))
        self.s.db.commit()

    def account(self, connected=True):
        aid = hub.account_add(self.s, 'instagram')['id']
        if connected:
            self.s.db.execute("UPDATE social_accounts SET status='connected' WHERE id=?", (aid,))
            self.s.db.commit()
        return aid

    def seed_run(self, complete=True):
        self.data = dict(complete=complete, render=dict(saved='renders/a.mp4'), metadata=dict(title='A real moment'))
        self.save_run()
        self.report = self.s.safe_path('universe', 'runs/run/quality-check.json')
        self.report.parent.mkdir(parents=True)
        self.report.write_text(json.dumps(dict(status='READY_FOR_APPROVAL', video='renders/a.mp4', sha256=quality.digest(self.path), metadata=self.data['metadata'])))

    def save_run(self):
        self.s.db.execute('INSERT OR REPLACE INTO short_runs VALUES(?,?,?,?,?)', ('run', 'universe', 'topic', json.dumps(self.data), time.time()))
        self.s.db.commit()

    def test_single_archive_highlight_and_collapsed_ranking(self):
        shot = dict(duration=15, source_video='clip.mp4', layout='cover',
                    composition=dict(mode='stack', top_fraction=.36))
        manifest = dict(self.manifest, segments=[shot, shot])
        montage = dict(selection='archive_highlights', shots=[dict(source=0)])
        data = dict(montage=montage)
        probe = SimpleNamespace(stderr='Duration: 00:00:30.00\nVideo: h264, 1080x1920 [SAR 1:1 DAR 9:16]\nAudio: aac')
        frame = SimpleNamespace(returncode=0, stdout=bytes([128]) * (108*192*3))
        with patch.object(quality.subprocess, 'run', side_effect=[probe, frame, frame]):
            evidence = quality.farm_evidence(self.s, quality.FARM, self.path, manifest, data)
        self.assertEqual(evidence['shots'], 2)
        montage['shots'].append(dict(source=1))
        with self.assertRaisesRegex(ValueError, 'két külön forrás'):
            quality.farm_evidence(self.s, quality.FARM, self.path, manifest, data)

    def test_invalid_second_destination_creates_no_partial_upload(self):
        a, b = self.account(), self.account(False)
        with self.assertRaises(ValueError):
            hub.post(self.s, 'vid', [a, b], 'Title')
        self.s.db.commit()  # a later request must not commit a partial post either
        self.assertEqual(self.s.rows('SELECT id FROM social_posts'), [])
        self.assertEqual(self.s.rows("SELECT id FROM jobs WHERE kind='youtube_upload'"), [])

    def test_missing_review_cannot_be_overridden_by_checkbox(self):
        self.seed_run()
        self.report.unlink()
        with self.assertRaisesRegex(ValueError, 'Minőségellenőrzés'):
            hub.post(self.s, 'vid', [self.account()], 'Title', accept_unverified=True)

    def test_same_size_replacement_is_blocked_by_both_upload_paths(self):
        self.seed_run()
        self.path.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'megváltozott'):
            hub.post(self.s, 'vid', [self.account()], 'Title')
        import youtube
        with patch('youtube.read_state', return_value=dict(connected=True)), self.assertRaisesRegex(ValueError, 'megváltozott'):
            youtube.queue_upload(self.s, 'universe', 'vid', 'Title')

    def test_changed_metadata_invalidates_report(self):
        self.seed_run()
        self.data['metadata']['title'] = 'Unsupported claim'
        self.save_run()
        self.assertEqual(quality.inspect(self.s, 'universe', self.path)['status'], 'not_verified')

    def test_queued_upload_rechecks_the_actual_file_before_network(self):
        self.seed_run()
        hub.post(self.s, 'vid', [self.account()], 'Title')
        job = self.s.claim(('youtube_upload',))
        self.path.write_bytes(b'other')
        with patch('publish_hub.subprocess.Popen') as process, self.assertRaisesRegex(ValueError, 'megváltozott'):
            hub.run_post(self.s, job)
        process.assert_not_called()
        self.assertEqual(self.s.rows('SELECT status FROM social_posts')[0]['status'], 'failed')

    def test_old_or_cancelled_job_never_uploads(self):
        pid = hub.post(self.s, 'vid', [self.account()], 'Title')['posts'][0]['id']
        job = self.s.claim(('youtube_upload',))
        self.s.db.execute("UPDATE social_posts SET status='published',external_id='remote-id' WHERE id=?", (pid,))
        self.s.db.commit()
        with patch('publish_hub.subprocess.Popen') as process:
            hub.run_post(self.s, job)
        process.assert_not_called()

    def test_success_without_platform_receipt_never_means_published(self):
        hub.post(self.s, 'vid', [self.account()], 'Title')
        job = self.s.claim(('youtube_upload',))
        class NoReceipt:
            def __init__(self, *args, **kwargs):
                pass
            def communicate(self, *args, **kwargs):
                return b'{"ok":true}', b''
        with patch('publish_hub.subprocess.Popen', NoReceipt), self.assertRaisesRegex(ValueError, 'videóazonosítót'):
            hub.run_post(self.s, job)
        self.assertEqual(self.s.rows('SELECT status FROM social_posts')[0]['status'], 'failed')

    def test_stream_with_missing_editorial_review_is_blocked(self):
        self.seed_run()
        self.data['origin'] = 'watch:moment'
        self.save_run()
        self.assertEqual(quality.inspect(self.s, 'universe', self.path)['status'], 'not_verified')

    def test_recheck_is_deduplicated_and_only_verification_is_queued(self):
        self.seed_run()
        aid = self.s.rows("SELECT id FROM agents WHERE project='universe' LIMIT 1")[0]['id']
        prior = self.s.enqueue(aid, 'verify', 'graph', payload=dict(run='run', auto_step='verify'))
        self.s.db.execute("UPDATE jobs SET status='done' WHERE id=?", (prior,))
        self.s.db.commit()
        first = quality.recheck(self.s, 'vid')
        second = quality.recheck(self.s, 'vid')
        self.assertEqual(first['job'], second['job'])
        self.assertTrue(second['existing'])
        payload = json.loads(self.s.db.execute('SELECT payload FROM jobs WHERE id=?', (first['job'],)).fetchone()[0])
        self.assertEqual(payload['auto_step'], 'verify')
        self.assertTrue(payload['quality_recheck'])
        self.assertEqual(self.s.rows("SELECT id FROM jobs WHERE kind='youtube_upload'"), [])
        self.assertFalse(json.loads(self.s.db.execute('SELECT data FROM short_runs WHERE id=?', ('run',)).fetchone()[0])['complete'])


class StreamEvidenceTests(unittest.TestCase):
    def test_long_peak_preserves_the_cause_and_start_of_the_reaction(self):
        import stream_watch as watch
        cfg = watch.clean({})
        start, duration = watch.window(dict(at=5000, end=5090), 1000, cfg)
        self.assertEqual(duration, 60)
        self.assertAlmostEqual(start, 5000 - watch.LEAD - cfg['before'] - 1000)
        start, duration = watch.window(dict(at=5000, end=5090), 1000, dict(cfg, before=90))
        self.assertEqual(duration, 60)
        self.assertAlmostEqual(start, 5000 - watch.LEAD - 30 - 1000)

    def test_frame_timeout_is_unverified(self):
        import clip_quality
        import subprocess
        with patch('clip_quality.subprocess.run', side_effect=subprocess.TimeoutExpired('ffmpeg', 30)):
            self.assertEqual(clip_quality.opening('ffmpeg', 'video')['status'], 'not_verified')

    def test_replacing_source_invalidates_editorial_cache(self):
        import clip_quality
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 't.json').write_text(json.dumps(dict(segments=[dict(start=0, end=10, text='A complete story.')])))
            (root / 'source.mp4').write_bytes(b'old')
            s = SimpleNamespace(root=root, safe_path=lambda pid, name: root / name)
            data = dict(tracks=[dict(transcript_file='t.json', source=dict(source_video='source.mp4'))], montage=dict(shots=[dict(source=0, start=0, end=10)]))
            review = lambda *a: dict(**{key: True for key in clip_quality.FIELDS}, problems=[])
            with patch.object(clip_quality, 'opening', return_value=dict(status='passed')):
                version = clip_quality.ensure(s, dict(project='p'), data, review)['version']
                (root / 'source.mp4').write_bytes(b'replaced')
                self.assertNotEqual(version, clip_quality.ensure(s, dict(project='p'), data, review)['version'])

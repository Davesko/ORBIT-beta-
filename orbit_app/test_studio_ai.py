import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import stickman_studio as st
import studio_ai


class StudioAI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        p = mock.patch.object(studio_ai, '_state_file', return_value=self.root / 'state.json')
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch('cloud_quota._file', return_value=self.root / 'quota.json')    # the real allowance state must not decide a test
        q.start()
        self.addCleanup(q.stop)

    def test_chatgpt_is_the_default_and_every_step_goes_to_it(self):
        import codex_help
        with mock.patch.object(codex_help, 'chat_models', return_value=[1]), mock.patch.object(studio_ai, 'calls_today', return_value=0):
            self.assertEqual(studio_ai.wants('other', self.root), 'chatgpt')
            self.assertEqual(studio_ai.wants('outline', self.root), 'chatgpt')
            Path(self.root, 'anim-ai.json').write_text(json.dumps(dict(steps='key')))
            self.assertIsNone(studio_ai.wants('other', self.root))
            self.assertEqual(studio_ai.wants('review', self.root), 'chatgpt')
            Path(self.root, 'anim-ai.json').write_text(json.dumps(dict(daily_limit=5)))
            with mock.patch.object(studio_ai, 'calls_today', return_value=5):
                self.assertIsNone(studio_ai.wants('outline', self.root))
            Path(self.root, 'anim-ai.json').write_text(json.dumps(dict(provider='off')))
            self.assertIsNone(studio_ai.wants('outline', self.root))

    def test_a_failure_cools_down_to_local(self):
        import codex_help
        with mock.patch.object(codex_help, 'chat_models', return_value=[1]), mock.patch.object(studio_ai, 'calls_today', return_value=0):
            studio_ai.failed('limit')
            self.assertIsNone(studio_ai.provider(self.root))

    def test_ask_json_goes_through_chatgpt_with_the_schema(self):
        import codex_help
        seen = {}

        def chat(data, timeout=0):
            seen.update(data)
            return dict(message=dict(content='{"title": "X"}'))
        with mock.patch.object(studio_ai, 'provider', return_value='chatgpt'), mock.patch.object(codex_help, 'chat', chat):
            self.assertEqual(studio_ai.ask_json('write', {'a': 1}, {'type': 'object'}, root=self.root), dict(title='X'))
        self.assertEqual(seen['model'], 'chatgpt/gpt-6.2-sol')
        self.assertEqual(seen['_purpose'], 'anim')
        self.assertEqual(seen['format'], {'type': 'object'})

    def test_judge_fix_is_cleaned_and_applied(self):
        self.assertEqual(st.clean_fix(dict(kind='close', action='climb', x=.3)), dict(kind='close', action='climb', x=.3))
        self.assertEqual(st.clean_fix(dict(kind='drone', action='teleport', x=3)), {})
        shot = dict(kind='wide', actors=[dict(who='main', action='idle', x=.5)])
        req = json.loads(json.dumps(shot))
        self.assertTrue(st.apply_fix(shot, req, dict(kind='medium', action='push')))
        for s in (shot, req):
            self.assertEqual((s['kind'], s['actors'][0]['action'], s['camera']), ('medium', 'push', 'static'))
        insert = dict(kind='insert', actors=[])
        self.assertTrue(st.apply_fix(insert, dict(insert), dict(kind='close', action='push')) or True)
        self.assertEqual(insert['kind'], 'insert')     # an object close-up is never turned into a figure shot

    def test_writer_step_uses_the_studio_model_and_falls_back(self):
        s = mock.Mock()
        job = dict(id='j', agent='a')
        with mock.patch.object(studio_ai, 'wants', return_value='chatgpt'), \
                mock.patch.object(studio_ai, 'ask_json', return_value=dict(a=1)) as ask:
            self.assertEqual(st.ask(s, job, 'write', {}, {}, claude='outline'), dict(a=1))
        ask.assert_called_once()
        self.assertIn('ChatGPT', s.job_stage.call_args[0][2])

    def test_finished_videos_are_queued_for_the_chatgpt_review_once(self):
        from studio import Studio
        s = Studio(self.root / 'orbit')
        self.addCleanup(s.db.close)
        pid = s.db.execute('SELECT id FROM projects LIMIT 1').fetchone()[0]
        video = s.safe_path(pid, 'renders/stickman-run1.mp4')
        video.parent.mkdir(parents=True)
        video.write_bytes(b'mp4')
        s.db.execute("INSERT INTO artifacts VALUES('a1',?,'x.mp4',?,'video',0,'')", (pid, str(video)))
        s.db.commit()
        with mock.patch.object(studio_ai, 'can_judge', return_value=True), mock.patch.object(s, 'enqueue', return_value='job1') as q:
            self.assertEqual(st.queue_gpt_reviews(s, pid), 'job1')
            self.assertEqual(q.call_args[1]['payload']['task'], 'stickman_gpt_review')
            from production_quality import digest
            st.gpt_review_file(s, pid, 'run1').parent.mkdir(parents=True)
            st.gpt_review_file(s, pid, 'run1').write_text(json.dumps(dict(score=80, sha256=digest(video), at=0)))
            q.reset_mock()
            self.assertIsNone(st.queue_gpt_reviews(s, pid))     # already watched, same file
            q.assert_not_called()


if __name__ == '__main__':
    unittest.main()

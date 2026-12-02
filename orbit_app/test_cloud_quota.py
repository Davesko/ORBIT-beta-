"""2 Dec (owner): a used-up cloud allowance means local work where it makes sense, a skipped step where it does not."""
import time
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cloud_quota


class Quota(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(cloud_quota, '_file', return_value=Path(self.tmp.name) / 'q.json')
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_limit_blocks_until_named_time(self):
        now = time.mktime((2026, 12, 2, 0, 52, 0, 0, 0, -1))
        msg = "You've hit your usage limit. Upgrade to Pro ... or try again at 4:14 AM."
        self.assertTrue(cloud_quota.note('chatgpt', msg, now=now))
        u = cloud_quota.until('chatgpt', now=now)
        self.assertEqual(time.localtime(u)[3:5], (4, 16))
        with mock.patch.object(cloud_quota.time, 'time', return_value=now):
            with self.assertRaises(cloud_quota.Exhausted) as e:
                cloud_quota.check('chatgpt')
        self.assertIsInstance(e.exception, ValueError)
        self.assertEqual(cloud_quota.until('chatgpt', now=u + 1), 0)
        cloud_quota.check('claude')

    def test_other_errors_do_not_block(self):
        self.assertFalse(cloud_quota.note('claude', 'timeout after 240 s'))
        self.assertEqual(cloud_quota.until('claude'), 0)

    def test_reset_forms(self):
        now = 1_000_000.0
        self.assertAlmostEqual(cloud_quota.reset_at('rate limit, try again in 2h 30m', now), now + 9000 + 120)
        self.assertAlmostEqual(cloud_quota.reset_at('429 retry-after: 40', now), now + 70)
        cloud_quota.note('claude', 'Credit balance is too low', now=time.time())
        self.assertGreater(cloud_quota.until('claude'), time.time() + 3000)

    def test_every_task_local_or_skip(self):
        self.assertEqual({v[0] for v in cloud_quota.TASKS.values()}, {'local', 'skip'})
        self.assertEqual(cloud_quota.plan('anim-plan-review'), 'skip')
        self.assertEqual(cloud_quota.plan('anim-writer'), 'local')

    def test_studio_goes_local_and_plan_review_skips(self):
        import studio_ai
        import stickman_studio as st
        cloud_quota.note('chatgpt', 'usage limit, try again at 11:59 PM')
        with mock.patch.object(studio_ai, 'config', return_value=dict(studio_ai.DEFAULTS)), mock.patch.object(studio_ai, '_cooling', return_value=False):
            self.assertIsNone(studio_ai.provider())

            class S:
                root = Path('/nonexistent')
                stages = []

                def job_stage(self, *a, **k):
                    self.stages.append(a[2])
            p = dict(shots=[dict(say='x', kind='wide', place='a', actors=[])] * 5)
            self.assertEqual(st.plan_review(S(), dict(id='j'), p), 0)
        self.assertEqual(p['plan_review']['status'], 'skipped')
        self.assertIn('kihagyva', p['plan_review']['note'])

    def test_codex_not_called_while_blocked(self):
        import codex_help
        cloud_quota.note('chatgpt', 'usage limit, try again at 11:59 PM')
        with mock.patch.object(codex_help, 'slugs', return_value=['x']), mock.patch.object(codex_help, 'binary', return_value='/bin/false'), \
             mock.patch.object(codex_help.subprocess, 'run') as run:
            with self.assertRaises(ValueError):
                codex_help.chat(dict(model='chatgpt/x', messages=[dict(role='user', content='hi')]))
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()

"""2 Dec (owner): the ChatGPT checks can be switched off because they use a lot of credit."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import stickman_studio as st
import studio_ai


class FakeStudio:
    def __init__(self, root):
        self.root = Path(root)
        self.stages = []

    def job_stage(self, jid, kind, text, **kw):
        self.stages.append(text)


class ChecksSwitch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        (self.root / 'anim-ai.json').write_text(json.dumps(dict(daily_limit=5)))

    def tearDown(self):
        self.dir.cleanup()

    def test_default_on_and_switch_keeps_other_keys(self):
        self.assertTrue(studio_ai.checks(self.root))
        studio_ai.set_checks(False, self.root)
        self.assertFalse(studio_ai.checks(self.root))
        self.assertEqual(json.loads((self.root / 'anim-ai.json').read_text())['daily_limit'], 5)
        studio_ai.set_checks(True, self.root)
        self.assertTrue(studio_ai.checks(self.root))

    def test_off_stops_every_check_but_not_writing(self):
        studio_ai.set_checks(False, self.root)
        with mock.patch.object(studio_ai, 'provider', return_value='chatgpt'):
            self.assertIsNone(studio_ai.wants('review', self.root))
            self.assertEqual(studio_ai.wants('outline', self.root), 'chatgpt')
            self.assertFalse(studio_ai.can_judge(self.root))
            self.assertFalse(studio_ai.frame_judge(self.root))
            self.assertEqual(studio_ai.improve(FakeStudio(self.root), 'p', {}), 0)

    def test_plan_review_skipped_without_a_call(self):
        studio_ai.set_checks(False, self.root)
        p = dict(shots=[dict(say=str(i)) for i in range(6)])
        with mock.patch.object(studio_ai, 'ask_json') as ask:
            self.assertEqual(st.plan_review(FakeStudio(self.root), dict(id='j'), p), 0)
        ask.assert_not_called()
        self.assertEqual(p['plan_review']['status'], 'skipped')
        self.assertIn('ki van kapcsolva', p['plan_review']['note'])


if __name__ == '__main__':
    unittest.main()

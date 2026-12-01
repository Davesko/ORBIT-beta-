import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import claude_help


class ClaudeHelp(unittest.TestCase):
    def test_off_switch_and_missing_binary_go_local(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'claude-help.json').write_text(json.dumps(dict(mode='off')))
            self.assertFalse(claude_help.available(d, force=True))
        with mock.patch.object(claude_help, 'binary', return_value=None):
            self.assertFalse(claude_help.available(force=True))

    def test_structured_output_and_text_answers_are_read(self):
        done = mock.Mock(stdout=json.dumps(dict(is_error=False, structured_output=dict(title='X'))), stderr='')
        with mock.patch.object(claude_help, 'binary', return_value='/bin/claude'), mock.patch('subprocess.run', return_value=done):
            self.assertEqual(claude_help.ask_json('write', {}, {'type': 'object'}), dict(title='X'))
        done.stdout = json.dumps(dict(is_error=False, result='```json\n{"title": "Y"}\n```'))
        with mock.patch.object(claude_help, 'binary', return_value='/bin/claude'), mock.patch('subprocess.run', return_value=done):
            self.assertEqual(claude_help.ask_json('write', {}, {'type': 'object'}), dict(title='Y'))
        done.stdout = json.dumps(dict(is_error=True, result='Not logged in'))
        with mock.patch.object(claude_help, 'binary', return_value='/bin/claude'), mock.patch('subprocess.run', return_value=done):
            with self.assertRaises(ValueError):
                claude_help.ask_json('write', {}, {'type': 'object'})

    def test_auto_mode_sends_only_key_steps_and_respects_the_daily_limit(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(claude_help.wants('outline', d))
            self.assertTrue(claude_help.wants('review', d))
            self.assertFalse(claude_help.wants('other', d))
            Path(d, 'claude-help.json').write_text(json.dumps(dict(mode='all')))
            self.assertTrue(claude_help.wants('other', d))
            Path(d, 'claude-help.json').write_text(json.dumps(dict(daily_limit=2)))
            with mock.patch.object(claude_help, 'calls_today', return_value=2):
                self.assertFalse(claude_help.wants('outline', d))
            Path(d, 'claude-help.json').write_text(json.dumps(dict(mode='off')))
            self.assertFalse(claude_help.wants('outline', d))

    def test_writer_calls_use_sonnet_by_default(self):
        done = mock.Mock(stdout=json.dumps(dict(is_error=False, structured_output=dict(a=1))), stderr='')
        with mock.patch.object(claude_help, 'binary', return_value='/bin/claude'), mock.patch('subprocess.run', return_value=done) as run:
            claude_help.ask_json('write', {}, {'type': 'object'})
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[cmd.index('--model') + 1], 'sonnet')
        self.assertIn('--strict-mcp-config', cmd)


if __name__ == '__main__':
    unittest.main()

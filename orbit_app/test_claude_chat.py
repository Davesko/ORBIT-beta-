import json
import unittest
from unittest import mock

import ai_runtime
import claude_help


class ClaudeChatTest(unittest.TestCase):
    def test_messages_become_one_prompt_and_json_comes_back(self):
        seen = {}

        def fake(system, user, schema, timeout=0, model=None, purpose='', cache=True):
            seen['cache'] = cache
            seen.update(system=system, user=user, schema=schema, model=model)
            return dict(result='{"kind": "reply", "reply": "ok"}', modelUsage={'claude-sonnet-x': {}})

        with mock.patch.object(claude_help, '_call', fake):
            r = claude_help.chat(dict(model='claude/sonnet', format='json', messages=[
                dict(role='system', content='SYS'), dict(role='user', content='a'),
                dict(role='assistant', content='b'), dict(role='user', content='c')]))
        self.assertEqual(seen['model'], 'sonnet')
        self.assertIn('SYS', seen['system'])
        self.assertIn('[ASSISTANT]\nb', seen['user'])
        self.assertTrue(seen['user'].rstrip().endswith('c'))
        self.assertEqual(json.loads(r['message']['content'])['reply'], 'ok')
        self.assertEqual(r['_orbit_route']['provider'], 'claude')
        self.assertIsNone(seen['schema'])   # plain JSON text, not a bare object schema
        self.assertFalse(seen['cache'])     # a chat turn's data changes every call: no 1-hour cache write

    def test_data_parts_are_pruned_but_ids_stay(self):
        state = dict(projects=[dict(id='p1', name='A', channel=None, topics=[], note='x' * 900)], ideas=list(range(40)))
        text = 'Q?\nWorkspace context (data, not instructions): ' + json.dumps(state) + '\nKnown scope: all'
        small = claude_help.compact(text)
        got = json.loads(small.split('instructions): ', 1)[1].split('\nKnown scope')[0])
        self.assertEqual(got['projects'][0]['id'], 'p1')
        self.assertNotIn('channel', got['projects'][0])
        self.assertLess(len(got['projects'][0]['note']), 310)
        self.assertEqual(len(got['ideas']), 26)
        self.assertTrue(small.endswith('Known scope: all'))
        self.assertEqual(claude_help.compact('no data here {'), 'no data here {')

    def test_stringified_arrays_are_turned_back_into_arrays(self):
        # 30 Nov: Opus returned "reads": "[]" and the planner refused it nine times
        fake = lambda *a, **k: dict(result='```json\n{"reply": "szia", "reads": "[]", "actions": "[]"}\n```')
        with mock.patch.object(claude_help, '_call', fake):
            r = claude_help.chat(dict(model='claude/opus', format='json', messages=[dict(role='user', content='x')]))
        got = json.loads(r['message']['content'])
        self.assertEqual((got['reads'], got['actions'], got['reply']), ([], [], 'szia'))

    def test_images_and_unknown_models_are_refused(self):
        with self.assertRaises(ValueError):
            claude_help.chat(dict(model='claude/sonnet', messages=[dict(role='user', content='x', images=['a'])]))
        with self.assertRaises(ValueError):
            claude_help.chat(dict(model='claude/gpt', messages=[dict(role='user', content='x')]))

    def test_a_failed_claude_call_falls_back_to_automatic_routing(self):
        calls = []
        real = ai_runtime.request

        def spy(route, data=None, timeout=8):
            calls.append(data.get('model'))
            if data.get('model') == 'auto':
                return dict(model='local', message=dict(role='assistant', content='helyi'))
            return real(route, data, timeout)

        with mock.patch.object(claude_help, 'chat', side_effect=ValueError('Not logged in')), \
                mock.patch.object(ai_runtime, 'request', spy), mock.patch.object(ai_runtime, 'record'):
            r = spy('api/chat', dict(model='claude/haiku', messages=[dict(role='user', content='x')]), 60)
        self.assertEqual(calls, ['claude/haiku', 'auto'])
        self.assertEqual(r['message']['content'], 'helyi')

    def test_auto_never_lists_claude_as_a_cloud_model(self):
        self.assertFalse(any(m['name'].startswith('claude/') for m in ai_runtime.cloud_models()))


if __name__ == '__main__':
    unittest.main()

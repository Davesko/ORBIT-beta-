import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ai_runtime
import codex_help


def finished(answer, usage=None):
    """A fake `codex exec` run: writes the -o answer file and prints the JSON event stream."""
    def run(cmd, input=None, **kw):
        Path(cmd[cmd.index('-o') + 1]).write_text(answer)
        run.cmd, run.input = cmd, input
        events = [dict(type='turn.completed', usage=usage or dict(input_tokens=11000, cached_input_tokens=9000, output_tokens=5))]
        return mock.Mock(stdout='\n'.join(json.dumps(e) for e in events), stderr='', returncode=0)
    return run


class CodexHelp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patches = [mock.patch.object(codex_help, 'binary', return_value='/bin/codex'),
                   mock.patch.object(codex_help, '_workdir', return_value=Path(self.tmp.name)),
                   mock.patch.object(codex_help, 'slugs', return_value=['gpt-6.2-astra', 'gpt-6-luna']),
                   # the real allowance state on this Mac (used up or not) must not decide a test
                   mock.patch('cloud_quota._file', return_value=Path(self.tmp.name) / 'quota.json')]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_answer_only_flags_and_json_back(self):
        run = finished('```json\n{"reply": "szia", "reads": "[]", "actions": []}\n```')
        with mock.patch('subprocess.run', run):
            r = codex_help.chat(dict(model='chatgpt/gpt-6-luna', format='json', messages=[
                dict(role='system', content='SYS'), dict(role='user', content='kérdés')]))
        got = json.loads(r['message']['content'])
        self.assertEqual((got['reply'], got['reads']), ('szia', []))
        cmd = ' '.join(run.cmd)
        for flag in ('--ephemeral', '-s read-only', 'mcp_servers={}', 'notify=[]', 'features.shell_tool=false',
                     'features.computer_use=false', '-m gpt-6-luna'):
            self.assertIn(flag, cmd)
        self.assertIn('SYS', cmd)                 # ORBIT's instructions go as developer instructions
        self.assertIn('kérdés', run.input)
        self.assertEqual(r['_orbit_route']['provider'], 'chatgpt')

    def test_unknown_model_empty_answer_and_images(self):
        with self.assertRaises(ValueError):
            codex_help.chat(dict(model='chatgpt/gpt-9', messages=[dict(role='user', content='x')]))
        with mock.patch('subprocess.run', finished('')), self.assertRaises(ValueError):
            codex_help.chat(dict(model='chatgpt/gpt-6-luna', messages=[dict(role='user', content='x')]))
        run = finished('egy macska')
        with mock.patch('subprocess.run', run):
            r = codex_help.chat(dict(model='chatgpt/gpt-6.2-astra', messages=[dict(role='user', content='mi ez?', images=['aGVsbG8='])]))
        self.assertEqual(r['message']['content'], 'egy macska')
        self.assertIn('-i', run.cmd)

    def test_failure_falls_back_to_automatic_routing(self):
        calls = []
        real = ai_runtime.request

        def spy(route, data=None, timeout=8):
            calls.append(data.get('model'))
            if data.get('model') == 'auto':
                return dict(model='local', message=dict(role='assistant', content='helyi'))
            return real(route, data, timeout)

        with mock.patch.object(codex_help, 'chat', side_effect=ValueError('Not logged in')), \
                mock.patch.object(ai_runtime, 'request', spy), mock.patch.object(ai_runtime, 'record'):
            r = spy('api/chat', dict(model='chatgpt/gpt-6-luna', messages=[dict(role='user', content='x')]), 60)
        self.assertEqual(calls, ['chatgpt/gpt-6-luna', 'auto'])
        self.assertEqual(r['message']['content'], 'helyi')

    def test_models_come_from_the_subscription_list_without_legacy(self):
        cache = dict(models=[dict(slug='gpt-6.2-astra', visibility='list', priority=2, description='Most capable'),
                             dict(slug='gpt-6.2-sol', visibility='list', priority=1, description='Fast'),
                             dict(slug='gpt-reserve', visibility='hide', priority=4, description='x'),
                             dict(slug='gpt-5.6-luna', visibility='list', priority=11, description='Legacy fast')])
        with tempfile.TemporaryDirectory() as home:
            Path(home, '.codex').mkdir()
            Path(home, '.codex/models_cache.json').write_text(json.dumps(cache))
            with mock.patch('pathlib.Path.home', return_value=Path(home)):
                mock.patch.stopall()
                self.assertEqual(codex_help.slugs(), ['gpt-6.2-sol', 'gpt-6.2-astra'])

    def test_the_test_suite_never_reaches_the_real_cli(self):
        mock.patch.stopall()
        self.assertIsNone(codex_help.binary())

    def test_image_returns_the_new_png_with_references(self):
        with tempfile.TemporaryDirectory() as home:
            store = Path(home, '.codex/generated_images/run1')
            store.mkdir(parents=True)
            ref = Path(home, 'ref.jpg')
            ref.write_bytes(b'jpg')

            def run(cmd, input=None, **kw):
                run.cmd = cmd
                Path(store, 'exec-1.png').write_bytes(b'png')
                return mock.Mock(stdout=json.dumps(dict(type='turn.completed', usage={})), stderr='', returncode=0)
            with mock.patch('pathlib.Path.home', return_value=Path(home)), mock.patch('subprocess.run', run):
                made = codex_help.image('YouTube borító', [str(ref)], model='gpt-6.2-sol')
            self.assertTrue(made.endswith('exec-1.png'))
            self.assertIn('features.image_generation=true', run.cmd)
            self.assertIn(str(ref), run.cmd)
            self.assertIn('features.shell_tool=false', run.cmd)

            def nothing(cmd, input=None, **kw):
                return mock.Mock(stdout='', stderr='', returncode=0)
            with mock.patch('pathlib.Path.home', return_value=Path(home)), mock.patch('subprocess.run', nothing):
                with self.assertRaises(ValueError):
                    codex_help.image('x', [], model='gpt-6.2-sol')

    def test_main_chat_image_with_chatgpt_pick_uses_chatgpt_and_the_attachment(self):
        import commander
        from studio import Studio
        with tempfile.TemporaryDirectory() as root:
            s = Studio(Path(root))
            self.addCleanup(s.db.close)
            pid = s.db.execute('SELECT id FROM projects LIMIT 1').fetchone()[0]
            folder = Path(root, 'projects', pid, 'inputs/chat/tok1')
            folder.mkdir(parents=True)
            Path(folder, 'original.jpg').write_bytes(b'jpg')
            made = Path(root, 'made.png')
            made.write_bytes(b'png')
            job = dict(id='j1', project=pid, payload=json.dumps(dict(route=dict(model='chatgpt/gpt-6.2-sol'), attachments=['tok1'])))
            with mock.patch.object(codex_help, 'chat_models', return_value=[1]), \
                    mock.patch.object(codex_help, 'image', return_value=str(made)) as image, mock.patch.object(s, 'job_stage'):
                out = commander.chatgpt_image(s, job, dict(prompt='YouTube borító', width=1024, height=576))
            self.assertTrue(Path(out).is_file())
            self.assertEqual([Path(x).resolve() for x in image.call_args[0][1]], [Path(folder, 'original.jpg').resolve()])
            self.assertEqual(s.db.execute("SELECT count(*) FROM artifacts WHERE kind='image'").fetchone()[0], 1)
            # the apply job names only the turn; the pick and the attachment come from the turn's command job
            commander.schema(s)
            s.db.execute("INSERT INTO jobs (id,project,kind,status,payload,created) VALUES('c1',?,'command','done',?,0)", (pid, json.dumps(dict(json.loads(job['payload']), turn='t1'))))
            s.db.execute("INSERT INTO command_turns (id,project,prompt,model,response,actions,status,job,created) VALUES('t1',?,'x','chatgpt/gpt-6.2-sol','','[]','done','j2',0)", (pid,))
            apply = dict(id='j2', project='universe', payload=json.dumps(dict(turn='t1')))
            with mock.patch.object(codex_help, 'chat_models', return_value=[1]), \
                    mock.patch.object(codex_help, 'image', return_value=str(made)) as image, mock.patch.object(s, 'job_stage'):
                self.assertTrue(commander.chatgpt_image(s, apply, dict(prompt='YouTube borító')))
            self.assertEqual(len(image.call_args[0][1]), 1)
            other = dict(job, payload=json.dumps(dict(route=dict(model='auto'))))
            self.assertIsNone(commander.chatgpt_image(s, other, dict(prompt='x')))

    def test_a_question_about_orbit_is_not_operating_its_window(self):
        import computer_agent
        self.assertFalse(computer_agent.wants('az orbitban szerinted mit kellene fejleszteni? futtasd és mutasd a végeredményt'))

    def test_installed_claude_and_chatgpt_skills_are_offered_by_meaning(self):
        import skill_library
        from studio import Studio
        with tempfile.TemporaryDirectory() as root:
            for folder, name, desc in (('claude', 'frontend-design', 'Create distinctive frontend web page interfaces with design quality'),
                                       ('chatgpt', 'thumbnail-generator', 'Generate YouTube thumbnail images for videos'),
                                       ('chatgpt', 'pdf-playbook', 'Read, create and edit PDF documents')):
                d = Path(root, folder, name)
                d.mkdir(parents=True)
                Path(d, 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {desc}\n---\n# Steps\n1. Do it well.\n')
            local = [dict(skill_library.LOCAL_SOURCES[0], roots=[Path(root, 'claude')]),
                     dict(skill_library.LOCAL_SOURCES[1], roots=[Path(root, 'chatgpt')])]
            s = Studio(Path(root, 'orbit'))
            self.addCleanup(s.db.close)
            with mock.patch.object(skill_library, 'LOCAL_SOURCES', local):
                self.assertEqual(skill_library.refresh_local(s), {'local/claude': 1, 'local/chatgpt': 2})
                got = skill_library.for_request(s, 'készíts egy youtube thumbnail képet a videóhoz', 'chatgpt')
                self.assertEqual(got[0]['title'], 'thumbnail-generator')
                self.assertIn('Do it well', got[0]['method'])
                self.assertEqual(skill_library.for_request(s, 'szia, mi újság?', 'claude'), [])


if __name__ == '__main__':
    unittest.main()

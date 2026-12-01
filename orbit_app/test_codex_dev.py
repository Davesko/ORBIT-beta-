import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import codex_dev


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


class SelfDev(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo, self.data = root / 'repo', root / 'data'
        (self.repo / 'orbit_app').mkdir(parents=True)
        git(self.repo, 'init', '-q', '-b', 'main')
        (self.repo / 'orbit_app/a.py').write_text('X = 1\n')
        git(self.repo, 'add', '-A')
        git(self.repo, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init')
        (self.repo / 'orbit_app/a.py').write_text('X = 2\n')          # an uncommitted change …
        (self.repo / 'orbit_app/new.py').write_text('Y = 1\n')        # … and a new file: both belong to the snapshot
        for name, value in (('REPO', self.repo), ('DATA', self.data)):
            p = mock.patch.object(codex_dev, name, value)
            p.start()
            self.addCleanup(p.stop)
        import codex_help
        for p in (mock.patch.object(codex_help, 'binary', return_value='/bin/codex'), mock.patch.object(codex_dev, 'ensure_runner', return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_start_cycle_commit_approve(self):
        msg = codex_dev.start(None, 'anim', time.time() + 3600, 'holnap délig')['message']
        self.assertIn('orbit-dev/', msg)
        d = codex_dev.current()
        tree = Path(d['tree'])
        self.assertEqual((tree / 'orbit_app/a.py').read_text(), 'X = 2\n')
        self.assertTrue((tree / 'orbit_app/new.py').exists())
        self.assertEqual(git(self.repo, 'rev-parse', '--abbrev-ref', 'HEAD'), 'main')   # the owner's branch is untouched

        def codex(d, prompt, timeout=0):
            (Path(d['tree']) / 'orbit_app/a.py').write_text('X = 3\n')
            return 'TITLE: X javítva\nSUMMARY: X értéke 3 lett.'
        with mock.patch.object(codex_dev, '_codex', codex), mock.patch.object(codex_dev, 'run_tests', return_value=(True, ['Ran 1 test'])), \
                mock.patch.object(codex_dev, 'facts', return_value={}):
            entry = codex_dev.cycle(d)
        self.assertEqual((entry['result'], entry['title']), ('commit', 'X javítva'))
        d['cycles'].append(entry)
        d['status'] = 'ready'
        codex_dev._save(d)
        self.assertIn('X javítva', codex_dev.summary(codex_dev.current()))
        self.assertEqual((self.repo / 'orbit_app/a.py').read_text(), 'X = 2\n')          # nothing live before approval
        with mock.patch.object(codex_dev, '_spawn') as deploy:
            out = codex_dev.approve(None)['message']
        self.assertIn('Jóváhagyva', out)
        self.assertEqual((self.repo / 'orbit_app/a.py').read_text(), 'X = 3\n')
        self.assertIn('deploy.py', ' '.join(deploy.call_args[0][0]))

    def test_failing_tests_throw_the_change_away(self):
        codex_dev.start(None, 'app', time.time() + 3600)
        d = codex_dev.current()

        def codex(d, prompt, timeout=0):
            (Path(d['tree']) / 'orbit_app/a.py').write_text('broken(\n')
            return 'TITLE: rossz\nSUMMARY: x'
        with mock.patch.object(codex_dev, '_codex', codex), mock.patch.object(codex_dev, 'run_tests', return_value=(False, 'FAILED')), \
                mock.patch.object(codex_dev, 'facts', return_value={}):
            entry = codex_dev.cycle(d)
        self.assertEqual(entry['result'], 'reverted')
        self.assertEqual((Path(d['tree']) / 'orbit_app/a.py').read_text(), 'X = 2\n')
        self.assertEqual(codex_dev.current()['commits'], [])

    def test_discard_removes_branch_and_worktree(self):
        codex_dev.start(None, 'app', time.time() + 3600)
        d = codex_dev.current()
        out = codex_dev.discard(None)['message']
        self.assertIn('elvetettem', out)
        self.assertFalse(Path(d['tree']).exists())
        self.assertNotIn(d['branch'], git(self.repo, 'branch'))

    def test_owner_words(self):
        now = time.mktime(time.strptime('2026-11-30 03:40', '%Y-%m-%d %H:%M'))
        r = codex_dev.route('fusson holnap délig az önfejlesztés az animációs stúdióban')
        self.assertEqual((r['op'], r['scope']), ('start', 'anim'))
        self.assertEqual(time.strftime('%m-%d %H:%M', time.localtime(codex_dev.deadline_of('holnap délig', now))), '12-01 12:00')
        self.assertEqual(codex_dev.route('jóváhagyom az önfejlesztést')['op'], 'approve')
        self.assertEqual(codex_dev.route('vesd el az önfejlesztést')['op'], 'discard')
        self.assertEqual(codex_dev.route('az egész appban fusson az önfejlesztés reggelig')['scope'], 'app')
        self.assertIsNone(codex_dev.route('milyen idő lesz holnap?'))


if __name__ == '__main__':
    unittest.main()

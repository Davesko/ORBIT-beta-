"""14 Nov: Ollama listed no models after a restart because macOS sidecars appeared after it started."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import ssd_server

SIDE = b'\x00\x05\x16\x07' + b'\x00' * 60


class SsdServer(unittest.TestCase):
    def test_manifests_are_found_and_sidecars_do_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            models = Path(d)
            (models / 'manifests-v2/ollama.com/library/gemma4').mkdir(parents=True)
            (models / 'manifests-v2/ollama.com/library/gemma4/._26b').write_bytes(SIDE)
            self.assertFalse(ssd_server.manifests_on_disk(models))
            (models / 'manifests-v2/ollama.com/library/gemma4/26b').write_text('{}')
            self.assertTrue(ssd_server.manifests_on_disk(models))

    def test_an_empty_list_with_models_on_disk_repairs_and_restarts(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            models = root / 'ollama'
            (models / 'manifests-v2/ollama.com/library/gemma4').mkdir(parents=True)
            (models / 'manifests-v2/ollama.com/library/gemma4/26b').write_text('{}')
            (models / 'manifests-v2/ollama.com/library/gemma4/._26b').write_bytes(SIDE)
            (root / 'model-storage.json').write_text('{"mount": "%s", "ollama": "%s"}' % (root, models))
            children = []
            def serve(m):
                child = MagicMock();child.poll.return_value = None;children.append(child);return child
            clock = iter(range(0, 10000, 30))
            sleeps = []
            def sleep(seconds):
                sleeps.append(seconds)
                if len(children) >= 2:raise SystemExit
            with patch.object(ssd_server, 'root', root), patch('ssd_server.os.path.ismount', return_value=True), \
                    patch('ssd_server.serve', side_effect=serve), patch('ssd_server.listed', return_value=0), \
                    patch('ssd_server.time.time', side_effect=lambda: next(clock)), patch('ssd_server.time.sleep', side_effect=sleep):
                with self.assertRaises(SystemExit):
                    ssd_server.main()
            self.assertEqual(len(children), 2)                     # restarted once
            children[0].terminate.assert_called_once()
            self.assertFalse((models / 'manifests-v2/ollama.com/library/gemma4/._26b').exists())   # moved to backups
            self.assertTrue(any((root / 'backups').rglob('._26b')))

    def run_main(self, root, models, counts, stamps=None, idle=True):
        children = []
        def serve(m):
            child = MagicMock();child.poll.return_value = None;children.append(child);return child
        clock = iter(range(0, 100000, 30))
        answers = iter(counts)
        stamp = iter(stamps or [1.0] * 1000)
        def sleep(seconds):
            if len(children) >= 2:raise SystemExit
        with patch.object(ssd_server, 'root', root), patch('ssd_server.os.path.ismount', return_value=True), \
                patch('ssd_server.serve', side_effect=serve), patch('ssd_server.listed', side_effect=lambda: next(answers, 0)), \
                patch('ssd_server.program_stamp', side_effect=lambda: next(stamp, 2.0)), patch('ssd_server.idle', return_value=idle), \
                patch('ssd_server.time.time', side_effect=lambda: next(clock)), patch('ssd_server.time.sleep', side_effect=sleep):
            with self.assertRaises(SystemExit):
                ssd_server.main()
        return children

    def setup_root(self, d):
        root = Path(d)
        models = root / 'ollama'
        models.mkdir()
        (root / 'model-storage.json').write_text('{"mount": "%s", "ollama": "%s"}' % (root, models))
        return root, models

    def test_models_that_vanish_restart_even_when_the_disk_cannot_be_read(self):
        # 26 Nov: no manifests seen on disk (unreadable walk), but the server had listed 5 models before
        with tempfile.TemporaryDirectory() as d:
            root, models = self.setup_root(d)
            children = self.run_main(root, models, [5, 5, 0, 0, 0, 0])
            self.assertEqual(len(children), 2)
            children[0].terminate.assert_called_once()

    def test_a_server_whose_program_was_updated_restarts_when_idle(self):
        with tempfile.TemporaryDirectory() as d:
            root, models = self.setup_root(d)
            children = self.run_main(root, models, [5] * 50, stamps=[1.0, 1.0, 2.0] + [2.0] * 50)
            self.assertEqual(len(children), 2)

    def test_a_busy_updated_server_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            root, models = self.setup_root(d)
            loops = []
            def sleep(seconds):
                loops.append(seconds)
                if len(loops) > 12:raise SystemExit
            children = []
            def serve(m):
                child = MagicMock();child.poll.return_value = None;children.append(child);return child
            with patch.object(ssd_server, 'root', root), patch('ssd_server.os.path.ismount', return_value=True), \
                    patch('ssd_server.serve', side_effect=serve), patch('ssd_server.listed', return_value=5), \
                    patch('ssd_server.program_stamp', side_effect=[1.0] + [2.0] * 100), patch('ssd_server.idle', return_value=False), \
                    patch('ssd_server.time.sleep', side_effect=sleep):
                with self.assertRaises(SystemExit):
                    ssd_server.main()
            self.assertEqual(len(children), 1)



if __name__ == '__main__':
    unittest.main()

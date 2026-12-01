import json
import tempfile
import unittest
from pathlib import Path

from studio import Studio


class StoryLane(unittest.TestCase):
    """Owner, 25 Nov: only one video episode is made at a time; two episodes never take turns step by step."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.s = Studio(Path(self.temp.name))
        self.addCleanup(self.s.db.close)
        self.n = 0

    def job(self, run, step, status='queued', created=None, dependency=None, extra=None):
        self.n += 1
        jid = f'{run}-{step}'
        payload = dict(run=run, story_step=step) if step else dict(extra or {})
        self.s.db.execute("INSERT INTO jobs(id,project,agent,kind,status,prompt,created,dependency,payload) VALUES(?,?,?,?,?,?,?,?,?)",
                          (jid, 'p', 'a', 'graph', status, '', created if created is not None else self.n, dependency, json.dumps(payload)))
        self.s.db.commit()
        return jid

    def test_a_started_episode_finishes_before_an_older_waiting_one(self):
        old = self.job('old', 'hook', created=1)
        self.job('old', 'art', created=1, dependency=old)
        h = self.job('new', 'hook', 'done', created=5)
        self.job('new', 'art', created=5, dependency=h)
        self.assertEqual(self.s.claim()['id'], 'new-art')

    def test_no_step_of_another_episode_while_one_runs(self):
        self.job('a', 'hook', 'running', created=1)
        self.job('b', 'hook', created=2)
        self.assertIsNone(self.s.claim())

    def test_other_work_is_not_held_by_the_lane(self):
        self.job('a', 'hook', 'running', created=1)
        self.job('x', None, created=3, extra=dict(note='clip'))
        self.assertEqual(self.s.claim()['id'], 'x-None')

    def test_oldest_waiting_episode_starts_when_none_has_begun(self):
        self.job('b', 'hook', created=2)
        self.job('a', 'hook', created=1)
        self.assertEqual(self.s.claim()['id'], 'a-hook')


if __name__ == '__main__':
    unittest.main()

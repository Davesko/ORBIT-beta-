import json
import tempfile
import unittest
from pathlib import Path

import publish_cadence
import stickman_studio as st
import story_animation
from studio import Studio

RUN = 'a' * 32


class PromoRequest(unittest.TestCase):
    """Owner, 25 Nov: promo Shorts only for a long video that surely goes out (scheduled) or is out."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.s = Studio(Path(self.temp.name))
        self.addCleanup(self.s.db.close)
        self.pid = story_animation.separate(self.s) or story_animation.project(self.s)
        story_animation.install_team(self.s, self.pid)
        agent = self.s.db.execute('SELECT id FROM agents WHERE project=? LIMIT 1', (self.pid,)).fetchone()['id']
        self.s.db.execute("INSERT INTO jobs(id,project,agent,kind,status,prompt,created,finished,payload) VALUES('r',?,?,'graph','done','',1,2,?)",
                          (self.pid, agent, json.dumps(dict(run=RUN, story_step='render'))))
        self.s.db.commit()

    def promo_jobs(self):
        return self.s.rows("SELECT status,payload FROM jobs WHERE json_extract(payload,'$.story_step')='promo'")

    def test_render_no_longer_makes_promos_but_keeps_the_plan(self):
        st.keep_plan(self.s, self.pid, RUN, dict(kind='long', shots=[1]))
        self.assertEqual(st.final_plan(self.s, self.pid, RUN)['shots'], [1])

    def test_a_scheduled_long_gets_one_promo_step(self):
        self.assertTrue(st.request_promos(self.s, self.pid, RUN, 'scheduled'))
        self.assertIsNone(st.request_promos(self.s, self.pid, RUN, 'published'))
        jobs = self.promo_jobs()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(json.loads(jobs[0]['payload'])['run'], RUN)
        self.assertEqual(self.s.claim()['id'], self.s.db.execute("SELECT id FROM jobs WHERE json_extract(payload,'$.story_step')='promo'").fetchone()['id'])

    def test_existing_promos_or_two_failures_stop_it(self):
        folder = self.s.safe_path(self.pid, 'renders')
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f'stickman-{RUN}-promo1.mp4').write_bytes(b'x')
        self.assertIsNone(st.request_promos(self.s, self.pid, RUN))
        (folder / f'stickman-{RUN}-promo1.mp4').unlink()
        for k in range(2):
            jid = st.request_promos(self.s, self.pid, RUN)
            self.s.db.execute("UPDATE jobs SET status='failed' WHERE id=?", (jid,))
            self.s.db.commit()
        self.assertIsNone(st.request_promos(self.s, self.pid, RUN))

    def test_a_long_without_a_finished_render_is_not_asked(self):
        self.assertIsNone(st.request_promos(self.s, self.pid, 'b' * 32))

    def test_cadence_helper_never_raises(self):
        self.assertIsNone(publish_cadence.want_promos(self.s, 'nope', RUN, 'scheduled'))
        self.assertTrue(publish_cadence.want_promos(self.s, self.pid, RUN, 'scheduled'))


if __name__ == '__main__':
    unittest.main()

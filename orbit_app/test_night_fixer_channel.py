import json
import sqlite3
import unittest
from unittest import mock

import publish_cadence
import publish_guard

RUN = 'c' * 32


def row(key, meta):
    return dict(id='acct', key=key, meta=json.dumps(meta))


class NightFixerChannel(unittest.TestCase):
    """Owner, 1 Dec 2026: the former Shortsfarmer channel is now The Night Fixer and posts the Képtörténet stúdió."""

    def test_the_clip_farm_channel_with_a_rhythm_is_an_ordinary_channel(self):
        self.assertTrue(publish_guard.managed(row(publish_guard.KEY, {'types': ['clip']})))
        self.assertFalse(publish_guard.managed(row(publish_guard.KEY, {'cadence': {'project': 'p'}})))
        self.assertFalse(publish_guard.managed(row('other', {})))

    def test_still_episodes_enter_the_long_track_by_score_and_length(self):
        vids = [dict(id='a', hidden=False, quality=None, short=False, score=81, duration=700),
                dict(id='b', hidden=False, quality=None, short=False, score=81, duration=180),
                dict(id='c', hidden=False, quality=None, short=False, score=50, duration=700)]
        paths = {'a': f'renders/still-{RUN}.mp4', 'b': f'renders/still-{"d" * 32}.mp4', 'c': f'renders/still-{"e" * 32}.mp4'}
        db = sqlite3.connect(':memory:')
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE artifacts(id TEXT, path TEXT)')
        db.executemany('INSERT INTO artifacts VALUES(?,?)', paths.items())
        s = mock.Mock(db=db)
        c = dict(publish_cadence.DEFAULT, project='p', min_long_seconds=300)
        with mock.patch('publish_hub.videos', return_value=vids):
            longs, promos = publish_cadence.pool(s, c)
        self.assertEqual([(v['id'], v['run']) for v in longs], [('a', RUN)])
        self.assertEqual(promos, [])

    def test_no_promo_request_for_a_still_episode(self):
        import tempfile, pathlib
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = mock.Mock(root=pathlib.Path(tmp.name))
        (s.root / 'projects' / 'p' / 'renders').mkdir(parents=True)
        (s.root / 'projects' / 'p' / 'renders' / f'still-{RUN}.mp4').write_bytes(b'x')
        with mock.patch('stickman_studio.request_promos') as req:
            self.assertIsNone(publish_cadence.want_promos(s, 'p', RUN, 'scheduled'))
            req.assert_not_called()

    def test_saving_a_rhythm_drops_the_old_slot_schedule(self):
        db = sqlite3.connect(':memory:')
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE social_accounts(id TEXT, key TEXT, meta TEXT)')
        db.execute('INSERT INTO social_accounts VALUES(?,?,?)', ('acct', publish_guard.KEY, json.dumps(
            dict(scheduling_mode='intelligent', per_day=6, slots=['00:00'], types=['clip'], auto=True, reach_cadence_version=1))))
        s = mock.Mock(db=db)
        with mock.patch('publish_hub.account', side_effect=lambda s_, aid: db.execute('SELECT * FROM social_accounts WHERE id=?', (aid,)).fetchone()):
            c = publish_cadence.save(s, 'acct', 'p', short_start=0, short_after=0, min_long_seconds=300)
        m = json.loads(db.execute('SELECT meta FROM social_accounts').fetchone()['meta'])
        self.assertEqual(m['types'], [])
        self.assertFalse(m['auto'])
        self.assertNotIn('scheduling_mode', m)
        self.assertNotIn('slots', m)
        self.assertEqual(c['min_long_seconds'], 300)
        self.assertIn('promó Short nincs', publish_cadence.describe(c))


if __name__ == '__main__':
    unittest.main()

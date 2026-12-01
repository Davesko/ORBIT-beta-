import unittest

import publish_score as ps


class ProjectProfiles(unittest.TestCase):
    def test_sim_is_scored_by_its_own_measurement(self):
        good = dict(szim=dict(meres=dict(minoseg=dict(pont=10), csattano=True, fordulatok=5, vezetovaltas=5, elso_utkozes=.7, uresjarat=.7, zene='Song')))
        weak = dict(szim=dict(meres=dict(minoseg=dict(pont=4), csattano=False, fordulatok=0, vezetovaltas=0, elso_utkozes=3, uresjarat=4)))
        facts = dict(short=True, duration=23)
        a = ps.compute('sim', facts, 'Which color spills first?', None, None, evidence=good)
        b = ps.compute('sim', facts, 'Which color spills first?', None, None, evidence=weak)
        self.assertGreater(a['score'], 90)
        self.assertLess(b['score'], 55)
        self.assertNotIn('chat', [p['key'] for p in a['parts']])

    def test_story_is_scored_by_its_checks(self):
        report = dict(story_review=dict(status='verified'), engineering=dict(status='verified'), target_seconds=180,
                      audio=dict(seconds=178, music='ACE-Step', effects=4), alignment=dict(lines=60, aligned=60),
                      events=dict(key_actions=8, neutral_substituted=0))
        r = ps.compute('story', dict(short=False, duration=178), 'You Are Locked In A Mall For 30 Days', None, None, evidence=report)
        self.assertLess(r['score'], 90)          # 30 Nov: not yet watched by ChatGPT, so not top marks
        watched = dict(report, gpt_review=dict(score=95, verdict='publish', problems=[]))
        r = ps.compute('story', dict(short=False, duration=178), 'You Are Locked In A Mall For 30 Days', None, None, evidence=watched)
        self.assertGreater(r['score'], 95)
        self.assertEqual(r['gpt_review']['verdict'], 'publish')
        rejected = dict(report, gpt_review=dict(score=70, verdict='reject', problems=['üres jelenetek']))
        self.assertLessEqual(ps.compute('story', dict(short=False, duration=178), 'You Are X', None, None, evidence=rejected)['score'], 39)
        bad = dict(report, engineering=dict(status='needs_revision'), audio=dict(seconds=90))
        self.assertLess(ps.compute('story', dict(short=False, duration=90), 'Mall', None, None, evidence=bad)['score'], 60)

    def test_clip_formula_unchanged_without_evidence(self):
        self.assertEqual(ps.compute('clip', dict(short=True, duration=30), 'x', None, None),
                         ps.compute('clip', dict(short=True, duration=30), 'x', None, None, evidence=None))
        self.assertIn('format', [p['key'] for p in ps.compute('story', dict(short=True, duration=30), 'x', None, None)['parts']])


if __name__ == '__main__':
    unittest.main()

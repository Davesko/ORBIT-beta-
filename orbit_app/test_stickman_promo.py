"""Promo Shorts from a long stickman video, and the long video's story guarantees (24 Nov: [request]).
"""
import unittest

import stickman_promo as P
import stickman_studio as st


def long_plan():
    shots, t = [], 0.
    def add(say, kind='medium', **extra):
        nonlocal t
        length = 2.6 if kind == 'title' else 3.4
        shots.append(dict(say=say, kind=kind, place='food_court', hud='DAY 1', actors=[] if kind in ('title', 'card') else [dict(who='main', action='idle', prop='none', x=.5)],
                          start=round(t, 3), end=round(t + length, 3), **dict(dict(beats=[]), **extra)))
        t += length
    for k in range(6):
        add(f'Opening sentence {k}.')
    add('The Water.', 'title')
    add('Second problem. The water.', 'title')
    for k in range(10):
        add(f'Water step {k}.', beats=[dict(mark='grab')] if k % 2 else [])
    add('Third problem. The cold.', 'title')
    for k in range(13):
        add(f'Cold step {k}.', moved=dict(kind='box') if k == 3 else None, beats=[dict(mark='puff'), dict(mark='lines')])
    add('The Signal.', 'title')
    for k in range(9):
        add(f'Signal step {k}.')
    words = [dict(w=x['say'].split()[0], s=x['start'] + .1, e=x['start'] + .5) for x in shots]
    return dict(kind='long', title='You Are Locked In A Mall For 30 Days', shots=shots, word_times=words)


class Cuts(unittest.TestCase):
    def test_three_promos_of_short_length_that_do_not_overlap(self):
        plan = long_plan()
        cuts = P.cuts(plan)
        self.assertEqual([c['part'] for c in cuts], ['opening', 'chapter 3', 'chapter 4'])      # the cold has the most to see
        for c in cuts:
            self.assertTrue(P.LOW <= c['end'] - c['start'] <= P.HIGH, c)
        self.assertLess(cuts[0]['last'], cuts[1]['first'])
        self.assertNotEqual(plan['shots'][cuts[1]['first']]['kind'], 'title')    # a promo opens on the picture

    def test_the_low_point_gets_a_promo_first(self):
        plan = dict(long_plan(), low_point='The radio battery dies and nobody answers. Nobody comes.')
        plan['shots'][-4]['say'] = 'The radio battery dies. Nobody answers.'
        self.assertEqual([c['part'] for c in P.cuts(plan, 2)], ['opening', 'chapter 4'])

    def test_a_short_is_no_source_of_promos(self):
        self.assertEqual(P.cuts(dict(long_plan(), kind='short')), [])

    def test_retimed_shots_one_title_and_the_end_card(self):
        plan = long_plan()
        cut = P.cuts(plan)[0]
        shots, words, seconds = P.shots_for(plan, cut, 'DAY 30')
        self.assertEqual(shots[0]['start'], 0.)
        self.assertEqual(sum(1 for x in shots if x.get('card', {}).get('title') == 'The Water.' or x.get('kind') == 'title'), 1)   # "The Water." twice: once
        self.assertTrue(shots[-1]['promo_end'])
        self.assertEqual(shots[-1]['card']['title'], 'DAY 30')
        self.assertAlmostEqual(seconds, shots[-1]['end'])
        self.assertTrue(all(0 <= w['s'] < cut['end'] - cut['start'] for w in words))
        self.assertNotIn('say', shots[0])

    def test_upload_text_points_at_the_long_video(self):
        plan = long_plan()
        cut = P.cuts(plan)[1]
        text = P.texts(plan, cut, 2)
        self.assertIn('Day 1: The Cold', text['title'])
        self.assertIn('Full video: "You Are Locked In A Mall For 30 Days"', text['description'])
        self.assertIn('#shorts', text['hashtags'])
        self.assertNotEqual(P.texts(plan, P.cuts(plan)[0], 1)['title'], plan['title'])


class StoryGuarantees(unittest.TestCase):
    def test_a_chapter_says_its_day(self):
        shots = st.said_when([dict(kind='title', say='Third problem. The signal.'), dict(kind='medium', say='You need help.')], 'Day 20')
        self.assertEqual(shots[1]['say'], 'Day 20. You need help.')
        same = st.said_when([dict(kind='medium', say='Day 20. The radio is quiet.')], 'Day 20')
        self.assertEqual(same[0]['say'], 'Day 20. The radio is quiet.')

    def test_the_low_point_is_told(self):
        low = 'Day 24. The last full water jug is empty. You have only three half-full bottles left.'
        shots = st.told_low_point([dict(kind='wide', say='On day 29, you find a hidden ice machine.', place='p', hud='DAY 29')], low)
        self.assertEqual([x['say'] for x in shots[:2]], ['Day 24. The last full water jug is empty.', 'You have only three half-full bottles left.'])
        said_opposite = st.told_low_point([dict(kind='medium', say='The fire in the galley stays steady. It is full.', place='p')],
                                          'The fire in the galley dies out and you have no fuel left.')
        self.assertEqual(said_opposite[0]['say'], 'The fire in the galley dies out and you have no fuel left.')
        kept = st.told_low_point([dict(kind='wide', say='Day 24. The last water jug is empty. Three half-full bottles are left.', place='p')], low)
        self.assertEqual(len(kept), 1)


if __name__ == '__main__':
    unittest.main()

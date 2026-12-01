import unittest

import stickman_hands as hands


class PlanTest(unittest.TestCase):
    def test_match_lights_the_stove(self):
        spec = hands.plan('You strike a match and light the stove.')
        self.assertEqual((spec['gesture'], spec['target'], spec['tool']), ('ignite', 'burner', 'match'))
        after = hands.plan('The gas catches with a soft whoosh.', spec)
        self.assertEqual((after['gesture'], after['kind'], after['target']), ('flame', 'result', 'burner'))

    def test_moves(self):
        cases = {'You turn the red valve until it stops.': 'turn', 'You tighten the nut with a wrench.': 'wrench',
                 'You press the green button.': 'press', 'You cut the rope with the cutters.': 'cut',
                 'You pour the water onto the fire.': 'pour', 'You tape over the crack in the window.': 'tape',
                 'You type the code into the keypad.': 'type', 'You slide the bolt shut.': 'lock'}
        for say, gesture in cases.items():
            self.assertEqual((hands.plan(say) or {}).get('gesture'), gesture, say)

    def test_not_its_own_verb(self):
        self.assertIsNone(hands.plan('You shine the light directly onto the stove.'))
        self.assertIsNone(hands.plan('If you light the stove, the tank explodes.'))
        self.assertIsNone(hands.plan('The night is quiet.'))

    def test_cut_in_splits_and_keeps_words(self):
        shots = [dict(kind='wide', place='1', say='You walk into the kitchen.', start=0, end=3, actors=[dict(who='main')]),
                 dict(kind='medium', place='1', say='You strike a match and light the stove.', start=3, end=7, actors=[dict(who='main')]),
                 dict(kind='close', place='1', say='The gas catches.', start=7, end=9, actors=[dict(who='main')]),
                 dict(kind='wide', place='1', say='The kitchen is warm now.', start=9, end=12, actors=[dict(who='main')])]
        made = hands.cut_in(shots, 'long', share=1.)
        self.assertEqual(made, 2)
        self.assertEqual([x.get('hands', {}).get('gesture') for x in shots], [None, None, 'ignite', 'flame', None])
        self.assertTrue(shots[2]['cutaway'] and shots[2]['say'] == '')
        self.assertEqual((shots[1]['end'], shots[2]['start'], shots[2]['end']), (shots[2]['start'], shots[2]['start'], 7))
        self.assertEqual(shots[4].get('burning'), ['burner'])
        self.assertTrue(any(b.get('sound') == 'whoosh' for b in shots[2]['beats']))
        from story_contract import digest
        plain = [dict(x) for x in shots if not x.get('cutaway')]
        self.assertEqual(digest({}, shots), digest({}, plain))


    def test_uncut_then_cut_in_again_keeps_one_set(self):
        # 27 Nov: the frame-review recovery re-timed a plan that already had its hands close-ups
        shots = [dict(kind='wide', place='1', say='You walk into the kitchen.', start=0, end=3, actors=[dict(who='main')]),
                 dict(kind='medium', place='1', say='You strike a match and light the stove.', start=3, end=7, actors=[dict(who='main')]),
                 dict(kind='close', place='1', say='The gas catches.', start=7, end=9, actors=[dict(who='main')]),
                 dict(kind='wide', place='1', say='The kitchen is warm now.', start=9, end=12, actors=[dict(who='main')])]
        hands.cut_in(shots, 'long', share=1.)
        first = [(x['kind'], bool(x.get('hands'))) for x in shots]
        back = hands.uncut(shots)
        self.assertEqual(len(back), 4)
        self.assertEqual(back[1]['end'], 7)
        hands.cut_in(back, 'long', share=1.)
        self.assertEqual([(x['kind'], bool(x.get('hands'))) for x in back], first)

    def test_uncut_changed_hands_line_is_a_close_again(self):
        shot = dict(kind='insert', place='1', say='You turn the valve.', hands=dict(gesture='turn'), beats=[], cutaway=False, actors=[])
        out = hands.uncut([shot], [shot])
        self.assertEqual(out[0]['kind'], 'close')
        self.assertNotIn('hands', out[0])

if __name__ == '__main__':
    unittest.main()

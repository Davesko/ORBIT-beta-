"""30 Nov (owner): with the sound off the pictures must tell the story -- the fixes after the 11 ChatGPT night videos."""
import unittest

import stickman_drawn as drawn
import stickman_places as places
import stickman_studio as studio


class PictureFirst(unittest.TestCase):
    def test_hud_is_one_short_thing(self):
        self.assertEqual(studio.clean_hud('MINUTES 14 → 13'), 'MINUTES 13')
        self.assertEqual(studio.clean_hud('DAY 1 · 1 MINUTE LEFT'), '1 MINUTE LEFT')
        self.assertEqual(studio.clean_hud('MINUTE 58'), '')
        self.assertEqual(studio.clean_hud('DUCKS 3/8'), 'DUCKS 3/8')

    def test_thing_sentence_over_idle_figure_becomes_close_up(self):
        shots = [dict(kind='wide', say='You push the bike to the bay.', actors=[dict(who='main', action='push')]),
                 dict(kind='close', say='The whole edge sits inside the rim.', actors=[dict(who='main', action='stare')]),
                 dict(kind='close', say='Mara calls from the door.', actors=[dict(who='main', action='idle')]),
                 dict(kind='medium', say='You lift the wheel.', actors=[dict(who='main', action='lift')])]
        studio.thing_inserts(shots, share=.5)
        self.assertEqual([x['kind'] for x in shots], ['wide', 'insert', 'close', 'medium'])
        self.assertIn('edge', shots[1]['insert_what'])

    def test_writer_chosen_place_wins(self):
        place = dict(id='counter', name='The Counter', look='Blue dawn through the shop glass, a wooden counter with a brass till', drawn_as='garage')
        self.assertEqual(places.plan_place(place, context='you open the small bike shop')['template'], 'garage')

    def test_subscription_writer_is_asked_the_real_pace(self):
        ai = sum(p['words'] for p in studio.sections_for('long', 540, ai=True))
        local = sum(p['words'] for p in studio.sections_for('long', 540))
        self.assertLess(ai, local * .8)

    def test_close_up_subject(self):
        self.assertEqual(drawn.subject_of('close view of the big floor pump with a gauge'), 'the big floor pump')
        self.assertEqual(places.kinds_in(drawn.subject_of('front tire rounded evenly on the rim'), out=True), [])

    def test_second_character_only_when_asked(self):
        o = dict(title='t', hook='h', premise='p', goal='g', places=[], chapters=[], ending='e')
        self.assertFalse(studio.clean_outline(o, 'long', [])['support']['needed'])
        self.assertTrue(studio.clean_outline(dict(o, support=dict(needed=True)), 'long', [])['support']['needed'])


if __name__ == '__main__':
    unittest.main()


class KeyObject(unittest.TestCase):
    def test_key_object_is_held(self):
        key = studio.key_object_of(dict(key_object=dict(name='foam dinosaur footprint', drawn_as='plank')))
        self.assertEqual(key, dict(name='foam dinosaur footprint', drawn_as='plank'))
        shots = [dict(kind='medium', say='You catch the footprint against your chest.', actors=[dict(who='main', action='idle', prop='none')]),
                 dict(kind='wide', say='You walk to the door.', actors=[dict(who='main', action='walk', prop='none')]),
                 dict(kind='medium', say='You set the print down on the bench.', actors=[dict(who='main', action='put_down', prop='none')]),
                 dict(kind='wide', say='You walk back.', actors=[dict(who='main', action='walk', prop='none')])]
        studio.hold_key_object(shots, key)
        self.assertEqual([x['actors'][0]['prop'] for x in shots], ['plank', 'plank', 'plank', 'none'])
        self.assertEqual(shots[0]['actors'][0]['action'], 'lift')

    def test_unknown_drawing_is_dropped(self):
        self.assertEqual(studio.key_object_of(dict(key_object=dict(name='a bike', drawn_as='bicycle'))), {})


class ReferenceLook(unittest.TestCase):
    def test_fairground_scenery_moves(self):
        shots = [dict(kind='wide', place='mid', say='You walk in.'), dict(kind='close', place='mid', say='You look up.')]
        studio.living_scenery(shots, dict(sets=dict(mid=dict(template='funfair'))))
        self.assertEqual([m['kind'] for m in shots[0]['moving']], ['ferris_wheel', 'string_lights'])
        self.assertNotIn('moving', shots[1])
        self.assertEqual(places.match(dict(id='midway', name='The Midway', look='fair rides and a ferris wheel'))[0], 'funfair')

    def test_paper_tag_and_caption_draw(self):
        import numpy as np
        import cv2
        import stickman_render as render
        tag = render.hud_tag(np, cv2, 'DAY 31', '10:00 PM', 'DANA · ON SHIFT', 1080)
        self.assertEqual(tag.shape[2], 4)
        self.assertGreater(tag.shape[1], tag.shape[0])
        self.assertEqual(render.caption_word(np, cv2, 'CHEST', 78, 1700).shape[2], 4)


class ToyBoatCheck(unittest.TestCase):
    """30 Nov third check video (toy boat on a pond)."""

    def test_footbridge_and_pond_edge(self):
        import stickman_places as P
        ctx = 'Ten Minutes to Reel a Toy Boat Across the Pond'
        bridge = dict(id='bridge', name='Footbridge at the end of the pond', look='A short wooden footbridge with waist-high rails crosses the narrow end of the pond.', drawn_as='bridge')
        steps = dict(id='launch', name='Pond launch steps', look='Three broad stone steps meet the shallow edge of a small model boat pond.', drawn_as='lake')
        self.assertEqual(P.plan_place(bridge, context=ctx)['template'], 'footbridge')
        self.assertEqual(P.plan_place(steps, context=ctx)['template'], 'pond_edge')
        self.assertEqual(P.name_head(dict(name='Path behind the workshop')), ['path'])
        self.assertEqual(P.name_head(dict(name='Maze Bus Stop')), ['maze', 'bus', 'stop'])

    def test_clock_never_runs_back(self):
        import stickman_studio as st
        shots = [dict(kind='insert', say='11:59.', clock='11:59', hud_note='LINE IN HAND'),
                 dict(kind='medium', say='You stand on the far landing.', clock='11:57'),
                 dict(kind='close', say='At 12:01 the bell rings.', clock='12:01')]
        st.clock_forward(shots)
        self.assertEqual([x['clock'] for x in shots], ['11:59', '11:59', '12:01'])
        self.assertEqual(shots[1]['hud_note'], 'LINE IN HAND')

    def test_toy_boat_is_carried(self):
        import stickman_studio as st
        k = st.key_object_of(dict(title='Ten Minutes to Reel a Toy Boat Across the Pond', key_object=dict(name='the wooden boat', drawn_as='boat')))
        self.assertEqual(k['drawn_as'], 'toy_boat')
        k2 = st.key_object_of(dict(title='The Last Ferry', key_object=dict(name='the rowing boat', drawn_as='boat')))
        self.assertEqual(k2['drawn_as'], 'boat')

    def test_no_random_night(self):
        import stickman_drawn as d
        self.assertEqual(d.story_sky('Get the key to Len before noon. 11:57.'), 'day')


class OneDayAndPainted(unittest.TestCase):
    """30 Nov owner: a one-day story shows only the clock; painted close-ups match the drawn look."""

    def test_one_day_shows_clock_only(self):
        import stickman_studio as st
        shots = [dict(kind='title', say='x', hud='DAY 1'), dict(kind='wide', say='a', hud='DAY 1'),
                 dict(kind='medium', say='At 11:50.', hud='DAY 1', clock='11:50'), dict(kind='close', say='b', hud='DAY 1', clock='11:52')]
        self.assertTrue(st.one_day(shots))
        self.assertFalse(any(x.get('hud') for x in shots))
        self.assertEqual(shots[1]['clock'], '11:50')
        two = [dict(kind='wide', say='a', hud='DAY 1', clock='9:00'), dict(kind='wide', say='b', hud='DAY 2', clock='9:00')]
        self.assertFalse(st.one_day(two))
        self.assertEqual(two[1]['hud'], 'DAY 2')

    def test_painted_close_up_has_no_room(self):
        import stickman_studio as st
        p = st.insert_prompt('a rubber plug', 'a workshop with a sink and shelves')
        self.assertIn('plain flat single-colour', p)
        self.assertNotIn('shelves.', p)

    def test_toon_keeps_size(self):
        import numpy as np
        import stickman_set as S
        img = (np.random.default_rng(1).random((200, 300, 3)) * 255).astype(np.uint8)
        self.assertEqual(S.toon(img).shape, img.shape)


class SaidClockAndCountdown(unittest.TestCase):
    def test_said_times_move_the_clock_and_the_countdown(self):
        import stickman_studio as st
        shots = [dict(kind='wide', say='At 11:50, a box lands. Open it by noon.', clock='11:50'),
                 dict(kind='card', say='Day one. You have ten minutes.', clock='11:50', hud='MINUTES LEFT: 10'),
                 dict(kind='medium', say='Mara says, “All the way open at noon.”', clock='11:50', hud='MINUTES LEFT: 10'),
                 dict(kind='card', say='11:56. Two minutes gone.', clock='11:54', hud='MINUTES LEFT: 6'),
                 dict(kind='title', say='Third problem.', hud='MINUTES LEFT: 6'),
                 dict(kind='wide', say='Day one, 11:57. A stitch snaps.', clock='11:57', hud='MINUTES LEFT: 3'),
                 dict(kind='wide', say='At noon, you draw the curtain.', clock='11:58', hud='MINUTES LEFT: 2'),
                 dict(kind='wide', say='The lights come up.', clock='11:58', hud='MINUTES LEFT: 2')]
        st.clock_forward(shots)
        self.assertEqual([x.get('clock') for x in shots], ['11:50', '11:50', '11:50', '11:56', None, '11:57', '12:00', '12:00'])
        self.assertEqual([x.get('hud') for x in shots][1:], ['MINUTES LEFT: 10', 'MINUTES LEFT: 10', 'MINUTES LEFT: 4',
                                                             'MINUTES LEFT: 4', 'MINUTES LEFT: 3', 'MINUTES LEFT: 0', 'MINUTES LEFT: 0'])
        self.assertEqual(shots[1]['say'], 'You have ten minutes.')
        self.assertEqual(shots[5]['say'], '11:57. A stitch snaps.')

    def test_a_second_day_keeps_day_one(self):
        import stickman_studio as st
        shots = [dict(kind='wide', say='Day one. The rain starts.', clock='6:00'),
                 dict(kind='wide', say='Day two. It is still raining.', clock='6:00')]
        st.clock_forward(shots)
        self.assertEqual(shots[0]['say'], 'Day one. The rain starts.')

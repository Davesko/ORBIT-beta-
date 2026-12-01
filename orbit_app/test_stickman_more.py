"""25 Nov: the big stock of props, actions, faces, marks and moving effects. Every new prop is drawn in the hand (not
empty), every new action really moves the stickman, the writer's schema offers all of them, and the sentence maps
onto them."""
import unittest

import stickman_action as A
import stickman_rig as rig

W, H = 640, 400


def canvas():
    import numpy as np
    import cv2
    return np, cv2, np.full((H, W, 3), 200, np.uint8)


class Props(unittest.TestCase):
    def test_every_new_prop_is_drawn_in_the_hand_and_on_the_floor(self):
        np, cv2, base = canvas()
        new = list(rig.MORE_SMALL) + list(rig.MORE_BIG)
        self.assertGreaterEqual(len(new), 60)
        for prop in new:
            self.assertIn(prop, rig.PROPS)
            for action in ('hold', 'carry', 'idle'):
                for facing in (1, -1):
                    p = rig.grip(rig.pose(action, .6, 2.), prop, action)
                    empty, held = base.copy(), base.copy()
                    rig.draw_figure(rig.Canvas(cv2, empty), rig.MAIN, dict(p), 320, 380, 260, facing, t=.6)
                    rig.draw_figure(rig.Canvas(cv2, held), rig.MAIN, dict(p), 320, 380, 260, facing, prop=prop, t=.6)
                    changed = int((np.abs(held.astype(int) - empty.astype(int)).sum(axis=2) > 30).sum())
                    self.assertGreater(changed, 40, f'{prop} {action} {facing}')
            floor = base.copy()
            rig.draw_floor_prop(rig.Canvas(cv2, floor), prop, 320, 380, 260, 1, .4)
            self.assertGreater(int((np.abs(floor.astype(int) - base.astype(int)).sum(axis=2) > 30).sum()), 30, prop)

    def test_big_ones_have_a_grip_and_the_stage_manager_knows_them(self):
        for prop in rig.MORE_BIG:
            self.assertIn(prop, rig.BIG)
            self.assertTrue(prop in rig.TWO or prop in rig.HANG or prop in rig.LONG, prop)
            self.assertIn(prop, A.GRIP)
            self.assertIn(prop, A.BIG_PROPS)

    def test_writer_words_and_sentences_name_the_new_props(self):
        for word, prop in (('a fishing rod', 'fishing_rod'), ('Ice cream', 'ice_cream'), ('rusty axe', 'axe'), ('bouquet', 'flower'),
                           ('the frying pan', 'frying_pan'), ('teddy bear', 'teddy'), ('first aid kit', 'first_aid'), ('candle', 'candle'),
                           ('screwdriver', 'screwdriver'), ('megaphone', 'megaphone'), ('suitcase', 'suitcase'), ('oar', 'paddle')):
            self.assertEqual(rig.prop_of(word), prop, word)
        for say, prop in (('You grab the fishing pole.', 'fishing_rod'), ('You pick up a bag of sand.', 'sandbag'), ('You grab the hacksaw.', 'saw'),
                          ('You lift the potted plant.', 'plant'), ('You take the first aid kit.', 'first_aid'), ('You grab your guitar.', 'guitar'),
                          ('You pick up the spare tyre.', 'tire'), ('You grab the magnifying glass.', 'magnifier'), ('You take the tool box.', 'toolbox')):
            self.assertEqual(A.object_in(say)[0], prop, say)
        self.assertIsNone(A.object_in('You saw the light go out.'))        # "saw" the verb is no tool
        self.assertNotEqual((A.object_in('He picks up the phone.') or ('',))[0], 'pickaxe')


class Actions(unittest.TestCase):
    def joints(self, action, t, length=3.):
        j = rig.skeleton(rig.pose(action, t, length), 300., 900., 300., 1)
        return {k: v for k, v in j.items() if isinstance(v, tuple)}

    def test_every_new_action_moves_the_stickman(self):
        self.assertGreaterEqual(len(rig.MORE_POSES), 50)
        idle = self.joints('idle', 1.2)
        for a in rig.MORE_POSES:
            self.assertIn(a, rig.ACTIONS)
            frames = [self.joints(a, t) for t in [0.] + [.13 + i * .23 for i in range(12)]]
            # away from standing still...
            far = max(math.hypot(f[k][0] - idle[k][0], f[k][1] - idle[k][1]) for f in frames[2:] for k in idle)
            self.assertGreater(far, 25, a)
            # ...and moving while we watch (a gesture springs into its pose, a cycle keeps going)
            moved = max(math.hypot(f[k][0] - frames[0][k][0], f[k][1] - frames[0][k][1]) for f in frames[1:] for k in idle)
            self.assertGreater(moved, 8, a)
            for f in frames:
                self.assertLess(f['head'][1], 900, a)
                self.assertTrue(all(abs(v[0]) < 2000 and abs(v[1]) < 2000 for v in f.values()), a)

    def test_the_body_stays_on_the_ground(self):
        for a in rig.MORE_POSES - {'dangle', 'skip', 'jumping_jack', 'tiptoe'}:
            for t in (.4, 1.1, 2.3):
                p = rig.pose(a, t, 3.)
                j = rig.skeleton(p, 300., 900., 300., 1)
                low = max(j['ffoot'][1], j['bfoot'][1], j['fknee'][1], j['bknee'][1])
                if not p.get('seated'):
                    self.assertGreater(low, 900 - 300 * .06, f'{a} floats at {t}')
                self.assertLess(low, 900 + 300 * .05, f'{a} sinks at {t}')
        j = rig.skeleton(rig.pose('crawl', .5, 3.), 300., 900., 300., 1)
        self.assertGreater(max(j['fhand'][1], j['bhand'][1]), 900 - 300 * .06)     # crawling: a hand is on the floor too
        self.assertLess(rig.skeleton(rig.pose('dangle', .5, 3.), 300., 900., 300., 1)['ffoot'][1], 900 - 300 * .2)   # hanging: feet off the floor

    def test_new_gaits_travel_and_have_footsteps(self):
        import stickman_render as R
        for a in ('march', 'limp', 'tiptoe', 'skip', 'crawl', 'jog'):
            self.assertIn(a, rig.TRAVEL)
            x0, x1 = R.route(dict(action=a, x=.3), 'wide')
            self.assertGreater(abs(x1 - x0), .2, a)
            self.assertTrue(A.steps(a, 3.), a)

    def test_the_sentence_decides_the_new_movements(self):
        for say, action in (('You sweep the broken glass into a pile.', 'sweep'), ('You dig a hole by the fence.', 'dig'),
                            ('You saw through the rope.', 'saw'), ('You stir the soup.', 'stir'), ('You pour the water into the tank.', 'pour'),
                            ('You paint a big arrow on the wall.', 'paint'), ('You slice the bread.', 'slice'), ('You row across the lake.', 'row'),
                            ('You drive the van out of the garage.', 'drive'), ('You take a photo of the map.', 'photo'),
                            ('You clap twice.', 'clap'), ('You hug Mara.', 'hug'), ('You punch the punching bag.', 'punch'),
                            ('You march into the hall.', 'march'), ('You tiptoe past the guard.', 'tiptoe'), ('You peek around the corner.', 'peek'),
                            ('You listen at the door.', 'listen'), ('You yawn.', 'yawn'), ('You cover your ears.', 'cover_ears'),
                            ('You check your watch.', 'check_watch'), ('You hang from the ledge.', 'dangle'), ('You sing a song to the cat.', 'sing'),
                            ('You stamp your feet.', 'tantrum'), ('You dig out the key.', 'pick_up'), ('You saw the light go out.', 'look_around')):
            shot = dict(say=say, kind='medium', actors=[dict(who='main', action='idle', prop='none', x=.4)])
            A.says_does([shot], rig.action_of)
            self.assertEqual(shot['actors'][0]['action'], action, say)

    def test_writer_words_map_onto_the_new_actions(self):
        for word, action in (('sweeping', 'sweep'), ('applauds', 'clap'), ('jogging', 'jog'), ('selfie', 'photo'), ('mopping the floor', 'sweep'),
                             ('scratch head', 'scratch_head'), ('Singing', 'sing'), ('watch the door', 'stare')):
            self.assertEqual(rig.action_of(word), action, word)

    def test_every_new_action_has_its_beats_with_known_marks(self):
        import stickman_marks as marks
        for a in A.MORE_BEATS:
            out = A.beats(dict(say='You do it.', kind='medium', actors=[dict(who='main', action=a, prop='none')]), a, 3.)
            self.assertTrue(out, a)
            for b in out:
                self.assertIn(b['mark'], marks.LIFE, a)
                self.assertTrue(0 <= b['t'] < 3., a)

    def test_the_writer_is_offered_them_and_must_say_them(self):
        import stickman_studio as st
        actor = st.ACTOR['properties']
        for a in ('sweep', 'photo', 'march', 'tantrum'):
            self.assertIn(a, actor['action']['enum'])
        for p in ('guitar', 'fishing_rod', 'first_aid', 'balloon'):
            self.assertIn(p, actor['prop']['enum'])
        for e in ('excited', 'love', 'dizzy'):
            self.assertIn(e, actor['face']['enum'])
        for a in rig.EVIDENCE_MORE:
            self.assertIn(a, st.RARE)
            self.assertIn(a, rig.ACTIONS)


class Faces(unittest.TestCase):
    def test_every_new_expression_draws_its_own_face(self):
        np, cv2, base = canvas()
        p = rig.pose('idle', .2, 2.)
        neutral = base.copy()
        rig.draw_figure(rig.Canvas(cv2, neutral), rig.MAIN, dict(p), 320, 380, 300, 1, 'neutral', t=.2)
        for e in rig.MORE_EYES:
            self.assertIn(e, rig.EXPRESSIONS)
            f = base.copy()
            rig.draw_figure(rig.Canvas(cv2, f), rig.MAIN, dict(p), 320, 380, 300, 1, e, t=.2)
            self.assertGreater(int((np.abs(f.astype(int) - neutral.astype(int)).sum(axis=2) > 30).sum()), 20, e)
        self.assertEqual(rig.expression_of('blushing'), 'embarrassed')
        self.assertEqual(rig.expression_of('thrilled'), 'excited')

    def test_a_song_or_a_yawn_opens_the_mouth(self):
        np, cv2, base = canvas()
        shut, sung = base.copy(), base.copy()
        p = rig.pose('idle', 1., 3.)
        rig.draw_figure(rig.Canvas(cv2, shut), rig.MAIN, dict(p), 320, 380, 300, 1, 'neutral', t=1.)
        rig.draw_figure(rig.Canvas(cv2, sung), rig.MAIN, dict(p, mouth=.8), 320, 380, 300, 1, 'neutral', t=1.)
        self.assertGreater(int((np.abs(sung.astype(int) - shut.astype(int)).sum(axis=2) > 30).sum()), 10)
        self.assertGreater(rig.pose('sing', 1., 3.).get('mouth', 0), 0)


class MarksAndEffects(unittest.TestCase):
    def test_every_new_mark_draws(self):
        import stickman_marks as marks
        np, cv2, base = canvas()
        for kind in marks.MORE_MARKS:
            self.assertIn(kind, marks.LIFE)
            f = base.copy()
            for age in (.05, .3):
                marks.draw(np, cv2, f, dict(mark=kind, seconds=1.), (320, 260), 40, age, 3)
            self.assertGreater(int((np.abs(f.astype(int) - base.astype(int)).sum(axis=2) > 30).sum()), 20, kind)

    def test_every_new_moving_effect_draws(self):
        import stickman_fx as fx
        np, cv2, base = canvas()
        for kind in ('snow', 'rain', 'lightning', 'stars', 'feathers', 'money', 'petals'):
            self.assertIn(kind, fx.MOTIONS)
            f = base.copy()
            fx.draw(np, cv2, f, dict(kind=kind, where='center'), .1, .3, W, H, seed=2)
            self.assertGreater(int((np.abs(f.astype(int) - base.astype(int)).sum(axis=2) > 20).sum()), 50, kind)


class FarmAnimals(unittest.TestCase):
    def test_every_farm_animal_draws_and_a_herd_in_the_words_is_seen(self):
        # 25 Nov: "Forty goats have escaped into the village square" showed no goat in the whole video
        np, cv2, base = canvas()
        for kind in rig.FARM:
            self.assertIn(kind, rig.ANIMALS)
            self.assertIn(kind, rig.EXTRAS)
            for moving in (False, True):
                f = base.copy()
                rig.draw_animal(rig.Canvas(cv2, f), kind, 320, 380, 300, -1, .7, moving=moving)
                self.assertGreater(int((np.abs(f.astype(int) - base.astype(int)).sum(axis=2) > 30).sum()), 150, kind)
        for say, kind in (('Forty goats have escaped into the village square.', 'goat'), ('A flock of sheep blocks the road.', 'sheep'),
                          ('The hens run around the yard.', 'chicken'), ('Two cows stand in the barn.', 'cow')):
            shots = [dict(say=say, kind='wide', place='a', actors=[dict(who='main', action='idle', x=.3)])]
            A.animals(shots)
            self.assertEqual(shots[0]['crowd']['kind'], kind, say)


import math  # noqa: E402  (used by the pose tests)

if __name__ == '__main__':
    unittest.main()


class DetailedSteps(unittest.TestCase):
    """25 Nov (owner: [request]): every hands-on step of the story is acted out."""

    def test_the_missed_hands_on_verbs_are_read(self):
        cases = {'You force the shim deep into the gap.': 'push', 'You scramble past the iron bar.': 'crawl',
                 'You weight the edges of the tarp with heavy stones.': 'put_down', 'You clear the thick mud away from the entrance.': 'sweep',
                 'You tip the barrel onto its side.': 'push', 'You empty the bucket over the fire.': 'pour', 'You cover the hole with the board.': 'put_down'}
        for say, act in cases.items():
            self.assertEqual(A.you_verbs(say)[0][0], act, say)
        self.assertEqual(A.you_verbs('You clear your throat.'), [])

    def test_a_staging_verb_is_not_reset_to_standing_still(self):
        import stickman_studio as st
        shots = [dict(kind='medium', place='p', say='You lay the sheet over the hole.', actors=[dict(who='main', action='put_down', prop='none', x=.4)]),
                 dict(kind='medium', place='p', say='You slide the pallet over the broken floor.', actors=[dict(who='main', action='push', prop='none', x=.4)])]
        st.stage_world(shots, dict(places=[dict(id='p', look='A wooden platform.')]))
        self.assertEqual([x['actors'][0]['action'] for x in shots], ['put_down', 'push'])
        self.assertFalse(any(x['actors'][0].get('still') for x in shots))

    def test_the_writer_is_asked_for_every_moment(self):
        import inspect, stickman_studio as st
        src = inspect.getsource(st.write_outline) + inspect.getsource(st.fix_chapter) + inspect.getsource(st.engineer_review)
        self.assertNotIn('3 to 5', src)
        self.assertEqual(src.count('no moment skipped'), 4)
        self.assertIn('the same word in all of them', src)


class FireStationFixes(unittest.TestCase):
    """25 Nov Fire Station Lockdown (held back): wrong props in the hand and a corner clock stuck at HOUR 3."""

    def test_props_said_in_passing_are_not_held(self):
        self.assertIsNone(A.object_in("You can't see your own hands."))
        self.assertIsNone(A.object_in('You can see the door.'))
        self.assertEqual(A.object_in('You pull the wrench toward your chest.')[0], 'wrench')
        self.assertEqual(A.object_in('You retrieve the hydraulic bottle jack.')[0], 'wrench')
        self.assertEqual(A.object_in('You drag the heavy oxygen tank across the floor.')[0], 'extinguisher')
        self.assertEqual(A.object_in('You open a can of beans.')[0], 'can')
        self.assertEqual(A.object_in('You open the old chest.')[0], 'box')

    def test_a_count_up_clock_follows_what_is_said(self):
        shots = [dict(kind='medium', hud='HOUR 3', say='The lights die.'), dict(kind='wide', hud='HOUR 3', say='Your stomach growls. It is hour 12.'),
                 dict(kind='close', hud='HOUR 3', say='You find a spatula.'), dict(kind='card', hud='HOUR 3', say='Hour 16. The closet is dry.'),
                 dict(kind='medium', hud='HOUR 3', say='You drag the tank.')]
        A.clock_counter(shots, dict(mission='Survive the lockdown.'))
        self.assertEqual([x['hud'] for x in shots], ['HOUR 3', 'HOUR 12', 'HOUR 12', 'HOUR 16', 'HOUR 16'])


class SchemaNotSpoken(unittest.TestCase):
    def test_a_shot_format_line_is_never_narrated(self):
        # 25 Nov Carousel and Film Set: the narrator read "insert.zipper is stuck, label: STUCK" and "card.type: meter, ..."
        import stickman_studio as st
        plan = dict(shots=[dict(kind='medium', say='You find the tiny bottle of oil.'), dict(kind='close', say='insert.zipper is stuck, label: STUCK'),
                           dict(kind='medium', say='card.type: meter, meter.label: "TIME REMAINING", meter.from: 5, to: 0'),
                           dict(kind='title', say='Fourth problem. The costume.'), dict(kind='medium', say='The label on the jar says oil. You read it: sewing oil.')])
        self.assertEqual(st.drop_schema_lines(plan), 2)
        self.assertEqual([x['say'][:10] for x in plan['shots']], ['You find t', 'Fourth pro', 'The label '])

    def test_flip_the_switch_to_on(self):
        self.assertEqual(A.you_verbs('You flip the red switch to ON.')[0][0], 'switch')


class StyleExampleCut(unittest.TestCase):
    def test_a_glued_style_example_is_cut_out(self):
        import stickman_studio as st
        plan = dict(shots=[dict(kind='wide', say='200 boxes are now at the loading dock. New store policy. Nobody gets in.'),
                           dict(kind='wide', say='New store policy. Nobody gets in.'), dict(kind='medium', say='You push the trolley.')])
        st.drop_schema_lines(plan)
        self.assertEqual([x['say'] for x in plan['shots']], ['200 boxes are now at the loading dock.', 'You push the trolley.'])

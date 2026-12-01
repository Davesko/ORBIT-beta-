"""The stage manager, the drawn marks and the Foley (24 Nov: things in the hands, places, sounds for every movement)."""
import json
import tempfile
import unittest
from pathlib import Path

import stickman_action as A
import stickman_rig as rig

PLACES = [dict(id='food_court', name='Food court'), dict(id='staff_pantry', name='Staff pantry'), dict(id='cinema_lounge', name='Cinema lounge')]


def shot(say, action='idle', kind='medium', place='food_court', prop='none', **extra):
    return dict(say=say, kind=kind, place=place, actors=[dict(who='main', action=action, prop=prop, x=.4)], **extra)


class HeldObjects(unittest.TestCase):
    def test_curtains_are_picked_up_carried_and_not_a_painted_speck(self):
        shots = [shot('You find the heavy velvet curtains.', 'pick_up', place='cinema_lounge'),
                 shot('You pull them off the windows.', 'pull', kind='close', place='cinema_lounge', prop='bottle'),
                 shot('You carry the curtains to the food court.', 'carry', kind='wide', place='cinema_lounge')]
        shots[2]['actors'][0]['tool'] = 'curtains the'
        A.held(shots, rig.action_of)
        a, b, c = [s['actors'][0] for s in shots]
        self.assertEqual((a['prop'], a['hold']), ('blanket', 'pick'))
        self.assertEqual(b['prop'], 'blanket')            # "them" are the curtains, not the writer's bottle
        self.assertEqual(c['prop'], 'blanket')
        self.assertNotIn('tool', c)

    def test_a_drink_does_not_follow_into_the_next_walk(self):
        shots = [shot('You drink the last cup.', 'drink', kind='close', prop='cup'), shot('You walk to the vending machines.', 'walk', kind='wide')]
        A.held(shots, rig.action_of)
        self.assertEqual(shots[1]['actors'][0]['prop'], 'none')

    def test_a_bar_is_not_a_plank_and_a_chapter_empties_the_hands(self):
        shots = [shot('You grab a plank.', 'pick_up'), dict(kind='title', say='Second problem.', place='food_court', actors=[]),
                 shot('You walk behind the cinema bar.', 'walk', kind='wide')]
        A.held(shots, rig.action_of)
        self.assertEqual(shots[2]['actors'][0]['prop'], 'none')

    def test_popcorn_buckets_look_like_popcorn_buckets(self):
        shots = [shot('You grab the popcorn buckets.', 'pick_up')]
        A.held(shots, rig.action_of)
        self.assertEqual((shots[0]['actors'][0]['prop'], shots[0]['actors'][0].get('variant')), ('bucket', 'popcorn'))


class NarratorDecides(unittest.TestCase):
    """24 Nov (owner): [request] (the 25 Nov videos audited shot by shot)."""
    def stage(self, shots):
        A.says_does(shots, rig.action_of)
        A.held(shots, rig.action_of)
        A.lights(shots)
        A.vehicles(shots)
        return shots

    def test_the_you_verb_beats_the_writers_action(self):
        for say, writer, want in (('You point at the road ahead to signal the danger.', 'talk', 'point'),
                                  ('At minute 18, you kick open the ground floor door.', 'push', 'kick'),
                                  ('You grab the wheel and pull it down hard.', 'pick_up', 'pull'),
                                  ('You find a warm spot near the heating vent by the food court tables.', 'pick_up', 'look_around'),
                                  ('At 11:58 PM, you draw the first line on the register screen.', 'idle', 'write'),
                                  ('You have 20 minutes to get out before the air turns stale.', 'crank', 'think'),
                                  ('You try the handle. It does not move.', 'walk', 'reach')):
            s = self.stage([shot(say, writer)])
            self.assertEqual(s[0]['actors'][0]['action'], want, say)

    def test_a_sentence_about_someone_else_leaves_kip_watching(self):
        s = self.stage([shot('You reach down and grab the cold steel wrench.', 'pick_up'), shot('He grabs the wheel just as it straightens out.', 'point')])
        self.assertEqual(s[1]['actors'][0]['action'], 'look_around')
        self.assertEqual(s[1]['actors'][0]['prop'], 'wrench')        # his wrench stays, the driver's grab is not Kip's
        self.assertNotEqual(s[1]['actors'][0].get('hold'), 'pick')

    def test_frozen_and_no_driver(self):
        s = self.stage([shot('The projector light hits your face, but you cannot blink.', 'laugh', kind='wide'),
                        dict(shot('The bus is coasting at 60 km/h with no driver.', kind='wide'), actors=[dict(who='main', action='idle', prop='none', x=.5), dict(who='extra:person', action='idle', prop='none', x=.14)])])
        self.assertEqual(s[0]['actors'][0]['action'], 'stare')
        self.assertEqual([a['who'] for a in s[1]['actors']], ['main'])

    def test_the_tool_stays_in_the_hand_and_is_seen(self):
        s = self.stage([shot('You reach down and grab the cold steel wrench.', 'pick_up'), shot('The heavy tool is now in your hand.', kind='close'),
                        shot('You swing the wrench sharply against the horn button.', 'swing')])
        self.assertEqual(s[1]['kind'], 'medium')
        self.assertEqual([x['actors'][0]['prop'] for x in s], ['wrench'] * 3)

    def test_a_handed_light_is_his_afterwards(self):
        s = [shot('At floor 10, you meet Mara. She has a flashlight in her bag and hands it to you.')]
        s[0]['actors'].append(dict(who='support', action='idle', prop='none', x=.7))
        s.append(shot('At minute 18, you kick open the ground floor door.', 'push', kind='wide'))
        self.stage(s)
        self.assertEqual((s[0]['actors'][1]['prop'], s[0]['actors'][1]['action']), ('flashlight', 'present'))
        self.assertEqual(s[1]['actors'][0]['prop'], 'flashlight')

    def test_a_light_switched_on_shines_in_the_hand_and_from_the_floor(self):
        s = self.stage([shot('You turn on your flashlight.', 'crank', kind='close'), shot('You place it at the far end of the lane.', 'put_down'),
                        shot('A bright light shines down the corridor.', 'look_around', kind='wide'), shot('You slowly move the light toward the back door.', 'walk')])
        self.assertEqual((s[0]['actors'][0]['action'], s[0]['actors'][0]['prop'], s[0]['actors'][0].get('lit')), ('point', 'flashlight', True))
        self.assertIn('floor_light', s[2])
        self.assertEqual((s[3]['actors'][0]['prop'], s[3]['actors'][0].get('lit')), ('flashlight', True))
        self.assertNotIn('floor_light', s[3])
        beats = A.beats(s[0], 'point', 2.)
        self.assertEqual(beats[0]['word'], 'CLICK')

    def test_the_flock_leaves_through_the_door(self):
        s = [shot('A flock of 400 pigeons walks in.', kind='wide'), shot('The last pigeon flies through the open back door.', 'pull', kind='wide'),
             shot('Silence.', kind='wide')]
        A.animals(s)
        self.assertTrue(s[1]['crowd']['leave'])
        self.assertNotIn('crowd', s[2])

    def test_a_train_that_leaves_is_seen_and_a_bus_from_inside_jolts(self):
        s = self.stage([shot('The train starts moving again.', kind='medium', place='walkway'),
                        dict(shot('The bus stops completely.', kind='wide', place='driver_seat'), moving=[dict(kind='vehicle', what='bus stops', where='left')])])
        self.assertEqual((s[0]['kind'], s[0]['moving'][0]['what']), ('wide', 'train'))
        self.assertNotIn('moving', s[1])
        self.assertEqual(s[1]['fx'], 'shake')

    def test_a_writers_prop_the_sentence_does_not_have_goes(self):
        s = self.stage([shot('You wrap yourself tightly against the cold air.', 'carry', prop='mirror')])
        self.assertEqual(s[0]['actors'][0]['prop'], 'none')
        self.assertEqual(s[0]['actors'][0]['action'], 'hold')

    def test_a_counting_card_shows_the_said_number(self):
        s = [dict(kind='card', say='You have 9 hours until the doors unlock at 7 AM.', card=dict(type='counter', **{'from': 9.0, 'to': 0.0})),
             dict(kind='card', say='The temperature in the box rises by 5 degrees.', card=dict(type='meter', **{'from': 0.0, 'to': 5.0}))]
        A.cards_say(s)
        self.assertEqual((s[0]['card']['to'], s[1]['card']['to']), (9.0, 5.0))
        s = [dict(kind='card', say='You have 2 minutes to wake the driver.', card=dict(type='counter', **{'from': 120, 'to': 0})),
             dict(kind='card', say='Day 29.', card=dict(type='counter', label='Days left', **{'from': 1, 'to': 1}))]
        A.cards_say(s)
        self.assertEqual((s[0]['card']['from'], s[1]['card']['from']), (2.0, 1))

    def test_a_trolley_is_pushed_from_its_handle(self):
        s = self.stage([shot('You grab the metal luggage trolley from the lobby corner.', 'pick_up'), shot('The trolley scrapes loudly on the carpet.', kind='close')])
        self.assertEqual([(x['actors'][0]['action'], x['actors'][0]['prop'], x['actors'][0]['hold']) for x in s], [('push', 'cart', 'hold')] * 2)
        self.assertEqual(s[1]['kind'], 'medium')

    def test_kick_lands_on_the_foot(self):
        b = A.beats(shot('You kick the door twice.', 'kick'), 'kick', 2.)
        self.assertEqual((b[0]['at'], b[0]['word']), ('foot', 'BANG'))
        self.assertGreater(rig.pose('kick', .72, 2.)['fh'], 70)


class Places(unittest.TestCase):
    def test_a_named_place_wins_and_an_unknown_one_stays_where_it_was(self):
        shots = [shot('You walk to the cinema lounge.', 'walk', kind='wide'), shot('The seats are soft.', place='food_court', place_given=False),
                 shot('You open the pantry door.', 'pull', place='food_court')]
        A.places(shots, PLACES)
        self.assertEqual([s['place'] for s in shots], ['cinema_lounge', 'cinema_lounge', 'staff_pantry'])

    def test_a_chapter_stays_in_its_place_and_a_person_is_no_place(self):
        # 26 Nov train long: the chapter's place was "engine_room" for the place id driver_cab, and every sentence about
        # the passenger jumped to the Passenger Cabin (24 place changes in 170 shots)
        places = [dict(id='compartment_1', name='Passenger Cabin'), dict(id='corridor', name='The Narrow Corridor'),
                  dict(id='driver_cab', name='Engine Room')]
        chapters = [dict(place='engine_room')]
        shots = [shot('The passenger looks pale.', place='compartment_1'), dict(kind='title', say='First problem. The steam.', place='compartment_1', actors=[]),
                 shot('A valve is leaking hot steam.', place='driver_cab'), shot('The air is heavy and white.', place='compartment_1'),
                 shot("You walk to the passenger's bag.", 'walk', place='compartment_1'), shot('You reach down into the narrow gap.', 'reach', place='corridor'),
                 shot('You look toward the front. The passenger cabin is next.', 'stare', place='compartment_1'),
                 shot("You grab the vests in the passenger's cabin.", 'pick_up', place='driver_cab'), shot('They are bright.', place='driver_cab'),
                 shot('You turn the wrench.', 'crank', place='compartment_1')]
        A.places(shots, places, chapters)
        self.assertEqual([s['place'] for s in shots][1:], ['driver_cab'] * 6 + ['compartment_1', 'compartment_1', 'driver_cab'])

    def test_a_word_naming_a_thing_or_an_order_moves_nothing(self):
        places = [dict(id='gate_area', name='The Departure Lounge'), dict(id='basement', name='The Power Vault')]
        shots = [dict(kind='title', say='First problem.', place='basement', actors=[]),
                 shot('You walk toward the main power box.', 'walk', place='basement'),
                 shot('She tells you to head down to the basement.', place='basement'),
                 shot('The power is holding.', place='basement'),
                 shot('You descend into the vault.', 'walk', place='gate_area'), shot('You pull the lever.', 'pull', place='gate_area')]
        A.places(shots, places, [dict(place='the_departure_lounge')])
        self.assertEqual([s['place'] for s in shots], ['gate_area'] * 4 + ['basement'] * 2)

    def test_where_he_walks_is_not_what_he_carries(self):
        shots = [shot('You walk toward the main power box.', 'walk', kind='wide', prop='box'), shot('You reach into your heavy jacket.', 'reach'),
                 shot('You wedge the leather between the plate and the frame.', 'push', prop='tray'),
                 shot('You step between them. You are the shield.', 'walk', prop='shield')]
        A.held(shots, rig.action_of)
        self.assertEqual([x['actors'][0]['prop'] for x in shots], ['none'] * 4)
        self.assertIsNone(A.role_in("The passenger's bag is trapped."))

    def test_a_walk_to_another_place_is_seen_leaving_and_arriving(self):
        shots = [shot('You carry the curtains to the food court.', 'carry', kind='wide', place='cinema_lounge')]
        out = A.travel(shots, PLACES)
        self.assertEqual([(s['place'], s.get('travel')) for s in out], [('cinema_lounge', 'leave'), ('food_court', 'arrive')])
        self.assertGreater(out[0]['actors'][0]['to'], 1.)          # walks out of the frame
        self.assertEqual(out[1]['say'], '')

    def test_the_arriving_half_keeps_the_checked_text_checked(self):
        from story_contract import digest
        plan = dict(title='t')
        shots = [shot('You carry the curtains to the food court.', 'carry', kind='wide', place='cinema_lounge')]
        before = digest(plan, shots)
        self.assertEqual(digest(plan, A.travel(shots, PLACES)), before)


class Establishing(unittest.TestCase):
    def test_a_new_place_starts_with_the_whole_place(self):
        shots = [shot('a', kind='close'), shot('b', kind='close', place='staff_pantry'), shot('c', kind='close', place='staff_pantry')]
        self.assertEqual(A.establish(shots), 1)
        self.assertEqual([s['kind'] for s in shots], ['close', 'wide', 'close'])

    def test_a_door_that_opens_is_marked_and_one_that_does_not_is_not(self):
        shots = [shot('You open the heavy metal door.'), shot('The door does not open.')]
        A.mark_doors(shots, rig.action_of)
        self.assertEqual([s.get('door') for s in shots], ['open', None])
        self.assertEqual(shots[0]['actors'][0]['action'], 'pull')

    def test_a_locked_handle_rattles(self):
        b = A.beats(shot('You try the handle. It does not move.', 'walk', kind='close'), 'walk', 2.)
        self.assertEqual((b[0]['sound'], b[0]['word']), ('latch', 'RATTLE'))


class CarryIn(unittest.TestCase):
    def test_what_is_carried_to_another_place_is_seen_arriving(self):
        shots = [shot('You grab the popcorn buckets.', 'pick_up', place='cinema_lounge'), shot('You stack them under the tables.', 'lift')]
        A.held(shots, rig.action_of)
        out = A.carry_in(shots)
        self.assertEqual([(s['place'], s.get('travel')) for s in out], [('cinema_lounge', None), ('food_court', 'arrive'), ('food_court', None)])
        self.assertEqual(out[1]['actors'][0]['prop'], 'bucket')

    def test_nothing_is_brought_in_that_is_picked_up_there(self):
        shots = [shot('You look around.', place='food_court'), shot('You grab the popcorn buckets.', 'pick_up', place='cinema_lounge')]
        A.held(shots, rig.action_of)
        self.assertEqual(len(A.carry_in(shots)), 2)

    def test_a_single_unexplained_jump_stays_where_the_story_is(self):
        shots = [shot('a', place='food_court'), shot('b', place='cinema_lounge'), shot('c', place='food_court')]
        self.assertEqual(A.smooth_places(shots, PLACES), 1)
        self.assertEqual(shots[1]['place'], 'food_court')


class OtherPeople(unittest.TestCase):
    def test_the_person_a_sentence_is_about_is_drawn(self):
        shots = [shot('The driver is slumped over the wheel.', kind='close'), shot('He does not move.'), shot('You grab the wrench.', 'pick_up')]
        self.assertEqual(A.others(shots), 2)
        self.assertEqual([(a['who'], a['action']) for a in shots[0]['actors']], [('extra:worker', 'slump')])
        self.assertIn('extra:worker', [a['who'] for a in shots[1]['actors']])
        self.assertEqual(len(shots[2]['actors']), 1)

    def test_no_zombies_in_a_story_without_them(self):
        shots = [shot('The bus is quiet.')]
        shots[0]['actors'].append(dict(who='extra:zombie', action='shamble', x=.7))
        A.others(shots)
        self.assertEqual(shots[0]['actors'][1]['who'], 'extra:person')


class PaintedPeople(unittest.TestCase):
    def test_a_place_painted_with_a_person_is_painted_again(self):
        import stickman_studio as st
        self.assertEqual(st.plate_clashes(dict(places=[dict(id='a', look='x')]), dict(a=dict(people=1, objects=[]))), ['a'])
        self.assertEqual(st.plate_clashes(dict(places=[dict(id='a', look='x')]), dict(a=dict(people=0, objects=[]))), [])


class Beats(unittest.TestCase):
    def test_a_door_handle_clicks_on_screen_and_in_the_mix(self):
        b = A.beats(shot('You open the heavy metal door.', 'pull'), 'pull', 2.)
        self.assertEqual((b[0]['mark'], b[0]['sound'], b[0]['word']), ('click', 'latch', 'CLICK'))

    def test_footsteps_land_on_the_walk_cycle(self):
        steps = [x for x in A.beats(shot('You walk.', 'walk', kind='wide'), 'walk', 3.) if x['sound'] == 'step']
        self.assertGreaterEqual(len(steps), 4)
        self.assertAlmostEqual(steps[1]['t'] - steps[0]['t'], .5 / .95, places=2)

    def test_nothing_is_heard_for_a_thought_or_a_drink_that_does_not_happen(self):
        self.assertEqual(A.beats(shot('You think.', 'think'), 'think', 2.), [])
        self.assertEqual(A.beats(shot('You cannot drink that.', 'drink'), 'drink', 2.), [])

    def test_a_push_moves_the_table_and_bumps_where_it_stops(self):
        s = shot('You push the heavy table against the glass doors.', 'push', kind='medium')
        A.mark_moves([s], rig.action_of)
        self.assertEqual((s['moved']['kind'], s['kind']), ('table', 'wide'))
        b = A.beats(s, 'push', 3.)
        self.assertEqual([x['sound'] for x in b], ['heave', 'scrape', 'thud'])
        self.assertNotIn('latch', [x['sound'] for x in b])        # "glass doors" is where it goes, not a handle

    def test_shelves_are_one_shelf(self):
        self.assertEqual(A.moved_object(dict(say='You barricade the door with two shelves.', kind='wide'), 'push')['noun'], 'shelf')


class Drawing(unittest.TestCase):
    def test_every_new_prop_and_mark_draws(self):
        import numpy as np
        import cv2
        import stickman_marks as marks
        import stickman_render as R
        frame = np.full((360, 640, 3), 200, np.uint8)
        cv = rig.Canvas(cv2, frame)
        for prop in rig.BIG:
            p = rig.grip(rig.pose('carry', .4, 2.), prop, 'carry')
            rig.draw_figure(cv, rig.MAIN, p, 300, 330, 220, 1, prop=prop, variant='popcorn')
            rig.draw_floor_prop(cv, prop, 400, 330, 220, 1)
        for kind in rig.FURNITURE:
            rig.draw_furniture(cv, kind, 320, 330, 220, 1)
        for kind in marks.LIFE:
            marks.draw(np, cv2, frame, dict(mark=kind, seconds=1.), (320, 180), 30, .1, 3)
        marks.word(np, cv2, frame, 'CLICK', (320, 120), 1., .2, 1, R.text_image, R.paste)
        self.assertGreater(int(frame.std()), 5)

    def test_foley_sounds_are_short_and_audible(self):
        import numpy as np
        import stickman_audio as audio
        for kind in audio.FOLEY:
            x = audio.synth(kind, .6, 1)
            self.assertTrue(np.isfinite(x).all(), kind)
            self.assertGreater(float(np.abs(x).max()), .01, kind)
            self.assertLess(float(np.abs(x).max()), .5, kind)

    def test_no_steady_hum_is_made_from_the_words(self):
        import stickman_studio as st
        self.assertIsNone(st.sound_event('The power is still on. The lights hum quietly.'))


if __name__ == '__main__':
    unittest.main()

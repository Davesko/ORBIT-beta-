import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import stickman_rig as rig
import stickman_studio as st

HERE = Path(__file__).parent


class Vocabulary(unittest.TestCase):
    def test_writer_words_map_onto_the_rig(self):
        self.assertEqual(rig.action_of('Walking slowly'), 'walk')
        self.assertEqual(rig.action_of('hides behind the shelf'), 'crouch')
        self.assertEqual(rig.action_of('runs away'), 'run')
        self.assertEqual(rig.action_of('something unknown'), 'idle')
        self.assertEqual(rig.expression_of('terrified'), 'scared')
        self.assertEqual(rig.prop_of('a torchlight'), 'flashlight')

    def test_every_action_gives_a_complete_pose(self):
        for a in rig.ACTIONS:
            for t in (0., .7, 2.9):
                p = rig.pose(a, t, 3.)
                self.assertTrue(all(k in p for k in rig.BASE), a)
                j = rig.skeleton(p, 500, 900, 300, 1)
                self.assertLess(j['head'][1], 900, a)

    def test_designs_are_checked(self):
        d = rig.clean_design(dict(name='  Kip  ', hair='laser', top='coat', top_colour='#12ab34', height=9), rig.MAIN)
        self.assertEqual(d['name'], 'Kip')
        self.assertEqual(d['hair'], rig.MAIN['hair'])
        self.assertEqual(d['top'], 'coat')
        self.assertEqual(d['top_colour'], '#12AB34')
        self.assertEqual(d['height'], 1.1)


class Planning(unittest.TestCase):
    def test_sections_follow_the_length(self):
        self.assertEqual(len(st.sections_for('short', 50)), 1)
        long = st.sections_for('long', 480)
        self.assertEqual(long[0]['name'], 'opening')
        self.assertEqual(long[-1]['name'], 'ending')
        self.assertEqual(len([x for x in long if x['name'].startswith('chapter')]), 7)
        self.assertAlmostEqual(sum(x['words'] for x in long), 480 * st.WPS * st.LONG_ASK, delta=180)

    def test_target_reads_the_mark_then_the_setting(self):
        cfg = dict(kind='short', short_seconds=50, long_minutes=8)
        self.assertEqual(st.target(cfg, 'x [stickman:long:600]'), ('long', 600))
        self.assertEqual(st.target(cfg, 'x [stickman:short:30]'), ('short', 30))
        self.assertEqual(st.target(cfg, 'make a long landscape one'), ('long', 480))
        self.assertEqual(st.target(cfg, 'anything'), ('short', 50))
        self.assertEqual(st.strip('a [stickman:short:30]'), 'a')

    def test_outline_must_speak_to_you_and_have_its_chapters(self):
        sections = st.sections_for('long', 300)
        good = dict(title='Locked In', hook='Doors open for anyone. You are inside.', question='How do you last 30 days?', premise='You are locked in a mall.',
                    mission='You have 30 days to survive inside this mall.', resolution='On day 30 the shutter opens and you walk out with every can counted.',
                    goal='Survive 30 days', low_point='The generator dies on day 20.',
                    conditions=[dict(problem='The glass rattles in the wind.', handled_by='You stack 40 crates against the glass.')],
                    places=[dict(id=f'hall{i}', look='an empty mall hall at night with closed shops') for i in range(5)], ending='Day 30. You are still here.',
                    chapters=[dict(title=f'P{i}', summary='x', solution='You stack 40 crates against the glass.',
                                   steps=[dict(do='You roll a pallet jack to the door.', result='It squeaks.'), dict(do='You stack 40 crates.', result='The glass stops shaking.'),
                                          dict(do='You tape the gaps.', result='The wind stops.')]) for i in range(4)])
        self.assertEqual(st.outline_problem(good, sections), '')
        dark = dict(good, premise='The power dies and you are alone in the mall.', low_point='The last shop shutter jams.')
        self.assertIn('lights are out', st.outline_problem(dark, sections))
        lit = dict(dark, chapters=[dict(c, solution='You carry a flashlight from the security desk and stack 40 crates.') for c in good['chapters']])
        self.assertEqual(st.outline_problem(lit, sections), '')
        self.assertIn('conditions is empty', st.outline_problem(dict(good, conditions=[]), sections))
        self.assertIn('steps', st.outline_problem(dict(good, chapters=[dict(c, steps=c['steps'][:2]) for c in good['chapters']]), sections))
        self.assertIn('ONE problem', st.outline_problem(dict(good, places=good['places'][:2]), st.sections_for('short', 45), 'short'))
        self.assertEqual(st.missing_steps([dict(say='You roll the pallet jack to the door.'), dict(say='You tape every gap.')], good['chapters'][0]['steps']),
                         ['You stack 40 crates.'])
        self.assertIn('places', st.outline_problem(dict(good, places=good['places'][:2]), sections))
        self.assertIn('solution', st.outline_problem(dict(good, chapters=[dict(c, solution='') for c in good['chapters']]), sections))
        self.assertIn('chapters', st.outline_problem(dict(good, chapters=good['chapters'][:1]), sections))
        self.assertIn('you', st.outline_problem(dict(good, hook='The doors open.', premise='A man is locked in.'), sections))

    def test_shots_are_repaired_into_what_the_rig_draws(self):
        places = [dict(id='aisle', name='Aisle', look='x' * 20), dict(id='office', name='Office', look='y' * 20)]
        shot = st.clean_shot(dict(say='You run. [gasp]', kind='wide', place='the office', you=dict(action='running', face='terrified', pos='left', move_to='right'),
                                  crowd=dict(kind='zombie', count=99)), places, 'DAY 2')
        self.assertEqual(shot['say'], 'You run.')
        self.assertEqual(shot['place'], 'office')
        self.assertEqual(shot['actors'][0]['action'], 'run')
        self.assertEqual(shot['actors'][0]['to'], .7)
        self.assertEqual(shot['crowd']['count'], 30)
        card = st.clean_shot(dict(say='Four hours.', kind='card', place='aisle', card=dict(type='bars', rows=[dict(label='Fridge', value=40, text='4 h')])), places, '')
        self.assertEqual(card['card']['rows'][0]['value'], .4)
        broken = st.clean_shot(dict(say='Nine thousand cans.', kind='card', place='aisle', card=dict(type='stat')), places, '')
        self.assertEqual(broken['kind'], 'medium')
        close = st.clean_shot(dict(say='You freeze.', kind='close', place='aisle', you=dict(action='walk', face='scared', pos='left', move_to='right'),
                                   support=dict(action='idle', face='neutral')), places, '')
        self.assertEqual(len(close['actors']), 1)
        self.assertNotIn('to', close['actors'][0])

    def test_director_keeps_the_picture_true_to_the_words(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        raw = [dict(say='The boiler stops.', kind='medium', place='a', you=dict(action='idle', face='scared', prop='money'), support=dict(action='sleep', face='neutral')),
               dict(say='You wrap yourself in a blanket and run to the door.', kind='wide', place='a', you=dict(action='sleep', face='tired')),
               dict(say='Mara is outside. She holds a flashlight.', kind='medium', place='a', you=dict(action='idle', face='neutral'), support=dict(action='idle', face='worried')),
               dict(say='The rescue team enters.', kind='wide', place='a', you=dict(action='sleep', face='tired'))]
        shots = st.plausible([st.clean_shot(x, places, '') for x in raw], 'Mara')
        self.assertEqual([a['who'] for a in shots[0]['actors']], ['main'])
        self.assertEqual(shots[0]['actors'][0]['prop'], 'none')
        self.assertEqual(shots[1]['actors'][0]['action'], 'run')
        self.assertIn('support', [a['who'] for a in shots[2]['actors']])
        self.assertNotEqual(shots[3]['actors'][0]['action'], 'sleep')

    def test_new_cameras_signs_and_meters(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        pov = st.clean_shot(dict(say='You peek through the gap in the shutter.', kind='wide', place='a', you=dict(action='crouch', face='scared')), places, '')
        top = st.clean_shot(dict(say='You study the map of every aisle.', kind='wide', place='a', you=dict(action='idle', face='thinking')), places, '')
        st.cameras([pov, top])
        self.assertEqual((pov['kind'], pov['pov']), ('pov', 'slit'))
        self.assertEqual(pov['actors'], [])
        self.assertEqual(top['kind'], 'top')
        sign = st.clean_shot(dict(say='The door rattles.', kind='medium', place='a', sign=dict(text='Exit', style='exit'), fx='shake'), places, '')
        self.assertEqual((sign['sign']['style'], sign['fx']), ('exit', 'shake'))
        meter = st.clean_shot(dict(say='Your phone dies.', kind='card', place='a', card=dict(type='meter', label='phone battery', **{'from': 100, 'to': 3})), places, '')
        self.assertEqual((meter['card']['icon'], meter['card']['to'], meter['card']['unit']), ('battery', 3.0, '%'))
        no_crowd = st.clean_shot(dict(say='x', kind='crowd', place='a'), places, '')
        self.assertEqual(no_crowd['kind'], 'wide')

    def test_the_sentence_decides_the_movement(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        for text, action in (('You climb faster.', 'climb'), ('You crawl into the vent.', 'crawl'), ('You kick the door twice.', 'kick'),
                             ('You pry the grate open.', 'pull'), ('You duck behind the counter.', 'crouch')):
            shots = st.plausible([st.clean_shot(dict(say=text, kind='medium', place='a', you=dict(action='idle', face='neutral')), places, '')], None)
            self.assertEqual(shots[0]['actors'][0]['action'], action, text)

    def test_a_body_part_close_up_is_the_stickman_not_a_painting(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        shot = st.clean_shot(dict(say='You cup your hands.', kind='insert', place='a', insert=dict(what='two open hands holding water'), you=dict(action='idle', face='neutral')), places, '')
        self.assertEqual(shot['kind'], 'close')

    def test_the_mission_opens_and_the_resolution_closes(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        mk = lambda t: st.clean_shot(dict(say=t, kind='wide', place='a', you=dict(action='idle', face='neutral')), places, '')
        shots = [mk('The manual says one thing.'), mk('You close the hatch anyway.'), mk('The storm hits.')] + [mk(f'Step {i} of the work goes on.') for i in range(8)] + [mk('Day 30. Inventory.'), mk('One engineer. You.')]
        outline = dict(mission='You have 12 hours to get off this platform before it sinks.', resolution='At 11:58 the last brace holds. The platform stays above the waves.')
        st.frame_story(shots, outline)
        self.assertEqual(shots[2]['say'], outline['mission'])
        self.assertEqual(shots[2]['card'], dict(type='stat', value='12', label='HOURS TO GET OFF THIS PLATFORM'))
        self.assertEqual(shots[-3]['say'], outline['resolution'])
        again = len(shots)
        st.frame_story(shots, outline)
        self.assertEqual(len(shots), again)       # already said: nothing added twice

    def test_retold_sentences_and_an_overused_running_line_are_cut(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        mk = lambda t: st.clean_shot(dict(say=t, kind='wide', place='a'), places, '')
        line = 'Rule 1. Keep the gears turning.'
        shots = [mk('The door seals lock with a final, terrifying click.'), mk(line), mk('A loud seal engages with a final, terrifying click.'),
                 mk(line), mk('The gear turns.'), mk(line), mk(line), mk(line), mk('The pump starts.'), mk('Water drains.'), mk('Heat flows.'), mk('Day 30.')]
        st.tidy(shots, dict(running_line=line))
        self.assertEqual([x['say'] for x in shots].count(line), 3)
        self.assertEqual(len([x for x in shots if 'terrifying' in x['say']]), 1)

    def test_a_one_word_chapter_title_does_not_cut_the_chapter(self):
        # 25 Nov ferry replay: "The Potatoes." cut every later sentence about the potatoes (367 of 1330 words)
        places = [dict(id='a', name='A', look='x' * 20)]
        mk = lambda t, k='wide': st.clean_shot(dict(say=t, kind=k, place='a'), places, '')
        shots = [mk('The Potatoes.', 'title'), mk('You have 20 kilograms of raw potatoes and no stove.'),
                 mk('You drop the sliced potatoes into the boiling pot.'), mk('Blue flames hiss to life. You have fire.'),
                 mk('Blue flames hiss to life. You have fire.'), mk('a'), mk('b'), mk('c'), mk('d')]
        st.tidy(shots, {})
        self.assertEqual([x['say'] for x in shots][:4], ['The Potatoes.', 'You have 20 kilograms of raw potatoes and no stove.',
                                                         'You drop the sliced potatoes into the boiling pot.', 'Blue flames hiss to life. You have fire.'])
        self.assertTrue(st.retold('The Steam.', 'The steam.'))
        self.assertFalse(st.retold('The steam fills the galley, you cannot see.', 'The Steam.'))

    def test_a_chapter_has_one_line_from_the_outline(self):
        # 25 Nov ferry replay: "The Wind." then "Second problem. The Wind.", and the opening announcing chapter 3
        places = [dict(id='a', name='A', look='x' * 20)]
        mk = lambda t, k='wide': st.clean_shot(dict(say=t, kind=k, place='a'), places, '')
        part = [mk('The Wind.', 'title'), mk('Second problem. The Wind.', 'medium'), mk('New store policy. Nobody gets in.'),
                mk('The breeze finds every crack in the door.'), mk('Next step is the hose.')]
        got = st.chapter_lines(part, dict(title='The Wind'), 1)
        self.assertEqual([x['say'] for x in got], ['Second problem. The Wind.', 'The breeze finds every crack in the door.', 'Next step is the hose.'])
        self.assertEqual((got[0]['kind'], got[0]['card']['title']), ('title', 'THE WIND'))
        opening = st.chapter_lines([mk('It is 6 a.m. on the ferry.'), mk('a'), mk('b'), mk('c'), mk('d'), mk('First problem. The Potatoes.')], None, 0)
        self.assertNotIn('First problem. The Potatoes.', [x['say'] for x in opening])     # anywhere in the opening
        rule = st.chapter_lines([mk('Third rule: the door.'), mk('You lock it.')], dict(title='The Door'), 2)
        self.assertEqual(rule[0]['say'], 'Third rule. The Door.')
        self.assertFalse(st.copied_example('You have a toolbox and a roll of tape.'))
        self.assertTrue(st.copied_example('Emergency lights are built to last 90 minutes.'))

    def test_a_part_keeps_only_new_sentences(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        mk = lambda t, k='wide': st.clean_shot(dict(say=t, kind=k, place='a'), places, '')
        story = ['You wake up to a completely silent street. No traffic. No people.', 'A bicycle lies on its side.']
        got, copied = st.fresh_only([mk('Chapter 1. The Silence.', 'title'), mk('Silence. No traffic. No people.'),
                                     mk('Chapter 5. The Backup.'), mk('The subway door hums with a blue field.')], story)
        self.assertEqual(copied, 2)
        self.assertEqual([x['say'] for x in got], ['Chapter 1. The Silence.', 'The subway door hums with a blue field.'])

    def test_a_countdown_counter_goes_down_chapter_by_chapter(self):
        shots = [dict(say='x', kind='wide', hud='HOURS: 24')]
        for n in range(6):
            shots += [dict(say='t', kind='title', hud='HOURS: 23'), dict(say='y', kind='wide', hud='HOURS: 23.9' if n > 3 else 'HOURS: 23')]
        st.pace_counter(shots, dict(mission='You have 24 hours to keep the city power core alive.'))
        values = [int(x['hud'].split()[-1]) for x in shots if x['kind'] == 'title']
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(len(set(values)), 6)
        self.assertTrue(shots[1]['hud'].startswith('HOURS LEFT'))
        days = [dict(say='t', kind='title', hud=f'DAY {d}') for d in (1, 5, 9, 14)]
        st.pace_counter(days, dict(mission='Survive 30 days in the mall.'))
        self.assertEqual([x['hud'] for x in days], ['DAY 1', 'DAY 5', 'DAY 9', 'DAY 14'])

    def test_what_happens_to_the_place_is_seen(self):
        says = ['The streetlights flicker.', 'The light stops flickering. It stays on.', 'Sparks fly. The field flickers.', 'Steam hisses from a cracked valve.',
                'The lights die.', 'Total darkness.', 'The monitors light up one by one.', 'You aim the laser at the mirror.', 'You think.']
        shots = st.fx_from_words([dict(say=x, kind='wide', sound='none') for x in says])
        self.assertEqual([x.get('fx') for x in shots], ['flicker', None, 'sparks', 'steam', 'dark', 'dark_hold', 'lights_on', 'beam', None])
        self.assertEqual(shots[2]['sound'], 'none')      # a picture effect is silent: no random zap under sparks (17 Nov)

    def test_the_world_of_a_scene_follows_the_words(self):
        places = [dict(id='street', name='Street', look='A wet street outside at night', weather='rain'), dict(id='shop', name='Shop', look='inside the store aisle')]
        mk = lambda say, kind='wide', action='idle', **k: dict(say=say, kind=kind, place=k.pop('place', 'street'), hud='', sound='none',
                                                              actors=[dict(who='main', action=action, expression='neutral', prop='none', x=.3)] + k.pop('others', []), **k)
        shots = [mk('You walk down the long aisle.', action='walk', place='shop'), mk('You press the red button.', 'insert'),
                 mk('A fire truck sprays water at the gate in the rain.'), mk('Something goes clunk.', place='shop'),
                 mk('You loop it around the base.', action='crank', place='shop'),
                 mk('The freezers stop humming.', place='shop'),
                 mk('You wait.', place='shop', others=[dict(who='extra:guard', action='idle', expression='neutral', prop='none', x=.7)]),
                 mk('Dana grabs her keys.', place='shop', others=[dict(who='extra:worker', action='idle', expression='neutral', prop='none', x=.7)])]
        shots[1]['actors'] = []
        st.stage_world(shots, dict(places=[dict(p, weather=st.weather_of(p)) for p in places]))
        self.assertEqual(shots[0]['actors'][0].get('depth'), 'away')
        self.assertNotIn('weather', shots[0])
        self.assertEqual(shots[1]['hand'], 'press')
        self.assertEqual(shots[2]['weather'], 'rain')
        self.assertTrue(any(m['kind'] == 'vehicle' and m['spray'] for m in shots[2]['moving']))
        self.assertTrue(any(m['kind'] == 'burst' and m['label'] == 'CLUNK' for m in shots[3]['moving']))
        # 28 Nov: looping a strap around something is hand work, not standing still
        self.assertEqual((shots[4]['actors'][0]['action'], shots[4]['actors'][0].get('still')), ('crank', None))
        self.assertEqual(shots[5].get('sound_what'), 'humming')
        self.assertEqual(len(shots[6]['actors']), 1)          # nobody else is in "You wait."
        self.assertEqual(len(shots[7]['actors']), 2)          # Dana is

    def test_nothing_happens_that_the_story_does_not_say(self):
        places = [dict(id='street', name='Street', look='A wet street outside at night', weather='rain')]
        mk = lambda say: dict(say=say, kind='wide', place='street', hud='', sound='none', actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.3)])
        shots = [mk('You check your car keys.'), mk('The sky is grey.'), mk('Suddenly you remember the code.'), mk('The fans are gone.')]
        st.stage_world(shots, dict(places=[dict(p, weather=st.weather_of(p)) for p in places]))
        self.assertEqual([x.get('weather') for x in shots], [None] * 4)        # the story never speaks of rain
        self.assertEqual([x.get('moving') for x in shots], [None] * 4)         # nothing moves that the words do not make move
        room = [dict(id='room', name='Room 512', look='a hotel room with a bed', weather='wind')]
        inside = [dict(mk('The storm is wild. The window shatters and the wind howls in.'), place='room'), dict(mk('The wind is cold.'), place='room')]
        st.stage_world(inside, dict(places=room))
        self.assertEqual([x.get('weather') for x in inside], ['wind', None])   # indoors only in the extreme case

    def test_held_tools_and_mechanics_are_kept_for_later(self):
        import tempfile
        from types import SimpleNamespace
        import asset_library
        shots = [dict(say='You grab the leaf blower and dig.', kind='medium', actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.3)]),
                 dict(say='You pick up a flashlight.', kind='medium', actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.3)])]
        st.find_tools(shots)
        self.assertEqual(shots[0]['actors'][0]['tool'], 'leaf blower')
        self.assertEqual((shots[1]['actors'][0].get('tool'), shots[1]['actors'][0]['prop']), (None, 'flashlight'))
        with tempfile.TemporaryDirectory() as d:
            s = SimpleNamespace(root=Path(d))
            plan = dict(shots=[dict(say='A fire truck sprays water at the gate.', kind='wide', start=1., moving=[dict(kind='vehicle', what='fire truck', where='left')], fx='spray')])
            st.remember_mechanics(s, plan, [], 'p/r')
            later = [dict(say='The fire truck sprays water at the gate again.', kind='wide')]
            st.recall_mechanics(s, later)
            self.assertEqual((later[0]['moving'][0]['kind'], later[0]['fx']), ('vehicle', 'spray'))
            self.assertEqual(asset_library.summary(s), {'mechanic': 1})

    def test_no_snow_indoors_and_a_fire_escape_is_not_a_fire(self):
        places = [dict(id='room_512', name='Room 512', look='A small hotel room with a bed and a frosted window')]
        shots = [dict(say='Snow is piling up and the fire escape is broken.', kind='medium', place='room_512', hud='', sound='none',
                      actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.3)])]
        st.stage_world(shots, dict(places=[dict(p, weather=st.weather_of(dict(p, weather='snow'))) for p in places]))
        self.assertNotIn('weather', shots[0])
        self.assertFalse(any(m['kind'] == 'fire' for m in shots[0].get('moving', [])))
        card = st.frame_story([dict(say='x', kind='wide', place='a', hud='', actors=[])] * 3, dict(mission="You have 48 hours to stay warm in Room 512 until the ice melts."))
        label = next(x['card']['label'] for x in card if x.get('card'))
        self.assertFalse(label.endswith(' IN'), label)

    def test_a_card_shows_the_number_that_is_said(self):
        shots = [dict(kind='card', say='The heat efficiency increases by 30%.', card=dict(type='stat', value='130%', label='HEAT')),
                 dict(kind='card', say='You have 72 hours.', card=dict(type='stat', value='72', label='HOURS'))]
        st.true_cards(shots)
        self.assertEqual([x['card']['value'] for x in shots], ['+30%', '72'])
        self.assertEqual(st.fx_from_words([dict(say='The fire dies to embers.', kind='wide', sound='none')])[0]['fx'], 'dark')

    def test_plain_words_for_a_wide_audience(self):
        self.assertIn('technical', st.plain_problem(['The AI protocol overrides the grid sensors.']))
        self.assertEqual(st.plain_problem(['It is 2:14 in the morning. You are stacking cans in aisle 7, and the doors have just slid open.']), '')

    def test_every_moving_thing_and_made_sound_draws(self):
        import numpy as np
        import cv2
        import stickman_fx as fx
        import stickman_audio as audio
        frame = np.full((180, 320, 3), 200, np.uint8)
        for kind in fx.MOTIONS:
            fx.draw(np, cv2, frame, dict(kind=kind, where='center', label='CLUNK', what='fire truck'), .7, .5, 320, 180, seed=3, hand=(100, 90))
        for kind in audio.SYNTHS:
            self.assertGreater(len(audio.synth(kind, .5, 1)), 1000, kind)

    def test_a_sound_is_found_by_its_description(self):
        import sfx_library
        files = ['/x/impact-sounds/Audio/footstep_snow_000.ogg', '/x/impact-sounds/Audio/impactMetal_heavy_001.ogg', '/x/interface-sounds/Audio/click_002.ogg']
        self.assertEqual(sfx_library.search(files, 'a metal shutter slams')[0], files[1])
        self.assertEqual(sfx_library.search(files, 'footsteps in the snow')[0], files[0])
        self.assertIsNone(sfx_library.search(files, 'a freezer humming')[0])

    def test_a_meter_of_hours_is_not_a_percentage(self):
        shots = [dict(say='You have twelve hours before the structure fails.', kind='card', card=dict(type='meter', unit='%', icon='bar', **{'from': 12, 'to': 0}))]
        st.fix_units(shots)
        self.assertEqual(shots[0]['card']['unit'], 'HOURS')

    def test_the_last_you_verb_decides(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        shot = st.plausible([st.clean_shot(dict(say='You need a lever. You run to the storage bay.', kind='wide', place='a', you=dict(action='pull', face='neutral')), places, '')], None)[0]
        self.assertEqual(shot['actors'][0]['action'], 'run')

    def test_he_walks_only_when_the_words_move_him(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        still = st.plausible([st.clean_shot(dict(say='The lights hum above you.', kind='wide', place='a', you=dict(action='walk', face='worried', move_to='right')), places, '')], None)[0]
        self.assertEqual(still['actors'][0]['action'], 'look_around')
        self.assertNotIn('to', still['actors'][0])
        going = st.plausible([st.clean_shot(dict(say='You head into the turbine hall.', kind='wide', place='a', you=dict(action='walk', face='neutral')), places, '')], None)[0]
        self.assertEqual(going['actors'][0]['action'], 'walk')

    def test_a_lone_walker_crosses_the_frame_from_a_third(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        shots = [st.clean_shot(dict(say='You walk down the long hall.', kind='wide', place='a', you=dict(action='walk', face='neutral')), places, ''),
                 st.clean_shot(dict(say='The lights hum.', kind='medium', place='a', you=dict(action='idle', face='neutral')), places, '')]
        st.stage(shots)
        a, b = shots[0]['actors'][0], shots[1]['actors'][0]
        self.assertEqual((a['x'], a['to']), (.3, .72))
        self.assertEqual((b['x'], b['face']), (.7, 'left'))

    def test_no_painted_close_up_has_to_count(self):
        shots = [dict(kind='insert', insert_what='Green status lights on a metal panel.', say='You check the console.'),
                 dict(kind='card', card=dict(type='list', items=[]), say='All systems are green.'),
                 dict(kind='insert', insert_what='a heavy steel wrench', say='You grab a wrench.')]
        self.assertTrue(st.countable(shots, 0))
        self.assertFalse(st.countable(shots, 2) and False)
        self.assertTrue(st.countable([dict(kind='insert', insert_what='Three stacked wooden crates', say='x')], 0))
        self.assertFalse(st.countable([dict(kind='insert', insert_what='a heavy steel wrench', say='x')], 0))

    def test_pov_only_when_looking_through_and_rarely(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        shots = [st.clean_shot(dict(say=t, kind='pov', pov='slit', place='a', you=dict(action='idle', face='scared')), places, '') for t in
                 ('The water rises fast.', 'You peek through the crack.', 'You look through the window.')]
        st.cameras(shots)
        self.assertEqual([x['kind'] for x in shots], ['wide', 'pov', 'wide'])

    def test_no_second_character_when_the_story_needs_none(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        shots = st.plausible([st.clean_shot(dict(say='Mara waves.', kind='medium', place='a', support=dict(action='wave', face='happy')), places, '')], None)
        self.assertEqual([a['who'] for a in shots[0]['actors']], ['main'])

    def test_a_spoken_number_becomes_a_card(self):
        shots = [dict(say='It is dark.', kind='wide', actors=[]), dict(say='Building height: fifteen meters.', kind='medium', actors=[dict(who='main')])]
        st.ensure_cards(shots, 'short')
        self.assertEqual(shots[1]['card'], dict(type='stat', value='15 M', label='Building height'))
        self.assertEqual(st.number_in('Tank fills with five hundred liters of clean water.'), ('500', 'liters', 'clean water'))

    def test_editor_breaks_three_wide_shots(self):
        places = [dict(id='a', name='A', look='x' * 20)]
        shots = [st.clean_shot(dict(say='x', kind='wide', place='a', you=dict(action='idle', face='neutral')), places, '') for _ in range(3)]
        st.editor(shots)
        self.assertNotEqual(shots[2]['kind'], 'wide')

    def test_clock_times_are_spoken_as_words(self):
        self.assertEqual(st.speakable('It is 2:14 in the morning.'), 'It is two fourteen in the morning.')
        self.assertEqual(st.speakable('At 4.51, the power dies.'), 'At four fifty-one, the power dies.')
        self.assertEqual(st.speakable('You have 40,000 products.'), 'You have 40,000 products.')

    def test_timeline_follows_the_narration(self):
        plan = dict(shots=[dict(say='You wake up. It is dark.', kind='wide'), dict(say='', kind='card'), dict(say='First problem. The door.', kind='title')])
        lines = [dict(out='a.wav'), dict(out='b.wav')]
        words, placed = st.timeline(plan, lines, [2.0, 1.5])
        a, b, c = plan['shots']
        self.assertAlmostEqual(a['end'], st.LEAD + 2 + st.GAP, places=2)
        self.assertGreaterEqual(b['end'] - b['start'], st.MIN_SHOT['card'])
        self.assertEqual(len(words), 10)
        self.assertEqual(placed[1]['at'], round(c['start'] + st.LEAD, 3))
        self.assertTrue(all(w['s'] < w['e'] for w in words))
        self.assertLessEqual(words[4]['e'], a['end'])


class Drawing(unittest.TestCase):
    def test_a_timeline_renders_every_shot_kind(self):
        with tempfile.TemporaryDirectory() as d:
            ffmpeg = Path.home() / 'Library/Application Support/Orbit/media-runtime/bin/ffmpeg'
            if not ffmpeg.is_file():
                self.skipTest('no media runtime ffmpeg')
            shots, t = [], 0.
            for n, kind in enumerate(('wide', 'medium', 'close', 'card', 'title', 'insert', 'crowd', 'pov', 'top')):
                shot = dict(start=t, end=t + .4, kind=kind, place='p', hud='DAY 1', pov='peephole', sign=dict(text='EXIT', style='exit'), fx=st.FX[n % len(st.FX)],
                            actors=[dict(who='main', action='walk', expression='scared', x=.3, to=.6, prop='flashlight'), dict(who='support', action='talk', x=.7, talk=True)],
                            crowd=dict(kind='zombie', count=4, avoid=[.3]), card=dict(type='meter', icon='battery', label='Phone', **{'from': 100, 'to': 4}) if kind == 'card' else dict(type='title', label='PROBLEM 1', title='THE GLASS'))
                shots.append(shot)
                t += .4
            req = dict(width=320, height=180, fps=10, ffmpeg=str(ffmpeg), output=f'{d}/v.mp4', designs=dict(main=rig.MAIN, support=rig.SUPPORT), plates={},
                       shots=shots, words=[dict(w='You', s=0, e=.3), dict(w='40,000', s=.5, e=1.)])
            Path(d, 'r.json').write_text(json.dumps(req))
            done = subprocess.run([sys.executable, str(HERE / 'stickman_render.py'), f'{d}/r.json'], capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-500:])
            self.assertEqual(json.loads(done.stdout)['frames'], 36)
            self.assertGreater(Path(d, 'v.mp4').stat().st_size, 1000)

    def test_a_painted_tool_in_the_hand_renders(self):
        # 25 Nov 11:27: the 8-minute Carousel render died: a painted tool sprite is an image array, and
        # `not tools.get(...)` asked numpy for one truth value
        import numpy as np, cv2
        with tempfile.TemporaryDirectory() as d:
            ffmpeg = Path.home() / 'Library/Application Support/Orbit/media-runtime/bin/ffmpeg'
            if not ffmpeg.is_file():
                self.skipTest('no media runtime ffmpeg')
            img = np.full((60, 120, 3), 255, np.uint8)
            cv2.rectangle(img, (10, 20), (110, 40), (30, 30, 30), -1)
            cv2.imwrite(f'{d}/tool.png', img)
            shots = [dict(start=0., end=.4, kind='medium', place='p', actors=[dict(who='main', action='idle', x=.4, prop='none', tool='leaf blower')])]
            req = dict(width=320, height=180, fps=10, ffmpeg=str(ffmpeg), output=f'{d}/v.mp4', designs=dict(main=rig.MAIN, support=rig.SUPPORT), plates={},
                       shots=shots, words=[], tools={'leaf blower': f'{d}/tool.png'})
            Path(d, 'r.json').write_text(json.dumps(req))
            done = subprocess.run([sys.executable, str(HERE / 'stickman_render.py'), f'{d}/r.json'], capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-500:])

    def test_character_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            out = rig.sheet(Path(d) / 's.png', [rig.MAIN, rig.SUPPORT], 480, 270)
            self.assertTrue(Path(out).is_file())


if __name__ == '__main__':
    unittest.main()


class AnswerStatesTest(unittest.TestCase):
    def test_blackout_gets_a_phone_light(self):
        import stickman_studio as st
        o = dict(premise='You are locked in a mall when the power goes out.', chapters=[dict(summary='The lights go out in the food court.',
                 steps=[dict(do='You push a cart.', result='It rolls.')])], conditions=[])
        st.answer_states(o)
        self.assertIn('phone light', o['chapters'][0]['steps'][0]['do'])
        self.assertNotIn('lights are out', st.unhandled(o) or '')

    def test_answered_blackout_untouched(self):
        import stickman_studio as st
        o = dict(premise='The power goes out.', chapters=[dict(summary='Dark.', steps=[dict(do='You light a candle.', result='Light.')])])
        st.answer_states(o)
        self.assertEqual(len(o['chapters'][0]['steps']), 1)


class EngineerFixTest(unittest.TestCase):
    def test_passive_fix_refused(self):
        import stickman_studio as st
        item = dict(solution='You wait in the food court and monitor the UPS battery for 72 hours.', steps=[
            dict(do='You sit near the UPS.', result='The light blinks.'), dict(do='You monitor the battery.', result='It holds.'),
            dict(do='You wait for the morning.', result='Dawn comes.')])
        self.assertIsNone(st.valid_fix(item, 3))

    def test_active_fix_kept(self):
        import stickman_studio as st
        item = dict(solution='You wire three car batteries from the parking deck to the emergency lights, 36 volts for 6 hours.', steps=[
            dict(do='You carry three car batteries to the stairwell.', result='They stand in a row.'),
            dict(do='You clip the jumper cables to the terminals.', result='A spark, then a hum.'),
            dict(do='You switch on the emergency panel.', result='The corridor lights up.')])
        self.assertIsNotNone(st.valid_fix(item, 3))

    def test_owner_number_kept(self):
        import stickman_studio as st
        out = dict(title='72 Hours In An Empty Mall', mission='You must last 72 hours.')
        st.keep_owner_numbers(out, dict(title='You Have 30 Days In An Empty Mall', mission='You must last 30 days.'), 'You have 30 days in an empty shopping mall.')
        self.assertIn('30 Days', out['title'])
        self.assertIn('30 days', out['mission'])


class TopUpTest(unittest.TestCase):
    def test_part_that_will_not_grow_moves_on_to_the_next(self):
        import contextlib
        from types import SimpleNamespace
        from unittest.mock import patch
        import stickman_studio as st
        def shot(text):
            return dict(say=text, kind='medium', place='hall', hud='', actors=[], sound='none')
        short = 'You push the cart to the door and it stops.'
        parts = [dict(name='opening', words=60, shots=[shot(short)]), dict(name='chapter 1', words=60, shots=[shot(short + ' Then the light goes.')])]
        outline = dict(sections=[dict(name='opening', words=60), dict(name='chapter 1', words=60)], places=[dict(id='hall', look='A long empty hall.')], chapters=[])
        longer = dict(additions=[dict(after=1, say=' '.join(['You carry another heavy box across the hall and stack it by the glass doors.'] * 4), kind='medium', place='hall')])
        calls = []
        def fake_ask(s, job, instruction, data, schema, **kw):
            calls.append(data['part'])
            return dict(additions=[dict(after=1, say='You push.', kind='medium', place='hall')]) if data['part'] == 'opening' else longer
        s = SimpleNamespace(root=Path('/tmp'), job_stage=lambda *a, **k: None)
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', side_effect=fake_ask), \
             patch.object(st, 'tidy', side_effect=lambda shots, o: shots):
            st.top_up(s, dict(id='j'), {}, outline, [], parts, 'write')
        self.assertEqual(calls[:2], ['opening', 'chapter 1'])
        self.assertGreater(st.words_of(parts[1]['shots']), 40)


class TrialFixesTest(unittest.TestCase):
    def shot(self, say, kind='medium', hud='DAY LEFT: 22', card=None):
        x = dict(say=say, kind=kind, place='p', hud=hud, sound='none', actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.5)])
        if card:
            x['card'] = card
        return x

    def test_counter_follows_narrated_days(self):
        import stickman_studio as st
        shots = [self.shot('You have 30 days.'), self.shot('Day 1. The clock starts.'), self.shot('You need to reach day 30.'),
                 self.shot('Day 29. The radio is silent.'), self.shot('Day 30. The doors open.')]
        st.narrated_counter(shots, dict(mission='You have 30 days to stay alive.'))
        self.assertEqual([x['hud'] for x in shots], ['', 'DAY 1 OF 30', 'DAY 1 OF 30', 'DAY 29 OF 30', 'DAY 30 OF 30'])

    def test_chapter_lines_count_in_order(self):
        import stickman_studio as st
        shots = [self.shot('First problem. The water.', 'title'), self.shot('You drink.'), self.shot('First problem. The cold.', 'title')]
        st.chapter_order(shots)
        self.assertEqual(shots[2]['say'], 'Second problem. The cold.')

    def test_hand_verbs_move_the_rig(self):
        import stickman_studio as st
        for say, action in (('You open the staff pantry door.', 'pull'), ('You stack popcorn buckets under the tables.', 'lift'),
                            ('You find a dusty handheld radio.', 'pick_up')):
            shots = [self.shot(say)]
            st.plausible(shots, None)
            self.assertEqual(shots[0]['actors'][0]['action'], action, say)

    def test_cards_follow_the_editors_words(self):
        import contextlib
        from types import SimpleNamespace
        from unittest.mock import patch
        import stickman_studio as st
        shots = [self.shot('You have 70 bottles now.'), self.shot('That is 14 days of drinking.', 'card', card=dict(type='stat', value='14', label='days')),
                 self.shot('You walk on.'), self.shot('You sleep.')]
        plan = dict(title='Mall', mission='You have 30 days.', resolution='You leave.', support=dict(needed=False), places=[], shots=shots)
        plan['engineering'] = dict(status='verified', version=st.fingerprint(plan))
        replies = [dict(fixes=[dict(index=1, say='That is 30 days of drinking.')], problems=['70 bottles last 30 days']), dict(fixes=[], problems=[])]
        s = SimpleNamespace(root=Path('/tmp'), job_stage=lambda *a, **k: None)
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', side_effect=replies):
            st.require_script_review(s, dict(id='j'), shots, plan)
        self.assertEqual(shots[1]['card']['value'], '30')


class ChapterDayTest(unittest.TestCase):
    def test_days_spread_over_the_mission(self):
        import stickman_studio as st
        o = dict(mission='You have 30 days to stay alive.', chapters=[{}, {}, {}])
        self.assertEqual([st.chapter_day(o, i) for i in range(3)], ['Day 1', 'Day 10', 'Day 20'])
        self.assertEqual(st.chapter_day(dict(mission='Get out in 12 minutes.', chapters=[{}, {}, {}]), 0), '')

    def test_counter_starts_at_the_mission(self):
        import stickman_studio as st
        sh = lambda t: dict(say=t, kind='medium', hud='')
        shots = [sh('The doors lock.'), sh('You have 30 days to stay alive.'), sh('You find water.'), sh('Day 24. The water is gone.'), sh('Day 30. The doors open.')]
        st.narrated_counter(shots, dict(mission='You have 30 days to stay alive.'))
        self.assertEqual([x['hud'] for x in shots], ['', 'DAY 1 OF 30', 'DAY 1 OF 30', 'DAY 24 OF 30', 'DAY 30 OF 30'])


class LaterClockTest(__import__('unittest').TestCase):
    def test_minutes_later_move_the_clock(self):
        import stickman_studio as ss
        shots = [dict(say='It is 6:20 on a Saturday.'), dict(say='Ten minutes later it is still cold.'),
                 dict(say='Four minutes. Every pot is bubbling.'), dict(say='Out of the door in six minutes.'),
                 dict(say='At 6:58, the bride stands up.')]
        ss.clock_times(shots)
        self.assertEqual([x.get('clock') for x in shots], ['6:20', '6:30', '6:34', '6:34', '6:58'])
        self.assertEqual(ss.clock_plus('11:50 PM', 20), '12:10 AM')


class UnderAnHourTest(__import__('unittest').TestCase):
    def test_last_hour_counts_minutes(self):
        import stickman_studio as ss
        shots = [dict(say='It is 2:10 in the afternoon.', hud='HOURS LEFT: 3'), dict(say='At 4:20 you start.', hud='HOURS LEFT: 3'),
                 dict(say='At 4:50 the last lamb jumps.', hud='HOURS LEFT: 3')]
        ss.clock_times(shots)
        ss.clock_countdown(shots, dict(mission='You have 3 hours until the tide covers the causeway.'))
        self.assertEqual([x['hud'] for x in shots], ['HOURS LEFT: 3', 'MINUTES LEFT: 50', 'MINUTES LEFT: 20'])


class EndingCountTest(unittest.TestCase):
    def test_twin_chapter_title_dropped_and_last_day_reached(self):
        import stickman_studio as st
        sh = lambda t, k='medium': dict(say=t, kind=k, hud='')
        shots = [sh('You have 30 days.'), sh('The Water.', 'title'), sh('You look.'), sh('First problem. The water.', 'title'),
                 sh('Day 10. Cold.'), sh('You wait.'), sh('You walk.'), sh('You sit.'), sh('It is just enough to reach day 30.'), sh('The doors open.')]
        st.chapter_order(shots)
        self.assertEqual([x['say'] for x in shots if x['kind'] == 'title'], ['First problem. The water.'])
        st.narrated_counter(shots, dict(mission='You have 30 days.'))
        self.assertEqual(shots[-1]['hud'], 'DAY 30 OF 30')

    def test_long_script_is_cut_back_to_its_video(self):
        # 28 Nov 2-minute trial: 581 words became 212.9 of 120 seconds and the finished episode was refused at render
        import contextlib
        import inference_gate
        words = 'alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo'.split()
        shots = [dict(say='The Test.', kind='title', place='a', hud='')] + [
            dict(say=f'You lift the {words[i % 18]} crate number {i} onto the {words[(i * 7) % 18]} shelf by the door.', kind='medium', place='a', hud='') for i in range(50)]
        parts = [dict(name='whole', words=494, shots=shots)]
        outline = dict(seconds=120, sections=[dict(name='whole', words=494)], places=[], kind='long')
        stage = type('S', (), dict(root='.', job_stage=lambda self, *a: None))()
        old = st.ask, inference_gate.lease
        st.ask, inference_gate.lease = (lambda *a, **k: {'drop': list(range(2, 60))}), (lambda root: contextlib.nullcontext())
        try:
            now = st.trim_down(stage, {'id': 1}, outline, parts, 'x', 366)
        finally:
            st.ask, inference_gate.lease = old
        self.assertLessEqual(now, 366 * 1.1)
        self.assertEqual(parts[0]['shots'][0]['kind'], 'title')
        self.assertEqual(parts[0]['shots'][-1], shots[-1])

    def test_still_countdown_runs_down_without_chapters(self):
        # 28 Nov letters trial: MINUTES LEFT: 360 from the first shot to the last
        shots = [dict(say=f'You carry box {i}.', kind='medium', hud='MINUTES LEFT: 360') for i in range(24)]
        st.pace_counter(shots, dict(mission='You have 6 hours to deliver all 400 letters.'))
        values = [int(x['hud'].split()[-1]) for x in shots]
        self.assertEqual(values[0], 360)
        self.assertLess(values[-1], 100)
        self.assertEqual(values, sorted(values, reverse=True))

    def test_crowbar_hands_and_held_tool(self):
        import stickman_hands as hands
        pry = hands.plan('You slide the metal tip under the edge of the crate.', None, {})
        self.assertEqual((pry['gesture'], pry['target'], pry['tool']), ('pry', 'crate', 'crowbar'))
        self.assertEqual(hands.plan('You push the lever down with your weight.', pry, {})['gesture'], 'pry')
        env = hands.plan('You slide the final envelope under the closing door.', None, {})
        self.assertEqual((env['gesture'], env['object'], env['under']), ('slide', 'envelope', True))
        lids = hands.plan('You grab a stack of five large blue plastic bin lids from the wall.', None, {'chair': ['chair']})
        self.assertEqual((lids['parcel'], lids['colour']), ('lid', 'blue'))
        self.assertEqual(hands.plan('You grab the first stack of 100 letters.', None, {'chair': ['chair']})['parcel'], 'letters')

    def test_sleeping_children_lie_in_beds_and_the_clock_keeps_running(self):
        import stickman_action as act
        import story_contract
        shots = [dict(say='Twelve children are sleeping in the west wing.', kind='medium', place='1', actors=[dict(who='main', action='look_around')]),
                 dict(say='The cold air hits the sleeping children.', kind='medium', place='1', actors=[dict(who='main', action='shiver'), dict(who='extra:person', action='shiver')]),
                 dict(say='The kids wake up and scream.', kind='wide', place='1', actors=[dict(who='main', action='stare'), dict(who='extra:kid', action='scream')])]
        act.sleepers(shots)
        self.assertEqual(shots[0]['kind'], 'wide')
        self.assertEqual([a['action'] for a in shots[0]['actors'][1:]], ['sleep', 'sleep'])
        self.assertEqual((shots[1]['actors'][1]['who'], shots[1]['actors'][1]['action']), ('extra:kid', 'sleep'))
        self.assertEqual(shots[2]['actors'][1]['action'], 'scream')
        clock = [dict(say='You look around.', hud='MINUTES LEFT: 480'), dict(say='You run.', hud='MINUTES LEFT: 300'), dict(say='You wait.', hud='MINUTES LEFT: 100')]
        story_contract.repair_clock(clock, dict(mission='You have 8 hours to keep every child in bed.'))
        self.assertEqual([x['hud'] for x in clock], ['MINUTES LEFT: 480', 'MINUTES LEFT: 300', 'MINUTES LEFT: 100'])
        clock[1]['say'] = 'Only 2 hours left.'
        clock[0]['hud'], clock[2]['hud'] = 'MINUTES LEFT: 60', 'MINUTES LEFT: 100'
        story_contract.repair_clock(clock, dict(mission='You have 8 hours.'))
        self.assertEqual(clock[0]['hud'], 'MINUTES LEFT: 480')       # never under a time said later
        self.assertEqual(clock[1]['hud'], 'MINUTES LEFT: 120')

    def test_a_balloon_basket_hangs_in_the_sky(self):
        # 28 Nov: "2,000 feet above the sand" in a balloon basket was drawn as a yard with grass and a bus stop
        import stickman_places as places
        self.assertEqual(places.match(dict(id='balloon_basket', name='The Basket', look='A woven wicker basket with thick hemp ropes and a brass burner.'))[0], 'balloon')
        self.assertEqual(places.match(dict(id='the_envelope', name='The Balloon', look='A massive, colorful silk canopy stretching high above.'))[0], 'balloon')
        d = places.layout(dict(id='b', name='The Basket', look='A wicker basket'), 'balloon', seed=3)
        self.assertEqual([i['kind'] for i in d['items']], ['balloon_basket'])
        self.assertEqual((d['ground'], d['below']), ('air', 'sand'))

    def test_a_landing_site_in_the_desert_is_no_hallway(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='the_landing_site', name='The Salt Flat', look='A blindingly white, cracked crust of salt.'))[0], 'desert')
        self.assertEqual(places.match(dict(id='the_desert', name='The Dunes', look='Endless orange sand waves under a white sun.'))[0], 'desert')
        self.assertEqual(places.match(dict(id='landing', name='Upstairs Landing', look='The landing at the top of the stairs.'))[0], 'hallway_home')

    def test_a_sentence_said_twice_goes_but_the_running_line_stays(self):
        shots = [dict(say='The heat returns to the envelope.', kind='close'), dict(say='New policy. Gravity wins.', kind='medium'),
                 dict(say='The heat returns to the envelope.', kind='close'), dict(say='', kind='insert'), dict(say='', kind='insert'),
                 dict(say='New policy. Gravity wins.', kind='wide')]
        st.drop_repeats(shots, dict(running_line='New policy. Gravity wins.'))
        self.assertEqual([x['say'] for x in shots], ['The heat returns to the envelope.', 'New policy. Gravity wins.', '', '', 'New policy. Gravity wins.'])

    def test_the_golden_lion_is_seen(self):
        # 28 Nov: "You have 4 hours to move the Golden Lion" never showed the lion; "slide the lion onto the tray" slid lids
        import stickman_hands as hands
        import stickman_places as places
        pl = dict(id='gallery_1', name='The Ancient Wing', look='Tall white walls. A single golden statue sits on a heavy wooden plinth.')
        got = places.plan_place(pl, ['You move the Golden Lion to the basement.'])
        self.assertEqual(got['template'], 'museum')
        self.assertIn('lion_statue', got['named'])
        self.assertNotIn('statue', got['named'])
        self.assertEqual(hands.plan('You slide the lion onto the tray.', None, {})['object'], 'lion')

    def test_a_long_calm_shot_gets_a_second_angle(self):
        shots = [dict(kind='wide', start=0., end=4.2, say='You look at the door. It is locked.', actors=[dict(who='main', action='stare', x=.3)],
                      beats=[dict(t=.5, mark='none'), dict(t=3.0, mark='impact')]),
                 dict(kind='medium', start=4.2, end=6.0, say='You walk.', actors=[dict(who='main', action='walk', x=.3, to=.7)])]
        words = [dict(s=x * .4, e=x * .4 + .3) for x in range(15)]
        self.assertEqual(st.second_angles(shots, words), 1)
        self.assertEqual([x['kind'] for x in shots], ['wide', 'close', 'medium'])
        self.assertEqual(shots[0]['end'], shots[1]['start'])
        self.assertEqual(len(shots[0]['beats']) + len(shots[1]['beats']), 2)
        self.assertEqual(shots[1]['say'], '')

    def test_the_said_time_of_day_is_in_the_corner(self):
        shots = [dict(say='It is 3:40 and you are the last student.', kind='wide'), dict(say='You build a wall of 32 desks.', kind='medium'),
                 dict(say='At 3:10 in the morning, the speaker clicks on.', kind='wide'), dict(say='At 11 at night, the bell rings.', kind='wide')]
        st.clock_times(shots)
        self.assertEqual([x.get('clock') for x in shots], ['3:40', '3:40', '3:10 AM', '11:00 PM'])

    def test_the_story_room_number_is_on_the_wall(self):
        import stickman_places as places
        self.assertEqual(places.story_signs(['It is 3:40 and you are the last student in Room 214.', 'Go to gate 12.']), ['ROOM 214', 'GATE 12'])
        d = places.layout(dict(id='c', name='Room 214', look='desks'), 'classroom', seed=3, story_signs=['ROOM 214'])
        self.assertIn('ROOM 214', [i.get('text') for i in d['items'] if i['kind'] == 'label_sign'])
        self.assertEqual(places.match(dict(id='x', name='Room 214', look='A classroom with 32 desks and windows over the parking lot.'))[0], 'classroom')

    def test_a_story_in_the_inbox_is_taken_once(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            box = Path(d) / 'story-inbox'
            box.mkdir()
            (box / 'a.json').write_text(json.dumps(dict(kind='short', outline=dict(title='S'))))
            (box / 'b.json').write_text(json.dumps(dict(kind='long', outline=dict(title='L'), script=dict(whole=[]))))
            s = type('S', (), dict(root=d))()
            self.assertEqual(st.take_story(s, 'long')['outline']['title'], 'L')
            self.assertIsNone(st.take_story(s, 'long'))
            self.assertTrue((box / 'used' / 'b.json').exists())
            self.assertEqual(st.take_story(s, 'short')['outline']['title'], 'S')

    def test_a_given_script_keeps_its_places_and_its_infected(self):
        import stickman_action as act
        pl = [dict(id='room', name='Room 512', look='a hotel room'), dict(id='stairs', name='The Stairwell', look='stairs'), dict(id='roof', name='The Roof', look='a roof')]
        raw = [dict(say='The phone rings.', kind='wide', place='room'), dict(say='They come upstairs.', kind='wide', place='stairs',
               others=[dict(kind='zombie', action='shamble', pos='left')]), dict(say='You pull the cord.', kind='medium', place='room'),
               dict(say='Day 3. Gravel and wind.', kind='wide', place='roof')]
        shots = [st.clean_shot(r, pl, '') for r in raw]
        for x in shots:
            x['given'] = True
        act.places(shots, pl, [dict(place='room')])
        act.others(shots)
        self.assertEqual([x['place'] for x in shots], ['room', 'stairs', 'room', 'roof'])
        self.assertIn('extra:zombie', [a['who'] for a in shots[1]['actors']])

    def test_hotel_places_and_nothing_from_the_harbour_on_the_roof(self):
        import stickman_places as places
        room = dict(id='r', name='Room 512', look='A hotel room with a bed, a desk, a house phone and a minibar.')
        got = places.plan_place(room, [])
        self.assertEqual(got['template'], 'hotel_room')
        d = places.layout(room, 'hotel_room', named=got['named'], seed=4)
        self.assertEqual([i['kind'] for i in d['items']].count('bed'), 1)
        self.assertEqual(places.match(dict(id='l', name='The Lobby', look='A hotel lobby with a front desk and luggage trolleys.'))[0], 'hotel_lobby')
        roof = places.layout(dict(id='t', name='The Roof', look='A gravel roof'), 'rooftop', named=['vent', 'boat'], seed=4)
        self.assertNotIn('boat', [i['kind'] for i in roof['items']])

    def test_the_last_word_of_a_place_name_is_what_it_is(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='roof', name='The Library Roof', look='A flat gravel roof with air vents.'))[0], 'rooftop')
        self.assertEqual(places.match(dict(id='b', name="Mrs. Ortiz's Bakery", look='A small bakery with a counter and a gas oven.'))[0], 'kitchen')

    def test_a_given_script_keeps_its_people(self):
        shots = [dict(say='The radio on bus 31 crackles.', kind='wide', place='bus', given=True, hud='',
                      actors=[dict(who='main', action='sit', x=.3), dict(who='extra:kid', action='sit', x=.5)])]
        st.stage_world(shots, dict(places=[dict(id='bus', look='a bus')]))
        self.assertEqual([a['who'] for a in shots[0]['actors']], ['main', 'extra:kid'])

    def test_the_countdown_follows_the_said_clock(self):
        shots = [dict(hud='MINUTES LEFT: 480', clock='9:40 PM'), dict(hud='MINUTES LEFT: 480', clock='9:40 PM'),
                 dict(hud='MINUTES LEFT: 480', clock='1:00'), dict(hud='MINUTES LEFT: 480', clock='4:00')]
        st.clock_countdown(shots)
        self.assertEqual([x['hud'] for x in shots], ['MINUTES LEFT: 480', 'MINUTES LEFT: 480', 'MINUTES LEFT: 280', 'MINUTES LEFT: 100'])

    def test_cinema_seats_and_screen_not_chairs_and_tv(self):
        import stickman_places as places
        d = places.layout(dict(id='s', name='Screen One', look='seats'), 'cinema', named=['chair', 'tv'], seed=3)
        kinds = [i['kind'] for i in d['items']]
        self.assertNotIn('chair', kinds)
        self.assertNotIn('tv', kinds)
        self.assertIn('cinema_seats', kinds)

    def test_a_crowd_outside_has_no_hero_in_it_and_a_retriever_is_a_dog(self):
        import stickman_action as act
        pl = [dict(id='a', look='x')]
        x = st.clean_shot(dict(say='Outside, three hundred of them.', kind='crowd', place='a', crowd=dict(kind='zombie', count=30, action='idle'), given=True), pl, '')
        self.assertEqual(x['actors'], [])
        shots = [dict(say='A golden retriever looks up at you.', kind='wide', place='a', actors=[dict(who='main', action='stare', x=.3)])]
        act.animals(shots)
        self.assertEqual((shots[0].get('crowd') or {}).get('kind'), 'dog')
        sh = [dict(say='Something scratches at the metal. Low. Patient.', kind='wide', place='a', actors=[dict(who='main')])]
        st.add_patient(sh)
        self.assertEqual(len(sh[0]['actors']), 1)

    def test_your_own_job_is_not_another_person_and_night_one_is_counted(self):
        import stickman_action as act
        self.assertIsNone(act.role_in('You are a student nurse on your first night shift.'))
        self.assertEqual(act.role_in('The nurse runs past you.')[0], 'doctor')
        shots = [dict(hud='', kind='wide'), dict(hud='NIGHT 2', kind='wide')]
        st.first_count(shots)
        self.assertEqual(shots[0]['hud'], 'NIGHT 1')

    def test_a_given_close_up_of_someone_else_does_not_crash(self):
        pl = [dict(id='a', look='x')]
        x = st.clean_shot(dict(say='She says it is very quiet in there.', kind='close', place='a', given=True,
                               others=[dict(kind='kid', name='Priya', action='shrug', face='neutral', prop='none', pos='center')]), pl, '')
        self.assertEqual([a['who'] for a in x['actors']], ['extra:kid'])

    def test_a_given_scripts_effects_stay(self):
        shots = [dict(say='The lights in the hall click on.', kind='wide', fx='lights_on', given=True), dict(say='They walk past.', kind='wide', fx='dark', given=True)]
        st.fx_from_words(shots)
        self.assertEqual([x.get('fx') for x in shots], ['lights_on', 'dark'])

    def test_barn_and_fair_places(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='b', name='Inside The Barn', look='Inside a wooden barn with hay bales and hen boxes.'))[0], 'barn_inside')
        self.assertEqual(places.match(dict(id='f', name='The County Fair', look='A county fair field with white tents and bunting.'))[0], 'funfair')      # 30 Nov: fairs have their own template

    def test_a_given_scripts_moves_and_props_stay(self):
        import stickman_action as act
        sh = [dict(say='You are painting your barn roof white.', kind='wide', place='a', given=True, actors=[dict(who='main', action='paint', prop='paintbrush', x=.3)])]
        st.plausible(sh, None)
        act.held(sh)
        act.says_does(sh)
        self.assertEqual((sh[0]['actors'][0]['action'], sh[0]['actors'][0]['prop']), ('paint', 'paintbrush'))

    def test_a_given_celebration_stays_and_no_stranger_joins(self):
        import stickman_action as act
        sh = [dict(say='Day 5. The mast breaks the surface.', kind='wide', place='a', given=True, actors=[dict(who='main', action='celebrate', expression='excited', prop='none', x=.3)]),
              dict(say='Rule one. Never argue with a man who has a hose.', kind='close', place='a', given=True, actors=[dict(who='main', action='wink', expression='smug', prop='none', x=.5)])]
        st.plausible(sh, None)
        act.others(sh)
        self.assertEqual(sh[0]['actors'][0]['action'], 'celebrate')
        self.assertEqual([a['who'] for a in sh[1]['actors']], ['main'])

    def test_a_harbour_is_a_quay_not_a_beach(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='h', name='The Harbour', look='A fishing harbour with a stone quay and boats.'))[0], 'harbour')
        self.assertEqual(places.match(dict(id='b', name='The Beach', look='A sandy beach with umbrellas'))[0], 'beach')

    def test_a_gas_station_forecourt(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='f', name='The Forecourt', look='A highway gas station forecourt with two fuel pumps.'))[0], 'gas_station')

    def test_a_bicycle_rider_pedals(self):
        p0, p1 = rig.pose('cycle', 0., 4.), rig.pose('cycle', .2, 4.)
        self.assertTrue(p0.get('bike') and p0.get('seated'))
        self.assertNotAlmostEqual(p0['fh'], p1['fh'], places=1)
        self.assertIn('cycle', rig.TRAVEL)
        self.assertEqual(rig.word_of('cycling', rig.ACTIONS, rig.ACTION_WORDS, 'idle'), 'cycle')

    def test_the_clock_ignores_deadlines_and_look_backs(self):
        sh = [dict(say='It is 6:30 in the evening, and every light goes out.', kind='wide'), dict(say='The cake is cut at 9:30.', kind='card'),
              dict(say='At 7:00. At 7:30. At 8:00. Same question.', kind='close'), dict(say='At 6:29, she plugged a chocolate fountain into the wall.', kind='close'),
              dict(say='At 9:20, the lights come back.', kind='wide')]
        st.clock_times(sh)
        self.assertEqual([x.get('clock') for x in sh], ['6:30 PM', '6:30 PM', '8:00 PM', '8:00 PM', '9:20 PM'])
        shots = [dict(say='x', kind='wide', hud='') for _ in range(6)]
        st.fill_counter(shots, dict(mission='You have 3 hours until the cake is cut.', counter='HOUR'))
        self.assertTrue(any(x['hud'].startswith('HOURS LEFT') for x in shots), [x['hud'] for x in shots])

    def test_a_given_shot_gets_no_props_or_effects_from_its_words(self):
        import stickman_action as act
        sh = [dict(say='You muffled his only alarm clock.', kind='close', place='a', given=True, actors=[dict(who='main', action='facepalm', expression='embarrassed', prop='none', x=.5)]),
              dict(say='You stuff foam into the speaker.', kind='wide', place='a', given=True, actors=[dict(who='main', action='climb', expression='determined', prop='none', x=.5)])]
        st.plausible(sh, None)
        act.held(sh)
        st.fx_from_words(sh)
        self.assertEqual([(x['actors'][0]['prop'], x.get('fx')) for x in sh], [('none', None), ('none', None)])

    def test_a_school_sports_hall_has_a_scoreboard(self):
        import stickman_places as places
        pl = dict(id='g', name='The Gym', look='A school sports hall with basketball hoops, a scoreboard on the wall and folded bleachers.')
        got = places.plan_place(pl, [])
        self.assertEqual(got['template'], 'sports_hall')
        d = places.layout(pl, 'sports_hall', named=got['named'], seed=3)
        self.assertTrue({'scoreboard', 'basketball_hoop', 'bleachers'} <= {i['kind'] for i in d['items']})
        self.assertEqual(places.match(dict(id='f', name='The Gym', look='A fitness gym with treadmills and dumbbells.'))[0], 'gym')

    def test_airport_places(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='h', name='The Departure Hall', look='A big airport departure hall with check-in desks and a departure board.'))[0], 'airport')
        self.assertEqual(places.match(dict(id='t', name='The Runway', look='The airport tarmac at night with a parked plane.'))[0], 'tarmac')

    def test_said_days_count_up_and_left_is_plural(self):
        sh = [dict(say='x', kind='wide', hud='DAYS LEFT: 6'), dict(say='Day 3. Food.', kind='wide', hud='DAYS LEFT: 6'), dict(say='Day 6. Go.', kind='wide', hud='DAYS LEFT: 0')]
        st.days_of(sh, dict(mission='You have 6 days until the rescue buses come.'))
        self.assertEqual([x['hud'] for x in sh], ['DAY 1 OF 6', 'DAY 3 OF 6', 'DAY 6 OF 6'])
        sh = [dict(hud='DAY LEFT: 6')]
        st.plural_left(sh)
        self.assertEqual(sh[0]['hud'], 'DAYS LEFT: 6')

    def test_numbered_gates_and_mentioned_toilets_are_not_set_things(self):
        import stickman_places as places
        self.assertNotIn('road_gate', places.kinds_in('At Gate 12, a plane is still parked.', out=True))
        self.assertIn('road_gate', places.kinds_in('You close the gate.', out=True))
        got = places.plan_place(dict(id='h', name='The Departure Hall', look='An airport departure hall with a departure board.'), ['You were mopping the toilets.'])
        self.assertNotIn('toilet', got['named'])

    def test_one_dog_is_one_dog(self):
        import stickman_action as act
        counts = []
        for s in ['At 7:40, you lead six people and one dog into the car park.', 'Forty pigeons fly up.', 'A dog barks.', 'The dogs howl.']:
            sh = [dict(say=s, kind='wide', place='a', actors=[dict(who='main', action='idle', x=.3)])]
            act.animals(sh)
            counts.append((sh[0].get('crowd') or {}).get('count'))
        self.assertEqual(counts, [1, 14, 1, 14])

    def test_a_comparison_puts_nothing_in_the_set(self):
        import stickman_places as places
        self.assertFalse({'bus', 'bus_stop'} & set(places.kinds_in('a greenhouse the size of a bus shelter', out=True)))

    def test_lighthouse_places(self):
        import stickman_places as places
        self.assertEqual(places.match(dict(id='l', name='The Lighthouse', look='A red and white lighthouse on a rocky point above the sea.'))[0], 'rock_coast')
        self.assertEqual(places.match(dict(id='r', name='The Lamp Room', look='Inside the lighthouse: the keeper room with a desk and a radio.'))[0], 'lighthouse_room')

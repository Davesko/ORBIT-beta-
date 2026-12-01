import json
import tempfile
import unittest
from pathlib import Path

import stickman_drawn as drawn
import stickman_kit as kit
import stickman_places as places


class PlacesTest(unittest.TestCase):
    def test_story_places_find_their_template(self):
        cases = {'Back Storeroom': 'storeroom', 'Aisle 7': 'supermarket', 'Staff Kitchen': 'kitchen', 'Ward B': 'hospital',
                 'Server Room': 'server', 'Hotel Room': 'hotel_room', 'Main Street': 'street', 'Pine Forest Trail': 'forest',
                 'Boiler Room': 'basement', 'Bus Interior': 'bus', 'Plane Cabin': 'plane', 'Rooftop': 'rooftop'}
        for name, want in cases.items():
            self.assertEqual(places.match(dict(id=name.lower().replace(' ', '_'), name=name, look=''))[0], want, name)
        self.assertIsNone(places.match(dict(id='x', name='The Moon Crater', look='a grey crater on the moon'))[0])

    def test_the_final_sort_places_stay_in_the_post_office(self):
        # 26 Nov: Loading Dock became a beach, Sorting Hall a corridor, The Front Counter a street, Mail Room was painted
        ctx = 'The Final Sort. As the last clerk you face unsorted parcels inside a post office that is about to be sealed.'
        cases = [(dict(id='1', name='Sorting Hall', look='long wooden sorting tables covered in cardboard boxes'), 'post_office'),
                 (dict(id='2', name='Storage Room', look='metal shelves reaching the ceiling'), 'storeroom'),
                 (dict(id='3', name='Loading Dock', look='A concrete platform lit by a yellow streetlamp through an open bay door.'), 'dock'),
                 (dict(id='4', name='Mail Room', look='a heavy steel desk and a mechanical stamp machine'), 'post_office'),
                 (dict(id='5', name='The Front Counter', look='A glass-shielded area with brass edges, looking out onto an empty, silent street.'), 'post_office')]
        for p, want in cases:
            self.assertEqual(places.plan_place(p, (), (), 1, 'long', ctx)['template'], want, p['name'])

    def test_the_story_shutter_replaces_the_template_door_and_lights_stay_up(self):
        p = dict(id='1', name='Sorting Hall', look='')
        d = places.layout(p, 'post_office', named=places.kinds_in('The heavy iron shutters descend. The lights flicker.'), seed=2)
        floor = [it['kind'] for it in d['items'] if it['at'] == 'floor']
        self.assertIn('shutter', floor)
        self.assertNotIn('tube', floor)

    def test_a_nursery_gets_its_beds_not_a_supermarket_shelf(self):
        p = dict(id='n', name='The Nursery', look='A large room with twelve small beds and soft nightlights.')
        named = places.kinds_in(p['look'] + ' You open a jar of milk powder.')
        d = places.layout(p, 'bedroom', named=named, seed=3)
        kinds = [it['kind'] for it in d['items']]
        self.assertGreaterEqual(kinds.count('bed'), 3)
        self.assertNotIn('shelf_jars', kinds)

    def test_amounts_places_and_plurals_are_not_learned(self):
        got = places.unknown_nouns(['You push the pile of boxes to the loading dock.', 'The volume is huge.', 'The linoleum is wet.',
                                    'You wedge the tip of the steel crowbar under the crate.'])
        for bad in ('pile', 'boxe', 'loading dock', 'volume', 'linoleum', 'tip'):
            self.assertNotIn(bad, got)
        self.assertIn('crowbar', ' '.join(got))
        self.assertEqual(places.singular('boxes'), 'box')
        # 26 Nov evening ("Guardian of the Stormy Mansion"): weather, place words and tails were drawn as things
        got = places.unknown_nouns(['The wind because of the hurricane rattles the nursery upstairs.', 'The thermometer shows the temperature.',
                                    'The darkness retreats.', 'The milk arrives at dawn.'])
        for bad in ('wind because', 'hurricane', 'nursery upstair', 'nursery', 'temperature', 'darkness retreat', 'dawn', 'thermometer show'):
            self.assertNotIn(bad, got)

    def test_named_things_are_kit_items_and_unknown_nouns_are_found(self):
        kinds = places.kinds_in('You open the fuse box next to the vending machine and grab the fire extinguisher.')
        self.assertEqual(set(kinds[:3]), {'fuse_box', 'vending', 'extinguisher'})
        self.assertIn('popcorn machine', places.unknown_nouns(['The popcorn machine sparks.', 'You look at the room.']))
        self.assertNotIn('room', places.unknown_nouns(['You look at the room.']))

    def test_layout_keeps_named_things_doors_and_leaves_out_absent_ones(self):
        p = dict(id='back', name='Back Storeroom', look='a dim storeroom')
        d = places.layout(p, 'storeroom', named=['vending', 'fuse_box'], absent=['cart'], seed=4)
        kinds = [it['kind'] for it in d['items']]
        self.assertIn('vending', kinds)
        self.assertIn('fuse_box', kinds)
        self.assertIn('door', kinds)
        self.assertNotIn('cart', kinds)
        self.assertEqual(d, places.layout(p, 'storeroom', named=['vending', 'fuse_box'], absent=['cart'], seed=4))
        self.assertLess(d['ambient'], .5)

    def test_every_template_item_exists(self):
        for key, tpl in places.TEMPLATES.items():
            for k, _ in list(tpl['pool']) + list(tpl.get('walls') or ()):
                self.assertIsNotNone(kit.item(k), f'{key}: {k}')
        self.assertGreater(len(kit.all_kinds()), 150)

    def test_a_learned_drawing_becomes_a_kit_item(self):
        spec = drawn.to_spec('popcorn machine', dict(drawable=True, at='floor', width=.6, height=1.2, movable=True, parts=[
            dict(shape='box', points=[0, .3, 1, 1], colour='red'), dict(shape='box', points=[.1, 0, .9, .3], colour='glass'),
            dict(shape='circle', points=[.5, .15, .1], colour='yellow'), dict(shape='line', points=[0, 0, 9, 9], colour='ink')]))
        self.assertEqual(len(spec['parts']), 3)          # the out-of-box line is dropped
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'drawn-kit.json'
            path.write_text(json.dumps(dict(items={'learned_popcorn_machine': spec})))
            kit.load_learned(path)
            places.reset_index()
            self.assertEqual(places.kinds_in('The popcorn machine sparks.')[0], 'learned_popcorn_machine')
        kit.SPEC.pop('learned_popcorn_machine', None)
        places.reset_index()


class DrawTest(unittest.TestCase):
    def test_a_drawn_place_gives_pictures_and_exact_scales(self):
        import cv2
        import stickman_set as ss
        p = dict(id='back', name='Back Storeroom', look='storeroom')
        desc = places.layout(p, 'storeroom', named=['cart', 'cardboard_box'], seed=2)
        with tempfile.TemporaryDirectory() as tmp:
            jobs = [dict(key='back', file=f'{tmp}/p.png', what='place', place='back'),
                    dict(key='back@v1', file=f'{tmp}/v1.png', what='view', place='back', mode='corridor'),
                    dict(key='back@v2', file=f'{tmp}/v2.png', what='view', place='back', focus='the door', mode='section'),
                    dict(key='back@top', file=f'{tmp}/t.png', what='top', place='back'),
                    dict(key='ins', file=f'{tmp}/i.png', what='insert', place='back', focus='the cart', item='cart')]
            got = ss.build(dict(folder=tmp, size=[1344, 768], places={'back': desc}, jobs=jobs))
            self.assertEqual(got['failed'], [])
            self.assertEqual(cv2.imread(got['images']['back']).shape, (768, 1344, 3))
            sc = got['scales']['back']
            self.assertAlmostEqual(sc['person'], .92 * .34, places=2)
            self.assertAlmostEqual(sc['floor'], ss.GEOM['landscape']['ground'], places=2)
            self.assertEqual(sc['people'], 0)
            self.assertTrue(any(o['name'] == 'door' for o in sc['objects']))
            moved = [o for o in sc['objects'] if o.get('sprite')]
            self.assertTrue(moved and Path(moved[0]['sprite']).is_file() and Path(moved[0]['clean']).is_file())
            self.assertEqual(got['scales']['back@top']['view'], 'top_down')
            self.assertIn('ins', got['images'])


class SelfDrawnTest(unittest.TestCase):
    def test_an_archetype_answer_becomes_a_drawable_kit_thing(self):
        import stickman_arch as arch
        spec = arch.to_spec('popcorn machine', dict(drawable=True, arch='machine', at='floor', width=.5, height=1.1, main='red', second='white',
                                                     detail='yellow', count=3, label='popcorn', screen=True, top='dome'), sorted(kit.PAL))
        self.assertEqual(spec['arch'], 'machine')
        self.assertEqual(spec['label'], 'POPCORN')
        self.assertIsNone(arch.to_spec('wind', dict(drawable=False, arch='soft'), sorted(kit.PAL)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'drawn-kit.json'
            path.write_text(json.dumps(dict(items={'learned_popcorn_machine': spec})))
            kit.load_learned(path)
            places.reset_index()
            self.assertEqual(places.kinds_in('The popcorn machine sparks.')[0], 'learned_popcorn_machine')
            self.assertTrue(callable(kit.item('learned_popcorn_machine')['draw']))
        kit.PROC.pop('learned_popcorn_machine', None)
        places.reset_index()

    def test_a_place_looks_different_from_last_months_same_place(self):
        p = dict(id='k', name='The Kitchen', look='')
        args = dict(named=[], absent=(), learned=())
        class S:
            root = None
        with tempfile.TemporaryDirectory() as tmp:
            s = S()
            s.root = Path(tmp)
            first = drawn.fresh_variant(s, 'run-a', p, 'kitchen', args)
            d1 = places.layout(p, 'kitchen', seed=first['seed'], variant=first, **args)
            drawn.remember_sets(s, 'run-a', {'k': d1})
            second = drawn.fresh_variant(s, 'run-a2', dict(p), 'kitchen', args)
            d2 = places.layout(p, 'kitchen', seed=second['seed'], variant=second, **args)
            self.assertLess(drawn.alike(drawn.signature(d2), drawn.signature(d1)), .6)
            # the same run asks again (continuity step): it is not compared with itself
            again = drawn.fresh_variant(s, 'run-a', p, 'kitchen', args)
            self.assertEqual(again['seed'], first['seed'])

    def test_no_random_stairs_and_low_things_stand_up_in_perspective(self):
        import stickman_set as ss
        for key in ('corridor', 'hallway_home'):
            self.assertNotIn('stairs', [k for k, _ in places.TEMPLATES[key]['pool']])
        self.assertEqual(places.kinds_in('You run up the stairs.'), [])
        self.assertFalse(ss.flat_on_wall('sofa'))
        self.assertTrue(ss.flat_on_wall('bookshelf'))

    def test_a_thing_close_up_is_drawn(self):
        import cv2
        import stickman_set as ss
        desc = places.layout(dict(id='k', name='Kitchen', look=''), 'kitchen', seed=2)
        with tempfile.TemporaryDirectory() as tmp:
            got = ss.build(dict(folder=tmp, size=[1344, 768], places={'k': desc}, jobs=[
                dict(key='m', file=f'{tmp}/m.png', what='thing', place='k', item='microwave'),
                dict(key='v', file=f'{tmp}/v.png', what='view', place='k', mode='corner')]))
            self.assertEqual(got['failed'], [])
            self.assertEqual(cv2.imread(got['images']['m']).shape, (768, 1344, 3))


class EventsTest(unittest.TestCase):
    def test_events_move_the_place_and_the_hero_reacts(self):
        import stickman_action as A
        import stickman_rig as rig
        def run(say, kind='wide'):
            sh = [dict(say=say, kind=kind, actors=[dict(who='main', action='idle', expression='neutral', prop='none')])]
            A.mark_doors(sh, rig.action_of)
            A.mark_falls(sh, rig.action_of)
            A.react(sh, rig.action_of)
            return sh[0]
        self.assertEqual(run('The heavy front door is swinging open in the wind.')['door'], 'open')
        bang = run('The wind pushes the door back and forth.', 'close')
        self.assertEqual((bang['door'], bang['kind']), ('swing', 'wide'))
        fall = run('A shelf in the hallway gives way.')
        self.assertEqual(fall['topple']['kind'], 'shelf')
        self.assertEqual(fall['actors'][0]['action'], 'gasp')
        self.assertEqual(run('Books hit the floor with a heavy thud.')['actors'][0]['action'], 'listen')
        self.assertEqual(run('The temperature is dropping fast.')['actors'][0]['action'], 'shiver')
        self.assertEqual(run('You open the door.')['actors'][0]['action'], 'pull')
        self.assertNotIn('topple', run('The children fall asleep.'))

    def test_leaving_one_thing_out_leaves_every_other_line_still(self):
        import numpy as np
        import stickman_set as ss
        desc = places.layout(dict(id='h', name='Hall', look=''), 'hallway_home', seed=4)
        st = ss.Set(desc, 768)
        a = st.render()
        first = next(it for it in desc['items'] if it.get('at') == 'floor' and it['kind'] not in places.BLOCKER_KINDS)
        b = st.render(skip=(first['id'],), noshadow=(first['id'],))
        box = st.boxes[first['id']]
        diff = np.abs(a.astype(int) - b.astype(int)).max(2) > 10
        diff[:, max(0, int(box[0]) - 6):int(box[2]) + 6] = False
        self.assertLess(diff.mean(), .001)


if __name__ == '__main__':
    unittest.main()


class FrozenLift26Nov(unittest.TestCase):
    """26 Nov "Survival on the Frozen Lift": the hanging chair was an elevator lobby, the hut's inside a snowy slope,
    the base station stood on grass in a snow story."""
    CTX = 'Survival on the Frozen Lift A mechanical failure leaves you suspended mid-mountain during a freezing night.'

    def test_hanging_chair_is_a_chairlift_in_the_air(self):
        import stickman_places as P
        p = dict(id='lift_chair', name='The Hanging Chair', look='A single red metal seat dangling from a thick black cable.')
        info = P.plan_place(p, [], (), 7, 'long', self.CTX)
        self.assertEqual(info['template'], 'chairlift')
        d = P.layout(p, 'chairlift', named=['chair'], seed=7)
        self.assertEqual(d['ground'], 'air')
        self.assertIn('lift_chair', [i['kind'] for i in d['items']])
        self.assertNotIn('chair', [i['kind'] for i in d['items']])

    def test_a_look_that_describes_the_inside_is_drawn_indoors(self):
        import stickman_places as P
        p = dict(id='maintenance_hut', name='The Maintenance Hut', look='A small wooden cabin at the base of the mountain. Inside, there are heavy metal shelves, orange toolboxes and a stove.')
        self.assertEqual(P.plan_place(p, [], (), 7, 'long', self.CTX)['template'], 'hut')

    def test_a_snow_story_has_snow_outside(self):
        import stickman_places as P
        d = P.world_climate(dict(out=True, ground='grass', sky='day'), self.CTX)
        self.assertEqual(d['ground'], 'snow')
        self.assertEqual(d['sky'], 'night')
        self.assertEqual(P.world_climate(dict(out=False, ground=None), self.CTX)['ground'], None)

    def test_same_meaning(self):
        import stickman_studio as st
        self.assertTrue(st.same_meaning('Your hands are safe from slipping.', 'Your hands are safe. No slipping now.'))
        self.assertFalse(st.same_meaning('You grab the heat pack.', 'The ice melts into water.'))

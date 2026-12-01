import unittest

import stickman_views as views


def shot(say, kind='medium', place='1', **extra):
    return dict(say=say, kind=kind, place=place, actors=[dict(who='main', action='idle')], **extra)


class Phrases(unittest.TestCase):
    """Owner, 25 Nov: many views of one place; the thing a sentence is about decides which part of the place is shown."""

    def test_the_thing_a_sentence_names(self):
        self.assertEqual(views.phrases('You reach into the side compartment of Engine 1.')[0], 'side compartment of engine 1')
        self.assertEqual(views.phrases('The heavy steel doors have dropped and will not lift.')[0], 'heavy steel doors')
        self.assertEqual(views.phrases('The electronic fridge lock has engaged.')[0], 'electronic fridge lock')
        self.assertEqual(views.phrases('The fan sits silent on the wood.')[0], 'fan')

    def test_no_body_parts_feelings_or_time(self):
        self.assertEqual(views.phrases("You can't see your own hands."), [])
        self.assertEqual(views.phrases('It takes a long time and the air is thin.'), [])
        self.assertEqual(views.phrases('The drip is steady.')[0], 'drip')


class ObjectShots(unittest.TestCase):
    def test_a_sentence_about_a_thing_becomes_its_close_up(self):
        shots = [shot('You walk into the bay.', 'wide'), shot('The heavy steel doors have dropped and will not lift.'),
                 shot('You grab the jack.')]
        self.assertEqual(views.object_shots(shots, 'long'), 1)
        self.assertEqual(shots[1]['kind'], 'insert')
        self.assertIn('heavy steel doors', shots[1]['insert_what'])
        self.assertEqual(shots[1]['actors'], [])
        self.assertEqual(shots[2]['kind'], 'medium')

    def test_people_numbers_and_you_stay_with_the_character(self):
        for say in ('The nurse opens the door.', 'The tank has 12 litres left.', 'The door hits your shoulder.', 'Mara says the lock is old.'):
            shots = [shot('You walk in.', 'wide'), shot(say)]
            views.object_shots(shots, 'long', names=('Mara',))
            self.assertEqual(shots[1]['kind'], 'medium', say)

    def test_never_the_first_picture_of_a_place(self):
        shots = [shot('You walk in.', 'wide', '1'), shot('The lights flicker and die.', 'wide', '2')]
        views.object_shots(shots, 'long')
        self.assertEqual(shots[1]['kind'], 'wide')

    def test_limited(self):
        shots = [shot('You walk in.', 'wide')] + [shot(f'The red valve {i} turns slowly.'.replace(f' {i}', '')) for i in range(40)]
        made = views.object_shots(shots, 'short')
        self.assertLessEqual(made, views.INSERT_LIMIT['short'])


class Plan(unittest.TestCase):
    def plan(self, kind='long'):
        shots = [shot('You walk into the engine bay.', 'wide')]
        shots += [shot('You open the side compartment of Engine 1.'), shot('You pull the jack out of the side compartment.'),
                  shot('You pump the handle of the jack.'), shot('You push the jack under the steel door.'), shot('The steel door rises.')]
        shots += [shot('You walk into the office.', 'wide', '2'), shot('You plug the fan into the wall socket.', place='2'),
                  shot('You put the desk fan by the vent.', place='2')]
        return dict(kind=kind, places=[dict(id='1', look='a fire station engine bay'), dict(id='2', look='a small dispatch office')], shots=shots)

    def test_views_follow_the_named_things_and_the_limit(self):
        plan = self.plan()
        vs = views.plan_views(plan)
        self.assertLessEqual(len(vs), views.VIEW_LIMIT['long'])
        self.assertTrue(any('side compartment' in v['focus'] for v in vs if v['place'] == '1'))
        self.assertEqual(len({v['key'] for v in vs}), len(vs))
        prompt = views.view_prompt(vs[0], plan['places'][0], 'long', 'STYLE.')
        self.assertIn('no people', prompt)
        self.assertIn('fire station', prompt)

    def test_assign_uses_views_and_keeps_arrivals_on_the_place(self):
        plan = self.plan()
        plan['views'] = views.plan_views(plan)
        plan['plates'] = {'1': 'a', '2': 'b', **{v['key']: 'x' for v in plan['views']}}
        changed = views.assign(plan)
        self.assertGreater(changed, 0)
        self.assertNotIn('view', plan['shots'][0])            # arriving: the whole place
        self.assertNotIn('view', plan['shots'][6])
        run, last = 0, None
        for s in plan['shots']:
            key = s.get('view') or s['place']
            run = run + 1 if key == last else 1
            last = key
            self.assertLessEqual(run, views.MAX_RUN + 1)

    def test_assign_without_painted_views_changes_nothing(self):
        plan = self.plan()
        plan['views'] = views.plan_views(plan)
        plan['plates'] = {'1': 'a', '2': 'b'}
        self.assertEqual(views.assign(plan), 0)
        self.assertFalse(any('view' in s for s in plan['shots']))


if __name__ == '__main__':
    unittest.main()

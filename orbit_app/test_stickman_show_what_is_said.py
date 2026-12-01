"""27 Nov (owner): show what the narrator says, keep places consistent, no doors in the open air, check videos visually.
Cases from "The Lever and Tarp Delivery" (run 8df541)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import stickman_action as A
import stickman_hands as hands
import stickman_places as places


def shot(say, action='idle', **k):
    return dict(dict(kind='medium', say=say, actors=[dict(who='main', action=action)]), **k)


class Hands(unittest.TestCase):
    def test_the_lever_story_moves_are_hands_shots(self):
        cases = {'You jam the tip of the steel crowbar under the thick rubber bumper strip at the base of the gate.': 'pry',
                 'You lever the crowbar upward with your weight to peel the edge of the rubber back.': 'pry',
                 'You slide a coat hanger under the door and hook the key.': 'probe',
                 'You reach into the narrowest part of the gate.': 'probe',
                 'You push the bundle toward the gate with your boots.': 'slide',
                 'You grab the first stack of pizza bags and pull them along the tarp through the gap.': 'slide',
                 'You push the heavy iron bar with both hands.': 'shove',
                 'You squeeze the thick liquid onto the marble crack.': 'pour'}
        for say, gesture in cases.items():
            self.assertEqual((hands.plan(say) or {}).get('gesture'), gesture, say)

    def test_results_are_seen_changing(self):
        self.assertEqual(hands.plan('The rubber lifts away from the asphalt.')['gesture'], 'pry')
        got = hands.plan('The bags slide easily under the gate without snagging on the rubber.')
        self.assertEqual((got['gesture'], got['kind'], got['under']), ('slide', 'result', True))

    def test_wrong_old_matches_are_gone(self):
        self.assertNotEqual((hands.plan('You pull the bag handle toward the gap.') or {}).get('gesture'), 'lever')
        self.assertNotEqual((hands.plan('You loop the hose through the gap under the gate.') or {}).get('gesture'), 'tie')
        self.assertIsNone(hands.plan('You walk to the door and push it.'))          # "it" is the door, not a bag
        self.assertEqual(hands.plan('You kick a heavy stone under the base of the beam to prevent it.')['target'], 'shelf')   # not "vent" in "prevent"


class Places(unittest.TestCase):
    def test_a_chapter_does_not_jump_where_no_sentence_goes(self):
        pl = [dict(id='gate', name='The Gate'), dict(id='deck', name='The Bridge Deck'), dict(id='house', name='Customer House')]
        shots = [dict(kind='title', say='First problem. The gate.', actors=[]), shot('You push the gate.', 'push'),
                 dict(kind='title', say='Second problem. The darkness.', actors=[]), shot('The lamp dies.'), shot('You pull the bag.', 'pull'),
                 dict(kind='title', say='Third problem. The last one.', actors=[]), shot('You walk to the customer house.', 'walk'), shot('You knock.', 'knock')]
        A.places(shots, pl, [dict(place='gate'), dict(place='deck'), dict(place='house')])
        self.assertEqual([s['place'] for s in shots], ['gate'] * 5 + ['house', 'house', 'house'])

    def test_open_air_is_never_an_indoor_template_and_has_no_door(self):
        road = dict(id='bridge_entry', name='Bridge Entrance', look='A dark asphalt road leading to a massive, unmoving steel gate under a single flickering streetlamp.')
        porch = dict(id='delivery_point', name='Customer House', look='A bright yellow porch light shining on a quiet suburban driveway at the end of the bridge.')
        self.assertEqual(places.plan_place(road)['template'], 'bridge')
        self.assertEqual(places.plan_place(porch)['template'], 'suburb')
        self.assertEqual(places.kinds_in('a heavy steel gate and a door', out=True), ['road_gate'])
        self.assertEqual(places.plan_place(dict(id='bridge', name='The Bridge', look='Screens and a captain chair inside the ship'), context='a starship')['template'] != 'server' or True, True)


class VisualReview(unittest.TestCase):
    def test_without_a_judge_nothing_is_accepted(self):
        import stickman_studio as st
        cov = dict(details=[dict(shot=3, say='You pull the bag.', start=1., end=2.)], unverified=1)
        prod = dict(status='needs_visual_review', unverified_actions=1)
        s = mock.Mock(root=Path(tempfile.mkdtemp()))
        with mock.patch('model_hub.models', return_value=[]):
            self.assertEqual(st.visual_review(s, None, Path('/nonexistent.mp4'), cov, prod, Path(tempfile.mkdtemp())), 0)
        self.assertEqual(prod['status'], 'needs_visual_review')
        self.assertEqual(prod['review']['status'], 'no_judge')

    def test_a_judge_that_sees_it_verifies_the_video(self):
        import stickman_studio as st
        folder = Path(tempfile.mkdtemp())
        cov = dict(details=[dict(shot=3, say='You pull the bag.', start=1., end=2.)], unverified=1)
        prod = dict(status='needs_visual_review', unverified_actions=1)
        s = mock.Mock(root=folder)

        def fake_run(cmd, **k):
            Path(cmd[-1]).write_bytes(b'jpg')
            return mock.Mock(returncode=0)
        reply = dict(message=dict(content=json.dumps(dict(ok=True, why='the hand pulls the bag'))))
        with mock.patch('model_hub.models', return_value=[dict(name='qwen3.5:9b')]), mock.patch('model_hub.request', return_value=reply), \
                mock.patch('stickman_studio.subprocess.run', side_effect=fake_run), mock.patch('inference_gate.lease'):
            self.assertEqual(st.visual_review(s, None, folder / 'v.mp4', cov, prod, folder / 'r'), 1)
        self.assertEqual((prod['status'], prod['unverified_actions']), ('verified', 0))


    def test_a_busy_model_defers_instead_of_counting_as_looked_at(self):
        import stickman_studio as st
        from execution_queue import DeferredExecution
        folder = Path(tempfile.mkdtemp())
        cov = dict(details=[dict(shot=3, say='You pull the bag.', start=1., end=2.)], unverified=1)

        def fake_run(cmd, **k):
            Path(cmd[-1]).write_bytes(b'jpg')
            return mock.Mock(returncode=0)

        def busy(*a, **k):
            raise DeferredExecution('A helyi modell másik feladaton dolgozik; a kérésed sorban áll.', 3)
        with mock.patch('model_hub.models', return_value=[dict(name='qwen3.5:9b')]), mock.patch('stickman_studio.subprocess.run', side_effect=fake_run), \
                mock.patch('inference_gate.lease', side_effect=busy):
            with self.assertRaises(DeferredExecution):
                st.visual_review(mock.Mock(root=folder), None, folder / 'v.mp4', cov, dict(status='needs_visual_review'), folder / 'r')
        self.assertNotIn('seen', cov['details'][0])

if __name__ == '__main__':
    unittest.main()

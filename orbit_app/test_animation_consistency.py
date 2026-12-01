import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import production_quality as quality
import stickman_action as stage
import stickman_studio as studio


class AnimationConsistency(unittest.TestCase):
    def test_prop_ownership_and_descent(self):
        shots = [dict(kind='medium', say=say, actors=[dict(who='main', action='idle', prop='none')])
                 for say in ('You find the maintenance kit on a shelf.', 'You grab a wooden wedge from your belt.',
                             'You carry it across the room.', 'You climb down the service stairs.')]
        stage.says_does(shots)
        for shot in shots:
            stage.stage_key_action(shot)
        stage.held(shots)
        self.assertEqual(shots[0]['shelf_prop'], 'toolbox')
        self.assertEqual(shots[0]['actors'][0]['prop'], 'none')
        self.assertEqual(shots[1]['actors'][0]['hold'], 'belt')
        self.assertEqual(shots[2]['actors'][0]['prop'], 'wedge')
        actor = shots[3]['actors'][0]
        self.assertEqual((actor['climb_surface'], actor['descending'], actor['prop']), ('stairs', True, 'wedge'))
        self.assertEqual(studio.event_report(dict(shots=shots))['unverified'], 4)

    def test_held_prop_survives_dialogue_until_set_down(self):
        lines = [('You grab a wooden wedge from your belt.', 'reach'), ('You walk.', 'walk'),
                 ('You wait.', 'idle'), ('You nod.', 'nod'), ('You look around.', 'look_around'),
                 ('You put it down.', 'put_down'), ('You walk.', 'walk')]
        shots = [dict(say=text, kind='medium', actors=[dict(who='main', action=act, prop='none')]) for text, act in lines]
        for shot in shots:
            stage.stage_key_action(shot)
        stage.held(shots)
        self.assertEqual([x['actors'][0]['prop'] for x in shots], ['wedge'] * 6 + ['none'])

    def test_export_approval_is_specific_to_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = SimpleNamespace(root=root)
            project = root / 'projects' / 'test'
            renders = project / 'renders'
            renders.mkdir(parents=True)
            run = 'f' * 32
            folder = project / 'runs' / run
            folder.mkdir(parents=True)
            video = renders / f'stickman-{run}.mp4'
            promo = renders / f'stickman-{run}-promo1.mp4'
            video.write_bytes(b'long')
            promo.write_bytes(b'short')
            record = dict(sha256=quality.digest(video), full_decode='passed', story_review=dict(status='verified'),
                          engineering=dict(status='verified'), scene_evidence=dict(passed=True),
                          production=dict(status='verified', unverified_actions=0))
            (folder / 'stickman-render-check.json').write_text(json.dumps(record))
            self.assertEqual(quality.require(app, 'test', video)['status'], 'verified')
            with self.assertRaises(ValueError):
                quality.require(app, 'test', promo)
            accepted = quality.digest(promo)
            quality.require(app, 'test', promo, accepted)
            promo.write_bytes(b'other')
            with self.assertRaises(ValueError):
                quality.require(app, 'test', promo, accepted)

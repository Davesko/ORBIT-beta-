import unittest

import stickman_camera as camera


def shot(kind='wide', place='a', start=0., end=3., actors=None, beats=None, **extra):
    return dict(kind=kind, place=place, start=start, end=end, actors=actors or [dict(who='main', action='idle', expression='neutral', x=.5)],
                beats=beats or [], **extra)


class CameraPlan(unittest.TestCase):
    def test_calm_shots_often_hold_still_and_cards_stay_still(self):
        # owner, 25 Nov: [request]
        shots = [shot(), shot('medium', start=3, end=6), shot('card', start=6, end=8, actors=[]), shot('close', start=8, end=11)]
        cams = camera.plan(shots, 1080, 1920, seed=3)
        self.assertEqual(len(cams), 4)
        self.assertEqual(cams[2]['move'], 'still')
        calm = [shot('medium', start=i * 3, end=i * 3 + 3) for i in range(12)]
        moves = [c['move'] for c in camera.plan(calm, 1920, 1080, seed=4)]
        self.assertGreaterEqual(moves.count('still'), 5, moves)
        self.assertLess(moves.count('still'), 12, moves)
        for c in camera.plan(calm, 1920, 1080, seed=4):
            self.assertLessEqual(max(c['z0'], c['z1']), 1.15)
            self.assertGreaterEqual(c['far'], .9)            # the depth effect is slight: no bent walls

    def test_a_figure_of_the_background_colour_is_not_see_through(self):
        try:
            import numpy as np
            import cv2
        except ImportError:
            self.skipTest('numpy/cv2 only in the media runtime')
        W, H = 320, 320
        bg = np.full((H, W, 3), 250, np.uint8)
        bg[:, ::8] = 60                                   # the painting's lines
        frame = bg.copy()
        cv2.circle(frame, (160, 160), 60, (250, 250, 250), -1)   # a white face over the white painting
        cv2.circle(frame, (160, 160), 60, (0, 0, 0), 4)          # its outline
        lens = camera.Camera(np, cv2, W, H)
        cam = dict(camera.plan([shot('wide')], W, H)[0], move='push', z0=1.0, z1=1.06, far=.5, punches=[], shakes=[], whip=0, roll0=0., roll1=0.)
        out = lens.apply(frame, bg, cam, 1.5, 3., .9)
        face = out[140:180, 140:180]
        self.assertGreater(int(face.min()), 230)          # no painting line shows through the face

    def test_new_place_opens_with_a_reveal_and_a_change_of_place_whips(self):
        shots = [shot(place='a'), shot('medium', place='a', start=3, end=6), shot('medium', place='b', start=6, end=9)]
        cams = camera.plan(shots, 1920, 1080, seed=1)
        self.assertEqual(cams[0]['move'], 'reveal')
        self.assertTrue(cams[2]['whip'])
        self.assertFalse(cams[1]['whip'])

    def test_fear_pushes_in_and_panic_tilts(self):
        scared = shot('close', start=3, end=6, actors=[dict(who='main', action='stare', expression='scared', x=.5)])
        panic = shot('medium', start=9, end=12, actors=[dict(who='main', action='panic', expression='neutral', x=.5)])
        # the opening reveal is a strong move, so a calm shot comes between it and the next strong one
        cams = camera.plan([shot(), shot('medium', start=1, end=3), scared, shot('medium', start=6, end=9), panic], 1080, 1920, seed=2)
        self.assertEqual(cams[2]['move'], 'tension')
        self.assertEqual(cams[4]['move'], 'dutch')
        self.assertLessEqual(abs(cams[4]['roll1']), 2.6)          # a portrait frame tilts less than a landscape one

    def test_strong_moves_never_come_twice_in_a_row(self):
        fear = [dict(who='main', action='panic', expression='scared', x=.5)]
        shots = [shot('close', start=i * 2, end=i * 2 + 2, actors=fear, place='a') for i in range(6)]
        moves = [c['move'] for c in camera.plan(shots, 1920, 1080, seed=5)]
        for a, b in zip(moves, moves[1:]):
            self.assertFalse(a in camera.STRONG and b in camera.STRONG, moves)

    def test_an_impact_punches_in_at_its_own_time(self):
        cams = camera.plan([shot(beats=[dict(t=1.2, mark='impact', at='scene')])], 1920, 1080, seed=1)
        self.assertEqual(cams[0]['punches'][0][0], 1.2)
        before = camera.at(cams[0], 1.0, 3., 1920, 1080)['z']
        hit = camera.at(cams[0], 1.32, 3., 1920, 1080)['z']
        self.assertGreater(hit, before * 1.05)

    def test_controlled_scene_keeps_its_measured_frame(self):
        cams = camera.plan([shot(controlled=True)], 1920, 1080)
        self.assertEqual(cams[0]['move'], 'still')

    def test_deterministic(self):
        shots = [shot(), shot('medium', start=3, end=6), shot('close', start=6, end=9)]
        self.assertEqual(camera.plan(shots, 1080, 1920, seed=9), camera.plan(shots, 1080, 1920, seed=9))


class CameraApply(unittest.TestCase):
    def test_frame_keeps_size_and_still_shot_is_untouched(self):
        try:
            import numpy as np
            import cv2
        except ImportError:
            self.skipTest('numpy/cv2 only in the media runtime')
        W, H = 320, 568
        frame = np.full((H, W, 3), 120, np.uint8)
        bg = frame.copy()
        frame[300:420, 140:180] = 20
        lens = camera.Camera(np, cv2, W, H)
        cam = camera.plan([shot('medium')], W, H)[0]
        out = lens.apply(frame, bg, cam, 1., 3., .9)
        self.assertEqual(out.shape, frame.shape)
        still = dict(cam, move='still', punches=[], shakes=[])
        self.assertIs(lens.apply(frame, bg, still, 1., 3.), frame)

    def test_cover_zoom_hides_the_edges_of_a_rolled_frame(self):
        self.assertGreater(camera._cover(1., 0, 0, 3., 1080, 1920), 1.05)
        self.assertEqual(camera._cover(1.2, 0, 0, 0., 1920, 1080), 1.2)


if __name__ == '__main__':
    unittest.main()

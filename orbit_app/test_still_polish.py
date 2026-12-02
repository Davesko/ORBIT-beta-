import unittest

import align_runtime as ar
import still_studio as st


def heard(text):
    return [dict(word=w, start=i * .5, end=i * .5 + .4) for i, w in enumerate(text.split())]


class StillPolish(unittest.TestCase):
    """2 Dec review of the first Night Fixer episodes: daylight at midnight, one-word subtitles, digits breaking the alignment."""

    def plan(self, **kw):
        shots = [dict(kind='title', card='12:29 AM', clock=''), dict(kind='wide', picture='The hero at the ramp with the yellow wedge', say='x', place='deck', cast=[]),
                 dict(kind='title', card='JOB #3', clock='9:10 PM'), dict(kind='detail', picture='The wedge close up', say='y', place='deck', cast=[])]
        return dict(dict(shots=shots, places=[dict(id='deck', look='A wet steel car deck.')], cast=[], chapters=[dict(label='9:10 PM')],
                         premise='A ferry ramp jams at midnight.', props=[dict(name='yellow wedge', look='a yellow rubber chock with a handhold')],
                         series=dict(channel='The Night Fixer')), **kw)

    def test_the_light_follows_the_story_clock(self):
        p = self.plan()
        self.assertEqual(st.clock_of(p, p['shots'][1]), '12:29 AM')
        self.assertEqual(st.clock_of(p, p['shots'][3]), '9:10 PM')
        self.assertIn('deep night', st.light_of(p, p['shots'][1]))
        self.assertIn('daytime', st.light_of(dict(p, shots=[dict(kind='title', card='2:00 PM'), p['shots'][1]]), p['shots'][1]))

    def test_an_unknown_time_on_the_night_channel_is_night(self):
        p = self.plan(shots=[dict(kind='wide', picture='a', say='b', place='deck', cast=[])], chapters=[], cold_open_clock='')
        self.assertIn('deep night', st.light_of(p, p['shots'][0]))
        self.assertEqual(st.light_of(dict(p, series=dict(channel='Sunny Days')), p['shots'][0]), '')

    def test_picture_prompt_has_setting_props_light_and_no_rosa(self):
        p = self.plan()
        text = st.picture_prompt(dict(style='Flat.', hero='Cal'), p, p['shots'][3], 0)
        for part in ('THE SETTING', 'ferry ramp', 'yellow rubber chock', 'deep night', 'Rosa is never drawn'):
            self.assertIn(part, text)

    def test_captions_never_leave_a_lonely_word(self):
        words = 'Cal kneels behind the steel guard and presses one ear to the cold blue steel, listening for the chalk.'.split()
        pieces = st.caption_pieces(words)
        self.assertEqual([w for a, b in pieces for w in words[a:b]], words)
        self.assertTrue(all(b - a >= 3 for a, b in pieces))
        self.assertTrue(all(b - a <= 7 and len(' '.join(words[a:b])) <= 40 for a, b in pieces))
        self.assertEqual(st.caption_pieces(['Go.']), [(0, 1)])

    def test_alignment_reads_digits_as_the_voice_says_them(self):
        self.assertEqual(ar.match('nine fifty-six PM.', heard('9.56 p.m.'))[1], 1.)
        self.assertEqual(ar.match('Cal has three minutes forty seconds left.', heard('Cal has 3 minutes 40 seconds left.'))[1], 1.)
        self.assertEqual(ar.match('hang seventy-four metres above', heard('hang 74 meters above'))[1], 1.)
        words, cov = ar.match('one two three four', heard('one two'))
        self.assertEqual(cov, .5)
        self.assertEqual([w['w'] for w in words], ['one', 'two', 'three', 'four'])


class Relight(unittest.TestCase):
    def test_daylight_pictures_of_a_night_story_are_removed_with_their_edits(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        shots = [dict(kind='title', card='12:10 AM'), dict(kind='wide', say='a'), dict(kind='close', say='b', same=True),
                 dict(kind='medium', say='c'), dict(kind='diagram', say='d')]
        for i in range(1, 5):
            (folder / f'{i:03d}.png').write_bytes(b'x')
        plan = dict(shots=shots, chapters=[], series=dict(channel='The Night Fixer'))
        day = lambda s, paths: {str(p): dict(day=p.name in ('001.png', '004.png')) for p in paths}
        with mock.patch.object(st, 'daylight', side_effect=day):
            self.assertEqual(st.relight(None, plan, folder, [1, 2, 3, 4]), [1])
            self.assertFalse((folder / '002.png').exists())      # the edit of a removed picture goes with it
            self.assertTrue((folder / '003.png').exists() and (folder / '004.png').exists())   # diagrams are not judged
            for _ in range(3):
                (folder / '001.png').write_bytes(b'x')
                st.relight(None, plan, folder, [1])
        self.assertTrue((folder / '001.png').exists())           # after two redraws it is kept
        self.assertEqual(plan['relit']['1'], 2)


if __name__ == '__main__':
    unittest.main()

"""Képtörténet stúdió: own project app, outline/shot cleaning, day cards, the job chain, waiting instead of failing,
parallel-safe ChatGPT pictures, and the render's ffmpeg commands."""
import json
import time
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import project_apps
import still_studio as st
from studio import Studio

FFMPEG = Path.home() / 'Library/Application Support/Orbit/media-runtime/bin/ffmpeg'

OUTLINE = dict(title='Twelve People Are Trapped in an Elevator at 3 AM. Cal Has 40 Minutes.', premise='A wedding party is stuck.',
               problem='The car is jammed between floors 31 and 32.', deadline='4:10 AM, when the backup battery dies',
               stakes='twelve wedding guests', why_not_obvious='the doors are interlocked', cold_open='The car drops ten centimetres.',
               cold_open_clock='3:58 a.m.', solution='He winches the car by hand with the brake released in steps.', ending='They walk out.',
               question='Would you have opened the hatch? Tell me below.', rule='Rule four: never trust a sound you cannot explain.',
               places=[dict(id='Machine Room', look='roof machine room'), dict(id='shaft', look='dark concrete shaft')],
               cast=[dict(name='Ina', look='red dress, grey bun', trait='calm'), dict(name='Rosa', look='voice'), dict(name='Bo', look='green suit'), dict(name='Extra', look='x')],
               chapters=[dict(clock='3:12 AM', title='The call', goal='Find the car', steps=[dict(do='He reads the panel', result='Fault 41')], fact='Elevators have a governor.', outcome='found', weight=1),
                         dict(clock='3:25 a.m.', title='The brake', goal='Release', steps=[dict(do='He lifts the lever', result='nothing')], outcome='fails', weight=1),
                         dict(clock='3:58 AM', title='The winch', goal='Move it', steps=[dict(do='He turns the wheel', result='it moves')], outcome='works', weight=2)],
               thumbnail='trapped at 3 am', tags=['elevator', 'rescue'])


def shots(n, place='machine_room', **extra):
    return dict(shots=[dict(say=f'You climb step number {i} of the tower and listen.', picture='The hero climbs the spiral stairs, worried.',
                            framing='medium', place=place, **extra) for i in range(n)])


class StillStudio(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        real = patch.object(st, 'real_voices', return_value={})      # the Mac's own downloaded voices stay out of the tests
        real.start()
        self.addCleanup(real.stop)
        self.s = Studio(Path(self.temp.name))
        self.pid = st.ensure(self.s)

    def tearDown(self):
        self.s.db.close()
        self.temp.cleanup()

    def op(self, name, **args):
        return project_apps.dispatch(self.s, self.pid, name, args)['result']

    def test_project_and_app(self):
        self.assertEqual(st.ensure(self.s), self.pid)
        app = project_apps.describe(self.s, self.pid)
        self.assertEqual(app['app'], 'still')
        self.assertEqual([p['id'] for p in app['pages']], ['start', 'episodes', 'hero', 'settings'])
        snap = self.op('still_snapshot')
        self.assertEqual(snap['episodes'], [])
        self.assertEqual(snap['settings']['minutes'], 10)

    def test_settings_are_clamped(self):
        got = self.op('still_save', patch=dict(minutes=99, parallel=9, cast=-3, narrator='nobody', speed=3))['settings']
        self.assertEqual((got['minutes'], got['parallel'], got['cast'], got['narrator'], got['speed']), (40, 4, 0, 'am_michael', 1.15))

    def test_outline_is_cleaned(self):
        o = st.clean_outline(OUTLINE, st.settings(self.s, self.pid), 12)
        self.assertEqual([p['id'] for p in o['places']], ['machine_room', 'shaft'])
        self.assertEqual([c['name'] for c in o['cast']], ['Ina', 'Bo'])        # cast limit 2, Rosa is only heard
        self.assertEqual([c['label'] for c in o['chapters']], ['3:12 AM', '3:25 AM', '3:58 AM'])
        self.assertEqual(o['cold_open_clock'], '3:58 AM')
        self.assertEqual(o['words'], int(12 * 60 * st.WPS))
        self.assertEqual(o['thumbnail'], 'TRAPPED AT 3 AM')
        with self.assertRaises(ValueError):
            st.clean_outline(dict(OUTLINE, chapters=[]), st.settings(self.s, self.pid), 12)

    def test_day_cards_are_spoken(self):
        self.assertEqual(st.card_shot(dict(label='JOB #12', clock='3:12 AM'), 0)['say'], 'Job number twelve, three twelve AM.')
        self.assertEqual(st.card_shot(dict(label='11:40 PM', clock=''), 1)['say'], 'eleven forty PM.')
        card = st.card_shot(dict(label='Day 500', clock='5:40 AM'), 3)
        self.assertEqual(card['card'], 'DAY 500')
        self.assertEqual(card['say'], 'Day five hundred, five forty AM.')
        self.assertEqual(st.card_shot(dict(label='Day 3', clock='6:10 a.m.'), 0)['say'], 'Day three, six ten a.m.')
        self.assertEqual(st.number_words(1000), 'one thousand')

    def test_same_picture_never_twice_and_only_in_one_place(self):
        plan = st.clean_outline(OUTLINE, st.settings(self.s, self.pid), 12)
        raw = [dict(say='You open the door and look.', picture='The hero opens a heavy door.', framing='wide', place='machine_room', same_picture=True),
               dict(say='Your mouth falls open slowly.', picture='same', framing='close', place='machine_room', same_picture=True, change='shocked face'),
               dict(say='And again it happens to you.', picture='same again here', framing='close', place='machine_room', same_picture=True),
               dict(say='Out on the rocks the foam.', picture='Rocks and foam at night.', framing='wide', place='shaft', same_picture=True)]
        got = st.clean_shots(raw, plan, 0)
        self.assertEqual([x['same'] for x in got], [False, True, False, False])
        self.assertEqual(got[1]['change'], 'shocked face')

    def fake_writer(self, instruction, data, schema, cfg):
        if schema is st.EDIT_SCHEMA:
            self.edited = data['script']
            return dict(edits=[dict(index=3, say='The panel shows fault forty-one: the safety brake has gripped the rails.')],
                        inserts=[dict(after=3, say='A safety brake is a steel clamp that grabs the rails when the car goes too fast.',
                                      picture='Close-up of a steel safety brake clamp gripping a rail.', framing='detail')], notes=['ok'])
        return OUTLINE if schema is st.OUTLINE_SCHEMA else shots(max(4, data['shots']))

    def test_the_chain_writes_and_cards_every_chapter(self):
        r = self.op('still_start', topic='a lighthouse', minutes=4)
        run = r['run']
        with self.assertRaises(ValueError):
            self.op('still_start')       # one episode at a time
        with patch.object(st, 'ask', side_effect=lambda s, job, i, d, sch, cfg, **k: self.fake_writer(i, d, sch, cfg)):
            for step in ('outline', 'script'):
                job = self.s.claim((st.JOB,))
                self.assertEqual(json.loads(job['payload'])['step'], step)
                st.run_job(self.s, job)
                self.s.db.execute("UPDATE jobs SET status='done' WHERE id=?", (job['id'],))
                self.s.db.commit()
        plan = st.plan_of(self.s, self.pid, run)
        self.assertEqual(plan['status'], 'images')
        self.assertEqual(plan['topic'], 'a lighthouse')
        self.assertEqual(plan['words'], int(4 * 60 * st.WPS))         # the episode's own length, not the setting's
        cards = [x for x in plan['shots'] if x['kind'] == 'title']
        self.assertEqual([c['card'] for c in cards], ['3:58 AM', 'JOB #1', '3:25 AM', '3:58 AM'])      # cold open, job card, one per chapter
        self.assertEqual(cards[1]['clock'], '3:12 AM')
        self.assertEqual(plan['job_number'], 1)
        self.assertEqual(st.settings(self.s, self.pid)['job_number'], 1)
        self.assertEqual(plan['editor']['inserted'], 1)
        self.assertTrue(any('steel clamp' in x['say'] for x in plan['shots']))
        self.assertTrue(all(x['kind'] != 'title' or 'card' in x for x in plan['shots']))
        self.assertEqual(st.settings(self.s, self.pid)['topic'], '')
        snap = self.op('still_snapshot', run=run)
        self.assertEqual(snap['detail']['total'], len(plan['shots']))

    def test_no_writer_waits_instead_of_failing(self):
        run = self.op('still_start')['run']
        job = self.s.claim((st.JOB,))
        with patch.object(st, 'ask', side_effect=st.Later('nincs író')):
            msg = st.run_job(self.s, job)
        self.assertIn('Később', msg)
        waiting = self.s.rows(f"SELECT payload FROM jobs WHERE kind='{st.JOB}' AND status='queued'")
        self.assertEqual(len(waiting), 1)
        self.assertGreater(json.loads(waiting[0]['payload'])['retry_at'], 0)
        self.assertIsNone(self.s.claim((st.JOB,)))            # not before its time
        self.assertEqual(st.plan_of(self.s, self.pid, run)['status'], 'outline')

    def test_pictures_are_drawn_with_the_sheet_and_same_shots_edit_the_previous(self):
        run = self.op('still_start')['run']
        plan = st.plan_of(self.s, self.pid, run)
        plan.update(st.clean_outline(OUTLINE, st.settings(self.s, self.pid), 12), run=run, project=self.pid)
        plan['shots'] = [st.card_shot(plan['chapters'][0], 0)] + st.clean_shots(
            [dict(say='You look at the lamp now.', picture='The hero and Ina look at the dark lamp.', framing='wide', place='machine_room', cast=['Ina']),
             dict(say='Your face goes white fast.', picture='same', framing='close', place='machine_room', same_picture=True, change='pale face')], plan, 0)
        st.save_plan(self.s, self.pid, run, plan)
        calls = []
        src = Path(self.temp.name) / 'p.png'
        src.write_bytes(b'png')

        def image(prompt, references=(), **k):
            calls.append((prompt, [Path(r).name for r in references]))
            return str(src)
        job = self.s.claim((st.JOB,))
        with patch('codex_help.image', side_effect=image):
            self.assertTrue(st.draw_chunk(self.s, job, st.settings(self.s, self.pid), plan, run))
        names = [c[1] for c in calls]
        self.assertEqual(names[0], [])                                 # the hero sheet
        self.assertEqual(names[1], ['hero-sheet.png'])                 # Ina's sheet in the hero's style
        self.assertEqual(names[2], ['hero-sheet.png', 'cast-ina.png'])
        self.assertEqual(names[3], ['001.png'])                         # the same picture, edited
        self.assertIn('pale face', calls[3][0])
        self.assertIn('red dress', calls[2][0])

    def test_a_plan_limit_never_replaces_a_picture(self):
        run = self.op('still_start')['run']
        plan = st.plan_of(self.s, self.pid, run)
        plan.update(st.clean_outline(OUTLINE, st.settings(self.s, self.pid), 12), run=run, project=self.pid)
        plan['cast'] = []
        plan['shots'] = st.clean_shots([dict(say='You look at the lamp now.', picture='The hero looks at the dark lamp.', framing='wide', place='machine_room'),
                                        dict(say='The cable hums in the cold.', picture='A steel cable in the dark shaft.', framing='detail', place='shaft')], plan, 0)
        st.hero_sheet(self.s, self.pid).write_bytes(b'png')
        job = self.s.claim((st.JOB,))
        src = Path(self.temp.name) / 'p.png'
        src.write_bytes(b'png')
        calls = []

        def image(prompt, references=(), **k):
            calls.append(1)
            if len(calls) == 1:
                return str(src)
            raise ValueError("a ChatGPT nem készített képet: You've hit your usage limit. try again at 2:22 AM.")
        with patch.object(st, 'sheet_current', return_value=True):
            for _ in range(4):
                with patch('codex_help.image', side_effect=image), self.assertRaises(st.Later):
                    st.draw_chunk(self.s, job, st.settings(self.s, self.pid), plan, run)
        self.assertFalse(any(x.get('reused') for x in plan['shots']))
        self.assertEqual(plan['picture_failures'], {})

    def test_failing_pictures_are_replaced_after_three_tries(self):
        plan = dict(shots=[dict(kind='wide'), dict(kind='close')])
        folder = Path(self.temp.name) / 'imgs'
        folder.mkdir()
        (folder / '000.png').write_bytes(b'a')
        st.reuse_picture(plan, folder, 1, 'no')
        self.assertEqual((folder / '001.png').read_bytes(), b'a')
        self.assertEqual(plan['shots'][1]['reused'], 'no')

    def test_camera_continues_on_a_same_picture(self):
        plan = dict(run='r', title='t', shots=[dict(kind='title'), dict(kind='wide'), dict(kind='close', same=True), dict(kind='medium')])
        st.camera(plan)
        self.assertEqual(plan['shots'][2]['move']['z0'], plan['shots'][1]['move']['z1'])
        self.assertEqual(plan['shots'][2]['move']['x0'], plan['shots'][1]['move']['x1'])

    def test_publish_text_has_chapters_and_disclaimer(self):
        plan = st.clean_outline(OUTLINE, st.settings(self.s, self.pid), 12)
        plan['shots'] = [dict(st.card_shot(plan['chapters'][-1], -1), start=0), dict(st.card_shot(plan['chapters'][1], 1), start=40.0),
                         dict(st.card_shot(plan['chapters'][2], 2), start=125.0)]
        t = st.publish_text(plan)
        self.assertIn('0:40 3:25 AM: The brake', t['description'])
        self.assertIn('2:05 3:58 AM: The winch', t['description'])
        self.assertTrue(t['description'].splitlines()[3].startswith('0:00'))
        self.assertIn('fictional', t['description'])

    @unittest.skipUnless(FFMPEG.is_file(), 'media runtime missing')
    def test_card_and_still_clips_render(self):
        d = Path(self.temp.name)
        subprocess.run([str(FFMPEG), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=800x450:d=1', '-frames:v', '1', str(d / 'a.png')], check=True)
        subprocess.run(st.clip_cmd(str(FFMPEG), None, d / 'c.mp4', 1.0, None, card='DAY 9', clock='6:10 AM'), check=True, capture_output=True)
        subprocess.run(st.clip_cmd(str(FFMPEG), d / 'a.png', d / 'i.mp4', 1.0, dict(z0=1.02, z1=1.1, x0=.3, x1=.7, y0=.5, y1=.5)), check=True, capture_output=True)
        for f in ('c.mp4', 'i.mp4'):
            err = subprocess.run([str(FFMPEG), '-i', str(d / f)], capture_output=True, text=True).stderr
            self.assertIn('1920x1080', err)

    @unittest.skipUnless(FFMPEG.is_file(), 'media runtime missing')
    def test_the_camera_does_not_shake(self):
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest('cv2 only in the media runtime')
        d = Path(self.temp.name)
        rng = np.random.default_rng(1)       # a picture without repeating patterns, so the measured motion is unambiguous
        cv2.imwrite(str(d / 'a.png'), cv2.GaussianBlur((rng.random((900, 1600, 3)) * 255).astype(np.uint8), (0, 0), 3))
        spec = d / 'r.json'
        spec.write_text(json.dumps(dict(ffmpeg=str(FFMPEG), width=1920, height=1080, fps=30,
                                        clips=[dict(src=str(d / 'a.png'), out=str(d / 'o.mp4'), seconds=2, move=dict(z0=1.02, z1=1.11, x0=.5, x1=.5, y0=.5, y1=.5))])))
        import still_render
        still_render.main(spec)
        subprocess.run(st.clip_cmd(str(FFMPEG), d / 'a.png', d / 'old.mp4', 2, dict(z0=1.02, z1=1.11, x0=.5, x1=.5, y0=.5, y1=.5)), check=True, capture_output=True)

        def jerk(path):
            cap, prev, moves = cv2.VideoCapture(str(path)), None, []
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)[100:400, 100:600]
                if prev is not None:
                    moves.append(cv2.phaseCorrelate(prev, g)[0])
                prev = g
            return len(moves), float(np.abs(np.diff(np.array(moves), axis=0)).mean())
        n, new = jerk(d / 'o.mp4')
        _, old = jerk(d / 'old.mp4')
        self.assertEqual(n, 59)
        self.assertLess(new, old / 5)        # 30 Nov: zoompan shook by ~1 px a frame, the warp by ~0.01

    def test_old_default_hero_becomes_the_channel_hero(self):
        (st.home(self.s, self.pid) / 'settings.json').write_text(json.dumps(dict(hero=st.OLD_HERO)))
        self.assertTrue(st.settings(self.s, self.pid)['hero'].startswith('Cal,'))
        got = self.op('still_save', patch=dict(series=dict(channel='X', bogus=1)))['settings']
        self.assertEqual(got['series'], dict(channel='X'))
        self.assertEqual(st.series_of(got)['hero_name'], 'Cal')
        f, r = st.format_rules(got)
        self.assertIn('third person about Cal', f)

    def test_speakers_get_their_own_voices_and_radio(self):
        plan = st.clean_outline(dict(OUTLINE, cast=[dict(name='Ina', look='red dress', voice='female'), dict(name='Bo', look='green suit', voice='male')]),
                                st.settings(self.s, self.pid), 12)
        plan['series'] = st.SERIES
        raw = [dict(say='Rosa’s voice crackles on his chest.', picture='The radio on his chest glows.', framing='detail'),
               dict(say='"Cal, you have forty minutes."', picture='The radio on his chest.', framing='detail', speaker='rosa'),
               dict(say='Nothing.', picture='Ina shrugs in the elevator.', framing='close', speaker='Ina'),
               dict(say='Who is Zed?', picture='A stranger at the door.', framing='close', speaker='Zed')]
        got = st.clean_shots(raw, plan, 0)
        self.assertEqual([x.get('speaker') for x in got], [None, 'Rosa', 'Ina', None])
        self.assertTrue(got[1]['radio'] and not got[2]['radio'])
        self.assertEqual(got[1]['say'], 'Cal, you have forty minutes.')
        v = st.voices_for(plan, st.settings(self.s, self.pid))
        self.assertEqual(v['Rosa'], 'af_heart')
        self.assertIn(v['Ina'], st.FEMALE)
        self.assertNotIn('am_michael', v.values())
        self.assertEqual(len(set(v.values())), len(v))

    def test_each_voice_is_spoken_separately_in_shot_order(self):
        import stickman_studio
        plan = dict(series=st.SERIES, cast=[], shots=[dict(say='One two three.'), dict(say='Hi there.', speaker='Cal'), dict(say='Four five six.'),
                                                     dict(say='Copy that.', speaker='Rosa', radio=True)])
        calls = []

        def narrate(s, job, run, sub, cfg):
            calls.append((run, cfg['narrator'], [x['say'] for x in sub['shots']]))
            return [dict(text=x['say'], out=f'/tmp/{cfg["narrator"]}-{k}.wav') for k, x in enumerate(sub['shots'])], [1.0] * len(sub['shots']), 'Kokoro'
        job = dict(id='j', project=self.pid)
        with patch.object(stickman_studio, 'narrate', side_effect=narrate), patch.object(st, 'radio', side_effect=lambda s, l, sec: (dict(l, out=l['out'] + '-radio'), sec)):
            lines, seconds, engine = st.speak(self.s, job, 'r1', plan, st.settings(self.s, self.pid))
        self.assertEqual([c[1] for c in calls], ['am_michael', 'am_adam', 'af_heart'])
        self.assertEqual(calls[0][0], 'r1')
        self.assertEqual(calls[1][0], 'r1-am_adam')
        self.assertEqual([l['text'] for l in lines], ['One two three.', 'Hi there.', 'Four five six.', 'Copy that.'])
        self.assertTrue(lines[3]['out'].endswith('-radio'))

    def test_captions_follow_the_words(self):
        plan = dict(shots=[dict(kind='title', say='Job one.', start=0, end=1.5),
                           dict(kind='wide', say='Cal opens the hatch, and the cold air rushes out of the dark shaft below him.', start=1.5, end=7),
                           dict(kind='close', say='Copy that.', speaker='Rosa', radio=True, start=7, end=8.5)])
        words = 'Cal opens the hatch, and the cold air rushes out of the dark shaft below him.'.split()
        plan['word_times'] = [dict(w=w, s=1.6 + k * .3, e=1.85 + k * .3) for k, w in enumerate(words)] + [dict(w='Copy', s=7.1, e=7.4), dict(w='that.', s=7.4, e=7.8)]
        c = st.caption_lines(plan)
        self.assertEqual(c[0]['text'], 'Cal opens the hatch,')
        self.assertTrue(all(len(x['text'].split()) <= 7 for x in c))
        self.assertEqual(c[-1]['speaker'], 'Rosa')
        self.assertTrue(all(a['end'] <= b['start'] for a, b in zip(c, c[1:])))
        f = Path(self.temp.name) / 'c.ass'
        st.write_ass(plan, f)
        text = f.read_text()
        self.assertIn('Style: Talk', text)
        self.assertIn('{\\i1}Copy that.', text)
        self.assertIn('0:00:01.60', text)

    def test_diagram_shots_have_labels_and_travel(self):
        plan = st.clean_outline(OUTLINE, st.settings(self.s, self.pid), 12)
        got = st.clean_shots([dict(say='The rope reaches only eleven floors of the fifty.', picture='Cutaway of the tower with the rope in the shaft.',
                                   framing='diagram', labels=['50', 'ROPE ENDS', '39'], motion='down', same_picture=True)], plan, 0)
        self.assertEqual(got[0]['kind'], 'diagram')
        self.assertFalse(got[0]['same'])
        prompt = st.picture_prompt(st.settings(self.s, self.pid), plan, got[0], 0)
        self.assertIn('"ROPE ENDS"', prompt)
        self.assertNotIn('no text, no letters', prompt)
        p2 = dict(run='r', title='t', shots=got)
        st.camera(p2)
        self.assertLess(got[0]['move']['y0'], got[0]['move']['y1'])        # the camera goes down the shaft

    def test_a_stopped_step_starts_nothing_new(self):
        run = self.op('still_start')['run']
        job = self.s.claim((st.JOB,))
        self.op('still_cancel')
        with patch.object(st, 'ask', side_effect=lambda s, job, i, d, sch, cfg, **k: self.fake_writer(i, d, sch, cfg)):
            st.run_job(self.s, job)
        self.assertIsNone(st.busy(self.s, self.pid))
        self.assertEqual(st.plan_of(self.s, self.pid, run)['failed_step'], 'script')

    def test_real_voices_speak_through_their_reference(self):
        import stickman_studio
        ref = Path(self.temp.name) / 'lt_260.wav'
        ref.write_bytes(b'RIFF')
        real = {'lt_260': dict(gender='male', pitch=119, wps=2.4, ref=str(ref)), 'lt_121': dict(gender='female', pitch=169, wps=2.8, ref=str(ref))}
        plan = dict(series=st.SERIES, cast=[dict(name='Ina', voice='female')], shots=[dict(say='One two three.'), dict(say='Hi.', speaker='Ina')])
        seen = []

        def narrate(s, job, run, sub, cfg):
            folder = self.s.safe_path(self.pid, f'runs/{run}/stickman/voice')
            seen.append((cfg['narrator'], (folder / 'narrator.wav').is_file()))
            return [dict(text=x['say'], out='/tmp/x.wav') for x in sub['shots']], [1.0] * len(sub['shots']), 'Chatterbox Turbo'
        with patch.object(st, 'real_voices', return_value=real), patch.object(stickman_studio, 'narrate', side_effect=narrate):
            cfg = st.settings(self.s, self.pid)
            self.assertEqual(cfg['narrator'], 'lt_260')
            st.speak(self.s, dict(id='j', project=self.pid), 'r2', plan, cfg)
        self.assertEqual(seen, [('lt_260', True), ('lt_121', True)])
        self.assertEqual(plan['voices']['Ina'], 'lt_121')

    def test_plan_limit_waits_until_the_given_time(self):
        now = time.mktime((2026, 12, 1, 0, 57, 0, 0, 0, -1))
        at = st.resume_at('You have hit your usage limit ... or try again at 2:22 AM.', now)
        self.assertEqual(time.strftime('%H:%M', time.localtime(at)), '02:24')
        self.assertEqual(time.strftime('%d %H:%M', time.localtime(st.resume_at('try again at 11:05 PM', time.mktime((2026, 12, 1, 23, 30, 0, 0, 0, -1))))), '02 23:07')
        self.assertIsNone(st.resume_at('no idea'))

    def test_restart_requeues_a_running_step(self):
        self.op('still_start')
        job = self.s.claim((st.JOB,))
        from assistant_resilience import recover_interrupted
        recover_interrupted(self.s)
        self.assertEqual(self.s.db.execute('SELECT status FROM jobs WHERE id=?', (job['id'],)).fetchone()[0], 'queued')

    def test_line_entry_in_autonomy(self):
        import autonomy
        self.op('still_save', patch=dict(line=dict(on=True)))
        ids = [e['id'] for e in autonomy.entries(self.s)]
        self.assertIn('still:' + self.pid, ids)
        autonomy.toggle(self.s, 'still:' + self.pid, False)
        self.assertFalse(st.settings(self.s, self.pid)['line']['on'])


class CodexImageThread(unittest.TestCase):
    def test_picture_is_taken_from_its_own_thread_folder(self):
        import codex_help
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        store = home / '.codex/generated_images'
        (store / 'other').mkdir(parents=True)

        def run(cmd, **k):
            (store / 'T1').mkdir(parents=True, exist_ok=True)
            (store / 'T1' / 'mine.png').write_bytes(b'1')
            (store / 'other' / 'theirs.png').write_bytes(b'2')       # a parallel call's picture, written later
            import os
            os.utime(store / 'other' / 'theirs.png', (9e9, 9e9))
            return subprocess.CompletedProcess(cmd, 0, stdout='{"type":"thread.started","thread_id":"T1"}\n{"type":"turn.completed","usage":{}}\n', stderr='')
        with patch.object(codex_help, 'binary', return_value='/bin/true'), patch('pathlib.Path.home', return_value=home), \
                patch.object(codex_help, '_workdir', return_value=Path(tempfile.gettempdir())), patch('subprocess.run', side_effect=run):
            got = codex_help.image('x')
        self.assertTrue(got.endswith('T1/mine.png'))


if __name__ == '__main__':
    unittest.main()

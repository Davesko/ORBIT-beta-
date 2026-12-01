"""The writer's outline is mended, not thrown away (24 Nov: the first two 8-minute episodes of the production line died
after four whole rewrites, each for one small flaw)."""
import contextlib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import stickman_studio as st

STEPS = lambda w: [dict(do=f'You drag the {w} hose to the door.', result='Water sprays out.'),
                   dict(do=f'You tie the {w} rope to the rail.', result='The rail holds.'),
                   dict(do=f'You push the {w} cart against the glass.', result='The glass stops shaking.')]


def outline(chapters=7, places=5):
    names = ['water', 'cold', 'signal', 'food', 'doors', 'roof', 'light'][:chapters]
    return dict(title='You Are Locked In A Mall For 30 Days', hook='The doors click shut. You are alone in the mall.',
                mission='You have 30 days to survive in this mall.', question='Can you last thirty days?',
                premise='You are locked in a shopping mall. Nobody can come in.', goal='Last 30 days.',
                low_point='Day 24. The last jug is empty.', resolution='On day 30 the radio code opens the doors and you walk out into the sun.',
                ending='The doors slide open, just like on day one.',
                places=[dict(id=f'place{k}', name=f'Place {k}', look='A wide empty hall with benches and tall windows.') for k in range(places)],
                chapters=[dict(title=f'The {n}', summary=f'The {n} runs out.', solution=f'You use the {n} hose and the rope to fix it.', place='place0', steps=STEPS(n))
                          for n in names],
                conditions=[dict(problem='the doors are locked', handled_by='the radio code opens the doors')])


def sections():
    return st.sections_for('long', 480)


def fake_session():
    return SimpleNamespace(root=Path('/tmp'), job_stage=lambda *a, **k: None, cancelled=lambda j: False)


class Tidy(unittest.TestCase):
    def test_habits_of_the_model_are_mended_by_code(self):
        self.assertEqual(st.tidy_step('1. Roll six carts to the glass.')['do'], 'You roll six carts to the glass.')
        self.assertEqual(st.tidy_step(dict(do='Then you tie the rope.', result='It holds.'))['do'], 'You tie the rope.')
        self.assertEqual(st.tidy_step(dict(do='I pull the lever.', result=''))['do'], 'You pull the lever.')
        self.assertEqual(st.tidy_step(dict(do='Using the hose, you spray the fire.', result=''))['do'], 'You spray the fire.')
        self.assertIsNone(st.tidy_step(dict(do='The water rises fast.', result='')))
        self.assertIsNone(st.tidy_step(dict(do='Water rises.', result='')))

    def test_a_draft_with_unprefixed_steps_needs_no_model(self):
        o = outline()
        o['chapters'][3]['steps'] = [dict(do=x['do'][4:].capitalize(), result=x['result']) for x in STEPS('food')]
        self.assertIn('needs its solution', st.outline_problem(o, sections()))
        with patch.object(st, 'ask', side_effect=AssertionError('no model call')):
            fixed, problem = st.repair_outline(fake_session(), dict(id='j'), o, sections(), 'long')
        self.assertEqual(problem, '')


class ModelRepairs(unittest.TestCase):
    def run_repair(self, o, replies):
        calls = []
        def fake(s, job, instruction, data, schema, **kw):
            calls.append(data)
            return replies.pop(0)
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', side_effect=fake):
            out = st.repair_outline(fake_session(), dict(id='j'), o, sections(), 'long')
        return out, calls

    def test_only_the_broken_chapter_is_rewritten(self):
        o = outline()
        o['chapters'][5]['steps'] = [dict(do='The roof leaks.', result='')]
        (fixed, problem), calls = self.run_repair(o, [dict(solution='You stretch the tarp over the hole and weigh it with bricks.', steps=STEPS('tarp'))])
        self.assertEqual(problem, '')
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]['chapter']['title'], 'The roof')
        self.assertIn('tarp', fixed['chapters'][5]['steps'][0]['do'])
        self.assertEqual(fixed['chapters'][0]['steps'], STEPS('water'))              # the rest is untouched

    def test_missing_places_are_added_and_used(self):
        o = outline(places=3)
        (fixed, problem), calls = self.run_repair(o, [dict(places=[dict(id='roof top', name='Roof', look='A flat gravel roof with vents and a ladder.', chapter=5),
                                                                   dict(id='loading dock', name='Dock', look='A concrete loading dock with a rolling shutter.', chapter=4)])])
        self.assertEqual(problem, '')
        self.assertEqual(calls[0]['how_many'], 2)
        self.assertEqual(fixed['chapters'][5]['place'], 'roof_top')
        self.assertEqual(len(fixed['places']), 5)

    def test_a_useless_answer_leaves_the_problem_for_a_rewrite(self):
        o = outline(places=3)
        (fixed, problem), calls = self.run_repair(o, [dict(places=[])])
        self.assertIn('at least 5 different places', problem)


class EngineerOpen(unittest.TestCase):
    def test_the_unfixed_objection_names_its_chapter(self):
        out = st.clean_outline(outline(), 'long', sections())
        replies = [dict(chapters=[dict(index=2, problem='A radio cannot run on a lemon.')])]
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', side_effect=lambda *a, **k: replies.pop(0)), \
             patch.object(st, 'fingerprint', return_value='v'):
            st.engineer_review(fake_session(), dict(id='j'), out)
        self.assertEqual(out['engineering']['status'], 'needs_revision')
        self.assertEqual(out['engineering']['open'], [dict(index=2, problem='A radio cannot run on a lemon.')])

    def test_a_re_read_checks_only_the_fixed_chapters(self):
        # 25 Nov 08:00: every re-read of the whole outline found a new nit in a chapter that had passed before
        out = st.clean_outline(outline(), 'long', sections())
        sent = []
        def ask(s, job, instruction, data, schema, **kw):
            sent.append([c['index'] for c in data['chapters']])
            return dict(chapters=[dict(index=0, problem='Nit in a passed chapter.')])
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', side_effect=ask), \
             patch.object(st, 'fingerprint', return_value='v'):
            st.engineer_review(fake_session(), dict(id='j'), out, rounds=1, only={2, 4})
        self.assertEqual(sent, [[2, 4]])
        self.assertEqual(out['engineering']['status'], 'verified')       # an objection outside the re-read does not count


class EngineerObjections(unittest.TestCase):
    def test_an_objection_rewrites_only_its_chapters_until_it_holds(self):
        # 25 Nov (owner: [request]): the engineer objected four times, the outline was thrown away four times and the
        # whole job failed and started from zero; now only the flagged chapters are rewritten, round after round
        import inference_gate
        reviews = [dict(status='needs_revision', open=[dict(index=i, problem='A vest does not glow.')]) for i in (2, 3, 2, 3)] + [dict(status='verified')]
        seen, fixes, writes = list(reviews), [], []
        def review(s, job, out, rounds=2, owner_topic='', only=None):
            out['engineering'] = dict(seen.pop(0), version=st.fingerprint(out))
            return out
        def ask(s, job, instruction, data, schema, **kw):
            writes.append(1)
            return outline()
        cfg = dict(main=dict(name='Kip', about='x'), support=dict(name='Mara', about='y'))
        with patch.object(st, 'ask', ask), patch.object(st, 'engineer_review', review), patch.object(st, 'sync_story', lambda *a, **k: None), \
                patch.object(st, 'fix_chapter', lambda s, job, o, i, reason: fixes.append(i) or True), patch.object(st, 'overused', lambda *a: []), \
                patch.object(st, 'recent', lambda *a: []), patch.object(inference_gate, 'lease', lambda root: contextlib.nullcontext()):
            out = st.write_outline(fake_session(), dict(id='j', project='p'), cfg, 'A story', 'long', 480)
        self.assertEqual(out['engineering']['status'], 'verified')
        self.assertEqual(len(writes), 1)                  # the outline was written once, never again
        self.assertEqual(fixes, [2, 3, 2, 3])

    def test_the_same_chapter_refused_three_times_means_a_new_premise(self):
        # 25 Nov 05:27: "one person cannot move a 100-year-old oak" six rounds in a row; the premise was too big, no chapter
        # rewrite could mend it, and the time ran out (a smaller trouble for that chapter could not be found either)
        import inference_gate
        reviews = [dict(status='needs_revision', open=[dict(index=4, problem='One person cannot move an oak.')])] * 4 + [dict(status='verified')]
        seen, fixes, writes = list(reviews), [], []
        def review(s, job, out, rounds=2, owner_topic='', only=None):
            out['engineering'] = dict(seen.pop(0), version=st.fingerprint(out))
            return out
        def ask(s, job, instruction, data, schema, **kw):
            writes.append(data.get('validation_error', ''))
            return outline()
        cfg = dict(main=dict(name='Kip', about='x'), support=dict(name='Mara', about='y'))
        with patch.object(st, 'ask', ask), patch.object(st, 'engineer_review', review), patch.object(st, 'sync_story', lambda *a, **k: None), \
                patch.object(st, 'fix_chapter', lambda s, job, o, i, reason: fixes.append(i) or True), patch.object(st, 'overused', lambda *a: []), \
                patch.object(st, 'swap_trouble', lambda *a: False), patch.object(st, 'recent', lambda *a: []), patch.object(inference_gate, 'lease', lambda root: contextlib.nullcontext()):
            out = st.write_outline(fake_session(), dict(id='j', project='p'), cfg, 'A story', 'long', 480)
        self.assertEqual(out['engineering']['status'], 'verified')
        self.assertEqual(fixes, [4, 4, 4])
        self.assertEqual(len(writes), 2)
        self.assertIn('change the premise itself', writes[1])

    def test_a_chapter_refused_three_times_gets_a_smaller_trouble_first(self):
        # 25 Nov 22:37-23:09: four outlines thrown away because one chapter's trouble each was too big for one person
        import inference_gate
        reviews = [dict(status='needs_revision', open=[dict(index=4, problem='One person cannot stop a shutter.')])] * 3 + [dict(status='verified')]
        seen, fixes, writes, swaps = list(reviews), [], [], []
        def review(s, job, out, rounds=2, owner_topic='', only=None):
            out['engineering'] = dict(seen.pop(0), version=st.fingerprint(out))
            return out
        def ask(s, job, instruction, data, schema, **kw):
            writes.append(1)
            return outline()
        def swap(s, job, o, i, said):
            swaps.append((i, len(said)))
            o['chapters'][i]['summary'] = 'A small hatch will not stay shut.'
            return True
        cfg = dict(main=dict(name='Kip', about='x'), support=dict(name='Mara', about='y'))
        with patch.object(st, 'ask', ask), patch.object(st, 'engineer_review', review), patch.object(st, 'sync_story', lambda *a, **k: None), \
                patch.object(st, 'fix_chapter', lambda s, job, o, i, reason: fixes.append(i) or True), patch.object(st, 'overused', lambda *a: []), \
                patch.object(st, 'swap_trouble', swap), \
                patch.object(st, 'recent', lambda *a: []), patch.object(inference_gate, 'lease', lambda root: contextlib.nullcontext()):
            out = st.write_outline(fake_session(), dict(id='j', project='p'), cfg, 'A story', 'long', 480)
        self.assertEqual(out['engineering']['status'], 'verified')
        self.assertEqual(len(writes), 1)                  # the outline was kept
        self.assertEqual(swaps, [(4, 3)])
        self.assertEqual(fixes, [4, 4])

    def test_the_engineers_own_replacement_is_read_again_not_overwritten(self):
        import inference_gate
        reviews = [dict(status='needs_revision', changed=1, open=[dict(index=1, problem='Foil does not seal.')]), dict(status='verified')]
        seen, fixes = list(reviews), []
        def review(s, job, out, rounds=2, owner_topic='', only=None):
            out['engineering'] = dict(seen.pop(0), version=st.fingerprint(out))
            return out
        cfg = dict(main=dict(name='Kip', about='x'), support=dict(name='Mara', about='y'))
        with patch.object(st, 'ask', lambda *a, **k: outline()), patch.object(st, 'engineer_review', review), patch.object(st, 'sync_story', lambda *a, **k: None), \
                patch.object(st, 'fix_chapter', lambda s, job, o, i, reason: fixes.append(i) or True), patch.object(st, 'overused', lambda *a: []), \
                patch.object(st, 'recent', lambda *a: []), patch.object(inference_gate, 'lease', lambda root: contextlib.nullcontext()):
            out = st.write_outline(fake_session(), dict(id='j', project='p'), cfg, 'A story', 'long', 480)
        self.assertEqual(out['engineering']['status'], 'verified')
        self.assertEqual(fixes, [])

    def test_a_looping_draft_costs_one_attempt_not_the_job(self):
        import inference_gate
        replies = [ValueError('A terv túl hosszú lett. Részleges műveletsor nem hajtható végre; kérj kisebb lépéseket.'), outline()]
        def ask(s, job, instruction, data, schema, **kw):
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        def review(s, job, out, rounds=2, owner_topic='', only=None):
            out['engineering'] = dict(status='verified', version=st.fingerprint(out))
            return out
        cfg = dict(main=dict(name='Kip', about='x'), support=dict(name='Mara', about='y'))
        with patch.object(st, 'ask', ask), patch.object(st, 'engineer_review', review), patch.object(st, 'overused', lambda *a: []), \
                patch.object(st, 'recent', lambda *a: []), patch.object(inference_gate, 'lease', lambda root: contextlib.nullcontext()):
            out = st.write_outline(fake_session(), dict(id='j', project='p'), cfg, 'A story', 'long', 480)
        self.assertEqual(out['engineering']['status'], 'verified')
        self.assertEqual(replies, [])


class Labels(unittest.TestCase):
    def test_mixed_chapter_labels_become_one_word(self):
        o = outline()
        for c, label in zip(o['chapters'], ['PROBLEM 1', 'RULE 2', 'DAY 1', 'PROBLEM 4', 'RULE 5', 'PROBLEM 6', 'RULE 7']):
            c['label'] = label
        out = st.clean_outline(o, 'long', sections())
        self.assertEqual([c['label'] for c in out['chapters']], [f'PROBLEM {i}' for i in range(1, 8)])

    def test_a_count_that_does_not_go_up_is_renumbered(self):
        o = outline()
        for c in o['chapters']:
            c['label'] = 'HOUR 1'
        out = st.clean_outline(o, 'long', sections())
        self.assertEqual(out['chapters'][4]['label'], 'PROBLEM 5')

    def test_one_word_labels_are_kept(self):
        o = outline()
        for i, c in enumerate(o['chapters']):
            c['label'] = f'DAY {i * 4 + 1}'
        out = st.clean_outline(o, 'long', sections())
        self.assertEqual(out['chapters'][2]['label'], 'DAY 9')


class TroubleMend(unittest.TestCase):
    def test_an_unhandled_trouble_becomes_its_own_step_when_the_rewrite_misses(self):
        # 25 Nov: "juice stains", "Melting sun", "icy pole" each killed an outline after the chapter rewrite missed them
        o = outline()
        o['conditions'].append(dict(problem='icy pole', handled_by='Wrap the slippery pole with a thick towel'))
        o['chapters'][3]['summary'] = 'The icy pole is too slippery to climb.'
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', return_value={}):
            fixed, problem = st.repair_outline(fake_session(), dict(id='j'), o, sections(), 'long')
        self.assertEqual(problem, '')
        self.assertTrue(any('towel' in x['do'] and x['do'].startswith('You ') for c in fixed['chapters'] for x in c['steps']))

    def test_a_listed_trouble_the_story_never_raises_is_dropped(self):
        o = outline()
        o['conditions'].append(dict(problem='juice stains', handled_by='it'))
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', return_value={}):
            fixed, problem = st.repair_outline(fake_session(), dict(id='j'), o, sections(), 'long')
        self.assertEqual(problem, '')
        self.assertNotIn('juice stains', [c['problem'] for c in fixed['conditions']])


class ResolutionMend(unittest.TestCase):
    def test_a_resolution_about_an_earlier_problem_is_mended_by_code(self):
        o = outline()
        o['chapters'][-1].update(summary='The skylight jams.', solution='You lever the skylight with a crowbar.',
                                 steps=[dict(do='You climb the ladder to the skylight.', result='Dust falls.'),
                                        dict(do='You wedge the crowbar under the frame.', result='The frame creaks.'),
                                        dict(do='You lever the skylight open.', result='Sunlight floods the hall.')])
        o['resolution'] = 'You drag the water hose to the door and the water hose sprays out over the water.'
        self.assertIn('the resolution must finish the LAST problem', st.outline_problem(st.answer_states(st.tidy_steps(o)), sections(), 'long'))
        with patch('inference_gate.lease', return_value=contextlib.nullcontext()), patch.object(st, 'ask', side_effect=AssertionError('no model call')):
            fixed, problem = st.repair_outline(fake_session(), dict(id='j'), o, sections(), 'long')
        self.assertEqual(problem, '')
        self.assertTrue(fixed['resolution'].startswith('You lever the skylight open. Sunlight floods'))


if __name__ == '__main__':
    unittest.main()

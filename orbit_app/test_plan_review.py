"""2 Dec (owner): ChatGPT reviews the draft and may fix every instruction; the Frame step no longer sends it frames."""
import unittest
from pathlib import Path
from unittest import mock

import stickman_studio as st
import studio_ai


class FakeStudio:
    root = Path('/nonexistent-orbit-root')

    def __init__(self):
        self.stages = []

    def job_stage(self, jid, kind, text, **kw):
        self.stages.append(text)


def plan():
    shots = [dict(say='Day one. The Gate.', kind='title', place='gate', hud='DAY 1', actors=[], sound='none', card=dict(type='title', title='The Gate')),
             dict(say='You lift the heavy lock.', kind='wide', place='gate', hud='DAY 1', actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.5)], sound='none'),
             dict(say='You stare at the gate.', kind='medium', place='gate', hud='DAY 1', actors=[dict(who='main', action='think', expression='neutral', prop='none', x=.5)], sound='none'),
             dict(say='The key is in the mud.', kind='close', place='gate', hud='DAY 1', actors=[dict(who='main', action='idle', expression='neutral', prop='none', x=.5)], sound='none'),
             dict(say='You open it.', kind='wide', place='gate', hud='DAY 1', actors=[dict(who='main', action='push', expression='determined', prop='none', x=.4)], sound='door')]
    return dict(title='T', kind='short', seconds=40, places=[dict(id='gate', name='Old Gate'), dict(id='yard', name='Yard')], chapters=[], shots=shots)


class PlanReview(unittest.TestCase):
    def run_review(self, answer):
        s, p = FakeStudio(), plan()
        with mock.patch.object(studio_ai, 'wants', return_value='chatgpt'), \
             mock.patch.object(studio_ai, 'config', return_value=dict(studio_ai.DEFAULTS)), \
             mock.patch.object(studio_ai, 'ask_json', return_value=answer) as ask:
            n = st.plan_review(s, dict(id='j'), p)
        return n, p, ask

    def test_any_instruction_can_change(self):
        n, p, ask = self.run_review(dict(problems=['tétlen figura'], remove=[2], add=[dict(after=3, say='The key shines in the mud.', kind='insert', insert_what='a brass key in mud', label='KEY')],
                                         edits=[dict(index=1, kind='medium', actors=[dict(who='main', action='lift', expression='determined', prop='key', x=.6)], sound='impact'),
                                                dict(index=3, place='yard', say='You kneel. The key is in the mud.', fx='dust_storm'),
                                                dict(index=0, kind='wide')]))
        sent = ask.call_args[0][1]
        self.assertEqual(len(sent['shots']), 5)
        self.assertIn('actions', sent)
        says = [x['say'] for x in p['shots']]
        self.assertNotIn('You stare at the gate.', says)                       # removed
        self.assertEqual(p['shots'][0]['kind'], 'title')                        # chapter title stays
        lifted = p['shots'][1]
        self.assertEqual((lifted['kind'], lifted['actors'][0]['action'], lifted['sound']), ('medium', 'lift', 'impact'))
        self.assertEqual(p['shots'][2]['place'], 'yard')
        self.assertNotIn('fx', p['shots'][2])                                  # unknown effect left out
        ins = p['shots'][3]
        self.assertEqual((ins['kind'], ins['insert_what'], ins['actors']), ('insert', 'a brass key in mud', []))
        self.assertEqual(p['plan_review']['status'], 'done')
        self.assertEqual((p['plan_review']['removed'], p['plan_review']['added']), (1, 1))
        self.assertGreaterEqual(n, 4)

    def test_failure_keeps_draft(self):
        s, p = FakeStudio(), plan()
        before = [dict(x) for x in p['shots']]
        with mock.patch.object(studio_ai, 'wants', return_value='chatgpt'), mock.patch.object(studio_ai, 'failed'), \
             mock.patch.object(studio_ai, 'config', return_value=dict(studio_ai.DEFAULTS)), \
             mock.patch.object(studio_ai, 'ask_json', side_effect=ValueError('limit')):
            self.assertEqual(st.plan_review(s, dict(id='j'), p), 0)
        self.assertEqual(p['shots'], before)
        self.assertEqual(p['plan_review']['status'], 'failed')

    def test_insert_without_thing_becomes_close(self):
        n, p, _ = self.run_review(dict(problems=[], remove=[], add=[], edits=[dict(index=4, kind='insert', insert_what='his hands')]))
        self.assertEqual(p['shots'][4]['kind'], 'close')

    def test_frame_judge_off_by_default(self):
        with mock.patch.object(studio_ai, 'config', return_value=dict(studio_ai.DEFAULTS)), mock.patch.object(studio_ai, 'can_judge', return_value=True):
            self.assertFalse(studio_ai.frame_judge())
        with mock.patch.object(studio_ai, 'config', return_value=dict(studio_ai.DEFAULTS, frame_judge=True)), mock.patch.object(studio_ai, 'can_judge', return_value=True):
            self.assertTrue(studio_ai.frame_judge())


if __name__ == '__main__':
    unittest.main()


class Twists(unittest.TestCase):
    def outline(self):
        ch = lambda i, p, turn='': dict(title=f'C{i}', summary='s' * 20, solution='x' * 20, steps=[], turn=turn, progress=p)
        return dict(title='T', chapters=[ch(0, 'search'), ch(1, 'search'), ch(2, 'race')], twists=[])

    def test_problems_named(self):
        o = self.outline()
        self.assertIn('twists', st.twist_problem(o, 'long'))
        o['twists'] = [dict(setup='a knock every night at nine', reveal='it was the guard counting you', planted_in=0, revealed_in=2)] * 2
        self.assertIn('turn', st.twist_problem(o, 'long'))
        for c in o['chapters']:
            c['turn'] = 'The door was never locked at all.'
        self.assertIn('progress repeats', st.twist_problem(o, 'long'))
        o['chapters'][1]['progress'] = 'trick'
        self.assertEqual(st.twist_problem(o, 'long'), '')

    def test_doctor_fills_gaps_and_never_fails(self):
        o = self.outline()
        answer = dict(chapters=[dict(index=i, turn='Then the lights come back on, wrong.', progress=p) for i, p in enumerate(('search', 'trick', 'race'))],
                      twists=[dict(setup='a red tag on the crate', reveal='the crate is the exit', planted_in=0, revealed_in=2),
                              dict(setup='the radio hums at noon', reveal='someone is listening back', planted_in=1, revealed_in=2)])
        with mock.patch.object(st, 'ask', return_value=answer):
            self.assertTrue(st.twist_doctor(FakeStudio(), dict(id='j'), o, 'long'))
        self.assertEqual(o['twist_check']['status'], 'ok')
        o2 = self.outline()
        with mock.patch.object(st, 'ask', side_effect=ValueError('down')):
            self.assertFalse(st.twist_doctor(FakeStudio(), dict(id='j'), o2, 'long'))
        self.assertEqual(o2['twist_check']['status'], 'failed')

    def test_clean_outline_keeps_twists(self):
        self.assertEqual(st.clean_twists([dict(setup='a red tag on the crate', reveal='the crate is the exit', planted_in=3, revealed_in=1)], 4)[0]['planted_in'], 1)

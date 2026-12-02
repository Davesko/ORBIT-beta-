"""Tanuló mód: learns only what a source backs and a judge accepts, proposes code changes instead of making them,
and withdraws what did not help."""
import json
import tempfile
import time
import unittest
from pathlib import Path

import assistant_skills
import learning_mode as lm
import memory_brain
import self_improve
import shared_memory
from studio import Studio

PAGE = ('A rövid videók megtartásához az első két másodpercben tegyél fel egy kérdést, mert a nézők a választ várva maradnak. '
        'Hosszú, lassú felvezetés helyett rögtön a konfliktussal kezdj. A felirat legyen nagy, kontrasztos, és ne takarja az arcot.')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(Path(self.tmp.name))
        self.addCleanup(self.s.db.close)
        memory_brain.schema(self.s)
        lm.schema(self.s)
        shared_memory.schema(self.s)
        self.pid = self.s.create_project('Hook gyár', 'Rövid animációs Shorts videók.')
        self.aid = self.s.db.execute('SELECT id FROM agents WHERE project=? LIMIT 1', (self.pid,)).fetchone()[0]
        old = time.time() - 3 * 86400
        for i in range(6):
            jid = self.s.enqueue(self.aid, f'Írj hookot #{i}')
            self.s.db.execute("UPDATE jobs SET status=?,error=?,created=?,finished=? WHERE id=?",
                              ('failed' if i < 4 else 'done', 'A történetíró nem adott használható nyitást.' if i < 4 else None, old, old, jid))
        self.s.db.commit()

    def stubs(self, tips, accept=None, plan=None):
        calls = []

        def ask(system, payload, n=1500):
            calls.append(system)
            if system == lm.PLAN:
                return plan or dict(questions=[dict(question='short video hook retention techniques', why='4 hibás nyitás', kind='method')])
            if system == lm.SYNTH:
                return dict(tips=tips)
            return dict(items=[dict(id=t['id'], accept=(accept is None or int(t['id']) in accept), reason='a forrás ezt mondja')
                               for t in payload['tips']])
        search = lambda q, n=5: dict(results=[dict(title='Hook guide', url='https://example.org/hooks', content=PAGE)])
        read = lambda url: dict(text=PAGE)
        return ask, search, read, calls


class Round(Base):
    def test_a_round_learns_grounded_tips_proposes_code_and_rejects_the_rest(self):
        tips = [dict(sentence='A rövid videók első két másodpercében tegyél fel egy kérdést, mert a nézők a választ várva maradnak.', topic='Shorts hook', source=1),
                dict(sentence='A videó elejére mindig tegyél hangos zenét és robbanást, az mindig működik.', topic='Shorts hook', source=1),   # not in the source
                dict(sentence='A felirat legyen nagy és kontrasztos, és ne takarja az arcot a rövid videókban.', topic='Feliratok', source=1,
                     needs_code=True, idea_title='Arcfelismerős feliratelhelyezés'),
                dict(sentence='A Hook gyár első két másodpercében tegyél fel egy kérdést a nézőknek.', topic='Shorts hook', source=1),          # project name
                dict(sentence='Hosszú felvezetés helyett rögtön a konfliktussal kezdj a rövid videókban.', topic='Shorts hook', source=9)]       # no such source
        ask, search, read, calls = self.stubs(tips)
        summary = lm.round_(self.s, None, ask=ask, search=search, read=read)
        self.assertIn('1 új módszer', summary)
        self.assertIn('1 javaslat', summary)
        items = {r['status']: r for r in self.s.rows('SELECT * FROM learning_items')}
        self.assertEqual(items['active']['source_title'], 'example.org')
        skill = json.loads(self.s.db.execute("SELECT data FROM assistant_skills WHERE id LIKE 'research-%'").fetchone()[0])
        self.assertEqual(skill['source'], 'taught')
        self.assertTrue(skill['steps'][0].endswith('(forrás: example.org)'))
        idea = self.s.db.execute("SELECT title,source,status FROM improvement_ideas WHERE scope=?", (self.pid,)).fetchone()
        self.assertEqual(tuple(idea), ('Arcfelismerős feliratelhelyezés', 'learning', 'new'))      # a proposal, not a code change
        detail = self.s.db.execute('SELECT detail FROM learning_rounds').fetchone()[0]
        for why in ('a forrás nem ezt mondja', 'projektnevet tartalmaz', 'nincs mögötte forrás'):
            self.assertIn(why, detail)
        self.assertEqual(calls, [lm.PLAN, lm.SYNTH, lm.JUDGE])
        # learned methods never travel to the others (no echo) and reach the project's agents
        self.assertFalse([i for i in shared_memory.outgoing(self.s)[0] if 'választ várva' in i['line']['sentence']])
        self.assertTrue(lm.recall(self.s, self.pid, 'Írj egy rövid videó nyitást kérdéssel az első másodpercekre'))

    def test_the_judge_has_the_last_word_and_a_failed_model_learns_nothing(self):
        tips = [dict(sentence='A rövid videók első két másodpercében tegyél fel egy kérdést, mert a nézők a választ várva maradnak.', topic='Shorts hook', source=1)]
        ask, search, read, _ = self.stubs(tips, accept=set())
        self.assertIn('0 új módszer', lm.round_(self.s, None, ask=ask, search=search, read=read))
        boom = lambda system, payload, n=1500: (_ for _ in ()).throw(OSError('model down'))
        self.assertIn('0 új módszer', lm.round_(self.s, None, ask=boom, search=search, read=read))
        self.assertFalse(self.s.rows("SELECT * FROM learning_items WHERE status='active'"))

    def test_a_data_need_is_learned_as_a_live_tested_skill(self):
        ask, search, read, _ = self.stubs([], plan=dict(questions=[dict(question='free trending topics api', why='nincs trendforrás', kind='api')]))
        learn = lambda s, goal, job=None: dict(status='learned', skill=dict(id='api-trends'))
        lm.round_(self.s, None, ask=ask, search=search, read=read, learn=learn)
        row = self.s.db.execute("SELECT kind,status,skill FROM learning_items").fetchone()
        self.assertEqual(tuple(row), ('api', 'active', 'api-trends'))

    def test_nothing_weak_nothing_to_learn(self):
        self.s.db.execute('DELETE FROM jobs');self.s.db.commit()
        ask, search, read, calls = self.stubs([])
        self.assertIn('nincs mit tanulni', lm.round_(self.s, None, ask=ask, search=search, read=read))
        self.assertEqual(calls, [])


class Measuring(Base):
    def adopted(self, uses=0, before=.6):
        tips = [dict(sentence='A rövid videók első két másodpercében tegyél fel egy kérdést, mert a nézők a választ várva maradnak.', topic='Shorts hook', source=1)]
        ask, search, read, _ = self.stubs(tips)
        lm.round_(self.s, None, ask=ask, search=search, read=read)
        then = time.time() - 15 * 86400
        self.s.db.execute('UPDATE learning_items SET adopted=?,hits=?,baseline_rate=?', (then, uses, before))
        self.s.db.commit()
        return then

    def jobs(self, at, failed, done):
        for i in range(failed + done):
            jid = self.s.enqueue(self.aid, f'Feladat {i}')
            self.s.db.execute('UPDATE jobs SET status=?,created=? WHERE id=?', ('failed' if i < failed else 'done', at + 3600 * (i + 1), jid))
        self.s.db.commit()

    def test_used_and_not_worse_is_kept(self):
        at = self.adopted(uses=3)
        self.jobs(at, 1, 9)
        lm.evaluate(self.s)
        row = self.s.db.execute('SELECT status,result FROM learning_items').fetchone()
        self.assertEqual(row[0], 'active')
        self.assertEqual(json.loads(row[1])['verdict'], 'megtartva')

    def test_never_used_or_clearly_worse_is_withdrawn(self):
        at = self.adopted(uses=0)
        self.jobs(at, 1, 9)
        lm.evaluate(self.s)
        self.assertEqual(self.s.db.execute('SELECT status FROM learning_items').fetchone()[0], 'retired')
        self.assertFalse(self.s.rows("SELECT id FROM assistant_skills WHERE id LIKE 'research-%'"))

    def test_worse_with_use_is_withdrawn_too(self):
        at = self.adopted(uses=5, before=.1)
        self.jobs(at, 8, 2)
        lm.evaluate(self.s)
        self.assertIn('hibaaránya', json.loads(self.s.db.execute('SELECT result FROM learning_items').fetchone()[0])['verdict'])

    def test_morning_summary(self):
        self.adopted(uses=1)
        self.s.db.execute('UPDATE learning_items SET adopted=?', (time.time(),));self.s.db.commit()
        lines = lm.report_lines(self.s, time.time() - 86400)
        self.assertTrue(lines and 'Tanuló mód' in lines[0])


class Scheduling(Base):
    def test_off_paused_or_busy_means_no_round(self):
        self.assertFalse(lm.due(self.s))
        lm.dispatch(self.s, 'learning_enable', dict(on=True))
        import autonomy
        autonomy.set_paused(self.s, True)
        self.assertFalse(lm.due(self.s))
        autonomy.set_paused(self.s, False)
        self.assertTrue(lm.due(self.s, time.time()))
        self.s.enqueue(self.aid, 'valódi munka')
        self.assertFalse(lm.due(self.s))


if __name__ == '__main__':
    unittest.main()

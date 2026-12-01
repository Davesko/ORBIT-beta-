import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from studio import Studio
import publish_hub as hub
import publish_plan as plan
import publish_guard as guard
import publish_timing as timing


class SmartSchedulingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Studio(Path(self.tmp.name));self.addCleanup(self.s.db.close)
        hub.schema(self.s)
        self.a=hub.account_add(self.s,'youtube')['id']
        self.s.db.execute("UPDATE social_accounts SET key=?,status='connected' WHERE id=?",(guard.KEY,self.a));self.s.db.commit()
        self.now=datetime(2026,11,20,1,0,tzinfo=plan.TZ).timestamp()

    def row(self):return hub.account(self.s,self.a)

    def test_clip_farm_schedule_ignores_other_projects_and_cancels_legacy_auto_posts(self):
        account=dict(id=self.a,status='connected',types=['clip'],slots=['18:00'],platform='youtube',label='Shortsfarmer')
        base=dict(hidden=False,quality=dict(status='verified'),type='clip',short=True,posts=[],variants={},title='Clip',caption='',created=self.now)
        wrong=dict(base,id='wrong',project='other',score=98)
        right=dict(base,id='right',project=guard.KEY,score=80)
        with patch.object(hub,'accounts',return_value=[account]),patch.object(hub,'videos',return_value=[wrong,right]),patch.object(plan,'next_slot',return_value=self.now+3600):
            self.assertEqual([x['video'] for x in plan.suggest(self.s)['items']],['right'])
        for post,project in [('wrong-auto','other'),('wrong-manual','other'),('right-auto',guard.KEY)]:
            self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,status,scheduled) VALUES(?,?,?,?,?,'scheduled',?)",
                              (post,post,project,self.a,'youtube',self.now+3600))
        plan.auto_mark(self.s,['wrong-auto','right-auto'])
        self.assertEqual(plan.cancel_misrouted(self.s,self.now),1)
        self.assertEqual(dict(self.s.db.execute('SELECT id,status FROM social_posts')),{
            'wrong-auto':'cancelled','wrong-manual':'scheduled','right-auto':'scheduled'})

    def test_daily_count_flows_through_dispatch_without_hour_fields(self):
        out=hub.dispatch(self.s,'publish_account_plan',dict(id=self.a,per_day=3))
        st=plan.settings(self.s,self.row())
        self.assertEqual(out['per_day'],3);self.assertEqual(len(st['slots']),3)
        self.assertTrue(st['auto']);self.assertEqual(st['scheduling_mode'],'intelligent')
        self.assertEqual(st['timing']['status'],'collecting')

    def test_bad_counts_never_change_settings(self):
        plan.save(self.s,self.a,per_day=4)
        for value in (0,-1,9,49,True,2.5,'3'):
            with self.subTest(value=value),self.assertRaises(ValueError):plan.save(self.s,self.a,per_day=value)
        self.assertEqual(plan.settings(self.s,self.row())['per_day'],4)

    def test_eight_daily_posts_are_not_silently_capped_at_six(self):
        plan.save(self.s,self.a,per_day=8)
        self.assertEqual(guard.daily_limit(self.row()),8)
        ats=[]
        with patch('publish_plan.time.time',return_value=self.now):
            for _ in range(40):ats.append(plan.next_slot(self.s,self.a,taken=ats))
        counts={}
        for at in ats:
            d=datetime.fromtimestamp(at,plan.TZ).date();counts[d]=counts.get(d,0)+1
        self.assertLessEqual(max(counts.values()),8)
        self.assertIn(8,counts.values())
        self.assertTrue(all(b-a>=guard.GAP for a,b in zip(ats,ats[1:])))

    def post(self,pid,at,status='scheduled'):
        self.s.db.execute('INSERT INTO social_posts(id,artifact,project,account,platform,status,created,scheduled,finished,external_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(pid,pid,'universe',self.a,'youtube',status,at,at,at if status=='published' else None,pid if status=='published' else ''))
        self.s.db.commit()

    def test_replanning_preserves_imminent_post_and_every_video(self):
        self.post('near',self.now+600);self.post('far',self.now+86400)
        with patch('publish_plan.time.time',return_value=self.now):out=plan.save(self.s,self.a,per_day=2)
        self.assertEqual(out['retimed'],1)
        rows={r['id']:r for r in self.s.rows('SELECT id,scheduled,status FROM social_posts')}
        self.assertEqual(set(rows),{'near','far'});self.assertEqual(rows['near']['scheduled'],self.now+600)
        self.assertTrue(all(r['status']=='scheduled' for r in rows.values()))

    def test_published_and_queued_posts_are_counted_once_each(self):
        plan.save(self.s,self.a,per_day=3)
        today=datetime.fromtimestamp(self.now,plan.TZ).replace(hour=10).timestamp()
        self.post('queued',today,'queued')
        self.post('published',today-4*3600,'published')
        busy=plan.busy_times(self.s,self.a,self.now)
        self.assertEqual(len(busy),2)
        with patch('publish_plan.time.time',return_value=self.now):at=plan.next_slot(self.s,self.a)
        self.assertEqual(datetime.fromtimestamp(at,plan.TZ).date(),datetime.fromtimestamp(self.now,plan.TZ).date())

    def test_intelligent_nonfarm_channel_honors_its_daily_cap(self):
        aid=hub.account_add(self.s,'instagram')['id'];plan.save(self.s,aid,per_day=1)
        self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,status,created,finished) VALUES('other','v','universe',?,'instagram','published',?,?)",(aid,self.now-3600,self.now-3600));self.s.db.commit()
        self.assertFalse(guard.allowed(self.s,hub.account(self.s,aid),now=self.now))

    def test_dst_transition_keeps_spacing_and_actual_day_limits(self):
        plan.save(self.s,self.a,per_day=8)
        start=datetime(2026,10,24,0,0,tzinfo=plan.TZ).timestamp();ats=[]
        with patch('publish_plan.time.time',return_value=start):
            for _ in range(32):ats.append(plan.next_slot(self.s,self.a,taken=ats))
        counts={}
        for at in ats:
            d=datetime.fromtimestamp(at,plan.TZ).date();counts[d]=counts.get(d,0)+1
        self.assertLessEqual(max(counts.values()),8)
        self.assertTrue(all(b-a>=guard.GAP for a,b in zip(ats,ats[1:])))

    def test_failed_replan_rolls_back_the_count_as_well(self):
        plan.save(self.s,self.a,per_day=2);before=self.row()['meta']
        with patch('publish_guard.reflow',side_effect=ValueError('no capacity')),self.assertRaises(ValueError):plan.save(self.s,self.a,per_day=3)
        self.assertEqual(self.row()['meta'],before)

    def test_lower_count_accounts_for_videos_already_published_today(self):
        now=datetime(2026,11,20,8,0,tzinfo=plan.TZ).timestamp()
        self.post('one',now-6*3600,'published');self.post('two',now-3*3600,'published')
        with patch('publish_plan.time.time',return_value=now):
            plan.save(self.s,self.a,per_day=1);at=plan.next_slot(self.s,self.a)
        self.assertGreater(datetime.fromtimestamp(at,plan.TZ).date(),datetime.fromtimestamp(now,plan.TZ).date())


class TimingEvidenceTests(SmartSchedulingTests):
    def test_only_fresh_comparable_public_measurements_are_frozen_once(self):
        self.post('mature',self.now-25*3600,'published')
        self.post('young',self.now-2*3600,'published')
        self.post('old',self.now-35*3600,'published')
        row=self.row()
        data=dict(fetched=self.now,items=[dict(id=i,views=100) for i in ('mature','young','old')])
        self.assertEqual(timing.observe(self.s,row,data,self.now),1)
        data['items'][0]['views']=999
        self.assertEqual(timing.observe(self.s,row,data,self.now),0)
        self.assertEqual(self.s.rows('SELECT views FROM publish_timing_samples')[0]['views'],100)
        self.assertEqual(timing.observe(self.s,row,dict(data,error='quota'),self.now),0)

    def test_missing_boolean_or_nonfinite_views_are_not_evidence(self):
        self.post('mature',self.now-25*3600,'published')
        for views in (None,True,-1,float('nan'),float('inf'),'5'):
            self.assertEqual(timing.observe(self.s,self.row(),dict(fetched=self.now,items=[dict(id='mature',views=views)]),self.now),0)
        self.assertEqual(timing.observe(self.s,self.row(),dict(fetched=self.now+1,items=[dict(id='mature',views=10)]),self.now),0)

    def seed_learning(self):
        timing.schema(self.s)
        for day in range(2,12):
            for hour,views in ((3,10),(12,500),(18,20)):
                at=datetime.fromtimestamp(self.now,plan.TZ).replace(hour=hour)-timedelta(days=day)
                self.s.db.execute('INSERT INTO publish_timing_samples VALUES(?,?,?,?,?)',(self.a,f'{day}-{hour}',at.timestamp(),at.timestamp()+25*3600,views))
        self.s.db.commit();timing._cache.clear()

    def test_sufficient_own_evidence_prioritizes_the_observed_window(self):
        self.seed_learning()
        with patch('publish_timing.time.time',return_value=self.now):
            result=timing.analysis(self.s,self.row());chosen,_=timing.slots(self.s,self.row(),1)
        self.assertEqual(result['status'],'learned');self.assertEqual(result['samples'],30)
        self.assertTrue(12<=int(chosen[0][:2])<15)

    def test_other_account_and_all_zero_reach_never_train_this_channel(self):
        self.seed_learning()
        other=hub.account_add(self.s,'youtube')['id']
        self.assertEqual(timing.analysis(self.s,hub.account(self.s,other),self.now)['status'],'collecting')
        self.s.db.execute('UPDATE publish_timing_samples SET views=0');self.s.db.commit();timing._cache.clear()
        self.assertEqual(timing.analysis(self.s,self.row(),self.now)['status'],'collecting')

    def test_timing_refresh_only_reflows_when_the_plan_changes(self):
        plan.save(self.s,self.a,per_day=1);timing._last.clear()
        with patch('publish_reach.read',return_value={}),patch('publish_guard.reflow') as reflow:
            timing.tick(self.s,self.now);reflow.assert_not_called()
        self.seed_learning();timing._last.clear()
        with patch('publish_reach.read',return_value={}),patch('publish_guard.reflow') as reflow,patch('publish_timing.time.time',return_value=self.now):
            timing.tick(self.s,self.now);reflow.assert_called_once()

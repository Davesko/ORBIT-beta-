import tempfile,time,unittest,json
from pathlib import Path
from datetime import datetime,date,timedelta
from unittest.mock import patch
from studio import Studio
import publish_hub as hub,publish_guard as guard,publish_plan as plan

class GuardTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.s=Studio(Path(self.tmp.name));self.addCleanup(self.s.db.close);hub.schema(self.s)
  self.a=hub.account_add(self.s,'youtube','Clips')['id'];self.now=time.time()
  self.s.db.execute("UPDATE social_accounts SET key=?,status='connected' WHERE id=?",(guard.KEY,self.a));self.s.db.commit()
 def row(self):return hub.account(self.s,self.a)
 def post(self,i,age=13*3600,status='published'):
  at=self.now-age
  self.s.db.execute('INSERT INTO social_posts(id,artifact,project,account,platform,status,created,scheduled,finished,external_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(str(i),str(i),'universe',self.a,'youtube',status,at,at,at if status=='published' else None,str(i)));self.s.db.commit()
 def seed(self):
  for i in range(3):self.post(i,(13+i)*3600)
 def data(self,views=(0,1,3),**kw):
  return patch('publish_reach.read',return_value=dict(fetched=self.now,items=[dict(id=str(i),views=v) for i,v in enumerate(views)],**kw))
 def test_latch_resume_requires_new_evidence(self):
  self.seed()
  with self.data():self.assertTrue(guard.evaluate(self.s,self.row(),self.now)['held'])
  with self.data((100,100,100)):self.assertTrue(guard.evaluate(self.s,self.row(),self.now)['held'])
  guard.resume(self.s,self.a)
  with self.data():self.assertFalse(guard.evaluate(self.s,self.row(),self.now)['held'])
 def test_missing_or_error_never_means_zero(self):
  self.seed()
  for v in ((None,0,0),(False,0,0),(0,0,4)):
   with self.data(v):self.assertFalse(guard.evaluate(self.s,self.row(),self.now)['held'])
  with self.data(error='API'):self.assertFalse(guard.evaluate(self.s,self.row(),self.now)['held'])
 def test_measurement_fresh_and_after_twelfth_hour(self):
  self.seed()
  for fetched in (self.now-7*3600,self.now-2*3600):
   with patch('publish_reach.read',return_value=dict(fetched=fetched,items=[dict(id=str(i),views=0) for i in range(3)])):
    self.assertFalse(guard.evaluate(self.s,self.row(),self.now)['held'])
 def test_young_posts_wait(self):
  for i in range(3):self.post(i,3600)
  with self.data():self.assertFalse(guard.evaluate(self.s,self.row(),self.now)['held'])
 def test_reflow_keeps_31_caps_six_and_preserves_spacing(self):
  for i in range(31):self.post(i,-i*7200,'scheduled')
  guard.configure(self.s);rows=self.s.rows('SELECT scheduled,status FROM social_posts ORDER BY scheduled');self.assertEqual(len(rows),31)
  self.assertTrue(all(r['status']=='scheduled' for r in rows));days={}
  for r in rows:days.setdefault(datetime.fromtimestamp(r['scheduled'],plan.TZ).date(),[]).append(r['scheduled'])
  self.assertLessEqual(max(map(len,days.values())),6);ats=[r['scheduled'] for r in rows]
  self.assertTrue(all(b-a>=guard.GAP for a,b in zip(ats,ats[1:])))
  guard.configure(self.s);self.assertEqual(ats,[r['scheduled'] for r in self.s.rows('SELECT scheduled FROM social_posts ORDER BY scheduled')])
 def test_daily_cap_includes_published(self):
  self.now=datetime(2026,11,19,23,50,tzinfo=plan.TZ).timestamp()
  for i in range(6):self.post(i,(i+3)*3600)
  with patch('publish_reach.read',return_value={}):self.assertFalse(guard.allowed(self.s,self.row(),now=self.now))
  guard.configure(self.s)
  with patch('publish_plan.time.time',return_value=self.now):at=plan.next_slot(self.s,self.a)
  self.assertGreater(datetime.fromtimestamp(at,plan.TZ).date(),datetime.fromtimestamp(self.now,plan.TZ).date())
 def test_no_catchup_burst_other_accounts_unchanged(self):
  self.post('recent',3600);self.assertFalse(guard.allowed(self.s,self.row(),now=self.now))
  other=hub.account_add(self.s,'youtube','Other')['id'];self.assertTrue(guard.allowed(self.s,hub.account(self.s,other),now=self.now))
 def test_jitter_stable_but_changes_daily(self):
  d=date(2026,11,19);r=self.row();r['id']='fixed-cadence-account';x=guard.slot(r,d,guard.SLOTS[0]);self.assertEqual(x,guard.slot(r,d,guard.SLOTS[0]));offsets={guard.slot(r,d+timedelta(days=i),guard.SLOTS[0])-i*86400 for i in range(7)};self.assertGreater(len(offsets),1)
 def test_midnight_jitter_cannot_put_seven_posts_on_one_real_day(self):
  plan.save(self.s,self.a,slots=['00:00','04:00','08:00','12:00','16:00','20:00'])
  at=datetime(2026,11,20,2,0,tzinfo=plan.TZ).timestamp();taken=[]
  with patch('publish_plan.time.time',return_value=at):
   for _ in range(40):taken.append(plan.next_slot(self.s,self.a,taken=taken))
  counts={}
  for t in taken:
   day=datetime.fromtimestamp(t,plan.TZ).date();counts[day]=counts.get(day,0)+1
  self.assertLessEqual(max(counts.values()),6)
  self.assertTrue(all(b-a>=guard.GAP for a,b in zip(taken,taken[1:])))
 def test_hold_blocks_existing_due_queue(self):
  guard.configure(self.s);self.seed();self.post('due',60,'scheduled')
  with self.data(),patch('publish_hub.enqueue') as enq,patch('publish_hub.plan.auto_tick'),patch('publish_hub.plan.rebalance'),patch('publish_reach.tick'):
   hub.tick(self.s,self.now);enq.assert_not_called()
  self.assertEqual(self.s.db.execute("SELECT status FROM social_posts WHERE id='due'").fetchone()['status'],'scheduled')

 def test_queued_upload_is_held_before_platform_call(self):
  self.seed();self.post('queued',60,'queued')
  self.s.db.execute("UPDATE social_posts SET job='job',external_id='' WHERE id='queued'");self.s.db.commit()
  with self.data(),patch('publish_hub.subprocess.Popen') as proc:
   result=hub.run_post(self.s,dict(id='job',payload=json.dumps(dict(social_post='queued'))))
   proc.assert_not_called();self.assertIn('várakozik',result)
  self.assertEqual(self.s.db.execute("SELECT status FROM social_posts WHERE id='queued'").fetchone()['status'],'scheduled')
 def test_enqueue_cannot_bypass_hold(self):
  self.seed();self.post('due',60,'scheduled')
  with self.data(),self.assertRaises(ValueError):hub.enqueue(self.s,'due')

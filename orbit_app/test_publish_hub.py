import json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from studio import Studio
import publish_hub as hub

class PublishHubTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.s=Studio(Path(self.temp.name));self.addCleanup(self.s.db.close)
  self.path=self.s.safe_path('universe','renders/a.mp4');self.path.parent.mkdir(exist_ok=True);self.path.write_bytes(b'video')
  self.path.with_suffix('.json').write_text(json.dumps(dict(width=1080,height=1920,duration=30,bytes=5)))
  self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',('vid','universe','a.mp4',str(self.path),'video',time.time(),'render'));self.s.db.commit()
  hub.schema(self.s)
 def connected(self,platform='instagram'):
  aid=hub.account_add(self.s,platform,'Teszt')['id']
  self.s.db.execute("UPDATE social_accounts SET status='connected' WHERE id=?",(aid,));self.s.db.commit();return aid
 def test_videos_of_every_project_are_listed_with_suggested_text(self):
  v=hub.videos(self.s)
  self.assertEqual([x['id'] for x in v],['vid']);self.assertEqual(v[0]['state'],'new');self.assertTrue(v[0]['short']);self.assertEqual(v[0]['title'],'a')
 def test_post_goes_to_several_accounts_once(self):
  a,b=self.connected('instagram'),self.connected('tiktok')
  r=hub.post(self.s,'vid',[a,b],'Cím','szöveg #tag')
  self.assertEqual(len(r['posts']),2)
  jobs=self.s.rows("SELECT payload FROM jobs WHERE kind='youtube_upload'")
  self.assertEqual({json.loads(j['payload'])['platform'] for j in jobs},{'instagram','tiktok'})
  again=hub.post(self.s,'vid',[a],'Cím')
  self.assertTrue(again['posts'][0]['existing']);self.assertEqual(len(self.s.rows("SELECT 1 FROM jobs WHERE kind='youtube_upload'")),2)
  self.assertEqual(hub.videos(self.s)[0]['state'],'active')
 def test_unconnected_account_and_missing_title_are_refused(self):
  aid=hub.account_add(self.s,'instagram')['id']
  with self.assertRaises(ValueError):hub.post(self.s,'vid',[aid],'Cím')
  with self.assertRaises(ValueError):hub.post(self.s,'vid',[],'Cím')
 def test_schedule_waits_for_its_time_and_can_be_cancelled(self):
  a,b=self.connected(),self.connected('facebook')
  at=time.time()+3600
  r=hub.post(self.s,'vid',[a,b],'Cím',when=at)
  self.assertFalse(self.s.rows("SELECT 1 FROM jobs WHERE kind='youtube_upload'"))
  hub.cancel(self.s,r['posts'][1]['id'])
  hub.tick(self.s,now=at-10);self.assertFalse(self.s.rows("SELECT 1 FROM jobs WHERE kind='youtube_upload'"))
  hub.tick(self.s,now=at+1);self.assertEqual(len(self.s.rows("SELECT 1 FROM jobs WHERE kind='youtube_upload'")),1)
 def test_run_post_saves_the_platform_id_and_blocks_a_second_upload(self):
  a=self.connected()
  pid=hub.post(self.s,'vid',[a],'Cím')['posts'][0]['id']
  job=self.s.claim(('youtube_upload',))
  class Done:
   pid=1
   def __init__(self,*args,**kw):pass
   def communicate(self,raw=None,timeout=None):return json.dumps(dict(ok=True,id='IG123',url='https://www.instagram.com/reel/x/')).encode(),b''
  (self.s.root/'media-runtime/bin').mkdir(parents=True,exist_ok=True)
  with patch('subprocess.Popen',Done):
   from youtube import upload_job
   text=upload_job(self.s,job)
  row=self.s.db.execute('SELECT * FROM social_posts WHERE id=?',(pid,)).fetchone()
  self.assertEqual((row['status'],row['external_id']),('published','IG123'));self.assertIn('instagram.com',text)
  self.assertTrue(hub.post(self.s,'vid',[a],'Cím')['posts'][0]['existing'])
 def test_failed_post_with_platform_id_cannot_be_retried(self):
  a=self.connected()
  pid=hub.post(self.s,'vid',[a],'Cím')['posts'][0]['id']
  self.s.db.execute("UPDATE social_posts SET status='failed' WHERE id=?",(pid,));self.s.db.execute("UPDATE jobs SET status='failed'");self.s.db.commit()
  with self.assertRaises(ValueError):hub.retry(self.s,pid)
  hub.retry(self.s,pid,confirmed_absent=True)
  self.s.db.execute("UPDATE social_posts SET status='failed',external_id='X' WHERE id=?",(pid,));self.s.db.commit()
  with self.assertRaises(ValueError):hub.retry(self.s,pid,confirmed_absent=True)
 def test_project_channel_becomes_an_account_and_routes(self):
  base=self.s.root/'integrations/youtube/universe';base.mkdir(parents=True)
  (base/'status.json').write_text(json.dumps(dict(connected=True,channel='Csatornám',channel_id='UC1')));(base/'client.json').write_text('{}')
  with patch('youtube.schedule_upload_refresh'):
   snap=hub.snapshot(self.s)
  acc=snap['accounts'][0]
  self.assertEqual((acc['platform'],acc['status'],acc['legacy_project']),('youtube','connected','universe'))
  self.assertEqual(snap['routes']['universe'],[acc['id']]);self.assertTrue(snap['google_client'])
  hub.route(self.s,'universe',acc['id'],False);self.assertNotIn('universe',hub.snapshot(self.s)['routes'])
 def test_dispatch_goes_through_project_apps(self):
  import project_apps
  out=project_apps.dispatch(self.s,'universe','publish_snapshot')
  self.assertEqual(out['app'],'publish_hub');self.assertEqual(out['result']['counts']['new'],1)

class CoverRetryTests(PublishHubTests):
 def published(self,cover):
  a=self.connected('youtube');pid='p1'
  self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,status,created) VALUES(?,'vid','universe',?,'youtube','published',?)",(pid,a,time.time()))
  folder=hub.lib.thumb_dir(self.s,dict(id='vid',project='universe'));folder.mkdir(parents=True)
  for i in range(3):(folder/('thumb-%d.jpg'%i)).write_bytes(b'jpg')
  self.s.db.execute("INSERT INTO social_video_meta(artifact,thumbs,thumb) VALUES('vid',?,2)",(json.dumps([dict(file='thumb-%d.jpg'%i) for i in range(3)]),))
  self.s.db.execute("UPDATE social_posts SET status='published',external_id='uA9N2u-IQsM',finished=?,cover=?,cover_next=0 WHERE id=?",(time.time(),cover,pid))
  self.s.db.commit();return pid,folder
 def test_refused_cover_is_retried_with_the_current_pick_until_it_goes_up(self):
  pid,folder=self.published('A YouTube nem engedi az egyedi borítóképet: igazolni kell.')
  sent=[]
  def fake(s,script,args,payload=None,timeout=60):sent.append((args[0],payload));return dict(ok=True,thumbnail='ok' if len(sent)>1 else 'csatornát igazolni kell')
  with patch.object(hub,'runtime',fake):
   hub.retry_covers(self.s)
   self.assertIsNone(hub.retry_covers(self.s))          # waits before asking again
   self.s.db.execute('UPDATE social_posts SET cover_next=0');self.s.db.commit()
   self.assertEqual(hub.retry_covers(self.s),'ok')
  self.assertEqual(sent[0][0],'cover');self.assertEqual(sent[-1][1],dict(id='uA9N2u-IQsM',thumbnail=str(folder/'thumb-2.jpg')))
  self.assertEqual(self.s.db.execute('SELECT cover FROM social_posts WHERE id=?',(pid,)).fetchone()[0],'ok')
 def test_new_pick_replaces_the_cover_of_a_video_already_out(self):
  pid,folder=self.published('ok')
  out=hub.dispatch(self.s,'publish_thumb_pick',dict(video='vid',index=1))
  self.assertIn('kint lévő',out['message'])
  sent=[]
  with patch.object(hub,'runtime',lambda s,script,args,payload=None,timeout=60:sent.append(payload) or dict(ok=True,thumbnail='ok')):
   hub.tick(self.s)
  self.assertEqual(sent,[dict(id='uA9N2u-IQsM',thumbnail=str(folder/'thumb-1.jpg'))])
  self.assertEqual(self.s.db.execute('SELECT cover FROM social_posts WHERE id=?',(pid,)).fetchone()[0],'ok')

if __name__=='__main__':unittest.main()


class MergeTests(PublishHubTests):
 def yt(self,label,key,status,channel_id,created):
  self.s.db.execute('INSERT INTO social_accounts(id,platform,label,key,handle,external_id,status,created) VALUES(?,?,?,?,?,?,?,?)',(key,'youtube',label,key,label,channel_id,status,created));self.s.db.commit()
 def test_the_same_channel_connected_twice_is_one_account(self):
  self.yt('Shortsfarmer','acct-old','expired','UC1',1);self.yt('Shortsfarmer','acct-new','connected','UC1',2)
  self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,title,status,created) VALUES('p','vid','universe','acct-new','youtube','t','scheduled',1)");self.s.db.commit()
  hub.merge_duplicates(self.s)
  rows=self.s.rows("SELECT id,key,status FROM social_accounts")
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['id'],'acct-old');self.assertEqual(rows[0]['key'],'acct-new');self.assertEqual(rows[0]['status'],'connected')
  self.assertEqual(self.s.db.execute("SELECT account FROM social_posts WHERE id='p'").fetchone()[0],'acct-old')
 def test_different_channels_stay_apart(self):
  self.yt('A','acct-a','connected','UC1',1);self.yt('B','acct-b','connected','UC2',2)
  hub.merge_duplicates(self.s);self.assertEqual(self.s.db.execute('SELECT count(*) FROM social_accounts').fetchone()[0],2)


class NowTests(PublishHubTests):
 def test_a_scheduled_post_can_go_out_now(self):
  a=self.connected('instagram')
  r=hub.post(self.s,'vid',[a],'Cím','szöveg',when=time.time()+7200)
  pid=r['posts'][0]['id'];self.assertEqual(self.s.db.execute('SELECT status FROM social_posts WHERE id=?',(pid,)).fetchone()[0],'scheduled')
  hub.publish_now(self.s,pid)
  row=self.s.db.execute('SELECT status,scheduled,job FROM social_posts WHERE id=?',(pid,)).fetchone()
  self.assertEqual(row['status'],'queued');self.assertIsNone(row['scheduled']);self.assertTrue(row['job'])
  with self.assertRaises(ValueError):hub.publish_now(self.s,pid)


class CoverHookTest(unittest.TestCase):
    def test_cover_follows_title_and_keeps_ends(self):
        import publish_library as lib
        self.assertEqual(lib.cover_hook('xQc | crashes the car | GTA6'), 'xQc · crashes the car · GTA6')
        out = lib.cover_hook('IShowSpeed | ' + 'very long scene ' * 6 + '| GTA6')
        self.assertTrue(out.startswith('IShowSpeed') and out.endswith('GTA6') and len(out) <= 60)
        self.assertEqual(lib.cover_hook(''), '')


class ScoreTests(unittest.TestCase):
 def test_chat_peak_short_scores_high_and_other_game_is_capped(self):
  import publish_score as ps
  facts=dict(short=True,duration=35,width=1080,height=1920)
  run=dict(layout='stack',captions=True,decode='passed',complete=True)
  gta=ps.compute('clip',facts,'xQc | Wild chase | GTA6',run,dict(score=30,kind='funny',game='Grand Theft Auto VI'))
  self.assertGreaterEqual(gta['score'],85);self.assertEqual({p['key'] for p in gta['parts']},{'chat','format','frame','title','check'})
  zelda=ps.compute('clip',facts,'xQc | Wild chase',run,dict(score=30,kind='funny',game='The Legend of Zelda'))
  self.assertLessEqual(zelda['score'],39);self.assertIn('NEM GTA 6',zelda['basis'])
 def test_verified_watch_story_never_overrides_game_or_decode_limits(self):
  import publish_score as ps
  facts=dict(short=True,duration=14)
  checks=dict(opening_clear=True,context_sufficient=True,ending_complete=True,claims_supported=True)
  run=dict(origin='watch:m',complete=True,decode='passed',editorial_quality=dict(status='verified',checks=checks,render_opening=dict(status='passed')))
  moment=dict(game='GTA VI',score=20,kind='funny',viewers=2000)
  def rate(r,m):return ps.compute('clip',facts,'xQc | A narrow escape',r,m)
  good=rate(run,moment)
  self.assertEqual(next(p['got'] for p in good['parts'] if p['key']=='story'),35)
  weak=rate(dict(run,editorial_quality={}),dict(moment,score=100,viewers=500000))
  self.assertGreater(good['estimate'],weak['estimate'])
  self.assertLessEqual(rate(run,dict(moment,game='Other game'))['score'],39)
  self.assertLessEqual(rate(dict(run,decode='failed'),moment)['score'],39)
  self.assertFalse(good['limited'])
 def test_unchecked_or_unnamed_videos_score_low(self):
  import publish_score as ps
  facts=dict(short=True,duration=35)
  bad=ps.compute('clip',facts,'short 82d0a6249b51',dict(layout='fit',captions=True,decode='passed',complete=False),dict(score=30,kind='funny',game='GTA VI'))
  self.assertLessEqual(bad['score'],39)
 def test_video_without_chat_data_never_beats_a_chat_peak(self):
  import publish_score as ps
  sim=ps.compute('sim',dict(short=True,duration=30),'Will it get out?',None,None)
  self.assertLessEqual(sim['score'],70)
 def test_auto_schedule_is_off_by_default_and_saves(self):
  import tempfile
  from pathlib import Path
  from studio import Studio
  import publish_plan as pl
  with tempfile.TemporaryDirectory() as t:
   s=Studio(Path(t))
   self.assertFalse(pl.auto_settings(s)['enabled'])
   import publish_hub as hh
   hh.schema(s);aid=hh.account_add(s,'instagram','T')['id']
   pl.auto_save(s,True,60);self.assertEqual(pl.auto_settings(s),dict(enabled=True,min_score=60,ahead_hours=24))
   with self.assertRaises(ValueError):pl.auto_save(s,None,150)
   s.db.close()


class LearnTests(unittest.TestCase):
 def test_history_part_needs_real_data_and_is_shrunk(self):
  import publish_learn as L, publish_score as ps
  self.assertIsNone(L.factor(dict(mean=1000,n=3,by={'xqc':(2000,3)}),'xqc'))                      # too little data overall
  self.assertIsNone(L.factor(dict(mean=1000,n=9,by={}),'xqc'))                                     # unknown streamer
  f=L.factor(dict(mean=1000,n=9,by={'xqc':(3000,1)}),'xqc')
  self.assertTrue(1.0<f<3.0)                                                                        # shrunk towards 1 with a single sample
  base=ps.compute('clip',dict(short=True,duration=30),'xQc | a | GTA6',dict(layout='stack',captions=True,decode='passed',complete=True),dict(score=20,kind='funny',game='GTA VI'))
  better=ps.compute('clip',dict(short=True,duration=30),'xQc | a | GTA6',dict(layout='stack',captions=True,decode='passed',complete=True),dict(score=20,kind='funny',game='GTA VI'),1.8)
  self.assertGreater(better['score'],base['score']);self.assertIn('history',{p['key'] for p in better['parts']})
 def test_old_clips_lose_pull(self):
  import publish_plan as pl,time
  now=time.time()
  self.assertAlmostEqual(pl.freshness(dict(type='clip',created=now),now),1.3,2)          # first-mover boost for a live moment
  self.assertAlmostEqual(pl.freshness(dict(type='clip',created=now-3*3600),now),0.5**(3/48),2)
  self.assertLess(pl.freshness(dict(type='clip',created=now-4*86400),now),0.35+1e-9+0.01)
  self.assertEqual(pl.freshness(dict(type='sim',created=now-9*86400),now),1.0)


class AutoReplanTests(PublishHubTests):
 def test_future_auto_posts_are_taken_back_and_close_ones_stay(self):
  import publish_plan as pl
  a=self.connected('instagram')
  far=hub.post(self.s,'vid',[a],'Cím','sz',when=time.time()+6*3600)['posts'][0]['id']
  self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,title,status,created,scheduled) VALUES('near','vid','universe',?,'instagram','t','scheduled',?,?)",(a,time.time(),time.time()+600));self.s.db.commit()
  pl.auto_mark(self.s,[far,'near'])
  n=pl.auto_cancel_future(self.s,time.time())
  self.assertEqual(n,1)
  st={r['id']:r['status'] for r in self.s.rows('SELECT id,status FROM social_posts')}
  self.assertIn(st.get(far),(None,'cancelled'));self.assertEqual(st['near'],'scheduled')
 def test_a_hand_scheduled_post_is_never_touched(self):
  import publish_plan as pl
  a=self.connected('instagram')
  mine=hub.post(self.s,'vid',[a],'Cím','sz',when=time.time()+6*3600)['posts'][0]['id']
  self.assertEqual(pl.auto_cancel_future(self.s,time.time()),0)
  self.assertEqual(self.s.db.execute('SELECT status FROM social_posts WHERE id=?',(mine,)).fetchone()[0],'scheduled')


class SlotTests(PublishHubTests):
 def test_pasted_list_and_interval_become_slots(self):
  import publish_plan as pl
  pasted='00:00, 02:00, 04:00, 06:00, 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00, 22:00,'
  self.assertEqual(len(pl.parse_slots(pasted)),12)
  self.assertEqual(pl.parse_slots('4:00;06.30 25:00 x'),['04:00','06:30'])
  self.assertEqual(pl.every_slots(2,'00:00','22:00'),pl.parse_slots(pasted))
  self.assertEqual(pl.every_slots(1.5,'08:00','12:00'),['08:00','09:30','11:00'])
 def test_saving_every_two_hours_sets_twelve_slots_and_the_daily_limit(self):
  import publish_plan as pl
  a=self.connected('instagram')
  out=pl.save(self.s,a,every=dict(hours=2,start='00:00',end='22:00'))
  self.assertEqual(len(out['slots']),12);self.assertEqual(out['per_day'],12)
  out=pl.save(self.s,a,slots='08:00, 20:00');self.assertEqual(out['per_day'],2)
  with self.assertRaises(ValueError):pl.save(self.s,a,slots='nem idő')
 def test_next_slots_follow_a_two_hour_rhythm(self):
  import publish_plan as pl
  a=self.connected('instagram');pl.save(self.s,a,every=dict(hours=2,start='00:00',end='22:00'))
  first=pl.next_slot(self.s,a);second=pl.next_slot(self.s,a,after=first+60)
  self.assertEqual(round((second-first)/3600),2)


class ChannelPlanTests(PublishHubTests):
 def test_the_daily_limit_is_the_number_of_times_and_auto_is_per_channel(self):
  import publish_plan as pl
  a=self.connected('instagram');b=self.connected('tiktok')
  pl.save(self.s,a,every=dict(hours=2,start='00:00',end='22:00'))
  accs={x['id']:x for x in hub.accounts(self.s)}
  self.assertEqual(accs[a]['per_day'],12)
  self.assertFalse(accs[a]['auto'])
  pl.auto_save(self.s,True,None,a)
  self.assertEqual(pl.auto_accounts(self.s),[a])
  self.assertTrue(pl.auto_settings(self.s)['enabled'])
  pl.auto_save(self.s,False,None,a)
  self.assertEqual(pl.auto_accounts(self.s),[]);self.assertFalse(pl.auto_settings(self.s)['enabled'])
 def test_upcoming_lists_scheduled_and_empty_times_in_order(self):
  import publish_plan as pl
  a=self.connected('instagram');pl.save(self.s,a,every=dict(hours=2,start='00:00',end='22:00'))
  first=pl.next_slot(self.s,a)
  hub.post(self.s,'vid',[a],'Cím','sz',when=first)
  rows=pl.upcoming(self.s,a,hub.videos(self.s),n=5)
  self.assertEqual(len(rows),5)
  self.assertEqual([r['status'] for r in rows][:1],['scheduled'])
  self.assertTrue(all(r['status']=='empty' for r in rows[1:]))
  self.assertEqual(sorted(r['when'] for r in rows),[r['when'] for r in rows])
 def test_two_hour_rhythm_fills_every_slot_not_ten_of_twelve(self):
  import publish_plan as pl
  a=self.connected('instagram');pl.save(self.s,a,every=dict(hours=2,start='00:00',end='22:00'))
  taken=[];at=0
  for _ in range(12):
   at=pl.next_slot(self.s,a,after=at+1,taken=taken);taken.append(at)
  days={time.strftime('%Y-%m-%d',time.localtime(x)) for x in taken}
  self.assertLessEqual(len(days),2)                      # 12 consecutive slots span at most two calendar days


class BestSwapTests(PublishHubTests):
 def video(self,vid,score,age_h=3):
  return dict(id=vid,hidden=False,score=score,quality=None,created=time.time()-age_h*3600,type='clip',short=True,title=vid,caption='c',variants=dict(instagram=dict(title=vid,caption='c')),posts=[])
 def setup_channel(self):
  import publish_plan as pl
  a=self.connected('instagram');pl.save(self.s,a,types=['clip'],every=dict(hours=2,start='00:00',end='22:00'))
  p2=self.s.safe_path('universe','renders/b.mp4');p2.write_bytes(b'video');p2.with_suffix('.json').write_text(json.dumps(dict(width=1080,height=1920,duration=30,bytes=5)))
  self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',('vid2','universe','b.mp4',str(p2),'video',time.time(),'render'));self.s.db.commit()
  return a
 def test_a_better_video_takes_the_scheduled_time_of_a_weaker_one(self):
  import publish_plan as pl
  from unittest.mock import patch
  a=self.setup_channel()
  when=time.time()+4*3600
  pid=hub.post(self.s,'vid',[a],'Cím','sz',when=when)['posts'][0]['id'];pl.auto_mark(self.s,[pid])
  pl._best['at']=0
  with patch.object(hub,'videos',return_value=[self.video('vid',60),self.video('vid2',90)]):
   n=pl.rebalance(self.s,time.time())
  self.assertEqual(n,1)
  rows={r['artifact']:r for r in self.s.rows("SELECT artifact,status,scheduled FROM social_posts WHERE account=?",(a,))}
  self.assertNotIn('vid',rows)                      # the weaker one was taken back
  self.assertEqual(rows['vid2']['status'],'scheduled');self.assertAlmostEqual(rows['vid2']['scheduled'],when,delta=1)
 def test_hand_scheduled_posts_and_slots_close_to_the_time_are_never_swapped(self):
  import publish_plan as pl
  from unittest.mock import patch
  a=self.setup_channel()
  hub.post(self.s,'vid',[a],'Cím','sz',when=time.time()+4*3600)            # by hand: not marked
  pl._best['at']=0
  with patch.object(hub,'videos',return_value=[self.video('vid',60),self.video('vid2',95)]):
   self.assertEqual(pl.rebalance(self.s,time.time()),0)
  pid=self.s.db.execute("SELECT id FROM social_posts WHERE account=?",(a,)).fetchone()[0]
  self.s.db.execute("UPDATE social_posts SET scheduled=? WHERE id=?",(time.time()+600,pid));self.s.db.commit();pl.auto_mark(self.s,[pid]);pl._best['at']=0
  with patch.object(hub,'videos',return_value=[self.video('vid',60),self.video('vid2',95)]):
   self.assertEqual(pl.rebalance(self.s,time.time()),0)                     # ten minutes away: on its way out
 def test_the_setting_can_be_switched_off_per_channel(self):
  import publish_plan as pl
  from unittest.mock import patch
  a=self.setup_channel();pl.save(self.s,a,best=False)
  when=time.time()+4*3600;pid=hub.post(self.s,'vid',[a],'Cím','sz',when=when)['posts'][0]['id'];pl.auto_mark(self.s,[pid]);pl._best['at']=0
  with patch.object(hub,'videos',return_value=[self.video('vid',60),self.video('vid2',95)]):
   self.assertEqual(pl.rebalance(self.s,time.time()),0)


class AlwaysBestOrderTests(BestSwapTests):
 def test_the_best_video_takes_the_earliest_time_and_unchecked_ones_free_theirs(self):
  import publish_plan as pl
  from unittest.mock import patch
  a=self.setup_channel()
  p3=self.s.safe_path('universe','renders/c.mp4');p3.write_bytes(b'video');p3.with_suffix('.json').write_text(json.dumps(dict(width=1080,height=1920,duration=30,bytes=5)))
  self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',('vid3','universe','c.mp4',str(p3),'video',time.time(),'render'));self.s.db.commit()
  early,late=time.time()+3*3600,time.time()+7*3600
  ids=[hub.post(self.s,v,[a],'Cím '+v,'sz',when=w)['posts'][0]['id'] for v,w in (('vid',early),('vid2',late))];pl.auto_mark(self.s,ids)
  bad=dict(self.video('vid',70),quality=dict(status='not_verified',note='x'))
  pl._best['at']=0
  with patch.object(hub,'videos',return_value=[bad,self.video('vid2',60),self.video('vid3',90)]):
   pl.rebalance(self.s,time.time())
  rows=self.s.rows("SELECT artifact,scheduled FROM social_posts WHERE account=? AND status='scheduled' ORDER BY scheduled",(a,))
  self.assertEqual([r['artifact'] for r in rows],['vid3','vid2'])          # best first; the unchecked video lost its time
  self.assertAlmostEqual(rows[0]['scheduled'],early,delta=1)


class PublishCheckTests(unittest.TestCase):
 def test_generic_titles_and_streamer_signals_lower_the_rank(self):
  import publish_check as c
  self.assertTrue(c.generic('Ludwig | Livestream Highlight | GTA6'))
  self.assertTrue(c.generic('Top 3 GTA 6 Moments'))
  self.assertFalse(c.generic('Kai Cenat | Zombies Turned Into Freaks | GTA6'))
  ctx=dict(titles={'top 3 gta 6 moments':{'old'}},removed={'ludwig':2},recent={},now=time.time())
  v=dict(id='n',title='Top 3 GTA 6 Moments',creator='Ludwig',quality=dict(status='verified'),score_basis='')
  got=c.assess(v,ctx)
  self.assertEqual(got['block'],[]);self.assertLess(got['factor'],0.3)
  self.assertTrue(c.assess(dict(v,quality=dict(status='not_verified',note='hiányzik')),ctx)['block'])

 def test_a_quote_title_uses_a_whole_clear_line_said_inside_the_clip(self):
  import stream_watch as w
  tr={'segments':[{'start':1,'end':2,'text':' percentage before the heist, so'},{'start':3,'end':4,'text':' No way he just did that!'},{'start':90,'end':91,'text':' Later line said outside!'}]}
  self.assertEqual(w.quote_title(tr,0,30),'"No way he just did that!"')


class OwnerDeletedTests(unittest.TestCase):
 def test_uploads_the_owner_deleted_neither_penalise_nor_pause(self):
  import publish_check as c
  with tempfile.TemporaryDirectory() as d:
   s=Studio(Path(d));hub.schema(s);c.schema(s)
   s.db.execute("INSERT INTO social_removed(post,account,artifact,creator,detected,new) VALUES('p','a','v','ludwig',?,1)",(time.time(),))
   self.assertEqual(c.context(s,'a')['removed'],{'ludwig':1})
   c.owner_deleted(s,'p')
   self.assertEqual(c.context(s,'a')['removed'],{})
   self.assertEqual(c.removed_ids(s),{'p':True})


class JudgeRulesTests(unittest.TestCase):
 def test_talking_head_and_sport_sources_leave_before_the_edit(self):
  from highlight_fallback import game_tracks
  self.assertEqual(game_tracks([dict(content_type='mixed'),dict(content_type='talking_head'),{},dict(content_type='sport'),dict(content_type='gameplay')]),[0,2,4])
 def test_the_archive_judge_trusts_the_platform_category(self):
  import clip_quality,inspect
  src=inspect.getsource(clip_quality.render_review)
  self.assertIn('source_metadata.categories verifies the game',src)
  self.assertTrue(clip_quality.JUDGE_VERSION)
 def test_crude_spanish_lines_never_become_a_title(self):
  import stream_watch as w
  self.assertEqual(w.quote_title({'segments':[{'start':1,'end':2,'text':' ¡Venga a que tu madre te dé teta!'}]},0,30),'')


class ArchiveTests(PublishHubTests):
 def test_archive_restore_and_purge(self):
  import video_archive as va
  a=self.connected('instagram')
  when=time.time()+4*3600;hub.post(self.s,'vid',[a],'Cím','sz',when=when)
  r=hub.dispatch(self.s,'publish_archive',{'project':'universe'})
  self.assertEqual(r['archived'],1)
  self.assertFalse(self.path.exists());self.assertEqual(hub.videos(self.s),[])
  self.assertEqual(self.s.rows("SELECT * FROM social_posts WHERE status='scheduled'"),[])     # its scheduled post was taken back
  b=hub.dispatch(self.s,'publish_archive_list',{})['batches'];self.assertEqual(b[0]['count'],1)
  hub.dispatch(self.s,'publish_archive_restore',{'batch':b[0]['batch']})
  self.assertTrue(self.path.exists());self.assertTrue(self.path.with_suffix('.json').exists());self.assertEqual([v['id'] for v in hub.videos(self.s)],['vid'])
  batch=hub.dispatch(self.s,'publish_archive',{'videos':['vid']})['batch']
  with self.assertRaises(ValueError):hub.dispatch(self.s,'publish_archive_purge',{'batch':batch,'confirm':'igen'})
  out=hub.dispatch(self.s,'publish_archive_purge',{'batch':batch,'confirm':'törlés'})
  self.assertEqual(out['deleted'],1);self.assertFalse((Path(self.temp.name)/'projects/universe/archive').exists())
 def test_a_video_being_uploaded_is_never_archived(self):
  a=self.connected('instagram');hub.post(self.s,'vid',[a],'Cím','sz')
  self.assertEqual(hub.dispatch(self.s,'publish_archive',{'videos':['vid']})['archived'],0);self.assertTrue(self.path.exists())


class CaptionStyleGateTests(unittest.TestCase):
 def test_the_facecam_seam_word_captions_pass_the_style_gate(self):
  import inspect,autonomous,short_style
  self.assertIn("'facecam-seam'):raise",inspect.getsource(autonomous.run_step))
  seam=short_style.caption_preset(dict(safe_box=[0,0,10,10],caption_position='facecam-seam',highlight_color='#fff'))
  self.assertEqual((seam['name'],seam['animation'],seam['timing']),('facecam-seam','word-pop','whisper-words'))


class TitleHygieneTests(unittest.TestCase):
 def test_sexual_bait_is_dropped_and_no_orphan_possessive_is_left(self):
  import stream_watch as w
  self.assertEqual(w.clean_title('Is This A Porno? Speed reacts'),'')
  self.assertEqual(w.streamer_title("'s Most Shocking reaction",'ishowspeed'),'IShowSpeed | Most Shocking reaction | GTA6')
  self.assertEqual(w.quote_title({'segments':[{'start':1,'end':2,'text':' Is this a porno right now?'}]},0,30),'')
 def test_editing_jargon_is_not_a_title(self):
  import stream_watch as w
  self.assertTrue(w.hollow('Source Countdown'));self.assertTrue(w.hollow('Top 3 Moments'));self.assertFalse(w.hollow('Is this even allowed? LOL'))


class FreshFirstTests(BestSwapTests):
 def test_a_fresh_clip_pulls_the_next_time_forward_and_takes_it(self):
  import publish_plan as pl
  from unittest.mock import patch
  a=self.setup_channel()
  far=time.time()+5*3600
  pid=hub.post(self.s,'vid',[a],'Cím','sz',when=far)['posts'][0]['id'];pl.auto_mark(self.s,[pid])
  pl._best['at']=0
  with patch.object(hub,'videos',return_value=[self.video('vid',90,age_h=20),self.video('vid2',80,age_h=0.2)]):
   pl.rebalance(self.s,time.time())
  r=self.s.db.execute("SELECT artifact,scheduled FROM social_posts WHERE id=?",(pid,)).fetchone()
  self.assertEqual(r['artifact'],'vid2')                       # the fresh moment goes first
  self.assertLess(r['scheduled'],time.time()+3600)             # and soon, not in five hours


class VoiceoverTests(unittest.TestCase):
 def data(self):
  return dict(source=dict(metadata=dict(channel='xqc',platform='twitch',url='https://twitch.tv/videos/1')),editorial_quality=dict(moment_reason='xQc panics when the chase ends with his car flipping.'))
 def test_the_teaser_line_is_checked_and_the_description_credits_the_streamer(self):
  import clip_voiceover as vo
  ask=lambda line:(lambda s,j,p,d:{'line':line})
  self.assertEqual(vo.hook_line(None,None,self.data(),ask('xQc thought he had this chase handled')),'xQc thought he had this chase handled')
  self.assertEqual(vo.hook_line(None,None,self.data(),ask('This is insane')),'')                 # hype and too short
  self.assertEqual(vo.hook_line(None,None,dict(self.data(),editorial_quality={}),ask('xQc thought he had this chase handled')),'')   # no evidence, no line
  d=vo.description(self.data(),'xQc thought he had this chase handled')
  self.assertIn('Credit: xqc on Twitch',d);self.assertNotIn('excerpt',d.lower())

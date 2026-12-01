import json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from studio import Studio
import publish_hub as hub

class ProjectFilters(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.s=Studio(Path(self.tmp.name));self.addCleanup(self.s.db.close);hub.schema(self.s)
  self.pid=self.s.create_project('Clip Farm','Clips',pid='orbit-clip-farm-v1')
  self.add('oldclip',self.pid,created=1);self.add('newstory','universe',created=time.time())
 def add(self,aid,pid,created=None):
  p=self.s.safe_path(pid,'renders/'+aid+'.mp4');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'video')
  p.with_suffix('.json').write_text(json.dumps(dict(width=1080,height=1920,duration=30,bytes=5)))
  self.s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',(aid,pid,p.name,str(p),'video',created or time.time(),'render'));self.s.db.commit()
 def test_selected_project_filters_before_global_limit(self):
  self.assertEqual([v['id'] for v in hub.videos(self.s,limit=1,project=self.pid)],['oldclip'])
 def test_inventory_and_scope_are_independent_of_current_project(self):
  with patch('youtube.schedule_upload_refresh'):
   out=hub.dispatch(self.s,'publish_snapshot',dict(video_project=self.pid))
  self.assertEqual(out['selected_project'],self.pid);self.assertEqual([v['id'] for v in out['videos']],['oldclip'])
  self.assertEqual({p['id']:p['total'] for p in out['projects']},{self.pid:1,'universe':1})
 def test_all_projects_and_stale_selection_recover(self):
  with patch('youtube.schedule_upload_refresh'):
   for pid in (None,'deleted-project','all'):
    out=hub.snapshot(self.s,pid);self.assertEqual(out['selected_project'],'all');self.assertEqual(len(out['videos']),2)
 def test_scheduled_and_new_remain_available_without_a_score_filter(self):
  aid=hub.account_add(self.s,'youtube','Clips')['id']
  self.s.db.execute("INSERT INTO social_posts(id,artifact,project,account,platform,status,created,scheduled) VALUES('scheduled','oldclip',?,?,'youtube','scheduled',?,?)",(self.pid,aid,time.time(),time.time()+3600));self.s.db.commit()
  self.add('draft',self.pid)
  got=hub.videos(self.s,project=self.pid)
  self.assertEqual({v['id']:v['state'] for v in got},{'oldclip':'scheduled','draft':'new'})
 def test_inventory_deduplicates_and_excludes_deleted_files(self):
  self.s.db.execute("INSERT INTO artifacts SELECT 'duplicate',project,name,path,kind,created,job FROM artifacts WHERE id='oldclip'");self.s.db.commit()
  self.add('gone',self.pid);self.s.safe_path(self.pid,'renders/gone.mp4').unlink()
  self.assertEqual({p['id']:p['total'] for p in hub.project_inventory(self.s)}[self.pid],1)
 def test_empty_clip_farm_stays_selectable_until_a_new_export_arrives(self):
  self.s.safe_path(self.pid,'renders/oldclip.mp4').unlink()
  snapshot=hub.snapshot(self.s,self.pid)
  self.assertEqual(snapshot['selected_project'],self.pid)
  self.assertEqual(snapshot['videos'],[])
  self.assertEqual({p['id']:p['total'] for p in snapshot['projects']}[self.pid],0)
  self.assertIn('clip',{item['id'] for item in snapshot['types']})
  self.add('fresh',self.pid)
  self.assertEqual([v['id'] for v in hub.snapshot(self.s,self.pid)['videos']],['fresh'])

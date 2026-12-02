"""The starting projects of a fresh ORBIT: their rooms, agents (with prompts), links and a few settings files, nothing else.
No jobs, runs, videos, memories, accounts or schedules travel with them. Used by the public build (seed/projects.json).

A project marked `late` is one added to the public build after people had installed it: an ORBIT that already has
projects gets it once, on its first start after the update. seeded.json remembers it, so a deleted one stays deleted."""
import json,time
from pathlib import Path
SEED=Path(__file__).with_name('seed')/'projects.json'
# Only the real data folder is seeded; a test's temporary ORBIT stays empty unless it asks.
FORCE=False
ROOMS=('id','name','sub','x','y','width','height','decor','floor','wall','accent')
AGENTS=('id','name','role','room','color','prompt','tools')
LINKS=('id','source','target','name','mode','instructions','task','output_kind')

def export(s,projects,files=None,late=()):
 """files: {pid: {relative path: text}} written into the project folder when it is made (never over an existing file)."""
 out=[]
 for pid in projects:
  p=s.db.execute('SELECT id,name,description,kind FROM projects WHERE id=?',(pid,)).fetchone()
  if not p:raise ValueError('Nincs ilyen projekt: '+pid)
  live="id NOT IN (SELECT id FROM agent_archive)"
  out.append(dict(project=dict(p),
   rooms=[{k:r[k] for k in ROOMS} for r in s.rows('SELECT * FROM rooms WHERE project=? AND COALESCE(archived,0)=0',(pid,))],
   agents=[dict({k:r[k] for k in AGENTS},tools=json.loads(r['tools'] or '[]'),model='auto',interval=0) for r in s.rows(f'SELECT * FROM agents WHERE project=? AND {live} ORDER BY name',(pid,))],
   links=[{k:r[k] for k in LINKS} for r in s.rows('SELECT * FROM connections WHERE project=? AND COALESCE(archived,0)=0',(pid,))],
   files=dict((files or {}).get(pid) or {}),late=pid in late))
 return dict(version=1,projects=out)

def _make(s,item,now):
 p=item['project']
 s.db.execute('INSERT INTO projects VALUES(?,?,?,?,?)',(p['id'],p['name'],p.get('description',''),p.get('kind','general'),now))
 for r in item.get('rooms',[]):
  s.db.execute('INSERT OR REPLACE INTO rooms(project,'+','.join(ROOMS)+',archived) VALUES(?,'+','.join('?'*len(ROOMS))+',0)',(p['id'],*[r.get(k) for k in ROOMS]))
 for a in item.get('agents',[]):
  s.db.execute('INSERT OR REPLACE INTO agents(id,project,name,role,model,room,color,prompt,tools,interval,next_run) VALUES(?,?,?,?,?,?,?,?,?,0,0)',
               (a['id'],p['id'],a['name'],a.get('role',''),a.get('model','auto'),a.get('room','bridge'),a.get('color','#8be4ff'),a.get('prompt',''),json.dumps(a.get('tools',[]))))
 for l in item.get('links',[]):
  s.db.execute('INSERT OR REPLACE INTO connections(project,'+','.join(LINKS)+',archived) VALUES(?,'+','.join('?'*len(LINKS))+',0)',(p['id'],*[l.get(k) for k in LINKS]))
 for rel,text in (item.get('files') or {}).items():
  try:target=s.safe_path(p['id'],rel)
  except Exception:continue
  if target.exists():continue
  target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text,encoding='utf-8')

def _record(s,ids):
 path=Path(s.root)/'seeded.json'
 try:done=set(json.loads(path.read_text()))
 except (OSError,ValueError):done=set()
 if not set(ids)-done:return done
 done|=set(ids);path.write_text(json.dumps(sorted(done)))
 return done

def load(s,path=None):
 """Into an empty ORBIT only. Returns how many projects were created."""
 path=path or SEED
 if not Path(path).is_file():return 0
 data=json.loads(Path(path).read_text());made=[];now=time.time()
 for item in data.get('projects',[]):
  if s.db.execute('SELECT 1 FROM projects WHERE id=?',(item['project']['id'],)).fetchone():continue
  _make(s,item,now);made.append(item['project']['id'])
 s.db.commit()
 if made:_record(s,[i['project']['id'] for i in data.get('projects',[])])
 return len(made)

def load_late(s,path=None):
 """The late projects of an updated public build, each once. Returns their ids."""
 path=path or SEED
 if not Path(path).is_file():return []
 try:data=json.loads(Path(path).read_text())
 except ValueError:return []
 late=[i for i in data.get('projects',[]) if i.get('late')]
 if not late:return []
 try:done=set(json.loads((Path(s.root)/'seeded.json').read_text()))
 except (OSError,ValueError):done=set()
 made=[];now=time.time()
 for item in late:
  pid=item['project']['id']
  if pid in done:continue
  if not s.db.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone():_make(s,item,now);made.append(pid)
 s.db.commit()
 _record(s,[i['project']['id'] for i in late])
 return made

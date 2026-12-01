"""Account-specific posting times from comparable early-reach observations.

Observational priorities, never a claim that posting time caused performance.
Without enough evidence the schedule remains evenly spaced around the clock.
"""
import hashlib
import json
import math
import time
from collections import defaultdict
from datetime import datetime

MIN_SAMPLES = 20
MIN_DAYS = 7
_cache = {}
_last = {}


def schema(s):
    s.db.execute('''CREATE TABLE IF NOT EXISTS publish_timing_samples(
        account TEXT,video TEXT,published REAL,measured REAL,views REAL,
        PRIMARY KEY(account,video))''')


def maximum(row):
    import publish_guard
    return 8 if publish_guard.managed(row) else 24


def observe(s, row, report, now=None):
    """Freeze the first successful 24–30 hour measurement of each public post."""
    now = time.time() if now is None else now
    fetched = report.get('fetched')
    if report.get('error') or type(fetched) not in (int,float) or not math.isfinite(fetched) or not 0 <= now-fetched <= 6*3600:
        return 0
    schema(s)
    items = {str(i.get('id')):i for i in (report.get('items') or []) if isinstance(i,dict)}
    changed = 0
    for post in s.rows("SELECT external_id,finished FROM social_posts WHERE account=? AND status='published' AND COALESCE(privacy,'public')='public' AND external_id!='' AND finished BETWEEN ? AND ?", (row['id'],fetched-30*3600,fetched-24*3600)):
        value = items.get(str(post['external_id']),{}).get('views')
        if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
            continue
        changed += s.db.execute('INSERT OR IGNORE INTO publish_timing_samples VALUES(?,?,?,?,?)', (row['id'],str(post['external_id']),post['finished'],fetched,value)).rowcount
    if changed:
        _cache.pop((str(s.root),row['id']),None)
    return changed


def analysis(s, row, now=None):
    from publish_plan import TZ
    now = time.time() if now is None else now
    key = (str(s.root),row['id'])
    hit = _cache.get(key)
    if hit and 0 <= now-hit[0] < 300:
        return hit[1]
    samples = []
    if s.db.execute("SELECT 1 FROM sqlite_master WHERE name='publish_timing_samples'").fetchone():
        samples = s.rows('SELECT * FROM publish_timing_samples WHERE account=? AND published>=? AND measured<=?', (row['id'],now-90*86400,now))
    groups = defaultdict(list)
    days = set()
    for item in samples:
        at = datetime.fromtimestamp(item['published'],TZ)
        days.add(at.date())
        groups[at.hour//3].append((math.log1p(item['views']),at.date()))
    usable = {hour:items for hour,items in groups.items() if len(items)>=3 and len({d for _,d in items})>=2}
    learned = len(samples)>=MIN_SAMPLES and len(days)>=MIN_DAYS and len(usable)>=3 and sum(i['views'] for i in samples)>=100
    scores = {}
    if learned:
        baseline = sum(math.log1p(i['views']) for i in samples)/len(samples)
        for hour,items in usable.items():
            scores[hour] = (sum(v for v,_ in items)/len(items)-baseline)*len(items)/(len(items)+5)
    reason = ('Saját csatorna 24–30 órás elérési mérései alapján, óvatos időablak-prioritással. Az összefüggés nem bizonyít ok-okozatot.' if learned else
              'Még kevés az összehasonlítható adat: egyenletes beosztás, naponta kis időeltolással. Tanuláshoz legalább 20 videó, 7 különböző nap, 3 megmért időablak és a mintában összesen 100 megtekintés szükséges.')
    result = dict(status='learned' if learned else 'collecting',samples=len(samples),days=len(days),required_samples=MIN_SAMPLES,required_days=MIN_DAYS,basis=reason,scores=scores)
    _cache[key] = (now,result)
    return result


def slots(s, row, count):
    import publish_guard
    result = analysis(s,row)
    gap = publish_guard.GAP/60 if publish_guard.managed(row) else 30
    step = 1440/count
    # Leave sixteen minutes for the opposite jitter of neighboring slots.
    shift = (step-gap-16)/2 if count>1 else 720
    scores = result['scores']
    times = []
    for i in range(count):
        center = (1080+i*step)%1440
        candidates = [0]+list(range(-int(max(0,shift)),int(max(0,shift))+1,15)) if scores else [0]
        def rank(offset):
            minute = (center+offset)%1440
            return (scores.get(int(minute//180),0),-abs(offset))
        offset = max(candidates,key=rank)
        minute = int(round((center+offset)%1440))%1440
        times.append('%02d:%02d'%divmod(minute,60))
    return sorted(times),result


def signature(slots):
    return hashlib.sha256(json.dumps(slots).encode()).hexdigest()[:16]


def tick(s, now=None):
    """No network/inference: collect cached reach, refresh only changed future plans."""
    import publish_reach
    import publish_plan
    import publish_guard
    now = time.time() if now is None else now
    key = str(s.root)
    if 0 <= now-_last.get(key,0) < 600:
        return
    _last[key] = now
    for row in s.rows('SELECT * FROM social_accounts'):
        m = publish_plan.meta(row)
        if m.get('scheduling_mode') != 'intelligent':
            continue
        if type(m.get('per_day')) is not int or not 1<=m['per_day']<=maximum(row):
            continue
        observe(s,row,publish_reach.read(s,row['key']),now)
        chosen,_ = slots(s,row,m['per_day'])
        stamp = signature(chosen)
        if m.get('timing_signature') != stamp:
            m['timing_signature'] = stamp
            s.db.execute('UPDATE social_accounts SET meta=? WHERE id=?',(json.dumps(m),row['id']))
            publish_guard.reflow(s,row['id'],keep_minutes=30)
    s.db.commit()

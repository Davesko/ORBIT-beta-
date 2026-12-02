"""Clip Farm cadence and a latched, evidence-based low-reach circuit breaker."""
import hashlib
import json
import time

KEY = 'orbit-clip-farm-v1'
SLOTS = ['06:37', '09:43', '12:47', '15:53', '19:07', '22:19']
LIMIT = 6
GAP = 150 * 60


def managed(row):
    """The Clip Farm channel. Once the owner gives that channel its own rhythm (1 Dec 2026: Shortsfarmer became The Night
    Fixer for the Képtörténet stúdió) it is an ordinary channel: no Clip Farm-only routing, gap or reach breaker."""
    if row['key'] != KEY:
        return False
    try:
        return not isinstance(json.loads(row['meta'] or '{}').get('cadence'), dict)
    except (ValueError, TypeError):
        return True


def intelligent(row):
    try:return json.loads(row['meta'] or '{}').get('scheduling_mode')=='intelligent'
    except (ValueError,TypeError,KeyError):return False


def daily_limit(row):
    if intelligent(row):
        from publish_timing import maximum
        count=json.loads(row['meta']).get('per_day')
        if type(count) is int and 1<=count<=maximum(row):return count
    return LIMIT


def schema(s):
    s.db.execute('CREATE TABLE IF NOT EXISTS publish_guard(account TEXT PRIMARY KEY,held INTEGER DEFAULT 0,reason TEXT DEFAULT "",ack REAL DEFAULT 0,changed REAL DEFAULT 0)')


def state(s, aid):
    schema(s)
    r = s.db.execute('SELECT * FROM publish_guard WHERE account=?', (aid,)).fetchone()
    return dict(r) if r else dict(account=aid, held=0, reason='', ack=0, changed=0)


def evaluate(s, row, now=None):
    now = time.time() if now is None else now
    st = state(s, row['id'])
    if not managed(row) or st['held']:
        return st
    import publish_reach
    data = publish_reach.read(s, row['key'])
    fetched = data.get('fetched')
    if data.get('error') or not isinstance(fetched, (float, int)) or not 0 <= now - fetched <= 6 * 3600:
        return st
    posts = s.rows("SELECT external_id,finished FROM social_posts WHERE account=? AND status='published' AND finished>? AND finished<=? ORDER BY finished DESC LIMIT 3", (row['id'], st['ack'], now - 12 * 3600))
    if len(posts) != 3:
        return st
    items = {str(i.get('id')): i for i in data.get('items', []) if isinstance(i, dict)}
    evidence = []
    for p in posts:
        views = items.get(str(p['external_id']), {}).get('views')
        if fetched < p['finished'] + 12 * 3600 or isinstance(views, bool) or not isinstance(views, (int, float)) or not 0 <= views <= 3:
            return st
        evidence.append(str(int(views)))
    reason = 'Elérésvédelem: 3 legalább 12 órás videó megtekintése: ' + ', '.join(evidence) + '. A publikálás szünetel; ellenőrizd a YouTube Studiót, majd kézzel folytasd.'
    s.db.execute('INSERT OR REPLACE INTO publish_guard VALUES(?,1,?,?,?)', (row['id'], reason, st['ack'], now))
    s.db.commit()
    return state(s, row['id'])


def resume(s, aid):
    import publish_hub as hub
    row = hub.account(s, aid)
    if not managed(row):
        raise ValueError('Ehhez a fiókhoz nincs Clip Farm elérésvédelem.')
    schema(s)
    s.db.execute('INSERT OR REPLACE INTO publish_guard VALUES(?,0,"",?,?)', (aid, time.time(), time.time()))
    s.db.commit()
    reflow(s, aid)
    return dict(message='Folytatva: legfeljebb napi '+str(daily_limit(row))+' videó. Három új, megmért videó után a védelem ismét ellenőriz.')


def slot(row, day, hhmm):
    from publish_plan import TZ
    from datetime import datetime
    h, m = map(int, hhmm.split(':'))
    at = datetime(day.year, day.month, day.day, h, m, tzinfo=TZ).timestamp()
    if managed(row) or intelligent(row):
        key = (row['id'] + day.isoformat() + hhmm).encode()
        at += (int(hashlib.sha256(key).hexdigest()[:8], 16) % 17 - 8) * 60
    return at


def busy(s, row):
    if not managed(row):
        return []
    return [r['at'] for r in s.rows("SELECT COALESCE(finished,scheduled,created) AS at FROM social_posts WHERE account=? AND status IN ('published','queued','uploading')", (row['id'],))]


def allowed(s, row, post_id=None, now=None):
    if not managed(row) and not intelligent(row):
        return True
    now = time.time() if now is None else now
    if evaluate(s, row, now)['held']:
        return False
    from datetime import datetime
    from publish_plan import TZ
    ats = [r['at'] for r in s.rows("SELECT COALESCE(finished,scheduled,created) AS at FROM social_posts WHERE account=? AND id!=? AND status IN ('published','queued','uploading')", (row['id'], post_id or ''))]
    gap=GAP if managed(row) else 1800
    return sum(datetime.fromtimestamp(t, TZ).date() == datetime.fromtimestamp(now, TZ).date() for t in ats) < daily_limit(row) and all(abs(now-t) >= gap for t in ats)


def reflow(s, aid, keep_minutes=0):
    """Preserve every scheduled video, but replace the old cadence; in-flight uploads stay untouched."""
    import publish_plan
    now=time.time()
    condition=" AND (scheduled>? OR scheduled<?)" if keep_minutes else ''
    args=(aid,now+keep_minutes*60,now) if keep_minutes else (aid,)
    posts = s.rows("SELECT id FROM social_posts WHERE account=? AND status='scheduled'"+condition+" ORDER BY scheduled,created,id", args)
    try:
        s.db.executemany("UPDATE social_posts SET status='policy_reflow' WHERE id=?",[(p['id'],) for p in posts])
        taken = []
        for p in posts:
            at = publish_plan.next_slot(s, aid, taken=taken)
            taken.append(at)
            s.db.execute('UPDATE social_posts SET scheduled=? WHERE id=?', (at, p['id']))
        s.db.execute("UPDATE social_posts SET status='scheduled' WHERE account=? AND status='policy_reflow'", (aid,))
        s.db.commit()
    except Exception:
        s.db.rollback()
        raise
    return len(posts)


def configure(s):
    schema(s)
    for row in s.rows('SELECT * FROM social_accounts'):
        if not managed(row):
            continue
        m = json.loads(row['meta'] or '{}')
        if m.get('reach_cadence_version') == 1:
            continue
        m.update(slots=SLOTS, auto=True, reach_cadence_version=1)
        s.db.execute('UPDATE social_accounts SET meta=? WHERE id=?', (json.dumps(m), row['id']))
        # Reflow commits the metadata and the timetable atomically.
        reflow(s, row['id'])

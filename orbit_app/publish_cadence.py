"""A channel's own rhythm (owner, 25 Nov 2026, Stick vs. Stuck): a long video every N days at one fixed time, and promo Shorts
cut from those long videos at random times of the day, first one a day, later two.

The general planner (publish_plan) fills fixed daily slots with any video type; this rhythm needs two separate tracks, so an
account with a `cadence` in its meta is planned here only (its `types` stay empty, which keeps the general planner away).
Nothing is ever posted early: every post is a normal scheduled social_posts row that publish_hub.tick sends at its time."""
import json
import random
import re
import time
from datetime import date, datetime, timedelta

from publish_plan import TZ

DEFAULT = dict(long_every_days=2, long_at='18:00', short_start=1, short_after=2, ramp_after_days=14,
               short_window=['09:00', '23:00'], short_gap_minutes=120, ahead_days=2, privacy='public', on=True,
               min_long_seconds=0, min_score=70)
PROMO = re.compile(r'^stickman-([0-9a-f]{32})-promo(\d+)$')
# a long episode of the animation studio (stickman-<run>) or of the Képtörténet stúdió (still-<run>, The Night Fixer, 1 Dec 2026)
LONG = re.compile(r'^(?:stickman|still)-([0-9a-f]{32})$')
STILL = re.compile(r'^still-[0-9a-f]{32}$')


def meta(row):
    try:
        return json.loads(row['meta'] or '{}')
    except (ValueError, TypeError):
        return {}


def config(row):
    c = meta(row).get('cadence')
    if not isinstance(c, dict):
        return None
    out = dict(DEFAULT, **{k: v for k, v in c.items() if k in DEFAULT or k in ('project', 'anchor')})
    out['anchor'] = date.fromisoformat(str(out.get('anchor') or datetime.now(TZ).date().isoformat()))
    return out


def save(s, aid, project, **changes):
    """Turns the rhythm on for one account (or changes it). The general planner is kept away from this channel."""
    import publish_hub as hub
    row = hub.account(s, aid)
    m = meta(row)
    c = dict(m.get('cadence') or {}, project=project, **{k: v for k, v in changes.items() if k in DEFAULT or k == 'anchor'})
    c.setdefault('anchor', datetime.now(TZ).date().isoformat())
    m.update(cadence=c, types=[], auto=False)
    for k in ('slots', 'per_day', 'scheduling_mode', 'timing_signature', 'reach_cadence_version'):
        m.pop(k, None)       # an old daily-slot schedule (e.g. the former Clip Farm channel) must not limit the rhythm
    s.db.execute('UPDATE social_accounts SET meta=? WHERE id=?', (json.dumps(m), aid))
    s.db.commit()
    return config(hub.account(s, aid))


def at(d, hhmm):
    h, mi = map(int, hhmm.split(':'))
    return datetime(d.year, d.month, d.day, h, mi, tzinfo=TZ).timestamp()


def is_long_day(c, d):
    return (d - c['anchor']).days % max(1, int(c['long_every_days'])) == 0


def shorts_per_day(c, d):
    return int(c['short_after'] if (d - c['anchor']).days >= int(c['ramp_after_days']) else c['short_start'])


def short_times(c, aid, d, n, avoid):
    """n random times in the window, the same ones every time this day is planned (seeded), apart from each other and the long."""
    r = random.Random(f'{aid}:{d.isoformat()}')
    lo, hi = at(d, c['short_window'][0]), at(d, c['short_window'][1])
    gap = int(c['short_gap_minutes']) * 60
    for _ in range(400):
        picks = sorted(r.uniform(lo, hi) for _ in range(n))
        everything = sorted(picks + list(avoid))
        if all(b - a >= gap for a, b in zip(everything, everything[1:])):
            return [round(p / 60) * 60 for p in picks]
    return []


def run_of(path_stem):
    m = PROMO.match(path_stem) or LONG.match(path_stem)
    return m.group(1) if m else None


def pool(s, c):
    """The project's checked, unposted videos split into the two tracks."""
    import publish_hub as hub
    longs, promos = [], []
    for v in hub.videos(s, project=c['project']):
        row = s.db.execute('SELECT path FROM artifacts WHERE id=?', (v['id'],)).fetchone()
        stem = (row['path'] if row else '').rsplit('/', 1)[-1].rsplit('.', 1)[0]
        if v['hidden']:
            continue
        if STILL.match(stem):
            # the still studio has no maker's 'verified' mark: its own render check feeds the score (publish_library.evidence)
            if v['short'] is False and (v.get('score') or 0) >= float(c['min_score']) and (v.get('duration') or 0) >= float(c['min_long_seconds']):
                longs.append(dict(v, run=run_of(stem)))
            continue
        if not v.get('quality') or v['quality'].get('status') != 'verified':
            continue
        if LONG.match(stem) and v['short'] is False and (v.get('duration') or 0) >= float(c['min_long_seconds']):
            longs.append(dict(v, run=run_of(stem)))
        elif PROMO.match(stem) and v['short'] is not False:
            promos.append(dict(v, run=run_of(stem), part=int(PROMO.match(stem).group(2))))
    return longs, promos


def want_promos(s, project, run, reason):
    """Owner, 25 Nov: promo Shorts are made only for a long video that surely goes out (scheduled here) or is out.
    Scheduling happens `ahead_days` before the slot, so the promos are ready long before the first one may follow it."""
    if not run or (s.root / 'projects' / project / 'renders' / f'still-{run}.mp4').exists():
        return None          # promo Shorts exist only for the animation studio's episodes, not the Képtörténet stúdió's
    try:
        import stickman_studio
        return stickman_studio.request_promos(s, project, run, reason)
    except Exception:
        return None          # a promo that cannot be queued never stops the channel's posts


def plan(s, aid, now=None, dry=False):
    """Fills the next `ahead_days` days of the rhythm. Already scheduled posts are never moved. Returns what was (or would be) queued."""
    import publish_hub as hub
    row = hub.account(s, aid)
    c = config(row)
    if not c or not c.get('on') or not c.get('project'):
        return []
    if (hub.youtube_state(s, row)['status'] if row['platform'] == 'youtube' else row['status']) != 'connected':
        return []
    now = now or time.time()
    posts = s.rows("SELECT p.artifact,p.status,COALESCE(p.scheduled,p.finished,p.created) t,a.path FROM social_posts p LEFT JOIN artifacts a ON a.id=p.artifact "
                   "WHERE p.account=? AND p.status IN ('scheduled','queued','uploading','published')", (aid,))
    used = {p['artifact'] for p in posts}
    when_out = {}                      # run -> when its long video is (or will be) out on this channel
    taken = []
    for p in posts:
        stem = (p['path'] or '').rsplit('/', 1)[-1].rsplit('.', 1)[0]
        if LONG.match(stem):
            when_out[run_of(stem)] = min(when_out.get(run_of(stem), p['t']), p['t'])
        taken.append(p['t'])
    if not dry:
        for p in posts:
            stem = (p['path'] or '').rsplit('/', 1)[-1].rsplit('.', 1)[0]
            if LONG.match(stem):
                want_promos(s, c['project'], run_of(stem), 'published' if p['status'] == 'published' else 'scheduled')
    longs, promos = pool(s, c)
    longs = [v for v in longs if v['id'] not in used]
    promos = [v for v in promos if v['id'] not in used]
    longs.sort(key=lambda v: (-v['score'], v['created']))
    made = []
    today = datetime.fromtimestamp(now, TZ).date()
    for offset in range(int(c['ahead_days']) + 1):
        d = today + timedelta(days=offset)
        day_posts = [t for t in taken if datetime.fromtimestamp(t, TZ).date() == d]
        long_at = at(d, c['long_at'])
        has_long = any(abs(t - long_at) < 60 for t in day_posts)
        if is_long_day(c, d) and not has_long and long_at > now + 600 and longs:
            v = longs.pop(0)
            made.append(dict(kind='long', video=v, when=long_at))
            when_out[v['run']] = long_at
            taken.append(long_at)
        want = shorts_per_day(c, d)
        have = sum(1 for t in day_posts if abs(t - long_at) >= 60)
        if have >= want:
            continue
        avoid = ([long_at] if is_long_day(c, d) else []) + day_posts
        times = [t for t in short_times(c, aid, d, want - have, avoid) if t > now + 600]
        for t in times:
            # a promo only after its own long video is out (or goes out before it); newest long video first, its parts in order
            ready = [v for v in promos if v['run'] in when_out and when_out[v['run']] + 3600 <= t]
            if not ready:
                break
            ready.sort(key=lambda v: (-when_out[v['run']], v['part']))
            v = ready[0]
            promos.remove(v)
            made.append(dict(kind='short', video=v, when=t))
            taken.append(t)
    if dry:
        return made
    out = []
    for item in made:
        v = item['video']
        try:
            r = hub.post(s, v['id'], [aid], v['title'], v.get('caption') or '', privacy=c['privacy'], made_for_kids=False, when=item['when'])
            out.append(dict(kind=item['kind'], when=item['when'], title=v['title'], post=(r['posts'] or [{}])[0].get('id')))
            if item['kind'] == 'long':
                want_promos(s, c['project'], v['run'], 'scheduled')
        except ValueError as error:
            out.append(dict(kind=item['kind'], when=item['when'], title=v['title'], error=str(error)))
    return out


_last = {'at': 0}


def tick(s, now=None):
    """Called by publish_hub.tick (every few minutes, never during the master pause); plans at most every 10 minutes."""
    now = now or time.time()
    if now - _last['at'] < 600:
        return 0
    _last['at'] = now
    n = 0
    for row in s.rows('SELECT * FROM social_accounts'):
        if config(row):
            try:
                n += len([x for x in plan(s, row['id'], now) if x.get('post')])
            except Exception:
                pass        # one channel's planning error never stops another channel or the scheduled posts
    return n


def describe(c):
    if not int(c['short_start']) and not int(c['short_after']):
        return f"{c['long_every_days']} naponta 1 hosszú videó {c['long_at']}-kor; promó Short nincs"
    return (f"{c['long_every_days']} naponta 1 hosszú videó {c['long_at']}-kor; promó Shortok véletlen időben "
            f"{c['short_window'][0]}–{c['short_window'][1]} között, naponta {c['short_start']}, "
            f"{(c['anchor'] + timedelta(days=int(c['ramp_after_days']))).strftime('%m. %d.')}-től {c['short_after']}")

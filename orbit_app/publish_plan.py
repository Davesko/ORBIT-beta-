"""Per-channel scheduling for the Publikálás page.

Every account (channel) has its own posting times ("slots"), a daily limit and the video types it takes. The planner
only PROPOSES: it fills each channel's next free slots with videos of the types that channel takes, and nothing is
queued until the owner confirms the proposal (publish_plan_apply). The same video on several channels is staggered by
at least two hours so one upload never competes with its own copy.
"""
import json, re, time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Europe/Budapest')       # the posting times are Budapest time, summer time included, on whatever Mac or zone ORBIT runs (audit 17 Nov)

DEFAULT_SLOTS = dict(youtube=['18:00'], instagram=['19:00'], tiktok=['20:00'], facebook=['12:00'])
STAGGER = 2 * 3600


def meta(row):
    try:
        return json.loads(row['meta'] or '{}')
    except ValueError:
        return {}


def settings(s, row, types_from_routes=None):
    m = meta(row)
    slots = [x for x in (m.get('slots') or DEFAULT_SLOTS.get(row['platform'], ['18:00'])) if re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', str(x))]
    types = m.get('types')
    if types is None:
        types = types_from_routes or []
    slots = sorted(set(slots)) or ['18:00']
    if m.get('scheduling_mode') == 'intelligent':
        import publish_timing
        count=m.get('per_day',1)
        count=count if type(count) is int and 1<=count<=publish_timing.maximum(row) else 1
        slots,analysis=publish_timing.slots(s,row,count)
        return dict(slots=slots,per_day=count,types=list(types),auto=m.get('auto') is True,best=m.get('best') is not False,
                    scheduling_mode='intelligent',max_per_day=publish_timing.maximum(row),timing={k:v for k,v in analysis.items() if k!='scores'})
    limit = m.get('per_day')
    limit = min(limit, len(slots)) if type(limit) is int and limit > 0 else len(slots)
    import publish_timing
    return dict(slots=slots, per_day=limit, types=list(types), auto=m.get('auto') is True, best=m.get('best') is not False,
                scheduling_mode='manual',max_per_day=publish_timing.maximum(row),timing=dict(status='manual',samples=0,basis='A korábban megadott időpontok. Napi darabszám mentésével intelligens ütemezésre válthatsz.'))


def parse_slots(items):
    """Posting times from whatever the owner typed or pasted: '00:00, 02:00, 4:00;06.00', a list, trailing commas - all fine."""
    if isinstance(items, str):
        items = re.split(r'[,;\s]+', items)
    out = set()
    for x in items or []:
        m = re.fullmatch(r'(\d{1,2})[:.](\d{2})', str(x).strip())
        if m and int(m[1]) <= 23 and int(m[2]) <= 59:
            out.add('%02d:%02d' % (int(m[1]), int(m[2])))
    return sorted(out)


def every_slots(hours, start='00:00', end='23:59'):
    """'Every 2 hours from 00:00 to 22:00' as a list of times (hours may be 0.5 steps, 0.5-12)."""
    first, last = parse_slots([start]) or ['00:00'], parse_slots([end]) or ['23:59']
    if not isinstance(hours, (int, float)) or isinstance(hours, bool) or not 0.5 <= hours <= 12:
        raise ValueError('Az időköz 0,5 és 12 óra között lehet.')
    t = int(first[0][:2]) * 60 + int(first[0][3:])
    stop = int(last[0][:2]) * 60 + int(last[0][3:])
    out = []
    while t <= stop and len(out) < 48:
        out.append('%02d:%02d' % divmod(t, 60))
        t += int(round(hours * 60))
    return out


def save(s, aid, slots=None, per_day=None, types=None, every=None, auto=None, best=None):
    import publish_hub as hub
    import publish_library as lib
    row = hub.account(s, aid)
    m = meta(row)
    old_mode,old_count=m.get('scheduling_mode'),m.get('per_day')
    if isinstance(every, dict):
        slots = every_slots(every.get('hours'), every.get('start') or '00:00', every.get('end') or '23:59')
    if slots is not None:
        clean = parse_slots(slots)
        if not 1 <= len(clean) <= 48:
            raise ValueError('Adj meg 1–48 közzétételi időpontot (ÓÓ:PP), vesszővel elválasztva, vagy válaszd a „minden N órában” lehetőséget.')
        m['slots'] = clean
        m['scheduling_mode']='manual'
        if per_day is None:
            m.pop('per_day', None)          # the daily limit follows the number of times until the owner sets it
    if per_day is not None:
        if type(per_day) is not int or not 1 <= per_day <= 48:
            raise ValueError('A napi korlát 1–48 videó lehet.')
        m['per_day'] = per_day
        if slots is None and every is None:
            import publish_timing
            if per_day>publish_timing.maximum(row):
                raise ValueError('Ezen a csatornán legfeljebb '+str(publish_timing.maximum(row))+' videó/nap állítható a szükséges posztközök mellett.')
            m['scheduling_mode']='intelligent'
            m['auto']=True
            if not m.get('types'):m['types']=list(lib.TYPE_IDS)
            provisional=dict(row,meta=json.dumps(m))
            chosen,_=publish_timing.slots(s,provisional,per_day)
            m['timing_signature']=publish_timing.signature(chosen)
    if auto is not None:
        m['auto'] = auto is True
    if best is not None:
        m['best'] = best is True
    if types is not None:
        if not isinstance(types, list) or set(types) - set(lib.TYPE_IDS):
            raise ValueError('Ismeretlen videótípus.')
        m['types'] = types
    retimed=0
    try:
        s.db.execute('UPDATE social_accounts SET meta=? WHERE id=?', (json.dumps(m), aid))
        if m.get('scheduling_mode')=='intelligent' and (old_mode!='intelligent' or old_count!=m['per_day']):
            import publish_guard
            retimed=publish_guard.reflow(s,aid,keep_minutes=30)
        s.db.commit()
    except Exception:
        s.db.rollback()
        raise
    got = settings(s, hub.account(s, aid))
    return dict(message=('Mentve: '+str(got['per_day'])+' videó/nap, automatikusan választott időpontokkal.' if got['scheduling_mode']=='intelligent' else 'Mentve: ' + str(len(got['slots'])) + ' időpont naponta, legfeljebb ' + str(got['per_day']) + ' videó.'), slots=got['slots'], per_day=got['per_day'],retimed=retimed)


def busy_times(s, aid, since):
    return [r['at'] for r in s.rows("SELECT COALESCE(finished,scheduled,created) at FROM social_posts WHERE account=? AND COALESCE(finished,scheduled,created)>? AND status IN ('scheduled','queued','uploading','published')", (aid, since - 86400))]


def next_slot(s, aid, after=0, taken=()):
    import publish_hub as hub
    row = hub.account(s, aid)
    st = settings(s, row)
    start = max(time.time() + 300, after)
    import publish_guard as guard
    busy = busy_times(s, aid, start) + list(taken)
    from collections import Counter
    from bisect import bisect_left
    busy.sort()
    counts=Counter(datetime.fromtimestamp(at,TZ).date() for at in busy)
    if guard.managed(row):
        st['per_day'] = min(st['per_day'], guard.daily_limit(row))
    day = datetime.fromtimestamp(start, TZ).date()
    for offset in range(75):
        d = day + timedelta(days=offset)
        for hhmm in st['slots']:
            at = guard.slot(row, d, hhmm)
            # Midnight jitter can land on the previous calendar day. Count the
            # actual Budapest date, otherwise that day can receive a seventh post.
            actual_day = datetime.fromtimestamp(at, TZ).date()
            count = counts[actual_day]
            if at < start or count >= st['per_day']:
                continue
            index=bisect_left(busy,at)
            if any(abs(at-b)<(guard.GAP if guard.managed(row) else 1800) for b in busy[max(0,index-1):index+1]):
                continue
            return at
    raise ValueError('Nincs szabad időpont a következő 75 napban.')


FRESH_HOURS = 2.0          # a clip made within this window counts as a live moment: first mover wins (23 Nov 2026)


def freshness(v, now=None):
    """Stream moments go stale: a clip loses half its pull every two days (never below 35 %), so a slightly weaker but fresh one
    can go first. A clip of the last two hours gets a first-mover boost: hundreds of channels post the same moment, the first
    ones get the views."""
    if v.get('type') != 'clip':
        return 1.0
    age_h = max(0.0, ((now or time.time()) - (v.get('created') or 0)) / 3600)
    return max(0.35, 0.5 ** (age_h / 48)) * (1.3 if age_h < FRESH_HOURS else 1.0)


def is_fresh(v, now=None):
    return v.get('type') == 'clip' and (now or time.time()) - (v.get('created') or 0) < FRESH_HOURS * 3600


def pull_forward(s, acc, vids, now, floor):
    """A fresh checked clip should not wait hours for the next fixed time: the channel's next ORBIT-filled time is moved
    as early as the posting gap and the daily limit allow (at least 10 minutes from now). Returns True when it moved."""
    import publish_hub as hub
    import publish_guard as guard
    import publish_check as check
    account = hub.account(s, acc['id'])
    ctx = check.context(s, acc['id'], now)
    used = {r['artifact'] for r in s.rows("SELECT artifact FROM social_posts WHERE account=? AND status IN ('queued','uploading','published')", (acc['id'],))}
    if not any(is_fresh(v, now) and v['id'] not in used and eligible(v, floor) and not check.assess(v, ctx)['block']
               and accepts_project(account, v.get('project')) and v['type'] in acc['types'] for v in vids):
        return False
    first = s.db.execute("SELECT p.id,p.scheduled FROM social_posts p JOIN social_auto a ON a.post=p.id WHERE p.account=? AND p.status='scheduled' AND p.scheduled>? ORDER BY p.scheduled LIMIT 1", (acc['id'], now + 600)).fetchone()
    if not first or first['scheduled'] - now < 3600:
        return False
    gap = guard.GAP if guard.managed(account) else 1800
    last = s.db.execute("SELECT MAX(COALESCE(finished,scheduled,created)) t FROM social_posts WHERE account=? AND status IN ('published','queued','uploading')", (acc['id'],)).fetchone()['t'] or 0
    at = max(now + 900, last + gap)          # past the 10-minute "on its way out" window, so the ordering still applies
    if at > first['scheduled'] - 1800:
        return False
    day = datetime.fromtimestamp(at, TZ).date()
    st = settings(s, account)
    limit = min(st['per_day'], guard.daily_limit(account)) if guard.managed(account) else st['per_day']
    taken = sum(datetime.fromtimestamp(r['t'], TZ).date() == day for r in s.rows(
        "SELECT COALESCE(finished,scheduled,created) t FROM social_posts WHERE account=? AND status IN ('published','queued','uploading','scheduled') AND id!=?", (acc['id'], first['id'])))
    if taken >= limit:
        return False
    s.db.execute('UPDATE social_posts SET scheduled=? WHERE id=?', (at, first['id']))
    s.db.commit()
    return True


def eligible(video, floor):
    quality = video.get('quality')
    return (not video['hidden'] and not video.get('retention_pending') and video.get('score',0)>=floor
            and (not quality or quality['status']=='verified'))


def accepts_project(account, project):
    from publish_guard import KEY, managed
    return not managed(account) or project == KEY


def is_misrouted(s, account, post):
    return (not accepts_project(account, post['project'])
            and s.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='social_auto'").fetchone()
            and s.db.execute('SELECT 1 FROM social_auto WHERE post=?',(post['id'],)).fetchone())


def cancel_misrouted(s, now):
    """Free slots occupied by old automatic posts from another project."""
    from publish_guard import KEY
    if not s.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='social_auto'").fetchone():
        return 0
    return s.db.execute("""UPDATE social_posts SET status='cancelled',finished=?,error=?
        WHERE status='scheduled' AND account IN (SELECT id FROM social_accounts WHERE key=? AND meta NOT LIKE '%"cadence"%')
        AND project!=? AND id IN (SELECT post FROM social_auto)""",
        (now,'Automatikus ütemezés visszavonva: a Clip Farm-csatorna csak a Clip Farm videóit fogadja.',KEY,KEY)).rowcount


def suggest(s, days=7, per_account=None, only=None):
    """A proposal: for every connected channel, the next free slots filled with videos of the types it takes."""
    import publish_hub as hub
    accs = [a for a in hub.accounts(s) if a['status'] == 'connected' and (only is None or a['id'] in only)]
    floor = max(40,auto_settings(s)['min_score'])
    # Best first: the highest-scored video takes the next free slot. A video below the floor or an unchecked story is never proposed.
    vids = [v for v in hub.videos(s) if eligible(v,floor)]
    import publish_check as check
    horizon = time.time() + days * 86400
    taken_by_video, taken_by_account, items = {}, {}, []
    for a in accs:
        if not a['types']:
            continue
        account = hub.account(s,a['id'])
        ctx = check.context(s, a['id'])
        mine = sorted([v for v in vids if not check.assess(v, ctx)['block']], key=lambda v: (-rank_of(v, time.time(), ctx), -(v.get('created') or 0)))
        count = 0
        limit = per_account or min(300, max(14, len(a['slots']) * days))
        for v in mine:
            if count >= limit:
                break
            if not accepts_project(account,v.get('project')) or v['type'] not in a['types'] or (a['platform'] != 'youtube' and v['short'] is False):
                continue
            if any(p['account'] == a['id'] and p['status'] in ('queued', 'uploading', 'scheduled', 'published', 'removed') for p in v['posts']):
                continue
            try:
                at = next_slot(s, a['id'], after=taken_by_video.get(v['id'], 0) + STAGGER if v['id'] in taken_by_video else 0, taken=taken_by_account.get(a['id'], ()))
            except ValueError:
                break
            if at > horizon:
                break
            taken_by_account.setdefault(a['id'], []).append(at)
            taken_by_video[v['id']] = max(at, taken_by_video.get(v['id'], 0))
            text = v['variants'].get(a['platform']) or dict(title=v['title'], caption=v['caption'])
            items.append(dict(video=v['id'], video_title=v['title'] or v['name'], type=v['type'], score=v.get('score', 0), account=a['id'], account_label=a['label'], platform=a['platform'],
                              when=at, title=text['title'], caption=text['caption']))
            count += 1
    items.sort(key=lambda i: i['when'])
    return dict(items=items, days=days)


def apply(s, items):
    """The owner confirmed the proposal (possibly edited): queue every entry with its own time and text."""
    import publish_hub as hub
    if not isinstance(items, list) or not 1 <= len(items) <= 600:
        raise ValueError('Nincs elfogadható ütemezési tétel.')
    done, failed, ids = 0, [], []
    by_video = {}
    for it in items:
        by_video.setdefault(str(it.get('video')), []).append(dict(account=it.get('account'), when=it.get('when'), title=it.get('title'), caption=it.get('caption')))
    for vid, plan in by_video.items():
        for entry in plan:
            try:
                out = hub.post(s, vid, None, '', '', 'public', False, None, plan=[entry], accept_unverified=False)
                done += sum(not p['existing'] for p in out['posts'])
                ids.extend(p['id'] for p in out['posts'] if not p['existing'])
            except ValueError as error:
                failed.append(str(error)[:160])
    msg = str(done) + ' közzététel ütemezve.' + (' Nem sikerült: ' + str(len(failed)) + ' (' + failed[0] + ')' if failed else '')
    return dict(message=msg, done=done, failed=failed, ids=ids)


def reschedule(s, post_id, when):
    p = s.db.execute('SELECT * FROM social_posts WHERE id=?', (str(post_id),)).fetchone()
    if not p or p['status'] != 'scheduled':
        raise ValueError('Csak ütemezett közzététel időpontja módosítható.')
    when = float(when)
    if not time.time() + 30 <= when <= time.time() + 90 * 86400:
        raise ValueError('Az új időpont a következő 90 napban legyen.')
    s.db.execute('UPDATE social_posts SET scheduled=? WHERE id=?', (when, p['id']))
    s.db.commit()
    return dict(message='Időpont módosítva.')


def calendar(s, days=60):
    import publish_hub as hub
    names = {}
    for p in s.rows("SELECT * FROM social_posts WHERE (status IN ('scheduled','queued','uploading') OR (status IN ('published','failed') AND COALESCE(finished,created)>?)) ORDER BY COALESCE(scheduled,finished,created)", (time.time() - 14 * 86400,)):
        a = s.db.execute('SELECT label FROM social_accounts WHERE id=?', (p['account'],)).fetchone()
        v = s.db.execute('SELECT name,project FROM artifacts WHERE id=?', (p['artifact'],)).fetchone()
        names[p['id']] = dict(id=p['id'], video=p['artifact'], account=p['account'], account_label=a['label'] if a else '?', platform=p['platform'], status=p['status'],
                              when=p['scheduled'] or p['finished'] or p['created'], title=p['title'] or (v['name'] if v else ''), url=p['url'], error=p['error'])
    return list(names.values())


# ---------------------------------------------------------------- automatic scheduling (off until the owner switches it on)

AUTO_FILE = 'publish-auto.json'
_auto = {'at': 0}


def auto_settings(s):
    try:
        data = json.loads((s.root / AUTO_FILE).read_text())
    except (OSError, ValueError):
        data = {}
    floor = data.get('min_score')
    return dict(enabled=data.get('enabled') is True, min_score=int(floor) if isinstance(floor, (int, float)) and not isinstance(floor, bool) and 0 <= floor <= 100 else 55,
                ahead_hours=int(data.get('ahead_hours') or 24))


def auto_save(s, enabled=None, min_score=None, account=None):
    """enabled switches the automatic scheduling of ONE channel (account) or, without account, of all channels; min_score is the same for all."""
    import publish_hub as hub
    hub.schema(s)
    cur = auto_settings(s)
    if min_score is not None:
        if not isinstance(min_score, (int, float)) or isinstance(min_score, bool) or not 0 <= min_score <= 100:
            raise ValueError('A legalacsonyabb pontszám 0-100 lehet.')
        cur['min_score'] = int(min_score)
    if enabled is not None:
        for row in s.rows("SELECT id FROM social_accounts" + (" WHERE id=?" if account else ''), ((account,) if account else ())):
            save(s, row['id'], auto=enabled is True)
    cur['enabled'] = any(settings(s, r)['auto'] for r in s.rows('SELECT * FROM social_accounts'))
    (s.root / AUTO_FILE).write_text(json.dumps(dict(min_score=cur['min_score'], enabled=cur['enabled'], ahead_hours=cur['ahead_hours'])))
    _auto['at'] = 0
    return dict(auto=cur, message='Automatikus ütemezés: ' + ('be van kapcsolva.' if cur['enabled'] else 'ki van kapcsolva.'))


def auto_accounts(s):
    return [r['id'] for r in s.rows('SELECT * FROM social_accounts') if settings(s, r)['auto']]


def upcoming(s, aid, vids, n=8):
    """The channel's next n times: what is scheduled there (with the video's score) and which times are still empty."""
    import publish_hub as hub
    now = time.time()
    score = {v['id']: v for v in vids}
    rows = []
    for p in s.rows("SELECT id,artifact,title,status,scheduled FROM social_posts WHERE account=? AND status IN ('scheduled','queued','uploading') AND COALESCE(scheduled,?)>? ORDER BY COALESCE(scheduled,?) LIMIT ?", (aid, now, now - 60, now, n)):
        v = score.get(p['artifact']) or {}
        rows.append(dict(when=p['scheduled'] or now, post=p['id'], title=p['title'] or v.get('title') or '', status=p['status'], score=v.get('score')))
    taken, at = [], now
    for _ in range(n):
        try:
            at = next_slot(s, aid, after=at + 1, taken=taken)
        except ValueError:
            break
        taken.append(at)
        rows.append(dict(when=at, post=None, title='', status='empty', score=None))
    rows.sort(key=lambda r: r['when'])
    return rows[:n]


def fill(s, aid):
    """One click: the best-scored checked videos go to this channel's empty next times (nothing is posted before its time)."""
    out = apply(s, [i for i in suggest(s, days=3, only={aid})['items'] if i['when'] <= time.time() + 3 * 86400][:48])
    auto_mark(s, out.get('ids', []))
    out['message'] = (str(out['done']) + ' videó ütemezve erre a csatornára.') if out['done'] else 'Nincs mit ütemezni: egy ' + str(auto_settings(s)['min_score']) + ' pont feletti, ellenőrzött videó sem vár, vagy minden időpont foglalt.'
    return out


def auto_mark(s, ids):
    s.db.execute('CREATE TABLE IF NOT EXISTS social_auto(post TEXT PRIMARY KEY,created REAL)')
    for i in ids:
        s.db.execute('INSERT OR IGNORE INTO social_auto VALUES(?,?)', (i, time.time()))
    s.db.commit()


def auto_cancel_future(s, now, keep_minutes=30):
    """Posts the automatic planner scheduled and that are still more than half an hour away are taken back, so the slot goes to the best
    video of the moment (a better one may have been made and checked since). A post closer than that stays: it is on its way out."""
    s.db.execute('CREATE TABLE IF NOT EXISTS social_auto(post TEXT PRIMARY KEY,created REAL)')
    import publish_hub as hub
    n = 0
    for r in s.rows("SELECT p.id FROM social_posts p JOIN social_auto a ON a.post=p.id WHERE p.status='scheduled' AND p.scheduled>?", (now + keep_minutes * 60,)):
        try:
            hub.cancel(s, r['id'])
            n += 1
        except ValueError:
            pass
    return n


def auto_tick(s, now=None):
    """With the switch on, every channel's next slots (within `ahead_hours`) are filled with the best-scored unposted videos.
    The pool is large (many Shorts are made, few are posted): whenever the pool changes the not-yet-close slots are planned again, so each slot
    goes to the best checked video there is at that time. Each video goes once per channel, in the channel's own times and daily limit."""
    now = now or time.time()
    import publish_timing
    publish_timing.tick(s,now)
    cfg = auto_settings(s)
    import publish_guard as guard
    chans = [a for a in auto_accounts(s) if not guard.evaluate(s, __import__('publish_hub').account(s, a), now)['held']]
    if not chans or now - _auto['at'] < 600:
        return 0
    _auto['at'] = now
    items = [i for i in suggest(s, days=3, only=set(chans))['items'] if i['when'] <= now + cfg['ahead_hours'] * 3600]
    if not items:
        return 0
    out = apply(s, items)
    auto_mark(s, out.get('ids', []))
    return out['done']


_best = {'at': 0}


def rank_of(v, now, ctx=None):
    """The planner's single ranking: score x freshness x editorial priority x what the publishing checker found."""
    if not v:
        return -1.0
    base = v.get('score', 0) * freshness(v, now) * __import__('stream_editor').priority(v)
    return base * (__import__('publish_check').assess(v, ctx)['factor'] if ctx else 1.0)


def order_account(s, acc, vids, now, window_start, keep_bonus=1.05):
    """'Always the best' for one channel: the ORBIT-filled times after `window_start` are handed out again so that the
    best checked video takes the EARLIEST time, the second best the next one, and so on. A video whose check no longer
    passes loses its time (it would fail at upload); a newcomer must beat a scheduled one by 5 % (no churn). Posts the
    owner scheduled by hand are never touched. Returns how many times got a different video."""
    import publish_hub as hub
    import publish_check as check
    account = hub.account(s, acc['id'])
    mine = s.rows("SELECT p.id,p.artifact,p.scheduled FROM social_posts p JOIN social_auto a ON a.post=p.id WHERE p.account=? AND p.status='scheduled' AND p.scheduled>? ORDER BY p.scheduled", (acc['id'], window_start))
    if not mine:
        return 0
    ctx = check.context(s, acc['id'], now)
    floor = max(40, auto_settings(s)['min_score'])
    current = {r['artifact'] for r in mine}
    used = {r['artifact'] for r in s.rows("SELECT artifact FROM social_posts WHERE account=? AND status IN ('queued','uploading','scheduled','published')", (acc['id'],))} - current
    fits = lambda v: (accepts_project(account, v.get('project')) and v['type'] in acc['types'] and (acc['platform'] == 'youtube' or v['short'] is not False)
                      and eligible(v, floor) and not check.assess(v, ctx)['block'])
    pool = [v for v in vids if v['id'] not in used and fits(v)]
    ranked = sorted(pool, key=lambda v: -rank_of(v, now, ctx) * (keep_bonus if v['id'] in current else 1.0))
    chosen = ranked[:len(mine)]
    changed = 0
    for slot, v in zip(mine, chosen):
        if slot['artifact'] == v['id']:
            # The ORBIT's own post follows a corrected title (cleaning rules can improve it after scheduling).
            text = v['variants'].get(acc['platform']) or dict(title=v['title'], caption=v['caption'])
            if text.get('title') and s.db.execute('SELECT title FROM social_posts WHERE id=?', (slot['id'],)).fetchone()['title'] != str(text['title'])[:100]:
                s.db.execute('UPDATE social_posts SET title=? WHERE id=?', (str(text['title'])[:100], slot['id']))
            continue
        text = v['variants'].get(acc['platform']) or dict(title=v['title'], caption=v['caption'])
        # The time keeps its row (and its automatic mark); only the video on it changes.
        s.db.execute('UPDATE social_posts SET artifact=?,project=COALESCE(?,project),title=?,caption=?,error=? WHERE id=?',
                     (v['id'], v.get('project'), str(text['title'] or '')[:100], text['caption'] or '', '', slot['id']))
        changed += 1
    for slot in mine[len(chosen):]:          # nothing checked is left for these times: free them instead of failing them
        s.db.execute('DELETE FROM social_posts WHERE id=?', (slot['id'],))
        changed += 1
    s.db.commit()
    return changed


def rebalance(s, now=None, keep_minutes=10, force=False):
    """Every five minutes (and right before an automatic post goes out) every channel's ORBIT-filled times are re-ordered
    so the next time always carries the best-rated checked video there is."""
    now = now or time.time()
    if not force and now - _best['at'] < 300:
        return 0
    _best['at'] = now
    import publish_hub as hub
    import publish_guard as guard
    hub.schema(s)
    s.db.execute('CREATE TABLE IF NOT EXISTS social_auto(post TEXT PRIMARY KEY,created REAL)')
    accounts = [a for a in hub.accounts(s) if a['status'] == 'connected' and a.get('best') and a['types']]
    if not accounts:
        return 0
    vids = hub.videos(s)
    swaps = 0
    for acc in accounts:
        if guard.evaluate(s, hub.account(s, acc['id']), now)['held']:
            continue
        pull_forward(s, acc, vids, now, max(40, auto_settings(s)['min_score']))
        swaps += order_account(s, acc, vids, now, now + keep_minutes * 60 if keep_minutes >= 0 else now - 6 * 3600)
    return swaps


def final_pick(s, post_id, now=None):
    """The moment an automatic post is due: its time goes to the best checked video for that channel, and that video's
    file is verified byte for byte. A video that fails here gives the time to the next best instead of failing it."""
    import publish_hub as hub
    from production_quality import require
    now = now or time.time()
    p = s.db.execute('SELECT p.* FROM social_posts p JOIN social_auto a ON a.post=p.id WHERE p.id=? AND p.status=?', (post_id, 'scheduled')).fetchone()
    if not p:
        return None
    acc = next((a for a in hub.accounts(s) if a['id'] == p['account']), None)
    if not acc or not acc.get('best'):
        return None
    vids = hub.videos(s)
    for _ in range(4):
        order_account(s, acc, vids, now, now - 6 * 3600, keep_bonus=1.0)
        p = s.db.execute('SELECT * FROM social_posts WHERE id=?', (post_id,)).fetchone()
        if not p or p['status'] != 'scheduled':
            return None
        try:
            row, path = hub.video_file(s, p['artifact'])
            require(s, row['project'], path)
            return p['artifact']
        except ValueError as error:
            vids = [dict(v, quality=dict(status='needs_revision', note=str(error)[:160])) if v['id'] == p['artifact'] else v for v in vids]
    return None

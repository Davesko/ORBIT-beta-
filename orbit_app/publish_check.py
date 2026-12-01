"""The publishing-time quality checker: what the channel's own results say about a video BEFORE it takes a slot.

Why (channel analysis, 23 Nov 2026): of the Shortsfarmer's 19 uploads 11 no longer existed on YouTube (removed or deleted)
and ORBIT still counted them as published; 6 of 9 scheduled videos would have failed their slot because their production
check was missing; titles like 'Ludwig | Livestream Highlight' or the fifth 'Top 3 GTA 6 Moments' repeated. This module
- notices uploads that vanished from the channel (`scan_removed`) and stops the cadence when new ones vanish (copyright
  strikes can end a channel), and lowers the streamers whose clips vanished;
- judges every candidate for a channel slot (`assess`): hard blockers never take a slot, soft signals lower the rank
  (repeated or generic title, same streamer back-to-back, a source already posted, streamers whose clips vanished);
- re-runs the final check of promising videos whose check is merely missing or outdated (`heal`), one at a time.
No model call happens here: the one-model server must keep the chat model, and every signal is measured data.
"""
import json
import re
import time

REMOVED_GRACE = 2 * 3600          # a fresh upload may be missing from the uploads list for a while
REMOVED_LATCH = 2                 # this many NEW vanished uploads within a week pause the channel
GENERIC = re.compile(r'^\s*(gta\s*(6|vi)\s*)?(livestream highlight|top \d+ (gta ?6 |streamer )?moments)?\s*$', re.I)


def generic(title):
    """'Ludwig | Livestream Highlight | GTA6', 'Top 3 GTA 6 Moments', 'GTA 6 | MMMM': nothing in it tells a viewer what happens."""
    parts = [x.strip() for x in str(title or '').split('|')]
    body = max(parts[1:-1] if len(parts) >= 3 else parts[1:] if len(parts) == 2 else parts, key=len, default='')
    return bool(GENERIC.match(body)) or len(re.findall(r'[^\W\d_]{2,}', body)) < 2
RECHECK_PER_DAY = 60             # one at a time; enough to re-judge the whole library within a day
_last = {}


def schema(s):
    s.db.execute('CREATE TABLE IF NOT EXISTS social_removed(post TEXT PRIMARY KEY,account TEXT,artifact TEXT,creator TEXT,detected REAL,new INTEGER DEFAULT 0)')
    s.db.execute('CREATE TABLE IF NOT EXISTS publish_check_state(key TEXT PRIMARY KEY,value TEXT)')
    s.db.execute('CREATE TABLE IF NOT EXISTS publish_rechecks(artifact TEXT PRIMARY KEY,job TEXT,created REAL)')
    if 'owner' not in {r[1] for r in s.db.execute('PRAGMA table_info(social_removed)')}:
        s.db.execute('ALTER TABLE social_removed ADD COLUMN owner INTEGER DEFAULT 0')
    # The owner confirmed (23 Nov 2026) that the 11 videos missing at the first scan were deleted by them: those
    # say nothing about a streamer or a copyright risk.
    if 'version' not in {r[1] for r in s.db.execute('PRAGMA table_info(publish_rechecks)')}:
        s.db.execute("ALTER TABLE publish_rechecks ADD COLUMN version TEXT DEFAULT ''")
    if s.db.execute("SELECT 1 FROM publish_check_state WHERE key='owner_ack_20261123'").fetchone() is None:
        s.db.execute('UPDATE social_removed SET owner=1')
        s.db.execute("INSERT OR REPLACE INTO publish_check_state VALUES('owner_ack_20261123','true')")


def _state(s, key, default=None):
    r = s.db.execute('SELECT value FROM publish_check_state WHERE key=?', (key,)).fetchone()
    return json.loads(r['value']) if r else default


def _set(s, key, value):
    s.db.execute('INSERT OR REPLACE INTO publish_check_state VALUES(?,?)', (key, json.dumps(value)))


def norm_title(t):
    return re.sub(r'[^a-z0-9]+', ' ', str(t or '').lower()).strip()


def creator_of(s, artifact):
    import publish_library as lib
    from pathlib import Path
    row = s.db.execute('SELECT * FROM artifacts WHERE id=?', (artifact,)).fetchone()
    if not row:
        return ''
    run = lib.run_of(s, dict(row), Path(row['path']).resolve()) or {}
    who = (run.get('moment') or {}).get('channel') or run.get('creator') or ''
    return re.sub(r'^yt:', '', str(who)).strip('@ _').lower()


def scan_removed(s, now=None):
    """Published YouTube posts that are no longer in the channel's complete uploads list are recorded as vanished."""
    import publish_reach
    now = time.time() if now is None else now
    schema(s)
    baseline = _state(s, 'removed_baseline')
    if baseline is None:
        baseline = now
        _set(s, 'removed_baseline', baseline)
    found = 0
    for acc in s.rows("SELECT * FROM social_accounts WHERE platform='youtube'"):
        data = publish_reach.read(s, acc['key'])
        fetched, items = data.get('fetched'), data.get('items')
        if data.get('error') or not isinstance(items, list) or type(fetched) not in (int, float) or not 0 <= now - fetched <= 6 * 3600:
            continue
        if len(items) >= 150:          # the list is cut at the measurement's limit: a missing id proves nothing
            continue
        present = {str(i.get('id')) for i in items if isinstance(i, dict)}
        for p in s.rows("SELECT id,artifact,external_id,finished FROM social_posts WHERE account=? AND status='published' AND external_id!='' AND finished<?", (acc['id'], fetched - REMOVED_GRACE)):
            if str(p['external_id']) in present:
                s.db.execute('DELETE FROM social_removed WHERE post=?', (p['id'],))
                continue
            if s.db.execute('SELECT 1 FROM social_removed WHERE post=?', (p['id'],)).fetchone():
                continue
            s.db.execute('INSERT INTO social_removed(post,account,artifact,creator,detected,new) VALUES(?,?,?,?,?,?)', (p['id'], acc['id'], p['artifact'], creator_of(s, p['artifact']), now, int(p['finished'] > baseline)))
            found += 1
        latch(s, acc, now)
    s.db.commit()
    return found


def latch(s, acc, now):
    """Vanished uploads published after this checker started watching pause the channel (the owner resumes it on the page)."""
    import publish_guard as guard
    st = guard.state(s, acc['id'])
    if st['held']:
        return
    rows = s.rows('SELECT r.post FROM social_removed r JOIN social_posts p ON p.id=r.post WHERE r.account=? AND r.new=1 AND r.owner=0 AND r.detected>? AND p.finished>?', (acc['id'], now - 7 * 86400, st['ack']))
    if len(rows) < REMOVED_LATCH:
        return
    reason = ('Eltűnt feltöltések: ' + str(len(rows)) + ' friss videó már nem található a csatornán (törölték vagy a YouTube eltávolította). '
              'Szerzői jogi figyelmeztetésnél a további feltöltés a csatornát veszélyezteti: nézd meg a YouTube Studióban, majd kézzel folytasd.')
    s.db.execute('INSERT OR REPLACE INTO publish_guard VALUES(?,1,?,?,?)', (acc['id'], reason, st['ack'], now))


def context(s, account_id, now=None):
    """What the checker needs to know about one channel, read once per planning pass."""
    now = time.time() if now is None else now
    schema(s)
    posts = s.rows("SELECT artifact,title,status,COALESCE(finished,scheduled,created) at FROM social_posts WHERE account=? AND status IN ('queued','uploading','scheduled','published')", (account_id,))
    titles = {}
    for p in posts:
        if p['at'] and p['at'] > now - 30 * 86400:
            titles.setdefault(norm_title(p['title']), set()).add(p['artifact'])
    removed = {}
    for r in s.rows('SELECT creator FROM social_removed WHERE owner=0 AND detected>?', (now - 21 * 86400,)):
        if r['creator']:
            removed[r['creator']] = removed.get(r['creator'], 0) + 1
    recent = {}
    for p in posts:
        if p['status'] in ('published', 'queued', 'uploading') and p['at'] and p['at'] > now - 8 * 3600:
            who = creator_of(s, p['artifact'])
            if who:
                recent[who] = max(recent.get(who, 0), p['at'])
    return dict(titles=titles, removed=removed, recent=recent, now=now)


def assess(video, ctx, account=None):
    """{'block': [...], 'factor': rank multiplier, 'notes': [...]} for one candidate on one channel."""
    block, notes, factor = [], [], 1.0
    q = video.get('quality')
    if video.get('hidden'):
        block.append('elrejtve')
    if q and q.get('status') != 'verified':
        block.append('ellenőrzés: ' + str(q.get('note') or q.get('status'))[:120])
    if str(video.get('score_basis') or '').startswith('NEM GTA 6'):
        block.append('nem GTA 6 tartalom')
    title = norm_title(video.get('title'))
    same = ctx['titles'].get(title, set()) - {video['id']}
    if title and same:
        factor *= 0.6
        notes.append('ugyanilyen című videó már ment ki a csatornán')
    if not title or generic(video.get('title')):
        factor *= 0.85
        notes.append('általános cím')
    who = re.sub(r'^yt:', '', str(video.get('creator') or '')).strip('@ _').lower()
    if who and ctx['removed'].get(who):
        factor *= max(0.3, 0.6 ** ctx['removed'][who])
        notes.append(str(ctx['removed'][who]) + ' korábbi ' + who + '-klip eltűnt a csatornáról')
    if who and who in ctx['recent']:
        factor *= 0.9
        notes.append('ugyanez a streamer 8 órán belül már kint van')
    return dict(block=block, factor=round(factor, 3), notes=notes)


def heal(s, vids, now=None):
    """Every existing, not yet posted Clip Farm video follows the CURRENT judging principles (clip_quality.JUDGE_VERSION):
    a video judged under older rules (or never finished) gets its final check again, one job at a time, unverified
    single-stream clips first. A video due within three hours keeps its slot untouched."""
    now = time.time() if now is None else now
    if 0 <= now - _last.get(str(s.root), 0) < 600:
        return None
    _last[str(s.root)] = now
    schema(s)
    if s.db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running') AND json_extract(payload,'$.quality_recheck')=1 LIMIT 1").fetchone():
        return None
    if s.db.execute('SELECT COUNT(*) n FROM publish_rechecks WHERE created>?', (now - 86400,)).fetchone()['n'] >= RECHECK_PER_DAY:
        return None
    from clip_quality import JUDGE_VERSION
    from production_quality import FARM, recheck
    tried = {r['artifact'] for r in s.rows('SELECT artifact FROM publish_rechecks WHERE version=?', (JUDGE_VERSION,))}
    cands = []
    for v in vids:
        q = v.get('quality') or {}
        if v.get('project') != FARM or v.get('hidden') or v['id'] in tried or v.get('state') not in ('new', 'scheduled') or not q.get('run'):
            continue
        if any(p['status'] == 'scheduled' and (p.get('scheduled') or 0) < now + 3 * 3600 for p in v.get('posts', [])):
            continue
        if any(k in str(q.get('note')) for k in ('folyamatban', 'sorban áll')):
            continue
        row = s.db.execute("SELECT json_extract(data,'$.judge_version') j,json_extract(data,'$.source_bundle.research.kind') k FROM short_runs WHERE id=?", (q['run'],)).fetchone()
        if not row or row['j'] == JUDGE_VERSION:
            continue
        # Unverified first, single-stream clips before 'Top N' compilations, fresh before old.
        cands.append(((q.get('status') == 'verified', row['k'] == 'archive_highlights', -(v.get('created') or 0) // 21600, -(v.get('score_estimate') or 0)), v))
    cands.sort(key=lambda c: c[0])
    for _, v in cands[:3]:
        try:
            out = recheck(s, v['id'])
        except Exception as error:
            s.db.execute('INSERT OR REPLACE INTO publish_rechecks VALUES(?,?,?,?)', (v['id'], 'error: ' + str(error)[:80], now, JUDGE_VERSION))
            s.db.commit()
            continue
        s.db.execute('INSERT OR REPLACE INTO publish_rechecks VALUES(?,?,?,?)', (v['id'], out.get('job'), now, JUDGE_VERSION))
        s.db.commit()
        return out.get('job')
    return None


def pending_rejudge(s, vids):
    """How many existing Clip Farm videos still wait to be judged under the current principles (for the page)."""
    from clip_quality import JUDGE_VERSION
    from production_quality import FARM
    n = 0
    for v in vids:
        run = (v.get('quality') or {}).get('run')
        if v.get('project') == FARM and run and v.get('state') in ('new', 'scheduled'):
            row = s.db.execute("SELECT json_extract(data,'$.judge_version') j FROM short_runs WHERE id=?", (run,)).fetchone()
            n += bool(row and row['j'] != JUDGE_VERSION)
    return n


def removed_ids(s):
    """{post id: True when the owner deleted it}."""
    schema(s)
    return {r['post']: bool(r['owner']) for r in s.rows('SELECT post,owner FROM social_removed')}


def owner_deleted(s, post_id):
    """The owner says they deleted this vanished upload themselves: no penalty, no pause."""
    schema(s)
    s.db.execute('UPDATE social_removed SET owner=1 WHERE post=?', (post_id,))
    s.db.commit()


def summary(s, account_id):
    schema(s)
    rows = s.rows('SELECT creator,detected,new FROM social_removed WHERE account=?', (account_id,))
    return dict(removed=len(rows), removed_new=sum(r['new'] for r in rows))

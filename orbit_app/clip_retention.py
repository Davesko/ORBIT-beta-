"""Bounded local Clipfarm library: keep the best fresh clips, never cancel a post.

Only generated renders in the Clipfarm project are eligible. Publication receipts,
transcripts and run metadata survive, including why a local render was removed.
"""
import json
import math
import os
import re
import time
from pathlib import Path

_last = {}
ACTIVE = ('scheduled', 'queued', 'uploading', 'publishing', 'running')


def schema(s):
    s.db.execute('''CREATE TABLE IF NOT EXISTS clip_retention_events(
        artifact TEXT PRIMARY KEY,project TEXT,path TEXT,reason TEXT,score REAL,
        created REAL,bytes INTEGER,error TEXT DEFAULT '')''')
    s.db.commit()


def choose(videos, maximum=40, stale_days=3, now=None, quality_only=False):
    """Pure policy: protected files consume capacity but are never victims."""
    now = time.time() if now is None else now
    protected = [v for v in videos if v.get('protected')]
    available = [v for v in videos if not v.get('protected') and not v.get('_grace')]
    if quality_only:
        failed=[v for v in available if v.get('_rejected')]
        available=[v for v in available if not v.get('_rejected')]
        available.sort(key=lambda v:(-float(v.get('score') or 0),v['created'],v['id']))
        return [(v,'Elutasítva a kész klip ellenőrzésén') for v in failed]+[(v,'Erősebb klipek megtartása · %d darabos keret'%maximum) for v in available[max(0,maximum-len(protected)):]]
    stale = [v for v in available if now-v['created'] > stale_days*86400]
    fresh = [v for v in available if now-v['created'] <= stale_days*86400]
    rank = lambda v: (float(v.get('score') or 0)*math.exp(-max(0,now-v['created'])/(2*86400)), v['created'], v['id'])
    fresh.sort(key=rank, reverse=True)
    capacity = max(0, maximum-len(protected))
    return [(v, 'Elavult helyi klip') for v in stale] + [(v, 'Jobb, frissebb klipek megtartása · %d darabos keret' % maximum) for v in fresh[capacity:]]


def rejected(data):
    editorial = data.get('editorial_quality') or {}
    reference = data.get('reference_review') or {}
    return (editorial.get('rejected') is True or reference.get('rejected') is True
            or (editorial.get('render_opening') or {}).get('status')=='failed'
            or (reference.get('portrait') or {}).get('status')=='failed')


def _table(s, name):
    return bool(s.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def protected(s, artifact, run=None):
    if _table(s, 'social_posts'):
        rows = s.rows('SELECT status,external_id FROM social_posts WHERE artifact=?', (artifact,))
        if any(p['status'] in ACTIVE or (p['status']=='failed' and p['external_id']) for p in rows):
            return True
    if _table(s, 'publication_reviews'):
        row = s.db.execute('SELECT job FROM publication_reviews WHERE artifact=?', (artifact,)).fetchone()
        if row and row['job']:
            job = s.db.execute('SELECT status FROM jobs WHERE id=?', (row['job'],)).fetchone()
            if job and job['status'] not in ('done', 'cancelled'):
                return True  # failed upload can still have an uncertain remote outcome
    if run and s.db.execute("SELECT 1 FROM jobs WHERE json_extract(payload,'$.run')=? AND status IN ('queued','running')", (run,)).fetchone():
        return True
    return False


def _render_path(s, pid, value):
    from clip_farm import PROJECT
    if pid != PROJECT:
        raise ValueError('Csak a Clipfarm automatikus renderje takarítható.')
    path = Path(value)
    base = s.root/'projects'/pid/'renders'
    if path.is_symlink() or path.parent.resolve()!=base.resolve() or not re.fullmatch(r'short-[0-9a-f]{12}\.mp4', path.name):
        raise ValueError('A fájl nem egy automatikus Clipfarm-render.')
    return path


def _finish_staging(folder, manifest, committed):
    """A crash before DB commit restores the render; after commit it finishes cleanup."""
    for item in manifest['files']:
        src=Path(item['source']);staged=folder/item['name']
        if not staged.is_file():continue
        if committed:staged.unlink()
        elif not src.exists():os.replace(staged,src)
        else:raise ValueError('A visszaállítás célfájlja időközben megváltozott.')
    (folder/'manifest.json').unlink(missing_ok=True)
    folder.rmdir()


def recover_staging(s):
    from clip_farm import PROJECT
    base=(s.root/'projects'/PROJECT/'renders').resolve()
    for folder in (s.root/'clip-retention-staging').glob('*'):
        marker=folder/'manifest.json'
        if not marker.is_file() or folder.is_symlink():continue
        m=json.loads(marker.read_text())
        for item in m['files']:
            src=Path(item['source'])
            if src.parent.resolve()!=base or src.is_symlink() or src.name!=item['name'] or not re.fullmatch(r'short-[0-9a-f]{12}\.(mp4|json|timeline.json|srt|ass|jpg)',src.name):
                raise ValueError('Érvénytelen takarítási helyreállítási jegyzék.')
        committed=bool(s.db.execute('SELECT 1 FROM clip_retention_events WHERE artifact=?',(m['artifact'],)).fetchone())
        _finish_staging(folder,m,committed)


def remove(s, video, reason, now):
    """Recheck protection under the queue lock; stage files until the DB commit."""
    from clip_farm import PROJECT
    aid=video['id'];staging=None;manifest=None;freed=0
    try:
        with s.db:
            s.db.execute('BEGIN IMMEDIATE')
            row=s.db.execute('SELECT * FROM artifacts WHERE id=? AND project=?',(aid,PROJECT)).fetchone()
            if not row:return 0
            path=_render_path(s,PROJECT,row['path'])
            runrow=s.db.execute("SELECT id,data FROM short_runs WHERE project=? AND json_extract(data,'$.render.saved')=? ORDER BY created DESC LIMIT 1",(PROJECT,'renders/'+path.name)).fetchone()
            run=runrow['id'] if runrow else None
            if protected(s,aid,run) or now-row['created']<180:return 0
            files=[f for f in [path,path.with_suffix('.json'),path.with_suffix('.timeline.json'),path.with_suffix('.srt'),path.with_suffix('.ass'),path.with_suffix('.jpg')] if f.is_file() and not f.is_symlink()]
            if not files:return 0
            staging=s.root/'clip-retention-staging'/__import__('uuid').uuid4().hex
            staging.mkdir(parents=True)
            manifest=dict(artifact=aid,files=[dict(source=str(f),name=f.name) for f in files])
            (staging/'manifest.json').write_text(json.dumps(manifest))
            for f in files:
                freed+=f.stat().st_size
                os.replace(f,staging/f.name)
            s.db.execute('INSERT OR REPLACE INTO clip_retention_events VALUES(?,?,?,?,?,?,?,?)',(aid,PROJECT,str(path),reason,video.get('score',0),now,freed,''))
            s.db.execute('INSERT INTO social_video_meta(artifact,hidden) VALUES(?,1) ON CONFLICT(artifact) DO UPDATE SET hidden=1',(aid,))
            if _table(s,'publication_reviews'):
                s.db.execute('DELETE FROM publication_reviews WHERE artifact=? AND approved IS NULL AND job IS NULL',(aid,))
            if runrow:
                data=json.loads(runrow['data']);data['retention']=dict(retired=True,at=now,reason=reason,artifact=aid)
                data.pop('retention_pending',None)
                s.db.execute('UPDATE short_runs SET data=? WHERE id=?',(json.dumps(data,ensure_ascii=False),run))
                origin=data.get('origin','')
                if origin.startswith('watch:'):
                    s.db.execute("UPDATE stream_moments SET status='retired',error=? WHERE id=? AND production=?",(reason,origin.split(':')[1],run))
    except Exception:
        if staging and manifest:_finish_staging(staging,manifest,False)
        raise
    if staging:_finish_staging(staging,manifest,True)
    return freed


def tick(s, cfg, now=None, force=False):
    from clip_farm import PROJECT
    now = time.time() if now is None else now
    if not cfg.get('auto_curate',True):return
    key = str(s.root)
    if not force and now-_last.get(key,0)<60:return
    _last[key] = now
    import publish_hub as hub
    hub.schema(s)
    schema(s)
    recover_staging(s)
    total = s.db.execute("SELECT count(*) FROM artifacts WHERE kind='video'").fetchone()[0]
    candidates = []
    for v in hub.videos(s,limit=max(1,total)):
        if v['project']!=PROJECT:continue
        row = s.db.execute('SELECT path FROM artifacts WHERE id=?', (v['id'],)).fetchone()
        try:path=_render_path(s,PROJECT,row['path'])
        except ValueError:continue
        runrow=s.db.execute("SELECT id,data FROM short_runs WHERE project=? AND json_extract(data,'$.render.saved')=? ORDER BY created DESC LIMIT 1",(PROJECT,'renders/'+path.name)).fetchone()
        if not runrow or s.db.execute("SELECT 1 FROM jobs WHERE json_extract(payload,'$.run')=? AND status IN ('queued','running')",(runrow['id'],)).fetchone():
            continue
        v['protected']=protected(s,v['id'],runrow['id'])
        v['_grace']=now-v['created']<180 and not v['protected']
        data=json.loads(runrow['data'])
        watch_run=str(data.get('origin') or '').startswith('watch:')
        archive_run=(data.get('source_bundle') or {}).get('research',{}).get('kind')=='archive_highlights'
        v['_rejected']=(watch_run or archive_run or data.get('style',{}).get('caption_position')=='facecam-seam') and rejected(data)
        quality=v.get('quality')
        verified=data.get('complete') and (not quality or quality['status']=='verified')
        if not v['_rejected'] and not verified and not v['protected']:
            continue  # Only verified exports can displace an incumbent.
        if data.get('retention_pending'):
            v['_pending_run']=runrow['id']
        candidates.append(v)
    removed=0;freed=0;errors=[]
    losers=choose(candidates,cfg.get('keep_max_videos',40),now=now,quality_only=True)
    for video, reason in losers:
        try:
            size=remove(s,video,reason,now)
            if size:removed+=1;freed+=size
        except (OSError,ValueError) as error:
            errors.append(str(error)[:200])
    if removed==len(losers):
        discarded={video['id'] for video,_ in losers}
        with s.db:
            s.db.executemany("UPDATE short_runs SET data=json_remove(data,'$.retention_pending') WHERE id=? AND json_extract(data,'$.complete')=1",
                             [(v['_pending_run'],) for v in candidates if v.get('_pending_run')
                              and v['id'] not in discarded and not v['_grace'] and not v['_rejected']])
    return dict(kept=len(candidates)-removed,removed=removed,bytes=freed,
                protected=sum(v['protected'] for v in candidates),maximum=cfg.get('keep_max_videos',40),errors=errors)

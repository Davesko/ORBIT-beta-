"""Archive for finished videos: a clean slate without losing anything by accident (owner, 23 Nov 2026).

Archiving MOVES a finished MP4 and the files next to it with the same name (manifest, timeline, source note) into
projects/<project>/archive/<batch>/ and takes the video out of every list; its scheduled posts are taken back.
A batch can be restored as long as it exists. Permanent deletion is a separate step that needs the typed word TÖRLÉS
and only ever removes files inside an archive folder. Posts already on a platform stay there: nothing is deleted online.
"""
import json
import shutil
import time
import uuid
from pathlib import Path

CONFIRM = 'TÖRLÉS'


def schema(s):
    s.db.execute('''CREATE TABLE IF NOT EXISTS video_archive(artifact TEXT PRIMARY KEY,project TEXT NOT NULL,name TEXT,path TEXT NOT NULL,
        archived_path TEXT NOT NULL,files TEXT DEFAULT '[]',job TEXT,created REAL,archived REAL,batch TEXT NOT NULL,title TEXT DEFAULT '',bytes INTEGER DEFAULT 0)''')


def _siblings(path):
    """The MP4 and its same-name companions (x.json, x.timeline.json, x.source.json, x.srt …)."""
    return [p for p in path.parent.iterdir() if p.is_file() and (p == path or p.name.startswith(path.stem + '.'))]


def archive(s, ids, label=''):
    import publish_hub as hub
    import publish_library as lib
    schema(s)
    if not isinstance(ids, list) or not ids:
        raise ValueError('Nincs kijelölt videó.')
    batch = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    done, skipped, size = 0, [], 0
    for aid in dict.fromkeys(str(i) for i in ids):
        row = s.db.execute('SELECT * FROM artifacts WHERE id=?', (aid,)).fetchone()
        path = lib.finished_ok(s, dict(row)) if row else None
        if not path:
            continue                     # a stale entry whose file was cleaned up long ago: nothing to archive
        if s.db.execute("SELECT 1 FROM social_posts WHERE artifact=? AND status IN ('queued','uploading')", (aid,)).fetchone():
            skipped.append(aid)          # on its way to a platform right now: never pull the file from under the upload
            continue
        for p in s.rows("SELECT id FROM social_posts WHERE artifact=? AND status='scheduled'", (aid,)):
            hub.cancel(s, p['id'])
        base = (s.root / 'projects' / row['project']).resolve()
        target = base / 'archive' / batch / path.relative_to(base).parent
        target.mkdir(parents=True, exist_ok=True)
        title = ''
        try:
            title = lib.info(s, row, path, lib.type_of(s.project(row['project']).get('name'), '', path))['title']
        except Exception:
            pass
        moved = []
        for f in _siblings(path):
            size += f.stat().st_size
            shutil.move(str(f), str(target / f.name))
            moved.append(f.name)
        s.db.execute('INSERT OR REPLACE INTO video_archive VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                     (aid, row['project'], row['name'], str(path), str(target / path.name), json.dumps(moved), row['job'], row['created'], time.time(), batch, title or row['name'], (target / path.name).stat().st_size))
        s.db.execute('DELETE FROM artifacts WHERE id=?', (aid,))
        done += 1
    s.db.commit()
    msg = str(done) + ' videó archiválva.' + (' ' + str(len(skipped)) + ' kimaradt, mert épp feltöltés alatt van.' if skipped else '')
    return dict(message=msg, archived=done, skipped=len(skipped), batch=batch if done else None, bytes=size)


def archive_project(s, project):
    import publish_library as lib
    ids = [r['id'] for r in s.rows("SELECT * FROM artifacts WHERE kind='video' AND project=? AND " + lib.FINISHED_SQL, (str(project),)) if lib.finished_ok(s, r)]
    if not ids:
        return dict(message='Ebben a projektben nincs archiválható videó.', archived=0, skipped=0, batch=None, bytes=0)
    return archive(s, ids)


def batches(s):
    schema(s)
    names = {r['id']: r['name'] for r in s.rows('SELECT id,name FROM projects')}
    out = []
    for r in s.rows('SELECT batch,project,COUNT(*) n,SUM(bytes) b,MAX(archived) at FROM video_archive GROUP BY batch,project ORDER BY at DESC'):
        titles = [x['title'] for x in s.rows('SELECT title FROM video_archive WHERE batch=? AND project=? ORDER BY created DESC LIMIT 3', (r['batch'], r['project']))]
        out.append(dict(batch=r['batch'], project=r['project'], project_name=names.get(r['project'], r['project']), count=r['n'], bytes=r['b'] or 0, archived=r['at'], sample=titles))
    return out


def restore(s, batch):
    schema(s)
    rows = s.rows('SELECT * FROM video_archive WHERE batch=?', (str(batch),))
    if not rows:
        raise ValueError('Ismeretlen archív csomag.')
    done, blocked = 0, 0
    for r in rows:
        old, here = Path(r['path']), Path(r['archived_path'])
        if old.exists() or not here.is_file():
            blocked += 1
            continue
        old.parent.mkdir(parents=True, exist_ok=True)
        for name in json.loads(r['files'] or '[]'):
            src = here.parent / name
            if src.is_file():
                shutil.move(str(src), str(old.parent / name))
        s.db.execute('INSERT OR IGNORE INTO artifacts VALUES(?,?,?,?,?,?,?)', (r['artifact'], r['project'], r['name'], r['path'], 'video', r['created'], r['job']))
        s.db.execute('DELETE FROM video_archive WHERE artifact=?', (r['artifact'],))
        done += 1
    s.db.commit()
    _tidy(s, rows)
    return dict(message=str(done) + ' videó visszaállítva.' + (' ' + str(blocked) + ' nem állítható vissza (a helyén már van fájl, vagy hiányzik).' if blocked else ''), restored=done)


def purge(s, batch, confirm):
    """Permanent: the archived files of one batch are deleted. Needs the typed word TÖRLÉS."""
    schema(s)
    if str(confirm or '').strip().upper() != CONFIRM:
        raise ValueError('A végleges törléshez írd be: ' + CONFIRM)
    rows = s.rows('SELECT * FROM video_archive WHERE batch=?', (str(batch),))
    if not rows:
        raise ValueError('Ismeretlen archív csomag.')
    freed = 0
    for r in rows:
        here = Path(r['archived_path']).resolve()
        root = (s.root / 'projects' / r['project'] / 'archive').resolve()
        if root not in here.parents:
            continue                     # only files inside an archive folder are ever deleted
        for name in json.loads(r['files'] or '[]'):
            f = here.parent / name
            if f.is_file():
                freed += f.stat().st_size
                f.unlink()
        s.db.execute('DELETE FROM social_video_meta WHERE artifact=?', (r['artifact'],))
        s.db.execute('DELETE FROM video_archive WHERE artifact=?', (r['artifact'],))
    s.db.commit()
    _tidy(s, rows)
    return dict(message=str(len(rows)) + ' videó véglegesen törölve · ' + str(round(freed / 1e6)) + ' MB felszabadult.', deleted=len(rows), bytes=freed)


def _tidy(s, rows):
    """Remove archive folders that became empty."""
    for r in rows:
        root = (s.root / 'projects' / r['project'] / 'archive').resolve()
        d = Path(r['archived_path']).resolve().parent
        while root in d.parents and d.is_dir() and not any(d.iterdir()):
            d.rmdir()
            d = d.parent
        if root.is_dir() and not any(root.iterdir()):
            root.rmdir()


def dispatch(s, op, args):
    if op == 'publish_archive':
        if args.get('project'):
            return archive_project(s, args['project'])
        return archive(s, args.get('videos'))
    if op == 'publish_archive_list':
        return dict(batches=batches(s))
    if op == 'publish_archive_restore':
        return restore(s, args.get('batch'))
    if op == 'publish_archive_purge':
        return purge(s, args.get('batch'), args.get('confirm'))
    raise ValueError('Ismeretlen archív művelet.')

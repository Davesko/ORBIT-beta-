"""Publication eligibility for generated Shorts, read fresh at the upload boundary."""
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            checksum.update(block)
    return checksum.hexdigest()


FARM = 'orbit-clip-farm-v1'


def ranked_archive(data):
    return ((data.get('montage') or {}).get('selection') == 'archive_highlights'
            or ((data.get('source_bundle') or {}).get('research') or {}).get('kind') == 'archive_highlights')


def farm_evidence(s, project, path, manifest, data):
    if project != FARM:
        return None
    from clip_quality import matte_bands
    ranked = ranked_archive(data)
    segments = manifest.get('segments') or []
    selected_sources = {shot.get('source') for shot in (data.get('montage') or {}).get('shots', [])}
    if ranked and len(selected_sources) > 1 and len({shot.get('source_video') for shot in segments}) < 2:
        raise ValueError('A rangsorhoz legalább két külön forrás szükséges.')
    if manifest.get('quality', {}).get('full_decode') != 'passed':
        raise ValueError('Hiányzik a teljes dekódolás igazolása.')
    ffmpeg = str(s.root / 'media-runtime/bin/ffmpeg')
    try:
        probe = subprocess.run([ffmpeg, '-hide_banner', '-i', str(path)], capture_output=True, text=True, timeout=20).stderr
        video = next((line for line in probe.splitlines() if 'Video:' in line), '')
        length = re.search(r'Duration: (\d+):(\d+):([\d.]+)', probe)
        duration = (3600*int(length[1])+60*int(length[2])+float(length[3])) if length else 0
        if not (0 < duration <= 180 and re.search(r'\b1080x1920 \[SAR 1:1 DAR 9:16\]',video)
                and 'Audio:' in probe and not re.search(r'rotation of (?!-?0\.00)[-\d.]+',probe)):
            raise ValueError('A médiából nem igazolható a hangos, álló 1080×1920-as Shorts export.')
        elapsed = 0.
        for shot in segments or [dict(duration=duration, layout=manifest.get('layout'))]:
            seconds = shot.get('duration')
            composition = shot.get('composition') or {}
            if not isinstance(seconds,(int,float)) or not 0 < seconds <= 180 or shot.get('layout') != 'cover':
                raise ValueError('A jelenet nem kitöltött álló képet használ.')
            if ranked and (composition.get('mode') != 'stack' or composition.get('top_fraction') != .36):
                raise ValueError('A montázsban hiányzik a referencia felső streamerpanelje.')
            at = elapsed + seconds/2
            frame = subprocess.run([ffmpeg,'-nostdin','-v','error','-ss',str(at),'-i',str(path),
                                    '-frames:v','1','-vf','scale=108:192','-pix_fmt','rgb24','-f','rawvideo','-'],
                                   capture_output=True,timeout=30)
            if frame.returncode or matte_bands(frame.stdout) is not False:
                raise ValueError(f'A {at:.1f} másodpercnél az álló jelenet képtartalma nem igazolható.')
            elapsed += seconds
        if abs(elapsed-duration) > .25:
            raise ValueError('A jelenetlista nem fedi le a teljes kész videót.')
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('A kész MP4 képaránya vagy képmintája nem ellenőrizhető.') from exc
    return dict(version=1, shots=len(segments) or 1, ranked=ranked)


ANIMATION_FILE = re.compile(r'stickman-([0-9a-f]{32})(-promo[1-9][0-9]*)?\.mp4')


def animation_check(base, path, match, verify_bytes):
    run, promo = match.groups()
    report_path = base / 'runs' / run / f'stickman{promo or ""}-render-check.json'
    result = dict(status='not_verified', note='Ehhez az exporthoz külön végellenőrzés szükséges.',
                  run=run, recheck=report_path.is_file(), blocking=False, animation=True)
    try:
        record = json.loads(report_path.read_text())
        production = record.get('production') or {}
        if not record.get('sha256') or record.get('full_decode') != 'passed':
            return result
        if verify_bytes and digest(path) != record['sha256']:
            return dict(result, note='Az MP4 megváltozott az ellenőrzés óta.')
        if (record.get('story_review') or {}).get('status') != 'verified' or (record.get('engineering') or {}).get('status') != 'verified':
            return dict(result, note='A történet vagy a műszaki terv ellenőrzése hiányzik.')
        if production.get('status') != 'verified' or production.get('unverified_actions') != 0 or (record.get('scene_evidence') or {}).get('passed') is not True:
            bad = (production.get('review') or {}).get('rejected') or []
            detail = ' '.join(x.get('say', '') for x in bad[:2])
            return dict(result, note=f"Vizuális ellenőrzés szükséges ({production.get('unverified_actions', '?')} jelenet). {detail}"[:220])
        return dict(result, status='verified', note='Az export és a kulcsjelenetek ellenőrizve.')
    except (OSError, ValueError, TypeError, AttributeError):
        return result


def inspect(s, project, path, verify_bytes=False):
    base = (s.root / 'projects' / project).resolve()
    path = Path(path).resolve()
    try:
        name = str(path.relative_to(base))
    except ValueError:
        return None
    missing = dict(status="not_verified", note="Hiányzik a Clip Farm gyártási jegyzéke.", blocking=True, run=None) if project == FARM else None
    animation = ANIMATION_FILE.fullmatch(path.name)
    if animation and path.parent == base / 'renders' and project != FARM:
        return animation_check(base, path, animation, verify_bytes)
    if not s.db.execute("SELECT 1 FROM sqlite_master WHERE name='short_runs'").fetchone():
        return missing
    row = s.db.execute("SELECT id,data FROM short_runs WHERE project=? AND json_extract(data,'$.render.saved')=? ORDER BY created DESC LIMIT 1", (project, name)).fetchone()
    if not row:
        return missing
    def result(status, note):
        return dict(status=status, note=note, blocking=True, run=row['id'])
    try:
        data = json.loads(row['data'])
        report_path = base / 'runs' / row['id'] / 'quality-check.json'
        if not report_path.is_file():
            job = s.db.execute("SELECT status,error FROM jobs WHERE project=? AND json_extract(payload,'$.run')=? AND json_extract(payload,'$.auto_step')='verify' ORDER BY created DESC LIMIT 1", (project,row['id'])).fetchone()
            if job and job['status'] in ('running','queued'):
                return result('not_verified', 'A végellenőrzés folyamatban van.' if job['status']=='running' else 'A végellenőrzés sorban áll.')
            if job and job['error']:
                return result('not_verified', str(job['error'])[:220])
            return result('not_verified', 'Ehhez a videóhoz még nincs kész végellenőrzés.')
        report = json.loads(report_path.read_text())
        manifest = json.loads(path.with_suffix('.json').read_text())
        if data.get('complete') is not True or report.get('status') not in ('READY_FOR_APPROVAL', 'READY_FOR_UPLOAD', 'READY_FOR_LOCAL_REVIEW'):
            return result('not_verified', 'A gyártás végellenőrzése nem teljes.')
        if report.get('video') != name or not report.get('sha256'):
            return result('not_verified', 'Hiányzó vagy másik videóhoz tartozó ellenőrzési jegyzék.')
        stat = path.stat()
        if manifest.get('bytes') != stat.st_size or manifest.get('quality', {}).get('full_decode', 'passed') != 'passed':
            return result('needs_revision', 'A kész fájl mérete vagy dekódolási ellenőrzése hibás.')
        duration = manifest.get('duration')
        if manifest.get('width') != 1080 or manifest.get('height') != 1920 or type(duration) not in (int, float) or not math.isfinite(duration) or not 0 < duration <= 180:
            return result('needs_revision', 'A kész videó nem érvényes 1080×1920-as Shorts export.')
        if report.get('render_stat') is not None and report['render_stat'] != dict(bytes=stat.st_size, mtime_ns=stat.st_mtime_ns):
            return result('needs_revision', 'A videó az ellenőrzés óta megváltozott; új végellenőrzés kell.')
        if verify_bytes and digest(path) != report['sha256']:
            return result('needs_revision', 'A videó az ellenőrzés óta megváltozott; új végellenőrzés kell.')
        if project == FARM:
            if (report.get('shortform') or {}).get('version') != 1:
                return result('not_verified', 'Jelenetenkénti shortform-ellenőrzés szükséges.')
            if ranked_archive(data) and (data.get('reference_review') or {}).get('status') != 'verified':
                return result('not_verified', 'Hiányzik a rangsorolt montázs képi ellenőrzése.')
        metadata = report.get('metadata')
        if metadata is not None and metadata != data.get('metadata', {}):
            return result('not_verified', 'A publikálási csomag az ellenőrzés óta megváltozott.')
        campaign = (data.get('source_bundle') or {}).get('research') or {}
        stream = str(data.get('origin', '')).startswith('watch:') or campaign.get('kind') == 'gta6_stream' or data.get('source', {}).get('metadata', {}).get('origin') == 'stream_watch'
        if stream:
            editorial = data.get('editorial_quality') or {}
            if editorial.get('status') != 'verified' or editorial.get('render_opening', {}).get('status') != 'passed':
                return result('not_verified', 'A streamklip tartalmi vagy nyitóképi ellenőrzése hiányzik.')
        if data.get('style', {}).get('quality_profile') == 'stream-reference-v1':
            music_required = data.get('style', {}).get('music_mode', 'gta6-auto') != 'off'
            if data.get('reference_review', {}).get('status') != 'verified' or (music_required and manifest.get('music', {}).get('status') != 'mixed'):
                return result('not_verified', 'A referenciaprofil készvideó-ellenőrzése vagy zenei keverése hiányzik.')
    except (OSError, ValueError, TypeError, AttributeError):
        return result('not_verified', 'A gyártás ellenőrzési jegyzéke nem olvasható.')
    return result('verified', 'A gyártás végellenőrzése sikeres.')


def require(s, project, path, approved_sha=None):
    quality = inspect(s, project, path, verify_bytes=True)
    if quality and quality['status'] != 'verified':
        if quality.get('animation') and approved_sha and digest(path) == approved_sha:
            return quality
        raise ValueError('Minőségellenőrzés: ' + quality['note'])
    return quality


def recheck(s, artifact):
    """Re-run verification on saved evidence; this action never requests an upload."""
    from publish_hub import video_file
    row, path = video_file(s, artifact)
    quality = inspect(s, row['project'], path)
    if not quality:
        raise ValueError('Ehhez a videóhoz nincs mentett Shorts-gyártás.')
    run = quality['run']
    with s.db:
        s.db.execute('BEGIN IMMEDIATE')
        active = s.db.execute("SELECT id FROM jobs WHERE project=? AND kind='graph' AND status IN ('queued','running') AND json_extract(payload,'$.run')=? LIMIT 1", (row['project'], run)).fetchone()
        if active:
            return dict(job=active['id'], existing=True, message='A videó ellenőrzése vagy gyártása már folyamatban van.')
        previous = s.db.execute("SELECT agent FROM jobs WHERE project=? AND json_extract(payload,'$.run')=? AND json_extract(payload,'$.auto_step')='verify' ORDER BY created DESC LIMIT 1", (row['project'], run)).fetchone()
        if not previous:
            raise ValueError('Hiányzik a gyártás végellenőrző feladata.')
        s.agent(previous['agent'])
        if s.db.execute('SELECT 1 FROM agent_archive WHERE id=?', (previous['agent'],)).fetchone():
            raise ValueError('A végellenőrző ügynök archiválva van.')
        saved = s.db.execute('SELECT data FROM short_runs WHERE id=? AND project=?', (run, row['project'])).fetchone()
        data = json.loads(saved['data'])
        data['complete'] = False
        data.pop('editorial_quality', None)
        data.pop('reference_review', None)
        s.db.execute('UPDATE short_runs SET data=? WHERE id=? AND project=?', (json.dumps(data, ensure_ascii=False), run, row['project']))
        jid = s.enqueue(previous['agent'], 'Mentett videó új végellenőrzése', 'graph', payload=dict(run=run, auto_step='verify', quality_recheck=True), commit=False)
    return dict(job=jid, existing=False, message='Új végellenőrzés sorban. Ez a művelet nem indít feltöltést.')

"""Scene-matched local GTA VI tracks, quiet mix and speech-driven ducking.
No streaming preview is treated as a reusable export asset.
"""
import hashlib
import json
import math
import subprocess
from pathlib import Path

OFFICIAL='https://www.rockstargames.com/VI/music'
CATALOG='music/gta6-catalog.json'
MOODS=('action','tension','comedy','cruising','nightlife','emotional','discovery')


def catalog(s,pid):
    path=s.safe_path(pid,CATALOG)
    try:rows=json.loads(path.read_text()).get('tracks',[])
    except (OSError,ValueError,AttributeError):return []
    valid=[]
    for t in rows[:500]:
        try:
            p=s.safe_path(pid,t['file'])
            if not p.is_file() or p.suffix.lower() not in ('.wav','.mp3','.m4a','.flac','.ogg'):continue
            # The operator registers an export-usable file with confirmed provenance.
            if t.get('export_allowed') is not True or t.get('gta6_confirmed') is not True:continue
            source=str(t.get('official_source') or '')
            from urllib.parse import urlsplit
            u=urlsplit(source)
            if u.scheme!='https' or u.hostname not in ('www.rockstargames.com','rockstargames.com') or not (u.path.startswith('/VI/') or u.path.startswith('/newswire/')):continue
            if not str(t.get('id') or '') or not str(t.get('title') or ''):continue
            moods=[m for m in t.get('moods',[]) if m in MOODS]
            if not moods:continue
            cue=t.get('cue_seconds',0)
            if type(cue) not in (int,float) or not math.isfinite(cue) or not 0<=cue<=3600:continue
            valid.append(dict(id=t['id'],title=t['title'],artist=str(t.get('artist') or ''),moods=moods,instrumental=t.get('instrumental') is True,file=str(p),cue_seconds=cue,official_source=source))
        except (ValueError,KeyError,TypeError):continue
    return valid


def select(s,job,data,review):
    tracks=catalog(s,job['project'])
    if not tracks:return dict(status='needs_music',reason='Nincs regisztrált, exportálható GTA VI-zenefájl a projekt zenetárában.',catalog=CATALOG)
    public=[{k:v for k,v in t.items() if k!='file'} for t in tracks]
    evidence=__import__('clip_quality').selected_evidence(s,job,data)
    key=hashlib.sha256(json.dumps(dict(evidence=evidence,catalog=public),sort_keys=True).encode()).hexdigest()
    old=data.get('music_plan') or {}
    if old.get('version')==key and old.get('status')=='selected' and any(t['id']==old.get('track_id') for t in tracks):return old
    answer=review(s,job,'''Select ONE supplied GTA VI music asset that fits this actual scene. JSON {track_id:string|null,mood:string,reason:string}. Use action/tension for a chase, comedy for an absurd real interaction, cruising for relaxed driving, nightlife for clubs, emotional for an evidenced emotional scene, discovery for exploration. Infer mood from supplied visual observations and real speech; song titles are not audio analysis. Candidate mood tags describe operator-auditioned tracks. Prefer instrumental under dialogue. Never invent IDs or claim an unprovided track is available. null if none fits. Keep original dialogue dominant; do not describe a song as licensed by a streaming subscription.''',dict(scene=evidence,visual_samples=data.get('visual_analysis',[]),tracks=public))
    chosen=next((t for t in tracks if isinstance(answer,dict) and t['id']==answer.get('track_id') and answer.get('mood') in t['moods']),None)
    if not chosen or not str(answer.get('reason') or '').strip():return dict(status='needs_music',version=key,reason='Nincs igazoltan jelenethez illő zenesáv.')
    return dict(status='selected',version=key,track_id=chosen['id'],title=chosen['title'],artist=chosen['artist'],source=chosen['file'],start=chosen['cue_seconds'],reason=answer['reason'],mood=answer['mood'])


def request(s,pid,plan):
    """Resolve the ID again; models cannot supply arbitrary file paths or gain."""
    if plan.get('status')!='selected':return None
    t=next((t for t in catalog(s,pid) if t['id']==plan.get('track_id')),None)
    if not t:raise ValueError('A kiválasztott zene már nem érhető el.')
    return dict(source=t['file'],start=t['cue_seconds'],track_id=t['id'],title=t['title'],artist=t['artist'],gain_db=-20,ducking=True)


def mix(ffmpeg,output,track,duration,tmp):
    if not track:return dict(status='none')
    source=Path(track['source']);start=float(track.get('start',0))
    if not source.is_file() or not math.isfinite(start) or not 0<=start<=3600:raise ValueError('Érvénytelen zenei forrás.')
    # Normalize stems first so -20 dB is meaningful even for heavily mastered songs.
    # A split of the ORIGINAL foreground drives compression; game audio also ducks the bed.
    end=max(0,duration-.45)
    graph=f'[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[fg][key];[1:a]atrim=duration={duration},asetpts=PTS-STARTPTS,loudnorm=I=-16:TP=-2:LRA=7,volume=-20dB,afade=t=in:d=0.2,afade=t=out:st={end}:d=0.45[bed];[bed][key]sidechaincompress=threshold=0.015:ratio=10:attack=10:release=350:makeup=1[duck];[fg][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.891:level=false:latency=true[a]'
    dest=Path(tmp)/'music-mixed.mp4'
    subprocess.run([str(ffmpeg),'-nostdin','-v','error','-i',str(output),'-stream_loop','-1','-ss',str(start),'-i',str(source),'-filter_complex',graph,'-map','0:v:0','-map','[a]','-t',str(duration),'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart','-n',str(dest)],check=True,capture_output=True,timeout=300)
    dest.replace(output)
    return dict(status='mixed',track_id=track['track_id'],title=track['title'],artist=track.get('artist',''),gain_db=-20,ducking=True)


def dispatch(s,op,args):
    pid='orbit-clip-farm-v1'
    path=s.safe_path(pid,CATALOG)
    if op=='publish_music_save':
        value=args.get('catalog')
        if not isinstance(value,dict) or not isinstance(value.get('tracks'),list) or len(value['tracks'])>500:raise ValueError('A zenetár tracks listát vár, legfeljebb 500 számmal.')
        ids=set()
        for t in value['tracks']:
            if not isinstance(t,dict) or not isinstance(t.get('id'),str) or not t['id'] or t['id'] in ids:raise ValueError('Egyedi zeneazonosítók szükségesek.')
            ids.add(t['id'])
            f=s.safe_path(pid,t.get('file') or '')
            if not f.is_file() or f.suffix.lower() not in ('.wav','.mp3','.m4a','.flac','.ogg'):raise ValueError('Hiányzó projektbeli zenefájl: '+str(t.get('file')))
            if not isinstance(t.get('moods'),list) or not t['moods'] or set(t['moods'])-set(MOODS):raise ValueError('Ismeretlen zenei hangulat.')
            if t.get('gta6_confirmed') is not True or t.get('export_allowed') is not True:raise ValueError('Csak igazolt GTA VI-szám és exportálható zenefájl adható hozzá.')
        # Validate every entry through the same reader before replacing an existing catalog.
        path.parent.mkdir(parents=True,exist_ok=True)
        old=path.read_bytes() if path.exists() else None
        try:
            path.write_text(json.dumps(value,ensure_ascii=False,indent=2))
            if len(catalog(s,pid))!=len(value['tracks']):raise ValueError('Érvénytelen forrás, cím vagy zenei kezdőpont a zenetárban.')
        except Exception:
            if old is None:path.unlink(missing_ok=True)
            else:path.write_bytes(old)
            raise
    try:value=json.loads(path.read_text())
    except (OSError,ValueError):value=dict(tracks=[])
    return dict(catalog=value,available=len(catalog(s,pid)),official_source=OFFICIAL,message='Zenetár mentve.' if op=='publish_music_save' else 'Zenetár betöltve.')

"""Idle-time discovery and assembly of previously recorded streamer moments."""
import json
import re
import time
import subprocess

from clip_farm import PROJECT
from clip_sources import source_url, valid_source_id

# Vary the edit length while keeping the game's identity fixed.
FORMAT_SIZES = (5, 1, 3)

def gta_source(meta,cfg):
    from gta6 import classify, GAME, OTHER_GTA, TWITCH_CATEGORY
    categories={str(x).casefold() for x in meta.get('categories') or []}
    title=str(meta.get('title') or '')
    if OTHER_GTA.search(title):return False
    if categories-{TWITCH_CATEGORY.casefold(),'gaming','games','video games'}:return False
    return bool((TWITCH_CATEGORY.casefold() in categories or re.search(GAME,title,re.I)) and classify(meta,cfg)[0])

def retry_delay(s, pid, now):
    """Continue after verification. Space out recent unsuccessful attempts per watcher."""
    rows=s.db.execute("""
        SELECT COALESCE(j.finished,j.created),json_extract(r.data,'$.complete')
        FROM jobs j LEFT JOIN short_runs r ON r.project=j.project AND
            r.id=json_extract(j.payload,'$.production_submission.run')
        WHERE j.project=? AND json_extract(j.payload,'$.highlight_watch')=?
        ORDER BY j.created DESC LIMIT 5""",(PROJECT,pid)).fetchall()
    failures=0
    for _,complete in rows:
        if complete:break
        failures+=1
    if not failures:return False
    return now-rows[0][0]<min(300,30*2**(failures-1))



def busy(s, pid, cfg, now):
    from stream_watch import production_active, production_stage
    if production_active(s):
        return True
    rows = s.rows("SELECT * FROM stream_moments WHERE project=? AND status IN ('ready','found','fetching','producing') AND score>=?", (pid, cfg['produce_min_score']))
    return any(r['status'] in ('fetching','producing') or production_stage(r,cfg,now)==0 or
               (cfg['auto_fetch'] and production_stage(r,cfg,now)==1) for r in rows)


def enqueue_idle(s, pid, cfg, now):
    from app_capabilities import roles
    if not cfg['enabled'] or not cfg['auto_produce'] or not cfg['channels']:
        return
    agent = roles(s, PROJECT).get('research')
    if not agent:
        return
    with s.db:
        s.db.execute('BEGIN IMMEDIATE')
        occupied = s.db.execute("SELECT 1 FROM jobs WHERE project=? AND status IN ('queued','running') AND (kind='short_request' OR json_extract(payload,'$.farm_research')=1)",(PROJECT,)).fetchone()
        if occupied or busy(s,pid,cfg,now) or retry_delay(s,pid,now):
            return
        index = s.db.execute("SELECT count(*) FROM jobs WHERE project=? AND json_extract(payload,'$.highlight_watch')=?",(PROJECT,pid)).fetchone()[0]
        s.enqueue(agent,'GTA 6-pillanatok keresése a weben és a figyelt csatornákon','chat',
                  payload=dict(farm_research=True,highlight_watch=pid,format_index=index),commit=False)


def media_link(url):
    """Resolve a direct video or a supported player embed found on a public page."""
    from urllib.parse import urlsplit,parse_qs
    from clip_sources import source_id,youtube_id
    try:
        p=urlsplit(url)
        if p.scheme!='https' or p.username or p.password or p.port not in (443,None):return None
        q=parse_qs(p.query)
        if p.hostname in ('www.youtube.com','www.youtube-nocookie.com') and p.path.startswith('/embed/'):
            vid=youtube_id('https://youtu.be/'+p.path.split('/')[2])
        elif p.hostname=='clips.twitch.tv' and p.path=='/embed':
            vid=source_id('https://clips.twitch.tv/'+q.get('clip',[''])[0])
        else:vid=source_id(url)
        if not vid:return None
        timecode=q.get('t',q.get('start',['']))[0]
        if timecode.isdecimal() and len(timecode)<=6:at=int(timecode)
        else:
            clock=re.fullmatch(r'(?:(\d{1,2})h)?(?:(\d{1,2})m)?(?:(\d{1,5})s)?',timecode)
            at=sum(int(v or 0)*unit for v,unit in zip(clock.groups(),(3600,60,1))) if clock else 0
        return vid,at
    except (ValueError,IndexError,TypeError):return None


def web_moments(root,index,creator,stage):
    from html.parser import HTMLParser
    from urllib.parse import urljoin
    from research import search
    from public_web import fetch
    class Players(HTMLParser):
        def __init__(self):super().__init__();self.links=[]
        def handle_starttag(self,tag,attrs):
            if tag in ('iframe','a'):
                value=dict(attrs).get('src' if tag=='iframe' else 'href')
                if value:self.links.append(value)
    angle=('funniest gameplay fails','best streamer reactions gameplay','unexpected gameplay moments')[index%3]
    queries=['GTA 6 '+angle+' '+creator, 'Grand Theft Auto VI '+angle+' celebrity streamer clip']
    found={};errors=[];articles=0
    for query in queries:
        stage(query)
        try:result=search(query,8,root)
        except (ValueError,OSError,RuntimeError) as exc:
            errors.append(str(exc)[:150]);continue
        errors.extend(str(error)[:150] for error in result.get('provider_errors',[]))
        for hit in result.get('results',[]):
            page=hit.get('url','')
            direct=media_link(page)
            links=[direct] if direct else []
            if not direct and articles<3:
                stage(page);articles+=1
                try:
                    html,final=fetch(page,300000);parser=Players();parser.feed(html)
                    links=[media_link(urljoin(final,url)) for url in parser.links[:250]]
                except (ValueError,OSError):continue
            for link in filter(None,links):
                vid,at=link
                if vid in found and not at:continue
                found[vid]=dict(id=vid,title=hit.get('title',''),web_page=page,at=at)
    return list(found.values()),errors


def web_creator(meta,names):
    """Use the broadcaster or channel's own metadata, never the search snippet."""
    from stream_editor import FEATURED
    normalize=lambda s:re.sub(r'[^a-z0-9]','',str(s or '').lower())
    known={normalize(n) for n in (*names,*FEATURED,'MrBeast','SnoopDogg','Neymar','SergioAguero','LeBronJames','TheWeeknd','Ibai','Markiplier','PewDiePie')}
    channel=meta.get('channel') or ''
    platform_clip=str(meta.get('id','')).startswith(('twc:','twv:','kick:'))
    identity=channel if platform_clip else meta.get('uploader_id') or channel
    if identity and normalize(identity) in known:return channel or identity
    followers=meta.get('channel_follower_count')
    if channel and isinstance(followers,(int,float)) and followers>=1000000:return channel
    return None


def discover(s, cfg, index, stage):
    from gta6 import classify, settings, runtime, most_replayed, used, LEAK, UNFIT
    from clip_sources import schema as clip_schema
    from source_policy import schema
    clip_schema(s)
    schema(s)
    campaign = settings(s)
    count = FORMAT_SIZES[index % len(FORMAT_SIZES)]
    names = list(dict.fromkeys(c.removeprefix('yt:') for c in cfg['channels']))
    preferred = [c for c in ('ishowspeed','kaicenat') if c in names]
    others = [c for c in names if c not in preferred]
    offset = (index*2) % max(1,len(others))
    creators = (preferred + others[offset:] + others[:offset])[:5]
    checked = {}
    errors = []
    listings = {}
    def read(request):
        stage(request.get('channel') or request.get('query') or request.get('video_id'))
        key = tuple(sorted(request.items()))
        if key in listings:return listings[key]
        try:
            listings[key] = runtime(s,request,timeout=30)
            return listings[key]
        except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
            errors.append(str(exc)[:160])
            return {}
    pool = {}
    for creator in creators:
        if creator in cfg['channels']:
            req = dict(operation='twitch_clips',channel=creator,range=('24hr','7d','30d')[index%3],limit=24)
            for item in read(req).get('candidates',[]):
                pool[item['id']] = (item,creator,'twitch')
        if 'yt:'+creator in cfg['channels']:
            query = '@' + creator + ' GTA 6' + ' highlights'
            for item in read(dict(operation='search',query=query)).get('candidates',[]):
                pool[item['id']] = (item,creator,'youtube')
    global_hits,web_errors=web_moments(s.root,index,creators[index%len(creators)],stage) if creators else ([],[])
    errors.extend(web_errors)
    for item in global_hits:
        vid=item['id']
        platform='kick' if vid.startswith('kick:') else 'twitch' if vid.startswith(('twc:','twv:')) else 'youtube'
        if vid in pool:
            pool[vid][0].update(web_page=item['web_page'],at=item['at'])
        else:pool[vid]=(item,None,platform)
    ranked = sorted(pool.values(),key=lambda v:(bool(v[0].get('web_page')),bool(re.search(r'\b(?:GTA\s*(?:6|VI)|Grand Theft Auto VI)\b',v[0].get('title',''),re.I)),float(v[0].get('view_count') or 0)),reverse=True)
    found = []
    titles = set()
    probes = {'twitch':0,'youtube':0,'kick':0}
    for item,creator,platform in ranked:
        vid = item['id']
        if not valid_source_id(vid) or used(s,vid):continue
        if item.get('duration') is not None and float(item['duration']) < 12:continue
        if creator and platform=='youtube' and item.get('channel') and re.sub(r'[^a-z0-9]','',item['channel'].casefold())!=creator.strip('_'):continue
        if vid not in checked:
            if probes[platform]>=12:continue
            checked[vid] = read(dict(operation='probe',video_id=vid))
            probes[platform] += 1
        meta = checked[vid]
        if meta.get('id')!=vid or meta.get('live_status') in ('is_live','is_upcoming','post_live'):continue
        title = str(meta.get('title') or '').strip()
        key = re.sub(r'\W','',title.casefold())
        duration = float(meta.get('duration') or 0)
        if not key or key in titles or duration<12 or LEAK.search(title) or UNFIT.search(title):continue
        if creator is None:
            creator=web_creator(meta,names)
            if not creator:continue
        elif platform=='youtube':
            handle = re.sub(r'[^a-z0-9]','',str(meta.get('uploader_id') or meta.get('channel') or '').casefold())
            if handle != creator.strip('_'):continue
        if re.search(r'\b(compilation|top\s*\d+|best of)\b',title,re.I):continue
        if not gta_source(meta,campaign):continue
        window = dict(start=0,duration=min(duration,120))
        if duration>120:
            at=item.get('at') or 0
            start=max(0,at-15)
            window=(dict(start=start,duration=min(90,int(duration-start))) if 0<at<duration
                    else most_replayed(meta.get('heatmap'),duration,90))
            if not window or window['duration']<12:continue
        found.append(dict(id=vid,url=source_url(vid),channel=creator,title=title,platform=platform,
                          view_count=meta.get('view_count') or item.get('view_count'),duration=duration,window=window,discovery_page=item.get('web_page'),categories=meta.get('categories') or [],timestamp=meta.get('timestamp')))
        titles.add(key)
        if len(found)==count:break
    if found:return found,True,errors
    return [],False,errors


def research(s,job,payload):
    import autonomy
    from stream_watch import settings,queue_health
    from source_policy import bundle,submit
    from autonomous import artifact
    pid = payload['highlight_watch']
    def eligible():
        cfg=settings(s,pid)
        return cfg if cfg['enabled'] and cfg['auto_produce'] and not autonomy.paused(s) and queue_health(s,cfg)['allowed'] else None
    cfg=eligible()
    if cfg and busy(s,pid,cfg,time.time()):
        from execution_queue import DeferredExecution
        raise DeferredExecution('Az élő vágás foglalt. A montázs utána következik.',90)
    if not cfg:return 'Az archív keresés átadta a helyét az élő sornak vagy a szüneteltetésnek.'
    def stage(label):
        if s.cancelled(job['id']):raise ValueError('Leállítva.')
        if busy(s,pid,cfg,time.time()):
            from execution_queue import DeferredExecution
            raise DeferredExecution('Erős élő pillanat következik. A webes keresés utána folytatódik.',90)
        s.job_stage(job['id'],'highlight_discovery','GTA 6-forráskeresés · '+str(label))
    payload.setdefault('run','research-'+job['id'])
    job['payload']=json.dumps(payload)
    if not payload.get('selected_bundle'):
        found,themed,errors=discover(s,cfg,payload['format_index'],stage)
        artifact(s,job,'highlight-search.json',json.dumps(dict(found=found,errors=errors),ensure_ascii=False,indent=2))
        if not found:return 'A keresés nem talált új, ellenőrzött pillanatot. A részletek a keresési naplóban vannak.'
        topic='GTA 6 Moments'
        handoff=bundle(s,PROJECT,[m['url'] for m in found],topic,metadata=found)
        for entry in handoff['sources']:entry['window']=entry['metadata']['window']
        handoff.update(brief='A countdown of separate source moments, strongest last. Credit each original creator.',
                       research=dict(kind='archive_highlights',theme=topic,format_index=payload['format_index'],watch_project=pid))
        payload['selected_bundle']=handoff
        s.db.execute('UPDATE jobs SET payload=? WHERE id=?',(json.dumps(payload),job['id']))
        s.db.commit()
    if busy(s,pid,cfg,time.time()) and not s.cancelled(job['id']):
        from execution_queue import DeferredExecution
        raise DeferredExecution('Az ellenőrzött forráscsomag elmentve az élő vágás utánra.',90)
    if not eligible() or s.cancelled(job['id']):return 'Az archív vágás elhalasztva.'
    handoff=payload['selected_bundle']
    from gta6 import settings as gta_settings
    campaign=gta_settings(s)
    if not all(gta_source(item['metadata'],campaign) for item in handoff['sources']):return 'A korábbi forráscsomag GTA 6-témája nem igazolt. Új keresés következik.'
    n=len(handoff['sources'])
    style=dict(source_count=n,editing='montage',quality_profile='standard',continuous_moment=n==1,
               min_shots=1 if n==1 else 2,max_shots=12,max_shot_seconds=12,min_seconds=10,target_seconds=30,max_seconds=60,
               music_mode='off',language='auto',render_engine='ffmpeg',caption_position='lower-third',review_before_upload=True)
    payload['production_submission']=submit(s,PROJECT,handoff,style,origin='research:'+job['id'])
    s.db.execute('UPDATE jobs SET payload=? WHERE id=?',(json.dumps(payload),job['id']))
    s.db.commit()
    return 'A kiválasztott archív pillanatok a vágósorba kerültek.'


def game_tracks(observations):
    """Indexes of the sources whose visual analysis shows gameplay. 'talking_head' (the streamer's camera only) and
    'sport' (another game or a real broadcast) never pass the final GTA 6 check, so they leave before the edit.
    A source without analysis stays: missing evidence is judged later, not guessed here."""
    return [i for i,o in enumerate(observations or []) if not (isinstance(o,dict) and o.get('content_type') in ('talking_head','sport'))]


def montage(tracks,style,review=None):
    from gta6 import stream_cut
    shots=[]
    count=len(tracks)
    for index in reversed(range(count)):
        limits=dict(style,min_seconds=10 if count==1 else 5,target_seconds=min(25,48//count),max_seconds=min(40,60//count))
        proposal=stream_cut([tracks[index]],limits,'youtube')
        if review:
            from short_recovery import MomentRejected
            try:proposal=review(index,limits,proposal)
            except MomentRejected:continue
        shot=dict(proposal['shots'][0],source=index,unit_id=index)
        shot['beat']='hook' if not shots else 'payoff' if index==0 else 'context'
        shots.append(shot)
    if not shots or sum(s['end']-s['start'] for s in shots)<style.get('min_seconds',10):
        from short_recovery import MomentRejected
        raise MomentRejected('A történetileg jóváhagyott pillanatokból nem készíthető el a kért hossz.')
    shots[0]['beat']='hook'
    if len(shots)>1:shots[-1]['beat']='payoff'
    return dict(shots=shots,duration=round(sum(s['end']-s['start'] for s in shots),3),selection='archive_highlights',
                caption_theme='clean',outline=dict(hook=shots[0]['reason'],ending=shots[-1]['reason']))


def pace_highlights(shots,tracks,observations,minimum=10,limit=12):
    """Tighten gaps between spoken beats, retaining the loud or visibly active reaction."""
    result=[]
    remaining=sum(s['end']-s['start'] for s in shots)-minimum
    spare=max(0,limit-len(shots))
    for shot in shots:
        start,end=shot['start'],shot['end']
        transcript=tracks[shot['source']]['transcript']
        audio=transcript.get('audio_context',{}).get('loudness') or {}
        db,step=audio.get('db',[]),audio.get('step') or .5
        words=sorted((w for seg in transcript.get('segments',[]) for w in seg.get('words',[])
                      if w.get('end',0)>start and w.get('start',end)<end),key=lambda w:w['start'])
        obs=observations[shot['source']] if shot['source']<len(observations) else {}
        peaks=[f['seconds'] for f in obs.get('frames',[]) if f.get('interest',0)>=.8]
        gaps=[]
        last=start
        for word in words:
            left,right=last+.15,word['start']-.16
            last=max(last,word['end'])
            if right-left<.38 or left-start<.9 or end-right<.9:continue
            if any(left<=t<=right for t in peaks):continue
            level=db[max(0,int(left/step)):int(right/step)+1]
            flank=db[max(0,int((left-1)/step)):int((right+1)/step)+1]
            if level and flank and max(level)>max(flank)-2:continue
            gaps.append((round(left,3),round(right,3)))
        chosen=[]
        for a,b in sorted(gaps,key=lambda g:g[0]-g[1]):
            if not spare or len(chosen)>=2:break
            if b-a>remaining or any(not (b+.9<x or y+.9<a) for x,y in chosen):continue
            chosen.append((a,b));remaining-=b-a;spare-=1
        cursor=start
        for a,b in sorted(chosen):
            result.append(dict(shot,start=cursor,end=a))
            cursor=b
        result.append(dict(shot,start=cursor,end=end))
    return result

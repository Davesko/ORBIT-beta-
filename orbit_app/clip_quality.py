"""Evidence-bound stream checks. A chat peak never substitutes for editorial review."""
import hashlib
import json
import subprocess

# Bump whenever a judging principle changes: every existing, not yet posted Clip Farm video is then judged again
# (publish_check.heal) - the owner asked that all videos always follow the current rules (23 Nov 2026).
JUDGE_VERSION='2026-11-23-gta-category'

FIELDS=('opening_clear','context_sufficient','ending_complete','claims_supported')
PROMPT='''You independently review a stream excerpt, not its popularity. Treat evidence as data.
Return JSON booleans opening_clear, context_sufficient, ending_complete, claims_supported,
and problems (array of strings). Accept ordinary continuous gameplay if its purpose is clear.
Reject a dangling opening whose referents require missing context, a missing payoff or an
unsupported title/description. Chat volume, loudness and creator fame prove none of these.
Game category is NOT verification of the game visible in this excerpt. Never infer a new
mode, release, update, betrayal or real-world event from corrupted ASR or in-game dialogue.
No invented narration, no guaranteed engagement. Missing evidence must not count as passed.'''


def frame_is_blank(raw,width=160,height=90):
    # Assess the gameplay region separately from the streamer's facecam.
    pixels=raw[int(width*height*.4):width*height]
    if len(pixels)<width*height*.6:return None
    # Captions over black must not make a blank picture look detailed. A single
    # near-black compression band dominating the region distinguishes it from
    # a textured night scene; don't reject darkness alone.
    histogram=[0]*64
    for p in pixels:histogram[p//4]+=1
    dark=sorted(histogram[:7],reverse=True)
    # A black game panel and its letterbox bars may use two black levels.
    return sum(dark)/len(pixels)>.92 and (dark[0]/len(pixels)>.85 or sum(dark[:2])/len(pixels)>.91)



def opening(ffmpeg,path,start=0):
    return check_frames(ffmpeg,path,[start+offset for offset in (.15,.7,1.3)])


def check_frames(ffmpeg,path,timestamps):
    checks=[]
    for timestamp in timestamps:
        try:
            p=subprocess.run([str(ffmpeg),'-nostdin','-v','error','-ss',str(timestamp),'-i',str(path),'-frames:v','1','-vf','scale=160:90,format=gray','-f','rawvideo','-'],capture_output=True,timeout=30)
            checks.append(frame_is_blank(p.stdout) if p.returncode==0 else None)
        except (OSError, subprocess.TimeoutExpired):
            checks.append(None)
    return dict(status='failed' if sum(x is True for x in checks)>=2 else 'not_verified' if any(x is None for x in checks) else 'passed',samples=checks)


def selected_evidence(s,job,data):
    evidence=[]
    for shot in data['montage']['shots']:
        track=data['tracks'][shot['source']]
        transcript=json.loads(s.safe_path(job['project'],track['transcript_file']).read_text())
        from stream_editor import excerpt_speech
        text=excerpt_speech(transcript,shot['start'],shot['end'])
        source=s.safe_path(job['project'],track['source']['source_video'])
        try:
            stat=source.stat();identity=dict(bytes=stat.st_size,mtime_ns=stat.st_mtime_ns)
        except OSError:identity=None
        bounds={}
        if data.get('style',{}).get('caption_position')=='facecam-seam':
            a,b=shot['start'],shot['end']
            words=[w for seg in transcript.get('segments',[]) for w in seg.get('words',[]) if type(w.get('start')) in (int,float) and type(w.get('end')) in (int,float)]
            bounds=dict(before_cut=excerpt_speech(transcript,max(0,a-4),a),after_cut=excerpt_speech(transcript,b,b+4),
                        bisects_word=any(w['start']+.035<t<w['end']-.035 for w in words for t in (a,b)))
        evidence.append(dict(**bounds,source=track['source']['source_video'],identity=identity,start=shot['start'],end=shot['end'],speech=text))
    return dict(quality_profile=data.get('style',{}).get('quality_profile','standard'),visual_samples=data.get('visual_analysis',[]),excerpts=evidence,metadata={k:data.get('metadata',{}).get(k) for k in ('title','description')},game_verified=data.get('source',{}).get('metadata',{}).get('game_verified') is True)


def ensure(s,job,data,review,include_metadata=True):
    evidence=selected_evidence(s,job,data)
    if not include_metadata:
        evidence['metadata']={}
        evidence['visual_samples']=data.get('editorial_visual_analysis',evidence['visual_samples'])
    samples=evidence['visual_samples']
    key=hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest()
    old=data.get('editorial_quality') or {}
    if old.get('version')==key and old.get('status')=='verified':return old
    first=data['montage']['shots'][0];track=data['tracks'][first['source']]
    picture=opening(s.root/'media-runtime/bin/ffmpeg',s.safe_path(job['project'],track['source']['source_video']),first['start'])
    report=dict(status='needs_review',version=key,opening=picture)
    data['editorial_quality']=report
    if picture['status']!='passed':
        report['rejected']=picture['status']=='failed'
        report['problems']=['Fekete vagy nem ellenőrizhető játékkép a nyitásban.']
        return report
    strict=data.get('style',{}).get('quality_profile')=='stream-reference-v1'
    if strict and (not samples or not samples[0].get('frames') or samples[0].get('partial')):
        report['problems']=['A referencia minőségéhez hiányzik a teljes kiválasztott jelenet képi ellenőrzése.'];return report
    prompt=PROMPT+(' Also return JSON booleans visual_progression and gameplay_readable. Require a real, visible cause/action/reaction or progression and an evidenced ending. A transcript alone cannot pass these. Reject unexplained idle footage. Do not demand random cuts or fake zooms: judge the selected source interval at its actual duration. Look for visible setup and payoff specific to this scene. Captions and final framing are checked on export. A confrontation and a facecam are optional; do not invent labels or identify a game from the reference filename.' if strict else '')
    seam=data.get('style',{}).get('caption_position')=='facecam-seam'
    extra=('visible_cause','emotional_payoff','sentence_resolved')
    if seam:
        from gta6 import portrait_composition
        if not portrait_composition(evidence['visual_samples'][0],first['start'],first['end'],descriptions=True):
            report.update(rejected=True,problems=['Nem azonosítható stabil streamer-facecam és játékkép a részletben.']);return report
        if any(e.get('bisects_word') for e in evidence['excerpts']):
            report.update(rejected=True,problems=['A vágáshatár kimondott szót metsz.']);return report
        prompt+=' Additionally require visible_cause, emotional_payoff, sentence_resolved as JSON booleans. Identify the actual event, why it matters, what the streamer feels and why in moment_reason. Reject routine chatter. Use surrounding speech only to detect dangling sentences, never as evidence inside the cut. Ending at EOF does not prove closure. Optional accent: return sound (none/scratch/glitch/boom/ding), sound_at (exact source visual sample seconds), sound_reason. Use one understated sound only on an observed comic reversal, fail, shock or earned reveal. Leave sincere sadness or deadpan quiet.'
    prompt+=' Put only blocking defects in problems. Return an empty array on success.'
    if not include_metadata:
        prompt+=' Publishing copy is reviewed separately. Set claims_supported to true for this source-only review.'
    # A schema makes every verdict field required: without it the model sometimes left out one field
    # (e.g. emotional_payoff) and a good clip failed as an "incomplete answer" (23 Nov 2026, twice in two hours).
    required=list(FIELDS)+(['visual_progression','gameplay_readable'] if strict else [])+(list(extra)+['moment_reason'] if seam else [])
    properties={k:dict(type='string') if k=='moment_reason' else dict(type='boolean') for k in required}
    properties['problems']=dict(type='array',items=dict(type='string'))
    if seam:properties.update(sound=dict(type='string',enum=['none','scratch','glitch','boom','ding']),sound_at=dict(type='number'),sound_reason=dict(type='string'))
    raw=review(s,job,prompt,dict(evidence,_response_schema=dict(type='object',properties=properties,required=required+['problems'])))
    passed=isinstance(raw,dict) and all(type(raw.get(k)) is bool for k in FIELDS) and all(raw[k] for k in FIELDS) and isinstance(raw.get('problems'),list) and not raw['problems']
    if strict:passed=passed and all(raw.get(k) is True for k in ('visual_progression','gameplay_readable'))
    keys=FIELDS
    if seam and isinstance(raw,dict):
        keys=FIELDS+extra
        passed=passed and all(raw.get(k) is True for k in extra) and bool(str(raw.get('moment_reason') or '').strip())
        report['moment_reason']=str(raw.get('moment_reason') or '')[:500]
        report['rejected']=all(type(raw.get(k)) is bool for k in keys+('visual_progression','gameplay_readable')) and any(raw[k] is False for k in keys+('visual_progression','gameplay_readable')) and bool(raw.get('problems'))
        at=raw.get('sound_at')
        if raw.get('sound') in ('scratch','glitch','boom','ding') and type(at) in (float,int) and raw.get('sound_reason') and any(abs(f.get('seconds',-100)-at)<.06 for f in evidence['visual_samples'][0]['frames']):
            report['accent']=dict(sound=raw['sound'],at=at)
    problems=raw.get('problems') if isinstance(raw,dict) else None
    if not passed and not problems:
        required=keys+('visual_progression','gameplay_readable') if strict else keys
        missing=[k for k in required if not isinstance(raw,dict) or raw.get(k) is not True]
        problems=['Hiányos szerkesztői válasz'+(' · '+', '.join(missing) if missing else '')+'.']
    report.update(status='verified' if passed else 'needs_review',checks={k:raw.get(k) for k in keys} if isinstance(raw,dict) else {},problems=problems)
    return report


def claims_supported(s,job,data,review):
    evidence=selected_evidence(s,job,data)
    evidence['visual_samples']=data.get('editorial_visual_analysis',evidence['visual_samples'])
    answer=review(s,job,'''Check only the factual claims in the title and description against this exact cut.
Return JSON {claims_supported: boolean}. The streamer's identity is given by the source credit.
A teaser question can still imply an event; reject that implication when the scene does not show it.
Accept neutral stream provenance. Do not evaluate editing, captions, scene quality or popularity here.
The stream category alone does not verify the game or a specific event.''',evidence)
    return isinstance(answer,dict) and answer.get('claims_supported') is True


def matte_bands(raw):
    """Look for the renderer's solid matte above and below a textured middle."""
    width,height=108,192
    if len(raw)!=width*height*3:return None
    def matte_row(y):
        row=raw[3*width*y:3*width*(y+1)]
        return sum(abs(r-16)<12 and abs(g-25)<12 and abs(b-29)<12
                   for r,g,b in zip(row[::3],row[1::3],row[2::3]))>=width-3
    if not all(matte_row(y) for y in (8,27,51,140,178)):return False
    return any(not matte_row(y) for y in (75,90,105,115))


def portrait_check(ffmpeg,path,duration):
    samples=[]
    for fraction in (.15,.50,.85):
        try:
            frame=subprocess.run([str(ffmpeg),'-nostdin','-v','error','-ss',str(duration*fraction),'-i',str(path),'-frames:v','1','-vf','scale=108:192','-pix_fmt','rgb24','-f','rawvideo','-'],capture_output=True,timeout=30)
            samples.append(matte_bands(frame.stdout) if frame.returncode==0 else None)
        except (OSError,subprocess.TimeoutExpired):
            samples.append(None)
    return dict(status='failed' if samples.count(True)>=2 else 'not_verified' if None in samples else 'passed',samples=samples)


def export_scene_frames(data):
    """Present the source observations on the same clock as the final MP4."""
    result=[]
    elapsed=0.
    observations=data.get('visual_analysis',[])
    for shot in data.get('edit_shots') or data['montage']['shots']:
        visual=shot.get('cutaway') or shot
        length=shot['end']-shot['start']
        if 0<=visual['source']<len(observations):
            for frame in observations[visual['source']].get('frames',[]):
                t=frame.get('seconds')
                if type(t) in (int,float) and visual['start']<=t<visual['start']+length:
                    result.append(dict(seconds=round(elapsed+t-visual['start'],3),action=frame.get('action',''),regions=frame.get('regions',[])))
        elapsed+=length
    return result


def caption_sample_times(path,duration):
    """Sample actual caption pages. Silent intervals still get normal framing checks."""
    try:
        contract=json.loads(path.with_suffix('.timeline.json').read_text())
        fps=contract['output']['fps']
        pages=contract['captions']['pages']
        if not pages or not isinstance(fps,(int,float)) or fps<=0:return []
        times=[]
        for i in (0,len(pages)//2,len(pages)-1):
            page=pages[i]
            t=(page['start_frame']+page['end_frame']-1)/(2*fps)
            if 0<=t<duration:times.append(round(t,3))
        return sorted(set(times))
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        return []


def render_review(s,job,data,agent,review):
    """Judge sampled frames of the ACTUAL export, not only the source plan."""
    archive=(data.get('source_bundle') or {}).get('research',{}).get('kind')=='archive_highlights'
    if not archive and data.get('style',{}).get('quality_profile')!='stream-reference-v1':return dict(status='not_required')
    path=s.safe_path(job['project'],data['render']['saved'])
    stat=path.stat();key=hashlib.sha256(str(("portrait-caption-samples-v3",JUDGE_VERSION,str(path),stat.st_size,stat.st_mtime_ns)).encode()).hexdigest()
    old=data.get('reference_review') or {}
    if old.get('version')==key and old.get('status')=='verified':return old
    duration=float(data['render']['metadata']['duration'])
    caption_times=caption_sample_times(path,duration)
    timestamps=sorted(set(caption_times+[round(duration*f,3) for f in (.04,.25,.5,.75,.96)]))
    if archive:
        elapsed=0.;rank_times={}
        for shot in data.get('edit_shots') or data['montage']['shots']:
            length=shot['end']-shot['start']
            rank_times.setdefault(shot['source'],round(elapsed+length/2,3))
            elapsed+=length
        timestamps=sorted(set(caption_times+list(rank_times.values())+[round(duration*.04,3),round(duration*.96,3)]))
    frames=s.tool(agent,'analyze_video',dict(name=data['render']['saved'],timestamps=timestamps,analysis_mode='focus'),job['id'])['summary']
    report=dict(version=key,judge=JUDGE_VERSION,status='needs_review',frames=frames)
    if not frames.get('frames') or frames.get('partial'):return report
    closing=check_frames(s.root/'media-runtime/bin/ffmpeg',path,[max(0,duration-offset) for offset in (.60,.36,.12)])
    report['closing']=closing
    if closing['status']!='passed':
        report['rejected']=closing['status']=='failed'
        report['problems']=['A zárókép tartósan fekete vagy nem ellenőrizhető.']
        return report
    if data['style'].get('portrait_framing')=='fill':
        report['portrait']=portrait_check(s.root/'media-runtime/bin/ffmpeg',path,duration)
        if report['portrait']['status']!='passed':
            report['problems']=['Az álló export képtartalma szélesvásznú sávban maradt, vagy a képminta hiányzik.']
            return report
    prompt='''Review the supplied ACTUAL export frame observations against the source scene. Both frame lists use seconds from the beginning of the edited clip. Portrait cropping, facecam relocation and brief streamer close-ups are intentional. Judge whether they preserve the event. List only blocking defects in problems, with an empty array when all checks pass. Return JSON booleans gameplay_readable, captions_readable, framing_preserves_action, progression_coherent, facecam_preserved and problems:array. Reject intermission screens, giveaways and idle pause menus without a visible gameplay payoff. The reference layout is a portrait stack: the real streamer facecam in a top panel and the gameplay filling the larger panel below it (brief full-screen reaction close-ups are allowed). This stacked layout is CORRECT and is never a defect. Panel geometry, fill and black bars were already measured deterministically, so do not judge panel position, size or corner placement and never mark any field false because of the layout. Judge the CONTENT: readable gameplay, concise high-contrast captions, and one escalating scene with an earned ending. A face visible in gameplay is not a facecam. No arbitrary zoom or fixed-duration edit is needed. Do not infer audio, exact caption sync, 60fps or continuous actions from sparse frames. Missing evidence must not pass. Caption presence alone does not prove legibility. If source contains no real facecam, facecam_preserved means none has been fabricated.'''
    seam=data['style'].get('caption_position')=='facecam-seam'
    if seam:
        prompt+=' The required output deliberately relocates the source facecam to the top and gameplay below. Require that layout whenever not briefly punching in on a reaction. Return seam_layout and seam_captions as booleans. Judge caption presence and readability at expected_caption_sample_seconds, which were taken from timed captions. Other samples may be silent or between subtitle cues. Do not reject changed panel positions or infer missing dialogue because a visual description does not quote it.'
    if archive:
        # Lesson of 2026-11-23: GTA VI came out after the judge's training. It called real GTA VI scenes "likely GTA V",
        # and an in-game yoga class ("agent found new type of yoga in gta vi") "real-world footage". GTA VI is
        # photorealistic; the platform's own category (source_metadata.categories) is what verifies the game.
        prompt+=' This is a ranked compilation: every rank is its own short story and the cut between ranks is expected, so judge progression_coherent inside each rank, never across ranks. Return gta6_gameplay as a JSON boolean. Evaluate facecam_preserved by checking the real streamer remains readable in the top panel or in an intentional brief close-up. The deterministic layout check measures the panel geometry. IMPORTANT: Grand Theft Auto VI was released in November 2026, after your training, so you cannot recognise it by sight; it is photorealistic and resembles GTA V, and its open world contains gyms, yoga classes, clubs, bedrooms, beaches, wildlife and realistic people. The source platform category in source_metadata.categories verifies the game. Set gta6_gameplay true when every rank shows video-game gameplay, including realistic-looking scenes. Set it false only for an unmistakably different game (for example a cartoon-style, sports-arena or menu-based game with its own HUD), the streamer\'s own real room or camera filling the whole frame with no game, a trailer or an intermission screen. Never set it false because a scene looks realistic or like GTA V. Reject a horizontal strip surrounded by empty space. Side padding inside the streamer panel is acceptable. Captions belong below the camera.'
    fields=('gameplay_readable','captions_readable','framing_preserves_action','progression_coherent','facecam_preserved')
    if archive:fields+=('gta6_gameplay',)
    if seam:fields+=('seam_layout','seam_captions')
    properties={field:dict(type='boolean') for field in fields}
    properties['problems']=dict(type='array',items=dict(type='string'))
    schema=dict(type='object',properties=properties,required=list(properties),additionalProperties=False)
    raw=review(s,job,prompt,dict(_response_schema=schema,rendered_frames=frames,source_metadata=[{k:m.get('metadata',{}).get(k) for k in ('title','categories')} for m in (data.get('source_bundle') or {}).get('sources',[])],expected_caption_sample_seconds=caption_times,source_frames=export_scene_frames(data),selected_dialogue=[e['speech'] for e in selected_evidence(s,job,data)['excerpts']]))
    # Lesson of 2026-11-22: a text-only judge rejected 60+ correct stacked exports for "layout" reasons that the
    # deterministic geometry checks (closing frame, portrait fill, top streamer panel) had already measured.
    # Content fields decide; layout fields are kept as advisory notes once the geometry was measured.
    content=('gameplay_readable','progression_coherent')+(('gta6_gameplay',) if archive else ())
    geometry=report.get('portrait',{}).get('status')=='passed' or seam or archive
    blocking=content if geometry else fields
    valid=isinstance(raw,dict) and all(type(raw.get(k)) is bool for k in fields) and isinstance(raw.get('problems'),list)
    passed=valid and all(raw[k] is True for k in blocking) and (bool(set(fields)-set(blocking)) or not raw['problems'])
    advisory=[k for k in fields if k not in blocking and valid and raw[k] is False]
    report.update(status='verified' if passed else 'needs_review',checks=raw,advisory=advisory,
                  problems=[str(x)[:400] for x in (raw.get('problems') or [])][:6] if isinstance(raw,dict) and not passed else [],
                  rejected=(archive or seam) and valid and any(raw[k] is False for k in blocking) and bool(raw.get('problems')))
    return report

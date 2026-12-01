"""Short face emphasis grounded in local detections; never equate a person with a voice."""
import math,re

def detect(frames,models):
    import cv2
    model=models/'face_detection_yunet_2023mar.onnx'
    if not model.is_file():return {}
    result={}
    for seconds,image in frames:
        h,w=image.shape[:2]
        detector=cv2.FaceDetectorYN.create(str(model),'',(w,h),.8,.3,1000)
        _,faces=detector.detect(image)
        result[seconds]=[] if faces is None else [dict(box=[float(f[0])/w,float(f[1])/h,float(f[2])/w,float(f[3])/h],confidence=float(f[14])) for f in faces if f[14]>=.8]
    return result

def validate(value,duration):
    if not isinstance(value,dict):raise ValueError('Invalid face focus')
    box=value.get('box',[]);a=value.get('start');b=value.get('end')
    if len(box)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in box+[a,b]):raise ValueError('Invalid face focus coordinates')
    x,y,w,h=box
    if not (0<=x<1 and 0<=y<1 and .02<w<=1 and .02<h<=1 and x+w<=1.001 and y+h<=1.001 and 0<=a<b<=duration+.001 and b-a<=1.6):raise ValueError('Face focus exceeds source or time limits')
    out=dict(box=box,start=a,end=b,reason=str(value.get('reason',''))[:240])
    if 'payoff' in value:
        window=value['payoff']
        if not isinstance(window,dict):raise ValueError('Invalid reaction window')
        c,d=window.get('start'),window.get('end')
        if any(type(t) not in (int,float) or not math.isfinite(t) for t in (c,d)) or not b+4<=c<d<=duration+.001 or d-c>1.6:
            raise ValueError('Invalid reaction window')
        out['payoff']=dict(start=c,end=d)
    return out

def focus(shot,observation,coverage):
    if shot.get('preserve_pause') or shot.get('cutaway') or shot['end']-shot['start']<.65:return None
    frames=[f for f in observation.get('frames',[]) if shot['start']<=f.get('seconds',-1)<=shot['end']]
    anchors=[f['faces'][0]['box'] for f in frames if len(f.get('faces',[]))==1]
    anchor=anchors[0] if anchors else None
    selected=[]
    for frame in frames:
        faces=sorted(frame.get('faces',[]),key=lambda f:f['box'][2]*f['box'][3],reverse=True)
        if not faces:continue
        regions=[r['box'] for r in frame.get('regions',[]) if r.get('kind')=='speaker' and r.get('confidence',0)>=.85]
        insets=[f for f in faces if any(x<=f['box'][0]+f['box'][2]/2<=x+w and y<=f['box'][1]+f['box'][3]/2<=y+h for x,y,w,h in regions)]
        nearby=[] if anchor is None else [f for f in faces if abs(f['box'][0]+f['box'][2]/2-anchor[0]-anchor[2]/2)<.15 and abs(f['box'][1]+f['box'][3]/2-anchor[1]-anchor[3]/2)<.15]
        if len(insets)==1:chosen=insets[0]
        elif len(nearby)==1:chosen=nearby[0]
        elif len(faces)==1:chosen=faces[0]
        elif faces[0]['box'][2]*faces[0]['box'][3]>=1.8*faces[1]['box'][2]*faces[1]['box'][3]:chosen=faces[0]
        else:continue
        selected.append((frame,chosen['box']))
    if len(selected)<2:return None
    first=selected[0][1]
    if any(abs((b[0]+b[2]/2)-(first[0]+first[2]/2))>.12 or abs((b[1]+b[3]/2)-(first[1]+first[3]/2))>.12 for _,b in selected[1:]):return None
    reaction=any(re.search(r'\b(laugh\w*|surpris\w*|shout\w*|gasps?|open mouth|react\w*)\b',f.get('action',''),re.I) for f,_ in selected)
    if not (reaction or shot.get('zoom_justified')):return None
    # Close-ups punctuate hooks/reactions or short spoken beats, not every long sentence.
    if not reaction and not shot.get('zoom_justified') and shot.get('beat') not in ('hook','payoff','reaction') and shot['end']-shot['start']>4:return None
    box=[sum(b[i] for _,b in selected)/len(selected) for i in range(4)];x,y,w,h=box
    aspect=observation.get('aspect_ratio',16/9)
    ch=min(1,max(h*3,w*aspect*16/9,.28));cw=min(1,ch/aspect*9/16)
    cx=x+w/2;cy=y+h*.7
    crop=[max(0,min(1-cw,cx-cw/2)),max(0,min(1-ch,cy-ch*.38)),cw,ch]
    duration=shot['end']-shot['start'];a=max(0,min(duration-.65,selected[0][0]['seconds']-shot['start']))
    return validate(dict(box=crop,start=round(a,3),end=round(min(duration,a+1.4),3),reason='Visible reaction emphasis' if reaction else 'Brief focus on a stable prominent face during speech; voice identity not inferred'),duration)

def apply(shots,tracks,observations,plans):
    elapsed=0;last=-10;used=0;total=sum(s['end']-s['start'] for s in shots)
    from editorial import speech_coverage
    for shot,plan in zip(shots,plans):
        obs=observations[shot['source']] if shot['source']<len(observations) else {}
        candidate=focus(shot,obs,speech_coverage(tracks[shot['source']]['transcript'],shot['start'],shot['end']))
        budget=.18 if plan.get('content_type')=='gameplay' else .28
        if candidate and elapsed-last>=4 and used+candidate['end']-candidate['start']<=max(1.4,total*budget):
            plan['face_focus']=candidate;plan['effect']='none';plan['zoom_justified']=True
            used+=candidate['end']-candidate['start'];last=elapsed
        elapsed+=shot['end']-shot['start']

def timed_reaction(plan,shot,observation,quality):
    focus=plan.pop('face_focus',None)
    plan.update(sound='none',sound_delay=0)
    if shot.get('preserve_pause'):return
    duration=shot['end']-shot['start']
    if focus:
        x,y,w,h=focus['box']
        for frame in sorted(observation.get('frames',[]),key=lambda f:f.get('seconds',0)):
            t=frame['seconds']-shot['start']
            if not 0<=t<=duration-.7:continue
            action=frame.get('action','').lower()
            if re.search(r'\b(no|not|neutral|without)\b',action) or not re.search(r'\b(laugh\w*|gasps?|shout\w*|mouth open|open mouth|in shock|surpris\w*)\b',action):continue
            if not any(f.get('confidence',0)>=.85 and x<=f['box'][0]+f['box'][2]/2<=x+w and y<=f['box'][1]+f['box'][3]/2<=y+h for f in frame.get('faces',[])):continue
            a=max(0,t-.12)
            plan['face_focus']=validate(dict(box=focus['box'],start=a,end=min(duration,a+1.3),reason='Observed streamer reaction'),duration)
            break
    accent=quality.get('accent') or {}
    if accent.get('sound') in ('scratch','glitch','boom','ding'):
        from sfx import latest_start
        t=accent['at']-shot['start']
        if 0<=t<=latest_start(accent['sound'],duration):plan.update(sound=accent['sound'],sound_delay=t)


def stream_accents(plan,shot,observation):
    """Use the stable streamer crop for an opening beat and a distinct later reaction."""
    focus=plan.get('face_focus')
    if not focus or shot.get('preserve_pause') or shot.get('cutaway'):return
    x,y,w,h=focus['box']
    supported=False
    payoff=None
    duration=shot['end']-shot['start']
    for frame in sorted(observation.get('frames',[]),key=lambda f:f.get('seconds',0)):
        t=frame.get('seconds',-1)-shot['start']
        if not 0<=t<duration:continue
        action=str(frame.get('action','')).lower()
        for face in frame.get('faces',[]):
            fx,fy,fw,fh=face['box'];cx,cy=fx+fw/2,fy+fh/2
            if face.get('confidence',0)<.85 or not (x<=cx<=x+w and y<=cy<=y+h):continue
            labelled=any(a<=cx<=a+b and c<=cy<=c+d for a,c,b,d in
                         (r['box'] for r in frame.get('regions',[]) if r.get('kind')=='speaker' and r.get('confidence',0)>=.85))
            described=len(frame.get('faces',[]))==1 and bool(re.search(r'\b(facecam|face cam|webcam)\b',action))
            if not (labelled or described):continue
            supported=True
            start=round(max(0,t-.12),3)
            if start<focus['end']+4 or start+1.2>duration:continue
            if re.search(r'\b(laughs?|laughing|shouts?|shouting|gasps?|open mouth|mouth open|hands? (?:on|to) (?:their|his|her) head)\b',action) and not re.search(r'\b(no|not|without|neutral)\b',action):
                payoff=dict(start=start,end=round(start+1.2,3))
                break
        if payoff:break
    if not supported:
        plan.pop('face_focus',None)
    elif payoff and focus['end']-focus['start']+1.2<=duration*.18:
        plan['face_focus']=validate(dict(focus,payoff=payoff),duration)


def montage_sample_times(shot, transcript):
    """Inspect the cut itself, including the loudest instant and emphatic dialogue."""
    start,end=shot['start'],shot['end']
    length=end-start
    times=[start+length*f for f in (.03,.25,.5,.75,.97)]
    sound=transcript.get('audio_context',{}).get('loudness') or {}
    step=sound.get('step') or .5
    levels=[(v,(i+.5)*step) for i,v in enumerate(sound.get('db',[])) if start<=(i+.5)*step<end]
    if levels:times.append(max(levels)[1])
    for segment in transcript.get('segments',[]):
        if segment['start']<end and segment['end']>start and re.search(r'[!?]',segment.get('text','')):
            times.append((max(start,segment['start'])+min(end,segment['end']))/2)
            if len(times)>=9:break
    return sorted({round(t,2) for t in times})


def montage_camera(shot, observation, transcript):
    """Anchor this shot's inset to a repeatedly observed facecam and time its close-up."""
    from smart_framing import region
    start,end=shot['start'],shot['end']
    samples=[]
    inferred=[]
    aspect=observation.get('aspect_ratio') or 16/9
    for frame in observation.get('frames',[]):
        if not start<=frame['seconds']<end:continue
        boxes=[r['box'] for r in frame.get('regions',[]) if region(r) and r['kind']=='speaker'
               and r['box'][2]*r['box'][3]<=.4]
        if len(boxes)==1:
            samples.append((frame,boxes[0]))
        elif not boxes:
            # Some vision backends describe the corner without returning a region.
            for clause in re.split(r'[.;]',str(frame.get('action','')).lower()):
                if not re.search(r'face\s?cam|webcam|inset (?:video|screen)',clause):continue
                sides=set(re.findall(r'\b(left|right)\b',clause))
                if len(sides)!=1:continue
                faces=[f['box'] for f in frame.get('faces',[]) if f.get('confidence',0)>=.85]
                candidates=[(x,y,w,h) for x,y,w,h in faces if w<=.22 and
                            (x+w/2<.35 if 'left' in sides else x+w/2>.65)]
                if len(candidates)!=1:continue
                x,y,w,h=candidates[0]
                cw=min(.42,max(.14,w*2.8))
                ch=min(.5,max(.12,cw*aspect*.75,h*1.8))
                inferred.append((frame,[max(0,min(1-cw,x+w/2-cw/2)),max(0,min(1-ch,y+h/2-ch*.42)),cw,ch]))
                break
    if len(samples)<2:
        # An overlay can persist across cuts even when only earlier frames label it.
        anchors=[r['box'] for f in observation.get('frames',[]) for r in f.get('regions',[])
                 if region(r) and r['kind']=='speaker' and r['box'][2]*r['box'][3]<=.4]
        if len(anchors)>=2 and all(max(abs(a-b) for a,b in zip(anchors[0],box))<=.08 for box in anchors):
            ax,ay,aw,ah=anchors[0]
            for f in observation.get('frames',[]):
                if not start<=f['seconds']<end or any(old['seconds']==f['seconds'] for old,_ in samples):continue
                hits=[g for g in f.get('faces',[]) if g.get('confidence',0)>=.85 and
                      ax<=g['box'][0]+g['box'][2]/2<=ax+aw and ay<=g['box'][1]+g['box'][3]/2<=ay+ah]
                if len(hits)==1:samples.append((f,anchors[0]))
    if len(samples)<2 and inferred:
        anchor=(samples or inferred)[0][1]
        def centered(box):
            return all(abs(box[i]+box[i+2]/2-anchor[i]-anchor[i+2]/2)<.07 for i in (0,1))
        samples.extend((frame,anchor) for frame,box in inferred if centered(box))
    stable=len({frame['seconds'] for frame,_ in samples})>=2
    if stable:
        inset=samples[0][1]
        stable=all(max(abs(a-b) for a,b in zip(inset,box))<=.08 for _,box in samples)
    if not stable:
        # Track a repeated corner face only in frames that independently describe a webcam.
        observations=[]
        for f in observation.get('frames',[]):
            if not start<=f['seconds']<end:continue
            action=str(f.get('action','')).lower()
            if not (re.search(r'face\s?cam|webcam|corner[^.]{0,65}headphones',action) or
                    any(region(r) and r['kind']=='speaker' for r in f.get('regions',[]))):continue
            for face in f.get('faces',[]):
                x,y,w,h=face['box'];cx=x+w/2
                if face.get('confidence',0)>=.85 and w<.15 and (cx<.28 or cx>.72):
                    observations.append((f,cx,y+h/2,w,h))
        groups=[]
        for _,cx,cy,_,_ in observations:
            group=[v for v in observations if abs(v[1]-cx)<.04 and abs(v[2]-cy)<.045]
            if len({v[0]['seconds'] for v in group})>=3:groups.append(group)
        if not groups:return None,None
        best=max(groups,key=len)
        if any(abs(g[0][1]-best[0][1])>.09 or abs(g[0][2]-best[0][2])>.1 for g in groups):return None,None
        cx=sum(v[1] for v in best)/len(best);cy=sum(v[2] for v in best)/len(best)
        w=min(.42,max(.15,max(v[3] for v in best)*3,max(v[4] for v in best)*2.1*1080/(692*aspect)))
        h=min(1,w*aspect*692/1080)
        inset=[max(0,min(1-w,cx-w/2)),max(0,min(1-h,cy-h*.46)),w,h]
        samples=[(v[0],inset) for v in best]
    # A speaker annotation may extend far below the webcam into the chat.
    # Place the actual faces inside the panel before the renderer scales it.
    x,y,w,h=inset
    target=1080/692
    if w*aspect/h<target*.8:
        faces=[]
        for frame in observation.get('frames',[]):
            if not start<=frame['seconds']<end:continue
            matches=[f['box'] for f in frame.get('faces',[]) if f.get('confidence',0)>=.8 and
                     x<=f['box'][0]+f['box'][2]/2<=x+w and y<=f['box'][1]+f['box'][3]/2<=y+h]
            if len(matches)==1:faces.extend(matches)
        if faces:
            top=min(b[1]-.45*b[3] for b in faces)
            bottom=max(b[1]+1.4*b[3] for b in faces)
            h=min(1,max(.1,w*aspect/target,bottom-top))
            w=min(1,max(w,h*target/aspect))
            cx=sum(b[0]+b[2]/2 for b in faces)/len(faces)
            inset=[max(0,min(1-w,cx-w/2)),max(0,min(1-h,(top+bottom-h)/2)),w,h]
    main_width=max(.1,min(1,1080/(1228*aspect)))
    main=[(1-main_width)/2,0,main_width,1]
    composition=dict(mode='stack',top_fraction=.36,regions=[inset,main])
    if shot.get('preserve_pause') or shot.get('cutaway'):return composition,None
    moments=[]
    for frame,box in samples:
        x,y,w,h=box
        faces=[f['box'] for f in frame.get('faces',[]) if f.get('confidence',0)>=.8
               and x<=f['box'][0]+f['box'][2]/2<=x+w and y<=f['box'][1]+f['box'][3]/2<=y+h]
        if len(faces)!=1:continue
        t=frame['seconds']
        for clause in re.split(r'[.;]|\bwhile\b|\bwhereas\b',str(frame.get('action','')).lower()):
            if not re.search(r'\b(streamer|face\s?cam|webcam|inset|host)\b',clause) or re.search(r'\b(no|not|without|neutral|character|npc)\b',clause):continue
            expressive=re.search(r'\b(scream\w*|yell\w*|shout\w*|laugh\w*|gasp\w*|mouth (?:wide )?open|open mouth|surpris\w*|jok\w*|grin\w*)\b',clause)
            speaking=re.search(r'\b(speak\w*|talk\w*|say\w*|mouth moving)\b',clause)
            line=next((s for s in transcript.get('segments',[]) if s['start']<=t<=s['end'] and s.get('text','').strip()),None)
            if expressive or (speaking and line):
                score=3 if expressive else 2 if re.search('[!?]',line['text']) else 1
                moments.append((score,t,faces[0]))
                break
    if not moments or end-start<.65:return composition,None
    _,t,(x,y,w,h)=max(moments,key=lambda m:(m[0],-m[1]))
    width=min(1,max(.04,w*2.2,h*1.7*9/(16*aspect)),9/(16*aspect))
    height=min(1,width*aspect*16/9)
    crop=[max(0,min(1-width,x+w/2-width/2)),max(0,min(1-height,y+h/2-height*.44)),width,height]
    a=round(max(0,min(end-start-.65,t-start-.15)),3)
    return composition,validate(dict(box=crop,start=a,end=round(min(end-start,a+1.4),3),
                                     reason='Visible streamer reaction or timed facecam dialogue'),end-start)


def shot_camera(camera, original, shot):
    composition,focus=camera
    if not focus:return composition,None
    a=max(shot['start'],original['start']+focus['start'])
    b=min(shot['end'],original['start']+focus['end'])
    if b-a<.25:return composition,None
    return composition,dict(focus,start=round(a-shot['start'],3),end=round(b-shot['start'],3))

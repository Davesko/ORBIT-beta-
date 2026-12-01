"""Editorial priority for the publishing dashboard and scheduler."""
import math, re

PARTS = (('chat', 'Chat-reakció', 40), ('format', 'Formátum és hossz', 20), ('frame', 'Kép és felirat', 15), ('title', 'Cím', 15), ('check', 'Ellenőrzés', 10), ('history', 'Eddigi eredmény', 15), ('audience', 'Nézőszám', 15), ('story','Nyitás, történet és lezárás',35))


def part(key, got, note):
    spec = next(p for p in PARTS if p[0] == key)
    return dict(key=key, label=spec[1], got=round(max(0.0, min(float(spec[2]), float(got))), 1), max=spec[2], note=note)


PROFILE_PARTS = {
    'sim': (('sim_quality', 'A szimuláció saját minőségmérése', 25), ('sim_payoff', 'Csattanó és vége', 15), ('sim_tension', 'Fordulatok, vezetőváltás', 15),
            ('sim_pace', 'Tempó: gyors kezdés, kevés üresjárat', 10), ('sim_sound', 'Zene és hang', 10), ('format', 'Formátum és hossz', 15), ('title', 'Cím és kérdés', 10)),
    'story': (('story_review', 'Történetszerkesztő ellenőrzése', 20), ('story_engineering', 'Mérnöki szemle', 15), ('story_length', 'Kért hossz', 15),
              ('story_voice', 'Narráció illesztése', 10), ('story_sound', 'Zene és hangeffekt', 10), ('story_motion', 'Eljátszott mozdulatok', 10),
              ('format', 'Formátum és hossz', 10), ('title', 'Cím', 10), ('gpt_review', 'ChatGPT szemle', 40)),
}


def profile_part(kind, key, got, note):
    spec = next(p for p in PROFILE_PARTS[kind] if p[0] == key)
    return dict(key=key, label=spec[1], got=round(max(0.0, min(float(spec[2]), float(got))), 1), max=spec[2], note=note)


def finish(parts, basis):
    avail = sum(x['max'] for x in parts)
    estimate = round(100 * sum(x['got'] for x in parts) / avail, 1) if avail else 0
    return dict(score=round(estimate), estimate=estimate, limited=False, parts=parts, basis=basis)


def compute_sim(facts, title, evidence):
    """Szimgyár (owner, 24 Nov: [request]): a physics Short is judged by its own measurement
    (quality points, payoff, turns, pace, sound), not by a streamer's chat or a GTA title it can never have."""
    m = ((evidence or {}).get('szim') or {}).get('meres') or {}
    P = lambda k, g, n: profile_part('sim', k, g, n)
    parts = []
    q = (m.get('minoseg') or {}).get('pont')
    parts.append(P('sim_quality', 25 * float(q) / 10 if isinstance(q, (int, float)) else 8, 'minőségpont %s / 10' % q if q is not None else 'régi szimuláció, nincs mérés'))
    payoff = m.get('csattano')
    parts.append(P('sim_payoff', 15 if payoff else 4 if payoff is False else 7, 'van csattanó' if payoff else 'nincs csattanó' if payoff is False else 'nincs mérés'))
    turns = m.get('fordulatok')
    leads = m.get('vezetovaltas')
    if isinstance(turns, (int, float)) or isinstance(leads, (int, float)):
        got = 15 * min(1.0, (turns or 0) / 4 * .6 + (leads or 0) / 4 * .4)
        parts.append(P('sim_tension', got, '%s fordulat, %s vezetőváltás' % (turns or 0, leads or 0)))
    else:
        parts.append(P('sim_tension', 6, 'nincs mérés'))
    first, idle = m.get('elso_utkozes'), m.get('uresjarat')
    if isinstance(first, (int, float)) and isinstance(idle, (int, float)):
        got = (5 if first <= 1.0 else 3 if first <= 2.5 else 1) + 5 * max(0.0, 1 - idle / 3)
        parts.append(P('sim_pace', got, 'első ütközés %.1f mp, üresjárat %.1f mp' % (first, idle)))
    else:
        parts.append(P('sim_pace', 4, 'nincs mérés'))
    song = m.get('zene') or ((evidence or {}).get('szim') or {}).get('spec', {}).get('hang', {}).get('zene') or (evidence or {}).get('sound')
    parts.append(P('sim_sound', 10 if m.get('zene') else 6 if song else 2, 'zene: ' + str(m.get('zene') or song) if song else 'nincs zene'))
    duration = facts.get('duration')
    if facts.get('short') is True and isinstance(duration, (int, float)):
        got = 15 if 15 <= duration <= 45 else 10 if duration <= 60 else 5
        parts.append(P('format', got, 'álló Short, %d mp' % round(duration) + ('' if 15 <= duration <= 45 else ' (15-45 mp az ideális)')))
    else:
        parts.append(P('format', 4, 'nem álló Short' if facts.get('short') is False else 'a hossz ismeretlen'))
    t = str(title or '').strip()
    parts.append(P('title', 0 if not t else 10 if '?' in t and len(t) <= 70 else 7 if len(t) <= 70 else 4,
                   'nincs cím' if not t else 'kérdés a címben' if '?' in t else 'van cím, kérdés nélkül'))
    return finish(parts, 'Szimgyár-profil: a szimuláció saját mérései')


def compute_story(facts, title, evidence):
    """Animációs stúdió: a narrated stickman story is judged by its own checks (story editor, engineer, length,
    voice alignment, sound, the movements the rig played), not by streamer facts."""
    r = evidence or {}
    P = lambda k, g, n: profile_part('story', k, g, n)
    parts = []
    review = (r.get('story_review') or {}).get('status')
    parts.append(P('story_review', 20 if review == 'verified' else 8 if review in ('fixed', 'not_verified') else 0, 'szöveg: ' + str(review or 'nincs adat')))
    eng = (r.get('engineering') or {}).get('status')
    parts.append(P('story_engineering', 15 if eng == 'verified' else 0 if eng in ('needs_revision', 'invalid_review') else 6, 'mérnöki szemle: ' + str(eng or 'nincs adat')))
    target, actual = r.get('target_seconds'), (r.get('audio') or {}).get('seconds') or facts.get('duration')
    if isinstance(target, (int, float)) and target and isinstance(actual, (int, float)):
        ratio = actual / target
        parts.append(P('story_length', 15 * max(0.0, 1 - abs(1 - ratio) * 2.5), '%d / %d mp' % (round(actual), round(target))))
    else:
        parts.append(P('story_length', 7, 'a kért hossz ismeretlen'))
    al = r.get('alignment') or {}
    if al.get('lines'):
        parts.append(P('story_voice', 10 * (al.get('aligned') or 0) / al['lines'], '%s / %s mondat illesztve a hanghoz' % (al.get('aligned') or 0, al['lines'])))
    else:
        parts.append(P('story_voice', 4, 'nincs illesztési adat'))
    audio = r.get('audio') or {}
    parts.append(P('story_sound', (6 if audio.get('music') else 0) + (4 if audio.get('effects') else 0),
                   ('saját zene' if audio.get('music') else 'nincs zene') + (' · %s hangeffekt' % audio.get('effects') if audio.get('effects') else '')))
    ev = r.get('events') or {}
    key = ev.get('key_actions') or 0
    if key:
        still = ev.get('neutral_substituted') or 0
        parts.append(P('story_motion', 10 * (key - still) / key, '%s / %s kézi mozdulatot játszik el a báb' % (key - still, key)))
    else:
        parts.append(P('story_motion', 5, 'nincs mozdulat-adat'))
    duration = facts.get('duration')
    if facts.get('short') is True and isinstance(duration, (int, float)):
        parts.append(P('format', 10 if 20 <= duration <= 60 else 5, 'álló Short, %d mp' % round(duration)))
    elif facts.get('short') is False:
        parts.append(P('format', 10 if isinstance(duration, (int, float)) and duration >= 120 else 6, 'fekvő hosszú videó' + (', %d mp' % round(duration) if isinstance(duration, (int, float)) else '')))
    else:
        parts.append(P('format', 4, 'a hossz ismeretlen'))
    t = str(title or '').strip()
    good = bool(t) and len(t) <= 60 and bool(re.match(r'(you|every|could|day)\b', t, re.I))
    parts.append(P('title', 0 if not t else 10 if good else 6, 'nincs cím' if not t else 'a csatorna címképlete' if good else 'van cím, nem a csatorna képlete'))
    # 30 Nov (owner): ChatGPT watches the video and its judgement carries the most weight
    g = r.get('gpt_review') if isinstance(r.get('gpt_review'), dict) else None
    if g and isinstance(g.get('score'), (int, float)):
        word = dict(publish='mehet', fix='javítani kell', reject='nem ajánlott').get(g.get('verdict'), g.get('verdict'))
        parts.append(P('gpt_review', 40 * g['score'] / 100, 'ChatGPT: %d / 100 · %s' % (g['score'], word) + ('; ' + '; '.join(g.get('problems')[:2]) if g.get('problems') else '')))
    else:
        parts.append(P('gpt_review', 16, 'a ChatGPT még nem nézte meg'))
    out = finish(parts, 'Animációs stúdió-profil: a történet saját ellenőrzései + ChatGPT szemle')
    if g and g.get('verdict') == 'reject':
        out['score'] = min(out['score'], 39)
    if g:
        out['gpt_review'] = dict(score=g['score'], verdict=g.get('verdict'), problems=g.get('problems') or [], fixes=g.get('fixes') or [])
    return out


def compute(kind, facts, title, run, moment, history=None, evidence=None):
    """run: what the Short's production recorded (or None); moment: the watcher's moment row (or None).
    Every project kind is scored by its own profile; the clip formula below is the Clip Farm's / Shorts'."""
    if kind == 'sim' and evidence is not None:
        return compute_sim(facts, title, evidence)
    if kind == 'story' and evidence is not None:
        return compute_story(facts, title, evidence)
    parts = []
    watched=bool(run and str(run.get('origin','')).startswith('watch:'))
    def number(value):
        return float(value) if type(value) in (int,float) and math.isfinite(value) and value>=0 else None
    chat=number((moment or {}).get('score'))
    audience=number((moment or {}).get('viewers'))
    history=number(history)

    if chat is not None:
        parts.append(part('chat',40 * (1-math.exp(-chat/20)), 'Chatcsúcs · %s pont' % round(chat,1)))
    if audience is not None:
        parts.append(part('audience',15 * min(1.0,math.log10(1+audience/100)/3),'%s élő néző' % int(audience)))
    duration=number(facts.get('duration'))
    if facts.get('short') is True and duration:
        got = 20 if 20 <= duration <= 45 else 14 if duration <= 59 else 9 if duration <= 90 else 4
        note = 'álló Short, %d mp' % round(duration) + ('' if 20 <= duration <= 45 else ' (20-45 mp az ideális)')
    elif facts.get('short') is False:
        got, note = 6, 'fekvő vagy hosszú videó'
    else:
        got, note = 8, 'a hossz ismeretlen'
    if watched and facts.get('short') is True and duration:
        got=20 if 12<=duration<=59.1 else 10
        note='Álló videó · %s mp' % round(duration,1)
    parts.append(part('format', got, note))
    if run:
        layout, captions = run.get('layout'), bool(run.get('captions'))
        got = (8 if layout == 'stack' else 4 if layout else 0) + (7 if captions else 0)
        note=('facecam felül' if layout=='stack' else 'a teljes kép keretben' if layout else 'nincs képkivágás-adat')+(' · van felirat' if captions else ' · nincs felirat')
        if watched:
            render_checks=(run.get('reference_review') or {}).get('checks') or {}
            frame_fields=('gameplay_readable','captions_readable','framing_preserves_action')
            verified=sum(render_checks.get(k) is True for k in frame_fields)
            got=verified*5
            note='%s / 3 képi feltétel igazolva az exporton' % verified
        parts.append(part('frame',got,note))
    t = str(title or '').strip()
    junk = bool(re.fullmatch(r'(short|clip|video)?[\s_-]*[0-9a-f]{8,}', t.lower())) or not t
    if junk:
        got, note = 0, 'nincs valódi cím'
    elif re.search(r'\|\s*GTA\s?6\s*$', t) and ' | ' in t:
        got, note = 15, 'streamer + játék a címben'
    else:
        got, note = (9 if len(t) <= 70 else 5), 'van cím' + ('' if len(t) <= 70 else ', de hosszú')
    if watched and not junk:
        headline=re.sub(r'^.*?\s\|\s|\s\|\sGTA\s?6\s*$', '',t,flags=re.I).strip()
        got=12 if 3<=len(headline.split())<=16 and len(t)<=90 else 6
        note='A jelenetcím hossza · %s szó' % len(headline.split())
    parts.append(part('title', got, note))
    checked = None
    if run is not None:
        checked = bool(run.get('complete')) and run.get('decode') == 'passed'
        parts.append(part('check', 10 if checked else 6 if run.get('complete') else 0, 'az ellenőrző átengedte' if checked else 'az ellenőrzés nem teljes' if run.get('complete') else 'az ellenőrző nem engedte át'))
    if history is not None:       # learned from the real reach of earlier posts of this streamer (publish_learn)
        parts.append(part('history', 15 * min(1.0, history / 2), 'ennek a streamernek a videói a saját csatornáidon átlag %s%%-án teljesítettek' % round(history * 100)))
    editorial=(run or {}).get('editorial_quality') or {}
    if watched:
        checks=editorial.get('checks') or {}
        keys=('opening_clear','context_sufficient','ending_complete','claims_supported')
        if any(k in checks for k in ('visible_cause','emotional_payoff','sentence_resolved')):keys+=('visible_cause','emotional_payoff','sentence_resolved')
        story=sum(checks.get(k) is True for k in keys)
        parts.append(part('story',35*story/len(keys),'%s / %s igazolt szerkesztői feltétel' % (story,len(keys))))
        weights=dict(chat=15,audience=5,history=5,format=10,title=10)
        for item in parts:
            weight=weights.get(item['key'],item['max'])
            item['got']=round(item['got']*weight/item['max'],1)
            item['max']=weight
    avail=sum(item['max'] for item in parts)
    ceiling=100 if moment is not None or watched else 70
    estimate=round(ceiling*sum(item['got'] for item in parts)/avail,1) if avail else 0
    total=round(estimate)
    basis='Szerkesztői és gyártási ellenőrzések' if watched else 'Chatcsúcs és gyártási adatok' if moment is not None else 'Formátum, cím és gyártási adatok'
    if watched and (editorial.get('status')!='verified' or (editorial.get('render_opening') or {}).get('status')!='passed'):
        total=min(total,39)
        basis='Hiányzó tartalmi vagy nyitóképi jóváhagyás'
    if run and run.get('quality_profile')=='stream-reference-v1' and ((run.get('music_mode','gta6-auto')!='off' and (run.get('music') or {}).get('status')!='mixed') or (run.get('reference_review') or {}).get('status')!='verified'):
        total=min(total,39);basis='Hiányzó zene vagy készvideó-ellenőrzés; a referenciaprofil még nem teljes.'
    if run is not None and not checked:
        total=min(total,39)
        basis='Hiányzó végellenőrzés vagy dekódolási igazolás'
    evidence=(run or {}).get('reference_review') or {}
    issues=(evidence['checks'] if isinstance(evidence.get('checks'),dict) else {}).get('problems') or evidence.get('problems') or editorial.get('problems')
    if total<=39 and isinstance(issues,list) and issues:
        basis='Ellenőrzési kifogás · '+str(issues[0])[:280]
    if moment is not None and not re.search(r'grand theft auto\s*(6|vi)\b|\bgta\s*-?\s*(6|vi)\b', str(moment.get('game') or ''), re.I):
        total,basis=min(total,39),'NEM GTA 6 tartalom · '+str(moment.get('game') or 'ismeretlen játék')

    return dict(score=total, estimate=estimate, limited=total<round(estimate), parts=parts, basis=basis)

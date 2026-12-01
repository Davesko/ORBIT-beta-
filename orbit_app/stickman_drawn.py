"""The studio's side of the drawn stage sets (owner, 25 Nov: build the big library, draw instead of painting wherever the
kit can; paint with FLUX only where it is really needed; [request]).


- place_plates (art step): every place a template fits is laid out and drawn (stickman_set in the media runtime), with its
  exact scales; the rest is left to FLUX.
- refresh (continuity step): the same places laid out again with what the finished script names in them ("the fuse box",
  "the vending machine"), the things the kit has no drawing for drawn by the local model first (learn), and drawn again.
- views / tops / inserts: the extra pictures of drawn places, drawn from the same set; FLUX paints only the others.
- learn: the local writer model draws a missing thing in the kit's drawing language, the local vision model checks the
  picture shows it, and it is kept in Orbit/asset-library/drawn-kit.json for every later episode.
"""
import hashlib
import json
import re
from pathlib import Path

KITE_FREE = re.compile(r"\bkites?\b[^.]{0,60}\b(pops? (?:out|free|loose)|comes? (?:free|loose|down|out)|is free|out of the (?:tree|branches))", re.I)

import stickman_arch as arch
import stickman_kit as kit
import stickman_places as places

LEARN_LIMIT = dict(short=5, long=12)       # new drawings per episode (each is one writer call and one vision check); 30 Nov: more drawn, fewer painted close-ups


def enabled(cfg):
    return (cfg or {}).get('drawn_sets', True) is not False


def store_path(s):
    return Path(s.root) / 'asset-library' / 'drawn-kit.json'


def load_store(s):
    path = store_path(s)
    try:
        data = json.loads(path.read_text()) if path.is_file() else {}
    except (OSError, ValueError):
        data = {}
    data.setdefault('items', {})
    data.setdefault('rejected', [])
    return data


def save_store(s, data):
    path = store_path(s)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(path)


def seed_of(run, pid):
    return int(hashlib.sha256(f'{run}:{pid}'.encode()).hexdigest()[:8], 16)


def folder_of(s, job, run):
    folder = s.safe_path(job['project'], f'runs/{run}/stickman')
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def drawn_size(kind):
    """Drawn places at 2560x1440 (30 Nov: the 1344x768 plates went soft at 1920x1080 and more in medium/close shots)."""
    import stickman_studio as studio
    w, h = studio.plate_size(kind)
    return (int(w * 1.905), int(h * 1.875))


def build(s, job, run, plan, jobs, size):
    import stickman_studio as studio
    folder = folder_of(s, job, run)
    req = dict(folder=str(folder), size=list(size), learned=str(store_path(s)), places=plan.get('sets') or {}, jobs=jobs, _folder=str(folder))
    try:
        return studio.runtime_call(s, 'stickman_set.py', 'build', req, timeout=900)
    except (ValueError, OSError) as error:
        s.job_stage(job['id'], 'story_image', f'Rajzolt díszlet: hiba ({str(error)[-120:]}), FLUX festi')
        return dict(images={}, scales={}, failed=[j['key'] for j in jobs])


def preview(s, job, run, images, label):
    try:
        import story_animation
        ffmpeg = s.root / 'media-runtime/bin/ffmpeg'
        for key, path in images.items():
            story_animation.preview(s, job, run, ffmpeg, Path(path), Path(path).stem, f'{label}: {key}')
    except Exception:
        pass


def place_texts(plan, p):
    """What the story says about one place before the script exists: its name and look, the chapters set there (and
    the hook and mission for the first place)."""
    out = [p.get('name', ''), p.get('look', '')] + sentences_of(plan, p['id'])
    for ch in plan.get('chapters') or []:
        if isinstance(ch, dict) and ch.get('place') == p['id']:
            out += [str(ch.get('summary') or ''), str(ch.get('solution') or '')] + [str((x or {}).get('do') or '') for x in ch.get('steps') or [] if isinstance(x, dict)]
    if (plan.get('places') or [{}])[0].get('id') == p['id']:
        out += [str(plan.get('hook') or ''), str(plan.get('mission') or ''), str(plan.get('premise') or '')]
    return out


def sentences_of(plan, pid):
    return [str(x.get('say') or '') for x in plan.get('shots') or [] if x.get('place') == pid]


def lay_out(s, job, run, plan, cfg, learn_now=False):
    """plan['sets'] = {pid: layout} for every place a template fits (and only those)."""
    import stickman_studio as studio
    kit.load_learned(store_path(s))
    places.reset_index()
    missing_all = studio.absent_things(plan)
    context = ' '.join(str(plan.get(k) or '') for k in ('title', 'premise', 'mission', 'hook'))
    sets = {}
    wanted = []
    plans = {}
    store = load_store(s)
    for key, tpl in (store.get('places') or {}).items():
        places.TEMPLATES.setdefault(key, dict(tpl, pool=[tuple(x) for x in tpl.get('pool') or ()], walls=[tuple(x) for x in tpl.get('walls') or ()],
                                              must=tuple(tpl.get('must') or ()), ceil=tuple(tpl.get('ceil') or ())))
    for p in plan.get('places') or []:
        info = places.plan_place(p, sentences_of(plan, p['id']), missing_all.get(p['id'], ()), seed_of(run, p['id']), plan.get('kind', 'long'), context)
        if not info.get('template'):
            key = invent(s, job, run, p, context)           # 26 Nov: no template -> ORBIT makes one, the place is drawn too
            if key:
                info = places.plan_place(dict(p, name=p.get('name', '')), sentences_of(plan, p['id']), missing_all.get(p['id'], ()), seed_of(run, p['id']),
                                         plan.get('kind', 'long'), context)
                if info.get('template') != key:
                    info = dict(template=key, score=1., named=[], missing=places.unknown_nouns([p.get('look', '')] + sentences_of(plan, p['id'])))
        if not info.get('template'):
            continue
        plans[p['id']] = info
        wanted += [(p, n) for n in info.get('missing') or []]
    learned = {}
    if learn_now and wanted:
        learned = learn(s, job, run, wanted, LEARN_LIMIT.get(plan.get('kind'), 4))
        places.reset_index()
    # 30 Nov toy boat: "by noon" was said in the workshop only, so the footbridge had no time of day of its own; the whole
    # story's time of day is every open-air place's when its own sentences say none
    whole_sky = story_sky(' '.join([context] + [str(plan.get(k) or '') for k in ('goal', 'resolution', 'low_point', 'question')]
                                   + [x.get('say') or '' for x in plan.get('shots') or []]))
    for p in plan.get('places') or []:
        info = plans.get(p['id'])
        if not info:
            continue
        extra = [learned[n] for (q, n) in wanted if q['id'] == p['id'] and n in learned]
        # what the script names now might be newly learned: ask again
        out_ = bool(places.TEMPLATES[info['template']].get('out'))
        named = places.kinds_in(' '.join([p.get('look', '')] + sentences_of(plan, p['id'])), out=out_)
        own = places.kinds_in(str(p.get('look', '')), out=out_)
        # 29 Nov sheep: "you run back across to the barn" stood a barn on the causeway; a building comes only from the
        # place's own look, and what the look names comes first when only ten fit (the kitchen had no stove)
        named = [k for k in own if k in named] + [k for k in named if k not in own and not big_building(k)
                                                  and not (out_ and k in INDOOR_ONLY) and k not in LOOK_ONLY
                                                  and not denied(k, sentences_of(plan, p['id']))]
        # 30 Nov: "a foam dinosaur footprint" stood a green dinosaur statue in the loading bay; the key object's own words
        # name only what it is drawn as, never another kit thing
        key = plan.get('key_object') or {}
        if key.get('name'):
            wrong = set(places.kinds_in(key['name'], out=True)) - {key.get('drawn_as')}
            named = [k for k in named if k not in wrong]
            if key.get('drawn_as') and kit.item(key['drawn_as']) and key['drawn_as'] not in named and re.search(
                    '|'.join(re.escape(w) for w in key['name'].split()[-1:]), ' '.join(sentences_of(plan, p['id'])), re.I):
                named = [key['drawn_as']] + named
        # 30 Nov check video: "the white tent by the fork" stood the tent of the next place in every shot of the junction; a
        # thing that is ANOTHER place of the story stands only there, unless this place's own look names it
        elsewhere = set()
        for q in plan.get('places') or []:
            if q['id'] != p['id']:
                elsewhere |= set(places.kinds_in(' '.join(re.findall(r"[a-z]+", str(q.get('name') or '').lower())[-2:]), out=True))
        named = [k for k in named if k not in elsewhere or k in own]
        args = dict(named=named[:10], absent=missing_all.get(p['id'], ()), learned=extra, story_signs=places.story_signs(place_texts(plan, p)))
        variants = plan.setdefault('set_variants', {})
        if p['id'] not in variants:
            variants[p['id']] = fresh_variant(s, run, p, info['template'], args)
        v = variants[p['id']]
        sky = story_sky(' '.join(sentences_of(plan, p['id'])) + ' ' + context) or whole_sky
        if sky and places.TEMPLATES[info['template']].get('out') and not re.search(r'\b(night|dusk|dawn|sunset|sunrise|evening)\b', str(p.get('look', '')), re.I):
            v['sky'] = sky      # 29 Nov sheep: at 2:10 in the afternoon the field had stars and the farmyard a sunset
        sets[p['id']] = places.world_climate(places.layout(p, info['template'], seed=v.get('seed', seed_of(run, p['id'])), variant=v, **args), context)
        if sky and sets[p['id']].get('out') and v.get('sky') == sky:
            sets[p['id']]['sky'] = sky      # 29 Nov snow bus: "closed for the night" darkened a 3:15 PM sky after the time had set it
        mark_falls(sets[p['id']], sentences_of(plan, p['id']))
    # 29 Nov frost: the garden at 9 PM and the same garden "at seven in the morning" kept the night sky; a night place the
    # story also sees by day gets a day picture of itself (the stage step sends the daytime shots there)
    import copy
    for pid in list(sets):
        d = sets[pid]
        if d.get('out') and d.get('sky') == 'night' and re.search(r"\b(in the morning|next morning|at dawn|sunrise|daylight|the sun comes up|a\.m\.)\b",
                                                                ' '.join(sentences_of(plan, pid)), re.I):
            day = copy.deepcopy(d)
            day['sky'] = 'day'
            sets[pid + '@day'] = day
    # 29 Nov kite: after "the kite pops out of the tree" the kite still hung in the branches; the freed tree is a picture of
    # its own (the stage step sends the later shots there)
    for pid in list(sets):
        if '@' in pid or not any(it.get('kind') == 'kite_tree' for it in sets[pid].get('items') or []):
            continue
        if KITE_FREE.search(' '.join(sentences_of(plan, pid))):
            free = copy.deepcopy(sets[pid])
            for it in free['items']:
                if it.get('kind') == 'kite_tree':
                    it['free'] = True
            sets[pid + '@free'] = free
    remember_sets(s, run, sets)
    plan['sets'] = sets
    return sets


def mark_falls(desc, sentences):
    """The things a place's sentences make fall ("A shelf in the hallway gives way") are drawn apart too, so the renderer
    can tip them over (26 Nov)."""
    import stickman_action as staging
    for text in sentences:
        m = staging.FALLS.search(text or '')
        if not m:
            continue
        noun = m.group(1).lower()
        noun = places.singular(noun)
        cands = [it for it in desc['items'] if it.get('at') == 'floor' and any(noun in n.lower() or n.lower() in noun for n in kit.names_of(it['kind']))]
        if not cands and noun in ('shelf', 'bookcase', 'rack'):
            cands = [it for it in desc['items'] if it['kind'] in ('bookshelf', 'shelving', 'rack', 'shelf_wall')]
        if cands:
            cands[0]['fall'] = True


# ------------------------------------------------------------------ the same background at most once a month

HISTORY_DAYS = 30


def history_path(s):
    return Path(s.root) / 'asset-library' / 'drawn-history.json'


def load_history(s):
    try:
        data = json.loads(history_path(s).read_text())
    except (OSError, ValueError):
        data = []
    return data if isinstance(data, list) else []


def signature(desc):
    return dict(template=desc.get('template'), wall=desc.get('wall'), wall_colour=desc.get('wall_colour'), floor=desc.get('floor') or desc.get('ground'),
                sky=desc.get('sky'), kinds=sorted({it['kind'] for it in desc.get('items') or [] if it.get('at') != 'ceil' and it['kind'] not in places.BLOCKER_KINDS}))


def alike(a, b):
    """0..1: how much two drawn places would look the same to a viewer (same kind of place, same wall, same colour, same things)."""
    if a.get('template') != b.get('template'):
        return 0.
    ka, kb = set(a.get('kinds') or ()), set(b.get('kinds') or ())
    things = len(ka & kb) / max(1, len(ka | kb))
    look = (.35 if a.get('wall') == b.get('wall') else 0) + (.35 if a.get('wall_colour') == b.get('wall_colour') else 0) + (.15 if a.get('floor') == b.get('floor') else 0) + \
           (.15 if a.get('sky') == b.get('sky') else 0)
    return .5 * things + .5 * look


def vary_colour(hexc, r):
    import colorsys
    hexc = (hexc or '#C9C0AE').lstrip('#')
    rr, gg, bb = (int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, sat, val = colorsys.rgb_to_hsv(rr, gg, bb)
    h = (h + r.uniform(-.12, .12)) % 1.
    sat = max(.04, min(.42, sat * r.uniform(.6, 1.6) + r.uniform(0, .05)))
    val = max(.45, min(.92, val * r.uniform(.88, 1.08)))
    return '#%02X%02X%02X' % tuple(int(v * 255) for v in colorsys.hsv_to_rgb(h, sat, val))


# 29 Nov passport: "hang the bell on the desk" and "the gate closes" put a desk and a road barrier on the city street
INDOOR_ONLY = {'desk', 'office_chair', 'sofa', 'bed', 'computer', 'service_counter', 'checkout', 'filing_cabinet', 'printer',
               'bookshelf', 'shelf_boxes', 'shelving', 'wardrobe', 'fridge_home', 'stove', 'sink_counter', 'toilet', 'bathtub',
               'shower', 'tv', 'microwave', 'water_cooler', 'cinema_seats', 'bus_seats', 'display_case', 'dish_rack', 'mall_shop', 'mirror'}
LOOK_ONLY = {'road_gate', 'barrier', 'cardboard_box', 'basket', 'laptop_open', 'clothes_rack', 'campfire'}     # 29 Nov cake: the cake box and the bike basket lay in every place


def denied(kind, sentences):
    """Every time the story names it, it says it is not there (29 Nov desert: "No car can get here" parked a car)."""
    said = 0
    for name in kit.names_of(kind):
        for s in sentences:
            for m in re.finditer(r'(?<![a-z])' + re.escape(name.lower()) + r's?(?![a-z])', s.lower()):
                said += 1
                if not re.search(r"\b(no|not a|not the|not one|without|never a|zero|any)\s+(\w+\s+)?$", s.lower()[:m.start()][-24:]):
                    return False
    return said > 0


def big_building(kind):
    spec = kit.PROC.get(kind) or kit.SPEC.get(kind) or {}
    return bool(spec.get('out')) and float(spec.get('h') or 0) >= 1.8 and float(spec.get('w') or 0) >= 1.5


SAID_TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?|in the (?:morning|afternoon|evening)|at night)?", re.I)


def story_sky(text):
    """'day', 'dusk' or 'night' from the first time of day the story says, or None."""
    for m in SAID_TIME.finditer(text or ''):
        if not (m.group(2) or m.group(3)):
            continue
        h = int(m.group(1))
        part = (m.group(3) or '').lower()
        if h > 23:
            continue
        if part.startswith('p') or 'afternoon' in part or 'evening' in part or (part == 'at night' and h < 12):
            h = h % 12 + 12
        elif part.startswith('a') or 'morning' in part:
            h = h % 12
            if 'morning' in part and h >= 6:
                return 'day'        # 29 Nov passport: "6:40 in the morning" on a busy street had a purple dusk sky
        elif not part and h <= 12:
            continue        # 6:20 alone could be either
        return 'day' if 7 <= h < 17 else 'dusk' if 17 <= h < 20 or 5 <= h < 7 else 'night'
    words = (text or '').lower()
    if re.search(r'\b(midnight|at night|tonight|in the dark)\b', words):
        return 'night'
    if re.search(r'\b(afternoon|morning|noon|midday|lunchtime|lunch break|before lunch)\b', words):
        return 'day'
    if re.search(r'\b(sunset|dusk|evening)\b', words):
        return 'dusk'
    return None


def fresh_variant(s, run, place, tpl_key, args):
    """A look of this place no episode of the last 30 days had: another wall, colour, floor or choice of things until it
    differs enough from every drawn place in the history (owner, 26 Nov: [request]).
"""
    import random
    import time
    now = time.time()
    seen = [h['sig'] for h in load_history(s) if now - h.get('at', 0) < HISTORY_DAYS * 86400 and h.get('run') != run]
    tpl = places.TEMPLATES[tpl_key]
    fam = places.FAMILY.get(tpl_key)
    base = seed_of(run, place['id'])
    best, best_score = None, 9.
    for k in range(8):
        r = random.Random(base * 31 + k)
        v = dict(seed=base + k * 7919)
        if k:
            if not tpl.get('out'):
                v['wall_colour'] = vary_colour(r.choice(tpl.get('wall_colour') or ('#C9C0AE',)), r)
                if fam and r.random() < .6:
                    v['wall'] = r.choice(places.WALL_ALTS[fam])
                if fam and r.random() < .5:
                    v['floor'] = r.choice(places.FLOOR_ALTS[fam])
            else:
                # 30 Nov toy boat: a story told at 11:57 had a starry sky at the footbridge; another look of an open-air
                # place changes its light, never day into night (only the story's own time makes it night)
                v['sky'] = r.choice(('day', 'day', 'dusk'))
            pool = [kk for kk, _ in tpl.get('pool') or ()]
            if len(pool) > 3:
                v['drop'] = r.sample(pool, max(1, len(pool) // 3))
        desc = places.layout(place, tpl_key, seed=v['seed'], variant=v, **args)
        sig = signature(desc)
        score = max([alike(sig, old) for old in seen] or [0.])
        if score < best_score:
            best, best_score = v, score
        if score < .55:
            break
    return dict(best, alike=round(best_score, 2))


def remember_sets(s, run, sets):
    import time
    now = time.time()
    hist = [h for h in load_history(s) if now - h.get('at', 0) < 2 * HISTORY_DAYS * 86400 and h.get('run') != run]
    for pid, desc in sets.items():
        hist.append(dict(at=now, run=run, place=pid, sig=signature(desc)))
    path = history_path(s)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(hist[-2000:], ensure_ascii=False))
    tmp.replace(path)


# ------------------------------------------------------------------ a kind of place the library does not have

WALLS = ['plain', 'brick', 'tiles', 'wood', 'concrete', 'panel', 'wallpaper']
FLOORS = ['tiles', 'wood', 'concrete', 'carpet', 'lino']
GROUNDS = ['grass', 'road', 'sand', 'snow', 'dirt', 'deck', 'roof_tiles', 'water', 'shore', 'ice', 'platform', 'track']
INVENT_SCHEMA = {'type': 'object', 'properties': {
    'outdoors': {'type': 'boolean'},
    'wall': {'type': 'string', 'enum': WALLS}, 'wall_colour': {'type': 'string'}, 'floor': {'type': 'string', 'enum': FLOORS},
    'ground': {'type': 'string', 'enum': GROUNDS}, 'sky': {'type': 'string', 'enum': ['day', 'dusk', 'night']},
    'far': {'type': 'string', 'enum': ['none', 'mountains', 'hills', 'city', 'sea']},
    'dim': {'type': 'boolean'},
    'things': {'type': 'array', 'items': {'type': 'string'}},
    'wall_things': {'type': 'array', 'items': {'type': 'string'}}},
    'required': ['outdoors', 'things']}
INVENT_INSTRUCTION = (
    'You design one place for a flat 2D cartoon (a side view of its back wall, like a stage set). Say whether it is outdoors, '
    'the wall style and a wall colour as #RRGGBB (muted, not pure), the floor (or the ground, sky and what is far away when '
    'outdoors), whether it is dim, then 8 to 14 everyday THINGS that stand on its floor in that kind of place (furniture, '
    'machines, containers, plants, vehicles), most typical first, and 3 to 6 things that hang on its wall. Plain nouns of '
    'one or two words ("vending machine", "fish tank"), no people, no animals, no liquids.')


def invent(s, job, run, place, context):
    """A new kind of place for the library, from the local writer's description of it; its things come from the kit or
    are drawn by ORBIT itself. Kept in drawn-kit.json under 'places' for every later episode."""
    import re
    import stickman_studio as studio
    s.job_stage(job['id'], 'story_image', f'Az ORBIT új helyszínt talál ki a tárba: {place.get("name")}')
    try:
        data = studio.ask(s, job, INVENT_INSTRUCTION, dict(place=place.get('name', ''), look=str(place.get('look') or '')[:300], story=context[:300]),
                          INVENT_SCHEMA, temperature=.4, predict=700, budget=180)
    except ValueError:
        return None
    if not data or not data.get('things'):
        return None
    out = bool(data.get('outdoors'))
    floor_kinds, wall_kinds, unknown = [], [], []
    for name in [str(x) for x in data.get('things') or []][:14] + [str(x) for x in data.get('wall_things') or []][:6]:
        k = places.kinds_in(name, out=True)
        if k:
            sp = kit.item(k[0]) or {}
            (wall_kinds if sp.get('at') == 'wall' else floor_kinds).append(k[0]) if k[0] not in floor_kinds + wall_kinds else None
        elif len(unknown) < 4:
            unknown.append(name.lower())
    if unknown:
        got = learn(s, job, run, [(place, n) for n in unknown], 4)
        for n, k in got.items():
            sp = kit.item(k) or {}
            (wall_kinds if sp.get('at') == 'wall' else floor_kinds).append(k)
        places.reset_index()
    floor_kinds = [k for k in floor_kinds if (kit.item(k) or {}).get('at', 'floor') == 'floor' and not (kit.item(k) or {}).get('door')]
    if len(floor_kinds) < 3:
        return None
    colour = data.get('wall_colour') if re.fullmatch(r'#[0-9A-Fa-f]{6}', str(data.get('wall_colour') or '')) else '#C9C0AE'
    name = ' '.join(re.findall(r'[a-z]+', str(place.get('name', '')).lower().replace('the ', ' ')))[:40].strip() or 'place'
    key = 'invented_' + studio.slug(name, 'place')
    tpl = dict(words=name, out=out, ambient=1. if out else (.5 if data.get('dim') else .8),
               pool=[(k, 2.5 if i < 3 else 1.2) for i, k in enumerate(floor_kinds)], walls=[(k, 1.) for k in wall_kinds], must=() if out else ('door',),
               ceil=() if out else ('bulb',), invented=True, origin=f'{job["project"]}/{run}')
    if out:
        tpl.update(ground=data.get('ground') or 'grass', sky=data.get('sky') or 'day', far=None if data.get('far') in (None, 'none') else data.get('far'))
    else:
        tpl.update(wall=data.get('wall') or 'plain', wall_colour=(colour,), floor=data.get('floor') or 'tiles')
    places.TEMPLATES[key] = tpl
    store = load_store(s)
    store.setdefault('places', {})[key] = dict(tpl, pool=[list(x) for x in tpl['pool']], walls=[list(x) for x in tpl['walls']], must=list(tpl['must']), ceil=list(tpl['ceil']),
                                                wall_colour=list(tpl.get('wall_colour') or ()))
    save_store(s, store)
    s.job_stage(job['id'], 'story_image', f'Új helyszín a tárban: {place.get("name")} ({len(floor_kinds)} tárgy)')
    return key


def place_plates(s, job, run, plan, cfg, learn_now=False):
    """Draw the places' own pictures; returns (plates, scales) of the drawn ones."""
    import stickman_studio as studio
    if not enabled(cfg):
        plan['sets'] = {}
        return {}, {}
    sets = lay_out(s, job, run, plan, cfg, learn_now)
    if not sets:
        return {}, {}
    folder = folder_of(s, job, run)
    names = {p['id']: p.get('name', p['id']) for p in plan.get('places') or []}
    s.job_stage(job['id'], 'story_image', f'Rajzolt díszlet: {", ".join(names.get(k, k) for k in sets)}')
    jobs = [dict(key=pid, file=str(folder / f'place-{pid}.png'), what='place', place=pid) for pid in sets]
    got = build(s, job, run, plan, jobs, drawn_size(plan['kind']))
    for pid in got.get('failed') or []:
        sets.pop(pid, None)
    preview(s, job, run, got.get('images') or {}, 'rajzolt helyszín')
    return got.get('images') or {}, got.get('scales') or {}


def refresh(s, job, run, plan, cfg):
    """Continuity step: lay the drawn places out again with what the script names in them, learning missing things."""
    if not enabled(cfg) or not plan.get('sets'):
        return
    plates, scales = place_plates(s, job, run, plan, cfg, learn_now=True)
    plan.setdefault('plates', {}).update(plates)
    plan.setdefault('scales', {}).update(scales)


def views(s, job, run, plan, view_list):
    """The views of drawn places, drawn; returns (plates, scales, left) where left are the views FLUX still paints."""
    import stickman_studio as studio
    sets = plan.get('sets') or {}
    mine = [v for v in view_list if v['place'] in sets]
    left = [v for v in view_list if v['place'] not in sets]
    if not mine:
        return {}, {}, left
    folder = folder_of(s, job, run)
    s.job_stage(job['id'], 'story_image', f'Rajzolt nézetek: {len(mine)}')
    jobs = [dict(key=v['key'], file=str(folder / f"view-{v['key'].replace('@', '-')}.png"), what='view', place=v['place'], focus=v.get('focus') or '')
            for v in mine]
    got = build(s, job, run, plan, jobs, studio.VIEW_SIZE[plan['kind']])
    failed = set(got.get('failed') or [])
    preview(s, job, run, got.get('images') or {}, 'rajzolt nézet')
    return got.get('images') or {}, got.get('scales') or {}, left + [v for v in mine if v['key'] in failed]


def tops(s, job, run, plan, wanted):
    import stickman_studio as studio
    sets = plan.get('sets') or {}
    mine = [pid for pid in wanted if pid in sets]
    if not mine:
        return {}, {}, list(wanted)
    folder = folder_of(s, job, run)
    jobs = [dict(key=pid + '@top', file=str(folder / f'top-{pid}.png'), what='top', place=pid) for pid in mine]
    got = build(s, job, run, plan, jobs, drawn_size(plan['kind']))
    done = {k.split('@')[0] for k in got.get('images') or {}}
    return got.get('images') or {}, got.get('scales') or {}, [pid for pid in wanted if pid not in done]


def thing_of(s, job, run, plan, text, place, learn_now=True):
    """The kit kind a text is about ("the cracked window pane" -> window), drawing it first when the kit has none."""
    out = bool((plan.get('sets') or {}).get(place.get('id'), {}).get('out')) if place else False
    kinds = places.kinds_in(text, out=True)
    if kinds:
        return kinds[0]
    nouns = places.unknown_nouns([text], limit=2)
    if not nouns or not learn_now:
        return None
    got = learn(s, job, run, [(place or {}, n) for n in nouns[:1]], 1)
    places.reset_index()
    return got.get(nouns[0])


SUBJECT_LEAD = re.compile(r"^(?:an?|the)?\s*(?:(?:extreme |tight |close |side |straight[- ]on |top[- ]down |waterline )?(?:close[- ]?up|view|detail|shot|look)\s+(?:view\s+)?of\s+)?", re.I)
SUBJECT_END = re.compile(r"\b(?:with|on|in|inside|beside|by|under|over|against|at|near|next|held|lying|resting|sitting|showing|just|still|where|while|that|which|as|from|into|onto|across|between|after|before|,)\b|[,.;:(]", re.I)


def subject_of(what):
    """The thing a close-up is of: "close view of the big floor pump with a gauge" -> "the big floor pump"."""
    text = SUBJECT_LEAD.sub('', ' '.join(str(what or '').split()))
    m = SUBJECT_END.search(text)
    return (text[:m.start()] if m and m.start() > 2 else text).strip() or str(what or '')


def inserts(s, job, run, plan, wanted, where):
    """Object close-ups in drawn places, all drawn (26 Nov, owner: [request] — the painted close-ups
    broke the look): a thing the set has, a kit thing it does not have, a thing ORBIT draws itself, or — when the
    sentence is about no thing at all ("the room gets a little quieter") — a closer drawn view of the place. Returns
    ({key: file}, keys left for FLUX)."""
    import stickman_studio as studio
    sets = plan.get('sets') or {}
    jobs = []
    folder = folder_of(s, job, run)
    by_id = {p['id']: p for p in plan.get('places') or []}
    budget = [LEARN_LIMIT.get(plan.get('kind'), 4)]
    for key, what in wanted:
        pid = where.get(key)
        desc = sets.get(pid)
        if not desc:
            continue
        f = str(folder / f'insert-{key}.png')
        # 30 Nov: "big floor pump with a gauge" drew a black tyre stack and "front tire rounded evenly" a filing cabinet:
        # any kit word ANYWHERE in the description picked the item. Only the thing the close-up is OF counts.
        kinds = places.kinds_in(subject_of(what), out=bool(desc.get('out')))
        # 28 Nov: "sound waves disappearing into a block of grey foam" drew an apartment block; a close-up of a small
        # thing is never a building unless the words say building or house
        if not re.search(r"\b(building|house|block of flats|apartment|tower|barn|shop front|church)\b", what, re.I):
            kinds = [k for k in kinds if float((kit.item(k) or {}).get('h', 1.)) <= 1.8 and float((kit.item(k) or {}).get('w', 1.)) <= 2.4]
        have = {it['kind'] for it in desc['items']}
        if kinds and kinds[0] not in have:
            # the place's own kind of that thing (28 Nov: "the metal chair begins to swing" on a chairlift drew a kitchen chair)
            heads = {n.split()[-1] for n in kit.names_of(kinds[0])}
            same = sorted(h for h in have if heads & {n.split()[-1] for n in kit.names_of(h)} | {w for n in kit.names_of(h) for w in n.split()} & heads)
            if same:
                kinds = [same[0]] + kinds[1:]
        if kinds and kinds[0] in have:
            jobs.append(dict(key=key, file=f, what='insert', place=pid, focus=what, item=kinds[0]))
            continue
        kind = kinds[0] if kinds else None
        if not kind and budget[0] > 0:
            budget[0] -= 1
            kind = thing_of(s, job, run, plan, what, by_id.get(pid))
            if kind and not re.search(r"\b(building|house|block of flats|apartment|tower|barn|shop front|church)\b", what, re.I) and \
                    (float((kit.item(kind) or {}).get('h', 1.)) > 1.8 or float((kit.item(kind) or {}).get('w', 1.)) > 2.4):
                kind = None         # the model's pick is a whole building for a small thing: it is painted instead
        if kind:
            jobs.append(dict(key=key, file=f, what='thing', place=pid, focus=what, item=kind))
        # 30 Nov: a 'section' view (a blurred piece of the room) said nothing about the object; it is painted instead
    if not jobs:
        return {}, [k for k, _ in wanted]
    got = build(s, job, run, plan, jobs, drawn_size(plan['kind']))
    images = got.get('images') or {}
    preview(s, job, run, images, 'rajzolt közeli')
    return images, [k for k, _ in wanted if k not in images]


def tools(s, job, run, plan, names, folder):
    """Held tools drawn in the sets' pen on white (the renderer cuts them out): a kit thing, or one ORBIT draws itself."""
    import stickman_studio as studio
    out = {}
    first = (plan.get('places') or [{}])[0]
    budget = LEARN_LIMIT.get(plan.get('kind'), 4)
    for name in names:
        kind = places.kinds_in(name, out=True)
        kind = kind[0] if kind else None
        if not kind and budget > 0:
            budget -= 1
            kind = thing_of(s, job, run, plan, name, first)
        if not kind:
            continue
        path = Path(folder) / f'tool-{studio.slug(name, "tool")}.png'
        sp = kit.item(kind) or {}
        req = dict(output=str(path), white=True, _folder=str(folder))
        if sp.get('arch'):
            req['spec'] = {k: v for k, v in sp.items() if k != 'draw'}
        else:
            req['kind'] = kind
        try:
            studio.runtime_call(s, 'stickman_set.py', 'item', dict(req, learned=str(store_path(s))), timeout=120)
            out[name] = str(path)
        except (ValueError, OSError):
            continue
    if out:
        s.job_stage(job['id'], 'story_image', f'Rajzolt eszközök: {", ".join(out)}')
    return out


# ------------------------------------------------------------------ the model draws what the kit does not have

COLOURS = sorted(kit.PAL)
LEARN_SCHEMA = {'type': 'object', 'properties': {
    'drawable': {'type': 'boolean'},
    'at': {'type': 'string', 'enum': ['floor', 'wall', 'ceil']},
    'width': {'type': 'number'}, 'height': {'type': 'number'}, 'wall_height': {'type': 'number'}, 'movable': {'type': 'boolean'},
    'parts': {'type': 'array', 'items': {'type': 'object', 'properties': {
        'shape': {'type': 'string', 'enum': ['box', 'polygon', 'circle', 'ellipse', 'line']},
        'points': {'type': 'array', 'items': {'type': 'number'}},
        'colour': {'type': 'string', 'enum': COLOURS}}, 'required': ['shape', 'points', 'colour']}}},
    'required': ['drawable', 'at', 'width', 'height', 'parts']}

LEARN_INSTRUCTION = (
    'You draw ONE everyday object for a flat 2D cartoon background, seen exactly from the side (front view), in simple shapes '
    'with dark outlines, like a children\'s picture book. Decide first whether it is a physical thing that can stand on a floor, '
    'hang on a wall or hang from a ceiling; if it is not (an idea, a sound, a person, an animal, a place, a liquid), answer '
    'drawable=false with no parts. Sizes: width and height are in adult heights (an adult = 1.0; a door is 0.8 wide 1.3 high, '
    'a chair 0.3 wide 0.5 high, a cup 0.06). at = floor (stands on the floor), wall (hangs on the wall; wall_height = how high '
    'its bottom edge is above the floor, in adult heights) or ceil. Parts are drawn in order, later parts on top. Coordinates are '
    'inside the object\'s own box: x from 0 (left) to 1 (right), y from 0 (top) to 1 (bottom). box points [x0, y0, x1, y1]; '
    'polygon points [x, y, x, y, ...] (3-10 corners); circle [cx, cy, r] with r in box widths; ellipse [cx, cy, rx, ry]; line '
    '[x0, y0, x1, y1]. Use 6 to 24 parts: the big body first, then the details that make it recognisable (handles, buttons, '
    'screens, legs, labels). Flat colours from the list only. Examples: a toaster is box [0,.1,1,1] chrome, lines for slots '
    '[.25,.1,.45,.1] black and [.55,.1,.75,.1] black, a small lever box [.85,.4,1.05,.5] black; a vending machine is box '
    '[0,0,1,1] red, a glass box [.07,.06,.7,.75] glass, a dark slot box [.1,.82,.65,.93] black, a button panel box '
    '[.75,.2,.93,.35] black.')


def to_spec(name, data):
    parts = []
    for p in data.get('parts') or []:
        pts = [float(v) for v in (p.get('points') or []) if isinstance(v, (int, float))]
        if any(v < -.5 or v > 1.5 for v in pts):
            continue
        col = p.get('colour') if p.get('colour') in kit.PAL else 'grey'
        shape = p.get('shape')
        if shape == 'box' and len(pts) >= 4:
            parts.append(('R', *pts[:4], col))
        elif shape == 'polygon' and len(pts) >= 6:
            parts.append(('P', pts[:20], col))
        elif shape == 'circle' and len(pts) >= 3:
            parts.append(('C', pts[0], pts[1], max(.01, min(.6, pts[2])), col))
        elif shape == 'ellipse' and len(pts) >= 4:
            parts.append(('E', pts[0], pts[1], max(.01, pts[2]), max(.01, pts[3]), col))
        elif shape == 'line' and len(pts) >= 4:
            parts.append(('L', *pts[:4], col))
    w = max(.04, min(4.5, float(data.get('width') or .5)))
    h = max(.04, min(4.5, float(data.get('height') or .5)))
    at = data.get('at') if data.get('at') in ('floor', 'wall', 'ceil') else 'floor'
    y = max(0., min(2., float(data.get('wall_height') or 1.))) if at == 'wall' else 0.
    words = name.split()
    return dict(w=round(w, 3), h=round(h, 3), at=at, y=round(y, 3), move=bool(data.get('movable')) and at == 'floor' and h < 1.3,
                names=[name] + ([words[-1]] if len(words) > 1 else []), parts=[list(p) for p in parts][:40])


def looks_like(s, job, png, name):
    """The local vision model's yes/no on a learned drawing (none installed: accepted)."""
    import base64
    try:
        import studio_ai
        if studio_ai.can_judge(s.root):
            try:
                got = studio_ai.judge(f'This is a simple flat cartoon drawing meant to show "{name}" from the side. Would a viewer recognise it as {name}? '
                                      'Answer JSON {"ok": true/false, "why": "a few words"}.', [base64.b64encode(Path(png).read_bytes()).decode()],
                                      {'type': 'object', 'properties': {'ok': {'type': 'boolean'}, 'why': {'type': 'string'}}, 'required': ['ok', 'why']}, root=s.root)
                return bool(got.get('ok')), str(got.get('why') or '')[:120]
            except (ValueError, OSError) as error:
                studio_ai.failed(error)
        import model_hub
        import story_animation
        from inference_gate import lease
        have = [m.get('name') for m in model_hub.models()]
        model = next((m for m in story_animation.JUDGES if m in have), None)
        if not model:
            return True, ''
        q = (f'This is a simple flat cartoon drawing meant to show "{name}" from the side. Would a viewer recognise it as {name}? '
             'Answer JSON {"ok": true/false, "why": "a few words"}.')
        with lease(s.root):
            reply = model_hub.request('api/chat', dict(model=model, stream=False, think=False, format={'type': 'object', 'properties': {
                'ok': {'type': 'boolean'}, 'why': {'type': 'string'}}, 'required': ['ok', 'why']}, options=dict(temperature=0, num_predict=120),
                messages=[dict(role='user', content=q, images=[base64.b64encode(Path(png).read_bytes()).decode()])]), timeout=240)
        data = json.loads(reply['message']['content'])
        return bool(data.get('ok')), str(data.get('why') or '')[:120]
    except Exception:
        return True, ''


def learn(s, job, run, wanted, limit):
    """{noun: learned kind} for the things the kit could not draw; at most `limit` new drawings this episode."""
    import stickman_studio as studio
    store = load_store(s)
    out, new = {}, 0
    folder = folder_of(s, job, run)
    for place, noun in wanted:
        key = 'learned_' + studio.slug(noun, 'thing')
        if key in store['items']:
            out[noun] = key
            continue
        if noun in store['rejected'] or new >= limit or s.cancelled(job['id']):
            continue
        new += 1
        note = ''
        for attempt in range(2):
            s.job_stage(job['id'], 'story_image', f'Az ORBIT megrajzol egy új tárgyat a tárba: {noun}' + (f' (2. próba: {note})' if attempt else ''))
            try:
                # 26 Nov: the model names the kind of thing and its look, the code draws it (coordinates were nearly always rejected)
                data = studio.ask(s, job, arch.INSTRUCTION + (f' The first drawing was not recognisable ({note}); choose the kind and colours more carefully.' if note else ''),
                                  dict(thing=noun, place=str(place.get('look') or '')[:200], colours=COLOURS), arch.schema(COLOURS), temperature=.3, predict=600, budget=180)
            except ValueError:
                data = {}
            spec = arch.to_spec(noun, data, COLOURS)
            if spec is None:
                store['rejected'].append(noun)
                break
            png = folder / f'learned-{studio.slug(noun, "thing")}.png'
            try:
                studio.runtime_call(s, 'stickman_set.py', 'item', dict(spec=spec, output=str(png), _folder=str(folder)), timeout=120)
            except (ValueError, OSError):
                note = 'could not draw'
                continue
            ok, why = looks_like(s, job, png, noun)
            if ok:
                spec['origin'] = f'{job["project"]}/{run}'
                store['items'][key] = spec
                out[noun] = key
                preview(s, job, run, {noun: str(png)}, 'új tárgy a tárban')
                break
            note = why or 'not recognisable'
        else:
            store['rejected'].append(noun)
        save_store(s, store)
    kit.load_learned(store_path(s))
    return out

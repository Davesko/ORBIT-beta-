"""Many views of one location (owner, 25 Nov, with frames of [request]).

The reference never stands its hero in front of the same three backgrounds. In five minutes it cuts 96 times between
some 35-40 painted views of ONE supermarket: the doors from outside and from inside, the office with its CCTV wall, the
shutter panel, a bird's-eye view of the aisles, aisle 7, the freezers, the back room, the magnetic lock, the roof...
The character often does not move at all; the thing that happens is drawn (the lock clunks, the switch goes OFF) and
that alone tells the story.

This module is pure Python (no model, no files):
- object_shots(shots, ...): a sentence about a thing, not about you ("The heavy steel doors have dropped") becomes a
  painted close-up of that thing (an insert), the event drawn without the character.
- plan_views(plan): which parts of each place the story keeps coming back to ("the side compartment of Engine 1",
  "the wall socket near the screens"): up to VIEW_LIMIT views to paint, each from its own angle.
- view_prompt(view, place, kind, style): the painter's prompt of one view.
- assign(plan): after the stage manager has finished (render time), every picture shot gets the painted view that
  fits its sentence best (shot['view'] = '<place>@v<n>'), the place's own painting for an arrival, and never the same
  picture more than MAX_RUN shots in a row when the place has another one.
"""
import re

VIEW_LIMIT = dict(short=6, long=20)          # views painted per video, besides the places' own paintings
INSERT_LIMIT = dict(short=7, long=26)        # painted object close-ups per video (was 3 / 10, then 5 / 18; 27 Nov owner: more close-ups)
OBJECT_SHARE = dict(short=.16, long=.2)      # at most this part of the picture shots becomes an object close-up
MAX_RUN = 2                                  # the same painting at most this many shots in a row
PICTURE = ('wide', 'medium', 'close', 'crowd', 'pov')

ANGLES = ('eye-level view of one part of the room, closer than the overall view',
          'low-angle view from near the floor, looking slightly up',
          'slightly high-angle view from a corner, looking down',
          'view from the opposite side, looking back towards the entrance',
          'three-quarter side view along the length of the space')

ARTICLE = r"(?:the|a|an|your|its|their|his|her|this|that|one|two|three|four|five|six|some|every)"
NP = re.compile(r"\b" + ARTICLE + r"\s+((?:[a-z0-9'-]+\s+){0,3}[a-z0-9-]+)(\s+of\s+(?:the\s+|a\s+|an\s+)?(?:[a-z0-9-]+\s+){0,2}?[a-z0-9-]+)?"
                r"(?=[\s.,;:!?]|$)", re.I)
# a word that ends a noun phrase too early ("the door is", "a fan that")
CUT = {'is', 'are', 'was', 'were', 'has', 'have', 'had', 'will', 'can', 'and', 'or', 'but', 'that', 'which', 'with', 'to', 'from', 'into', 'onto',
       'in', 'on', 'at', 'for', 'by', 'under', 'over', 'behind', 'near', 'beside', 'until', 'as', 'so', 'then', 'now', 'again', 'still', 'just',
       'up', 'down', 'out', 'off', 'away', 'back', 'it', 'them', 'you', 'your', 'not', 'no', 'never', 'one', 'two', 'three', 'own', 'of',
       'very', 'too', 'only', 'even', 'also', 'here', 'there', 'when', 'while', 'if', 'than', 'like', 'through', 'across', 'along', 'toward',
       'towards', 'around', 'against', 'inside', 'outside', 'between', 'before', 'after', 'its', 'their', 'his', 'her', 'this', 'that', 'the', 'a', 'an'}
ABSTRACT = {'way', 'time', 'moment', 'minute', 'minutes', 'second', 'seconds', 'hour', 'hours', 'day', 'days', 'night', 'week', 'problem', 'idea',
            'plan', 'chance', 'choice', 'rule', 'rules', 'policy', 'answer', 'question', 'reason', 'truth', 'end', 'start', 'side', 'top', 'bottom',
            'air', 'breath', 'silence', 'noise', 'sound', 'voice', 'dark', 'darkness', 'light', 'heat', 'cold', 'power', 'hands', 'hand', 'fingers',
            'head', 'eyes', 'eye', 'face', 'feet', 'foot', 'legs', 'arms', 'arm', 'back', 'chest', 'body', 'mind', 'heart', 'stomach', 'strength',
            'lot', 'bit', 'piece', 'part', 'rest', 'thing', 'things', 'something', 'nothing', 'everything', 'one', 'ones', 'other', 'others', 'step',
            'steps', 'mission', 'goal', 'job', 'shift', 'work', 'life', 'world', 'hope', 'fear', 'luck', 'help', 'trouble', 'risk', 'danger', 'meters',
            'metres', 'inches', 'feet', 'percent', 'level', 'levels', 'number', 'count', 'list', 'line', 'row', 'rows', 'floor', 'ground', 'room',
            'place', 'area', 'space', 'inside', 'outside', 'centre', 'center', 'middle', 'corner', 'edge', 'wall', 'walls', 'ceiling'}
PEOPLE = re.compile(r"\b(man|woman|men|women|guy|girl|boy|kid|child|children|baby|nurse|doctor|pilot|driver|captain|guard|manager|worker|workers|officer|"
                    r"clerk|cook|chef|farmer|teacher|stranger|someone|somebody|passenger|passengers|neighbou?r|customer|customers|crowd|people|person|"
                    r"zombie|zombies|dog|cat|bird|mouse|he|she|him|her|his|hers|we|us|everyone|nobody|anyone)\b", re.I)
YOU = re.compile(r"\b(you|your|yours|yourself)\b", re.I)
NUMBERS = re.compile(r"\b\d+\b|\b(two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|thirty|forty|fifty|hundred|thousand|dozen)\b", re.I)
THING_START = re.compile(r"^\s*(?:the|a|an|its|one|every)\s+", re.I)
EVENT = re.compile(r"\b(is|are|was|were|has|have|had|sits?|stands?|hangs?|lies|stays?|stops?|starts?|drops?|dropped|falls?|fell|opens?|opened|"
                   r"closes?|closed|shuts?|slams?|clicks?|clunks?|locks?|locked|turns?|spins?|blinks?|flickers?|buzz(es)?|hums?|dies|died|goes|went|"
                   r"breaks?|broke|cracks?|leaks?|drips?|fills?|rises?|rose|sinks?|glows?|beeps?|rings?|shakes?|moves?|rolls?|slides?|swings?|"
                   r"burns?|melts?|freezes?|froze|empt(y|ies)|runs?|ran|holds?|works?|fails?|bends?|snaps?|pops?|tips?|creaks?)\b", re.I)


VERBS = re.compile(r"(find|finds|found|pump|pumps|start|starts|begin|begins|need|needs|keep|keeps|make|makes|let|lets|take|takes|give|gives|"
                   r"get|gets|got|come|comes|came|go|go|look|looks|seem|seems|feel|feels|smell|smells|sound|sounds|reach|reaches|touch|touches|"
                   r"push|pushes|pull|pulls|press|presses|grab|grabs|slip|slips|scrape|scrapes|hiss|hisses|pop|pops|snap|snaps|tell|tells|say|says|"
                   r"slows|slow|bites?|cuts?|drags?|lifts?|rests?|waits?|fits?|catch(es)?|hits?|bangs?|crash(es)?|spreads?|grows?|shrinks?)", re.I)
NOUNISH = {'lock', 'locks', 'ring', 'drop', 'drip', 'leak', 'crack', 'fill', 'turn', 'glow', 'light', 'lights', 'hold', 'roll', 'slide', 'swing',
           'switch', 'spring', 'pump', 'press', 'snap', 'pop', 'tip', 'run', 'break', 'stand', 'stands', 'hang', 'stop', 'start', 'drill', 'saw', 'hammer'}
ADJ = {'steady', 'silent', 'loud', 'heavy', 'tiny', 'dark', 'bright', 'cold', 'hot', 'warm', 'wet', 'dry', 'empty', 'full', 'big', 'small', 'old', 'new',
       'long', 'short', 'high', 'low', 'thin', 'thick', 'strong', 'weak', 'quiet', 'safe', 'open', 'closed', 'still', 'same', 'next', 'last', 'first'}
VERBS_MORE = ('slows', 'slow', 'bite', 'bites', 'cut', 'cuts', 'drag', 'drags', 'lift', 'lifts', 'rest', 'rests', 'wait', 'waits', 'fit', 'fits', 'catch',
              'catches', 'hit', 'hits', 'bang', 'bangs', 'crash', 'crashes', 'spread', 'spreads', 'grow', 'grows', 'shrink', 'shrinks')
THING_ING = {'ceiling', 'building', 'railing', 'ring', 'string', 'wing', 'king', 'spring', 'swing', 'bed', 'shed', 'sled', 'sleeping', 'ceiling', 'awning', 'lid', 'bed'}


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", str(text or '').lower()) if len(w) > 2 and w not in CUT and w not in ABSTRACT}


def head(phrase):
    w = re.findall(r"[a-z0-9]+", str(phrase or '').lower())
    w = [x for x in w if x not in ('of', 'the', 'a', 'an')]
    if not w:
        return ''
    h = w[-1] if not re.search(r'\bof\b', str(phrase)) else re.split(r'\s+of\s+', str(phrase).lower())[0].split()[-1]
    return h[:-1] if len(h) > 4 and h.endswith('s') and not h.endswith('ss') else h


def phrases(text):
    """The concrete things a sentence names, in order: 'the side compartment of engine 1', 'the wall socket'."""
    out = []
    tokens = re.findall(r"[A-Za-z0-9'-]+|[.,;:!?]", str(text or ''))
    low = [t.lower() for t in tokens]
    articles = set(ARTICLE[3:-1].split('|'))
    def run(k, most):
        got = []
        while k < len(low) and len(got) < most and re.match(r"[a-z0-9'-]+$", low[k]) and low[k] not in CUT:
            w = low[k]
            if got and (EVENT.fullmatch(w) or VERBS.fullmatch(w) or w.endswith('ly') or re.search(r'wards?$', w)):
                after = low[k + 1] if k + 1 < len(low) else '.'
                # "the fridge lock has engaged", "the drip slows": a word that is also a thing ends the phrase as a noun
                if w in NOUNISH and (after in CUT or not re.match(r'[a-z]', after) or EVENT.fullmatch(after) or VERBS.fullmatch(after)):
                    got.append(w)
                break
            got.append(w)
            k += 1
        return got, k
    for i, w in enumerate(low):
        if w not in articles:
            continue
        body, k = run(i + 1, 4)
        if not body:
            continue
        phrase = ' '.join(body)
        # "the side compartment of engine 1": the 'of' part belongs to the thing
        if k + 1 < len(low) and low[k] == 'of':
            j = k + 1 + (low[k + 1] in ('the', 'a', 'an'))
            tail, _ = run(j, 3)
            if tail:
                phrase += ' of ' + ' '.join(tail)
        h = head(phrase)
        if not h or h in ADJ or h in ABSTRACT or h + 's' in ABSTRACT or h in CUT or h.isdigit() or re.search(r'(ing|ly|ed)$', h) and h not in THING_ING or PEOPLE.fullmatch(h or '-') or len(h) < 3:
            continue
        out.append(phrase)
    return out


def focus(shot):
    """The thing a picture shot is about, or ''."""
    found = phrases(shot.get('say'))
    return found[0] if found else ''


def is_object_sentence(text, names=()):
    """'The heavy steel doors have dropped and will not lift.' - a thing and what happens to it, nobody in it."""
    t = ' '.join(str(text or '').split())
    if not t or YOU.search(t) or PEOPLE.search(t) or NUMBERS.search(t):
        return False
    if any(n and re.search(r'\b' + re.escape(n) + r'\b', t, re.I) for n in names):
        return False
    if not THING_START.match(t) or not EVENT.search(t):
        return False
    first = phrases(t[:60])
    return bool(first)


def object_shots(shots, kind='long', names=(), have=0):
    """Sentences about a thing become a painted close-up of it with the event drawn (no stickman), spread through the
    video: never the first picture of a chapter or place, never two in a row, at most OBJECT_SHARE of the pictures and
    INSERT_LIMIT inserts in all (the ones the writer asked for count). Returns how many were made."""
    pictures = [i for i, s in enumerate(shots) if s.get('kind') in PICTURE]
    limit = min(INSERT_LIMIT[kind] - have, int(len(pictures) * OBJECT_SHARE[kind]) + 1)
    made = 0
    for i in pictures:
        if made >= limit:
            break
        shot = shots[i]
        prev = shots[i - 1] if i else None
        if not prev or prev.get('kind') in ('title', 'insert') or prev.get('place') != shot.get('place') or shot.get('controlled'):
            continue
        if shot.get('crowd') or shot.get('door') or shot.get('moved') or shot.get('travel'):
            continue
        say = shot.get('say') or ''
        if not is_object_sentence(say, names):
            continue
        thing = phrases(say)[0]
        shot['kind'] = 'insert'
        shot['insert_what'] = f"{thing}, showing exactly this moment: {' '.join(say.split())[:150]}"
        shot['label'] = ''
        shot['actors'] = []
        shot['object_shot'] = True
        shot.pop('crowd', None)
        made += 1
    return made


def plan_views(plan):
    """[{key, place, focus, angle, words}] - the parts of each place the sentences keep coming back to. A place gets
    views in proportion to its picture shots (at least one when it has three or more); the most named things first."""
    kind = plan.get('kind', 'long')
    shots = plan.get('shots') or []
    places = [p['id'] for p in plan.get('places') or []]
    count = {p: 0 for p in places}
    things = {p: {} for p in places}
    for s in shots:
        p = s.get('place')
        if p not in count or s.get('kind') not in PICTURE:
            continue
        count[p] += 1
        f = focus(s)
        if f:
            h = head(f)
            entry = things[p].setdefault(h, dict(phrase=f, n=0, first=len(things[p])))
            entry['n'] += 1
            if len(f) > len(entry['phrase']) and len(f) < 60:
                entry['phrase'] = f
    total = sum(count.values()) or 1
    budget = VIEW_LIMIT[kind]
    share = {p: (max(1, round(budget * count[p] / total)) if count[p] >= 3 else 0) for p in places}
    while sum(share.values()) > budget:
        p = max(share, key=lambda k: share[k])
        share[p] -= 1
    views, n = [], 0
    for p in places:
        ranked = sorted(things[p].items(), key=lambda kv: (-kv[1]['n'], kv[1]['first']))
        picked = [v['phrase'] for _, v in ranked[:share[p]]]
        while len(picked) < share[p]:
            picked.append('')         # no named thing left: another angle of the whole place
        for k, f in enumerate(picked):
            n += 1
            views.append(dict(key=f'{p}@v{k + 1}', place=p, focus=f, angle=ANGLES[(n + k) % len(ANGLES)], words=sorted(words(f))))
    return views


def view_prompt(view, place, kind, style):
    frame = 'vertical 9:16 composition' if kind == 'short' else 'wide 16:9 composition'
    look = str((place or {}).get('look') or view.get('place') or '')
    if view.get('focus'):
        subject = (f"{view['focus']} is the main subject, large and clearly visible in the middle ground, seen in its place inside {look}")
    else:
        subject = f"another part of {look}, different from the overall view, with its own furniture and objects"
    return (f"{style} {frame}, {view['angle']}. {subject}. Same place, same colours and same light as the rest of this location. Rich in detail: "
            'many small objects on shelves and walls, textured walls and floor, depth from foreground to background. A flat, clear floor across '
            'the bottom quarter of the image where figures could stand. Completely empty: no people, no figures, no characters, no animals, '
            'no text, no letters, no logos.')


def assign(plan):
    """shot['view'] for every picture shot, from the views that were painted (plan['views'] with keys in plan['plates']).
    Returns how many shots show something other than their place's own painting."""
    plates = plan.get('plates') or {}
    views = [v for v in plan.get('views') or [] if v.get('key') in plates]
    by_place = {}
    for v in views:
        by_place.setdefault(v['place'], []).append(v)
    shots = plan.get('shots') or []
    run_key, run_len, last_place, changed = None, 0, None, 0
    used = {}
    for i, shot in enumerate(shots):
        shot.pop('view', None)
        p = shot.get('place')
        if shot.get('kind') not in PICTURE or shot.get('controlled'):
            if shot.get('kind') in ('title', 'card'):
                run_key, run_len = None, 0
            continue
        mine = by_place.get(p) or []
        key = p
        arriving = p != last_place or shot.get('travel') == 'arrive'
        if mine and not arriving and not shot.get('door') and not shot.get('moved'):
            said = words(shot.get('say'))
            best = max(mine, key=lambda v: (len(said & set(v['words'])), -used.get(v['key'], 0)))
            if said & set(best['words']):
                key = best['key']
            elif run_key == p and run_len >= MAX_RUN:
                key = min(mine, key=lambda v: used.get(v['key'], 0))['key']
            elif run_key and run_key != p and run_key.split('@')[0] == p and run_len < MAX_RUN:
                key = run_key          # the same part of the room while the sentences stay there
            if key == run_key and run_len >= MAX_RUN:
                others = [v['key'] for v in mine if v['key'] != key] + ([p] if key != p else [])
                if others:
                    key = min(others, key=lambda k: used.get(k, 0))
        if key != p:
            shot['view'] = key
            changed += 1
        used[key] = used.get(key, 0) + 1
        run_len = run_len + 1 if key == run_key else 1
        run_key, last_place = key, p
    return changed

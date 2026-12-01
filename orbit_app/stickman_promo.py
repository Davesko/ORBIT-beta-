"""Promo Shorts cut from a long stickman video (owner, 24 Nov: [request]).


A promo is not a crop of the 16:9 picture: the chosen stretch of the long video's own plan (the same staged shots, the
same voice, the same sounds and music) is drawn again at 9:16, over the same places painted upright, and ends on a
card that sends the viewer to the full video. Pure Python: the studio calls cuts() and shots_for(); the tests too.

- cuts(): the stretches worth a Short. The opening (the hook and the first trouble, stopping where the question is
  open), the chapter of the low point and the chapter with the most to see, 30-58 s each, cut at sentence ends, never two of the same stretch.
- shots_for(): those shots moved to start at 0 with the words of the captions, plus the end card.
- texts(): title, description and hashtags of a promo, pointing at the long video."""
import re

LOW, HIGH, BEST = 30., 58., 45.
END_CARD = 2.6
ACTION_MARKS = ('click', 'grab', 'puff', 'lines', 'strain', 'turn', 'impact', 'scribble', 'whoosh', 'burst', 'flash')


def length(shots):
    return float(shots[-1]['end']) - float(shots[0]['start']) if shots else 0.


def chapters(shots):
    """[(first index, last index)] of the parts between title cards; the opening before the first title is part 0."""
    out, start = [], 0
    for i, shot in enumerate(shots):
        if shot.get('kind') == 'title' and i > start:
            out.append((start, i - 1))
            start = i
    out.append((start, len(shots) - 1))
    return out


def action(shots):
    """How much there is to see: contact moments, moved and opened things, people and animals, light."""
    score = 0.
    for shot in shots:
        score += sum(1 for b in shot.get('beats') or [] if b.get('mark') in ACTION_MARKS)
        score += 2 * bool(shot.get('moved')) + 2 * bool(shot.get('door')) + 1.5 * bool(shot.get('crowd')) + bool(shot.get('fx'))
        score += sum(1 for a in shot.get('actors') or [] if str(a.get('who', '')).startswith('extra') or a.get('lit'))
    return score


def trim(shots, a, b):
    """The longest stretch from a that fits HIGH, ending at a sentence end; None when it stays under LOW."""
    while a <= b and shots[a].get('kind') in ('title', 'card') and length(shots[a:b + 1]) > LOW + 3:
        a += 1                               # a Short opens on the picture, not on a chapter card
    end = b
    while end > a and length(shots[a:end + 1]) > HIGH:
        end -= 1
    while end > a and (shots[end].get('kind') in ('title',) or shots[end].get('travel') == 'leave'):
        end -= 1                             # not on a chapter card, not half way out of a door
    if length(shots[a:end + 1]) < LOW:
        return None
    return a, end


def words(text):
    return {w for w in re.findall(r"[a-z']{4,}", str(text or '').lower())}


def low_chapter(shots, parts, low_point):
    """The part (index into parts) whose sentences tell the low point, or None."""
    want = words(re.split(r'(?<=[.!?])\s+', str(low_point or '').strip())[0] if low_point else '')
    if len(want) < 3:
        return None
    best, score = None, .5
    for k, (a, b) in enumerate(parts):
        for shot in shots[a:b + 1]:
            got = len(want & words(shot.get('say'))) / len(want)
            if got > score:
                best, score = k, got
    return best


def cuts(plan, n=3):
    """[dict(first, last, start, end, part)] of up to n promo stretches of a long video's timed shots."""
    shots = plan.get('shots') or []
    if plan.get('kind') != 'long' or not shots or 'start' not in shots[0]:
        return []
    parts = chapters(shots)
    out, used = [], set()

    def take(first, last, part):
        span = set(range(first, last + 1))
        if span & used:
            return False
        used.update(span)
        out.append(dict(first=first, last=last, start=round(float(shots[first]['start']), 3), end=round(float(shots[last]['end']), 3), part=part))
        return True

    # 1. the opening: the hook and the first trouble, running on into the first chapter until the length is right
    a = 0
    b = a
    while b + 1 < len(shots) and length(shots[a:b + 2]) <= BEST + 6:
        b += 1
    got = trim(shots, a, b)
    if got:
        take(*got, 'opening')
    # 2. the chapters: the low point first (the moment it all seems lost is the strongest pull, owner 24 Nov: [request]), then the ones with the most to see
    #
    ranked = sorted(range(1, len(parts)), key=lambda k: -action(shots[parts[k][0]:parts[k][1] + 1]))
    low = low_chapter(shots, parts, plan.get('low_point'))
    if low in ranked:
        ranked = [low] + [k for k in ranked if k != low]
    for k in ranked:
        if len(out) >= n:
            break
        first, last = parts[k]
        got = trim(shots, first, last)
        if got:
            take(*got, f'chapter {k}')
    return sorted(out, key=lambda c: c['start'])[:n]


def shots_for(plan, cut, label):
    """The cut's shots moved to start at 0, its caption words, and the end card; (shots, words, seconds)."""
    t0 = cut['start']
    shots, last_title = [], (None, -9)
    for i, shot in enumerate(plan['shots'][cut['first']:cut['last'] + 1]):
        if shot.get('kind') == 'title':
            name = re.sub(r'[^a-z ]', '', re.sub(r'^\s*\w+\s+problem\b', '', str(shot.get('say') or '').lower())).strip()
            if name and name == last_title[0] and i - last_title[1] <= 4:
                continue                     # "The Water." and "Second problem. The water." two cards apart: one card
            last_title = (name, i)
        copy = {k: v for k, v in shot.items() if k != 'say'}
        copy['review_say'] = shot.get('say', '')
        copy['start'] = round(float(shot['start']) - t0, 3)
        copy['end'] = round(float(shot['end']) - t0, 3)
        shots.append(copy)
    end = shots[-1]['end']
    shots.append(dict(kind='card', place=shots[-1].get('place'), hud=shots[-1].get('hud', ''), actors=[], sound='none', beats=[],
                      card=dict(type='title', label='Full video on the channel', title=label[:24]), start=end, end=round(end + END_CARD, 3), promo_end=True))
    words = [dict(w, s=round(w['s'] - t0, 3), e=round(w['e'] - t0, 3)) for w in plan.get('word_times') or []
             if t0 - .01 <= float(w.get('s', -1)) < cut['end'] - .02]
    return shots, words, round(end + END_CARD, 3)


def texts(plan, cut, k):
    """Upload text of promo k (1-based): a title of its own from what the stretch shows, the long video named."""
    shots = plan['shots'][cut['first']:cut['last'] + 1]
    long_title = plan.get('title') or ''
    hud = next((str(x.get('hud') or '') for x in shots if x.get('hud')), '')
    day = re.search(r'\b(day|night|hour|floor)\s+(\d{1,4})\b', hud + ' ' + ' '.join(x.get('say', '') for x in shots[:4]), re.I)
    first = next((x.get('say', '') for x in shots if x.get('say') and x.get('kind') not in ('card', 'title')), '')
    if cut['part'] == 'opening':
        # never the long video's own title: two videos of one name confuse the channel and the search
        title = (f'{day.group(1).title()} {day.group(2)} | {long_title}' if day else f'How It Starts | {long_title}')
    else:
        chapter = next((((x.get('card') or {}).get('title') or x.get('say') or '') for x in plan['shots'][max(0, cut['first'] - 1):cut['first'] + 1]
                        if x.get('kind') == 'title'), '')
        chapter = re.sub(r'^(first|second|third|fourth|fifth|last|final)\s+problem\.?\s*', '', chapter.strip().rstrip('.'), flags=re.I)
        title = (f'{day.group(1).title()} {day.group(2)}: ' if day else '') + (chapter.title() if chapter else first.rstrip('.'))
        title = f'{title} | {long_title}' if len(title) + len(long_title) < 90 else title
    title = title[:95]
    description = f"{first}\n\nFull video: \"{long_title}\" on the channel.".strip()
    words = [w.lower() for w in re.findall(r'[A-Za-z]{5,}', long_title) if w.lower() not in ('would', 'their', 'there', 'about', 'every')][:3]
    tags = ['#shorts', '#animation', '#story'] + ['#' + w for w in words]
    text = (f"CÍM:\n{title}\n\nLEÍRÁS:\n{description}\n\nHASHTAGEK:\n{' '.join(tags)}\n\n"
            f'(ORBIT készítette: promó Short a hosszú videóból ({k}.). Tedd fel a hosszú videó előtt vagy után, és a "Related video" mutasson a hosszúra. '
            'Magától semmit nem tesz közzé.)\n')
    return dict(title=title, description=description, hashtags=tags, text=text)

"""Real word times of the narration: Whisper (MLX, word_timestamps) listens to each TTS clip and its words are matched to the
KNOWN text. Runs as `align_runtime.py align <request.json>` in the media runtime and prints one JSON line.

A time is an estimate of Whisper's, never an exact truth (audit 17 Nov): every line carries its coverage (how many of the known
words were found in what Whisper heard), and a line below the threshold stays with the length-weighted estimate.
Numbers and times written as digits are compared in the form the TTS reads them (speakable text is what is aligned).
"""
import difflib, json, re, sys
from pathlib import Path


def norm(word):
    return re.sub(r"[^a-z0-9']", '', str(word).lower())


ONES = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
        'eighteen nineteen').split()
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()
SAME = {'meter': 'metre', 'meters': 'metres', 'kilometer': 'kilometre', 'kilometers': 'kilometres', 'centimeter': 'centimetre',
        'centimeters': 'centimetres', 'millimeter': 'millimetre', 'millimeters': 'millimetres', 'liter': 'litre', 'liters': 'litres',
        'ok': 'okay', 'percent': 'per', '%': 'per'}


def number_words(n):
    if n < 20:
        return [ONES[n]]
    if n < 100:
        return [TENS[n // 10 - 2]] + ([ONES[n % 10]] if n % 10 else [])
    if n < 1000:
        return [ONES[n // 100], 'hundred'] + (number_words(n % 100) if n % 100 else [])
    if n < 1000000:
        return number_words(n // 1000) + ['thousand'] + (number_words(n % 1000) if n % 1000 else [])
    return [str(n)]


def tokens(word):
    """One written word as the spoken tokens it stands for (2 Dec: Whisper writes "9.56 p.m.", "3 minutes", "74 meters" where the
    known text says "nine fifty-six PM", "three minutes", "seventy-four metres" - 0.0-0.8 coverage on correct lines)."""
    w = str(word).lower().replace('\u2019', "'")
    if re.fullmatch(r'[ap]\.?m\.?[.,!?]?', w):
        return [w[0] + 'm']
    m = re.fullmatch(r'\W*(\d{1,2})[:.](\d{2})\W*', w)
    if m and int(m.group(1)) <= 23 and int(m.group(2)) <= 59:
        h, mi = int(m.group(1)), int(m.group(2))
        return number_words(h % 12 or 12) + ([] if not mi else ['oh', ONES[mi]] if mi < 10 else number_words(mi))
    m = re.fullmatch(r'\W*(\d[\d,]*)(st|nd|rd|th)?(%?)\W*', w)
    if m and len(m.group(1).replace(',', '')) <= 6:
        out = number_words(int(m.group(1).replace(',', '')))
        return out + (['per', 'cent'] if m.group(3) else [])
    out = []
    for part in re.split(r'[-\u2013/]', w):
        k = norm(part)
        if k:
            out.append(SAME.get(k, k))
    return out


def match(text, heard):
    """Known words -> heard times. `heard` = [{word, start, end}]. Both sides are compared as spoken tokens (numbers as words,
    hyphenated words split), a heard word's time shared by its tokens. Unmatched words get a time between their matched
    neighbours (confidence 0). Returns (words [{w, s, e, ok}], coverage 0..1)."""
    known = text.split()
    heard = [h for h in heard if tokens(h.get('word', '')) and isinstance(h.get('start'), (int, float)) and isinstance(h.get('end'), (int, float))]
    ktok, kown = [], []
    for i, w in enumerate(known):
        for tk in tokens(w):
            ktok.append(tk)
            kown.append(i)
    htok, htime = [], []
    for h in heard:
        parts = tokens(h['word'])
        span = (float(h['end']) - float(h['start'])) / len(parts)
        for k, tk in enumerate(parts):
            htok.append(tk)
            htime.append((float(h['start']) + span * k, float(h['start']) + span * (k + 1)))
    out = [None] * len(known)
    hit = [0] * len(known)
    for a, b, size in difflib.SequenceMatcher(None, ktok, htok, autojunk=False).get_matching_blocks():
        for k in range(size):
            i = kown[a + k]
            s, e = htime[b + k]
            hit[i] += 1
            out[i] = dict(w=known[i], s=min(s, out[i]['s']) if out[i] else s, e=max(e, out[i]['e']) if out[i] else e, ok=True)
    for i, w in enumerate(known):
        if out[i] and hit[i] < len(tokens(w)) / 2:
            out[i] = None          # most of the word was not heard
    counted = [i for i, w in enumerate(known) if tokens(w)]
    matched = sum(1 for i in counted if out[i])
    if not matched:
        return [dict(w=w, s=0., e=0., ok=False) for w in known], 0.
    # fill every run of missed words linearly between its matched neighbours
    i = 0
    while i < len(out):
        if out[i]:
            i += 1
            continue
        j = i
        while j < len(out) and not out[j]:
            j += 1
        before = out[i - 1] if i > 0 else None
        after = out[j] if j < len(out) else None
        n = j - i
        lo = before['e'] if before else max(0., after['s'] - .25 * n)
        hi = after['s'] if after else lo + .25 * n
        hi = max(lo, hi)
        for k in range(n):
            out[i + k] = dict(w=known[i + k], s=lo + (hi - lo) * k / n, e=lo + (hi - lo) * (k + 1) / n, ok=False)
        i = j
    return out, matched / max(1, len(counted))


def align(request):
    import os
    # Whisper calls `ffmpeg` by name: the runtime's own binary comes first on the path
    os.environ['PATH'] = str(Path(sys.executable).parent) + os.pathsep + os.environ.get('PATH', '')
    import mlx_whisper
    model = request['model']
    result = {}
    for line in request['lines']:
        try:
            r = mlx_whisper.transcribe(line['out'], path_or_hf_repo=model, language='en', word_timestamps=True, verbose=None, condition_on_previous_text=False)
            heard = [w for seg in r.get('segments', []) for w in seg.get('words', [])]
            words, coverage = match(line['text'], heard)
            result[line['out']] = dict(words=words, coverage=round(coverage, 3))
        except Exception as exc:          # one unreadable clip keeps its estimate
            result[line['out']] = dict(words=[], coverage=0., error=type(exc).__name__)
    return dict(ok=True, lines=result)


if __name__ == '__main__':
    try:
        print(json.dumps(align(json.loads(Path(sys.argv[2]).read_text()))))
    except Exception as exc:
        print(json.dumps(dict(ok=False, message=str(exc)[:300])))
        sys.exit(1)

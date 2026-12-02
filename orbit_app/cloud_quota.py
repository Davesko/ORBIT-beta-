"""When a cloud subscription's allowance runs out (owner, 2 Dec: [request]).



- `note(provider, text)`: a failed call's message is read; a plan/usage/credit/rate limit blocks that provider until the time
  the message names ("try again at 4:14 AM", "resets in 2 hours") or for an hour. Nothing else blocks it.
- `check(provider)`: raises Exhausted (a ValueError, so every existing fallback runs) while blocked, without calling the cloud.
- `plan(task)`: what replaces the cloud for one task: 'local' (the task's recommended local model does it) or 'skip' (a local
  model would do it so badly that the step is left out; nothing waits for it). TASKS lists every cloud task in ORBIT.
State: ~/Library/Caches/Orbit/cloud-quota.json {provider: {until, why, at}}.
"""
import json
import re
import time
from pathlib import Path

DEFAULT_BLOCK = 3600
LIMIT = re.compile(r"usage limit|rate[ _-]?limit|quota|credit balance|out of credits|insufficient (?:credit|balance|funds)|"
                   r"purchase more credits|limit (?:reached|exceeded)|hit your (?:\w+ )?limit|too many requests|\b429\b|"
                   r"billing|overloaded_error|plan limit|session limit|weekly limit|daily limit reached", re.I)

# task -> (what replaces the cloud model, the local model or reason, in Hungarian for the pages)
TASKS = {
    'chat': ('local', 'a fő chat helyi modellje (automatikus választás)'),
    'chat-image': ('local', 'helyi FLUX képkészítés'),
    'anim-writer': ('local', 'helyi írómodell (writer_models)'),
    'anim-outline': ('local', 'helyi írómodell (writer_models)'),
    'anim-editor': ('local', 'helyi írómodell (writer_models)'),
    'anim-twist': ('local', 'helyi írómodell (writer_models)'),
    'anim-judge': ('local', 'helyi képfelismerő (story_animation.JUDGES)'),
    'anim-drawing-check': ('local', 'a kód saját mérése, képes bíráló nélkül'),
    'anim-plan-review': ('skip', 'a teljes jelenetterv (~50 ezer karakter) egyben a helyi modellnek túl nagy és lassú'),
    'anim-video-review': ('skip', 'a kész videó pontozása képekből: helyi modellel nem megbízható'),
    'anim-improve': ('skip', 'fejlesztési ötletek: helyi modellel nem érnek semmit'),
    'still-writer': ('local', 'helyi írómodell (writer_models)'),
    'still-image': ('skip', 'a karakterlapos, következetes képeket helyi modell nem tudja; a kép a keret visszatérésekor készül'),
    'still-review': ('skip', 'a kész videó pontozása: helyi modellel nem megbízható'),
    'selfdev': ('skip', 'kódfejlesztés helyi modellel nem biztonságos; a ciklus kimarad a keret visszatéréséig'),
}


def _file():
    return _real()


class Exhausted(ValueError):
    """The provider's allowance is used up; `until` is when it opens again."""

    def __init__(self, provider, until, why=''):
        self.provider, self.until = provider, until
        super().__init__(f"{label(provider)}: elfogyott a keret, {time.strftime('%H:%M', time.localtime(until))}-ig a helyi modell dolgozik vagy a lépés kimarad"
                         + (f' ({why[:160]})' if why else ''))


def label(provider):
    return {'chatgpt': 'ChatGPT', 'claude': 'Claude'}.get(provider, str(provider))


def _load():
    try:
        got = json.loads(_file().read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _real():
    return Path.home() / 'Library/Caches/Orbit/cloud-quota.json'


def _store(value):
    try:
        f = _file()
        import claude_help
        if claude_help._testing() and f == _real():
            return          # a test's made-up limit never blocks the owner's real subscription
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix('.tmp')
        tmp.write_text(json.dumps(value, ensure_ascii=False))
        tmp.replace(f)
    except OSError:
        pass


def reset_at(text, now=None):
    """The moment a limit message says the allowance returns, or None."""
    now = now or time.time()
    t = str(text or '')
    m = re.search(r'(?:try again|resets?|available again|retry)\s*(?:at|after|on)?\s*(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s?m\b', t, re.I)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == 'p' else 0)
        lt = time.localtime(now)
        at = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, h, int(m.group(2) or 0), 0, 0, 0, -1)) + 120
        if at < now - 300:
            at += 86400
        return at if at - now < 8 * 86400 else None
    m = re.search(r'(?:try again|resets?|retry)\s*(?:in|after)\s*(?:(\d+)\s*(?:h|hours?))?\s*(?:(\d+)\s*(?:m|min\w*))?', t, re.I)
    if m and (m.group(1) or m.group(2)):
        return now + int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + 120
    m = re.search(r'retry[- ]after[:\s]+(\d+)', t, re.I)
    if m:
        return now + int(m.group(1)) + 30
    return None


def is_limit(text):
    return bool(LIMIT.search(str(text or '')))


def note(provider, text, now=None):
    """A failed call's message; True when it was a limit (the provider is blocked until it resets)."""
    if not is_limit(text):
        return False
    now = now or time.time()
    until = reset_at(text, now) or now + DEFAULT_BLOCK
    st = _load()
    st[provider] = dict(until=until, why=str(text)[:300], at=now)
    _store(st)
    return True


def until(provider, now=None):
    """When a blocked provider opens again; 0 when it is not blocked."""
    got = _load().get(provider) or {}
    try:
        u = float(got.get('until') or 0)
    except (TypeError, ValueError):
        return 0
    return u if u > (now or time.time()) else 0


def check(provider):
    u = until(provider)
    if u:
        raise Exhausted(provider, u, str((_load().get(provider) or {}).get('why') or ''))


def plan(task):
    return (TASKS.get(task) or ('local', ''))[0]


def status():
    """For the pages: every blocked provider with its reset time, and the task table."""
    now = time.time()
    blocked = {p: dict(until=v.get('until'), why=v.get('why')) for p, v in _load().items() if isinstance(v, dict) and float(v.get('until') or 0) > now}
    return dict(blocked=blocked, tasks={k: dict(plan=a, how=b) for k, (a, b) in TASKS.items()})


def clear(provider=None):
    st = _load()
    for p in ([provider] if provider else list(st)):
        st.pop(p, None)
    _store(st)

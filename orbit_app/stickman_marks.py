"""Drawn comic marks that make a movement felt (owner, 24 Nov: [request]). Each mark is drawn in the series' ink style at the moment stickman_action.beats() gives, where the hand, the


foot or the floor is in that frame, and the mixer plays its sound on the same frame.

click: a burst of short rays and a ring (a latch, a switch, a lock)       grab: three quick ticks around the hand
puff: dust clouds out of both sides of what lands on the floor            dust: a small puff at a running foot
lines: strain lines behind the pushing or pulling hands                   strain: shaking ticks and a flying sweat drop
impact: a jagged star where something is hit                              turn: a curved arrow going round the hand
scribble: pencil squiggles growing by the hand                            whoosh: speed arcs along a throw
shock: three lines above the head                                         shine: twinkles around the head
burst: a jagged tear
splash: drops flying up and falling (pouring, rowing, a fish bite)  note: music notes rising (singing, strumming)
sweat: drops flying off the head      question: a "?" popping up      heart: hearts rising      dizzy: stars circling the head
fume: angry steam puffs over the head    exclaim: a "!"    zap: an electric zigzag    sparkle: four-point twinkles around
A word (CLICK, THUD, KNOCK) pops in beside the mark for the one that matters."""
import math
import random

INK = (30, 30, 30)
PAPER = (245, 245, 240)
LIFE = dict(click=.42, grab=.3, puff=.75, dust=.45, lines=None, strain=.8, impact=.38, turn=.9, scribble=None, whoosh=.4, shock=.7,
            shine=.9, burst=.4, bulb=1.3, flash=.3, step=0., none=0.,
            # 25 Nov: marks of the new actions and feelings (None: as long as the beat's seconds)
            splash=.6, note=None, sweat=None, question=.9, heart=1., dizzy=None, fume=None, exclaim=.6, zap=.35, sparkle=.8)
WORD_LIFE = .75


def _ink(cv2, frame, a, b, width, colour=INK, halo=True):
    """A line with a thin light halo so it reads on any painted background."""
    a, b = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
    if halo:
        cv2.line(frame, a, b, PAPER, int(width) + 4, cv2.LINE_AA)
    cv2.line(frame, a, b, colour, max(1, int(width)), cv2.LINE_AA)


def _rays(cv2, frame, c, r0, r1, n, width, turn=0.):
    for k in range(n):
        ang = turn + k / n * math.tau
        _ink(cv2, frame, (c[0] + math.cos(ang) * r0, c[1] + math.sin(ang) * r0), (c[0] + math.cos(ang) * r1, c[1] + math.sin(ang) * r1), width)


def _puffs(np, cv2, frame, c, size, age, life, seed, spread=1.):
    """Soft cartoon dust: outlined round clouds that grow, drift sideways and fade."""
    q = min(1., age / life)
    alpha = (1 - q) ** 1.3
    if alpha <= .02:
        return
    rnd = random.Random(seed)
    H = frame.shape[0]
    x0, y0 = int(max(0, c[0] - size * 3)), int(max(0, c[1] - size * 2))
    x1, y1 = int(min(frame.shape[1], c[0] + size * 3)), int(min(H, c[1] + size * .6))
    if x1 <= x0 or y1 <= y0:
        return
    roi = frame[y0:y1, x0:x1]
    layer = roi.copy()
    for side in (-1, 1):
        for k in range(3):
            d = size * (.45 + .55 * q) * (1 + k * .6) * spread
            r = size * (.22 + .25 * q) * (1 - k * .15) * rnd.uniform(.85, 1.15)
            px = c[0] + side * d - x0
            py = c[1] - r * .6 - size * .25 * q * (k + 1) * .4 - y0
            cv2.circle(layer, (int(px), int(py)), max(1, int(r)), (215, 222, 228), -1, cv2.LINE_AA)
            cv2.circle(layer, (int(px), int(py)), max(1, int(r)), (95, 100, 105), max(1, int(size * .04)), cv2.LINE_AA)
    cv2.addWeighted(layer, alpha, roi, 1 - alpha, 0, roi)


def _star(cv2, frame, c, r, n, seed, fill=(80, 215, 255)):
    rnd = random.Random(seed)
    pts = []
    for k in range(n * 2):
        ang = k / (n * 2) * math.tau + .2
        rr = r * (1. if k % 2 == 0 else .45) * rnd.uniform(.85, 1.1)
        pts.append((int(c[0] + math.cos(ang) * rr), int(c[1] + math.sin(ang) * rr)))
    import numpy as np
    arr = np.array(pts, np.int32)
    cv2.fillPoly(frame, [arr], fill, cv2.LINE_AA)
    cv2.polylines(frame, [arr], True, INK, max(2, int(r * .09)), cv2.LINE_AA)


def word(np, cv2, frame, text, c, size, age, seed, text_image, paste, facing=1, avoid=None):
    """A comic sound word that pops in (a little too big, then settles), tilts, and fades at the end."""
    if age < 0 or age > WORD_LIFE:
        return
    H = frame.shape[0]
    pop = 1.25 - .25 * min(1., age / .12) if age < .12 else 1. + .04 * math.sin(age * 20) * max(0., 1 - age / .4)
    if age < .05:
        pop = .7 + age / .05 * .55
    alpha = 1. if age < WORD_LIFE - .2 else max(0., (WORD_LIFE - age) / .2)
    px = H * .055 * size * pop
    img = text_image(text, 'title', px, fill=(255, 236, 120) if text in ('CLICK', 'CLACK', 'BEEP', 'DING') else (250, 250, 250),
                     stroke=max(3, int(px * .14)), stroke_fill=INK)
    angle = (random.Random(seed).uniform(4, 10)) * (-1 if facing > 0 else 1)
    h, w = img.shape[:2]
    side = int(math.hypot(h, w)) + 4
    pad = np.zeros((side, side, 4), np.uint8)
    pad[(side - h) // 2:(side - h) // 2 + h, (side - w) // 2:(side - w) // 2 + w] = img
    m = cv2.getRotationMatrix2D((side / 2, side / 2), angle, 1.)
    pad = cv2.warpAffine(pad, m, (side, side), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    W = frame.shape[1]
    cx, cy = c
    if avoid:
        # never over the face: slide sideways (away from the head's middle) until the word's box clears the head
        hx, hy, hr = avoid
        way = 1 if cx >= hx else -1
        for _ in range(40):
            if abs(cx - hx) > w / 2 + hr * 1.05 or abs(cy - hy) > h / 2 + hr * 1.05:
                break
            cx += way * hr * .25
        if not w / 2 + 2 < cx < W - w / 2 - 2:
            cx, way = hx - way * (w / 2 + hr * 1.2), -way      # no room on that side: the other side
        if not w / 2 + 2 < cx < W - w / 2 - 2:
            # no room beside the head at all (a portrait close shot): above it, or under the chin
            cx = min(max(hx, w / 2 + 4), W - w / 2 - 4)
            cy = hy - hr * 1.9 - h / 2           # above the beanie, not on it
            if cy - h / 2 < H * .1:
                cy = hy + hr * 1.25 + h / 2
    x = min(max(cx - side / 2, W * .02 - (side - w) / 2), W * .98 - side + (side - w) / 2)
    y = min(max(cy - side / 2, H * .1 - (side - h) / 2), H * .6 - side / 2)      # always above the caption line
    paste(frame, pad, x, y, alpha)


def draw(np, cv2, frame, mark, c, size, age, seed, facing=1, length=None):
    """One mark at c (pixels), `size` is about the mark's radius in pixels, `age` the seconds since its beat."""
    life = mark.get('life') or LIFE.get(mark['mark'])
    if life is None:
        life = mark.get('seconds') or 1.
    if age < 0 or (life and age > life):
        return
    kind = mark['mark']
    q = age / life if life else 0.
    lw = max(2., size * .07)
    if kind == 'click':
        r0 = size * (.35 + .5 * q)
        r1 = size * (.75 + .6 * q)
        _rays(cv2, frame, c, r0, r1, 8, lw * (1.2 - .6 * q), turn=.2)
        if q < .55:
            cv2.circle(frame, (int(c[0]), int(c[1])), max(2, int(size * .28 * (1 + q))), PAPER, max(2, int(lw * 1.4)), cv2.LINE_AA)
            cv2.circle(frame, (int(c[0]), int(c[1])), max(2, int(size * .28 * (1 + q))), INK, max(1, int(lw * .7)), cv2.LINE_AA)
    elif kind == 'grab':
        for k in range(3):
            ang = -math.pi / 2 + (k - 1) * .7
            a = (c[0] + math.cos(ang) * size * .55, c[1] + math.sin(ang) * size * .55)
            b = (c[0] + math.cos(ang) * size * (.8 + .3 * q), c[1] + math.sin(ang) * size * (.8 + .3 * q))
            _ink(cv2, frame, a, b, lw)
    elif kind in ('puff', 'dust'):
        _puffs(np, cv2, frame, c, size * (1. if kind == 'puff' else .6), age, life, seed, spread=1. if kind == 'puff' else .6)
    elif kind == 'lines':
        # strain lines behind the hands, quivering
        for k in range(3):
            jitter = math.sin(age * 40 + k * 2) * size * .05
            y = c[1] + (k - 1) * size * .35
            x0 = c[0] - facing * size * (1.0 + .15 * k) + jitter
            _ink(cv2, frame, (x0, y), (x0 - facing * size * .55, y), lw * .9)
    elif kind == 'strain':
        for side in (-1, 1):
            jitter = math.sin(age * 50) * size * .06
            _ink(cv2, frame, (c[0] + side * size * .6 + jitter, c[1] - size * .5), (c[0] + side * size * .85 + jitter, c[1] - size * .75), lw)
        drop = (c[0] - facing * size * (.3 + q * .8), c[1] - size * (1.4 - q * .4) + size * q * q * 1.5)
        cv2.ellipse(frame, (int(drop[0]), int(drop[1])), (max(2, int(size * .11)), max(3, int(size * .17))), 0, 0, 360, (235, 200, 120), -1, cv2.LINE_AA)
        cv2.ellipse(frame, (int(drop[0]), int(drop[1])), (max(2, int(size * .11)), max(3, int(size * .17))), 0, 0, 360, INK, max(1, int(lw * .5)), cv2.LINE_AA)
    elif kind == 'impact':
        r = size * (.55 + .35 * min(1., q * 3)) * (1 - .3 * q)
        _star(cv2, frame, c, r, 7, seed)
        _rays(cv2, frame, c, r * 1.15, r * 1.6, 6, lw, turn=.5)
    elif kind == 'turn':
        start = (age * 360 * 1.1) % 360
        cv2.ellipse(frame, (int(c[0]), int(c[1])), (int(size * .8), int(size * .55)), 0, start, start + 240, PAPER, int(lw) + 4, cv2.LINE_AA)
        cv2.ellipse(frame, (int(c[0]), int(c[1])), (int(size * .8), int(size * .55)), 0, start, start + 240, INK, int(lw), cv2.LINE_AA)
        end = math.radians(start + 240)
        tip = (c[0] + math.cos(end) * size * .8, c[1] + math.sin(end) * size * .55)
        tang = end + math.pi / 2
        for side in (-1, 1):
            _ink(cv2, frame, tip, (tip[0] - math.cos(tang + side * .5) * size * .3, tip[1] - math.sin(tang + side * .5) * size * .3), lw)
    elif kind == 'scribble':
        n = int(min(1., age / max(.3, life)) * 14) + 2
        pts = [(c[0] + facing * size * (.2 + k * .07), c[1] + size * .25 + math.sin(k * 2.3 + seed) * size * .12) for k in range(n)]
        cv2.polylines(frame, [np.array(pts, np.int32)], False, (150, 80, 40), max(1, int(lw * .6)), cv2.LINE_AA)
    elif kind == 'whoosh':
        for k in range(3):
            r = size * (1.2 + k * .35)
            a0 = -150 if facing > 0 else -30
            cv2.ellipse(frame, (int(c[0] - facing * size * .6), int(c[1] + size * .4)), (int(r), int(r * .7)), 0, a0, a0 + 60 * facing * (1 - q * .5),
                        INK, max(1, int(lw * (1 - q))), cv2.LINE_AA)
    elif kind == 'shock':
        for k in (-1, 0, 1):
            ang = -math.pi / 2 + k * .55
            rise = size * .1 * math.sin(age * 25)
            _ink(cv2, frame, (c[0] + math.cos(ang) * size * 1.1, c[1] + math.sin(ang) * size * 1.1 - rise),
                 (c[0] + math.cos(ang) * size * 1.5, c[1] + math.sin(ang) * size * 1.5 - rise), lw * 1.1)
    elif kind == 'shine':
        for k in range(3):
            ang = -math.pi / 2 + (k - 1) * 1.1
            p = (c[0] + math.cos(ang) * size * 1.4, c[1] + math.sin(ang) * size * 1.4)
            s = size * .22 * (1 + .4 * math.sin(age * 12 + k))
            _ink(cv2, frame, (p[0] - s, p[1]), (p[0] + s, p[1]), lw * .8, (40, 190, 240))
            _ink(cv2, frame, (p[0], p[1] - s), (p[0], p[1] + s), lw * .8, (40, 190, 240))
    elif kind == 'flash':
        # the lamp in the hand lights up: a bright glow with rays, gone again in a third of a second
        k = math.sin(min(1., q) * math.pi)
        r = int(size * (.6 + .9 * k))
        glow = np.zeros_like(frame)
        cv2.circle(glow, (int(c[0]), int(c[1])), r, (200, 245, 255), -1, cv2.LINE_AA)
        glow = cv2.GaussianBlur(glow, (0, 0), max(2., size * .5))
        cv2.add(frame, (glow * k).astype(np.uint8), frame)
        _rays(cv2, frame, c, size * .9, size * (1.3 + .5 * k), 8, lw * .8)
    elif kind == 'bulb':
        # an idea: a light bulb pops up over the head and glows
        pop = min(1., age / .15)
        r = size * .55 * (.6 + .4 * pop)
        bc = (c[0], c[1] - size * 2.1 - size * .3 * pop)
        glow = .5 + .5 * math.sin(age * 9)
        _rays(cv2, frame, bc, r * 1.35, r * (1.75 + .15 * glow), 7, lw * .9, turn=-math.pi / 2)
        cv2.circle(frame, (int(bc[0]), int(bc[1])), int(r), (120, 235, 255), -1, cv2.LINE_AA)
        cv2.circle(frame, (int(bc[0]), int(bc[1])), int(r), INK, max(2, int(lw)), cv2.LINE_AA)
        base = (int(bc[0] - r * .45), int(bc[1] + r * .8), int(bc[0] + r * .45), int(bc[1] + r * 1.3))
        cv2.rectangle(frame, base[:2], base[2:], (150, 150, 150), -1)
        cv2.rectangle(frame, base[:2], base[2:], INK, max(1, int(lw * .7)))
    elif kind == 'burst':
        rnd = random.Random(seed)
        for k in range(6):
            ang = rnd.uniform(0, math.tau)
            a = (c[0] + math.cos(ang) * size * .3, c[1] + math.sin(ang) * size * .3)
            mid = (c[0] + math.cos(ang + .3) * size * .7, c[1] + math.sin(ang + .3) * size * .7)
            b = (c[0] + math.cos(ang) * size * (1 + q * .5), c[1] + math.sin(ang) * size * (1 + q * .5))
            _ink(cv2, frame, a, mid, lw)
            _ink(cv2, frame, mid, b, lw)
    elif kind in MORE_MARKS:
        more_mark(np, cv2, frame, kind, c, size, age, q, seed, facing, lw)


MORE_MARKS = ('splash', 'note', 'sweat', 'question', 'heart', 'dizzy', 'fume', 'exclaim', 'zap', 'sparkle')
WATER = (235, 190, 120)


def _glyph(cv2, frame, text, c, size, colour=INK):
    font = cv2.FONT_HERSHEY_DUPLEX
    scale = max(.3, size / 22.)
    th = max(1, int(size / 9))
    (tw, tht), _ = cv2.getTextSize(text, font, scale, th)
    org = (int(c[0] - tw / 2), int(c[1] + tht / 2))
    cv2.putText(frame, text, org, font, scale, PAPER, th + 4, cv2.LINE_AA)
    cv2.putText(frame, text, org, font, scale, colour, th, cv2.LINE_AA)


def _heart(cv2, frame, c, r, colour=(70, 60, 220)):
    import numpy as np
    pts = []
    for k in range(24):
        a = k / 24 * math.tau
        x = 16 * math.sin(a) ** 3
        y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((c[0] + x / 17 * r, c[1] + y / 17 * r))
    arr = np.array(pts, np.int32)
    cv2.fillPoly(frame, [arr], colour, cv2.LINE_AA)
    cv2.polylines(frame, [arr], True, INK, max(1, int(r * .12)), cv2.LINE_AA)


def more_mark(np, cv2, frame, kind, c, size, age, q, seed, facing, lw):
    """The 25 Nov marks."""
    rnd = random.Random(seed)
    if kind == 'splash':
        for k in range(7):
            ang = -math.pi / 2 + rnd.uniform(-1.1, 1.1)
            sp = size * rnd.uniform(1., 1.8)
            x = c[0] + math.cos(ang) * sp * q
            y = c[1] + math.sin(ang) * sp * q + size * 2.2 * q * q
            r = max(2, int(size * .12 * (1 - q * .5)))
            cv2.ellipse(frame, (int(x), int(y)), (r, int(r * 1.4)), 0, 0, 360, WATER, -1, cv2.LINE_AA)
            cv2.ellipse(frame, (int(x), int(y)), (r, int(r * 1.4)), 0, 0, 360, INK, max(1, int(lw * .4)), cv2.LINE_AA)
    elif kind == 'note':
        for k in range(3):
            u = (age * .6 + k / 3) % 1.
            p = (c[0] + facing * size * (.8 + u * .9) + math.sin(u * 6 + k) * size * .2, c[1] - size * (1.2 + u * 1.6))
            r = max(2, int(size * .14))
            cv2.ellipse(frame, (int(p[0]), int(p[1])), (r, int(r * .75)), -20, 0, 360, INK, -1, cv2.LINE_AA)
            _ink(cv2, frame, (p[0] + r * .9, p[1]), (p[0] + r * .9, p[1] - size * .5), lw * .7)
            if k % 2:
                _ink(cv2, frame, (p[0] + r * .9, p[1] - size * .5), (p[0] + r * .9 + size * .25, p[1] - size * .4), lw * .7)
    elif kind == 'sweat':
        for k in range(2):
            u = (age * 1.4 + k * .5) % 1.
            side = -1 if k else 1
            p = (c[0] + side * size * (.9 + u * .6), c[1] - size * (1.1 - u * .3) + size * 1.4 * u * u)
            r = max(2, int(size * .1))
            cv2.ellipse(frame, (int(p[0]), int(p[1])), (r, int(r * 1.5)), 0, 0, 360, WATER, -1, cv2.LINE_AA)
            cv2.ellipse(frame, (int(p[0]), int(p[1])), (r, int(r * 1.5)), 0, 0, 360, INK, max(1, int(lw * .4)), cv2.LINE_AA)
    elif kind in ('question', 'exclaim'):
        pop = min(1., age / .12)
        _glyph(cv2, frame, '?' if kind == 'question' else '!', (c[0] + facing * size * .6, c[1] - size * (1.9 + .2 * pop)), size * (.9 + .3 * pop),
               (40, 40, 40) if kind == 'question' else (40, 40, 210))
    elif kind == 'heart':
        for k in range(3):
            u = min(1., max(0., q * 1.3 - k * .15))
            if u <= 0:
                continue
            p = (c[0] + (k - 1) * size * .6 + math.sin(age * 4 + k) * size * .1, c[1] - size * (1.2 + u * 1.4))
            _heart(cv2, frame, p, size * .22 * (1 - .3 * u))
    elif kind == 'dizzy':
        for k in range(4):
            a = age * 5 + k * math.tau / 4
            p = (c[0] + math.cos(a) * size * 1.1, c[1] - size * 1.1 + math.sin(a) * size * .3)
            pts = [(p[0] + math.cos(i * math.pi / 5 - math.pi / 2) * size * (.2 if i % 2 == 0 else .08),
                    p[1] + math.sin(i * math.pi / 5 - math.pi / 2) * size * (.2 if i % 2 == 0 else .08)) for i in range(10)]
            arr = np.array(pts, np.int32)
            cv2.fillPoly(frame, [arr], (60, 210, 250), cv2.LINE_AA)
            cv2.polylines(frame, [arr], True, INK, max(1, int(lw * .4)), cv2.LINE_AA)
    elif kind == 'fume':
        for side in (-1, 1):
            u = (age * 1.6 + (0 if side > 0 else .5)) % 1.
            p = (c[0] + side * size * (.7 + u * .4), c[1] - size * (1.1 + u * .8))
            r = max(2, int(size * (.15 + .15 * u)))
            cv2.circle(frame, (int(p[0]), int(p[1])), r, (235, 235, 240), -1, cv2.LINE_AA)
            cv2.circle(frame, (int(p[0]), int(p[1])), r, INK, max(1, int(lw * .5)), cv2.LINE_AA)
    elif kind == 'zap':
        pts = [(c[0] + facing * size * (-.6 + k * .3), c[1] + (size * .25 if k % 2 else -size * .25) * (1 + rnd.random() * .3)) for k in range(5)]
        for k in range(4):
            _ink(cv2, frame, pts[k], pts[k + 1], lw * 1.2, (40, 220, 250))
    elif kind == 'sparkle':
        for k in range(4):
            a = k * math.tau / 4 + .4
            p = (c[0] + math.cos(a) * size * 1.3, c[1] - size * .6 + math.sin(a) * size * 1.)
            g = size * .25 * abs(math.sin(age * 8 + k))
            _ink(cv2, frame, (p[0] - g, p[1]), (p[0] + g, p[1]), lw * .8, (60, 220, 250))
            _ink(cv2, frame, (p[0], p[1] - g), (p[0], p[1] + g), lw * .8, (60, 220, 250))


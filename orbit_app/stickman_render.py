"""Renders a stickman episode timeline into one silent MP4 (the media runtime's numpy, OpenCV and Pillow).

Shot kinds, from the two reference videos (15 Nov):
- wide: the painted place with the characters small in it (the establishing and most action shots)
- medium: the place pushed in, the characters at two thirds of the frame
- close: head and shoulders on a dark, blurred version of the place with a soft light behind the head
- insert: a painted close-up of one object (a button, a sign, a lock), with its label
- card: a flat infographic on cream paper (a big number, bars, a grid of days, a checklist, a versus, a counter)
- title: a chapter card ("PROBLEM 1 / THE GLASS")
Over every shot: a counter in the corner when the story keeps one (DAY 12), one spoken word of caption at a time, a
light paper grain and vignette.

Run: python3 stickman_render.py request.json"""
import hashlib
import json
import math
import random
import re
import subprocess
import sys
from pathlib import Path

import stickman_camera as camera
import stickman_fx as moving_fx
import stickman_hands as hands
import stickman_marks as marks
import stickman_rig as rig

FONTS = {
    'caption': ('/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Black.ttf'),
    'title': ('/System/Library/Fonts/Supplemental/Arial Black.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'),
    'body': ('/System/Library/Fonts/Supplemental/Arial Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf'),
    'label': ('/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'),
    # 30 Nov (owner's reference frames): a hand-lettered caption, a handwritten day and a typed clock on a paper tag
    'hand': (('/System/Library/Fonts/Supplemental/ChalkboardSE.ttc', 2), '/System/Library/Fonts/Supplemental/Chalkboard.ttc', '/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf'),
    'typed': (('/System/Library/Fonts/Supplemental/AmericanTypewriter.ttc', 2), '/System/Library/Fonts/Supplemental/Courier New Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'),
}
PAPER = (208, 232, 244)      # BGR of #F4E8D0, the cards' cream
INK_TEXT = (43, 43, 43)
ACCENT = (59, 70, 200)       # a muted red
BLUE = (158, 110, 61)
GREY = (190, 196, 200)

# Layout per orientation: figure height and ground line as fractions of the frame height, per shot kind.
LAYOUT = {
    'landscape': dict(wide=(.34, .9), medium=(.64, .985), close=(1.5, None), top=(.13, .66), crowd=(.27, .86), caption=.84),
    'portrait': dict(wide=(.25, .8), medium=(.46, .9), close=(1.0, None), top=(.1, .62), crowd=(.19, .76), caption=.72),
}


def font(kind, size):
    from PIL import ImageFont
    for path in FONTS[kind]:
        path, index = path if isinstance(path, tuple) else (path, 0)
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, int(size), index=index)
            except OSError:
                continue
    return ImageFont.load_default()


def text_image(text, kind, size, fill=(255, 255, 255), stroke=0, stroke_fill=(20, 20, 20), max_width=None):
    """RGBA numpy image of a text line, shrunk until it fits max_width."""
    import numpy as np
    from PIL import Image, ImageDraw
    while True:
        f = font(kind, size)
        box = ImageDraw.Draw(Image.new('L', (1, 1))).textbbox((0, 0), text, font=f, stroke_width=stroke)
        w, h = box[2] - box[0], box[3] - box[1]
        if not max_width or w <= max_width or size < 14:
            break
        size *= .92
    img = Image.new('RGBA', (w + 4, h + 4), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((2 - box[0], 2 - box[1]), text, font=f, fill=fill + (255,), stroke_width=stroke, stroke_fill=stroke_fill + (255,))
    return np.array(img)[:, :, [2, 1, 0, 3]]


def caption_word(np, cv2, text, size, max_width):
    """One caption word as in the references: dark hand lettering with a soft white glow around it."""
    img = text_image(text, 'hand', size, fill=(28, 28, 28), max_width=max_width)
    pad = int(size * .28)
    out = np.zeros((img.shape[0] + pad * 2, img.shape[1] + pad * 2, 4), np.uint8)
    a = np.zeros(out.shape[:2], np.uint8)
    a[pad:pad + img.shape[0], pad:pad + img.shape[1]] = img[..., 3]
    glow = cv2.GaussianBlur(cv2.dilate(a, np.ones((max(3, pad // 2), max(3, pad // 2)), np.uint8)), (0, 0), max(2., pad * .45))
    out[..., :3] = 255
    out[..., 3] = np.clip(glow.astype(np.float32) * 1.6, 0, 235).astype(np.uint8)
    paste(out, img, pad, pad)
    return out


def hud_tag(np, cv2, hud, clock, note, H):
    """The corner counter as the references' paper tag: the day in handwriting on the left, a red margin line, the clock
    typed in red on the right and a short status line under it, on ruled cream paper with a shadow."""
    day = text_image(hud, 'hand', H * .058, fill=(38, 38, 38)) if hud else None
    tim = text_image(clock, 'typed', H * .034, fill=(196, 52, 44)) if clock else None
    sub = text_image(note.upper()[:28], 'typed', H * .024, fill=(176, 56, 48)) if note else None
    pad, gap = int(H * .018), int(H * .016)
    left = day.shape[1] if day is not None else 0
    right = max([x.shape[1] for x in (tim, sub) if x is not None] or [0])
    w = pad * 2 + left + (gap * 2 + right if right else 0) + (int(H * .02) if day is not None else 0)
    h = pad * 2 + max(day.shape[0] if day is not None else 0, sum(x.shape[0] for x in (tim, sub) if x is not None) + (int(H * .008) if sub is not None else 0))
    sh = int(H * .006)
    out = np.zeros((h + sh * 2, w + sh * 2, 4), np.uint8)
    cv2.rectangle(out, (sh * 2, sh * 2), (w + sh * 2 - 1, h + sh * 2 - 1), (30, 30, 30, 90), -1)
    out[..., 3] = cv2.GaussianBlur(out[..., 3], (0, 0), max(1., sh * .8))
    paper = np.zeros((h, w, 4), np.uint8)
    paper[..., :3] = (206, 236, 246)
    paper[..., 3] = 255
    for y in range(int(h * .38), h - 2, max(6, int(H * .022))):
        cv2.line(paper, (0, y), (w, y), (200, 205, 214, 255), 1, cv2.LINE_AA)
    cv2.rectangle(paper, (0, 0), (w - 1, h - 1), (70, 70, 70, 255), max(2, int(H * .003)), cv2.LINE_AA)
    x = pad
    if day is not None:
        cv2.circle(paper, (x + int(H * .006), h // 2), max(3, int(H * .006)), (50, 50, 50, 255), -1, cv2.LINE_AA)
        x += int(H * .02)
        paste(paper, day, x, (h - day.shape[0]) / 2)
        x += left + gap
        if right:
            cv2.line(paper, (x, int(h * .12)), (x, int(h * .88)), (90, 90, 200, 255), max(1, int(H * .002)), cv2.LINE_AA)
        x += gap
    y = pad
    for part in (tim, sub):
        if part is not None:
            paste(paper, part, x, y if sub is not None else (h - part.shape[0]) / 2)
            y += part.shape[0] + int(H * .008)
    out[:h, :w] = paper
    return out


def paste(frame, rgba, x, y, alpha=1.):
    """Alpha-composite an RGBA image with its top-left corner at (x, y), clipped to the frame."""
    import numpy as np
    h, w = rgba.shape[:2]
    H, W = frame.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    part = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = part[:, :, 3:4].astype(np.float32) / 255. * alpha
    roi = frame[y0:y1, x0:x1, :3]
    roi[:] = (roi * (1 - a) + part[:, :, :3] * a).astype(np.uint8)


def ease(u):
    u = min(1., max(0., u))
    return u * u * (3 - 2 * u)


# ------------------------------------------------------------------ backgrounds

class Plates:
    def __init__(self, cv2, np, paths, W, H):
        self.cv2, self.np, self.W, self.H = cv2, np, W, H
        self.paths = paths or {}
        self.cache, self.dark = {}, {}
        self.hi, self.hi_dark = {}, {}       # 30 Nov: the same plate at twice the size, for pushed-in shots

    def get(self, place):
        if place not in self.cache:
            path = self.paths.get(place) or self.paths.get(str(place).split('@')[0]) or next(iter(self.paths.values()), None)
            img = self.cv2.imread(str(path)) if path and Path(path).is_file() else None
            self.sizes = getattr(self, 'sizes', {})
            if img is not None:
                self.sizes[place] = img.shape[1], img.shape[0]
            self.cache[place] = self.cover(img) if img is not None else self.fallback(place)
            # 30 Nov (owner: [request]): medium and close shots pushed a 1344-wide plate in
            # 1.5-2x and every line went soft next to the sharp figures; a plate drawn bigger keeps its detail for them
            if img is not None and img.shape[1] >= self.W * 1.25:
                self.hi[place] = self.cover(img, int(self.W * 2), int(self.H * 2))
        return self.cache[place]

    def hi_of(self, place):
        self.get(place)
        return self.hi.get(place)

    def cover(self, img, W=None, H=None):
        W, H = W or self.W, H or self.H
        h, w = img.shape[:2]
        k = max(W / w, H / h)
        img = self.cv2.resize(img, (int(math.ceil(w * k)), int(math.ceil(h * k))), interpolation=self.cv2.INTER_CUBIC)
        y, x = (img.shape[0] - H) // 2, (img.shape[1] - W) // 2
        return img[y:y + H, x:x + W].copy()

    def fallback(self, place):
        """A plain wall and floor in a colour of its own when no painted plate exists (and for the tests)."""
        np, W, H = self.np, self.W, self.H
        r = random.Random(str(place))
        wall = np.array([r.randint(120, 200), r.randint(120, 190), r.randint(110, 180)], np.float32)
        img = np.zeros((H, W, 3), np.float32)
        horizon = int(H * .72)
        for y in range(H):
            img[y] = wall * (.82 + .18 * y / horizon) if y < horizon else wall * .55 * (1 - .25 * (y - horizon) / (H - horizon))
        return img.astype(np.uint8)

    def box(self, place, box):
        """A measured box (0-1 of the painting) in pixels of the covered frame."""
        self.get(place)
        w, h = getattr(self, 'sizes', {}).get(place, (self.W, self.H))
        k = max(self.W / w, self.H / h)
        ox, oy = (w * k - self.W) / 2, (h * k - self.H) / 2
        return (box[0] * w * k - ox, box[1] * h * k - oy, box[2] * w * k - ox, box[3] * h * k - oy)

    def blurred(self, place):
        """The close-up ground: the place itself, only a little soft and a little darker, so it stays readable
        (owner, 16 Nov: [request])."""
        if place not in self.dark:
            cv2, np = self.cv2, self.np
            img = self.get(place)
            img = cv2.GaussianBlur(img, (0, 0), max(1., self.H * .0035)).astype(np.float32) * .86
            self.dark[place] = np.clip(img, 0, 255).astype(np.uint8)
            hi = self.hi.get(place)
            if hi is not None:
                # 30 Nov: the references keep the room behind a face sharp; only a little darker
                self.hi_dark[place] = np.clip(hi.astype(np.float32) * .9, 0, 255).astype(np.uint8)
        return self.dark[place]

    def view(self, img, zoom, cx, cy, shake=(0, 0), hi=None):
        cv2, np = self.cv2, self.np
        if hi is not None and zoom > 1.1:
            s = hi.shape[1] / float(self.W)      # the same picture s times bigger: sample it there
            m = np.float32([[zoom / s, 0, self.W / 2 - cx * zoom + shake[0]], [0, zoom / s, self.H / 2 - cy * zoom + shake[1]]])
            return cv2.warpAffine(hi, m, (self.W, self.H), flags=cv2.INTER_AREA if zoom < s else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        m = np.float32([[zoom, 0, self.W / 2 - cx * zoom + shake[0]], [0, zoom, self.H / 2 - cy * zoom + shake[1]]])
        return cv2.warpAffine(img, m, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ------------------------------------------------------------------ cards

def card_image(np, card, W, H, progress):
    """A flat infographic on cream paper. progress (0-1) animates what grows: bars, grid cells, list rows, a count."""
    frame = np.full((H, W, 3), PAPER, np.uint8)
    kind = card.get('type', 'stat')
    unit = H / 1080. if W >= H else W / 720.     # a phone shows a vertical card small: bigger type (16 Nov trial)
    top = H * (.2 if W >= H else .28)
    def centred(text, kind_, size, y, colour=INK_TEXT, max_w=W * .86):
        img = text_image(str(text), kind_, size * unit, fill=tuple(int(c) for c in colour[::-1]), max_width=max_w)
        paste(frame, img, (W - img.shape[1]) / 2, y)
        return y + img.shape[0]
    title = str(card.get('title') or '').upper()
    note = str(card.get('note') or '')
    if kind == 'title':
        y = H * .36
        y = centred(str(card.get('label') or '').upper(), 'label', 40, y, (120, 120, 120)) + 18 * unit
        centred(title or str(card.get('text') or '').upper(), 'title', 96, y)
        return frame
    if not title and kind in ('list', 'bars', 'grid', 'versus') and card.get('label'):
        title = str(card['label']).upper()        # "STATION STATUS" was never drawn above its list (16 Nov Short)
    if title:
        top = centred(title, 'title', 54, top) + 40 * unit
    if kind == 'stat':
        value = str(card.get('value') or '')
        y = centred(value, 'title', 190, top + 30 * unit, ACCENT)
        y = centred(str(card.get('label') or '').upper(), 'label', 52, y + 24 * unit)
    elif kind == 'counter':
        a, b = card.get('from', 0), card.get('to', 0)
        try:
            a, b = float(a), float(b)
            value = f"{int(round(a + (b - a) * ease(progress))):,}"
        except (TypeError, ValueError):
            value = str(card.get('to') or '')
        label = str(card.get('label') or '').upper()
        # the label above, the number big under it (16 Nov Short: one long line shrunk to a thin strip on a phone)
        y = top + 40 * unit
        if label:
            y = centred(label, 'label', 64, y, (120, 120, 120)) + 24 * unit
        y = centred(value, 'title', 330, y, ACCENT)
    elif kind == 'meter':
        import cv2
        try:
            a, b = float(card.get('from', 100)), float(card.get('to', 0))
        except (TypeError, ValueError):
            a, b = 100., 0.
        top_ = max(1., max(a, b)) if str(card.get('unit', '%')) != '%' else 100.
        v = a + (b - a) * ease(progress)
        frac = min(1., max(0., v / top_))
        colour = (80, 175, 70) if frac > .5 else (40, 190, 235) if frac > .2 else (60, 60, 210)
        icon = card.get('icon', 'battery')
        bw, bh = (W * .36, H * .26) if W >= H else (W * .62, H * .13)
        x0, y0 = (W - bw) / 2, top + 20 * unit
        lw = max(3, int(8 * unit))
        cv2.rectangle(frame, (int(x0), int(y0)), (int(x0 + bw), int(y0 + bh)), INK_TEXT, lw, cv2.LINE_AA)
        if icon == 'battery':
            cv2.rectangle(frame, (int(x0 + bw), int(y0 + bh * .3)), (int(x0 + bw + bw * .05), int(y0 + bh * .7)), INK_TEXT, -1, cv2.LINE_AA)
        pad = lw * 2
        if frac > 0:
            cv2.rectangle(frame, (int(x0 + pad), int(y0 + pad)), (int(x0 + pad + (bw - 2 * pad) * frac), int(y0 + bh - pad)), colour, -1)
        if icon != 'battery':
            for k in range(1, 10):
                xx = int(x0 + bw * k / 10)
                cv2.line(frame, (xx, int(y0 + bh * .7)), (xx, int(y0 + bh - lw)), INK_TEXT, max(1, lw // 3))
        unit_text = str(card.get('unit', '%'))[:6]
        number = f'{v:.0f}{unit_text}' if unit_text == '%' else f'{v:,.0f} {unit_text}'.strip()
        y = centred(number, 'title', 150, y0 + bh + 30 * unit, colour if frac <= .2 else INK_TEXT)
        if card.get('label'):
            y = centred(str(card['label']).upper(), 'label', 46, y + 10 * unit)
        top = y
    elif kind == 'bars':
        rows = (card.get('rows') or [])[:4]
        x0, x1 = W * .18, W * .82
        y = top + 20 * unit
        for k, row in enumerate(rows):
            grow = ease(progress * len(rows) - k * .6)
            label = text_image(str(row.get('label') or ''), 'body', 34 * unit, fill=INK_TEXT[::-1], max_width=W * .5)
            paste(frame, label, x0, y)
            y += label.shape[0] + 10 * unit
            bar_h = 46 * unit
            import cv2
            cv2.rectangle(frame, (int(x0), int(y)), (int(x1), int(y + bar_h)), (90, 90, 90), max(2, int(3 * unit)))
            try:
                value = min(1., max(0., float(row.get('value', 0))))
            except (TypeError, ValueError):
                value = 0.
            fill = int(x0 + 4 + (x1 - x0 - 8) * value * grow)
            if fill > x0 + 4:
                cv2.rectangle(frame, (int(x0 + 4), int(y + 4)), (fill, int(y + bar_h - 4)), BLUE if k % 2 == 0 else ACCENT, -1)
            text = str(row.get('text') or '')
            if text:
                t = text_image(text, 'body', 30 * unit, fill=INK_TEXT[::-1])
                paste(frame, t, x1 - t.shape[1] - 10 * unit, y + (bar_h - t.shape[0]) / 2)
            y += bar_h + 34 * unit
        top = y
    elif kind == 'grid':
        import cv2
        try:
            total = max(1, min(400, int(card.get('total') or 100)))
            marked = max(0, min(total, int(card.get('marked') or 0)))
        except (TypeError, ValueError):
            total, marked = 100, 1
        cols = max(1, int(math.ceil(math.sqrt(total * (2.4 if W >= H else 1.)))))
        rows = int(math.ceil(total / cols))
        area_w, area_h = W * .7, H * .42
        cell = min(area_w / cols, area_h / rows)
        x0 = (W - cell * cols) / 2
        shown = int(total * ease(progress * 1.4))
        for i in range(shown):
            r_, c_ = divmod(i, cols)
            x, y = x0 + c_ * cell, top + r_ * cell
            hit = i >= total - marked
            cv2.rectangle(frame, (int(x + cell * .12), int(y + cell * .12)), (int(x + cell * .88), int(y + cell * .88)),
                          ACCENT if hit else (150, 150, 150), -1 if hit else max(1, int(cell * .08)), cv2.LINE_AA)
        top += rows * cell + 30 * unit
    elif kind == 'list':
        import cv2
        items = (card.get('items') or [])[:6]
        y = top
        for k, item in enumerate(items):
            if progress * (len(items) + .5) < k + .4:
                break
            text = item.get('text') if isinstance(item, dict) else str(item)
            mark = item.get('mark', 'dot') if isinstance(item, dict) else 'dot'
            t = text_image(str(text), 'body', 58 * unit, fill=INK_TEXT[::-1], max_width=W * .62)
            x = W * .22
            cy = y + t.shape[0] / 2
            s = 16 * unit
            if mark == 'check':
                cv2.polylines(frame, [np.int32([[x - 2.6 * s, cy], [x - 1.7 * s, cy + s], [x - .2 * s, cy - s]])], False, (60, 150, 60), max(2, int(5 * unit)), cv2.LINE_AA)
            elif mark == 'cross':
                cv2.line(frame, (int(x - 2.4 * s), int(cy - s)), (int(x - .4 * s), int(cy + s)), ACCENT, max(2, int(5 * unit)), cv2.LINE_AA)
                cv2.line(frame, (int(x - .4 * s), int(cy - s)), (int(x - 2.4 * s), int(cy + s)), ACCENT, max(2, int(5 * unit)), cv2.LINE_AA)
            else:
                cv2.circle(frame, (int(x - 1.4 * s), int(cy)), int(s * .55), INK_TEXT, -1, cv2.LINE_AA)
            paste(frame, t, x, y)
            y += t.shape[0] + 30 * unit
        top = y
    elif kind == 'versus':
        import cv2
        for side, key in ((0, 'left'), (1, 'right')):
            item = card.get(key) or {}
            cx = W * (.3 if side == 0 else .7)
            a = text_image(str(item.get('label') or '').upper(), 'label', 46 * unit, fill=INK_TEXT[::-1], max_width=W * .36)
            paste(frame, a, cx - a.shape[1] / 2, top + 20 * unit)
            if progress > .25 + side * .25:
                b = text_image(str(item.get('value') or ''), 'title', 110 * unit, fill=(ACCENT if side else BLUE)[::-1], max_width=W * .38)
                paste(frame, b, cx - b.shape[1] / 2, top + 100 * unit)
        cv2.line(frame, (W // 2, int(top)), (W // 2, int(top + 260 * unit)), (150, 150, 150), max(2, int(4 * unit)))
        top += 300 * unit
    if note and progress > .5:
        centred(note, 'body', 34, max(top, H * .7), (110, 110, 110))
    return frame


class Cards:
    STEPS = 18

    def __init__(self, np, W, H):
        self.np, self.W, self.H = np, W, H
        self.cache = {}

    def get(self, card, t, length=2.):
        # a meter or a counter changes over the whole shot, the viewer watches it fall or climb (owner, 16 Nov: [request]); everything else builds up in 1.2 s
        #
        slow = card.get('type') in ('meter', 'counter')
        progress = min(1., t / (max(1.2, length * .85) if slow else 1.2))
        steps = self.STEPS * 5 if slow else self.STEPS
        step = int(progress * steps)
        key = (json.dumps(card, sort_keys=True), step)
        if key not in self.cache:
            if len(self.cache) > 80:
                self.cache.clear()
            self.cache[key] = card_image(self.np, card, self.W, self.H, step / steps)
        return self.cache[key]


# ------------------------------------------------------------------ the timeline

def actor_design(who, designs, seed):
    if who in ('main', 'support'):
        return designs[who]
    kind = who.split(':', 1)[1] if ':' in who else 'person'
    return rig.extra_design(kind if kind in rig.EXTRAS else 'person', seed)


def speaking(words, t):
    for w in words:
        if w['s'] <= t <= w['e']:
            return True
    return False


def draw_crowd(cv, shot, W, H, layout, t, seed):
    crowd = shot.get('crowd') or {}
    count = max(0, min(30, int(crowd.get('count') or 0)))
    if not count:
        return
    kind = crowd.get('kind') if crowd.get('kind') in rig.EXTRAS else 'person'
    action = rig.action_of(crowd.get('action') or ('shamble' if kind == 'zombie' else 'idle'))
    size, ground = layout['crowd']
    r = random.Random(seed)
    if crowd.get('tables') and kind not in rig.ANIMALS and not crowd.get('leave'):
        draw_guests(cv, crowd, kind, action, count, W, H, size, ground, t, seed, r)
        return
    people = []
    avoid = [float(a) for a in crowd.get('avoid') or []]
    for i in range(count):
        depth = r.random()
        x = r.uniform(.03, .97)
        for _ in range(6):
            if all(abs(x - a) > .09 for a in avoid):
                break
            x = r.uniform(.03, .97)
        people.append((depth, x, i))
    for depth, x, i in sorted(people):
        k = (.72 + .28 * depth) * (1.3 if kind == 'kid' else 1.)      # 28 Nov: a crowd of kids was a third of the hero's size
        g = H * (ground - .07 * (1 - depth))
        d = rig.extra_design(kind, seed * 97 + i)
        facing = 1 if (crowd.get('face') or ('right' if r.random() < .5 else 'left')) == 'right' else -1
        drift = (t * .03 * facing) if action in ('shamble', 'walk') else 0.
        if crowd.get('leave'):
            # they go: all one way, out of the frame within about three seconds, birds rising as they fly
            facing = 1 if crowd.get('face', 'right') == 'right' else -1
            go = max(0., t - .2 - i * .06)
            drift = go * (.32 + .1 * depth) * facing
            if kind == 'bird':
                g -= H * min(.35, go * .18)
                rig.draw_animal(cv, kind, (x + drift) * W, g, size * H * k * 2.6, facing, t + i * .3, moving=True)
                continue
        if kind in rig.ANIMALS:
            # a flock of pigeons, a pack of dogs: drawn as animals, pecking and hopping along (24 Nov pigeon Short)
            drift = (t * .06 * facing) if action in ('walk', 'run') else math.sin(t * 1.3 + i) * .004
            rig.draw_animal(cv, kind, (x + drift) * W, g, size * H * k * (2.6 if kind == 'bird' else 1.6), facing, t + i * .3, moving=action in ('walk', 'run') or i % 3 == 0)
            continue
        j = rig.draw_figure(cv, d, rig.pose(action, t + i * .37, 4., seed=i), (x + drift) * W, g, size * H * k * d['height'], facing,
                            rig.expression_of(crowd.get('expression') or ('neutral' if kind != 'zombie' else 'scared')), t=t + i, seed=seed + i, shadow=depth > .3)
        if crowd.get('lights') and isinstance(j, dict) and j.get('fhand') is not None:
            # a phone torch, a lighter or a candle in the raised hand, coming on one by one
            # drawn after the darkness (29 Nov: the dark of the hall swallowed them): only the place is kept here
            if t > .3 + (i % 9) * .25:
                hx, hy = j['fhand']
                crowd.setdefault('_glow', []).append((hx, hy, max(2., size * H * k * .045)))


def draw_guests(cv, crowd, kind, action, count, W, H, size, ground, t, seed, r):
    """Guests seated at round tables with white cloths (29 Nov wedding: 300 seated guests stood about in a ballroom):
    three or four at each table, two rows, the cloth in front hides their legs."""
    avoid = [float(a) for a in crowd.get('avoid') or []]
    per = 4 if count > 12 else 3
    tables = max(1, min(7, -(-count // per)))
    back = tables // 2
    rows = [(.78, ground - .07, back), (1., ground, tables - back)] if back else [(1., ground, tables)]
    n = 0
    for k, g_, many in rows:
        if not many:
            continue
        slots = [(j + .5) / many for j in range(many)]
        for cx in slots:
            if any(abs(cx - a) < .08 for a in avoid) and many > 1:
                cx = cx + (.1 if cx < .5 else -.1)
            tw = min(.2, .8 / many) * W * k
            g = H * g_
            top = g - size * H * k * .5       # the cloth hides the legs; head and shoulders over the table
            for s in range(per):
                n += 1
                d = rig.extra_design(kind, seed * 97 + n)
                x = cx * W + (s - (per - 1) / 2) * tw / per * 1.05
                facing = 1 if x < cx * W else -1
                rig.draw_figure(cv, d, rig.pose(action if action != 'sit' else 'idle', t + n * .37, 4., seed=n), x, g - H * .004,
                                size * H * k * d['height'] * .95, facing, rig.expression_of(crowd.get('expression') or 'neutral'),
                                t=t + n, seed=seed + n, shadow=False)
            lw = max(1., H * .003)
            x0, x1 = cx * W - tw / 2, cx * W + tw / 2
            cv.poly([(x0 + tw * .02, top), (x0, g), (x1, g), (x1 - tw * .02, top)], (234, 241, 244), rig.INK, lw)
            rim = [(cx * W + math.cos(a / 12 * math.pi) * tw / 2, top + math.sin(a / 12 * math.pi) * size * H * k * .05) for a in range(24)]
            cv.poly(rim, (255, 255, 255), rig.INK, lw)
            for q in (-.25, 0, .25):
                cv.line((cx * W + tw * q, top + size * H * k * .07), (cx * W + tw * q * 1.04, g - 2), (205, 205, 200), lw * .7)
            cv.poly([(cx * W - tw * .05, top - size * H * k * .02), (cx * W, top - size * H * k * .1), (cx * W + tw * .05, top - size * H * k * .02)],
                    (143, 122, 224), rig.INK, lw * .6)


def draw_ladder(cv, x, ground, size, H):
    """A wooden ladder from the floor to the top of the frame, behind the climber."""
    half, step = size * .2, size * .14
    colour, lw = (52, 98, 140), max(3., size * .022)
    for side in (-1, 1):
        cv.line((x + side * half, ground + size * .01), (x + side * half, -10), colour, lw)
        cv.line((x + side * half, ground + size * .01), (x + side * half, -10), rig.INK, max(1., lw * .25))
    y = ground - step * .6
    while y > -step:
        cv.line((x - half, y), (x + half, y), colour, lw * .8)
        y -= step


def climb_frame(cv, actor, x, g, size, W, H, u, local, length, facing, pose):
    progress = 1 - ease(u) if actor.get('descending') else ease(u)
    surface = actor.get('climb_surface', 'ladder')
    rise = min(size * .46, H * .22)
    if surface == 'ladder':
        draw_ladder(cv, x * W + facing * size * .06, g, size, H)
        return x, g - rise * progress, facing, pose
    steps = 1 if surface == 'stool' else 5
    width = min(size * .82, W * .48)
    left = min(W - width - W * .08, max(W * .08, x * W - width / 2))
    stride = width / steps
    if surface == 'stool':
        top = g - rise
        cv.line((left + stride * .6, top), (left + stride * .55, g), rig.INK, size * .035)
        cv.line((left + stride, top), (left + stride, g), rig.INK, size * .035)
        cv.line((left + stride * .55, top), (left + stride * 1.05, top), (60, 108, 160), size * .055)
    else:
        for i in range(steps):
            a = left + stride * (i + .5)
            b = a + stride
            y = g - rise * (i + 1) / steps
            cv.poly([(a, y), (b, y), (b, g), (a, g)], (96, 126, 152), rig.INK, max(1., size * .009))
    phase = progress * steps
    step = min(steps - 1, int(phase))
    lift = (step + ease(min(1., max(0., (phase - step - .25) * 2)))) / steps
    return (left + width * progress) / W, g - rise * lift, -1 if actor.get('descending') else 1, rig.pose('walk', local, length)


def draw_big_crowd(cv, shot, W, H, t, seed):
    """A low camera in the middle of a crowd: three rows, the front one so close that it is cut by the frame."""
    crowd = shot.get('crowd') or {}
    kind = crowd.get('kind') if crowd.get('kind') in rig.EXTRAS else 'person'
    action = rig.action_of(crowd.get('action') or ('shamble' if kind == 'zombie' else 'idle'))
    r = random.Random(seed)
    tall = H > W
    rows = ((.34, .62, 9), (.55, .8, 6), (.92, 1.12, 4)) if not tall else ((.22, .6, 5), (.36, .78, 4), (.6, 1.02, 3))
    n = 0
    for size, ground, count in rows:
        for i in range(count):
            n += 1
            x = (i + .5 + r.uniform(-.3, .3)) / count
            d = rig.extra_design(kind, seed * 31 + n)
            facing = 1 if r.random() < .5 else -1
            rig.draw_figure(cv, d, rig.pose(action, t + n * .41, 4., seed=n), x * W, H * ground, size * H * d['height'], facing,
                            rig.expression_of(crowd.get('expression') or ('neutral' if kind != 'zombie' else 'scared')), t=t + n, seed=seed + n)


def peep(np, cv2, frame, kind, t):
    """The picture seen through a slot, a peephole, a window or binoculars: everything else is the dark door."""
    H, W = frame.shape[:2]
    mask = np.zeros((H, W), np.uint8)
    if kind == 'peephole':
        cv2.circle(mask, (W // 2, H // 2), int(min(W, H) * .36), 255, -1, cv2.LINE_AA)
    elif kind == 'binoculars':
        for dx in (-.17, .17):
            cv2.circle(mask, (int(W * (.5 + dx)), H // 2), int(min(W, H) * .3), 255, -1, cv2.LINE_AA)
    elif kind == 'window':
        cv2.rectangle(mask, (int(W * .14), int(H * .14)), (int(W * .86), int(H * .86)), 255, -1)
    else:
        h = .3 if W >= H else .16
        cv2.rectangle(mask, (int(W * .05), int(H * (.5 - h / 2))), (int(W * .95), int(H * (.5 + h / 2))), 255, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), 3)
    k = (mask.astype(np.float32) / 255.)[..., None]
    dark = np.full_like(frame, (18, 18, 20))
    out = (frame * k + dark * (1 - k)).astype(np.uint8)
    rim = cv2.Canny(mask, 50, 150)
    out[cv2.dilate(rim, np.ones((7, 7), np.uint8)) > 0] = (70, 70, 74)
    if kind == 'window':
        cv2.line(out, (W // 2, int(H * .14)), (W // 2, int(H * .86)), (70, 70, 74), max(4, W // 120))
        cv2.line(out, (int(W * .14), H // 2), (int(W * .86), H // 2), (70, 70, 74), max(4, W // 120))
    return out


SIGN_STYLES = dict(exit=((46, 139, 87), (250, 250, 250)), warning=((242, 193, 78), (30, 30, 30)), danger=((200, 70, 59), (250, 250, 250)),
                   info=((245, 245, 240), (40, 40, 40)), screen=((30, 40, 50), (120, 240, 160)))


def draw_sign(np, cv2, frame, sign, kind, W, H):
    """A readable sign in the picture (EXIT, DANGER, a screen's text): FLUX misspells letters, so text is drawn here."""
    text = str(sign.get('text') or '').upper()[:24]
    if not text:
        return
    bg, fg = SIGN_STYLES.get(sign.get('style'), SIGN_STYLES['info'])
    size = H * (.085 if kind in ('insert', 'close') else .055) if W >= H else W * .085
    img = text_image(text + (' →' if sign.get('style') == 'exit' else ''), 'title', size, fill=fg)
    pad = int(img.shape[0] * .45)
    board = np.zeros((img.shape[0] + pad * 2, img.shape[1] + pad * 3, 4), np.uint8)
    board[..., :3] = bg[::-1]
    board[..., 3] = 255
    cv2.rectangle(board, (0, 0), (board.shape[1] - 1, board.shape[0] - 1), (30, 30, 30, 255), max(3, pad // 3))
    paste(board, img, pad * 1.5, pad)
    y = H * (.12 if kind in ('insert', 'close', 'top') else .16)
    paste(frame, board, (W - board.shape[1]) / 2, y)


def _shade(np, frame, factor, tint=None):
    out = frame.astype(np.float32) * factor
    if tint is not None:
        out += np.array(tint, np.float32) * (1 - factor)
    np.clip(out, 0, 255, out=out)
    frame[:] = out.astype(np.uint8)


def effect(np, cv2, frame, fx, t, W, H, at=None, facing=1, seed=0):
    """What the narration says happens to the place is seen (owner, 16 Nov: [request]). shake: vibration arcs (a door being hit); alarm: a pulsing red light; flicker: the light stutters;

    dark: the lights die; lights_on: the light comes back; sparks: a burst from where the hands are; steam: soft puffs
    rising; beam: a light beam from the hand across the frame. `at` is the main character's hand on screen."""
    hx, hy = at if at else (W * .5, H * .55)
    rnd = random.Random(seed)
    if fx == 'flicker':
        # mostly on, with short irregular drops, like a failing tube
        k = int(t * 14)
        drop = random.Random(seed * 1000 + k).random()
        level = .42 if drop < .28 else .7 if drop < .4 else 1.
        if level < 1:
            _shade(np, frame, level, (20, 10, 5))
    elif fx in ('fog', 'fog_hold'):
        # 29 Nov lake: "the fog comes down like a lid" over a clear sky; everything fades to a pale grey, thickest low down
        k = min(1., t / 1.2) if fx == 'fog' else 1.
        ramp = np.linspace(.62, .86, H, dtype=np.float32)[:, None, None] * k
        drift = .04 * math.sin(t * .6 + seed)
        ramp = np.clip(ramp + drift, 0, .85)
        grey = np.array((214, 214, 206), np.float32)
        frame[:] = (frame.astype(np.float32) * (1 - ramp) + grey * ramp).astype(np.uint8)
    elif fx in ('dark', 'dark_hold'):
        level = 1 - .7 * (min(1., t / .5) if fx == 'dark' else 1.)
        _shade(np, frame, level, (25, 10, 5))
    elif fx == 'lights_on':
        level = .3 + .7 * min(1., max(0., (t - .15) / .45))
        if t < .5 and int(t * 16) % 3 == 0:
            level = .45
        if level < 1:
            _shade(np, frame, level, (25, 10, 5))
    elif fx == 'sparks':
        size = max(2, int(H * .004))
        for burst in range(int(t * 3) + 1):
            b = random.Random(seed * 77 + burst)
            age = t - burst / 3
            if not 0 <= age < .45:
                continue
            for _ in range(16):
                ang = b.uniform(-math.pi, 0) if b.random() < .8 else b.uniform(0, math.pi)
                speed = H * b.uniform(.25, .7)
                x0 = hx + math.cos(ang) * speed * age
                y0 = hy + math.sin(ang) * speed * age + H * .9 * age * age
                tail = .045
                x1 = hx + math.cos(ang) * speed * max(0, age - tail)
                y1 = hy + math.sin(ang) * speed * max(0, age - tail) + H * .9 * max(0, age - tail) ** 2
                colour = (80, 220, 255) if b.random() < .6 else (200, 250, 255)
                cv2.line(frame, (int(x1), int(y1)), (int(x0), int(y0)), colour, size, cv2.LINE_AA)
        if (t * 3) % 1 < .12:
            cv2.circle(frame, (int(hx), int(hy)), int(H * .03), (200, 250, 255), -1, cv2.LINE_AA)
    elif fx == 'steam':
        small = np.zeros((H // 4, W // 4), np.uint8)
        sx, sy = (rnd.uniform(.2, .8) * W, H * .62) if not at else (hx + facing * W * .12, hy)
        for k in range(14):
            b = random.Random(seed * 31 + k)
            phase = (t * .6 + k / 14) % 1
            x = sx + b.uniform(-.03, .03) * W + phase * W * .07 * (1 if k % 2 else -1)
            y = sy - phase * H * .55
            r = H * (.05 + .15 * phase)
            cv2.circle(small, (int(x / 4), int(y / 4)), max(1, int(r / 4)), int(255 * (1 - phase) ** .5), -1)
        small = cv2.GaussianBlur(small, (0, 0), max(1., H / 200))
        a = cv2.resize(small, (W, H)).astype(np.float32)[..., None] / 255 * .9
        frame[:] = (frame * (1 - a) + np.float32(245) * a).astype(np.uint8)
    elif fx == 'beam':
        end = (int(hx + facing * W * .9), int(hy - H * .18))
        glow = np.zeros_like(frame)
        cv2.line(glow, (int(hx), int(hy)), end, (60, 60, 255), max(6, int(H * .018)), cv2.LINE_AA)
        glow = cv2.GaussianBlur(glow, (0, 0), max(2., H / 140))
        cv2.add(frame, glow, frame)
        cv2.line(frame, (int(hx), int(hy)), end, (120, 120, 255), max(2, int(H * .004)), cv2.LINE_AA)
    elif fx == 'spray':
        # a jet of water or foam from the hand (a hose, an extinguisher), an arc that lands and splashes
        size = max(2, int(H * .004))
        length = W * .55
        reach = min(1., t / .35)
        pts = []
        for k in range(28):
            q = k / 27 * reach
            pts.append((hx + facing * length * q, hy - H * .16 * math.sin(q * math.pi * .9) + H * .22 * q * q))
        arr = np.array(pts, np.int32)
        glow = np.zeros_like(frame)
        cv2.polylines(glow, [arr], False, (255, 240, 220), max(8, int(H * .03)), cv2.LINE_AA)
        glow = cv2.GaussianBlur(glow, (0, 0), max(2., H / 120))
        cv2.addWeighted(glow, .8, frame, 1, 0, frame)
        cv2.polylines(frame, [arr], False, (255, 250, 245), max(3, int(H * .01)), cv2.LINE_AA)
        end = pts[-1]
        for k in range(18):
            b = random.Random(seed * 13 + k + int(t * 20) * 31)
            ang = b.uniform(-math.pi, 0)
            d = H * b.uniform(.01, .07)
            cv2.circle(frame, (int(end[0] + math.cos(ang) * d), int(end[1] + math.sin(ang) * d)), size, (255, 245, 235), -1, cv2.LINE_AA)
    elif fx == 'leak':
        # 29 Nov fish: water running out of a crack and across the floor (not a hose's jet): a thin stream, a growing pool
        sx, sy = W * .32, H * .5
        floor = H * .9
        grow = min(1., t / 2.5)
        for k in range(3):
            x = sx + k * W * .01
            cv2.line(frame, (int(x), int(sy)), (int(x + W * .01), int(floor)), (215, 175, 120), max(2, int(H * .006)), cv2.LINE_AA)
        pool = np.zeros_like(frame)
        cv2.ellipse(pool, (int(sx + W * .12 * grow), int(floor)), (int(W * (.05 + .35 * grow)), int(H * (.012 + .03 * grow))), 0, 0, 360, (210, 170, 110), -1, cv2.LINE_AA)
        cv2.addWeighted(pool, .55, frame, 1, 0, frame)
        for k in range(6):
            b = random.Random(seed * 5 + k + int(t * 8) * 17)
            cv2.circle(frame, (int(sx + b.uniform(-W * .01, W * .03)), int(floor - H * b.uniform(0, .03))), max(1, int(H * .004)), (235, 215, 180), -1, cv2.LINE_AA)
    elif fx == 'erupt':
        # 29 Nov science fair: a volcano's foam boils up and over the top, then runs down its sides (not a hose's jet)
        cx, base = (at[0] if at else W * .5), H * .7
        grow = min(1., t / .8)
        colour = (70, 80, 225)
        light = (130, 140, 245)
        for k in range(46):
            b = random.Random(seed * 7 + k)
            up = b.uniform(0, 1) * grow
            x = cx + b.uniform(-1, 1) * W * (.05 + .12 * up) + math.sin(t * 3 + k) * W * .004
            y = base - H * .28 * up * (1 - .5 * up) - H * .02 * math.sin(t * 5 + k)
            r_ = int(H * b.uniform(.018, .045) * (.5 + grow))
            cv2.circle(frame, (int(x), int(y)), r_, colour, -1, cv2.LINE_AA)
            cv2.circle(frame, (int(x - r_ * .3), int(y - r_ * .3)), max(1, r_ // 3), light, -1, cv2.LINE_AA)
    elif fx == 'kite':
        # 29 Nov kite festival: "the kite climbs straight into the sky" showed only wind lines; a kite flies on its string
        # from the hand, climbing over the first second, swaying in the wind, its tail of bows trailing
        rise = min(1., t / 1.2)
        kx = hx + facing * W * (.12 + .14 * rise) + W * .015 * math.sin(t * 1.7 + seed)
        ky = hy - H * (.15 + .32 * rise) + H * .012 * math.sin(t * 2.3)
        kx, ky = min(max(kx, W * .08), W * .92), max(ky, H * .1)
        s_ = H * .055
        tilt = .25 * math.sin(t * 1.3 + seed)
        ca, sa = math.cos(tilt), math.sin(tilt)
        rot = lambda dx, dy: (int(kx + dx * ca - dy * sa), int(ky + dx * sa + dy * ca))
        mid = ((hx + kx) / 2 - facing * W * .03, (hy + ky) / 2 + H * .06)
        pts = [(int((1 - u) ** 2 * hx + 2 * u * (1 - u) * mid[0] + u * u * kx),
                int((1 - u) ** 2 * hy + 2 * u * (1 - u) * mid[1] + u * u * ky)) for u in [k / 24 for k in range(25)]]
        cv2.polylines(frame, [np.array(pts, np.int32)], False, (70, 70, 75), max(1, int(H * .003)), cv2.LINE_AA)
        body = np.array([rot(0, -s_), rot(s_ * .7, 0), rot(0, s_ * 1.3), rot(-s_ * .7, 0)], np.int32)
        cv2.fillPoly(frame, [body], (46, 68, 217), cv2.LINE_AA)
        cv2.polylines(frame, [body], True, (25, 25, 30), max(2, int(H * .004)), cv2.LINE_AA)
        cv2.line(frame, rot(0, -s_), rot(0, s_ * 1.3), (25, 25, 30), max(1, int(H * .002)), cv2.LINE_AA)
        cv2.line(frame, rot(-s_ * .7, 0), rot(s_ * .7, 0), (25, 25, 30), max(1, int(H * .002)), cv2.LINE_AA)
        tail = [rot(0, s_ * 1.3)]
        for k in range(1, 6):
            tail.append(rot(-facing * s_ * .25 * k + s_ * .2 * math.sin(t * 4 + k), s_ * (1.3 + .45 * k)))
        cv2.polylines(frame, [np.array(tail, np.int32)], False, (25, 25, 30), max(1, int(H * .003)), cv2.LINE_AA)
        for x_, y_ in tail[1:]:
            cv2.ellipse(frame, (x_, y_), (int(s_ * .16), int(s_ * .08)), 0, 0, 360, (60, 200, 245), -1, cv2.LINE_AA)
    elif fx == 'blink':
        # a button, a light or a sign lights up: a soft pulsing glow (centre of an object close-up, else above the hand)
        cx, cy = (W * .5, H * .42) if not at else (hx + facing * W * .06, hy - H * .08)
        pulse = .5 + .5 * math.sin(t * 7)
        glow = np.zeros_like(frame)
        cv2.circle(glow, (int(cx), int(cy)), int(H * (.05 + .03 * pulse)), (120, 255, 170), -1, cv2.LINE_AA)
        glow = cv2.GaussianBlur(glow, (0, 0), max(3., H / 40))
        cv2.addWeighted(glow, .55 + .45 * pulse, frame, 1, 0, frame)
    if fx == 'shake':
        beat = abs(math.sin(t * 9))
        for side in (-1, 1):
            for k in range(3):
                r = H * (.2 + .07 * k) * (1 + .05 * beat)
                cv2.ellipse(frame, (int(W / 2 + side * H * (.08 + .06 * k)), int(H * .52)), (int(r * .35), int(r)), 0, -40 if side > 0 else 140, 40 if side > 0 else 220,
                            (245, 245, 245), max(3, int(H * .006)), cv2.LINE_AA)
    elif fx == 'alarm':
        a = .22 * abs(math.sin(t * 4))
        red = np.zeros_like(frame)
        red[:] = (40, 40, 220)
        cv2.addWeighted(red, a, frame, 1 - a, 0, frame)


def weather(np, cv2, frame, kind, t, W, H, seed):
    """Rain, snow, wind or a storm over the scene (owner, 16 Nov: [request]), drawn from seeded particles so every frame of a shot continues the last one.
"""
    rnd = random.Random(seed)
    if kind in ('rain', 'storm'):
        layer = np.zeros_like(frame)
        n = 160 if kind == 'rain' else 240
        slant = .18 if kind == 'rain' else .35
        for _ in range(n):
            x0, y0, speed = rnd.uniform(-.2, 1.1) * W, rnd.uniform(0, 1) * H, rnd.uniform(1.6, 2.4) * H
            y = (y0 + speed * t) % (H * 1.1) - H * .05
            x = x0 + slant * (y - y0)
            x = x % (W * 1.2) - W * .1
            ln = H * rnd.uniform(.03, .06)
            cv2.line(layer, (int(x), int(y)), (int(x - slant * ln), int(y - ln)), (235, 225, 210), max(1, int(H * .0022)), cv2.LINE_AA)
        cv2.addWeighted(layer, .55, frame, 1, 0, frame)
        if kind == 'storm':
            flash = random.Random(seed + int(t * 2)).random()
            if flash < .08 and (t * 2) % 1 < .18:
                frame[:] = np.clip(frame.astype(np.int16) + 90, 0, 255).astype(np.uint8)
            else:
                frame[:] = (frame * .82).astype(np.uint8)
    elif kind == 'snow':
        for _ in range(140):
            x0, y0, speed, r = rnd.uniform(0, 1) * W, rnd.uniform(0, 1) * H, rnd.uniform(.08, .2) * H, rnd.uniform(.003, .008) * H
            y = (y0 + speed * t) % H
            x = (x0 + math.sin(t * 1.3 + x0) * W * .015 + t * W * .02) % W
            cv2.circle(frame, (int(x), int(y)), max(1, int(r)), (250, 250, 250), -1, cv2.LINE_AA)
    elif kind == 'wind':
        layer = np.zeros_like(frame)
        for k in range(14):
            b = random.Random(seed * 7 + k)
            y = b.uniform(.08, .9) * H
            phase = (t * b.uniform(.6, 1.1) + b.random()) % 1
            x = (phase * 1.6 - .3) * W
            ln = W * b.uniform(.08, .18)
            pts = np.array([(int(x + q * ln), int(y + math.sin(q * 6 + t * 4) * H * .01)) for q in [i / 12 for i in range(13)]], np.int32)
            cv2.polylines(layer, [pts], False, (240, 240, 240), max(1, int(H * .003)), cv2.LINE_AA)
            if k % 3 == 0:
                cv2.ellipse(frame, (int(x + ln), int(y)), (max(2, int(H * .008)), max(1, int(H * .004))), (t * 300 + k * 40) % 180, 0, 360, (60, 130, 90), -1, cv2.LINE_AA)
        cv2.addWeighted(layer, .5, frame, 1, 0, frame)


def reach(cv2, frame, mode, u, W, H, colour=(30, 30, 30)):
    """A stickman arm reaching into an object close-up from the lower right to press or grab what is shown (the
    references show the hand pressing the shutter button and turning the key)."""
    come = min(1., u / .35)
    come = 1 - (1 - come) ** 3
    tx, ty = W * .52, H * .47
    if mode == 'press' and u > .4:
        bob = math.sin((u - .4) * 18) * .5 + .5
        tx -= W * .01 * bob
        ty += H * .015 * bob
    sx, sy = W * 1.05, H * 1.05
    hx, hy = sx + (tx - sx) * come, sy + (ty - sy) * come
    elbow = ((sx + hx) / 2 + W * .05, (sy + hy) / 2 + H * .06)
    th = max(6, int(H * .03))
    cv2.line(frame, (int(sx), int(sy)), (int(elbow[0]), int(elbow[1])), colour, th, cv2.LINE_AA)
    cv2.line(frame, (int(elbow[0]), int(elbow[1])), (int(hx), int(hy)), colour, th, cv2.LINE_AA)
    cv2.circle(frame, (int(hx), int(hy)), int(th * 1.35), colour, -1, cv2.LINE_AA)


FURNITURE = dict(lie=('bed', 'sofa', 'couch', 'bench', 'mattress'), sleep=('bed', 'sofa', 'couch', 'bench', 'mattress'),
                 sit=('chair', 'sofa', 'couch', 'bench', 'stool', 'bed', 'seat'))


def travel_planned(actor, action):
    return action in TRAVEL and actor.get('to') is not None


AIRBORNE = ('climb', 'fall', 'jump', 'hang', 'swing', 'fly', 'dangle', 'balance')


def aloft_place(measured):
    """True for a picture whose ground is open air (a chairlift high above the slope): its drawn set has lift chairs."""
    return any(o.get('kind') == 'lift_chair' for o in (measured or {}).get('objects') or [])


def on_furniture(measured, action, kind, nth=0):
    """Where on the measured furniture a lying or sitting figure goes: (x, ground) as fractions, or None. The nth
    sleeper gets the nth bed (28 Nov: every child was put in the same one), counted again from the first."""
    if not measured or action not in FURNITURE or kind not in ('wide', 'top'):
        return None
    fits = [o for o in measured.get('objects') or [] if any(w in o.get('name', '') for w in FURNITURE[action])]
    if action in ('lie', 'sleep') and nth >= len(fits) and nth:
        return None                 # no free bed for one more sleeper (two children were drawn in one bed)
    if fits:
        fits = fits[nth % len(fits):] + fits[:nth % len(fits)]
    for obj in fits:
        if True:
            x1, y1, x2, y2 = obj['box']
            if kind == 'top':
                return (x1 + x2) / 2, y1 + (y2 - y1) * .62, x2 - x1
            if action == 'sit':
                return (x1 + x2) / 2, y2 - (y2 - y1) * .02, x2 - x1        # feet on the floor in front, the hip lands at seat height
            return (x1 + x2) / 2, y1 + (y2 - y1) * .55, x2 - x1
    return None


def cutout(np, cv2, path):
    """A tool painted on a plain white background as a BGRA sprite: the white connected to the border becomes clear,
    the object is cropped to its outline."""
    img = cv2.imread(str(path))
    if img is None:
        return None
    h, w = img.shape[:2]
    mask = np.zeros((h + 2, w + 2), np.uint8)
    for seed in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if mask[seed[1] + 1, seed[0] + 1] == 0 and img[seed[1], seed[0]].min() > 200:
            cv2.floodFill(img, mask, seed, (0, 0, 0), (22, 22, 22), (22, 22, 22), cv2.FLOODFILL_MASK_ONLY | (255 << 8) | 8)
    alpha = 255 - mask[1:-1, 1:-1]
    alpha = cv2.erode(alpha, np.ones((3, 3), np.uint8))
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    ys, xs = np.where(alpha > 40)
    if not len(xs) or len(xs) > .8 * h * w:
        return None          # nothing cut out, or the background was not plain
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    return np.dstack([img[y0:y1, x0:x1], alpha[y0:y1, x0:x1]])


TRAVEL = rig.TRAVEL


def route(actor, kind):
    """Where an actor starts and ends in a shot. Walking always goes somewhere (owner, 16 Nov: [request]): with no destination given he crosses a third of the frame the way he

    faces."""
    x0 = float(actor.get('x', .5))
    action = rig.action_of(actor.get('action'))
    if actor.get('to') is not None:
        return x0, float(actor['to'])
    if action in TRAVEL and actor.get('depth') == 'away' and kind == 'wide':
        return x0, x0 + (.5 - x0) * .6          # into the picture, towards the vanishing point
    if action in TRAVEL and actor.get('depth') == 'toward' and kind == 'wide':
        return x0, x0 + (x0 - .5) * .4
    if action in TRAVEL and kind not in ('close',):
        facing = -1 if actor.get('face') == 'left' else 1
        step = .34 if action != 'run' else .5
        x1 = x0 + facing * step
        if not .1 <= x1 <= .9:
            x1 = x0 - facing * step
        return x0, min(.9, max(.1, x1))
    return x0, x0


MATCH = dict(table=('table', 'desk', 'counter', 'bench'), machine=('machine', 'fridge', 'vending', 'freezer', 'cooler'), shelf=('shelf', 'shelves', 'shelv', 'bookcase', 'rack', 'cabinet', 'locker', 'wardrobe'),
             sofa=('sofa', 'couch', 'bench', 'bed', 'mattress'), chair=('chair', 'stool'), cart=('cart', 'trolley'), box=('box', 'crate', 'barrel', 'bin'), bag=('bag', 'sack', 'bundle', 'suitcase', 'luggage', 'backpack'))


def cut_object(np, cv2, img, box):
    """Cut a measured object out of the painting (GrabCut inside its box) and fill the hole it leaves from around it,
    so it can really be moved (owner, 24 Nov). (sprite BGRA, x, y, painting without it) or None when the cut is unsure."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    # the vision model's boxes are a little tight (24 Nov: a cart's handles stayed behind): a few percent more each way
    gx, gy = int((x1 - x0) * .07), int((y1 - y0) * .1)
    x0, y0, x1, y1 = max(0, x0 - gx), max(0, y0 - gy), min(W, x1 + gx), min(H, y1 + gy // 3)
    w, h = x1 - x0, y1 - y0
    if w < 12 or h < 12 or w * h > .3 * W * H or w * h < .003 * W * H:
        return None
    pad = int(.08 * max(w, h)) + 4
    ax0, ay0, ax1, ay1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    region = img[ay0:ay1, ax0:ax1].copy()
    mask = np.zeros(region.shape[:2], np.uint8)
    rect = (x0 - ax0, y0 - ay0, w, h)
    try:
        cv2.grabCut(region, mask, rect, np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 4, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return None
    fg = (((mask == 1) | (mask == 3)) * 255).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(fg)
    if n < 2:
        return None
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    fg = ((labels == big) * 255).astype(np.uint8)
    share = fg.sum() / 255 / float(w * h)
    if not .25 <= share <= .97:
        return None
    # only where what is behind it is plain (a wall, a floor): a hole in a busy painting cannot be filled believably
    # (24 Nov trial: a counter in front of full shelves left a blurred patch), and then a drawn one is moved instead
    ring = cv2.dilate(fg, np.ones((5, 5), np.uint8), iterations=6) - cv2.dilate(fg, np.ones((5, 5), np.uint8), iterations=2)
    around = region[ring > 0]
    if not len(around) or float(around.astype(np.float32).std(0).mean()) > 26:
        return None
    hole = cv2.dilate(fg, np.ones((5, 5), np.uint8), iterations=3)
    # the hole is filled at a quarter size and smoothed, so it reads as flat painted wall and floor, not a smear
    q = 4
    small = cv2.resize(region, (max(2, region.shape[1] // q), max(2, region.shape[0] // q)), interpolation=cv2.INTER_AREA)
    small_hole = (cv2.resize(hole, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8) * 255
    small = cv2.inpaint(small, cv2.dilate(small_hole, np.ones((3, 3), np.uint8)), 5, cv2.INPAINT_NS)
    small = cv2.medianBlur(small, 5)
    filled = cv2.GaussianBlur(cv2.resize(small, (region.shape[1], region.shape[0]), interpolation=cv2.INTER_LINEAR), (0, 0), 2)
    k = cv2.GaussianBlur(hole, (0, 0), 3).astype(np.float32)[..., None] / 255.
    filled = (region * (1 - k) + filled * k).astype(np.uint8)
    without = img.copy()
    without[ay0:ay1, ax0:ax1] = filled
    alpha = cv2.GaussianBlur(fg, (3, 3), 0)
    ys, xs = np.where(alpha > 20)
    bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    sprite = np.dstack([region[by0:by1, bx0:bx1], alpha[by0:by1, bx0:bx1]])
    return sprite, ax0 + bx0, ay0 + by0, without


class Movables:
    """The things of each place that have been moved: cut once, then kept where they were pushed to for the rest of the
    video (a table pushed to the door is still at the door in the next shot of that room)."""
    def __init__(self, np, cv2, plates, scales):
        self.np, self.cv2, self.plates, self.scales = np, cv2, plates, scales or {}
        self.cut, self.offset, self.base = {}, {}, {}
        self.doors = {}
        self.tilt = {}           # (place, kind) -> 0..1: how far a thing has tipped over (stays at 1 once it fell)
        self.fall_dir = {}

    def door(self, place):
        """The measured door of a place (the biggest standing one), with its hinge on the side away from the middle."""
        if place in self.doors:
            return self.doors[place]
        found = None
        best = 0.
        for obj in (self.scales.get(str(place)) or {}).get('objects') or []:
            if not re.search(r'door|gate|hatch|shutter', obj.get('name', '')):
                continue
            x0, y0, x1, y1 = self.plates.box(place, obj['box'])
            w, h = x1 - x0, y1 - y0
            # judged on the painting itself: a portrait crop makes every door look wide
            fw, fh = obj['box'][2] - obj['box'][0], obj['box'][3] - obj['box'][1]
            if fh < .22 or fw > .45 or w < 8 or x1 < 0 or x0 > self.plates.W:
                continue
            if w * h > best:
                best = w * h
                img = self.plates.get(place)
                X0, Y0, X1, Y1 = int(max(0, x0)), int(max(0, y0)), int(min(self.plates.W, x1)), int(min(self.plates.H, y1))
                found = dict(box=(X0, Y0, X1, Y1), sprite=img[Y0:Y1, X0:X1].copy(), hinge='left' if (X0 + X1) / 2 < self.plates.W / 2 else 'right', open=0.)
        self.doors[place] = found
        return found

    def find(self, place, moved):
        key = (place, moved['kind'])
        if key in self.cut:
            return self.cut[key]
        names = MATCH.get(moved['kind'], (moved['kind'],)) + tuple(moved.get('noun', '').split())
        found = None
        objects = [o for o in (self.scales.get(str(place)) or {}).get('objects') or [] if any(n and n in o.get('name', '') for n in names)]
        # the one nearest the middle of the picture first: a thing at the edge leaves no room for the one moving it
        objects.sort(key=lambda o: abs((o['box'][0] + o['box'][2]) / 2 - .5))
        for obj in objects:
            box = self.plates.box(place, obj['box'])
            if obj.get('sprite') and obj.get('clean') and Path(obj['sprite']).is_file() and Path(obj['clean']).is_file():
                # a drawn set (stickman_set): the thing itself and the picture without it were drawn, nothing to cut or fill
                found = self.drawn(place, obj)
                if found:
                    self.base[place] = found[3]
                    break
                continue
            if box[3] > self.plates.H * .45 and self.plates.W * .1 < (box[0] + box[2]) / 2 < self.plates.W * .9:
                    found = cut_object(self.np, self.cv2, self.base.get(place, self.plates.get(place)), box)
                    if found:
                        self.base[place] = found[3]          # a second cut thing leaves the first one's hole filled too
                        break
        self.cut[key] = found
        return found

    def drawn(self, place, obj):
        """(sprite BGRA, x, y, picture without it) of a drawn set's thing, in the covered frame's pixels."""
        np, cv2 = self.np, self.cv2
        sprite = cv2.imread(str(obj['sprite']), cv2.IMREAD_UNCHANGED)
        clean = cv2.imread(str(obj['clean']))
        if sprite is None or clean is None or sprite.ndim != 3 or sprite.shape[2] != 4:
            return None
        self.plates.get(place)
        w, h = getattr(self.plates, 'sizes', {}).get(place, (clean.shape[1], clean.shape[0]))
        k = max(self.plates.W / w, self.plates.H / h)
        sprite = cv2.resize(sprite, (max(1, int(round(sprite.shape[1] * k))), max(1, int(round(sprite.shape[0] * k)))), interpolation=cv2.INTER_AREA)
        x0, y0, _, _ = self.plates.box(place, obj.get('sprite_box') or obj['box'])
        without = self.base.get(place, self.plates.get(place)).copy()
        clean = self.plates.cover(clean)
        hole = np.zeros(without.shape[:2], np.uint8)
        X, Y = int(round(x0)), int(round(y0))
        ys, xs = np.where(sprite[..., 3] > 8)
        ys, xs = ys + Y, xs + X
        ok = (ys >= 0) & (ys < hole.shape[0]) & (xs >= 0) & (xs < hole.shape[1])
        hole[ys[ok], xs[ok]] = 255
        hole = cv2.dilate(hole, np.ones((5, 5), np.uint8), iterations=2) > 0
        without[hole] = clean[hole]
        return sprite, float(X), float(Y), without

    def draw_door(self, img, d, o):
        """The door turned `o` (0 shut, 1 wide open) on its hinge: the doorway dark behind it, the door narrowing to its
        hinge and a little darker as it turns away from the light."""
        np, cv2 = self.np, self.cv2
        x0, y0, x1, y1 = d['box']
        w, h = x1 - x0, y1 - y0
        if o <= .01:
            img[y0:y1, x0:x1] = d['sprite']
            return
        # the room behind: dim, a little lighter towards the floor, with the floor running in and a frame of shadow
        grad = np.linspace(26, 70, h, dtype=np.float32)[:, None, None]
        room = np.concatenate([grad * 1.05, grad * .95, grad * .85], 2).repeat(w, 1)
        floor = int(h * .82)
        room[floor:] = room[floor:] * 1.35 + 12
        cv2.line(room, (0, floor), (w, floor), (40, 40, 45), max(1, w // 120))
        img[y0:y1, x0:x1] = np.clip(room, 0, 255).astype(np.uint8)
        edge = max(3, w // 18)
        img[y0:y1, x0:x0 + edge] = (img[y0:y1, x0:x0 + edge] * .6).astype(np.uint8)
        img[y0:y0 + edge, x0:x1] = (img[y0:y0 + edge, x0:x1] * .6).astype(np.uint8)
        cv2.rectangle(img, (x0, y0), (x1 - 1, y1 - 1), (30, 30, 30), max(2, w // 40))
        width = max(2, int(round(w * (1 - .8 * o))))
        lean = int(h * .06 * o)                         # the far edge comes towards the camera: a little taller
        door = cv2.resize(d['sprite'], (width, h), interpolation=cv2.INTER_AREA).astype(np.float32) * (1 - .3 * o)
        src = np.float32([[0, 0], [width, 0], [width, h], [0, h]])
        if d['hinge'] == 'left':
            dst = np.float32([[x0, y0], [x0 + width, y0 - lean], [x0 + width, y1 + lean], [x0, y1]])
        else:
            dst = np.float32([[x1 - width, y0 - lean], [x1, y0], [x1, y1], [x1 - width, y1 + lean]])
        m = cv2.getPerspectiveTransform(src, dst)
        H_, W_ = img.shape[:2]
        warped = cv2.warpPerspective(np.clip(door, 0, 255).astype(np.uint8), m, (W_, H_))
        mask = cv2.warpPerspective(np.full((h, width), 255, np.uint8), m, (W_, H_))
        k = (mask.astype(np.float32) / 255.)[..., None]
        img[:] = (img * (1 - k) + warped * k).astype(np.uint8)
        cv2.polylines(img, [dst.astype(np.int32)], True, (30, 30, 30), max(2, w // 50), cv2.LINE_AA)

    def fallen(self, img, sprite, x, y, q, towards=None):
        """The thing tipped over by q (1 = lying on the floor): it turns on its bottom corner towards the middle of the
        picture and settles with a little bounce."""
        np, cv2 = self.np, self.cv2
        h, w = sprite.shape[:2]
        towards = towards or (1 if x + w / 2 < img.shape[1] / 2 else -1)
        bounce = 6 * max(0., math.sin(min(1., q) * math.pi * 3)) * (1 - q) if q > .85 else 0.
        angle = -towards * min(1., q) * 84 + towards * bounce
        pivot = (w if towards > 0 else 0., float(h))
        D = int(np.hypot(w, h)) * 2 + 4
        M = cv2.getRotationMatrix2D(pivot, angle, 1.)
        M[0, 2] += D / 2 - pivot[0]
        M[1, 2] += D / 2 - pivot[1]
        rot = cv2.warpAffine(sprite, M, (D, D), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        paste(img, rot, x + pivot[0] - D / 2, y + pivot[1] - D / 2)

    def picture(self, place, moving=None, dx=0., door=None):
        """The painting with every cut thing of this place where it is now (the one moving now `dx` further on) and its
        door as open as it is (`door` overrides it while it swings)."""
        d = self.doors.get(place)
        opened = door if door is not None else (d['open'] if d else 0.)
        if place not in self.base and not (d and opened > .01):
            return None
        img = (self.base.get(place) if place in self.base else self.plates.get(place)).copy()
        if d:
            self.draw_door(img, d, opened)
        for key, found in self.cut.items():
            if key[0] != place or not found:
                continue
            sprite, x, y, _ = found
            off = self.offset.get(key, 0.) + (dx if key == moving else 0.)
            tilt = self.tilt.get(key, 0.)
            if tilt > .01:
                self.fallen(img, sprite, x + off, y, tilt, self.fall_dir.get(key))
                continue
            h, w = sprite.shape[:2]
            shadow = self.np.zeros((max(4, h // 10), w + 8, 4), self.np.uint8)
            self.cv2.ellipse(shadow, (shadow.shape[1] // 2, shadow.shape[0] // 2), (w // 2, max(2, shadow.shape[0] // 2 - 1)), 0, 0, 360, (20, 20, 20, 90), -1, self.cv2.LINE_AA)
            paste(img, shadow, x + off - 4, y + h - shadow.shape[0] * .6)
            paste(img, sprite, x + off, y)
        return img


def plan_slide(shot, movables, W, H, figure, ground):
    """How a push or a pull moves its object in this shot: the thing (cut from the painting, or drawn), where it starts,
    which way and how far it goes, and where the character stands with his hands on it."""
    moved = shot['moved']
    place = shot.get('place')
    found = movables.find(place, moved)
    actor = next((a for a in shot.get('actors') or [] if a.get('who') == 'main'), {})
    size = figure * H
    j = rig.skeleton(rig.pose('push' if moved['way'] == 'push' else 'pull', .5, 1.), 0., 0., 1., 1)
    reach = max(j['fhand'][0], j['bhand'][0]) + .015
    if found:
        sprite, x, y, _ = found
        h, w = sprite.shape[:2]
        x += movables.offset.get((place, moved['kind']), 0.)
        g = y + h
        size *= min(1.3, max(.4, (g - H * .5) / max(1., H * ground - H * .5)))
        centre = x + w / 2
        dirn = 1 if centre < W / 2 else -1
        dist = min(.45 * w, .2 * W)
        near, far = (x, x + w) if dirn > 0 else (x + w, x)
    else:
        w = rig.FURNITURE.get(moved['kind'], (.4, .4))[0] * size
        g = H * ground
        ax = float(actor.get('x', .3)) * W
        dirn = 1 if ax < W / 2 else -1
        dist = .2 * W
        if moved['way'] == 'push':
            near = ax + dirn * reach * size
        else:
            near = ax - dirn * reach * size - dirn * w      # he pulls it after him: it is behind him
        far = near + dirn * w
        centre = (near + far) / 2
    way = moved['way']
    if found:
        # a thing near the edge is pulled out towards the middle, not pushed off the picture
        if way == 'push' and not W * .06 < near - dirn * reach * size < W * .94:
            way = 'pull'
        elif way == 'pull' and not W * .06 < far + dirn * reach * size < W * .94:
            way = 'push'
    if way == 'push':
        foot, facing = near - dirn * reach * size, dirn
    else:
        foot, facing = far + dirn * reach * size, -dirn        # facing the thing, stepping backwards
    return dict(key=(place, moved['kind']), found=bool(found), kind=moved['kind'], centre=centre, dirn=dirn, dist=dist, ground=g,
                size=size, foot=foot, facing=facing, way=way)


def slide_dx(slide, local, length):
    return slide['dirn'] * slide['dist'] * ease((local - .35) / max(.3, length - .7))


HANDS_ON_MARKS = ('click', 'grab', 'puff', 'lines', 'strain', 'turn', 'impact', 'scribble', 'whoosh', 'burst')


def measure_contact(records, index, shot, actor, j, size, ground, local, length, W, H, prop, floor_x, slide, swing, zoom, cx, cy):
    """Evidence that a hands-on movement really happens in the frames (24 Nov): each frame where the hand is where the
    thing is (the object on the floor at the grab, the object in the hands, the door's edge as it swings, the side of what
    slides, inside the picture while a contact mark is drawn), with the distance between them."""
    hand = ((j['fhand'][0] + j['bhand'][0]) / 2, (j['fhand'][1] + j['bhand'][1]) / 2)
    rec = records.setdefault(index, dict(renderer='beats-v1', target=(actor.get('prop') or 'hands') + ':' + str(shot.get('place')), samples=0,
                                         contact_samples=0, max_error_px=0., limit_px=round(float(size) * .2, 2)))
    rec['samples'] += 1
    err = None
    if prop == 'none' and actor.get('hold') in ('pick', 'drop') and floor_x is not None and abs(local - contact_time(shot)) < .12:
        err = math.hypot(j['fhand'][0] - floor_x, j['fhand'][1] - (ground - rig.BIG.get(actor.get('prop'), (.1, .08))[1] * size * .5))
        err = max(0., err - rig.BIG.get(actor.get('prop'), (.1, .1))[0] * size * .5)     # anywhere on the object counts
    elif prop not in (None, 'none'):
        if prop in rig.BIG:
            c = rig.held_centre(prop, j, size)
            err = max(0., math.hypot(c[0] - hand[0], c[1] - hand[1]) - rig.BIG[prop][0] * size * .75)
        else:
            err = 0.
    elif swing and abs(local - .38) < .4:
        bx0, by0, bx1, by1 = swing['door']['box']
        edge = (bx1 if swing['door']['hinge'] == 'left' else bx0)
        edge = (edge - cx) * zoom + W / 2
        err = max(0., abs(j['fhand'][0] - edge) - size * .12)
    elif slide and .3 < local < length - .3:
        err = 0. if 0 <= hand[0] <= W else None
    elif any(b.get('mark') in HANDS_ON_MARKS and b.get('at') in ('hand', 'floor') and 0 <= local - float(b['t']) <= .4 for b in shot.get('beats') or []):
        err = 0. if 0 <= hand[0] <= W and 0 <= hand[1] <= H else None      # a hand out of a close-up's frame proves nothing either way
    if err is not None:
        rec['contact_samples'] += 1
        rec['max_error_px'] = round(float(max(rec['max_error_px'], float(err))), 2)


def contact_time(shot, kinds=('grab', 'puff')):
    """When the hands meet the object in this shot (the beat the studio planned), else the pose's lowest point."""
    for b in shot.get('beats') or []:
        if b.get('mark') in kinds:
            return float(b['t'])
    length = max(.1, shot['end'] - shot['start'])
    return min(max(.25, length * .3), 1.2)


def in_hands(actor, shot, local):
    """Is the prop in the hands now, or on the floor (before it is picked up, after it is put down)?"""
    hold = actor.get('hold')
    if hold == 'pick':
        return local >= contact_time(shot)
    if hold == 'drop':
        return local < contact_time(shot)
    return True


def mark_point(at, main, W, H):
    """Where a beat's mark goes in this frame: the hand, the foot, the floor in front, the head, the body."""
    if at == 'scene':
        return (W * .62, H * .3), H * .06
    if at == 'centre' or not main:
        return (W * .52, H * .47), H * .09
    j, size, ground, facing = main
    if at == 'hand':
        c = ((j['fhand'][0] + j['bhand'][0]) / 2, (j['fhand'][1] + j['bhand'][1]) / 2)
    elif at == 'foot':
        c = j['ffoot']
    elif at == 'floor':
        c = (j['fhand'][0] + facing * size * .02, ground)
    elif at == 'head':
        c = j['head']
    else:
        c = j['hip']
    return (min(max(c[0], W * .04), W * .96), min(max(c[1], H * .08), H * .95)), max(H * .025, size * .1)


def draw_beats(np, cv2, frame, shot, local, main, W, H, seed):
    """The drawn marks and words of the shot's beats (stickman_action.beats), in front of everything but the caption."""
    for n, b in enumerate(shot.get('beats') or []):
        age = local - float(b['t'])
        if age < 0 or age > 2.6:
            continue
        c, base = mark_point(b.get('at', 'hand'), main, W, H)
        size = base * float(b.get('size', 1.))
        if b.get('mark') not in (None, 'none', 'step'):
            marks.draw(np, cv2, frame, b, c, size, age, seed + n * 31, facing=main[3] if main else 1)
        if b.get('word'):
            facing = main[3] if main else 1
            offset = (facing * size * 1.6, -size * 1.9) if b.get('at') not in ('centre', 'scene') else (W * .12, -H * .14) if b.get('at') == 'centre' else (0, 0)
            spot = (c[0] + offset[0], c[1] + offset[1])
            avoid = (main[0]['head'][0], main[0]['head'][1], main[1] * rig.HEAD_R * 1.25) if main else None
            marks.word(np, cv2, frame, b['word'], spot, max(.8, min(1.6, size / (H * .04))), age, seed + n, text_image, paste, facing, avoid)


def render(request):
    import numpy as np
    import cv2
    import scene_production
    W, H, fps = int(request['width']), int(request['height']), int(request.get('fps', 30))
    orientation = 'portrait' if H > W else 'landscape'
    layout = LAYOUT[orientation]
    designs = request['designs']
    plates = Plates(cv2, np, request.get('plates'), W, H)
    inserts = {k: v for k, v in (request.get('inserts') or {}).items() if v and Path(v).is_file()}
    insert_cache = {}
    hands_cache = {}
    moving_fx.use_textures(request.get('vfx'))
    tools = {}
    for name, path in (request.get('tools') or {}).items():
        sprite = cutout(np, cv2, path) if path and Path(path).is_file() else None
        if sprite is not None:
            tools[name] = sprite
    cards = Cards(np, W, H)
    shots = request['shots']
    scene_production.compile_shots(shots, fps)
    scene_records = {}
    words = request.get('words') or []
    total = int(math.ceil(shots[-1]['end'] * fps)) if shots else 0
    seed = int(request.get('seed', 7))
    # 25 Nov: a real camera over the whole picture (moves, depth, angles, punches); off with camera=False
    cam_plan = camera.plan(shots, W, H, seed) if request.get('camera', True) else None
    lens = camera.Camera(np, cv2, W, H) if cam_plan else None
    output = Path(request['output'])
    progress = Path(request['progress']) if request.get('progress') else None
    encoder = subprocess.Popen([request['ffmpeg'], '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                                '-r', str(fps), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-tune', 'animation', '-pix_fmt', 'yuv420p',
                                '-movflags', '+faststart', str(output)], stdin=subprocess.PIPE)
    # paper grain and vignette, the "drawn" feel of the references
    rng = np.random.default_rng(seed)
    grains = [rng.integers(0, 9, (H, W, 1), dtype=np.uint8).repeat(3, 2) for _ in range(3)]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - .28 * np.clip(np.sqrt(((xx - W / 2) / (W * .62)) ** 2 + ((yy - H / 2) / (H * .62)) ** 2) - .45, 0, 1)
    vignette = (vig[..., None].repeat(3, 2) * 255).astype(np.uint8)
    word_cache = {}
    caption_y = layout['caption'] * H
    caption_size = (H / 1080.) * 74 if W >= H else (W / 1080.) * 92
    hud_cache = {}
    floor_spots = {}
    movables = Movables(np, cv2, plates, request.get('scales'))
    slides, committed = {}, set()
    swings, committed_doors = {}, set()
    falls = {}
    foot_locks = {}
    physics = {}         # 28 Nov: measured per shot and actor: feet off their support, planted-foot slide
    beat_records = {}
    word_index = 0
    shot_index = 0
    for frame_no in range(total):
        t = frame_no / fps
        while shot_index < len(shots) - 1 and t >= shots[shot_index]['end']:
            shot_index += 1
        shot = shots[shot_index]
        local = t - shot['start']
        length = max(.1, shot['end'] - shot['start'])
        for done in [i for i in swings if i < shot_index and i not in committed_doors]:
            committed_doors.add(done)
            if swings[done]:
                swings[done]['door']['open'] = swings[done]['to']
        for done in [i for i in slides if i < shot_index and i not in committed]:
            committed.add(done)
            sl = slides[done]
            if sl and sl['found']:
                movables.offset[sl['key']] = movables.offset.get(sl['key'], 0.) + sl['dirn'] * sl['dist']
        u = local / length
        kind = shot.get('kind', 'wide')
        place = home = shot.get('place')
        in_air = str(home) in (request.get('aloft') or ())
        if kind == 'top' and in_air:
            kind = 'wide'       # 28 Nov: a top view of a chairlift seat drew a tiled floor with a man standing on it
        hand = None
        shelf_focus = None
        bg_layer, ground_row = None, .86
        if kind == 'top' and str(home) + '@top' not in (request.get('plates') or {}):
            kind = 'wide'      # no painted bird's-eye view of this place
        if kind != 'top' and shot.get('view') in (request.get('plates') or {}):
            # another painted part of the same place (stickman_views, owner 25 Nov: many views of one location); its own
            # measured scale and its own doors and objects come with it
            place = shot['view']
        cam = shot.get('camera', 'push')
        shake = (0, 0)
        if cam == 'shake' and shot.get('shake_all'):
            # a thing that vibrates, rattles or is pounded on keeps shaking through the shot, in jolts (28 Nov)
            amp = H * .007 * (.45 + .55 * abs(math.sin(local * 4.1))) * min(1., local / .15)
            shake = (math.sin(local * 63) * amp, math.cos(local * 51) * amp)
        elif cam == 'shake' and local < .5:
            amp = (1 - local / .5) * H * .012
            shake = (math.sin(local * 63) * amp, math.cos(local * 51) * amp)
        if shot.get('controlled'):
            frame, measurement = scene_production.draw(np, cv2, plates.get(place), shot, designs, local, fps)
            scene_production.accumulate(scene_records, measurement)
        elif kind in ('card', 'title'):
            frame = cards.get(shot.get('card') or dict(type='title', title=shot.get('text', '')), local, length).copy()
        elif kind == 'insert' and shot.get('hands'):
            # the hero's hands doing the sentence's one thing, drawn by ORBIT (owner, 26 Nov)
            frame = hands.draw(plates.get(shot.get('place')), shot['hands'], local, length, W, H, designs.get('main') or {}, seed + shot_index * 13, hands_cache)
            draw_beats(np, cv2, frame, shot, local, None, W, H, seed + shot_index * 17)
            rec = beat_records.setdefault(shot_index, dict(samples=0, contact_samples=0, max_error_px=0., limit_px=1.))
            rec['samples'] += 1
            if .3 <= local / max(.1, length) <= .8:
                rec['contact_samples'] += 1
        elif kind == 'insert' and shot.get('insert') in inserts:
            key = shot['insert']
            if key not in insert_cache:
                insert_cache[key] = plates.cover(cv2.imread(inserts[key]))
            zoom = 1.02 + .06 * ease(u)
            frame = plates.view(insert_cache[key], zoom, W / 2, H / 2, shake)
            turn = next((b for b in shot.get('beats') or [] if b.get('turn')), None)
            if turn:
                # the painted handle or key itself turns on the click and comes back (owner, 24 Nov: [request])
                q = local - float(turn['t'])
                angle = -32 * (ease((q + .22) / .22) if q < 0 else 1 - ease((q - .25) / .3))
                if abs(angle) > .3:
                    c = (W * .5, H * .5)
                    rot = cv2.warpAffine(frame, cv2.getRotationMatrix2D(c, angle, 1.), (W, H), borderMode=cv2.BORDER_REFLECT)
                    disc = np.zeros((H, W), np.float32)
                    cv2.circle(disc, (int(c[0]), int(c[1])), int(H * .2), 1., -1, cv2.LINE_AA)
                    disc = cv2.GaussianBlur(disc, (0, 0), H * .012)[..., None]
                    frame = (frame * (1 - disc) + rot * disc).astype(np.uint8)
            if shot.get('hand'):
                reach(cv2, frame, shot['hand'], u, W, H)
            draw_beats(np, cv2, frame, shot, local, None, W, H, seed + shot_index * 17)
            label = str(shot.get('label') or '').upper()[:28]
            if label:
                # 30 Nov (owner's reference frames): a callout, a white tag with the fact and a yellow arrow onto the thing
                img = text_image(label, 'title', H * .055, fill=(40, 40, 40), max_width=W * .5)
                pad = int(H * .025)
                bx, by = int(W * .56), int(H * .2)
                pop = min(1., local / .35)
                if pop > .05:
                    ax = int(W * .5)
                    tip = int(H * .2 + (H * .26) * pop)
                    cv2.line(frame, (ax, int(H * .26)), (ax, tip - int(H * .05)), (60, 200, 245), int(H * .028), cv2.LINE_AA)
                    tri = np.array([(ax - H * .05, tip - H * .06), (ax + H * .05, tip - H * .06), (ax, tip)], np.int32)
                    cv2.fillPoly(frame, [tri], (60, 200, 245), cv2.LINE_AA)
                    cv2.polylines(frame, [tri], True, (40, 40, 40), max(2, int(H * .003)), cv2.LINE_AA)
                    cv2.rectangle(frame, (bx, by), (bx + img.shape[1] + pad * 2, by + img.shape[0] + pad * 2), (245, 245, 245), -1)
                    cv2.rectangle(frame, (bx, by), (bx + img.shape[1] + pad * 2, by + img.shape[0] + pad * 2), (40, 40, 40), max(2, int(H * .004)))
                    paste(frame, img, bx + pad, by + pad)
        else:
            if kind == 'insert':
                kind = 'medium'
            actors = shot.get('actors') or []
            main_body = None
            slide, swing, dx, zoom, cx, cy = None, None, 0., 1., W / 2, H / 2
            # the camera follows where the actors are now, so a walk across a medium shot stays in the picture
            xs = []
            for a in actors:
                a0, a1 = route(a, kind)
                xs.append(a0 + (a1 - a0) * (u if rig.action_of(a.get('action')) != 'run' else min(1., u * 1.25)))
            xs = xs or [.5]
            pov = shot.get('pov') if kind == 'pov' else None
            if kind == 'pov':
                kind = 'crowd' if shot.get('crowd') else 'medium'
            if kind == 'close':
                # the place behind the face, pushed in towards where the character stands
                focus = sum(xs) / len(xs)
                zoom = 1.45 + .05 * ease(u)
                cx = min(max(W * (.25 + .5 * focus), W / 2 / zoom), W - W / 2 / zoom)
                frame = plates.view(plates.blurred(place), zoom, cx, H * .45, shake, hi=plates.hi_dark.get(place))
            elif kind == 'top':
                frame = plates.view(plates.get(str(home) + '@top'), 1.0 + .05 * ease(u), W / 2, H / 2, shake)
            elif kind == 'crowd':
                pic = movables.picture(place)
                frame = plates.view(pic if pic is not None else plates.get(place), 1.3 + .04 * ease(u), W / 2, H * .4, shake)
            else:
                zoom0, zoom1 = (1.0, 1.05) if kind == 'wide' else (1.5, 1.56)
                if cam == 'pull':
                    zoom0, zoom1 = zoom1, zoom0
                zoom = zoom0 + (zoom1 - zoom0) * ease(u)
                focus = sum(xs) / len(xs)
                cx = W / 2 + (focus - .5) * W * (.0 if kind == 'wide' else .35)
                if cam in ('pan_left', 'pan_right'):
                    cx += (1 if cam == 'pan_right' else -1) * W * .04 * (ease(u) - .5)
                cy = H * (.5 if kind == 'wide' else .6)
                cx = min(max(cx, W / 2 / zoom), W - W / 2 / zoom)
                cy = min(max(cy, H / 2 / zoom), H - H / 2 / zoom)
                slide = None
                if shot.get('moved') and kind == 'wide' and actors and not in_air:      # nothing is dragged along the air under a chairlift
                    if shot_index not in slides:
                        slides[shot_index] = plan_slide(shot, movables, W, H, layout['wide'][0], layout['wide'][1])
                    slide = slides[shot_index]
                dx = slide_dx(slide, local, length) if slide else 0.
                swing = None
                if shot.get('door') and not slide and kind in ('wide', 'medium'):
                    if shot_index not in swings:
                        d = movables.door(place)
                        swings[shot_index] = dict(door=d, start=d['open'], to=1. if shot['door'] == 'open' else 0., bang=shot['door'] == 'swing') if d else None
                    swing = swings[shot_index]
                opening = None
                if swing and swing.get('bang'):
                    # 26 Nov: "the wind pushes the door back and forth" — it bangs to and fro in gusts and is left ajar
                    q = max(0., local - .2)
                    opening = max(0., min(.95, .42 + .38 * math.sin(q * 5.3) * (.7 + .3 * math.sin(q * 1.7))))
                elif swing:
                    q = ease((local - .38) / .75)
                    opening = swing['start'] + (swing['to'] - swing['start']) * q
                    if kind == 'medium':
                        # the door is seen whole: the camera stays wide while it swings
                        kind = 'wide'
                        zoom, cx, cy = 1.0 + .03 * ease(u), W / 2, H / 2
                if shot.get('topple') and not slide and kind in ('wide', 'medium'):
                    if shot_index not in falls:
                        tp = shot['topple']
                        found_fall = movables.find(place, dict(kind=tp.get('kind', ''), noun=tp.get('noun', '')))
                        falls[shot_index] = (place, tp.get('kind', '')) if found_fall else None
                        if found_fall:
                            # away from the hero: it falls into the free floor, not onto him
                            hero = next((a for a in actors if a.get('who') == 'main'), None)
                            sx = found_fall[1] + found_fall[0].shape[1] / 2
                            hx = float(hero.get('x', .5)) * W if hero else W / 2
                            movables.fall_dir[falls[shot_index]] = -1 if hx > sx else 1
                    if falls[shot_index]:
                        # 26 Nov: "a shelf gives way" — the drawn shelf itself tips over and stays down
                        movables.tilt[falls[shot_index]] = ease((local - .3) / .55)
                moved_picture = movables.picture(place, slide['key'] if slide else None, dx, opening)
                frame = plates.view(moved_picture if moved_picture is not None else plates.get(place), zoom, cx, cy, shake,
                                    hi=None if moved_picture is not None else plates.hi_of(place))
            for n, spec in enumerate(shot.get('moving') or []):
                if isinstance(spec, dict) and spec.get('kind') in moving_fx.BEHIND and kind not in ('close',):
                    moving_fx.draw(np, cv2, frame, spec, local, u, W, H, seed=seed + shot_index * 7 + n)
            if shot.get('burning') and kind in ('wide', 'medium'):
                # 26 Nov (owner): what was lit stays lit on the map — the drawn stove, fireplace or campfire burns
                hands.burn_on_plate(frame, (request.get('scales') or {}).get(str(place)) or {},     # only this very picture's measured things
                                    shot['burning'], lambda b: plates.box(place, b), zoom, cx, cy, W, H, local)
            if shot.get('curtains') and kind in ('wide', 'medium', 'crowd'):
                # 28 Nov: "You pull the thick fabric shut across the glass": the drawn window's curtains slide together
                close_k = ease((local - .25) / max(.3, length * .6)) if shot['curtains'] == 'closing' else 1.
                for obj in ((request.get('scales') or {}).get(str(place)) or {}).get('objects') or []:
                    if obj.get('kind') != 'curtain_window':
                        continue
                    bx0, by0, bx1, by1 = plates.box(place, obj['box'])
                    fx0, fy0 = (bx0 - cx) * zoom + W / 2 + shake[0], (by0 - cy) * zoom + H / 2 + shake[1]
                    fx1, fy1 = (bx1 - cx) * zoom + W / 2 + shake[0], (by1 - cy) * zoom + H / 2 + shake[1]
                    half = (fx1 - fx0) / 2
                    reach_ = (.22 + .78 * close_k) * half
                    tone = (40, 40, 150)
                    lw_ = max(2, int(H * .003))
                    for left_side in (True, False):
                        ex = fx0 + reach_ if left_side else fx1 - reach_
                        pts = np.array([(fx0 if left_side else fx1, fy0 + (fy1 - fy0) * .05), (ex, fy0 + (fy1 - fy0) * .05), (ex + (-1 if left_side else 1) * half * .04, fy1),
                                        (fx0 if left_side else fx1, fy1)], np.int32)
                        cv2.fillPoly(frame, [pts], tone, cv2.LINE_AA)
                        cv2.polylines(frame, [pts], True, (30, 30, 30), lw_, cv2.LINE_AA)
                        for q in (.33, .66):
                            xx = int((fx0 if left_side else fx1) + (ex - (fx0 if left_side else fx1)) * q)
                            cv2.line(frame, (xx, int(fy0 + (fy1 - fy0) * .08)), (xx, int(fy1)), (30, 30, 110), lw_, cv2.LINE_AA)
            if lens is not None:
                bg_layer = frame.copy()        # the painting alone: its far part moves slower than the figures
            cv = rig.Canvas(cv2, frame)
            if slide and not slide['found']:
                rig.draw_furniture(cv, slide['kind'], slide['centre'] + dx, slide['ground'], slide['size'], slide['dirn'])
            if kind in ('wide', 'top'):
                draw_crowd(cv, shot, W, H, layout if kind == 'wide' else dict(layout, crowd=layout['top']), local, seed + shot_index * 13)
            elif kind == 'medium' and (shot.get('crowd') or {}).get('count'):
                # 29 Nov snow bus: "Thirty kids are still singing" (a written medium with a crowd) showed an empty bus
                draw_crowd(cv, shot, W, H, dict(layout, crowd=(layout['crowd'][0] * 1.6, min(.97, layout['crowd'][1] + .06))), local, seed + shot_index * 13)
            elif kind == 'crowd' and (shot.get('crowd') or {}).get('kind') in rig.ANIMALS:
                draw_crowd(cv, shot, W, H, dict(layout, crowd=layout['wide']), local, seed + shot_index * 13)
            elif kind == 'crowd':
                draw_big_crowd(cv, shot, W, H, local, seed + shot_index * 13)
                actors = [a for a in actors if a.get('who') == 'main'][:1]
            figure, ground = layout['medium' if kind == 'crowd' else kind]
            ground_row = ground or .86
            flood_line = None
            # the size a person has in this painting, measured on the plate by the vision model (owner, 16 Nov: [request]); a bad reading is kept
            #
            # within bounds so it can never shrink or blow up the character
            measured = (request.get('scales') or {}).get(str(home) + '@top' if kind == 'top' else str(place))
            if measured and kind in ('wide', 'medium', 'top', 'crowd') and measured.get('person'):
                base = layout['top' if kind == 'top' else 'wide'][0]
                ratio = min(3. if kind == 'top' else 2., max(.6, float(measured['person']) / .92 / base))
                figure *= ratio
                if kind == 'wide' and measured.get('floor'):
                    ground = min(.97, max(.72, float(measured['floor'])))
            if shot.get('flood') and kind in ('wide', 'medium', 'crowd', 'top'):
                flood_line = ((ground or .86) * H, figure * H)
            people = sum(1 for a in actors[:4] if a.get('who', 'main').split(':', 1)[-1] not in rig.ANIMALS)
            if people >= 2 and kind == 'medium':
                # two people side by side must both fit a narrow frame (24 Nov bus Short: driver and Kip over each other)
                figure = min(figure, (1.05 if orientation == 'landscape' else .9) * layout['medium'][0] * 2 / people)
            # 28 Nov ("The Alpine Suspension"): on a stopped chairlift everybody stood in the open air beside the seats.
            # Nothing may hang unsupported: where the ground is air every person sits in a lift chair, the arms still
            # doing what the sentence says; in a wide shot the drawn chairs of the set itself carry them.
            aloft = in_air or aloft_place(measured)
            basket_people = []          # (ground px, size px) of who stands in a balloon basket: its near side covers them to the waist
            basket = None
            if kind in ('wide', 'medium') and place is not None:
                for obj in (measured or {}).get('objects') or []:
                    if obj.get('kind') == 'balloon_basket':
                        bx0, _, bx1, _ = plates.box(place, obj['box'])
                        basket = (((bx0 - cx) * zoom + W / 2) / W, ((bx1 - cx) * zoom + W / 2) / W)
            free_seats = sorted((o['box'] for o in (measured or {}).get('objects') or [] if o.get('kind') == 'lift_chair'),
                                key=lambda b: abs((b[0] + b[2]) / 2 - .5)) if aloft else []
            for k, actor in enumerate(actors[:4]):
                who = actor.get('who', 'main')
                d = actor_design(who, designs, (int(hashlib.md5(actor['name'].encode()).hexdigest()[:6], 16) if actor.get('name') else seed + k))     # a named extra looks the same in every shot
                size = figure * H * d.get('height', 1.)
                if kind == 'close':
                    size = figure * H * (1. if len(actors) == 1 else .8)
                    size = min(size, H * .38 / (rig.HEAD_R * 2.3))      # landscape close-ups cut the beanie off at the top (17 Nov ferry video)
                    head_above = (rig.THIGH + rig.SHIN + .02 + rig.TORSO + rig.HEAD_R * .9) * size
                    g = H * .42 + head_above
                else:
                    g = H * ground
                if kind in ('wide', 'medium', 'crowd'):
                    # the head (with its beanie) always stays in the picture (17 Nov Short: heads cut off by the top edge)
                    size = min(size, max(.1, g - H * .05) / (rig.THIGH + rig.SHIN + rig.TORSO + rig.HEAD_R * 3.2))
                if actor.get('depth') in ('away', 'toward') and kind == 'wide':
                    # walking into the picture (down a hall, along a street) or out of it towards the camera
                    q = ease(u) if actor['depth'] == 'away' else 1 - ease(u)
                    size *= 1 - .45 * q
                    g -= (g - H * .62) * .55 * q
                x0, x1 = route(actor, kind)
                action = rig.action_of(actor.get('action'))
                if (aloft or basket is not None or str(home) in (request.get('balloons') or ())) and action in ('sleep', 'lie', 'fall'):
                    action = 'slump'        # 29 Nov balloon: the fainted pilot lay along the rim of the basket in the air
                rest = on_furniture(measured, action, kind, int(actor.get('bed', 0)) + (1 if who != 'main' and any(a.get('who') == 'main' and rig.action_of(a.get('action')) in ('lie', 'sleep') for a in actors) else 0)) \
                    if who == 'main' or (who.startswith('extra') and action in ('lie', 'sleep')) else None
                if not rest and who.startswith('extra') and action in ('lie', 'sleep') and actor.get('bed') is not None:
                    if not shot.get('given'):
                        continue        # a sleeper is only seen in a bed: never lying on the floor of a view without one (28 Nov)
                    action = 'slump'    # 29 Nov ferry: the grandad asleep in the passenger seat was only a floating "Z"
                if rest and who.startswith('extra'):
                    size = min(size, max(.05, rest[2]) * W * .8)      # a patient is as long as the bed they lie in (17 Nov)
                if rest:
                    # lying or sitting goes onto the bed, sofa or chair the painting has, not next to it; a lying body
                    # stretches back from its feet, so the feet go half a body forward of the middle
                    facing_ = -1 if actor.get('face') == 'left' else 1
                    x0 = x1 = rest[0] + (facing_ * .46 * size / W if action in ('lie', 'sleep') else 0.)
                    g = rest[1] * H
                if who == 'main' and actor.get('at_thing') and kind in ('wide', 'medium') and not slide and not travel_planned(actor, action):
                    thing = next((o for o in (measured or {}).get('objects') or [] if o.get('kind') == actor['at_thing']), None)
                    if thing:
                        # at the thing he works on, facing it, within arm's reach of its near edge
                        px0, _, px1, _ = plates.box(place, thing['box'])
                        fx0, fx1 = ((px0 - cx) * zoom + W / 2) / W, ((px1 - cx) * zoom + W / 2) / W
                        reach_ = size * .28 / W
                        if -.2 < fx0 and fx1 < 1.2:
                            if (fx0 + fx1) / 2 > .5:
                                x0 = x1 = max(.08, fx0 - reach_)
                                actor = dict(actor, face='right')
                            else:
                                x0 = x1 = min(.92, fx1 + reach_)
                                actor = dict(actor, face='left')
                seated_aloft = aloft and who.split(':', 1)[-1] not in rig.ANIMALS and action not in AIRBORNE and kind != 'close'
                if seated_aloft:
                    x1 = x0
                    if kind in ('wide', 'top') and free_seats and not rest:
                        bx = min(free_seats, key=lambda b: abs((b[0] + b[2]) / 2 - x0))
                        free_seats.remove(bx)
                        x0 = x1 = bx[0] + (bx[2] - bx[0]) * .5
                        g = (bx[3] - (bx[3] - bx[1]) * .45) * H + size * (rig.SHIN + .02)
                        rest = True
                    elif not rest:
                        actor = dict(actor, sit_in='lift_chair')
                if basket and who.split(':', 1)[-1] not in rig.ANIMALS:
                    # 28 Nov balloon trial: the hero stood in the open air beside the basket; everyone is in it
                    lo, hi = basket[0] + .07 * (basket[1] - basket[0]), basket[1] - .07 * (basket[1] - basket[0])
                    if hi > lo:
                        x0, x1 = min(hi, max(lo, x0)), min(hi, max(lo, x1))
                    basket_people.append((g, size))
                travel = action in TRAVEL and abs(x1 - x0) > .01
                if travel and not slide:
                    # 28 Nov foot-skate audit: the body covers what its strides push back, so a planted foot stays put
                    # (the step sounds were timed on the pose's own cadence, so the distance adapts, not the cadence)
                    x1 = x0 + (x1 - x0) * rig.stride_share(action, abs(x1 - x0) * W, size, length * (.8 if action == 'run' else 1.), most=1.6 if action == 'run' else 1.2)
                x = x0 + (x1 - x0) * (u if action != 'run' else min(1., u * 1.25)) if travel else x0
                facing = -1 if actor.get('face') == 'left' else 1
                if travel:
                    facing = 1 if x1 > x0 else -1
                if slide and who == 'main':
                    # hands on the thing, moving with it; a cut thing is seen through the camera's push-in
                    fx_ = slide['foot'] + dx
                    if slide['found']:
                        fx_ = (fx_ - cx) * zoom + W / 2
                        g = (slide['ground'] - cy) * zoom + H / 2
                        size = slide['size'] * zoom
                    else:
                        g, size = slide['ground'], slide['size']
                    x, facing = fx_ / W, slide['facing']
                if swing and who == 'main':
                    # at the handle, beside the door it opens, facing it
                    bx0, by0, bx1, by1 = swing['door']['box']
                    handle_right = swing['door']['hinge'] == 'left'
                    reach_ = size * .34
                    g = (by1 - cy) * zoom + H / 2
                    size = min(size, max(size * .45, (by1 - by0) * zoom * .9))
                    fx_ = (bx1 + reach_) if handle_right else (bx0 - reach_)
                    if shot['door'] == 'open':
                        fx_ += (1 if handle_right else -1) * size * .25 * ease((local - .38) / .75)     # stepping back as it swings
                    sx_ = (fx_ - cx) * zoom + W / 2
                    sx_ = min(max(sx_, size * .3), W - size * .3)      # always in the picture (a portrait crop cuts the handle side off)
                    x, facing = sx_ / W, -1 if handle_right else 1
                if actor.get('sit_in') in rig.FURNITURE and kind in ('wide', 'medium') and not rest:
                    # sitting in the thing the sentence names: it stands under him, his seat at its rim
                    box_ = rig.draw_furniture(cv, actor['sit_in'], x * W - facing * size * .02, g, size * (1.25 if actor['sit_in'] == 'cart' else 1.), facing)
                    g = box_[1] + (box_[3] - box_[1]) * (.35 if actor['sit_in'] in ('cart', 'box') else .5) + size * (rig.SHIN + .02)
                    rest = True
                p = rig.pose(slide['way'] if slide and who == 'main' else action, local, length, seed=k)
                if slide and who == 'main' and .35 < local < length - .35:
                    stepping = rig.pose('walk', local, length, seed=k)
                    for key_ in ('fh', 'bh', 'fk', 'bk'):
                        p[key_] = p[key_] * .4 + stepping[key_] * .6
                if rest:
                    p['on_furniture'] = True
                if actor.get('cargo') and action == 'cycle':
                    p['cargo'] = True
                if actor.get('vehicle') and kind in ('wide', 'medium') and (action in ('drive', 'row') or actor['vehicle'] == 'rowboat'):
                    p['vehicle'] = actor['vehicle']
                    if action not in ('drive', 'row'):
                        p.update(seated=True, fh=88., fk=-88., bh=84., bk=-84., lift=0.)
                if seated_aloft and not p.get('seated'):
                    # the legs sit, the upper body keeps the action (reaching, pulling, pointing from the seat)
                    p.update(seated=True, fh=88., fk=-88., bh=84., bk=-84., lift=0.)
                if action == 'climb':
                    x, g, facing, p = climb_frame(cv, actor, x, g, size, W, H, u, local, length, facing, p)
                if not travel and action in TRAVEL and kind != 'wide':
                    p = rig.pose(action, local, length, seed=k)   # walking on the spot reads as walking in a closer shot
                if travel and not slide and kind in ('wide', 'medium') and not seated_aloft and rig.gait_speed(action) > .06 and not actor.get('depth'):
                    # foot lock (28 Nov): the planted foot stays exactly where it was put and the body is carried over it;
                    # the walk keeps within a few percent of its line, so it still arrives where it was going
                    side = 'ffoot' if abs(p.get('fk', 0.)) <= abs(p.get('bk', 0.)) else 'bfoot'
                    lock = foot_locks.setdefault((shot_index, k), dict(side=None, at=0., drift=0.))
                    foot_local, foot_y = rig.skeleton(p, 0., g, size, facing)[side]
                    if g - foot_y > size * .03:
                        lock['side'] = None         # in the air between two strides of a run: nothing is planted
                    else:
                        if lock['side'] != side:
                            lock.update(side=side, at=x * W + lock['drift'] + foot_local)
                        want = lock['at'] - foot_local
                        give = W * (.14 if action == 'run' else .06)        # a run covers more ground per stride than its line asks
                        lock['drift'] = max(-give, min(give, want - x * W))
                    x = (x * W + lock['drift']) / W
                talk = 0.
                if actor.get('talk') and speaking(words, t):
                    talk = .5 + .5 * abs(math.sin(t * 13 + k))
                if who.split(':', 1)[-1] in rig.ANIMALS:
                    rig.draw_animal(cv, who.split(':', 1)[-1], x * W, g, size, facing, t, moving=travel)
                    continue
                prop = rig.prop_of(actor.get('prop'))
                if who == 'main' and shot.get('shelf_prop') in rig.BIG:
                    prop_width = rig.BIG[shot['shelf_prop']][0]
                    prop_size = min(size * 1.45, W * .42 / prop_width)
                    half_width = prop_size * prop_width / 2
                    sx = min(W * .93 - half_width, x * W + size * .46)
                    sy = g - size * .5
                    cv.line((sx - size * .19, sy), (sx + size * .19, sy), (62, 106, 148), size * .026)
                    shelf_focus = (sx, sy - size * .10, min(2.55, W * .74 / (2 * half_width)))
                    p['fs'] *= ease(u / .35)
                    rig.draw_big(cv, shot['shelf_prop'], rig.floor_centre(shot['shelf_prop'], sx, sy, prop_size), prop_size, facing)
                if actor.get('hold') == 'belt':
                    # Move the wrist from the belt to a displayed object. Keep the wedge at the hip until contact.
                    q = ease(min(1., u / .38))
                    lift = ease((u - .38) / .46)
                    from scene_events import reach_arm
                    joints = rig.skeleton(p, x * W, g, size, facing)
                    hx, hy = joints['hip']
                    belt = (hx + facing * size * .066, hy - size * .05)
                    wrist = joints['fhand']
                    target = (wrist[0] * (1 - q) + q * belt[0] + facing * size * .23 * lift,
                              wrist[1] * (1 - q) + q * belt[1] - size * .25 * lift)
                    p['fs'], p['fe'], _ = reach_arm(joints['shoulder'], target, facing, size)
                    if u < .38:
                        contact = dict(joints, fhand=belt, felbow=(belt[0] - facing * size * .1, belt[1] + size * .04))
                        rig.draw_prop(cv, prop, contact, size, facing, local)
                        prop = 'none'
                if prop == 'none' and tools.get(actor.get('tool')) is None:
                    prop = rig.ACTION_PROP.get(action, 'none')      # 25 Nov: sweeping shows a broom, fishing a rod
                if prop != 'none' and not in_hands(actor, shot, local):
                    # on the floor where the hands meet it at the lowest point of the bend
                    key = (shot_index, k)
                    if key not in floor_spots:
                        reach_t = contact_time(shot)
                        jj = rig.skeleton(rig.pose(action, reach_t, length, seed=k), x * W, g, size, facing)
                        floor_spots[key] = jj['fhand'][0] + facing * size * .03
                    rig.draw_floor_prop(cv, prop, floor_spots[key], g, size, facing, local, 'lit' if actor.get('lit') and prop in ('flashlight', 'torch', 'phone') else actor.get('variant'))
                    prop = 'none'
                elif prop != 'none':
                    if actor.get('hold') != 'belt':
                        rig.grip(p, prop, action)
                    if actor.get('lit') and prop in ('flashlight', 'torch', 'phone') and action in ('walk', 'run', 'sneak', 'idle', 'stare', 'look_around', 'hold', 'shiver'):
                        p['fs'], p['fe'] = 62., 18.     # a light that is on is held out ahead, where it shines (not down at the feet)
                expression = rig.expression_of(actor.get('expression'))
                startle = next((local - float(b['t']) for b in shot.get('beats') or [] if b.get('at') == 'scene' and b.get('mark') in ('click', 'impact', 'burst', 'puff')
                                and 0 <= local - float(b['t']) < .7), None)
                if startle is not None and action not in ('sleep', 'lie', 'fall') and kind != 'insert':
                    # a sound in the room is felt: he flinches, his eyes go wide, his head turns to it (24 Nov)
                    jolt = math.sin(min(1., startle / .25) * math.pi) * (1 - startle / .7)
                    p['lift'] = p.get('lift', 0.) + .025 * jolt
                    p['tilt'] = p.get('tilt', 0.) - 9 * jolt
                    p['fs'] = p.get('fs', 0.) + 25 * jolt
                    p['bs'] = p.get('bs', 0.) - 25 * jolt
                    expression = 'surprised'
                j = rig.draw_figure(cv, d, p, x * W, g, size, facing, expression, t=t, seed=seed + k * 7 + (0 if who == 'main' else 3),
                                    talking=talk, prop=prop, shadow=kind != 'close' and not seated_aloft, tool=tools.get(actor.get('tool')) if prop == 'none' else None,
                                    variant='lit' if actor.get('lit') and prop in ('flashlight', 'torch', 'phone') else actor.get('variant'))
                if actor.get('covered') and j and 'shoulder' in j:
                    # under a blanket: a soft sheet from the shoulders over the lap, its edge hanging past the knees
                    tone = dict(silver=(205, 205, 200), blue=(160, 100, 40), wool=(60, 70, 150)).get(actor['covered'], (60, 70, 150))
                    sx, sy = j['shoulder']
                    kx = (j['fknee'][0] + j['bknee'][0]) / 2
                    ky = max(j['fknee'][1], j['bknee'][1])
                    wv = size * .13
                    flap = math.sin(t * 3 + k) * size * .01
                    cv.poly([(sx - wv, sy - size * .02), (sx + wv, sy - size * .02), (max(sx, kx) + wv * 1.1 + flap, ky + size * .06), (min(sx, kx) - wv * 1.1 + flap, ky + size * .08)],
                            tone, rig.INK, max(2., size * .011))
                if kind in ('wide', 'medium') and j and 'ffoot' in j:
                    rec = physics.setdefault(f'{shot_index}:{who}', dict(shot=shot_index, who=who, action=action, kind=kind, frames=0, max_gap=0., slide=0., planted=0, prev=None))
                    lowest = max(j['ffoot'][1], j['bfoot'][1])
                    rec['frames'] += 1
                    if not p.get('seated') and action not in AIRBORNE + ('lie', 'sleep', 'crawl') and not p.get('on_furniture'):
                        rec['max_gap'] = max(rec['max_gap'], round((g - lowest) / max(1., size) - .015, 3))     # in body heights, past the sole's own .015
                    side = 'ffoot' if abs(p.get('fk', 0.)) <= abs(p.get('bk', 0.)) else 'bfoot'
                    if g - j[side][1] > size * .045:
                        side = None             # airborne: no planted foot to slide
                    if travel and side and rec['prev'] and rec['prev'][0] == side:
                        rec['slide'] += abs(j[side][0] - rec['prev'][1]) / max(1., size)
                        rec['planted'] += 1
                    rec['prev'] = (side, j[side][0]) if side else None
                if who == 'main':
                    main_body = (j, size, g, facing)
                    measure_contact(beat_records, shot_index, shot, actor, j, size, g, local, length, W, H, prop, floor_spots.get((shot_index, k)), slide, swing,
                                    zoom, cx, cy)
                if who == 'main' or hand is None:
                    hand = (x * W + facing * size * .22, g - size * (rig.THIGH + rig.SHIN + rig.TORSO * .55), facing)
            light = shot.get('floor_light')
            if light and main_body and kind in ('wide', 'medium', 'top', 'crowd'):
                # a light that was put down keeps shining along the floor from where it lies (25 Nov pigeons)
                _, msize, mg, _ = main_body
                if float(light.get('at', 0.)) <= local:
                    lx = float(light.get('x', .86))
                    rig.draw_floor_prop(cv, 'flashlight', lx * W, mg, msize, -1 if lx > .5 else 1, local, 'lit')
            if pov:
                frame = peep(np, cv2, frame, pov, local)
            draw_beats(np, cv2, frame, shot, local, main_body, W, H, seed + shot_index * 17)
        for n, spec in enumerate([] if shot.get('controlled') else (shot.get('moving') or [])):
            if isinstance(spec, dict) and spec.get('kind') in moving_fx.BEHIND:
                continue           # drawn behind the characters
            big = spec.get('kind') in moving_fx.OBJECTS if isinstance(spec, dict) else False
            # nothing burns, smokes or steams in front of a face (16 Nov Short: flames over the close-up)
            big = big or (spec.get('kind') in ('fire', 'smoke', 'steam', 'dust', 'debris', 'fog') if isinstance(spec, dict) else False) and kind == 'close'
            if kind not in ('card', 'title') and not (big and kind in ('close', 'insert')) and isinstance(spec, dict) and spec.get('kind') in moving_fx.MOTIONS:
                if spec.get('kind') == 'breath':
                    if not main_body or 'head' not in main_body[0]:
                        continue              # a cold breath needs the face it comes from
                    joints, msize, _, mface = main_body
                    head = joints['head']
                    spec = dict(spec, mouth=(head[0] + mface * msize * rig.HEAD_R * .75, head[1] + msize * rig.HEAD_R * .35))
                moving_fx.draw(np, cv2, frame, spec, local, u, W, H, seed=seed + shot_index * 7 + n, hand=hand[:2] if hand else None, facing=hand[2] if hand else 1)
        if kind in ('wide', 'medium', 'top') and place is not None:
            # the near side of a balloon basket goes over the people standing in it (28 Nov balloon trial)
            for obj in ((request.get('scales') or {}).get(str(place)) or {}).get('objects') or []:
                if obj.get('kind') != 'balloon_basket':
                    continue
                bx0, by0, bx1, by1 = plates.box(place, obj['box'])
                fx0, fy0 = (bx0 - cx) * zoom + W / 2 + shake[0], (by0 - cy) * zoom + H / 2 + shake[1]
                fx1, fy1 = (bx1 - cx) * zoom + W / 2 + shake[0], (by1 - cy) * zoom + H / 2 + shake[1]
                if fx1 < 0 or fx0 > W or fy0 > H:
                    continue
                Fpx = (fy1 - fy0) / .82
                people_ = locals().get('basket_people') or []
                if people_:
                    # the rim at the waist of the people standing in it, the side down past their feet (a medium shot's
                    # figure is drawn bigger than the painting's scale: the plate's basket alone hid the hero to the cap)
                    fy0 = min(g_ - (rig.THIGH + rig.SHIN) * s_ * 1.12 for g_, s_ in people_)
                    fy1 = max(fy1, max(g_ for g_, _ in people_) + (rig.THIGH + rig.SHIN) * max(s_ for _, s_ in people_) * .35)
                    if kind == 'medium':
                        fy1 = max(fy1, H + 2)
                    Fpx = max(Fpx, (fy1 - fy0) / 1.2)
                import stickman_kit
                from stickman_ink import Ink as BasketInk
                stickman_kit.balloon_front(BasketInk(frame, hand=1.0, seed=seed + 31, weight=.85), fx0, fx1, fy0, fy1, Fpx)
        if shot.get('flood') and kind not in ('card', 'title') and (kind in ('close', 'insert') or locals().get('flood_line')):
            # 28 Nov: "the basement floor is turning into a lake" showed a dry floor; the water stands on the floor and
            # covers the feet, its level the story's (body heights), rising through the shot it is said to rise in
            level = float(shot['flood'].get('level', .05)) + float(shot['flood'].get('rise', 0.)) * ease(u)
            if kind in ('close', 'insert'):
                top = H * (1.02 - level * 1.6)
            elif kind == 'top':
                top = -H        # seen from above, the water lies over the whole floor
            else:
                fy, person = flood_line
                top = fy - level * person + person * .02
            if top < H:
                layer = frame.copy()
                pts = [(0, H)] + [(x, int(top + math.sin(x / W * 18 + t * 2.2) * H * .004)) for x in range(0, W + 1, max(8, W // 120))] + [(W, H)]
                cv2.fillPoly(layer, [np.array(pts, np.int32)], (90, 60, 30), cv2.LINE_AA)
                cv2.addWeighted(layer, .55 if kind != 'top' else min(.5, .2 + level * 2), frame, .45 if kind != 'top' else 1 - min(.5, .2 + level * 2), 0, frame)
                cv2.polylines(frame, [np.array(pts[1:-1], np.int32)], False, (200, 170, 130), max(1, int(H * .003)), cv2.LINE_AA)
        if shot.get('weather') and kind not in ('card', 'title', 'insert'):
            weather(np, cv2, frame, shot['weather'], t, W, H, seed + 5)
        if shot.get('sign') and kind not in ('card', 'title'):
            draw_sign(np, cv2, frame, shot['sign'], kind, W, H)
        if shot.get('fx') and kind not in ('card', 'title') and not shot.get('controlled'):
            effect(np, cv2, frame, shot['fx'], local, W, H, at=hand[:2] if hand else None, facing=hand[2] if hand else 1, seed=seed + shot_index)
        glows = (shot.get('crowd') or {}).pop('_glow', None)
        if glows:
            halo = np.zeros_like(frame)
            for gx, gy_, gr in glows:
                cv2.circle(halo, (int(gx), int(gy_ - gr)), int(gr * 2.6), (120, 170, 190), -1, cv2.LINE_AA)
            halo = cv2.GaussianBlur(halo, (0, 0), max(2., glows[0][2]))
            frame[:] = np.clip(frame.astype(np.int16) + halo, 0, 255).astype(np.uint8)
            for gx, gy_, gr in glows:
                cv2.circle(frame, (int(gx), int(gy_ - gr)), int(gr), (238, 252, 255), -1, cv2.LINE_AA)
        if shelf_focus:
            z = 1 + (shelf_focus[2] - 1) * ease((u - .35) / .45)
            cw, ch = max(2, round(W / z)), max(2, round(H / z))
            x0 = max(0, min(W - cw, round(shelf_focus[0] - cw / 2)))
            y0 = max(0, min(H - ch, round(shelf_focus[1] - ch / 2)))
            frame = cv2.resize(frame[y0:y0 + ch, x0:x0 + cw], (W, H))
        elif lens is not None and not shot.get('controlled') and kind not in ('card', 'title'):
            frame = lens.apply(frame, bg_layer, cam_plan[shot_index], local, length, ground_row)
        # the corner counter
        crowd_total = (shot.get('crowd') or {}).get('total')
        if crowd_total and crowd_total > shot['crowd'].get('count', 0):
            label = text_image(str(crowd_total) + ' PEOPLE', 'label', H * .035,
                               fill=(245, 245, 245), stroke=2, max_width=W * .35)
            paste(frame, label, W - label.shape[1] - W * .025, H * .035)
        hud = str(shot.get('hud') or '').upper()[:24]
        clock = str(shot.get('clock') or '').upper()[:10]
        if (hud or clock) and kind not in ('title',) and request.get('hud_style', 'tag') == 'tag':
            key = ('tag', hud, clock, str(shot.get('hud_note') or ''))
            if key not in hud_cache:
                hud_cache[key] = hud_tag(np, cv2, hud, clock, str(shot.get('hud_note') or ''), (H if W >= H else W * .75) * 1.55)   # the references' tag is ~28 % of the width
            paste(frame, hud_cache[key], W * .02, H * .028 if W >= H else H * .045)
            hud = clock = ''
        if hud and kind not in ('title',):
            if hud not in hud_cache:
                img = text_image(hud, 'label', H * .048 if W >= H else W * .06, fill=(40, 40, 40))
                pad = int(img.shape[0] * .45)
                box = np.zeros((img.shape[0] + pad * 2, img.shape[1] + pad * 2, 4), np.uint8)
                box[..., :3] = (236, 244, 248)
                box[..., 3] = 235
                cv2.rectangle(box, (0, 0), (box.shape[1] - 1, box.shape[0] - 1), (60, 60, 60, 255), max(2, pad // 4))
                paste(box, img, pad, pad)
                hud_cache[hud] = box
            paste(frame, hud_cache[hud], W * .025, H * .035 if W >= H else H * .05)
        if clock and kind not in ('title',):
            # 28 Nov: the references show the time of day beside the day ("DAY 0 | 3:40 PM")
            key = 'clock:' + clock
            if key not in hud_cache:
                img = text_image(clock, 'label', H * .048 if W >= H else W * .06, fill=(245, 245, 245))
                pad = int(img.shape[0] * .45)
                box = np.zeros((img.shape[0] + pad * 2, img.shape[1] + pad * 2, 4), np.uint8)
                box[..., :3] = (52, 48, 44)
                box[..., 3] = 235
                cv2.rectangle(box, (0, 0), (box.shape[1] - 1, box.shape[0] - 1), (236, 244, 248, 255), max(2, pad // 4))
                paste(box, img, pad, pad)
                hud_cache[key] = box
            left = W * .025 + (hud_cache[hud].shape[1] + W * .008 if hud and hud in hud_cache else 0)
            paste(frame, hud_cache[key], left, H * .035 if W >= H else H * .05)
        # one word of caption at a time
        if request.get('caption', True):
            while word_index < len(words) - 1 and words[word_index]['e'] < t:
                word_index += 1
            w = words[word_index] if words else None
            if w and w['s'] - .02 <= t <= w['e'] + .12 and kind not in ('title',):
                text = w['w'].upper()
                if text not in word_cache:
                    word_cache[text] = caption_word(np, cv2, text, caption_size * 1.05, W * .9)
                img = word_cache[text]
                y = caption_y if kind not in ('card',) else H * .88
                paste(frame, img, (W - img.shape[1]) / 2, y - img.shape[0] / 2)
        frame = cv2.multiply(frame, vignette, scale=1 / 255.)
        # one still grain: a changing one looked the same and tripled the file size (16 Nov trial: 18 Mbit/s)
        frame = cv2.add(frame, grains[0])
        frame = cv2.subtract(frame, grains[1])
        encoder.stdin.write(frame.tobytes())
        if progress and frame_no % 60 == 0:
            progress.write_text(json.dumps(dict(frame=frame_no, total=total)))
    encoder.stdin.close()
    if encoder.wait() != 0:
        raise ValueError('a videó kódolása nem sikerült')
    for i, rec in beat_records.items():
        rec['limit_px'] = float(rec['limit_px'])
        rec['passed'] = bool(rec['contact_samples'] > 0 and rec['max_error_px'] <= rec['limit_px'])
        rec['state_verified'] = rec['passed']
        scene_records[f'beat:{i}'] = rec
    # the controlled scenes decide; a beat record is evidence for its own shot only (the studio reads it per hands-on shot)
    evidence = dict(renderer=scene_production.VERSION, scenes=scene_records,
                    passed=all(x['passed'] for k, x in scene_records.items() if not str(k).startswith('beat:')))
    # feet must rest on what carries them and a planted foot must not slide: body heights, per actor and shot
    evidence['physics'] = [dict({k: v for k, v in r.items() if k not in ('prev', 'planted')}, slide_per_s=round(r['slide'] / max(1, r['planted']) * fps, 3))
                           for r in physics.values() if r['max_gap'] > .02 or r['planted']]
    if request.get('quality_output'):
        Path(request['quality_output']).write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
    if not evidence['passed']:
        raise ValueError('A vezérelt művelet kontakt- vagy állapotellenőrzése nem sikerült.')
    return dict(output=str(output), frames=total, seconds=round(total / fps, 2), controlled=evidence)


def thumbnail(request):
    """The channel's fixed thumbnail grid (channel plan, 23 Nov): Kip's big face on the left 40 %, the trouble in its place
    on the right 60 %, at most three words in a mustard box. 1280x720 JPEG."""
    import numpy as np
    import cv2
    W, H = 1280, 720
    plates = Plates(cv2, np, request.get('plates'), W, H)
    place = request.get('place') or next(iter((request.get('plates') or {}).keys()), 'place')
    frame = plates.get(place).copy()
    frame = cv2.convertScaleAbs(frame, alpha=1.08, beta=4)
    # the left side darkens towards the face so the head stands out
    ramp = np.clip(np.linspace(1.25, 0., W) , 0, 1).astype(np.float32)[None, :, None] * .55
    frame = (frame * (1 - ramp) + np.array((40, 52, 64), np.float32) * ramp).astype(np.uint8)
    cv = rig.Canvas(cv2, frame)
    d = (request.get('designs') or {}).get('main') or rig.MAIN
    size = H * 1.55
    p = rig.pose('idle', .3, 1.)
    p.update(tilt=-8., fs=40., fe=150., bs=-20., be=10.)
    rig.draw_figure(cv, d, p, W * .2, H * 1.68, size, 1, request.get('expression') or 'surprised', t=.3, shadow=False)
    if request.get('prop') and request['prop'] != 'none':
        rig.draw_floor_prop(cv, request['prop'], W * .72, H * .92, H * .9, -1, 0., request.get('variant'))
    words = ' '.join(str(request.get('words') or '').upper().split()[:3])
    if words:
        img = text_image(words, 'title', H * .16, fill=(30, 30, 30), max_width=W * .5)
        pad = int(H * .03)
        box = np.zeros((img.shape[0] + pad * 2, img.shape[1] + pad * 3, 4), np.uint8)
        box[..., :3] = (43, 164, 227)          # mustard #E3A42B in BGR
        box[..., 3] = 255
        cv2.rectangle(box, (0, 0), (box.shape[1] - 1, box.shape[0] - 1), (30, 30, 30, 255), max(4, pad // 3))
        paste(box, img, pad * 1.5, pad)
        paste(frame, box, W * .95 - box.shape[1], H * .08)
    out = Path(request['output'])
    cv2.imwrite(str(out), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return dict(output=str(out))


def still(request):
    """One frame of a shot as PNG: the settings page and the tests look at it."""
    import numpy as np
    import cv2
    req = dict(request)
    out = Path(req['output'])
    req['output'] = str(out.with_suffix('.mp4'))
    render(req)
    cap = cv2.VideoCapture(req['output'])
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(req.get('frame', 15)))
    ok, frame = cap.read()
    cap.release()
    Path(req['output']).unlink(missing_ok=True)
    if ok:
        cv2.imwrite(str(out), frame)
    return dict(output=str(out))


if __name__ == '__main__':
    if sys.argv[1] == 'sheet':
        spec = json.loads(Path(sys.argv[2]).read_text())
        print(json.dumps(dict(output=rig.sheet(spec['output'], spec['designs']))))
    else:
        req = json.loads(Path(sys.argv[1]).read_text())
        print(json.dumps(thumbnail(req) if req.get('thumbnail') else still(req) if req.get('still') else render(req)))

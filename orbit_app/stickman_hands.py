"""Hand close-ups drawn by ORBIT itself (owner, 26 Nov: [request]).



A hands shot is an insert whose picture is drawn here frame by frame in the drawn sets' pen (stickman_ink): the hero's
sleeve and a round cartoon hand come into the frame, do the one thing the sentence says to one object, and the object
visibly changes (the match flares, the gas ring catches, the valve wheel turns, the nut tightens, the rope parts, the
level rises). Pure drawing, no image model.

plan(say, previous) -> spec or None      what a sentence's hands do (gesture, target, tool, result)
draw(bg, spec, local, length, W, H, design, seed) -> frame
beats(spec, length) -> the contact moments (sound + mark + word) for the mixer and the marks layer
"""
import math
import random
import re

import stickman_kit as kit

try:                        # the studio plans hands shots without OpenCV; only the renderer draws them
    import cv2
    import numpy as np
    from stickman_ink import INK, Ink
except ImportError:         # pragma: no cover
    cv2 = np = Ink = None
    INK = kit.INK


def C(h):
    return kit.hexbgr(h) if isinstance(h, str) else tuple(h)


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mix(a, b, k):
    return tuple(int(a[i] * (1 - k) + b[i] * k) for i in range(3))


def ease(u):
    u = max(0., min(1., u))
    return u * u * (3 - 2 * u)


def seg(u, a, b):
    """0..1 while u runs from a to b."""
    return max(0., min(1., (u - a) / max(1e-6, b - a)))


P = {k: C(v) for k, v in kit.PAL.items()}
GAS = (235, 140, 60)            # BGR: a blue gas flame
GAS_IN = (255, 220, 170)


# ------------------------------------------------------------------ the hand

def hand(ink, at, ang, U, pose, design, holding=None):
    """The hero's forearm in his sleeve coming in along `ang` (radians, wrist -> fingers) and a round cartoon hand at
    `at`. pose: open, grip, point, pinch, flat. Returns the finger tip."""
    top = C((design or {}).get('top_colour') or '#E3A42B')
    cuff = C((design or {}).get('second_colour') or '#F2F2F2')
    skin = C((design or {}).get('skin') or '#FFFFFF')
    lw = max(2., U * .006)
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    r = U * .066
    wrist = (at[0] - dx * r * 1.05, at[1] - dy * r * 1.05)
    far = (at[0] - dx * U * 1.7, at[1] - dy * U * 1.7)
    w = U * .06
    ink.poly([(far[0] + nx * w * 1.1, far[1] + ny * w * 1.1), (wrist[0] + nx * w, wrist[1] + ny * w),
              (wrist[0] - nx * w, wrist[1] - ny * w), (far[0] - nx * w * 1.1, far[1] - ny * w * 1.1)], top, INK, lw)
    c0 = (wrist[0] - dx * U * .035, wrist[1] - dy * U * .035)
    ink.poly([(c0[0] + nx * w * 1.02, c0[1] + ny * w * 1.02), (wrist[0] + nx * w * .98, wrist[1] + ny * w * .98),
              (wrist[0] - nx * w * .98, wrist[1] - ny * w * .98), (c0[0] - nx * w * 1.02, c0[1] - ny * w * 1.02)], cuff, INK, lw * .8)

    def finger(base, a, length, thick):
        tip = (base[0] + math.cos(a) * length, base[1] + math.sin(a) * length)
        ink.line(base, tip, INK, thick + lw * 2.2)
        ink.line(base, tip, skin, thick)
        return tip
    tip = (at[0] + dx * r, at[1] + dy * r)
    ft = r * .42
    if pose == 'open':
        for k, spread in enumerate((-.55, -.18, .18, .5)):
            b = (at[0] + dx * r * .55 + nx * r * spread * .9, at[1] + dy * r * .55 + ny * r * spread * .9)
            t = finger(b, ang + spread * .5, r * (.95 if k in (1, 2) else .8), ft)
            if k == 1:
                tip = t
        finger((at[0] - nx * r * .6, at[1] - ny * r * .6), ang - 1.1, r * .75, ft)
    elif pose == 'point':
        tip = finger((at[0] + dx * r * .5 + nx * r * .3, at[1] + dy * r * .5 + ny * r * .3), ang, r * 1.35, ft)
    elif pose == 'pinch':
        tip = (at[0] + dx * r * 1.45, at[1] + dy * r * 1.45)
        finger((at[0] + dx * r * .4 + nx * r * .35, at[1] + dy * r * .4 + ny * r * .35), math.atan2(tip[1] - at[1] - ny * r * .35, tip[0] - at[0] - nx * r * .35), r * 1.05, ft)
        finger((at[0] - nx * r * .55, at[1] - ny * r * .55), math.atan2(tip[1] - at[1] + ny * r * .55, tip[0] - at[0] + nx * r * .55), r * 1.05, ft)
    elif pose == 'flat':
        tip = finger((at[0] + dx * r * .3, at[1] + dy * r * .3), ang, r * 1.1, r * 1.1)
    ink.ellipse(at, (r, r * .9), math.degrees(ang), skin, -1)
    ink.ellipse(at, (r, r * .9), math.degrees(ang), INK, lw)
    if pose == 'grip':
        # curled fingers: three knuckle bumps on the far side, the thumb across the front
        for k in (-.5, 0, .5):
            b = (at[0] + dx * r * .75 + nx * r * k, at[1] + dy * r * .75 + ny * r * k)
            ink.ellipse(b, (r * .3, r * .26), math.degrees(ang), skin, -1)
            ink.ellipse(b, (r * .3, r * .26), math.degrees(ang), INK, lw * .8)
        ink.line((at[0] - nx * r * .55, at[1] - ny * r * .55), (at[0] + dx * r * .55 - nx * r * .05, at[1] + dy * r * .55 - ny * r * .05), INK, lw * 1.2)
    return tip


def arm_in(u, a, b, start, target):
    """The hand's position coming in from off-frame `start` to `target` between u=a and u=b."""
    k = ease(seg(u, a, b))
    return (start[0] + (target[0] - start[0]) * k, start[1] + (target[1] - start[1]) * k)


def arm_out(u, a, b, at, start):
    k = ease(seg(u, a, b))
    return (at[0] + (start[0] - at[0]) * k, at[1] + (start[1] - at[1]) * k)


def angle(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


# ------------------------------------------------------------------ fire, liquid, small things

def flame(ink, frame, base, size, t, colour='fire', seed=0, glow=True):
    """A flickering flame standing on `base` (size = its height in px)."""
    if size < 2:
        return
    r = random.Random(seed)
    fl = [math.sin(t * (9 + k * 2.3) + r.random() * 6) for k in range(4)]
    h = size * (1 + .08 * fl[0])
    w = size * .42 * (1 + .06 * fl[1])
    x, y = base
    if glow:
        halo = np.zeros(frame.shape[:2], np.float32)
        rad = min(h * 1.6, frame.shape[0] * .22)
        cv2.circle(halo, (int(x), int(y - h * .4)), int(rad), 1., -1)
        halo = cv2.GaussianBlur(halo, (0, 0), rad * .45)[..., None] * .7
        tint = np.array((60, 170, 255) if colour == 'fire' else (255, 190, 120), np.float32)
        frame[:] = np.clip(frame * (1 + .22 * halo) + tint * .35 * halo, 0, 255).astype(np.uint8)
    outer = (40, 120, 236) if colour == 'fire' else GAS
    inner = (70, 200, 252) if colour == 'fire' else GAS_IN
    tipx = x + w * .25 * fl[2]
    pts = [(x - w, y), (x - w * .8, y - h * .45), (x - w * .3 + w * .15 * fl[3], y - h * .7), (tipx, y - h), (x + w * .45, y - h * .62),
           (x + w * .85, y - h * .35), (x + w, y)]
    ink.poly(pts, outer, INK, max(1., size * .035))
    ink.poly([(x - w * .5, y), (x - w * .3, y - h * .4), (tipx * .5 + x * .5, y - h * .62), (x + w * .4, y - h * .3), (x + w * .5, y)], inner, None)


def gas_ring(ink, frame, c, rx, on, t):
    """A gas burner's ring of small blue flames (on 0..1)."""
    if on <= .02:
        return
    n = 11
    for k in range(n):
        a = math.pi + math.pi * k / (n - 1)
        x = c[0] + math.cos(a) * rx
        y = c[1] + math.sin(a) * rx * .28
        flame(ink, frame, (x, y), rx * .32 * on * (1 + .15 * math.sin(t * 13 + k)), t + k, 'gas', seed=k, glow=(k == n // 2))


def stream(ink, a, b, width, colour, u):
    """A falling stream of liquid from a to b, bowed by gravity."""
    pts = []
    for i in range(13):
        q = i / 12
        x = a[0] + (b[0] - a[0]) * q
        y = a[1] + (b[1] - a[1]) * q * q
        pts.append((x + math.sin(u * 40 + q * 9) * width * .08, y))
    ink.polyline(pts, colour, width)


def spray(frame, a, ang, length, spread, colour, u, seed, density=70):
    r = random.Random(seed)
    for k in range(density):
        q = (k / density + u * 2.3) % 1
        sp = r.uniform(-spread, spread) * q
        x = a[0] + math.cos(ang + sp) * length * q
        y = a[1] + math.sin(ang + sp) * length * q
        cv2.circle(frame, (int(x), int(y)), max(1, int(2 + 7 * q)), colour, -1, cv2.LINE_AA)


def puff(frame, c, size, age, colour=(225, 225, 225)):
    """A small smoke puff that grows and fades."""
    if age < 0 or age > 1:
        return
    over = frame.copy()
    for k in range(4):
        a = k * 1.7
        cv2.circle(over, (int(c[0] + math.cos(a) * size * age), int(c[1] - size * age * 1.4 + math.sin(a) * size * .3 * age)), int(size * (.35 + .5 * age)), colour, -1, cv2.LINE_AA)
    cv2.addWeighted(over, .55 * (1 - age), frame, 1 - .55 * (1 - age), 0, frame)


def sparks(frame, c, size, age, seed):
    if age < 0 or age > .5:
        return
    r = random.Random(seed)
    for _ in range(9):
        a = r.uniform(0, 6.28)
        d = size * (.3 + age * 2.2) * r.uniform(.6, 1.2)
        cv2.line(frame, (int(c[0] + math.cos(a) * d * .6), int(c[1] + math.sin(a) * d * .6)), (int(c[0] + math.cos(a) * d), int(c[1] + math.sin(a) * d)),
                 (90, 220, 255), max(1, int(size * .04)), cv2.LINE_AA)


def glow_on(frame, c, rad, k, tint=(150, 230, 255)):
    if k <= 0:
        return
    halo = np.zeros(frame.shape[:2], np.float32)
    cv2.circle(halo, (int(c[0]), int(c[1])), int(rad), 1., -1)
    halo = cv2.GaussianBlur(halo, (0, 0), rad * .6)[..., None] * k
    frame[:] = np.clip(frame * (1 + .25 * halo) + np.array(tint, np.float32) * .3 * halo, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ the objects, close up

def surface(ink, W, H, y, colour):
    """A table top or a shelf the thing stands on."""
    ink.poly([(-10, y), (W + 10, y - H * .01), (W + 10, H + 10), (-10, H + 10)], colour, INK, max(2, H * .004))
    ink.line((-10, y + H * .035), (W + 10, y + H * .03), shade(colour, .8), H * .006)


def matchbox(ink, c, U):
    w, h = U * .2, U * .08
    ink.box(c[0] - w / 2, c[1] - h / 2, c[0] + w / 2, c[1] + h / 2, P['yellow'], U * .005)
    ink.box(c[0] - w / 2, c[1] + h * .25, c[0] + w / 2, c[1] + h / 2, P['brown'], U * .004)
    ink.text('MATCHES', (c[0], c[1] - h * .08), h * .35, INK)


def match(ink, frame, head, ang, U, lit, t):
    """A match held by its end; the head at `head`."""
    L = U * .2
    tail = (head[0] - math.cos(ang) * L, head[1] - math.sin(ang) * L)
    ink.line(tail, head, P['light_wood'], U * .016)
    ink.circle(head, U * .014, P['red'])
    if lit > 0:
        flame(ink, frame, (head[0] + math.cos(ang) * U * .01, head[1] - U * .005), U * .07 * lit, t, 'fire', seed=3)
    return tail


def lighter(ink, frame, top, U, lit, t):
    w, h = U * .07, U * .17
    ink.box(top[0] - w / 2, top[1], top[0] + w / 2, top[1] + h, P['red'], U * .005)
    ink.box(top[0] - w / 2, top[1] - U * .03, top[0] + w / 2, top[1], P['chrome'], U * .004)
    if lit > 0:
        flame(ink, frame, (top[0], top[1] - U * .03), U * .08 * lit, t, 'fire', seed=4)
    return (top[0], top[1] + h * .55)


def burner(ink, c, U, metal=None):
    """A stove top seen from the front-above: the grate, the burner ring."""
    rx = U * .2
    ink.ellipse((c[0], c[1] + U * .02), (rx * 1.5, rx * .5), 0, P['dark_grey'], -1)
    ink.ellipse((c[0], c[1]), (rx, rx * .3), 0, metal or P['black'], -1)
    ink.ellipse((c[0], c[1]), (rx, rx * .3), 0, INK, U * .005)
    ink.ellipse((c[0], c[1] - U * .004), (rx * .55, rx * .16), 0, P['metal'], -1)
    for k in (-1, 1):
        ink.line((c[0] + k * rx * 1.4, c[1] - rx * .05), (c[0] + k * rx * .3, c[1] - rx * .05), P['black'], U * .014)
    return (c[0], c[1] - rx * .1), rx * .8


def candle(ink, c, U):
    w, h = U * .09, U * .32
    ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1], P['cream'], U * .005)
    ink.ellipse((c[0], c[1] + U * .01), (w * 1.4, w * .35), 0, P['brass'], -1)
    ink.line((c[0], c[1] - h), (c[0], c[1] - h - U * .03), INK, U * .006)
    return (c[0], c[1] - h - U * .025)


def campfire(ink, c, U):
    for k, (a, b) in enumerate(((-.25, .2), (.25, -.2), (-.3, -.05))):
        ink.line((c[0] - U * .22, c[1] + U * a * .1), (c[0] + U * .22, c[1] + U * b * .1), P['bark'], U * .05)
    for k in range(7):
        a = k / 7 * 6.28
        ink.circle((c[0] + math.cos(a) * U * .3, c[1] + U * .05 + math.sin(a) * U * .05), U * .035, P['rock'])
    return (c[0], c[1] - U * .02)


def lantern(ink, c, U):
    w, h = U * .16, U * .26
    ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1], P['glass'], U * .005)
    ink.box(c[0] - w * .6, c[1] - h - U * .03, c[0] + w * .6, c[1] - h, P['red'], U * .005)
    ink.box(c[0] - w * .6, c[1], c[0] + w * .6, c[1] + U * .03, P['red'], U * .005)
    ink.ellipse((c[0], c[1] - h - U * .07), (w * .35, U * .04), 0, INK, U * .006, 180, 360)
    ink.line((c[0], c[1] - h * .3), (c[0], c[1] - h * .45), INK, U * .005)
    return (c[0], c[1] - h * .45)


def fireplace(ink, c, U):
    w, h = U * .62, U * .42
    ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1] + U * .04, P['brick'], U * .006)
    ink.box(c[0] - w * .34, c[1] - h * .7, c[0] + w * .34, c[1] + U * .04, P['black'], U * .005)
    ink.line((c[0] - w * .25, c[1]), (c[0] + w * .25, c[1] - U * .03), P['bark'], U * .04)
    ink.line((c[0] - w * .25, c[1] - U * .03), (c[0] + w * .25, c[1]), P['bark'], U * .04)
    return (c[0], c[1] - U * .02)


def valve(ink, c, U, rot, colour=None):
    """A round valve wheel on a pipe; rot in degrees."""
    R = U * .17
    ink.box(c[0] - U * .6, c[1] - U * .05, c[0] + U * .6, c[1] + U * .05, P['steel'], U * .005)
    ink.box(c[0] - U * .04, c[1] - U * .05, c[0] + U * .04, c[1] - R * .2, P['metal'], U * .004)
    col = colour or P['red']
    ink.circle(c, R, col, U * .03)
    for k in range(5):
        a = math.radians(rot + k * 72)
        ink.line(c, (c[0] + math.cos(a) * R, c[1] + math.sin(a) * R), col, U * .018)
    ink.circle(c, U * .03, P['metal'])
    return R


def knob(ink, c, U, rot, plate=True):
    """A stove or radio knob with a pointer and marks; rot in degrees (0 = up)."""
    R = U * .1
    if plate:
        for k in range(5):
            a = math.radians(-90 - 60 + k * 50)
            ink.line((c[0] + math.cos(a) * R * 1.3, c[1] + math.sin(a) * R * 1.3), (c[0] + math.cos(a) * R * 1.5, c[1] + math.sin(a) * R * 1.5), INK, U * .006)
    ink.circle(c, R, P['black'])
    ink.circle(c, R, INK, U * .006)
    a = math.radians(rot - 90)
    ink.line(c, (c[0] + math.cos(a) * R * .85, c[1] + math.sin(a) * R * .85), P['white'], U * .016)
    return R


def tap(ink, c, U, rot):
    ink.box(c[0] - U * .05, c[1] - U * .02, c[0] + U * .05, c[1] + U * .2, P['chrome'], U * .005)
    ink.box(c[0] + U * .05, c[1] + U * .12, c[0] + U * .2, c[1] + U * .17, P['chrome'], U * .005)
    a = math.radians(rot)
    for s in (-1, 1):
        ink.line(c, (c[0] + math.cos(a) * U * .1 * s, c[1] - U * .03 + math.sin(a) * U * .02 * s), P['chrome'], U * .022)
    ink.circle(c, U * .03, P['red' if rot < 45 else 'blue'])
    return (c[0] + U * .19, c[1] + U * .17)


def nut_pipe(ink, c, U, rot, gap=0.):
    """A pipe joint with a hex nut; gap pulls the right-hand pipe away (a hose comes free)."""
    ink.box(c[0] - U * .7, c[1] - U * .045, c[0] - U * .05, c[1] + U * .045, P['steel'], U * .005)
    ink.box(c[0] + U * .05 + gap, c[1] - U * .04, c[0] + U * .7 + gap, c[1] + U * .04, P['black'], U * .005)
    R = U * .085
    pts = [(c[0] + math.cos(math.radians(rot + k * 60)) * R * .55, c[1] + math.sin(math.radians(rot + k * 60)) * R) for k in range(6)]
    ink.poly(pts, P['brass'], INK, U * .005)
    return R


def wrench(ink, c, U, ang):
    """An open-end wrench whose jaw is on `c`, the handle pointing along `ang`."""
    dx, dy = math.cos(ang), math.sin(ang)
    end = (c[0] + dx * U * .42, c[1] + dy * U * .42)
    ink.line(c, end, P['steel'], U * .045)
    ink.circle(c, U * .07, P['steel'])
    ink.circle((c[0] - dx * U * .03, c[1] - dy * U * .03), U * .04, mix(P['steel'], (40, 40, 40), .5))
    return (c[0] + dx * U * .3, c[1] + dy * U * .3)


def button(ink, c, U, pressed, lit, colour=None):
    ink.box(c[0] - U * .16, c[1] - U * .16, c[0] + U * .16, c[1] + U * .16, P['light_grey'], U * .006)
    col = colour or P['red']
    d = U * .02 * pressed
    ink.circle((c[0], c[1] + d), U * .085, shade(col, 1 - .25 * pressed))
    ink.circle((c[0], c[1] + d), U * .085, INK, U * .006)
    led = (c[0] + U * .12, c[1] - U * .12)
    ink.circle(led, U * .02, (90, 230, 120) if lit else (60, 70, 60))
    return led


def switch(ink, c, U, up):
    ink.box(c[0] - U * .1, c[1] - U * .15, c[0] + U * .1, c[1] + U * .15, P['white'], U * .006)
    y = c[1] - U * .06 if up else c[1] + U * .06
    ink.box(c[0] - U * .035, y - U * .05, c[0] + U * .035, y + U * .05, P['light_grey'], U * .005)
    return (c[0], y)


def lever(ink, c, U, a_deg):
    ink.box(c[0] - U * .12, c[1], c[0] + U * .12, c[1] + U * .1, P['metal'], U * .006)
    a = math.radians(a_deg - 90)
    top = (c[0] + math.cos(a) * U * .38, c[1] + math.sin(a) * U * .38)
    ink.line(c, top, P['steel'], U * .03)
    ink.circle(top, U * .045, P['red'])
    return top


def socket(ink, c, U, lit):
    ink.box(c[0] - U * .12, c[1] - U * .12, c[0] + U * .12, c[1] + U * .12, P['white'], U * .006)
    for s in (-1, 1):
        ink.circle((c[0] + s * U * .035, c[1]), U * .015, INK)
    ink.circle((c[0] + U * .09, c[1] - U * .09), U * .012, (90, 230, 120) if lit else (60, 60, 60))


def plug(ink, at, U, ang):
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    w = U * .06
    tip = (at[0] + dx * U * .07, at[1] + dy * U * .07)
    ink.poly([(at[0] + nx * w, at[1] + ny * w), (tip[0] + nx * w, tip[1] + ny * w), (tip[0] - nx * w, tip[1] - ny * w), (at[0] - nx * w, at[1] - ny * w)], P['white'], INK, U * .005)
    for s in (-1, 1):
        ink.line((tip[0] + nx * s * U * .035, tip[1] + ny * s * U * .035), (tip[0] + dx * U * .04 + nx * s * U * .035, tip[1] + dy * U * .04 + ny * s * U * .035), P['chrome'], U * .012)
    ink.line(at, (at[0] - dx * U, at[1] - dy * U), INK, U * .014)


def rope(ink, a, b, U, colour=None, sag=0.):
    pts = []
    for i in range(15):
        q = i / 14
        pts.append((a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q + math.sin(q * math.pi) * sag))
    ink.polyline(pts, INK, U * .045)
    ink.polyline(pts, colour or P['beige'], U * .032)
    for i in range(1, 14, 2):
        x, y = pts[i]
        ink.line((x - U * .01, y - U * .012), (x + U * .01, y + U * .012), shade(colour or P['beige'], .7), U * .006)


def knife(ink, at, U, ang):
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    hilt = (at[0] - dx * U * .14, at[1] - dy * U * .14)
    ink.line(hilt, at, P['dark_wood'], U * .04)
    tip = (at[0] + dx * U * .32, at[1] + dy * U * .32)
    ink.poly([at, tip, (at[0] + nx * U * .05, at[1] + ny * U * .05)], P['chrome'], INK, U * .005)
    return tip


def scissors(ink, c, U, open_k):
    for s in (-1, 1):
        a = math.radians(180 + s * 18 * open_k)
        tip = (c[0] + math.cos(a) * U * .25, c[1] + math.sin(a) * U * .25)
        ink.line(c, tip, P['chrome'], U * .022)
        ring = (c[0] - math.cos(a) * U * .12, c[1] - math.sin(a) * U * .12 + s * U * .02)
        ink.circle(ring, U * .04, P['red'], U * .016)
    ink.circle(c, U * .012, INK)


def onion(ink, c, U, cut_k, slices):
    R = U * .14
    ink.ellipse(c, (R, R * .9), 0, (190, 205, 225), -1)
    ink.ellipse(c, (R, R * .9), 0, INK, U * .005)
    ink.line((c[0], c[1] - R * .9), (c[0] + U * .02, c[1] - R * 1.2), P['leaf'], U * .01)
    for k in range(slices):
        x = c[0] + R * 1.3 + k * U * .055
        ink.ellipse((x, c[1] + R * .4), (U * .018, R * .5), 0, (215, 225, 240), -1)
        ink.ellipse((x, c[1] + R * .4), (U * .018, R * .5), 0, INK, U * .004)


def board(ink, c, U, colour=None):
    ink.poly([(c[0] - U * .55, c[1]), (c[0] + U * .55, c[1]), (c[0] + U * .6, c[1] + U * .09), (c[0] - U * .6, c[1] + U * .09)], colour or P['light_wood'], INK, U * .005)


def crack(ink, c, U, colour=INK):
    pts = [(c[0] - U * .3, c[1] - U * .1), (c[0] - U * .15, c[1] - U * .02), (c[0] - U * .05, c[1] - U * .09), (c[0] + U * .08, c[1] + U * .03), (c[0] + U * .3, c[1] + U * .06)]
    ink.polyline(pts, colour, U * .008)
    ink.line(pts[2], (pts[2][0] + U * .03, pts[2][1] - U * .1), colour, U * .006)
    return pts


def pane(ink, c, U, W, H):
    ink.box(c[0] - U * .55, c[1] - U * .42, c[0] + U * .55, c[1] + U * .42, P['glass'], U * .012)
    ink.line((c[0] - U * .35, c[1] - U * .3), (c[0] - U * .2, c[1] - U * .36), (240, 240, 240), U * .01)


def tape_strip(ink, a, b, U, colour=None):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L * U * .045, dx / L * U * .045
    ink.poly([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)], colour or (150, 160, 165), INK, U * .004)


def tape_roll(ink, c, U, colour=None):
    ink.circle(c, U * .08, colour or (150, 160, 165))
    ink.circle(c, U * .08, INK, U * .005)
    ink.circle(c, U * .04, P['paper'])
    ink.circle(c, U * .04, INK, U * .004)


def hammer(ink, grip, U, ang):
    dx, dy = math.cos(ang), math.sin(ang)
    head = (grip[0] + dx * U * .3, grip[1] + dy * U * .3)
    ink.line(grip, head, P['wood'], U * .035)
    nx, ny = -dy, dx
    a, b = (head[0] + nx * U * .09, head[1] + ny * U * .09), (head[0] - nx * U * .07, head[1] - ny * U * .07)
    ink.line(a, b, P['metal'], U * .07)
    return a


def nail(ink, top, U, depth):
    L = U * .2 * (1 - depth)
    ink.line(top, (top[0], top[1] + L), P['steel'], U * .016)
    ink.line((top[0] - U * .025, top[1]), (top[0] + U * .025, top[1]), P['steel'], U * .018)


def screwdriver(ink, tip, U, turn):
    h = (tip[0] + U * .32, tip[1] - U * .1)
    ink.line(tip, ((tip[0] + h[0]) / 2, (tip[1] + h[1]) / 2), P['steel'], U * .02)
    ink.line(((tip[0] + h[0]) / 2, (tip[1] + h[1]) / 2), h, P['yellow'], U * .06)
    for k in range(3):
        q = .6 + .12 * k + .04 * math.sin(turn)
        p = (tip[0] + (h[0] - tip[0]) * q, tip[1] + (h[1] - tip[1]) * q)
        ink.line((p[0] - U * .01, p[1] - U * .025), (p[0] + U * .01, p[1] + U * .025), shade(P['yellow'], .7), U * .006)
    return ((tip[0] + h[0] * 3) / 4, (tip[1] + h[1] * 3) / 4)


def paper(ink, c, U, lines):
    ink.poly([(c[0] - U * .32, c[1] - U * .25), (c[0] + U * .32, c[1] - U * .27), (c[0] + U * .34, c[1] + U * .25), (c[0] - U * .3, c[1] + U * .27)], P['paper'], INK, U * .005)
    return [(c[0] - U * .24, c[1] - U * .16 + k * U * .08) for k in range(lines)]


def pen(ink, tip, U):
    end = (tip[0] + U * .2, tip[1] - U * .2)
    ink.line(tip, end, P['blue'], U * .028)
    ink.line(tip, (tip[0] + U * .02, tip[1] - U * .02), INK, U * .012)
    return ((tip[0] + end[0]) / 2, (tip[1] + end[1]) / 2)


def keypad(ink, c, U, lit_key, typed):
    ink.box(c[0] - U * .22, c[1] - U * .34, c[0] + U * .22, c[1] + U * .3, P['dark_grey'], U * .006)
    ink.box(c[0] - U * .18, c[1] - U * .3, c[0] + U * .18, c[1] - U * .18, P['screen'], U * .004)
    if typed:
        ink.text(typed, (c[0], c[1] - U * .24), U * .07, (127, 220, 160))
    keys = {}
    for k in range(12):
        x = c[0] - U * .12 + (k % 3) * U * .12
        y = c[1] - U * .09 + (k // 3) * U * .1
        ink.box(x - U * .045, y - U * .035, x + U * .045, y + U * .035, P['chrome'] if k != lit_key else (130, 230, 160), U * .004)
        keys[k] = (x, y)
    return keys


def bolt_lock(ink, c, U, k):
    ink.box(c[0] - U * .4, c[1] - U * .5, c[0] + U * .05, c[1] + U * .5, P['wood'], U * .006)
    ink.box(c[0] + U * .07, c[1] - U * .5, c[0] + U * .5, c[1] + U * .5, P['dark_wood'], U * .006)
    ink.box(c[0] - U * .3, c[1] - U * .06, c[0] - U * .05, c[1] + U * .06, P['steel'], U * .005)
    ink.box(c[0] + U * .12, c[1] - U * .07, c[0] + U * .24, c[1] + U * .07, P['steel'], U * .005)
    x = c[0] - U * .25 + U * .38 * k
    ink.box(x - U * .12, c[1] - U * .03, x + U * .12, c[1] + U * .03, P['chrome'], U * .004)
    knob_at = (x - U * .02, c[1] - U * .06)
    ink.line((x - U * .02, c[1]), knob_at, P['chrome'], U * .02)
    return knob_at


def padlock(ink, c, U, closed):
    ink.box(c[0] - U * .13, c[1], c[0] + U * .13, c[1] + U * .22, P['brass'], U * .006)
    lift = 0 if closed else U * .06
    ink.ellipse((c[0], c[1] - lift), (U * .09, U * .13), 0, P['steel'], U * .025, 180, 360)
    ink.line((c[0] - U * .09, c[1] - lift), (c[0] - U * .09, c[1] + U * .02 - lift), P['steel'], U * .025)
    if closed:
        ink.line((c[0] + U * .09, c[1]), (c[0] + U * .09, c[1] + U * .02), P['steel'], U * .025)
    ink.circle((c[0], c[1] + U * .1), U * .025, INK)


def lidded(ink, c, U, open_k, kind='box'):
    """A box, crate, cooler, chest or jar whose lid opens (open_k 0..1)."""
    if kind == 'jar':
        w, h = U * .26, U * .32
        ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1], (200, 215, 215), U * .006)
        lift, tilt = U * .2 * open_k, 25 * open_k
        lc = (c[0] + U * .15 * open_k, c[1] - h - U * .03 - lift)
        ink.poly([(lc[0] - w * .55, lc[1] - U * .03), (lc[0] + w * .55, lc[1] - U * .03 + math.sin(math.radians(tilt)) * w), (lc[0] + w * .55, lc[1] + U * .03 + math.sin(math.radians(tilt)) * w), (lc[0] - w * .55, lc[1] + U * .03)], P['red'], INK, U * .005)
        return (lc[0] + w * .3, lc[1])
    col = dict(box=P['card'], crate=P['wood'], cooler=P['blue'], chest=P['dark_wood'], toolbox=P['red']).get(kind, P['card'])
    w, h = U * .7, U * .36
    ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1], col, U * .006)
    if open_k > .05:
        ink.box(c[0] - w / 2 + U * .02, c[1] - h - U * .005, c[0] + w / 2 - U * .02, c[1] - h + U * .05, shade(col, .4), 1, None)
    a = math.radians(-100 * open_k)
    hinge = (c[0] - w / 2, c[1] - h)
    far = (hinge[0] + math.cos(a) * w, hinge[1] + math.sin(a) * w)
    t = U * .05
    ink.poly([hinge, far, (far[0] + math.sin(a) * t, far[1] - math.cos(a) * t), (hinge[0] + math.sin(a) * t, hinge[1] - math.cos(a) * t)], shade(col, 1.1), INK, U * .006)
    return far


def cloth(ink, at, U, colour, t):
    pts = [(at[0] - U * .13, at[1] - U * .06), (at[0] + U * .12, at[1] - U * .08 + math.sin(t * 6) * U * .01), (at[0] + U * .14, at[1] + U * .07), (at[0] - U * .12, at[1] + U * .08)]
    ink.poly(pts, colour, INK, U * .005)


def container(ink, at, U, kind, tilt):
    """A jug, bottle, bucket, can or kettle held at `at` (its handle), tilted by `tilt` degrees; returns the spout."""
    a = math.radians(tilt)
    def rot(x, y):
        return (at[0] + x * math.cos(a) - y * math.sin(a), at[1] + x * math.sin(a) + y * math.cos(a))
    col = dict(jug=(120, 170, 220), bottle=(200, 170, 120), bucket=P['steel'], can=P['red'], kettle=P['chrome'], gas=P['red'], watering_can=P['green']).get(kind, (120, 170, 220))
    w, h = U * (.18 if kind != 'bottle' else .12), U * (.3 if kind != 'bucket' else .24)
    body = [rot(-w, -h * .1), rot(w * .3, -h * .1), rot(w * .3, h), rot(-w, h)]
    ink.poly(body, col, INK, U * .006)
    spout = rot(-w - U * .07, -h * .05)
    ink.line(rot(-w, h * .05), spout, col, U * .04)
    return spout


def receiver(ink, c, U, kind, level, fill=(200, 150, 90)):
    """A pot, bowl, tank, bucket or glass that fills (level 0..1); returns where the stream lands."""
    w, h = U * (.32 if kind not in ('glass', 'cup') else .14), U * (.24 if kind not in ('glass', 'cup') else .22)
    col = dict(pot=P['metal'], bowl=P['white'], bucket=P['steel'], tank=P['red'], glass=P['glass'], cup=P['white'], sink=P['chrome']).get(kind, P['metal'])
    ink.poly([(c[0] - w, c[1] - h), (c[0] + w, c[1] - h), (c[0] + w * .9, c[1]), (c[0] - w * .9, c[1])], col, INK, U * .006)
    if level > 0:
        y = c[1] - h * .95 * level
        ink.poly([(c[0] - w * .95 + w * .05 * (1 - level), y), (c[0] + w * .95 - w * .05 * (1 - level), y), (c[0] + w * .88, c[1] - U * .01), (c[0] - w * .88, c[1] - U * .01)], fill, None)
    return (c[0] - w * .2, c[1] - h * max(.2, level))


def thing(ink, kind, c, U, seed):
    """Any thing of the drawn kit (or a learned drawing), large in the frame, standing on c; returns its box."""
    sp = kit.item(kind)
    if not sp:
        return None
    F = min(U * .62 / max(.05, float(sp.get('h', .5))), U * 1.1 / max(.05, float(sp.get('w', .5))))
    x0 = c[0] - float(sp.get('w', .5)) * F / 2
    try:
        return kit.draw(ink, kind, x0, c[1], F, random.Random(seed), dict(at='floor'), None)
    except Exception:
        return None


# ------------------------------------------------------------------ the gestures

START = dict(right=lambda W, H: (W * 1.15, H * 1.25), left=lambda W, H: (-W * .15, H * 1.25), bottom=lambda W, H: (W * .55, H * 1.4))


def g_ignite(ink, frame, s, u, t, W, H, U, design):
    target = s.get('target') or 'burner'
    c = (W * .44, H * .66)
    tool = s.get('tool') or 'match'
    if target in ('stove', 'burner', 'gas', 'oven', 'grill', 'hob', 'cooker'):
        point, rx = burner(ink, c, U)
    elif target == 'candle':
        point, rx = candle(ink, (c[0], H * .8), U), U * .05
    elif target in ('campfire', 'fire', 'wood', 'logs', 'bonfire'):
        point, rx = campfire(ink, c, U), U * .2
    elif target in ('lantern', 'lamp'):
        point, rx = lantern(ink, (c[0], H * .78), U), U * .05
    elif target in ('fireplace', 'stove_wood', 'heater', 'barrel'):
        point, rx = fireplace(ink, (c[0], H * .8), U), U * .2
    else:
        point, rx = burner(ink, c, U)
    caught = ease(seg(u, .56, .7))
    burning = caught if s.get('result', 'lit') != 'out' else 1 - caught
    if target in ('stove', 'burner', 'gas', 'oven', 'grill', 'hob', 'cooker'):
        gas_ring(ink, frame, point, rx, burning, t)
    elif burning > 0:
        flame(ink, frame, point, rx * (2.2 if rx > U * .1 else 1.6) * (.3 + .7 * burning), t, 'fire', seed=1)
    if tool == 'match':
        matchbox(ink, (W * .78, H * .86), U)
    start = START['right'](W, H)
    strike = (W * .8, H * .8)
    near = (point[0] + U * .2, point[1] - U * .03)
    if u < .3:
        at = arm_in(u, 0, .22, start, (strike[0] + U * .12, strike[1] - U * .06))
        if u > .22:
            k = seg(u, .22, .3)
            at = (at[0] - U * .1 * k, at[1])
    elif u < .55:
        at = arm_in(u, .32, .52, (strike[0] + U * .02, strike[1] - U * .06), near)
    else:
        at = arm_out(u, .78, 1., near, start) if u > .78 else near
    lit = ease(seg(u, .29, .33)) if s.get('result', 'lit') != 'out' else 0
    ang = angle(start, near) if u >= .3 else angle(start, strike)
    if tool == 'lighter':
        lighter(ink, frame, (at[0] - U * .05, at[1] - U * .12), U, lit, t)
        hand(ink, at, ang, U, 'grip', design)
    else:
        head = (at[0] - U * .15, at[1] - U * .03)
        match(ink, frame, head, math.radians(185), U, lit, t)
        hand(ink, at, ang, U, 'pinch', design)
    if tool == 'match':
        puff(frame, (W * .7, H * .78), U * .05, seg(u, .3, .45))


def g_flame(ink, frame, s, u, t, W, H, U, design):
    """No hand: the thing burning (the gas catches, the fire grows) or going out."""
    s = dict(s)
    g = s.get('result', 'lit')
    target = s.get('target') or 'burner'
    c = (W * .5, H * .66)
    if target in ('stove', 'burner', 'gas', 'oven', 'grill', 'hob', 'cooker'):
        point, rx = burner(ink, c, U)
        on = .6 + .4 * ease(seg(u, 0, .4)) if g == 'lit' else 1 - ease(seg(u, .1, .5))
        gas_ring(ink, frame, point, rx, on, t)
        return
    if target == 'candle':
        point, rx = candle(ink, (c[0], H * .82), U), U * .06
    elif target in ('lantern', 'lamp'):
        point, rx = lantern(ink, (c[0], H * .8), U), U * .05
    elif target in ('fireplace', 'heater', 'barrel'):
        point, rx = fireplace(ink, (c[0], H * .82), U), U * .2
    else:
        point, rx = campfire(ink, c, U), U * .2
    on = .4 + .6 * ease(seg(u, 0, .6)) if g == 'lit' else 1 - ease(seg(u, .1, .6))
    flame(ink, frame, point, rx * 2.2 * on, t, 'fire', seed=2)
    if g == 'out':
        puff(frame, point, U * .08, seg(u, .45, 1.))


def g_turn(ink, frame, s, u, t, W, H, U, design):
    target = s.get('target') or 'valve'
    c = (W * .5, H * .52)
    k = ease(seg(u, .32, .72))
    sign = -1 if s.get('result') in ('closed', 'off', 'tight') else 1
    start = START['right'](W, H)
    if target == 'knob':
        rot = sign * 120 * k
        knob(ink, c, U, rot if sign > 0 else 120 + rot)
        R = U * .1
        grip = (c[0] + R * .9, c[1] + R * .3)
        if s.get('then') == 'flame':
            point, rx = burner(ink, (W * .5, H * .25), U * .6)
    elif target == 'tap':
        out = tap(ink, (W * .42, H * .4), U, 90 * k if sign > 0 else 90 * (1 - k))
        flow = k if sign > 0 else 1 - k
        if flow > .05:
            stream(ink, out, (out[0] + U * .02, H * .95), U * .03 * flow, (200, 150, 90), u)
        grip = (W * .42 + U * .1, H * .37)
    elif target in ('key', 'lock'):
        ink.box(c[0] - U * .2, c[1] - U * .25, c[0] + U * .2, c[1] + U * .25, P['brass'], U * .006)
        ink.circle(c, U * .05, INK)
        a = math.radians(90 * k * sign)
        ink.line(c, (c[0] + math.sin(a) * U * .0 + U * .25, c[1] - math.sin(a) * U * .04), P['steel'], U * .03)
        ink.circle((c[0] + U * .3, c[1] - math.sin(a) * U * .04), U * .06, P['steel'], U * .02)
        grip = (c[0] + U * .3, c[1])
    else:
        R = valve(ink, c, U, sign * 140 * k)
        a = math.radians(-20 + sign * 140 * k)
        grip = (c[0] + math.cos(a) * R, c[1] + math.sin(a) * R)
    at = arm_in(u, 0, .3, start, (grip[0] + U * .02, grip[1] + U * .02)) if u < .3 else (grip[0] + U * .02, grip[1] + U * .02)
    if u > .82:
        at = arm_out(u, .82, 1., at, start)
    hand(ink, at, angle(start, c), U, 'grip' if .28 < u < .84 else 'open', design)
    if target == 'knob' and s.get('then') == 'flame':
        gas_ring(ink, frame, point, rx, ease(seg(u, .66, .8)), t)
    if s.get('then') == 'hiss' or (target == 'valve' and s.get('result') == 'closed'):
        for k2 in range(3):
            puff(frame, (W * .2 + k2 * U * .05, H * .45), U * .05, (u * 2.2 + k2 * .3) % 1 if u < .7 else 1)


def g_wrench(ink, frame, s, u, t, W, H, U, design):
    c = (W * .42, H * .42)
    strokes = 3
    q = seg(u, .28, .85)
    phase = (q * strokes) % 1
    swing = math.sin(phase * math.pi) if q < 1 else 0
    loosen = s.get('result') in ('free', 'loose', 'off', 'open')
    nut_rot = (q * strokes * 30) * (-1 if loosen else 1)
    gap = U * .25 * ease(seg(u, .82, .95)) if s.get('result') == 'free' else 0
    if s.get('kind') == 'result':
        # "The hose comes free.": no hand, the joint itself opens
        nut_pipe(ink, c, U, 0, U * .3 * ease(seg(u, .1, .45)) if s.get('result') == 'free' else 0)
        return
    nut_pipe(ink, c, U, nut_rot, gap)
    ang = math.radians(40 - 40 * swing * (-1 if loosen else 1))
    handle = wrench(ink, (c[0], c[1] - U * .02), U, ang)
    start = START['right'](W, H)
    at = arm_in(u, 0, .28, start, handle) if u < .28 else handle
    if u > .88:
        at = arm_out(u, .88, 1., at, start)
    hand(ink, at, angle(start, handle) + .3, U, 'grip', design)


def g_press(ink, frame, s, u, t, W, H, U, design):
    target = s.get('target') or 'button'
    c = (W * .5, H * .52)
    push = ease(seg(u, .38, .46)) * (1 - ease(seg(u, .58, .66)))
    on = u > .44
    if s.get('result') == 'off':
        on = u < .44
    start = START['right'](W, H)
    if target == 'switch':
        top = switch(ink, c, U, (u > .44) != (s.get('result') == 'off'))
        goal = (top[0] + U * .02, top[1] + U * .02)
    else:
        led = button(ink, c, U, push, on)
        goal = (c[0] + U * .02, c[1] + U * .02 + U * .02 * push)
        if on:
            glow_on(frame, led, U * .08, 1., (120, 255, 140))
    tipgoal = goal
    at_goal = (tipgoal[0] + U * .11, tipgoal[1] + U * .07)
    at = arm_in(u, 0, .36, start, at_goal) if u < .7 else arm_out(u, .7, .95, at_goal, start)
    hand(ink, at, angle(start, at_goal), U, 'point', design)


def g_lever(ink, frame, s, u, t, W, H, U, design):
    c = (W * .5, H * .7)
    k = ease(seg(u, .35, .65))
    a = -35 + 70 * k if s.get('result') != 'up' else 35 - 70 * k
    top = lever(ink, c, U, a)
    start = START['right'](W, H)
    at = arm_in(u, 0, .33, start, top) if u < .33 else top
    if u > .85:
        at = arm_out(u, .85, 1., top, start)
    hand(ink, at, angle(start, c) - .4, U, 'grip', design)


def g_plug(ink, frame, s, u, t, W, H, U, design):
    c = (W * .4, H * .5)
    k = ease(seg(u, .1, .5))
    socket(ink, c, U, u > .55)
    start = (W * 1.1, H * .62)
    goal = (c[0] + U * .13, c[1])
    at = (start[0] + (goal[0] - start[0]) * k, start[1] + (goal[1] - start[1]) * k)
    plug(ink, (at[0] - U * .0, at[1]), U, math.pi)
    sparks(frame, c, U * .1, u - .5, 7)
    hand(ink, (at[0] + U * .08, at[1] + U * .02), math.pi, U, 'grip', design)


def g_cut(ink, frame, s, u, t, W, H, U, design):
    target = s.get('target') or 'rope'
    tool = s.get('tool') or ('knife' if target in ('onion', 'bread', 'food', 'carrot', 'potato', 'cheese', 'meat') else 'scissors')
    start = START['right'](W, H)
    if target in ('onion', 'bread', 'food', 'carrot', 'potato', 'cheese', 'meat', 'apple'):
        board(ink, (W * .5, H * .76), U)
        n = int(seg(u, .3, .9) * 4)
        onion(ink, (W * .4, H * .62), U, 0, n)
        q = seg(u, .25, .9)
        down = abs(math.sin(q * math.pi * 4))
        blade = (W * .4 + U * .16, H * .48 + U * .12 * down)
        tip = knife(ink, blade, U, math.radians(160))
        at = arm_in(u, 0, .25, start, (blade[0] + U * .2, blade[1] - U * .02)) if u < .25 else (blade[0] + U * .2, blade[1] - U * .02)
        hand(ink, at, angle(start, at), U, 'grip', design)
        return
    split = u > .55
    gap = U * .12 * ease(seg(u, .55, .75))
    y = H * .5
    if target in ('tape', 'wire', 'cable', 'zip tie', 'cord', 'string', 'rope', 'strap'):
        col = P['beige'] if target in ('rope', 'string', 'cord', 'strap') else (60, 60, 60) if target in ('wire', 'cable') else (150, 160, 165)
        if not split:
            rope(ink, (-W * .05, y), (W * 1.05, y), U, col)
        else:
            rope(ink, (-W * .05, y), (W * .5 - gap, y + gap * .8), U, col, sag=gap * .3)
            rope(ink, (W * .5 + gap, y + gap * .8), (W * 1.05, y), U, col, sag=gap * .3)
    else:
        rope(ink, (-W * .05, y), (W * 1.05, y), U)
    open_k = 1 - ease(seg(u, .42, .55))
    sc = (W * .5 + U * .25, y)
    if tool in ('cutters', 'scissors', 'shears'):
        scissors(ink, sc, U, open_k)
    else:
        knife(ink, (W * .5 + U * .1, y - U * .03 + U * .04 * (1 - open_k)), U, math.radians(180))
    at = arm_in(u, 0, .35, start, (sc[0] + U * .14, sc[1] + U * .04)) if u < .82 else arm_out(u, .82, 1., (sc[0] + U * .14, sc[1] + U * .04), start)
    hand(ink, at, angle(start, sc), U, 'grip', design)


def g_pour(ink, frame, s, u, t, W, H, U, design):
    tool = s.get('tool') or 'jug'
    rec = s.get('target') or 'pot'
    if rec in ('fire', 'campfire'):
        point = campfire(ink, (W * .4, H * .78), U)
        on = 1 - ease(seg(u, .4, .8))
        if on > .02:
            flame(ink, frame, point, U * .4 * on, t, 'fire', seed=6)
        puff(frame, point, U * .12, seg(u, .45, .95))
        land = point
    else:
        level = .15 + .7 * ease(seg(u, .35, .9)) if s.get('result') != 'empty' else .2
        land = receiver(ink, (W * .4, H * .85), U, rec, level, (90, 180, 220) if s.get('stuff') == 'grain' else (200, 150, 90))
    tilt = -70 * ease(seg(u, .2, .38))
    start = START['right'](W, H)
    hold = (W * .66, H * .3)
    at = arm_in(u, 0, .2, start, hold) if u < .9 else arm_out(u, .9, 1., hold, start)
    spout = container(ink, (at[0] - U * .02, at[1] + U * .02), U, tool, tilt)
    if .36 < u < .9:
        if s.get('stuff') == 'grain':
            # 28 Nov: grain was poured as water; dry stuff falls as a stream of grains
            r_ = random.Random(int(u * 900))
            for i in range(26):
                q = (i / 26 + u * 3) % 1
                gx = spout[0] + (land[0] - spout[0]) * q + r_.uniform(-1, 1) * U * .012
                gy = spout[1] + (land[1] - spout[1]) * q * q
                ink.circle((gx, gy), U * .007, (90, 180, 220))
        else:
            stream(ink, spout, land, U * .03, (200, 150, 90) if tool not in ('gas', 'can') else (70, 160, 200), u)
    hand(ink, at, angle(start, hold), U, 'grip', design)


def g_tape(ink, frame, s, u, t, W, H, U, design):
    c = (W * .5, H * .5)
    target = s.get('target') or 'window'
    if target in ('pipe', 'hose', 'leak'):
        ink.box(-10, c[1] - U * .07, W + 10, c[1] + U * .07, P['steel'], U * .006)
        if u < .5:
            spray(frame, (c[0], c[1] - U * .07), -math.pi / 2, U * .3 * (1 - seg(u, .3, .5)), .5, (220, 190, 140), u, 5, 30)
        a, b = (c[0] - U * .3, c[1]), (c[0] + U * .3, c[1])
    else:
        pane(ink, c, U, W, H)
        pts = crack(ink, c, U)
        a, b = pts[0], pts[-1]
    k = ease(seg(u, .2, .75))
    end = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    if k > .01:
        tape_strip(ink, a, end, U)
    start = START['right'](W, H)
    if u < .2:
        at = arm_in(u, 0, .2, start, a)
    elif u < .8:
        at = end
    else:
        at = arm_out(u, .8, 1., b, start)
    tape_roll(ink, (at[0] + U * .07, at[1] + U * .02), U)
    hand(ink, (at[0] + U * .12, at[1] + U * .05), angle(start, c), U, 'grip', design)


def g_tie(ink, frame, s, u, t, W, H, U, design):
    post = (W * .42, H * .5)
    ink.box(post[0] - U * .06, -10, post[0] + U * .06, H + 10, P['wood'] if s.get('target') != 'rail' else P['steel'], U * .006)
    k = seg(u, .2, .75)
    rope(ink, (W * 1.05, H * .58), (post[0] + U * .06, H * .5), U, sag=U * .05 * (1 - seg(u, .8, 1.)))
    loops = int(k * 3 + .5)
    for n in range(loops):
        y = H * .46 + n * U * .05
        ink.ellipse((post[0], y), (U * .075, U * .02), 0, INK, U * .045, 0, 180)
        ink.ellipse((post[0], y), (U * .075, U * .02), 0, P['beige'], U * .032, 0, 180)
    if u > .7:
        ink.circle((post[0] + U * .1, H * .5), U * .04, P['beige'])
        ink.circle((post[0] + U * .1, H * .5), U * .04, INK, U * .006)
    start = START['right'](W, H)
    circle_at = (post[0] + math.cos(u * 30) * U * .12, H * .5 + math.sin(u * 30) * U * .05)
    goal = circle_at if .2 < u < .72 else (post[0] + U * .3 + U * .2 * seg(u, .75, .9), H * .56)
    at = arm_in(u, 0, .2, start, goal) if u < .2 else goal
    if u > .92:
        at = arm_out(u, .92, 1., goal, start)
    hand(ink, at, angle(start, post), U, 'grip', design)


def g_hammer(ink, frame, s, u, t, W, H, U, design):
    board(ink, (W * .5, H * .7), U, P['wood'])
    hits = [.35, .55, .75]
    done = sum(1 for h in hits if u > h)
    nail(ink, (W * .45, H * .7 - U * .2 * (1 - done / 3)), U, done / 3)
    q = min((abs(u - h) for h in hits))
    up = min(1., q / .08)
    start = START['right'](W, H)
    top = (W * .45, H * .7 - U * .2 * (1 - done / 3))
    grip = (top[0] + U * .34, top[1] + U * .02)
    ang = angle(grip, top) + math.radians(55 * up)        # the head comes down onto the nail head
    head = hammer(ink, grip, U, ang)
    at = arm_in(u, 0, .25, start, grip) if u < .25 else grip
    hand(ink, at, angle(start, grip), U, 'grip', design)


def g_screw(ink, frame, s, u, t, W, H, U, design):
    board(ink, (W * .5, H * .62), U, P['light_wood'])
    k = seg(u, .25, .85)
    tip = (W * .42, H * .62 - U * .06 * (1 - k))
    ink.circle(tip, U * .035, P['steel'])
    ink.line((tip[0] - U * .03, tip[1]), (tip[0] + U * .03, tip[1]), INK, U * .006)
    start = START['right'](W, H)
    grip = screwdriver(ink, tip, U, u * 40)
    at = arm_in(u, 0, .25, start, grip) if u < .25 else grip
    hand(ink, at, angle(start, grip), U, 'grip', design)


def g_write(ink, frame, s, u, t, W, H, U, design):
    rows = paper(ink, (W * .5, H * .58), U, 4)
    k = seg(u, .2, .9)
    total = k * len(rows)
    tipat = rows[0]
    for n, (x, y) in enumerate(rows):
        L = max(0., min(1., total - n))
        if L <= 0:
            break
        pts = [(x + U * .48 * q * L, y + math.sin(q * 30) * U * .008) for q in [i / 20 for i in range(21)]]
        ink.polyline(pts, P['navy'], U * .006)
        tipat = pts[-1]
    start = START['right'](W, H)
    grip = pen(ink, tipat, U)
    at = arm_in(u, 0, .2, start, grip) if u < .9 else arm_out(u, .9, 1., grip, start)
    hand(ink, at, angle(start, grip), U, 'pinch', design)


def g_type(ink, frame, s, u, t, W, H, U, design):
    code = s.get('code') or '4 7 1 9'
    n = int(seg(u, .25, .8) * 4.99)
    digits = code.split()[:n]
    seq = [4, 7, 1, 9]
    lit = seq[min(n, 3)] - 1 if .25 < u < .82 else -1
    keys = keypad(ink, (W * .5, H * .55), U, lit, ' '.join(digits))
    start = START['right'](W, H)
    k = keys.get(lit if lit >= 0 else 4)
    bob = abs(math.sin(u * 60)) * U * .01
    goal = (k[0] + U * .11, k[1] + U * .07 - bob)
    at = arm_in(u, 0, .25, start, goal) if u < .85 else arm_out(u, .85, 1., goal, start)
    hand(ink, at, angle(start, goal), U, 'point', design)
    if u > .8 and s.get('result') != 'wrong':
        glow_on(frame, (W * .5, H * .55 - U * .24), U * .15, 1., (120, 255, 140))


def g_lock(ink, frame, s, u, t, W, H, U, design):
    target = s.get('target') or 'bolt'
    start = START['right'](W, H)
    k = ease(seg(u, .3, .65))
    if s.get('result') == 'open':
        k = 1 - k
    if target == 'padlock':
        padlock(ink, (W * .5, H * .45), U, k > .5)
        goal = (W * .5 + U * .14, H * .55)
    else:
        goal = bolt_lock(ink, (W * .5, H * .5), U, k)
    at = arm_in(u, 0, .3, start, goal) if u < .3 else goal
    if u > .85:
        at = arm_out(u, .85, 1., goal, start)
    hand(ink, at, angle(start, goal), U, 'pinch', design)


def g_open(ink, frame, s, u, t, W, H, U, design):
    kind = s.get('target') or 'box'
    k = ease(seg(u, .3, .7))
    if s.get('result') == 'closed':
        k = 1 - k
    edge = lidded(ink, (W * .5, H * .8), U, k * .75, kind if kind in ('box', 'crate', 'cooler', 'chest', 'jar', 'toolbox') else 'box')
    edge = (min(max(edge[0], W * .08), W * .92), min(max(edge[1], H * .1), H * .9))
    start = START['right'](W, H)
    at = arm_in(u, 0, .3, start, edge) if u < .3 else edge
    if u > .85:
        at = arm_out(u, .85, 1., edge, start)
    hand(ink, at, angle(start, edge), U, 'grip', design)


def g_spray(ink, frame, s, u, t, W, H, U, design):
    target = s.get('target') or 'fire'
    tool = s.get('tool') or 'extinguisher'
    on = .3 < u < .85
    if target in ('fire', 'flames', 'campfire', 'stove', 'pan'):
        point = campfire(ink, (W * .3, H * .78), U) if target != 'pan' else (W * .3, H * .7)
        if target == 'pan':
            receiver(ink, (W * .3, H * .78), U, 'pot', 0)
        f = 1 - ease(seg(u, .4, .85))
        if f > .02:
            flame(ink, frame, point, U * .45 * f, t, 'fire', seed=8)
        aim = point
    elif target == 'window':
        pane(ink, (W * .32, H * .5), U, W, H)
        aim = (W * .32, H * .5)
    else:
        aim = (W * .1, H * .45)
    start = START['right'](W, H)
    hold = (W * .78, H * .5)
    at = arm_in(u, 0, .3, start, hold) if u < .9 else arm_out(u, .9, 1., hold, start)
    nozzle = (at[0] - U * .16, at[1] - U * .02)
    col = P['red'] if tool == 'extinguisher' else P['green'] if tool == 'hose' else P['blue']
    ink.box(at[0] - U * .03, at[1] - U * .05, at[0] + U * .07, at[1] + U * .2, col, U * .005)
    ink.line((at[0] - U * .03, at[1]), nozzle, INK, U * .03)
    if on:
        spray(frame, nozzle, angle(nozzle, aim), math.hypot(aim[0] - nozzle[0], aim[1] - nozzle[1]) * 1.1, .28,
              (245, 245, 245) if tool == 'extinguisher' else (230, 200, 150), u, 11)
    hand(ink, at, angle(start, hold), U, 'grip', design)


def g_wipe(ink, frame, s, u, t, W, H, U, design):
    c = (W * .5, H * .5)
    pane(ink, c, U, W, H)
    r = random.Random(4)
    clean = seg(u, .25, .85)
    for k in range(14):
        x, y = c[0] + r.uniform(-.45, .45) * U, c[1] + r.uniform(-.35, .35) * U
        if r.random() > clean:
            ink.circle((x, y), U * r.uniform(.02, .05), (110, 120, 120))
    start = START['right'](W, H)
    goal = (c[0] + math.cos(u * 25) * U * .25, c[1] + math.sin(u * 25) * U * .15)
    at = arm_in(u, 0, .25, start, goal) if u < .25 else goal
    if u > .88:
        at = arm_out(u, .88, 1., goal, start)
    cloth(ink, at, U, P['yellow'], t)
    hand(ink, at, angle(start, c), U, 'flat', design)


def g_stir(ink, frame, s, u, t, W, H, U, design):
    c = (W * .45, H * .8)
    receiver(ink, c, U, 'pot', .7)
    for k in range(3):
        puff(frame, (c[0] - U * .1 + k * U * .1, c[1] - U * .3), U * .06, (u * 1.5 + k * .33) % 1)
    start = START['right'](W, H)
    goal = (c[0] + math.cos(u * 18) * U * .14 + U * .18, c[1] - U * .36 + math.sin(u * 18) * U * .03)
    ink.line((goal[0] - U * .2, goal[1] + U * .2), goal, P['wood'], U * .025)
    at = arm_in(u, 0, .2, start, goal) if u < .2 else goal
    hand(ink, at, angle(start, goal), U, 'grip', design)


def g_wrap(ink, frame, s, u, t, W, H, U, design):
    c = (W * .5, H * .58)
    target = s.get('target') or 'pipe'
    tool = s.get('tool') or 'cloth'
    col = dict(foil=P['chrome'], bandage=P['white'], cloth=P['beige'], tape=(150, 160, 165), towel=P['blue'], blanket=P['red'], tarp=P['blue']).get(tool, P['beige'])
    if target in ('pipe', 'hose', 'leg', 'arm'):
        ink.box(-10, c[1] - U * .09, W + 10, c[1] + U * .09, P['steel'] if target in ('pipe', 'hose') else P['white'], U * .006)
        w = U * .55 * ease(seg(u, .2, .8))
        ink.box(c[0] - U * .27, c[1] - U * .1, c[0] - U * .27 + w, c[1] + U * .1, col, U * .005)
        for k in range(int(w / (U * .07))):
            x = c[0] - U * .27 + (k + .5) * U * .07
            ink.line((x - U * .02, c[1] - U * .1), (x + U * .02, c[1] + U * .1), shade(col, .8), U * .005)
        goal = (c[0] - U * .27 + w, c[1] + U * .08 * math.sin(u * 30))
    else:
        thing(ink, s.get('object') or 'crate_wood', (c[0], H * .82), U * .8, 3) if s.get('object') else ink.box(c[0] - U * .25, c[1] - U * .1, c[0] + U * .25, c[1] + U * .2, P['card'], U * .006)
        k = ease(seg(u, .2, .8))
        ink.poly([(c[0] - U * .28, c[1] - U * .12 + U * .32 * (1 - k)), (c[0] + U * .28, c[1] - U * .12 + U * .32 * (1 - k)), (c[0] + U * .3, c[1] + U * .22), (c[0] - U * .3, c[1] + U * .22)], col, INK, U * .005)
        goal = (c[0] + U * .3, c[1] - U * .12 + U * .32 * (1 - k))
    start = START['right'](W, H)
    at = arm_in(u, 0, .2, start, goal) if u < .88 else arm_out(u, .88, 1., goal, start)
    hand(ink, at, angle(start, goal), U, 'grip', design)


def g_load(ink, frame, s, u, t, W, H, U, design):
    """A small thing into its slot: batteries into a flashlight (it lights), a card into a reader (green), a fuse, a coin."""
    tool = s.get('tool') or 'battery'
    start = START['right'](W, H)
    k = ease(seg(u, .15, .55))
    if tool in ('card', 'badge', 'keycard'):
        c = (W * .45, H * .5)
        ink.box(c[0] - U * .12, c[1] - U * .25, c[0] + U * .12, c[1] + U * .25, P['dark_grey'], U * .006)
        ink.box(c[0] - U * .1, c[1] - U * .02, c[0] + U * .1, c[1] + U * .02, INK, 1, None)
        ok = u > .58
        ink.circle((c[0], c[1] - U * .16), U * .03, (90, 230, 120) if ok else (60, 60, 200))
        if ok:
            glow_on(frame, (c[0], c[1] - U * .16), U * .08, 1., (120, 255, 140))
        y = c[1] - U * .2 + U * .3 * k
        ink.box(c[0] - U * .09, y - U * .14, c[0] + U * .09, y, P['white'], U * .004)
        at = (c[0] + U * .07, y - U * .1)
        if u > .8:
            at = arm_out(u, .8, 1., at, start)
        hand(ink, at, angle(start, at) + .4, U, 'pinch', design)
        return
    body = (W * .3, H * .55)
    ink.box(body[0] - U * .25, body[1] - U * .07, body[0] + U * .2, body[1] + U * .07, P['black'], U * .006)
    ink.poly([(body[0] - U * .25, body[1] - U * .1), (body[0] - U * .35, body[1] - U * .13), (body[0] - U * .35, body[1] + U * .13), (body[0] - U * .25, body[1] + U * .1)], P['metal'], INK, U * .006)
    x = body[0] + U * .55 - U * .35 * k
    ink.box(x - U * .12, body[1] - U * .04, x + U * .02, body[1] + U * .04, P['orange'], U * .004)
    ink.box(x + U * .02, body[1] - U * .025, x + U * .04, body[1] + U * .025, P['chrome'], U * .003)
    if u > .6:
        on = ease(seg(u, .6, .66))
        cone = np.array([(int(body[0] - U * .35), int(body[1] - U * .1)), (int(-W * .05), int(body[1] - U * .5)), (int(-W * .05), int(body[1] + U * .5)), (int(body[0] - U * .35), int(body[1] + U * .1))], np.int32)
        over = frame.copy()
        cv2.fillPoly(over, [cone], (190, 245, 255), cv2.LINE_AA)
        cv2.addWeighted(over, .35 * on, frame, 1 - .35 * on, 0, frame)
    at = (x + U * .1, body[1] + U * .01)
    if u < .15:
        at = arm_in(u, 0, .15, start, at)
    elif u > .7:
        at = arm_out(u, .7, .95, at, start)
    hand(ink, at, math.pi, U, 'pinch', design)


def g_grab(ink, frame, s, u, t, W, H, U, design):
    """Any thing: the hand comes in open, closes on it and lifts it out of the picture (or puts it down: put=True)."""
    put = s.get('result') == 'down'
    c = (W * .48, H * .86)
    lift = ease(seg(u, .5, .95)) if not put else 1 - ease(seg(u, .1, .5))
    surface(ink, W, H, H * .86, shade(P['light_wood'], .8))
    dy = -H * .9 * lift
    box = None
    if s.get('object'):
        sub = np.zeros_like(frame)
        sub[:] = (1, 2, 3)
        sink = Ink(sub, hand=1.0, seed=ink.seed, weight=ink.weight)
        box = thing(sink, s['object'], (c[0], c[1]), U, 5)
        if box:
            mask = np.any(sub != (1, 2, 3), axis=2)
            m = np.float32([[1, 0, 0], [0, 1, dy]])
            sub = cv2.warpAffine(sub, m, (W, H), borderValue=(1, 2, 3))
            mask = cv2.warpAffine(mask.astype(np.uint8), m, (W, H)) > 0
            frame[mask] = sub[mask]
            box = (box[0], box[1] + dy, box[2], box[3] + dy)
    if not box and s.get('parcel'):
        box = parcel(ink, (c[0], c[1] + dy), U * 1.25, s['parcel'], P.get(s.get('colour') or ''))
    if not box:
        b = (c[0] - U * .2, c[1] - U * .3 + dy, c[0] + U * .2, c[1] + dy)
        ink.box(*b, P['card'], U * .006)
        box = b
    grip = (box[2] - (box[2] - box[0]) * .05, (box[1] + box[3]) / 2)
    start = START['right'](W, H)
    if not put:
        at = arm_in(u, 0, .42, start, (grip[0] + U * .03, grip[1])) if u < .42 else (grip[0] + U * .03, grip[1])
        pose = 'open' if u < .45 else 'grip'
    else:
        at = (grip[0] + U * .03, grip[1]) if u < .6 else arm_out(u, .6, .95, (grip[0] + U * .03, grip[1]), start)
        pose = 'grip' if u < .55 else 'open'
    hand(ink, at, angle(start, (grip[0], grip[1])), U, pose, design)


# ---- an edge with a gap under it: a door, a gate, a shutter (27 Nov, owner: [request]) -- the floor, the bottom of the panel and what goes under it
#

EDGES = dict(gate=('steel', 'metal'), door=('wood', 'dark_wood'), shutter=('metal', 'steel'), fence=('metal', 'steel'), vent=('steel', 'metal'),
             grate=('steel', 'metal'), bars=('steel', 'metal'), wall=('light_grey', 'grey'), car=('red', 'black'), sofa=('blue', 'navy'), bed=('dark_wood', 'wood'), shelf=('wood', 'dark_wood'),
             crate=('light_wood', 'wood'))


def edge_scene(ink, W, H, U, gap, edge='door', rubber=False, behind=False):
    """The floor and the bottom of a panel `gap` px above it. behind=True draws only the panel (over what went under it)."""
    floor = H * .74
    face, trim = (P.get(c) for c in EDGES.get(edge, EDGES['door']))
    x0, x1 = W * .3, W * 1.05
    if not behind:
        surface(ink, W, H, floor, shade(P['asphalt'] if edge in ('gate', 'fence', 'car') else P['light_wood'], .9))
        ink.box(x0, floor - gap * .1, x1, floor + U * .004, shade(P['ink'], 1.6), 0, None)     # the dark slit in the gap
    bottom = floor - gap
    if edge == 'crate':
        # 28 Nov: "you slide the metal tip under the edge of the crate" showed a hand under a door; a crate is a box
        # standing on the floor with its top in the picture and its boards braced
        top = bottom - U * .62
        ink.box(x0, top, x1, bottom, face, U * .006)
        for k in range(1, 3):
            ink.line((x0, top + (bottom - top) * k / 3), (x1, top + (bottom - top) * k / 3), shade(face, .78), U * .006)
        ink.line((x0 + U * .03, bottom - U * .03), (x0 + U * .45, top + U * .03), shade(face, .7), U * .012)
        ink.box(x0, bottom - U * .025, x1, bottom, trim, U * .005)
        return floor, bottom, x0
    ink.box(x0, -H * .05, x1, bottom, face, U * .006)
    for k in range(1, 4):
        ink.line((x0 + (x1 - x0) * k / 4, -H * .05), (x0 + (x1 - x0) * k / 4, bottom - U * .01), shade(face, .78), U * .006)
    if rubber or edge == 'gate':
        ink.box(x0, bottom - U * .05, x1, bottom, P['black'], U * .005)
    else:
        ink.box(x0, bottom - U * .025, x1, bottom, trim, U * .005)
    return floor, bottom, x0


def crowbar(ink, tip, U, ang):
    """A pry bar: a long dark shaft with the hooked tip at `tip`; ang points from the tip to the handle."""
    dx, dy = math.cos(ang), math.sin(ang)
    end = (tip[0] + dx * U * .52, tip[1] + dy * U * .52)
    hook = (tip[0] + dx * U * .07 - dy * U * .05, tip[1] + dy * U * .07 + dx * U * .05)
    ink.line(end, hook, INK, U * .05)
    ink.line(end, hook, P['red'], U * .032)
    ink.line(hook, tip, INK, U * .04)
    ink.line(hook, tip, P['steel'], U * .024)
    return end


def probe_tool(ink, tip, U, tool):
    """The thing poked under the edge, its tip at `tip`, coming from the right; returns where the hand holds it."""
    back = (tip[0] + U * .85, tip[1] - U * .06)
    if tool in ('scissors', 'shears'):
        ink.line(back, tip, INK, U * .03)
        ink.line(back, tip, P['steel'], U * .018)
        ink.line((tip[0] + U * .02, tip[1] + U * .012), (back[0] - U * .5, back[1] + U * .03), P['chrome'], U * .01)
        ink.circle((back[0] - U * .05, back[1] + U * .02), U * .045, INK, int(max(2, U * .012)))
        return (back[0] + U * .02, back[1])
    colour = dict(hanger=P['chrome'], wire=P['chrome'], stick=P['wood'], broom=P['wood'], ruler=P['yellow'], spoon=P['chrome'],
                  hook=P['steel'], knife=P['steel'], card=P['white'], pole=P['wood'], tarp=P['blue'], hose=P['black'], rope=P['beige'], wedge=P['black']).get(tool, P['wood'])
    width = U * (.07 if tool in ('tarp', 'wedge') else .04 if tool in ('broom', 'pole', 'stick', 'hose') else .028 if tool in ('ruler', 'card', 'rope') else .016)
    ink.line(back, tip, INK, width + U * .014)
    ink.line(back, tip, colour, width)
    if tool in ('hanger', 'wire', 'hook'):
        ink.polyline([tip, (tip[0] - U * .03, tip[1] + U * .015), (tip[0] - U * .03, tip[1] - U * .03)], INK, U * .016)
    return back


def parcel(ink, c, U, kind='bag', colour=None, flat=None):
    """A bag, box or bundle standing on c (its bottom middle), at most `flat` px high; returns its box."""
    w, h = (U * .5, U * .3) if kind in ('box', 'crate', 'parcel', 'package', 'case', 'block', 'stack', 'pile') else (U * .48, U * .28)
    if flat:
        w, h = w * 1.25, min(h, flat)
    col = colour or (P['red'] if kind == 'bag' else P['card'] if kind in ('box', 'parcel', 'package') else P['beige'])
    if kind in ('plank', 'rail', 'sheet'):
        w, h = U * .95, U * (.07 if kind == 'plank' else .045 if kind == 'rail' else .025)
        col = colour or (P['light_wood'] if kind == 'plank' else P['steel'] if kind == 'rail' else P['blue'])
        ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1], col, U * .006)
        if kind == 'plank':
            ink.line((c[0] - w * .45, c[1] - h * .5), (c[0] + w * .3, c[1] - h * .45), shade(col, .7), U * .004)
        return (c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1])
    if kind in ('statue', 'lion'):
        # the story's statue, gold, standing on a small base (28 Nov: "you slide the lion onto the tray" slid blue lids)
        ink.box(c[0] - U * .2, c[1] - U * .06, c[0] + U * .2, c[1], P['dark_wood'], U * .005)
        return kit.statue_figure(ink, c[0], c[1] - U * .06, U * .42, 'lion' if kind == 'lion' else 'figure', colour)
    if kind == 'lid':
        # a stack of flat plastic lids, seen from the side, each a little offset
        col = colour or P['blue']
        w, h = U * .62, U * .035
        for j in range(3):
            dx = U * .015 * (j % 2)
            ink.box(c[0] - w / 2 + dx, c[1] - h * (j + 1), c[0] + w / 2 + dx, c[1] - h * j, shade(col, 1 - .08 * j), U * .005)
        return (c[0] - w / 2, c[1] - h * 3, c[0] + w / 2 + U * .015, c[1])
    if kind == 'letters':
        # a tied bundle of envelopes: white fronts, the flap's V on top, a string across
        w, h = U * .4, U * .2
        for j in range(3):
            o = U * .012 * j
            ink.box(c[0] - w / 2 + o, c[1] - h - o, c[0] + w / 2 + o, c[1] - o, colour or P['paper'], U * .005)
        x0, y0 = c[0] - w / 2 + U * .024, c[1] - h - U * .024
        ink.polyline([(x0, y0), (x0 + w / 2, y0 + h * .45), (x0 + w, y0)], INK, U * .005)
        ink.line((x0 + w * .5, y0), (x0 + w * .5, y0 + h), P['red'], U * .01)
        return (c[0] - w / 2, c[1] - h - U * .024, c[0] + w / 2 + U * .024, c[1])
    if kind == 'envelope':
        w, h = U * .36, (flat or U * .05)
        ink.box(c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1], colour or P['paper'], U * .005)
        ink.polyline([(c[0] - w / 2, c[1] - h), (c[0], c[1] - h * .35), (c[0] + w / 2, c[1] - h)], INK, U * .004)
        return (c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1])
    if kind == 'vase':
        pts = [(c[0] - U * .07, c[1]), (c[0] - U * .13, c[1] - U * .14), (c[0] - U * .06, c[1] - U * .3), (c[0] - U * .08, c[1] - U * .36),
               (c[0] + U * .08, c[1] - U * .36), (c[0] + U * .06, c[1] - U * .3), (c[0] + U * .13, c[1] - U * .14), (c[0] + U * .07, c[1])]
        ink.poly(pts, colour or P['cream'], INK, U * .006)
        ink.line((c[0] - U * .12, c[1] - U * .17), (c[0] + U * .12, c[1] - U * .17), P['navy'], U * .012)
        return (c[0] - U * .13, c[1] - U * .36, c[0] + U * .13, c[1])
    if kind == 'rock':
        ink.poly([(c[0] - U * .2, c[1]), (c[0] - U * .17, c[1] - U * .14), (c[0] - U * .02, c[1] - U * .2), (c[0] + U * .16, c[1] - U * .13), (c[0] + U * .2, c[1])],
                 colour or P['rock'], INK, U * .006)
        return (c[0] - U * .2, c[1] - U * .2, c[0] + U * .2, c[1])
    x0, y0, x1, y1 = c[0] - w / 2, c[1] - h, c[0] + w / 2, c[1]
    if kind in ('bag', 'sack', 'bundle', 'pile'):
        ink.poly([(x0 + U * .02, y1), (x0, y0 + U * .05), (x0 + U * .04, y0), (x1 - U * .04, y0), (x1, y0 + U * .05), (x1 - U * .02, y1)], col, INK, U * .006)
        if flat:
            return (x0, y0, x1, y1)          # squeezed flat under an edge: no handle sticking up
        ink.line((x0 + w * .3, y0), (x0 + w * .35, y0 - U * .07), INK, U * .012)
        ink.line((x1 - w * .3, y0), (x1 - w * .35, y0 - U * .07), INK, U * .012)
        ink.line((x0 + w * .35, y0 - U * .07), (x1 - w * .35, y0 - U * .07), INK, U * .012)
        if kind == 'bundle':
            for k in (.3, .7):
                ink.line((x0 + w * k, y0), (x0 + w * k, y1), P['beige'], U * .014)
    else:
        ink.box(x0, y0, x1, y1, col, U * .006)
        ink.line((x0, y0 + h * .3), (x1, y0 + h * .3), shade(col, .75), U * .006)
    return (x0, y0, x1, y1)


def g_shove(ink, frame, s, u, t, W, H, U, design):
    """Both palms (or a shoulder) pressed against a gate, a bar, a door or a wall; it gives a little when result is moved."""
    edge = s.get('target') or 'door'
    face = P.get(EDGES.get(edge, EDGES['door'])[0])
    give = U * .05 * ease(seg(u, .35, .8)) if s.get('result') != 'stuck' else U * .012 * math.sin(u * 30) * seg(u, .3, .8)
    x = W * .36 - give
    surface(ink, W, H, H * .86, shade(P['asphalt'] if edge in ('gate', 'fence') else P['light_wood'], .9))
    ink.box(-W * .05, -H * .05, x, H * .86, face, U * .006)
    for k in range(1, 4):
        ink.line((x * k / 4, -H * .05), (x * k / 4, H * .84), shade(face, .78), U * .006)
    if edge == 'gate':
        ink.box(-W * .05, H * .2, x, H * .28, P['yellow'], U * .005)
    start = START['right'](W, H)
    for k, y in enumerate((H * .4, H * .6)):
        at = (x + U * .12, y)
        come = arm_in(u, 0, .3, (start[0], start[1] - (1 - k) * H * .3), at) if u < .3 else at if u < .9 else arm_out(u, .9, 1., at, start)
        hand(ink, come, math.pi, U, 'flat', design)
    if .45 < u < .85:
        for j in range(3):
            ink.line((x - U * .02, H * (.35 + .12 * j)), (x - U * .1, H * (.33 + .12 * j)), INK, U * .007)


def g_pry(ink, frame, s, u, t, W, H, U, design):
    """A bar's tip under the edge, the hand pushes the far end down, the edge lifts and the gap opens."""
    lift = ease(seg(u, .38, .72)) if s.get('kind') != 'result' else 1.
    gap = U * .03 + U * .13 * lift
    floor, bottom, x0 = edge_scene(ink, W, H, U, gap, s.get('target') or 'gate', rubber=True)
    tip = (x0 + U * .1, bottom - U * .01)
    if s.get('kind') == 'result':
        return
    end = crowbar(ink, tip, U, -math.radians(38 - 30 * lift))      # pushing the handle end down lifts the tip
    start = START['right'](W, H)
    at = arm_in(u, 0, .32, start, end) if u < .32 else end if u < .85 else arm_out(u, .85, 1., end, start)
    hand(ink, at, angle(start, end) + .3, U, 'grip', design)
    if .4 < u < .75:
        ink.line((x0 + U * .2, bottom - U * .08), (x0 + U * .3, bottom - U * .16), INK, U * .008)


def g_probe(ink, frame, s, u, t, W, H, U, design):
    """A tool (or the bare hand) slides in under the edge or into the gap, catches the thing and draws it back."""
    edge = s.get('target') or 'door'
    gap = U * .09
    floor, bottom, x0 = edge_scene(ink, W, H, U, gap, edge)
    tool = s.get('tool')
    deep = ease(seg(u, .18, .55))
    back = ease(seg(u, .66, .95)) if s.get('result') != 'reach' else 0.
    tipx = x0 + U * .25 - U * .55 * deep + U * .45 * back
    tip = (tipx, floor - gap * .45)
    if s.get('result') != 'reach':
        caught = (min(tipx, x0 - U * .05) - U * .12, floor)
        if back > 0 or u > .55:
            parcel(ink, (caught[0] + U * .04, caught[1]), U * .45, 'bag', P.get(s.get('colour') or 'red'))
    hold = probe_tool(ink, tip, U, tool) if tool else (tip[0] + U * .12, tip[1] - U * .02)
    edge_scene(ink, W, H, U, gap, edge, behind=True)          # the panel over the tool: it really is under it
    start = START['right'](W, H)
    at = arm_in(u, 0, .18, start, hold) if u < .18 else hold if u < .95 else arm_out(u, .95, 1., hold, start)
    hand(ink, at, angle(start, at), U, 'grip' if tool else 'open', design)


def g_slide(ink, frame, s, u, t, W, H, U, design):
    """A bag, box or bundle pushed (or pulled) along the floor; under an edge it goes through the gap."""
    under = bool(s.get('under'))
    pull = s.get('result') == 'pull'
    k = ease(seg(u, .25, .85)) if s.get('kind') != 'result' else ease(seg(u, 0, .7))
    obj = s.get('object') or 'bag'
    if under:
        floor, bottom, x0 = edge_scene(ink, W, H, U, U * .14, s.get('target') or 'gate', rubber=True)
    else:
        floor = H * .74
        surface(ink, W, H, floor, shade(P['asphalt'] if s.get('outdoor') else P['light_wood'], .9))
        x0 = None
    if under:
        a, b = (W * .8, x0 - U * .4)          # through the gap is always from your side to the far one
    else:
        a, b = (W * .22, W * .62) if pull else (W * .78, W * .3)
    cx = a + (b - a) * k
    box = parcel(ink, (cx, floor), U, obj, flat=U * .12 if under else None)
    if s.get('surface') == 'tarp':
        ink.box(-W * .05, floor - U * .005, W * 1.05, floor + U * .02, P['blue'], U * .004)
    if under:
        edge_scene(ink, W, H, U, U * .14, s.get('target') or 'gate', rubber=True, behind=True)
    if s.get('kind') == 'result':
        for j in range(3):
            ink.line((box[2] + U * (.04 + .05 * j), box[3] - U * (.04 + .06 * j)), (box[2] + U * (.12 + .05 * j), box[3] - U * (.04 + .06 * j)), INK, U * .006)
        return
    grip = (box[2], (box[1] + box[3]) / 2)
    start = START['right'](W, H)
    if not under or box[2] > x0 + U * .08:          # the hand pushes until the back of it is under the edge
        at = arm_in(u, 0, .25, start, grip) if u < .25 else grip if u < .9 else arm_out(u, .9, 1., grip, start)
        hand(ink, at, angle(start, grip), U, 'grip' if pull else 'flat', design)


GESTURES = dict(ignite=g_ignite, flame=g_flame, turn=g_turn, wrench=g_wrench, press=g_press, lever=g_lever, plug=g_plug, cut=g_cut,
                pour=g_pour, tape=g_tape, tie=g_tie, hammer=g_hammer, screw=g_screw, write=g_write, type=g_type, lock=g_lock,
                open=g_open, spray=g_spray, wipe=g_wipe, stir=g_stir, wrap=g_wrap, load=g_load, grab=g_grab,
                pry=g_pry, probe=g_probe, slide=g_slide, shove=g_shove)


# ------------------------------------------------------------------ the picture

def backdrop(bg, W, H, mood=None):
    """The place behind the hands, close and out of focus, a little darker so the hands read."""
    if bg is None:
        out = np.zeros((H, W, 3), np.uint8)
        out[:] = (70, 74, 78)
        return out
    h, w = bg.shape[:2]
    k = max(W / w, H / h) * 1.8
    m = np.float32([[k, 0, W / 2 - w / 2 * k], [0, k, H * .42 - h * .5 * k]])
    out = cv2.warpAffine(bg, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out = cv2.GaussianBlur(out, (0, 0), max(W, H) * .012)
    return (out.astype(np.float32) * .62 + 30).clip(0, 255).astype(np.uint8)


def draw(bg, spec, local, length, W, H, design, seed=1, cache=None):
    """One frame of a hands shot."""
    base = cache.get(id(bg)) if cache is not None else None
    if base is None:
        base = backdrop(bg, W, H)
        if cache is not None:
            cache[id(bg)] = base
    frame = base.copy()
    U = min(W, H) * (1.35 if W >= H else 1.2)
    ink = Ink(frame, hand=1.0, seed=seed, weight=.85)
    u = max(0., min(1., local / max(.1, length)))
    if spec.get('kind') == 'result' and spec.get('gesture') not in ('flame', 'wrench', 'slide', 'pry'):
        u = 1.          # the result of the last move: the thing as it now is, the hand gone
    GESTURES.get(spec.get('gesture'), g_grab)(ink, frame, spec, u, local, W, H, U, design)
    v = np.zeros((H, W), np.float32)
    cv2.ellipse(v, (W // 2, H // 2), (int(W * .62), int(H * .66)), 0, 0, 360, 1., -1)
    v = cv2.GaussianBlur(v, (0, 0), min(W, H) * .18)[..., None]
    return (frame * (.72 + .28 * v)).astype(np.uint8)


# ------------------------------------------------------------------ sound and marks

def beat(t, mark, sound=None, word=None, size=1.4, seconds=None):
    out = dict(t=round(max(0., t), 3), mark=mark, at='scene', size=size)
    if sound:
        out['sound'] = sound
    if word:
        out['word'] = word
    if seconds:
        out['seconds'] = seconds
    return out


def beats(spec, length):
    """The sounds (stickman_audio Foley / synth kinds) and words on the frames where the hands make them."""
    g, L = spec.get('gesture'), length
    if spec.get('kind') == 'result' and g == 'wrench':
        return [beat(.3 * L, 'impact', 'clank', 'CLUNK', 1.3)] if spec.get('result') == 'free' else []
    if spec.get('kind') == 'result' and g == 'slide':
        return [beat(.1 * L, 'none', 'scrape', None, seconds=max(.5, L * .5))]
    if spec.get('kind') == 'result' and g == 'pry':
        return [beat(.3 * L, 'none', 'creak', None, seconds=.6)]
    if spec.get('kind') == 'result' and g != 'flame':
        return []
    if g == 'ignite':
        out = [beat(.3 * L, 'none', 'strike', None, seconds=.4)] if (spec.get('tool') or 'match') == 'match' else [beat(.3 * L, 'none', 'click')]
        if spec.get('result', 'lit') != 'out':
            out.append(beat(.58 * L, 'burst', 'whoosh', 'FWOOSH', 1.6, seconds=.8))
            out.append(beat(.7 * L, 'none', 'crackle', seconds=max(.5, L * .3)))
        return out
    if g == 'flame':
        return [beat(.05 * L, 'none', 'crackle', seconds=max(.5, L * .8))] if spec.get('result', 'lit') == 'lit' else [beat(.4 * L, 'puff', 'hiss', None, seconds=.6)]
    if g == 'turn':
        out = [beat(.3 * L, 'none', 'grab'), beat(.5 * L, 'turn', 'creak' if spec.get('target', 'valve') == 'valve' else 'ratchet', None, 2.0, seconds=.6),
               beat(.72 * L, 'click', 'latch', 'CLICK', 1.4)]
        if spec.get('then') == 'flame':
            out.append(beat(.67 * L, 'burst', 'whoosh', 'FWOOMP', 1.4, seconds=.6))
        if spec.get('target') == 'tap':
            out.append(beat(.5 * L, 'none', 'pour', None, seconds=max(.6, L * .4)))
        return out
    if g == 'wrench':
        out = [beat(.28 * L, 'none', 'clank_light')]
        out += [beat((.28 + .19 * k) * L, 'none', 'ratchet', None, seconds=.35) for k in range(3)]
        if spec.get('result') == 'free':
            out.append(beat(.85 * L, 'impact', 'clank', 'CLUNK', 1.3))
        return out
    if g == 'press':
        return [beat(.44 * L, 'click', 'click', 'CLICK', 1.3)]
    if g == 'lever':
        return [beat(.62 * L, 'impact', 'clank', 'CLUNK', 1.5)]
    if g == 'plug':
        return [beat(.5 * L, 'click', 'thock', None), beat(.55 * L, 'none', 'buzz', None, seconds=.3)]
    if g == 'cut':
        if spec.get('target') in ('onion', 'bread', 'food', 'carrot', 'potato', 'cheese', 'meat', 'apple'):
            return [beat((.3 + .16 * k) * L, 'none', 'knock_wood') for k in range(4)]
        return [beat(.55 * L, 'burst', 'snip', 'SNIP', 1.3)]
    if g == 'pour':
        return [beat(.36 * L, 'none', 'pour', None, seconds=max(.8, L * .5))] + ([beat(.45 * L, 'puff', 'hiss', 'TSSS', 1.3, seconds=.9)] if spec.get('target') in ('fire', 'campfire') else [])
    if g == 'tape':
        return [beat(.2 * L, 'none', 'rip', None, seconds=max(.5, L * .5))]
    if g == 'tie':
        return [beat(.2 * L, 'none', 'rustle', None, seconds=max(.5, L * .5)), beat(.78 * L, 'none', 'heave')]
    if g == 'hammer':
        return [beat(h * L, 'impact', 'clang' if k == 2 else 'knock_wood', 'BANG' if k == 2 else None, 1.2) for k, h in enumerate((.35, .55, .75))]
    if g == 'screw':
        return [beat(.3 * L, 'none', 'ratchet', None, seconds=max(.5, L * .5))]
    if g == 'write':
        return [beat(.2 * L, 'none', 'scribble', None, seconds=max(.5, L * .65))]
    if g == 'type':
        return [beat(.25 * L, 'none', 'typing', None, seconds=max(.5, L * .55))] + ([beat(.82 * L, 'none', 'ding')] if spec.get('result') != 'wrong' else [])
    if g == 'lock':
        return [beat(.6 * L, 'click', 'latch', 'CLACK', 1.3)]
    if g == 'open':
        return [beat(.35 * L, 'none', 'creak', None, seconds=.6)]
    if g == 'spray':
        return [beat(.3 * L, 'none', 'hiss', 'PSSSH', 1.3, seconds=max(.6, L * .5))]
    if g == 'wipe':
        return [beat(.25 * L, 'none', 'rustle', None, seconds=max(.5, L * .6))]
    if g == 'stir':
        return [beat(.2 * L, 'none', 'clink', None)]
    if g == 'wrap':
        return [beat(.2 * L, 'none', 'rustle', None, seconds=max(.5, L * .6))]
    if g == 'load':
        out = [beat(.5 * L, 'click', 'click', 'CLICK', 1.2)]
        if spec.get('tool') in ('card', 'badge', 'keycard'):
            out.append(beat(.6 * L, 'none', 'beep'))
        return out
    if g == 'grab':
        return [beat(.46 * L, 'none', 'grab')] if spec.get('result') != 'down' else [beat(.4 * L, 'none', 'thock')]
    if g == 'pry':
        return [beat(.4 * L, 'none', 'creak', None, seconds=.8), beat(.68 * L, 'turn', 'clank_light', 'CREAK', 1.3)]
    if g == 'probe':
        return [beat(.2 * L, 'none', 'scrape', None, seconds=max(.5, L * .35))] + ([beat(.62 * L, 'click', 'thock', None)] if spec.get('result') != 'reach' else [])
    if g == 'slide':
        return [beat(.28 * L, 'none', 'scrape', None, seconds=max(.6, L * .55))]
    if g == 'shove':
        return [beat(.4 * L, 'none', 'heave'), beat(.62 * L, 'impact', 'thock', 'THUD', 1.2)]
    return []


# ------------------------------------------------------------------ what the sentence's hands do

FIRE_TARGET = (r"stove|burner|hob|cooker|oven|grill|gas|candles?|campfire|fire ?pit|bonfire|fire|wood|logs|kindling|lantern|lamp|fireplace|heater|barrel|torch")
TARGET_KEY = (('candle', r'candles?'), ('lantern', r'lanterns?|oil lamps?|lamp'), ('fireplace', r'fireplace|wood ?stove|heater|barrel|furnace'),
              ('campfire', r'campfire|fire ?pit|bonfire|kindling|logs|wood|fire'), ('burner', r'stove|burner|hob|cooker|oven|grill|gas'))
EDGE_WORDS = r"door|doors|gate|gates|shutter|fence|vent|grate|grille|bars?|car|sofa|couch|bed|shelf|shelves|fridge|cabinet|counter|gap|slit|crack|opening|hole|space|base|edge|pedestal|feet|legs?|table|desk|statue|machine|frame"
EDGE_KEY = (('gate', r'gates?|barriers?|bumpers?|bars?|rubber|seals?'), ('wall', r'walls?|pillars?'), ('shutter', r'shutter'), ('fence', r'fence|railing'), ('vent', r'vent|grate|grille|duct'), ('car', r'\bcar\b|truck|van'),
            ('crate', r'(?:under|beneath|of|lift|lifts) the (?:\w+ ){0,2}(?:crates?|box(?:es)?|chests?)'), ('sofa', r'sofa|couch'), ('bed', r'\bbed\b'), ('shelf', r'shelf|shelves|cabinet|counter|fridge|base|pedestal|feet|legs?|table|desk|statue|machine'), ('door', r'.'))
OBJECT_WORDS = r"lions?|sculptures?|idols?|busts?|bags?|box(?:es)?|bundle|crates?|parcels?|packages?|cases?|pile|sacks?|trays?|stack|block|suitcase|backpack|chest|barrel|drum|load|planks?|beams?|boards?|rails?|rods?|pipes?|ladders?|logs?|sheets?|tarps?|stones?|rocks?|boulders?|urns?|vases?|pots?|statues?|buckets?|bins?"
PROBE_TOOLS = (('tarp', r'tarp|plastic|sheet|foam|cloth|towel|mat|blanket'), ('wedge', r'wedges?|spacers?|shims?|one'), ('hose', r'hose'), ('rope', r'rope|twine|cord|strap'), ('hanger', r'hanger'), ('wire', r'\bwire\b'), ('scissors', r'scissors|shears'), ('ruler', r'ruler'), ('broom', r'broom|mop'),
               ('stick', r'stick|branch|rod|pole'), ('hook', r'hook'), ('knife', r'knife|blade'), ('card', r'\bcard\b'), ('spoon', r'spoon'))
RULES = (
    # (gesture, sentence pattern, fixed spec)
    ('pry', re.compile(r"\b(pry|pries|pried|prying|prise\w*|prize\w*|lever\w*|jam\w*|wedge\w*|force\w*)\b[^.]{0,45}\b(crowbar|pry ?bar|bar|screwdriver|tip|blade|wrench|under|beneath|between|into)\b", re.I), {}),
    ('probe', re.compile(r"\b(reach\w*|slid\w*|slip\w*|push\w*|poke\w*|feed\w*|hook\w*|fish\w*|stick\w*|insert\w*|snake\w*|thread\w*|work\w*|loop\w*)\b[^.]{0,40}\b(under|beneath|into|through|behind)\b[^.]{0,32}\b(" + EDGE_WORDS + r")\b", re.I), {}),
    ('probe', re.compile(r"\b(hook\w*|fish(?:es|ing|ed)? (?:out|for|around)|you fish)\b", re.I), {}),
    ('shove', re.compile(r"\b(push\w*|press\w*|lean\w*|shove\w*|brace\w*|throw\w* your (?:weight|shoulder))\b[^.]{0,35}\b(against|on|into)\b[^.]{0,25}\b(gate|door|bar|wall|panel|frame|handle|wood|glass|board|beam|pillar|shutter|fence)\b|"
                         r"\b(push\w*|shove\w*)\s+(?:on\s+|hard on\s+)?the (?:(?!the\b|to\b|toward\w*\b|into\b)\w+ ){0,3}(gate|door|bar|wall|panel|frame|shutter|fence)\b(?![^.]{0,15}\bopen\b)", re.I), {}),
    ('slide', re.compile(r"\b(push\w*|pull\w*|slid\w*|drag\w*|shov\w*|haul\w*|tug\w*|nudg\w*|roll\w*|kick\w*)\b[^.]{0,30}?\b(" + OBJECT_WORDS + r"|them|it)\b", re.I), {}),
    ('ignite', re.compile(r"\b(light|lights|lit|ignite\w*|spark\w*|relight\w*|start\w*)\b[^.]{0,40}\b(" + FIRE_TARGET + r")\b|"
                          r"\b(strike|strikes|struck|scratch\w*)\b[^.]{0,20}\b(match\w*)\b|\b(flick|flicks|click|clicks)\b[^.]{0,20}\blighter\b", re.I), {}),
    ('turn', re.compile(r"\b(turn\w*|twist\w*|rotat\w*|crank\w*|spin\w*|open\w*|clos\w*|shut\w*)\b[^.]{0,30}\b(valve|wheel|knob|dial|tap|faucet|key|handle)\b", re.I), {}),
    ('wrench', re.compile(r"\b(tighten\w*|loosen\w*|unscrew\w*|undo\w*|screw\w* (?:on|in|off))\b[^.]{0,40}\b(nut|bolt|fitting|connector|hose|pipe|valve|cap)\b|"
                          r"\bwith (?:a|the|your) (wrench|spanner)\b", re.I), {}),
    ('screw', re.compile(r"\b(screw\w*|tighten\w*)\b[^.]{0,30}\b(screws?|hinges?)\b|\bscrewdriver\b", re.I), {}),
    ('press', re.compile(r"\b(press\w*|push\w*|hit\w*|tap\w*|flip\w*|flick\w*|switch\w*)\b[^.]{0,30}\b(button|switch|alarm|bell|buzzer|breaker)\b", re.I), {}),
    ('lever', re.compile(r"\b(pull\w*|push\w*|yank\w*|throw\w*)\b[^.]{0,25}\b(lever|(?<!bag )(?<!door )(?<!suitcase )(?<!strap )handle|cord|chain|brake)\b", re.I), {}),
    ('plug', re.compile(r"\b(plug\w*)\b[^.]{0,30}\b(in|into|socket|outlet)\b", re.I), {}),
    ('cut', re.compile(r"\b(cut\w*|slic\w*|chop\w*|snip\w*|saw\w* through|trim\w*)\b", re.I), {}),
    ('pour', re.compile(r"\b(squeez\w*(?=[^.]{0,40}\b(?:onto|over|into|on)\b)|pour\w*|tip\w* (?:the )?(?:water|bucket|jug|can)|empt(?:y|ies) (?:the )?(?:bucket|jug|can|bottle)|fill\w* (?:the|a|your) (?:tank|pot|bucket|bowl|kettle|glass|cup))\b", re.I), {}),
    ('tape', re.compile(r"\b(tape\w*|seal\w*|patch\w*)\b[^.]{0,40}\b(crack|hole|leak|gap|window|glass|pipe|tear|split)\b|\bduct tape\b", re.I), {}),
    ('tie', re.compile(r"\b(tie\w*|knot\w*|lash\w*|loop\w*(?=[^.]{0,30}\b(?:around|round)\b)|wrap\w* the (?:rope|twine|cord|string)|secure\w* the rope)\b", re.I), {}),
    ('hammer', re.compile(r"\b(hammer\w*|nail\w*)\b", re.I), {}),
    ('write', re.compile(r"\b(write\w*|wrote|scribbl\w*|mark\w* (?:it|them|down|the)|draw\w* (?:a|an) (?:line|map|arrow|x))\b", re.I), {}),
    ('type', re.compile(r"\b(type\w*|enter\w* (?:the )?code|punch\w* in|dial\w* (?:the )?(?:number|code)|keypad)\b", re.I), {}),
    ('load', re.compile(r"\b(batter(?:y|ies)|fuse|swipe\w*|key ?card|badge)\b", re.I), {}),
    ('lock', re.compile(r"\b(lock\w*|bolt\w*|latch\w*|padlock\w*|slide\w* the bolt)\b", re.I), {}),
    ('open', re.compile(r"\b(open\w*|lift\w* the lid|unscrew\w* the lid|pop\w* the lid)\b[^.]{0,25}\b(box|crate|cooler|chest|jar|lid|toolbox|case)\b", re.I), {}),
    ('spray', re.compile(r"\b(spray\w*|hose\w* down|extinguish\w*|blast\w*)\b", re.I), {}),
    ('wipe', re.compile(r"\b(wipe\w*|scrub\w*|clean\w*|polish\w*)\b", re.I), {}),
    ('stir', re.compile(r"\b(stir\w*|mix\w*|whisk\w*)\b", re.I), {}),
    ('wrap', re.compile(r"\b(wrap\w*|bandag\w*|cover\w* (?:it|them|the) (?:with|in))\b", re.I), {}),
)
FLAME_EVENT = re.compile(r"\b(flame|flames|fire|gas|wick|burner|stove|candle|lantern|kindling|wood)\b[^.]{0,30}\b(catch\w*|appear\w*|return\w*|light\w* up|burst\w*|flare\w*|grow\w*|roar\w*|bloom\w*|comes? (?:back|alive|to life)|burn\w*|crackl\w*|glow\w*)\b|"
                         r"\b(a|the) (blue |small |warm |orange |tiny )?(flame|fire)\b[^.]{0,20}\b(appear\w*|return\w*|is back|jumps?|rises?)\b|\bwhoosh\b|\bfwoosh\b", re.I)
FLAME_OUT = re.compile(r"\b(flame|flames|fire|candle|lantern|burner)\b[^.]{0,30}\b(dies|died|goes out|went out|flickers? out|is out|sputters?)\b", re.I)
HISS_STOP = re.compile(r"\b(hiss\w*|leak\w*|smell of gas|sound)\b[^.]{0,20}\b(stops?|ends?|fades?|is gone|dies)\b", re.I)
COMES_FREE = re.compile(r"\b(hose|pipe|nut|bolt|cap|lid|panel|cover|wheel)\b[^.]{0,20}\b(comes? (?:free|loose|off|away)|pops? (?:off|out|free)|slides? (?:off|out)|is free|is loose)\b", re.I)
NOT_REAL = re.compile(r"\b(if|unless|would|could|might|should|cannot|can't|don't|do not|never|no|not|without|before you)\b", re.I)
YOU_DO = re.compile(r"(?:^|[.!?;:,]\s*|\b(?:and|then|so|now|finally|quickly|slowly|carefully)\s+)you\s+(?:\w+ly\s+)?", re.I)
TOOLS = (('match', r'\bmatch(es|stick)?\b'), ('lighter', r'\blighter\b'), ('knife', r'\bknife|knives|blade\b'), ('scissors', r'\bscissors|shears\b'),
         ('cutters', r'\bcutters\b'), ('extinguisher', r'\bextinguisher\b'), ('hose', r'\bhose\b'), ('card', r'\b(key ?card|card|badge)\b'),
         ('battery', r'\bbatter(y|ies)\b'), ('foil', r'\bfoil\b'), ('bandage', r'\bbandage\b'), ('tape', r'\btape\b'), ('towel', r'\btowel\b'),
         ('blanket', r'\bblanket\b'), ('tarp', r'\btarp\b'), ('bucket', r'\bbucket\b'), ('jug', r'\bjug|jerry ?can|canister\b'), ('bottle', r'\bbottle\b'),
         ('kettle', r'\bkettle\b'), ('gas', r'\b(fuel|gasoline|petrol|diesel)\b'), ('can', r'\bcan\b'), ('watering_can', r'\bwatering can\b'))
TARGETS = dict(
    turn=(('knob', r'knob|dial'), ('tap', r'tap|faucet'), ('key', r'\bkey\b'), ('valve', r'valve|wheel|handle')),
    press=(('switch', r'switch|breaker'), ('button', r'button|alarm|bell|buzzer')),
    cut=(('onion', r'onions?|bread|carrots?|potato\w*|cheese|meat|apples?|vegetables?|food|sandwich\w*'), ('tape', r'\btape\b'), ('wire', r'wires?|cables?'),
         ('rope', r'ropes?|strings?|cords?|straps?|zip ?ties?|lines?|nets?')),
    pour=(('fire', r'\b(fire|flames|campfire)\b'), ('tank', r'\btank\b'), ('bucket', r'\bbucket\b'), ('bowl', r'\bbowl\b'), ('glass', r'\bglass|cup|mug\b'), ('sink', r'\bsink|drain\b'), ('pot', r'.')),
    tape=(('pipe', r'pipe|hose|leak'), ('window', r'.')),
    lock=(('padlock', r'padlock'), ('bolt', r'.')),
    open=(('jar', r'\bjar\b'), ('cooler', r'cooler|ice ?box'), ('crate', r'crate'), ('toolbox', r'toolbox|tool ?kit'), ('chest', r'chest|trunk'), ('box', r'.')),
    spray=(('fire', r'fire|flames|blaze'), ('pan', r'\bpan\b'), ('window', r'window|glass|windscreen'), ('air', r'.')),
    wrap=(('pipe', r'pipe|hose'), ('arm', r'\barm|leg|hand|ankle\b'), ('box', r'.')),
    tie=(('rail', r'rail|railing|pipe|bar\b'), ('post', r'.')),
)


PRY_RESULT = re.compile(r"\b(rubber|seal|bumper|edge|gate|door|lid|panel|board|plank|strip)\b[^.]{0,25}\b(lifts?|rises?|peels?|gives? way|gives?|creaks? up|comes? up|pops? up|swings? up)\b|"
                        r"\b(a|the|an)\s+(?:\w+[- ]){0,3}(gap|space|opening|slit)\b[^.]{0,25}\b(appears?|opens?|is created|forms?|widens?|grows?)\b", re.I)
SLIDE_RESULT = re.compile(r"\b(" + OBJECT_WORDS + r"|it|they)\b[^.]{0,25}\b(slides?|glides?|scrapes?|moves?|shifts?|pops? (?:out|through)|disappears?|emerges?|comes? out|rolls?)\b"
                          r"[^.]{0,35}\b(under|through|across|along|over|out|other side|gap|gate|plastic|tarp|floor|ground|forward|inch)\b", re.I)


def edge_of(text):
    for key, pat in EDGE_KEY:
        if key == 'door' or re.search(r'\b(?:' + pat + r')\b', text or '', re.I):
            return key
    return 'door'


def object_of(word):
    w = (word or '').lower()
    for key, pat in (('lion', r'\blions?\b'), ('statue', r'\b(?:statues?|sculptures?|idols?|busts?|figurines?)\b'), ('lid', r'\blids?\b|\bcovers?\b|\btrays?\b|\bplates?\b'), ('letters', r'letters?|envelopes?|\bmail\b|postcards?'),
                     ('vase', r'urn|vase|pot'), ('box', r'bucket|bin'), ('plank', r'plank|beam|board|log|ladder'), ('rail', r'rail|rod|pipe'), ('sheet', r'sheet|tarp'), ('rock', r'stone|rock|boulder'),
                     ('bundle', r'bundle|pile|stack|load'), ('box', r'box|crate|parcel|package|case|chest|suitcase|block|brick'), ('sack', r'sack|backpack'), ('bag', r'bag')):
        if re.search(pat, w):
            return key
    return None


def first_tool(text, gesture):
    for name, pat in TOOLS:
        if re.search(pat, text, re.I):
            if gesture == 'pour' and name in ('match', 'lighter', 'knife', 'tape'):
                continue
            return name
    return None


def target_of(gesture, text):
    if gesture in ('ignite', 'flame'):
        for key, pat in TARGET_KEY:
            if re.search(r'\b(' + pat + r')\b', text, re.I):
                return key
        return 'burner'
    for key, pat in TARGETS.get(gesture, ()):
        if re.search(pat, text, re.I):
            return key
    return None


def result_of(gesture, text):
    if re.search(r"\b(off|shut|clos\w*|stops?|tighten\w*|tight|snug)\b", text, re.I) and gesture in ('turn',):
        return 'closed'
    if gesture == 'wrench':
        return 'free' if re.search(r"\b(loosen\w*|unscrew\w*|undo\w*|free|off)\b", text, re.I) else 'tight'
    if gesture == 'press' and re.search(r"\b(off)\b", text, re.I):
        return 'off'
    if gesture == 'lock' and re.search(r"\b(unlock\w*|open\w*|slide\w* back)\b", text, re.I):
        return 'open'
    if gesture == 'grab' and re.search(r"\b(put\w*|set\w*|plac\w*|lay\w*|drop\w*)\b", text, re.I):
        return 'down'
    return None


def plan(say, previous=None, objects=None):
    """The hands' close-up a sentence asks for, or None. `previous` is the last hands spec (a result sentence such as
    "The gas catches." shows that same thing changing, without a hand). `objects` maps kit kinds to their words so a
    plain grab can draw the exact thing."""
    text = say or ''
    if not text.strip():
        return None
    if FLAME_OUT.search(text) and not NOT_REAL.search(text):
        prev = previous if previous and previous.get('gesture') in ('ignite', 'flame') else {}
        return dict(gesture='flame', target=prev.get('target') or target_of('flame', text), result='out', kind='result')
    if FLAME_EVENT.search(text) and not YOU_DO.search(text) and not NOT_REAL.search(text):
        prev = previous if previous and previous.get('gesture') in ('ignite', 'flame', 'turn') else {}
        tgt = prev.get('target') if prev.get('gesture') in ('ignite', 'flame') else None
        return dict(gesture='flame', target=tgt or target_of('flame', text), result='lit', kind='result')
    if previous and previous.get('gesture') in ('turn', 'wrench') and (HISS_STOP.search(text) or COMES_FREE.search(text)) and not YOU_DO.search(text):
        out = dict(previous, kind='result')
        if COMES_FREE.search(text):
            out.update(gesture='wrench', result='free')
        return out
    if not YOU_DO.search(text):
        # the thing the last move changed, seen changing (27 Nov "The Lever and Tarp": "The rubber lifts away from the
        # asphalt", "The bundle slides under the metal bar" were the hero standing idle)
        prev = previous or {}
        hit = PRY_RESULT.search(text)
        if hit and not NOT_REAL.search(text[:hit.end()]):
            return dict(gesture='pry', target=prev.get('target') or edge_of(text), kind='result', words=text[:80])
        hit = SLIDE_RESULT.search(text)
        if hit and not NOT_REAL.search(text[:hit.end()]) and (hit.group(1).lower() not in ('it', 'they') or prev.get('gesture') in ('slide', 'probe', 'pry')):
            return dict(gesture='slide', object=object_of(hit.group(1)) or prev.get('object') or 'bag', kind='result',
                        under=bool(re.search(r"\b(under|beneath|through|other side|gap)\b", text, re.I)), target=edge_of(text), words=text[:80])
    m = YOU_DO.search(text)
    if not m:
        return None
    rest = text[m.end():]
    clause = re.split(r"[.!?;]", rest)[0]
    if NOT_REAL.search(text[max(0, m.start() - 20):m.end()]):
        return None
    spec = rule_spec(clause, text)
    if not spec:
        for part in re.split(r"\b(?:and|then)\s+(?:you\s+)?", clause)[1:]:
            spec = rule_spec(part, text)
            if spec:
                break
    if spec and spec['gesture'] in ('pry', 'probe', 'slide', 'shove') and spec.get('target') == 'door' and previous and previous.get('target') \
            and not re.search(r"\b(doors?)\b", text, re.I):
        spec['target'] = previous['target']        # the same gate as the last close-up ("you lever the crowbar upward")
    if spec and spec['gesture'] == 'lever' and previous and previous.get('gesture') == 'pry':
        # "you push the lever down with your weight" right after the bar went under: the same bar, not a wall switch
        return dict(gesture='pry', kind='hands', target=previous.get('target'), tool=previous.get('tool'), words=spec.get('words', '')[:80])
    if spec and spec['gesture'] == 'probe' and previous and previous.get('gesture') == 'probe':
        spec.update(target=previous.get('target') or spec.get('target'), tool=previous.get('tool') or spec.get('tool'))     # "you hook it with the tip"
    if spec and spec.get('gesture') == 'pour' and re.search(r"\b(grain|grains|seeds?|feed|rice|sand|flour|sugar|salt|oats|corn|beans|gravel|soil|dirt|pellets|kibble|cereal|coffee beans)\b", text, re.I):
        spec['stuff'] = 'grain'
    if spec and spec.get('gesture') == 'pour':
        src = re.search(r"\bfrom (?:a|an|the|your|his|her) (?:\w+ )?(jug|bottle|bucket|can|kettle|watering can|pitcher|jar)\b", text, re.I)
        dst = re.search(r"\binto (?:a|an|the|your|his|her) (?:\w+ )?(pot|bowl|bucket|tank|glass|cup|sink|trough)\b", text, re.I)
        if src:
            spec['tool'] = src.group(1).lower().replace('pitcher', 'jug').replace('jar', 'jug').replace('watering can', 'watering_can')
        if dst:
            spec['target'] = dst.group(1).lower().replace('trough', 'tank')
    if spec:
        return spec
    # a plain grab / put down of a thing the kit can draw
    if objects:
        g = re.match(r"(grab\w*|pick\w* up|take\w*|took|lift\w*|put\w*|set\w*|plac\w*|lay\w*|drop\w*)\b(.*)", clause, re.I)
        if g:
            # the thing is named before its place: "lift the emergency bag from under your seat" lifts the bag, not the
            # seat (28 Nov: a chair was lifted out of the picture)
            words = re.split(r"\b(?:from|under|beneath|off|out of|inside|into|onto|on top of|over|behind|beside|next to|near|across)\b", g.group(2).lower())[0]
            best = None
            for kind, names in objects.items():
                sp = kit.item(kind) or {}
                if float(sp.get('h', .5)) > 1.3 or float(sp.get('w', .5)) > 1.6 or sp.get('door') or sp.get('at') in ('wall', 'ceil'):
                    continue        # 28 Nov: "a wooden decorative block" lifted an apartment block, "grab the curtains" lifted the
                                    # whole curtained window off the wall: no building, door or wall fixture is lifted away
                for name in names:
                    at = re.search(r"\b" + re.escape(name) + r"s?\b", words)
                    if at and (best is None or (at.start(), -len(name)) < (best[1], -best[2])):
                        best = (kind, at.start(), len(name))
            if best:
                return dict(gesture='grab', object=best[0], kind='hands', result=result_of('grab', g.group(1)), words=clause[:80])
            loose = object_of(words)
            if loose:
                out = dict(gesture='grab', parcel=loose, kind='hands', result=result_of('grab', g.group(1)), words=clause[:80])
                tint = re.search(r"\b(blue|red|green|yellow|white|black|orange|grey|gray|brown|pink|purple)\b", words)
                if tint:
                    out['colour'] = tint.group(1).replace('gray', 'grey')
                return out
    return None


def rule_spec(clause, text):
    """The first gesture whose verb opens `clause`, as a hands spec, or None."""
    for gesture, pat, fixed in RULES:
        hit = pat.search(clause)
        if not hit or hit.start() > 14:
            continue                # the clause's own verb, not a word further on ("you shine the light onto the stove")
        if gesture == 'ignite' and hit.start() > 3 and not re.match(r"\s*(strike|strikes|struck|scratch|flick|click)", clause[hit.start():], re.I):
            continue
        if gesture == 'wipe' and re.search(r"\b(your|his|her) (hands?|face|brow|forehead|eyes|nose)\b", clause, re.I):
            continue
        spec = dict(fixed, gesture=gesture, kind='hands')
        tgt = target_of(gesture, clause)
        if tgt:
            spec['target'] = tgt
        tool = first_tool(clause, gesture)
        if tool:
            spec['tool'] = tool
        res = result_of(gesture, hit.group(0))
        if res:
            spec['result'] = res
        if gesture == 'turn' and spec.get('target') == 'knob' and re.search(r"\b(stove|burner|gas|hob|oven|cooker)\b", text, re.I):
            spec['then'] = 'flame'
        if gesture in ('pry', 'probe', 'slide', 'shove'):
            spec['target'] = edge_of(clause)
        if gesture == 'probe' and re.search(r"\b(crowbar|pry ?bar|crow bar|metal tip|the tip|flat end|bar)\b", clause, re.I):
            # "you slide the metal tip under the edge of the crate": a bar's tip goes under to lever it (28 Nov)
            return dict(gesture='pry', kind='hands', target=spec['target'], tool='crowbar', words=clause[:80])
        if gesture == 'probe' and re.search(r"\b(envelopes?|letters?|notes?|papers?|postcards?|photos?)\b", clause[:hit.end()], re.I):
            # "you slide the final envelope under the closing door": the letter goes under, flat (28 Nov: a bare hand)
            return dict(gesture='slide', kind='hands', object='envelope', under=True, target=spec['target'], words=clause[:80])
        if gesture == 'probe':
            spec['tool'] = next((name for name, pat in PROBE_TOOLS if re.search(pat, clause, re.I)), None)
            if not re.search(r"\b(hook\w*|fish\w*|catch\w*|grab\w*|pull\w*|retriev\w*|draw\w* (?:it|them) back|tip catches)\b", text, re.I):
                spec['result'] = 'reach'
        if gesture == 'slide' and hit.group(2).lower() in ('it', 'them') and not re.search(r'\b(' + OBJECT_WORDS + r')\b', text, re.I):
            continue            # "push it" with no bag or box named: it may be the door
        if gesture == 'slide':
            spec['object'] = object_of(hit.group(2)) or next((o for o in map(object_of, re.findall(r'\b(?:' + OBJECT_WORDS + r')\b', text, re.I)) if o), None) or 'bag'
            spec['under'] = bool(re.search(r"\b(under|beneath|through)\b[^.]{0,25}\b(gate|door|gap|bar|barrier|bumper|fence|shutter|slit)\b", clause, re.I))
            if re.match(r"(pull|drag|haul|tug)", hit.group(1), re.I):
                spec['result'] = 'pull'
            if re.search(r"\b(tarp|plastic|sheet)\b", clause, re.I):
                spec['surface'] = 'tarp'
        if gesture == 'cut' and not spec.get('target'):
            spec['target'] = 'rope'
        if gesture == 'pour' and spec.get('tool') in (None, 'match', 'tape'):
            spec['tool'] = 'jug'
        if gesture == 'pour' and re.match(r'squeez', clause[hit.start():], re.I):
            spec['tool'] = 'bottle'
        if gesture == 'wrap' and not spec.get('tool'):
            spec['tool'] = 'cloth'
        if gesture == 'load' and not spec.get('tool'):
            spec['tool'] = 'battery'
        if gesture == 'ignite' and not spec.get('tool'):
            spec['tool'] = 'match' if not re.search(r"\blighter\b", text, re.I) else 'lighter'
        spec['words'] = clause[:80]
        return spec
    return None


# ------------------------------------------------------------------ the editor: where the hands are cut in

PICTURE = ('wide', 'medium', 'close', 'insert', 'pov', 'top')
GRAB_EVERY = 1             # 27 Nov (owner: [request]): every grab of a drawable thing


def kit_words():
    out = {}
    for kind in kit.all_kinds():
        sp = kit.item(kind) or {}
        if sp.get('noauto') or sp.get('at') == 'ceil':
            continue
        names = [n for n in kit.names_of(kind) if len(n) >= 4]
        if names:
            out[kind] = names
    return out


def uncut(shots, changed=()):
    """Undo cut_in before the shots are timed again: a silent hands cutaway goes and its time returns to the shot it
    was cut from; a sentence turned into its hands close-up stays one, unless its words were changed (then it is the
    character's close-up again and cut_in decides anew)."""
    changed = {id(x) for x in changed}
    out = []
    for shot in shots:
        if shot.get('hands') and shot.get('cutaway'):
            if out and 'end' in shot:
                out[-1]['end'] = shot['end']
            continue
        if shot.get('hands') and id(shot) in changed:
            shot = {k: v for k, v in shot.items() if k not in ('hands', 'beats', 'cutaway')}
            shot.update(kind='close', actors=[dict(who='main', action='stare', expression='thinking', prop='none', x=.5)])
        out.append(shot)
    return out


def cut_in(shots, kind='long', share=None):
    """After the timing (shots have start and end): every sentence whose hands do something gets its hand close-up.
    A long enough picture shot is cut in two: the character starts it in the place, then we see the hands do it
    (owner 26 Nov: [request]); a result sentence ("The gas catches.") becomes that
    thing changing. Returns how many hands shots there are."""
    share = share if share is not None else (.3 if kind == 'long' else .35)
    objects = kit_words()
    out, last, made, grabs, eligible = [], None, 0, 0, 0
    limit = max(2, int(len(shots) * share))
    edge = None          # the gate or door this chapter's close-ups are about, kept across the shots between them
    for shot in shots:
        k = shot.get('kind')
        if k == 'title':
            edge = None                     # a new chapter, maybe a new door
        if shot.get('shelf_prop') or any(a.get('climb_surface') or a.get('hold') == 'belt' for a in shot.get('actors') or []):
            out.append(shot)
            last = None
            continue
        if k not in PICTURE or shot.get('hands') or shot.get('controlled') or shot.get('travel') == 'arrive' or not shot.get('say') or made >= limit \
                or (k == 'insert' and shot.get('given')) or re.match(r"\s*you see\b", shot.get('say') or '', re.I):
            # 29 Nov fish: the written "You see, fish breathe oxygen..." insert became a hand poking a door ("fish" = probe)
            out.append(shot)
            if k in ('card', 'title'):
                last = None
            continue
        spec = plan(shot['say'], last or (dict(target=edge) if edge else None), objects)
        if spec and spec.get('target') and spec['gesture'] in ('pry', 'probe', 'slide', 'shove'):
            edge = spec['target']
        if spec and spec['gesture'] == 'grab':
            eligible += 1
            if eligible % GRAB_EVERY:
                spec = None
        if spec and last and out and out[-1].get('hands') and all(spec.get(x) == last.get(x) for x in ('gesture', 'target', 'tool', 'kind')):
            spec = None             # the same close-up twice in a row tells nothing new
        if not spec:
            out.append(shot)
            last = None if k != 'insert' else last
            continue
        start, end = float(shot.get('start', 0)), float(shot.get('end', 0))
        L = end - start
        people = len([a for a in shot.get('actors') or [] if a.get('who') != 'main'])
        if spec['kind'] == 'result' or k in ('insert', 'pov', 'close') or L < 2.6:
            if spec['kind'] == 'hands' and k in ('wide', 'medium') and (not out or out[-1].get('place') != shot.get('place') or out[-1].get('kind') in ('card', 'title')):
                out.append(shot)            # the place must have been seen before the hands alone tell it
                continue
            if people and spec['kind'] == 'result':
                out.append(shot)
                continue
            shot = dict(shot, kind='insert', hands=spec, actors=[], cutaway=False)
            for key in ('insert', 'insert_what', 'hand', 'moving', 'sign', 'view', 'crowd', 'move_to', 'pov', 'fx', 'label'):
                shot.pop(key, None)
            shot['beats'] = beats(spec, L)
            out.append(shot)
        else:
            mid = round(start + max(1.1, L * .4), 3)
            body = dict(shot, end=mid)
            cut = dict(kind='insert', hands=spec, place=shot.get('place'), say='', cutaway=True, start=mid, end=end, actors=[],
                       hud=shot.get('hud', ''), sound='none', weather=shot.get('weather'))
            cut['beats'] = beats(spec, end - mid)
            out.extend([body, cut])
        made += 1
        if spec['gesture'] == 'grab':
            grabs += 1
        last = spec
    shots[:] = out
    keep_burning(shots)
    return made


BURNS = dict(burner=('stove', 'oven', 'grill', 'cooker', 'hob', 'burner', 'camp_stove'), fireplace=('fireplace', 'wood_stove', 'heater', 'barrel', 'furnace'),
             campfire=('campfire', 'fire_pit', 'bonfire'), candle=('candle',), lantern=('lantern', 'lamp'))


def keep_burning(shots):
    """What the hands lit burns on in the place's later wide and medium shots until a sentence puts it out."""
    lit = {}
    for shot in shots:
        spec = shot.get('hands') or {}
        place = shot.get('place')
        if spec.get('gesture') in ('ignite', 'flame', 'turn') and (spec.get('gesture') != 'turn' or spec.get('then') == 'flame'):
            tgt = spec.get('target') if spec.get('gesture') != 'turn' else 'burner'
            if spec.get('result') == 'out':
                lit.get(place, set()).discard(tgt)
            else:
                lit.setdefault(place, set()).add(tgt)
        elif spec.get('gesture') == 'spray' or (spec.get('gesture') == 'pour' and spec.get('target') == 'fire'):
            lit.pop(place, None)
        elif shot.get('kind') in ('wide', 'medium') and lit.get(place):
            shot['burning'] = sorted(lit[place])


def burn_on_plate(frame, measured, burning, to_px, zoom, cx, cy, W, H, t):
    """Flames on the measured stove / fireplace / campfire of the plate, in the camera's framing."""
    ink = Ink(frame, hand=1.0, seed=9, weight=.8)
    for n, tgt in enumerate(burning):
        kinds = BURNS.get(tgt, (tgt,))
        obj = next((o for o in measured.get('objects') or [] if str(o.get('kind') or '') in kinds), None)      # drawn set items only: their kind is exact
        if not obj:
            continue
        x0, y0, x1, y1 = to_px(obj['box'])
        f = lambda x, y: (W / 2 + (x - cx) * zoom, H / 2 + (y - cy) * zoom)
        (a, b), (c, d) = f(x0, y0), f(x1, y1)
        w, h = c - a, d - b
        if tgt == 'burner':
            gas_ring(ink, frame, ((a + c) / 2, b + h * .02), w * .22, 1., t)
        elif tgt == 'fireplace':
            flame(ink, frame, ((a + c) / 2, d - h * .18), h * .35, t, 'fire', seed=n)
        elif tgt in ('candle', 'lantern'):
            flame(ink, frame, ((a + c) / 2, b + h * (.02 if tgt == 'candle' else .45)), max(6., h * .15), t, 'fire', seed=n)
        else:
            flame(ink, frame, ((a + c) / 2, d - h * .25), h * .9, t, 'fire', seed=n)

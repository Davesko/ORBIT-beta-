"""The hand-drawn pen of the drawn stage sets (owner, 25 Nov: [request]).


Ink has the same interface as stickman_rig.Canvas (line, circle, ellipse, poly, polyline, and .cv2 / .frame), so the rig's
figures can be drawn with it too. Its lines wobble a little, bow, overshoot their ends, swell and thin like pen pressure; its
boxes are never quite square and circles close with a small overlap. The noise is keyed by the order of the calls within
one drawing (reset() per frame), so a still picture never "boils" from frame to frame.
"""
import math
import random

import cv2
import numpy as np

INK = (34, 34, 38)


class Ink:
    SHIFT = 3

    def __init__(self, frame, hand=1.0, seed=1, weight=1.0):
        self.frame, self.hand, self.seed, self.weight = frame, hand, seed, weight
        self.cv2 = cv2
        self.k = 1 << self.SHIFT
        self.calls = 0

    def reset(self):
        self.calls = 0

    def rng(self):
        self.calls += 1
        return random.Random(self.seed * 100003 + self.calls)

    def p(self, pt):
        return (int(round(pt[0] * self.k)), int(round(pt[1] * self.k)))

    # ------------------------------------------------------------ the hand
    def _path(self, a, b, width, r):
        ax, ay = a
        bx, by = b
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-3:
            return [a, b]
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy, ux
        over = self.hand * width * .6
        s0, s1 = -r.uniform(-.3, 1.) * over, L + r.uniform(-.3, 1.) * over
        amp = self.hand * (.3 + min(L * .0022, 1.3) + width * .06)
        bow = self.hand * r.uniform(-1, 1) * min(L * .004, 2.5)
        knots = [r.uniform(-1, 1) for _ in range(int(L / 70) + 3)]
        n = max(2, int(L / 9))
        pts = []
        for i in range(n + 1):
            s = s0 + (s1 - s0) * i / n
            u = i / n
            kk = u * (len(knots) - 1)
            k0 = int(kk)
            k1 = min(k0 + 1, len(knots) - 1)
            f = (1 - math.cos((kk - k0) * math.pi)) / 2
            off = (knots[k0] * (1 - f) + knots[k1] * f) * amp + bow * math.sin(u * math.pi)
            pts.append((ax + ux * s + nx * off, ay + uy * s + ny * off))
        return pts

    def _stroke(self, pts, colour, width, r):
        w = max(1., width * self.weight)
        n = len(pts) - 1
        if n < 1:
            return
        ph = r.uniform(0, 6.28)
        for i in range(n):
            u = (i + .5) / n
            pr = (.78 + .22 * math.sin(u * math.pi)) * (1 + .12 * math.sin(u * 5 + ph))
            cv2.line(self.frame, self.p(pts[i]), self.p(pts[i + 1]), colour, max(1, int(round(w * pr))), cv2.LINE_AA, self.SHIFT)

    def line(self, a, b, colour, width):
        r = self.rng()
        self._stroke(self._path(a, b, width, r), colour, width, r)

    def jitter(self, pts, size):
        r = self.rng()
        j = self.hand * (.8 + size * .012)
        return [(x + r.uniform(-j, j), y + r.uniform(-j, j)) for x, y in pts]

    def poly(self, pts, colour, outline=None, width=2):
        if len(pts) < 3:
            return
        size = max(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts))
        q = self.jitter(pts, size)
        arr = np.array([self.p(v) for v in q], np.int32)
        if colour is not None:
            cv2.fillPoly(self.frame, [arr], colour, cv2.LINE_AA, self.SHIFT)
        if outline is not None:
            for i in range(len(q)):
                self.line(q[i], q[(i + 1) % len(q)], outline, width)

    def polyline(self, pts, colour, width, closed=False):
        if len(pts) < 2:
            return
        r = self.rng()
        seg = []
        for i in range(len(pts) - (0 if closed else 1)):
            seg += self._path(pts[i], pts[(i + 1) % len(pts)], width, r)[0 if i == 0 else 1:]
        self._stroke(seg, colour, width, r)

    def circle(self, c, rad, colour, width=-1):
        self.ellipse(c, (rad, rad), 0, colour, width)

    def ellipse(self, c, axes, angle, colour, width=-1, start=0, end=360):
        r = self.rng()
        n = max(10, int(max(axes) * .6))
        wob = [r.uniform(-1, 1) for _ in range(5)]
        pts = []
        span = end - start
        ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        for i in range(n + 1):
            a = math.radians(start + span * i / n)
            k = 1 + self.hand * .035 * (wob[int(i / n * 4)] if axes[0] > 6 else 0)
            x, y = math.cos(a) * axes[0] * k, math.sin(a) * axes[1] * k
            pts.append((c[0] + x * ca - y * sa, c[1] + x * sa + y * ca))
        if width < 0:
            cv2.fillPoly(self.frame, [np.array([self.p(v) for v in pts], np.int32)], colour, cv2.LINE_AA, self.SHIFT)
        else:
            if span >= 360:     # a hand closes a circle with a small overlap
                pts.append(pts[1])
            self._stroke(pts, colour, width, r)

    # ------------------------------------------------------------ helpers
    def box(self, x0, y0, x1, y1, fill, lw, outline=INK):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, outline, lw)

    def text(self, s, c, h, colour, thick=1, outline=None):
        f = cv2.FONT_HERSHEY_DUPLEX
        sc = max(.2, h / 22.)
        thick = max(1, int(thick))
        (tw, th), _ = cv2.getTextSize(s, f, sc, thick)
        org = (int(c[0] - tw / 2), int(c[1] + th / 2))
        if outline is not None:
            cv2.putText(self.frame, s, org, f, sc, outline, thick + max(2, int(h * .18)), cv2.LINE_AA)
        cv2.putText(self.frame, s, org, f, sc, colour, thick, cv2.LINE_AA)

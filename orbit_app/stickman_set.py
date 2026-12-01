"""Drawn stage sets (owner, 25 Nov: [request]).

Instead of a FLUX painting per place and per view, a place is drawn by code from the kit (stickman_kit) in the hand-drawn
pen (stickman_ink), from a layout (stickman_places.layout). One drawn place gives every picture the studio needs, all of
the same room with the same things in the same spots:
- place: the side view the references use (flat 2D, back wall, floor line), centred on the things the story names
- section / low: other parts of the same wall, closer
- corridor: looking down the room in one-point perspective (both walls are the same drawn wall strips, warped)
- corner: the far wall from one side, its left wall running in
- top: a floor plan with every thing's footprint (the renderer's bird's-eye shots)
- insert: one thing of the place drawn large (an object close-up)
and, for each, the exact scale (person height, floor line, the boxes of doors and of things a person can push, with a
cut-out sprite and the picture without it), so nothing has to be measured by a vision model.

Run in the media runtime: python3 stickman_set.py build request.json | item request.json
"""
import json
import math
import random
import sys
from pathlib import Path

import cv2
import numpy as np

import stickman_kit as kit
from stickman_ink import INK, Ink

INK_WEIGHT = 1.1      # 30 Nov: the owner's new reference frames use a bold pen (was .8)

# 26 Nov (owner: [request]): the references stand the floor line at ~.73-.78 with a dark ceiling
# band on top, so the wall is filled by tall things; ours stood it at .875 and left an empty grey wall above small furniture.
GEOM = dict(landscape=dict(F=.34, ground=.78, ceil=.055), portrait=dict(F=.27, ground=.82, ceil=.04))
# the colour of each kind of place (BGR multipliers) and how much the drawing is pulled to one palette: the references are
# graded scene by scene (warm storeroom, cool office, blue night), ours had raw kit colours on a flat grey wall
MOODS = dict(storeroom=(.86, .95, 1.08), basement=(.9, 1., 1.02), garage=(.9, .97, 1.06), dock=(.95, .97, 1.04), post_office=(.9, .97, 1.06),
             supermarket=(.95, .99, 1.04), shop=(.95, .99, 1.04), kitchen=(.95, 1., 1.03), restaurant=(.86, .95, 1.1), living=(.9, .97, 1.07),
             bedroom=(1.02, .98, 1.), bathroom=(1.04, 1.01, .96), office=(1.03, 1., .97), classroom=(.94, .99, 1.04), hospital=(1.05, 1.02, .95),
             lab=(1.05, 1.02, .95), corridor=(.98, .99, 1.02), elevator=(1.02, 1., .98), server=(1.1, 1., .9), gym=(.96, .99, 1.03), library=(.86, .95, 1.1),
             cinema=(1.05, .9, 1.02), laundromat=(1.04, 1.01, .96), bus=(1., 1., 1.), plane=(1.02, 1., .98), attic=(.84, .94, 1.1))
GRADE_DESAT = .14     # 30 Nov: richer colours like the references (was .28)
BLOCKERS = ('door', 'double_door', 'shutter', 'elevator')


def hexbgr(h):
    return kit.colour(h)


def shade(c, k):
    return kit.shade(c, k)


def mix(a, b, k):
    return kit.mix(a, b, k)


# ------------------------------------------------------------------ the set

class Set:
    def __init__(self, desc, Hw, orient='landscape'):
        self.desc = desc
        self.Hw = int(Hw)
        g = GEOM[orient]
        self.F = g['F'] * Hw
        self.gy = g['ground'] * Hw
        self.cy = g['ceil'] * Hw
        self.Wpx = int(float(desc.get('width', 16)) * self.F)
        self.cache = {}
        self.boxes = {}

    # ---- background
    def background(self, img):
        d, F, gy, W, H = self.desc, self.F, self.gy, self.Wpx, self.Hw
        ink = Ink(img, 1., seed=3)
        r = random.Random(int(d.get('seed', 1)) + 5)
        if d.get('out'):
            return self.outdoors(img, ink, r)
        wall = hexbgr(d.get('wall_colour') or '#C9C0AE')
        img[:int(gy) + 1] = wall
        style = d.get('wall', 'plain')
        line = shade(wall, .86)
        thin = max(1., F * .004)
        if style == 'brick':
            bh = F * .13
            y, row = gy, 0
            while y > 0:
                ink.line((0, y), (W, y), line, thin)
                x = -(row % 2) * F * .18
                while x < W:
                    if r.random() < .9:
                        ink.line((x, y), (x, y - bh), line, thin)
                    x += F * .36
                y -= bh
                row += 1
        elif style == 'tiles':
            s = F * .2
            y = gy
            while y > 0:
                ink.line((0, y), (W, y), line, thin)
                y -= s
            x = 0
            while x < W:
                ink.line((x, 0), (x, gy), line, thin)
                x += s
        elif style == 'wood':
            x = 0
            while x < W:
                ink.line((x, 0), (x, gy), shade(wall, .8), thin * 1.3)
                if r.random() < .3:
                    ink.ellipse((x + F * .1, r.uniform(.2, .8) * gy), (F * .02, F * .04), 0, shade(wall, .8), thin)
                x += F * r.uniform(.22, .3)
        elif style == 'concrete':
            for _ in range(int(W / F * 1.5)):
                c = (r.uniform(0, W), r.uniform(0, gy))
                ink.ellipse(c, (F * r.uniform(.1, .4), F * r.uniform(.05, .2)), 0, shade(wall, r.uniform(.92, 1.05)))
            for _ in range(int(W / F / 4)):
                x0, y0 = r.uniform(0, W), r.uniform(.1, .7) * gy
                ink.polyline([(x0, y0), (x0 + F * .1, y0 + F * .15), (x0 + F * .05, y0 + F * .3)], shade(wall, .7), thin)
            x = F * 1.6
            while x < W:
                ink.line((x, 0), (x, gy), shade(wall, .88), thin)
                x += F * 1.6
        elif style == 'panel':
            dado = gy - F * .9
            img[int(dado):int(gy)] = shade(wall, .85)
            ink.line((0, dado), (W, dado), shade(wall, .7), thin * 2)
            x = F * .9
            while x < W:
                ink.line((x, dado), (x, gy), shade(wall, .72), thin)
                x += F * .9
        elif style == 'wallpaper':
            pat = shade(wall, .9)
            x = 0
            k = 0
            while x < W:
                if k % 2:
                    img[:int(gy), int(x):int(x + F * .12)] = pat
                x += F * .12
                k += 1
            ink.line((0, gy - F * .55), (W, gy - F * .55), shade(wall, .75), thin * 1.5)
        # the ceiling: a dark band with its edge line, the lights hang from it
        cy = self.cy
        img[:int(cy) + 1] = shade(wall, .55)
        img[int(cy) + 1:int(cy + F * .05)] = shade(wall, .72)
        ink.line((0, cy), (W, cy), shade(wall, .4), F * .01)
        # the floor
        fl = d.get('floor', 'tiles')
        fc = dict(tiles='#C9C2B6', wood='#A9805A', concrete='#A8A39A', carpet='#8C7F78', lino='#BDB7A6', ice='#E2EEF3').get(fl, '#C0B8AA')
        fc = hexbgr(fc)
        img[int(gy):] = fc
        ramp = np.linspace(1.08, .86, H - int(gy), dtype=np.float32)[:, None, None]
        img[int(gy):] = np.clip(img[int(gy):].astype(np.float32) * ramp, 0, 255).astype(np.uint8)
        fline = shade(fc, .85)
        if fl in ('tiles', 'lino', 'concrete'):
            for k in range(1, 4):
                yy = gy + (H - gy) * (k / 4) ** 1.4
                ink.line((0, yy), (W, yy), fline, thin)
            if fl == 'tiles':
                x = 0
                while x < W:
                    ink.line((x, gy), (x + (x - W / 2) * .35, H), fline, thin)
                    x += F * .55
        elif fl == 'ice':
            # 29 Nov rink: white ice with skate scratches and the red and blue lines of the rink
            ink.line((0, gy + (H - gy) * .45), (W, gy + (H - gy) * .45), hexbgr('#C4473A'), F * .02)
            for xx in (W * .25, W * .75):
                ink.line((xx, gy), (xx, H), hexbgr('#3F6FA8'), F * .015)
            for _ in range(int(W / F * 3)):
                x, y = r.uniform(0, W), r.uniform(gy + F * .05, H)
                ink.line((x, y), (x + r.uniform(F * .2, F * .7), y + r.uniform(-F * .05, F * .05)), hexbgr('#C9D8DF'), thin)
        elif fl == 'wood':
            for k in range(1, 5):
                yy = gy + (H - gy) * (k / 5) ** 1.2
                ink.line((0, yy), (W, yy), shade(fc, .8), thin)
        ink.box(0, gy - F * .05, W, gy, shade(wall, .7), F * .008)       # skirting
        ink.line((0, gy), (W, gy), INK, F * .012)

    def outdoors(self, img, ink, r):
        d, F, gy, W, H = self.desc, self.F, self.gy, self.Wpx, self.Hw
        sky = d.get('sky') or 'day'
        top, bottom = dict(day=('#8FC0E0', '#DCEBF0'), dusk=('#6E7CB8', '#F2B48A'), night=('#141C33', '#34436A')).get(sky, ('#8FC0E0', '#DCEBF0'))
        a, b = np.array(hexbgr(top), np.float32), np.array(hexbgr(bottom), np.float32)
        ramp = np.linspace(0, 1, int(gy) + 1, dtype=np.float32)[:, None]
        img[:int(gy) + 1] = (a * (1 - ramp) + b * ramp)[:, None, :].astype(np.uint8)
        if sky == 'night':
            for _ in range(int(W / F * 6)):
                ink.circle((r.uniform(0, W), r.uniform(0, gy * .6)), F * r.uniform(.004, .009), (230, 235, 240))
            ink.circle((W * .7, gy * .18), F * .16, (220, 235, 240))
        else:
            ink.circle((W * .15, gy * .16), F * .2, hexbgr('#F6D46A') if sky == 'day' else hexbgr('#F59C5A'))
            for _ in range(int(W / F / 2.5)):
                cx, cy = r.uniform(0, W), r.uniform(.08, .35) * gy
                for k in range(3):
                    ink.ellipse((cx + k * F * .25, cy - (k == 1) * F * .08), (F * .3, F * .14), 0, (245, 245, 245))
        far = d.get('far')
        hz = gy - F * .05
        if far == 'mountains':
            x = -F
            while x < W:
                w = F * r.uniform(2.5, 4.5)
                h = F * r.uniform(1.5, 2.6)
                col = hexbgr('#8C9DB0') if sky != 'night' else hexbgr('#3A4660')
                ink.poly([(x, hz), (x + w / 2, hz - h), (x + w, hz)], col, INK, F * .009)
                ink.poly([(x + w * .38, hz - h * .76), (x + w / 2, hz - h), (x + w * .62, hz - h * .76)], (240, 242, 245), None)
                x += w * .7
        elif far == 'hills':
            snowy = bool(self.desc.get('snow')) if hasattr(self, 'desc') else False
            for layer, (col, amp) in enumerate((('#E4ECF0', 1.1), ('#CFDCE3', .7)) if snowy else (('#9CBF7A', 1.1), ('#86AE68', .7))):
                pts = [(0, hz)]
                for k in range(int(W / (F * .5)) + 2):
                    pts.append((k * F * .5, hz - F * amp * (.6 + .4 * math.sin(k * .7 + layer * 2 + r.random() * .3))))
                pts.append((W, hz))
                ink.poly(pts, hexbgr(col), INK if layer else None, F * .008)
        elif far == 'canyon':
            # 29 Nov desert: "a narrow canyon with tall red walls" was an open desert; layered red cliffs close behind
            for layer, (col, top, amp) in enumerate((('#B8653F', 2.9, .5), ('#9E4E33', 2.2, .35))):
                pts = [(0, hz)]
                x = 0
                while x < W + F:
                    pts.append((x, hz - F * (top + amp * r.uniform(-1, 1))))
                    x += F * r.uniform(.4, .9)
                pts.append((W, hz))
                ink.poly(pts, hexbgr(col), INK, F * .008)
                for _ in range(int(W / F * 1.5)):
                    sx, sy = r.uniform(0, W), hz - F * r.uniform(.3, top - .3)
                    ink.line((sx, sy), (sx + F * r.uniform(.3, .9), sy), shade(hexbgr(col), .8), F * .006)
        elif far == 'dunes':
            # 28 Nov: the desert of a balloon story (dunes, a salt flat) had no place of its own
            for layer, (col, amp) in enumerate((('#E8CB8E', .9), ('#DDB571', .5))):
                pts = [(0, hz)]
                for k in range(int(W / (F * .7)) + 2):
                    pts.append((k * F * .7, hz - F * amp * (.45 + .55 * abs(math.sin(k * .45 + layer * 1.7 + r.random() * .2)))))
                pts.append((W, hz))
                ink.poly(pts, hexbgr(col), INK if layer else None, F * .008)
        elif far == 'city':
            x = 0
            col = hexbgr('#9AA8B8') if sky == 'day' else hexbgr('#4A5470') if sky == 'night' else hexbgr('#8C88A8')
            while x < W:
                w, h = F * r.uniform(.6, 1.4), F * r.uniform(1.2, 3.2)
                ink.box(x, hz - h, x + w, hz, col, F * .007)
                for k in range(int(h / (F * .35))):
                    if r.random() < (.5 if sky == 'night' else .25):
                        wy = hz - h + F * .15 + k * F * .35
                        ink.box(x + w * .3, wy, x + w * .5, wy + F * .12, (140, 220, 240) if sky == 'night' else shade(col, 1.15), 0)
                x += w + F * r.uniform(0, .2)
        elif far == 'sea':
            img[int(gy - F * .6):int(gy)] = hexbgr('#5E92B8')
            for k in range(12):
                yy = gy - F * .6 + F * .05 * k
                xx = r.uniform(0, W)
                ink.line((xx, yy), (xx + F * .4, yy), (225, 235, 240), F * .006)
        g = d.get('ground') or 'grass'
        if g == 'air' and d.get('below') == 'sand':
            # 28 Nov: a balloon 2,000 feet above the desert: far below, pale dunes in long soft bands, no trees
            # the sky goes on under the basket and the desert begins well below it: the basket hangs, it does not stand
            sand_y = int(gy + (H - gy) * .4)
            img[int(gy):sand_y] = img[max(0, int(gy) - 1)]
            rows = H - sand_y
            if rows > 0:
                ramp2 = np.linspace(0, 1, rows, dtype=np.float32)[:, None]
                a_, b_ = np.array(hexbgr('#E9D8B4'), np.float32), np.array(hexbgr('#D9B57A'), np.float32)
                img[sand_y:] = (a_ * (1 - ramp2) + b_ * ramp2)[:, None, :].astype(np.uint8)
            for k in range(int((H - sand_y) / (F * .2)) + 1):
                y = sand_y + F * .06 + k * F * .16 * (1 + k * .25)
                x = r.uniform(-F, 0)
                while x < W:
                    ln = F * r.uniform(.8, 2.2)
                    ink.line((x, y + r.uniform(-F * .03, F * .03)), (x + ln, y), hexbgr('#C9A266'), F * .006)
                    x += ln + F * r.uniform(.3, 1.)
            return
        if g == 'air':
            # 26 Nov: hanging high above the ground (a chairlift): below the feet the snowy slope lies far down, small pines on it
            far_c = np.array(hexbgr('#C9D3DC' if sky != 'night' else '#56627E'), np.float32)
            low_c = np.array(hexbgr('#EEF2F5' if sky != 'night' else '#8C98B0'), np.float32)
            rows = H - int(gy)
            if rows > 0:
                ramp2 = np.linspace(0, 1, rows, dtype=np.float32)[:, None]
                img[int(gy):] = (far_c * (1 - ramp2) + low_c * ramp2)[:, None, :].astype(np.uint8)
            for _ in range(int(W / F * 5)):
                x, y = r.uniform(0, W), r.uniform(gy + F * .1, H)
                s = F * (.05 + .12 * (y - gy) / max(1., H - gy))
                ink.poly([(x - s * .4, y), (x + s * .4, y), (x, y - s)], hexbgr('#3F6E4A' if sky != 'night' else '#2C4A3A'), None)
            return
        if g == 'track':
            # 29 Nov sports day: a red running track with white lane lines, the infield grass behind it
            img[int(gy):] = hexbgr('#C0573F')
            lanes = 5
            for k in range(lanes + 1):
                y = gy + (H - gy) * (k / lanes) ** 1.1
                ink.line((0, y), (W, y), hexbgr('#F2EFE6'), F * (.008 + .004 * k))
            ink.box(0, gy - F * .05, W, gy, hexbgr('#7FAA55'), 0)
            ink.line((0, gy), (W, gy), INK, F * .01)
            return
        if g == 'platform':
            # 29 Nov station: a light concrete platform, the yellow safety line along the edge, the dark track below
            img[int(gy):] = hexbgr('#BDB8AE')
            ink.box(0, gy + (H - gy) * .1, W, gy + (H - gy) * .16, hexbgr('#E0B43C'), 0)
            for k in range(int(W / (F * .8)) + 1):
                ink.line((k * F * .8, gy + (H - gy) * .2), (k * F * .8 - F * .3, H), hexbgr('#A8A39A'), F * .005)
            ink.line((0, gy), (W, gy), INK, F * .012)
            return
        if g == 'ice':
            # 29 Nov frozen pond: pale ice to the far bank, a few dark cracks and white snow patches
            img[int(gy):] = hexbgr('#D8E8EF' if sky != 'night' else '#7A8CA0')
            for _ in range(int(W / F * 2)):
                x, y = r.uniform(0, W), r.uniform(gy + F * .1, H)
                pts = [(x, y)]
                for k in range(4):
                    x += r.uniform(-F * .5, F * .5)
                    y += r.uniform(-F * .1, F * .15)
                    pts.append((x, y))
                ink.polyline(pts, hexbgr('#8FA8B8'), F * .006)
            for _ in range(int(W / F)):
                x, y = r.uniform(0, W), r.uniform(gy + F * .05, H)
                ink.ellipse((x, y), (F * r.uniform(.3, .8), F * .05), 0, hexbgr('#F4F8FA'))
            ink.line((0, gy), (W, gy), hexbgr('#E8EEF2'), F * .02)
            return
        if g == 'water':
            # open water to the far shore (29 Nov lake): darker towards the viewer, long light ripples
            top_c = np.array(hexbgr('#8FB3C8' if sky != 'night' else '#3E5568'), np.float32)
            low_c = np.array(hexbgr('#4F7A96' if sky != 'night' else '#22344A'), np.float32)
            rows = H - int(gy)
            if rows > 0:
                ramp2 = np.linspace(0, 1, rows, dtype=np.float32)[:, None]
                img[int(gy):] = (top_c * (1 - ramp2) + low_c * ramp2)[:, None, :].astype(np.uint8)
            for k in range(int((H - gy) / (F * .12)) + 1):
                y = gy + F * .05 + k * F * .1 * (1 + k * .2)
                x = r.uniform(-F, 0)
                while x < W:
                    ln = F * r.uniform(.5, 1.6)
                    ink.line((x, y), (x + ln, y), hexbgr('#B9D3E2' if sky != 'night' else '#5E7890'), F * .006)
                    x += ln + F * r.uniform(.4, 1.2)
            ink.line((0, gy), (W, gy), hexbgr('#3E6E5A'), F * .02)
            return
        if g == 'shore':
            # 30 Nov toy boat: the stone landing at the water's edge (the water itself is the far band behind the people,
            # who stand on the ground line)
            stone = '#A9A49A' if sky != 'night' else '#5D5B57'
            img[int(gy):] = hexbgr(stone)
            for k in range(1, 4):
                yy = gy + (H - gy) * (k / 4) ** 1.3
                ink.line((0, yy), (W, yy), shade(hexbgr(stone), .78), F * .006)
                x = r.uniform(0, F * .8)
                while x < W:
                    ink.line((x, yy - (H - gy) * .12), (x, yy), shade(hexbgr(stone), .8), F * .005)
                    x += F * r.uniform(.9, 1.6)
            ink.line((0, gy), (W, gy), hexbgr('#4F7A96' if sky != 'night' else '#22344A'), F * .018)
            return
        if g == 'roof_tiles':
            # a pitched roof of clay tiles seen along its ridge, the gardens far below behind it (29 Nov cat)
            img[int(gy):] = hexbgr('#A8553F')
            ink.line((0, gy), (W, gy), INK, F * .014)
            rows = int((H - gy) / (F * .16)) + 1
            for k in range(rows):
                y = gy + F * .16 * (k + 1)
                ink.line((0, y), (W, y), hexbgr('#7E3A2A'), F * .006)
                off = (k % 2) * F * .14
                x = -off
                while x < W:
                    ink.line((x, y - F * .16), (x, y), hexbgr('#7E3A2A'), F * .005)
                    x += F * .28
            ink.box(0, gy - F * .06, W, gy + F * .02, hexbgr('#6E3326'), 0)
            return
        gc = hexbgr(dict(grass='#7FAA55', road='#55585C', sand='#E2CC94', snow='#F1F4F6', dirt='#9C7A55', deck='#A9805A').get(g, '#7FAA55'))
        img[int(gy):] = gc
        if g == 'road':
            img[int(gy):int(gy + (H - gy) * .3)] = hexbgr('#B8B2A6')
            ink.line((0, gy + (H - gy) * .3), (W, gy + (H - gy) * .3), INK, F * .01)
            yy = gy + (H - gy) * .68
            x = 0
            while x < W:
                ink.box(x, yy - F * .015, x + F * .5, yy + F * .015, (235, 235, 225), 0)
                x += F * 1.1
        elif g == 'grass':
            for _ in range(int(W / F * 8)):
                x, y = r.uniform(0, W), r.uniform(gy + 4, H)
                ink.line((x, y), (x + F * .02, y - F * .05), shade(gc, .75), F * .006)
        elif g == 'deck':
            for k in range(1, 5):
                yy = gy + (H - gy) * (k / 5) ** 1.2
                ink.line((0, yy), (W, yy), shade(gc, .8), F * .005)
        ink.line((0, gy), (W, gy), INK, F * .012)

    # ---- things
    def render(self, skip=(), state=None, noshadow=()):
        key = (tuple(sorted(skip)), json.dumps(state or {}, sort_keys=True), tuple(sorted(noshadow)))
        if key in self.cache:
            return self.cache[key]
        items = self.desc['items']
        order = sorted(range(len(items)), key=lambda i: ({'ceil': 0, 'wall': 1}.get(items[i].get('at'), 2), 0 if items[i]['kind'] in BLOCKERS else 1))
        if not self.boxes:          # where everything stands, for the shadows under it
            scratch = np.zeros((self.Hw, self.Wpx, 3), np.uint8)
            self._items(Ink(scratch, 1., seed=11), order, (), state)
        img = np.zeros((self.Hw, self.Wpx, 3), np.uint8)
        self.background(img)
        if not self.desc.get('out') or self.desc.get('ground') not in ('road', 'air'):
            self.shadows(img, tuple(skip) + tuple(noshadow))
        self._items(Ink(img, 1., seed=11, weight=INK_WEIGHT), order, skip, state)
        if not hasattr(self, 'mottle'):
            rng = np.random.default_rng(4)
            m = rng.normal(0, 1, (self.Hw // 24 + 2, self.Wpx // 24 + 2)).astype(np.float32)
            self.mottle = cv2.resize(cv2.GaussianBlur(m, (0, 0), 1.2), (self.Wpx, self.Hw), interpolation=cv2.INTER_CUBIC)
        img = np.clip(img.astype(np.float32) * (1 + .035 * self.mottle[..., None]), 0, 255).astype(np.uint8)
        img = self.light(img)
        img = self.grade(img)
        self.cache[key] = img
        return img

    def _items(self, ink, order, skip, state):
        items = self.desc['items']
        top = self.cy / self.F + .02 if not self.desc.get('out') else 0.
        for i in order:
            it = items[i]
            if it['id'] in skip:
                continue
            r = random.Random(int(self.desc.get('seed', 1)) * 7919 + i)
            ink.calls = (i + 1) * 100003      # each thing's pen noise is its own: leaving one out keeps every other line still
            if it.get('at') == 'ceil' and top:
                it = dict(it, top=top + (.1 if it['kind'] == 'pipe' else 0), drop=.45 + top)
            box = kit.draw(ink, it['kind'], float(it.get('x', 0)) * self.F, self.gy, self.F, r, it, (state or {}).get(it['id']))
            if box:
                self.boxes[it['id']] = box

    def shadows(self, img, skip=()):
        """A soft contact shadow under every standing thing (the references' things sit on the floor, ours floated)."""
        F, gy = self.F, self.gy
        m = np.zeros(img.shape[:2], np.float32)
        for it in self.desc['items']:
            b = self.boxes.get(it['id'])
            if not b or it['id'] in skip or it.get('at', 'floor') != 'floor':
                continue
            sp = kit.item(it['kind']) or {}
            if sp.get('door'):
                continue
            w = (b[2] - b[0]) / 2
            cv2.ellipse(m, (int((b[0] + b[2]) / 2), int(gy + F * .012)), (int(w * 1.08), int(F * (.03 + .05 * float(sp.get('depth') or .4)))), 0, 0, 360, 1., -1)
        if m.any():
            m = cv2.GaussianBlur(m, (0, 0), F * .025)
            img[:] = np.clip(img.astype(np.float32) * (1 - .32 * m[..., None]), 0, 255).astype(np.uint8)

    def grade_colour(self, img):
        """The set's palette pull and tint alone (no wall shade, no grain): for floors, ceilings and things drawn apart."""
        d = self.desc
        f = img.astype(np.float32)
        grey = f.mean(2, keepdims=True)
        f = f + (grey - f) * GRADE_DESAT
        tint = (1., 1., 1.) if d.get('out') else MOODS.get(d.get('template'), (.95, .99, 1.04))
        f *= np.float32(tint)
        return np.clip(f, 0, 255).astype(np.uint8)

    def grade(self, img):
        """One palette per place: colours pulled towards their grey, the place's tint, the upper wall in the ceiling's shade, a
        fine paper grain (all per pixel and fixed, so a thing's sprite and the picture without it still match)."""
        d = self.desc
        f = img.astype(np.float32)
        grey = f.mean(2, keepdims=True)
        f = f + (grey - f) * GRADE_DESAT
        tint = (1., 1., 1.) if d.get('out') else MOODS.get(d.get('template'), (.95, .99, 1.04))
        if d.get('out') and d.get('sky') == 'night':
            tint = (1.12, .95, .85)
        elif d.get('out') and d.get('sky') == 'dusk':
            tint = (.9, .96, 1.08)
        f *= np.float32(tint)
        if not d.get('out'):
            H = img.shape[0]
            ramp = np.ones(H, np.float32)
            top = int(self.gy * .55)
            ramp[:top] = np.linspace(.8, 1., top)
            f *= ramp[:, None, None]
        if not hasattr(self, 'grain'):
            self.grain = np.random.default_rng(9).normal(0, 2.2, img.shape[:2]).astype(np.float32)
        f += self.grain[..., None]
        return np.clip(f, 0, 255).astype(np.uint8)

    def light(self, img):
        d = self.desc
        sky = d.get('sky')
        amb = float(d.get('ambient', .8))
        if d.get('out'):
            amb = dict(day=1., dusk=.88, night=.5).get(sky, 1.)
        if amb >= .99:
            return img
        H, W = img.shape[:2]
        yy, xx = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
        acc = np.zeros_like(xx)
        for it in d['items']:
            sp = kit.item(it['kind']) or {}
            reach = float(sp.get('light') or 0)
            if not reach or it.get('on', 1) == 0:
                continue
            if d.get('out') and sky == 'day':
                continue
            box = self.boxes.get(it['id'])
            if not box:
                continue
            cx = (box[0] + box[2]) / 2
            cy = box[3] + self.F * .25 if it.get('at') == 'ceil' else (box[1] + box[3]) / 2
            rad = self.F * reach
            dd = np.sqrt(((xx - cx) / rad) ** 2 + ((yy - cy) / (rad * .85)) ** 2)
            acc += (.8 if it.get('at') == 'ceil' else 1.) * np.clip(1 - dd, 0, 1) ** 1.6
        acc = cv2.resize(acc, (W, H), interpolation=cv2.INTER_LINEAR)
        L = np.clip(amb + acc * (1.05 - amb), 0, 1.12)
        warm = np.stack([L * .94, L * .98, L * 1.03], -1)
        return np.clip(img.astype(np.float32) * warm, 0, 255).astype(np.uint8)

    def item_at(self, kinds=(), prefer_named=True, avoid=()):
        """The first item of one of these kinds (a named one first), else None."""
        items = [it for it in self.desc['items'] if it['id'] not in avoid]
        for it in sorted(items, key=lambda it: not it.get('named')):
            if it['kind'] in kinds:
                return it
        return None

    def centre_of(self, it):
        self.render()
        b = self.boxes.get(it['id'])
        return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if b else (self.Wpx / 2, self.gy)


# ------------------------------------------------------------------ pictures of a set

def side(st, Wp, Hp, cx, zoom=1., skip=(), noshadow=()):
    """A side-view picture centred on world x `cx`; (image, k, ox, oy) with plate = world * k + (ox, oy)."""
    world = st.render(skip, noshadow=noshadow)
    k = float(zoom) * Hp / st.Hw
    floor_at = st.gy / st.Hw if zoom <= 1.001 else min(.93, max(st.gy / st.Hw, .9))
    oy = floor_at * Hp - st.gy * k
    oy = min(0., max(Hp - st.Hw * k, oy))
    ox = Wp / 2 - cx * k
    ox = min(0., max(Wp - st.Wpx * k, ox))
    m = np.float32([[k, 0, ox], [0, k, oy]])
    img = cv2.warpAffine(world, m, (Wp, Hp), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return vignette(img, st), k, ox, oy


VIG = {}


def vignette(img, st, strength=None):
    """The references' soft dark corners (stronger in dim places): it holds the eye on the middle where the hero stands."""
    H, W = img.shape[:2]
    amb = float(st.desc.get('ambient', .8)) if not st.desc.get('out') else 1.
    k = strength if strength is not None else (.34 if amb < .6 else .24)
    key = (H, W, k)
    if key not in VIG:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * .62)) ** 2 + ((yy - H * .46) / (H * .72)) ** 2)
        VIG[key] = (1 - k * np.clip(d - .45, 0, 1) ** 1.5 / .55 ** 1.5).astype(np.float32)[..., None]
    return np.clip(img.astype(np.float32) * VIG[key], 0, 255).astype(np.uint8)


def side_scales(st, Wp, Hp, k, ox, oy, folder=None, stem=None, cx=0, zoom=1.):
    person = .92 * st.F * k / Hp
    floor = (st.gy * k + oy) / Hp
    objects = []
    st.render()
    for it in st.desc['items']:
        b = st.boxes.get(it['id'])
        sp = kit.item(it['kind']) or {}
        if not b or it.get('at') == 'ceil':
            continue
        x0, y0, x1, y1 = b[0] * k + ox, b[1] * k + oy, b[2] * k + ox, b[3] * k + oy
        if x1 < 0 or x0 > Wp or (x1 - x0) * (y1 - y0) < Wp * Hp * .002:
            continue
        name = 'door' if sp.get('door') else kit.names_of(it['kind'])[0]
        box = [round(max(0., min(1., v)), 4) for v in (x0 / Wp, y0 / Hp, x1 / Wp, y1 / Hp)]
        obj = dict(name=name[:20], box=box, kind=it['kind'], id=it['id'])
        if (sp.get('move') or it.get('fall')) and folder and stem and 0 <= x0 and x1 <= Wp:
            sprite = cut(st, Wp, Hp, cx, zoom, it['id'], (x0, y0, x1, y1), folder, stem)
            if sprite:
                obj.update(sprite)
        objects.append(obj)
    order = sorted(objects, key=lambda o: (o['name'] != 'door', -(o['box'][2] - o['box'][0]) * (o['box'][3] - o['box'][1])))
    return dict(view='eye_level', person=round(person, 4), floor=round(floor, 4) if .5 <= floor <= 1 else None, people=0, objects=order[:12], drawn=True)


def cut(st, Wp, Hp, cx, zoom, iid, box, folder, stem):
    """The thing alone (BGRA sprite) and the picture without it: a push moves the drawing itself, the wall behind is
    really there (the painted plates needed GrabCut and inpainting, 24 Nov)."""
    a, k, ox, oy = side(st, Wp, Hp, cx, zoom, noshadow=(iid,))      # the thing alone, not its shadow on the floor (26 Nov)
    b, _, _, _ = side(st, Wp, Hp, cx, zoom, skip=(iid,))
    diff = (np.abs(a.astype(np.int16) - b.astype(np.int16)).max(2) > 10).astype(np.uint8) * 255
    diff = cv2.morphologyEx(diff, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    ys, xs = np.where(diff > 0)
    if not len(xs):
        return None
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    alpha = cv2.GaussianBlur(cv2.dilate(diff, np.ones((3, 3), np.uint8)), (3, 3), 0)
    sprite = np.dstack([a[y0:y1, x0:x1], alpha[y0:y1, x0:x1]])
    sp, cl = Path(folder) / f'{stem}-cut-{iid}.png', Path(folder) / f'{stem}-without-{iid}.png'
    cv2.imwrite(str(sp), sprite)
    cv2.imwrite(str(cl), b)
    return dict(sprite=str(sp), clean=str(cl), sprite_box=[round(float(v), 4) for v in (x0 / Wp, y0 / Hp, x1 / Wp, y1 / Hp)])


def flat_on_wall(kind):
    """Tall, shallow things that stand against a wall (a bookcase, a fridge, a rack) read right painted on a side wall in
    perspective; low deep ones (a sofa, a table, a cart) looked like posters there (26 Nov) and stand up as figures."""
    sp = kit.item(kind) or {}
    if sp.get('door') or sp.get('at', 'floor') != 'floor':
        return True
    return float(sp.get('h', 1.)) >= .9 and float(sp.get('depth') or .5) <= .6


def sprite_of(st, it, scale=1.):
    """One thing of the set alone, graded like the set, drawn at `scale` (lines keep their pen width): (BGRA, base y)."""
    key = ('sprite', it['id'], round(scale, 3))
    if key in st.cache:
        return st.cache[key]
    F = st.F * scale
    sp = kit.item(it['kind']) or {}
    w, h = float(it.get('w', sp.get('w', 1.))) * F, float(sp.get('h', 1.)) * F
    pad = int(F * .3)
    Wc, Hc = int(w + 2 * pad), int(h + 2 * pad)
    gy = Hc - pad
    out = []
    for bg in (0, 255):
        c = np.full((Hc, Wc, 3), bg, np.uint8)
        r = random.Random(int(st.desc.get('seed', 1)) * 7919 + (st.desc['items'].index(it) if it in st.desc['items'] else 99))
        kit.draw(Ink(c, 1., seed=11, weight=INK_WEIGHT), it['kind'], pad, gy, F, r, dict(it, x=0), None)
        out.append(c.astype(np.float32))
    alpha = np.clip(1 - (out[1] - out[0]).mean(2) / 255., 0, 1)
    colour = np.where(alpha[..., None] > .02, out[0] / np.maximum(alpha[..., None], .02), 0)
    img = st.grade_colour(np.clip(colour, 0, 255).astype(np.uint8))
    rgba = np.dstack([img, (alpha * 255).astype(np.uint8)])
    st.cache[key] = (rgba, gy)
    return st.cache[key]


def paste(out, rgba, x_mid, y_bot, k):
    if k <= 0.02:
        return
    h, w = rgba.shape[:2]
    rs = cv2.resize(rgba, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    x0, y0 = int(x_mid - rs.shape[1] / 2), int(y_bot - rs.shape[0])
    H, W = out.shape[:2]
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + rs.shape[1]), min(H, y0 + rs.shape[0])
    if xa >= xb or ya >= yb:
        return
    part = rs[ya - y0:yb - y0, xa - x0:xb - x0].astype(np.float32)
    a = part[..., 3:] / 255.
    out[ya:yb, xa:xb] = (out[ya:yb, xa:xb] * (1 - a) + part[..., :3] * a).astype(np.uint8)


def corridor(st, Wp, Hp, cx, vp=(.5, .42), s=.3, ceiling=True):
    """One-point perspective down the room. The far wall faces the camera with everything on it; the side walls are drawn
    wall strips warped onto the converging planes with only what hangs on them or stands flat against them; the low
    things in front of the side walls stand upright on the floor, smaller with distance (26 Nov: sofas and tables
    sheared flat on the side walls looked like posters, worst in the corners). Floor, ceiling, every thing and the
    corner shadows get the set's own grade."""
    full = st.render()
    gy, F = st.gy, st.F
    standing = [it for it in st.desc['items'] if it.get('at', 'floor') == 'floor' and not flat_on_wall(it['kind'])]
    walls = st.render(skip=tuple(it['id'] for it in standing))
    out = np.zeros((Hp, Wp, 3), np.uint8)
    yt, yf = -.08 * Hp, 1.14 * Hp
    V = (vp[0] * Wp, vp[1] * Hp)
    b = lambda p: (V[0] + s * (p[0] - V[0]), V[1] + s * (p[1] - V[1]))
    NTL, NTR, NBR, NBL = (0., yt), (float(Wp), yt), (float(Wp), yf), (0., yf)
    BTL, BTR, BBR, BBL = b(NTL), b(NTR), b(NBR), b(NBL)
    wall = hexbgr(st.desc.get('wall_colour') or '#C9C0AE')
    fl = dict(tiles='#C9C2B6', wood='#A9805A', concrete='#A8A39A', carpet='#8C7F78', lino='#BDB7A6').get(st.desc.get('floor'), '#C0B8AA')
    fc = hexbgr(fl)
    ink = Ink(out, 1., seed=31, weight=INK_WEIGHT)
    ceil_c = shade(wall, .55)
    cv2.fillPoly(out, [np.int32([NTL, NTR, BTR, BTL])], ceil_c)
    cv2.fillPoly(out, [np.int32([NBL, NBR, BBR, BBL])], fc)
    # the floor darker far away and lighter near the camera, its lines run to the vanishing point
    yy = np.arange(Hp, dtype=np.float32)[:, None, None]
    ramp = np.clip(.86 + .2 * (yy - BBL[1]) / max(1., yf - BBL[1]), .86, 1.06)
    fmask = np.zeros((Hp, Wp), np.uint8)
    cv2.fillPoly(fmask, [np.int32([NBL, NBR, BBR, BBL])], 1)
    out[:] = np.where(fmask[..., None] > 0, np.clip(out * ramp, 0, 255), out).astype(np.uint8)
    if st.desc.get('floor') == 'wood':
        for k in range(-9, 10):
            xn = Wp / 2 + k * Wp * .09
            ink.line((xn, yf), b((xn, yf)), shade(fc, .8), max(1., F * .005))
    else:
        for k in range(-6, 7):
            xn = Wp / 2 + k * Wp * .14
            ink.line((xn, yf), b((xn, yf)), shade(fc, .86), max(1., F * .005))
        m = 1.
        while m > s + .02:
            y = V[1] + m * (yf - V[1])
            ink.line((V[0] + m * (0 - V[0]), y), (V[0] + m * (Wp - V[0]), y), shade(fc, .86), max(1., F * .005))
            m *= .78
    out = st.grade_colour(out)
    L = min(st.Wpx * .45, gy * 2.4)
    xl0 = max(0., cx - L * 1.05)
    xr0 = min(st.Wpx - L, cx + L * .05)
    wb = gy * Wp / (yf - yt)
    xb0 = min(max(0., cx - wb / 2), st.Wpx - wb)

    def warp(src, dst, world):
        M = cv2.getPerspectiveTransform(np.float32(src), np.float32(dst))
        w = cv2.warpPerspective(world, M, (Wp, Hp), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        mask = np.zeros((Hp, Wp), np.uint8)
        cv2.fillPoly(mask, [np.int32(dst)], 255)
        out[mask > 0] = w[mask > 0]
        return M

    warp([(xb0, 0), (xb0 + wb, 0), (xb0 + wb, gy), (xb0, gy)], [BTL, BTR, BBR, BBL], full)
    Ml = warp([(xl0, 0), (xl0 + L, 0), (xl0 + L, gy), (xl0, gy)], [NTL, BTL, BBL, NBL], walls)
    Mr = warp([(xr0, 0), (xr0 + L, 0), (xr0 + L, gy), (xr0, gy)], [BTR, NTR, NBR, BBR], walls)
    # corner and floor-line shadows: where two planes meet the light does not reach
    ao = np.zeros((Hp, Wp), np.float32)
    lw = max(2, int(F * .05))
    for a_, c_ in ((NBL, BBL), (NBR, BBR), (BTL, BBL), (BTR, BBR)):
        cv2.line(ao, (int(a_[0]), int(a_[1])), (int(c_[0]), int(c_[1])), 1., lw)
    cv2.line(ao, (int(BBL[0]), int(BBL[1])), (int(BBR[0]), int(BBR[1])), 1., lw)
    ao = cv2.GaussianBlur(ao, (0, 0), F * .06)
    out = np.clip(out.astype(np.float32) * (1 - .3 * np.clip(ao, 0, 1)[..., None]), 0, 255).astype(np.uint8)

    def project(M, x, y):
        v = M @ np.array([x, y, 1.], np.float64)
        return v[0] / v[2], v[1] / v[2]

    # the low things standing in front of the side walls, far ones first
    figs = []
    for it in standing:
        box = st.boxes.get(it['id'])
        if not box:
            continue
        mid = (box[0] + box[2]) / 2
        for M, x0, side in ((Ml, xl0, 1), (Mr, xr0, -1)):
            if x0 <= mid <= x0 + L:
                bx, by = project(M, mid, gy)
                tx, ty = project(M, mid, 0)
                k = (by - ty) / gy
                depth = float((kit.item(it['kind']) or {}).get('depth') or .5)
                figs.append((k, it, bx + side * depth * F * k * .55, by + depth * F * k * .12))
    for k, it, x, y in sorted(figs, key=lambda f: f[0]):
        if k > .85 or y > Hp * 1.02:
            continue        # right at the camera a thing is only a blurred edge; the references leave that space free
        rgba, gyc = sprite_of(st, it)
        shadow = np.zeros((Hp, Wp), np.float32)
        wpx = (st.boxes[it['id']][2] - st.boxes[it['id']][0]) * k
        cv2.ellipse(shadow, (int(x), int(y)), (max(1, int(wpx * .55)), max(1, int(F * k * .06))), 0, 0, 360, 1., -1)
        shadow = cv2.GaussianBlur(shadow, (0, 0), max(1., F * k * .03))
        out = np.clip(out.astype(np.float32) * (1 - .3 * shadow[..., None]), 0, 255).astype(np.uint8)
        paste(out, rgba, x, y + (rgba.shape[0] - gyc) * k, k)
    if ceiling and not st.desc.get('out'):
        m = .85
        while m > s + .05:
            y0 = V[1] + m * (yt - V[1])
            w = Wp * m * .12
            ink.poly([(V[0] - w, y0), (V[0] + w, y0), (V[0] + w * .9, y0 + Hp * .012 * m), (V[0] - w * .9, y0 + Hp * .012 * m)], (232, 246, 250), INK, max(1., F * .006))
            m *= .62
    lw = F * .012
    for a, c in ((NTL, BTL), (NTR, BTR), (NBL, BBL), (NBR, BBR)):
        ink.line(a, c, INK, lw)
    ink.polyline([BTL, BTR, BBR, BBL], INK, lw, closed=True)
    # a person a little way in: the scale there
    m = .6
    floor = (V[1] + m * (yf - V[1])) / Hp
    person = m * (yf - yt) * (.92 * F / gy) / Hp
    out = vignette(out, st)
    return out, dict(view='eye_level', person=round(person, 4), floor=round(floor, 4), people=0, objects=[], drawn=True)


ISLAND = {'table', 'coffee_table', 'chair', 'stool', 'bed', 'hospital_bed', 'bunk_bed', 'sofa', 'armchair', 'desk', 'school_desk', 'office_chair', 'cart', 'rug',
          'crate_stack', 'pallet_boxes', 'cardboard_box', 'crate_wood', 'lab_bench', 'workbench', 'basket', 'wheelchair', 'bench_in', 'luggage', 'car', 'tent',
          'campfire', 'bench', 'hay', 'log', 'rock', 'umbrella', 'freezer_chest', 'fruit_crates', 'checkout', 'cinema_seats', 'plane_seats', 'bus_seats', 'gym_treadmill'}


def top(st, Wp, Hp, cx):
    """A floor plan: the back wall along the top, things that stand against it there, the free-standing ones (tables,
    beds, carts) out in the room, each in its own colour with a lighter top."""
    world = st.render()
    F = st.F
    span = min(st.Wpx, F * (6.5 if Wp >= Hp else 3.6))
    x0w = min(max(0., cx - span / 2), st.Wpx - span)
    q = Wp / span
    base = hexbgr(dict(tiles='#C9C2B6', wood='#A9805A', concrete='#A8A39A', carpet='#8C7F78', lino='#BDB7A6', grass='#7FAA55', road='#55585C',
                       sand='#E2CC94', snow='#F1F4F6', dirt='#9C7A55', deck='#A9805A').get(st.desc.get('floor') or st.desc.get('ground'), '#C0B8AA'))
    out = np.zeros((Hp, Wp, 3), np.uint8)
    out[:] = base
    ink = Ink(out, 1., seed=41)
    s = F * .45 * q
    y = 0.
    while y < Hp:
        ink.line((0, y), (Wp, y), shade(base, .9), max(1., F * .005))
        y += s
    x = 0.
    while x < Wp:
        ink.line((x, 0), (x, Hp), shade(base, .9), max(1., F * .005))
        x += s
    band = Hp * .08
    if not st.desc.get('out'):
        ink.box(-5, -5, Wp + 5, band, shade(hexbgr(st.desc.get('wall_colour') or '#C9C0AE'), .62), F * .014)
    k = 0
    for it in st.desc['items']:
        sp = kit.item(it['kind']) or {}
        b = st.boxes.get(it['id'])
        if not b or it.get('at') != 'floor':
            continue
        xa, xb = (b[0] - x0w) * q, (b[2] - x0w) * q
        if xb < 0 or xa > Wp:
            continue
        if sp.get('door'):
            ink.box(xa, -5, xb, band + 2, shade(base, 1.05), 0)
            ink.ellipse((xa, band), (xb - xa, xb - xa), 0, INK, F * .01, 0, 90)
            ink.line((xa, band), (xa, band + (xb - xa)), INK, F * .012)
            continue
        depth = max(.35, float(sp.get('depth') or .5)) * F * q
        reg = world[int(max(0, b[1])):int(b[3]), int(max(0, b[0])):int(b[2])]
        col = tuple(int(v) for v in np.median(reg.reshape(-1, 3), 0)) if reg.size else (150, 150, 150)
        y0 = band + F * .04 * q
        if it['kind'] in ISLAND:
            y0 = band + F * q * (.9 + .5 * (k % 3))
            k += 1
        y0 = min(y0, Hp - depth - F * .05 * q)
        ink.box(xa, y0, xb, y0 + depth, col, F * .014)
        ink.box(xa + (xb - xa) * .1, y0 + depth * .12, xb - (xb - xa) * .1, y0 + depth * .78, shade(col, 1.12), F * .006)
    person = .92 * F * q / Hp
    return out, dict(view='top_down', person=round(min(.6, person), 4), floor=None, people=0, objects=[], drawn=True)


def insert(st, Wp, Hp, it):
    """One thing of the place large in the frame (the object close-ups)."""
    st.render()
    b = st.boxes.get(it['id'])
    if not b:
        return None
    h = max(b[3] - b[1], (b[2] - b[0]) * Hp / Wp)
    zoom = max(1.4, min(6., .62 * Hp / max(1., h)))
    k = zoom * Hp / st.Hw
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    ox, oy = Wp / 2 - cx * k, Hp * .5 - cy * k
    m = np.float32([[k, 0, ox], [0, k, oy]])
    img = cv2.warpAffine(st.render(), m, (Wp, Hp), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    # the thing sharp, the room behind it a little soft
    mask = np.zeros((Hp, Wp), np.float32)
    x0, y0, x1, y1 = [int(v) for v in (b[0] * k + ox, b[1] * k + oy, b[2] * k + ox, b[3] * k + oy)]
    pad = int(Hp * .04)
    cv2.rectangle(mask, (x0 - pad, y0 - pad), (x1 + pad, y1 + pad), 1., -1)
    mask = cv2.GaussianBlur(mask, (0, 0), Hp * .03)[..., None]
    soft = cv2.GaussianBlur(img, (0, 0), Hp * .006)
    return vignette((img * mask + soft * (1 - mask) * .92).astype(np.uint8), st)


def thing_picture(st, Wp, Hp, kind):
    """A thing the place does not show elsewhere, large in front of its own place, softly out of focus behind."""
    if not kit.item(kind):
        return None
    bg, _, _, _ = side(st, Wp, Hp, st.Wpx / 2, 1.5)
    bg = (cv2.GaussianBlur(bg, (0, 0), Hp * .01).astype(np.float32) * .88).astype(np.uint8)
    it = dict(kind=kind, id='thing-' + kind, at='floor', x=0)
    sp = kit.item(kind)
    k = min(.62 * Hp / (float(sp.get('h', 1.)) * st.F), .7 * Wp / (float(sp.get('w', 1.)) * st.F))
    rgba, gyc = sprite_of(st, it, k)
    h, w = rgba.shape[:2]
    core_w = max(1., w - st.F * k * .6)
    floor = Hp * .86
    shadow = np.zeros((Hp, Wp), np.float32)
    cv2.ellipse(shadow, (Wp // 2, int(floor)), (int(core_w * .55), int(st.F * k * .05) + 2), 0, 0, 360, 1., -1)
    shadow = cv2.GaussianBlur(shadow, (0, 0), Hp * .01)
    out = np.clip(bg.astype(np.float32) * (1 - .35 * shadow[..., None]), 0, 255).astype(np.uint8)
    paste(out, rgba, Wp / 2, floor + (h - gyc), 1.)
    return vignette(out, st)


# ------------------------------------------------------------------ the studio's request

def orient_of(size):
    return 'portrait' if size[1] > size[0] else 'landscape'


def find_focus(st, focus, used):
    import stickman_places as places
    kinds = places.kinds_in(focus or '', out=bool(st.desc.get('out')))
    for k in kinds:
        it = next((x for x in st.desc['items'] if x['kind'] == k and x['id'] not in used), None) or next((x for x in st.desc['items'] if x['kind'] == k), None)
        if it:
            return it
    return None


def build(req):
    """{folder, size:[w, h], learned, places:{pid: desc}, jobs:[{key, file, what, place, focus?, mode?, item?}]} ->
    {images:{key: file}, scales:{key: scale}, failed:[key]}"""
    kit.load_learned(req.get('learned'))
    folder = Path(req['folder'])
    folder.mkdir(parents=True, exist_ok=True)
    Wp, Hp = [int(v) for v in req['size']]
    orient = orient_of((Wp, Hp))
    sets = {pid: Set(desc, Hp, orient) for pid, desc in (req.get('places') or {}).items()}
    images, scales, failed = {}, {}, []
    used = {}
    modes = ('section', 'corridor', 'low', 'corner', 'section')
    for n, job in enumerate(req.get('jobs') or []):
        st = sets.get(job['place'])
        if st is None:
            failed.append(job['key'])
            continue
        out = Path(job['file'])
        stem = out.stem
        try:
            what = job.get('what', 'place')
            mine = used.setdefault(job['place'], set())
            if what == 'place':
                named = [it for it in st.desc['items'] if it.get('named') and it.get('at') == 'floor']
                st.render()
                if named:
                    cs = [st.centre_of(it)[0] for it in named]
                    cx = (min(cs) + max(cs)) / 2
                else:
                    cx = st.Wpx / 2
                img, k, ox, oy = side(st, Wp, Hp, cx, 1.)
                sc = side_scales(st, Wp, Hp, k, ox, oy, folder, stem, cx, 1.)
            elif what == 'top':
                img, sc = top(st, Wp, Hp, st.Wpx / 2)
            elif what == 'thing':
                img = thing_picture(st, Wp, Hp, job['item'])
                if img is None:
                    failed.append(job['key'])
                    continue
                sc = None
            elif what == 'insert':
                it = find_focus(st, job.get('focus'), mine) if job.get('focus') else None
                if it is None and job.get('item'):
                    it = next((x for x in st.desc['items'] if x['kind'] == job['item']), None)
                if it is None:
                    failed.append(job['key'])
                    continue
                img = insert(st, Wp, Hp, it)
                sc = None
            else:
                it = find_focus(st, job.get('focus'), mine)
                mode = job.get('mode') or modes[n % len(modes)]
                if st.desc.get('out') and mode in ('corridor', 'corner'):
                    mode = 'section'
                if it is None:
                    cands = [x for x in st.desc['items'] if x.get('at') == 'floor' and x['id'] not in mine and x['kind'] not in BLOCKERS] or st.desc['items']
                    it = random.Random(n * 31 + len(mine)).choice(cands)
                mine.add(it['id'])
                cx = st.centre_of(it)[0]
                if mode == 'corridor':
                    img, sc = corridor(st, Wp, Hp, cx)
                elif mode == 'corner':
                    img, sc = corridor(st, Wp, Hp, cx, vp=(.82, .42), s=.52)
                else:
                    zoom = 1.3 if mode == 'section' else 1.15
                    img, k, ox, oy = side(st, Wp, Hp, cx, zoom)
                    sc = side_scales(st, Wp, Hp, k, ox, oy, folder, stem, cx, zoom)
            cv2.imwrite(str(out), img)
            images[job['key']] = str(out)
            if sc:
                scales[job['key']] = sc
        except Exception as error:      # one picture that fails leaves the others (and FLUX can still paint it)
            print(f'{job["key"]}: {error}', file=sys.stderr)
            failed.append(job['key'])
    return dict(images=images, scales=scales, failed=failed)


def item_picture(req):
    """One kit or learned thing alone on paper (the check of a drawing the local model made, a held tool on white)."""
    kit.load_learned(req.get('learned'))
    spec = req.get('spec')
    F = 300.
    W, H = 640, 640
    img = np.full((H, W, 3), (255, 255, 255) if req.get('white') else (226, 232, 236), np.uint8)
    ink = Ink(img, 1., seed=5, weight=INK_WEIGHT)
    if spec and spec.get('arch'):
        sp = kit.arch_item(spec)
        scale = 480 / max(sp['w'] * F, sp['h'] * F)       # fill the picture: a jar is as readable as a fridge
        it = dict(sp, w=sp['w'] * scale, h=sp['h'] * scale, at='floor')
        sp['draw'](ink, W / 2 - it['w'] * F / 2, H * .5 + it['h'] * F / 2, F, random.Random(1), it, None)
    elif spec:
        sp = dict(spec, parts=[tuple(p) for p in spec['parts']])
        scale = min(1., 520 / max(sp['w'] * F, sp['h'] * F))
        kit.draw_spec(ink, sp, W / 2 - sp['w'] * F * scale / 2, H * .5 + sp['h'] * F * scale / 2, F, random.Random(1), [], scale)
    else:
        sp = kit.item(req['kind']) or {}
        f = min(500 / float(sp.get('w', 1.)), 500 / float(sp.get('h', 1.)), 900.)
        kit.draw(ink, req['kind'], W / 2 - float(sp.get('w', 1.)) * f / 2, H / 2 + float(sp.get('h', 1.)) * f / 2, f, random.Random(1), dict(at='floor'))
    cv2.imwrite(req['output'], img)
    return dict(output=req['output'])


def toon(img, ref=None, colours=10):
    """A painted (FLUX) close-up redrawn in the sets' look (owner, 30 Nov: [request]): flat colour
    areas and a dark outline round them."""
    import cv2
    h, w = img.shape[:2]
    k = 960 / max(h, w)
    small = cv2.resize(img, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else img.copy()
    for _ in range(3):
        small = cv2.bilateralFilter(small, 9, 60, 9)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
    # (a pull towards the place's colours made the close-ups grey and muddy: the object keeps its own colours)
    flat = lab.reshape(-1, 3)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.)
    _, lbl, cen = cv2.kmeans(flat, colours, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    q = cen[lbl.flatten()].reshape(lab.shape)
    q = cv2.cvtColor(np.clip(q, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    q = cv2.medianBlur(q, 5)
    grey = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(grey, 30, 90)
    edges = cv2.dilate(edges, np.ones((2, 2), np.uint8), iterations=1)
    edges = cv2.GaussianBlur(edges, (3, 3), 0)
    a = (edges.astype(np.float32) / 255.)[..., None] * .55
    q = (q.astype(np.float32) * (1 - a) + np.array(INK, np.float32) * a).astype(np.uint8)
    hsv = cv2.cvtColor(q, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.minimum(255, hsv[..., 1] * 1.08)
    q = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)
    return cv2.resize(q, (w, h), interpolation=cv2.INTER_CUBIC) if k < 1 else q


def toon_files(req):
    import cv2
    done = []
    for f, ref in req.get('files') or []:
        img = cv2.imread(f)
        if img is None:
            continue
        r = cv2.imread(ref) if ref else None
        cv2.imwrite(f, toon(img, r))
        done.append(f)
    return dict(done=done)


if __name__ == '__main__':
    command, path = sys.argv[1], sys.argv[2]
    req = json.loads(Path(path).read_text())
    print(json.dumps(build(req) if command == 'build' else toon_files(req) if command == 'toon' else item_picture(req)))

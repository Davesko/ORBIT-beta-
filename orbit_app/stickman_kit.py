"""The drawn sets' kit (owner, 25 Nov: [request]).

Every thing a place can hold, seen from the side, sized in F (the height of the stickman rig's size unit, ~ one adult):
- SPEC items are written in a small drawing language (also the language the local model answers in when it has to draw
  a thing the kit does not have, stickman_set.learn): parts in the item's own box, x 0..1 left to right, y 0..1 top to
  bottom. ('R', x0, y0, x1, y1, colour[, k]) box · ('P', [x, y, x, y, ...], colour[, k]) polygon · ('C', cx, cy, r, colour[, k])
  circle, r in item widths · ('E', cx, cy, rx, ry, colour[, k]) ellipse · ('L', x0, y0, x1, y1[, colour[, k]]) line ·
  ('A', cx, cy, rx, ry, start, end[, colour[, k]]) arc · ('T', cx, cy, size, text[, colour]) label · ('G', x0, y0, x1, y1,
  rows, goods) a shelf full of goods. k scales the outline (0 = no outline). A colour is '@0'.. (the item's chosen tone),
  a PAL name, '#rrggbb' or 'ink'.
- PROC items are drawn by code (racks, doors, lights, trees, buildings, cars...).
Every item: w, h (F), at ('floor' | 'wall' with y = bottom above the floor | 'ceil'), names (the words a story uses for
it), tones, move (a person can push it), light (a light pool reach in F), depth (top view, F).
"""
import json
import math
import random
import re
from pathlib import Path

INK = (34, 34, 38)      # the same ink as stickman_ink (kept here so the kit imports without OpenCV)

PAL = dict(
    ink='#222226', white='#ECEAE4', paper='#E8E4DA', cream='#E9DFC8', grey='#8E9399', light_grey='#B9BDC1', dark_grey='#4E5358',
    metal='#5B6066', steel='#9AA3AA', chrome='#C9CED2', black='#2A2B2E', glass='#8FA6B2', glass_dark='#5F7682', screen='#2E3B45',
    screen_on='#7FC8D8', wood='#A9784C', dark_wood='#6E4B32', light_wood='#C9A06E', card='#B08A5C', card_dark='#8E6B45',
    red='#B23A2E', orange='#D9822B', yellow='#E3B52B', green='#4F8A55', dark_green='#2F6B45', teal='#2F7F86', blue='#3F6FA8',
    navy='#2E4366', purple='#7A5B95', pink='#D98AA0', brown='#7A5235', beige='#CDBB9A', olive='#7D8450', sky='#9CC3DD',
    upright='#3E5F9A', beam='#C9772E', exit='#2F7D4F', skin='#F1D3B5', water='#6FA4C8', leaf='#5E9A4E', leaf_dark='#3F7A3C',
    bark='#6B4A30', sand='#E2CC94', snow='#F1F4F6', rock='#8A8580', brick='#A8553F', roof='#8C3B2E', grass='#7FAA55',
    asphalt='#55585C', fire='#F0A23A', flame='#E8622C', gold='#D4A93C', brass='#B8924A', concrete='#A8A39A',
)
GOODS = dict(
    cans=('#C4473A', '#3F7FB5', '#E0B43C', '#5C9B5C', '#EDEDE6'), bottles=('#6FA4C8', '#8DB37A', '#C9A15A', '#B8D4E0'),
    jars=('#D9A54A', '#B5523E', '#C9C08A'), boxes=('#C4473A', '#3F7FB5', '#E0B43C', '#5C9B5C', '#EDEDE6', '#D9822B'),
    books=('#B23A2E', '#3F6FA8', '#4F8A55', '#E3B52B', '#7A5B95', '#6E4B32', '#2F7F86'), files=('#3F6FA8', '#E3B52B', '#B23A2E', '#ECEAE4'),
    clothes=('#B23A2E', '#3F6FA8', '#E3B52B', '#4F8A55', '#2A2B2E', '#D98AA0'), shoes=('#2A2B2E', '#7A5235', '#ECEAE4', '#B23A2E'),
    dishes=('#ECEAE4', '#B9BDC1', '#8FA6B2'), plants=('#5E9A4E', '#3F7A3C'), toys=('#B23A2E', '#3F6FA8', '#E3B52B', '#4F8A55'),
    tools=('#8E9399', '#B23A2E', '#E3B52B'), bags=('#C9A06E', '#ECEAE4', '#4F8A55'), cups=('#ECEAE4', '#B23A2E', '#3F6FA8'),
    paint=('#B23A2E', '#3F6FA8', '#E3B52B', '#4F8A55', '#ECEAE4'), meds=('#ECEAE4', '#3F6FA8', '#B23A2E'),
)


def hexbgr(h):
    h = h.lstrip('#')
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def mix(a, b, k):
    return tuple(int(a[i] * (1 - k) + b[i] * k) for i in range(3))


def colour(name, tone=()):
    if name is None:
        return None
    if isinstance(name, (tuple, list)):
        return tuple(name)
    name = str(name)
    if name.startswith('@'):
        try:
            name = tone[int(name[1:]) % len(tone)] if tone else 'grey'
        except ValueError:
            name = 'grey'
    if name == 'ink':
        return INK
    if name in PAL:
        name = PAL[name]
    if not name.startswith('#') or len(name) != 7:
        return hexbgr(PAL['grey'])
    try:
        return hexbgr(name)
    except ValueError:
        return hexbgr(PAL['grey'])


# ------------------------------------------------------------------ the drawing language

def draw_goods(ink, x0, y0, x1, y1, rows, kind, F, r, lw):
    tones = [hexbgr(c) for c in GOODS.get(kind, GOODS['boxes'])]
    rows = max(1, int(rows))
    rh = (y1 - y0) / rows
    for k in range(rows):
        by = y0 + rh * (k + 1)
        ink.line((x0 - F * .01, by), (x1 + F * .01, by), INK, lw * .9)
        cx = x0 + F * .02
        base = r.randrange(len(tones))
        while cx < x1 - F * .04:
            c = tones[(base + (r.random() < .25) * r.randrange(len(tones))) % len(tones)]
            if kind in ('cans', 'jars', 'cups', 'paint', 'meds'):
                w, h = F * r.uniform(.07, .1), min(rh * .78, F * .14)
                ink.box(cx, by - h, cx + w, by, c, lw * .5)
                ink.box(cx, by - h * .65, cx + w, by - h * .35, hexbgr(PAL['paper']), lw * .3)
            elif kind == 'bottles':
                w, h = F * .065, min(rh * .9, F * .24)
                ink.poly([(cx, by), (cx, by - h * .6), (cx + w * .32, by - h * .78), (cx + w * .32, by - h), (cx + w * .68, by - h),
                          (cx + w * .68, by - h * .78), (cx + w, by - h * .6), (cx + w, by)], c, INK, lw * .5)
            elif kind in ('books', 'files'):
                w, h = F * r.uniform(.035, .06), rh * r.uniform(.6, .88)
                ink.box(cx, by - h, cx + w, by, c, lw * .45)
                if r.random() < .5:
                    ink.line((cx + w * .2, by - h * .8), (cx + w * .8, by - h * .8), shade(c, 1.4), lw * .3)
            elif kind == 'clothes':
                w, h = F * .1, rh * .85
                ink.poly([(cx, by - h), (cx + w, by - h), (cx + w * .9, by), (cx + w * .1, by)], c, INK, lw * .45)
            elif kind == 'shoes':
                w, h = F * .13, F * .05
                ink.poly([(cx, by), (cx, by - h), (cx + w * .5, by - h), (cx + w, by - h * .3), (cx + w, by)], c, INK, lw * .45)
            elif kind == 'dishes':
                w, h = F * .12, F * .035
                ink.ellipse((cx + w / 2, by - h), (w / 2, h), 0, c)
                ink.ellipse((cx + w / 2, by - h), (w / 2, h), 0, INK, lw * .4)
            elif kind == 'plants':
                w = F * .12
                ink.box(cx + w * .25, by - F * .06, cx + w * .75, by, hexbgr(PAL['orange']), lw * .4)
                ink.circle((cx + w / 2, by - F * .1), F * .05, c)
            else:   # boxes, toys, tools, bags
                w, h = F * r.uniform(.12, .17), min(rh * .8, F * r.uniform(.12, .2))
                ink.box(cx, by - h, cx + w, by, c, lw * .5)
                ink.box(cx + w * .2, by - h * .75, cx + w * .8, by - h * .45, hexbgr(PAL['paper']), lw * .3)
            cx += w + F * r.uniform(.008, .025)


def draw_spec(ink, spec, x0, ybot, F, r, tone, scale=1.):
    w, h = spec['w'] * F * scale, spec['h'] * F * scale
    X = lambda u: x0 + float(u) * w
    Y = lambda v: ybot - h + float(v) * h
    lw = max(1.2, F * .011)
    for part in spec.get('parts') or ():
        try:
            kind = part[0]
            if kind == 'R':
                k = part[6] if len(part) > 6 else 1
                ink.poly([(X(part[1]), Y(part[2])), (X(part[3]), Y(part[2])), (X(part[3]), Y(part[4])), (X(part[1]), Y(part[4]))],
                         colour(part[5], tone), INK if k else None, lw * (k or 1))
            elif kind == 'P':
                xy = part[1]
                k = part[3] if len(part) > 3 else 1
                ink.poly([(X(xy[i]), Y(xy[i + 1])) for i in range(0, len(xy) - 1, 2)], colour(part[2], tone), INK if k else None, lw * (k or 1))
            elif kind == 'C':
                k = part[5] if len(part) > 5 else 1
                c, rad = (X(part[1]), Y(part[2])), float(part[3]) * w
                ink.circle(c, rad, colour(part[4], tone))
                if k:
                    ink.circle(c, rad, INK, lw * k)
            elif kind == 'E':
                k = part[6] if len(part) > 6 else 1
                c, ax = (X(part[1]), Y(part[2])), (float(part[3]) * w, float(part[4]) * h)
                ink.ellipse(c, ax, 0, colour(part[5], tone))
                if k:
                    ink.ellipse(c, ax, 0, INK, lw * k)
            elif kind == 'L':
                col = colour(part[5], tone) if len(part) > 5 and part[5] else INK
                k = part[6] if len(part) > 6 else 1
                ink.line((X(part[1]), Y(part[2])), (X(part[3]), Y(part[4])), col, lw * k)
            elif kind == 'A':
                col = colour(part[7], tone) if len(part) > 7 and part[7] else INK
                k = part[8] if len(part) > 8 else 1
                ink.ellipse((X(part[1]), Y(part[2])), (float(part[3]) * w, float(part[4]) * h), 0, col, lw * k, part[5], part[6])
            elif kind == 'T':
                col = colour(part[5], tone) if len(part) > 5 else INK
                ink.text(str(part[4])[:14], (X(part[1]), Y(part[2])), float(part[3]) * h, col, max(1, int(F * .008)))
            elif kind == 'G':
                draw_goods(ink, X(part[1]), Y(part[2]), X(part[3]), Y(part[4]), part[5], part[6], F, r, lw)
        except (IndexError, TypeError, ValueError):
            continue        # a learned drawing with a broken part keeps its other parts
    return (x0, ybot - h, x0 + w, ybot)


def S(w, h, names, parts, at='floor', tones=(), y=0., move=False, light=0., depth=None):
    return dict(w=w, h=h, names=tuple(names.split(',')) if isinstance(names, str) else tuple(names), parts=parts, at=at,
                tones=[list(t) for t in tones], y=y, move=move, light=light, depth=depth)


# ------------------------------------------------------------------ spec items (interiors)

SPEC = dict(
    # living room / home
    sofa=S(1.7, .6, 'sofa,couch,settee', [('R', .02, .38, .98, .82, '@0'), ('R', .07, 0, .93, .5, '@1'), ('R', 0, .3, .12, .86, '@1'),
          ('R', .88, .3, 1, .86, '@1'), ('L', .5, .5, .5, .82, 'ink', .6), ('L', .08, .86, .08, 1), ('L', .92, .86, .92, 1)],
          tones=[('purple', '#8E73A8'), ('teal', '#3E949B'), ('brown', '#946847'), ('olive', '#97A065'), ('navy', '#43597F')], move=True, depth=.55),
    armchair=S(.75, .62, 'armchair', [('R', .05, .36, .95, .8, '@0'), ('R', .12, 0, .88, .5, '@1'), ('R', 0, .3, .2, .85, '@1'),
          ('R', .8, .3, 1, .85, '@1'), ('L', .12, .85, .12, 1), ('L', .88, .85, .88, 1)], tones=[('#946847', '#A87A55'), ('#3E949B', '#2F7F86'), ('#B5523E', '#9C4434')], move=True, depth=.5),
    coffee_table=S(.9, .26, 'coffee table', [('R', 0, 0, 1, .22, '@0'), ('L', .08, .22, .08, 1, 'ink', 1.5), ('L', .92, .22, .92, 1, 'ink', 1.5),
          ('R', .3, -.25, .45, 0, 'cups'), ('R', .55, -.12, .8, 0, 'paper', .6)], tones=[('wood',), ('dark_wood',)], move=True, depth=.5),
    table=S(1.1, .42, 'table,dining table,kitchen table', [('R', 0, 0, 1, .12, '@0'), ('R', .05, .12, .1, 1, '@1'), ('R', .9, .12, .95, 1, '@1')],
          tones=[('wood', 'dark_wood'), ('light_wood', 'wood'), ('white', 'grey')], move=True, depth=.7),
    chair=S(.32, .5, 'chair,stool,seat', [('R', 0, 0, .14, 1, '@0'), ('R', 0, .5, 1, .6, '@0'), ('R', .86, .6, 1, 1, '@0'), ('R', .14, .5, .25, 1, '@0', 0)],
          tones=[('wood',), ('dark_wood',), ('red',), ('blue',), ('grey',)], move=True, depth=.3),
    stool=S(.28, .38, 'stool,bar stool', [('E', .5, .05, .5, .06, '@0'), ('L', .2, .08, .1, 1, 'ink', 1.4), ('L', .8, .08, .9, 1, 'ink', 1.4), ('L', .16, .6, .84, .6)],
          tones=[('red',), ('wood',), ('black',)], move=True, depth=.28),
    tv=S(.8, .5, 'tv,television,telly', [('R', 0, 0, 1, .92, 'black'), ('R', .05, .06, .95, .84, '@0', .5), ('L', .4, .92, .3, 1), ('L', .6, .92, .7, 1)],
         at='floor', tones=[('screen',), ('screen_on',)], depth=.2),
    tv_stand=S(1.2, .32, 'tv stand,sideboard', [('R', 0, 0, 1, .9, '@0'), ('L', .5, 0, .5, .9), ('C', .45, .45, .015, 'ink', 0), ('C', .55, .45, .015, 'ink', 0),
          ('L', .05, .9, .05, 1), ('L', .95, .9, .95, 1)], tones=[('dark_wood',), ('white',), ('wood',)], move=True, depth=.45),
    floor_lamp=S(.35, 1.25, 'lamp,floor lamp,standing lamp', [('P', [.1, .25, .9, .25, .75, 0, .25, 0], '@0'), ('L', .5, .25, .5, .97, 'ink', 1.4), ('E', .5, .98, .3, .02, 'ink')],
          tones=[('cream',), ('yellow',), ('beige',)], light=1.4, depth=.3),
    bookshelf=S(1., 1.45, 'bookshelf,bookcase,books', [('R', 0, 0, 1, 1, '@0'), ('R', .05, .03, .95, .97, '@1', .6),
          ('G', .06, .04, .94, .96, 5, 'books')], tones=[('dark_wood', '#5A3D29'), ('wood', '#8A6140'), ('white', '#CFCCC4')], depth=.35),
    rug=S(1.6, .05, 'rug,carpet', [('R', 0, .2, 1, 1, '@0', .6), ('L', .05, .6, .95, .6, '@1', .6)], tones=[('red', 'gold'), ('teal', 'cream'), ('beige', 'brown')], depth=1.),
    plant=S(.4, .75, 'plant,potted plant,houseplant,ficus', [('P', [.25, .7, .75, .7, .68, 1, .32, 1], 'orange'), ('C', .5, .4, .32, 'leaf'), ('C', .3, .55, .22, 'leaf_dark'),
          ('C', .7, .5, .24, 'leaf'), ('L', .5, .45, .5, .7, 'bark')], move=True, depth=.35),
    radiator=S(.8, .45, 'radiator,heater', [('R', 0, 0, 1, 1, 'white')] + [('L', .1 + k * .1, .08, .1 + k * .1, .92, 'light_grey', .8) for k in range(9)], at='wall', y=.08),
    fireplace=S(1.2, 1.05, 'fireplace,hearth', [('R', 0, 0, 1, .12, 'dark_wood'), ('R', .05, .12, .95, 1, 'brick'), ('R', .25, .4, .75, 1, 'black'),
          ('P', [.35, 1, .45, .65, .5, .8, .58, .6, .65, 1], 'flame', 0), ('P', [.42, 1, .5, .78, .57, 1], 'fire', 0)], light=1.8, depth=.4),
    picture=S(.55, .42, 'picture,painting,photo frame', [('R', 0, 0, 1, 1, 'gold'), ('R', .1, .1, .9, .9, '@0', .6), ('P', [.1, .9, .4, .45, .6, .7, .9, .4, .9, .9], '@1', 0)],
          at='wall', y=1.05, tones=[('sky', 'leaf'), ('cream', 'orange'), ('#C9D7E0', 'blue')]),
    mirror=S(.45, .7, 'mirror', [('E', .5, .5, .5, .5, 'wood'), ('E', .5, .5, .42, .44, 'glass'), ('L', .3, .3, .45, .2, 'white', .8)], at='wall', y=.8),
    curtain_window=S(1.1, .95, 'window,curtains,curtain', [('R', .12, .05, .88, .95, '@1'), ('L', .5, .05, .5, .95), ('L', .12, .5, .88, .5), ('R', 0, 0, 1, .05, 'dark_wood'),
          ('P', [0, .05, .22, .05, .18, 1, 0, 1], '@0'), ('P', [1, .05, .78, .05, .82, 1, 1, 1], '@0')], at='wall', y=.65,
          tones=[('red', 'sky'), ('teal', '#1F2A44'), ('beige', 'sky'), ('purple', '#1F2A44')]),
    wall_clock=S(.24, .24, 'clock,wall clock', [('C', .5, .5, .5, 'white'), ('L', .5, .5, .5, .15), ('L', .5, .5, .75, .55)], at='wall', y=1.55),
    shelf_wall=S(.9, .28, 'wall shelf', [('R', 0, .85, 1, 1, 'wood'), ('G', .02, .1, .98, .85, 1, 'jars')], at='wall', y=1.15),
    bed=S(1.9, .55, 'bed,mattress', [('R', 0, 0, .07, 1, '@1'), ('R', .07, .45, 1, .8, '@1'), ('R', .07, .3, 1, .5, 'white'), ('R', .1, .18, .3, .32, 'white'),
          ('R', .3, .28, 1, .5, '@0'), ('L', .1, .8, .1, 1), ('L', .97, .8, .97, 1)], tones=[('blue', 'dark_wood'), ('red', 'wood'), ('teal', 'dark_wood'), ('yellow', 'white')], depth=1.),
    bunk_bed=S(1.9, 1.3, 'bunk bed,bunk,bunks', [('R', 0, 0, .05, 1, 'metal'), ('R', .95, 0, 1, 1, 'metal'), ('R', .05, .3, .95, .4, '@0'), ('R', .05, .8, .95, .9, '@0'),
          ('R', .08, .2, .3, .3, 'white'), ('R', .08, .7, .3, .8, 'white')] + [('L', .88, .1 + k * .1, .95, .1 + k * .1, 'ink', .6) for k in range(6)],
          tones=[('blue',), ('green',), ('red',)], depth=.9),
    wardrobe=S(1., 1.6, 'wardrobe,cupboard', [('R', 0, 0, 1, .97, '@0'), ('L', .5, .03, .5, .95), ('L', .45, .45, .45, .55, 'ink', 1.5), ('L', .55, .45, .55, .55, 'ink', 1.5),
          ('L', .05, 1, .05, .97), ('L', .95, 1, .95, .97)], tones=[('wood',), ('white',), ('dark_wood',)], move=True, depth=.55),
    nightstand=S(.45, .5, 'nightstand,bedside table', [('R', 0, .1, 1, 1, '@0'), ('L', 0, .5, 1, .5), ('L', .4, .32, .6, .32, 'ink', 1.3), ('L', .4, .72, .6, .72, 'ink', 1.3),
          ('P', [.3, .1, .45, -.25, .55, -.25, .7, .1], 'cream')], tones=[('wood',), ('white',)], move=True, depth=.4),
    dresser=S(1., .8, 'dresser,chest of drawers,drawers', [('R', 0, 0, 1, .95, '@0'), ('L', 0, .33, 1, .33), ('L', 0, .64, 1, .64)] + [('L', .42, y, .58, y, 'ink', 1.4) for y in (.17, .49, .8)],
          tones=[('wood',), ('white',), ('dark_wood',)], move=True, depth=.45),
    desk=S(1.3, .5, 'desk,work desk,writing desk', [('R', 0, 0, 1, .1, '@0'), ('R', 0, .1, .35, 1, '@0'), ('L', 0, .45, .35, .45), ('L', .14, .28, .22, .28, 'ink', 1.3),
          ('L', .14, .65, .22, .65, 'ink', 1.3), ('L', .96, .1, .96, 1, 'ink', 1.6)], tones=[('wood',), ('white',), ('grey',)], move=True, depth=.6),
    computer=S(.5, .42, 'computer,monitor,pc,screen', [('R', 0, 0, 1, .75, 'black'), ('R', .06, .07, .94, .68, '@0', .5), ('R', .42, .75, .58, .92, 'black'), ('R', .25, .92, .75, 1, 'black')],
          at='floor', tones=[('screen_on',), ('screen',)], depth=.2),
    laptop_open=S(.4, .26, 'laptop,notebook computer', [('P', [.1, 0, .9, 0, .85, .8, .15, .8], 'dark_grey'), ('R', .17, .07, .83, .72, 'screen_on', .4), ('R', 0, .8, 1, 1, 'grey')], depth=.25),
    office_chair=S(.5, .85, 'office chair,swivel chair', [('R', .25, 0, .75, .5, '@0'), ('R', .15, .5, .85, .6, '@0'), ('L', .5, .6, .5, .85, 'ink', 1.6),
          ('L', .1, .9, .9, .9, 'ink', 1.4), ('C', .12, .96, .05, 'black'), ('C', .88, .96, .05, 'black')], tones=[('black',), ('blue',), ('red',)], move=True, depth=.45),
    filing_cabinet=S(.5, .95, 'filing cabinet,file cabinet,cabinet,files', [('R', 0, 0, 1, 1, '@0')] + [('L', 0, y, 1, y) for y in (.25, .5, .75)] +
          [('R', .35, y, .65, y + .05, 'chrome', .5) for y in (.1, .35, .6, .85)], tones=[('steel',), ('grey',), ('#7D8C70',)], move=True, depth=.5),
    water_cooler=S(.36, 1.05, 'water cooler,water dispenser', [('E', .5, .2, .4, .2, 'water'), ('R', .1, .36, .9, 1, 'white'), ('R', .3, .5, .45, .56, 'blue', .5), ('R', .55, .5, .7, .56, 'red', .5)], move=True, depth=.35),
    printer=S(.6, .4, 'printer,copier,photocopier,copy machine', [('R', 0, .2, 1, 1, 'light_grey'), ('R', .1, 0, .9, .2, 'grey'), ('R', .2, .5, .8, .6, 'black', .5),
          ('R', .25, -.05, .7, .05, 'white', .4), ('C', .85, .32, .04, 'green', 0)], move=True, depth=.5),
    whiteboard=S(1.4, .8, 'whiteboard,board,flip chart', [('R', 0, 0, 1, .92, 'white'), ('R', 0, .92, 1, 1, 'grey'), ('L', .1, .2, .5, .2, 'blue', .8),
          ('L', .1, .35, .4, .35, 'blue', .8), ('P', [.6, .6, .7, .3, .8, .5, .9, .2], None, 0), ('L', .6, .6, .9, .2, 'red', .8)], at='wall', y=.8),
    blackboard=S(2.0, .85, 'blackboard,chalkboard,board', [('R', 0, 0, 1, .93, 'dark_green'), ('R', 0, .93, 1, 1, 'wood'), ('L', .08, .2, .45, .2, 'white', .7),
          ('L', .08, .35, .35, .35, 'white', .7), ('T', .7, .35, .2, '2+2=4', 'white')], at='wall', y=.75),
    school_desk=S(.7, .48, 'school desk,student desk', [('R', 0, 0, 1, .12, 'light_wood'), ('L', .1, .12, .1, 1, 'metal', 1.5), ('L', .9, .12, .9, 1, 'metal', 1.5),
          ('R', .1, .35, .9, .42, 'metal', .6)], move=True, depth=.45),
    lockers=S(1.4, 1.5, 'lockers,locker', [('R', 0, 0, 1, 1, '@0')] + [('L', k / 4, 0, k / 4, 1) for k in (1, 2, 3)] +
          [('L', k / 4 + .04, y, k / 4 + .2, y, 'ink', .7) for k in range(4) for y in (.1, .14, .18)] + [('R', k / 4 + .17, .5, k / 4 + .2, .58, 'chrome', .5) for k in range(4)],
          tones=[('blue',), ('teal',), ('red',), ('steel',)], depth=.4),
    globe=S(.3, .45, 'globe', [('C', .5, .33, .45, 'water'), ('P', [.3, .2, .5, .15, .6, .35, .4, .45], 'leaf', 0), ('L', .5, .78, .5, .92), ('R', .2, .92, .8, 1, 'wood')], depth=.25),
    notice_board=S(1., .7, 'notice board,bulletin board,cork board,notices', [('R', 0, 0, 1, 1, 'light_wood'), ('R', .1, .1, .35, .45, 'paper', .5), ('R', .45, .15, .7, .55, 'yellow', .5),
          ('R', .75, .1, .92, .4, 'pink', .5), ('R', .2, .55, .55, .9, 'white', .5)], at='wall', y=.9),
    # kitchen
    fridge_home=S(.7, 1.55, 'fridge,refrigerator', [('R', 0, 0, 1, 1, '@0'), ('L', 0, .35, 1, .35), ('L', .85, .1, .85, .28, 'ink', 1.6), ('L', .85, .45, .85, .7, 'ink', 1.6),
          ('R', .15, .5, .35, .62, 'yellow', .5)], tones=[('white',), ('steel',), ('#B9D3C8',)], move=True, depth=.6),
    stove=S(.75, .9, 'stove,oven,cooker', [('R', 0, .1, 1, 1, '@0'), ('R', 0, 0, 1, .1, 'black'), ('R', .12, .35, .88, .85, 'black', .8), ('R', .2, .45, .8, .75, 'glass_dark', .5),
          ('L', .2, .25, .8, .25, 'ink', 1.4)] + [('C', .15 + k * .23, .18, .04, 'dark_grey', .5) for k in range(4)], tones=[('white',), ('steel',)], depth=.6),
    sink_counter=S(1.3, .9, 'sink,kitchen counter,kitchen sink', [('R', 0, 0, 1, .08, 'grey'), ('R', 0, .08, 1, 1, '@0'), ('L', .33, .08, .33, 1), ('L', .66, .08, .66, 1),
          ('L', .5, -.25, .5, 0, 'chrome', 1.5), ('L', .5, -.25, .58, -.25, 'chrome', 1.5), ('R', .3, -.02, .7, .03, 'steel', .5)], tones=[('white',), ('wood',), ('#9FB8A0',)], depth=.6),
    wall_cabinets=S(1.5, .6, 'cabinets,cupboards,kitchen cabinets', [('R', 0, 0, 1, 1, '@0'), ('L', .33, 0, .33, 1), ('L', .66, 0, .66, 1)] +
          [('L', x, .75, x, .9, 'ink', 1.3) for x in (.28, .38, .61, .71)], at='wall', y=1.25, tones=[('white',), ('wood',), ('#9FB8A0',)]),
    microwave=S(.5, .3, 'microwave', [('R', 0, 0, 1, 1, 'white'), ('R', .06, .12, .7, .88, 'glass_dark', .6), ('C', .85, .3, .05, 'grey', .5), ('R', .78, .55, .92, .8, 'black', .4)], depth=.35),
    kettle=S(.25, .28, 'kettle', [('P', [.1, 1, .2, .25, .8, .25, .9, 1], 'steel'), ('A', .5, .25, .25, .2, 180, 360), ('L', .1, .5, -.1, .3, 'ink', 1.4)], depth=.2),
    toaster=S(.32, .22, 'toaster', [('R', 0, .1, 1, 1, 'chrome'), ('L', .25, .1, .45, .1, 'black', 1.6), ('L', .55, .1, .75, .1, 'black', 1.6), ('R', .85, .4, 1.05, .5, 'black', .5)], depth=.2),
    range_hood=S(.8, .55, 'range hood,extractor,hood', [('P', [0, 1, 1, 1, .7, .3, .3, .3], 'steel'), ('R', .3, 0, .7, .3, 'steel')], at='wall', y=1.25),
    dish_rack=S(.5, .25, 'dish rack,dishes,plates', [('R', 0, .6, 1, 1, 'chrome', .6)] + [('E', .15 + k * .14, .45, .06, .45, 'white', .6) for k in range(6)], depth=.25),
    pot_pan=S(.4, .2, 'pot,saucepan,pan', [('R', .1, 0, .9, 1, 'dark_grey'), ('L', .9, .2, 1.1, .1, 'ink', 1.6), ('L', -.1, .1, .1, .2, 'ink', 1.6)], depth=.3),
    trash_can=S(.32, .45, 'bin,trash can,garbage can,rubbish bin,waste bin', [('P', [0, .1, 1, .1, .9, 1, .1, 1], '@0'), ('R', -.04, 0, 1.04, .1, '@0')],
          tones=[('green',), ('grey',), ('blue',), ('black',)], move=True, depth=.3),
    # shop / cafe
    checkout=S(1.7, .55, 'checkout,till,cash register,register', [('R', 0, .1, 1, 1, 'brown'), ('R', -.02, 0, 1.02, .1, 'dark_wood'), ('R', .6, -.4, .78, 0, 'dark_grey'),
          ('R', .62, -.36, .76, -.2, 'screen_on', .5), ('R', .05, -.03, .45, .03, 'black', .5)], depth=.6),
    display_case=S(1.4, .9, 'display case,pastry case,glass counter,showcase', [('R', 0, .5, 1, 1, 'white'), ('P', [0, .5, 1, .5, 1, 0, .1, 0], 'glass'),
          ('G', .05, .08, .95, .48, 2, 'boxes')], depth=.6),
    coffee_machine=S(.55, .55, 'coffee machine,espresso machine', [('R', 0, 0, 1, .2, 'steel'), ('R', 0, .2, .3, 1, 'steel'), ('R', .7, .2, 1, 1, 'steel'), ('R', .3, .2, .7, .4, 'black', .6),
          ('R', .4, .72, .6, 1, 'white', .6), ('C', .15, .1, .04, 'red', 0)], depth=.4),
    menu_board=S(1.2, .65, 'menu,menu board,price board', [('R', 0, 0, 1, 1, 'black'), ('T', .5, .15, .18, 'MENU', 'white')] + [('L', .1, y, .6, y, 'white', .6) for y in (.35, .5, .65, .8)] +
          [('L', .75, y, .9, y, 'yellow', .6) for y in (.35, .5, .65, .8)], at='wall', y=1.1),
    freezer_chest=S(1.3, .65, 'chest freezer,ice cream freezer', [('R', 0, .1, 1, 1, 'white'), ('P', [0, .1, 1, .1, .95, 0, .05, 0], 'glass'), ('G', .05, 0, .95, .1, 1, 'boxes'),
          ('T', .5, .55, .2, 'ICE', 'blue')], move=True, depth=.65),
    basket=S(.4, .25, 'basket,shopping basket', [('P', [0, 0, 1, 0, .9, 1, .1, 1], 'red'), ('L', .1, .35, .9, .35, 'white', .6), ('L', .12, .65, .88, .65, 'white', .6),
          ('A', .5, 0, .35, .6, 180, 360)], move=True, depth=.3),
    atm=S(.6, 1.2, 'atm,cash machine,cashpoint', [('R', 0, 0, 1, 1, 'navy'), ('R', .15, .15, .85, .4, 'screen_on', .6), ('R', .2, .5, .6, .7, 'dark_grey', .5), ('R', .3, .8, .7, .85, 'black', .5),
          ('T', .5, .06, .07, 'ATM', 'white')], depth=.4),
    vending=S(.8, 1.55, 'vending machine,snack machine,drinks machine', [('R', 0, 0, 1, 1, '@0'), ('R', .07, .06, .7, .75, 'glass'), ('G', .09, .08, .68, .73, 5, 'cans'),
          ('R', .75, .2, .93, .35, 'black', .5), ('R', .1, .82, .65, .93, 'black', .6)], tones=[('red',), ('blue',), ('dark_grey',)], move=True, depth=.6),
    clothes_rack=S(1.3, 1.25, 'clothes rack,clothes rail,clothes,coats', [('L', .05, 0, .05, 1, 'chrome', 1.4), ('L', .95, 0, .95, 1, 'chrome', 1.4), ('L', 0, .08, 1, .08, 'chrome', 1.4),
          ('G', .07, .1, .93, .75, 1, 'clothes')], move=True, depth=.5),
    # hospital / lab
    hospital_bed=S(1.9, .75, 'hospital bed,bed,stretcher,gurney', [('R', 0, 0, .05, .85, 'steel'), ('R', .95, .25, 1, .85, 'steel'), ('R', .05, .4, .95, .55, 'white'),
          ('R', .08, .3, .3, .42, 'white'), ('R', .3, .38, .95, .5, '#A9C9DA'), ('L', .1, .55, .1, .9), ('L', .9, .55, .9, .9), ('C', .1, .95, .025, 'black'), ('C', .9, .95, .025, 'black')], move=True, depth=1.),
    iv_stand=S(.3, 1.4, 'iv stand,iv pole,drip stand', [('L', .5, .05, .5, .95, 'chrome', 1.3), ('L', .2, .05, .8, .05, 'chrome', 1.2), ('R', .62, .08, .85, .28, '#CFE6F0', .6),
          ('L', .2, .97, .8, .97, 'ink', 1.4)], move=True, depth=.3),
    monitor_med=S(.45, .4, 'heart monitor,medical monitor', [('R', 0, 0, 1, .85, 'light_grey'), ('R', .08, .1, .92, .7, 'black', .5),
          ('P', [.1, .45, .3, .45, .38, .2, .46, .62, .54, .45, .9, .45], None, 0), ('L', .1, .45, .3, .45, 'green', .8), ('L', .3, .45, .4, .2, 'green', .8),
          ('L', .4, .2, .48, .62, 'green', .8), ('L', .48, .62, .56, .45, 'green', .8), ('L', .56, .45, .9, .45, 'green', .8)], at='wall', y=1.05),
    curtain_divider=S(1.2, 1.4, 'curtain,divider,privacy curtain', [('L', 0, 0, 1, 0, 'chrome', 1.2), ('P', [0, .02, 1, .02, .97, .95, .03, .95], '@0')] +
          [('L', k / 6, .05, k / 6 + .02, .93, 'ink', .4) for k in range(1, 6)], tones=[('#A9C9DA',), ('#C5D9B5',), ('#E0C9D0',)], depth=.1),
    wheelchair=S(.65, .75, 'wheelchair', [('C', .4, .7, .28, None), ('C', .4, .7, .28, 'ink', 1.4), ('C', .85, .93, .08, 'black'), ('R', .25, .35, .8, .45, 'blue'),
          ('L', .25, 0, .25, .45, 'ink', 1.4), ('L', .8, .45, .9, .85, 'ink', 1.2)], move=True, depth=.6),
    lab_bench=S(1.6, .65, 'lab bench,lab table', [('R', 0, .5, 1, .58, 'black'), ('R', 0, .58, .3, 1, 'white'), ('R', .7, .58, 1, 1, 'white'),
          ('P', [.12, .5, .12, .2, .1, .1, .17, .1, .15, .2, .15, .5], '#CFE6F0', .6), ('E', .4, .38, .06, .12, '#9BD3A0'), ('R', .55, .25, .63, .5, '#E8B3C4', .6),
          ('R', .75, .3, .9, .5, 'steel', .6)], depth=.7),
    medicine_cabinet=S(.6, .7, 'medicine cabinet', [('R', 0, 0, 1, 1, 'white'), ('R', .4, .15, .6, .4, 'red', 0), ('R', .3, .22, .7, .33, 'red', 0), ('G', .08, .45, .92, .95, 2, 'meds')],
          at='wall', y=.95),
    # bathroom
    toilet=S(.45, .62, 'toilet,loo', [('R', .55, 0, 1, .45, 'white'), ('P', [0, .5, 1, .5, .85, .75, .6, .78, .6, 1, .25, 1, .25, .78, .05, .72], 'white'), ('L', .62, .12, .78, .12, 'ink', 1.3)], depth=.6),
    bathroom_sink=S(.55, .9, 'basin,washbasin', [('P', [0, 0, 1, 0, .85, .25, .15, .25], 'white'), ('R', .4, .25, .6, 1, 'white'), ('L', .5, -.15, .5, 0, 'chrome', 1.4)], depth=.4),
    bathtub=S(1.6, .55, 'bath,bathtub,tub', [('R', 0, 0, 1, .85, 'white'), ('R', .04, .05, .96, .2, '#BCD6E2', .5), ('L', .1, .85, .05, 1), ('L', .9, .85, .95, 1), ('L', .1, -.4, .1, 0, 'chrome', 1.3)], depth=.7),
    shower=S(.85, 1.7, 'shower,shower cabin', [('R', 0, 0, 1, 1, 'glass'), ('L', .5, 0, .5, 1, 'chrome', .8), ('L', .2, .1, .2, .03, 'chrome', 1.2), ('E', .25, .12, .1, .03, 'chrome')], depth=.85),
    towel_rail=S(.5, .45, 'towel,towels,towel rail', [('L', 0, 0, 1, 0, 'chrome', 1.3), ('R', .1, .02, .45, 1, '@0', .8), ('R', .55, .02, .9, .8, '@1', .8)], at='wall', y=.9, tones=[('teal', 'white'), ('yellow', 'pink')]),
    washing_machine=S(.65, .85, 'washing machine,washer,dryer,laundry machine', [('R', 0, 0, 1, 1, 'white'), ('L', 0, .2, 1, .2), ('C', .5, .58, .3, 'glass_dark'), ('C', .5, .58, .22, 'glass'),
          ('C', .8, .1, .05, 'grey', .5), ('R', .1, .07, .4, .13, 'screen', .4)], move=True, depth=.6),
    # workshop / garage / storage
    workbench=S(1.8, .9, 'workbench,work bench', [('R', 0, .45, 1, .55, 'wood'), ('L', .05, .55, .05, 1, 'ink', 1.8), ('L', .95, .55, .95, 1, 'ink', 1.8), ('R', .05, .8, .95, .85, 'wood', .7),
          ('R', .1, .3, .22, .45, 'red', .6), ('L', .4, .45, .55, .3, 'dark_grey', 1.6), ('R', .7, .38, .85, .45, 'yellow', .5)], depth=.7),
    pegboard=S(1.6, .8, 'pegboard,tools,tool wall,tool board', [('R', 0, 0, 1, 1, 'light_wood', .8)] + [('C', x / 10, y / 6, .003, 'card_dark', 0) for x in range(1, 10) for y in range(1, 6)] +
          [('L', .1, .15, .1, .6, 'dark_grey', 1.6), ('R', .06, .15, .14, .25, 'red', .6), ('L', .25, .2, .35, .7, 'grey', 1.4), ('A', .5, .35, .06, .12, 0, 360, 'orange', 1.4),
           ('L', .65, .1, .65, .7, 'wood', 2), ('R', .6, .1, .7, .2, 'dark_grey', .6), ('L', .82, .2, .82, .5, 'ink', 1.2), ('R', .77, .5, .87, .62, 'yellow', .6)], at='wall', y=.95),
    toolbox=S(.5, .3, 'toolbox,tool box,tool kit', [('R', 0, .25, 1, 1, 'red'), ('L', 0, .55, 1, .55), ('R', .3, 0, .7, .25, None), ('L', .3, .25, .35, 0, 'ink', 1.4), ('L', .7, .25, .65, 0, 'ink', 1.4),
          ('L', .35, 0, .65, 0, 'ink', 1.4)], move=True, depth=.3),
    ladder=S(.5, 1.6, 'ladder,step ladder', [('L', .1, 1, .3, 0, 'steel', 1.8), ('L', .9, 1, .7, 0, 'steel', 1.8)] + [('L', .12 + k * .03, 1 - k * .13, .88 - k * .03, 1 - k * .13, 'steel', 1.4) for k in range(1, 7)],
          move=True, depth=.3),
    tire_stack=S(.5, .6, 'tires,tyres,stack of tires,pile of tyres', [('R', 0, k / 3, 1, k / 3 + .33, 'black') for k in range(3)] + [('L', .2, k / 3 + .16, .8, k / 3 + .16, 'dark_grey', .8) for k in range(3)], move=True, depth=.5),
    oil_drum=S(.42, .6, 'barrel,drum,oil drum,oil barrel', [('R', 0, 0, 1, 1, '@0'), ('L', 0, .25, 1, .25), ('L', 0, .75, 1, .75), ('E', .3, .06, .08, .03, 'black', 0)],
          tones=[('blue',), ('red',), ('green',), ('yellow',)], move=True, depth=.42),
    fuse_box=S(.42, .55, 'fuse box,breaker,breaker box,electrical panel,switchboard,panel', [('R', 0, 0, 1, 1, 'light_grey'), ('R', .1, .1, .9, .9, 'steel', .5)] +
          [('R', .15 + k * .14, .3, .23 + k * .14, .5, 'black', .4) for k in range(5)] + [('P', [.4, .62, .55, .62, .47, .72, .6, .72, .42, .88, .48, .75, .38, .75], 'yellow', .4)], at='wall', y=.9),
    boiler=S(.7, 1.15, 'boiler,water heater,heater,hot water tank', [('R', 0, .1, 1, 1, 'light_grey'), ('E', .5, .1, .5, .1, 'light_grey'), ('C', .3, .45, .07, 'white'), ('L', .3, .45, .34, .41, 'red', .8),
          ('L', .8, 0, .8, -.3, 'steel', 2.4), ('R', .55, .7, .85, .8, 'dark_grey', .5)], depth=.6),
    server_rack=S(.7, 1.7, 'server,server rack,servers,computer rack', [('R', 0, 0, 1, 1, 'black')] + [('R', .08, .05 + k * .1, .92, .13 + k * .1, 'dark_grey', .4) for k in range(9)] +
          [('C', .8, .09 + k * .1, .012, ('green', 'green', 'orange')[k % 3], 0) for k in range(9)], depth=.7),
    control_desk=S(2.0, .9, 'console,control panel,control desk,controls,dashboard', [('P', [0, .5, 1, .5, 1, 1, 0, 1], 'dark_grey'), ('P', [0, .5, 1, .5, .95, .35, .05, .35], 'steel')] +
          [('C', .1 + k * .08, .43, .012, ('red', 'green', 'yellow', 'blue')[k % 4], 0) for k in range(11)] +
          [('R', .08 + k * .3, 0, .32 + k * .3, .3, 'black') for k in range(3)] + [('R', .1 + k * .3, .03, .3 + k * .3, .27, 'screen_on', .4) for k in range(3)], depth=.7),
    screen_wall=S(2.4, .9, 'screens,monitors,cctv,video wall,security screens', [('R', 0, 0, 1, 1, 'black')] + [('R', .03 + c * .32, .05 + rr * .47, .32 + c * .32, .48 + rr * .47, ('#5E7E6A', '#6B7F95', '#7E7A62')[(c + rr) % 3], .5)
          for c in range(3) for rr in range(2)], at='wall', y=1.0),
    big_switch=S(.35, .55, 'lever,main switch,breaker lever', [('R', 0, 0, 1, 1, 'yellow'), ('R', .3, .15, .7, .85, 'black', .6), ('L', .5, .5, .85, .1, 'ink', 2.4), ('C', .85, .1, .1, 'red')], at='wall', y=.85),
    valve_pipe=S(.9, .8, 'valve,pipes,pipe,water pipe,gas pipe', [('R', 0, .45, 1, .55, 'steel'), ('R', .45, 0, .55, .45, 'steel'), ('C', .5, .5, .1, 'red'), ('L', .4, .5, .6, .5, 'ink', 1.4)],
          at='wall', y=.7),
    shelving=S(1.4, 1.6, 'shelving,shelves,metal shelves,storage shelves', [('L', .02, 0, .02, 1, 'steel', 1.8), ('L', .98, 0, .98, 1, 'steel', 1.8), ('G', .04, .02, .96, .98, 4, 'boxes')], depth=.5),
    pallet_boxes=S(1.2, .9, 'pallet,boxes,stack of boxes,cardboard boxes', [('R', 0, .92, 1, 1, 'card_dark'), ('R', .02, .5, .48, .92, 'card'), ('R', .5, .55, .98, .92, 'card_dark'),
          ('R', .08, .1, .55, .5, 'card'), ('R', .22, .62, .38, .72, 'paper', .5), ('R', .65, .68, .8, .78, 'paper', .5)], move=True, depth=.9),
    cardboard_box=S(.45, .35, 'box,cardboard box,crate,package,parcel,carton', [('R', 0, 0, 1, 1, '@0'), ('L', .5, 0, .5, .25, 'paper', 1.4), ('R', .55, .45, .9, .7, 'paper', .5)],
          tones=[('card',), ('card_dark',), ('#C29B6A',)], move=True, depth=.45),
    sack=S(.4, .5, 'sack,sandbag,flour sack,grain sack,mail bag,mailbag,post bag,mail sack,sacks', [('P', [.15, .1, .85, .1, 1, .9, .9, 1, .1, 1, 0, .9], 'beige'), ('L', .3, .1, .7, .1, 'ink', 1.4)], move=True, depth=.35),
    # post office / counters (26 Nov: "The Final Sort" had no sorting tables, counter or pigeonholes)
    sorting_table=S(1.8, .95, 'sorting table,sorting tables,packing table,parcel table,sorting bench', [('R', 0, .5, 1, .58, 'light_wood'), ('R', .03, .58, .07, 1, 'wood'),
          ('R', .93, .58, .97, 1, 'wood'), ('L', .07, .85, .93, .85, 'wood', .8), ('R', .06, .2, .3, .5, 'card'), ('R', .1, 0, .27, .2, 'card_dark'), ('R', .34, .3, .52, .5, 'card_dark'),
          ('R', .58, .12, .82, .5, 'card'), ('R', .62, .25, .74, .32, 'paper', .5), ('R', .86, .34, .97, .5, 'paper'), ('R', .14, .3, .22, .36, 'paper', .5)], depth=.8),
    service_counter=S(2.2, 1.05, 'counter,front counter,service counter,ticket counter,reception desk,post counter,shop counter', [('R', 0, .55, 1, 1, '@0'), ('R', -.02, .5, 1.02, .56, '@1'),
          ('L', .33, .56, .33, 1, 'ink', .7), ('L', .66, .56, .66, 1, 'ink', .7), ('R', .03, 0, .97, .5, 'glass', .6), ('L', .03, 0, .97, 0, 'brass', 1.6), ('L', .5, 0, .5, .5, 'brass', 1.2),
          ('R', .18, .38, .32, .5, 'brass', .6), ('R', .68, .38, .82, .5, 'brass', .6), ('L', .08, .06, .2, .3, 'white', .6)],
          tones=[('dark_wood', 'wood'), ('#5E6E7A', 'steel'), ('#7A4E3A', 'dark_wood')], depth=.6),
    pigeonholes=S(1.6, .95, 'pigeonholes,pigeon holes,mail slots,letter rack,sorting rack,sorting frame,mail rack', [('R', 0, 0, 1, 1, 'wood')] +
          [('L', k / 6, 0, k / 6, 1, 'dark_wood', .8) for k in range(1, 6)] + [('L', 0, k / 4, 1, k / 4, 'dark_wood', .8) for k in range(1, 4)] +
          [('R', (c + .2) / 6, (rr + .45) / 4, (c + .8) / 6, (rr + 1) / 4, 'paper', .4) for c in range(6) for rr in range(4) if (c * 7 + rr * 3) % 4], at='wall', y=1.0),
    stamp_machine=S(.6, .5, 'stamp machine,franking machine,stamping machine,postage machine', [('R', 0, .35, 1, 1, 'red'), ('R', .1, 0, .6, .35, 'dark_grey'), ('L', .6, .15, .95, .05, 'ink', 2),
          ('C', .95, .05, .06, 'black'), ('R', .15, .55, .85, .8, 'paper', .5)], move=True, depth=.5),
    light_switch=S(.1, .15, 'switch,light switch,wall switch,switches', [('R', 0, 0, 1, 1, 'white'), ('R', .3, .2, .7, .6, 'light_grey', .6)], at='wall', y=.75),
    dock_plate=S(2.4, .32, 'loading platform,dock platform,dock edge,dock leveller,dock leveler,concrete platform', [('R', 0, 0, 1, 1, 'concrete'), ('R', 0, 0, 1, .2, 'yellow')] +
          [('L', k / 8, 0, k / 8 + .06, .2, 'black', 1.4) for k in range(8)], depth=1.),
    crate_wood=S(.55, .4, 'wooden crate', [('R', 0, 0, 1, 1, 'light_wood'), ('L', 0, .33, 1, .33, 'wood'), ('L', 0, .66, 1, .66, 'wood'), ('L', 0, 0, 1, 1, 'wood', .8)], move=True, depth=.5),
    generator=S(1.0, .7, 'generator,engine,motor', [('R', 0, .2, 1, 1, 'yellow'), ('R', .08, .3, .6, .85, 'dark_grey'), ('C', .8, .5, .1, 'black'), ('R', .1, 0, .9, .2, None), ('L', .1, .2, .1, 0, 'ink', 1.4),
          ('L', .9, .2, .9, 0, 'ink', 1.4), ('L', .1, 0, .9, 0, 'ink', 1.4)], move=True, depth=.6),
    fan=S(.5, .9, 'fan,electric fan', [('C', .5, .25, .5, 'light_grey'), ('C', .5, .25, .12, 'blue'), ('L', .5, .5, .5, .95, 'ink', 1.6), ('E', .5, .97, .3, .03, 'ink')], move=True, depth=.4),
    fire_alarm=S(.15, .2, 'fire alarm,alarm,alarm bell', [('C', .5, .5, .5, 'red')], at='wall', y=1.45),
    fire_hose=S(.55, .55, 'fire hose,hose reel', [('R', 0, 0, 1, 1, 'red'), ('C', .5, .5, .35, 'red'), ('C', .5, .5, .15, 'dark_grey')], at='wall', y=.9),
    sign_plate=S(.45, .25, 'sign,notice,warning sign', [('R', 0, 0, 1, 1, 'yellow'), ('T', .5, .5, .5, '!', 'ink')], at='wall', y=1.2),
    keypad=S(.18, .26, 'keypad,code lock,card reader,lock panel', [('R', 0, 0, 1, 1, 'dark_grey'), ('R', .15, .08, .85, .3, 'screen_on', .4)] +
          [('C', .25 + c * .25, .45 + rr * .17, .06, 'grey', 0) for c in range(3) for rr in range(3)], at='wall', y=.95),
    elevator=S(1.0, 1.5, 'elevator,lift doors,elevator doors', [('R', 0, 0, 1, 1, 'dark_grey'), ('R', .05, .08, .49, 1, 'chrome'), ('R', .51, .08, .95, 1, 'chrome'), ('R', .35, 0, .65, .06, 'black', .5),
          ('T', .5, .03, .05, '3', 'orange')], depth=.2),
    elevator_buttons=S(.15, .35, 'buttons,elevator buttons,call button', [('R', 0, 0, 1, 1, 'steel'), ('C', .5, .3, .2, 'white'), ('C', .5, .7, .2, 'white')], at='wall', y=.85),
    stairs=S(1.6, 1.4, 'staircase,flight of stairs', [('P', [0, 1] + sum([[k / 7, 1 - k / 7, (k + 1) / 7, 1 - k / 7] for k in range(7)], []) + [1, 1], 'light_grey'),
          ('L', .05, .6, 1, -.25, 'ink', 1.3), ('L', .05, .6, .05, .95, 'ink', 1.1), ('L', .95, -.25, .95, .1, 'ink', 1.1)], depth=1.),
    vent=S(.5, .3, 'vent,air vent,grate,grille,vent cover', [('R', 0, 0, 1, 1, 'steel')] + [('L', .08, .15 + k * .14, .92, .15 + k * .14, 'dark_grey', .8) for k in range(6)], at='wall', y=1.6),
    bench_in=S(1.4, .45, 'waiting bench', [('R', 0, .3, 1, .42, 'wood'), ('R', 0, 0, 1, .12, 'wood'), ('L', .08, .42, .08, 1, 'ink', 1.6), ('L', .92, .42, .92, 1, 'ink', 1.6)], move=True, depth=.45),
    water_fountain=S(.4, .95, 'water fountain,drinking fountain', [('R', 0, 0, 1, .35, 'steel'), ('R', .3, .35, .7, 1, 'steel'), ('L', .5, .05, .6, -.05, 'chrome', 1.3)], depth=.35),
    projector_screen=S(1.8, 1.1, 'projector screen,cinema screen', [('R', 0, 0, 1, .05, 'black'), ('R', .02, .05, .98, .92, 'white', .8)], at='wall', y=.6),
    gym_treadmill=S(1.3, 1.0, 'treadmill,running machine', [('P', [0, .9, 1, .9, 1, 1, 0, 1], 'dark_grey'), ('L', .85, .9, .78, .1, 'ink', 1.8), ('R', .65, 0, .95, .12, 'black'), ('L', .7, .4, .95, .4, 'ink', 1.4)], depth=.6),
    dumbbells=S(.7, .25, 'weights,dumbbells,dumbbell,barbell', [('R', 0, 0, .12, 1, 'black'), ('R', .88, 0, 1, 1, 'black'), ('L', .12, .5, .88, .5, 'steel', 2.4)], depth=.3),
    punching_bag=S(.4, 1.3, 'punching bag,boxing bag', [('L', .5, 0, .5, .2, 'ink', 1.4), ('R', .1, .2, .9, .9, 'red'), ('L', .1, .5, .9, .5, 'ink', .6)], depth=.4),
    piano=S(1.4, 1.1, 'piano', [('R', 0, 0, 1, .6, 'black'), ('R', 0, .6, 1, .7, 'white', .6)] + [('L', .05 + k * .06, .6, .05 + k * .06, .7, 'ink', .5) for k in range(15)] +
          [('L', .05, .7, .05, 1, 'ink', 1.8), ('L', .95, .7, .95, 1, 'ink', 1.8)], depth=.55),
    # transport interiors
    bus_seats=S(1.6, .9, 'bus seats,train seats', [('R', .02 + k * .5, .2, .4 + k * .5, .68, '@0') for k in range(2)] + [('R', 0 + k * .5, .6, .44 + k * .5, .75, '@0') for k in range(2)] +
          [('L', .2 + k * .5, .75, .2 + k * .5, 1, 'ink', 1.4) for k in range(2)], tones=[('blue',), ('red',), ('teal',)], depth=.5),
    plane_seats=S(1.8, .95, 'plane seats,airline seats', [('R', .02 + k * .33, .1, .25 + k * .33, .7, '@0') for k in range(3)] + [('R', 0 + k * .33, .6, .3 + k * .33, .74, '@0') for k in range(3)] +
          [('R', .04 + k * .33, .1, .2 + k * .33, .2, 'white', .4) for k in range(3)], tones=[('navy',), ('blue',), ('#6B5B95',)], depth=.5),
    porthole=S(.4, .5, 'window,porthole,plane window', [('E', .5, .5, .5, .5, 'light_grey'), ('E', .5, .5, .38, .4, 'sky'), ('E', .5, .3, .2, .06, 'white', 0)], at='wall', y=1.0),
    overhead_bin=S(1.8, .35, 'overhead bin,luggage rack,overhead locker', [('P', [0, 0, 1, 0, 1, .7, .9, 1, .1, 1, 0, .7], 'light_grey'), ('L', .33, .1, .33, .9), ('L', .66, .1, .66, .9)], at='wall', y=1.5),
    grab_pole=S(.12, 1.9, 'pole,handrail,grab pole', [('L', .5, 0, .5, 1, 'yellow', 2.2)], depth=.1),
    # misc
    cone=S(.24, .38, 'cone,traffic cone,safety cone', [('P', [.3, 0, .7, 0, 1, .9, 0, .9], 'orange'), ('L', .15, .45, .85, .45, 'white', 1.8), ('R', -.1, .9, 1.1, 1, 'orange')], move=True, depth=.25),
    wet_floor=S(.28, .42, 'wet floor sign,caution sign,warning sign', [('P', [0, 1, .35, 0, .65, 0, 1, 1], 'yellow'), ('T', .5, .5, .3, '!', 'ink')], move=True, depth=.2),
    # 29 Nov sheep: 'a bucket of feed' stood in a field as a yellow mop bucket
    bucket=S(.3, .34, 'bucket,pail,feed bucket,metal bucket,milk pail', [('P', [0, .12, 1, .12, .86, 1, .14, 1], 'steel'), ('L', .08, .12, .5, -.25, 'dark_grey', 1.3), ('L', .5, -.25, .92, .12, 'dark_grey', 1.3), ('L', .05, .3, .95, .3, 'grey', .8)], move=True, depth=.3),
    mop_bucket=S(.35, .9, 'mop,mop bucket,mop and bucket', [('P', [0, .68, 1, .68, .9, 1, .1, 1], 'yellow'), ('L', .6, .7, .9, 0, 'wood', 2.2), ('P', [.55, .62, .7, .62, .68, .72, .5, .72], 'white', .5)], move=True, depth=.35),
    extinguisher=S(.14, .45, 'fire extinguisher,extinguisher', [('R', 0, .15, 1, 1, 'red'), ('R', .25, 0, .75, .15, 'dark_grey'), ('L', .75, .05, 1.4, .4, 'ink', 1.1)], at='wall', y=.35),
    first_aid_box=S(.35, .3, 'first aid kit,first aid box,medkit', [('R', 0, 0, 1, 1, 'white'), ('R', .42, .2, .58, .8, 'red', 0), ('R', .25, .38, .75, .62, 'red', 0)], at='wall', y=1.1),
    phone_wall=S(.2, .35, 'wall phone,intercom', [('R', 0, 0, 1, 1, 'beige'), ('R', -.1, .1, .25, .9, 'dark_grey', .8), ('C', .65, .6, .1, 'grey', 0)], at='wall', y=1.0),
    calendar=S(.35, .45, 'calendar', [('R', 0, 0, 1, 1, 'white'), ('R', 0, 0, 1, .22, 'red'), ('T', .5, .6, .3, '24', 'ink')], at='wall', y=1.2),
    map_wall=S(.9, .6, 'map,wall map,floor plan,plan', [('R', 0, 0, 1, 1, 'cream'), ('P', [.1, .3, .4, .2, .5, .5, .3, .8, .15, .7], 'leaf', .5), ('P', [.6, .2, .9, .3, .8, .7, .55, .6], 'sand', .5),
          ('C', .45, .45, .02, 'red', 0)], at='wall', y=1.05),
    poster=S(.4, .55, 'poster', [('R', 0, 0, 1, 1, '@0'), ('C', .5, .4, .25, '@1', .6), ('L', .2, .8, .8, .8, 'ink', .8)], at='wall', y=1.0,
          tones=[('yellow', 'red'), ('sky', 'blue'), ('pink', 'purple'), ('cream', 'green')]),
    shelf_cans=S(1.6, 1.45, 'gondola,groceries,cans,canned goods', [('R', 0, 0, 1, 1, 'light_grey'), ('G', .02, .03, .98, .98, 4, 'cans')], depth=.5),
    shelf_bottles=S(1.6, 1.45, 'drinks,bottles,water bottles,juice', [('R', 0, 0, 1, 1, 'light_grey'), ('G', .02, .03, .98, .98, 4, 'bottles')], depth=.5),
    shelf_boxes=S(1.6, 1.45, 'cereal,snacks', [('R', 0, 0, 1, 1, 'light_grey'), ('G', .02, .03, .98, .98, 4, 'boxes')], depth=.5),
    shelf_jars=S(1.6, 1.45, 'jars,sauces', [('R', 0, 0, 1, 1, 'light_grey'), ('G', .02, .03, .98, .98, 4, 'jars')], depth=.5),
    shoe_shelf=S(1.4, 1.3, 'shoe shelf,shoe rack,shoe shop shelf', [('R', 0, 0, 1, 1, 'white'), ('G', .03, .03, .97, .97, 5, 'shoes')], depth=.4),
    fruit_crates=S(1.0, .55, 'fruit,vegetables,apples,produce,fruit stand', [('P', [0, .4, 1, .4, .95, 1, .05, 1], 'light_wood')] + [('C', .1 + k * .1, .35 - (k % 2) * .05, .05, ('red', 'orange', 'leaf', 'yellow')[k % 4], .5) for k in range(9)], depth=.6),
    cooler_fridge=S(1.4, 1.55, 'drinks fridge,cooler,cold drinks', [('R', 0, 0, 1, 1, 'white'), ('R', .05, .1, .49, .95, 'glass'), ('R', .51, .1, .95, .95, 'glass'),
          ('G', .07, .12, .47, .93, 4, 'bottles'), ('G', .53, .12, .93, .93, 4, 'cans'), ('T', .5, .05, .05, 'COLD', 'blue')], light=.6, depth=.7),
    cinema_seats=S(2.2, .75, 'cinema seats,theatre seats', [('R', .01 + k * .2, .1, .18 + k * .2, .75, '@0') for k in range(5)] + [('R', 0 + k * .2, .55, .19 + k * .2, .8, '@0') for k in range(5)],
          tones=[('red',), ('navy',)], depth=.6),
    luggage=S(.4, .6, 'suitcase,luggage,trolley case', [('R', 0, .2, 1, .95, '@0'), ('L', .3, .2, .3, 0, 'ink', 1.3), ('L', .7, .2, .7, 0, 'ink', 1.3), ('L', .3, 0, .7, 0, 'ink', 1.3),
          ('C', .15, .97, .04, 'black'), ('C', .85, .97, .04, 'black')], tones=[('red',), ('navy',), ('yellow',), ('teal',)], move=True, depth=.3),
    gas_can=S(.3, .38, 'jerry can,gas can,fuel can,petrol can', [('P', [0, .2, .75, .2, 1, .4, 1, 1, 0, 1], 'red'), ('L', .8, .2, .95, 0, 'ink', 1.8)], move=True, depth=.25),
)


# ------------------------------------------------------------------ code-drawn items

def rect(a, b, c, d):
    return [(a, b), (c, b), (c, d), (a, d)]


def p_rack(ink, x0, gy, F, r, it, st):
    """Pallet rack: blue uprights, orange beams, cardboard boxes on each level (the reference storeroom)."""
    w, h, lv = it.get('w', 2.6) * F, it.get('h', 1.8) * F, int(it.get('levels', 3))
    lw = F * .012
    card = hexbgr(PAL['card'])
    for k in range(lv):
        y = gy - F * .02 if k == 0 else gy - h * k / (lv + .25)
        cx = x0 + w * .05
        while cx < x0 + w * .9:
            bw = F * r.uniform(.32, .55)
            bh = F * (r.uniform(.22, .42) if k else r.uniform(.22, .3))
            if r.random() < .82 and cx + bw < x0 + w * .96:
                col = card if r.random() < .7 else hexbgr(PAL['card_dark'])
                ink.box(cx, y - bh - (F * .02 if k else 0), cx + bw, y - (F * .02 if k else 0), col, lw)
                if r.random() < .75:
                    lx = cx + bw * r.uniform(.15, .55)
                    yy = y - (F * .02 if k else 0)
                    ink.box(lx, yy - bh * .55, lx + bw * .3, yy - bh * .35, hexbgr(PAL['paper']), lw * .55)
            cx += bw + F * r.uniform(.03, .16)
        if k:
            ink.box(x0 - F * .02, y - F * .02, x0 + w + F * .02, y + F * .02, hexbgr(PAL['beam']), lw)
    for ux in (x0, x0 + w):
        ink.box(ux - F * .025, gy - h, ux + F * .025, gy, hexbgr(PAL['upright']), lw)
    return (x0, gy - h, x0 + w, gy)


def p_crate_stack(ink, x0, gy, F, r, it, st):
    w, rows = it.get('w', 1.4) * F, int(it.get('rows', 5))
    lw = F * .009
    ph = F * .07
    wood = hexbgr(PAL['card'])
    ink.box(x0, gy - ph, x0 + w, gy - ph * .65, shade(wood, .85), lw)
    for k in range(4):
        bx = x0 + (w - F * .06) * k / 3
        ink.box(bx, gy - ph * .65, bx + F * .06, gy, shade(wood, .75), lw * .8)
    crates = [hexbgr(c) for c in ('#C27D45', '#7D9CC0', '#5E8A6A', '#C9A15A', '#8C6FA3')]
    ch = F * .13
    y = gy - ph
    cols = max(1, int(w / (F * .2)))
    cw = w / cols
    for row in range(rows):
        for c in range(cols):
            if row == rows - 1 and r.random() < .25:
                continue
            col = r.choice(crates)
            cx = x0 + c * cw + r.uniform(-1, 1) * F * .01
            ink.box(cx, y - ch, cx + cw * .97, y, col, lw)
            ink.box(cx + cw * .25, y - ch * .7, cx + cw * .72, y - ch * .35, mix(col, (230, 230, 225), .6), lw * .5)
        y -= ch
    return (x0, y, x0 + w, gy)


def p_door(ink, x0, gy, F, r, it, st):
    """A door in the back wall; `open` 0..1 swings the leaf on its hinge, the room behind shows dark."""
    w, h = it.get('w', .8) * F, it.get('h', 1.3) * F
    op = float((st or {}).get('open', it.get('open', 0.)))
    lw = F * .014
    y0 = gy - h
    leaf_col = colour(it.get('colour') or r.choice(('#6E7A83', '#8C5A3C', '#5E7F96', '#A8B0A0', '#7A4A3A')))
    ink.box(x0 - F * .05, y0 - F * .05, x0 + w + F * .05, gy, shade(hexbgr(PAL['metal']), .75), lw)
    behind = colour(it.get('behind', '#26282C'))
    ink.box(x0, y0, x0 + w, gy, behind, lw * .7)
    leaf_w = w * max(.08, math.cos(op * math.pi * .45))
    hinge = it.get('hinge', 'right')
    xa, xb = (x0 + w - leaf_w, x0 + w) if hinge == 'right' else (x0, x0 + leaf_w)
    fy0, fy1 = y0 + h * .04 * op, gy - h * .02 * op
    pts = [(xa, fy0), (xb, y0), (xb, gy), (xa, fy1)] if hinge == 'right' else [(xa, y0), (xb, fy0), (xb, fy1), (xa, gy)]
    ink.poly(pts, shade(leaf_col, 1 - .25 * op), INK, lw)
    if leaf_w > w * .3:
        if it.get('window', True):
            ink.box(xa + leaf_w * .25, y0 + h * .1, xa + leaf_w * .75, y0 + h * .4, hexbgr(PAL['glass']), lw * .7)
        free = xa if hinge == 'right' else xb
        hx = free + (leaf_w * .1 if hinge == 'right' else -leaf_w * .2)
        ink.line((hx, gy - h * .5), (hx + leaf_w * .1, gy - h * .5), INK, lw * 1.4)
    return (x0, y0, x0 + w, gy)


def p_double_door(ink, x0, gy, F, r, it, st):
    w, h = it.get('w', 1.6) * F, it.get('h', 1.4) * F
    lw = F * .014
    ink.box(x0 - F * .05, gy - h - F * .05, x0 + w + F * .05, gy, hexbgr(PAL['dark_grey']), lw)
    for k in range(2):
        a = x0 + k * w / 2
        ink.box(a, gy - h, a + w / 2, gy, hexbgr(PAL['glass']), lw)
        ink.line((a + w * (.42 if not k else .08), gy - h * .5), (a + w * (.42 if not k else .08), gy - h * .35), hexbgr(PAL['chrome']), lw * 1.6)
    return (x0, gy - h, x0 + w, gy)


def p_shutter(ink, x0, gy, F, r, it, st):
    w, h = it.get('w', 2.) * F, it.get('h', 1.5) * F
    op = float((st or {}).get('open', it.get('open', 0.)))
    lw = F * .012
    ink.box(x0 - F * .06, gy - h - F * .12, x0 + w + F * .06, gy - h, hexbgr(PAL['dark_grey']), lw)
    ink.box(x0, gy - h, x0 + w, gy, colour(it.get('behind', '#26282C')), lw * .7)
    bottom = gy - h * op
    ink.box(x0, gy - h, x0 + w, bottom, hexbgr(PAL['steel']), lw)
    y = gy - h + F * .08
    while y < bottom:
        ink.line((x0, y), (x0 + w, y), shade(hexbgr(PAL['steel']), .75), lw * .6)
        y += F * .08
    return (x0, gy - h - F * .12, x0 + w, gy)


def p_tube(ink, x0, gy, F, r, it, st):
    w = it.get('w', 1.1) * F
    y = it.get('top', .03) * F
    on = float((st or {}).get('on', it.get('on', 1.)))
    lw = F * .009
    for wx in (x0 + w * .15, x0 + w * .85):
        ink.line((wx, max(0., y - F * .03)), (wx, y + F * .12), INK, lw * .8)
    ink.box(x0, y + F * .12, x0 + w, y + F * .17, shade(hexbgr(PAL['metal']), .9), lw)
    ink.box(x0 + w * .04, y + F * .17, x0 + w * .96, y + F * .2, mix((150, 150, 150), (235, 250, 255), on), lw * .7)
    return (x0, y, x0 + w, y + F * .2)


def p_bulb(ink, x0, gy, F, r, it, st):
    on = float((st or {}).get('on', it.get('on', 1.)))
    drop = it.get('drop', .45) * F
    ink.line((x0, it.get('top', 0.) * F), (x0, drop), INK, F * .007)
    ink.poly([(x0 - F * .12, drop + F * .1), (x0 + F * .12, drop + F * .1), (x0 + F * .05, drop), (x0 - F * .05, drop)], hexbgr(PAL['dark_green']), INK, F * .01)
    ink.circle((x0, drop + F * .13), F * .045, mix((150, 150, 140), (200, 245, 255), on))
    return (x0 - F * .12, 0, x0 + F * .12, drop + F * .18)


def p_window(ink, x0, gy, F, r, it, st):
    w, h = it.get('w', .9) * F, it.get('h', .6) * F
    y = gy - it.get('y', 1.5) * F
    lw = F * .013
    sky = colour(it.get('sky', '#9CC3DD'))
    ink.box(x0 - F * .03, y - F * .03, x0 + w + F * .03, y + h + F * .03, hexbgr(PAL['white']), lw)
    ink.box(x0, y, x0 + w, y + h, sky, lw * .8)
    if it.get('night') or sum(sky) < 250:
        for _ in range(5):
            ink.circle((x0 + r.uniform(.05, .95) * w, y + r.uniform(.1, .6) * h), F * .006, (220, 230, 240))
    else:
        ink.ellipse((x0 + w * .3, y + h * .35), (w * .12, h * .07), 0, (245, 245, 245))
    ink.line((x0 + w / 2, y), (x0 + w / 2, y + h), INK, lw * .8)
    ink.line((x0, y + h / 2), (x0 + w, y + h / 2), INK, lw * .7)
    return (x0 - F * .03, y - F * .03, x0 + w + F * .03, y + h + F * .03)


def p_pipe(ink, x0, gy, F, r, it, st):
    y = it.get('top', .14) * F
    w = it.get('w', 6) * F
    lw = F * .011
    ink.box(x0, y, x0 + w, y + F * .06, shade(hexbgr(PAL['metal']), 1.2), lw)
    xx = x0 + F * .8
    while xx < x0 + w:
        ink.box(xx - F * .02, y - F * .01, xx + F * .02, y + F * .07, shade(hexbgr(PAL['metal']), .8), lw * .7)
        xx += F * 1.6
    return (x0, y, x0 + w, y + F * .06)


def p_exit(ink, x0, gy, F, r, it, st):
    y = gy - it.get('y', 1.55) * F
    w, h = F * .38, F * .14
    ink.box(x0, y, x0 + w, y + h, hexbgr(PAL['exit']), F * .01)
    ink.text(it.get('text', 'EXIT ->'), (x0 + w / 2, y + h / 2), h * .55, (230, 240, 230), max(1, int(F * .008)))
    return (x0, y, x0 + w, y + h)


def p_label_sign(ink, x0, gy, F, r, it, st):
    """A hanging or wall sign with words of the story ("AISLE 7", "STAFF ONLY", "PHARMACY")."""
    text = str(it.get('text') or 'STAFF ONLY')[:16]
    y = gy - it.get('y', 1.7) * F
    w, h = F * (.12 + .085 * len(text)), F * .17
    bg = colour(it.get('bg', 'navy'))
    if it.get('hang'):
        ink.line((x0 + w * .2, 0), (x0 + w * .2, y), INK, F * .006)
        ink.line((x0 + w * .8, 0), (x0 + w * .8, y), INK, F * .006)
    ink.box(x0, y, x0 + w, y + h, bg, F * .011)
    ink.text(text, (x0 + w / 2, y + h / 2), h * .5, (240, 240, 235) if sum(bg) < 400 else INK, max(1, int(F * .009)))
    return (x0, y, x0 + w, y + h)


def p_scoreboard(ink, x0, gy, F, r, it, st):
    """A school gym scoreboard: a black box with red clock digits, HOME and GUEST (28 Nov: "the scoreboard switches on")."""
    w, h = it.get('w', 1.7) * F, F * .7
    y = gy - h          # gy is the bottom of a wall thing (draw() already lifted it)
    ink.box(x0, y, x0 + w, y + h, hexbgr('#1E1E22'), F * .014)
    ink.text(str(it.get('text') or '20:00')[:6], (x0 + w / 2, y + h * .42), h * .32, (60, 60, 230), max(1, int(F * .012)))
    for k, lab in ((.2, 'HOME'), (.8, 'GUEST')):
        ink.text(lab, (x0 + w * k, y + h * .82), h * .12, (230, 230, 230), max(1, int(F * .006)))
    return (x0, y, x0 + w, y + h)


def p_basketball_hoop(ink, x0, gy, F, r, it, st):
    """A backboard with its orange hoop and net, high on the wall."""
    w = it.get('w', .9) * F
    y = gy - F * .77
    ink.box(x0, y, x0 + w, y + F * .55, hexbgr('#F2F2F0'), F * .012)
    ink.box(x0 + w * .3, y + F * .22, x0 + w * .7, y + F * .45, None if False else hexbgr('#F2F2F0'), F * .01, outline=hexbgr('#D9462E'))
    rim_y = y + F * .5
    ink.line((x0 + w * .25, rim_y), (x0 + w * .75, rim_y), hexbgr('#E8701E'), F * .02)
    for k in range(5):
        xa = x0 + w * (.27 + .115 * k)
        ink.line((xa, rim_y), (x0 + w * (.35 + .075 * k), rim_y + F * .22), (235, 235, 235), F * .006)
    return (x0, y, x0 + w, rim_y + F * .22)


def p_bleachers(ink, x0, gy, F, r, it, st):
    """Folded wooden bleachers against the wall: stepped benches."""
    w = it.get('w', 2.6) * F
    wood = hexbgr(PAL['light_wood'])
    for k in range(4):
        top = gy - F * (.28 * (k + 1))
        ink.box(x0 + w * .06 * k, top, x0 + w - w * .06 * k, top + F * .1, shade(wood, 1 - .06 * k), F * .01)
        ink.line((x0 + w * .06 * k, top + F * .1), (x0 + w * .06 * k, gy), shade(wood, .7), F * .01)
    return (x0, gy - F * 1.12, x0 + w, gy)


def p_departure_board(ink, x0, gy, F, r, it, st):
    """An airport departures board: dark panel, yellow rows of flight, time and gate; the first row is the story's."""
    w, h = it.get('w', 2.2) * F, F * .9
    y = gy - h
    ink.box(x0, y, x0 + w, y + h, hexbgr('#15181E'), F * .014)
    ink.text('DEPARTURES', (x0 + w / 2, y + h * .12), h * .09, (230, 230, 230), max(1, int(F * .006)))
    rows = [str(it.get('text') or 'FLIGHT 404  GATE 12')[:22], 'BA 218   CANCELLED', 'KL 051   CANCELLED', 'LH 903   CANCELLED']
    if it.get('train'):
        rows = [str(it.get('text') or '09:42  NORTH  P4')[:22], '09:50  COAST   P2', '10:05  CITY    P1', '10:12  AIRPORT P3']
    for k, row in enumerate(rows):
        ink.text(row, (x0 + w / 2, y + h * (.32 + .18 * k)), h * .085, (40, 200, 240) if k else (40, 230, 250), max(1, int(F * .006)))
    return (x0, y, x0 + w, y + h)


def p_airliner(ink, x0, gy, F, r, it, st):
    """A parked passenger jet seen from the side: long white body with windows, a tail fin, an engine, the wheels on the
    ground, a door with its slide area."""
    w = it.get('w', 8.) * F
    body_h = F * 1.1
    belly = gy - F * .55
    top = belly - body_h
    white, blue = hexbgr('#F1F3F5'), hexbgr('#2F5FA8')
    ink.poly([(x0 + w * .06, belly), (x0, belly - body_h * .55), (x0 + w * .05, top), (x0 + w * .86, top), (x0 + w, belly - body_h * .4),
              (x0 + w * .97, belly)], white, INK, F * .016)
    ink.line((x0 + w * .03, belly - body_h * .3), (x0 + w * .97, belly - body_h * .3), blue, F * .05)
    ink.poly([(x0 + w * .78, top), (x0 + w * .86, top - F * 1.3), (x0 + w * .93, top - F * 1.3), (x0 + w * .92, top)], blue, INK, F * .014)
    for k in range(14):
        cx = x0 + w * (.16 + .045 * k)
        ink.box(cx, top + body_h * .22, cx + F * .12, top + body_h * .38, hexbgr('#9FB8CC'), F * .006)
    ink.box(x0 + w * .1, top + body_h * .12, x0 + w * .1 + F * .32, belly - body_h * .05, hexbgr('#E2E6EA'), F * .01)     # the door
    ink.ellipse((x0 + w * .45, belly + F * .05), (F * .5, F * .22), 0, hexbgr('#C9CDD2'))
    ink.ellipse((x0 + w * .45, belly + F * .05), (F * .5, F * .22), 0, INK, int(F * .012))
    for wx in (x0 + w * .15, x0 + w * .55, x0 + w * .6):
        ink.line((wx, belly), (wx, gy - F * .2), INK, F * .03)
        ink.circle((wx, gy - F * .12), F * .12, hexbgr('#2A2A2A'))
    return (x0, top - F * 1.3, x0 + w, gy)


def p_lighthouse(ink, x0, gy, F, r, it, st):
    """A lighthouse on its rock: a tapering red and white tower, the gallery, the glass lantern room with its lamp and,
    when lit, a beam across the sky."""
    w = it.get('w', 1.6) * F
    cx = x0 + w / 2
    base_w, top_w = w * .5, w * .32
    top = gy - F * 1.3
    ink.poly([(x0, gy), (x0 + w * .15, gy - F * .3), (x0 + w * .85, gy - F * .3), (x0 + w, gy)], hexbgr(PAL['rock']), INK, F * .012)
    bands = 5
    for k in range(bands):
        y0 = gy - F * .3 - (gy - F * .3 - top) * k / bands
        y1 = gy - F * .3 - (gy - F * .3 - top) * (k + 1) / bands
        h0 = base_w / 2 - (base_w - top_w) / 2 * k / bands
        h1 = base_w / 2 - (base_w - top_w) / 2 * (k + 1) / bands
        ink.poly([(cx - h0, y0), (cx - h1, y1), (cx + h1, y1), (cx + h0, y0)], hexbgr('#D9442E') if k % 2 else hexbgr('#F2F2EE'), INK, F * .012)
    ink.box(cx - top_w * .75, top - F * .08, cx + top_w * .75, top, hexbgr(PAL['dark_grey']), F * .01)
    ink.box(cx - top_w * .45, top - F * .36, cx + top_w * .45, top - F * .08, hexbgr('#FFF1A8'), F * .012)
    ink.poly([(cx - top_w * .55, top - F * .36), (cx, top - F * .52), (cx + top_w * .55, top - F * .36)], hexbgr('#D9442E'), INK, F * .012)
    if it.get('lit', True):
        ink.poly([(cx + top_w * .4, top - F * .24), (cx + F * 4, top - F * .5), (cx + F * 4, top + F * .05)], hexbgr('#FFE9A0'), None)
    ink.box(cx - F * .12, gy - F * .75, cx + F * .12, gy - F * .3, hexbgr(PAL['dark_wood']), F * .01)
    return (x0, top - F * .55, x0 + w, gy)


def p_lighthouse_lens(ink, x0, gy, F, r, it, st):
    """The great lamp of a lighthouse lamp room (28 Nov lighthouse: the lamp room was a bedroom with a desk): an iron
    pedestal with its turning crank, the glass lens drum with brass ribs and the glowing lamp inside."""
    w = it.get('w', 1.1) * F
    lw = F * .013
    cx = x0 + w / 2
    on = float((st or {}).get('on', 1.))
    ink.poly([(cx - w * .28, gy), (cx - w * .16, gy - F * .55), (cx + w * .16, gy - F * .55), (cx + w * .28, gy)],
             hexbgr(PAL['dark_grey']), INK, lw)
    ink.line((cx + w * .2, gy - F * .3), (cx + w * .42, gy - F * .3), INK, lw * 1.4)
    ink.line((cx + w * .42, gy - F * .3), (cx + w * .42, gy - F * .18), INK, lw * 1.4)
    top, bot = gy - F * 1.6, gy - F * .55
    ink.box(cx - w * .5, bot - F * .06, cx + w * .5, bot, hexbgr('#B8863B'), lw)
    ink.poly([(cx - w * .42, bot - F * .06), (cx - w * .5, (top + bot) / 2), (cx - w * .42, top + F * .06),
              (cx + w * .42, top + F * .06), (cx + w * .5, (top + bot) / 2), (cx + w * .42, bot - F * .06)],
             mix((190, 205, 205), (170, 235, 255), on), INK, lw)
    ink.ellipse((cx, (top + bot) / 2), (w * .16, F * .2), 0, mix((150, 160, 160), (160, 240, 255), on))
    ink.circle((cx, (top + bot) / 2), F * .09, mix((170, 170, 170), (200, 250, 255), on))
    for k in range(1, 6):
        y = top + F * .06 + (bot - top - F * .12) * k / 6
        ink.line((cx - w * .47, y), (cx + w * .47, y), hexbgr('#B8863B'), lw * .7)
    ink.line((cx, top + F * .06), (cx, bot - F * .06), hexbgr('#B8863B'), lw * .7)
    ink.box(cx - w * .5, top, cx + w * .5, top + F * .06, hexbgr('#B8863B'), lw)
    ink.poly([(cx - w * .3, top), (cx, top - F * .22), (cx + w * .3, top)], hexbgr(PAL['dark_grey']), INK, lw)
    return (x0, top - F * .22, x0 + w, gy)


def p_banquet_table(ink, x0, gy, F, r, it, st):
    """A round wedding table (29 Nov wedding: the ballroom was a cafe with a till): a white cloth to the floor seen a
    little from above, plates, glasses and a small flower centrepiece."""
    w = it.get('w', 1.3) * F
    lw = F * .012
    top = gy - F * .62
    cx = x0 + w / 2
    ink.poly([(x0 + w * .02, top + F * .04), (x0, gy), (x0 + w, gy), (x0 + w * .98, top + F * .04)], hexbgr('#F4F1EA'), INK, lw)
    for k in range(1, 4):
        xx = x0 + w * k / 4
        ink.line((xx, top + F * .12), (xx + (xx - cx) * .04, gy - F * .02), (205, 205, 200), lw * .6)
    ink.ellipse((cx, top + F * .04), (w * .5, F * .1), 0, hexbgr('#FFFFFF'))
    ink.ellipse((cx, top + F * .04), (w * .5, F * .1), 0, INK, lw)
    for k in (-.34, -.12, .12, .34):
        ink.ellipse((cx + w * k, top + F * .05), (w * .07, F * .022), 0, (230, 230, 228))
        ink.ellipse((cx + w * k, top + F * .05), (w * .07, F * .022), 0, INK, lw * .5)
    ink.line((cx - w * .23, top + F * .02), (cx - w * .23, top - F * .1), (200, 220, 225), lw * .9)
    ink.line((cx + w * .23, top + F * .02), (cx + w * .23, top - F * .1), (200, 220, 225), lw * .9)
    colour_ = hexbgr(it.get('flower', '#E07A8F'))
    for dx, dy in ((-.04, -.16), (.03, -.2), (0, -.12), (.06, -.13)):
        ink.circle((cx + w * dx, top + F * dy), F * .04, colour_)
    ink.line((cx, top + F * .02), (cx, top - F * .1), hexbgr(PAL['dark_green']), lw)
    return (x0, top - F * .24, x0 + w, gy)


def p_chandelier(ink, x0, gy, F, r, it, st):
    on = float((st or {}).get('on', it.get('on', 1.)))
    drop = it.get('drop', .5) * F
    lw = F * .01
    ink.line((x0, 0), (x0, drop), INK, F * .008)
    gold = hexbgr('#C9A24A')
    ink.ellipse((x0, drop + F * .08), (F * .32, F * .06), 0, gold)
    ink.ellipse((x0, drop + F * .08), (F * .32, F * .06), 0, INK, lw)
    for k in (-.3, -.15, 0, .15, .3):
        ink.line((x0 + F * k, drop + F * .1), (x0 + F * k * .9, drop + F * .2), (210, 225, 230), lw * .8)
        ink.circle((x0 + F * k * .9, drop + F * .22), F * .025, mix((200, 210, 210), (210, 250, 255), on))
        ink.circle((x0 + F * k, drop + F * .02), F * .03, mix((170, 170, 160), (190, 245, 255), on))
    return (x0 - F * .34, 0, x0 + F * .34, drop + F * .26)


def p_marquee(ink, x0, gy, F, r, it, st):
    """An open white festival marquee on four poles with a scalloped striped valance and bunting (29 Nov kite festival:
    the judges' tent was drawn as a small camping tent)."""
    w = it.get('w', 3.6) * F
    lw = F * .013
    top, eave = gy - F * 2.05, gy - F * 1.55
    stripe = colour(it.get('colour') or r.choice(('#C8432F', '#3F6FA8', '#4F8A55')))
    ink.poly([(x0 + w * .02, eave), (x0 + w * .5, top), (x0 + w * .98, eave)], hexbgr('#F4F1E8'), INK, lw)
    for k in range(4):
        xx = x0 + w * (.04 + .92 * k / 3)
        ink.line((xx, eave), (xx, gy), hexbgr('#8A8C90'), lw * 1.4)
    n = 8
    for k in range(n):
        a, b = x0 + w * (.02 + .96 * k / n), x0 + w * (.02 + .96 * (k + 1) / n)
        ink.poly([(a, eave), (b, eave), (b, eave + F * .12), ((a + b) / 2, eave + F * .2), (a, eave + F * .12)],
                 stripe if k % 2 == 0 else hexbgr('#F4F1E8'), INK, lw * .6)
    tx0, tx1, ty = x0 + w * .18, x0 + w * .82, gy - F * .62
    ink.box(tx0, ty, tx1, ty + F * .06, hexbgr('#F4F1E8'), lw)
    ink.box(tx0, ty + F * .06, tx1, ty + F * .32, hexbgr('#F4F1E8'), lw * .6)
    for xx in (tx0 + F * .06, tx1 - F * .06):
        ink.line((xx, ty + F * .32), (xx, gy), INK, lw)
    for k in range(5):
        cx_ = tx0 + (tx1 - tx0) * (.15 + .7 * k / 4)
        hh = F * (.22 if k == 2 else .16)
        gold = hexbgr('#E2B23A' if k != 1 else '#B8BCC2')
        ink.box(cx_ - F * .05, ty - F * .04, cx_ + F * .05, ty, hexbgr('#5A4632'), lw * .5)
        ink.poly([(cx_ - F * .02, ty - F * .04), (cx_ + F * .02, ty - F * .04), (cx_ + F * .015, ty - hh * .55), (cx_ - F * .015, ty - hh * .55)], gold, INK, lw * .4)
        ink.poly([(cx_ - F * .07, ty - hh), (cx_ + F * .07, ty - hh), (cx_ + F * .035, ty - hh * .55), (cx_ - F * .035, ty - hh * .55)], gold, INK, lw * .5)
    flags = ('#D9442E', '#E8B93A', '#3F6FA8', '#4F8A55')
    for k in range(7):
        fx = x0 + w * (.1 + .8 * k / 6)
        fy = eave + F * .35 + F * .06 * (1 - ((k - 3) / 3) ** 2)
        ink.poly([(fx - F * .07, fy), (fx + F * .07, fy), (fx, fy + F * .13)], hexbgr(flags[k % 4]), INK, lw * .4)
    ink.polyline([(x0 + w * .04, eave + F * .33)] + [(x0 + w * (.1 + .8 * k / 6), eave + F * .35 + F * .06 * (1 - ((k - 3) / 3) ** 2)) for k in range(7)] + [(x0 + w * .96, eave + F * .33)], INK, lw * .4)
    return (x0, top, x0 + w, gy)


def p_mic_stand(ink, x0, gy, F, r, it, st):
    lw = F * .012
    x = x0 + F * .15
    ink.line((x - F * .14, gy), (x, gy - F * .05), INK, lw)
    ink.line((x + F * .14, gy), (x, gy - F * .05), INK, lw)
    ink.line((x, gy - F * .05), (x, gy - F * 1.25), INK, lw * 1.2)
    ink.line((x, gy - F * 1.25), (x + F * .12, gy - F * 1.35), INK, lw)
    ink.ellipse((x + F * .15, gy - F * 1.38), (F * .035, F * .05), -35, hexbgr(PAL['dark_grey']))
    return (x0, gy - F * 1.45, x0 + F * .3, gy)


def p_mall_shop(ink, x0, gy, F, r, it, st):
    """A shop front inside a shopping mall (29 Nov mall: the atrium was a dark room with a shoe rack): a coloured sign
    band, a big lit window with goods, a glass door."""
    w = it.get('w', 2.6) * F
    lw = F * .013
    band = hexbgr(r.choice(('#2F7F86', '#B23A2E', '#3F6FA8', '#D9822B', '#7A5B95', '#4F8A55')))
    top = gy - F * 2.1
    ink.box(x0, top, x0 + w, top + F * .32, band, lw)
    ink.box(x0 + w * .3, top + F * .1, x0 + w * .7, top + F * .22, hexbgr('#F2EFE6'), lw * .4)
    ink.box(x0, top + F * .32, x0 + w, gy, hexbgr('#E9E4D8'), lw)
    ink.box(x0 + w * .05, top + F * .45, x0 + w * .62, gy - F * .12, hexbgr('#CFE3EA'), lw)
    for k in range(4):
        c = hexbgr(r.choice(('#C4473A', '#3F7FB5', '#E0B43C', '#5C9B5C', '#D98AA0')))
        bx = x0 + w * (.09 + k * .13)
        ink.box(bx, gy - F * (.5 + .12 * (k % 2)), bx + w * .1, gy - F * .14, c, lw * .5)
    ink.box(x0 + w * .68, top + F * .45, x0 + w * .95, gy, hexbgr('#B9D3DC'), lw)
    ink.line((x0 + w * .815, top + F * .45), (x0 + w * .815, gy), INK, lw * .6)
    return (x0, top, x0 + w, gy)


def p_escalator(ink, x0, gy, F, r, it, st):
    w = it.get('w', 2.4) * F
    lw = F * .013
    top = gy - F * 1.7
    ink.poly([(x0, gy), (x0 + w * .25, gy), (x0 + w * .85, top + F * .25), (x0 + w, top + F * .25), (x0 + w, top + F * .45),
              (x0 + w * .88, top + F * .45), (x0 + w * .3, gy - F * .02)], hexbgr('#9AA3AA'), INK, lw)
    for k in range(9):
        f = (k + .5) / 9
        xa, ya = x0 + w * (.25 + .6 * f), gy - (gy - top - F * .25) * f
        ink.line((xa - F * .06, ya), (xa + F * .06, ya), INK, lw * .6)
    ink.polyline([(x0 + w * .02, gy - F * .55), (x0 + w * .2, gy - F * .55), (x0 + w * .82, top - F * .25), (x0 + w * .98, top - F * .25)], hexbgr('#2A2B2E'), lw * 2.2)
    ink.polyline([(x0 + w * .05, gy), (x0 + w * .05, gy - F * .55)], INK, lw)
    ink.box(x0 + w * .86, top + F * .45, x0 + w, gy, hexbgr('#C9CED2'), lw)
    return (x0, top - F * .3, x0 + w, gy)


def p_fountain(ink, x0, gy, F, r, it, st):
    w = it.get('w', 1.6) * F
    lw = F * .013
    cx = x0 + w / 2
    ink.poly([(x0, gy - F * .35), (x0 + w, gy - F * .35), (x0 + w * .96, gy), (x0 + w * .04, gy)], hexbgr('#C9C2B4'), INK, lw)
    ink.ellipse((cx, gy - F * .35), (w * .5, F * .07), 0, hexbgr('#7FB6D6'))
    ink.ellipse((cx, gy - F * .35), (w * .5, F * .07), 0, INK, lw)
    ink.box(cx - F * .05, gy - F * .95, cx + F * .05, gy - F * .36, hexbgr('#C9C2B4'), lw)
    ink.ellipse((cx, gy - F * .95), (w * .2, F * .04), 0, hexbgr('#C9C2B4'))
    for s in (-1, 1):
        ink.polyline([(cx, gy - F * 1.15), (cx + s * w * .15, gy - F * 1.2), (cx + s * w * .3, gy - F * .9), (cx + s * w * .38, gy - F * .4)], hexbgr('#A8D4EE'), lw * 1.4)
    ink.line((cx, gy - F * .95), (cx, gy - F * 1.25), hexbgr('#A8D4EE'), lw * 1.6)
    return (x0, gy - F * 1.3, x0 + w, gy)


def p_toy_shelf(ink, x0, gy, F, r, it, st):
    """Shelves of toys: bears, blocks, balls, a rocket, little dinosaurs."""
    w = it.get('w', 1.6) * F
    lw = F * .012
    top = gy - F * 1.6
    ink.box(x0, top, x0 + w, gy, hexbgr('#E7D3B0'), lw)
    for k in range(1, 4):
        y = top + (gy - top) * k / 4
        ink.line((x0, y), (x0 + w, y), hexbgr(PAL['dark_wood']), lw * 1.2)
    rows = [top + (gy - top) * k / 4 for k in range(1, 5)]
    for y in rows:
        x = x0 + F * .08
        while x < x0 + w - F * .25:
            kind = r.choice(('bear', 'block', 'ball', 'dino', 'rocket'))
            c = hexbgr(r.choice(('#C4473A', '#3F7FB5', '#E0B43C', '#5C9B5C', '#D98AA0', '#D9822B')))
            if kind == 'bear':
                ink.circle((x + F * .09, y - F * .1), F * .08, hexbgr('#B07A4A'))
                ink.circle((x + F * .09, y - F * .24), F * .06, hexbgr('#B07A4A'))
            elif kind == 'block':
                ink.box(x, y - F * .16, x + F * .16, y, c, lw * .5)
            elif kind == 'ball':
                ink.circle((x + F * .09, y - F * .09), F * .085, c)
            elif kind == 'dino':
                ink.poly([(x, y), (x + F * .05, y - F * .12), (x + F * .17, y - F * .14), (x + F * .22, y - F * .26), (x + F * .26, y - F * .22),
                          (x + F * .22, y - F * .1), (x + F * .2, y)], hexbgr('#5C9B5C'), INK, lw * .5)
            else:
                ink.poly([(x + F * .05, y), (x + F * .07, y - F * .25), (x + F * .1, y - F * .3), (x + F * .13, y - F * .25), (x + F * .15, y)], c, INK, lw * .5)
            x += F * .3
    return (x0, top, x0 + w, gy)


def p_dinosaur(ink, x0, gy, F, r, it, st):
    """A big toy dinosaur for a shop window, as tall as a child."""
    s = it.get('h', .8) * F
    lw = F * .014
    g = hexbgr(it.get('colour', '#5C9B5C'))
    x = x0
    pts = [(x, gy - s * .35), (x + s * .3, gy - s * .55), (x + s * .55, gy - s * .6), (x + s * .62, gy - s * .95), (x + s * .8, gy - s),
           (x + s * .9, gy - s * .9), (x + s * .75, gy - s * .82), (x + s * .72, gy - s * .55), (x + s * .78, gy - s * .3), (x + s * .7, gy),
           (x + s * .58, gy), (x + s * .55, gy - s * .25), (x + s * .35, gy - s * .25), (x + s * .32, gy), (x + s * .2, gy), (x + s * .22, gy - s * .32)]
    ink.poly(pts, g, INK, lw)
    ink.circle((x + s * .78, gy - s * .93), s * .025, INK)
    for k in range(4):
        bx = x + s * (.3 + k * .09)
        ink.poly([(bx, gy - s * (.55 + .02 * k)), (bx + s * .04, gy - s * (.66 + .02 * k)), (bx + s * .08, gy - s * (.56 + .02 * k))], hexbgr('#3F7A3C'), INK, lw * .5)
    return (x0, gy - s, x0 + s * .92, gy)


def p_school_building(ink, x0, gy, F, r, it, st):
    """A small brick school (29 Nov snow bus: "The School Gate" was drawn inside a bus): two rows of windows, a clock,
    the name over the doors."""
    w = it.get('w', 4.2) * F
    lw = F * .014
    top = gy - F * 2.6
    ink.box(x0, top, x0 + w, gy, hexbgr(PAL['brick']), lw)
    ink.poly([(x0 - F * .1, top), (x0 + w / 2, top - F * .55), (x0 + w + F * .1, top)], hexbgr(PAL['roof']), INK, lw)
    ink.circle((x0 + w / 2, top - F * .2), F * .14, hexbgr('#F2EFE6'))
    ink.line((x0 + w / 2, top - F * .2), (x0 + w / 2, top - F * .3), INK, lw * .7)
    ink.line((x0 + w / 2, top - F * .2), (x0 + w / 2 + F * .07, top - F * .2), INK, lw * .7)
    for row in (0, 1):
        for k in range(6):
            if row == 1 and k in (2, 3):
                continue
            wx = x0 + w * (.06 + k * .155)
            wy = top + F * (.3 + row * 1.0)
            ink.box(wx, wy, wx + w * .1, wy + F * .55, hexbgr('#CFE3EA'), lw * .7)
            ink.line((wx + w * .05, wy), (wx + w * .05, wy + F * .55), INK, lw * .4)
    ink.box(x0 + w * .38, gy - F * 1.0, x0 + w * .62, gy, hexbgr('#3F6FA8'), lw)
    ink.line((x0 + w * .5, gy - F * 1.0), (x0 + w * .5, gy), INK, lw * .6)
    ink.box(x0 + w * .33, gy - F * 1.32, x0 + w * .67, gy - F * 1.08, hexbgr('#F2EFE6'), lw * .6)
    ink.text(it.get('text') or 'SCHOOL', (x0 + w / 2, gy - F * 1.2), F * .16, INK)
    return (x0 - F * .1, top - F * .55, x0 + w + F * .1, gy)


def p_school_bus(ink, x0, gy, F, r, it, st):
    w = it.get('w', 3.2) * F
    lw = F * .014
    top = gy - F * 1.35
    y = hexbgr('#E9B527')
    ink.poly([(x0, gy - F * .25), (x0, top + F * .1), (x0 + F * .1, top), (x0 + w * .86, top), (x0 + w * .9, top + F * .45),
              (x0 + w, top + F * .55), (x0 + w, gy - F * .25)], y, INK, lw)
    for k in range(6):
        wx = x0 + F * .15 + k * w * .13
        ink.box(wx, top + F * .12, wx + w * .1, top + F * .5, hexbgr('#CFE3EA'), lw * .7)
    ink.line((x0, top + F * .7), (x0 + w, top + F * .7), INK, lw * 1.2)
    ink.text('SCHOOL BUS', (x0 + w * .42, top + F * .85), F * .12, INK)
    for cx in (x0 + w * .18, x0 + w * .8):
        ink.circle((cx, gy - F * .2), F * .2, hexbgr('#2A2B2E'))
        ink.circle((cx, gy - F * .2), F * .08, hexbgr('#9AA3AA'))
    return (x0, top, x0 + w, gy)


def p_chimney_stack(ink, x0, gy, F, r, it, st):
    """A brick chimney standing on a roof (29 Nov cat: "behind the chimney" drew a fireplace on a flat roof)."""
    w = it.get('w', .55) * F
    lw = F * .013
    top = gy - F * 1.1
    ink.box(x0, top, x0 + w, gy, hexbgr(PAL['brick']), lw)
    for k in range(1, 6):
        y = top + (gy - top) * k / 6
        ink.line((x0, y), (x0 + w, y), shade(hexbgr(PAL['brick']), .75), lw * .5)
    ink.box(x0 - F * .05, top - F * .1, x0 + w + F * .05, top, hexbgr(PAL['dark_grey']), lw)
    for k in (.28, .68):
        ink.box(x0 + w * k - F * .05, top - F * .3, x0 + w * k + F * .05, top - F * .1, hexbgr('#B86A3A'), lw * .7)
    return (x0 - F * .05, top - F * .3, x0 + w + F * .05, gy)


def p_aerial(ink, x0, gy, F, r, it, st):
    lw = F * .011
    x = x0 + F * .3
    ink.line((x, gy), (x, gy - F * 1.3), INK, lw * 1.2)
    for k, half in ((.95, .3), (1.1, .22), (1.25, .15)):
        ink.line((x - F * half, gy - F * k), (x + F * half, gy - F * k), INK, lw)
    return (x0, gy - F * 1.3, x0 + F * .6, gy)


def p_garden_shed(ink, x0, gy, F, r, it, st):
    w = it.get('w', 1.4) * F
    lw = F * .013
    top = gy - F * 1.25
    ink.box(x0, top, x0 + w, gy, hexbgr('#7E9A6A'), lw)
    for k in range(1, 7):
        xx = x0 + w * k / 7
        ink.line((xx, top), (xx, gy), shade(hexbgr('#7E9A6A'), .8), lw * .5)
    ink.poly([(x0 - F * .08, top), (x0 + w / 2, top - F * .4), (x0 + w + F * .08, top)], hexbgr(PAL['dark_wood']), INK, lw)
    ink.box(x0 + w * .35, gy - F * .95, x0 + w * .65, gy, hexbgr(PAL['wood']), lw)
    return (x0 - F * .08, top - F * .4, x0 + w + F * .08, gy)


def p_stage_curtain(ink, x0, gy, F, r, it, st):
    """The proscenium of a stage: heavy red drapes gathered at both sides, a scalloped valance on top, the dark back
    of the stage between them (29 Nov school play)."""
    w, h = it.get('w', 5.6) * F, it.get('h', 2.45) * F
    lw = F * .013
    top = gy - h
    red, dark = hexbgr('#A3262E'), hexbgr('#6E1820')
    ink.box(x0, top, x0 + w, gy, hexbgr('#2A2430'), lw)
    for side in (0, 1):
        sx = x0 if side == 0 else x0 + w * .78
        ink.poly([(sx, top), (sx + w * .22, top), (sx + w * (.16 if side == 0 else .06), gy - h * .45), (sx + w * (.2 if side == 0 else .02), gy),
                  (sx + (0 if side == 0 else w * .22), gy)] if side == 0 else
                 [(sx, top), (sx + w * .22, top), (sx + w * .22, gy), (sx + w * .02, gy), (sx + w * .06, gy - h * .45)], red, INK, lw)
        for k in range(1, 4):
            fx = sx + w * .22 * k / 4
            ink.line((fx, top + h * .05), (fx + (w * .02 if side == 0 else -w * .02), gy - h * .1), dark, lw * .6)
    ink.box(x0, top, x0 + w, top + h * .16, red, lw)
    n = 7
    for k in range(n):
        cx = x0 + w * (k + .5) / n
        ink.ellipse((cx, top + h * .16), (w / n / 2, h * .05), 0, red, -1, 0, 180)
        ink.ellipse((cx, top + h * .16), (w / n / 2, h * .05), 0, INK, lw * .6, 0, 180)
    ink.line((x0, top + h * .02), (x0 + w, top + h * .02), hexbgr('#D4A93C'), lw * 1.2)
    return (x0, top, x0 + w, gy)


def p_spotlight(ink, x0, gy, F, r, it, st):
    """A stage light on a stand, its beam drawn when it is on."""
    on = float((st or {}).get('on', it.get('on', 1.)))
    lw = F * .013
    x = x0 + F * .25
    ink.line((x - F * .2, gy), (x, gy - F * .08), INK, lw)
    ink.line((x + F * .2, gy), (x, gy - F * .08), INK, lw)
    ink.line((x, gy - F * .08), (x, gy - F * 1.5), INK, lw * 1.3)
    head = [(x - F * .12, gy - F * 1.62), (x + F * .14, gy - F * 1.72), (x + F * .24, gy - F * 1.5), (x - F * .02, gy - F * 1.4)]
    ink.poly(head, hexbgr('#2A2B2E'), INK, lw)
    ink.circle((x + F * .2, gy - F * 1.6), F * .07, mix((120, 120, 120), (190, 245, 255), on))
    return (x0, gy - F * 1.8, x0 + F * .6, gy)


def p_project_table(ink, x0, gy, F, r, it, st):
    """A science fair table: a cloth-covered table with a three-panel poster board standing on it (29 Nov science fair)."""
    w = it.get('w', 1.7) * F
    lw = F * .012
    top = gy - F * .75
    cloth = hexbgr(r.choice(('#3F6FA8', '#4F8A55', '#B23A2E', '#7A5B95')))
    ink.box(x0, top, x0 + w, gy, cloth, lw)
    ink.line((x0 + w * .1, top + F * .1), (x0 + w * .1, gy), shade(cloth, .8), lw * .5)
    ink.line((x0 + w * .9, top + F * .1), (x0 + w * .9, gy), shade(cloth, .8), lw * .5)
    bt = top - F * .8
    mid0, mid1 = x0 + w * .3, x0 + w * .7
    ink.poly([(x0 + w * .08, top), (x0 + w * .12, bt + F * .08), (mid0, bt), (mid0, top)], hexbgr('#F2EFE6'), INK, lw)
    ink.box(mid0, bt - F * .05, mid1, top, hexbgr('#FFFFFF'), lw)
    ink.poly([(mid1, top), (mid1, bt), (x0 + w * .88, bt + F * .08), (x0 + w * .92, top)], hexbgr('#F2EFE6'), INK, lw)
    ink.box(mid0 + w * .05, bt + F * .05, mid1 - w * .05, bt + F * .17, hexbgr(r.choice(('#E0B43C', '#D9822B', '#3F7FB5'))), lw * .4)
    for k in range(3):
        y = bt + F * (.28 + k * .12)
        ink.line((mid0 + w * .05, y), (mid1 - w * .05, y), hexbgr('#8E9399'), lw * .5)
    ink.circle((x0 + w * .2, bt + F * .35), F * .07, hexbgr(r.choice(('#C4473A', '#5C9B5C', '#3F7FB5'))))
    ink.box(x0 + w * .74, bt + F * .3, x0 + w * .84, bt + F * .5, hexbgr('#E0B43C'), lw * .4)
    return (x0, bt - F * .05, x0 + w, gy)


def p_volcano_model(ink, x0, gy, F, r, it, st):
    """A paper volcano on a board, red foam running from its top when it erupts."""
    w = it.get('w', .9) * F
    lw = F * .012
    ink.box(x0 - F * .05, gy - F * .06, x0 + w + F * .05, gy, hexbgr(PAL['wood']), lw)
    top = gy - F * .6
    ink.poly([(x0, gy - F * .06), (x0 + w * .38, top), (x0 + w * .62, top), (x0 + w, gy - F * .06)], hexbgr('#8A6A4A'), INK, lw)
    ink.poly([(x0 + w * .38, top), (x0 + w * .62, top), (x0 + w * .66, top + F * .12), (x0 + w * .56, top + F * .08),
              (x0 + w * .5, top + F * .2), (x0 + w * .44, top + F * .1), (x0 + w * .34, top + F * .14)], hexbgr('#D9442E'), INK, lw * .6)
    if float((st or {}).get('on', it.get('on', 0.))) > .5:
        for k in range(5):
            ink.circle((x0 + w * (.42 + .04 * k), top - F * (.06 + .05 * (k % 3))), F * .06, hexbgr('#F07A5A'))
    return (x0 - F * .05, top - F * .2, x0 + w + F * .05, gy)


def p_footbridge(ink, x0, gy, F, r, it, st):
    """A small arched wooden footbridge over a stream (29 Nov cake: "one small wooden bridge" in the park was missing)."""
    w = it.get('w', 2.6) * F
    lw = F * .013
    ink.poly([(x0 + w * .1, gy), (x0 + w * .9, gy), (x0 + w * .8, gy - F * .08), (x0 + w * .2, gy - F * .08)], hexbgr('#6FA4C8'), None)
    pts = [(x0 + w * k / 12, gy - F * .42 * math.sin(math.pi * k / 12)) for k in range(13)]
    ink.polyline(pts, hexbgr(PAL['dark_wood']), lw * 3)
    top = [(x, y - F * .45) for x, y in pts]
    ink.polyline(top, hexbgr(PAL['wood']), lw * 1.4)
    for k in range(0, 13, 2):
        ink.line(pts[k], top[k], hexbgr(PAL['wood']), lw)
    return (x0, gy - F * .9, x0 + w, gy)


def p_dino_skeleton(ink, x0, gy, F, r, it, st):
    """A museum dinosaur skeleton on a plinth: tail, spine, ribs, neck and a toothy skull, legs on steel posts."""
    w = it.get('w', 3.6) * F
    lw = F * .016
    bone = hexbgr('#E9DFC8')
    ink.box(x0 + w * .15, gy - F * .2, x0 + w * .85, gy, hexbgr('#8E9399'), lw)
    P = lambda fx, fy: (x0 + w * fx, gy - F * .72 * fy)       # head below a museum ceiling
    spine = [P(.98, .55), P(.84, .95), P(.66, 1.45), P(.48, 1.6), P(.32, 1.55), P(.22, 1.85), P(.17, 2.15)]
    ink.polyline(spine, bone, lw * 2.6)
    ink.polyline(spine, INK, lw * .45)
    for k in range(7):
        f = (k + .5) / 7
        bx = spine[2][0] + (spine[4][0] - spine[2][0]) * f
        by = (spine[2][1] + (spine[4][1] - spine[2][1]) * f)
        ink.polyline([(bx, by), (bx + F * .06, by + F * .32), (bx + F * .02, by + F * .5)], bone, lw * 1.1)
    hx, hy = spine[-1]
    skull = [(hx + F * .1, hy - F * .12), (hx - F * .55, hy - F * .1), (hx - F * .62, hy + F * .12), (hx + F * .08, hy + F * .2)]
    ink.poly(skull, bone, INK, lw * .6)
    for k in range(5):
        tx = hx - F * (.08 + k * .1)
        ink.line((tx, hy + F * .1), (tx, hy + F * .18), INK, lw * .5)
    ink.circle((hx - F * .05, hy - F * .02), F * .045, INK)
    for top, foot in ((spine[2], P(.62, .2)), (spine[3], P(.44, .2))):
        knee = ((top[0] + foot[0]) / 2 + F * .12, (top[1] + foot[1]) / 2)
        ink.polyline([top, knee, foot], bone, lw * 1.7)
        ink.line((knee[0], knee[1]), (knee[0], gy - F * .2), hexbgr('#5B6066'), lw * .7)
    arm = (spine[4][0] - F * .05, spine[4][1] + F * .1)
    ink.polyline([arm, (arm[0] - F * .15, arm[1] + F * .25), (arm[0] - F * .28, arm[1] + F * .3)], bone, lw)
    return (x0, hy - F * .3, x0 + w, gy)


def p_vacuum(ink, x0, gy, F, r, it, st):
    """A big upright vacuum cleaner with its bag."""
    lw = F * .012
    x = x0 + F * .2
    ink.box(x0, gy - F * .15, x0 + F * .55, gy, hexbgr(PAL['dark_grey']), lw)
    ink.circle((x0 + F * .08, gy - F * .02), F * .05, INK)
    ink.circle((x0 + F * .47, gy - F * .02), F * .05, INK)
    ink.box(x + F * .02, gy - F * .9, x + F * .32, gy - F * .15, hexbgr('#C4473A'), lw)
    ink.line((x + F * .17, gy - F * .9), (x + F * .17, gy - F * 1.25), INK, lw * 1.3)
    ink.line((x + F * .07, gy - F * 1.25), (x + F * .27, gy - F * 1.25), INK, lw * 1.6)
    return (x0, gy - F * 1.3, x0 + F * .6, gy)


def p_museum_case(ink, x0, gy, F, r, it, st):
    """A museum display: a white plinth, a glass box on it, one object inside on a little stand, a label (29 Nov museum:
    the shop's display case full of coloured boxes stood in the dinosaur hall)."""
    w = it.get('w', .9) * F
    lw = F * .012
    top = gy - F * .85
    ink.box(x0 + w * .1, top, x0 + w * .9, gy, hexbgr('#F2EFE6'), lw)
    gt = top - F * .6
    ink.box(x0 + w * .05, gt, x0 + w * .95, top, hexbgr('#D7E6EC'), lw * .8)
    ink.line((x0 + w * .15, gt + F * .05), (x0 + w * .3, top - F * .05), hexbgr('#FFFFFF'), lw * .8)
    cx = x0 + w / 2
    ink.box(cx - F * .1, top - F * .1, cx + F * .1, top, hexbgr('#5B6066'), lw * .5)
    kind = it.get('variant') or r.choice(('tooth', 'pot', 'skull', 'stone'))
    if kind == 'tooth':
        ink.poly([(cx - F * .07, top - F * .1), (cx + F * .07, top - F * .1), (cx + F * .02, top - F * .38), (cx - F * .02, top - F * .36)], hexbgr('#7A5235'), INK, lw * .6)
    elif kind == 'pot':
        ink.poly([(cx - F * .08, top - F * .1), (cx + F * .08, top - F * .1), (cx + F * .12, top - F * .25), (cx + F * .06, top - F * .38), (cx - F * .06, top - F * .38), (cx - F * .12, top - F * .25)], hexbgr('#B86A3A'), INK, lw * .6)
    elif kind == 'skull':
        ink.circle((cx, top - F * .24), F * .12, hexbgr('#E9DFC8'))
        ink.circle((cx - F * .04, top - F * .25), F * .025, INK)
        ink.circle((cx + F * .04, top - F * .25), F * .025, INK)
    else:
        ink.poly([(cx - F * .1, top - F * .1), (cx + F * .12, top - F * .12), (cx + F * .05, top - F * .3), (cx - F * .08, top - F * .26)], hexbgr('#8A8580'), INK, lw * .6)
    ink.box(x0 + w * .3, top + F * .2, x0 + w * .7, top + F * .32, hexbgr('#2A2B2E'), 0)
    return (x0, gt, x0 + w, gy)


def p_stairs_flight(ink, x0, gy, F, r, it, st):
    """A flight of concrete stairs rising to a landing, with a steel rail and the floor number painted on the wall."""
    w = it.get('w', 3.0) * F
    lw = F * .013
    steps = 9
    rise = F * 1.7 / steps
    run = w * .8 / steps
    pts = [(x0, gy)]
    for k in range(steps):
        pts += [(x0 + run * k, gy - rise * (k + 1)), (x0 + run * (k + 1), gy - rise * (k + 1))]
    pts += [(x0 + w, gy - rise * steps), (x0 + w, gy)]
    ink.poly(pts, hexbgr('#A8A39A'), INK, lw)
    ink.box(x0 + run * steps, gy - rise * steps - F * .04, x0 + w, gy - rise * steps, hexbgr('#8E8A82'), lw * .6)
    ink.line((x0 + run * .5, gy - F * .95), (x0 + run * (steps - .5), gy - rise * steps - F * .9), hexbgr('#D9442E'), lw * 1.6)
    for k in range(0, steps, 3):
        bx = x0 + run * (k + .5)
        ink.line((bx, gy - rise * (k + 1)), (bx, gy - rise * (k + 1) - F * .9), INK, lw * .6)
    n = str(it.get('text') or r.choice(('12', '17', '24', '29')))
    ink.box(x0 + w * .85, gy - rise * steps - F * .9, x0 + w * .99, gy - rise * steps - F * .45, hexbgr('#F2EFE6'), lw * .5)
    ink.text(n, (x0 + w * .92, gy - rise * steps - F * .67), F * .2, INK)
    return (x0, gy - rise * steps - F * 1., x0 + w, gy)


def p_conference_table(ink, x0, gy, F, r, it, st):
    """A long boardroom table with office chairs along its far side."""
    w = it.get('w', 4.0) * F
    lw = F * .013
    top = gy - F * .72
    for k in range(5):
        cx = x0 + w * (.12 + k * .19)
        back = [(cx - F * .15, top), (cx - F * .17, top - F * .38), (cx - F * .1, top - F * .48), (cx + F * .1, top - F * .48), (cx + F * .17, top - F * .38), (cx + F * .15, top)]
        ink.poly(back, hexbgr('#3F6FA8'), INK, lw * .6)
        ink.line((cx - F * .1, top - F * .4), (cx + F * .1, top - F * .4), shade(hexbgr('#3F6FA8'), .75), lw * .5)
    ink.poly([(x0, top), (x0 + w, top), (x0 + w * .97, top + F * .08), (x0 + w * .03, top + F * .08)], hexbgr(PAL['dark_wood']), INK, lw)
    ink.line((x0 + w * .08, top + F * .08), (x0 + w * .08, gy), INK, lw * 1.4)
    ink.line((x0 + w * .92, top + F * .08), (x0 + w * .92, gy), INK, lw * 1.4)
    for k in range(3):
        px = x0 + w * (.25 + k * .25)
        ink.box(px - F * .12, top - F * .05, px + F * .12, top, hexbgr('#F2EFE6'), lw * .3)
    return (x0, top - F * .55, x0 + w, gy)


def p_lifebuoy(ink, x0, gy, F, r, it, st):
    """A red and white lifebuoy hanging on a wooden post by the water."""
    lw = F * .012
    x = x0 + F * .3
    ink.box(x - F * .04, gy - F * 1.4, x + F * .04, gy, hexbgr(PAL['wood']), lw)
    c = (x, gy - F * .95)
    ink.circle(c, F * .26, hexbgr('#F2EFE6'))
    for k in range(4):
        a0 = k * 90 + 20
        ink.ellipse(c, (F * .26, F * .26), 0, hexbgr('#D9442E'), int(F * .1), a0, a0 + 45)
    ink.circle(c, F * .13, hexbgr('#8FA6B2') if not it.get('bg') else hexbgr(it['bg']))
    ink.circle(c, F * .26, INK, lw)
    ink.circle(c, F * .13, INK, lw)
    return (x0, gy - F * 1.4, x0 + F * .6, gy)


def p_perch(ink, x0, gy, F, r, it, st):
    """A long wooden roosting bar on posts in a hen house, with a row of hens asleep on it (29 Nov chickens)."""
    w = it.get('w', 2.6) * F
    lw = F * .012
    y = gy - F * .85
    ink.line((x0 + w * .05, y), (x0 + w * .05, gy), hexbgr(PAL['dark_wood']), lw * 1.4)
    ink.line((x0 + w * .95, y), (x0 + w * .95, gy), hexbgr(PAL['dark_wood']), lw * 1.4)
    ink.box(x0, y - F * .04, x0 + w, y + F * .03, hexbgr(PAL['wood']), lw * .8)
    for k in range(int(it.get('hens', 5))):
        cx = x0 + w * (.12 + k * .19)
        ink.ellipse((cx, y - F * .14), (F * .13, F * .1), 0, hexbgr('#F2EFE6'))
        ink.ellipse((cx, y - F * .14), (F * .13, F * .1), 0, INK, lw * .5)
        ink.circle((cx + F * .1, y - F * .24), F * .05, hexbgr('#F2EFE6'))
        ink.circle((cx + F * .1, y - F * .3), F * .025, hexbgr('#D9442E'))
        ink.line((cx + F * .14, y - F * .24), (cx + F * .18, y - F * .23), hexbgr('#E0B43C'), lw * .8)
    return (x0, y - F * .35, x0 + w, gy)


def p_train_car(ink, x0, gy, F, r, it, st):
    """A passenger train carriage standing at the platform: a long body, a row of windows, two sliding doors."""
    w = it.get('w', 6.0) * F
    lw = F * .014
    top = gy - F * 2.3
    body = hexbgr(it.get('colour', '#3F6FA8'))
    ink.box(x0, top, x0 + w, gy - F * .05, body, lw)
    ink.box(x0, top, x0 + w, top + F * .18, shade(body, .8), lw * .6)
    ink.box(x0, gy - F * .55, x0 + w, gy - F * .4, hexbgr('#E0B43C'), lw * .4)
    k = 0
    x = x0 + F * .3
    while x < x0 + w - F * .6:
        if k in (2, 7):
            ink.box(x, top + F * .35, x + F * .8, gy - F * .05, hexbgr('#9AA3AA'), lw)
            ink.line((x + F * .4, top + F * .35), (x + F * .4, gy - F * .05), INK, lw * .6)
            ink.box(x + F * .08, top + F * .5, x + F * .32, top + F * 1.1, hexbgr('#CFE3EA'), lw * .5)
            ink.box(x + F * .48, top + F * .5, x + F * .72, top + F * 1.1, hexbgr('#CFE3EA'), lw * .5)
            x += F * 1.0
        else:
            ink.box(x, top + F * .4, x + F * .5, top + F * 1.1, hexbgr('#CFE3EA'), lw * .7)
            x += F * .65
        k += 1
    return (x0, top, x0 + w, gy)


def p_fish_tank(ink, x0, gy, F, r, it, st):
    """An aquarium on a stand: blue water, weed, stones, a few bright fish and bubbles (29 Nov pet shop)."""
    w = it.get('w', 1.6) * F
    lw = F * .013
    stand_top = gy - F * .7
    ink.box(x0 + w * .05, stand_top, x0 + w * .95, gy, hexbgr(PAL['dark_wood']), lw)
    top = stand_top - F * .85
    level = float((st or {}).get('level', it.get('level', 1.)))
    ink.box(x0, top, x0 + w, stand_top, hexbgr('#D7E6EC'), lw)
    wt = stand_top - (stand_top - top - F * .08) * level
    ink.box(x0 + F * .02, wt, x0 + w - F * .02, stand_top - F * .02, hexbgr('#5FA8C8'), 0)
    for k in range(5):
        sx = x0 + w * (.1 + k * .2)
        ink.circle((sx, stand_top - F * .05), F * .05, hexbgr(r.choice(('#8A8580', '#A8A39A', '#C9B79A'))))
    for k in range(3):
        bx = x0 + w * (.15 + k * .33)
        ink.polyline([(bx, stand_top - F * .05), (bx - F * .05, stand_top - F * .3), (bx + F * .03, stand_top - F * .5)], hexbgr('#3F7A3C'), lw * 1.2)
    for k in range(int(it.get('fish', 5))):
        fx = x0 + w * r.uniform(.15, .85)
        fy = r.uniform(max(wt + F * .1, top + F * .1), stand_top - F * .2)
        c = hexbgr(r.choice(('#E0822B', '#E0B43C', '#C4473A', '#3F7FB5')))
        ink.ellipse((fx, fy), (F * .07, F * .04), 0, c)
        ink.poly([(fx + F * .06, fy), (fx + F * .11, fy - F * .04), (fx + F * .11, fy + F * .04)], c, None)
    for k in range(4):
        ink.circle((x0 + w * .85, stand_top - F * (.15 + k * .15)), F * .015, hexbgr('#EAF4F8'))
    return (x0, top, x0 + w, gy)


def p_veg_bed(ink, x0, gy, F, r, it, st):
    """A raised vegetable bed: a wooden frame of dark soil with tomato plants tied to canes, red fruit on them."""
    w = it.get('w', 2.4) * F
    lw = F * .012
    ink.box(x0, gy - F * .3, x0 + w, gy, hexbgr(PAL['wood']), lw)
    ink.box(x0 + F * .05, gy - F * .3, x0 + w - F * .05, gy - F * .22, hexbgr('#4A3A2A'), 0)
    n = max(3, int(w / (F * .5)))
    for k in range(n):
        cx = x0 + w * (k + .5) / n
        ink.line((cx, gy - F * .3), (cx, gy - F * 1.25), hexbgr('#C9A06E'), lw * .7)
        for j in range(5):
            y = gy - F * (.4 + j * .17)
            side = 1 if j % 2 else -1
            ink.ellipse((cx + side * F * .1, y), (F * .1, F * .05), side * 20, hexbgr('#4F8A55'))
        if not it.get('covered'):
            for j in range(2):
                ink.circle((cx + F * (.06 if j else -.07), gy - F * (.55 + j * .25)), F * .045, hexbgr('#C4473A'))
    if it.get('covered'):
        ink.poly([(x0, gy - F * .3), (x0 + w * .1, gy - F * 1.35), (x0 + w * .9, gy - F * 1.35), (x0 + w, gy - F * .3)], hexbgr('#F2F4F5'), INK, lw * .5)
    return (x0, gy - F * 1.35, x0 + w, gy)


def p_ferry(ink, x0, gy, F, r, it, st):
    """A big car ferry at the quay: a white hull with a blue stripe, rows of windows, a funnel, the bow ramp down."""
    w = it.get('w', 8.0) * F
    lw = F * .015
    top = gy - F * 2.25
    hull = [(x0, gy - F * .2), (x0 + w * .92, gy - F * .2), (x0 + w, gy - F * 1.3), (x0 + w, top + F * .9), (x0, top + F * .9)]
    ink.poly(hull, hexbgr('#F2F2EE'), INK, lw)
    ink.box(x0, gy - F * .75, x0 + w * .96, gy - F * .55, hexbgr('#2E4366'), 0)
    ink.box(x0 + w * .1, top + F * .2, x0 + w * .8, top + F * .9, hexbgr('#E9EAE6'), lw)
    for k in range(12):
        wx = x0 + w * (.13 + k * .055)
        ink.box(wx, top + F * .42, wx + w * .035, top + F * .62, hexbgr('#5F7682'), lw * .4)
    for k in range(18):
        wx = x0 + w * (.05 + k * .05)
        ink.circle((wx, top + F * 1.25), F * .06, hexbgr('#5F7682'))
    ink.box(x0 + w * .55, top - F * .3, x0 + w * .63, top + F * .2, hexbgr('#B23A2E'), lw)
    if it.get('ramp', True):
        ink.poly([(x0 - F * .1, gy - F * .3), (x0 - F * 1.1, gy - F * .02), (x0 - F * 1.0, gy + F * .02), (x0, gy - F * .2)], hexbgr('#9AA3AA'), INK, lw * .8)
    ink.box(x0 + w * .02, gy - F * 1.4, x0 + w * .18, gy - F * .3, hexbgr('#2A2B2E'), lw)
    return (x0 - F * 1.1, top - F * .3, x0 + w, gy)


def p_corn_wall(ink, x0, gy, F, r, it, st):
    """A wall of tall maize, taller than a person: stalks, long leaves, yellow cobs (29 Nov corn maze)."""
    w = it.get('w', 4.5) * F
    lw = F * .011
    back = [(x0, gy)] + [(x0 + w * k / 12, gy - F * (2.0 + .25 * r.random())) for k in range(13)] + [(x0 + w, gy)]
    ink.poly(back, hexbgr('#4E7A3A'), None)
    n = int(w / (F * .13))
    for k in range(n):
        x = x0 + k * F * .13 + r.uniform(-F * .03, F * .03)
        top = gy - F * r.uniform(2.1, 2.6)
        ink.line((x, gy), (x, top), hexbgr('#7D8450'), lw * 1.3)
        for j in range(4):
            y = gy - F * (.5 + j * .45)
            side = 1 if (j + k) % 2 else -1
            ink.polyline([(x, y), (x + side * F * .18, y - F * .12), (x + side * F * .32, y - F * .02)], hexbgr('#5E8A3E'), lw * 1.1)
        if k % 3 == 0:
            ink.ellipse((x + F * .04, gy - F * 1.3), (F * .03, F * .09), 15, hexbgr('#E0B43C'))
        ink.polyline([(x - F * .05, top + F * .1), (x, top), (x + F * .05, top + F * .1)], hexbgr('#C9A06E'), lw)
    return (x0, gy - F * 2.6, x0 + w, gy)


def p_rink_boards(ink, x0, gy, F, r, it, st):
    """The low white boards around an ice rink with a blue rail on top and the clear safety glass above them."""
    w = it.get('w', 4.0) * F
    lw = F * .012
    top = gy - F * .9
    ink.box(x0, gy - F * 2.0, x0 + w, top, hexbgr('#DCE8EE'), lw * .4)
    ink.box(x0, top, x0 + w, gy, hexbgr('#F4F6F7'), lw)
    ink.box(x0, top - F * .06, x0 + w, top, hexbgr('#3F6FA8'), lw * .6)
    ink.box(x0, gy - F * .12, x0 + w, gy, hexbgr('#E0B43C'), 0)
    for k in range(int(w / (F * 1.3))):
        ax = x0 + F * .2 + k * F * 1.3
        ink.box(ax, top + F * .2, ax + F * .9, top + F * .55, hexbgr(r.choice(('#C4473A', '#3F7FB5', '#4F8A55', '#D9822B'))), lw * .4)
    return (x0, gy - F * 2.0, x0 + w, gy)


def p_pillar_box(ink, x0, gy, F, r, it, st):
    """A red round-topped post box with its slot and the collection plate."""
    lw = F * .013
    w = F * .5
    top = gy - F * 1.25
    ink.box(x0, top + F * .15, x0 + w, gy, hexbgr('#C4302B'), lw)
    ink.ellipse((x0 + w / 2, top + F * .15), (w / 2, F * .15), 0, hexbgr('#C4302B'), -1, 180, 360)
    ink.ellipse((x0 + w / 2, top + F * .15), (w / 2, F * .15), 0, INK, lw, 180, 360)
    ink.box(x0 + w * .15, top + F * .32, x0 + w * .85, top + F * .38, hexbgr('#2A2B2E'), 0)
    ink.box(x0 + w * .25, top + F * .5, x0 + w * .75, top + F * .7, hexbgr('#F2EFE6'), lw * .4)
    ink.box(x0 - F * .03, gy - F * .1, x0 + w + F * .03, gy, hexbgr('#2A2B2E'), 0)
    return (x0, top, x0 + w, gy)


def p_kite_tree(ink, x0, gy, F, r, it, st):
    """A big oak with a red diamond kite caught in its top branches, the string hanging down (29 Nov kite festival).
    Low enough that the kite sits inside a wide shot: at 3.4 tall it was always above the frame."""
    w = it.get('w', 2.4) * F
    lw = F * .014
    cx = x0 + w / 2
    ink.poly([(cx - F * .14, gy), (cx - F * .09, gy - F * 1.45), (cx + F * .09, gy - F * 1.45), (cx + F * .14, gy)], hexbgr(PAL['bark']), INK, lw)
    ink.line((cx, gy - F * 1.1), (cx - F * .45, gy - F * 1.45), hexbgr(PAL['bark']), lw * 2)
    ink.line((cx, gy - F * 1.2), (cx + F * .4, gy - F * 1.5), hexbgr(PAL['bark']), lw * 2)
    for dx, dy in ((-.6, 1.5), (.55, 1.55), (0, 1.95), (-.3, 1.8), (.35, 1.85)):
        ink.circle((cx + F * dx, gy - F * dy), F * .5, hexbgr(PAL['leaf']))
    for dx, dy in ((-.6, 1.5), (.55, 1.55), (0, 1.95)):
        ink.circle((cx + F * dx, gy - F * dy), F * .5, INK, lw * .5)
    if not it.get('free'):
        kx, ky = cx + F * .55, gy - F * 1.5
        ink.poly([(kx, ky - F * .22), (kx + F * .15, ky), (kx, ky + F * .24), (kx - F * .15, ky)], hexbgr('#D9442E'), INK, lw * .7)
        ink.line((kx, ky - F * .22), (kx, ky + F * .24), INK, lw * .4)
        ink.polyline([(kx, ky + F * .24), (kx + F * .08, ky + F * .5), (kx - F * .04, ky + F * .75), (kx + F * .04, gy - F * .55)], hexbgr('#F2EFE6'), lw * .5)
    return (x0, gy - F * 2.45, x0 + w, gy)


def p_lantern(ink, x0, gy, F, r, it, st):
    w, h = F * .1, F * .2
    lw = F * .01
    on = float((st or {}).get('on', 1.))
    x = x0 + w / 2
    ink.box(x - w / 2, gy - h * .18, x + w / 2, gy, shade(hexbgr(PAL['glass']), .65), lw)
    ink.box(x - w * .4, gy - h * .78, x + w * .4, gy - h * .18, mix((140, 150, 150), (210, 240, 250), on), lw)
    ink.box(x - w / 2, gy - h * .9, x + w / 2, gy - h * .78, shade(hexbgr(PAL['glass']), .65), lw)
    ink.polyline([(x - w * .35, gy - h * .9), (x, gy - h * 1.25), (x + w * .35, gy - h * .9)], INK, lw)
    return (x0, gy - h * 1.25, x0 + w, gy)


def p_cart(ink, x0, gy, F, r, it, st):
    w, h = F * .55, F * .42
    lw = F * .012
    top = gy - h
    ink.poly([(x0, top), (x0 + w, top), (x0 + w * .9, top + h * .58), (x0 + w * .1, top + h * .58)], (225, 225, 220), INK, lw)
    for k in range(1, 5):
        xx = x0 + w * k / 5
        ink.line((xx, top), (xx - (xx - x0 - w / 2) * .1, top + h * .58), (150, 150, 150), lw * .6)
    ink.line((x0 + w, top), (x0 + w * 1.15, top - h * .25), INK, lw * 1.3)
    ink.line((x0 + w * .1, top + h * .58), (x0 + w * .15, gy - F * .05), INK, lw)
    ink.line((x0 + w * .9, top + h * .58), (x0 + w * .85, gy - F * .05), INK, lw)
    for xx in (x0 + w * .15, x0 + w * .85):
        ink.circle((xx, gy - F * .035), F * .035, INK)
    return (x0, top - h * .25, x0 + w * 1.15, gy)


# ---- outdoors

def p_tree(ink, x0, gy, F, r, it, st):
    h = it.get('h', r.uniform(1.9, 2.8)) * F
    w = h * .62
    cx = x0 + w / 2
    lw = F * .012
    ink.box(cx - F * .07, gy - h * .45, cx + F * .07, gy, hexbgr(PAL['bark']), lw)
    leaf = hexbgr(it.get('leaf') or r.choice((PAL['leaf'], PAL['leaf_dark'], '#6FA04E', '#7FA35A')))
    if it.get('season') == 'autumn':
        leaf = hexbgr(r.choice(('#D9822B', '#C9A13C', '#B5523E')))
    for dx, dy, rr in ((0, -.62, .3), (-.17, -.5, .22), (.17, -.5, .22), (0, -.42, .24)):
        ink.circle((cx + dx * h, gy + dy * h), rr * h, leaf)
    for dx, dy, rr in ((0, -.62, .3), (-.17, -.5, .22), (.17, -.5, .22)):
        ink.ellipse((cx + dx * h, gy + dy * h), (rr * h, rr * h), 0, INK, lw, 190, 350)
    return (x0, gy - h * .92, x0 + w, gy)


def p_pine(ink, x0, gy, F, r, it, st):
    h = it.get('h', r.uniform(2., 3.)) * F
    w = h * .5
    cx = x0 + w / 2
    lw = F * .012
    col = hexbgr(it.get('leaf') or r.choice(('#3F6E4A', '#4A7A50', '#365F42')))
    ink.box(cx - F * .05, gy - h * .15, cx + F * .05, gy, hexbgr(PAL['bark']), lw)
    for k in range(3):
        y1 = gy - h * (.12 + k * .26)
        ink.poly([(cx - w * (.5 - k * .1), y1), (cx + w * (.5 - k * .1), y1), (cx, y1 - h * .42)], col, INK, lw)
    if it.get('snow'):
        ink.poly([(cx - w * .12, gy - h * .8), (cx + w * .12, gy - h * .8), (cx, gy - h * .96)], (245, 245, 245), INK, lw * .6)
    return (x0, gy - h, x0 + w, gy)


def p_palm(ink, x0, gy, F, r, it, st):
    h = it.get('h', 2.6) * F
    lw = F * .012
    top = (x0 + h * .25, gy - h)
    ink.polyline([(x0, gy), (x0 + h * .1, gy - h * .5), top], hexbgr(PAL['bark']), F * .08)
    for a in (-160, -120, -60, -20, 200):
        ra = math.radians(a)
        ink.poly([top, (top[0] + math.cos(ra) * h * .45, top[1] + math.sin(ra) * h * .2 + h * .12), (top[0] + math.cos(ra) * h * .3, top[1] + math.sin(ra) * h * .1)],
                 hexbgr(PAL['leaf']), INK, lw)
    return (x0 - h * .2, gy - h * 1.1, x0 + h * .7, gy)


def p_bush(ink, x0, gy, F, r, it, st):
    w = it.get('w', r.uniform(.7, 1.2)) * F
    col = hexbgr(r.choice((PAL['leaf'], PAL['leaf_dark'], '#6FA04E')))
    for k in range(3):
        ink.circle((x0 + w * (.25 + k * .25), gy - w * (.22 + .08 * (k == 1))), w * .26, col)
    ink.line((x0, gy), (x0 + w, gy), INK, F * .01)
    return (x0, gy - w * .55, x0 + w, gy)


def statue_figure(ink, cx, base, s, kind='lion', col=None):
    """A statue standing on `base` (its bottom middle), about s high: a sitting lion or a robed figure, gold by default
    (28 Nov: "move the Golden Lion to the basement" never showed the lion). Returns its box."""
    col = col or hexbgr('#D9A932')
    dark = shade(col, .72)
    lw = max(1., s * .02)
    if kind == 'lion':
        # haunches, chest, front legs, the mane round the head, a tail curling up behind
        ink.ellipse((cx - s * .14, base - s * .2), (s * .26, s * .2), 0, col)
        ink.ellipse((cx - s * .14, base - s * .2), (s * .26, s * .2), 0, INK, int(lw))
        ink.poly([(cx - s * .05, base - s * .42), (cx + s * .2, base - s * .52), (cx + s * .24, base), (cx + s * .1, base), (cx + s * .02, base - s * .12)], col, INK, lw)
        ink.line((cx + s * .16, base - s * .3), (cx + s * .16, base), dark, s * .025)
        ink.circle((cx + s * .2, base - s * .64), s * .19, dark)
        ink.circle((cx + s * .2, base - s * .64), s * .19, INK, int(lw))
        ink.circle((cx + s * .24, base - s * .63), s * .11, col)
        ink.circle((cx + s * .29, base - s * .66), s * .016, INK)
        ink.polyline([(cx - s * .38, base - s * .12), (cx - s * .5, base - s * .28), (cx - s * .44, base - s * .4)], dark, s * .03)
        return (cx - s * .5, base - s * .84, cx + s * .4, base)
    ink.poly([(cx - s * .16, base), (cx - s * .1, base - s * .62), (cx + s * .1, base - s * .62), (cx + s * .16, base)], col, INK, lw)
    ink.circle((cx, base - s * .74), s * .12, col)
    ink.circle((cx, base - s * .74), s * .12, INK, int(lw))
    ink.line((cx - s * .1, base - s * .5), (cx + s * .12, base - s * .3), dark, s * .02)
    return (cx - s * .18, base - s * .86, cx + s * .18, base)


def p_statue(ink, x0, gy, F, r, it, st):
    """A statue on a heavy wooden plinth: a lion when the story's is one (the name tells), else a robed figure."""
    w = it.get('w', 1.0) * F
    cx = x0 + w / 2
    top = gy - F * .55
    ink.box(cx - w * .32, top, cx + w * .32, gy, hexbgr(PAL['dark_wood']), F * .012)
    ink.box(cx - w * .38, top - F * .05, cx + w * .38, top + F * .02, hexbgr(PAL['wood']), F * .012)
    kind = 'lion' if re.search(r'lion', ' '.join(str(x) for x in (it.get('text'), it.get('name'), it.get('variant')) if x), re.I) or it.get('kind') == 'lion_statue' else 'figure'
    box = statue_figure(ink, cx, top - F * .05, F * (.85 if kind == 'lion' else 1.), kind)
    return (min(x0, box[0]), box[1], max(x0 + w, box[2]), gy)


def p_cactus(ink, x0, gy, F, r, it, st):
    """A tall desert cactus with two raised arms."""
    w = it.get('w', .7) * F
    h = F * r.uniform(1.2, 1.9)
    col = hexbgr('#5E8F4A')
    cx = x0 + w / 2
    lw = F * .012
    ink.box(cx - w * .14, gy - h, cx + w * .14, gy, col, lw)
    for side, y, up in ((-1, .55, .3), (1, .42, .25)):
        ax = cx + side * w * .14
        ink.box(min(ax, ax + side * w * .3), gy - h * y - w * .1, max(ax, ax + side * w * .3), gy - h * y + w * .1, col, lw)
        tip = ax + side * w * .3
        ink.box(min(tip, tip - side * w * .2), gy - h * (y + up), max(tip, tip - side * w * .2), gy - h * y + w * .1, col, lw)
    for k in range(4):
        ink.line((cx, gy - h * (.15 + .2 * k)), (cx, gy - h * (.25 + .2 * k)), shade(col, .75), F * .006)
    return (x0, gy - h, x0 + w, gy)


def p_dry_shrub(ink, x0, gy, F, r, it, st):
    """A dry desert shrub: brown twigs, no leaves."""
    w = it.get('w', .8) * F
    col = hexbgr('#8A6A45')
    base = (x0 + w / 2, gy)
    for k in range(9):
        a = math.radians(200 + k * 140 / 8)
        ln = w * r.uniform(.35, .55)
        tip = (base[0] + math.cos(a) * ln, base[1] + math.sin(a) * ln * .9)
        ink.line(base, tip, col, F * .01)
        ink.line(tip, (tip[0] + F * r.uniform(-.08, .08), tip[1] - F * .07), col, F * .006)
    return (x0, gy - w * .5, x0 + w, gy)


def p_building(ink, x0, gy, F, r, it, st):
    """An apartment block or office front: floors of windows, a door at street level, maybe a sign."""
    floors = int(it.get('floors', r.randint(3, 6)))
    w = it.get('w', r.uniform(2.2, 3.4)) * F
    fh = F * .78
    h = floors * fh + F * .3
    lw = F * .013
    col = colour(it.get('colour') or r.choice(('#C9B8A0', '#B5A493', '#9FAAB5', '#C49A82', '#A8B59A', '#D8CDB5')))
    ink.box(x0, gy - h, x0 + w, gy, col, lw)
    ink.box(x0 - F * .05, gy - h - F * .08, x0 + w + F * .05, gy - h, shade(col, .7), lw)
    night = it.get('night')
    for f in range(floors):
        y = gy - F * .3 - (f + 1) * fh + F * .18
        n = max(2, int(w / (F * .55)))
        for k in range(n):
            wx = x0 + w * (k + .5) / n - F * .14
            lit = night and r.random() < .45
            ink.box(wx, y, wx + F * .28, y + F * .38, (130, 220, 245) if lit else hexbgr(PAL['glass']), lw * .7)
    dx = x0 + w * r.uniform(.3, .6)
    ink.box(dx, gy - F * .85, dx + F * .5, gy, hexbgr(PAL['dark_wood']), lw)
    if it.get('sign'):
        ink.box(x0 + w * .1, gy - F * 1.12, x0 + w * .9, gy - F * .9, hexbgr(PAL['navy']), lw * .8)
        ink.text(str(it['sign'])[:16], (x0 + w / 2, gy - F * 1.01), F * .11, (240, 240, 235), max(1, int(F * .01)))
    return (x0, gy - h, x0 + w, gy)


def p_house(ink, x0, gy, F, r, it, st):
    w = it.get('w', 2.4) * F
    h = F * 1.5
    lw = F * .013
    col = colour(it.get('colour') or r.choice(('#E8D9B5', '#C9D5DE', '#E2C2B0', '#D2E0C2')))
    ink.box(x0, gy - h, x0 + w, gy, col, lw)
    ink.poly([(x0 - F * .12, gy - h), (x0 + w + F * .12, gy - h), (x0 + w / 2, gy - h - F * .9)], hexbgr(PAL['roof']), INK, lw)
    ink.box(x0 + w * .42, gy - F * .9, x0 + w * .62, gy, hexbgr(PAL['dark_wood']), lw)
    for wx in (x0 + w * .12, x0 + w * .72):
        ink.box(wx, gy - F * 1.2, wx + F * .4, gy - F * .75, hexbgr(PAL['glass']), lw * .8)
        ink.line((wx + F * .2, gy - F * 1.2), (wx + F * .2, gy - F * .75), INK, lw * .6)
    return (x0 - F * .12, gy - h - F * .9, x0 + w + F * .12, gy)


def p_shopfront(ink, x0, gy, F, r, it, st):
    w = it.get('w', 3.) * F
    h = F * 2.0
    lw = F * .013
    col = colour(it.get('colour') or r.choice(('#B23A2E', '#2F7F86', '#3F6FA8', '#4F8A55', '#7A5B95')))
    ink.box(x0, gy - h, x0 + w, gy, hexbgr(PAL['cream']), lw)
    ink.box(x0 - F * .05, gy - h, x0 + w + F * .05, gy - h + F * .3, col, lw)
    ink.text(str(it.get('sign') or 'SHOP')[:14].upper(), (x0 + w / 2, gy - h + F * .15), F * .15, (245, 245, 240), max(1, int(F * .012)))
    for k in range(5):     # striped awning
        a = x0 + w * k / 5
        ink.poly([(a, gy - h + F * .3), (a + w / 5, gy - h + F * .3), (a + w / 5, gy - h + F * .5), (a, gy - h + F * .5)],
                 col if k % 2 else (240, 240, 235), INK, lw * .7)
    ink.box(x0 + w * .08, gy - F * 1.3, x0 + w * .62, gy - F * .1, hexbgr(PAL['glass']), lw)
    ink.box(x0 + w * .7, gy - F * 1.35, x0 + w * .92, gy, hexbgr(PAL['glass_dark']), lw)
    return (x0, gy - h, x0 + w, gy)


def p_street_lamp(ink, x0, gy, F, r, it, st):
    on = float((st or {}).get('on', it.get('on', 1.)))
    h = F * 2.3
    lw = F * .012
    ink.line((x0, gy), (x0, gy - h), hexbgr(PAL['dark_grey']), F * .045)
    ink.line((x0, gy - h), (x0 + F * .3, gy - h + F * .05), hexbgr(PAL['dark_grey']), F * .035)
    ink.poly([(x0 + F * .2, gy - h + F * .05), (x0 + F * .45, gy - h + F * .05), (x0 + F * .4, gy - h + F * .14), (x0 + F * .25, gy - h + F * .14)],
             mix((120, 130, 130), (170, 235, 250), on), INK, lw)
    return (x0 - F * .05, gy - h, x0 + F * .45, gy)


def p_traffic_light(ink, x0, gy, F, r, it, st):
    h = F * 1.9
    lw = F * .012
    state = (st or {}).get('light', it.get('light', 'red'))
    ink.line((x0, gy), (x0, gy - h), hexbgr(PAL['dark_grey']), F * .04)
    ink.box(x0 - F * .09, gy - h - F * .5, x0 + F * .09, gy - h, hexbgr(PAL['black']), lw)
    for k, c in enumerate(('red', 'yellow', 'green')):
        ink.circle((x0, gy - h - F * (.41 - k * .16)), F * .055, hexbgr(PAL[c]) if state == c else (70, 70, 70))
    return (x0 - F * .09, gy - h - F * .5, x0 + F * .09, gy)


def p_car(ink, x0, gy, F, r, it, st):
    w = it.get('w', 1.9) * F
    lw = F * .014
    col = colour(it.get('colour') or r.choice(('#B23A2E', '#3F6FA8', '#E3B52B', '#ECEAE4', '#4F8A55', '#2A2B2E')))
    body = gy - F * .12
    ink.poly([(x0, body), (x0, body - F * .32), (x0 + w * .2, body - F * .36), (x0 + w * .32, body - F * .62), (x0 + w * .72, body - F * .62),
              (x0 + w * .86, body - F * .36), (x0 + w, body - F * .3), (x0 + w, body)], col, INK, lw)
    ink.poly([(x0 + w * .35, body - F * .56), (x0 + w * .51, body - F * .56), (x0 + w * .51, body - F * .38), (x0 + w * .27, body - F * .38)], hexbgr(PAL['glass']), INK, lw * .7)
    ink.poly([(x0 + w * .54, body - F * .56), (x0 + w * .7, body - F * .56), (x0 + w * .8, body - F * .38), (x0 + w * .54, body - F * .38)], hexbgr(PAL['glass']), INK, lw * .7)
    for wx in (x0 + w * .2, x0 + w * .8):
        ink.circle((wx, gy - F * .14), F * .14, hexbgr(PAL['black']))
        ink.circle((wx, gy - F * .14), F * .06, hexbgr(PAL['steel']))
    ink.box(x0 + w * .95, body - F * .28, x0 + w + F * .01, body - F * .2, hexbgr(PAL['yellow']), lw * .5)
    return (x0, body - F * .62, x0 + w, gy)


def p_bus(ink, x0, gy, F, r, it, st):
    w = it.get('w', 4.2) * F
    lw = F * .014
    col = colour(it.get('colour') or r.choice(('#E3B52B', '#B23A2E', '#3F6FA8', '#4F8A55')))
    top = gy - F * 1.45
    ink.box(x0, top, x0 + w, gy - F * .15, col, lw)
    n = int(w / (F * .55))
    for k in range(n - 1):
        wx = x0 + F * .25 + k * F * .55
        ink.box(wx, top + F * .15, wx + F * .45, top + F * .6, hexbgr(PAL['glass']), lw * .7)
    ink.box(x0 + w - F * .55, top + F * .15, x0 + w - F * .1, gy - F * .25, hexbgr(PAL['glass_dark']), lw * .7)
    for wx in (x0 + w * .15, x0 + w * .82):
        ink.circle((wx, gy - F * .16), F * .16, hexbgr(PAL['black']))
        ink.circle((wx, gy - F * .16), F * .06, hexbgr(PAL['steel']))
    return (x0, top, x0 + w, gy)


def p_truck(ink, x0, gy, F, r, it, st):
    w = it.get('w', 3.6) * F
    lw = F * .014
    col = colour(it.get('colour') or r.choice(('#B23A2E', '#ECEAE4', '#3F6FA8')))
    ink.box(x0, gy - F * 1.5, x0 + w * .7, gy - F * .2, colour('#DAD6CC'), lw)
    ink.poly([(x0 + w * .72, gy - F * .2), (x0 + w * .72, gy - F * 1.2), (x0 + w * .9, gy - F * 1.2), (x0 + w, gy - F * .75), (x0 + w, gy - F * .2)], col, INK, lw)
    ink.poly([(x0 + w * .76, gy - F * 1.1), (x0 + w * .89, gy - F * 1.1), (x0 + w * .96, gy - F * .78), (x0 + w * .76, gy - F * .78)], hexbgr(PAL['glass']), INK, lw * .7)
    for wx in (x0 + w * .15, x0 + w * .55, x0 + w * .85):
        ink.circle((wx, gy - F * .17), F * .17, hexbgr(PAL['black']))
    return (x0, gy - F * 1.5, x0 + w, gy)


def p_road_gate(ink, x0, gy, F, r, it, st):
    """A heavy steel gate across a road (27 Nov "The Lever and Tarp": the story's gate was a building door or nothing):
    two posts, a barred steel panel with a striped top rail and a black rubber bumper along the bottom, `lift` 0..1
    raising the panel off the ground (st['lift'])."""
    w, h = it.get('w', 3.2) * F, it.get('h', 1.4) * F
    lift = float((st or {}).get('lift', 0.)) * F * .18
    lw = F * .014
    steel, dark = hexbgr(PAL['steel']), hexbgr(PAL['dark_grey'])
    post = F * .12
    bottom = gy - lift
    top = gy - h
    for px in (x0, x0 + w - post):
        ink.box(px, top - F * .1, px + post, gy, dark, lw)
    px0, px1 = x0 + post, x0 + w - post
    ink.box(px0, top, px1, bottom - F * .07, steel, lw)
    n = max(6, int((px1 - px0) / (F * .16)))
    for k in range(1, n):
        x = px0 + (px1 - px0) * k / n
        ink.line((x, top + F * .14), (x, bottom - F * .1), INK, lw * .8)
    ink.line((px0, top + (bottom - top) * .55), (px1, top + (bottom - top) * .55), INK, lw * 1.2)
    stripe = F * .12
    ink.box(px0, top, px1, top + stripe, hexbgr(PAL['yellow']), lw)
    x = px0
    while x < px1 - F * .05:
        ink.poly([(x, top + stripe), (x + F * .1, top), (min(px1, x + F * .2), top), (min(px1, x + F * .1), top + stripe)], INK, None, 1)
        x += F * .28
    ink.box(px0, bottom - F * .07, px1, bottom, hexbgr(PAL['black']), lw)
    return (x0, top - F * .1, x0 + w, gy)


def p_fence(ink, x0, gy, F, r, it, st):
    w = it.get('w', 3.) * F
    h = F * .6
    lw = F * .011
    wood = it.get('kind', 'wood') == 'wood'
    col = hexbgr(PAL['light_wood'] if wood else PAL['steel'])
    ink.line((x0, gy - h * .7), (x0 + w, gy - h * .7), INK, lw)
    ink.line((x0, gy - h * .3), (x0 + w, gy - h * .3), INK, lw)
    x = x0
    while x < x0 + w:
        if wood:
            ink.poly([(x, gy), (x, gy - h * .9), (x + F * .07, gy - h), (x + F * .14, gy - h * .9), (x + F * .14, gy)], col, INK, lw)
            x += F * .22
        else:
            ink.line((x, gy), (x, gy - h), INK, lw)
            x += F * .12
    return (x0, gy - h, x0 + w, gy)


def p_bench(ink, x0, gy, F, r, it, st):
    w = F * 1.3
    lw = F * .012
    wood = hexbgr(PAL['wood'])
    ink.box(x0, gy - F * .42, x0 + w, gy - F * .36, wood, lw)
    ink.box(x0, gy - F * .62, x0 + w, gy - F * .55, wood, lw)
    for lx in (x0 + F * .1, x0 + w - F * .1):
        ink.line((lx, gy - F * .62), (lx, gy), INK, lw * 1.6)
    return (x0, gy - F * .62, x0 + w, gy)


def p_bus_stop(ink, x0, gy, F, r, it, st):
    w = F * 1.6
    lw = F * .013
    ink.box(x0, gy - F * 1.5, x0 + w, gy - F * 1.4, hexbgr(PAL['dark_grey']), lw)
    ink.box(x0 + F * .05, gy - F * 1.4, x0 + w - F * .05, gy - F * .2, mix(hexbgr(PAL['glass']), (255, 255, 255), .3), lw * .7)
    ink.line((x0 + F * .05, gy - F * 1.4), (x0 + F * .05, gy), INK, lw * 1.4)
    ink.line((x0 + w - F * .05, gy - F * 1.4), (x0 + w - F * .05, gy), INK, lw * 1.4)
    ink.box(x0 + w + F * .1, gy - F * 1.9, x0 + w + F * .4, gy - F * 1.6, hexbgr(PAL['blue']), lw)
    ink.text('BUS', (x0 + w + F * .25, gy - F * 1.75), F * .09, (245, 245, 245), 1)
    ink.line((x0 + w + F * .25, gy - F * 1.6), (x0 + w + F * .25, gy), INK, lw)
    return (x0, gy - F * 1.9, x0 + w + F * .4, gy)


def p_hydrant(ink, x0, gy, F, r, it, st):
    lw = F * .012
    ink.box(x0, gy - F * .38, x0 + F * .2, gy, hexbgr(PAL['red']), lw)
    ink.ellipse((x0 + F * .1, gy - F * .4), (F * .12, F * .05), 0, hexbgr(PAL['red']))
    ink.box(x0 - F * .06, gy - F * .28, x0 + F * .26, gy - F * .2, hexbgr(PAL['red']), lw)
    return (x0 - F * .06, gy - F * .45, x0 + F * .26, gy)


def p_tent(ink, x0, gy, F, r, it, st):
    w = it.get('w', 1.8) * F
    lw = F * .013
    col = colour(it.get('colour') or r.choice(('#D9822B', '#3F6FA8', '#4F8A55', '#B23A2E')))
    ink.poly([(x0, gy), (x0 + w / 2, gy - F * 1.0), (x0 + w, gy)], col, INK, lw)
    ink.poly([(x0 + w * .42, gy), (x0 + w / 2, gy - F * .7), (x0 + w * .58, gy)], shade(col, .55), INK, lw * .7)
    return (x0, gy - F * 1.0, x0 + w, gy)


def p_campfire(ink, x0, gy, F, r, it, st):
    on = float((st or {}).get('on', it.get('on', 1.)))
    lw = F * .012
    w = F * .6
    ink.line((x0, gy - F * .02), (x0 + w, gy - F * .1), hexbgr(PAL['bark']), F * .06)
    ink.line((x0, gy - F * .1), (x0 + w, gy - F * .02), hexbgr(PAL['bark']), F * .06)
    if on > .1:
        ink.poly([(x0 + w * .2, gy - F * .08), (x0 + w * .35, gy - F * .45 * on), (x0 + w * .5, gy - F * .3 * on), (x0 + w * .62, gy - F * .55 * on), (x0 + w * .8, gy - F * .08)],
                 hexbgr(PAL['flame']), INK, lw * .7)
        ink.poly([(x0 + w * .35, gy - F * .08), (x0 + w * .5, gy - F * .3 * on), (x0 + w * .65, gy - F * .08)], hexbgr(PAL['fire']), None)
    return (x0, gy - F * .55, x0 + w, gy)


def p_rock(ink, x0, gy, F, r, it, st):
    w = it.get('w', r.uniform(.5, 1.1)) * F
    h = w * r.uniform(.45, .7)
    ink.poly([(x0, gy), (x0 + w * .1, gy - h * .6), (x0 + w * .35, gy - h), (x0 + w * .75, gy - h * .85), (x0 + w, gy - h * .3), (x0 + w, gy)],
             hexbgr(PAL['rock']), INK, F * .012)
    return (x0, gy - h, x0 + w, gy)


def p_log(ink, x0, gy, F, r, it, st):
    w = F * 1.3
    ink.box(x0, gy - F * .25, x0 + w, gy, hexbgr(PAL['bark']), F * .012)
    ink.ellipse((x0 + w, gy - F * .125), (F * .07, F * .125), 0, hexbgr(PAL['light_wood']))
    ink.ellipse((x0 + w, gy - F * .125), (F * .07, F * .125), 0, INK, F * .01)
    return (x0, gy - F * .25, x0 + w + F * .07, gy)


def p_signpost(ink, x0, gy, F, r, it, st):
    lw = F * .012
    ink.line((x0, gy), (x0, gy - F * 1.3), hexbgr(PAL['bark']), F * .05)
    ink.poly([(x0 - F * .1, gy - F * 1.25), (x0 + F * .55, gy - F * 1.25), (x0 + F * .68, gy - F * 1.13), (x0 + F * .55, gy - F * 1.01), (x0 - F * .1, gy - F * 1.01)],
             hexbgr(PAL['light_wood']), INK, lw)
    if it.get('text'):
        ink.text(str(it['text'])[:10].upper(), (x0 + F * .27, gy - F * 1.13), F * .08, INK, 1)
    return (x0 - F * .1, gy - F * 1.3, x0 + F * .68, gy)


def p_barn(ink, x0, gy, F, r, it, st):
    w = F * 2.8
    lw = F * .014
    red = hexbgr(PAL['red'])
    ink.poly([(x0, gy), (x0, gy - F * 1.6), (x0 + w * .25, gy - F * 2.2), (x0 + w * .75, gy - F * 2.2), (x0 + w, gy - F * 1.6), (x0 + w, gy)], red, INK, lw)
    ink.box(x0 + w * .3, gy - F * 1.3, x0 + w * .7, gy, shade(red, .7), lw)
    ink.line((x0 + w * .3, gy - F * 1.3), (x0 + w * .7, gy), (240, 240, 240), lw)
    ink.line((x0 + w * .7, gy - F * 1.3), (x0 + w * .3, gy), (240, 240, 240), lw)
    return (x0, gy - F * 2.2, x0 + w, gy)


def p_hay(ink, x0, gy, F, r, it, st):
    ink.box(x0, gy - F * .5, x0 + F * .75, gy, hexbgr(PAL['yellow']), F * .012)
    for k in range(1, 4):
        ink.line((x0 + F * .05, gy - F * .5 * k / 4), (x0 + F * .7, gy - F * .5 * k / 4), shade(hexbgr(PAL['yellow']), .75), F * .007)
    return (x0, gy - F * .5, x0 + F * .75, gy)


def p_tractor(ink, x0, gy, F, r, it, st):
    lw = F * .014
    g = hexbgr(PAL['green'])
    ink.box(x0 + F * .3, gy - F * .8, x0 + F * 1.6, gy - F * .3, g, lw)
    ink.box(x0 + F * .3, gy - F * 1.4, x0 + F * .9, gy - F * .8, hexbgr(PAL['glass']), lw)
    ink.circle((x0 + F * .5, gy - F * .38), F * .38, hexbgr(PAL['black']))
    ink.circle((x0 + F * .5, gy - F * .38), F * .15, hexbgr(PAL['yellow']))
    ink.circle((x0 + F * 1.45, gy - F * .2), F * .2, hexbgr(PAL['black']))
    return (x0 + F * .12, gy - F * 1.4, x0 + F * 1.65, gy)


def p_boat(ink, x0, gy, F, r, it, st):
    w = F * 2.2
    lw = F * .014
    ink.poly([(x0, gy - F * .5), (x0 + w, gy - F * .5), (x0 + w * .85, gy), (x0 + w * .12, gy)], colour(r.choice(('#ECEAE4', '#3F6FA8', '#B23A2E'))), INK, lw)
    ink.line((x0 + w * .5, gy - F * .5), (x0 + w * .5, gy - F * 2), INK, lw * 1.4)
    ink.poly([(x0 + w * .52, gy - F * 1.95), (x0 + w * .52, gy - F * .65), (x0 + w * .9, gy - F * .65)], (240, 240, 235), INK, lw)
    return (x0, gy - F * 2, x0 + w, gy)


def p_umbrella(ink, x0, gy, F, r, it, st):
    lw = F * .012
    ink.line((x0 + F * .6, gy), (x0 + F * .6, gy - F * 1.3), INK, lw * 1.4)
    ink.poly([(x0, gy - F * 1.2), (x0 + F * .6, gy - F * 1.55), (x0 + F * 1.2, gy - F * 1.2)], colour(r.choice(('#B23A2E', '#E3B52B', '#2F7F86'))), INK, lw)
    return (x0, gy - F * 1.55, x0 + F * 1.2, gy)


def p_snowman(ink, x0, gy, F, r, it, st):
    w = (245, 245, 248)
    ink.circle((x0 + F * .3, gy - F * .28), F * .28, w)
    ink.circle((x0 + F * .3, gy - F * .28), F * .28, INK, F * .011)
    ink.circle((x0 + F * .3, gy - F * .72), F * .19, w)
    ink.circle((x0 + F * .3, gy - F * .72), F * .19, INK, F * .011)
    ink.poly([(x0 + F * .3, gy - F * .72), (x0 + F * .5, gy - F * .7), (x0 + F * .3, gy - F * .68)], hexbgr(PAL['orange']), None)
    return (x0, gy - F * .92, x0 + F * .6, gy)


def p_gas_pump(ink, x0, gy, F, r, it, st):
    lw = F * .013
    ink.box(x0, gy - F * 1.3, x0 + F * .6, gy, hexbgr(PAL['red']), lw)
    ink.box(x0 + F * .08, gy - F * 1.15, x0 + F * .52, gy - F * .8, hexbgr(PAL['screen_on']), lw * .7)
    ink.polyline([(x0 + F * .6, gy - F * .7), (x0 + F * .8, gy - F * .6), (x0 + F * .8, gy - F * .3)], INK, lw * 1.3)
    return (x0, gy - F * 1.3, x0 + F * .85, gy)


def p_phone_booth(ink, x0, gy, F, r, it, st):
    lw = F * .013
    ink.box(x0, gy - F * 2.0, x0 + F * .75, gy, hexbgr(PAL['red']), lw)
    for k in range(3):
        ink.box(x0 + F * .1, gy - F * (1.75 - k * .45), x0 + F * .65, gy - F * (1.38 - k * .45), hexbgr(PAL['glass']), lw * .6)
    return (x0, gy - F * 2.0, x0 + F * .75, gy)


def p_mailbox(ink, x0, gy, F, r, it, st):
    lw = F * .012
    ink.line((x0 + F * .15, gy), (x0 + F * .15, gy - F * .7), INK, lw * 1.6)
    ink.box(x0, gy - F * 1.0, x0 + F * .45, gy - F * .7, hexbgr(PAL['blue']), lw)
    return (x0, gy - F * 1.0, x0 + F * .45, gy)


def p_well(ink, x0, gy, F, r, it, st):
    lw = F * .013
    ink.box(x0, gy - F * .5, x0 + F * .9, gy, hexbgr(PAL['rock']), lw)
    ink.line((x0 + F * .08, gy - F * .5), (x0 + F * .08, gy - F * 1.2), hexbgr(PAL['bark']), lw * 2)
    ink.line((x0 + F * .82, gy - F * .5), (x0 + F * .82, gy - F * 1.2), hexbgr(PAL['bark']), lw * 2)
    ink.poly([(x0 - F * .1, gy - F * 1.15), (x0 + F * .45, gy - F * 1.5), (x0 + F * 1.0, gy - F * 1.15)], hexbgr(PAL['roof']), INK, lw)
    return (x0 - F * .1, gy - F * 1.5, x0 + F * 1.0, gy)


def p_lifeguard(ink, x0, gy, F, r, it, st):
    lw = F * .013
    for lx in (x0, x0 + F * .9):
        ink.line((lx, gy), (lx + (F * .1 if lx == x0 else -F * .1), gy - F * 1.2), hexbgr(PAL['light_wood']), lw * 2.2)
    ink.box(x0 - F * .1, gy - F * 1.9, x0 + F * 1.0, gy - F * 1.2, hexbgr(PAL['red']), lw)
    ink.poly([(x0 - F * .2, gy - F * 1.9), (x0 + F * 1.1, gy - F * 1.9), (x0 + F * .45, gy - F * 2.2)], hexbgr(PAL['white']), INK, lw)
    return (x0 - F * .2, gy - F * 2.2, x0 + F * 1.1, gy)


def p_barrier(ink, x0, gy, F, r, it, st):
    w = F * 1.4
    lw = F * .012
    ink.box(x0, gy - F * .62, x0 + w, gy - F * .48, (240, 240, 240), lw)
    for k in range(4):
        a = x0 + w * k / 4
        ink.poly([(a + w * .05, gy - F * .62), (a + w * .15, gy - F * .62), (a + w * .1, gy - F * .48), (a, gy - F * .48)], hexbgr(PAL['red']), None)
    for lx in (x0 + F * .15, x0 + w - F * .15):
        ink.line((lx, gy - F * .48), (lx, gy), INK, lw * 1.4)
    return (x0, gy - F * .62, x0 + w, gy)



def p_lift_chair(ink, x0, gy, F, r, it, st):
    """A chairlift seat hanging from its cable (26 Nov: "Survival on the Frozen Lift" drew an elevator lobby). The footrest
    is on the ground line, so a standing figure stands on it and a sitting one sits on the seat; the cable runs on across
    the whole picture."""
    w = it.get('w', 1.1) * F
    lw = F * .014
    col = colour(it.get('colour') or r.choice(('#B23A2E', '#D9822B', '#3F6FA8', '#E3B52B')))
    cy = gy - F * 2.2
    cx = x0 + w / 2
    ink.line((x0 - F * 40, cy - F * .04), (x0 + F * 40, cy + F * .04), INK, F * .028)
    ink.box(cx - F * .1, cy - F * .06, cx + F * .1, cy + F * .1, hexbgr(PAL['dark_grey']), lw)       # grip
    ink.line((cx, cy + F * .1), (cx, gy - F * 1.25), hexbgr(PAL['dark_grey']), F * .035)
    ink.line((cx, gy - F * 1.25), (x0 + w * .92, gy - F * 1.05), hexbgr(PAL['dark_grey']), F * .03)
    ink.line((x0 + w * .92, gy - F * 1.05), (x0 + w * .92, gy - F * .45), hexbgr(PAL['dark_grey']), F * .03)
    ink.box(x0 + w * .06, gy - F * 1.0, x0 + w * .2, gy - F * .48, col, lw)                             # back rest
    ink.box(x0 + w * .06, gy - F * .52, x0 + w * .95, gy - F * .42, col, lw)                            # seat
    ink.line((x0 + w * .1, gy - F * .9), (x0 + w * .9, gy - F * .9), hexbgr(PAL['steel']), F * .022)  # safety bar
    ink.line((x0 + w * .9, gy - F * .9), (x0 + w * .9, gy - F * .05), hexbgr(PAL['steel']), F * .022)
    ink.line((x0 + w * .55, gy), (x0 + w * 1.05, gy), hexbgr(PAL['steel']), F * .03)                    # footrest
    return (x0, gy - F * 1.05, x0 + w, gy)


def balloon_front(ink, x0, x1, rim, bottom, F, bags=True):
    """The near side of a balloon's wicker basket from its padded rim down to its bottom: drawn on the set below the
    floor and again by the renderer over the people standing in it, so they really stand inside it (28 Nov: "2,000 feet
    above the sand" was a yard with grass and a bus stop)."""
    wick, dark = hexbgr('#B98A4E'), hexbgr('#8E6434')
    lw = F * .012
    ink.box(x0, rim, x1, bottom, wick, lw)
    rows = max(3, int((bottom - rim) / (F * .09)))
    for k in range(1, rows):
        y = rim + (bottom - rim) * k / rows
        ink.line((x0 + lw, y), (x1 - lw, y), dark, F * .008)
    n = max(4, int((x1 - x0) / (F * .16)))
    for k in range(1, n):
        x = x0 + (x1 - x0) * k / n
        ink.line((x, rim + F * .05), (x + F * .02, bottom - lw), shade(dark, .9), F * .006)
    ink.box(x0 - F * .03, rim - F * .03, x1 + F * .03, rim + F * .06, hexbgr('#6B4A2B'), lw)     # the leather-padded rim
    for sx in (x0 + (x1 - x0) * .18, x1 - (x1 - x0) * .18) if bags else ():                       # sandbags on the outside
        ink.line((sx, rim + F * .06), (sx, rim + F * .2), INK, F * .008)
        ink.poly([(sx - F * .09, rim + F * .2), (sx + F * .09, rim + F * .2), (sx + F * .1, rim + F * .38), (sx - F * .1, rim + F * .38)],
                 hexbgr('#CDB48A'), INK, lw)


def p_balloon_basket(ink, x0, gy, F, r, it, st):
    """A hot-air balloon's basket hanging in the sky: the floor of the basket is the ground line, the people stand in it
    behind its near side; ropes go up from its corners to the burner frame and the striped envelope fills the sky above."""
    w = it.get('w', 3.0) * F
    lw = F * .014
    cx = x0 + w / 2
    rim, bottom = gy - F * .62, gy + F * .2
    burner_y = gy - F * 1.5
    # the envelope: striped gores closing into the mouth above the burner
    top = gy - F * 4.6
    rad = F * 2.2
    mid = gy - F * 2.75
    stripes = [hexbgr(c) for c in r.choice((('#D9442E', '#F2C230', '#2E7BBF'), ('#E3762B', '#F4E1B0', '#3D9A5B'), ('#8E3FA8', '#F2C230', '#D9442E')))]
    gores = 8
    for k in range(gores):
        a0, a1 = -1 + 2 * k / gores, -1 + 2 * (k + 1) / gores
        pts = []
        for j in range(13):
            v = j / 12
            y = top + (burner_y - F * .3 - top) * v
            if y < mid:
                half = rad * math.sqrt(max(0., 1 - ((y - mid) / (mid - top)) ** 2))
            else:
                half = rad - (rad - F * .45) * ((y - mid) / (burner_y - F * .3 - mid)) ** 1.15
            pts.append((cx + half * a0, y))
        for j in range(12, -1, -1):
            v = j / 12
            y = top + (burner_y - F * .3 - top) * v
            if y < mid:
                half = rad * math.sqrt(max(0., 1 - ((y - mid) / (mid - top)) ** 2))
            else:
                half = rad - (rad - F * .45) * ((y - mid) / (burner_y - F * .3 - mid)) ** 1.15
            pts.append((cx + half * a1, y))
        ink.poly(pts, stripes[k % len(stripes)], INK, lw)
    # the burner frame and its twin coils
    steel = hexbgr(PAL['steel'])
    ink.box(cx - F * .42, burner_y - F * .08, cx + F * .42, burner_y + F * .06, hexbgr(PAL['dark_grey']), lw)
    for bx in (cx - F * .2, cx + F * .2):
        ink.box(bx - F * .13, burner_y - F * .32, bx + F * .13, burner_y - F * .08, steel, lw)
        for k in range(3):
            ink.line((bx - F * .12, burner_y - F * (.12 + .07 * k)), (bx + F * .12, burner_y - F * (.12 + .07 * k)), INK, F * .006)
    # ropes from the basket's corners to the frame, and the uprights of the frame
    for a, b in ((x0 + F * .06, cx - F * .42), (x0 + w - F * .06, cx + F * .42), (x0 + w * .33, cx - F * .2), (x0 + w * .67, cx + F * .2)):
        ink.line((a, rim), (b, burner_y + F * .06), hexbgr('#8A6A45'), F * .02)
    # the far side of the basket, seen above the floor behind whoever stands in it, and the fuel tanks in it
    ink.box(x0 + F * .05, rim + F * .02, x0 + w - F * .05, gy, hexbgr('#9C7240'), lw)
    for k in range(1, 6):
        y = rim + (gy - rim) * k / 6
        ink.line((x0 + F * .08, y), (x0 + w - F * .08, y), hexbgr('#7A552C'), F * .007)
    for tx in (x0 + F * .2, x0 + w - F * .5):
        ink.box(tx, gy - F * .55, tx + F * .3, gy, hexbgr('#C9CDD2'), lw)
        ink.box(tx + F * .08, gy - F * .62, tx + F * .22, gy - F * .55, hexbgr(PAL['dark_grey']), lw)
    balloon_front(ink, x0, x0 + w, gy - F * .02, bottom, F, bags=False)       # below the floor the near side is always seen
    return (x0, rim, x0 + w, bottom)


def p_lift_pylon(ink, x0, gy, F, r, it, st):
    """A steel chairlift tower coming up from the slope far below to the cable, with its wheel."""
    w = it.get('w', .7) * F
    lw = F * .012
    steel = hexbgr(PAL['dark_grey'])
    top = gy - F * 2.3
    bottom = ink.frame.shape[0] + F * .1 if hasattr(ink, 'frame') else gy + F
    ink.poly([(x0 + w * .3, top), (x0 + w * .7, top), (x0 + w, bottom), (x0, bottom)], hexbgr(PAL['steel']), INK, lw)
    y = top
    k = 0
    while y < bottom:
        y2 = y + F * .45
        a = (y - top) / max(1., bottom - top)
        b = (y2 - top) / max(1., bottom - top)
        l1, r1 = x0 + w * .3 * (1 - a), x0 + w * (.7 + .3 * a)
        l2, r2 = x0 + w * .3 * (1 - b), x0 + w * (.7 + .3 * b)
        ink.line((l1, y), (r2, y2) if k % 2 else (l2, y2), steel, lw * .8)
        ink.line((r1, y), (l2, y2) if k % 2 else (r2, y2), steel, lw * .8)
        y, k = y2, k + 1
    ink.line((x0 - F * 40, top + F * .06), (x0 + F * 40, top + F * .14), INK, F * .028)        # the cable it carries
    ink.box(x0 - w * .2, top - F * .08, x0 + w * 1.2, top + F * .04, steel, lw)
    for wx in (x0 - w * .1, x0 + w * 1.1):
        ink.circle((wx, top - F * .1), F * .09, hexbgr(PAL['black']))
        ink.circle((wx, top - F * .1), F * .035, hexbgr(PAL['steel']))
    return (x0 - w * .2, top - F * .2, x0 + w * 1.2, gy)

PROC = dict(
    rack=dict(w=2.6, h=1.8, at='floor', names=('rack', 'racks', 'pallet rack', 'shelving', 'shelves', 'storage rack'), draw=p_rack, depth=.6),
    crate_stack=dict(w=1.4, h=.8, at='floor', names=('crates', 'pallet', 'stock', 'stack of crates', 'boxes'), draw=p_crate_stack, depth=.9),
    door=dict(w=.8, h=1.3, at='floor', names=('door', 'doors', 'exit door', 'back door', 'front door', 'gate', 'hatch'), draw=p_door, depth=.1, door=True),
    double_door=dict(w=1.6, h=1.4, at='floor', names=('glass doors', 'double doors', 'entrance', 'sliding doors', 'front doors', 'main doors'), draw=p_double_door, depth=.1, door=True),
    shutter=dict(w=2., h=1.5, at='floor', names=('shutter', 'roller shutter', 'garage door', 'loading door', 'loading bay door', 'roller door'), draw=p_shutter, depth=.1, door=True),
    tube=dict(w=1.1, h=.25, at='ceil', names=('light', 'lights', 'ceiling light', 'fluorescent', 'tube light', 'lamp'), draw=p_tube, light=2.4),
    bulb=dict(w=.24, h=.65, at='ceil', names=('bulb', 'light bulb', 'hanging lamp', 'lamp', 'light'), draw=p_bulb, light=1.8),
    window=dict(w=.9, h=.6, at='wall', y=1.5, names=('window', 'windows'), draw=p_window),
    pipe=dict(w=6., h=.1, at='ceil', names=('pipe', 'pipes', 'duct', 'ducts'), draw=p_pipe),
    exit_sign=dict(w=.38, h=.14, at='wall', y=1.55, names=('exit sign', 'exit'), draw=p_exit),
    label_sign=dict(w=1., h=.17, at='wall', y=1.7, names=('sign',), draw=p_label_sign),
    lighthouse_lens=dict(w=1.1, h=1.85, at='floor', names=('lighthouse lens', 'lens', 'great lamp', 'lighthouse lamp', 'fresnel lens'), draw=p_lighthouse_lens, light=2.2, depth=1.1),
    banquet_table=dict(w=1.3, h=.86, at='floor', names=('round table', 'round tables', 'wedding table', 'banquet table', 'tablecloth', 'white cloth', 'white cloths'), draw=p_banquet_table, depth=1.1),
    chandelier=dict(w=.7, h=.8, at='ceil', names=('chandelier', 'chandeliers'), draw=p_chandelier, light=2.6),
    marquee=dict(w=3.6, h=2.05, at='floor', names=('marquee', "judges' tent", 'judges tent', 'judging tent', 'festival tent', 'big white tent', 'gazebo', 'canopy tent'), draw=p_marquee, out=True, depth=2.),
    mic_stand=dict(w=.3, h=1.45, at='floor', names=('microphone stand', 'mic stand'), draw=p_mic_stand, depth=.3),
    mall_shop=dict(w=2.6, h=2.1, at='floor', names=('shop front', 'shopfronts', 'shops', 'mall shop', 'store front'), draw=p_mall_shop, depth=.3),
    escalator=dict(w=2.4, h=2.0, at='floor', names=('escalator', 'escalators', 'moving stairs'), draw=p_escalator, depth=1.2),
    fountain=dict(w=1.6, h=1.3, at='floor', names=('fountain', 'water feature'), draw=p_fountain, depth=1.2),
    toy_shelf=dict(w=1.6, h=1.6, at='floor', names=('toys', 'toy shelf', 'shelves of toys', 'toy shelves'), draw=p_toy_shelf, depth=.5),
    dinosaur=dict(w=.75, h=.8, at='floor', names=('dinosaur', 'dinosaurs', 'toy dinosaur', 't-rex', 't rex'), draw=p_dinosaur, depth=.6),
    school_building=dict(w=4.2, h=3.2, at='floor', names=('school building', 'the school', 'school'), draw=p_school_building, out=True, depth=2.),
    school_bus=dict(w=3.2, h=1.4, at='floor', names=('school bus', 'yellow bus', 'yellow school bus'), draw=p_school_bus, out=True, depth=1.4),
    chimney_stack=dict(w=.55, h=1.4, at='floor', names=('chimney', 'chimney stack', 'chimneys'), draw=p_chimney_stack, out=True, depth=.6),
    aerial=dict(w=.6, h=1.3, at='floor', names=('aerial', 'tv aerial', 'antenna', 'tv antenna'), draw=p_aerial, out=True, depth=.2),
    garden_shed=dict(w=1.4, h=1.7, at='floor', names=('shed', 'garden shed', 'tool shed'), draw=p_garden_shed, out=True, depth=1.),
    stage_curtain=dict(w=5.6, h=2.45, at='wall', y=0., names=('stage', 'curtains', 'red curtains', 'stage curtains', 'curtain'), draw=p_stage_curtain),
    spotlight=dict(w=.6, h=1.8, at='floor', names=('stage lights', 'stage light', 'spotlight', 'spotlights', 'lights'), draw=p_spotlight, light=2.4, depth=.4),
    project_table=dict(w=1.7, h=1.6, at='floor', names=('project table', 'project tables', 'poster board', 'science project', 'exhibit table', 'stall'), draw=p_project_table, depth=.8),
    volcano_model=dict(w=.9, h=.8, at='floor', names=('volcano', 'paper volcano', 'model volcano', 'volcano model'), draw=p_volcano_model, move=True, depth=.6),
    footbridge=dict(w=2.6, h=.9, at='floor', names=('wooden bridge', 'small bridge', 'footbridge', 'foot bridge', 'little bridge'), draw=p_footbridge, out=True, depth=1.2),
    dino_skeleton=dict(w=3.6, h=2.1, at='floor', names=('dinosaur skeleton', 'skeleton', 't-rex skeleton', 'fossil skeleton', 'huge dinosaur'), draw=p_dino_skeleton, depth=1.5),
    vacuum=dict(w=.6, h=1.3, at='floor', names=('vacuum', 'vacuum cleaner', 'hoover'), draw=p_vacuum, move=True, depth=.4),
    museum_case=dict(w=.9, h=1.5, at='floor', names=('glass case', 'museum case', 'exhibit case'), draw=p_museum_case, depth=.6),
    stairs_flight=dict(w=3.0, h=2.7, at='floor', names=('flight of stairs', 'stair flight'), draw=p_stairs_flight, depth=1.5),
    conference_table=dict(w=4.0, h=1.3, at='floor', names=('conference table', 'boardroom table', 'meeting table'), draw=p_conference_table, depth=1.4),
    lifebuoy=dict(w=.6, h=1.4, at='floor', names=('lifebuoy', 'life buoy', 'life ring', 'lifering', 'rescue ring'), draw=p_lifebuoy, out=True, depth=.3),
    perch=dict(w=2.6, h=1.2, at='floor', names=('perch', 'perches', 'roost', 'roosting bar', 'roosting bars', 'nest boxes'), draw=p_perch, depth=.5),
    train_car=dict(w=6.0, h=2.3, at='floor', names=('train', 'train carriage', 'carriage', 'the train', 'train doors'), draw=p_train_car, out=True, depth=2.),
    fish_tank=dict(w=1.6, h=1.6, at='floor', names=('fish tank', 'fish tanks', 'aquarium', 'aquariums', 'tank of fish'), draw=p_fish_tank, depth=.6),
    veg_bed=dict(w=2.4, h=1.4, at='floor', names=('vegetable beds', 'vegetable bed', 'raised bed', 'raised beds', 'tomato plants', 'tomatoes', 'vegetable patch', 'beds of vegetables'), draw=p_veg_bed, out=True, depth=.8),
    ferry=dict(w=8.0, h=2.6, at='floor', names=('ferry', 'car ferry', 'the ferry', 'ferry boat'), draw=p_ferry, out=True, depth=3.),
    corn_wall=dict(w=4.5, h=2.6, at='floor', names=('corn', 'maize', 'corn stalks', 'cornfield', 'corn wall', 'walls of corn'), draw=p_corn_wall, out=True, depth=1.),
    rink_boards=dict(w=4.0, h=2.0, at='floor', names=('barriers around the edge', 'rink boards', 'boards', 'rink barrier'), draw=p_rink_boards, depth=.2),
    pillar_box=dict(w=.5, h=1.25, at='floor', names=('postbox', 'red postbox', 'pillar box', 'post box', 'letter box', 'mail box'), draw=p_pillar_box, out=True, depth=.4),
    kite_tree=dict(w=2.4, h=2.45, at='floor', names=('kite in the tree', 'kite stuck', 'stuck kite', 'tangled kite', 'big oak tree', 'oak tree'), draw=p_kite_tree, out=True, depth=1.5),
    lantern=dict(w=.1, h=.25, at='floor', names=('lantern', 'camping lamp', 'torch', 'battery lamp'), draw=p_lantern, light=1.5, move=True, depth=.12),
    cart=dict(w=.63, h=.52, at='floor', names=('cart', 'trolley', 'shopping cart', 'shopping trolley'), draw=p_cart, move=True, depth=.4),
    tree=dict(w=1.5, h=2.4, at='floor', names=('tree', 'trees', 'oak'), draw=p_tree, out=True, depth=.8),
    pine=dict(w=1.2, h=2.5, at='floor', names=('pine', 'pine tree', 'fir', 'spruce', 'trees', 'forest'), draw=p_pine, out=True, depth=.7),
    departure_board=dict(w=2.2, h=.9, at='wall', y=1.05, names=('departure board', 'departures board', 'flight board', 'arrivals board', 'departure screen'), draw=p_departure_board),
    airliner=dict(w=8., h=2.9, at='floor', names=('plane', 'airliner', 'jet', 'passenger plane', 'aircraft', 'airplane', 'aeroplane'), draw=p_airliner, out=True, depth=3.),
    lighthouse=dict(w=1.6, h=1.85, at='floor', names=('lighthouse', 'light house', 'lighthouse tower'), draw=p_lighthouse, out=True, depth=2.),
    scoreboard=dict(w=1.7, h=.7, at='wall', y=1.15, names=('scoreboard', 'score board', 'gym clock', 'game clock'), draw=p_scoreboard),
    basketball_hoop=dict(w=.9, h=.8, at='wall', y=1.2, names=('basketball hoop', 'basketball hoops', 'hoop', 'hoops', 'backboard'), draw=p_basketball_hoop),
    bleachers=dict(w=2.6, h=1.12, at='floor', names=('bleachers', 'the stands', 'tiered seats', 'grandstand seats'), draw=p_bleachers, depth=1.),
    lion_statue=dict(w=1.1, h=1.45, at='floor', names=('golden lion', 'lion statue', 'stone lion', 'bronze lion', 'gold lion'), draw=p_statue, depth=.7),
    statue=dict(w=1.0, h=1.55, at='floor', names=('statue', 'sculpture', 'bust', 'idol', 'figurine', 'golden statue'), draw=p_statue, depth=.7),
    cactus=dict(w=.7, h=1.6, at='floor', names=('cactus', 'cacti', 'saguaro'), draw=p_cactus, out=True, depth=.4),
    dry_shrub=dict(w=.8, h=.45, at='floor', names=('dried shrub', 'dry shrub', 'dead shrub', 'tumbleweed', 'dry bush', 'scrub', 'desert shrub'), draw=p_dry_shrub, out=True, depth=.3),
    palm=dict(w=1.5, h=2.6, at='floor', names=('palm', 'palm tree'), draw=p_palm, out=True, depth=.6),
    bush=dict(w=1., h=.5, at='floor', names=('bush', 'bushes', 'hedge', 'shrub'), draw=p_bush, out=True, depth=.6),
    building=dict(w=2.8, h=3.5, at='floor', names=('building', 'buildings', 'apartment', 'block', 'office building', 'tower'), draw=p_building, out=True, depth=2.),
    house=dict(w=2.4, h=2.4, at='floor', names=('house', 'home', 'cottage', 'cabin'), draw=p_house, out=True, depth=2.),
    shopfront=dict(w=3., h=2., at='floor', names=('shop', 'store', 'storefront', 'shop front', 'supermarket', 'cafe', 'diner', 'pharmacy', 'bakery'), draw=p_shopfront, out=True, depth=2.),
    street_lamp=dict(w=.45, h=2.3, at='floor', names=('street lamp', 'streetlight', 'streetlamp', 'lamp post', 'street light'), draw=p_street_lamp, out=True, light=2.2, depth=.1),
    traffic_light=dict(w=.2, h=2.4, at='floor', names=('traffic light', 'traffic lights', 'signal', 'stoplight'), draw=p_traffic_light, out=True, depth=.1),
    car=dict(w=1.9, h=.75, at='floor', names=('car', 'cars', 'taxi', 'sedan', 'vehicle'), draw=p_car, out=True, move=True, depth=.9),
    bus=dict(w=4.2, h=1.45, at='floor', names=('bus', 'coach'), draw=p_bus, out=True, depth=1.2),
    truck=dict(w=3.6, h=1.5, at='floor', names=('truck', 'lorry', 'van', 'delivery truck', 'delivery van'), draw=p_truck, out=True, depth=1.2),
    fence=dict(w=3., h=.6, at='floor', names=('fence', 'railing', 'rails', 'guard rail', 'guardrail', 'pen gate', 'farm gate', 'wooden gate', 'field gate', 'garden gate', 'paddock gate', 'gate of the pen', 'picket fence'), draw=p_fence, out=True, depth=.1),
    road_gate=dict(w=3.2, h=1.4, at='floor', names=('steel gate', 'iron gate', 'metal gate', 'security gate', 'drop gate', 'barrier gate', 'road gate', 'heavy gate',
                                                     'sliding gate', 'main gate', 'gate'), draw=p_road_gate, out=True, depth=.15),
    bench=dict(w=1.3, h=.62, at='floor', names=('bench', 'park bench'), draw=p_bench, out=True, move=True, depth=.4),
    bus_stop=dict(w=2., h=1.9, at='floor', names=('bus stop', 'bus shelter'), draw=p_bus_stop, out=True, depth=.6),
    hydrant=dict(w=.32, h=.45, at='floor', names=('hydrant', 'fire hydrant'), draw=p_hydrant, out=True, depth=.2),
    tent=dict(w=1.8, h=1., at='floor', names=('tent', 'tents', 'camp'), draw=p_tent, out=True, depth=1.4),
    campfire=dict(w=.6, h=.55, at='floor', names=('campfire', 'fire', 'bonfire', 'fire pit'), draw=p_campfire, out=True, light=2., depth=.5),
    rock=dict(w=.8, h=.5, at='floor', names=('rock', 'rocks', 'boulder', 'stone'), draw=p_rock, out=True, move=True, depth=.6),
    log=dict(w=1.4, h=.25, at='floor', names=('log', 'logs', 'fallen tree', 'trunk'), draw=p_log, out=True, move=True, depth=.3),
    signpost=dict(w=.8, h=1.3, at='floor', names=('signpost', 'sign post', 'trail sign', 'road sign'), draw=p_signpost, out=True, depth=.1),
    barn=dict(w=2.8, h=2.2, at='floor', names=('barn', 'farmhouse', 'cow shed', 'hay barn'), draw=p_barn, out=True, depth=2.),
    hay=dict(w=.75, h=.5, at='floor', names=('hay', 'hay bale', 'bales', 'straw'), draw=p_hay, out=True, move=True, depth=.5),
    tractor=dict(w=1.6, h=1.4, at='floor', names=('tractor',), draw=p_tractor, out=True, depth=1.),
    boat=dict(w=2.2, h=2., at='floor', names=('boat', 'sailboat', 'small boat'), draw=p_boat, out=True, depth=1.),
    umbrella=dict(w=1.2, h=1.55, at='floor', names=('umbrella', 'beach umbrella', 'parasol'), draw=p_umbrella, out=True, depth=1.),
    snowman=dict(w=.6, h=.92, at='floor', names=('snowman',), draw=p_snowman, out=True, depth=.6),
    gas_pump=dict(w=.85, h=1.3, at='floor', names=('gas pump', 'fuel pump', 'petrol pump'),      # 30 Nov: a bike's floor pump drew a petrol pump
                draw=p_gas_pump, out=True, depth=.5),
    phone_booth=dict(w=.75, h=2., at='floor', names=('phone booth', 'phone box', 'telephone box'), draw=p_phone_booth, out=True, depth=.75),
    mailbox=dict(w=.45, h=1., at='floor', names=('mailbox', 'post box', 'letterbox'), draw=p_mailbox, out=True, depth=.3),
    well=dict(w=1., h=1.5, at='floor', names=('well', 'water well'), draw=p_well, out=True, depth=.9),
    lifeguard=dict(w=1.2, h=2.2, at='floor', names=('lifeguard tower', 'lifeguard', 'watchtower'), draw=p_lifeguard, out=True, depth=1.),
    lift_chair=dict(w=1.1, h=1.05, at='floor', names=('chairlift', 'chair lift', 'ski lift', 'lift chair', 'chairlift seat', 'hanging chair', 'gondola chair'),
                    draw=p_lift_chair, out=True, depth=.6),
    balloon_basket=dict(w=3.0, h=.82, at='floor', names=('hot air balloon', 'hot-air balloon', 'balloon basket', 'wicker basket', 'gondola basket', 'balloon'),
                        draw=p_balloon_basket, out=True, depth=.8),
    lift_pylon=dict(w=.7, h=2.85, at='floor', names=('pylon', 'lift tower', 'lift pylon', 'steel tower', 'tower'), draw=p_lift_pylon, out=True, depth=.3),
    barrier=dict(w=1.4, h=.62, at='floor', names=('barrier', 'roadblock', 'road barrier'), draw=p_barrier, out=True, move=True, depth=.2),
)


def load_learned(path):
    """The things the local model drew for earlier episodes (stickman_set.learn), added to SPEC under 'learned_<name>'."""
    try:
        data = json.loads(Path(path).read_text()) if path and Path(path).is_file() else {}
    except (OSError, ValueError):
        data = {}
    for key, spec in (data.get('items') or {}).items():
        if isinstance(spec, dict) and spec.get('arch') and key not in PROC:
            PROC[key] = arch_item(spec)
            continue
        if isinstance(spec, dict) and spec.get('parts') and key not in SPEC:
            SPEC[key] = dict(w=float(spec.get('w', .6)), h=float(spec.get('h', .6)), names=tuple(spec.get('names') or (key,)),
                             parts=[tuple(p) for p in spec['parts']], at=spec.get('at', 'floor'), tones=[], y=float(spec.get('y', 1.) or 0.),
                             move=bool(spec.get('move')), light=0., depth=spec.get('depth'), learned=True)
    return data


SPEC['stairs']['noauto'] = True      # 26 Nov (owner): [request] — "you run up the stairs" draws none


def arch_item(spec):
    """A thing ORBIT drew itself from an archetype (stickman_arch): a code item like the PROC ones."""
    import stickman_arch
    d = dict(spec)
    d.update(w=float(spec.get('w', .5)), h=float(spec.get('h', .5)), names=tuple(spec.get('names') or ()), at=spec.get('at', 'floor'),
             y=float(spec.get('y', 0.) or 0.), move=bool(spec.get('move')), depth=spec.get('depth'), learned=True, draw=stickman_arch.draw)
    return d


def item(kind):
    """The spec or the code item of a kind (learned drawings are added to SPEC by stickman_set at load time)."""
    return SPEC.get(kind) or PROC.get(kind)


def draw(ink, kind, x0, gy, F, r, it=None, st=None):
    """Draw one item standing (or hanging) at x0; returns its box (x0, y0, x1, y1)."""
    it = it or {}
    sp = item(kind)
    if sp is None:
        return None
    at = it.get('at') or sp.get('at', 'floor')
    if 'draw' in sp:
        base = gy - (it.get('y', sp.get('y', 0.)) * F if at == 'wall' and kind not in ('window', 'exit_sign', 'label_sign') else 0)
        return sp['draw'](ink, x0, base, F, r, dict(sp, **it), st)
    tone = r.choice(sp['tones']) if sp.get('tones') else []
    if it.get('tone'):
        tone = list(it['tone'])
    if at == 'wall':
        ybot = gy - it.get('y', sp.get('y', 1.)) * F
    elif at == 'ceil':
        ybot = sp['h'] * F * it.get('scale', 1.)
    else:
        ybot = gy
    return draw_spec(ink, sp, x0, ybot, F, r, tone, it.get('scale', 1.))


def names_of(kind):
    sp = item(kind) or {}
    return tuple(sp.get('names') or ()) + (() if sp.get('noauto') else (kind.replace('_', ' '),))


def all_kinds():
    return list(SPEC) + list(PROC)

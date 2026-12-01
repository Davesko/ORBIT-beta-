"""Archetypes: how ORBIT draws a thing the kit has no drawing for (owner, 26 Nov: [request]).


The first way (25 Nov) let the local writer model place boxes and circles by coordinates; the vision check turned down
almost every result (none of the mansion episode's drawings were kept). Here the model only names what KIND of thing it
is (a cabinet, a machine, a container, a bottle, a table, a seat, a shelf, a panel, a pole, a round thing, a soft thing, a
crate, a plant or a hand tool), its size, three colours and a few details; the drawing itself is code, in the same hand
pen as the rest of the kit, so a learned thing looks like it belongs to the set.

Pure Python apart from the ink calls (the studio imports it for the schema).
"""
import math

ARCHES = ('cabinet', 'machine', 'container', 'bottle', 'table', 'seat', 'shelf', 'panel', 'pole', 'round', 'soft', 'crate', 'plant', 'tool')
TOPS = ('flat', 'round', 'dome', 'point')
GOODS_KINDS = ('boxes', 'cans', 'bottles', 'jars', 'books', 'files', 'clothes', 'shoes', 'dishes', 'tools', 'toys', 'plants')

HELP = (
    'cabinet = a box-shaped thing with doors or drawers (cupboard, safe, dishwasher, fridge, cooker, dresser, locker, oven); '
    'machine = a box with a screen, buttons or a slot (vending or ticket machine, ATM, arcade cabinet, photocopier, control box, '
    'jukebox, generator, popcorn machine); container = a round-bodied thing that holds things (jar, drum, bucket, bin, tank, '
    'barrel, carafe, pot, flowerpot, vase, can); bottle = a container with a narrow neck (bottle, thermos, gas cylinder, '
    'extinguisher, vase with a neck); table = a top on legs (table, bench, workbench, desk, counter, stand, trolley table); '
    'seat = something to sit or lie on (chair, sofa, stool, bed, bench with a back, wheelchair); shelf = open shelves with '
    'things on them (shelf, rack, bookcase, display stand); panel = a flat board, sign, screen, picture, map or door-like '
    'slab, mostly on a wall; pole = a tall thin stand with something on top (lamp, coat stand, signpost, microphone stand, '
    'drip stand, flagpole, antenna); round = a mostly round thing (clock, wheel, ball, plate, globe, gong, dartboard, fan); '
    'soft = a soft heap (bag, sack, pillow, cushion, blanket, beanbag, laundry, toy animal, dough); crate = a box with planks or '
    'tape (crate, parcel, chest, toolbox, suitcase); plant = something growing (plant, bush, small tree, flowers, cactus); '
    'tool = a thing held by a handle (hammer, spoon, ladle, torch, crowbar, brush, spatula, wrench, knife, racket, mop).')


def schema(colours):
    return {'type': 'object', 'properties': {
        'drawable': {'type': 'boolean'},
        'arch': {'type': 'string', 'enum': list(ARCHES)},
        'at': {'type': 'string', 'enum': ['floor', 'wall', 'ceil']},
        'width': {'type': 'number'}, 'height': {'type': 'number'}, 'wall_height': {'type': 'number'},
        'main': {'type': 'string', 'enum': colours}, 'second': {'type': 'string', 'enum': colours}, 'detail': {'type': 'string', 'enum': colours},
        'count': {'type': 'integer'},
        'label': {'type': 'string'},
        'screen': {'type': 'boolean'},
        'top': {'type': 'string', 'enum': list(TOPS)},
        'goods': {'type': 'string', 'enum': list(GOODS_KINDS)},
        'movable': {'type': 'boolean'}},
        'required': ['drawable', 'arch', 'at', 'width', 'height', 'main', 'second', 'detail']}


INSTRUCTION = (
    'You describe ONE everyday object so a cartoon program can draw it for a flat 2D background, seen from the front. First '
    'decide whether it is a physical thing that stands on a floor, hangs on a wall or hangs from a ceiling; an idea, a sound, '
    'weather, a feeling, a person, an animal, a place, a room or a liquid is drawable=false. Then pick the kind of thing it '
    'is: ' + HELP + ' Sizes in adult heights (an adult = 1.0; a door 0.8 wide 1.3 high; a chair 0.3 wide 0.5 high; a cup '
    '0.06; a fridge 0.45 wide 1.0 high). at = floor, wall (wall_height = how high its bottom edge is above the floor, in '
    'adult heights) or ceil. Colours from the list: main = the body, second = doors, legs, lid or frame, detail = buttons, '
    'handles, label. count = how many doors, drawers, buttons, legs, shelves, petals or planks it shows (0-8). label = a '
    'short word printed on it, or empty. screen = it has a screen or window. top = the shape of its top. goods = for a '
    'shelf, what stands on it. Pick colours a real one has (a fire extinguisher red, a fridge white, a crate light_wood).')


def to_spec(name, data, colours):
    """The model's answer as a kit item (None when it is not a thing)."""
    if not data or not data.get('drawable') or data.get('arch') not in ARCHES:
        return None
    c = lambda key, d: data.get(key) if data.get(key) in colours else d
    w = max(.04, min(4., float(data.get('width') or .5)))
    h = max(.04, min(4., float(data.get('height') or .5)))
    at = data.get('at') if data.get('at') in ('floor', 'wall', 'ceil') else 'floor'
    words = name.split()
    return dict(arch=data['arch'], w=round(w, 3), h=round(h, 3), at=at,
                y=round(max(0., min(2., float(data.get('wall_height') or 1.))), 3) if at == 'wall' else 0.,
                main=c('main', 'grey'), second=c('second', 'dark_grey'), detail=c('detail', 'black'),
                count=max(0, min(8, int(data.get('count') or 0))), label=str(data.get('label') or '')[:10].upper(),
                screen=bool(data.get('screen')), top=data.get('top') if data.get('top') in TOPS else 'flat',
                goods=data.get('goods') if data.get('goods') in GOODS_KINDS else 'boxes',
                move=bool(data.get('movable')) and at == 'floor' and h < 1.3,
                depth=.4 if data['arch'] in ('panel', 'tool') else .6,
                names=[name] + ([words[-1]] if len(words) > 1 else []))


# ------------------------------------------------------------------ drawing (needs stickman_kit at call time)

def draw(ink, x0, base, F, r, it, st=None):
    import stickman_kit as kit
    INK = kit.INK
    col = lambda name: kit.colour(name)
    W, H = float(it.get('w', .5)) * F, float(it.get('h', .5)) * F
    at = it.get('at', 'floor')
    if at == 'ceil':
        y0 = float(it.get('top', .05)) * F + F * .15
        y1 = y0 + H
        ink.line((x0 + W / 2, y0 - F * .15), (x0 + W / 2, y0), INK, F * .007)
    else:
        y1 = base
        y0 = base - H
    x1 = x0 + W
    main, second, detail = col(it.get('main', 'grey')), col(it.get('second', 'dark_grey')), col(it.get('detail', 'black'))
    n = int(it.get('count') or 0)
    lw = max(1., F * .011 * min(1., .35 + max(W, H) / F))
    arch = it.get('arch')
    label = it.get('label') or ''

    def top_shape(xa, ya, xb, yb):
        t = it.get('top', 'flat')
        if t == 'round':
            ink.ellipse(((xa + xb) / 2, ya), ((xb - xa) / 2, (yb - ya) * .08), 0, main)
        elif t == 'dome':
            ink.ellipse(((xa + xb) / 2, ya), ((xb - xa) / 2, (xb - xa) * .35), 0, second, 0, 180, 360)
            ink.ellipse(((xa + xb) / 2, ya), ((xb - xa) / 2, (xb - xa) * .35), 0, INK, lw, 180, 360)
        elif t == 'point':
            ink.poly([(xa, ya), ((xa + xb) / 2, ya - (xb - xa) * .4), (xb, ya)], second, INK, lw)

    if arch in ('cabinet', 'machine', 'crate'):
        legs = F * .04 if arch == 'cabinet' and H > F * .3 else 0
        ink.box(x0, y0, x1, y1 - legs, main, lw)
        if legs:
            ink.box(x0 + W * .06, y1 - legs, x0 + W * .14, y1, second, lw * .6)
            ink.box(x1 - W * .14, y1 - legs, x1 - W * .06, y1, second, lw * .6)
        top_shape(x0, y0, x1, y1)
        if arch == 'cabinet':
            k = max(1, n or 2)
            if W > H * .9:                 # wide: doors side by side
                for i in range(k):
                    a, b = x0 + W * i / k, x0 + W * (i + 1) / k
                    ink.box(a + W * .03, y0 + H * .08, b - W * .03, y1 - legs - H * .06, second, lw * .6)
                    hx = b - W * .07 if i % 2 == 0 else a + W * .07
                    ink.line((hx, y0 + H * .4), (hx, y0 + H * .55), detail, lw * 1.4)
            else:                          # tall: drawers or doors one above the other
                for i in range(k):
                    a, b = y0 + (H - legs) * i / k, y0 + (H - legs) * (i + 1) / k
                    ink.box(x0 + W * .07, a + H * .02, x1 - W * .07, b - H * .02, second, lw * .6)
                    ink.line((x0 + W * .4, (a + b) / 2), (x0 + W * .6, (a + b) / 2), detail, lw * 1.4)
        elif arch == 'machine':
            if it.get('screen', True):
                ink.box(x0 + W * .1, y0 + H * .1, x0 + W * .68, y0 + H * .55, col('screen'), lw * .7)
                ink.line((x0 + W * .16, y0 + H * .16), (x0 + W * .3, y0 + H * .3), col('screen_on'), lw * .8)
            for i in range(max(1, min(6, n or 3))):
                ink.circle((x0 + W * .82, y0 + H * (.16 + .09 * i)), max(1.5, W * .045), detail)
            ink.box(x0 + W * .15, y0 + H * .72, x0 + W * .65, y0 + H * .84, col('black'), lw * .6)
            if label:
                ink.text(label, ((x0 + x1) / 2, y0 + H * .63), min(H * .07, W * .12), col('white'), 1)
        else:   # crate
            k = max(1, n or 3)
            for i in range(1, k):
                y = y0 + H * i / k
                ink.line((x0, y), (x1, y), shade(main, .75), lw * .7)
            if (n or 0) <= 1:
                ink.box(x0 + W * .44, y0, x0 + W * .56, y0 + H * .35, second, lw * .4)
            if label:
                ink.box(x0 + W * .55, y0 + H * .5, x0 + W * .9, y0 + H * .75, col('paper'), lw * .4)
    elif arch in ('container', 'bottle'):
        neck = arch == 'bottle'
        bw = W
        body_top = y0 + (H * .35 if neck else H * .08)
        ink.box(x0, body_top, x1, y1, main, lw)
        ink.ellipse(((x0 + x1) / 2, y1), (bw / 2, H * .03), 0, shade(main, .8))
        if neck:
            nw = W * .36
            ink.poly([(x0, body_top), (x0 + (W - nw) / 2, y0 + H * .18), (x0 + (W + nw) / 2, y0 + H * .18), (x1, body_top)], main, INK, lw)
            ink.box(x0 + (W - nw) / 2, y0, x0 + (W + nw) / 2, y0 + H * .18, second, lw * .8)
        else:
            ink.ellipse(((x0 + x1) / 2, body_top), (bw / 2, H * .05), 0, second)
            ink.ellipse(((x0 + x1) / 2, body_top), (bw / 2, H * .05), 0, INK, lw * .8)
            if (n or 0) > 0:
                ink.box(x0 + W * .3, body_top - H * .07, x0 + W * .7, body_top - H * .02, second, lw * .6)
        ink.box(x0 + W * .08, y0 + H * .55, x1 - W * .08, y0 + H * .75, detail, lw * .5)
        if label:
            ink.text(label, ((x0 + x1) / 2, y0 + H * .65), min(H * .1, W * .16), col('white'), 1)
        for i in range(min(4, n if not neck else 0)):
            y = body_top + (y1 - body_top) * (i + 1) / (min(4, n) + 1)
            ink.line((x0, y), (x1, y), shade(main, .8), lw * .6)
    elif arch == 'table':
        th = max(F * .03, H * .12)
        ink.box(x0 - W * .02, y0, x1 + W * .02, y0 + th, main, lw)
        k = max(2, min(4, n or 2))
        for i in range(k):
            lx = x0 + W * .05 + (W * .9 - W * .06) * i / (k - 1)
            ink.box(lx, y0 + th, lx + W * .06, y1, second, lw * .7)
        if H > F * .5:
            ink.line((x0 + W * .08, y0 + H * .75), (x1 - W * .08, y0 + H * .75), second, lw)
    elif arch == 'seat':
        seat_y = y0 + H * .55
        wide = W > F * .6
        ink.box(x0, y0, x0 + (W if wide else W * .18), seat_y, second if not wide else main, lw)
        ink.box(x0, seat_y, x1, seat_y + H * .15, main, lw)
        if wide:
            ink.box(x0 - W * .03, seat_y - H * .12, x0 + W * .1, seat_y + H * .2, second, lw)
            ink.box(x1 - W * .1, seat_y - H * .12, x1 + W * .03, seat_y + H * .2, second, lw)
            for i in range(1, max(1, min(4, n or 2))):
                ink.line((x0 + W * i / max(2, min(4, n or 2)), seat_y), (x0 + W * i / max(2, min(4, n or 2)), seat_y + H * .15), shade(main, .75), lw * .6)
        for lx in (x0 + W * .06, x1 - W * .1):
            ink.box(lx, seat_y + H * .15, lx + W * .04, y1, second, lw * .6)
    elif arch == 'shelf':
        ink.box(x0, y0, x0 + W * .04, y1, second, lw)
        ink.box(x1 - W * .04, y0, x1, y1, second, lw)
        kit.draw_goods(ink, x0 + W * .04, y0 + H * .02, x1 - W * .04, y1 - H * .02, max(1, min(6, n or 3)), it.get('goods', 'boxes'), F, r, lw)
    elif arch == 'panel':
        ink.box(x0, y0, x1, y1, second, lw)
        ink.box(x0 + W * .06, y0 + H * .08, x1 - W * .06, y1 - H * .08, col('screen') if it.get('screen') else main, lw * .6)
        if label:
            ink.text(label, ((x0 + x1) / 2, (y0 + y1) / 2), min(H * .32, W * .16), detail, max(1, int(F * .006)))
        else:
            for i in range(min(5, n)):
                yy = y0 + H * (.22 + .14 * i)
                ink.line((x0 + W * .15, yy), (x0 + W * (.5 + .3 * r.random()), yy), detail, lw * .8)
    elif arch == 'pole':
        ph = H * .72
        ink.line((x0 + W / 2, y1), (x0 + W / 2, y0 + H * .22), second, max(lw, F * .02))
        ink.ellipse((x0 + W / 2, y1), (W * .35, H * .025), 0, second)
        t = it.get('top', 'flat')
        if t == 'round':
            ink.circle((x0 + W / 2, y0 + H * .12), min(W, H) * .22, main)
            ink.circle((x0 + W / 2, y0 + H * .12), min(W, H) * .22, INK, lw)
        elif t == 'point':
            ink.poly([(x0, y0 + H * .25), (x0 + W / 2, y0), (x1, y0 + H * .25)], main, INK, lw)
        else:
            ink.poly([(x0 + W * .15, y0 + H * .25), (x1 - W * .15, y0 + H * .25), (x1 - W * .3, y0), (x0 + W * .3, y0)], main, INK, lw)
        del ph
    elif arch == 'round':
        cx, cy, rad = (x0 + x1) / 2, (y0 + y1) / 2, min(W, H) / 2
        ink.circle((cx, cy), rad, main)
        ink.circle((cx, cy), rad, INK, lw)
        ink.circle((cx, cy), rad * .78, second)
        k = n or 0
        for i in range(k):
            a = 2 * math.pi * i / max(1, k)
            ink.line((cx + math.cos(a) * rad * .55, cy + math.sin(a) * rad * .55), (cx + math.cos(a) * rad * .75, cy + math.sin(a) * rad * .75), detail, lw * .8)
        ink.circle((cx, cy), max(1.5, rad * .1), detail)
        if label:
            ink.text(label, (cx, cy + rad * .35), rad * .3, detail, 1)
    elif arch == 'soft':
        pts = []
        for i in range(14):
            a = 2 * math.pi * i / 14
            k = 1 + .08 * math.sin(a * 3 + r.random())
            pts.append(((x0 + x1) / 2 + math.cos(a) * W / 2 * k, (y0 + y1) / 2 + math.sin(a) * H / 2 * k * (.9 if math.sin(a) > 0 else 1)))
        pts = [(x, min(y, y1)) for x, y in pts]
        ink.poly(pts, main, INK, lw)
        for i in range(min(4, n)):
            xx = x0 + W * (.25 + .5 * i / max(1, min(4, n) - 1 if min(4, n) > 1 else 1))
            ink.line((xx, y0 + H * .3), (xx + W * .05, y0 + H * .6), shade(main, .78), lw * .7)
        if it.get('top') == 'point':
            ink.line((x0 + W * .4, y0 + H * .05), (x0 + W * .6, y0 + H * .05), second, lw * 1.6)
    elif arch == 'plant':
        ink.poly([(x0 + W * .25, y1 - H * .3), (x1 - W * .25, y1 - H * .3), (x1 - W * .32, y1), (x0 + W * .32, y1)], second, INK, lw)
        k = max(3, min(8, n or 5))
        for i in range(k):
            a = math.pi * (1.1 + .8 * i / (k - 1))
            cx, cy = (x0 + x1) / 2 + math.cos(a) * W * .3, y1 - H * .55 + math.sin(a) * H * .25
            ink.ellipse((cx, cy), (W * .2, H * .14), math.degrees(a), main)
            ink.ellipse((cx, cy), (W * .2, H * .14), math.degrees(a), INK, lw * .7)
        if it.get('top') == 'round':
            ink.circle(((x0 + x1) / 2, y1 - H * .7), W * .12, detail)
    else:   # tool: a handle and a head, lying across its box
        hy = (y0 + y1) / 2
        ink.box(x0, hy - H * .1, x0 + W * .62, hy + H * .1, second, lw)
        t = it.get('top', 'flat')
        if t == 'round':
            ink.ellipse((x0 + W * .8, hy), (W * .2, H * .38), 0, main)
            ink.ellipse((x0 + W * .8, hy), (W * .2, H * .38), 0, INK, lw)
        elif t == 'point':
            ink.poly([(x0 + W * .6, hy - H * .3), (x1, hy), (x0 + W * .6, hy + H * .3)], main, INK, lw)
        else:
            ink.box(x0 + W * .6, y0, x0 + W * .82, y1, main, lw)
        ink.line((x0 + W * .1, hy), (x0 + W * .5, hy), detail, lw * .6)
    return (x0, y0, x1, y1)


def shade(c, k):
    return tuple(int(max(0, min(255, v * k))) for v in c)

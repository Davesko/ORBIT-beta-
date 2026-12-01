"""A virtual camera over the whole stickman picture (owner, 25 Nov 2026: [request]).


Before this the "camera" only scaled the painted plate by 5 % while the figures stood still on the screen. Now every shot gets
a camera move chosen from what happens in it, applied to the finished picture (plate + figures + effects), under the captions:

- calm shots alternate between holding still and a small push, pull or truck (owner, 25 Nov: it zoomed on every shot);
- depth: the far part of the painting (top rows) moves less than the floor and the figures (2.5D parallax, the multiplane
  idea), while the floor moves with the feet so nobody slides;
- a new place opens with a pull-out reveal; fear pushes in on the face; panic, running and falling tilt the horizon (dutch
  angle); an impact or a click punches in at its own frame with a short shake; a change of place whips in with motion blur.

Restraint (retention guides warn that a zoom on every sentence tires viewers): the strong moves (tension push, dutch, whip)
never come on two shots in a row unless the shot itself motivates them, and their size stays modest. Pure Python + numpy/cv2
passed in, so the planner is testable without a render."""
import math
import random

STRONG = ('tension', 'dutch', 'reveal')
FEAR = ('scared', 'worried', 'surprised', 'crying')
CHAOS = ('panic', 'scream', 'fall', 'run', 'shiver', 'cry')
TRAVEL = __import__('stickman_rig').TRAVEL      # every gait the rig has (walk, run, march, jog...)
PUNCH = dict(impact=.13, burst=.11, puff=.05, click=.05, lines=.04, turn=.035, bulb=.04)
SHAKE = ('impact', 'burst')


def ease(u):
    u = min(1., max(0., u))
    return u * u * (3 - 2 * u)


def ease_out(u):
    u = min(1., max(0., u))
    return 1 - (1 - u) ** 3


def _actors(shot):
    return [a for a in shot.get('actors') or [] if isinstance(a, dict)]


def _travel_dir(shot):
    for a in _actors(shot):
        if str(a.get('action')) in TRAVEL:
            x0 = float(a.get('x', .5))
            x1 = float(a.get('to', a.get('x1', x0)) or x0)
            if abs(x1 - x0) > .02:
                return 1 if x1 > x0 else -1
            return -1 if a.get('face') == 'left' else 1
    return 0


def plan(shots, W, H, seed=7):
    """One camera dict per shot (same order). Deterministic for a seed."""
    r = random.Random(seed * 7919 + 13)
    portrait = H > W
    # owner, 25 Nov (after the first camera video): [request] — so
    # half the calm shots hold still, every move is smaller, the dutch tilt is gentle and the depth effect is slight
    roll_max = 1.6 if portrait else 2.2
    out, last, last_place, strong_prev, calm_cycle = [], None, None, False, 0
    for i, shot in enumerate(shots):
        kind = shot.get('kind', 'wide')
        cam = dict(move='still', z0=1., z1=1., ox0=0., ox1=0., oy0=0., oy1=0., roll0=0., roll1=0., punches=[], shakes=[],
                   whip=0, far=1., kind=kind, ay=.5, ax=.5)
        if shot.get('controlled') or kind in ('card', 'title'):
            out.append(cam)
            last = 'still'
            continue
        acts = _actors(shot)
        faces = {str(a.get('expression')) for a in acts}
        actions = {str(a.get('action')) for a in acts}
        place = shot.get('place')
        new_place = place != last_place and kind not in ('insert',)
        explicit = shot.get('camera')
        length = max(.1, float(shot.get('end', 0)) - float(shot.get('start', 0)))
        move = None
        if explicit == 'static':
            move = 'still'
        elif kind == 'insert':
            move = 'insert'
        elif explicit == 'pull':
            move = 'pull'
        elif explicit in ('pan_left', 'pan_right'):
            move = 'truck'
        elif new_place and kind == 'wide' and not strong_prev:
            move = 'reveal'
        elif faces & set(FEAR) and kind in ('close', 'medium') and not strong_prev:
            move = 'tension'
        elif actions & set(CHAOS) and not strong_prev:
            move = 'dutch'
        elif _travel_dir(shot):
            move = 'follow'
        else:
            calm = ['still', 'push', 'still', 'truck', 'still', 'drift_up', 'still', 'pull'] if kind != 'close' else ['still', 'push', 'still', 'pull']
            move = calm[calm_cycle % len(calm)]
            calm_cycle += 1
            if move == last and move != 'still':
                move = calm[calm_cycle % len(calm)]
                calm_cycle += 1
        side = r.choice((-1, 1))
        if move == 'insert':
            cam.update(z0=1.0, z1=1.06, roll0=-.3 * side, roll1=.3 * side)
        elif move == 'push':
            cam.update(z0=1.0, z1=1.06 if length > 2.5 else 1.04)
        elif move == 'pull':
            cam.update(z0=1.06, z1=1.0)
        elif move == 'drift_up':
            cam.update(z0=1.03, z1=1.03, oy0=.01, oy1=-.01)
        elif move == 'truck':
            d = 1 if explicit == 'pan_right' else -1 if explicit == 'pan_left' else side
            cam.update(z0=1.03, z1=1.03, ox0=-.02 * d, ox1=.02 * d)
        elif move == 'reveal':
            cam.update(z0=1.14, z1=1.0)
        elif move == 'tension':
            cam.update(z0=1.0, z1=1.12 if kind == 'close' else 1.1, oy0=0., oy1=-.015)
        elif move == 'dutch':
            cam.update(z0=1.04, z1=1.06, roll0=0., roll1=roll_max * side)
        elif move == 'follow':
            d = _travel_dir(shot)
            cam.update(z0=1.03, z1=1.03, ox0=-.025 * d, ox1=.025 * d)
        cam['move'] = move
        # the point the lens closes in on: the face in close and medium shots, so a push never cuts the head off
        cam['ay'] = dict(close=.27, medium=.36, crowd=.42).get(kind, .5)
        xs = [float(a.get('x', .5)) for a in acts if str(a.get('action')) not in TRAVEL] or [.5]
        cam['ax'] = min(.8, max(.2, sum(xs) / len(xs))) if kind in ('close', 'medium', 'wide') else .5
        # depth: how much slower the far part of the painting moves than the floor and the figures
        # (slight: a far layer that lags a lot bends the door frames and walls between the rows, "torzít")
        cam['far'] = dict(wide=.9, medium=.92, crowd=.92, pov=.92).get(kind, 1.)
        # the moments the picture itself makes: impacts, bursts and clicks punch in at their own time
        for b in shot.get('beats') or []:
            mark = str(b.get('mark') or '')
            if mark in PUNCH:
                t = float(b.get('t', 0))
                cam['punches'].append((t, PUNCH[mark] * float(b.get('size', 1.) or 1.)))
                if mark in SHAKE:
                    cam['shakes'].append((t, .011))
        if explicit == 'shake' or shot.get('fx') in ('shake', 'alarm', 'quake'):
            cam['shakes'].append((0., .012))
        # a change of place whips in from the side (a cut inside the same place stays a clean cut)
        prev = shots[i - 1] if i else None
        if prev is not None and prev.get('kind') not in ('card', 'title') and new_place and move != 'reveal' and kind != 'insert':
            cam['whip'] = -side
        strong_prev = move in STRONG
        last, last_place = move, place if kind != 'insert' else last_place
        out.append(cam)
    return out


def at(cam, local, length, W, H):
    """The camera of one frame: zoom, offset (px), roll (deg), zoom-blur and whip-blur strengths."""
    u = ease(local / max(.1, length))
    z = cam['z0'] + (cam['z1'] - cam['z0']) * u
    ox = (cam['ox0'] + (cam['ox1'] - cam['ox0']) * u) * W
    oy = (cam['oy0'] + (cam['oy1'] - cam['oy0']) * u) * H
    roll = cam['roll0'] + (cam['roll1'] - cam['roll0']) * ease(local / max(.1, length * .6))
    zblur = 0.
    for t, k in cam['punches']:
        q = local - t
        if -.05 <= q < 1.2:
            rise = ease_out((q + .05) / .1)
            fall = 1 - ease((q - .3) / .8) if q > .3 else 1.
            z *= 1 + k * rise * fall
            if q < .1:
                zblur = max(zblur, k * 4 * (1 - q / .1))
    for t, a in cam['shakes']:
        q = local - t
        if 0 <= q < .45:
            amp = a * (1 - q / .45) ** 2 * H
            ox += math.sin(q * 71) * amp
            oy += math.cos(q * 53) * amp * .8
            roll += math.sin(q * 47) * .6 * (1 - q / .45)
    whip = 0.
    if cam['whip'] and local < .22:
        q = local / .22
        whip = cam['whip'] * (1 - ease_out(q))
        ox += whip * W * .35
    return dict(z=z, ox=ox, oy=oy, roll=roll, zblur=zblur, whip=whip)


def _cover(z, ox, oy, roll, W, H):
    """The smallest zoom at which a rolled, offset camera still sees painting in every corner."""
    a = math.radians(abs(roll))
    need = math.cos(a) + max(W / H, H / W) * math.sin(a) * (1. if H > W else .6)
    need += 2 * max(abs(ox) / W, abs(oy) / H)
    return max(z, need, 1.)


def _inverse(np, z, ox, oy, roll, W, H, ay=.5, ax=.5):
    """2x3 matrix mapping screen pixels back to picture pixels: screen = c + z R (p - c - o), c the lens's anchor point
    (any anchor inside the frame keeps a zoom of 1 or more covered)."""
    a = math.radians(roll)
    c, s = math.cos(a), math.sin(a)
    cx, cy = W * ax, H * ay
    # p = c + o + R^-1 (screen - c) / z
    m = np.float32([[c / z, s / z, 0], [-s / z, c / z, 0]])
    m[0, 2] = cx + ox - (m[0, 0] * cx + m[0, 1] * cy)
    m[1, 2] = cy + oy - (m[1, 0] * cx + m[1, 1] * cy)
    return m


class Camera:
    """Applies the camera to finished frames. `bg` is the picture before the figures were drawn (None: one flat layer)."""

    def __init__(self, np, cv2, W, H):
        self.np, self.cv2, self.W, self.H = np, cv2, W, H
        self.gx, self.gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        self.rows = {}

    def weight(self, kind, ground):
        """Per screen row: 1 where the floor and the figures are (moves with the camera), 0 in the far painting."""
        key = (kind, round(ground, 3))
        if key not in self.rows:
            np, H = self.np, self.H
            y = np.arange(H, dtype=np.float32)
            if kind == 'close':
                w = np.zeros(H, np.float32)
            else:
                lo, hi = H * .28, H * ground
                w = np.clip((y - lo) / max(1., hi - lo), 0, 1)
                w = w * w * (3 - 2 * w)
            self.rows[key] = w[:, None]
        return self.rows[key]

    def apply(self, frame, bg, cam, local, length, ground=.86):
        np, cv2, W, H = self.np, self.cv2, self.W, self.H
        if cam['move'] == 'still' and not cam['shakes'] and not cam['punches']:
            return frame
        c = at(cam, local, length, W, H)
        z = _cover(c['z'], c['ox'], c['oy'], c['roll'], W, H)
        near = _inverse(np, z, c['ox'], c['oy'], c['roll'], W, H, cam.get('ay', .5), cam.get('ax', .5))
        flags, border = cv2.INTER_LINEAR, cv2.BORDER_REFLECT
        fg = cv2.warpAffine(frame, near, (W, H), flags=flags | cv2.WARP_INVERSE_MAP, borderMode=border)
        if bg is not None and cam['far'] < 1.:
            k = cam['far']
            zf = _cover(1 + (c['z'] - 1) * k, c['ox'] * k, c['oy'] * k, c['roll'], W, H)
            far = _inverse(np, zf, c['ox'] * k, c['oy'] * k, c['roll'], W, H, cam.get('ay', .5), cam.get('ax', .5))
            w = self.weight(cam['kind'], ground)
            # both cameras are affine, so the blend is affine per row: three per-row coefficients, one multiply-add each
            q = far[None] + (near - far)[None] * w[:, :, None]     # (H, 2, 3): one matrix per screen row
            y = self.gy[:, :1]
            mx = q[:, 0, 0, None] * self.gx + (q[:, 0, 1, None] * y + q[:, 0, 2, None])
            my = q[:, 1, 0, None] * self.gx + (q[:, 1, 1, None] * y + q[:, 1, 2, None])
            back = cv2.remap(bg, mx.astype(np.float32), my.astype(np.float32), flags, borderMode=border)
            # what the figures and effects changed is the near layer; 8-bit OpenCV operations throughout (25 Nov: the
            # numpy float version cost 30 ms a frame, this one a few)
            d = cv2.absdiff(frame, bg)
            b_, g_, r_ = cv2.split(d)
            change = cv2.max(cv2.max(b_, g_), r_)
            alpha = cv2.convertScaleAbs(change, alpha=255 / 18.)
            # a figure is solid inside its outline: a white face over white flour or a black jacket over a dark line
            # changed the picture by less than 18 levels, and the shifted far painting showed through it (25 Nov: the
            # wheelbarrow's rim across Dex's face). The outlines close every figure, so its filled silhouette is opaque.
            hard = cv2.morphologyEx(cv2.threshold(change, 3, 255, cv2.THRESH_BINARY)[1], cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            found = cv2.findContours(hard, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            solid = np.zeros_like(hard)
            cv2.drawContours(solid, found[-2], -1, 255, -1)
            alpha = cv2.max(alpha, solid)
            alpha = cv2.warpAffine(alpha, near, (W, H), flags=flags | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT)
            a3 = cv2.merge((alpha, alpha, alpha))
            out = cv2.add(cv2.multiply(fg, a3, scale=1 / 255.), cv2.multiply(back, cv2.bitwise_not(a3), scale=1 / 255.))
        else:
            out = fg
        if c['zblur'] > .01:
            # a punch-in streaks out from the middle for a few frames
            acc = out.astype(np.float32)
            for n, s in enumerate((1 + c['zblur'] * .35, 1 + c['zblur'] * .7), 1):
                m = cv2.getRotationMatrix2D((W * cam.get('ax', .5), H * cam.get('ay', .5)), 0, s)
                acc += cv2.warpAffine(out, m, (W, H), borderMode=border) * (.6 / n)
            out = (acc / (1 + .6 + .3)).astype(np.uint8)
        if abs(c['whip']) > .03:
            n = int(abs(c['whip']) * W * .09) | 1
            out = cv2.blur(out, (max(3, n), 1))
        return out

    def point(self, cam, local, length, xy):
        """Where a picture point lands on the screen (for things drawn after the camera)."""
        c = at(cam, local, length, self.W, self.H)
        z = _cover(c['z'], c['ox'], c['oy'], c['roll'], self.W, self.H)
        a = math.radians(c['roll'])
        ax, ay = self.W * cam.get('ax', .5), self.H * cam.get('ay', .5)
        dx, dy = xy[0] - ax - c['ox'], xy[1] - ay - c['oy']
        return (ax + z * (math.cos(a) * dx - math.sin(a) * dy), ay + z * (math.sin(a) * dx + math.cos(a) * dy))

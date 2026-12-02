"""Képtörténet stúdió: the slow camera on every still, run by the media runtime (cv2 + numpy).

Owner, 30 Nov: [request]. ffmpeg's zoompan rounds the crop to
whole input pixels on every frame: measured on a 6 s push, the picture's frame-to-frame motion jumped by ~1 px (max 1.4)
instead of moving smoothly. Here every frame is one sub-pixel affine warp of a 2x master (bilinear, or area when
shrinking): the same push measures 0.01 px. Usage: python still_render.py request.json → prints {"clips": n}.
Request: {ffmpeg, width, height, fps, clips: [{src, out, seconds, move: {z0,z1,x0,x1,y0,y1}}]}.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np


def ease(t):
    """Mostly linear, softened at both ends, so a cut never lands on a sudden start or stop."""
    return .65 * t + .35 * t * t * (3 - 2 * t)


def master(src, W, H):
    img = cv2.imread(str(src), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f'unreadable picture: {src}')
    h, w = img.shape[:2]
    s = max(W / w, H / h) * 2          # cover the frame, twice the output size
    big = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)
    bh, bw = big.shape[:2]
    # centre crop to exactly the output aspect
    if bw / bh > W / H:
        cw = round(bh * W / H)
        big = big[:, (bw - cw) // 2:(bw - cw) // 2 + cw]
    else:
        ch = round(bw * H / W)
        big = big[(bh - ch) // 2:(bh - ch) // 2 + ch]
    return big


def frames(big, W, H, n, move):
    bh, bw = big.shape[:2]
    for k in range(n):
        t = ease(k / max(1, n - 1))
        z = max(1., move['z0'] + (move['z1'] - move['z0']) * t)
        cx = move['x0'] + (move['x1'] - move['x0']) * t
        cy = move['y0'] + (move['y1'] - move['y0']) * t
        vw, vh = bw / z, bh / z                        # the visible part of the master
        left, top = (bw - vw) * cx, (bh - vh) * cy
        sx = W / vw
        m = np.array([[sx, 0, -left * sx], [0, H / vh, -top * H / vh]], np.float32)
        yield cv2.warpAffine(big, m, (W, H), flags=cv2.INTER_AREA if sx < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def clip(ffmpeg, item, W, H, fps):
    n = max(2, int(round(float(item['seconds']) * fps)))
    big = master(item['src'], W, H)
    out = Path(item['out'])
    tmp = out.with_name(out.stem + '-w.mp4')
    ff = subprocess.Popen([ffmpeg, '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-',
                           '-frames:v', str(n), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p', str(tmp)],
                          stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for f in frames(big, W, H, n, item['move']):
            ff.stdin.write(f.tobytes())
    finally:
        ff.stdin.close()
    if ff.wait():
        raise ValueError('ffmpeg: ' + ff.stderr.read().decode(errors='replace')[-300:])
    tmp.replace(out)


def daylight(src):
    """How much of a picture looks like daylight (2 Dec: night-shift stories came back with blue skies and sunlit trees):
    bright sky-blue in the upper half and bright sunlit green anywhere. Night pictures measured <0.003 / <0.002, the daylight
    ones of the same episode >0.008 / >0.012."""
    img = cv2.imread(str(src), cv2.IMREAD_COLOR)
    if img is None:
        return None
    img = cv2.resize(img, (480, round(480 * img.shape[0] / img.shape[1])), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1], hsv[..., 2]
    top = slice(0, img.shape[0] // 2)
    blue = float(((h >= 88) & (h <= 118) & (s > 50) & (v > 150))[top].mean())
    green = float(((h >= 30) & (h <= 85) & (s > 70) & (v > 110)).mean())
    return dict(blue=round(blue, 4), green=round(green, 4), day=blue > .008 or green > .012)


def main(path):
    req = json.loads(Path(path).read_text())
    if req.get('light'):
        print(json.dumps(dict(light={p: daylight(p) for p in req['light']})))
        return
    W, H, fps = int(req['width']), int(req['height']), int(req['fps'])
    for item in req['clips']:
        clip(req['ffmpeg'], item, W, H, fps)
    print(json.dumps(dict(clips=len(req['clips']))))


if __name__ == '__main__':
    main(sys.argv[1])

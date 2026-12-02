"""Run B damage: aug.degrade plus strong phone damage on the line image: perspective, page curl, side shadow / low light, motion + defocus blur. No binarisation."""
import io, math
import numpy as np
from PIL import Image, ImageFilter
import aug


def perspective(img, rng, mag):
    w, h = img.size; j = lambda s: rng.uniform(-s, s)
    src = [(j(mag * h), j(mag * h)), (w + j(mag * h), j(mag * h)), (w + j(mag * h), h + j(mag * h)), (j(mag * h), h + j(mag * h))]
    dst = [(0, 0), (w, 0), (w, h), (0, h)]
    A = []
    for (x, y), (u, v) in zip(dst, src):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    b = [c for p in src for c in p]
    try: co = np.linalg.solve(np.array(A, dtype=np.float64), np.array(b, dtype=np.float64))
    except np.linalg.LinAlgError: return img
    return img.transform((w, h), Image.PERSPECTIVE, tuple(co), resample=Image.BICUBIC, fillcolor=int(np.asarray(img).max()))


def curl(img, rng, mag):
    w, h = img.size; n = max(8, min(48, w // 16)); amp = mag * h; ph = rng.uniform(0, 2 * math.pi); per = rng.uniform(.4, 1.6)
    mesh = []
    for i in range(n):
        x0, x1 = int(w * i / n), int(w * (i + 1) / n)
        d0, d1 = amp * math.sin(ph + 2 * math.pi * per * x0 / w), amp * math.sin(ph + 2 * math.pi * per * x1 / w)
        mesh.append(((x0, 0, x1, h), (x0, d0, x0, h + d0, x1, h + d1, x1, d1)))
    return img.transform((w, h), Image.MESH, mesh, resample=Image.BICUBIC, fillcolor=int(np.asarray(img).max()))


def shadow_lowlight(img, rng):
    a = np.asarray(img, dtype=np.float32); h, w = a.shape
    k = rng.random()
    if k < .5:
        g = np.linspace(1.0, rng.uniform(.25, .8), w, dtype=np.float32)[None, :]; g = g[:, ::-1] if rng.random() < .5 else g
    else:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); cx, cy = rng.uniform(0, w), rng.uniform(0, h); r = np.hypot((xx - cx) / max(w, 1), (yy - cy) / max(h, 1))
        g = 1.0 - rng.uniform(.2, .6) * np.clip(r * 1.5, 0, 1)
    a = a * g
    if rng.random() < .5: a = a * rng.uniform(.4, .8) + rng.uniform(0, 40)                # low light: compressed range
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")


def motion(img, rng):
    a = np.asarray(img, dtype=np.float32); n = rng.randint(3, 11); ax = 1 if rng.random() < .75 else 0
    acc = np.zeros_like(a)
    for s in range(n): acc += np.roll(a, s - n // 2, axis=ax)
    return Image.fromarray(np.clip(acc / n, 0, 255).astype(np.uint8), "L")


def degrade2(img, rng, level, sliver=None, strength=1.0, small=0.0):
    p = lambda x: min(1.0, x * strength)
    if small and rng.random() < small: img = small_text(img, rng)
    if rng.random() < p(.30): img = perspective(img, rng, rng.uniform(.03, .14))
    if rng.random() < p(.30): img = curl(img, rng, rng.uniform(.02, .12))
    if rng.random() < p(.30): img = shadow_lowlight(img, rng)
    if rng.random() < p(.20): img = motion(img, rng)
    if rng.random() < p(.15): img = img.filter(ImageFilter.GaussianBlur(rng.uniform(1.2, 2.4)))                       # defocus
    return aug.degrade(img, rng, level, sliver)


def small_text(img, rng):
    """Small, low-resolution text as heocr feeds it: the line crop is brought to a text height of 9-18 px (crop height = text / 0.6), defocused and JPEG-compressed at that size,
    then enlarged to the reader's input height (here back to the original size; the trainer resizes to 48 px after this)."""
    w0, h0 = img.size
    hs = max(12, int(rng.uniform(9, 18) / 0.6))
    if hs >= h0: return img
    s = hs / h0; ws = max(8, int(w0 * s))
    small = img.resize((ws, hs), Image.BOX if rng.random() < .5 else Image.BILINEAR)
    if rng.random() < .6: small = small.filter(ImageFilter.GaussianBlur(rng.uniform(.4, 1.2)))
    if rng.random() < .8:
        buf = io.BytesIO(); small.save(buf, "JPEG", quality=rng.randint(25, 85)); small = Image.open(io.BytesIO(buf.getvalue())).convert("L")
    return small.resize((w0, h0), Image.BICUBIC)

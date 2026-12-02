"""Photometric, blur, JPEG and damage augmentation (no binarisation). img: PIL "L"; rng: random.Random."""
import io, random
import numpy as np
from PIL import Image, ImageFilter


def degrade(img, rng, level, sliver=None):
    h = level == "heavy"
    w0, h0 = img.size
    a = np.asarray(img, dtype=np.float32)
    lo, hi = (rng.uniform(0, 70), rng.uniform(170, 255)) if h else (rng.uniform(0, 40), rng.uniform(200, 255))
    a = lo + (a / 255.0) * (hi - lo)
    if rng.random() < (0.8 if h else 0.4):
        k = rng.uniform(0.55 if h else 0.8, 1.0)
        g = np.linspace(1.0, k, w0, dtype=np.float32)[None, :]
        a = a * (g[:, ::-1] if rng.random() < 0.5 else g)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")
    if sliver is not None and rng.random() < 0.10:                  # slivers of neighbouring lines at the top/bottom edge
        sh = max(2, int(h0 * rng.uniform(0.06, 0.20)))
        top = rng.random() < 0.5
        canvas = img.copy(); strip = sliver.resize((w0, sh))
        canvas.paste(strip, (0, 0 if top else h0 - sh), None)
        img = Image.fromarray(np.minimum(np.asarray(img), np.asarray(canvas)))
    if rng.random() < (0.35 if h else 0.15):                         # fax-like: halved vertical resolution, upsampled back, soft
        img = img.resize((w0, max(4, h0 // 2)), Image.BOX).resize((w0, h0), Image.NEAREST).filter(ImageFilter.GaussianBlur(0.6))
    s = rng.uniform(0.38, 0.85) if h else rng.uniform(0.6, 1.0)
    if s < 0.98:
        img = img.resize((max(10, int(w0 * s)), max(6, int(h0 * s))), Image.BILINEAR).resize((w0, h0), Image.BICUBIC)
    if rng.random() < (0.85 if h else 0.5):                          # tilt
        ang = rng.uniform(-2.5, 2.5) if h else rng.uniform(-1.0, 1.0)
        img = img.rotate(ang, resample=Image.BICUBIC, expand=True, fillcolor=int(np.asarray(img).max()))
    if rng.random() < (0.6 if h else 0.2):
        sh = rng.uniform(-0.06, 0.06); wi, hi_ = img.size
        img = img.transform((wi, hi_), Image.AFFINE, (1, sh, -sh * hi_ / 2, 0, 1, 0), resample=Image.BICUBIC, fillcolor=int(np.asarray(img).max()))
    if rng.random() < (0.9 if h else 0.5):
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.5) if h else rng.uniform(0.25, 0.8)))
    r = rng.random()
    if r < (0.18 if h else 0.08): img = img.filter(ImageFilter.MinFilter(3))
    elif r < (0.30 if h else 0.14): img = img.filter(ImageFilter.MaxFilter(3))
    a = np.asarray(img, dtype=np.float32)
    a = a + np.random.default_rng(rng.getrandbits(32)).normal(0, rng.uniform(3, 16) if h else rng.uniform(0, 6), a.shape).astype(np.float32)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")
    if rng.random() < (0.85 if h else 0.5):
        buf = io.BytesIO(); img.save(buf, "JPEG", quality=rng.randint(28, 78) if h else rng.randint(55, 92))
        img = Image.open(io.BytesIO(buf.getvalue())).convert("L")
    return img


def box_jitter(img, rng):
    """Tight/clipped Tesseract-style boxes: clip end glyphs a little, vary margins."""
    from PIL import ImageOps
    w, h = img.size
    if rng.random() < 0.5 and w > 40:
        l, r = int(rng.uniform(0, 0.12) * h), int(rng.uniform(0, 0.12) * h)
        if l + r < w // 6: img = img.crop((l, 0, w - r, h)); w = img.width
    if rng.random() < 0.4 and h > 16:
        t, b = int(rng.uniform(0, 0.08) * h), int(rng.uniform(0, 0.08) * h)
        img = img.crop((0, t, w, h - b)); h = img.height
    if rng.random() < 0.4:
        pl, pr = int(rng.uniform(0, 0.4) * h), int(rng.uniform(0, 0.4) * h); pt, pb = int(rng.uniform(0, 0.25) * h), int(rng.uniform(0, 0.25) * h)
        img = ImageOps.expand(img, (pl, pt, pr, pb), fill=int(np.asarray(img).max()))
    return img

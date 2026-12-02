"""Synthetic line generator for the neural recognizer (stage 1). Self-contained: PIL (raqm), numpy, fontTools-free at run time (fonts.json holds each font's drawable characters).

Rules (tested in tests/test_gen.py):
  * a label character is only drawn with a font whose cmap has it AND that draws ink for it (fonts.json: "ok"); no font covers the line -> the line is skipped;
  * leaders, rules, bleed-through, slivers and blank strips are decoration: they are never in the label; pure-decoration crops are hard negatives with label "";
  * Latin words come from the TRAIN bucket of the system dictionary (sha1 first hex digit 4..f); the test bucket (0..3) is never used;
  * fonts reserved for held-out tests are not in fonts.json (fonts_scan.py skips the names it is given).
sample(rng) -> (PIL "L" image of the line with natural margins, label in LOGICAL order). Visual-order conversion happens in the trainer."""
import hashlib, json, math, random, re
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

TRAIN_BUCKET = set("456789abcdef")
LEAD_MARK_CHARS = "_."

def train_word(w):
    return hashlib.sha1(w.lower().encode()).hexdigest()[0] in TRAIN_BUCKET

DOMAINS = ["co.il", "org.il", "gov.il", "com", "net", "org", "ac.il"]
UNITS = ["kg", "mm", "cm", "km", "ml", "mg", "GB", "MB", "kW", "Hz", "°C", "m²", "%"]


class LineGen:
    def __init__(self, fonts_dir, fonts_json, pool, words, weights=None):
        self.dir = Path(fonts_dir)
        self.fonts = json.loads(Path(fonts_json).read_text(encoding="utf-8"))
        self.fonts = {k: v for k, v in self.fonts.items() if not re.search(r"Stam|Rubik80s|NotoRashi|Yehuda", k)}
        self.ok = {k: set(v["ok"]) for k, v in self.fonts.items()}
        self.pool = pool            # Hebrew phrases (logical), from signed TRAIN text, held-out documents already removed
        self.words = [w for w in words if train_word(w)]
        self.kinds = weights or {"hebrew": .22, "hebnum": .12, "numled": .06, "heblatin": .14, "latin": .06, "short": .09, "form": .08,
                                 "punct": .05, "neg": .10, "cell": .08}
        self._font_cache = {}

    # ---- text ----
    def number(self, rng):
        k = rng.random()
        if k < .25: return str(rng.randint(1, 99999))
        if k < .40: return f"{rng.randint(1, 999):,}.{rng.randint(10, 99)}" if rng.random() < .5 else f"{rng.randint(1000, 9999999):,}"
        if k < .55: return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1995, 2026)}"
        if k < .63: return f"{rng.randint(1, 28)}.{rng.randint(1, 12)}.{rng.randint(95, 99) if rng.random() < .3 else rng.randint(2000, 2026)}"
        if k < .70: return str(rng.randint(100000000, 999999999))
        if k < .76: return f"0{rng.randint(2, 9)}-{rng.randint(1000000, 9999999)}"
        if k < .82: return f"{rng.randint(1, 100)}%"
        if k < .88: return f"₪{rng.randint(10, 99999):,}"
        if k < .92: return f"{rng.randint(1, 99)}-{rng.randint(1, 99)}"
        if k < .95: return f"({rng.randint(1, 999)})"
        return f"-{rng.randint(1, 999)}"

    def latin(self, rng):
        k = rng.random(); w = rng.choice(self.words)
        if k < .45: return w
        if k < .60: return w.capitalize()
        if k < .70: return w.upper()
        if k < .78: return "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(rng.randint(2, 5)))
        if k < .84: return f"{rng.choice('ABCDEFGHJKMNPRSTVW')}{rng.randint(1, 9)}"
        if k < .88: return f"{w}@{rng.choice(self.words)}.{rng.choice(DOMAINS)}"
        if k < .92: return f"www.{w}.{rng.choice(DOMAINS)}"
        if k < .95: return f"{rng.randint(1, 999)}{rng.choice(UNITS)}"
        if k < .98: return f"{w}_{rng.randint(2015, 2026)}.pdf"
        return f"{w} {rng.choice(self.words)}"

    def phrase(self, rng, lo=3, hi=9):
        t = rng.choice(self.pool).split()
        if len(t) <= lo: return " ".join(t)
        n = rng.randint(lo, min(hi, len(t))); s = rng.randint(0, len(t) - n)
        return " ".join(t[s:s + n])

    def text(self, rng, kind):
        if kind == "hebrew": return self.phrase(rng, 4, 11)
        if kind == "hebnum":
            w = self.phrase(rng, 3, 8).split()
            for _ in range(rng.randint(1, 2)): w.insert(rng.randrange(len(w) + 1), self.number(rng))
            return " ".join(w)
        if kind == "numled": return f"{self.number(rng)} {self.phrase(rng, 2, 7)}"
        if kind == "heblatin":
            w = self.phrase(rng, 3, 8).split()
            for _ in range(rng.randint(1, 3)):
                t = self.latin(rng)
                if rng.random() < .15: t += rng.choice([",", ".", ")", ":"])
                if rng.random() < .1: t = "(" + t + ")" if not t.endswith(")") else t
                w.insert(rng.randrange(len(w) + 1), t)
            return " ".join(w)
        if kind == "latin":
            return " ".join(self.latin(rng) for _ in range(rng.randint(1, 4)))
        if kind == "short":
            k = rng.random()
            if k < .35: return self.number(rng)
            if k < .6: return self.phrase(rng, 1, 2)
            if k < .75: return self.latin(rng)
            return f"{self.phrase(rng, 1, 1)} {self.number(rng)}"
        if kind == "cell":
            k = rng.random()
            if k < .4: return self.number(rng)
            if k < .7: return self.phrase(rng, 1, 3)
            if k < .85: return f"{self.number(rng)} {rng.choice(['ש״ח', '₪', '%', 'ק״ג', 'מ״ר'])}"
            return self.latin(rng)
        if kind == "punct":
            r = rng.random(); p = self.phrase(rng, 3, 8)
            if r < .3: return f"{'.'.join(str(rng.randint(1, 20)) for _ in range(rng.randint(1, 3)))} {p}"
            if r < .55: return f"({rng.choice('אבגדהוזחט')}) {p}"
            if r < .75: return f"\"{p}\""
            if r < .9: return f"{p} ({self.phrase(rng, 1, 3)}):"
            return f"{rng.randint(1, 30)}) {p}"
        if kind == "form":
            lab = self.phrase(rng, 1, 3)
            return lab + rng.choice([":", "", " -"])
        raise ValueError(kind)

    # ---- fonts and drawing ----
    def font_for(self, rng, chars, size):
        need = {c for c in chars if not c.isspace()}
        cands = [f for f in self.fonts if need <= self.ok[f]]
        if not cands: return None, None
        name = rng.choice(cands)
        font = ImageFont.truetype(str(self.dir / name), size)     # variation state is per object
        if self.fonts[name]["variable"] and "wght" in self.fonts[name]["variable"]:
            try:
                names = font.get_variation_names()
                font.set_variation_by_name(rng.choice(names))
            except Exception:
                pass
        return name, font

    def draw(self, rng, text, font, decorate=True):
        d = ImageDraw.Draw(Image.new("L", (8, 8)))
        box = d.textbbox((0, 0), text, font=font, direction="rtl", language="he")
        w, h = box[2] - box[0], box[3] - box[1]
        px, py = rng.randint(4, 24), rng.randint(3, 14)
        img = Image.new("L", (max(w + 2 * px, 16), max(h + 2 * py, 12)), 255)
        ink = rng.randint(0, 60)
        dr = ImageDraw.Draw(img)
        dr.text((px - box[0], py - box[1]), text, font=font, fill=ink, direction="rtl", language="he")
        if decorate and rng.random() < .12:                       # underline (decoration, not in the label)
            y = min(img.height - 2, py + h + rng.randint(1, 5)); dr.line([(px // 2, y), (img.width - px // 2, y)], fill=ink, width=rng.randint(1, 3))
        return img

    def leader_strip(self, rng, width, height):
        img = Image.new("L", (width, height), 255); dr = ImageDraw.Draw(img); y = int(height * rng.uniform(.55, .85)); k = rng.random()
        if k < .4:
            dr.line([(4, y), (width - 4, y)], fill=rng.randint(0, 90), width=rng.randint(1, 3))
        elif k < .75:
            step = rng.randint(5, 10); r = rng.randint(1, 2)
            for x in range(6, width - 6, step): dr.ellipse([x, y - r, x + r, y + r], fill=rng.randint(0, 90))
        else:
            seg = rng.randint(6, 14)
            for x in range(6, width - 6, 2 * seg): dr.line([(x, y), (x + seg, y)], fill=rng.randint(0, 90), width=2)
        return img

    def sample(self, rng):
        kinds, weights = zip(*self.kinds.items())
        for _ in range(12):
            kind = rng.choices(kinds, weights)[0]
            size = rng.randint(24, 40)
            if kind == "neg":
                return self.negative(rng), "", kind
            text = self.text(rng, kind)
            name, font = self.font_for(rng, text, size)
            if font is None:
                continue
            img = self.draw(rng, text, font)
            if kind == "form" and rng.random() < .85:             # label + leader strip beside it (decoration; not labelled)
                strip = self.leader_strip(rng, rng.randint(80, 520), img.height)
                canvas = Image.new("L", (img.width + strip.width, img.height), 255)
                canvas.paste(img, (strip.width, 0)); canvas.paste(strip, (0, 0)); img = canvas
            if text.strip() and ImageOps.invert(img).point(lambda v: 255 if v > 60 else 0).getbbox() is None:
                continue                                          # a labelled line must have ink
            return img, text, kind
        return None

    def negative(self, rng):
        k = rng.random(); h = rng.randint(24, 56); w = rng.randint(80, 700)
        if k < .30: return self.leader_strip(rng, w, h)
        if k < .50:                                               # two rules / a ruled cell border strip
            img = Image.new("L", (w, h), 255); dr = ImageDraw.Draw(img)
            for y in (rng.randint(0, 4), h - rng.randint(1, 5)): dr.line([(0, y), (w, y)], fill=rng.randint(0, 80), width=rng.randint(1, 3))
            if rng.random() < .4: dr.line([(rng.randint(0, 30), 0), (rng.randint(0, 30), h)], fill=rng.randint(0, 80), width=2)
            return img
        if k < .70:                                               # verso show-through only: faint mirrored ghost text, no front ink
            name, font = self.font_for(rng, "".join(self.phrase(rng, 2, 5)), rng.randint(24, 40))
            if font is None: return Image.new("L", (w, h), 255)
            g = ImageOps.mirror(self.draw(rng, self.phrase(rng, 2, 5), font, decorate=False)).resize((w, h))
            a = np.asarray(g, dtype=np.float32); return Image.fromarray(np.clip(255 - (255 - a) * rng.uniform(.04, .2), 0, 255).astype(np.uint8))
        if k < .85:                                               # slivers of neighbouring lines: only the ends of ascenders/descenders
            name, font = self.font_for(rng, "".join(self.phrase(rng, 2, 5)), rng.randint(26, 40))
            if font is None: return Image.new("L", (w, h), 255)
            src = self.draw(rng, self.phrase(rng, 2, 6), font, decorate=False); sh = max(2, int(src.height * rng.uniform(.08, .22)))
            strip = src.crop((0, src.height - sh, src.width, src.height)) if rng.random() < .5 else src.crop((0, 0, src.width, sh))
            img = Image.new("L", (max(w, strip.width), h), 255); img.paste(strip, (0, 0 if rng.random() < .5 else h - sh)); return img
        return Image.new("L", (w, h), 255 - rng.randint(0, 6))    # blank paper strip

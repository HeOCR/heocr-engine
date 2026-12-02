"""Run B generator: gen.LineGen plus the line types the captured crops lack (brackets, quotes, punctuation, money/percent/dates/times, codes, Latin in every
position, multi-cell rows with rules), more sizes and shapes (x-scale, slant), edge rules and underlines. Same rules as gen.py: a label char is drawn only with a font
whose cmap has it AND that draws ink (fonts.json 'ok'); Latin words only from the TRAIN bucket; no fonts reserved for held-out tests (fonts_scan.py)."""
import random
from PIL import Image, ImageDraw, ImageOps
import numpy as np
import gen
from gen import LineGen


class LineGen2(LineGen):
    def __init__(self, fonts_dir, fonts_json, pool, words, weights=None):
        super().__init__(fonts_dir, fonts_json, pool, words)
        self.kinds = weights or {"hebrew": .12, "hebnum": .08, "numled": .04, "heblatin": .10, "latin": .05, "short": .06, "form": .06, "punct": .05, "neg": .08,
                                 "cell": .06, "bracket": .08, "quotes": .06, "money": .06, "codes": .05, "latinpos": .05, "row": .06}

    # ---- text ----
    def money(self, rng):
        k = rng.random()
        if k < .20: return f"₪{rng.randint(1, 9999):,}" + (f".{rng.randint(10, 99)}" if rng.random() < .4 else "")
        if k < .32: return f"{rng.randint(1, 999):,} ש\"ח"
        if k < .50: return f"{rng.randint(0, 100)}.{rng.randint(0, 9)}%" if rng.random() < .5 else f"{rng.randint(1, 100)}%"
        if k < .68: return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1990, 2026)}"
        if k < .78: return f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}"
        if k < .88: return f"{rng.randint(1950, 2020)}-{rng.randint(1951, 2026)}"
        if k < .94: return f"${rng.randint(1, 999):,}" if rng.random() < .5 else f"€{rng.randint(1, 999)}"
        return f"{rng.randint(1, 9)}/{rng.randint(2, 9)}"

    def code(self, rng):
        k = rng.random()
        if k < .22: return f"{rng.randint(10, 99)}-{rng.randint(100000, 999999)}-{rng.randint(1, 9)}"
        if k < .40: return "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(rng.randint(2, 3))) + f"-{rng.randint(100, 99999)}"
        if k < .55: return f"{rng.randint(10, 99)}-{rng.randint(100, 999)}-{rng.randint(10, 99)}"
        if k < .68: return f"SKU_{rng.randint(1, 99999):05d}"
        if k < .80: return f"{rng.randint(100000000, 999999999)}"
        if k < .90: return f"978-965-{rng.randint(10, 99)}-{rng.randint(1000, 9999)}-{rng.randint(0, 9)}"
        return f"{rng.randint(1, 99)}.{rng.randint(1, 99)}.{rng.randint(1, 99)}"

    def text(self, rng, kind):
        if kind == "bracket":
            p = self.phrase(rng, 2, 8).split(); k = rng.random()
            if k < .25: p.insert(rng.randrange(len(p) + 1), f"[{rng.randint(1, 60)}]" if rng.random() < .7 else f"[{rng.randint(1, 20)}-{rng.randint(21, 40)}]")
            elif k < .45: p.insert(rng.randrange(len(p) + 1), "(" + rng.choice(["איור", "טבלה", "סעיף", "עמ'", "ראו"]) + f" {rng.randint(1, 30)})")
            elif k < .60: p.insert(0, f"({rng.choice('אבגדהוזחט')})")
            elif k < .72: p.insert(0, f"({rng.randint(1, 20)})")
            elif k < .84: p.append("(" + " ".join(self.phrase(rng, 1, 3).split()) + ")")
            else: p.insert(rng.randrange(len(p) + 1), f"({rng.randint(1990, 2025)})")
            return " ".join(p)
        if kind == "quotes":
            p = self.phrase(rng, 2, 7).split(); k = rng.random()
            if k < .30: p.insert(rng.randrange(len(p) + 1), rng.choice(['צה"ל', "בג\"ץ", 'ע"י', 'מע"מ', 'ד"ר', 'עו"ד', "וכו'", "מס'", 'בע"מ', 'חו"ל']))
            elif k < .55:
                q = rng.choice([('"', '"'), ("“", "”"), ("„", "”"), ("'", "'"), ("‘", "’"), ("״", "״")]); i = rng.randrange(len(p)); j = min(len(p), i + rng.randint(1, 3))
                p[i] = q[0] + p[i]; p[j - 1] = p[j - 1] + q[1]
            elif k < .75: p.insert(rng.randrange(len(p) + 1), rng.choice(["ג'", "צ'", "ז'", "ח'"]) + " " + self.phrase(rng, 1, 1))
            else: p.append(rng.choice([":", ";", "!", "?", "…", "–", "-"]))
            return " ".join(p)
        if kind == "money":
            p = self.phrase(rng, 1, 6).split()
            for _ in range(rng.randint(1, 3)): p.insert(rng.randrange(len(p) + 1), self.money(rng))
            return " ".join(p)
        if kind == "codes":
            c = self.code(rng); k = rng.random()
            if k < .3: return c
            lab = rng.choice(["ת.ז.", "מס'", "מספר", "חשבונית", "ח.פ.", "קוד", "ISBN", "SKU", "ref"]) if rng.random() < .8 else self.phrase(rng, 1, 2)
            return f"{lab} {c}" if rng.random() < .6 else f"{lab}: {c}"
        if kind == "latinpos":
            p = self.phrase(rng, 2, 7).split(); t = self.latin(rng); k = rng.random()
            if rng.random() < .3: t = rng.choice(["(", "[", ""]) + t + rng.choice([")", "]", ",", ":", ".", ""]) if True else t
            if t.count("(") != t.count(")"): t = t.replace("(", "")
            if t.count("[") != t.count("]"): t = t.replace("[", "")
            if k < .30: p.insert(0, t)
            elif k < .60: p.append(t)
            elif k < .80: return t
            else: p.insert(rng.randrange(len(p) + 1), t)
            return " ".join(p)
        if kind == "row":
            cells = []
            for _ in range(rng.randint(2, 5)):
                r = rng.random()
                cells.append(self.number(rng) if r < .35 else (self.money(rng) if r < .55 else (self.phrase(rng, 1, 3) if r < .9 else self.latin(rng))))
            return " ".join(cells)
        return super().text(rng, kind)

    # ---- drawing ----
    def draw(self, rng, text, font, decorate=True):
        img = super().draw(rng, text, font, decorate=False)
        if rng.random() < .5:                                                   # x-scale: condensed or extended type
            s = rng.uniform(.85, 1.15); img = img.resize((max(16, int(img.width * s)), img.height), Image.BICUBIC)
        if rng.random() < .15:                                                  # italic-like slant
            sh = rng.uniform(-.25, .25); w, h = img.size
            img = img.transform((w + int(abs(sh) * h), h), Image.AFFINE, (1, sh, -sh * h if sh > 0 else 0, 0, 1, 0), resample=Image.BICUBIC, fillcolor=255)
        if decorate:
            dr = ImageDraw.Draw(img); w, h = img.size; ink = rng.randint(0, 90)
            if rng.random() < .20: y = min(h - 2, int(h * rng.uniform(.82, .97))); dr.line([(2, y), (w - 2, y)], fill=ink, width=rng.randint(1, 3))       # underline / rule
            if rng.random() < .15: x = rng.choice([rng.randint(0, 4), w - rng.randint(1, 5)]); dr.line([(x, 0), (x, h)], fill=ink, width=rng.randint(1, 3))  # table border at the crop edge
            if rng.random() < .06: x = int(w * rng.uniform(.25, .75)); dr.line([(x, 0), (x, h)], fill=ink, width=rng.randint(1, 2))                      # cell rule through the line gap
        return img

    def sample(self, rng):
        kinds, weights = zip(*self.kinds.items())
        for _ in range(12):
            kind = rng.choices(kinds, weights)[0]
            size = rng.randint(18, 52) if rng.random() < .8 else rng.randint(12, 18)
            if kind == "neg": return self.negative(rng), "", kind
            text = self.text(rng, kind)
            if kind == "row": render = text.replace(" ", " " * rng.randint(2, 6)) if rng.random() < .8 else text
            else: render = text
            name, font = self.font_for(rng, text, size)
            if font is None: continue
            img = self.draw(rng, render, font)
            if kind == "form" and rng.random() < .85:
                strip = self.leader_strip(rng, rng.randint(80, 520), img.height)
                canvas = Image.new("L", (img.width + strip.width, img.height), 255); canvas.paste(img, (strip.width, 0)); canvas.paste(strip, (0, 0)); img = canvas
            if text.strip() and ImageOps.invert(img).point(lambda v: 255 if v > 60 else 0).getbbox() is None: continue
            return img, text, kind
        return None

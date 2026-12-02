"""Open-licence fonts under ~/Library/Fonts: coverage of the characters the generator may draw, and whether each draws ink. Skips the font names listed in the
HEOCR_RESERVED_FONTS environment variable (fonts reserved for held-out tests; comma separated). Writes fonts.json: {file: {"cmap_ok": [chars], "weights": [...]}} (only characters that exist AND draw ink)."""
import json, sys
from pathlib import Path
from fontTools.ttLib import TTFont, TTCollection
from PIL import Image, ImageDraw, ImageFont
FD = Path.home() / "Library/Fonts"
import os
EXCLUDE = tuple(x for x in os.environ.get("HEOCR_RESERVED_FONTS", "").split(",") if x)   # names of fonts reserved for held-out tests (not listed here)
CHARS = sorted(set(chr(c) for c in range(0x20, 0x7f)) | {chr(c) for c in range(0x5d0, 0x5eb)} | set("₪€£°–—‘’“”„׳״־·…•§×÷±") )
def ink(font, ch):
    im = Image.new("L", (80, 80), 255); ImageDraw.Draw(im).text((10, 10), ch, font=font, fill=0)
    return sum(1 for v in im.getdata() if v < 128)
blank_cache = {}
out = {}
for f in sorted(FD.glob("*")):
    if f.suffix.lower() not in (".ttf", ".otf") or any(x.lower() in f.name.lower().replace(" ", "") for x in EXCLUDE): continue
    try: tt = TTFont(str(f)); cmap = set(tt.getBestCmap())
    except Exception: continue
    if not all(ord(c) in cmap for c in "אבגדהוזחטיכלמנסעפצקרשת"): continue          # a Hebrew font
    font = ImageFont.truetype(str(f), 48)
    ok = []
    for ch in CHARS:
        if ch == " ": ok.append(ch); continue
        if ord(ch) in cmap and ink(font, ch) > 8: ok.append(ch)
    axes = None
    try: axes = [a.axisTag for a in tt["fvar"].axes]
    except Exception: pass
    out[f.name] = {"ok": "".join(ok), "variable": axes, "n_ok": len(ok)}
    print(f"{f.name:38s} ok {len(ok):3d}/{len(CHARS)} latin {sum(1 for c in ok if c.isascii() and c.isalpha())}/52 digits {sum(1 for c in ok if c.isdigit())}/10 var {axes}")
Path("fonts.json").write_text(json.dumps(out, ensure_ascii=False))

"""Orientation classifier: export and page-vote evaluation.
  python orient_eval.py export CKPT OUT.onnx          (Net2 -> ONNX [B,1,32,W] -> [B,2] logits; class 1 = turned by 180)
  python orient_eval.py test OUT.onnx                 line accuracy by line type + page votes (K longest lines) on held-out pages, synthetic held-out pages, real photos.
Vote: S = sum over the K widest lines of clip(z_down - z_up, -6, 6); turn (-1) if S > T, stand (+1) if S < -T, else 0 (abstain). Counts and rates only."""
import io, json, re, sys, random, tarfile, unicodedata
from pathlib import Path
import numpy as np
from PIL import Image
H = Path(__file__).resolve().parent
import os
S3 = Path(os.environ.get("HEOCR_SYNTH_HELDOUT", "synthetic-heldout-pages"))   # folder of held-out synthetic pages (crops/, labels/, units.jsonl); set HEOCR_SYNTH_HELDOUT
HGT, MAXW = 32, 512


def prep(img):
    w = max(8, min(MAXW, int(round(img.width * HGT / img.height))))
    return 1.0 - np.asarray(img.convert("L").resize((w, HGT), Image.BILINEAR), dtype=np.float32) / 255.0


def export(ck, out):
    import torch, onnx
    sys.path.insert(0, str(H)); import train_orient as T
    net = T.Net2(); net.load_state_dict(torch.load(ck, map_location="cpu")["model"]); net.eval()
    torch.onnx.export(net, torch.zeros(1, 1, 32, 256), out, input_names=["image"], output_names=["logits"], opset_version=17, dynamic_axes={"image": {0: "batch", 3: "width"}, "logits": {0: "batch"}}, dynamo=False)
    import onnxruntime as ort
    s = ort.InferenceSession(out, providers=["CPUExecutionProvider"]); x = torch.rand(3, 1, 32, 200)
    print("max diff", float(np.abs(s.run(None, {"image": x.numpy()})[0] - net(x).detach().numpy()).max()), "bytes", Path(out).stat().st_size)


class Clf:
    def __init__(self, path):
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 1; self.s = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])

    def z(self, imgs):                                     # z_down - z_up per image, grouped by width
        out = [0.0] * len(imgs); X = [prep(i) for i in imgs]; order = sorted(range(len(X)), key=lambda i: X[i].shape[1]); k = 0
        while k < len(order):
            g = [order[k]]; k += 1
            while k < len(order) and len(g) < 32 and X[order[k]].shape[1] <= 1.15 * X[g[0]].shape[1]: g.append(order[k]); k += 1
            W = max(X[i].shape[1] for i in g); b = np.zeros((len(g), 1, HGT, W), dtype=np.float32)
            for r, i in enumerate(g): b[r, 0, :, :X[i].shape[1]] = X[i]
            lg, = self.s.run(None, {"image": b})
            for r, i in enumerate(g): out[i] = float(lg[r, 1] - lg[r, 0])
        return out


def kind(t):
    t = unicodedata.normalize("NFC", t); he = len(re.findall(r"[א-ת]", t)); la = len(re.findall(r"[A-Za-z]", t)); dg = len(re.findall(r"[0-9]", t))
    if he == 0 and la == 0: return "digits/marks only"
    if he == 0: return "Latin(+digits) only"
    return "Hebrew+Latin mixed" if la else "Hebrew(+digits)"


def vote(zs, widths, K, T):
    idx = sorted(range(len(zs)), key=lambda i: -widths[i])[:K]; S = sum(float(np.clip(zs[i], -6, 6)) for i in idx)
    return -1 if S > T else (1 if S < -T else 0)


def report(name, pages, K=6, Ts=(0, 2, 4, 8, 12)):
    """pages: list of (zs_up, zs_down, widths); upright pages are scored with zs_up, turned ones with zs_down (the same lines turned by 180)."""
    for T in Ts:
        up_wrong = sum(vote(z, w, K, T) == -1 for z, _, w in pages); up_abst = sum(vote(z, w, K, T) == 0 for z, _, w in pages)
        dn_right = sum(vote(zd, w, K, T) == -1 for _, zd, w in pages); dn_wrong = sum(vote(zd, w, K, T) == 1 for _, zd, w in pages); dn_abst = len(pages) - dn_right - dn_wrong
        print(f"  {name:34s} K={K:2d} T={T:2d}: upright called turned {up_wrong}/{len(pages)} ({100 * up_wrong / len(pages):.1f}%), upright abstain {100 * up_abst / len(pages):.0f}% | turned: right {100 * dn_right / len(pages):.0f}% abstain {100 * dn_abst / len(pages):.0f}% called standing {dn_wrong}")


def test(onnx):
    c = Clf(onnx); held = json.loads((H / "heldout_pages.json").read_text()); ids = {i for v in held.values() for i in v}
    labels = {json.loads(l)["id"]: json.loads(l) for l in open(H / "pack4/labels.jsonl", encoding="utf-8")}
    imgs = {}
    with tarfile.open(H / "pack4/lines.tar") as t:
        for m in t:
            n = m.name[:-4] if m.name.endswith(".png") else None
            if n in ids: imgs[n] = Image.open(io.BytesIO(t.extractfile(m).read())).convert("L")
    # (1) line accuracy by type on held-out lines, upright and turned
    acc = {}
    for i, im in imgs.items():
        k = kind(labels[i]["text"]); z0 = c.z([im])[0]; z1 = c.z([im.rotate(180, expand=True, fillcolor=255)])[0]
        a = acc.setdefault(k, [0, 0]); a[0] += (z0 < 0) + (z1 > 0); a[1] += 2
    print("LINES (held-out real lines, both orientations): " + "; ".join(f"{k} {100 * a[0] / a[1]:.1f}% of {a[1]}" for k, a in sorted(acc.items())))
    # (2) held-out pages (captures / Knesset pages)
    for sub in ("cap", "kn"):
        pages = []
        for pk, lst in held.items():
            if not pk.startswith(sub + ":"): continue
            ims = [imgs[i] for i in lst if i in imgs]
            if len(ims) < 6: continue
            pages.append((c.z(ims), c.z([x.rotate(180, expand=True, fillcolor=255) for x in ims]), [x.width / x.height for x in ims]))
        for K in (6, 15): report(f"held-out {'captured pages' if sub == 'cap' else 'scan pages'} ({len(pages)})", pages, K)
    # (3) synthetic font-held-out pages (their crops, upright)
    pages = []; per = {}
    for l in open(S3 / "units.jsonl", encoding="utf-8"):
        u = json.loads(l); lst = [(ln["id"], ln["text"]) for ln in u["lines"] if ln["text"].strip()]
        files = [S3 / "crops" / u["id"] / (i + ".png") for i, _ in lst]; ims = [Image.open(f).convert("L") for f in files if f.exists()]
        if len(ims) < 6: continue
        ts = [t for (i, t), f in zip(lst, files) if f.exists()]
        pages.append((c.z(ims), c.z([x.rotate(180, expand=True, fillcolor=255) for x in ims]), [x.width / x.height for x in ims]))
        for im, t in zip(ims[:8], ts[:8]):
            k = kind(t); a = per.setdefault(k, [0, 0]); a[0] += (c.z([im])[0] < 0) + (c.z([im.rotate(180, expand=True, fillcolor=255)])[0] > 0); a[1] += 2
    print("SYNTH held-out-font LINES: " + "; ".join(f"{k} {100 * a[0] / a[1]:.1f}% of {a[1]}" for k, a in sorted(per.items())))
    for K in (6, 15): report(f"synthetic font-held-out pages ({len(pages)})", pages, K)
    # (4) real photos: strips from the detector (photo-audit/orient-test)
    R = H.parent / "photo-audit/orient-test"
    for name, truth in (("dev_up", "up"), ("up_val", "up"), ("down_nonval", "down"), ("down_val", "down")):
        d = R / name
        if not d.exists(): continue
        pages = []
        for p in sorted(d.iterdir()):
            fs = sorted(p.glob("*.png"))
            if len(fs) < 3: continue
            ims = [Image.open(f).convert("L") for f in fs]; z = c.z(ims); zt = c.z([x.rotate(180, expand=True, fillcolor=255) for x in ims]); w = [x.width / x.height for x in ims]
            pages.append((z, zt, w) if truth == "up" else (zt, z, w))      # for 'down' photos: zs_up := the strips turned (standing), zs_down := the strips as they are
        for K in (6, 15):
            print(f"  [{name}: {len(pages)} real {'upright' if truth == 'up' else 'upside-down'} photos; 'upright' columns = standing, 'turned' = the other way (artificial for upright photos)]") if K == 6 else None
            report(f"real {name}", pages, K, Ts=(0, 4, 8))


if __name__ == "__main__":
    if sys.argv[1] == "export": export(sys.argv[2], sys.argv[3])
    else: test(sys.argv[2])

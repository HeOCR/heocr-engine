"""Orientation classifier for line pieces: upright (0) or turned by 180 degrees (1). Tiny CNN, input 1x32xW (ink = 1 - gray/255, width up to 512, right padding allowed).
Labels are free: every crop is used as it is or turned by 180 degrees after augmentation. Data: real lines (Knesset, issuer, replay, captured, recovered hard lines), synth-gen phone crops,
and gen2 synthetic lines (Hebrew, Latin-only, digits-only, mixed, money, codes). Held out by page/capture: heldout.json (ids never trained on).
  python train_orient.py --pack in --out out --work work --ladder 1000000,2500000 --tag or1"""
import argparse, json, os, random, tarfile, time
from pathlib import Path
import numpy as np, torch, torch.nn as nn
from PIL import Image
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aug, aug2, gen2
H, MAXW = 32, 512


def to_tensor(img):
    w = max(8, min(MAXW, int(round(img.width * H / img.height))))
    a = np.asarray(img.convert("L").resize((w, H), Image.BILINEAR), dtype=np.float32)
    return torch.from_numpy(1.0 - a / 255.0)[None]


class Net2(nn.Module):
    """Keeps two rows (upper / lower half of the line) so vertical asymmetry is visible: conv stack to B,C,2,W/4, rows concatenated into channels, pooled over width."""
    def __init__(self, c=(16, 32, 48, 64), hid=64):
        super().__init__()
        def cb(i, o): return [nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True)]
        self.f = nn.Sequential(*cb(1, c[0]), nn.MaxPool2d(2, 2), *cb(c[0], c[1]), nn.MaxPool2d(2, 2), *cb(c[1], c[2]), nn.MaxPool2d(2, 2), *cb(c[2], c[3]), nn.MaxPool2d((2, 1), (2, 1)))   # 32->16->8->4->2
        self.head = nn.Sequential(nn.Linear(4 * c[3], hid), nn.ReLU(inplace=True), nn.Linear(hid, 2))

    def forward(self, x):
        f = self.f(x)                                                 # B,C,2,W/8
        r = torch.cat([f[:, :, 0], f[:, :, 1]], 1)                    # B,2C,W/8
        return self.head(torch.cat([r.mean(-1), r.amax(-1)], 1))


class Data(torch.utils.data.Dataset):
    def __init__(self, a, n, rows, gen, seed):
        self.a, self.n, self.rows, self.g, self.seed = a, n, rows, gen, seed

    def __len__(self): return self.n

    def __getitem__(self, i):
        rng = random.Random(f"{self.seed}:{i}:{random.random()}")
        for _ in range(20):
            if rng.random() < self.a.w_gen:
                r = self.g.sample(rng)
                if r is None or not r[1].strip(): continue
                img = r[0]
            else:
                row = self.rows[rng.randrange(len(self.rows))]
                if not row["text"].strip(): continue
                img = Image.open(Path(self.a.work) / "lines" / (row["id"] + ".png")).convert("L")
            img = aug.box_jitter(img, rng)
            if rng.random() < .35: img = aug2.small_text(img, rng)
            lvl = "heavy" if rng.random() < .4 else "light"
            img = aug2.degrade2(img, rng, lvl, None, 0.8) if rng.random() < .6 else aug.degrade(img, rng, lvl, None)
            y = 1 if rng.random() < .5 else 0
            if y: img = img.rotate(180, expand=True, fillcolor=int(np.asarray(img).max()))
            x = to_tensor(img)
            if rng.random() < .3:                                      # right padding as when lines of different widths share a batch
                pad = int(x.shape[-1] * rng.uniform(.05, .4)); x = torch.cat([x, torch.zeros(1, H, pad)], -1)
            return x, y
        return torch.zeros(1, H, 16), 0


def collate(b):
    w = max(x.shape[-1] for x, _ in b); xs = torch.zeros(len(b), 1, H, w)
    for k, (x, _) in enumerate(b): xs[k, :, :, :x.shape[-1]] = x
    return xs, torch.tensor([y for _, y in b])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", default="in"); ap.add_argument("--out", default="out"); ap.add_argument("--work", default="work")
    ap.add_argument("--ladder", default="1000000,2500000"); ap.add_argument("--batch", type=int, default=256); ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--workers", type=int, default=min(48, os.cpu_count() or 4)); ap.add_argument("--seed", type=int, default=20261203)
    ap.add_argument("--tag", default="or1"); ap.add_argument("--w-gen", type=float, default=0.35); ap.add_argument("--smoke", type=int, default=0)
    a = ap.parse_args(); pack, out, work = Path(a.pack), Path(a.out), Path(a.work); out.mkdir(exist_ok=True); work.mkdir(exist_ok=True)
    for name, dest in (("lines.tar", work / "lines"), ("fonts.tar", work / "fonts")):
        dest.mkdir(exist_ok=True)
        with tarfile.open(pack / name) as t:
            try: t.extractall(dest, filter="data")
            except TypeError: t.extractall(dest)
    held = set(json.loads((pack / "heldout.json").read_text())["ids"])
    labels = [json.loads(l) for l in open(pack / "labels.jsonl", encoding="utf-8")]
    rows = [r for r in labels if r["id"] not in held]
    pool = (pack / "pool.txt").read_text(encoding="utf-8").split("\n"); words = (pack / "words.txt").read_text().split()
    gen = gen2.LineGen2(work / "fonts", pack / "fonts.json", pool, words)
    kinds = {"hebrew": .15, "hebnum": .08, "latin": .18, "heblatin": .14, "short": .10, "codes": .08, "money": .06, "latinpos": .05, "bracket": .05, "quotes": .03, "row": .04, "form": .02, "cell": .02}
    gen.kinds = kinds
    print("rows", len(rows), "held out", len(held), "fonts", len(gen.fonts), flush=True)
    ladder = [int(x) for x in a.ladder.split(",")]; steps = -(-ladder[-1] // a.batch)
    dl = torch.utils.data.DataLoader(Data(a, steps * a.batch, rows, gen, a.seed), batch_size=a.batch, shuffle=False, num_workers=a.workers, collate_fn=collate, persistent_workers=True, prefetch_factor=4, drop_last=True)
    device = "cuda" if torch.cuda.is_available() and not a.smoke else "cpu"; torch.manual_seed(a.seed)
    model = Net2().to(device); print("params", sum(p.numel() for p in model.parameters()), "device", device, flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01); sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=steps, pct_start=0.05)
    seen = step = nxt = 0; run = acc = 0.0; nb = 0; t0 = time.time()
    for xs, ys in dl:
        xs, ys = xs.to(device), ys.to(device)
        lg = model(xs); loss = nn.functional.cross_entropy(lg, ys, label_smoothing=0.02)
        opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step()
        step += 1; seen += a.batch; run += loss.item(); acc += (lg.argmax(1) == ys).float().mean().item(); nb += 1
        if step % 200 == 0: print(f"step {step}/{steps} seen {seen} loss {run / nb:.4f} acc {acc / nb:.4f} t {time.time() - t0:.0f}s", flush=True); run = acc = 0.0; nb = 0
        if a.smoke and step >= a.smoke: break
        if nxt < len(ladder) and seen >= ladder[nxt]:
            cut = ladder[nxt]; nxt += 1; stem = f"orient-{a.tag}-s{cut:09d}"
            torch.save({"model": model.state_dict()}, out / (stem + ".pt")); m = {"cut": cut, "step": step, "tag": a.tag, "seconds": round(time.time() - t0), "params": sum(p.numel() for p in model.parameters())}
            print("CUT", json.dumps(m), flush=True); (out / (stem + ".training-metrics.json")).write_text(json.dumps(m, sort_keys=True) + "\n")
            lg = work / "trainer.log"
            if lg.is_file(): (out / (stem + ".trainer.log")).write_bytes(lg.read_bytes())
    if a.smoke: print("SMOKE done", flush=True)


if __name__ == "__main__":
    main()

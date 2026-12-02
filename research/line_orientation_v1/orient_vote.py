"""Up/down voter for a page's text lines (heocr-modern, run or2). vote(cuts) -> 1 (lines stand) | -1 (lines are on their heads, turn the page 180 degrees) | 0 (cannot tell).
cuts: PIL images of single straightened text lines (grayscale or RGB, upright reading direction horizontal, source resolution, ~15% margin at the ends and ~10% above/below).
Model: orient-v1.onnx (255 KB; input [B,1,32,W] float32 = 1 - gray/255, strip resized to 32 px high, width = round(aspect*32) capped at 512 (min 8); output [B,2] logits, class 1 = turned by 180 degrees).
Rule (fixed on held-out pages, not on real turned photos): take the K=6 widest lines, z = logit_turned - logit_up per line clipped to [-6, 6], S = sum.
turned (-1) if S > T=8 and at least 80% of the lines have z > 1; standing (+1) if S < -8 and at least 80% have z < -1; otherwise 0. Lines of digits/marks only are weak voters, so mixed pages abstain rather than guess."""
import numpy as np
from PIL import Image
K, T, FRAC, MARGIN, H, MAXW = 6, 8.0, 0.8, 1.0, 32, 512
_S = {}


def _session(path):
    if path not in _S:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 1; _S[path] = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])
    return _S[path]


def z_scores(cuts, model="orient-v1.onnx"):
    s = _session(model); X = []
    for im in cuts:
        w = max(8, min(MAXW, int(round(im.width * H / im.height))))
        X.append(1.0 - np.asarray(im.convert("L").resize((w, H), Image.BILINEAR), dtype=np.float32) / 255.0)
    out = [0.0] * len(X); order = sorted(range(len(X)), key=lambda i: X[i].shape[1]); k = 0
    while k < len(order):
        g = [order[k]]; k += 1
        while k < len(order) and len(g) < 32 and X[order[k]].shape[1] <= 1.15 * X[g[0]].shape[1]: g.append(order[k]); k += 1
        W = max(X[i].shape[1] for i in g); b = np.zeros((len(g), 1, H, W), dtype=np.float32)
        for r, i in enumerate(g): b[r, 0, :, :X[i].shape[1]] = X[i]
        lg, = s.run(None, {"image": b})
        for r, i in enumerate(g): out[i] = float(lg[r, 1] - lg[r, 0])
    return out


def vote(cuts, model="orient-v1.onnx"):
    if len(cuts) < 3: return 0
    widest = sorted(range(len(cuts)), key=lambda i: -cuts[i].width / max(1, cuts[i].height))[:K]
    z = np.array(z_scores([cuts[i] for i in widest], model)); S = float(np.clip(z, -6, 6).sum())
    if S > T and (z > MARGIN).mean() >= FRAC: return -1
    if S < -T and (z < -MARGIN).mean() >= FRAC: return 1
    return 0

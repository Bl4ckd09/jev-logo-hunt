#!/usr/bin/env python3
"""Is Jev's 0.8 really 80% on images? A reliability check on the logo hunt.

    TYPESAFE_API_KEY=... python3 calib.py            # 40 fresh walls, ~$0.35

Every hunt.find() run asks 40 tile Nouls ("is the logo in this tile?") and 6 close-up
Nouls. On synthetic walls we know where the logo is, so each Noul gets a true label:
1 when the tile or crop contains the logo's centre, else 0. We bin the probabilities
and compare each bin's mean p with how often the logo was really there.
"""

import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

import hunt
from eval_walls import LOGO_BOX

SEED = 11            # different walls from eval_walls.py
N_POS, N_NEG = 30, 10
TTA = (0, 180) if "--tta" in sys.argv else (0,)
OUT = Path("calib/tta") if TTA != (0,) else Path("calib")


def blob(img: Image.Image, seeds, thresh: int = 60) -> set:
    """Pixels of the pink shape(s) connected to the seed points (icons are separate blobs)."""
    px, W, H = img.load(), img.width, img.height
    todo = [s for s in seeds if px[s][0] > thresh]
    seen = set(todo)
    while todo:
        x, y = todo.pop()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in seen and px[nx, ny][0] > thresh:
                seen.add((nx, ny))
                todo.append((nx, ny))
    return seen


def place(blank: Image.Image, patch: Image.Image, x: int, y: int, angle: float, scale: float = 1.0):
    """Swap the icon nearest (x, y) for the logo with no visible seam: erase only that
    icon's own pixels, then paste only the logo's own pixels, centred on the same spot."""
    p = patch.resize((round(patch.width * scale), round(patch.height * scale)), Image.LANCZOS)
    p = p.rotate(angle, expand=True, resample=Image.BICUBIC)
    c = (p.width // 2, p.height // 2)
    core = [(i, j) for i in range(c[0] - 6, c[0] + 7) for j in range(c[1] - 6, c[1] + 7)]
    logo = blob(p, core)                                              # drop neighbour fragments in the crop
    mask = Image.new("L", p.size, 0)
    for pt in logo:
        mask.putpixel(pt, 255)
    cx, cy = icon_centre(blank, x, y)
    wall = blank.copy()
    old = blob(wall, [(round(cx) + dx, round(cy) + dy) for dx in range(-5, 6) for dy in range(-5, 6)], thresh=18)
    wpx = wall.load()
    for pt in old:                                                     # erase just the icon that was there
        wpx[pt] = (0, 0, 0)
    lx = sum(i for i, _ in logo) / len(logo)                          # logo's own centre inside the patch
    ly = sum(j for _, j in logo) / len(logo)
    wall.paste(p, (round(cx - lx), round(cy - ly)), mask)
    return wall, [cx, cy]


def icon_centre(img: Image.Image, x: int, y: int, win: int = 14):
    """Centroid of the pink pixels near (x, y): the middle of the icon already there."""
    px = img.load()
    pts = [(i, j) for i in range(x - win, x + win) for j in range(y - win, y + win)
           if 0 <= i < img.width and 0 <= j < img.height and px[i, j][0] > 120]
    if not pts:
        return x, y
    return sum(i for i, _ in pts) / len(pts), sum(j for _, j in pts) / len(pts)


def base_and_patch():
    base = Image.open("challenge.jpg").convert("RGB")
    patch = base.crop(LOGO_BOX)
    blank = base.copy()
    blank.paste((0, 0, 0), LOGO_BOX)
    return blank, patch


def walls(seed: int = SEED, n_pos: int = N_POS, n_neg: int = N_NEG):
    rng = random.Random(seed)
    blank, patch = base_and_patch()
    W, H = blank.size
    out = []
    for i in range(n_pos):
        angle = rng.choice([0, 90, 180, 270])
        x, y = rng.randint(60, W - 100), rng.randint(60, H - 100)
        img, truth = place(blank, patch, x, y, angle)
        out.append({"id": f"pos{i:02d}", "angle": angle, "truth": truth, "img": img})
    out += [{"id": f"neg{i:02d}", "angle": None, "truth": None, "img": blank} for i in range(n_neg)]
    return out


def inside(rect, pt) -> int:
    return int(pt is not None and rect[0] <= pt[0] < rect[2] and rect[1] <= pt[1] < rect[3])


def label_rows(trace, truth):
    screen = [(r["p"], inside(r["tile"], truth)) for r in trace["screen"]]
    verify = [(r["verify_p"], inside(r["crop"], truth)) for r in trace["verify"]]
    return screen, verify


def reliability(pairs, bins=10):
    rows, ece, n = [], 0.0, len(pairs)
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        sel = [(p, y) for p, y in pairs if lo <= p < hi or (b == bins - 1 and p == 1.0)]
        if not sel:
            rows.append((lo, hi, 0, None, None))
            continue
        mean_p = sum(p for p, _ in sel) / len(sel)
        rate = sum(y for _, y in sel) / len(sel)
        ece += len(sel) / n * abs(mean_p - rate)
        rows.append((lo, hi, len(sel), mean_p, rate))
    brier = sum((p - y) ** 2 for p, y in pairs) / n
    return rows, ece, brier


def chart(stages: dict, path: Path):
    S, M = 560, 60
    img = Image.new("RGB", (S + 2 * M, S + 2 * M), "white")
    d = ImageDraw.Draw(img)
    X = lambda v: M + v * S
    Y = lambda v: M + (1 - v) * S
    d.rectangle([M, M, M + S, M + S], outline="black")
    d.line([X(0), Y(0), X(1), Y(1)], fill=(170, 170, 170), width=2)       # perfect calibration
    for t in range(0, 11, 2):
        d.text((X(t / 10) - 8, Y(0) + 8), f"{t / 10:.1f}", fill="black")
        d.text((M - 35, Y(t / 10) - 6), f"{t / 10:.1f}", fill="black")
    colors = {"tile Noul": (230, 30, 120), "close-up Noul": (20, 120, 220)}
    for i, (name, rows) in enumerate(stages.items()):
        pts = [(X(mp), Y(rate), cnt) for _, _, cnt, mp, rate in rows if cnt]
        for (x1, y1, _), (x2, y2, _) in zip(pts, pts[1:]):
            d.line([x1, y1, x2, y2], fill=colors[name], width=3)
        for x, y, cnt in pts:
            r = 3 + min(9, cnt ** 0.5)
            d.ellipse([x - r, y - r, x + r, y + r], fill=colors[name])
        d.text((M + 10, M + 10 + 16 * i), name, fill=colors[name])
    d.text((M + S / 2 - 80, M + S + 30), "Jev's probability (binned)", fill="black")
    d.text((10, M - 30), "how often the logo was really there", fill="black")
    img.save(path)


def main():
    key = os.environ.get("TYPESAFE_API_KEY") or sys.exit("TYPESAFE_API_KEY is not set")
    ref = {"ref-logo": {"type": "image", "format": "png", "data_base64": hunt.b64(hunt.reference("favicon.png"))}}
    ws = walls()
    OUT.mkdir(parents=True, exist_ok=True)

    def run(w):
        t = hunt.find(w["img"], ref, key, log=lambda *_: None, tta=TTA)
        s, v = label_rows(t, w["truth"])
        return {"id": w["id"], "angle": w["angle"], "screen": s, "verify": v, "cost": t["cost_usd"]}

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(run, ws))
    json.dump(results, open(OUT / "results.json", "w"))
    stages = {"tile Noul": [x for r in results for x in r["screen"]],
              "close-up Noul": [x for r in results for x in r["verify"]]}
    lines = ["# Is Jev's 0.8 really 80%?", "",
             f"{N_POS} walls with the logo (rotated 0/90/180/270), {N_NEG} without. Each Noul is labelled 1 when its "
             "tile or crop holds the logo's centre.", ""]
    rel = {}
    for name, pairs in stages.items():
        rows, ece, brier = reliability(pairs)
        rel[name] = rows
        base = sum(y for _, y in pairs) / len(pairs)
        lines += [f"## {name}: {len(pairs)} answers, base rate {base:.3f}, ECE {ece:.3f}, Brier {brier:.3f}", "",
                  "| p bin | n | mean p | logo really there |", "|---|---|---|---|"]
        lines += [f"| {lo:.1f}-{hi:.1f} | {n} | {mp:.2f} | {rate:.2f} |" if n else f"| {lo:.1f}-{hi:.1f} | 0 | | |"
                  for lo, hi, n, mp, rate in rows]
        lines.append("")
    cost = sum(r["cost"] for r in results)
    lines.append(f"Cost ${cost:.3f} for {len(results)} walls.")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    chart(rel, OUT / "reliability.png")
    print("\n".join(lines))


def self_test():
    rows, ece, brier = reliability([(0.9, 1), (0.9, 1), (0.1, 0), (0.1, 0)])
    assert ece < 1e-9 + 0.1 and abs(brier - 0.01) < 1e-9
    assert inside((0, 0, 10, 10), [5, 5]) == 1 and inside((0, 0, 10, 10), [15, 5]) == 0 and inside((0, 0, 1, 1), None) == 0
    ws = walls()
    assert len(ws) == N_POS + N_NEG and ws[0]["img"].size == ws[-1]["img"].size
    chart({"tile Noul": rows, "close-up Noul": rows}, Path("/tmp/_calib_selftest.png") if os.access("/tmp", os.W_OK) else Path("_t.png"))
    print("self-test ok")


if __name__ == "__main__":
    self_test() if "--self-test" in sys.argv else main()

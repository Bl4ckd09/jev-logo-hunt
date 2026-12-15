#!/usr/bin/env python3
"""Synthetic-wall eval for hunt.find: does it find the logo where we put it, and stay quiet when it is gone?

    TYPESAFE_API_KEY=... python3 eval_walls.py            # 20 positive + 5 negative walls, ~$0.15

Each wall starts from challenge.jpg with the real logo blacked out. Positive walls paste
the original logo patch back at a random known spot (upright, 90 deg or 180 deg). Negative
walls keep the hole. A hit is a best box whose centre lands within HIT_PX of the truth.
"""

import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

import hunt

LOGO_BOX = (1172, 598, 1202, 634)   # the real logo in challenge.jpg (found box + 4 px)
HIT_PX = 20
SEED = 7
OUT = Path("eval")


def make_walls(base: Image.Image, n_pos: int = 20, n_neg: int = 5):
    rng = random.Random(SEED)
    patch = base.crop(LOGO_BOX)
    blank = base.copy()
    blank.paste((0, 0, 0), LOGO_BOX)                       # remove the real logo
    W, H = base.size
    walls = []
    for i in range(n_pos):
        angle = 0 if i < n_pos // 2 else (90 if i < 3 * n_pos // 4 else 180)
        p = patch.rotate(angle, expand=True)
        while True:                                        # keep away from the edge and the old spot
            x, y = rng.randint(40, W - 40 - p.width), rng.randint(40, H - 40 - p.height)
            if abs(x - LOGO_BOX[0]) > 120 or abs(y - LOGO_BOX[1]) > 120:
                break
        from calib import place                            # seamless swap of an existing icon (lazy: avoids an import cycle)
        wall, truth = place(blank, patch, x + p.width // 2, y + p.height // 2, angle)
        walls.append({"id": f"pos{i:02d}", "angle": angle, "truth": truth, "img": wall})
    for i in range(n_neg):
        walls.append({"id": f"neg{i:02d}", "angle": None, "truth": None, "img": blank})
    return walls


TTA = (0, 180) if "--tta" in sys.argv else (0,)


def run_one(wall, ref, key):
    trace = hunt.find(wall["img"], ref, key, log=lambda *_: None, tta=TTA)
    l, t, r, b = trace["best"]["box"]
    cx, cy = (l + r) / 2, (t + b) / 2
    dist = None if wall["truth"] is None else ((cx - wall["truth"][0]) ** 2 + (cy - wall["truth"][1]) ** 2) ** 0.5
    return {"id": wall["id"], "angle": wall["angle"], "truth": wall["truth"], "pred": [round(cx), round(cy)],
            "dist": None if dist is None else round(dist, 1), "verify_p": trace["best"]["verify_p"],
            "screen_p": trace["best"]["p"], "cost_usd": trace["cost_usd"], "seconds": trace["seconds"]}


def summarize(rows):
    pos = [r for r in rows if r["truth"] is not None]
    neg = [r for r in rows if r["truth"] is None]
    lines = ["# Synthetic-wall eval", "",
             f"{len(pos)} walls with the logo at a random known spot, {len(neg)} walls with it removed. "
             f"Hit = predicted centre within {HIT_PX} px.", "",
             "| verify threshold | hit rate (logo present) | false alarm (logo removed) |", "|---|---|---|"]
    for th in (0.0, 0.5, 0.6, 0.7, 0.8):
        hits = sum(1 for r in pos if r["dist"] <= HIT_PX and r["verify_p"] >= th)
        fa = sum(1 for r in neg if r["verify_p"] >= th)
        lines.append(f"| {th:.1f} | {hits}/{len(pos)} | {fa}/{len(neg)} |")
    lines += ["", "| angle | located (any p) |", "|---|---|"]
    for angle in (0, 90, 180):
        sub = [r for r in pos if r["angle"] == angle]
        lines.append(f"| {angle} | {sum(1 for r in sub if r['dist'] <= HIT_PX)}/{len(sub)} |")
    cost = sum(r["cost_usd"] for r in rows)
    lines += ["", f"Total cost ${cost:.3f}, mean {sum(r['seconds'] for r in rows) / len(rows):.1f} s per wall.", ""]
    return "\n".join(lines)


def main():
    key = os.environ.get("TYPESAFE_API_KEY") or sys.exit("TYPESAFE_API_KEY is not set")
    base = Image.open("challenge.jpg").convert("RGB")
    ref = {"ref-logo": {"type": "image", "format": "png", "data_base64": hunt.b64(hunt.reference("favicon.png"))}}
    walls = make_walls(base)
    OUT.mkdir(exist_ok=True)
    walls[0]["img"].save(OUT / "sample-pos00.png")
    with ThreadPoolExecutor(3) as pool:                    # 3 walls x 8 tile requests at a time
        rows = list(pool.map(lambda w: run_one(w, ref, key), walls))
    for r in rows:
        print(r["id"], r["angle"], "dist", r["dist"], "verify", round(r["verify_p"], 2))
    tag = "-tta" if TTA != (0,) else ""
    json.dump(rows, open(OUT / f"results{tag}.json", "w"), indent=1)
    summary = summarize(rows)
    (OUT / f"summary{tag}.md").write_text(summary)
    print(summary)


def self_test():
    base = Image.open("challenge.jpg").convert("RGB")
    walls = make_walls(base, n_pos=4, n_neg=1)
    assert len(walls) == 5 and walls[-1]["truth"] is None
    w = walls[0]
    x, y = w["truth"]
    px = w["img"].getpixel((int(x), int(y)))
    assert w["img"].size == base.size
    assert walls[-1]["img"].crop(LOGO_BOX).getextrema() == ((0, 0), (0, 0), (0, 0)), "real logo not erased"
    rows = [{"truth": [0, 0], "dist": 5, "verify_p": 0.9, "angle": 0, "cost_usd": 0, "seconds": 1},
            {"truth": None, "dist": None, "verify_p": 0.65, "angle": None, "cost_usd": 0, "seconds": 1}]
    s = summarize(rows)
    assert "| 0.6 | 1/1 | 1/1 |" in s and "| 0.7 | 1/1 | 0/1 |" in s
    print("self-test ok", px)


if __name__ == "__main__":
    self_test() if "--self-test" in sys.argv else main()

#!/usr/bin/env python3
"""Jev vs Jev: hide the logo until Jev can't find it, then publish the wall as a challenge.

    TYPESAFE_API_KEY=... python3 camo.py            # up to 25 tries, ~$0.25

Each try puts the real logo at a random spot, angle (0-359) and scale (0.8-1.0), then runs
the full hunt.find() search. A try "beats Jev" when Jev's pick is more than 20 px from the
logo or its close-up p is under 0.7 (Jev would say "not here"). A beaten wall must beat
Jev 3 runs out of 3 before it counts.

Outputs camo/wall.png (the challenge, unmarked), camo/jev-pick.png (where Jev looked),
camo/answer.json (kept private until reveal) and camo/commitment.txt: the SHA-256 of the
answer, so the location is fixed now and can be checked later.
"""

import hashlib
import json
import os
import random
import secrets
import sys
from pathlib import Path

from PIL import ImageDraw

import hunt
from calib import base_and_patch, place

HIT_PX, ABSTAIN_P, TRIES, CONFIRM = 20, 0.7, 25, 3
OUT = Path("camo")


def beaten(trace, truth) -> tuple[bool, float, list]:
    l, t, r, b = trace["best"]["box"]
    cx, cy = (l + r) / 2, (t + b) / 2
    dist = ((cx - truth[0]) ** 2 + (cy - truth[1]) ** 2) ** 0.5
    return dist > HIT_PX or trace["best"]["verify_p"] < ABSTAIN_P, dist, [round(cx), round(cy)]


def main():
    key = os.environ.get("TYPESAFE_API_KEY") or sys.exit("TYPESAFE_API_KEY is not set")
    ref = {"ref-logo": {"type": "image", "format": "png", "data_base64": hunt.b64(hunt.reference("favicon.png"))}}
    blank, patch = base_and_patch()
    W, H = blank.size
    rng = random.Random(int.from_bytes(secrets.token_bytes(4), "big"))
    OUT.mkdir(exist_ok=True)
    log, spent = [], 0.0
    for i in range(TRIES):
        x, y = rng.randint(60, W - 110), rng.randint(60, H - 110)
        angle, scale = rng.randint(0, 359), round(rng.uniform(0.8, 1.0), 2)
        wall, truth = place(blank, patch, x, y, angle, scale)
        runs = []
        for _ in range(CONFIRM):
            tr = hunt.find(wall, ref, key, log=lambda *_: None)
            spent += tr["cost_usd"]
            ok, dist, pick = beaten(tr, truth)
            runs.append({"beaten": ok, "dist": round(dist, 1), "pick": pick, "p": tr["best"]["verify_p"]})
            if not ok:
                break                                       # Jev found it: try another hiding spot
        log.append({"try": i, "angle": angle, "scale": scale, "runs": runs})
        print(f"try {i}: angle {angle} scale {scale} -> " + ", ".join(
            f"{'BEATEN' if r['beaten'] else 'found'} d={r['dist']} p={r['p']:.2f}" for r in runs))
        if len(runs) == CONFIRM and all(r["beaten"] for r in runs):
            wall.save(OUT / "wall.png")
            marked = wall.copy()
            d = ImageDraw.Draw(marked)
            for r in runs:
                px, py = r["pick"]
                d.ellipse([px - 22, py - 22, px + 22, py + 22], outline=(0, 255, 120), width=4)
            marked.save(OUT / "jev-pick.png")
            answer = {"x": round(truth[0]), "y": round(truth[1]), "angle": angle, "scale": scale,
                      "salt": secrets.token_hex(16)}
            blob = json.dumps(answer, sort_keys=True)
            (OUT / "answer.json").write_text(blob + "\n")
            digest = hashlib.sha256(blob.encode()).hexdigest()
            (OUT / "commitment.txt").write_text(digest + "\n")
            print(f"Jev beaten 3/3 after {i + 1} tries, ${spent:.3f}. commitment sha256 {digest}")
            break
    else:
        print(f"Jev found the logo in every try ({TRIES}), ${spent:.3f}")
    json.dump({"tries": log, "cost_usd": spent}, open(OUT / "search-log.json", "w"), indent=1)


if __name__ == "__main__":
    main()

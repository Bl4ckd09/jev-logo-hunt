#!/usr/bin/env python3
"""Find the TypeSafe logo in a crowded image with Jev: tile -> screen -> box -> verify.

    TYPESAFE_API_KEY=... python3 hunt.py challenge.jpg favicon.png

1. Screen: cut the image into overlapping tiles. One request per tile asks a Noul
   ("is this logo in the tile?", with the logo itself as a picture in the question)
   and a Box ("where is it?") together, so the Box is free when the Noul says yes.
2. Verify: crop each top tile's Box (with margin), upscale it, and ask the Noul again
   on that close-up. The crop that still looks like the logo wins.
3. Draw the winning box on the image and save found.png plus trace.json.
"""

import base64
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageChops, ImageDraw, ImageOps

ENDPOINT = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-latest"
PRICE_PER_MTOK = 0.042
TILE = 280          # tile side in source pixels (icons are ~25 px)
STRIDE = 210        # 25% overlap so no icon is cut in every tile
UPSCALE = 3         # small icons read better when enlarged
TOP_K = 6           # tiles that go to the verify step
MARGIN = 0.6        # verify crop margin, as a fraction of the box size


def b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def reference(logo_path: str) -> Image.Image:
    """The favicon is dark strokes on a pink disc. The puzzle draws icons as pink
    shapes on black, so also offer the strokes recoloured pink-on-black."""
    rgba = Image.open(logo_path).convert("RGBA").resize((300, 300))
    logo = Image.new("RGB", rgba.size, (0, 0, 0))
    logo.paste(rgba, mask=rgba)                                      # transparent corners -> black
    gray = ImageOps.grayscale(logo)
    dark = gray.point(lambda v: 255 if v < 80 else 0)               # dark strokes -> mask
    inside = rgba.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    strokes = ImageChops.multiply(dark, inside)                      # ignore the transparent corners
    styled = Image.new("RGB", logo.size, (0, 0, 0))
    styled.paste((255, 20, 140), mask=strokes)
    # Original + pink outline at 0/90/180/270 deg: icons in the wall may be rotated.
    panels = [logo] + [styled.rotate(a) for a in (0, 90, 180, 270)]
    sheet = Image.new("RGB", (len(panels) * 310 - 10, 300), (0, 0, 0))   # 1540 px, under the 1568 limit
    for i, panel in enumerate(panels):
        sheet.paste(panel, (i * 310, 0))
    return sheet


def ask(state: dict, questions: dict, assets: dict, key: str) -> dict:
    body = json.dumps({"model": MODEL, "state": state, "assets": assets,
                       "questions": questions}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "TypeSafe-Danger-Zone-Images": "true"})
    last = None
    for _ in range(2):  # one retry
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return json.loads(res.read())
        except urllib.error.HTTPError as err:
            last = f"HTTP {err.code}: {err.read()[:200]!r}"
        except Exception as err:  # noqa: BLE001
            last = type(err).__name__
    raise RuntimeError(last)


def questions(with_box: bool) -> dict:
    q = {"has_logo": {
        "type": "noul",
        "instructions": "Does `view` contain the logo shown in this reference picture: ref-logo ? "
                        "The reference shows one mark five times: in original colours, then as pink "
                        "outlines on black like the icons in `view`, turned 0, 90, 180 and 270 degrees. "
                        "Match the shape (two interlocking hexagon outlines forming an S) at any "
                        "of those rotations, not the colour.",
        "criteria": {"true": "One icon in `view` has the same interlocking-hexagon S outline, "
                             "upright or rotated.",
                     "false": "Every icon in `view` is a different shape (rings, blobs, flowers, "
                              "other hexagons)."}}}
    if with_box:
        q["where"] = {"type": "box",
                      "instructions": "the single icon in `view` that best matches the logo in ref-logo, at any rotation"}
    return q


def tiles(w: int, h: int):
    xs = list(range(0, max(1, w - TILE), STRIDE)) + [w - TILE]
    ys = list(range(0, max(1, h - TILE), STRIDE)) + [h - TILE]
    return [(x, y, x + TILE, y + TILE) for y in sorted(set(ys)) for x in sorted(set(xs))]


def unrotate(bx: dict, angle: int) -> dict:
    """Map a Box found on a view turned `angle` degrees (PIL, counter-clockwise) back to the
    unturned view. All edges are fractions of the view size."""
    l, t, r, b = bx["left"], bx["top"], bx["right"], bx["bottom"]
    return {0: {"left": l, "top": t, "right": r, "bottom": b},
            90: {"left": 1 - b, "top": l, "right": 1 - t, "bottom": r},
            180: {"left": 1 - r, "top": 1 - b, "right": 1 - l, "bottom": 1 - t},
            270: {"left": t, "top": 1 - r, "right": b, "bottom": 1 - l}}[angle % 360]


def find(img: Image.Image, ref: dict, key: str, log=print, tta=(0,)) -> dict:
    """Screen tiles, verify the top ones, return the trace with the best box under 'best'.

    tta: also ask about each view turned by these angles and keep the highest answer, so a
    logo that is upside down in the wall is upright in one of the views."""
    W, H = img.size
    trace = {"image": [W, H], "tile": TILE, "stride": STRIDE, "screen": [], "verify": []}
    tokens = 0
    t0 = time.time()

    # 1. Screen every tile: Noul + Box in one request.
    def screen(rect):
        base = img.crop(rect).resize((TILE * UPSCALE, TILE * UPSCALE), Image.LANCZOS)
        best_row, spent = None, 0
        for angle in tta:
            view = base.rotate(angle)
            assets = {**ref, "tile-view": {"type": "image", "format": "png", "data_base64": b64(view)}}
            r = ask({"view": "tile-view"}, questions(True), assets, key)
            spent += r["usage"]["input_tokens"]
            a = r["answers"]
            bx = unrotate(a["where"]["box"], angle)
            tw, th = rect[2] - rect[0], rect[3] - rect[1]
            full = [rect[0] + bx["left"] * tw, rect[1] + bx["top"] * th,
                    rect[0] + bx["right"] * tw, rect[1] + bx["bottom"] * th]
            row = {"tile": rect, "p": a["has_logo"]["noul"], "box": [round(v, 1) for v in full],
                   "box_conf": a["where"].get("confidence"), "angle": angle}
            if best_row is None or row["p"] > best_row["p"]:
                best_row = row
        return {**best_row, "tokens": spent}

    with ThreadPoolExecutor(8) as pool:
        for row in pool.map(screen, tiles(W, H)):
            trace["screen"].append(row)
            tokens += row["tokens"]
    ranked = sorted(trace["screen"], key=lambda r: r["p"], reverse=True)
    log(f"screened {len(ranked)} tiles; top p = " + ", ".join(f"{r['p']:.2f}" for r in ranked[:TOP_K]))

    # 2. Verify: close-up crop around each top tile's box, Noul only.
    def verify(row):
        l, t, r_, b = row["box"]
        mw, mh = (r_ - l) * MARGIN, (b - t) * MARGIN
        half = max(r_ - l + 2 * mw, b - t + 2 * mh) / 2       # square crop: API needs both sides >= 280
        cx, cy = (l + r_) / 2, (t + b) / 2
        rect = (max(0, int(cx - half)), max(0, int(cy - half)), min(W, int(cx + half)), min(H, int(cy + half)))
        base = img.crop(rect).resize((336, 336), Image.LANCZOS)
        ps, spent = [], 0
        for angle in tta:
            assets = {**ref, "tile-view": {"type": "image", "format": "png", "data_base64": b64(base.rotate(angle))}}
            r = ask({"view": "tile-view"}, questions(False), assets, key)
            spent += r["usage"]["input_tokens"]
            ps.append(r["answers"]["has_logo"]["noul"])
        return {**row, "crop": rect, "verify_p": max(ps), "verify_tokens": spent}

    with ThreadPoolExecutor(TOP_K) as pool:
        for row in pool.map(verify, ranked[:TOP_K]):
            trace["verify"].append(row)
            tokens += row["verify_tokens"]
    best = max(trace["verify"], key=lambda r: (r["verify_p"], r["p"]))
    trace.update(best=best, input_tokens=tokens, cost_usd=tokens / 1e6 * PRICE_PER_MTOK,
                 seconds=round(time.time() - t0, 1))
    return trace


def main(image_path: str, logo_path: str) -> None:
    key = os.environ.get("TYPESAFE_API_KEY") or sys.exit("TYPESAFE_API_KEY is not set")
    img = Image.open(image_path).convert("RGB")
    ref = {"ref-logo": {"type": "image", "format": "png", "data_base64": b64(reference(logo_path))}}
    trace = find(img, ref, key, tta=(0, 180) if "--tta" in sys.argv else (0,))
    best = trace["best"]

    # 3. Draw and report.
    out = img.copy()
    d = ImageDraw.Draw(out)
    for row in trace["verify"]:
        d.rectangle(row["box"], outline=(90, 90, 90), width=2)
    l, t, r_, b = best["box"]
    d.rectangle([l - 6, t - 6, r_ + 6, b + 6], outline=(0, 255, 120), width=5)
    out.save("found.png")
    img.crop(best["crop"]).resize((300, 300), Image.LANCZOS).save("found-zoom.png")
    json.dump(trace, open("trace.json", "w"), indent=1)
    cx, cy = (l + r_) / 2, (b + t) / 2
    print(f"logo at ({cx:.0f}, {cy:.0f}) px  screen p={best['p']:.2f} verify p={best['verify_p']:.2f}")
    print(f"{trace['input_tokens']} input tokens, ${trace['cost_usd']:.4f}, {trace['seconds']} s -> found.png, found-zoom.png, trace.json")

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(*(args[:2] if len(args) >= 2 else ("challenge.jpg", "favicon.png")))

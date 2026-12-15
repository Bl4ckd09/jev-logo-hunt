# jev-logo-hunt

Find the TypeSafe logo in a wall of ~1,500 pink icons using only Jev, then test how far that holds up.

![found](found-zoom.png)

## Findings

1. **Jev finds the logo on the challenge image** at (1187, 615) in about 6 s for under 1 cent, and two runs agree.
2. **Jev's image yes/no answers rank well, but the scale is shifted.** Over 1,840 labelled answers, everything Jev scored below 0.7 held the logo 0 to 6% of the time. Everything scored 0.7 to 0.8 held it 70% of the time, and 0.8 and up held it every time.
3. **An 8-step correction fixes the scale on new data.** Fitted on 40 walls and tested on 20 others, it cut the tile calibration error from 0.437 to 0.010. The same map also corrects the two-view `--tta` scores (0.491 to 0.017).
4. **My first eval was inflated by my own editing artifact.** I pasted test logos inside a small black square. On walls without that square, upright hits fell from 9-10 out of 10 to 6 out of 10.
5. **Upside-down logos were the blind spot, and asking twice fixes it.** Plain search found 0 of 5 logos turned 180 degrees. Asking about every tile as-is and turned 180 degrees found 5 of 5, for twice the calls.

## Challenge: a wall Jev cannot solve

`camo/wall.png` is the original challenge with the real logo removed and put back somewhere else, turned and resized, in place of an existing icon. The plain search picked a wrong icon 3 times out of 3 (`camo/jev-pick.png` circles its picks). The two-view search (`--tta`) then put its box on the logo once in 3 runs, but at p 0.69, just under the 0.7 line, so it still did not claim a find.

The answer is fixed in advance:

```
sha256 7a081ac6bf240a547f0e455d23bf3ccb4afd10b4363b3ff05707d456d6376035
```

When I post `answer.json`, check it with `printf %s "$(cat answer.json)" | shasum -a 256`.

## How the search works

```bash
pip install pillow
TYPESAFE_API_KEY=... python3 hunt.py challenge.jpg favicon.png          # one view, $0.008
TYPESAFE_API_KEY=... python3 hunt.py challenge.jpg favicon.png --tta    # as-is + turned 180 degrees
# logo at (1187, 615) px  screen p=0.74 verify p=0.72
# 396732 input tokens, $0.0167, 14.1 s
```

The icons are about 25 px wide, so one Box on the whole image is a long shot. The script narrows the search in two passes:

1. **Screen:** cut the image into 40 overlapping 280 px tiles and enlarge each 3x. Each tile gets one request with a Noul ("does this tile contain the logo?", with the logo as a picture inside the question) and a Box ("where is it?").
2. **Verify:** crop a close-up around the Box of the 6 best tiles and ask the Noul again. The highest close-up wins and goes into `found.png`. Every score is in `trace.json`.

The reference picture shows the logo in its real colours and as pink outlines at 0, 90, 180 and 270 degrees. With `--tta`, each tile and close-up is also asked turned 180 degrees, the higher answer wins, and its Box is mapped back (`unrotate`).

## Eval: 25 synthetic walls

`eval_walls.py` removes the real logo and puts it back at a known spot on 20 walls (10 upright, 5 at 90 degrees, 5 at 180 degrees) and leaves it out of 5. A hit means the predicted centre is within 20 px of the logo. The seed is fixed, so every version saw the same spots.

| | v1: upright ref, square seam | v2: rotated refs, square seam | v3: rotated refs, clean swap | v4: v3 + `--tta` |
|---|---|---|---|---|
| upright found | 10/10 | 9/10 | 6/10 | 8/10 |
| 90 degrees found | 4/5 | 4/5 | 5/5 | 5/5 |
| 180 degrees found | 0/5 | 1/5 | 0/5 | 5/5 |
| hits / false alarms at p >= 0.7 | 13/20 / 0/5 | 14/20 / 1/5 | 11/20 / 0/5 | 18/20 / 1/5 |
| cost per wall | $0.0057 | $0.0083 | $0.0083 | $0.017 |

In v1 and v2 each test logo sat inside a black square that cut into its neighbours. v3 swaps out exactly one existing icon (`calib.place`), so nothing marks the spot. The drop from v2 to v3 is how much the square was giving away.

## Calibration: is Jev's 0.8 really 80%?

`calib.py` runs the search on 40 new clean walls (30 with the logo at 0/90/180/270 degrees, 10 without). Every Noul gets a true label: 1 when its tile or crop holds the logo's centre.

![reliability](calib/reliability.png)

| Jev's p | tile answers | logo there | close-up answers | logo there |
|---|---|---|---|---|
| 0.1-0.5 | 889 | 0.3% | 108 | 3% |
| 0.5-0.6 | 413 | 2% | 33 | 6% |
| 0.6-0.7 | 249 | 6% | 53 | 6% |
| 0.7-0.8 | 43 | 70% | 37 | 70% |
| 0.8-0.9 | 6 | 100% | 9 | 100% |

The curve is a step, not a diagonal. As a ranking it is useful: a tile holding the logo outscores an empty tile 94% of the time (AUC 0.94). As a probability it is off by a wide margin below 0.7 (ECE 0.44 for tiles, 0.33 for close-ups). This is one task with small icons, on a feature TypeSafe labels "dreamer-ready", so it says nothing about Jev on text.

### The fix

`recal.py` learns a map from Jev's p to the real rate on those 40 walls, then scores it on 20 walls it never saw (seed 23, 15 with the logo, 5 without). Isotonic regression gives 8 steps for tiles, for example p up to 0.48 maps to 0% and p from 0.71 to 0.84 maps to 100%. Logistic scaling needs only 2 numbers.

| holdout, 20 new walls | answers | ECE raw | ECE isotonic | ECE logistic | Brier raw | Brier isotonic |
|---|---|---|---|---|---|---|
| tile Noul | 800 | 0.437 | 0.010 | 0.014 | 0.226 | 0.024 |
| close-up Noul | 120 | 0.327 | 0.054 | 0.077 | 0.217 | 0.094 |

The map is in `calib/recal.json`. It belongs to this task and this model version, so refit it before using it elsewhere.

### With `--tta`

`calib.py --tta` repeats the check on 40 walls with every tile and close-up asked twice (as-is and turned 180 degrees, higher answer kept). `recal.py --tta-analysis` then scores both fixes without new API calls.

| `--tta` scores | answers | AUC | ECE raw | ECE with the one-view map | ECE with a TTA map (2-fold CV) |
|---|---|---|---|---|---|
| tile Noul | 1,600 | 0.99 | 0.491 | 0.017 | 0.005 |
| close-up Noul | 240 | | 0.369 | 0.026 | 0.056 |

Asking twice ranks better (tile AUC 0.94 to 0.99), and the raw scale drifts further. The one-view map still corrects it, so one map serves both modes. Cost $0.67.

## Files

| file | what it does | cost |
|---|---|---|
| `hunt.py` | the search, `find()` reusable, `--tta` for two views | $0.008, or $0.017 with `--tta` |
| `eval_walls.py` | 25-wall eval, `--tta`, `--self-test` without API calls | $0.21, or $0.42 with `--tta` |
| `calib.py` | reliability check on 40 walls, `--self-test` | $0.33 |
| `camo.py` | hide the logo until Jev misses 3 runs in a row | $0.03 to $0.25 |
| `recal.py` | fit the p correction, `--fit-only` without API calls, `--self-test` | $0.17 for the holdout |

Older results are kept: `eval/summary-v1-upright-ref.md`, `eval/summary-v2-rotated-ref-boxseam.md`, `calib/v1-boxseam/`, `camo/v1-boxseam/`.

Notes: Jev rejects images with a side under 280 px, and images and Box need the `TypeSafe-Danger-Zone-Images: true` header. Standard library HTTP plus Pillow, no SDK.

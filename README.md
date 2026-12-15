# jev-logo-hunt

Find the TypeSafe logo in a wall of ~1,500 pink icons using only Jev, then test how far that holds up.

![found](found-zoom.png)

## Findings

1. **Jev finds the logo on the challenge image** at (1187, 615) in about 6 s for under 1 cent, and two runs agree.
2. **Jev's image yes/no answers rank well, but the scale is shifted.** Over 1,840 labelled answers, everything Jev scored below 0.7 held the logo 0 to 6% of the time. Everything scored 0.7 to 0.8 held it 70% of the time, and 0.8 and up held it every time.
3. **An 8-step correction beats a constant guess on new data.** Fitted on 40 walls and tested on 20 others, it cut the tile Brier score from 0.035 for always guessing the base rate to 0.024 (-32%), and the close-up score from 0.144 to 0.094 (-35%). Raw Jev tile scores do worse than that constant guess (0.226). On 10 unseen `--tta` walls (seed 31) the same map took tiles from 0.036 to 0.008 (15 of 400 with the logo) and close-ups from 0.170 to 0.054 (13 of 60). Positives are few in both checks, and every wall comes from the same base image.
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

The yardstick is a constant guess: always answer the base rate (3.6% for tiles, 17.5% for close-ups). That guess already gets a calibration error (ECE) of about 0, so a low ECE alone does not show the map helps. The Brier score (mean squared error of the probability, lower is better) does.

| holdout, 20 new walls (seed 23) | answers | logo there | Brier constant guess | Brier raw Jev | Brier with map | map vs constant |
|---|---|---|---|---|---|---|
| tile Noul | 800 | 29 | 0.035 | 0.226 | 0.024 | -32% |
| close-up Noul | 120 | 21 | 0.144 | 0.217 | 0.094 | -35% |

- **Raw Jev tile scores are worse than the constant guess** (Brier 0.226 vs 0.035). They rank well but cannot be read as probabilities.
- **The map beats the constant guess by about a third** on both stages.
- **The gain rests on few points.** Only 29 of 800 tiles and 21 of 120 close-ups hold the logo. The top tile step (p 0.71 to 0.84 maps to 100%) was fitted on 29 answers and catches 11 holdout tiles, 9 of them with the logo.
- **Every wall comes from one base image**, the challenge with the logo moved, so this says nothing yet about other images.

The constant uses the holdout's own base rate. Using the fit walls' rate (3.75% and 17.9%) gives the same Brier to three decimals. For reference, ECE on the holdout is 0.437 raw and 0.010 with the map for tiles (0.014 logistic), and 0.327 raw and 0.054 with the map for close-ups (0.077 logistic).

The map is in `calib/recal.json`. It belongs to this task and this model version, so refit it before using it elsewhere.

### With `--tta`

`calib.py --tta` repeats the check with every tile and close-up asked twice (as-is and turned 180 degrees, higher answer kept). It uses the same 40 seed-11 walls the map was fitted on, so the table below is **in-sample**. `recal.py --tta-analysis` scores it without new API calls.

| `--tta` scores, seed 11 (in-sample) | answers | logo there | AUC | Brier constant guess | Brier raw | Brier one-view map | ECE raw | ECE one-view map | ECE TTA map (2-fold CV) |
|---|---|---|---|---|---|---|---|---|---|
| tile Noul | 1,600 | 60 | 0.99 | 0.036 | 0.269 | 0.009 | 0.491 | 0.017 | 0.005 |
| close-up Noul | 240 | 58 | | 0.183 | 0.221 | 0.045 | 0.369 | 0.026 | 0.056 |

Asking twice ranks better (tile AUC 0.94 to 0.99), and the raw scale drifts further. The one-view map moves it the right way on these walls, but on its own that is not a test on new walls. Cost $0.67.

`recal.py --tta-holdout` runs that test on 10 walls the map never saw (seed 31, 8 with the logo, 2 without). All 10 finished, for $0.17.

| `--tta` scores, seed 31 (unseen walls) | answers | logo there | Brier constant guess | Brier raw | Brier one-view map | map vs constant |
|---|---|---|---|---|---|---|
| tile Noul | 400 | 15 | 0.036 | 0.269 | 0.008 | -78% |
| close-up Noul | 60 | 13 | 0.170 | 0.228 | 0.054 | -68% |

On new walls the one-view map still beats the constant guess, by more than on the one-view holdout, and raw `--tta` scores are again far worse than the constant. It is still only 15 tiles and 13 close-ups with the logo, all from the same base image. Results are in `calib/tta/holdout-seed31.json` and `calib/tta/holdout.md`.

## Files

| file | what it does | cost |
|---|---|---|
| `hunt.py` | the search, `find()` reusable, `--tta` for two views | $0.008, or $0.017 with `--tta` |
| `eval_walls.py` | 25-wall eval, `--tta`, `--self-test` without API calls | $0.21, or $0.42 with `--tta` |
| `calib.py` | reliability check on 40 walls, `--self-test` | $0.33 |
| `camo.py` | hide the logo until Jev misses 3 runs in a row | $0.03 to $0.25 |
| `recal.py` | fit the p correction, `--fit-only` without API calls, `--tta-holdout` for 10 unseen `--tta` walls, `--self-test` | $0.17 for the holdout, about $0.17 for `--tta-holdout` |

Older results are kept: `eval/summary-v1-upright-ref.md`, `eval/summary-v2-rotated-ref-boxseam.md`, `calib/v1-boxseam/`, `camo/v1-boxseam/`.

Notes: Jev rejects images with a side under 280 px, and images and Box need the `TypeSafe-Danger-Zone-Images: true` header. Standard library HTTP plus Pillow, no SDK.

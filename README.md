# jev-logo-hunt

Find the TypeSafe logo in a wall of ~1,500 pink icons using only Jev, then test how far that holds up.

![found](found-zoom.png)

## Findings

1. **Jev finds the logo on the challenge image** at (1187, 615) in about 6 s for under 1 cent, and two runs agree.
2. **Jev's image yes/no answers rank well, but the scale is shifted.** Over 1,840 labelled answers, everything Jev scored below 0.7 held the logo 0 to 6% of the time. Everything scored 0.7 to 0.8 held it 70% of the time, and 0.8 and up held it every time. Read 0.7 as the line, not 0.5.
3. **My first eval was inflated by my own editing artifact.** I pasted test logos inside a small black square. On walls without that square, upright hits fell from 9-10 out of 10 to 6 out of 10.
4. **A logo turned 180 degrees is almost never found** (0 of 5 on clean walls), and a hide-and-search loop beat Jev on its first clean try.

## Challenge: a wall Jev cannot solve

`camo/wall.png` is the original challenge with the real logo removed and put back somewhere else, turned and resized, in place of an existing icon. Jev searched it 3 times and picked a wrong icon every time (`camo/jev-pick.png` circles its picks).

The answer is fixed in advance:

```
sha256 7a081ac6bf240a547f0e455d23bf3ccb4afd10b4363b3ff05707d456d6376035
```

When I post `answer.json`, check it with `printf %s "$(cat answer.json)" | shasum -a 256`.

## How the search works

```bash
pip install pillow
TYPESAFE_API_KEY=... python3 hunt.py challenge.jpg favicon.png
# logo at (1187, 615) px  screen p=0.76 verify p=0.76
# 198366 input tokens, $0.0083, 5.6 s
```

The icons are about 25 px wide, so one Box on the whole image is a long shot. The script narrows the search in two passes:

1. **Screen:** cut the image into 40 overlapping 280 px tiles and enlarge each 3x. Each tile gets one request with a Noul ("does this tile contain the logo?", with the logo as a picture inside the question) and a Box ("where is it?").
2. **Verify:** crop a close-up around the Box of the 6 best tiles and ask the Noul again. The highest close-up wins and goes into `found.png`. Every score is in `trace.json`.

The reference picture shows the logo in its real colours and as pink outlines at 0, 90, 180 and 270 degrees.

## Eval: 25 synthetic walls

`eval_walls.py` removes the real logo and puts it back at a known spot on 20 walls (10 upright, 5 at 90 degrees, 5 at 180 degrees) and leaves it out of 5. A hit means the predicted centre is within 20 px of the logo. The seed is fixed, so every version saw the same spots.

| | v1: upright ref, square seam | v2: rotated refs, square seam | v3: rotated refs, clean swap |
|---|---|---|---|
| upright found | 10/10 | 9/10 | 6/10 |
| 90 degrees found | 4/5 | 4/5 | 5/5 |
| 180 degrees found | 0/5 | 1/5 | 0/5 |
| hits / false alarms at p >= 0.7 | 13/20 / 0/5 | 14/20 / 1/5 | 11/20 / 0/5 |
| cost per wall | $0.0057 | $0.0083 | $0.0083 |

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

## Files

| file | what it does | cost |
|---|---|---|
| `hunt.py` | the search, `find()` reusable | $0.008 per image |
| `eval_walls.py` | 25-wall eval, `--self-test` without API calls | $0.21 |
| `calib.py` | reliability check on 40 walls, `--self-test` | $0.33 |
| `camo.py` | hide the logo until Jev misses 3 runs in a row | $0.03 to $0.25 |

Older results are kept: `eval/summary-v1-upright-ref.md`, `eval/summary-v2-rotated-ref-boxseam.md`, `calib/v1-boxseam/`, `camo/v1-boxseam/`.

Notes: Jev rejects images with a side under 280 px, and images and Box need the `TypeSafe-Danger-Zone-Images: true` header. Standard library HTTP plus Pillow, no SDK.

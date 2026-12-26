# jev-logo-hunt

Find one logo among about 1,500 pink icons with [TypeSafe](https://github.com/typesafe-ai)'s Jev model, then measure how far that holds up.

![The wall of icons with the logo boxed in green and enlarged](found-card.jpg)

## What I found

1. Jev finds the logo at (1187, 615) in about 6 seconds for under 1 cent.
2. My first test was flawed. I had pasted each test logo inside a small black square, which gave its position away. With the square gone, upright logos found fell from 9 or 10 out of 10 to 6 out of 10.
3. Upside-down logos were a blind spot. The plain search found 0 of 5. Asking about each tile twice, once turned 180 degrees, found 5 of 5 for twice the cost.
4. Jev's scores rank well but are not probabilities. Below 0.7 the logo was there 0 to 6% of the time. From 0.7 to 0.8 it was there 70% of the time. A small correction fitted on 40 walls cut the error by about a third against a constant guess on 20 new walls.

## Results on 25 test walls

20 walls hide the logo at a known spot and 5 have no logo. A hit is within 20 px.

| | With the giveaway square | Square removed | Square removed, asked twice |
|---|---|---|---|
| Upright | 9/10 | 6/10 | 8/10 |
| Turned 90 degrees | 4/5 | 5/5 | 5/5 |
| Turned 180 degrees | 1/5 | 0/5 | 5/5 |
| Cost per wall | $0.0083 | $0.0083 | $0.017 |

At a score of 0.7 or more, asking twice claimed 18 of 20 logos and raised 1 false alarm on the 5 empty walls.

**Limits:** every wall is made from one image, and few test tiles hold the logo. These numbers say nothing yet about other images. All tables, the calibration charts and a wall Jev could not solve are in [RESULTS.md](RESULTS.md).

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

## Licence

The code is under the [MIT licence](LICENSE). The challenge image, the TypeSafe logo and the pictures made from them belong to their owners and are not covered.

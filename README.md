# jev-logo-hunt

Finds the TypeSafe logo hidden among ~1,500 pink icons, using only Jev (TypeSafe's System One model) to look.

![found](found-zoom.png)

```bash
pip install pillow
TYPESAFE_API_KEY=... python3 hunt.py challenge.jpg favicon.png
# logo at (1187, 615) px  screen p=0.76 verify p=0.76
# 198366 input tokens, $0.0083, 5.6 s
```

## How it works

The icons are about 25 px wide, so asking for one Box on the whole image is a long shot. The script narrows the search in two passes instead:

1. **Screen:** Cut the image into 40 overlapping 280 px tiles and enlarge each 3x. Each tile gets one request with two questions: a Noul ("does this tile contain the logo?", with the logo itself as a picture inside the question) and a Box ("where is it?"). Both answers come back from the same request, so the Box needs no extra call.
2. **Verify:** Take the 6 tiles with the highest Noul, crop a close-up around each tile's Box, and ask the Noul again on the close-up. On the close-up the logo scored 0.83, and the next best icon scored 0.67.
3. **Draw:** The best verified box goes into `found.png`. Every score is written to `trace.json`.

The reference picture shows the logo five times: once in its real colours, then recoloured as pink lines on black to match the puzzle, turned 0, 90, 180 and 270 degrees. The question asks Jev to match the shape at any of those rotations, not the colour.

## Results on the challenge image

The first two runs used an upright-only reference (commit `08af66e`).

| run | screen p | verify p | runner-up verify p | cost | time |
|---|---|---|---|---|---|
| 1 | 0.76 | 0.83 | 0.67 | $0.0057 | 6.5 s |
| 2 | 0.75 | 0.78 | 0.68 | $0.0057 | 7.5 s |

Both runs landed on the same icon. The screen pass alone already ranks it first. The verify pass widens the gap.

## Does it work beyond this one image?

One correct answer could be luck, so `eval_walls.py` builds 25 test walls from the challenge image. It blacks out the real logo, then pastes it back at a random known spot on 20 walls (10 upright, 5 turned 90 degrees, 5 turned 180 degrees) and leaves it out of 5 walls. A hit means the predicted centre is within 20 px of where the logo went. The seed is fixed, so both versions saw the same walls.

| | v1: upright reference | v2: rotated references |
|---|---|---|
| upright found | 10/10 | 9/10 (one miss at 21 px) |
| 90 degrees found | 4/5 | 4/5 |
| 180 degrees found | 0/5 | 1/5 |
| hits / false alarms at verify p >= 0.7 | 13/20 / 0/5 | 14/20 / 1/5 |
| highest verify p with no logo present | 0.69 | 0.70 |
| cost per wall | $0.0057 | $0.0083 |
| eval cost (25 walls) | $0.14 | $0.21 |

What this shows:

- Upright logos were found on 19 of 20 runs across both versions, and a 0.7 threshold let v1 say "not here" on all 5 walls without the logo.
- A logo turned 180 degrees is mostly missed. Adding rotated views to the reference moved that from 0/5 to 1/5 and cost 45% more per run. A better reference alone does not fix it at this icon size.
- The margin is thin. On the real challenge the logo scores 0.76 to 0.83, and the best no-logo wall scores 0.69 to 0.70. Five negative walls is a small sample, so treat 0.7 as a starting point.

Raw rows are in `eval/results.json` (v2) and `eval/results-v1-upright-ref.json` (v1).

## Notes

- Jev rejects any image with a side under 280 px, so the reference is 1540 x 300 and the verify crops are padded to squares.
- `python3 eval_walls.py --self-test` checks the wall builder and the scoring with no API calls.
- Images and Box need the `TypeSafe-Danger-Zone-Images: true` header.
- 46 requests, run 8 at a time. Standard library HTTP plus Pillow, no SDK.

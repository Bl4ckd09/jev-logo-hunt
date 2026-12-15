# jev-logo-hunt

Finds the TypeSafe logo hidden among ~1,500 pink icons, using only Jev (TypeSafe's System One model) to look.

![found](found-zoom.png)

```bash
pip install pillow
TYPESAFE_API_KEY=... python3 hunt.py challenge.jpg favicon.png
# logo at (1187, 616) px  screen p=0.76 verify p=0.83
# 136282 input tokens, $0.0057, 6.5 s
```

## How it works

The icons are about 25 px wide, so asking for one Box on the whole image is a long shot. The script narrows the search in two passes instead:

1. **Screen:** Cut the image into 40 overlapping 280 px tiles and enlarge each 3x. Each tile gets one request with two questions: a Noul ("does this tile contain the logo?", with the logo itself as a picture inside the question) and a Box ("where is it?"). Both answers come back from the same request, so the Box needs no extra call.
2. **Verify:** Take the 6 tiles with the highest Noul, crop a close-up around each tile's Box, and ask the Noul again on the close-up. On the close-up the logo scored 0.83, and the next best icon scored 0.67.
3. **Draw:** The best verified box goes into `found.png`. Every score is written to `trace.json`.

The reference picture shows the logo twice: in its real colours, and recoloured as pink lines on black to match the puzzle. The question asks Jev to match the shape, not the colour.

## Results (two runs)

| run | screen p | verify p | runner-up verify p | cost | time |
|---|---|---|---|---|---|
| 1 | 0.76 | 0.83 | 0.67 | $0.0057 | 6.5 s |
| 2 | 0.75 | 0.78 | 0.68 | $0.0057 | 7.5 s |

Both runs landed on the same icon. The screen pass alone already ranks it first. The verify pass widens the gap.

## Notes

- Jev rejects any image with a side under 280 px, so the reference is 620 x 300 and the verify crops are padded to squares.
- Images and Box need the `TypeSafe-Danger-Zone-Images: true` header.
- 46 requests, run 8 at a time. Standard library HTTP plus Pillow, no SDK.

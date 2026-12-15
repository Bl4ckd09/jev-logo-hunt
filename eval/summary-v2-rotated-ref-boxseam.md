# Synthetic-wall eval

20 walls with the logo at a random known spot, 5 walls with it removed. Hit = predicted centre within 20 px.

| verify threshold | hit rate (logo present) | false alarm (logo removed) |
|---|---|---|
| 0.0 | 14/20 | 5/5 |
| 0.5 | 14/20 | 5/5 |
| 0.6 | 14/20 | 5/5 |
| 0.7 | 14/20 | 1/5 |
| 0.8 | 8/20 | 0/5 |

| angle | located (any p) |
|---|---|
| 0 | 9/10 |
| 90 | 4/5 |
| 180 | 1/5 |

Total cost $0.208, mean 16.5 s per wall.

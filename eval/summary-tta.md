# Synthetic-wall eval

20 walls with the logo at a random known spot, 5 walls with it removed. Hit = predicted centre within 20 px.

| verify threshold | hit rate (logo present) | false alarm (logo removed) |
|---|---|---|
| 0.0 | 18/20 | 5/5 |
| 0.5 | 18/20 | 5/5 |
| 0.6 | 18/20 | 5/5 |
| 0.7 | 18/20 | 1/5 |
| 0.8 | 6/20 | 0/5 |

| angle | located (any p) |
|---|---|
| 0 | 8/10 |
| 90 | 5/5 |
| 180 | 5/5 |

Total cost $0.417, mean 25.0 s per wall.

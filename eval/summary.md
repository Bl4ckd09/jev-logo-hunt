# Synthetic-wall eval

20 walls with the logo at a random known spot, 5 walls with it removed. Hit = predicted centre within 20 px.

| verify threshold | hit rate (logo present) | false alarm (logo removed) |
|---|---|---|
| 0.0 | 11/20 | 5/5 |
| 0.5 | 11/20 | 5/5 |
| 0.6 | 11/20 | 5/5 |
| 0.7 | 11/20 | 0/5 |
| 0.8 | 4/20 | 0/5 |

| angle | located (any p) |
|---|---|
| 0 | 6/10 |
| 90 | 5/5 |
| 180 | 0/5 |

Total cost $0.208, mean 23.8 s per wall.

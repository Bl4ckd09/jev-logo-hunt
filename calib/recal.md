# Recalibrating Jev's image scale

Fitted on the 40 walls in calib/results.json. 
- tile: logistic a, b = [27.096, -19.533]. Isotonic steps (upper p, rate): [[0.48, 0.0], [0.56, 0.01], [0.63, 0.034], [0.65, 0.081], [0.67, 0.115], [0.7, 0.122], [0.71, 0.375], [0.84, 1.0]]
- close-up: logistic a, b = [17.552, -12.594]. Isotonic steps (upper p, rate): [[0.38, 0.0], [0.66, 0.052], [0.71, 0.2], [0.72, 0.4], [0.79, 0.846], [0.86, 1.0]]

Fit set (in-sample):

```
{
 "tile": {
  "n": 1600,
  "base_rate": 0.037,
  "raw": {
   "ece": 0.437,
   "brier": 0.2258
  },
  "isotonic": {
   "ece": 0.002,
   "brier": 0.0173
  },
  "logistic": {
   "ece": 0.016,
   "brier": 0.0198
  }
 },
 "close-up": {
  "n": 240,
  "base_rate": 0.179,
  "raw": {
   "ece": 0.332,
   "brier": 0.2089
  },
  "isotonic": {
   "ece": 0.007,
   "brier": 0.0552
  },
  "logistic": {
   "ece": 0.071,
   "brier": 0.0681
  }
 }
}
```

Holdout: 15 new walls with the logo, 5 without, seed 23. Cost $0.167.

| stage | answers | base rate | ECE raw | ECE isotonic | ECE logistic | Brier raw | Brier isotonic | Brier logistic |
|---|---|---|---|---|---|---|---|---|
| tile | 800 | 0.036 | 0.437 | 0.01 | 0.014 | 0.2261 | 0.0239 | 0.0234 |
| close-up | 120 | 0.175 | 0.327 | 0.054 | 0.077 | 0.2171 | 0.0942 | 0.0929 |

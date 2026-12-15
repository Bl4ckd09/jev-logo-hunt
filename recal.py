#!/usr/bin/env python3
"""Fix Jev's shifted image scale: learn p -> real rate on the 40 calibration walls,
then check the fix on 20 walls it has never seen.

    python3 recal.py --fit-only      # fit on calib/results.json, no API calls
    TYPESAFE_API_KEY=... python3 recal.py    # also run 20 new walls (~$0.17) and score the fix

Two fixes are compared against raw Jev:
- isotonic: a step function that only goes up, fitted with pool-adjacent-violators
- logistic: Platt scaling, sigmoid(a * p + b), fitted with Newton steps
Both are tiny and need nothing but the standard library.
"""

import json
import math
import os
import sys
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import calib
import hunt

OUT = Path("calib")
HOLDOUT_SEED, HOLDOUT_POS, HOLDOUT_NEG = 23, 15, 5


def fit_isotonic(pairs):
    """Pool adjacent violators. Returns (upper p of each block, rate of each block)."""
    blocks = []                                    # [sum_y, n, max_p]
    for p, y in sorted(pairs):
        blocks.append([y, 1, p])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] >= blocks[-1][0] / blocks[-1][1]:
            y2, n2, p2 = blocks.pop()
            blocks[-1][0] += y2
            blocks[-1][1] += n2
            blocks[-1][2] = p2
    return [b[2] for b in blocks], [b[0] / b[1] for b in blocks]


def apply_isotonic(model, p):
    edges, rates = model                           # first block whose top p reaches p
    return rates[min(bisect_left(edges, p), len(rates) - 1)]


def fit_logistic(pairs, steps=50):
    a, b = 1.0, 0.0
    for _ in range(steps):                         # Newton's method on log loss
        ga = gb = haa = hab = hbb = 0.0
        for p, y in pairs:
            q = 1 / (1 + math.exp(-(a * p + b)))
            w = q * (1 - q)
            ga += (q - y) * p
            gb += q - y
            haa += w * p * p
            hab += w * p
            hbb += w
        det = haa * hbb - hab * hab + 1e-12
        a -= (hbb * ga - hab * gb) / det
        b -= (haa * gb - hab * ga) / det
    return a, b


def apply_logistic(model, p):
    a, b = model
    return 1 / (1 + math.exp(-(a * p + b)))


def scores(pairs):
    rows, ece, brier = calib.reliability(pairs)
    return {"ece": round(ece, 3), "brier": round(brier, 4)}


def fit(train):
    return {stage: {"isotonic": fit_isotonic(pairs), "logistic": fit_logistic(pairs)}
            for stage, pairs in train.items()}


def load(path):
    r = json.load(open(path))
    return {"tile": [tuple(x) for w in r for x in w["screen"]],
            "close-up": [tuple(x) for w in r for x in w["verify"]]}


def evaluate(models, test):
    out = {}
    for stage, pairs in test.items():
        m = models[stage]
        out[stage] = {
            "n": len(pairs), "base_rate": round(sum(y for _, y in pairs) / len(pairs), 3),
            "raw": scores(pairs),
            "isotonic": scores([(apply_isotonic(m["isotonic"], p), y) for p, y in pairs]),
            "logistic": scores([(apply_logistic(m["logistic"], p), y) for p, y in pairs]),
        }
    return out


def holdout(key):
    ref = {"ref-logo": {"type": "image", "format": "png", "data_base64": hunt.b64(hunt.reference("favicon.png"))}}
    ws = calib.walls(HOLDOUT_SEED, HOLDOUT_POS, HOLDOUT_NEG)

    def run(w):
        t = hunt.find(w["img"], ref, key, log=lambda *_: None)
        s, v = calib.label_rows(t, w["truth"])
        return {"id": w["id"], "angle": w["angle"], "screen": s, "verify": v, "cost": t["cost_usd"]}

    with ThreadPoolExecutor(3) as pool:
        res = list(pool.map(run, ws))
    json.dump(res, open(OUT / "holdout-results.json", "w"))
    return res


def main():
    train = load(OUT / "results.json")
    models = fit(train)
    table = {stage: {"isotonic_steps": [[round(e, 3), round(r, 3)] for e, r in zip(*m["isotonic"])],
                     "logistic_a_b": [round(v, 3) for v in m["logistic"]]} for stage, m in models.items()}
    json.dump(table, open(OUT / "recal.json", "w"), indent=1)
    lines = ["# Recalibrating Jev's image scale", "",
             "Fitted on the 40 walls in calib/results.json. "]
    for stage, t in table.items():
        lines.append(f"- {stage}: logistic a, b = {t['logistic_a_b']}. Isotonic steps (upper p, rate): {t['isotonic_steps']}")
    lines += ["", "Fit set (in-sample):", "", "```", json.dumps(evaluate(models, train), indent=1), "```"]
    if "--fit-only" not in sys.argv:
        key = os.environ.get("TYPESAFE_API_KEY") or sys.exit("TYPESAFE_API_KEY is not set")
        res = holdout(key)
        test = {"tile": [tuple(x) for w in res for x in w["screen"]],
                "close-up": [tuple(x) for w in res for x in w["verify"]]}
        ev = evaluate(models, test)
        lines += ["", f"Holdout: {HOLDOUT_POS} new walls with the logo, {HOLDOUT_NEG} without, seed {HOLDOUT_SEED}. "
                  f"Cost ${sum(r['cost'] for r in res):.3f}.", "",
                  "| stage | answers | base rate | ECE raw | ECE isotonic | ECE logistic | Brier raw | Brier isotonic | Brier logistic |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for stage, e in ev.items():
            lines.append(f"| {stage} | {e['n']} | {e['base_rate']} | {e['raw']['ece']} | {e['isotonic']['ece']} | "
                         f"{e['logistic']['ece']} | {e['raw']['brier']} | {e['isotonic']['brier']} | {e['logistic']['brier']} |")
        rel = {"tile Noul": calib.reliability([(apply_isotonic(models['tile']['isotonic'], p), y) for p, y in test['tile']])[0],
               "close-up Noul": calib.reliability([(apply_isotonic(models['close-up']['isotonic'], p), y) for p, y in test['close-up']])[0]}
        calib.chart(rel, OUT / "reliability-recal-holdout.png")
    (OUT / "recal.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def self_test():
    iso = fit_isotonic([(0.1, 0), (0.2, 0), (0.6, 0), (0.65, 1), (0.7, 1), (0.8, 1)])
    assert apply_isotonic(iso, 0.05) == 0 and apply_isotonic(iso, 0.9) == 1
    assert all(a <= b for a, b in zip(iso[1], iso[1][1:])), "isotonic must not go down"
    lg = fit_logistic([(0.2, 0)] * 50 + [(0.8, 1)] * 50)
    assert apply_logistic(lg, 0.8) > 0.9 and apply_logistic(lg, 0.2) < 0.1
    print("self-test ok")


def tta_analysis():
    """Does the one-view fix carry over to --tta scores, and how good is a TTA-specific fix?
    No API calls: reads calib/results.json (one view) and calib/tta/results.json (two views)."""
    one = fit(load(OUT / "results.json"))
    raw = json.load(open(OUT / "tta" / "results.json"))
    halves = [raw[0::2], raw[1::2]]                       # 2-fold split by wall
    lines = ["# Calibrating --tta scores", "",
             f"{len(raw)} walls, each tile and close-up asked as-is and turned 180 degrees (higher answer kept).", "",
             "| stage | answers | ECE raw | ECE with one-view map | ECE with TTA map (2-fold CV) | Brier raw | Brier TTA map (CV) |",
             "|---|---|---|---|---|---|---|"]
    for stage, key in (("tile", "screen"), ("close-up", "verify")):
        pairs = [tuple(x) for w in raw for x in w[key]]
        moved = [(apply_isotonic(one[stage]["isotonic"], p), y) for p, y in pairs]
        cv = []
        for k in (0, 1):
            train = [tuple(x) for w in halves[1 - k] for x in w[key]]
            test = [tuple(x) for w in halves[k] for x in w[key]]
            m = fit_isotonic(train)
            cv += [(apply_isotonic(m, p), y) for p, y in test]
        r, m1, c = scores(pairs), scores(moved), scores(cv)
        lines.append(f"| {stage} | {len(pairs)} | {r['ece']} | {m1['ece']} | {c['ece']} | {r['brier']} | {c['brier']} |")
    full = {st: fit_isotonic([tuple(x) for w in raw for x in w[k]]) for st, k in (("tile", "screen"), ("close-up", "verify"))}
    json.dump({st: [[round(e, 3), round(v, 3)] for e, v in zip(*m)] for st, m in full.items()},
              open(OUT / "tta" / "recal-tta.json", "w"), indent=1)
    (OUT / "tta" / "recal.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def brier_table(pairs, model):
    base = sum(y for _, y in pairs) / len(pairs)
    raw, const = calib.reliability(pairs), calib.reliability([(base, y) for _, y in pairs])
    mapped = calib.reliability([(apply_isotonic(model, p), y) for p, y in pairs])
    return {"n": len(pairs), "positives": sum(y for _, y in pairs), "brier_raw": round(raw[2], 4),
            "brier_constant": round(const[2], 4), "brier_map": round(mapped[2], 4),
            "ece_raw": round(raw[1], 3), "ece_map": round(mapped[1], 3)}


def tta_holdout(seed=31, n_pos=8, n_neg=2):
    """--tta on walls the map never saw. Scored with Brier against a constant base-rate guess,
    because a constant guess also gets ECE 0."""
    key = os.environ.get("TYPESAFE_API_KEY") or sys.exit("TYPESAFE_API_KEY is not set")
    one = fit(load(OUT / "results.json"))
    ref = {"ref-logo": {"type": "image", "format": "png", "data_base64": hunt.b64(hunt.reference("favicon.png"))}}
    res = []
    for w in calib.walls(seed, n_pos, n_neg):          # one wall at a time: stop cleanly if credit runs out
        try:
            t = hunt.find(w["img"], ref, key, log=lambda *_: None, tta=(0, 180))
        except Exception as err:                        # noqa: BLE001
            print(f"{w['id']}: stopped ({str(err)[:80]})")
            break
        s_, v_ = calib.label_rows(t, w["truth"])
        res.append({"id": w["id"], "screen": s_, "verify": v_, "cost": t["cost_usd"]})
        json.dump(res, open(OUT / "tta" / f"holdout-seed{seed}.json", "w"))   # keep partial results
        print(w["id"], "done", f"${t['cost_usd']:.4f}")
    json.dump(res, open(OUT / "tta" / f"holdout-seed{seed}.json", "w"))
    if not res:
        sys.exit("no walls finished")
    lines = [f"# --tta holdout: {len(res)} of {n_pos + n_neg} unseen walls finished (seed {seed}), one-view map applied", "",
             "| stage | answers | positives | Brier raw | Brier constant guess | Brier map | ECE raw | ECE map |",
             "|---|---|---|---|---|---|---|---|"]
    for st, k in (("tile", "screen"), ("close-up", "verify")):
        b = brier_table([tuple(x) for w in res for x in w[k]], one[st]["isotonic"])
        lines.append(f"| {st} | {b['n']} | {b['positives']} | {b['brier_raw']} | {b['brier_constant']} | {b['brier_map']} | {b['ece_raw']} | {b['ece_map']} |")
    lines.append(f"\nCost ${sum(r['cost'] for r in res):.3f}.")
    (OUT / "tta" / "holdout.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif "--tta-holdout" in sys.argv:
        tta_holdout()
    elif "--tta-analysis" in sys.argv:
        tta_analysis()
    else:
        main()

"""Not in the protocol, added after seeing air and power: how much of the disagreement is luck?

Split the test weeks into two random halves, 500 times. Compare the warning ranking of one half with the warning ranking
of the other half (the same yardstick twice), and the error ranking of one half with the warning ranking of the other.
If the first pair disagrees about as often as the second, the disagreement is mostly noise.
"""

import itertools
import json
import sys

import numpy as np
from evaluate import measures
from settings import MODELS, RESULTS, SEED, WORK

A, B = np.array(list(itertools.combinations(range(len(MODELS)), 2))).T


def compare(first, second, close):
    p = np.sign(first[:, A] - first[:, B]) * np.sign(second[:, A] - second[:, B])
    d = (p < 0) + 0.5 * (p == 0)
    return [d.mean(), d[close].mean(), (first.argmax(1) != second.argmax(1)).mean()]


for domain in sys.argv[1:]:
    w, rng, rows = np.load(WORK / f"{domain}_weekly.npz")["main"], np.random.default_rng(SEED), []
    rmse = measures(w.sum(2))["rmse"]
    close = np.maximum(rmse[:, A], rmse[:, B]) <= 1.10 * np.minimum(rmse[:, A], rmse[:, B])
    for _ in range(500):
        half = rng.permutation(w.shape[2])
        one, two = (measures(w[:, :, k].sum(2)) for k in np.array_split(half, 2))
        ok = np.isfinite(one["exposure_covered"]).all(1) & np.isfinite(two["exposure_covered"]).all(1)
        x, y, e = one["exposure_covered"][ok], two["exposure_covered"][ok], -one["rmse"][ok]
        rows.append([compare(x, y, close[ok]), compare(e, y, close[ok]), compare(e, -two["rmse"][ok], close[ok])])
    m = np.array(rows).mean(0)
    out = {k: dict(zip(["pair_disagreement", "close_pair_disagreement", "different_winner"], map(float, v)))
           for k, v in zip(["warnings_vs_warnings", "error_vs_warnings", "error_vs_error"], m)}
    (RESULTS / f"{domain}_noise.json").write_text(json.dumps(out, indent=1) + "\n")
    print(domain, json.dumps({k: {a: round(b, 3) for a, b in v.items()} for k, v in out.items()}, indent=1))

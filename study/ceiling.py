"""Sanity check: how does a perfect forecast score at each budget? Writes results/<domain>_ceiling.csv."""

import sys

import numpy as np
import pandas as pd
from settings import LIMIT_Q, RESULTS, SPLITS, WORK, H

from warnworth.compare import ahead
from warnworth.core import Rules, issue, risk, score, trigger_for_budget

for domain in sys.argv[1:]:
    y = pd.read_csv(WORK / f"{domain}.csv.gz", index_col=0, parse_dates=True)
    t0, t1, t2, t3 = (pd.Timestamp(s) for s in SPLITS[domain])
    limit = y[(y.index >= t0) & (y.index < t1)].quantile(LIMIT_Q)
    known = pd.read_csv(RESULTS / f"{domain}_scores.csv")
    rules, rows = Rules(), []
    for s in known["site"].unique():
        v = y[s][(y.index >= t2) & (y.index < t3)].to_numpy()
        r = risk(np.nan_to_num(ahead(v, H), nan=0.0), limit[s])
        for b in (5, 10, 20, 40):
            t = trigger_for_budget(r, np.isfinite(v).sum(), b, rules)
            x = score(v, limit[s], issue(r, t, rules.silence), rules)
            rows.append({"site": s, "budget": b, "exposure_covered": x.exposure_covered, "event_recall": x.event_recall,
                         "mean_lead_h": x.mean_lead, "burden": x.burden})
    d = pd.DataFrame(rows)
    d.round(5).to_csv(RESULTS / f"{domain}_ceiling.csv", index=False)
    print(domain, d.groupby("budget").mean(numeric_only=True).round(3).to_string(), sep="\n")
    k = known[known["mode"] == "equal"]
    for c, b in (("budget_5", 5), ("main", 10), ("budget_20", 20)):
        print(b, "best model per site:", round(k[k.config == c].groupby("site")["exposure_covered"].max().mean(), 3))

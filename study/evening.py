"""Score the running-hour demo on all air sites (results/evening.csv, .json) and write the bundled example data."""

import numpy as np
import pandas as pd
from settings import DRAWS, LIMIT_Q, MODELS, RESULTS, ROOT, SEED, SPLITS, WORK, H, held_out

from warnworth.evening import HOURS, replay

y = pd.read_csv(WORK / "air.csv.gz", index_col=0, parse_dates=True)
t0, t1, t2, t3 = (pd.Timestamp(s) for s in SPLITS["air"])
npz = np.load(WORK / "air_forecasts.npz")
out = y.index[y.index >= t1]
limit = y[(y.index >= t0) & (y.index < t1)].quantile(LIMIT_Q)
at = np.flatnonzero((out >= t2) & (out.hour == 15))
parts = []
for i, s in enumerate(y.columns):
    v = y[s][out].to_numpy()
    for m in MODELS:
        f = npz[m][i][at][:, [h - 16 for h in HOURS]] * limit[s]  # issued 15:00, so 17:00 is horizon 2, column 1
        d = pd.DataFrame(f.round(1), columns=[f"f{h}" for h in HOURS])
        for h in HOURS:
            d[f"m{h}"] = v[at + h - 15]
        d.insert(0, "site", s), d.insert(1, "date", out[at].strftime("%Y-%m-%d")), d.insert(2, "model", m)
        parts.append(d)
all_evenings = pd.concat(parts, ignore_index=True)
e = replay(all_evenings)

rng, rows = np.random.default_rng(SEED), []
dates = np.sort(e["date"].unique())
week = pd.Series(np.arange(len(dates)) // 7, dates)
C = rng.multinomial(week.max() + 1, np.ones(week.max() + 1) / (week.max() + 1), size=DRAWS)
for m, g in e.groupby("model"):
    row = {"model": m, "evenings": len(g), "hour_most_picked": int(g["hour"].mode()[0])}
    for k in ("picked", "fixed_17", "fixed_18", "average_hour", "best"):
        row[k] = g[k].mean()
    for hour in (17, 18):
        gain = (g[f"fixed_{hour}"] - g["picked"]).groupby(g["date"].map(week)).agg(["sum", "count"])
        gain = gain.reindex(range(week.max() + 1)).fillna(0)
        b = (C @ gain["sum"].to_numpy()) / (C @ gain["count"].to_numpy())
        row[f"saved_vs_{hour}"] = row[f"fixed_{hour}"] - row["picked"]
        row[f"saved_vs_{hour}_lo"], row[f"saved_vs_{hour}_hi"] = np.percentile(b, [2.5, 97.5])
    rows.append(row)
t = pd.DataFrame(rows).sort_values("picked")
t.round(3).to_csv(RESULTS / "evening.csv", index=False)
print(t.round(2).to_string())

site = held_out(y.columns)[-1]
i, data = list(y.columns).index(site), ROOT / "src/warnworth/data"
a, b = pd.Timestamp("2016-11-01"), t3
span = (out >= a) & (out < b)
gz = {"index": False, "compression": {"method": "gzip", "mtime": 1}}
measured = pd.DataFrame({"site": site, "time": out[span], "value": y[site][out][span].to_numpy()})
measured.to_csv(data / "measured.csv.gz", **gz)
for m in ("ridge", "boosting_q90"):
    d = pd.DataFrame((npz[m][i][span] * limit[site]).round(1), columns=[f"h{h}" for h in range(1, H + 1)])
    d.insert(0, "site", site), d.insert(1, "issued", out[span])
    d.to_csv(data / f"{m}.csv.gz", **gz)
pd.DataFrame({"site": [site], "limit": [round(limit[site], 3)]}).to_csv(data / "limits.csv", index=False)
keep = all_evenings[(all_evenings["site"] == site) & all_evenings["model"].isin(["ridge", "persistence", "boosting_q90"])]
keep.to_csv(data / "evenings.csv.gz", **gz)

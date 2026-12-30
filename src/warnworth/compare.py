"""Compare two forecasts of the same series: error on one side, warnings at equal burden on the other."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .core import (
    Rules,
    Score,
    excess,
    find_events,
    issue,
    protected,
    risk,
    score,
    trigger_for_budget,
)

BUDGETS = (2, 4, 6, 8, 10, 12, 15, 20, 25, 30)


def read_measured(path) -> pd.DataFrame:
    """site,time,value -> one column per site on a complete, even time axis."""
    d = pd.read_csv(path, parse_dates=["time"], dtype={"site": str})
    missing = {"site", "time", "value"} - set(d.columns)
    if missing:
        raise ValueError(f"{path}: missing column(s) {sorted(missing)}")
    if d.duplicated(["site", "time"]).any():
        raise ValueError(f"{path}: the same site and time appear twice")
    w = d.pivot(index="time", columns="site", values="value").sort_index()
    step = w.index.to_series().diff().min()
    return w.reindex(pd.date_range(w.index[0], w.index[-1], freq=step, name="time"))


def read_forecast(path, measured: pd.DataFrame) -> dict[str, np.ndarray]:
    """site,issued,h1..hH -> {site: array (time, horizon)} on the time axis of the measurements."""
    d = pd.read_csv(path, parse_dates=["issued"], dtype={"site": str})
    cols = [c for c in d.columns if c[0] == "h" and c[1:].isdigit()]
    if cols != [f"h{k}" for k in range(1, len(cols) + 1)] or not cols or not {"site", "issued"} <= set(d.columns):
        raise ValueError(f"{path}: need columns site, issued, h1, h2, ... in order")
    out = {}
    for site in measured.columns:
        part = d[d["site"] == site]
        if part["issued"].duplicated().any():
            raise ValueError(f"{path}: {site} has two forecasts issued at the same time")
        part = part.set_index("issued")[cols]
        if not part.index.isin(measured.index).all():
            raise ValueError(f"{path}: {site} has forecasts issued outside the measured time steps")
        out[site] = part.reindex(measured.index).to_numpy(float)
        if np.isnan(out[site]).all():
            raise ValueError(f"{path}: no forecast for site {site}")
    return out


def ahead(y: np.ndarray, horizon: int) -> np.ndarray:
    out = np.full((len(y), horizon), np.nan)
    for h in range(1, horizon + 1):
        out[: len(y) - h, h - 1] = y[h:]
    return out


def compare(measured: pd.DataFrame, forecasts: dict[str, dict[str, np.ndarray]], limits: dict[str, float],
            rules: Rules, budget: float = 10, draws: int = 2000, seed: int = 0) -> dict:
    """Everything the text output and the page need.

    Both forecasts are scored on the same issue steps and the same targets. For each site and forecast the trigger
    is the lowest one that stays inside the budget on this very period. That is a fair way to compare two forecasts,
    not a way to set a trigger for real use: do that on earlier data.
    """
    names, sites = list(forecasts), list(measured.columns)
    per_day = pd.Timedelta("1D") / (measured.index[1] - measured.index[0])
    if per_day != int(per_day):
        raise ValueError("the time step must divide a day")
    per_day, n = int(per_day), len(measured)
    block = np.arange(n) // (7 * per_day)
    budgets = sorted({*BUDGETS, budget})
    result = {"names": names, "sites": [], "budgets": budgets, "budget": budget,
              "rules": {"horizon": rules.horizon, "notice": rules.notice}, "steps_per_day": per_day,
              "start": str(measured.index[0]), "end": str(measured.index[-1])}
    curves = {m: {b: [] for b in budgets} for m in names}
    err = {m: [] for m in names}
    weekly = {m: np.zeros((block[-1] + 1, 2)) for m in names}
    for site in sites:
        y, limit = measured[site].to_numpy(float), float(limits[site])
        shared = np.isfinite(np.stack([forecasts[m][site] for m in names])).all((0, 2))
        observed = int((np.isfinite(y) & shared).sum())
        y = np.where(shared, y, np.nan)  # score only the steps where both forecasts exist
        target = ahead(y, rules.horizon)
        entry = {"site": site, "limit": limit, "events": find_events(y, limit, rules), "warnings": {}, "trigger": {}}
        for m in names:
            f = np.where(shared[:, None], forecasts[m][site], np.nan)
            err[m].append(((f - target) / limit).ravel())
            r = risk(f, limit)
            entry["warnings"][m], entry["trigger"][m] = {}, {}
            for b in budgets:
                t = trigger_for_budget(r, observed, b, rules, per_day)
                w = issue(r, t, rules.silence)
                entry["warnings"][m][b], entry["trigger"][m][b] = w.tolist(), None if np.isinf(t) else t * limit
                curves[m][b].append(score(y, limit, w, rules, per_day))
                if b == budget:
                    ex = excess(y, limit) / limit
                    weekly[m][:, 0] += np.bincount(block, ex * protected(w, n, rules), block[-1] + 1)
                    weekly[m][:, 1] += np.bincount(block, ex, block[-1] + 1)
        entry["y"] = [None if np.isnan(v) else round(float(v), 3) for v in y]
        result["sites"].append(entry)

    lim = np.array([limits[s] for s in sites], float)
    result["error"] = {m: {"rmse": float(np.sqrt(np.nanmean(np.concatenate(e) ** 2))),
                           "mae": float(np.nanmean(np.abs(np.concatenate(e))))} for m, e in err.items()}
    result["curve"] = {m: {b: pool(v, lim) for b, v in c.items()} for m, c in curves.items()}

    # paired bootstrap over whole weeks, the same weeks for both forecasts and all sites
    rng = np.random.default_rng(seed)
    k = block[-1] + 1
    counts = rng.multinomial(k, np.ones(k) / k, size=draws)
    a, b = (counts @ weekly[m] for m in names)
    with np.errstate(invalid="ignore", divide="ignore"):
        diff = b[:, 0] / b[:, 1] - a[:, 0] / a[:, 1]
    main = [result["curve"][m][budget]["exposure_covered"] for m in names]
    result["difference"] = {"b_minus_a": main[1] - main[0], "weeks": int(k),
                            "interval_95": [float(v) for v in np.nanpercentile(diff, [2.5, 97.5])]}
    result["verdict"] = verdict(result)
    return result


def pool(scores: list[Score], limits: np.ndarray) -> dict:
    """Add up sites. Exposure is first divided by each site's limit, so that sites on different scales can be added."""
    ex = np.array([s.exposure for s in scores]) / limits
    cov = np.nan_to_num([s.exposure_covered for s in scores])
    ev, w = sum(s.events for s in scores), sum(s.warnings for s in scores)
    days = sum(s.warnings / s.burden * 30 for s in scores if s.burden)
    nan = float("nan")
    return {
        "exposure_covered": float((ex * cov).sum() / ex.sum()) if ex.sum() else nan,
        "events": ev, "missed": sum(s.missed for s in scores),
        "mean_lead": sum(s.mean_lead * s.events for s in scores if s.events) / ev if ev else nan,
        "warnings": w, "burden": 30 * w / days if days else 0.0,
        "false_share": sum(s.false_warnings for s in scores) / w if w else nan,
    }


def verdict(r: dict) -> dict:
    a, b = r["names"]
    err = {m: r["error"][m]["rmse"] for m in (a, b)}
    lower = a if err[a] <= err[b] else b
    d, (lo, hi) = r["difference"]["b_minus_a"], r["difference"]["interval_95"]
    better = b if d > 0 else a
    if lo <= 0 <= hi or not np.isfinite(d):
        kind = "not separated"
        text = (f"{lower} has the lower error. The data do not separate the two on warnings: "
                f"the difference in exposure covered is within its uncertainty.")
    elif better == lower:
        kind = "agree"
        text = f"{lower} has the lower error and also covers more exposure with the same number of interruptions."
    else:
        kind = "disagree"
        text = f"{lower} has the lower error, but {better} covers more exposure with the same number of interruptions."
    return {"kind": kind, "lower_error": lower, "covers_more": better, "text": text}

"""Score the stored forecasts and write results/<domain>_scores.csv and results/<domain>_summary.json."""

import itertools
import json
import sys

import numpy as np
import pandas as pd
from settings import BUDGET, DRAWS, LIMIT_Q, MODELS, RESULTS, SEED, SPLITS, WORK, H, held_out

from warnworth.core import (
    Rules,
    excess,
    find_events,
    is_false,
    issue,
    leads,
    protected,
    risk,
    trigger_for_budget,
)

CONFIGS = {
    "main": {}, "budget_5": {"budget": 5}, "budget_20": {"budget": 20}, "notice_1": {"notice": 1},
    "notice_6": {"notice": 6}, "limit_p90": {"limit_q": 0.90},
}
SUMS = ["sse", "sae", "n", "covered", "exposure", "caught", "events", "lead", "warnings", "false", "hours"]


def weekly(y, f, limit, warned, rules):
    """Everything a score needs, summed per calendar week so that weeks can be resampled."""
    n = len(y)
    week = np.minimum(np.arange(n) // 168, n // 168 - 1)
    ahead = np.full((n, H), np.nan)
    for h in range(1, H + 1):
        ahead[: n - h, h - 1] = y[h:]
    err = (f - ahead) / limit
    ex, ev = excess(y, limit), find_events(y, limit, rules)
    lead, start = leads(ev, warned, rules), np.array([a for a, _ in ev], int)
    add = lambda w, v: np.bincount(w, weights=v, minlength=week[-1] + 1)  # noqa: E731
    warned = np.asarray(warned, int)
    one = np.ones(len(warned))
    return np.column_stack([
        add(week, np.nansum(err**2, 1)), add(week, np.nansum(abs(err), 1)), add(week, np.isfinite(err).sum(1)),
        add(week, ex * protected(warned, n, rules)), add(week, ex),
        add(week[start], (lead > 0) * 1.0), add(week[start], np.ones(len(ev))), add(week[start], lead * 1.0),
        add(week[warned], one), add(week[warned], is_false(warned, y, limit, rules) * 1.0),
        add(week, np.isfinite(y) * 1.0)])


def measures(s):
    """Scores from summed weeks; the last axis of s follows SUMS."""
    g = dict(zip(SUMS, np.moveaxis(s, -1, 0)))
    with np.errstate(divide="ignore", invalid="ignore"):
        return {
            "rmse": np.sqrt(g["sse"] / g["n"]), "mae": g["sae"] / g["n"], "exposure_covered": g["covered"] / g["exposure"],
            "event_recall": g["caught"] / g["events"], "mean_lead_h": g["lead"] / g["events"],
            "burden": 30 * 24 * g["warnings"] / g["hours"], "false_share": g["false"] / g["warnings"],
        }


def interval(x, axis=0):
    lo, hi = np.nanpercentile(x, [2.5, 97.5], axis=axis)
    return lo, hi


def rankings(point, boot, site_draws, error="rmse", worth="exposure_covered", models=MODELS):
    """Outcomes 1 and 2 of the protocol. point[...] is (site, model); boot[...] is (draw, site, model)."""
    k = [MODELS.index(m) for m in models]
    e, w = point[error][:, k], point[worth][:, k]
    E, W = boot[error][:, :, k], boot[worth][:, :, k]
    S, a, b = len(e), *np.array(list(itertools.combinations(range(len(k)), 2))).T

    def disagree(e, w):
        # positive product: the lower-error model covers less
        p = np.sign(e[..., a] - e[..., b]) * np.sign(w[..., a] - w[..., b])
        return (p > 0) + 0.5 * (p == 0)

    close = np.maximum(e[:, a], e[:, b]) <= 1.10 * np.minimum(e[:, a], e[:, b])
    d = disagree(e, w)
    elo, ehi = interval(E[:, :, a] - E[:, :, b])
    wlo, whi = interval(W[:, :, a] - W[:, :, b])
    clear = ((elo > 0) & (wlo > 0)) | ((ehi < 0) & (whi < 0))
    clear_agree = ((elo > 0) & (whi < 0)) | ((ehi < 0) & (wlo > 0))
    best_e = e.argmin(1)
    top = w.max(1)
    rows = np.arange(S)
    gap = top - w[rows, best_e]
    best_w = w.argmax(1)
    glo, _ = interval(W[:, rows, best_w] - W[:, rows, best_e])

    D = np.stack([disagree(E[i][s], W[i][s]) for i, s in enumerate(site_draws)])
    Dc = np.array([D[i][close[s]].mean() if close[s].any() else np.nan for i, s in enumerate(site_draws)])
    lost = gap > 1e-12
    names = np.array(models)
    return {
        "sites": S, "winner_mismatch_sites": int(lost.sum()),
        "winner_mismatch_clear_sites": int((lost & (gap >= 0.05) & (glo > 0)).sum()),
        "mean_gap": float(gap.mean()), "pairs": int(d.size), "pair_disagreement": float(d.mean()),
        "pair_disagreement_95": [float(v) for v in interval(D.mean((1, 2)))],
        "close_pairs": int(close.sum()), "close_pair_disagreement": float(d[close].mean()) if close.any() else None,
        "close_pair_disagreement_95": [float(v) for v in interval(Dc)],
        "pairs_clear_disagreement": int(clear.sum()), "pairs_clear_agreement": int(clear_agree.sum()),
        "error_winners": pd.Series(names[best_e]).value_counts().to_dict(),
        "warning_winners": pd.Series(names[best_w]).value_counts().to_dict(),
    }


def main(domain):
    y = pd.read_csv(WORK / f"{domain}.csv.gz", index_col=0, parse_dates=True)
    t0, t1, t2, t3 = (pd.Timestamp(s) for s in SPLITS[domain])
    npz = np.load(WORK / f"{domain}_forecasts.npz")
    train = y[(y.index >= t0) & (y.index < t1)]
    scale = train.quantile(LIMIT_Q)
    sites = list(y.columns)
    spans = {"validation": (y.index >= t1) & (y.index < t2), "test": (y.index >= t2) & (y.index < t3)}
    out_index = y.index[(y.index >= t1) & (y.index < t3)]
    assert str(out_index[0]) == str(npz["first"])
    F = np.stack([npz[m] for m in MODELS], 1)  # site, model, issue, horizon; in units of the P95 limit

    # which sites can be scored: decided from measurements alone
    reasons = {}
    for s in sites:
        v = y[s][spans["test"]].to_numpy()
        ev, hot = len(find_events(v, scale[s])), np.nanmean(v >= scale[s])
        if ev < 10:
            reasons[s] = f"only {ev} events"
        elif np.isfinite(v).mean() < 0.8:
            reasons[s] = "less than 80% of hours"
        elif hot > 0.3:
            reasons[s] = f"{hot:.0%} of hours above the limit"
    use = [s for s in sites if s not in reasons]

    rng = np.random.default_rng(SEED)
    weeks = int(spans["test"].sum()) // 168
    C = rng.multinomial(weeks, np.ones(weeks) / weeks, size=DRAWS).astype(float)
    draws = rng.integers(0, len(use), (DRAWS, len(use)))

    table, stats = [], {}
    for config, change in CONFIGS.items():
        rules = Rules(horizon=H, notice=change.get("notice", 3))
        limit = train.quantile(change.get("limit_q", LIMIT_Q))
        budget = change.get("budget", BUDGET)
        for i, s in enumerate(use):
            si = sites.index(s)
            for j, m in enumerate(MODELS):
                r, f, v, trig = {}, {}, {}, {}
                for span, mask in spans.items():
                    pick = mask[(y.index >= t1) & (y.index < t3)]
                    f[span] = F[si, j][pick].astype(float) * scale[s]
                    v[span] = y[s][mask].to_numpy()
                    r[span] = risk(f[span], limit[s])
                    trig[span] = trigger_for_budget(r[span], np.isfinite(v[span]).sum(), budget, rules)
                plan = {"equal": ("test", trig["test"]), "validation": ("validation", trig["validation"])}
                if config == "main":
                    plan |= {"deployed": ("test", trig["validation"]), "plain": ("test", 1.0)}
                for mode, (span, trigger) in plan.items():
                    w = weekly(v[span], f[span], limit[s], issue(r[span], trigger, rules.silence), rules)
                    stats[config, mode, i, j] = w
                    one = {k: float(x) for k, x in measures(w.sum(0)).items()}
                    table.append({"domain": domain, "site": s, "held_out": s in held_out(sites), "model": m,
                                  "config": config, "mode": mode, "trigger": trigger, **one,
                                  "events": int(w[:, 6].sum()), "warnings": int(w[:, 8].sum())})

    table = pd.DataFrame(table)
    RESULTS.mkdir(exist_ok=True)
    table.round(5).to_csv(RESULTS / f"{domain}_scores.csv", index=False)

    def arrays(config, mode):
        w = np.stack([[stats[config, mode, i, j] for j in range(len(MODELS))] for i in range(len(use))])
        return measures(w.sum(2)), measures(np.einsum("dw,smwk->dsmk", C[:, : w.shape[2]], w))

    report = {"domain": domain, "sites_used": use, "sites_excluded": reasons, "weeks": weeks, "draws": DRAWS,
              "outcomes": {}}
    for config in CONFIGS:
        report["outcomes"][config] = rankings(*arrays(config, "equal"), draws)
    p, b = arrays("main", "equal")
    report["outcomes"]["error_mae"] = rankings(p, b, draws, error="mae")
    report["outcomes"]["worth_event_recall"] = rankings(p, b, draws, worth="event_recall")
    report["outcomes"]["worth_mean_lead"] = rankings(p, b, draws, worth="mean_lead_h")
    report["outcomes"]["without_q90"] = rankings(p, b, draws, models=[m for m in MODELS if m != "boosting_q90"])
    is_new = np.array([s in held_out(sites) for s in use])
    for name, mask in {"known_sites": is_new == 0, "held_out_sites": is_new}.items():
        sub = rng.integers(0, mask.sum(), (DRAWS, mask.sum()))
        report["outcomes"][name] = rankings({k: v[mask] for k, v in p.items()}, {k: v[:, mask] for k, v in b.items()}, sub)
    for mode in ("deployed", "plain"):
        report["outcomes"][mode] = rankings(*arrays("main", mode), draws)

    np.savez(WORK / f"{domain}_weekly.npz", **{
        c: np.stack([[stats[c, "equal", i, j] for j in range(len(MODELS))] for i in range(len(use))]) for c in CONFIGS})

    # outcome 3: choose on validation, score on test
    val = measures(np.stack([[stats["main", "validation", i, j].sum(0) for j in range(len(MODELS))]
                             for i in range(len(use))]))
    rows = np.arange(len(use))
    by_error, by_worth = val["rmse"].argmin(1), val["exposure_covered"].argmax(1)
    report["choice"] = {}
    for mode in ("equal", "deployed"):
        p, b = arrays("main", mode)
        cov, B = p["exposure_covered"], b["exposure_covered"]
        diff = cov[rows, by_worth] - cov[rows, by_error]
        Bd = B[:, rows, by_worth] - B[:, rows, by_error]
        tot = np.array([np.nanmean(Bd[i][s]) for i, s in enumerate(draws)])
        report["choice"][mode] = {
            "covered_if_chosen_by_error": float(cov[rows, by_error].mean()),
            "covered_if_chosen_by_warnings": float(cov[rows, by_worth].mean()),
            "gain": float(diff.mean()), "gain_95": [float(v) for v in interval(tot)],
            "burden_by_error": float(p["burden"][rows, by_error].mean()),
            "burden_by_warnings": float(p["burden"][rows, by_worth].mean()),
            "sites_same_choice": int((by_error == by_worth).sum()), "sites_better": int((diff > 1e-12).sum()),
            "sites_worse": int((diff < -1e-12).sum())}
    report["choice"]["chosen_by_error"] = pd.Series(np.array(MODELS)[by_error]).value_counts().to_dict()
    report["choice"]["chosen_by_warnings"] = pd.Series(np.array(MODELS)[by_worth]).value_counts().to_dict()
    (RESULTS / f"{domain}_summary.json").write_text(json.dumps(report, indent=1) + "\n")
    for k, o in report["outcomes"].items():
        print(f"{domain:6}{k:20} winner {o['winner_mismatch_sites']}/{o['sites']} clear {o['winner_mismatch_clear_sites']}"
              f" gap {o['mean_gap']:.3f} pairs {o['pair_disagreement']:.3f} close {o['close_pair_disagreement'] or 0:.3f}"
              f" (n={o['close_pairs']}) clear {o['pairs_clear_disagreement']} vs {o['pairs_clear_agreement']}")
    print(domain, "choice", json.dumps(report["choice"]))


if __name__ == "__main__":
    for d in sys.argv[1:]:
        main(d)

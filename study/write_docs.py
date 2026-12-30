"""Fill docs/src/*.md with numbers from results/ and draw docs/gap.svg. No number in a result table is typed by hand.

{{name}} in a template is replaced by facts()[name]. tests/test_docs.py checks that the written files are up to date.
"""

import json
import re
from html import escape

import pandas as pd
from settings import MODELS, RESULTS, ROOT

DOMAINS = {"air": "Air (Beijing PM2.5)", "power": "Power (Portuguese clients)", "river": "River (US gauges)"}
NAMES = {m: m.replace("_", " ").replace("mse", "(squared error)").replace("mae", "(absolute error)").replace("q90", "(90% quantile)")
         for m in MODELS}
SENS = {"main": "**Main setting**", "budget_5": "5 interruptions per 30 days", "budget_20": "20 interruptions per 30 days",
        "notice_1": "1 hour of notice", "notice_6": "6 hours of notice", "limit_p90": "Limit at the 90th percentile",
        "error_mae": "MAE instead of RMSE", "worth_event_recall": "Events caught instead of exposure",
        "worth_mean_lead": "Mean lead time instead of exposure", "without_q90": "Without the quantile model",
        "known_sites": "Sites used in training", "held_out_sites": "Held-out sites"}


def pct(x, d=0):
    return "–" if x is None or x != x else f"{100 * x:.{d}f}%"


def md(rows):
    head, *body = [[str(c) for c in r] for r in rows]
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, ["---"] + ["---:"] * (len(head) - 1), *body])


def load():
    have = [d for d in DOMAINS if (RESULTS / f"{d}_noise.json").exists()]
    js = lambda n: {d: json.loads((RESULTS / f"{d}_{n}.json").read_text()) for d in have}
    cs = lambda n: {d: pd.read_csv(RESULTS / f"{d}_{n}.csv") for d in have}
    return js("summary"), js("noise"), cs("scores"), cs("ceiling")


def facts():
    S, N, T, C = load()
    f, main = {}, {d: s["outcomes"]["main"] for d, s in S.items()}
    f["sites"] = sum(o["sites"] for o in main.values())
    f["mismatch"] = sum(o["winner_mismatch_sites"] for o in main.values())
    f["clear"] = sum(o["winner_mismatch_clear_sites"] for o in main.values())
    f["gap_points"] = f"{100 * sum(o['mean_gap'] * o['sites'] for o in main.values()) / f['sites']:.1f}"
    f["pairs"] = f"{sum(o['pairs'] for o in main.values()):,}"
    f["pair_disagreement"] = pct(sum(o["pair_disagreement"] * o["pairs"] for o in main.values()) / sum(o["pairs"] for o in main.values()))
    f["pairs_clear"] = sum(o["pairs_clear_disagreement"] for o in main.values())
    f["pairs_agree"] = sum(o["pairs_clear_agreement"] for o in main.values())
    f["pairs_clear_pct"] = pct(f["pairs_clear"] / sum(o["pairs"] for o in main.values()))
    caught = {d: s["outcomes"]["worth_event_recall"] for d, s in S.items()}
    f["caught_clear"] = sum(o["winner_mismatch_clear_sites"] for o in caught.values())
    for d, o in caught.items():
        f[f"{d}_caught_gap"], f[f"{d}_caught_clear"] = f"{100 * o['mean_gap']:.1f}", o["winner_mismatch_clear_sites"]
    ci = lambda v: f"{100 * v[0]:.0f}–{100 * v[1]:.0f}%"
    rows = [["", *(DOMAINS[d] for d in S)]]
    add = lambda name, g: rows.append([name, *(g(d) for d in S)])
    add("Sites scored", lambda d: main[d]["sites"])
    add("Lowest-RMSE model is not the best warner", lambda d: f"{main[d]['winner_mismatch_sites']} of {main[d]['sites']}")
    add("… by a clear margin", lambda d: f"{main[d]['winner_mismatch_clear_sites']} of {main[d]['sites']}")
    add("Exposure covered lost, mean", lambda d: f"{100 * main[d]['mean_gap']:.1f} points")
    add("Pairs of models ranked the other way", lambda d: f"{pct(main[d]['pair_disagreement'])} ({ci(main[d]['pair_disagreement_95'])})")
    add("… among pairs with RMSE within 10%",
        lambda d: f"{pct(main[d]['close_pair_disagreement'])} ({ci(main[d]['close_pair_disagreement_95'])})")
    add("Pairs in clear disagreement / clear agreement",
        lambda d: f"{main[d]['pairs_clear_disagreement']} / {main[d]['pairs_clear_agreement']}")
    f["table_main"] = md(rows)

    rows = [["", *(DOMAINS[d] for d in S)]]
    for k, name in {"warnings_vs_warnings": "Warning ranking against itself", "error_vs_warnings": "Error ranking against warning ranking",
                    "error_vs_error": "Error ranking against itself"}.items():
        rows.append([f"{name}: different winner", *(pct(N[d][k]["different_winner"]) for d in S)])
        rows.append([f"{name}: pairs swapped", *(pct(N[d][k]["pair_disagreement"]) for d in S)])
    f["table_noise"] = md(rows)
    for d in S:
        for k in N[d]:
            f[f"{d}_{k}_winner"], f[f"{d}_{k}_pairs"] = pct(N[d][k]["different_winner"]), pct(N[d][k]["pair_disagreement"])

    rows = [["", "Chosen by RMSE", "Chosen by warnings", "Gain (95% interval)", "Same model chosen"]]
    for mode, label in {"equal": "equal burden", "deployed": "trigger from last year"}.items():
        for d in S:
            c = S[d]["choice"][mode]
            rows.append([f"{DOMAINS[d].split(' ')[0]}, {label}", pct(c["covered_if_chosen_by_error"], 1), pct(c["covered_if_chosen_by_warnings"], 1),
                         f"{100 * c['gain']:+.1f} ({100 * c['gain_95'][0]:+.1f} to {100 * c['gain_95'][1]:+.1f}) points",
                         f"{c['sites_same_choice']} of {main[d]['sites']} sites"])
    f["table_choice"] = md(rows)

    for d in S:
        t = T[d][(T[d]["config"] == "main") & (T[d]["mode"] == "equal")]
        g = t.groupby("model")[["rmse", "mae", "exposure_covered", "event_recall", "mean_lead_h", "burden", "false_share"]].mean().sort_values("rmse")
        f[f"table_models_{d}"] = md([["Model", "RMSE", "MAE", "Exposure covered", "Events caught", "Mean lead", "Burden", "False"]] + [
            [NAMES[m], f"{r.rmse:.3f}", f"{r.mae:.3f}", pct(r.exposure_covered, 1), pct(r.event_recall), f"{r.mean_lead_h:.1f} h",
             f"{r.burden:.1f}", pct(r.false_share)] for m, r in g.iterrows()])
        f[f"{d}_sites"] = main[d]["sites"]
        f[f"{d}_excluded"] = "; ".join(f"{s}: {why}" for s, why in S[d]["sites_excluded"].items()) or "none"

    for key, mean in {"winner": lambda o: f"{o['winner_mismatch_sites']}/{o['sites']} ({o['winner_mismatch_clear_sites']} clear)",
                      "pairs": lambda o: pct(o["pair_disagreement"])}.items():
        f[f"table_sens_{key}"] = md([["Setting", *(DOMAINS[d].split(" ")[0] for d in S)]] + [
            [label, *(mean(S[d]["outcomes"][c]) for d in S)] for c, label in SENS.items()])

    rows = [["", "Exposure covered", "Burden", "False"]]
    for d in S:
        for mode, label in {"equal": "equal burden", "deployed": "trigger from last year", "plain": "forecast reaches the limit"}.items():
            t = T[d][(T[d]["config"] == "main") & (T[d]["mode"] == mode) & T[d]["model"].isin(["ridge", "boosting_mse", "boosting_q90"])]
            for m in ("ridge", "boosting_mse", "boosting_q90"):
                r = t[t["model"] == m].mean(numeric_only=True)
                rows.append([f"{DOMAINS[d].split(' ')[0]}, {label}: {NAMES[m]}", pct(r.exposure_covered, 1), f"{r.burden:.1f}", pct(r.false_share)])
                f[f"{d}_{mode}_{m}_cov"], f[f"{d}_{mode}_{m}_burden"] = pct(r.exposure_covered), f"{r.burden:.1f}"
    f["table_trigger"] = md(rows)

    rows = [["Interruptions per 30 days", *(DOMAINS[d].split(" ")[0] for d in S)]]
    for b in (5, 10, 20, 40):
        rows.append([b, *(pct(C[d][C[d]["budget"] == b]["exposure_covered"].mean(), 1) for d in S)])
    f["table_ceiling"] = md(rows)

    e = pd.read_csv(RESULTS / "evening.csv").set_index("model")
    f["table_evening"] = md([["Hour picked by", "Measured PM2.5, µg/m³", "Less than always 17:00 (95% interval)"]] + [
        [NAMES[m], f"{r.picked:.1f}", f"{r.saved_vs_17:+.1f} ({r.saved_vs_17_lo:+.1f} to {r.saved_vs_17_hi:+.1f})"] for m, r in e.iterrows()] + [
        ["*always 17:00*", f"{e.fixed_17.iloc[0]:.1f}", "–"], ["*always 18:00*", f"{e.fixed_18.iloc[0]:.1f}", "–"],
        ["*average hour*", f"{e.average_hour.iloc[0]:.1f}", "–"], ["*best hour in hindsight*", f"{e.best.iloc[0]:.1f}", "–"]])
    f["evening_best"], f["evening_17"], f["evening_18"] = (f"{v:.1f}" for v in (e.picked.min(), e.fixed_17.iloc[0], e.fixed_18.iloc[0]))
    f["evening_hindsight"], f["evenings"] = f"{e.best.iloc[0]:.1f}", f"{int(e.evenings.iloc[0]):,}"
    return f


def figure():
    S, _, T, _ = load()
    W, left, right, y, out = 760, 222, 730, 74, []
    X = lambda v: left + v * (right - left)
    text = lambda x, y, s, c="", a="start": out.append(f'<text x="{x:.0f}" y="{y:.0f}" class="{c}" text-anchor="{a}">{escape(str(s))}</text>')
    for d in S:
        t = T[d][(T[d]["config"] == "main") & (T[d]["mode"] == "equal")]
        rows = []
        for s, g in t.groupby("site"):
            rows.append((s, g.loc[g["rmse"].idxmin(), "exposure_covered"], g["exposure_covered"].max()))
        rows.sort(key=lambda r: -r[2])
        text(16, y + 4, DOMAINS[d], "b")
        for s, a, b in rows:
            out.append(f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" class="g"/>')
            if b - a > 1e-9:
                out.append(f'<line x1="{X(a):.1f}" x2="{X(b):.1f}" y1="{y}" y2="{y}" class="d"/>')
                out.append(f'<circle cx="{X(b):.1f}" cy="{y}" r="4.5" class="w"/>')
            out.append(f'<circle cx="{X(a):.1f}" cy="{y}" r="4.5" class="e"/>')
            y += 13
        y += 16
    for v in (0, .25, .5, .75, 1):
        text(X(v), y + 4, f"{100 * v:.0f}%", "", "middle")
    text((left + right) / 2, y + 24, "Exposure covered, at most 10 interruptions per 30 days. One row per site.", "", "middle")
    key = (f'<circle cx="{left + 5}" cy="44" r="4.5" class="e"/><text x="{left + 16}" y="48">model with the lowest RMSE</text>'
           f'<circle cx="{left + 225}" cy="44" r="4.5" class="w"/><text x="{left + 236}" y="48">best model for warnings, if different</text>')
    style = ("text{font:13px system-ui,sans-serif;fill:#666}.b{font-weight:600;fill:#191919}.h{font-size:16px;font-weight:600;fill:#191919}"
             ".bg{fill:#fff}.g{stroke:#e7e7e7}.d{stroke:#c2c2c2;stroke-width:3}.e{fill:#257de0}.w{fill:#f47230}circle{stroke:#fff;stroke-width:1.5}"
             "@media(prefers-color-scheme:dark){text{fill:#9c9c9c}.b,.h{fill:#efefef}.bg{fill:#191919}.g{stroke:#303030}.d{stroke:#5a5a5a}"
             ".e{fill:#338ced}.w{fill:#e76624}circle{stroke:#191919}}")
    title = "The lowest-error model is often not the best warner, but rarely loses much"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {y + 40}" role="img" aria-label="{title}"><style>{style}</style>'
            f'<rect width="{W}" height="{y + 40}" class="bg"/><text x="16" y="24" class="h">{title}</text>{key}{"".join(out)}</svg>\n')


def fill(text, f):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(f[m[1]]), text)


def build():
    f = facts()
    out = {ROOT / "docs/gap.svg": figure()}
    for src in sorted((ROOT / "docs/src").glob("*.md")):
        target = ROOT / "README.md" if src.name == "README.md" else ROOT / "docs" / src.name
        out[target] = fill(src.read_text(encoding="utf-8"), f)
    return out


if __name__ == "__main__":
    for path, text in build().items():
        path.write_text(text, encoding="utf-8")
        print("wrote", path.relative_to(ROOT))

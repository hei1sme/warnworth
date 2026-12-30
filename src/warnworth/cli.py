"""Command line: compare, example, evening."""

from __future__ import annotations

import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path

import pandas as pd

from . import __version__
from .compare import compare, read_forecast, read_measured
from .core import Rules
from .evening import NOT_ADVICE, bars, live, pick, replay
from .page import render


def show(r: dict) -> str:
    a, b = r["names"]
    ca, cb, steps = r["curve"][a][r["budget"]], r["curve"][b][r["budget"]], 24 / r["steps_per_day"]
    rows = [
        ("", a, b),
        ("Forecast error (RMSE / limit)", f"{r['error'][a]['rmse']:.3f}", f"{r['error'][b]['rmse']:.3f}"),
        ("Exposure covered", f"{ca['exposure_covered']:.1%}", f"{cb['exposure_covered']:.1%}"),
        ("Events missed", f"{ca['missed']} of {ca['events']}", f"{cb['missed']} of {cb['events']}"),
        ("Mean lead time, missed = 0", f"{ca['mean_lead'] * steps:.1f} h", f"{cb['mean_lead'] * steps:.1f} h"),
        ("False warnings", f"{ca['false_share']:.1%}", f"{cb['false_share']:.1%}"),
        ("Interruptions per 30 days", f"{ca['burden']:.1f}", f"{cb['burden']:.1f}"),
    ]
    wide = [max(len(x[i]) for x in rows) for i in range(3)]
    d = r["difference"]
    return "\n".join([f"{x:<{wide[0]}}  {y:>{wide[1]}}  {z:>{wide[2]}}" for x, y, z in rows] + [
        "", f"{b} minus {a}: {100 * d['b_minus_a']:+.1f} points of exposure covered "
        f"(95% interval {100 * d['interval_95'][0]:+.1f} to {100 * d['interval_95'][1]:+.1f})", r["verdict"]["text"]])


def run_compare(args, measured_path, paths, names, limits, title, note="") -> None:
    measured = read_measured(measured_path)
    forecasts = {n: read_forecast(p, measured) for n, p in zip(names, paths)}
    horizons = {v.shape[1] for f in forecasts.values() for v in f.values()}
    if len(horizons) > 1:
        raise ValueError("the two forecasts look a different number of steps ahead")
    lim = {s: float(limits if not isinstance(limits, dict) else limits[s]) for s in measured.columns}
    r = compare(measured, forecasts, lim, Rules(horizons.pop(), args.notice), args.budget)
    print(show(r))
    if args.html:
        Path(args.html).write_text(render(r, title, args.unit, note), encoding="utf-8")
        print(f"\nWrote {args.html}")
    if args.json:
        small = {k: v for k, v in r.items() if k != "sites"}
        Path(args.json).write_text(json.dumps(small, indent=1) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="warnworth", description="Score early warnings by what they are worth.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(q):
        q.add_argument("--budget", type=float, default=10, help="interruptions allowed per 30 days (default 10)")
        q.add_argument("--notice", type=int, default=3, help="steps of notice people need (default 3)")
        q.add_argument("--html", help="write a page you can open in a browser")
        q.add_argument("--json", help="write the numbers")

    c = sub.add_parser("compare", help="compare two forecasts of the same series")
    c.add_argument("measured", help="CSV: site,time,value")
    c.add_argument("forecast_a", help="CSV: site,issued,h1,h2,...")
    c.add_argument("forecast_b")
    c.add_argument("--names", nargs=2, metavar=("A", "B"))
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--limit", type=float, help="one limit for every site")
    g.add_argument("--limits", help="CSV: site,limit")
    c.add_argument("--unit", default="")
    c.add_argument("--title", default="Which forecast warns better?")
    common(c)
    common(sub.add_parser("example", help="the same comparison on the bundled Beijing data"))
    e = sub.add_parser("evening", help="when should I run this evening? (illustration, not health advice)")
    e.add_argument("--date", help="replay one evening of the bundled year, for example 2016-12-19")
    e.add_argument("--live", nargs=2, type=float, metavar=("LAT", "LON"),
                   help="today's forecast; sends these coordinates to open-meteo.com")
    args = p.parse_args(argv)
    data = files("warnworth").joinpath("data")
    try:
        if args.cmd == "compare":
            names = args.names or [Path(args.forecast_a).stem, Path(args.forecast_b).stem]
            if names[0] == names[1]:
                raise ValueError("the two forecasts need different names; use --names A B")
            limits = args.limit
            if args.limits:
                t = pd.read_csv(args.limits, dtype={"site": str})
                limits = dict(zip(t["site"], t["limit"]))
            run_compare(args, args.measured, [args.forecast_a, args.forecast_b], names, limits, args.title)
        elif args.cmd == "example":
            args.unit = "µg/m³"
            limit = float(pd.read_csv(data / "limits.csv")["limit"].iloc[0])
            run_compare(args, data / "measured.csv.gz", [data / "ridge.csv.gz", data / "boosting_q90.csv.gz"],
                        ["ridge", "boosting_q90"], limit, "Ridge or boosting: which one warns better?",
                        "PM2.5 at the Wanshouxigong station, Beijing, November 2016 to February 2017 "
                        "(Song Chen, UCI Machine Learning Repository, CC BY 4.0). "
                        "Neither model was trained on this station.")
        else:
            evening(args, data)
    except (ValueError, KeyError, OSError) as err:
        print(f"warnworth: {err}", file=sys.stderr)
        return 1
    return 0


def evening(args, data) -> None:
    if args.live:
        day, values = live(*args.live)
        print(f"PM2.5 forecast for {day}, µg/m³ (CAMS model through Open-Meteo, not a measurement)\n")
        print(bars(values))
        print(f"\nLowest forecast hour: {pick(values)}:00. {NOT_ADVICE}")
        return
    e = replay(pd.read_csv(data / "evenings.csv.gz"))
    days = sorted(e["date"].unique())
    day = args.date or days[-1]
    if day not in days:
        raise ValueError(f"no complete evening for {day}; the bundled year runs from {days[0]} to {days[-1]}")
    row = e[(e["date"] == day) & (e["model"] == "ridge")].iloc[0]
    print(f"{day}, Wanshouxigong station, Beijing. Forecast made at 15:00, PM2.5 in µg/m³\n")
    print(bars({h: row[f"f{h}"] for h in range(17, 22)}, {h: row[f"m{h}"] for h in range(17, 22)}))
    print(f"\nOver {len(days)} evenings, average measured PM2.5 in the hour you run:")
    first = e[e["model"] == "ridge"]
    for h in (17, 18):
        print(f"  {f'always {h}:00':<34}{first[f'fixed_{h}'].mean():6.1f}")
    for m, g in e.groupby("model"):
        print(f"  {'hour picked by ' + m:<34}{g['picked'].mean():6.1f}")
    print(f"  {'best hour, known only afterwards':<34}{first['best'].mean():6.1f}")
    print(f"\n{NOT_ADVICE}")


if __name__ == "__main__":
    sys.exit(main())

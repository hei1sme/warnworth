"""When should I run this evening? A research illustration, not health advice."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

import pandas as pd

HOURS = [17, 18, 19, 20, 21]
NOT_ADVICE = "Research illustration, not health advice. Outdoor values, not what one person breathes."


def pick(values: dict[int, float]) -> int:
    """The hour with the lowest forecast; the earliest one if several tie."""
    return min(values, key=lambda h: (values[h], h))


def replay(evenings: pd.DataFrame) -> pd.DataFrame:
    """Score every evening: measured value in the picked hour against fixed hours, an average hour and the best hour.

    `evenings` has one row per site, date and model with forecasts f17..f21 and measured m17..m21.
    """
    e = evenings.dropna().copy()
    f, m = e[[f"f{h}" for h in HOURS]].to_numpy(), e[[f"m{h}" for h in HOURS]].to_numpy()
    e["picked"] = m[range(len(e)), f.argmin(1)]
    e["fixed_17"], e["fixed_18"], e["average_hour"], e["best"] = m[:, 0], m[:, 1], m.mean(1), m.min(1)
    e["hour"] = [HOURS[i] for i in f.argmin(1)]
    return e


def live(lat: float, lon: float) -> tuple[str, dict[int, float]]:
    """Today's evening hours from the free Open-Meteo air-quality API (a CAMS model forecast, not a measurement)."""
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "hourly": "pm2_5", "timezone": "auto",
                                "forecast_days": 1})
    with urllib.request.urlopen("https://air-quality-api.open-meteo.com/v1/air-quality?" + q, timeout=20) as r:
        h = json.load(r)["hourly"]
    got = {int(t[11:13]): v for t, v in zip(h["time"], h["pm2_5"]) if v is not None}
    values = {k: got[k] for k in HOURS if k in got}
    if not values:
        raise ValueError("the service returned no evening values for this place")
    return h["time"][0][:10], values


def bars(values: dict[int, float], measured: dict[int, float] | None = None) -> str:
    best, top = pick(values), max(values.values())
    out = []
    for h, v in values.items():
        line = f"  {h}:00  {'█' * max(1, round(24 * v / top)):<24} {v:6.1f}"
        if measured:
            line += f"   measured {measured[h]:6.1f}"
        out.append(line + ("   <- lowest forecast" if h == best else ""))
    return "\n".join(out)

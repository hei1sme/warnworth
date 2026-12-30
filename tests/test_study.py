"""The study sums scores by week for the bootstrap. Those sums must equal the library and a slow plain version."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "study"))
evaluate = pytest.importorskip("evaluate")
from warnworth.core import Rules, issue, risk, score  # noqa: E402

H = 12


def slow(y, limit, warned, rules):
    """Written from docs/PROTOCOL.md without using the library."""
    total = covered = 0.0
    for t, v in enumerate(y):
        if v > limit:
            total += v - limit
            if any(w + rules.notice <= t <= w + rules.horizon for w in warned):
                covered += v - limit
    false = sum(all(not y[u] >= limit for u in range(w + 1, min(len(y), w + rules.horizon + 1))) for w in warned)
    events, t = [], 0
    hot = [i for i, v in enumerate(y) if v >= limit]
    for i in hot:
        if events and i - events[-1][1] - 1 < rules.join_gap:
            events[-1][1] = i
        else:
            events.append([i, i])
    events = [e for e in events if e[1] - e[0] + 1 >= rules.min_length]
    lead = []
    for a, _ in events:
        ok = [a - w for w in warned if rules.notice <= a - w <= rules.horizon]
        lead.append(max(ok, default=0))
    return covered / total, len(events), sum(x == 0 for x in lead), sum(lead) / len(lead), false


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("notice", [1, 3, 6])
def test_three_implementations_agree(seed, notice):
    rng = np.random.default_rng(seed)
    n, rules = 168 * 5 + 24, Rules(horizon=H, notice=notice)
    y = np.convolve(rng.normal(size=n + 9), np.ones(10) / 3, "valid") + 5
    y[rng.random(n) < 0.03] = np.nan
    limit = np.nanquantile(y, 0.9)
    f = np.repeat(np.nan_to_num(y, nan=5.0)[:, None], H, 1) + rng.normal(0, 0.4, (n, H))
    warned = issue(risk(f, limit), 0.95, rules.silence)
    a = score(y, limit, warned, rules)
    b = {k: float(v) for k, v in evaluate.measures(evaluate.weekly(y, f, limit, warned, rules).sum(0)).items()}
    c = slow(y, limit, list(warned), rules)
    assert (a.exposure_covered, a.events, a.missed, a.mean_lead, a.false_warnings) == pytest.approx(c)
    assert b["exposure_covered"] == pytest.approx(c[0]) and b["mean_lead_h"] == pytest.approx(c[3])
    assert b["burden"] == pytest.approx(a.burden) and b["false_share"] == pytest.approx(a.false_share)
    err = [(f[t, h - 1] - y[t + h]) / limit for t in range(n) for h in range(1, H + 1) if t + h < n and y[t + h] == y[t + h]]
    assert b["rmse"] == pytest.approx(np.sqrt(np.mean(np.square(err))))


def test_forecast_inputs_never_look_ahead():
    """Changing the future must not change any forecast input except the calendar."""
    forecast = pytest.importorskip("forecast")
    v = np.arange(400.0)
    for h in range(1, H + 1):
        for k in [*forecast.LAGS, 24 - h, 168 - h]:
            col = forecast.back(v, k)
            assert np.nanmax(col - v) <= 0

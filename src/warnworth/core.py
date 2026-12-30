"""Definitions: warnings, events, exposure. One site, hourly (or any even) steps.

`y[t]` is the measured value at step t (NaN if missing). A warning issued at t may use y up to and including t.
It protects steps t+notice .. t+horizon.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class Rules:
    """What counts as a warning, an event and enough notice. All times are in steps."""

    horizon: int = 12
    notice: int = 3
    join_gap: int = 3
    min_length: int = 2

    def __post_init__(self):
        if not 1 <= self.notice <= self.horizon:
            raise ValueError("notice must be between 1 and horizon")
        if self.join_gap < 1 or self.min_length < 1:
            raise ValueError("join_gap and min_length must be at least 1")

    @property
    def silence(self) -> int:
        """Steps from one warning to the next one allowed, so that renewed warnings protect without a gap."""
        return self.horizon - self.notice + 1


@dataclass(frozen=True)
class Score:
    warnings: int
    burden: float  # warnings per 30 observed days
    exposure: float
    exposure_covered: float  # share, NaN if there was no exposure
    events: int
    missed: int
    event_recall: float
    mean_lead: float  # steps; a missed event counts as 0
    false_warnings: int
    false_share: float

    def as_dict(self) -> dict:
        return asdict(self)


def risk(forecast: np.ndarray, limit: float) -> np.ndarray:
    """Highest forecast in the window over the limit. `forecast` is (issue steps, horizons)."""
    f = np.asarray(forecast, float)
    out = np.full(len(f), np.nan)
    ok = ~np.isnan(f).all(axis=1)
    out[ok] = np.nanmax(f[ok], axis=1) / limit
    return out


def issue(risk_values: np.ndarray, trigger: float, silence: int) -> np.ndarray:
    """Steps at which a warning goes out. A NaN risk never warns."""
    r = np.asarray(risk_values, float)
    candidates = np.flatnonzero(np.nan_to_num(r, nan=-np.inf) >= trigger)
    out, i = [], 0
    while i < len(candidates):
        t = int(candidates[i])
        out.append(t)
        i = int(np.searchsorted(candidates, t + silence))
    return np.asarray(out, dtype=int)


def find_events(y: np.ndarray, limit: float, rules: Rules = Rules()) -> list[tuple[int, int]]:
    """(first, last) step of each event. Runs fewer than `join_gap` steps apart are one event."""
    hot = np.flatnonzero(np.nan_to_num(np.asarray(y, float), nan=-np.inf) >= limit)
    if not len(hot):
        return []
    cut = np.flatnonzero(np.diff(hot) > rules.join_gap)
    first = hot[np.r_[0, cut + 1]]
    last = hot[np.r_[cut, len(hot) - 1]]
    return [(int(a), int(b)) for a, b in zip(first, last) if b - a + 1 >= rules.min_length]


def protected(warned: np.ndarray, n: int, rules: Rules = Rules()) -> np.ndarray:
    """True for each step that some warning announced at least `notice` steps ahead."""
    mark = np.zeros(n + 1, int)
    w = np.asarray(warned, int)
    np.add.at(mark, np.minimum(w + rules.notice, n), 1)
    np.add.at(mark, np.minimum(w + rules.horizon + 1, n), -1)
    return np.cumsum(mark)[:n] > 0


def excess(y: np.ndarray, limit: float) -> np.ndarray:
    """Amount above the limit; missing steps count as zero."""
    return np.nan_to_num(np.clip(np.asarray(y, float) - limit, 0, None), nan=0.0)


def leads(events: list[tuple[int, int]], warned: np.ndarray, rules: Rules = Rules()) -> np.ndarray:
    """Notice before each event: steps from the first warning in [start-horizon, start-notice], else 0."""
    w = np.sort(np.asarray(warned, int))
    out = np.zeros(len(events), int)
    for k, (start, _) in enumerate(events):
        i = int(np.searchsorted(w, start - rules.horizon))
        if i < len(w) and w[i] <= start - rules.notice:
            out[k] = start - w[i]
    return out


def is_false(warned: np.ndarray, y: np.ndarray, limit: float, rules: Rules = Rules()) -> np.ndarray:
    """True for a warning with no step at or above the limit in its window."""
    hot = np.nan_to_num(np.asarray(y, float), nan=-np.inf) >= limit
    total = np.r_[0, np.cumsum(hot)]
    w = np.asarray(warned, int)
    a = np.minimum(w + 1, len(hot))
    b = np.minimum(w + rules.horizon + 1, len(hot))
    return total[b] - total[a] == 0


def score(y: np.ndarray, limit: float, warned: np.ndarray, rules: Rules = Rules(), steps_per_day: int = 24) -> Score:
    y = np.asarray(y, float)
    observed_days = np.isfinite(y).sum() / steps_per_day
    if observed_days == 0:
        raise ValueError("no measured values")
    ex = excess(y, limit)
    total = float(ex.sum())
    events = find_events(y, limit, rules)
    lead = leads(events, warned, rules)
    missed = int((lead == 0).sum())
    false = int(is_false(warned, y, limit, rules).sum())
    n = len(warned)
    return Score(
        warnings=n,
        burden=30 * n / observed_days,
        exposure=total,
        exposure_covered=float(ex[protected(warned, len(y), rules)].sum() / total) if total > 0 else float("nan"),
        events=len(events),
        missed=missed,
        event_recall=1 - missed / len(events) if events else float("nan"),
        mean_lead=float(lead.mean()) if events else float("nan"),
        false_warnings=false,
        false_share=false / n if n else float("nan"),
    )


def trigger_for_budget(
    risk_values: np.ndarray, observed_steps: int, budget: float, rules: Rules = Rules(), steps_per_day: int = 24,
    grid: int = 400,
) -> float:
    """Lowest trigger whose burden stays at or under `budget` warnings per 30 observed days.

    Candidate triggers are `grid` quantiles of the risk itself, plus infinity (never warn). Scanning goes down
    from the top and stops at the first trigger that breaks the budget, because lower ones only warn more.
    """
    r = np.asarray(risk_values, float)
    r = r[np.isfinite(r)]
    allowed = budget * observed_steps / steps_per_day / 30
    best = float("inf")
    if not len(r):
        return best
    for q in np.unique(np.quantile(r, 1 - np.geomspace(1 / len(r), 1, grid), method="nearest"))[::-1]:
        if len(issue(risk_values, q, rules.silence)) > allowed:
            break
        best = float(q)
    return best

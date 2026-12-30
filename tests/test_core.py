"""Every expected number here was worked out by hand; the working is in the comments."""

import math

import numpy as np
import pytest

from warnworth.core import (
    Rules,
    excess,
    find_events,
    is_false,
    issue,
    leads,
    protected,
    risk,
    score,
    trigger_for_budget,
)

R = Rules(horizon=4, notice=2, join_gap=2, min_length=2)  # silence = 4 - 2 + 1 = 3


def test_silence_leaves_no_gap():
    assert R.silence == 3
    # warnings at 0 and 3 protect 2..4 and 5..7
    assert np.flatnonzero(protected([0, 3], 10, R)).tolist() == [2, 3, 4, 5, 6, 7]


def test_issue_skips_silenced_steps_and_missing_risk():
    r = [0, 1, 1, 1, 1, np.nan, 1, 0, 1]
    # 1 fires, 2-3 silent, 4 fires, 5-6 silent, 8 fires
    assert issue(r, 1, 3).tolist() == [1, 4, 8]


def test_risk_is_window_maximum_over_limit():
    f = [[5, 20], [np.nan, 10], [np.nan, np.nan]]
    out = risk(f, 10)
    assert out[:2].tolist() == [2.0, 1.0] and math.isnan(out[2])


def test_events_join_short_gaps_and_drop_single_steps():
    #    0  1  2  3  4  5  6  7  8  9
    y = [0, 9, 9, 0, 9, 0, 0, 0, 9, 0]
    # 1-2 and 4 are 2 apart -> joined as 1..4. Step 8 stands alone -> dropped.
    assert find_events(y, 5, R) == [(1, 4)]


def test_protected_is_cut_at_the_end():
    assert np.flatnonzero(protected([7], 10, R)).tolist() == [9]
    assert not protected([9], 10, R).any()


def test_leads_need_enough_notice():
    ev = [(10, 12)]
    assert leads(ev, [6], R).tolist() == [4]   # exactly the horizon
    assert leads(ev, [8], R).tolist() == [2]   # exactly the notice
    assert leads(ev, [9], R).tolist() == [0]   # too late
    assert leads(ev, [5], R).tolist() == [0]   # window ended before the event
    assert leads(ev, [5, 7], R).tolist() == [3]


def test_false_warning_has_quiet_window():
    y = [0, 0, 0, 0, 0, 9, 0, 0, 0, 0, 0, 0]
    # 0 looks at 1-4: quiet. 1 looks at 2-5: hit. 5 looks at 6-9: quiet (its own step does not count).
    assert is_false([0, 1, 5], y, 5, R).tolist() == [True, False, True]


def test_whole_score_by_hand():
    #    0  1  2  3   4   5  6  7  8  9 10 11
    y = [0, 0, 0, 7, 15, 11, 0, 0, 0, 0, 6, 6]
    # limit 5: excess 2, 10, 6 at 3-5 and 1, 1 at 10-11 -> 20. Events 3..5 and 10..11.
    # warning at 2 protects 4..6 -> 16 of 20 covered, but gives only 1 step before event one -> missed.
    # warning at 6 protects 8..10 -> 1 more -> 17/20; 4 steps before event two -> warned, lead 4.
    s = score(y, 5, np.array([2, 6]), R, steps_per_day=12)
    assert s.exposure == 20
    assert s.exposure_covered == pytest.approx(17 / 20)
    assert (s.events, s.missed, s.event_recall, s.mean_lead) == (2, 1, 0.5, 2.0)
    assert (s.false_warnings, s.burden) == (0, 60.0)  # 2 warnings in 1 observed day


def test_missing_values_do_not_count():
    y = [np.nan, np.nan, 8, 8, np.nan, 0]
    assert excess(y, 5).sum() == 6
    s = score(y, 5, np.array([0]), R, steps_per_day=3)
    assert s.burden == 30.0  # 1 warning in 3 observed steps = 1 day


def test_no_warning_and_no_exposure():
    s = score([1, 1, 1], 5, np.array([], int), R)
    assert s.burden == 0 and math.isnan(s.exposure_covered) and math.isnan(s.false_share)


def test_trigger_is_the_lowest_inside_the_budget():
    r = np.zeros(300)
    r[[10, 100, 200]] = [3, 2, 1]
    # 300 steps at 10 per day = 30 days. Budget 2 -> trigger 2 (two warnings); budget 0.5 -> never warn.
    assert trigger_for_budget(r, 300, 2, R, steps_per_day=10) == 2
    assert trigger_for_budget(r, 300, 0.5, R, steps_per_day=10) == math.inf


def test_budget_holds_on_random_risk():
    rng = np.random.default_rng(0)
    for budget in (1, 5, 20):
        r = np.convolve(rng.normal(size=2400), np.ones(6) / 6, "same")
        t = trigger_for_budget(r, 2400, budget, R)
        n = len(issue(r, t, R.silence))
        assert n <= budget * 100 / 30
        assert n >= 0.5 * budget * 100 / 30


def test_rules_reject_nonsense():
    with pytest.raises(ValueError):
        Rules(horizon=3, notice=4)

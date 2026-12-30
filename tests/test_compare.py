import json
import re

import numpy as np
import pandas as pd
import pytest

from warnworth import Rules, compare
from warnworth.cli import main
from warnworth.compare import read_forecast, read_measured
from warnworth.evening import pick, replay

T = 24 * 7 * 8


@pytest.fixture
def world():
    """Bumps above 10 every 3 days. `sharp` sees them coming; `flat` has a small error most of the time but no bumps."""
    rng = np.random.default_rng(1)
    t = pd.date_range("2024-01-01", periods=T, freq="h", name="time")
    y = 2 + rng.normal(0, 0.1, T)
    for a in range(40, T - 20, 72):
        y[a:a + 6] = 20 + rng.integers(0, 9)
    ahead = np.full((T, 12), np.nan)
    for h in range(1, 13):
        ahead[: T - h, h - 1] = y[h:]
    truth = np.nan_to_num(ahead, nan=2.0)
    return pd.DataFrame({"s": y}, index=t), truth


def test_perfect_forecast_covers_everything_and_useless_one_does_not(world):
    m, truth = world
    noise = np.random.default_rng(2).uniform(0, 1, truth.shape)
    r = compare(m, {"perfect": {"s": truth}, "noise": {"s": noise}}, {"s": 10}, Rules(), budget=25)
    a, b = r["curve"]["perfect"][25], r["curve"]["noise"][25]
    assert a["exposure_covered"] == 1 and a["missed"] == 0
    assert b["exposure_covered"] < 0.8
    assert r["verdict"]["kind"] == "agree" and r["verdict"]["covers_more"] == "perfect"


def test_a_warning_can_come_too_early_to_be_cheap(world):
    """Known limit of the score. A perfect forecast warns 12 hours ahead, so each 6-hour event needs a second
    warning. With about one warning per event allowed, it cannot cover everything."""
    m, truth = world
    r = compare(m, {"perfect": {"s": truth}, "again": {"s": truth}}, {"s": 10}, Rules(), budget=12)
    assert 0.4 < r["curve"]["perfect"][12]["exposure_covered"] < 0.7


def test_rankings_can_disagree(world):
    """A forecast that is always 8 too high has a worse error than a flat one, and still warns perfectly."""
    m, truth = world
    flat = np.random.default_rng(3).normal(3.5, 0.01, truth.shape)
    r = compare(m, {"flat": {"s": flat}, "shifted": {"s": truth + 8}}, {"s": 10}, Rules(), budget=12)
    assert r["error"]["flat"]["rmse"] < r["error"]["shifted"]["rmse"]
    assert r["verdict"]["kind"] == "disagree" and r["verdict"]["covers_more"] == "shifted"


def test_same_forecast_twice_is_not_separated(world):
    m, truth = world
    r = compare(m, {"a": {"s": truth}, "b": {"s": truth}}, {"s": 10}, Rules())
    assert r["difference"]["b_minus_a"] == 0 and r["verdict"]["kind"] == "not separated"


def test_steps_with_only_one_forecast_are_ignored(world):
    m, truth = world
    half = truth.copy()
    half[: T // 2] = np.nan
    r = compare(m, {"a": {"s": truth}, "b": {"s": half}}, {"s": 10}, Rules())
    assert r["curve"]["a"][10] == r["curve"]["b"][10]


def test_files_and_page(world, tmp_path, capsys):
    m, truth = world
    m.reset_index().melt("time", var_name="site", value_name="value").to_csv(tmp_path / "m.csv", index=False)
    for name, f in {"a": truth, "b": truth * 0.5}.items():
        d = pd.DataFrame(f, columns=[f"h{h}" for h in range(1, 13)])
        d.insert(0, "site", "s"), d.insert(1, "issued", m.index)
        d.to_csv(tmp_path / f"{name}.csv", index=False)
    args = ["compare", *(str(tmp_path / x) for x in ("m.csv", "a.csv", "b.csv")), "--limit", "10"]
    page = tmp_path / "p.html"
    assert main([*args, "--names", "</script><b>", "b", "--html", str(page), "--json", str(tmp_path / "r.json")]) == 0
    text = page.read_text()
    assert "@@" not in text and text.count("</script>") == 2
    assert "http" not in text.replace("http://www.w3.org/2000/svg", "")  # nothing is loaded from the network
    json.loads(re.search(r'id="data">(.*?)</script>', text, re.S)[1])
    assert json.loads((tmp_path / "r.json").read_text())["budget"] == 10
    assert main([*args, "--names", "x", "x"]) == 1
    assert "different names" in capsys.readouterr().err
    (tmp_path / "bad.csv").write_text("site,issued,h2\ns,2024-01-01,1\n")
    with pytest.raises(ValueError, match="h1, h2"):
        read_forecast(tmp_path / "bad.csv", read_measured(tmp_path / "m.csv"))


def test_bundled_commands_run(capsys):
    assert main(["example"]) == 0
    assert "Exposure covered" in capsys.readouterr().out
    assert main(["evening", "--date", "2016-12-19"]) == 0
    assert "not health advice" in capsys.readouterr().out
    assert main(["evening", "--date", "1999-01-01"]) == 1


def test_evening_by_hand():
    assert pick({17: 5, 18: 3, 19: 3}) == 18
    forecast, measured = [9, 8, 1, 7, 6], [10, 20, 30, 40, 50]
    e = pd.DataFrame([{f"{k}{h}": v[h - 17] for k, v in (("f", forecast), ("m", measured)) for h in range(17, 22)}])
    r = replay(e).iloc[0]
    assert (r.hour, r.picked, r.fixed_17, r.fixed_18, r.average_hour, r.best) == (19, 30, 10, 20, 30, 10)

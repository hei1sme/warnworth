"""Everything PROTOCOL.md fixes in advance."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK, RESULTS = ROOT / "data/work", ROOT / "results"
H = 12
SPLITS = {  # train start, validation start, test start, end (exclusive)
    "air": ("2013-03-01", "2015-03-01", "2016-03-01", "2017-03-01"),
    "power": ("2012-01-01", "2013-01-01", "2014-01-01", "2015-01-01"),
    "river": ("2021-01-01", "2023-01-01", "2024-01-01", "2025-01-01"),
}
MODELS = ["persistence", "same_hour_yesterday", "same_hour_last_week", "climatology", "damped_persistence",
          "ridge", "boosting_mse", "boosting_mae", "boosting_q90"]
BUDGET, LIMIT_Q, SEED, DRAWS = 10, 0.95, 2026, 2000


def held_out(sites):
    return list(sites)[-(len(sites) // 3):]

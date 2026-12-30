"""Train the nine models and store 12-hour forecasts for validation and test: data/work/<domain>_forecasts.npz."""

import sys
import time

import numpy as np
import pandas as pd
from settings import LIMIT_Q, MODELS, SEED, SPLITS, WORK, H, held_out
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

LAGS = [0, 1, 2, 3, 5, 8, 11, 23]


def back(x, k):
    """x shifted so that row t holds x[t-k]; negative k looks ahead and is used for targets only."""
    out = np.full(len(x), np.nan)
    if k >= 0:
        out[k:] = x[: len(x) - k]
    else:
        out[:k] = x[-k:]
    return out


def main(domain):
    start = time.time()
    y = pd.read_csv(WORK / f"{domain}.csv.gz", index_col=0, parse_dates=True)
    t0, t1, t2, t3 = (pd.Timestamp(s) for s in SPLITS[domain])
    train = (y.index >= t0) & (y.index < t1)
    out_rows = np.flatnonzero((y.index >= t1) & (y.index < t3))
    limit = y[train].quantile(LIMIT_Q)
    sites, new = list(y.columns), held_out(y.columns)
    how = np.asarray(y.index.day_of_week * 24 + y.index.hour)
    x = {s: (y[s] / limit[s]).ffill().to_numpy() for s in sites}  # last known value, never a future one
    clim = {}
    for s in sites:
        m = (y[s][train] / limit[s]).groupby(how[train]).mean().reindex(range(168))
        clim[s] = m.fillna(m.mean()).to_numpy()[how]
    pred = {m: np.full((len(sites), len(out_rows), H), np.nan, "float32") for m in MODELS}

    for h in range(1, H + 1):
        F, T = {}, {}
        for s in sites:
            v, c = x[s], clim[s]
            roll = pd.Series(v).rolling
            now = pd.DatetimeIndex(y.index + pd.Timedelta(hours=h))
            F[s] = np.column_stack(
                [back(v, k) for k in LAGS]
                + [back(v, 24 - h), back(v, 168 - h), roll(24).mean(), roll(24).max(), roll(168).mean(),
                   back(c, 168 - h), c, np.sin(2 * np.pi * now.hour / 24), np.cos(2 * np.pi * now.hour / 24),
                   now.day_of_week >= 5, np.sin(2 * np.pi * now.day_of_year / 365), np.cos(2 * np.pi * now.day_of_year / 365)])
            T[s] = back((y[s] / limit[s]).to_numpy(), -h)
        # targets must also lie inside the training years
        rows = train & (np.arange(len(y)) + h < train.sum())
        Xa, ya = [], []
        for s in sites:
            if s not in new:
                ok = rows & np.isfinite(T[s]) & np.isfinite(F[s]).all(axis=1)
                Xa.append(F[s][ok]), ya.append(T[s][ok])
        X, Y = np.concatenate(Xa), np.concatenate(ya)
        c_next, c_now, last = X[:, 13], X[:, 14], X[:, 0]
        phi = float(((last - c_now) @ (Y - c_next)) / ((last - c_now) @ (last - c_now)))
        boost = dict(max_iter=200, learning_rate=0.08, max_leaf_nodes=31, min_samples_leaf=100, random_state=SEED)
        fitted = {
            "ridge": make_pipeline(StandardScaler(), Ridge(1.0)),
            "boosting_mse": HistGradientBoostingRegressor(**boost),
            "boosting_mae": HistGradientBoostingRegressor(loss="absolute_error", **boost),
            "boosting_q90": HistGradientBoostingRegressor(loss="quantile", quantile=0.9, **boost),
        }
        for m in fitted.values():
            m.fit(X, Y)
        for i, s in enumerate(sites):
            Z = F[s][out_rows]
            pred["persistence"][i, :, h - 1] = Z[:, 0]
            pred["same_hour_yesterday"][i, :, h - 1] = Z[:, 8]
            pred["same_hour_last_week"][i, :, h - 1] = Z[:, 9]
            pred["climatology"][i, :, h - 1] = Z[:, 13]
            pred["damped_persistence"][i, :, h - 1] = Z[:, 13] + phi * (Z[:, 0] - Z[:, 14])
            for name, m in fitted.items():
                pred[name][i, :, h - 1] = m.predict(Z)
        print(f"{domain} h={h} rows={len(Y)} phi={phi:.2f} {time.time() - start:.0f}s", flush=True)
    for m in MODELS:
        assert np.isfinite(pred[m]).all(), m
    np.savez(WORK / f"{domain}_forecasts.npz", **pred, first=str(y.index[out_rows[0]]))


if __name__ == "__main__":
    for d in sys.argv[1:]:
        main(d)

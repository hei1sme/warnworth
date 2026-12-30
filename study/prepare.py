"""Turn the raw downloads into hourly tables: data/work/<domain>.csv.gz, one column per site."""

import gzip
import io
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, WORK = ROOT / "data/raw", ROOT / "data/work"
UCI = "https://archive.ics.uci.edu/static/public/"
USGS = "https://waterservices.usgs.gov/nwis/"
STATES = ["VT", "PA", "NC", "GA", "OH", "IL", "MO", "TX", "CO", "OR", "WA", "CA"]


def fetch(url: str, path: Path) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, path)
    return path


def air() -> pd.DataFrame:
    z = zipfile.ZipFile(fetch(UCI + "501/beijing+multi+site+air+quality+data.zip", RAW / "air/a.zip"))
    inner = zipfile.ZipFile(io.BytesIO(z.read("PRSA2017_Data_20130301-20170228.zip")))
    out = {}
    for name in sorted(n for n in inner.namelist() if n.endswith(".csv")):
        d = pd.read_csv(inner.open(name))
        out[d["station"].iloc[0]] = pd.Series(d["PM2.5"].values, pd.to_datetime(d[["year", "month", "day", "hour"]]))
    return pd.DataFrame(out).sort_index()


def power() -> pd.DataFrame:
    z = zipfile.ZipFile(fetch(UCI + "321/electricityloaddiagrams20112014.zip", RAW / "power/p.zip"))
    parts = []
    with z.open("LD2011_2014.txt") as f:
        for c in pd.read_csv(f, sep=";", decimal=",", index_col=0, chunksize=20000):
            c.index = pd.to_datetime(c.index) - pd.Timedelta("15min")  # stamps mark the end of a quarter hour
            parts.append(c[c.index >= "2012-01-01"].astype("float32"))
    q = pd.concat(parts)
    h = q.groupby(q.index.floor("h")).mean()
    h = h[(h.index >= "2012-01-01") & (h.index < "2015-01-01")]
    full = h.columns[(h > 0).all()]
    return h[np.random.default_rng(2026).choice(full, 24, replace=False)].round(3)


class NoData(Exception):
    pass


def rdb(url: str) -> pd.DataFrame:
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "warnworth-study"})
    for wait in (5, 15, 30, 60, 120, None):
        try:
            with urllib.request.urlopen(req, timeout=170) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            # 404 means the gauge has no data. Anything else is the server's trouble and says nothing about the gauge.
            if getattr(e, "code", None) == 404:
                raise NoData from e
            if wait is None:
                raise
            time.sleep(wait)
    lines = [x for x in body.decode().splitlines() if x and x[0] != "#"]
    return pd.read_csv(io.StringIO("\n".join([lines[0], *lines[2:]])), sep="\t", dtype=str)


def gauge(state: str) -> pd.Series:
    s = rdb(f"{USGS}site/?format=rdb&stateCd={state}&siteType=ST&siteStatus=active&hasDataTypeCd=iv"
            "&parameterCd=00060&siteOutput=expanded")
    area = pd.to_numeric(s["drain_area_va"], errors="coerce")
    for no in sorted(s["site_no"][(area >= 200) & (area <= 2000)]):
        cache = RAW / f"river/{no}.csv.gz"
        if not cache.exists():
            years, seen = [], []
            for y in range(2021, 2025):
                try:
                    d = rdb(f"{USGS}iv/?format=rdb&sites={no}&parameterCd=00060&startDT={y}-01-01&endDT={y}-12-31")
                except NoData:
                    seen.append((state, no, y, 0.0))
                    break
                col = [c for c in d.columns if c.endswith("_00060")]
                if not col:
                    seen.append((state, no, y, 0.0))
                    break
                v = pd.to_numeric(d[col[0]], errors="coerce")
                t = pd.to_datetime(d["datetime"])  # local clock time of the gauge
                h = v.where(v >= 0).groupby(t.dt.floor("h")).mean()
                h = h.reindex(pd.date_range(f"{y}-01-01", f"{y + 1}-01-01", freq="h", inclusive="left"))
                seen.append((state, no, y, round(float(h.notna().mean()), 4)))
                if h.notna().mean() < 0.95:
                    break
                years.append(h)
            cache.parent.mkdir(parents=True, exist_ok=True)
            (pd.concat(years) if len(years) == 4 else pd.Series(dtype=float)).to_csv(cache, header=["v"])
            pd.DataFrame(seen, columns=["state", "gauge", "year", "hours_present"]).to_csv(
                RAW / f"river/{no}.why.csv", index=False)
        got = pd.read_csv(cache, index_col=0, parse_dates=True)["v"]
        if len(got):
            return got.rename(f"{state}-{no}")
    raise RuntimeError(f"no gauge found in {state}")


def river() -> pd.DataFrame:
    with ThreadPoolExecutor(3) as ex:
        d = pd.concat(ex.map(gauge, STATES), axis=1)
    why = pd.concat(pd.read_csv(f, dtype={"gauge": str}) for f in sorted((RAW / "river").glob("*.why.csv")))
    why["used"] = (why["state"] + "-" + why["gauge"]).isin(d.columns)
    why.to_csv(ROOT / "results/river_gauges_tried.csv", index=False)
    return d


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:]:
        d = {"air": air, "power": power, "river": river}[name]()
        d.index.name = "time"
        d.to_csv(WORK / f"{name}.csv.gz")
        print(name, d.shape, d.index[0], d.index[-1], "missing %.1f%%" % (100 * d.isna().mean().mean()))
        print(" ", *d.columns)

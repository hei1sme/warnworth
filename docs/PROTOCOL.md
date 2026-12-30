# Protocol

Written on 30 December 2026, before any model was trained or scored. What had been seen by then: the dataset pages,
file lists and column names. Later changes are listed at the end with their reason; the text above them is not edited.

## Question

Does the forecasting model with the lowest error also give the best warnings, and how often do the two rankings
disagree?

The idea that accuracy and value are different things is old (Murphy 1993; Murphy and Ehrendorfer 1987). We do not
test whether they *can* differ. We measure how often they do, and what it costs, when ordinary models forecast
ordinary hourly series.

## Data

| Domain | Source and licence | Sites | Train | Validation | Test |
|---|---|---|---|---|---|
| Air (PM2.5, µg/m³) | UCI 501, Beijing Multi-Site Air Quality, CC BY 4.0 | all 12 | 2013-03-01 to 2015-02-28 | to 2016-02-29 | to 2017-02-28 |
| Power (kW) | UCI 321, ElectricityLoadDiagrams20112014, CC BY 4.0 | 24 clients | 2012 | 2013 | 2014 |
| River (ft³/s) | USGS NWIS instantaneous discharge, US public domain | 12 gauges | 2021–2022 | 2023 | 2024 |

- **Power clients:** 24 drawn with `numpy.random.default_rng(2026)` from the clients with no zero hourly mean in
  2012–2014.
- **River gauges:** one in each of VT, PA, NC, GA, OH, IL, MO, TX, CO, OR, WA, CA. In each state: active stream gauge
  with instantaneous discharge, drainage area 200–2,000 square miles; the lowest site number with at least 95% of
  hours present in every year 2021–2024.
- **Held-out sites:** the last third of the sites in each domain, in sorted order for air and river and in drawing
  order for power (4, 8 and 4 sites). Learned models never train on them. Such a site still uses its own past for its
  limit, scale and climatology, as a new customer with a history would.
- **Held-out domain:** river. Its data are downloaded, and its results computed, only after the air and power results
  are committed. No choice may change in between.
- Series are hourly means. Missing hours are never scored. Model inputs carry the last known value forward.

## Definitions

A site has hourly values `y` and a limit `L`. **`L` is the 95th percentile of the site's training values.**
At hour `t` a model has seen `y` up to `t` and forecasts hours `t+1 … t+H`, with **`H = 12`**.

- **Risk:** the highest forecast in the window divided by `L`.
- **Warning:** issued at `t` when the risk reaches the trigger and no earlier warning is still silencing new ones.
- **Notice `m = 3` hours:** the time people need to act. A warning at `t` protects hours `t+m … t+H`. The next one can
  come at `t+H−m+1`, so repeated warnings protect without a gap.
- **Burden:** warnings per 30 observed days. Every warning counts, also one that renews an earlier one.
- **Exposure:** the sum of `y − L` over hours above the limit. **Exposure covered** is the share of it that falls in
  protected hours. This is the main warning score.
- **Event:** hours at or above `L`, joined when fewer than 3 hours apart, lasting at least 2 hours.
- **Missed event:** no warning was issued between `m` and `H` hours before it began.
- **Lead time:** hours from the first such warning to the start. A missed event counts as 0.
- **False warning:** no hour at or above `L` in its 12 hours.
- **Error:** RMSE over all issue hours and all 12 horizons, in units of `L`. MAE is a secondary measure.

## Models

Persistence; same hour yesterday; same hour last week; climatology (hour-of-week mean, training years); damped
persistence towards climatology; ridge regression; gradient boosting with squared error, with absolute error, and for
the 90% quantile. One model per horizon, pooled over the training sites, inputs from the series and the calendar only.
Settings are fixed in advance and not tuned. The quantile model is a poor point forecast on purpose, so main results are
also shown without it.

## Fair comparison of warnings

1. **Equal burden (primary).** For each model and site, the lowest trigger that keeps the test burden at or under
   **10 warnings per 30 days**. It uses the test period to set the trigger, in the same way for every model, as
   "precision at fixed recall" does. It asks what a forecast is worth, not how well its trigger was set.
2. **Deployed.** The trigger is set the same way on validation data and then used on test. Burden may drift; we report it.
3. **Plain rule.** Warn when the forecast itself reaches the limit (trigger 1).

## Outcomes

A site is scored if its test year has at least 10 events, at least 80% of hours, and at most 30% of hours above the
limit. Excluded sites are listed.

1. **Winner mismatch:** share of sites where the lowest-RMSE model does not cover the most exposure. It is
   **clear** if the gap is at least 5 points and its 95% interval excludes zero.
2. **Pair disagreement:** over all pairs of models at a site, the share where the lower-RMSE model covers less exposure.
   Exact ties count as half. Also for **close pairs** (RMSE within 10%), and the share of pairs in *clear*
   disagreement: both differences have 95% intervals that exclude zero, with opposite signs.
3. **Cost of choosing by error:** choose one model per site on validation by RMSE and one by exposure covered. Compare
   their exposure covered on test at equal burden. This avoids the luck in outcome 1, where the best of nine is picked
   on the same data that scores it.

**Uncertainty.** Paired bootstrap, 2,000 draws. Whole calendar weeks are drawn together for all sites of a domain, because
neighbouring sites share their weather. For domain totals, sites are drawn as well. Triggers stay fixed within the
bootstrap, so the intervals leave out the uncertainty from setting them. No correction for many pairs is made; the share
of clear disagreement expected by chance alone is therefore reported next to the result as a limit, not removed.

**Sensitivity, one change at a time:** budget 5 and 20; notice 1 and 6; limit at the 90th percentile; MAE for RMSE;
event recall and mean lead time for exposure covered; without the quantile model.

**If the rankings mostly agree, that is the result and the headline.**

## Demo

"When should I run this evening?" At 15:00 each day of the air test year, each model forecasts hours 17 to 21. The demo
picks the hour with the lowest forecast. Score: the measured PM2.5 in the picked hour, against always running at 18:00,
a random hour, and the best hour in hindsight. A research illustration, not health advice.

## Changes

All made on 30 December 2026, after the air and power results and before the river results.

1. **Added: noise check** (`study/noise.py`). Outcome 1 alone would have overstated the disagreement, since the best of nine nearly
   tied models changes by luck.
2. **Added: perfect-forecast check** (`study/ceiling.py`). A unit test showed that a perfect forecast does not reach 100%.
3. **Added: "always 17:00"** as a rule in the evening demo. Every model mostly picked 17:00.
4. **Fixed: river download.** A busy server's error was read as "this gauge has no data", which would have picked the wrong gauges. The
   run was stopped, the files were deleted, and the selection was started again with retries,
   later in three-month pieces because the server refused whole years. No river forecast had been made.

5. **Fewer gauges: 10 instead of 12.** The USGS server kept refusing one ten-day piece each for the first candidate gauge in
   Pennsylvania and in Illinois, over 35 minutes of retries. Both states were left out before any river result existed. The held-out third is
   therefore 3 gauges instead of 4.

No definition, model, split, budget or outcome was changed.

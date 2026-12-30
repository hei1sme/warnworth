# Technical report

Numbers and tables on this page are filled in from `results/` by `study/write_docs.py`. The definitions, models and
outcomes were fixed in [PROTOCOL.md](PROTOCOL.md) before any model was trained. Its last section lists every change.

## 1. Question and earlier work

Does the forecasting model with the lowest error also give the best warnings, and how often do the two rankings disagree?

That accuracy and value are different things is well known in weather forecasting (Murphy 1993; Murphy and Ehrendorfer
1987), and people have argued for event measures next to RMSE in other fields (Liemohn et al. 2021). What we wanted to
know is how often the two rankings part among ordinary models on ordinary hourly series, and what that costs.

What we read before building, and what each already does:

| Work | What it covers | What we needed besides |
|---|---|---|
| [`alert_metrics`](https://github.com/ryanfmccullough/alert_metrics) (MIT) | Clinical alerts: burden, matching to events, warning time, refractory period, operating points, patient bootstrap | Size of the exceedance; link to forecast error |
| [`scores`](https://github.com/nci/scores) 2.8.0 (Apache-2.0) | Broad forecast verification: contingency tables, FIRM, warnings on a risk matrix, economic value, block bootstrap | Events that last, silence between warnings, equal burden |
| [Handler et al. 2022](https://doi.org/10.1109/jbhi.2022.3189312) | Utility of repeated predictions and snoozing | Magnitude; forecast ranking |
| [arXiv 2611.09259](https://arxiv.org/abs/2611.09259) | Low blood pressure in surgery: separates burden-forecast skill from episode warnings | Other fields; a count of ranking disagreement |
| [arXiv 2612.02739](https://arxiv.org/abs/2612.02739) | Leaks that survive a time split in warning systems | We use its lesson on decision-time inputs |
| [Tatbul et al. 2018](https://arxiv.org/abs/1803.03639), [Huet et al. 2022](https://doi.org/10.1145/3534678.3539339) | Range-based and distance-based scores for anomaly detection | Notice before the event |
| [Evening Peak](https://doi.org/10.1007/978-981-92-8964-6_70) | Share of exposure above a guideline that daily PM2.5 warnings reach | Hourly warnings, other fields |

We did not find a tool that compares two forecasts by exposure covered at the same number of interruptions. Our search
was short: GitHub, PyPI, arXiv and the web on 30 December 2026. We ran none of
the tools above. For `alert_metrics` and `scores` we read the documentation and the list of functions, for the Evening Peak work its public
repository, and for the other papers mostly the abstract.

`warnworth` shares no code with them. The exposure idea comes from the Evening Peak paper, of which this project's
author is the second author. There, exposure is daily, and a warned day counts as covered. Here it is hourly, and an hour
counts only when the warning came at least three hours earlier.

## 2. Data

| Domain | Period of the test | Sites scored | Left out by the fixed rule |
|---|---|---:|---|
| Air: PM2.5, Beijing | March 2016 to February 2017 | 12 | none |
| Power: load of single clients, Portugal | 2014 | 21 | MT_227: only 5 events; MT_270: only 5 events; MT_256: only 4 events |
| River: discharge, United States | 2024 | 4 | OH-03091500: only 2 events; MO-05498700: only 8 events; TX-07227890: only 7 events; CO-06713000: only 6 events; WA-12021800: only 5 events; CA-10254050: only 8 events |

River was the held-out domain. Its data were downloaded after the air and power results were committed (commit
`802664f`). The gauges that were tried, and how complete each was, are in `results/river_gauges_tried.csv`. Two of the twelve planned
states could not be downloaded. Of the ten gauges left, six had fewer than 10 events in the test year, so river rests on 4 gauges.

## 3. Main result

|  | Air (Beijing PM2.5) | Power (Portuguese clients) | River (US gauges) |
| --- | ---: | ---: | ---: |
| Sites scored | 12 | 21 | 4 |
| Lowest-RMSE model is not the best warner | 11 of 12 | 18 of 21 | 4 of 4 |
| … by a clear margin | 0 of 12 | 3 of 21 | 0 of 4 |
| Exposure covered lost, mean | 0.4 points | 3.0 points | 0.8 points |
| Pairs of models ranked the other way | 22% (16–30%) | 27% (24–33%) | 24% (11–33%) |
| … among pairs with RMSE within 10% | 41% (34–57%) | 38% (27–52%) | 50% (26–69%) |
| Pairs in clear disagreement / clear agreement | 4 / 232 | 68 / 325 | 3 / 77 |

Brackets are 95% bootstrap intervals over weeks and sites. *Clear* means a gap of at least 5 points whose interval
excludes zero.

![Exposure covered by the lowest-RMSE model and by the best model](gap.svg)

How to read it: at 33 of 37 sites, some other model warned better than the one with the lowest RMSE.
On average that model covered 1.9 points more. In 3 sites the gap was clear. Of 1,332 pairs of models,
634 clearly agreed and 75 clearly disagreed; the rest could not be told apart.

The first number needs care. With nine models, several of them nearly tied, some other model will come first by luck.

## 4. How much of it is luck?

**This check was added after we saw the air and power results.** Split the test weeks into two random halves, 500 times, and
rank the models on each half.

|  | Air (Beijing PM2.5) | Power (Portuguese clients) | River (US gauges) |
| --- | ---: | ---: | ---: |
| Warning ranking against itself: different winner | 84% | 75% | 37% |
| Warning ranking against itself: pairs swapped | 24% | 19% | 13% |
| Error ranking against warning ranking: different winner | 91% | 82% | 86% |
| Error ranking against warning ranking: pairs swapped | 24% | 29% | 23% |
| Error ranking against itself: different winner | 27% | 54% | 58% |
| Error ranking against itself: pairs swapped | 5% | 6% | 14% |

Compare the first two rows with the next two. Where error-against-warnings is no higher than warnings-against-itself, the disagreement
can be noise alone. What it shows beyond that is real.

- **Air:** pairs are swapped equally often in both (24% and 24%). We see no sign of real disagreement.
- **Power:** 19% against 29%. Some of it is real.
- **River:** 13% against 23%. More of it seems real, but from 4 gauges and between models that
  cover nearly the same exposure.

In air and power the warning ranking does not even name the same winner in both halves of one year at most sites. Half a year is noisier than a
whole one, so these rates are higher than in section 3.

### The start of an event

With events caught in time as the score, the lowest-RMSE model lost 8.3 points in air, 4.5 in power and 26.1 in
river, clearly at 10 of 37 sites. This was one of the planned sensitivity checks, not the main outcome. Exposure is dominated
by long events, which any model sees once they have begun. Their first hours are where forecasts differ.

## 5. Does choosing by warnings help?

One model per site is chosen on the validation year, then scored on the test year.

|  | Chosen by RMSE | Chosen by warnings | Gain (95% interval) | Same model chosen |
| --- | ---: | ---: | ---: | ---: |
| Air, equal burden | 96.8% | 97.0% | +0.2 (-0.7 to +1.4) points | 0 of 12 sites |
| Power, equal burden | 78.4% | 79.5% | +1.2 (-0.9 to +3.4) points | 7 of 21 sites |
| River, equal burden | 95.8% | 96.3% | +0.5 (+0.0 to +1.5) points | 1 of 4 sites |
| Air, trigger from last year | 97.6% | 97.3% | -0.3 (-1.2 to +1.0) points | 0 of 12 sites |
| Power, trigger from last year | 63.8% | 65.1% | +1.3 (-1.9 to +5.9) points | 7 of 21 sites |
| River, trigger from last year | 93.3% | 93.4% | +0.2 (-0.1 to +0.6) points | 1 of 4 sites |

## 6. The trigger

|  | Exposure covered | Burden | False |
| --- | ---: | ---: | ---: |
| Air, equal burden: ridge | 96.7% | 9.9 | 39% |
| Air, equal burden: boosting (squared error) | 96.3% | 9.9 | 39% |
| Air, equal burden: boosting (90% quantile) | 96.9% | 9.8 | 37% |
| Air, trigger from last year: ridge | 97.7% | 11.6 | 46% |
| Air, trigger from last year: boosting (squared error) | 96.9% | 11.5 | 46% |
| Air, trigger from last year: boosting (90% quantile) | 97.2% | 11.0 | 43% |
| Air, forecast reaches the limit: ridge | 91.5% | 5.4 | 11% |
| Air, forecast reaches the limit: boosting (squared error) | 92.4% | 6.2 | 18% |
| Air, forecast reaches the limit: boosting (90% quantile) | 97.8% | 12.9 | 50% |
| Power, equal burden: ridge | 74.7% | 9.9 | 30% |
| Power, equal burden: boosting (squared error) | 78.6% | 9.9 | 31% |
| Power, equal burden: boosting (90% quantile) | 79.2% | 9.8 | 32% |
| Power, trigger from last year: ridge | 56.7% | 7.2 | 22% |
| Power, trigger from last year: boosting (squared error) | 64.6% | 7.7 | 23% |
| Power, trigger from last year: boosting (90% quantile) | 62.1% | 7.3 | 26% |
| Power, forecast reaches the limit: ridge | 73.8% | 13.7 | 27% |
| Power, forecast reaches the limit: boosting (squared error) | 79.2% | 14.2 | 29% |
| Power, forecast reaches the limit: boosting (90% quantile) | 96.4% | 24.4 | 55% |
| River, equal burden: ridge | 95.8% | 9.8 | 29% |
| River, equal burden: boosting (squared error) | 95.5% | 9.9 | 30% |
| River, equal burden: boosting (90% quantile) | 95.9% | 9.8 | 29% |
| River, trigger from last year: ridge | 93.1% | 10.0 | 29% |
| River, trigger from last year: boosting (squared error) | 93.3% | 10.5 | 30% |
| River, trigger from last year: boosting (90% quantile) | 92.0% | 9.8 | 31% |
| River, forecast reaches the limit: ridge | 97.3% | 8.2 | 5% |
| River, forecast reaches the limit: boosting (squared error) | 98.9% | 10.4 | 23% |
| River, forecast reaches the limit: boosting (90% quantile) | 99.9% | 13.8 | 39% |

The last block of each domain is the common habit: warn when the forecast itself reaches the limit. There the quantile
model covers far more, but it also interrupts about twice as often. Without equal burden, this would look like a
better model. Setting the trigger on the year before also shifts both numbers, because the next year is not the same.

## 7. Models

Means over sites at equal burden. RMSE and MAE are in units of the site's limit.

**Air**

| Model | RMSE | MAE | Exposure covered | Events caught | Mean lead | Burden | False |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ridge | 0.206 | 0.129 | 96.7% | 64% | 4.5 h | 9.9 | 39% |
| damped persistence | 0.208 | 0.131 | 96.8% | 65% | 4.6 h | 9.9 | 39% |
| boosting (absolute error) | 0.217 | 0.125 | 96.7% | 68% | 4.6 h | 9.8 | 38% |
| persistence | 0.226 | 0.127 | 96.6% | 64% | 4.6 h | 9.8 | 38% |
| boosting (squared error) | 0.228 | 0.134 | 96.3% | 66% | 4.6 h | 9.9 | 39% |
| boosting (90% quantile) | 0.281 | 0.201 | 96.9% | 71% | 5.2 h | 9.8 | 37% |
| climatology | 0.337 | 0.251 | 16.8% | 18% | 1.3 h | 8.7 | 86% |
| same hour yesterday | 0.361 | 0.238 | 78.9% | 48% | 3.6 h | 9.8 | 57% |
| same hour last week | 0.474 | 0.324 | 15.8% | 21% | 1.5 h | 9.8 | 87% |

**Power**

| Model | RMSE | MAE | Exposure covered | Events caught | Mean lead | Burden | False |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| boosting (squared error) | 0.062 | 0.043 | 78.6% | 66% | 5.4 h | 9.9 | 31% |
| boosting (absolute error) | 0.063 | 0.042 | 76.7% | 64% | 5.4 h | 9.9 | 31% |
| ridge | 0.066 | 0.046 | 74.7% | 58% | 4.9 h | 9.9 | 30% |
| same hour yesterday | 0.082 | 0.052 | 72.3% | 62% | 5.5 h | 9.9 | 37% |
| same hour last week | 0.091 | 0.059 | 46.2% | 45% | 3.9 h | 9.8 | 48% |
| boosting (90% quantile) | 0.097 | 0.075 | 79.2% | 67% | 5.6 h | 9.8 | 32% |
| damped persistence | 0.102 | 0.076 | 64.6% | 34% | 2.5 h | 9.9 | 37% |
| climatology | 0.126 | 0.098 | 20.3% | 16% | 1.4 h | 8.6 | 72% |
| persistence | 0.276 | 0.213 | 55.4% | 26% | 1.6 h | 9.8 | 41% |

**River**

| Model | RMSE | MAE | Exposure covered | Events caught | Mean lead | Burden | False |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ridge | 0.311 | 0.076 | 95.8% | 40% | 3.0 h | 9.8 | 29% |
| damped persistence | 0.317 | 0.081 | 95.9% | 41% | 3.1 h | 9.9 | 29% |
| persistence | 0.327 | 0.071 | 95.8% | 41% | 3.0 h | 9.8 | 29% |
| boosting (90% quantile) | 0.358 | 0.109 | 95.9% | 62% | 4.2 h | 9.8 | 29% |
| boosting (absolute error) | 0.370 | 0.074 | 95.6% | 46% | 3.1 h | 9.8 | 29% |
| boosting (squared error) | 0.372 | 0.085 | 95.5% | 48% | 3.2 h | 9.9 | 30% |
| same hour yesterday | 0.630 | 0.167 | 75.4% | 30% | 1.9 h | 9.8 | 40% |
| climatology | 0.730 | 0.343 | 12.7% | 19% | 1.7 h | 8.6 | 86% |
| same hour last week | 0.841 | 0.310 | 27.2% | 14% | 1.3 h | 9.8 | 67% |

## 8. Sensitivity

Sites where the lowest-error model is not the best warner:

| Setting | Air | Power | River |
| --- | ---: | ---: | ---: |
| **Main setting** | 11/12 (0 clear) | 18/21 (3 clear) | 4/4 (0 clear) |
| 5 interruptions per 30 days | 6/12 (0 clear) | 18/21 (4 clear) | 3/4 (0 clear) |
| 20 interruptions per 30 days | 4/12 (0 clear) | 15/21 (1 clear) | 4/4 (0 clear) |
| 1 hour of notice | 3/12 (0 clear) | 16/21 (6 clear) | 3/4 (0 clear) |
| 6 hours of notice | 12/12 (2 clear) | 19/21 (6 clear) | 4/4 (0 clear) |
| Limit at the 90th percentile | 10/12 (0 clear) | 16/21 (3 clear) | 3/4 (0 clear) |
| MAE instead of RMSE | 9/12 (0 clear) | 19/21 (3 clear) | 4/4 (0 clear) |
| Events caught instead of exposure | 10/12 (2 clear) | 14/21 (6 clear) | 4/4 (2 clear) |
| Mean lead time instead of exposure | 11/12 (3 clear) | 19/21 (6 clear) | 4/4 (2 clear) |
| Without the quantile model | 8/12 (0 clear) | 12/21 (0 clear) | 4/4 (0 clear) |
| Sites used in training | 8/8 (0 clear) | 13/15 (1 clear) | 3/3 (0 clear) |
| Held-out sites | 3/4 (0 clear) | 5/6 (2 clear) | 1/1 (0 clear) |

Pairs of models ranked the other way:

| Setting | Air | Power | River |
| --- | ---: | ---: | ---: |
| **Main setting** | 22% | 27% | 24% |
| 5 interruptions per 30 days | 18% | 31% | 24% |
| 20 interruptions per 30 days | 18% | 27% | 27% |
| 1 hour of notice | 19% | 38% | 21% |
| 6 hours of notice | 29% | 26% | 25% |
| Limit at the 90th percentile | 13% | 26% | 20% |
| MAE instead of RMSE | 21% | 29% | 26% |
| Events caught instead of exposure | 31% | 25% | 44% |
| Mean lead time instead of exposure | 34% | 26% | 41% |
| Without the quantile model | 18% | 19% | 22% |
| Sites used in training | 23% | 27% | 30% |
| Held-out sites | 21% | 28% | 8% |

## 9. A perfect forecast is not free

Also added after the air and power results. We scored a forecast that knows the future:

| Interruptions per 30 days | Air | Power | River |
| --- | ---: | ---: | ---: |
| 5 | 96.3% | 74.5% | 88.0% |
| 10 | 100.0% | 89.8% | 96.5% |
| 20 | 100.0% | 98.2% | 100.0% |
| 40 | 100.0% | 100.0% | 100.0% |

It does not reach 100% at every budget. A model that sees an event 12 hours ahead warns 12 hours ahead, and a longer event then
needs a second warning. The score therefore charges for warning early. We kept it, because people do get two messages, but
it means exposure covered is not a pure measure of foresight.

## 10. The evening demo

At 15:00 each model forecasts 17:00 to 21:00 and the demo picks the lowest hour. 4,152 site-evenings:

| Hour picked by | Measured PM2.5, µg/m³ | Less than always 17:00 (95% interval) |
| --- | ---: | ---: |
| boosting (90% quantile) | 75.4 | +0.7 (+0.0 to +1.6) |
| ridge | 75.6 | +0.4 (-1.3 to +2.3) |
| boosting (absolute error) | 75.9 | +0.1 (-1.7 to +1.8) |
| boosting (squared error) | 76.0 | +0.0 (-1.7 to +1.7) |
| persistence | 76.0 | +0.0 (+0.0 to +0.0) |
| damped persistence | 76.1 | -0.1 (-1.8 to +1.9) |
| climatology | 76.3 | -0.3 (-0.6 to +0.1) |
| same hour yesterday | 78.9 | -2.9 (-4.2 to -1.6) |
| same hour last week | 79.4 | -3.4 (-4.8 to -2.0) |
| *always 17:00* | 76.0 | – |
| *always 18:00* | 78.6 | – |
| *average hour* | 82.0 | – |
| *best hour in hindsight* | 65.9 | – |

The simple rule "always 17:00" was added after the first run, when we saw that every model mostly picked 17:00. It takes away
nearly all of the apparent benefit. The gap to the best hour in hindsight shows what a better forecast could still win.

## 11. Limits

- **Few test periods.** One year per domain, and only 4 river gauges. Beijing's 12 stations share one city's weather, so they are close to one case.
- **Limits are percentiles,** not health, grid or flood standards. A site's 95th percentile says "high for this site".
- **History only.** No weather forecast, no upstream gauge. Real warning systems have more, and rankings may change.
- **Equal burden uses the test year** to set triggers, the same way for every model. Section 6 shows the deployed version.
- **Exposure is measured at the sensor.** It is not what a person breathes, and covered is not the same as avoided:
  we do not know whether anyone would act on a warning.
- **Long events dominate.** Renewed warnings during a long event count as cover. A model can cover most exposure and still miss
  the start of most events; events caught and lead time are reported for that reason.
- **Bootstrap intervals** keep triggers fixed, and resampling adds noise to a disagreement rate, so its interval can sit above
  the measured value. Many pairs were compared; some of the clear disagreements will be chance.
- **Settings were not tuned.** A tuned model may do better at both.

## 12. Reproduce

```bash
pip install -e ".[study,test]"
python study/prepare.py air power river      # downloads about 270 MB, plus the river gauges
python study/forecast.py air power river     # 2 to 3 minutes per domain on 6 CPU threads
python study/evaluate.py air power river
python study/noise.py air power river
python study/ceiling.py air power river
python study/evening.py
python study/write_docs.py
```

Everything ran on a laptop CPU.

## References

- Le T., Nguyen Le G.-H., Pham Hoang G.-B., Huynh Q. V. Warning Before the Evening Peak: Health-Centred Air Quality Alerts in New Zealand
  and Australia. AJCAI 2026, Springer. [doi](https://doi.org/10.1007/978-981-92-8964-6_70), [code](https://github.com/SpeedyLabX/warning-before-the-evening-peak)
- Murphy A. H. What is a good forecast? Weather and Forecasting, 1993. [doi](https://doi.org/10.1175/1520-0434(1993)008<0281:wiagfa>2.0.co;2)
- Murphy A. H., Ehrendorfer M. On the relationship between the accuracy and value of forecasts in the cost–loss ratio situation.
  Weather and Forecasting, 1987. [doi](https://doi.org/10.1175/1520-0434(1987)002<0243:otrbta>2.0.co;2)
- Liemohn M. W. et al. RMSE is not enough. J. Atmospheric and Solar-Terrestrial Physics, 2021. [doi](https://doi.org/10.1016/j.jastp.2021.105624)
- Leeuwenburg T. et al. scores: a Python package for verifying and evaluating models and predictions with xarray. JOSS, 2024.
  [doi](https://doi.org/10.21105/joss.06889)
- Handler J. A., Feied C. F., Gillam M. T. Novel techniques to assess predictive systems and reduce their alarm burden. IEEE JBHI, 2022.
- Chen S. Beijing Multi-Site Air Quality. UCI, 2019. [doi](https://doi.org/10.24432/C5RK5G)
- Trindade A. ElectricityLoadDiagrams20112014. UCI, 2015. [doi](https://doi.org/10.24432/C58C86)
- U.S. Geological Survey. National Water Information System. [waterservices.usgs.gov](https://waterservices.usgs.gov)

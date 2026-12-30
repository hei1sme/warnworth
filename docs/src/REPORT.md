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
| Air: PM2.5, Beijing | March 2016 to February 2017 | {{air_sites}} | {{air_excluded}} |
| Power: load of single clients, Portugal | 2014 | {{power_sites}} | {{power_excluded}} |
| River: discharge, United States | 2024 | {{river_sites}} | {{river_excluded}} |

River was the held-out domain. Its data were downloaded after the air and power results were committed (commit
`802664f`). The gauges that were tried, and how complete each was, are in `results/river_gauges_tried.csv`. Two of the twelve planned
states could not be downloaded. Of the ten gauges left, six had fewer than 10 events in the test year, so river rests on {{river_sites}} gauges.

## 3. Main result

{{table_main}}

Brackets are 95% bootstrap intervals over weeks and sites. *Clear* means a gap of at least 5 points whose interval
excludes zero.

![Exposure covered by the lowest-RMSE model and by the best model](gap.svg)

How to read it: at {{mismatch}} of {{sites}} sites, some other model warned better than the one with the lowest RMSE.
On average that model covered {{gap_points}} points more. In {{clear}} sites the gap was clear. Of {{pairs}} pairs of models,
{{pairs_agree}} clearly agreed and {{pairs_clear}} clearly disagreed; the rest could not be told apart.

The first number needs care. With nine models, several of them nearly tied, some other model will come first by luck.

## 4. How much of it is luck?

**This check was added after we saw the air and power results.** Split the test weeks into two random halves, 500 times, and
rank the models on each half.

{{table_noise}}

Compare the first two rows with the next two. Where error-against-warnings is no higher than warnings-against-itself, the disagreement
can be noise alone. What it shows beyond that is real.

- **Air:** pairs are swapped equally often in both ({{air_warnings_vs_warnings_pairs}} and {{air_error_vs_warnings_pairs}}). We see no sign of real disagreement.
- **Power:** {{power_warnings_vs_warnings_pairs}} against {{power_error_vs_warnings_pairs}}. Some of it is real.
- **River:** {{river_warnings_vs_warnings_pairs}} against {{river_error_vs_warnings_pairs}}. More of it seems real, but from {{river_sites}} gauges and between models that
  cover nearly the same exposure.

In air and power the warning ranking does not even name the same winner in both halves of one year at most sites. Half a year is noisier than a
whole one, so these rates are higher than in section 3.

### The start of an event

With events caught in time as the score, the lowest-RMSE model lost {{air_caught_gap}} points in air, {{power_caught_gap}} in power and {{river_caught_gap}} in
river, clearly at {{caught_clear}} of {{sites}} sites. This was one of the planned sensitivity checks, not the main outcome. Exposure is dominated
by long events, which any model sees once they have begun. Their first hours are where forecasts differ.

## 5. Does choosing by warnings help?

One model per site is chosen on the validation year, then scored on the test year.

{{table_choice}}

## 6. The trigger

{{table_trigger}}

The last block of each domain is the common habit: warn when the forecast itself reaches the limit. There the quantile
model covers far more, but it also interrupts about twice as often. Without equal burden, this would look like a
better model. Setting the trigger on the year before also shifts both numbers, because the next year is not the same.

## 7. Models

Means over sites at equal burden. RMSE and MAE are in units of the site's limit.

**Air**

{{table_models_air}}

**Power**

{{table_models_power}}

**River**

{{table_models_river}}

## 8. Sensitivity

Sites where the lowest-error model is not the best warner:

{{table_sens_winner}}

Pairs of models ranked the other way:

{{table_sens_pairs}}

## 9. A perfect forecast is not free

Also added after the air and power results. We scored a forecast that knows the future:

{{table_ceiling}}

It does not reach 100% at every budget. A model that sees an event 12 hours ahead warns 12 hours ahead, and a longer event then
needs a second warning. The score therefore charges for warning early. We kept it, because people do get two messages, but
it means exposure covered is not a pure measure of foresight.

## 10. The evening demo

At 15:00 each model forecasts 17:00 to 21:00 and the demo picks the lowest hour. {{evenings}} site-evenings:

{{table_evening}}

The simple rule "always 17:00" was added after the first run, when we saw that every model mostly picked 17:00. It takes away
nearly all of the apparent benefit. The gap to the best hour in hindsight shows what a better forecast could still win.

## 11. Limits

- **Few test periods.** One year per domain, and only {{river_sites}} river gauges. Beijing's 12 stations share one city's weather, so they are close to one case.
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

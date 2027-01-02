![warnworth: a warning bell rings hours before the level crosses the limit](docs/cover.png)

# warnworth

[![Tests](https://github.com/hei1sme/warnworth/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/hei1sme/warnworth/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-214CE8)
[![Code license: MIT](https://img.shields.io/badge/code-MIT-214CE8)](LICENSE)

**Two forecasts. One has the lower error. Which one gives the better warnings?**

A forecast error averages every hour. A warning only matters in a few of them: did people hear early enough, how much
of the bad period did it reach, and how often were they disturbed for nothing? warnworth is a small Python library and command
line that scores warnings that way, and compares two forecasts **at the same number of interruptions**.

## Main result

We trained nine ordinary models on air quality, electricity load and river flow, 37 sites in all.

> **The model with the lowest error was not the best warner at 33 of 37 sites. But picking it cost only
> 1.9 points of exposure covered on average, and the loss was clear at 3 sites.**

![Exposure covered by the lowest-RMSE model and by the best model, one row per site](docs/gap.svg)

|  | Air (Beijing PM2.5) | Power (Portuguese clients) | River (US gauges) |
| --- | ---: | ---: | ---: |
| Sites scored | 12 | 21 | 4 |
| Lowest-RMSE model is not the best warner | 11 of 12 | 18 of 21 | 4 of 4 |
| … by a clear margin | 0 of 12 | 3 of 21 | 0 of 4 |
| Exposure covered lost, mean | 0.4 points | 3.0 points | 0.8 points |
| Pairs of models ranked the other way | 22% (16–30%) | 27% (24–33%) | 24% (11–33%) |
| … among pairs with RMSE within 10% | 41% (34–57%) | 38% (27–52%) | 50% (26–69%) |
| Pairs in clear disagreement / clear agreement | 4 / 232 | 68 / 325 | 3 / 77 |

*Exposure* is everything above a site's limit, added up over the hours. *Covered* means a warning came at least 3 hours
before. *Clear* means at least 5 points, with a 95% interval that excludes zero.

So the two rankings differ often, but mostly between models that are nearly tied. Part of that is luck. Split the test year into two
halves, and the warning ranking names a different winner in each half at 84% of sites for air and
75% for power. **There, one year of data is too little to say which model warns best.**

The choice matters more if you care about the *start* of an event. Counting events caught in time instead of exposure, the lowest-error
model lost 8.3 points in air, 4.5 in power and 26.1 in river, clearly at 10 of 37 sites.

River was the held-out domain and is the weakest evidence: only 4 of 10 gauges had enough events to be scored. Full tables:
[technical report](docs/REPORT.md).

## Try it

Python 3.11 or later. No GPU, no key, no download beyond the packages.

```bash
git clone https://github.com/hei1sme/warnworth.git && cd warnworth
python -m venv .venv && source .venv/bin/activate
pip install -e .
warnworth example --html page.html
```

This takes a few seconds and compares two forecasts for one Beijing station over one winter. Open `page.html` to move
the number of interruptions and step through the events. The page is one file and loads nothing from the network.

![The page: scores at equal burden, exposure covered by budget, and one event with the hours each forecast protects](docs/page.png)

## Use your own forecasts

```bash
warnworth compare measured.csv model_a.csv model_b.csv --limit 150 --budget 10 --notice 3 --html page.html
```

| File | Columns |
|---|---|
| measured | `site,time,value` |
| each forecast | `site,issued,h1,h2,…` where `h1` is the forecast one step after `issued` |
| `--limits` (instead of `--limit`) | `site,limit` |

`--budget` is interruptions per 30 days and `--notice` is the number of steps people need to act. Any time step that divides a day
works. In Python:

```python
from warnworth import Rules, issue, risk, score, trigger_for_budget

rules = Rules(horizon=12, notice=3)
r = risk(forecast, limit)                                # forecast: one row per hour, one column per hour ahead
trigger = trigger_for_budget(r, len(r), budget=10, rules=rules)
print(score(measured, limit, issue(r, trigger, rules.silence), rules))
```

| Score | Meaning |
|---|---|
| Exposure covered | Share of everything above the limit that was announced at least `notice` steps ahead |
| Burden | Warnings per 30 days, renewals included |
| Missed events | Events with no warning in time before they began |
| Mean lead time | Hours of notice before an event; a missed event counts as 0 |
| False share | Warnings with no hour above the limit in their window |

Exact definitions are in the [protocol](docs/PROTOCOL.md), which was written before any model was trained.

## When should I run this evening?

```bash
warnworth evening --date 2016-12-19        # replay one evening from the bundled year
warnworth evening --live 10.78 106.70      # today, for a place you choose
```

A small demo of the same idea: judge a forecast by the decision it leads to. It looks at 17:00 to 21:00 and picks the hour with the
lowest forecast PM2.5. `--live` sends the coordinates to [Open-Meteo](https://open-meteo.com) and shows a CAMS model forecast.

**It barely helps.** Over 4,152 site-evenings in Beijing, the best model led to 75.4 µg/m³ in the chosen hour. Simply
always running at 17:00 gave 76.0, and at 18:00 78.6. The best hour, known only afterwards, was 65.9.

This is a research illustration, **not health advice**. It says nothing about whether the air is safe to run in.

## What did not work

- **The dramatic story.** We expected cases where the error winner is a bad warner. They are rare.
- **Choosing a model by its warnings on last year's data.** On average it gained about one point or less in every domain.
- **Exposure covered as a pure measure of foresight.** Even a perfect forecast does not reach 100% at every budget, because warning very
  early means a second warning later. See section 9 of the report.
- **Air at our main budget.** Most models cover nearly everything, so the score hardly separates them there.
- **The held-out domain.** Six of ten river gauges had fewer than 10 events in the test year, and two states could not be downloaded.
- **The evening demo**, as above.

## Limits

- One test year per domain, forecasts from past values only, and limits set at each site's 95th percentile rather than at a health or
  flood standard.
- Exposure is measured at the sensor. Covered does not mean avoided: nobody checked whether people act on a warning.
- Equal burden sets triggers on the test year, the same way for every model. That is fair for comparing and wrong for real use.
  Set your trigger on earlier data.

## Credits

- The exposure idea comes from [Warning Before the Evening Peak](https://doi.org/10.1007/978-981-92-8964-6_70) (Thu Le, Gia-Hung Nguyen Le,
  Gia-Bao Pham Hoang, Quoc Viet Huynh; AJCAI 2026), [code](https://github.com/SpeedyLabX/warning-before-the-evening-peak). The author of this
  project is the paper's second author. The code here is new, and the results are not the paper's results.
- For clinical alerts use [`alert_metrics`](https://github.com/ryanfmccullough/alert_metrics); for forecast verification in general use
  [`scores`](https://github.com/nci/scores). Section 1 of the report says what each does better.
- Data: Beijing Multi-Site Air Quality (Song Chen, [UCI](https://doi.org/10.24432/C5RK5G), CC BY 4.0; a part of it, and forecasts made from it, is
  bundled); ElectricityLoadDiagrams20112014 (Artur Trindade, [UCI](https://doi.org/10.24432/C58C86), CC BY 4.0); U.S. Geological Survey
  (public domain).

Tests: `pip install -e ".[study,test]" && pytest`. Built by [Le Nguyen Gia Hung](https://heiisme.me) with help from Claude Code. Code under the [MIT License](LICENSE).

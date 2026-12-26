# Coffee sandbox price trend and Round 6 forecast

The Round 6 least-squares forecast was **฿109.07/kg**. Round 6 settled at **฿110.95/kg**.

![Market prices and T42 lot-level asks](price-trends.png)

## Observed round points

| Round | API market | Commercial | Instant | API vs. R1 | Earlier matched layout | Earlier different layout |
|---|---:|---:|---:|---:|---:|---:|
| R1 | 107.46 | 112.94 | 94.49 | 1.000× | 107.78 | 106.96 |
| R2 | 107.98 | 117.11 | 96.50 | 1.005× | 107.12 | 105.21 |
| R3 | 101.74 | 109.81 | 93.67 | 0.947× | 103.52 | 107.54 |
| R4 | 108.57 | 114.30 | 99.97 | 1.010× | 109.76 | 106.82 |
| R5 | 110.28 | 119.65 | 96.23 | 1.026× | 108.68 | 108.15 |
| R6 | 110.95 | 116.54 | 96.97 | 1.032× | 114.11 | 112.29 |

Prices are in THB/kg. Each round point is `sum(RFQ price_avg × bought_kg) / sum(bought_kg)` over RFQs with sales. Zero-fill RFQs have no observed sale price. Market results pool all teams and a changing mix of lots. The appraisal workbook and notebook value a lot as `TV = P0 × G(defects) × M(moisture) × S(screen)`. Aggregate RFQ results omit other teams’ lot grades and true values, so the market index divides prices by the published `P0 = ฿120/kg` (`สูตร!B4` in [the workbook](../../ใบประเมินมูลค่า.xlsx)). The table also rebases the API market to R1. The market indexes measure average paid price relative to a reference price.

## Least-squares slope

For `y = b − mx`, `x = round − 1` and `y = market paid price / P0`. Each settled round gets equal weight in the fit after weighting its RFQ prices by bought kg.

- Through R5, **b = 0.883015, m = -0.005189**, a slope of **฿+0.62/kg per round**. SSE = 0.002638 in index units squared.
- Through R6, **b = 0.880042, m = -0.007418**, a slope of **฿+0.89/kg per round**. SSE = 0.002754.
- The best constrained line with R1 in 1.10–1.20× and R6 at 0.80× has b = 1.10, m = 0.060, and R1–R5 SSE = 0.082638. The market started at 0.896× base price. 0.80× is also the game’s unsold payout rate on lot TV, which is a separate quantity from settled market price.

## Frozen R6 forecast and simpler baselines

The forecast snapshot was created at 2026-11-18 00:06:22 Bangkok time using only R1, R2, R3, R4, R5. The local log had only settled through R5 at generation. [Frozen forecast JSON](forecast-R6.json)

| Model | R6 prediction (THB/kg) | R6 absolute error | Previous runs rolling MAE | Previous runs rolling RMSE |
|---|---:|---:|---:|---:|
| Least-squares line | 109.07 | 1.87 | 3.36 | 4.12 |
| Previous round | 110.28 | 0.67 | 3.11 | 3.66 |
| Mean of prior rounds | 107.21 | 3.74 | 3.06 | 3.70 |
| Constrained drop | 96.00 | 14.95 | 9.15 | 10.96 |

Forecast errors use the unrounded prices.

The mean of prior rounds had the lowest historical MAE. The comparison uses 8 one-round-ahead predictions from R3 through R6 of two earlier browser runs. Models use only earlier rounds from the same run. The earlier matched run repeats the API run’s RFQ layout and opening lots, so it offers a comparable replay rather than separate evidence about market composition.

## T42 offer prices against the same lot value

| Lot | R1 ask / TV | All filled asks / TV | Last filled round |
|---|---:|---:|---:|
| LOT-T42-1 | 1.055–1.055× | 0.863–0.899× | R5 |
| LOT-T42-2 | 1.055–1.055× | 0.863–0.899× | R5 |
| LOT-T42-4 | 1.110–1.110× | 0.968–1.062× | R5 |

Ratios use revealed sandbox TV. T42 deliberately reduced its quote multipliers, so this cohort shows its own bidding policy and observed fills. The right plot distinguishes rejected or unfilled asks from offers with some fill.

Sources: `decisions.jsonl` and `run-summary.json` from the T42 API run, plus `analysis/coffee-market-new-run.json` and `analysis/coffee-market-prior-run.json`.

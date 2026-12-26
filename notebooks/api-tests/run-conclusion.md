# T42 sandbox trades vs submitted appraisals

Completed API runs covered **3**. The report also includes retained fills from **1 interrupted run**.

Expected value is each lot’s submitted appraisal multiplied by its filled kilograms. Actual revenue is the sum of filled kilograms multiplied by the accepted offer price. Each bag weighs 60 kg. Total bags are the starting inventory. Difference is actual less expected, and difference % divides by expected.

## Run totals

| Run | Bags sold / total | Expected value of bags sold | Avg appraisal/kg | Actual trade revenue | Avg sale/kg | Difference | Difference % |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Run 1](T42-20261117-233917/full-run-report.md) | 24 / 34 | ฿159,369.60 | ฿110.67 | ฿149,186.40 | ฿103.60 | −฿10,183.20 | −6.39% |
| [Run 2](T42-repeat-02/full-run-report.md) | 23 / 23 | ฿149,593.80 | ฿108.40 | ฿143,599.80 | ฿104.06 | −฿5,994.00 | −4.01% |
| [Run 3](T42-repeat-03/full-run-report.md) | 20 / 20 | ฿133,034.40 | ฿110.86 | ฿124,254.60 | ฿103.55 | −฿8,779.80 | −6.60% |
| [Run 4](T42-repeat-04/full-run-report.md) (interrupted) | 22 / 22 | ฿144,876.00 | ฿109.75 | ฿133,423.80 | ฿101.08 | −฿11,452.20 | −7.90% |
| **All runs** | 89 / 99 | ฿586,873.80 | ฿109.90 | ฿550,464.60 | ฿103.08 | −฿36,409.20 | −6.20% |

## Bags sold and price vs appraisal by round

| Round | Run 1 | Run 2 | Run 3 | Run 4 | All runs |
|---|---:|---:|---:|---:|---:|
| R1 | — | — | — | — | — |
| R2 | 4 bags · +6.20% | 4 bags · +3.28% | 2 bags · +6.21% | — | 10 bags · +5.09% |
| R3 | 9 bags · −11.30% | 8 bags · −5.56% | 7 bags · −6.73% | 12 bags · −7.38% | 36 bags · −7.81% |
| R4 | 8 bags · −7.25% | 8 bags · −5.62% | 9 bags · −8.75% | 8 bags · −8.19% | 33 bags · −7.49% |
| R5 | 3 bags · −9.65% | 3 bags · −5.97% | 2 bags · −10.73% | 2 bags · −9.88% | 10 bags · −8.79% |
| R6 | — | — | — | Interrupted | —* |

Percentages compare trade revenue with the submitted appraisal value for the bags sold in each round. All-runs percentages pool the same revenue and appraisal bases. A dash marks a round with no fills. An asterisk marks a pooled round with a missing clearing record.

## Market buy prices and fill by round

Paid prices and volumes across all teams from the clearing API. The average weights each RFQ’s published average by bought kg. RFQs with no purchases count toward demand and have no paid price.

| Round | Bags bought / requested | Low/kg | Weighted average/kg | High/kg |
|---|---:|---:|---:|---:|
| R1 | 257 / 314 | ฿75.10 | ฿106.45 | ฿132.75 |
| R2 | 238 / 316 | ฿65.45 | ฿106.12 | ฿134.45 |
| R3 | 268 / 314 | ฿74.30 | ฿105.98 | ฿132.75 |
| R4 | 250 / 315 | ฿76.85 | ฿108.93 | ฿131.35 |
| R5 | 213 / 315 | ฿75.28 | ฿110.82 | ฿133.88 |
| R6 (3 runs) | 131 / 237 | ฿78.18 | ฿111.28 | ฿129.16 |
| **All recorded rounds** | 1,357 / 1,811 | ฿65.45 | ฿107.91 | ฿134.45 |

### Market buy prices by run

| Run | Bags bought / requested | Low/kg | Weighted average/kg | High/kg |
|---|---:|---:|---:|---:|
| [Run 1](price-model/market-buy-price-range-run-1.png) | 362 / 488 | ฿75.28 | ฿107.41 | ฿134.45 |
| [Run 2](price-model/market-buy-price-range-run-2.png) | 322 / 472 | ฿65.45 | ฿110.51 | ฿132.75 |
| [Run 3](price-model/market-buy-price-range-run-3.png) | 383 / 459 | ฿76.15 | ฿107.39 | ฿130.58 |
| [Run 4](price-model/market-buy-price-range-run-4.png) (recorded rounds) | 290 / 392 | ฿76.05 | ฿106.32 | ฿132.67 |

## Run 1 · T42-20261117-233917

Closed 2026-11-18T07:59:27+07:00 (Bangkok).

| Lot | Appraisal/kg | Bags sold / total | Expected | Actual trade revenue | Avg sale/kg | Difference | Difference % |
|---|---:|---:|---:|---:|---:|---:|---:|
| LOT-T42-1 | ฿114.75 | 9 / 9 | ฿61,965.00 | ฿54,606.60 | ฿101.12 | −฿7,358.40 | −11.88% |
| LOT-T42-2 | ฿87.23 | 7 / 7 | ฿36,636.60 | ฿32,376.00 | ฿77.09 | −฿4,260.60 | −11.63% |
| LOT-T42-3 | ฿108.16 | 0 / 10 | ฿0.00 | ฿0.00 | — | ฿0.00 | — |
| LOT-T42-4 | ฿126.60 | 8 / 8 | ฿60,768.00 | ฿62,203.80 | ฿129.59 | +฿1,435.80 | +2.36% |
| **Run total** | — | 24 / 34 | ฿159,369.60 | ฿149,186.40 | ฿103.60 | −฿10,183.20 | −6.39% |

## Run 2 · T42-repeat-02

Closed 2026-11-18T08:24:25+07:00 (Bangkok).

| Lot | Appraisal/kg | Bags sold / total | Expected | Actual trade revenue | Avg sale/kg | Difference | Difference % |
|---|---:|---:|---:|---:|---:|---:|---:|
| LOT-T42-1 | ฿88.69 | 3 / 3 | ฿15,964.20 | ฿14,361.60 | ฿79.79 | −฿1,602.60 | −10.04% |
| LOT-T42-2 | ฿118.93 | 5 / 5 | ฿35,679.00 | ฿36,134.40 | ฿120.45 | +฿455.40 | +1.28% |
| LOT-T42-3 | ฿122.88 | 6 / 6 | ฿44,236.80 | ฿44,826.60 | ฿124.52 | +฿589.80 | +1.33% |
| LOT-T42-4 | ฿99.47 | 9 / 9 | ฿53,713.80 | ฿48,277.20 | ฿89.40 | −฿5,436.60 | −10.12% |
| **Run total** | — | 23 / 23 | ฿149,593.80 | ฿143,599.80 | ฿104.06 | −฿5,994.00 | −4.01% |

## Run 3 · T42-repeat-03

Closed 2026-11-18T08:48:31+07:00 (Bangkok).

| Lot | Appraisal/kg | Bags sold / total | Expected | Actual trade revenue | Avg sale/kg | Difference | Difference % |
|---|---:|---:|---:|---:|---:|---:|---:|
| LOT-T42-1 | ฿113.03 | 6 / 6 | ฿40,690.80 | ฿36,091.80 | ฿100.26 | −฿4,599.00 | −11.30% |
| LOT-T42-2 | ฿122.95 | 3 / 3 | ฿22,131.00 | ฿22,574.40 | ฿125.41 | +฿443.40 | +2.00% |
| LOT-T42-3 | ฿111.19 | 7 / 7 | ฿46,699.80 | ฿44,662.80 | ฿106.34 | −฿2,037.00 | −4.36% |
| LOT-T42-4 | ฿97.97 | 4 / 4 | ฿23,512.80 | ฿20,925.60 | ฿87.19 | −฿2,587.20 | −11.00% |
| **Run total** | — | 20 / 20 | ฿133,034.40 | ฿124,254.60 | ฿103.55 | −฿8,779.80 | −6.60% |

## Run 4 · T42-repeat-04

Interrupted 2026-11-18T09:09:59+07:00 (Bangkok). 5/6 clearing records retained. Official closeout, score and reveal are unavailable.

| Lot | Appraisal/kg | Bags sold / total | Expected | Actual trade revenue | Avg sale/kg | Difference | Difference % |
|---|---:|---:|---:|---:|---:|---:|---:|
| LOT-T42-1 | ฿105.56 | 2 / 2 | ฿12,667.20 | ฿12,066.00 | ฿100.55 | −฿601.20 | −4.75% |
| LOT-T42-2 | ฿113.48 | 3 / 3 | ฿20,426.40 | ฿18,274.80 | ฿101.53 | −฿2,151.60 | −10.53% |
| LOT-T42-3 | ฿122.18 | 8 / 8 | ฿58,646.40 | ฿55,728.00 | ฿116.10 | −฿2,918.40 | −4.98% |
| LOT-T42-4 | ฿98.40 | 9 / 9 | ฿53,136.00 | ฿47,355.00 | ฿87.69 | −฿5,781.00 | −10.88% |
| **Run total** | — | 22 / 22 | ฿144,876.00 | ฿133,423.80 | ฿101.08 | −฿11,452.20 | −7.90% |

## Opening inventory and unsold settlement

| Run | Opening appraised value | Unsold settlement | Trade revenue + unsold settlement |
|---|---:|---:|---:|
| Run 1 | ฿224,265.60 | ฿51,916.80 | ฿201,103.20 |
| Run 2 | ฿149,593.80 | ฿0.00 | ฿143,599.80 |
| Run 3 | ฿133,034.40 | ฿0.00 | ฿124,254.60 |
| Run 4 (interrupted) | ฿144,876.00 | — | — |
| **All runs** | ฿651,769.80 | — | — |

Unsold settlement uses revealed true values times unsold kilograms and the sandbox salvage ratio. It is separate from the sales comparison above. Zero-fill lots contribute zero to expected sales. A dash indicates a rate with a zero denominator or an unavailable value.

Appraisals come from successful API responses and are checked against closeout readback where available. Captured fills are reconciled to team standings. Lot IDs are scoped to each run.

[Separate market price model](price-model/price-model-report.md) · [Price plot](price-model/price-trends.png) · [Saved R6 forecast](price-model/forecast-R6.json) · [RFQ price ranges](price-model/rfq-range-analysis.md)

[Appraisal vs traded lot prices, Runs 1–3](price-model/appraisal-vs-traded-runs-1-3.png)

[Appraisal vs traded prices by round, Runs 1–3](price-model/appraisal-vs-traded-by-round-runs-1-3.png)

# Actual RFQ prices and fills

The API run had 46 settled RFQs in 6 rounds. Buyers filled 74.2% of asked weight. The volume-weighted paid average was ฿107.41/kg, and the pooled paid range was ฿75.28–134.45/kg.

8 RFQs had no paid price. 3 had no offers and 5 had at least one offer. The API gives no losing-offer prices or per-RFQ buyer caps. A blank is a missing paid observation, and the high is the largest price actually paid.

## By round

| Slice | Bought/wanted sacks | No fill/RFQs | Low | Wtd avg | High | Equal RFQ avg | Median RFQ spread |
|---|---:|---:|---:|---:|---:|---:|---:|
| R1 | 64/81 | 2/8 | 76.63 | 107.46 | 132.55 | 106.83 | 27.12 |
| R2 | 61/82 | 0/8 | 77.27 | 107.98 | 134.45 | 110.57 | 18.18 |
| R3 | 72/81 | 1/7 | 75.36 | 101.74 | 132.30 | 101.54 | 26.16 |
| R4 | 75/81 | 1/8 | 76.85 | 108.57 | 131.23 | 109.01 | 24.37 |
| R5 | 55/82 | 1/7 | 75.28 | 110.28 | 133.88 | 112.22 | 22.51 |
| R6 | 35/81 | 3/8 | 79.01 | 110.95 | 128.71 | 109.03 | 17.77 |
| All rounds | 362/488 | 8/46 | 75.28 | 107.41 | 134.45 | 108.32 | 23.25 |

Prices in THB/kg. Low and high pool all paid RFQ extrema in a slice. Wtd avg weights the API RFQ average by bought kg. Equal RFQ avg gives one vote to each RFQ that traded. Median RFQ spread is the median of each paid RFQ’s own high minus low. A zero spread can reflect a single recorded price.

## By buyer class and buyer

| Slice | Bought/wanted sacks | No fill/RFQs | Low | Wtd avg | High | Equal RFQ avg | Median RFQ spread |
|---|---:|---:|---:|---:|---:|---:|---:|
| **COMMERCIAL** | 218/270 | 2/24 | 90.09 | 114.78 | 134.45 | 116.03 | 22.79 |
| B3 · 3 สยามคอมเมิร์ซ | 123/140 | 0/12 | 91.39 | 114.05 | 133.88 | 114.90 | 23.37 |
| B4 · 4 ชุมพรคั่วบด | 95/130 | 2/12 | 90.09 | 115.73 | 134.45 | 117.40 | 20.68 |
| **INSTANT** | 144/218 | 6/22 | 75.28 | 96.24 | 119.79 | 97.72 | 26.12 |
| B5 · 5 อินสแตนท์ไทย | 56/110 | 4/11 | 75.36 | 98.87 | 119.79 | 100.22 | 20.60 |
| B6 · 6 ทรีอินวันฟู้ดส์ | 88/108 | 2/11 | 75.28 | 94.57 | 118.87 | 95.78 | 27.50 |

Different buyers may have bought different mixes of lots. These averages describe the prices paid in the recorded fills.

### Buyer classes by round

| Slice | Bought/wanted sacks | No fill/RFQs | Low | Wtd avg | High | Equal RFQ avg | Median RFQ spread |
|---|---:|---:|---:|---:|---:|---:|---:|
| R1 · COMMERCIAL | 45/45 | 0/4 | 91.39 | 112.94 | 132.55 | 112.73 | 29.58 |
| R1 · INSTANT | 19/36 | 2/4 | 76.63 | 94.49 | 107.32 | 95.03 | 19.29 |
| R2 · COMMERCIAL | 34/45 | 0/4 | 99.35 | 117.11 | 134.45 | 121.58 | 18.18 |
| R2 · INSTANT | 27/37 | 0/4 | 77.27 | 96.50 | 113.94 | 99.56 | 19.85 |
| R3 · COMMERCIAL | 36/45 | 1/4 | 90.09 | 109.81 | 132.30 | 109.74 | 33.15 |
| R3 · INSTANT | 36/36 | 0/3 | 75.36 | 93.67 | 110.07 | 93.34 | 24.74 |
| R4 · COMMERCIAL | 45/45 | 0/4 | 97.80 | 114.30 | 131.23 | 114.42 | 26.78 |
| R4 · INSTANT | 30/36 | 1/4 | 76.85 | 99.97 | 119.79 | 101.81 | 19.75 |
| R5 · COMMERCIAL | 33/45 | 0/4 | 104.97 | 119.65 | 133.88 | 120.22 | 17.32 |
| R5 · INSTANT | 22/37 | 1/3 | 75.28 | 96.23 | 118.87 | 96.22 | 37.35 |
| R6 · COMMERCIAL | 25/45 | 1/4 | 100.09 | 116.54 | 128.71 | 115.91 | 17.77 |
| R6 · INSTANT | 10/36 | 2/4 | 79.01 | 96.97 | 109.71 | 98.70 | 15.35 |

## Widest price spreads within an RFQ

| RFQ | Buyer | Sacks bought | Low | Wtd avg | High | Spread |
|---|---|---:|---:|---:|---:|---:|
| R5-07 | 6 ทรีอินวันฟู้ดส์ | 13 | 75.28 | 96.24 | 118.87 | 43.59 |
| R3-03 | 4 ชุมพรคั่วบด | 11 | 90.09 | 107.83 | 132.30 | 42.21 |
| R1-07 | 3 สยามคอมเมิร์ซ | 11 | 92.67 | 108.56 | 132.30 | 39.63 |
| R2-07 | 6 ทรีอินวันฟู้ดส์ | 12 | 77.27 | 89.68 | 113.94 | 36.67 |
| R1-05 | 3 สยามคอมเมิร์ซ | 13 | 91.39 | 112.18 | 126.99 | 35.60 |

## Historical comparison

- The browser repeat shares 46/46 cleared RFQ layouts with the API run (same RFQ ID, buyer ID/type and wanted bags). Opening stock and sample values match: True.
- The earlier browser run shares 2/46 RFQ layouts. Its opening bag counts were 10, 9, 5, 8. Use this run as a different market layout. Treat the browser repeat as a matched scenario.
- 38 matched RFQs traded in both the API run and the browser repeat. Their paid averages differed by ฿1.91/kg on average in absolute terms.

| Round | API Wtd avg | Browser repeat Wtd avg | Earlier browser Wtd avg |
|---|---:|---:|---:|
| R1 | 107.46 | 107.78 | 106.96 |
| R2 | 107.98 | 107.12 | 105.21 |
| R3 | 101.74 | 103.52 | 107.54 |
| R4 | 108.57 | 109.76 | 106.82 |
| R5 | 110.28 | 108.68 | 108.15 |
| R6 | 110.95 | 114.11 | 112.29 |

## T42 offers by lot and buyer

| Lot | Buyer | Bought sacks | Paid range | Lowest ABOVE_LIMIT ask |
|---|---|---:|---:|---:|
| LOT-T42-1 | 5 อินสแตนท์ไทย | 2 | 99.15–99.15 | 116.13 |
| LOT-T42-1 | 6 ทรีอินวันฟู้ดส์ | 7 | 99.03–103.16 | 121.06 |
| LOT-T42-2 | 5 อินสแตนท์ไทย | 1 | 75.36–75.36 | 88.27 |
| LOT-T42-2 | 6 ทรีอินวันฟู้ดส์ | 6 | 75.28–78.42 | 92.02 |
| LOT-T42-4 | 3 สยามคอมเมิร์ซ | 0 | — | 140.53 |
| LOT-T42-4 | 4 ชุมพรคั่วบด | 8 | 122.55–134.45 | — |

An ABOVE_LIMIT ask is evidence about the particular lot and RFQ at that price. A fill is an observed paid ask. Buyer rankings can change with the RFQ and lot.

## Sources

- [One row per settled RFQ across the three observed runs](rfq-market-prices.csv).
- API results from `T42-20261117-233917/decisions.jsonl` and request metadata from `api-events.jsonl` after reset.
- Browser results from `analysis/coffee-market-new-run.json` and `analysis/coffee-market-prior-run.json`. 
- API RFQ averages are documented as weighted by kg in `เรียกตลาดด้วย-Python.ipynb`. Published means are rounded at source, so recomputed aggregates are approximate.

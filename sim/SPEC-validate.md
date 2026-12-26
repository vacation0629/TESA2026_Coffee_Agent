# Spec: day-18 validation report (`sim/validate.py`), built by Gemini

The engine `sim/market_sim.py` is being written in parallel. Code ONLY against this API (read `sim/SPEC-engine.md`, section "Public API"):
```python
from sim.market_sim import day18_config, run_game
res = run_game(day18_config(), seed=s, our_agent=True)
```
`res["rounds"]` items: `round_id`, `kind` ("practice"|"real"), `number`, `market_summary` rows
`{rfq_id, buyer, buyer_type, wanted_kg, bought_kg, offers, price_min, price_avg, price_max}`; buyer strings start with the buyer digit.

Targets: `sim/targets_day18.json` (computed from the real day-18 market). Use REAL rounds only.

## What to compute (per seed, then mean and sd over seeds; default 20 seeds, `--seeds N` option)
| metric | how | PASS band vs target |
|---|---|---|
| total wanted per round | sum wanted_kg per round | within ±2% of 9480 |
| wanted by type | sum per type per round | each within ±3% of target |
| overall fill | Σbought/Σwanted per round, mean over rounds | within ±0.05 of 0.855 |
| fill by buyer (digit) | per RFQ bought/wanted, mean | buyer 1 ≥ 0.90; buyer 2 ≤ 0.10; buyers 3–6 within ±0.10 of target |
| offers per round total | list over R1..R8 | mean within ±25% of target mean (166.5) |
| late decline | offers R8 / offers R1 | between 0.50 and 0.85 (target 0.69) |
| price spread by type | (max−min)/avg over RFQs with a price, mean | COMMERCIAL 0.14–0.30; INSTANT 0.20–0.38; SPECIALTY ≤ 0.08 |
| tight RFQs | share of RFQs with spread < 0.02 | SPECIALTY ≥ 0.25; COMMERCIAL ≤ 0.10 |
| avg price path | per type mean price_avg per round, divided by R1 | report only (no band) |
| our PR and rank | res["our"]["pr"], res["our_rank"] | report only |

## Output
- Print a markdown table: metric | target | sim mean ± sd | band | PASS/FAIL. Then the price-path table and our PR/rank summary.
- Write the same markdown to `sim/validation_report.md`.
- Exit code 0 always (it is a report, not a test).
- Stdlib only. Create only `sim/validate.py`. Do not run commands (the engine may not exist yet). Reply with a short summary.

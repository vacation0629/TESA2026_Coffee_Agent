# Spec: market simulator engine (`sim/market_sim.py`), built by Codex

Goal: a multi-seller simulation of the coffee market that (1) reproduces day-18 statistics (`sim/targets_day18.json`)
and (2) lets us run OUR real agent (`strategy.decide`) against simulated competitors, to test day-20 festival choices.
Stdlib only (no numpy). Deterministic per seed (`random.Random(seed)`). Fast: one 17-round game with 56 teams under ~2 s.

## Public API (the validator and the experiments depend on this exactly)
```python
from sim.market_sim import SimConfig, day18_config, day20_config, run_game
cfg = day18_config()            # or day20_config(festival_weight=1.4, festival_share=0.35, hoarder_share=0.2)
res = run_game(cfg, seed=1, our_agent=True, agent_env=None)
```
`res` dict:
- `"rounds"`: list, per round in order: `{"round_id": "P1"|"R1"..., "kind": "practice"|"real", "number": int,
   "market_summary": [ {rfq_id, buyer, buyer_type, wanted_kg, bought_kg, offers, price_min, price_avg, price_max} ],
   "ours": [ {lot_id, rfq_id, buyer, buyer_type, kg, price_per_kg, status, filled_kg, markup} ]}`
   (`price_*` None when nothing bought; same shapes as the real API's `market_summary` and `my_offers`).
- `"our"`: `{revenue, salvage_value, kg_sold, kg_total, true_value_total, pr}` where pr = (revenue + salvage_value) / true_value_total.
- `"teams_pr"`: list of every simulated competitor's pr (same formula).
- `"our_rank"`: 1 + number of competitors with pr > ours.
- `"notes"`: list of our agent's `ctx.notes` per round (list of lists).

## SimConfig (dataclass, all fields with defaults; the helper functions fill them)
- `rounds`, `practice_rounds`, `calendar` (list like the API: `{"rounds": "1-5", "label", "demand_weight", "specialty_share"}`),
  `n_competitors` (55 for day 18), `capacity_factor` 1.5, `bag_kg` 60, `salvage_ratio` 0.8,
- `lot_set`: list of `{"lot_id", "kg", "true": {defect_pct, moisture_pct, screen}}`, the SAME base set for every team.
- `quality_shift_sd` 0.15 (per team, per lot, on defect and moisture of the true quality),
  `noise_defect_sd` 0.46, `noise_moisture_sd` 0.40, `screen_flip_p` 0.26 (sample screen = true ± 1 with this probability, sign random).
- `buyers`: dict buyer → `{"type", "spec": {...}, "limit": ratio, "share": share within its type}`. Defaults:
  1 SPECIALTY d≤3 m≤12.5 s≥16 limit 1.22 share 0.5; 2 SPECIALTY d≤3 m≤12.5 s≥17 limit 1.25 share 0.5;
  3 COMMERCIAL d≤7 m≤12.5 limit 1.045 share 0.5; 4 COMMERCIAL limit 1.09 share 0.5;
  5 INSTANT d≤15 m≤14 limit 0.975 share 0.55; 6 INSTANT d≤15 m≤15 limit 0.975 share 0.45.
  Buyer names are strings like `"1 ดอยช้างโรสเตอร์"` (use `"1 b1"`, `"2 b2"` … for simplicity, leading digit is what the agent reads).
  Each game multiplies every limit by U(0.98, 1.02).
- `type_split_base`: SPECIALTY 0.152, COMMERCIAL 0.449, INSTANT 0.399 (day 18: 1440/4260/3780 of 9480).
- `demand_fraction` 0.90.
- `policy_mix`: dict policy → share of competitors. Day-18 default: herd 0.60, adaptive 0.20, dumper 0.10, random 0.10, hoarder 0.0.
- `rules`: the TV formula numbers. Load from `scratch/orchestrator/appraisal-test/rules.json` (keys p0, defect_steps, moisture, screen_factors).
  TV(quality) = `appraisal.true_value(rules, quality)` (import from the project's appraisal.py).

## Demand
Total game demand = demand_fraction × (sum of all teams' kg, ours included).
Round r demand = total × w_r / Σw (w = calendar demand_weight, practice rounds use weight 1 and the same per-round amount as R1).
Type split: SPECIALTY = specialty_share of the calendar entry if not None, else type_split_base; the other two types share the
remainder in proportion to their base split. Each buyer gets `share` of its type. Each buyer posts 2 RFQs per round splitting its kg
at a random fraction U(0.3, 0.7), each rounded down to whole bags (min 1 bag). RFQ ids `"<round_id>-<nn>"`.

## Teams and our team
Each competitor: its lots = base set with its own true-quality shift; its own noisy samples; its estimated value per lot = TV(sample).
Our team uses the same generation (our own shift and samples). Capacity per round per team = ceil(capacity_factor × total_bags / rounds) bags.

## Competitor policies (each decides offers per round from what it can see: its samples, estimated TVs, the RFQs, its own past results)
Common: a lot can only be offered to an RFQ whose spec its SAMPLE meets; offers ≤ its kg left, ≤ capacity, ≤ RFQ kg.
Volume per round: `ceil(kg_left / rounds_left × 1.4)` bags (all remaining in the last round), up to capacity.
Routing: send each lot to the eligible buyer type that pays most for it (by markup × est TV), splitting across RFQs if needed.
- **herd**: markup = 1.00 + N(0, 0.015) per team (fixed for the game), Instant 0.97 + N(0, 0.015). Price = markup × est TV, rounded to 0.01.
  (This reproduces the day-18 clusters: many offers at ~1.00 × nearly identical TVs.)
- **adaptive**: per-type markup starting Commercial 1.03, Instant 0.95, Specialty 1.06; after a round: all accepted → +0.02; any OUTBID → −0.03; ABOVE_LIMIT → −0.04.
- **dumper**: markup falls linearly from 1.05 (round 1) to 0.86 (last round) for every type.
- **random**: markup U(0.92, 1.10) per offer.
- **hoarder**: like herd, but before the first festival round (calendar entry with specialty_share not None or demand_weight > 1)
  it offers its Specialty-eligible lots ONLY to Specialty RFQs, and only 1 bag per round; in festival rounds it offers them at herd markup + 0.04.
Practice rounds: every policy sends its normal plan; results are computed but no kg moves and no revenue counts.

## Clearing (per RFQ, independent)
Drop offers whose lot's TRUE quality fails the spec → SPEC_MISMATCH; drop offers with price / TRUE TV > buyer limit → ABOVE_LIMIT.
Sort the rest by price / TRUE TV ascending (ties: random order, then share bag by bag); fill until the RFQ kg is met:
fully filled → ACCEPTED, partly → PARTIAL, not filled → OUTBID. Pay as bid. Summary price_min/avg/max over accepted fills (kg-weighted avg).
`offers` in the summary = number of offers submitted to that RFQ (all statuses).

## Our agent
- Import the project's `strategy`, `appraisal`, `memory.Memory` (repo root on sys.path).
- `agent_env`: dict of env overrides applied BEFORE importing strategy is impossible once imported, so instead set module attributes:
  for each key, `setattr(strategy, ALIAS.get(k, k), type(getattr(strategy, ...))(v))` and also `os.environ[k] = v` (ALIAS {"SELL_PACE": "PACE"});
  restore the previous values after the game (try/finally).
- Our TV estimates = `appraisal.estimate_lots(rules, lots_state)`.
- Each round build `state` exactly like the real API: `{"market": "sim", "phase": "ROUND_OPEN", "round": {"round_id", "kind", "number", "of": rounds},
  "lots": [{lot_id, kg_total, kg_remaining, kg_in_open_offers: 0, kg_available, sample}], "rfqs": [{rfq_id, buyer, buyer_type, kg, bags, spec}],
  "round_capacity_kg", "capacity_left_kg", "last_results": {round_id, kind, my_offers, market_summary}, "seconds_left": 300}`.
- Memory: `mem = Memory(None)`; each round `mem.record_results(last_results)` then `ctx = strategy.Context(rules_full, calendar, tv, rng, mem, None, 300)`,
  `offers, source = strategy.decide(state, ctx)`, validate each offer (kg multiple of 60, ≤ lot kg_available, ≤ RFQ kg, total ≤ capacity; drop invalid ones),
  `mem.record_sent(round_id, offers, state, tv)`. `rules_full` = `{"timeline": {"rounds": cfg.rounds, "practice_rounds": cfg.practice_rounds}, **rules}`.
  `last_results.my_offers` rows: `{offer_id, rfq_id, lot_id, kg, price_per_kg, status, filled_kg}` (offer_id any unique string).
- `our_agent=False`: our team plays the herd policy instead (baseline).

## Ready-made configs
- `day18_config()`: 8 rounds, 1 practice, calendar `[{"rounds": "1-8", "label": "normal", "demand_weight": 1.0, "specialty_share": None}]`,
  55 competitors, lot set (true quality of the base set):
  LOT-1 540 kg d2.5 m11.0 s16 · LOT-2 300 kg d5.8 m11.5 s15 · LOT-3 540 kg d1.8 m12.8 s16 · LOT-4 120 kg d9.0 m13.0 s14.
- `day20_config(festival_weight=1.4, festival_share=0.35, hoarder_share=0.0)`: 15 rounds, 2 practice, calendar
  R1–5 w1.0 · R6–8 w=festival_weight share=festival_share · R9–12 w1.0 · R13–14 w0.6 · R15 w0.4; 55 competitors; 45 bags in 5 lots:
  L1 600 kg d1.8 m11.2 s17 · L2 540 kg d2.7 m12.0 s16 · L3 600 kg d5.5 m11.8 s15 · L4 480 kg d9.0 m13.6 s14 · L5 480 kg d6.5 m12.3 s15;
  policy mix herd 0.60−hoarder_share, adaptive 0.20, dumper 0.10, random 0.10, hoarder hoarder_share.

## Also deliver
- `sim/__init__.py` (empty).
- A `if __name__ == "__main__":` block: run `day18_config()` seed 1 and print per round: total wanted, total bought, total offers, and our results.
- Do not modify any existing project file. Only create files under `sim/`.

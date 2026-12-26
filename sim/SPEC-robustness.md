# Spec: robustness extensions for the simulator (Codex)

Context: `sim/market_sim.py` is calibrated to day 18 (`python -m sim.validate` → 19/19). Do NOT change existing
default behaviour: `day18_config()` + validation must still give 19/19. Add only.

## A. New competitor policy "refined" (a better-prepared team, ~48 h of development)
Add `"refined"` to the policies handled in `_policy_markup`, `_competitor_offers` and the per-round update:
- **Per-BUYER markup ladder** (key = buyer name), starting at Commercial 1.02, Instant 0.95, Specialty 1.05.
  After each round, per buyer: all of its offers to that buyer ACCEPTED → +0.015; any OUTBID → −0.02;
  ABOVE_LIMIT → −0.03 and remember a cap of (that markup − 0.01) for that buyer, never exceeded later.
- **Spec safety margin on its sample**: it only offers a lot to an RFQ if sample defect ≤ max − 0.3 and moisture ≤ max − 0.25
  (Specialty also needs sample screen ≥ min_screen + 1). After a SPEC_MISMATCH it never offers that lot to that buyer again.
- **Routing**: the buyer whose current ladder markup × est value is highest.
- **Festival-aware**: if the calendar has festival rounds, before the first one it keeps its Specialty-eligible lots
  (eligible with the margin) for Specialty RFQs only (max 1 bag/round to them), then offers them in festival rounds at ladder + 0.03.
- **Pacing**: even pace (cfg.competitor_pace), and in the last 2 rounds it offers everything left at ladder − 0.03.

## B. Random lot sets from real sandbox lots
Add `sandbox_lot_pool()` → list of true-quality dicts `{defect_pct, moisture_pct, screen}` from every
`scratch/orchestrator/*/game*-reveal.json` (`lots[].true`). Add `random_lot_set(rng, n_lots=5, total_kg=2700)`:
pick n distinct pool entries, kg = total split in whole 60-kg bags as evenly as possible, lot ids "L1".."L5".
`day20_config(...)` gets a new keyword `lot_set=None` (None = the existing fixed day-20 set) and `policy_mix=None`
(None = the existing default mix).

## C. Runner `sim/robustness.py` (`python -m sim.robustness [seeds]`, default 30)
Load `.env` tuning keys exactly like `sim/experiments.py` does (skip keys starting MARKET, TEAM, LLM) BEFORE importing the sim.
Grid (every cell uses the same seeds, so comparisons are paired):
- competitor mix: `day18` (current default), `refined30` (herd .35, adaptive .15, dumper .10, random .10, refined .30),
  `refined60` (herd .15, adaptive .05, dumper .10, random .10, refined .60)
- festival: `none` (15 rounds, all weight 1.0, no share), `mild` (w1.2, share 0.25), `strong` (w1.4, share 0.35)
- lot set: `fixed` (existing day-20 set) and `random` (a new `random_lot_set` per seed, seeded by the seed number)
- our setups (agent_env overrides): `default` {} · `no_hold` {"FEST_ROBUST_SCREEN": "99"} · `hold6` {"FEST_T_HIGH": "99", "FEST_T_LOW": "99", "FEST_HOLD_BAGS": "6"}
  · `no_practice` {"PRACTICE_PROBES": "0"} · `open105` {"FEST_OPEN": "1.05"}
Per cell record: mean/sd of our PR, mean rank (/56), share top-3, mean kg unsold; and the MARKET stats of the default runs:
mean price spread per buyer type and overall fill (same definitions as `sim/validate.py`).
Output `sim/robustness_report.md`:
1. Table per (mix, festival, lot set): each setup's PR, rank, top-3, unsold; and for each non-default setup Δ PR vs default with a paired t
   (mean of per-seed differences ÷ (sd ÷ √n)).
2. Table "market under better-prepared teams": per mix (festival none, fixed lots, default setup): price spread by type, overall fill, our PR and rank.
3. A summary table: for each non-default setup, in how many of the 18 (mix × festival × lot set) cells it is worse than default with t < −2,
   better with t > 2, or neither.
Print progress (one line per cell) and finish in under ~45 min for 30 seeds; use multiprocessing if needed.

## Rules
Create/modify only files under `sim/`. Run `python -m sim.validate --seeds 10` at the end to confirm 19/19 still pass,
and run `python -m sim.robustness 2` as a smoke test. Report what you ran and the results.

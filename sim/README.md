# Market simulator (calibrated to day 18): results for day 20

Built by Codex (engine `market_sim.py`) and Gemini (validator `validate.py`); specs, review, calibration and experiments by Claude.

## How it works
- 55 simulated teams + our real agent (`strategy.decide`, match-day `.env` tuning). Every team gets the same lot set with
  small true-quality shifts, its own noisy samples (defect sd 0.46, moisture 0.40, screen ±1 in 26%), and estimates value
  with the published formula.
- Competitor policies: herd 60% (≈1.00 × est. value, Instant ≈0.935), adaptive 20%, late dumper 10%, random 10%;
  optional festival hoarders.
- Buyers: the 6 real buyers and specs; secret ceilings from sandbox stats (±2% per game); clearing by price ÷ TRUE value,
  pay-as-bid, spec checked on true quality.
- Demand = 90% of total supply (exact rule found on day 18 and in all 36 sandbox games), spread by calendar weight.

## Validation: does it reproduce the real day-18 market? (`python -m sim.validate --seeds 30`)
**19 / 19 statistics inside their bands**: demand 9,480 kg/round and its type split, overall fill 0.86, buyer 1 at 100% and
buyer 2 at 0%, Commercial and Instant fills, ~170 offers/round with a late decline of 0.72 (real 0.69), price spreads
(Commercial 0.19 vs 0.22, Instant 0.26 vs 0.29, Specialty 0.04 vs 0.04) and the tight Specialty price clusters.
Calibrated knobs: herd Instant markup 0.935 (was 0.97: Instant buyers starved) and competitor pace 1.0 (was 1.4: teams sold out too early).
Not matched: the exact per-round price path (the sim's lot mix differs from the real one).

## Day-20 experiments (`python -m sim.experiments 24`; 24 paired seeds per setup, Δ = same markets, t = paired t)
| question | answer | evidence (Δ PR vs default, 3 scenarios) |
|---|---|---|
| Keep the festival hold? | **Yes** | no hold: −0.0029 (t −2.4), −0.0014 (t −0.8), −0.0046 (t −2.2) |
| Fixed 6 bags vs adaptive hold | **Adaptive** | always 6: −0.0030 (t −2.1), −0.0020 (t −0.9), −0.0059 (t −2.9) |
| Hold 15 vs adaptive | no difference here | the test lot set has only 10 robust bags, so the cap never binds |
| Festival opening 1.10 vs 1.05 | 1.10, marginally | 1.05: −0.0011, −0.0010, −0.0008 (not significant) |
| Practice-round probes | **Yes** | no probes: −0.0041 (t −1.7), −0.0014 (t −0.6), −0.0065 (t −3.1) |
Default agent: PR 0.973–0.976, average rank 5.5–6.8 of 56, top-3 in 38–42% of games, ~0 kg unsold.
Effects are small (0.1–0.6 PR points) next to game-to-game noise (~1%), which is why the comparisons are paired.

## Agent change found by the simulator
An unverified lot is now sent to at most ONE Specialty RFQ per round (`strategy.rule_plan`). The sim showed the agent
putting all 5 bags of one borderline lot on four buyers at once; all 5 failed spec together.

## Limits (read before trusting the numbers)
- The festival mechanics (weight 1.2–1.4, Specialty share 0.25–0.35) and the hoarder behaviour are assumptions; day 20 is the first real festival.
- The day-20 lot set in the sim is invented (the real one is revealed at SETUP).
- Calibrated on ONE real game (day 18). Teams will be better prepared on day 20 (48 h vs 24 h), so expect a thinner herd.
- Ceilings are fixed per game; real buyers may vary within a game.

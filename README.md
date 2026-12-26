# Team 42 — Track 3 Autonomous Green Robusta Trading Agent

Autonomous trading agent for **TESA Top Gun Rally 2026 — Track 3 (Green Robusta Coffee Market)**, built on top of the organizer starter [`khthana/Coffee-TESA-starter`](https://github.com/khthana/Coffee-TESA-starter) (`upstream` remote).

For AI assistant context, architecture notes, and hard constraints, see [`AGENTS.md`](AGENTS.md).

## What Was Built on Top of the Starter

- **Adaptive Pricing & Buyer Tracking (`strategy.py`):** Supports `pressure` mode (default: inventory pressure + observed buyer ceilings/fill rates) and `time` mode (round-based decay curve), festival hold logic (`FEST_HOLD_BAGS`, `FEST_OPEN`), single-lot Specialty exposure control, and guardrails enforcing spec checks, duplicate prevention, 60 kg multiples, and round capacity.
- **Practice-Round Probing (`practice.py`):** Uses practice rounds to map buyer price limits, clearing ranges, and borderline lot specs before scored rounds.
- **Evidence-Based Lot Revaluation (`appraisal.py`, `memory.py`):** Computes True Value (TV) from published calendar rules with optional uncertainty hedging (`APPR_HEDGE=1`), persists per-game trade history (`logs/memory-*.json`), and adjusts trading TV from accepted/rejected offer evidence (`REVALUE=1`).
- **Fallback Build (`fallback/`):** Tested pre-spec-10 backup build (`fallback/main.py`) sharing the parent `.env` and `logs/` for quick recovery between rounds.
- **Calibrated Offline Simulator (`sim/`):** 55 simulated competitor teams + the real `strategy.decide()` agent, calibrated against Day 18 (19/19 validation statistics inside bands). See [`sim/README.md`](sim/README.md) for validation and Day-20 experiment results.
- **Match Monitor (`tools/watch_match.py`):** Live/replay watcher scanning `logs/` for stalled rounds, errors, unexpected outcomes, and LLM usage anomalies.
- **Sandbox API Lab (`notebooks/api-tests/`):** Standalone sandbox runners, RFQ range analysis, price-model scripts, charts, and Markdown reports (raw `*.jsonl` captures are gitignored).

## Quickstart (Windows PowerShell)

```powershell
# 1. Environment & config
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
copy .env.example .env   # fill in MARKET_URL, TEAM_KEY, LLM_BASE_URL, LLM_MODEL

# 2. Run the live/sandbox agent
.venv/Scripts/python main.py
.venv/Scripts/python main.py --forever --advance   # sandbox only

# 3. Backup build (only between rounds if main misbehaves)
.venv/Scripts/python fallback/main.py

# 4. Monitor a live or recorded match
.venv/Scripts/python tools/watch_match.py
.venv/Scripts/python tools/watch_match.py --replay

# 5. Offline simulator validation & paired experiments
.venv/Scripts/python -m sim.validate --seeds 30
.venv/Scripts/python -m sim.experiments 24
```

Key environment flags are documented in [`.env.example`](.env.example) and [`AGENTS.md`](AGENTS.md). Set `USE_LLM=0` to run rule-only without calling the LLM gateway.

## Key Files

| Path | Description |
| --- | --- |
| `main.py` | Main phase loop, appraisal submission, batch/single offer submission, and logging. |
| `strategy.py` | Candidate generation, pricing modes (`pressure` / `time`), festival hold, LLM + rule merge, and `guard()`. |
| `practice.py` | Practice-round price/spec probing planner. |
| `appraisal.py` | Published TV formula and optional hedged valuation (`APPR_HEDGE`). |
| `memory.py` | Per-game JSON state and cleared-result join (`logs/memory-*.json`). |
| `llm.py` | OpenAI-compatible LLM client with JSON schema output and timeout fallback. |
| `market.py` | `httpx` market API client with request pacing (≥ 0.25 s) and 429 retry handling. |
| `pack.py` | Submission packager (`handin.zip` / `--send` to `/v1/handin`). |
| `fallback/` | Pre-spec-10 backup build (`fallback/README.md`). |
| `sim/` | Calibrated offline market simulator, validator, and paired experiments (`sim/README.md`). |
| `tools/watch_match.py` | Local match watcher for `logs/`. |
| `notebooks/api-tests/` | Standalone sandbox API runners, RFQ range analysis, price-model scripts, charts, and reports (`*.jsonl` raw captures are gitignored). |
| `presentation/doc and pic/chumphon_robusta_aiot_presentation_concept.md` | Pitching concept notes. |
| `TGR2026_Day18_PM_Plan.md` | Day 18 Track 3 PM plan. |

## Hand-in & Competition Rules

- **LLM Gateway (Stages 2–3):** Only the organizers' event LLM gateway is allowed during scored rounds. External cloud LLMs or local Ollama are disqualified.
- **Autonomy & API limits:** Trading must be fully autonomous during live rounds. Keep API calls ≤ 5 req/sec, always read timing from `/v1/state` (`seconds_left`), and submit offers in **60 kg** multiples.
- **Logs:** `logs/decisions.jsonl` is audited against server records — never edit or trim it.
- **Submission (`pack.py`):** Run only when staff call the team (within 10 minutes after close):
  ```powershell
  .venv/Scripts/python pack.py --send
  ```
  `pack.py` excludes `.env*` (except `.env.example`), `.venv`, `__pycache__`, `.git`, `*.zip`, and files > 5 MB outside `logs/`.

## Related Repositories

- **Upstream starter:** https://github.com/khthana/Coffee-TESA-starter (`upstream` remote; no longer publicly accessible)
- **Private starter & docs archive:** Organizer slides, training notebooks, the Thai API manual (`คู่มือ-API.md`), pitching announcement PDF, and `HANDIN_CLEANUP.md` are excluded from this public repository and backed up in a private archive repo (`TESA2026_Coffee_Starter_Archive`).
- **Pre-camp research, prototypes & dashboard:** https://github.com/vacation0629/TESA2026_Coffee_PreCamp
- **Project Management Kit:** https://github.com/pmtgr2026-prog/TGR2026-PM-Kit

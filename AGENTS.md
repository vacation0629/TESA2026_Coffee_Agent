# AGENTS.md — Team 42 Track 3 Trading Agent (`Coffee-TESA-starter`)

## Project Identity

This repository is **Team 42's live autonomous trading agent** for **TESA Top Gun Rally 2026 — Track 3 (Green Robusta Coffee Market)**, built on top of the organizer starter repository:

- **Upstream starter:** `https://github.com/khthana/Coffee-TESA-starter` (remote: `upstream`)

### Related Separate Repositories
- **Pre-camp research, prototypes & dashboard:** `https://github.com/vacation0629/TESA2026_Coffee_PreCamp` (lives in the parent `Coffee2026/` directory locally; reflects early pre-camp speculation, not the live agent).
- **Project Management Kit:** `https://github.com/pmtgr2026-prog/TGR2026-PM-Kit` (PM templates, daily plans, risk registers, and camp reports).

## Architecture & Key Files

| Path | Role |
| --- | --- |
| `main.py` | Live/sandbox phase loop. Loads `.env`, computes appraisals, polls `/v1/state` using server `seconds_left`, calls `strategy.decide()`, submits batches (with single-offer fallback), and writes logs. |
| `market.py` | Synchronous `httpx` API client (`GET /v1/state`, `GET /v1/calendar`, `POST /v1/appraisals`, `POST /v1/offers:batch`, `POST /v1/offers`). Enforces ≥ 0.25 s request spacing and handles HTTP 429 retries. |
| `appraisal.py` | True Value (TV) formula from published calendar rules (`defect_pct`, `moisture_pct`, `screen`). Supports optional uncertainty hedging (`APPR_HEDGE=1`). |
| `strategy.py` | Core decision engine: eligible lot/RFQ candidates, adaptive `pressure` (default) vs `time` pricing, buyer ceiling tracking, stock/festival hold logic, LLM plan integration + rule fill, `guard()` validation, and evidence-based lot revaluation (`REVALUE`). |
| `practice.py` | Practice-round probing planner (`PRACTICE_PROBES=1`): sends small offers to map buyer ceilings/clearing ranges and test borderline specs. |
| `memory.py` | Per-game JSON persistence (`logs/memory-*.json`) joining sent proposals with cleared results and observations. Uses `Memory(None)` in offline simulations. |
| `llm.py` | OpenAI-compatible gateway adapter with JSON schema output, strict round-budget timeouts, and non-throwing fallback to rule-only decisions. |
| `pack.py` | Builds `handin.zip` (excludes `.env*`, `.venv`, `.git`, `__pycache__`, `*.zip`, files > 5 MB outside `logs/`). `--send` uploads via `POST /v1/handin`. |
| `fallback/` | Pre-spec-10 backup build (`fallback/main.py`) sharing parent `.env` and `logs/`. Use only between rounds if the main build misbehaves. |
| `tools/watch_match.py` | Local match monitor reading `logs/` (supports live polling and `--replay`). |
| `sim/` | Offline market simulator calibrated to Day 18 (`market_sim.py`, `validate.py`, `experiments.py`, `robustness.py`, `regime_tuning.py`, `paired_build.py`). |
| `notebooks/api-tests/` | Historical standalone sandbox runners, RFQ range/price-model scripts, charts, and Markdown reports (`*.jsonl` raw captures are gitignored). |

## Key Commands (Windows PowerShell)

```powershell
# Live or sandbox agent
.venv/Scripts/python main.py
.venv/Scripts/python main.py --forever --advance   # sandbox only

# Backup build (between rounds only, if main misbehaves)
.venv/Scripts/python fallback/main.py

# Match watcher
.venv/Scripts/python tools/watch_match.py
.venv/Scripts/python tools/watch_match.py --replay

# Offline simulator validation & paired experiments
.venv/Scripts/python -m sim.validate --seeds 30
.venv/Scripts/python -m sim.experiments 24

# Build / submit hand-in archive
.venv/Scripts/python pack.py
.venv/Scripts/python pack.py --send   # only when staff request hand-in
```

## Important Environment Flags

Configure via `.env` (copy from `.env.example`; never commit `.env` or `.env.sandbox`):

- **Connection & LLM:** `MARKET_URL`, `TEAM_KEY`, `USE_LLM`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT`, `LLM_THINKING`
- **Strategy & pricing:** `PRICING_MODE` (`pressure` default, or `time`), `MARKUP_SPECIALTY`, `MARKUP_COMMERCIAL`, `MARKUP_INSTANT`, `MIN_MARKUP`, `SELL_PACE`, `FILL_EST`
- **Probing, revaluation & festival:** `PRACTICE_PROBES`, `EDGE_PROBES`, `REVALUE`, `APPR_HEDGE`, `FEST_HOLD_BAGS`, `FEST_OPEN`, `FEST_OPEN_GLUT`

## Hard Competition & Safety Constraints

1. **Secrets & git hygiene:** Never hard-code `sk-T*` API keys. Never commit `.env`, `.env.sandbox`, `logs/`, `scratch/`, `sim/paired/`, `*.jsonl`, `*.ndjson`, or `handin.zip`. Organizer materials (`slides/`, training notebooks, `คู่มือ-API.md`, pitching announcement PDF) and `HANDIN_CLEANUP.md` are gitignored in this public repo and backed up privately in `TESA2026_Coffee_Starter_Archive`.
2. **Audit log integrity:** Never edit, trim, or delete rows in `logs/decisions.jsonl` — judges compare it against server records during hand-in.
3. **Market API rules:**
   - Offer weights must be multiples of **60 kg** (1 bag = 60 kg), within remaining lot stock, RFQ demand, and round capacity.
   - Rate limit: **≤ 5 API calls/sec** (enforced in `market.py`).
   - Always read round timing from `/v1/state` (`seconds_left`); never hard-code round duration.
4. **LLM & autonomy rules (Stages 2–3):**
   - Only the **event LLM gateway** is permitted during scored rounds (external cloud LLMs or local Ollama are disqualified).
   - Trading must be fully autonomous during live rounds — no manual bid overrides.

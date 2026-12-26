"""Coffee market starter agent: poll the market, appraise once, send offers every round.

    python main.py              # play until the market closes
    python main.py --forever    # sandbox: keep playing game after game
"""
import hashlib
import json
import os
import random
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

# FALLBACK BUILD: code from this folder, but .env and logs/ from the project root (same memory, same log)
HERE = Path(__file__).resolve().parent.parent
LOGS = HERE / "logs"


def load_env(path: Path) -> None:
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


# Ensure environment variables are loaded before importing strategy and modules
load_env(HERE / ".env")

import strategy
from appraisal import appraisal_items, estimate_lots
from llm import LLM
from market import Market, MarketError
from memory import Memory


def log(event: str, **data) -> None:
    LOGS.mkdir(exist_ok=True)
    row = {"time": datetime.now().isoformat(timespec="seconds"), "event": event, **data}
    with open(LOGS / "decisions.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    short = {k: v for k, v in data.items() if k not in ("offers", "notes")}
    print(row["time"][11:], event, json.dumps(short, ensure_ascii=False)[:160], flush=True)


def url_host(url: str | None) -> str | None:
    try:
        parsed = urlsplit(url or "")
        host, port = parsed.hostname, parsed.port
    except ValueError:
        return None
    if host is None:
        return None
    if ":" in host:
        host = f"[{host}]"
    return f"{host}:{port}" if port is not None else host


def record_run_config() -> None:
    try:
        timeout = os.environ.get("LLM_TIMEOUT", "60")
        try:
            timeout = float(timeout)
        except ValueError:
            pass
        row = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "market_url_host": url_host(os.environ.get("MARKET_URL")),
            "use_llm": os.environ.get("USE_LLM", "1") == "1",
            "llm_model": os.environ.get("LLM_MODEL"),
            "llm_base_url_host": url_host(os.environ.get("LLM_BASE_URL")),
            "llm_timeout": timeout,
            "llm_thinking": os.environ.get("LLM_THINKING") == "1",
            "pricing_mode": os.environ.get("PRICING_MODE", "pressure"),
        }
        for name in ("MARKUP_SPECIALTY", "MARKUP_COMMERCIAL", "MARKUP_INSTANT", "SELL_PACE", "MIN_MARKUP",
                     "BUYER_LADDER_TYPES", "DELTA_END", "PRACTICE_PROBES"):
            if name in os.environ:
                row[name] = os.environ[name]
        row = {key: value for key, value in row.items() if not isinstance(value, str) or "sk-" not in value}
        LOGS.mkdir(exist_ok=True)
        with (LOGS / "run_config.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass  # Configuration logging must never interrupt play.


class LLMUsage:
    def __init__(self) -> None:
        self.cum_calls = 0
        self.cum_total_tokens = 0
        self.recent_calls: deque[float] = deque()

    def record(self, round_id: str, llm: LLM | None) -> None:
        try:
            last_usage = llm.last_usage if llm is not None else None
            last_error = llm.last_error if llm is not None else None
            called = last_usage is not None or last_error is not None
            usage = last_usage or {}
            total_tokens = usage.get("total_tokens", 0)
            now = time.monotonic()
            if called:
                self.cum_calls += 1
                self.cum_total_tokens += total_tokens
                self.recent_calls.append(now)
            while self.recent_calls and self.recent_calls[0] <= now - 60:
                self.recent_calls.popleft()
            calls_last_60s = len(self.recent_calls)
            rate_warning = calls_last_60s >= 15
            row = {
                "time": datetime.now().isoformat(timespec="seconds"),
                "round": round_id,
                "use_llm": llm is not None,
                "llm_called": called,
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": total_tokens,
                "error": last_error or None,
                "cum_calls": self.cum_calls,
                "cum_total_tokens": self.cum_total_tokens,
                "calls_last_60s": calls_last_60s,
                "rate_warning": rate_warning,
            }
            LOGS.mkdir(exist_ok=True)
            with (LOGS / "llm_usage.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if rate_warning:
                print(f"LLM rate warning: {calls_last_60s} calls in the last 60 seconds", flush=True)
        except Exception:
            pass  # Usage logging must never interrupt play.


def _redact_log_secrets(value):
    if isinstance(value, str):
        return "[redacted]" if "sk-" in value else value
    if isinstance(value, dict):
        return {key: _redact_log_secrets(item) for key, item in value.items()
                if not isinstance(key, str) or "sk-" not in key}
    if isinstance(value, (list, tuple)):
        return [_redact_log_secrets(item) for item in value]
    return value


def record_lots(state: dict, game_tag: str, tv: dict[str, float]) -> None:
    try:
        row = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "market": state["market"],
            "game": game_tag,
            "lots": [{key: lot[key] for key in ("lot_id", "kg_total", "sample")} for lot in state["lots"]],
            "tv": tv,
        }
        line = json.dumps(_redact_log_secrets(row), ensure_ascii=False)
        LOGS.mkdir(exist_ok=True)
        with (LOGS / "lots.jsonl").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass  # Lot logging must never interrupt play.


def record_placement(api: Market, state: dict, game_tag: str) -> None:
    try:
        game = {"time": datetime.now().isoformat(timespec="seconds"), "market": state.get("market"), "game": game_tag}
        message = None
        try:
            leaderboard = api.call("GET", "/v1/leaderboard")
            ranking = leaderboard["ranking"]
            our_rank = next((row["rank"] for row in ranking if row["team_id"] == state.get("team_id")), None)
            reveal = api.call("GET", "/v1/sandbox/reveal") if state["market"] == "sandbox" else None
            score = reveal["score"] if reveal is not None else None
            row = {
                **game,
                "our_rank": our_rank,
                "teams": len(ranking),
                "leaderboard_frozen": leaderboard["frozen"],
                "leaderboard_final": leaderboard["final"],
                "bots": sum(row["team_id"].startswith("BOT") for row in ranking),
                "standings": state["standings"],
                "score": score,
            }
            if reveal is not None:
                row["reveal_lots"] = reveal.get("lots")
            line = json.dumps(_redact_log_secrets(row), ensure_ascii=False)
            message = f"placement: rank {our_rank} / {len(ranking)}"
            if score is not None:
                message += f" (total {score['total']})"
        except Exception as e:
            row = {**game, "error": f"{type(e).__name__}: {e}"}
            line = json.dumps(_redact_log_secrets(row), ensure_ascii=False)
            message = None
        LOGS.mkdir(exist_ok=True)
        with (LOGS / "placement.jsonl").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        if message is not None and "sk-" not in message:
            print(message, flush=True)
    except Exception:
        pass  # Placement logging must never interrupt play.


def send_offers(api: Market, offers: list[dict]) -> list[dict]:
    """Send all offers at once; if the batch is rejected, send them one by one and skip the bad ones."""
    try:
        return api.offer_batch(offers)["offers"]
    except MarketError as e:
        log("batch_rejected", error=str(e))
    sent = []
    for o in offers:
        try:
            sent.append(api.offer(o))
        except MarketError as e:
            log("offer_rejected", offer=o, error=str(e))
    return sent


def play(api: Market, llm: LLM | None, forever: bool, advance: bool = False) -> None:
    while True:
        try:
            info = api.calendar()
            break
        except Exception as e:
            log("calendar_waiting", error=str(e))
            time.sleep(2)
    record_run_config()
    llm_usage = LLMUsage()
    rules = info["rules"]
    memory, tv, acted, game = None, {}, set(), None
    rng = random.Random()
    while True:
        try:
            state = api.state()
        except Exception as e:                      # noqa: BLE001 — never die on a network error
            log("state_error", error=str(e))
            time.sleep(3)
            continue
        # the sandbox reuses lot ids every game, so the samples are what tell one game from the next
        lots_key = tuple(sorted((l["lot_id"], json.dumps(l["sample"], sort_keys=True)) for l in state["lots"]))
        if lots_key != game:                        # new game (or sandbox reset): start fresh
            game, acted, tv = lots_key, set(), estimate_lots(rules, state["lots"])
            tag = hashlib.sha1(repr(lots_key).encode()).hexdigest()[:8]
            memory = Memory(LOGS / f"memory-{state['market']}-{tag}.json")
            log("new_game", market=state["market"], lots=len(state["lots"]), tv=tv)
            record_lots(state, tag, tv)
        phase = state["phase"]

        if phase == "APPRAISAL" and not state["appraisal_submitted"]:
            try:
                api.appraise(appraisal_items(rules, state["lots"], tv))
                log("appraisal_sent", tv=tv)
                if advance and state.get("market") == "sandbox":
                    try:
                        api.call("POST", "/v1/sandbox/advance")
                        log("sandbox_advance", phase="APPRAISAL")
                    except Exception:
                        pass
            except MarketError as e:
                log("appraisal_error", error=str(e))

        elif phase == "ROUND_OPEN" and not state["paused"] and state["round"]["round_id"] not in acted:
            rid = state["round"]["round_id"]
            acted.add(rid)
            memory.record_results(state["last_results"])
            if any(o["round_id"] == rid for o in state["my_open_offers"]):
                # restarted after sending this round: the market already holds our offers, and a new batch
                # would replace them (capacity_left_kg no longer counts them, so it would offer less)
                log("round_already_sent", round=rid, n=len(state["my_open_offers"]))
                continue
            ctx = strategy.Context(rules, info["calendar"], tv, rng, memory, llm, state["seconds_left"] or 999)
            t0 = time.time()
            try:
                if llm is not None:
                    llm.last_usage = llm.last_error = None
            except Exception:
                pass  # Usage tracking must never interrupt play.
            try:
                offers, source = strategy.decide(state, ctx)
            except Exception as e:                  # noqa: BLE001 — a bug in strategy must not stop the agent
                log("strategy_crashed", error=repr(e))
                offers, source = strategy.guard(state, ctx, strategy.rule_plan(state, ctx, strategy.candidates(state, ctx))), "rules"
            llm_usage.record(rid, llm)
            sent = send_offers(api, offers) if offers else []
            memory.record_sent(rid, offers, state, tv)
            log("offers_sent", round=rid, source=source, n=len(sent), kg=sum(o["kg"] for o in sent),
                seconds=round(time.time() - t0, 1), offers=offers, notes=ctx.notes)
            if advance and state.get("market") == "sandbox":
                try:
                    api.call("POST", "/v1/sandbox/advance")
                    log("sandbox_advance", round=rid)
                except Exception:
                    pass

        elif phase == "CLOSED" and game is not None and "closed" not in acted:
            acted.add("closed")
            memory.record_results(state["last_results"])
            log("market_closed", standings=state["standings"])
            record_placement(api, state, tag)
            if not forever:
                return

        # Read the clock from the server; never hard-code round times.
        left = state["seconds_left"] or 5
        time.sleep(min(5.0, max(0.5, left + 0.2)))


def main() -> None:
    load_env(HERE / ".env")
    api = Market(os.environ["MARKET_URL"], os.environ["TEAM_KEY"])
    llm = None
    if os.environ.get("USE_LLM", "1") == "1":
        api_key = os.environ.get("LLM_API_KEY") or os.environ.get("TEAM_KEY") or "none"
        llm = LLM(os.environ["LLM_BASE_URL"], os.environ["LLM_MODEL"], api_key,
                  timeout=float(os.environ.get("LLM_TIMEOUT", "60")), thinking=os.environ.get("LLM_THINKING") == "1")
    play(api, llm, "--forever" in sys.argv, advance="--advance" in sys.argv)


if __name__ == "__main__":
    main()

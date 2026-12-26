"""Read match logs and report faults without interacting with the agent or market."""

import argparse
import json
import re
import time
from collections import Counter, defaultdict, deque
from datetime import datetime
from pathlib import Path


ROUND_SECONDS = 180
STALL_ROUNDS = 2
POLL_SECONDS = 5
NETWORK_ERRORS = 3
NETWORK_WINDOW_SECONDS = 60
NETWORK_RESTART_MINUTES = 5
REVALUE_MIN, REVALUE_MAX = 0.55, 1.70
ABOVE_LIMIT_ROUNDS = 2
PROBE_ROUNDS = 3
FESTIVAL = (6, 8)
PRICE_MIN, PRICE_MAX = 0.80, 1.35
ERROR_ROUNDS = 2
STOCK_START_ROUND = 10
TOTAL_REAL_ROUNDS = 15
STOCK_ROUND_KG = 2 * 300

ROUND_EVENTS = {"offers_sent", "round_already_sent"}
ROUND_ERRORS = {"batch_rejected", "strategy_crashed"}
WARNINGS = {"C2", "C11"}
SWITCHES = {
    "C3": "USE_LLM=0",
    "C4": "PRACTICE_PROBES=0",
    "C5": "REVALUE=0",
    "C6": "REVALUE=0",
    "C7": "EDGE_PROBES=0",
    "C8": "FEST_ROBUST_SCREEN=99",
}
REVALUE_NOTE = re.compile(r"^revalue:\s+(\S+)\s+(\S+)\s*->\s*(\S+)")
HOLD_NOTE = re.compile(r"^festival_T\s+\S+\s*->\s*hold\s+(\d+)\s+bags\b")
LOT_WORD = re.compile(r"[\w.-]+")
BUYER_TYPE = re.compile(r"\b(?:SPECIALTY|COMMERCIAL|INSTANT)\b", re.ASCII)


def json_lines(path):
    try:
        with path.open("rb") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue  # The agent may still be appending this line.
                if isinstance(row, dict):
                    yield row
    except FileNotFoundError:
        return


def stamp(row):
    try:
        return datetime.fromisoformat(row.get("time", "")).timestamp()
    except (TypeError, ValueError):
        return None


def real_round(rid):
    return int(rid[1:]) if re.fullmatch(r"R[0-9]+", rid) else 0


def split_games(rows):
    starts = [0]
    game = None
    closed = False
    for index, row in enumerate(rows):
        if row["event"] == "new_game":
            identity = (row.get("market"), row.get("tv"))
            if (game is not None and game != identity) or closed:
                starts.append(index)
            game, closed = identity, False
        elif row["event"] == "market_closed":
            closed = True
    return [(start, rows[start:end]) for start, end in zip(starts, starts[1:] + [len(rows)])]


def memory_files(logs):
    files = []
    for path in logs.glob("memory-*.json"):
        try:
            files.append((path.stat().st_mtime_ns, path))
        except FileNotFoundError:
            continue
    for _, path in sorted(files, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, PermissionError, ValueError):
            continue
        if isinstance(data, dict):
            yield path.stem, data


def offer_signature(offers):
    return Counter((o.get("lot_id"), o.get("rfq_id"), o.get("kg"), o.get("price_per_kg")) for o in offers)


def match_memory(snapshots, decisions, metadata, latest):
    tags = {row["game"] for row in metadata if row.get("game")}
    for name, memory in snapshots:
        if name.rsplit("-", 1)[-1] in tags:
            return memory
    if latest:
        return snapshots[0][1] if snapshots else {}
    # Older logs lack game tags, and sandbox lot IDs are reused across games.
    offers = {row["round"]: offer_signature(row["offers"]) for row in decisions
              if row["event"] == "offers_sent" and row.get("offers")}
    matches = [memory for _, memory in snapshots if offers and all(
        signature == offer_signature(memory.get("sent", {}).get(rid, []))
        for rid, signature in offers.items())]
    return matches[0] if len(matches) == 1 else {}


def buyer_type(offer):
    rfq = offer.get("rfq", offer.get("rfq_id", ""))
    if isinstance(rfq, dict):
        rfq = rfq.get("buyer_type", "")
    label = BUYER_TYPE.search(rfq) if isinstance(rfq, str) else None
    return offer.get("buyer_type") or (label[0] if label else None)


def no_specialty(event, cleared, sent):
    offers = event.get("offers", [])
    if cleared is not None and "observations" in cleared:
        # Cleared observations describe submitted offers, including any that did not sell.
        offers = cleared.get("observations", [])
    elif event.get("n") == 0 or event.get("kg") == 0:
        return True
    elif not offers:
        return False
    types = {o["rfq_id"]: kind for o in sent + event.get("offers", [])
             if o.get("rfq_id") and (kind := buyer_type(o))}
    if cleared:
        types.update({rfq["rfq_id"]: rfq["buyer_type"] for rfq in cleared.get("market_summary", [])
                      if rfq.get("rfq_id") and rfq.get("buyer_type")})
    for offer in offers:
        kind = buyer_type(offer) or types.get(offer.get("rfq_id"))
        if offer.get("kg", 1) > 0 and (kind is None or kind == "SPECIALTY"):
            return False
    return True


def lot_stock(row):
    lots = row.get("lots")
    if isinstance(lots, dict):
        lots = list(lots.values())
    if isinstance(lots, list):
        quantities = [lot.get("kg_total", lot.get("kg")) if isinstance(lot, dict) else lot for lot in lots]
        if quantities and all(isinstance(kg, (int, float)) for kg in quantities):
            return sum(quantities)
    return row.get("kg_total")


class Match:
    def __init__(self, decisions, memory, metadata, festival):
        self.messages = {}
        self.active = {}
        self.seen = set()
        self.tv = {}
        self.revalued = {}
        self.probes = {}
        self.error_rounds = set()
        self.network_errors = deque()
        self.llm_calls = defaultdict(int)
        self.festival = festival
        self.sent = memory.get("sent", {})
        self.cleared = {r.get("round_id", r.get("round")): r for r in memory.get("rounds", [])}
        self.outcomes = {
            real_round(rid): r.get("observations", [])
            for rid, r in self.cleared.items() if isinstance(rid, str) and real_round(rid)
        }
        self.standings = next((r["standings"] for r in reversed(decisions + metadata) if r.get("standings")), {})
        self.stock = next((kg for row in decisions + metadata if (kg := lot_stock(row)) is not None),
                          self.standings.get("kg_total"))
        self.total_rounds = next((row["total_rounds"] for row in decisions + metadata
                                  if isinstance(row.get("total_rounds"), int)), TOTAL_REAL_ROUNDS)
        self.round = "-"

    def fire(self, criterion, rid, detail, lot=None):
        key = criterion, lot
        if key not in self.active:
            self.active[key] = None if key in self.seen else rid
        if key in self.seen:
            return
        self.seen.add(key)
        level = "WARN" if criterion in WARNINGS else "ALERT"
        if criterion in SWITCHES:
            detail += f" -> set {SWITCHES[criterion]} in .env, then restart main.py after offers_sent"
        self.messages[("alert", key)] = f"!!! {level} {criterion} {rid}: {detail}"

    def clear(self, criterion, lot=None):
        self.active.pop((criterion, lot), None)

    def round_status(self, rid, row, revalues, probes):
        if ("status", rid) in self.messages:
            return
        level = "OK"
        if self.active:
            level = "WARN" if all(key[0] in WARNINGS for key in self.active) else "ALERT"
        clock = str(row.get("time", ""))[11:19] or "--:--:--"
        self.messages[("status", rid)] = (
            f"[{rid} {clock}] offers {row.get('n', 0)} / {row.get('kg', '?')} kg | "
            f"source {row.get('source', 'already sent')} | revalue {revalues} | probes {probes} | "
            f"LLM calls {self.llm_calls[rid]} | {level}"
        )
        for (criterion, lot), started in self.active.items():
            if started == rid:
                continue
            suffix = f" {lot}" if lot else ""
            if criterion in SWITCHES:
                suffix += f" -> {SWITCHES[criterion]}"
            self.messages[("reminder", criterion, lot, rid)] = f"!!! REMINDER {criterion} {rid}:{suffix} still active"

    def check_stall(self, last, until):
        if last and last["event"] != "market_closed" and until is not None:
            last_time = stamp(last)
            if last_time is not None and until - last_time > STALL_ROUNDS * ROUND_SECONDS:
                self.fire("C1", self.round, "agent stalled or exited -> restart main.py")

    def check_network(self, event, moment):
        if moment is None:
            return
        while self.network_errors and moment - self.network_errors[0] > NETWORK_WINDOW_SECONDS:
            self.network_errors.popleft()
        if event == "state_error":
            self.network_errors.append(moment)
        if len(self.network_errors) >= NETWORK_ERRORS:
            self.fire("C2", self.round, f"network errors (self-recovers); restart only if it lasts > "
                      f"{NETWORK_RESTART_MINUTES} min")
        else:
            self.clear("C2")

    def check_revalue(self, rid, match):
        lot, old_text, new_text = match.groups()
        try:
            old, new = float(old_text), float(new_text)
        except ValueError:
            return
        self.tv[lot] = new
        self.revalued.setdefault(lot, real_round(rid))
        if old:
            ratio = new / old
            if ratio > REVALUE_MAX or ratio < REVALUE_MIN:
                self.fire("C5", rid, f"{lot} revalued {old_text} -> {new_text} (x{ratio:.2f})", lot)
            else:
                self.clear("C5", lot)

    def check_results(self, rid, number):
        if number in self.outcomes:
            for lot, first in self.revalued.items():
                streak = range(number - ABOVE_LIMIT_ROUNDS + 1, number + 1)
                if all(n >= first and any(o.get("lot_id") == lot and o.get("status") == "ABOVE_LIMIT"
                                         for o in self.outcomes.get(n, [])) for n in streak):
                    self.fire("C6", rid, f"{lot} ABOVE_LIMIT in {ABOVE_LIMIT_ROUNDS} consecutive real rounds "
                              "after revalue", lot)
                else:
                    self.clear("C6", lot)
        rounds = range(number - PROBE_ROUNDS + 1, number + 1)
        lots = set.intersection(*(self.probes.get(n, set()) for n in rounds))
        for lot in sorted(lots | {lot for criterion, lot in self.active if criterion == "C7"}):
            filled = any(o.get("lot_id") == lot and o.get("status") in {"ACCEPTED", "PARTIAL"}
                         for n in rounds for o in self.outcomes.get(n, []))
            if lot not in lots or filled:
                self.clear("C7", lot)
            elif all(n in self.outcomes for n in rounds):
                self.fire("C7", rid, f"{lot} probed in {PROBE_ROUNDS} consecutive real rounds without a fill", lot)

    def check_stock(self, rid, number, closed=False):
        if number < STOCK_START_ROUND:
            return
        left = None
        rounds_left = max(0, self.total_rounds - number + 1)
        if closed:
            left = self.standings.get("kg_remaining")
            rounds_left = 0
        sold_rounds = range(1, number + int(closed))
        if left is None and self.stock is not None and all(n in self.outcomes for n in sold_rounds):
            left = self.stock - sum(o.get("filled_kg", 0) or 0 for n in sold_rounds for o in self.outcomes[n])
        if left is not None and left > rounds_left * STOCK_ROUND_KG:
            self.fire("C11", rid, f"{left:g} kg left with {rounds_left} rounds left")
        else:
            self.clear("C11")

    def cleared_round_status(self, number):
        rid = f"R{number}"
        observations = self.outcomes[number]
        quantities = [o.get("kg") for o in observations]
        self.check_results(rid, number)
        self.check_stock(rid, number)
        self.round_status(rid, {
            "time": self.cleared[rid].get("time", ""),
            "source": "memory",
            "n": len(observations),
            "kg": sum(quantities) if all(kg is not None for kg in quantities) else "?",
        }, 0, 0)

    def check_offers(self, row, rid):
        notes = row.get("notes", [])
        practice = rid.startswith("P")
        if practice and (row.get("n") == 0 or any("practice planner failed" in n.lower() for n in notes)):
            self.fire("C4", rid, "practice planner failed or sent zero offers")
        else:
            self.clear("C4")
        revalues = [match for note in notes if (match := REVALUE_NOTE.match(note))]
        for match in revalues:
            self.check_revalue(rid, match)
        probe_notes = [n for n in notes if "probe" in n.lower() and not n.lower().startswith("practice:")]
        number = real_round(rid)
        if number:
            lots = self.tv.keys() | {o.get("lot_id") for o in row.get("offers", []) + self.outcomes.get(number, [])}
            self.probes[number] = lots.intersection(word.rstrip(".") for note in probe_notes
                                                     for word in LOT_WORD.findall(note))

        for lot, offers in group_offers(row).items():
            tv = self.tv.get(lot)
            if not tv:
                continue
            for offer in offers:
                price = offer.get("price_per_kg")
                if price is not None and not PRICE_MIN <= price / tv <= PRICE_MAX:
                    self.fire("C9", rid, f"{lot} price {price:g} / TV {tv:g} (x{price / tv:.2f}) -> "
                              "bug -> run fallback: .venv/Scripts/python fallback/main.py", lot)
                    break
            else:
                self.clear("C9", lot)

        hold = any(int(match[1]) > 0 for note in notes if (match := HOLD_NOTE.match(note)))
        if self.festival[0] <= number <= self.festival[1] and hold and no_specialty(
            row, self.cleared.get(rid), self.sent.get(rid, [])
        ):
            self.fire("C8", rid, "festival hold with zero kg offered to SPECIALTY")
        else:
            self.clear("C8")
        return len(revalues), len(probe_notes)

    def process(self, decisions, configs, usage, until):
        future_rounds = {}
        next_round = "-"
        for index in reversed(range(len(decisions))):
            row = decisions[index]
            if row["event"] in ROUND_EVENTS:
                next_round = row["round"]
            future_rounds[index] = next_round

        timeline = [(stamp(row), 0, i, row) for i, row in enumerate(configs)]
        timeline += [(stamp(row), 1, i, row) for i, row in enumerate(usage)]
        timeline += [(stamp(row), 2, i, row) for i, row in enumerate(decisions)]
        timeline.sort(key=lambda item: (item[0] if item[0] is not None else float("-inf"), item[1], item[2]))
        last = None
        last_real = 0
        decision_index = 0
        for moment, kind, index, row in timeline:
            if kind == 0:
                if row.get("use_llm") is True:
                    rid = row.get("round") or future_rounds.get(decision_index, "-")
                    self.fire("C3", self.round if rid == "-" else rid, "run configuration enables LLM")
                elif row.get("use_llm") is False:
                    self.clear("C3")
                continue
            if kind == 1:
                if row.get("llm_called") is True:
                    rid = row.get("round") or self.round
                    self.llm_calls[rid] += 1
                    self.fire("C3", rid, "LLM call recorded")
                continue

            decision_index = index + 1
            self.check_stall(last, moment)
            self.clear("C1")
            last = row
            event = row["event"]
            if row.get("round"):
                self.round = row["round"]
            self.check_network(event, moment)
            if event in {"new_game", "appraisal_sent"}:
                self.tv.update(row.get("tv", {}))
            elif event in ROUND_ERRORS:
                # main.py writes errors before the corresponding offers_sent, with no round field.
                rid = row.get("round") or future_rounds[index]
                if rid != "-":
                    self.error_rounds.add(rid)
                    if len(self.error_rounds) >= ERROR_ROUNDS:
                        self.fire("C10", rid, "batch rejected or strategy crashed in multiple rounds -> "
                                  "bug -> fallback build")
            elif event in ROUND_EVENTS:
                rid = self.round
                number = real_round(rid)
                for missed in sorted(n for n in self.outcomes if last_real < n < number):
                    self.cleared_round_status(missed)
                revalues, probes = self.check_offers(row, rid) if event == "offers_sent" else (0, 0)
                if number:
                    self.check_results(rid, number)
                    self.check_stock(rid, number)
                    last_real = max(last_real, number)
                self.round_status(rid, row, revalues, probes)
            elif event == "market_closed":
                for missed in sorted(n for n in self.outcomes if n > last_real):
                    self.cleared_round_status(missed)
                    last_real = missed
                self.check_stock(f"R{last_real}", last_real, closed=True)
        self.check_stall(last, until)
        return self.messages


def group_offers(row):
    groups = defaultdict(list)
    for offer in row.get("offers", []):
        if offer.get("lot_id"):
            groups[offer["lot_id"]].append(offer)
    return groups


def match_reports(logs, festival=FESTIVAL, now=None, *, first=None):
    decisions = [row for row in json_lines(logs / "decisions.jsonl") if row.get("event")]
    games = split_games(decisions)
    starts = [stamp(rows[0]) if rows else None for _, rows in games]
    configs = list(json_lines(logs / "run_config.jsonl"))
    usage = list(json_lines(logs / "llm_usage.jsonl"))
    metadata = list(json_lines(logs / "lots.jsonl")) + list(json_lines(logs / "placement.jsonl"))
    snapshots = list(memory_files(logs))
    for i, (start, rows) in enumerate(games):
        latest = i == len(games) - 1
        if first == -1 and not latest:
            continue
        if first is not None and start < first:
            continue
        lower = starts[i] if i else None
        upper = starts[i + 1] if not latest else None

        def belongs(row):
            moment = stamp(row)
            if moment is None:
                return latest
            return (lower is None or moment >= lower) and (upper is None or moment < upper)

        game_configs = [row for row in configs if belongs(row)]
        earlier_configs = [row for row in configs if lower is not None and stamp(row) is not None and stamp(row) < lower]
        if earlier_configs:
            game_configs.insert(0, earlier_configs[-1])
        game_metadata = [row for row in metadata if belongs(row)]
        memory = match_memory(snapshots, rows, game_metadata, latest)
        match = Match(rows, memory, game_metadata, festival)
        yield start, match.process(rows, game_configs, [row for row in usage if belongs(row)], now if latest else upper)


def festival_range(value):
    match = re.fullmatch(r"([1-9][0-9]*)-([1-9][0-9]*)", value)
    if not match or int(match[1]) > int(match[2]):
        raise argparse.ArgumentTypeError("expected a range such as 6-8")
    return int(match[1]), int(match[2])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=Path("logs"))
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--festival", type=festival_range, default=FESTIVAL, metavar="FIRST-LAST")
    args = parser.parse_args(argv)
    printed = set()
    first = None if args.replay else -1
    try:
        while True:
            for game, messages in match_reports(args.logs, args.festival, time.time(), first=first):
                for key, message in messages.items():
                    if (game, key) not in printed:
                        print(message.encode("ascii", errors="backslashreplace").decode("ascii"), flush=True)
                        printed.add((game, key))
                if first == -1:
                    first = game
            if args.replay:
                break
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

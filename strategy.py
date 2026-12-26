"""Decide this round's offers.  <- ไฟล์หลักที่ทีมควรแก้

Every round:
  1. candidates()  eligible (lot, RFQ) pairs, including one-bag spec probes
  2. llm_plan()    the LLM picks offers from those candidates: which, how many bags, what markup
  3. rule_plan()   used instead when the LLM is off, too slow, or answers nonsense
  4. guard()       every offer, from the LLM or the rules, is checked before it is sent

price_per_kg = markup × our TV estimate. A markup of 1.00 asks exactly what we think the lot is worth.
"""
import json
import math
import os
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass, field

BAG = 60
# Accelerating float-step regression price decay parameters (tuneable via .env):
# - Early stage (R1..R6): Continuous float drop starting at ~1.7% and accelerating to ~3.2% per round.
# - Final stage (R7..R8): Steep liquidation cliff (-6.5% per round) down to DELTA_END (-18%) to escape the 0.80 salvage floor.
DELTA_START = float(os.environ.get("DELTA_START", "0.04"))   # R1 optimism (+4%)
DELTA_MID = float(os.environ.get("DELTA_MID", "-0.05"))      # 75% inflection point (-5%)
DELTA_END = float(os.environ.get("DELTA_END", "-0.18"))      # Final liquidation cliff (-18%, escaping 0.80)
GAMMA = float(os.environ.get("DECAY_GAMMA", "1.25"))         # Accelerating float step exponent (~1.7%, 2.4%, 2.7%, 3.0%, 3.2%)

SIGMA_M = 0.41
EDGE_K = float(os.environ.get("EDGE_K", "2.0"))
TIER_ORDER = ["SPECIALTY", "COMMERCIAL", "INSTANT"]

# Spec safety margins for strict buyers (sample noise causes SPEC_MISMATCH near spec edges)
DEF_MARGIN = {
    "SPECIALTY": float(os.environ.get("DEF_MARGIN_SPECIALTY", "0.4")),
    "COMMERCIAL": float(os.environ.get("DEF_MARGIN_COMMERCIAL", "0.2")),
    "INSTANT": float(os.environ.get("DEF_MARGIN_INSTANT", "0.0")),
}
MOI_MARGIN = {
    "SPECIALTY": float(os.environ.get("MOI_MARGIN_SPECIALTY", "0.50")),
    "COMMERCIAL": float(os.environ.get("MOI_MARGIN_COMMERCIAL", "0.15")),
    "INSTANT": float(os.environ.get("MOI_MARGIN_INSTANT", "0.10")),
}

SCREEN_MARGIN = {"SPECIALTY": int(os.environ.get("SCREEN_MARGIN_SPECIALTY", "1"))}
# Per-buyer ladder only where buyers really differ (sandbox Fisher tests: buyer 3 vs 4 p=0.005;
# buyer 5 vs 6 p=0.43, no evidence), so INSTANT buyers share the type ladder.
BUYER_LADDER_TYPES = set(os.environ.get("BUYER_LADDER_TYPES", "COMMERCIAL,SPECIALTY").split(","))

KNOWN_BUYERS = {
    "1 ดอยช้างโรสเตอร์": "SPECIALTY",
    "2 บางกอกบลูม": "SPECIALTY",
    "3 สยามคอมเมิร์ซ": "COMMERCIAL",
    "4 ชุมพรคั่วบด": "COMMERCIAL",
    "5 อินสแตนท์ไทย": "INSTANT",
    "6 ทรีอินวันฟู้ดส์": "INSTANT",
    "ดอยช้างโรสเตอร์": "SPECIALTY",
    "บางกอกบลูม": "SPECIALTY",
    "สยามคอมเมิร์ซ": "COMMERCIAL",
    "ชุมพรคั่วบด": "COMMERCIAL",
    "อินสแตนท์ไทย": "INSTANT",
    "ทรีอินวันฟู้ดส์": "INSTANT",
}

# Markup per buyer type. Base anchor values:
MARKUP = {
    "SPECIALTY": float(os.environ.get("MARKUP_SPECIALTY", "1.18")),
    "COMMERCIAL": float(os.environ.get("MARKUP_COMMERCIAL", "1.00")),
    "INSTANT": float(os.environ.get("MARKUP_INSTANT", "0.90")),
}
MIN_MARKUP = float(os.environ.get("MIN_MARKUP", "0.85"))   # Keep well above 0.80 salvage floor
MAX_MARKUP = 1.50
PACE = float(os.environ.get("SELL_PACE", "1.7"))            # Front-load volume early (1.7x share) when prices are high

# Pricing mode: "pressure" (default) = price from stock pressure + per-buyer-type ladder;
#               "time" = the old round-number decay curve (kept for A/B tests in the sandbox).
PRICING_MODE = os.environ.get("PRICING_MODE", "pressure")
# Stock pressure p = kg left / (rounds left x round capacity x FILL_EST).
# p <= P_LOW: no discount.  Above it the markup drops PRESSURE_SLOPE per unit of p, never below DELTA_END.
FILL_EST = float(os.environ.get("FILL_EST", "0.7"))          # share of offered kg that sells, from the real run
P_LOW = float(os.environ.get("P_LOW", "1.0"))
PRESSURE_SLOPE = float(os.environ.get("PRESSURE_SLOPE", "0.15"))
# Ladder per buyer type, learned from our own results: sold -> step up, outbid/above limit -> step down.
STEP_UP = float(os.environ.get("STEP_UP", "0.015"))
STEP_DOWN = float(os.environ.get("STEP_DOWN", "0.015"))
PROBE_BUMP = float(os.environ.get("PROBE_BUMP", "0.025"))     # one small offer per round asks this much more
FESTIVAL_PRESELL = float(os.environ.get("FESTIVAL_PRESELL", "0.25"))
LOT_STEP = float(os.environ.get("LOT_STEP", "0.02"))
LOT_OFF_MIN = float(os.environ.get("LOT_OFF_MIN", "-0.08"))
RANGE_MARGIN = float(os.environ.get("RANGE_MARGIN", "0.005"))
RANGE_HEADROOM = float(os.environ.get("RANGE_HEADROOM", "0.02"))
# Off by default: sandbox limit test (14 games) showed buyer limits are on price / TRUE value, not baht,
# so a baht cap from past price_max wrongly holds back high-value lots. 1 = turn the baht cap back on.
RANGE_CAP = os.environ.get("RANGE_CAP", "0") == "1"


@dataclass
class Context:
    rules: dict                       # GET /v1/calendar -> rules
    calendar: list                    # GET /v1/calendar -> calendar
    tv: dict                          # lot_id -> our TV estimate (baht/kg)
    rng: random.Random
    memory: object = None
    llm: object = None
    seconds_left: float = 999         # time left in this round when the state was read
    notes: list = field(default_factory=list)


def spec_ok(sample: dict | None, spec: dict | None) -> bool:
    """True if sample strictly meets all criteria of RFQ spec."""
    if not sample or not spec:
        return False
    defect_ok = sample.get("defect_pct", 999.0) <= spec.get("max_defect_pct", -1.0)
    moist_ok = sample.get("moisture_pct", 999.0) <= spec.get("max_moisture_pct", -1.0)
    min_screen = spec.get("min_screen")
    screen_ok = (min_screen is None) or (sample.get("screen", 0) >= min_screen)
    return defect_ok and moist_ok and screen_ok


def spec_margin_ok(sample: dict | None, spec: dict | None, buyer_type: str = "COMMERCIAL") -> bool:
    """True if sample is inside RFQ spec by safety margin:
    defect <= max_defect - DEF_MARGIN[type]
    moisture <= max_moisture - MOI_MARGIN[type]
    screen >= min_screen (unchanged)
    """
    if not sample or not spec:
        return False
    def_m = DEF_MARGIN.get(buyer_type, 0.0)
    moi_m = MOI_MARGIN.get(buyer_type, 0.0)

    s_def = sample.get("defect_pct")
    if s_def is None:
        s_def = 999.0
    spec_def = spec.get("max_defect_pct")
    if spec_def is None or round(float(s_def), 4) > round(float(spec_def) - def_m, 4):
        return False

    s_moi = sample.get("moisture_pct")
    if s_moi is None:
        s_moi = 999.0
    spec_moi = spec.get("max_moisture_pct")
    if spec_moi is None or round(float(s_moi), 4) > round(float(spec_moi) - moi_m, 4):
        return False

    min_screen = spec.get("min_screen")
    if min_screen is not None:
        s_screen = sample.get("screen")
        # Specialty: sample screen can be 1 off the true screen; buyer 2 (s>=17) failed 67% of our offers
        if s_screen is None or s_screen < min_screen + SCREEN_MARGIN.get(buyer_type, 0):
            return False

    return True


def sigma_d(d: float) -> float:
    return 0.33 if d < 5 else 0.62


def _spec_bounds(spec: dict) -> dict:
    return {"max_d": spec["max_defect_pct"], "max_m": spec["max_moisture_pct"],
            "min_s": spec.get("min_screen") or 0}


def proven_bounds(ctx: Context, lots=()) -> dict[str, dict]:
    """Read quality bounds from all rounds, using lot samples to resolve spec failures."""
    samples = {lot["lot_id"]: lot.get("sample") for lot in lots}
    bounds = defaultdict(dict)
    for result in getattr(ctx.memory, "rounds", ()) or ():
        if not isinstance(result, dict):
            continue
        for obs in result.get("observations", ()):
            if not isinstance(obs, dict) or not obs.get("spec") or not obs.get("lot_id"):
                continue
            spec, lot_id, status = obs["spec"], obs["lot_id"], obs.get("status")
            # OUTBID also proves the spec: buyers only rank offers that already passed spec and price limit
            if status in ("ACCEPTED", "PARTIAL", "OUTBID"):
                limits = _spec_bounds(spec)
                b = bounds[lot_id]
                b["max_d"] = min(b.get("max_d", math.inf), limits["max_d"])
                b["max_m"] = min(b.get("max_m", math.inf), limits["max_m"])
                b["min_s"] = max(b.get("min_s", 0), limits["min_s"])
            elif status == "SPEC_MISMATCH" and spec_ok(samples.get(lot_id), spec):
                sample = samples[lot_id]
                d, m = sample["defect_pct"], sample["moisture_pct"]
                max_d, max_m, min_s = spec["max_defect_pct"], spec["max_moisture_pct"], spec.get("min_screen")
                near = []
                if d >= max_d - EDGE_K * sigma_d(d):
                    near.append(("min_d", max_d + 0.01, max))
                if m >= max_m - EDGE_K * SIGMA_M:
                    near.append(("min_m", max_m + 0.01, max))
                if min_s is not None and sample["screen"] <= min_s + 1:
                    near.append(("max_s", min_s - 1, min))
                if len(near) == 1:
                    key, value, tighten = near[0]
                    b = bounds[lot_id]
                    b[key] = tighten(b.get(key, value), value)
    return dict(bounds)


def effective_quality(lot: dict, bounds: dict) -> dict:
    """Clip a lot's sample to its market-verified quality bounds."""
    sample = lot["sample"]
    d = min(sample["defect_pct"], bounds.get("max_d", math.inf))
    m = min(sample["moisture_pct"], bounds.get("max_m", math.inf))
    s = max(sample["screen"], bounds.get("min_s", -math.inf))
    return {**sample, "defect_pct": max(d, bounds.get("min_d", -math.inf)),
            "moisture_pct": max(m, bounds.get("min_m", -math.inf)),
            "screen": min(s, bounds.get("max_s", math.inf))}


def spec_is_proven(spec: dict | None, bounds: dict) -> bool:
    if not spec:
        return False
    limits = _spec_bounds(spec)
    return (bounds.get("max_d", math.inf) <= limits["max_d"]
            and bounds.get("max_m", math.inf) <= limits["max_m"]
            and bounds.get("min_s", 0) >= limits["min_s"])


def _regular_spec_ok(sample: dict | None, spec: dict | None, buyer_type: str, bounds: dict,
                     tier_verified: bool) -> bool:
    return (spec_margin_ok(sample, spec, buyer_type) or spec_is_proven(spec, bounds)
            or (tier_verified and spec_ok(sample, spec)))


def is_edge_pair(sample: dict | None, spec: dict | None, failed_specs: list[dict], bounds: dict) -> bool:
    """A failing sample can be tested when every miss is within sampling noise."""
    if not sample or not spec or spec_ok(sample, spec):
        return False
    if is_spec_blocked(spec, failed_specs) or spec_is_proven(spec, bounds):
        return False
    d = sample.get("defect_pct", math.inf)
    min_s = spec.get("min_screen")
    return (d <= spec["max_defect_pct"] + EDGE_K * sigma_d(d)
            and sample.get("moisture_pct", math.inf) <= spec["max_moisture_pct"] + EDGE_K * SIGMA_M
            and (min_s is None or sample.get("screen", 0) >= min_s - 1))


def value_if_spec_passes(ctx: Context, lot: dict, spec: dict) -> float:
    if "p0" not in ctx.rules:
        return ctx.tv.get(lot["lot_id"], 0.0)
    from appraisal import true_value

    return true_value(ctx.rules, effective_quality(lot, _spec_bounds(spec)))


def spec_stricter_or_equal(rfq_spec: dict | None, failed_spec: dict | None) -> bool:
    """True if rfq_spec is at least as strict on every limit as failed_spec:
    max_defect_pct <= failed.max_defect_pct,
    max_moisture_pct <= failed.max_moisture_pct,
    min_screen >= failed.min_screen (None counts as 0).
    """
    if not isinstance(rfq_spec, dict) or not isinstance(failed_spec, dict):
        return False

    rfq_defect = rfq_spec.get("max_defect_pct")
    failed_defect = failed_spec.get("max_defect_pct")
    if rfq_defect is not None and failed_defect is not None:
        if rfq_defect > failed_defect:
            return False
    elif rfq_defect is None and failed_defect is not None:
        return False

    rfq_moist = rfq_spec.get("max_moisture_pct")
    failed_moist = failed_spec.get("max_moisture_pct")
    if rfq_moist is not None and failed_moist is not None:
        if rfq_moist > failed_moist:
            return False
    elif rfq_moist is None and failed_moist is not None:
        return False

    r_s = 0 if rfq_spec.get("min_screen") is None else rfq_spec["min_screen"]
    f_s = 0 if failed_spec.get("min_screen") is None else failed_spec["min_screen"]
    if r_s < f_s:
        return False

    return True


def is_spec_blocked(rfq_spec: dict | None, failed_specs_for_lot: list[dict]) -> bool:
    """True if rfq_spec is at least as strict on every limit as any failed spec for this lot."""
    if not rfq_spec or not failed_specs_for_lot:
        return False
    return any(spec_stricter_or_equal(rfq_spec, failed) for failed in failed_specs_for_lot)


def rounds_left(state: dict, ctx: Context) -> int:
    rnd, total = state["round"], ctx.rules["timeline"]["rounds"]
    return total if rnd["kind"] == "practice" else total - rnd["number"] + 1


def parse_round_range(rounds_val) -> list[int]:
    """Parse 'a-b' or a single number into a list of round numbers."""
    if rounds_val is None:
        return []
    if isinstance(rounds_val, int):
        return [rounds_val]
    s = str(rounds_val).strip()
    if "-" in s:
        parts = s.split("-")
        if len(parts) == 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
            return list(range(int(parts[0].strip()), int(parts[1].strip()) + 1))
    elif s.isdigit():
        return [int(s)]
    return []


def demand_weight(ctx: Context | None, n: int) -> float:
    """The demand_weight of the calendar entry that covers round n, default 1.0."""
    if not ctx or not getattr(ctx, "calendar", None):
        return 1.0
    for entry in ctx.calendar:
        if n in parse_round_range(entry.get("rounds")):
            dw = entry.get("demand_weight")
            return float(dw) if dw is not None else 1.0
    return 1.0


def _is_festival_entry(entry: dict) -> bool:
    label = (entry.get("label") or "").casefold()
    dw = entry.get("demand_weight")
    return (entry.get("specialty_share") is not None
            or (dw is not None and float(dw) > 1.0)
            or "เทศกาล" in label or "festival" in label)


def first_festival_round(ctx: Context | None) -> int | None:
    """First round covered by a festival calendar entry."""
    if not ctx or not getattr(ctx, "calendar", None):
        return None
    f_rounds = []
    for entry in ctx.calendar:
        if _is_festival_entry(entry):
            f_rounds.extend(parse_round_range(entry.get("rounds")))
    return min(f_rounds) if f_rounds else None


def is_festival_ahead(state: dict, ctx: Context | None) -> bool:
    """True while a festival round is still ahead (current round < first festival round)."""
    first_fest = first_festival_round(ctx)
    if first_fest is None:
        return False
    rnd = state.get("round") or {}
    cur_num = rnd.get("number", 1)
    return cur_num < first_fest


def specialty_specs(state: dict, ctx: Context) -> list[dict]:
    """Collect all known SPECIALTY specs seen this round or in memory."""
    specs = []
    for rfq in state.get("rfqs", []):
        if rfq.get("buyer_type") == "SPECIALTY" and rfq.get("spec"):
            specs.append(rfq["spec"])

    if ctx and ctx.memory:
        sent_map = getattr(ctx.memory, "sent", {})
        if isinstance(sent_map, dict):
            for round_offers in sent_map.values():
                if isinstance(round_offers, list):
                    for o in round_offers:
                        if isinstance(o, dict) and o.get("buyer_type") == "SPECIALTY" and o.get("spec"):
                            specs.append(o["spec"])

        rounds_list = getattr(ctx.memory, "rounds", [])
        if isinstance(rounds_list, list):
            for r in rounds_list:
                if isinstance(r, dict):
                    for o in r.get("observations", []):
                        if isinstance(o, dict) and o.get("buyer_type") == "SPECIALTY" and o.get("spec"):
                            specs.append(o["spec"])
                    for m in r.get("market_summary", []):
                        if isinstance(m, dict) and m.get("buyer_type") == "SPECIALTY" and m.get("spec"):
                            specs.append(m["spec"])
    return specs


def is_specialty_grade(lot: dict, state: dict, ctx: Context) -> bool:
    """True if lot sample meets spec_ok for any SPECIALTY RFQ seen this round or in memory."""
    sample = lot.get("sample")
    if not sample:
        return False
    specs = specialty_specs(state, ctx)
    return any(spec_ok(sample, s) for s in specs)


def past_presold_kg(lot_id: str, ctx: Context) -> int:
    """Total kg of this lot SOLD (accepted/partial fills) to COMMERCIAL or INSTANT over past rounds.
    Outbid offers do not use up the presell allowance."""
    if not ctx or not ctx.memory:
        return 0
    total = 0
    for r in getattr(ctx.memory, "rounds", []) or []:
        for o in r.get("observations", []) if isinstance(r, dict) else []:
            if (isinstance(o, dict) and o.get("lot_id") == lot_id
                    and o.get("buyer_type") in ("COMMERCIAL", "INSTANT")
                    and o.get("status") in ("ACCEPTED", "PARTIAL")):
                total += int(o.get("filled_kg") or 0)
    return total


# Festival plan (scratch/orchestrator/festival-plan.md, developer vs game-master debate):
# hold only ROBUST Specialty lots, 6/10/15 bags decided by live tightness, buyer-2 lots (sample screen >= 18) first.
ROBUST_D = float(os.environ.get("FEST_ROBUST_DEFECT", "2.2"))
ROBUST_M = float(os.environ.get("FEST_ROBUST_MOISTURE", "11.7"))
ROBUST_S = int(os.environ.get("FEST_ROBUST_SCREEN", "17"))
HOLD_BAGS = int(os.environ.get("FEST_HOLD_BAGS", "10"))          # before any live evidence
FEST_OPEN = float(os.environ.get("FEST_OPEN", "1.10"))           # first festival round, Specialty
FEST_OPEN_GLUT = float(os.environ.get("FEST_OPEN_GLUT", "1.05"))
FEST_T_HIGH = float(os.environ.get("FEST_T_HIGH", "1.0"))        # day-18 (no festival) baseline T = 0.48
FEST_T_LOW = float(os.environ.get("FEST_T_LOW", "0.5"))


def festival_rounds_left(state: dict, ctx: Context | None) -> int:
    """Festival rounds from this one to the end of the festival block (0 outside the festival or in practice)."""
    rnd = state.get("round") or {}
    if rnd.get("kind") == "practice" or not ctx:
        return 0
    n = rnd.get("number", 0)
    fest = set()
    for entry in ctx.calendar or []:
        if _is_festival_entry(entry):
            fest.update(parse_round_range(entry.get("rounds")))
    if n not in fest:
        return 0
    k = 0
    while n + k in fest:
        k += 1
    return k


def is_robust_specialty(lot: dict) -> bool:
    s = lot.get("sample") or {}
    return (s.get("defect_pct", 99) <= ROBUST_D and s.get("moisture_pct", 99) <= ROBUST_M
            and s.get("screen", 0) >= ROBUST_S)


def festival_tightness(state: dict, ctx: Context) -> float | None:
    """T = expected buyer-1 kg in the first festival round / (60 x buyer-1 offers last round).
    None until there is a real (or practice) round with buyer-1 offers in memory."""
    first = first_festival_round(ctx)
    rounds = getattr(ctx.memory, "rounds", []) if ctx and ctx.memory else []
    if not first or not rounds:
        return None
    last = rounds[-1]
    ms = last.get("market_summary", []) if isinstance(last, dict) else []
    b1 = [x for x in ms if x.get("buyer_type") == "SPECIALTY" and str(x.get("buyer", "")).strip().startswith("1")]
    spec = [x for x in ms if x.get("buyer_type") == "SPECIALTY"]
    offers = sum(x.get("offers", 0) for x in b1)
    total_w = sum(x.get("wanted_kg", 0) for x in ms)
    spec_w = sum(x.get("wanted_kg", 0) for x in spec)
    if not offers or not total_w or not spec_w:
        return None
    rid = str(last.get("round_id", ""))
    last_n = int(rid[1:]) if rid[:1] == "R" and rid[1:].isdigit() else 1
    share_last = spec_w / total_w

    def share(n):
        for e in ctx.calendar or []:
            if n in parse_round_range(e.get("rounds")) and e.get("specialty_share") is not None:
                return float(e["specialty_share"])
        return share_last

    fest_spec_kg = total_w * demand_weight(ctx, first) / max(1e-9, demand_weight(ctx, last_n)) * share(first)
    b1_kg = fest_spec_kg * (sum(x.get("wanted_kg", 0) for x in b1) / spec_w)
    return b1_kg / (BAG * offers)


def festival_hold_bags(state: dict, ctx: Context) -> int:
    t = festival_tightness(state, ctx)
    cap_bags = (state.get("round_capacity_kg") or state.get("capacity_left_kg") or 300) // BAG
    if t is None:
        bags = HOLD_BAGS
    elif t >= FEST_T_HIGH:
        bags = 15
    elif t >= FEST_T_LOW:
        bags = 10
    else:
        bags = 6
    bags = min(bags, 3 * cap_bags)                  # the festival cannot absorb more than 3 rounds of capacity
    if ctx is not None and getattr(ctx, "notes", None) is not None and not any(n.startswith("festival_T") for n in ctx.notes):
        ctx.notes.append(f"festival_T {'n/a' if t is None else round(t, 2)} -> hold {bags} bags")
    return bags


def festival_hold_info(lot: dict, state: dict, ctx: Context) -> tuple[bool, int, int]:
    """Returns (is_held, kg this lot may still sell to COMMERCIAL/INSTANT, kept_kg) while a festival is ahead.
    Only robust Specialty lots are held; buyer-2 candidates (sample screen >= 18) are held first, then by highest TV."""
    avail = int(lot.get("kg_available", 0))
    if not is_festival_ahead(state, ctx) or not is_robust_specialty(lot):
        return False, avail, 0
    robust = [l for l in state.get("lots", []) if is_robust_specialty(l)]
    robust.sort(key=lambda l: ((l.get("sample") or {}).get("screen", 0) >= ROBUST_S + 1,
                               (ctx.tv or {}).get(l["lot_id"], 0)), reverse=True)
    left = festival_hold_bags(state, ctx) * BAG
    for l in robust:
        keep = min(left, int(l.get("kg_available", 0)) // BAG * BAG)
        if l["lot_id"] == lot["lot_id"]:
            return keep > 0, max(0, avail - keep), keep
        left -= keep
    return False, avail, 0


def record_festival_hold_note(lot_id: str, kept: int, ctx: Context) -> None:
    """Add note festival_hold: <lot_id> kept <kg> when hold keeps stock back."""
    if ctx and getattr(ctx, "notes", None) is not None and kept > 0:
        prefix = f"festival_hold: {lot_id} "
        if not any(n.startswith(prefix) for n in ctx.notes):
            ctx.notes.append(f"festival_hold: {lot_id} kept {kept}")


def sell_budget(state: dict, ctx: Context) -> dict[str, int]:
    """How many kg of each lot to offer this round: spread sales over the rounds that are left."""
    left = rounds_left(state, ctx)
    out = {}
    has_specialty_rfq = any(r.get("buyer_type") == "SPECIALTY" for r in state.get("rfqs", []))
    for lot in state["lots"]:
        lot_id = lot["lot_id"]
        avail = lot["kg_available"] // BAG * BAG
        is_held, rem_presell, kept = festival_hold_info(lot, state, ctx)
        if is_held and kept > 0:
            record_festival_hold_note(lot_id, kept, ctx)
            if not has_specialty_rfq:
                avail = min(avail, rem_presell // BAG * BAG)
        # In final 2 rounds (liquidation phase), budget 100% of remaining stock to avoid unsold salvage penalty
        share = avail if left <= 2 else math.ceil(avail / left * PACE / BAG) * BAG
        fest_left = festival_rounds_left(state, ctx)
        if fest_left and is_robust_specialty(lot):
            # inside the festival: the held robust lots go out over the festival rounds that are left, not over the game
            share = max(share, math.ceil(avail / fest_left / BAG) * BAG)
        out[lot_id] = min(avail, max(BAG, share)) if avail >= BAG else 0
    return out


def extract_hypotheses(state: dict, ctx: Context) -> dict:
    """Extracts market feedback on lot quality and buyer behavior:
    1. failed_tiers: lot_id -> set of buyer_types that failed with SPEC_MISMATCH (fallback when spec missing)
    2. failed_specs: lot_id -> list of specs that failed with SPEC_MISMATCH
    3. verified_tiers: lot_id -> set of buyer_types that ACCEPTED this lot
    4. tv_discount: lot_id -> discount factor (e.g. 0.95 if rejected ABOVE_LIMIT at low markup)
    5. probed_pairs: set of (lot_id, buyer_type) already tested
    """
    failed_tiers = defaultdict(set)
    failed_specs = defaultdict(list)
    verified_tiers = defaultdict(set)
    tv_discount = defaultdict(lambda: 1.0)
    probed_pairs = set()

    if ctx and getattr(ctx, "memory", None) and hasattr(ctx.memory, "rounds"):
        rounds = getattr(ctx.memory, "rounds", []) or []
        sent_map = getattr(ctx.memory, "sent", {}) or {}
        for r in rounds:
            if not isinstance(r, dict):
                continue
            rid = r.get("round_id")
            for o in r.get("observations", []):
                if not isinstance(o, dict):
                    continue
                lot_id = o.get("lot_id")
                b_type = o.get("buyer_type")
                status = o.get("status")
                markup = o.get("markup") or 1.0
                if not lot_id:
                    continue

                if b_type:
                    probed_pairs.add((lot_id, b_type))

                if status == "SPEC_MISMATCH":
                    spec = o.get("spec")
                    if not spec and isinstance(sent_map, dict):
                        for s_offer in sent_map.get(rid, []):
                            if isinstance(s_offer, dict) and s_offer.get("spec"):
                                if (s_offer.get("lot_id") == lot_id and s_offer.get("rfq_id") == o.get("rfq_id")) or (o.get("offer_id") and s_offer.get("offer_id") == o.get("offer_id")):
                                    spec = s_offer.get("spec")
                                    break
                    if spec:
                        if spec not in failed_specs[lot_id]:
                            failed_specs[lot_id].append(spec)
                    elif b_type:
                        # Fall back to old behaviour for that type only (not higher types)
                        failed_tiers[lot_id].add(b_type)

                elif status == "ACCEPTED" and b_type:
                    verified_tiers[lot_id].add(b_type)

                elif status == "ABOVE_LIMIT":
                    # If rejected ABOVE_LIMIT at competitive markup, sample likely over-estimated true quality
                    is_low = (b_type == "COMMERCIAL" and markup <= 0.96) or \
                             (b_type == "INSTANT" and markup <= 0.88) or \
                             (b_type == "SPECIALTY" and markup <= 1.05)
                    if is_low:
                        tv_discount[lot_id] = min(tv_discount[lot_id], 0.95)

    return {
        "failed_tiers": failed_tiers,
        "failed_specs": failed_specs,
        "verified_tiers": verified_tiers,
        "tv_discount": tv_discount,
        "probed_pairs": probed_pairs,
    }


def candidates(state: dict, ctx: Context) -> list[dict]:
    budget = sell_budget(state, ctx)
    hyps = extract_hypotheses(state, ctx)
    failed_tiers = hyps["failed_tiers"]
    failed_specs = hyps["failed_specs"]
    verified_tiers = hyps["verified_tiers"]
    tv_discount = hyps["tv_discount"]
    bounds = proven_bounds(ctx)
    can_probe = (os.environ.get("EDGE_PROBES", "1") != "0"
                 and state["round"].get("kind") != "practice" and rounds_left(state, ctx) > 2)
    out = []

    for lot in state.get("lots", []):
        lot_id = lot["lot_id"]
        avail = budget.get(lot_id, 0)
        if avail < BAG:
            continue

        base_tv = ctx.tv.get(lot_id, 0.0) * tv_discount[lot_id]
        is_held, rem_presell, kept = festival_hold_info(lot, state, ctx)
        if is_held and kept > 0:
            record_festival_hold_note(lot_id, kept, ctx)

        sample = lot.get("sample")
        lot_bounds = bounds.get(lot_id, {})
        edge_rfqs = []
        for rfq in state.get("rfqs", []):
            b_type = rfq.get("buyer_type", "COMMERCIAL")
            spec = rfq.get("spec")

            # Skip if tier or spec was demoted/blacklisted due to prior SPEC_MISMATCH
            if b_type in failed_tiers[lot_id] or is_spec_blocked(spec, failed_specs[lot_id]):
                continue

            # Festival hold: specialty-grade lots cannot offer to COMMERCIAL or INSTANT
            # beyond remaining presell allowance
            lot_rfq_avail = avail
            if is_held and b_type in ("COMMERCIAL", "INSTANT"):
                com_cap = rem_presell // BAG * BAG
                if com_cap < BAG:
                    continue
                lot_rfq_avail = min(avail, com_cap)
            elif is_held and b_type == "SPECIALTY":
                # before the festival, held stock only sends 1 calibration bag per round to Specialty buyers
                lot_rfq_avail = min(avail, rem_presell // BAG * BAG + BAG)

            if _regular_spec_ok(sample, spec, b_type, lot_bounds, b_type in verified_tiers[lot_id]):
                max_b = min(lot_rfq_avail, rfq["kg"]) // BAG
                if max_b < 1:
                    continue
                out.append({
                    "lot_id": lot_id,
                    "rfq_id": rfq["rfq_id"],
                    "buyer": rfq["buyer"],
                    "buyer_type": b_type,
                    "rfq_bags": rfq["bags"],
                    "max_bags": max_b,
                    "tv": base_tv,
                    "is_probe": False,
                })
            elif can_probe and rfq["kg"] >= BAG and is_edge_pair(sample, spec, failed_specs[lot_id], lot_bounds):
                edge_rfqs.append(rfq)

        if edge_rfqs:
            rfq = max(edge_rfqs, key=lambda r: (r["spec"]["max_defect_pct"], r["spec"]["max_moisture_pct"],
                                                -(r["spec"].get("min_screen") or 0)))
            out.append({
                "lot_id": lot_id,
                "rfq_id": rfq["rfq_id"],
                "buyer": rfq["buyer"],
                "buyer_type": rfq.get("buyer_type", "COMMERCIAL"),
                "rfq_bags": rfq["bags"],
                "max_bags": 1,
                "tv": value_if_spec_passes(ctx, lot, rfq["spec"]),
                "is_probe": True,
            })

    # Shuffle (weighted by RFQ size): if 40 teams all chase the first RFQ, they all get OUTBID.
    keyed = [(ctx.rng.random() ** (1 / c["rfq_bags"]), c) for c in out]
    return [c for _, c in sorted(keyed, key=lambda x: -x[0])]


def echo_adjustment(state: dict, ctx: Context | None = None) -> float:
    """Computes dynamic Brake & Acceleration echo adjustments based on past round outcomes:
    - Bottom Brake (+0.035 -> -0.0175 -> -0.0088): Triggered when recent sales were made near
      the bottom (bottom 25% range) to resist bottom-selling and cushion the price.
    - Top Acceleration (-0.035 -> +0.0175 -> +0.0088): Triggered when early offers (top 10-25% range)
      were OUTBID or unsold, accelerating the price drop to catch up to buyer bids."""
    if not ctx or not ctx.memory or not hasattr(ctx.memory, "rounds") or not ctx.memory.rounds:
        return 0.0

    cur_num = state.get("round", {}).get("number", 1)
    impulse = float(os.environ.get("ECHO_IMPULSE", "0.035"))
    total_rounds = ctx.rules.get("timeline", {}).get("rounds", 8) if ctx.rules else 8

    pulses = []
    for r in ctx.memory.rounds:
        rid = r.get("round_id", "")
        if rid.startswith("R") and rid[1:].isdigit():
            r_num = int(rid[1:])
        else:
            continue
        
        obs = r.get("observations", [])
        if not obs:
            continue

        accepted = [o for o in obs if o.get("status") == "ACCEPTED"]
        outbid = [o for o in obs if o.get("status") == "OUTBID"]

        # Condition 1: Bottom Brake (sold near bottom, resist falling to salvage)
        if accepted and (r_num >= round(total_rounds * 0.75) or any((o.get("markup") or 1.0) <= 0.88 for o in accepted)):
            pulses.append((r_num + 1, +1))

        # Condition 2: Top Acceleration (outbid near top, drop faster to catch cash flow)
        elif r_num <= max(2, round(total_rounds * 0.25)) and outbid and len(accepted) < len(obs):
            pulses.append((r_num + 1, -1))

    adj = 0.0
    for trigger_r, direction in pulses:
        offset = cur_num - trigger_r
        if offset == 0:
            adj += direction * impulse
        elif offset == 1:
            adj += -direction * (impulse / 2.0)
        elif offset == 2:
            adj += -direction * (impulse / 4.0)

    clamped_adj = max(-0.05, min(0.05, adj))
    if clamped_adj != 0.0 and ctx and hasattr(ctx, "notes"):
        mode = "bottom_brake" if clamped_adj > 0 else "top_accel"
        ctx.notes.append(f"echo_{mode}: {clamped_adj:+.4f}")
    return clamped_adj


REJECTED = ("OUTBID", "ABOVE_LIMIT")
TIGHT_FILL = float(os.environ.get("TIGHT_FILL", "0.9"))      # buyers of a type got < 90% of what they wanted ...
TIGHT_BUMP = float(os.environ.get("TIGHT_BUMP", "0.01"))     # ... so supply is short: ask a bit more


def sellable(lot: dict, state: dict, ctx: Context) -> bool:
    """A lot counts as stock to clear only if some RFQ this round can take it (spec ok or verified, not demoted).
    Lots no buyer accepts go to salvage whatever we ask, so they must not push prices down."""
    hyps = extract_hypotheses(state, ctx)
    lid = lot["lot_id"]
    failed_specs = hyps["failed_specs"]
    bounds = proven_bounds(ctx).get(lid, {})
    sample = lot.get("sample")
    for rfq in state.get("rfqs", []):
        t = rfq.get("buyer_type", "COMMERCIAL")
        spec = rfq.get("spec")
        if t in hyps["failed_tiers"][lid] or is_spec_blocked(spec, failed_specs[lid]):
            continue
        if _regular_spec_ok(sample, spec, t, bounds, t in hyps["verified_tiers"][lid]):
            return True
    return False


def stock_pressure(state: dict, ctx: Context) -> float:
    """kg we still hold / kg we can realistically sell in the rounds left. Above 1 = we must cut prices."""
    left = rounds_left(state, ctx)
    kg = sum(l["kg_available"] for l in state["lots"] if sellable(l, state, ctx))
    cap = state.get("round_capacity_kg") or state.get("capacity_left_kg")
    if not cap:
        return 0.0 if left > 1 else 1.0             # no capacity limit: only the last round is urgent
    rnd = state.get("round") or {}
    total = ctx.rules["timeline"]["rounds"] if (ctx and ctx.rules and "timeline" in ctx.rules) else 8
    cur = 1 if rnd.get("kind") == "practice" else rnd.get("number", 1)
    selling_room = sum(cap * FILL_EST * min(1.0, demand_weight(ctx, n)) for n in range(cur, total + 1))
    return kg / max(1.0, selling_room)


def get_buyer_max(ctx: Context | None) -> dict[str, float]:
    """Highest price_max seen for each buyer in any past round's market_summary."""
    if not ctx or not getattr(ctx, "memory", None) or not hasattr(ctx.memory, "rounds"):
        return {}
    buyer_max = {}
    for r in ctx.memory.rounds or []:
        if not isinstance(r, dict):
            continue
        rfq_buyers = {}
        for obs in r.get("observations", []):
            if isinstance(obs, dict) and obs.get("rfq_id") and obs.get("buyer"):
                rfq_buyers[obs["rfq_id"]] = obs["buyer"]
        for ms in r.get("market_summary", []):
            if not isinstance(ms, dict):
                continue
            buyer = ms.get("buyer") or rfq_buyers.get(ms.get("rfq_id"))
            p_max = ms.get("price_max")
            if buyer and p_max is not None:
                try:
                    p_val = float(p_max)
                    buyer_max[buyer] = max(buyer_max.get(buyer, 0.0), p_val)
                except (TypeError, ValueError):
                    pass
    return buyer_max


def record_range_cap_note(buyer: str, price: float, ctx: Context | None) -> None:
    """Add note range_cap: <buyer> <price> when it bites."""
    if ctx and getattr(ctx, "notes", None) is not None:
        note = f"range_cap: {buyer} {price}"
        if note not in ctx.notes:
            ctx.notes.append(note)


def record_range_positions(ctx: Context | None) -> None:
    """In ctx.notes once per round: for each buyer type, the median position of our
    ACCEPTED prices last round inside their RFQ's [price_min, price_max] (0 = min, 1 = max)."""
    if not ctx or getattr(ctx, "notes", None) is None:
        return
    if any(n.startswith("range_pos:") for n in ctx.notes):
        return
    if not getattr(ctx, "memory", None) or not hasattr(ctx.memory, "rounds"):
        return
    rounds = ctx.memory.rounds or []
    if not rounds:
        return
    last_r = rounds[-1]
    if not isinstance(last_r, dict):
        return

    rfq_market = {}
    for ms in last_r.get("market_summary", []):
        if isinstance(ms, dict) and ms.get("rfq_id"):
            rfq_market[ms["rfq_id"]] = ms

    positions = defaultdict(list)
    for o in last_r.get("observations", []):
        if not isinstance(o, dict) or o.get("status") != "ACCEPTED":
            continue
        b_type = o.get("buyer_type")
        if not b_type:
            continue
        rfq_id = o.get("rfq_id")
        ms = rfq_market.get(rfq_id)
        if not ms:
            continue
        p_min = ms.get("price_min")
        p_max = ms.get("price_max")
        if p_min is None or p_max is None:
            continue
        price = o.get("price_per_kg")
        if price is None:
            continue
        try:
            p_val = float(price)
            min_val = float(p_min)
            max_val = float(p_max)
        except (TypeError, ValueError):
            continue

        if max_val > min_val:
            pos = (p_val - min_val) / (max_val - min_val)
        else:
            pos = 0.0
        pos = max(0.0, min(1.0, pos))
        positions[b_type].append(pos)

    for b_type in sorted(positions.keys()):
        vals = positions[b_type]
        if vals:
            med = statistics.median(vals)
            ctx.notes.append(f"range_pos: {b_type} {round(med, 4)}")


def buyer_observation_counts(ctx: Context | None) -> dict[str, int]:
    """Count past observations per buyer across all rounds in memory."""
    if not ctx or not getattr(ctx, "memory", None) or not hasattr(ctx.memory, "rounds"):
        return {}
    counts = defaultdict(int)
    for r in ctx.memory.rounds or []:
        if not isinstance(r, dict):
            continue
        for o in r.get("observations", []):
            if isinstance(o, dict):
                buyer = o.get("buyer")
                if buyer:
                    counts[str(buyer).strip()] += 1
    return dict(counts)


def get_buyer_best_sold(ctx: Context | None) -> dict[str, float]:
    """Highest sold markup seen for each buyer in any past round."""
    if not ctx or not getattr(ctx, "memory", None) or not hasattr(ctx.memory, "rounds"):
        return {}
    best = {}
    tv_map = getattr(ctx, "tv", {}) if ctx else {}
    for r in ctx.memory.rounds or []:
        if not isinstance(r, dict):
            continue
        for o in r.get("observations", []):
            if isinstance(o, dict) and o.get("status") == "ACCEPTED":
                b = o.get("buyer")
                m = o.get("markup")
                lid = o.get("lot_id")
                if not m and o.get("price_per_kg") and lid and tv_map.get(lid):
                    m = round(o["price_per_kg"] / tv_map[lid], 4)
                if b and m:
                    b_str = str(b).strip()
                    best[b_str] = max(best.get(b_str, 0.0), float(m))
    return best


def markup_ladder(ctx: Context, return_buyers: bool = False) -> tuple:
    """Walk our past results round by round and move one markup level per buyer type:
    all sold -> step up from the best sold markup; outbid/above limit -> step under the lowest rejected one.
    The first practice round contributes only ceilings and sold markups.
    Also tracks per-buyer level (buyer_level) starting at type level and moving by that buyer's observations.
    Returns (level per type, highest sold markup per type, ceiling per type from ABOVE_LIMIT).
    If return_buyers=True, returns (level, best_sold, ceiling, buyer_level)."""
    record_range_positions(ctx)
    range_margin = float(os.environ.get("RANGE_MARGIN", str(RANGE_MARGIN)))
    step_down = float(os.environ.get("STEP_DOWN", str(STEP_DOWN)))
    level = dict(MARKUP)
    best_sold, ceiling = {}, {}

    buyer_level = {}
    buyer_types = dict(KNOWN_BUYERS)
    for b, b_type in KNOWN_BUYERS.items():
        buyer_level[b] = MARKUP.get(b_type, 1.00)
    buyer_best_sold, buyer_ceiling = {}, {}

    rounds = getattr(ctx.memory, "rounds", []) if ctx.memory else []
    tv_map = getattr(ctx, "tv", {}) if ctx else {}
    seen_practice = False
    for r in rounds:
        if not isinstance(r, dict):
            continue
        is_practice = r.get("kind") == "practice"
        is_first_practice = is_practice and not seen_practice
        if is_practice:
            seen_practice = True
        market_by_rfq = {}
        if not is_first_practice:
            for ms in r.get("market_summary", []):
                if isinstance(ms, dict) and ms.get("rfq_id"):
                    market_by_rfq[ms["rfq_id"]] = ms

        by_type = defaultdict(lambda: {"acc": [], "rej": [], "part": []})
        outbid_targets = defaultdict(list)
        by_buyer = defaultdict(lambda: {"acc": [], "rej": [], "part": []})
        buyer_outbid_targets = defaultdict(list)

        for o in r.get("observations", []):
            if not isinstance(o, dict):
                continue
            s = o.get("status")
            if is_first_practice and s not in ("ABOVE_LIMIT", "ACCEPTED", "PARTIAL"):
                continue
            t = o.get("buyer_type")
            buyer = o.get("buyer")
            if buyer:
                buyer = str(buyer).strip()
                if t:
                    buyer_types[buyer] = t
                if buyer not in buyer_level:
                    b_type = buyer_types.get(buyer) or "COMMERCIAL"
                    buyer_level[buyer] = MARKUP.get(b_type, 1.00)

            m = o.get("markup")
            lot_id = o.get("lot_id")
            if not m and o.get("price_per_kg") and lot_id and tv_map.get(lot_id):
                m = round(o["price_per_kg"] / tv_map[lot_id], 4)

            if s == "OUTBID":
                rfq_id = o.get("rfq_id")
                ms = market_by_rfq.get(rfq_id)
                if ms and ms.get("price_max") is not None and lot_id:
                    lot_tv = tv_map.get(lot_id) if isinstance(tv_map, dict) else None
                    if lot_tv and lot_tv > 0:
                        try:
                            p_max = float(ms["price_max"])
                            target = p_max / lot_tv - range_margin
                            if t in level:
                                outbid_targets[t].append(target)
                            if buyer:
                                buyer_outbid_targets[buyer].append(target)
                        except (TypeError, ValueError):
                            pass

            if not m:
                continue

            if s == "ACCEPTED" or (is_practice and s == "PARTIAL"):
                if t in level:
                    best_sold[t] = max(best_sold.get(t, 0.0), m)
                if buyer:
                    buyer_best_sold[buyer] = max(buyer_best_sold.get(buyer, 0.0), m)
            elif s == "ABOVE_LIMIT":
                if t in level:
                    ceiling[t] = min(ceiling.get(t, 9.0), m - 0.01)
                if buyer:
                    buyer_ceiling[buyer] = min(buyer_ceiling.get(buyer, 9.0), m - 0.01)

            if is_first_practice:
                continue

            if s == "ACCEPTED":
                if t in level:
                    by_type[t]["acc"].append(m)
                if buyer:
                    by_buyer[buyer]["acc"].append(m)
            elif s in REJECTED:
                if t in level:
                    by_type[t]["rej"].append(m)
                if buyer:
                    by_buyer[buyer]["rej"].append(m)
            elif s == "PARTIAL":
                if t in level:
                    by_type[t]["part"].append(m)
                if buyer:
                    by_buyer[buyer]["part"].append(m)

        if is_first_practice:
            continue

        fills = defaultdict(lambda: [0, 0])
        for m_row in r.get("market_summary", []):
            if isinstance(m_row, dict) and m_row.get("buyer_type"):
                fills[m_row["buyer_type"]][0] += m_row.get("bought_kg", 0) or 0
                fills[m_row["buyer_type"]][1] += m_row.get("wanted_kg", 0) or 0

        for t in level:
            g = by_type.get(t)
            if g and g["rej"]:
                min_rej = min(g["rej"])
                targets = outbid_targets.get(t, [])
                if targets:
                    lo = min(max(min_rej - step_down, min(targets)), min_rej - 0.005)
                else:
                    lo = min_rej - step_down
                ok = [m for m in g["acc"] if m < min_rej]
                level[t] = min(level[t], max([lo] + ok))
            elif g and g["part"]:
                level[t] = min(level[t], min(g["part"]))   # right at the edge: hold
            elif g and g["acc"]:
                # one step per round from where we were; a sold probe (above the level) earns one more step
                step = STEP_UP * (2 if max(g["acc"]) > level[t] + STEP_UP / 2 else 1)
                level[t] += step
            else:
                # no offers of ours to this type: buyers left hungry means less competition, ask a bit more
                bought, wanted = fills.get(t, (0, 0))
                if wanted and bought / wanted < TIGHT_FILL:
                    level[t] += TIGHT_BUMP

        for b in list(buyer_level.keys()):
            g = by_buyer.get(b)
            if g and g["rej"]:
                min_rej = min(g["rej"])
                targets = buyer_outbid_targets.get(b, [])
                if targets:
                    lo = min(max(min_rej - step_down, min(targets)), min_rej - 0.005)
                else:
                    lo = min_rej - step_down
                ok = [m for m in g["acc"] if m < min_rej]
                buyer_level[b] = min(buyer_level[b], max([lo] + ok))
            elif g and g["part"]:
                buyer_level[b] = min(buyer_level[b], min(g["part"]))
            elif g and g["acc"]:
                step = STEP_UP * (2 if max(g["acc"]) > buyer_level[b] + STEP_UP / 2 else 1)
                buyer_level[b] += step
            else:
                pass

    for t in level:
        if t in ceiling:
            level[t] = min(level[t], ceiling[t])

    for b in buyer_level:
        if b in buyer_ceiling:
            buyer_level[b] = min(buyer_level[b], buyer_ceiling[b])

    if ctx is not None:
        ctx._buyer_level = dict(buyer_level)
        ctx._buyer_best_sold = dict(buyer_best_sold)

    if return_buyers:
        return level, best_sold, ceiling, buyer_level
    return level, best_sold, ceiling


def buyer_markups(arg1=None, arg2=None) -> dict[str, float]:
    """Target markup or ladder level per buyer. Exposes buyer_level without breaking existing callers."""
    if isinstance(arg1, Context):
        ctx = arg1
        state = arg2 if isinstance(arg2, dict) else None
    elif isinstance(arg1, dict):
        state = arg1
        ctx = arg2 if isinstance(arg2, Context) else None
    elif isinstance(arg2, Context):
        ctx = arg2
        state = None
    else:
        ctx, state = None, None

    if ctx is None:
        return {b: MARKUP.get(t, 1.0) for b, t in KNOWN_BUYERS.items()}

    _, _, _, buyer_level = markup_ladder(ctx, return_buyers=True)
    if state is None:
        return dict(buyer_level)
    p = stock_pressure(state, ctx)
    delta = max(DELTA_END, -PRESSURE_SLOPE * max(0.0, p - P_LOW))
    out = {}
    for b, lv in buyer_level.items():
        m = lv + delta
        out[b] = round(min(MAX_MARKUP, max(MIN_MARKUP, m)), 3)
    return out


def round_markups(state: dict, ctx: Context | None = None) -> dict[str, float]:
    """Target markup per buyer type for this round."""
    if ctx is not None:
        record_range_positions(ctx)
    if PRICING_MODE == "time" or ctx is None:
        return round_markups_time(state, ctx)
    level, best_sold, _ = markup_ladder(ctx)
    p = stock_pressure(state, ctx)
    delta = max(DELTA_END, -PRESSURE_SLOPE * max(0.0, p - P_LOW))
    out = {}
    for t, lv in level.items():
        m = lv + delta
        if rounds_left(state, ctx) == 1 and t in best_sold:
            m = min(m, best_sold[t])                 # last round: unsold = 0.80 salvage, so ask a price that sold before
        out[t] = round(min(MAX_MARKUP, max(MIN_MARKUP, m)), 3)
    rnd = state.get("round") or {}
    if rnd.get("kind") != "practice" and rnd.get("number") == first_festival_round(ctx):
        # first festival round: open Specialty at 1.10 (1.05 if the live tightness says glut); the ladder takes over after
        t = festival_tightness(state, ctx)
        out["SPECIALTY"] = FEST_OPEN_GLUT if (t is not None and t < FEST_T_LOW) else FEST_OPEN
    if ctx.notes is not None and not any(n.startswith("pricing:") for n in ctx.notes):
        ctx.notes.append(f"pricing: pressure {p:.2f} delta {delta:+.3f} levels "
                         + json.dumps({t: round(v, 3) for t, v in level.items()}))
    return out


def round_markups_time(state: dict, ctx: Context | None = None) -> dict[str, float]:
    """Computes target markups with accelerating float-step regression decay:
    - Early stage (R1..R6, first 75%): Continuous float drop starting at ~1.2% and accelerating to ~2.2% per round.
      No flat grace period across R1, R2, R3. Drops smoothly from +4% down to -5%.
    - Final stage (R7..R8, final 25%): Steep liquidation cliff (-6.5% per round) down to -18% to escape the 0.80 salvage floor.
    - Dynamic Echoing: Applies Brake (+0.035) when selling near bottom, and Acceleration (-0.035) when outbid near top."""
    total = ctx.rules.get("timeline", {}).get("rounds", 8) if (ctx and ctx.rules) else 8
    rnd = state.get("round") or {}
    num = rnd.get("number", 1)

    d_start = float(os.environ.get("DELTA_START", str(DELTA_START)))
    d_mid = float(os.environ.get("DELTA_MID", str(DELTA_MID)))
    d_end = float(os.environ.get("DELTA_END", str(DELTA_END)))
    gamma = float(os.environ.get("DECAY_GAMMA", str(GAMMA)))

    split = max(1, round(total * 0.75))
    if num <= split:
        t = (num - 1) / max(1, split - 1)
        delta = d_start - (d_start - d_mid) * (t ** gamma)
    else:
        t = (num - split) / max(1, total - split)
        delta = d_mid + t * (d_end - d_mid)

    # Dynamic Echo adjustment (Brake / Acceleration)
    echo = echo_adjustment(state, ctx)
    delta += echo

    min_m = float(os.environ.get("MIN_MARKUP", str(MIN_MARKUP)))
    base_com = float(os.environ.get("MARKUP_COMMERCIAL", "1.00"))
    base_spec = float(os.environ.get("MARKUP_SPECIALTY", "1.18"))
    base_inst = float(os.environ.get("MARKUP_INSTANT", "0.90"))

    com = round(max(min_m, base_com + delta), 3)
    spec = round(max(min_m, base_spec * (1.0 + delta * 0.6)), 3)
    inst = round(max(min_m, base_inst * (1.0 + delta * 0.45)), 3)

    return {"SPECIALTY": spec, "COMMERCIAL": com, "INSTANT": inst}


def rule_plan(state: dict, ctx: Context, cands: list[dict]) -> list[dict]:
    """Best lots first, prioritizing near-empty lots (<= 2 bags) to eliminate orphan leftovers."""
    budget = sell_budget(state, ctx)
    cur_markups = round_markups(state, ctx)
    rfq_left = {r["rfq_id"]: r["bags"] for r in state["rfqs"]}
    plan = []
    presell_left = {}
    for lot in state["lots"]:
        is_held, rem_presell, _ = festival_hold_info(lot, state, ctx)
        if is_held:
            presell_left[lot["lot_id"]] = rem_presell // BAG

    if PRICING_MODE != "time":
        b_levels = buyer_markups(ctx)
        b_counts = buyer_observation_counts(ctx)
    else:
        b_levels = {}
        b_counts = {}

    fest_now = festival_rounds_left(state, ctx) > 0
    verified = extract_hypotheses(state, ctx)["verified_tiers"]
    spec_unverified_used: set = set()
    robust_ids = {l["lot_id"]: is_robust_specialty(l) for l in state.get("lots", [])}

    def cand_sort_key(c):
        lot_id = c["lot_id"]
        b_type = c.get("buyer_type", "COMMERCIAL")
        buyer = c.get("buyer")
        if buyer:
            buyer = str(buyer).strip()
        if c.get("is_probe"):
            m = cur_markups.get(b_type, MARKUP[b_type])   # probes price at the current ladder level, not the anchor
        elif PRICING_MODE != "time" and buyer and buyer in b_levels and b_type in BUYER_LADDER_TYPES:
            m = b_levels[buyer]
        else:
            m = cur_markups.get(b_type, 1.0)
        # festival rounds: held robust Specialty lots get the capacity first (they were held for exactly these rounds)
        fest_first = bool(fest_now and b_type == "SPECIALTY" and robust_ids.get(lot_id))
        return (fest_first, budget.get(lot_id, 0) <= 2 * BAG, c["tv"] * m)

    # Prioritize lots with <= 2 bags left to guarantee 100% volume clearance, then sort by highest TV
    # ... and within that, the buyer that pays most for this lot (tv x markup), so a lot goes to buyer 4
    # before buyer 3 when 4 pays more
    for c in sorted(cands, key=cand_sort_key, reverse=True):
        lot_id = c["lot_id"]
        b_type = c["buyer_type"]
        buyer = c.get("buyer")
        if buyer:
            buyer = str(buyer).strip()
        cand_max = c.get("max_bags", budget.get(lot_id, 0) // BAG)
        if c.get("is_probe"):
            max_allowed = 1
        else:
            max_allowed = min(budget.get(lot_id, 0) // BAG, cand_max)
            if lot_id in presell_left and b_type in ("COMMERCIAL", "INSTANT"):
                max_allowed = min(max_allowed, presell_left[lot_id])

        bags = min(max_allowed, rfq_left[c["rfq_id"]])
        if b_type == "SPECIALTY" and "SPECIALTY" not in verified.get(lot_id, set()):
            # an unverified lot goes to at most ONE Specialty RFQ per round: if its true quality fails, only that
            # offer fails (simulator found all 5 slots failing together on one borderline lot)
            if lot_id in spec_unverified_used:
                continue
            spec_unverified_used.add(lot_id)
        if bags > 0:
            if c.get("is_probe"):
                plan_markup = cur_markups.get(b_type, MARKUP[b_type])
            elif (PRICING_MODE != "time" and buyer and b_type in BUYER_LADDER_TYPES
                    and b_counts.get(buyer, 0) >= 2 and buyer in b_levels):
                plan_markup = b_levels[buyer]
            else:
                plan_markup = cur_markups[b_type]
            plan.append(_plan_item(c, bags, plan_markup))
            if not c.get("is_probe"):
                budget[lot_id] -= bags * BAG
                if lot_id in presell_left and b_type in ("COMMERCIAL", "INSTANT"):
                    presell_left[lot_id] -= bags
            rfq_left[c["rfq_id"]] -= bags
    return plan


def _plan_item(candidate: dict, bags: int, markup: float) -> dict:
    item = {"lot_id": candidate["lot_id"], "rfq_id": candidate["rfq_id"], "bags": bags, "markup": markup}
    if candidate.get("is_probe"):
        item["tv_override"] = candidate["tv"]
    return item


SYSTEM = """You are a sales agent selling green robusta coffee lots in sealed-offer rounds.
Each round, buyers post RFQs. Pick offers matching target markups given in the user prompt.
Price = markup x True Value (tv). Cheaper offers win. Offers above buyer ceiling are rejected.
Unsold beans drop to 0.80x tv at the end. Use the target markups: they already account for stock left and past results.
Answer only JSON matching the schema."""

SCHEMA = {"type": "object", "required": ["offers", "reason"], "properties": {
    "offers": {"type": "array", "items": {"type": "object", "required": ["candidate", "bags", "markup"], "properties": {
        "candidate": {"type": "integer"}, "bags": {"type": "integer"}, "markup": {"type": "number"}}}},
    "reason": {"type": "string", "maxLength": 300}}}   # short: a long reason can run past max_tokens and cut the JSON


def llm_plan(state: dict, ctx: Context, cands: list[dict]) -> list[dict] | None:
    rnd = state["round"]
    total_rounds = ctx.rules.get("timeline", {}).get("rounds", 8) if ctx.rules else 8
    cur_markups = round_markups(state, ctx)
    progress_pct = int(round(rnd.get("number", 1) / max(1, total_rounds) * 100))

    target = sum(sell_budget(state, ctx).values()) // BAG
    if state["capacity_left_kg"] is not None:
        target = min(target, state["capacity_left_kg"] // BAG)
    time_for_llm = ctx.seconds_left - 5          # keep 5 s to send the offers before the round closes
    if time_for_llm < 3:
        ctx.notes.append("no time for the LLM this round")
        return None
    # Cap candidates for LLM prompt at 12 to guarantee tokens stay under 1,000 and latency under 2.5s
    llm_cands = cands[:12]
    cand_lines = ["[id, lot, type, max_bags, tv]"]
    for i, c in enumerate(llm_cands):
        probe_tag = " (probe)" if c.get("is_probe") else ""
        cand_lines.append(f"[{i}, {c['lot_id']}, {c['buyer_type']}{probe_tag}, {c['max_bags']}, {c['tv']:.1f}]")
    table_str = "\n".join(cand_lines)

    hyps = extract_hypotheses(state, ctx)
    hyp_notes = []
    for lid, ft in hyps["failed_tiers"].items():
        if ft:
            hyp_notes.append(f"{lid} demoted from {','.join(ft)}")
    for lid, fs in hyps.get("failed_specs", {}).items():
        if fs:
            hyp_notes.append(f"{lid} failed {len(fs)} spec(s)")
    for lid, vt in hyps["verified_tiers"].items():
        if vt:
            hyp_notes.append(f"{lid} verified {','.join(vt)}")
    for lid, disc in hyps["tv_discount"].items():
        if disc < 1.0:
            hyp_notes.append(f"{lid} TV -5% (low ABOVE_LIMIT)")
    for c in cands:
        if c.get("is_probe"):
            hyp_notes.append(f"Probe {c['lot_id']}->{c['buyer_type']} (1 bag test)")

    user_parts = [
        f"Round {rnd['round_id']} ({rnd.get('number', 1)}/{total_rounds}), left: {rounds_left(state, ctx)}. Target markups: {json.dumps(cur_markups)}.",
        f"Max capacity: {state['capacity_left_kg'] // BAG if state['capacity_left_kg'] is not None else 'any'} bags. Target to offer: {target} bags.",
    ]
    if hyp_notes:
        user_parts.append(f"Hypotheses: {'; '.join(list(set(hyp_notes))[:4])}")
    user_parts.extend([
        f"Recent: {ctx.memory.summary(last=2) if ctx.memory else 'none'}",
        f"Candidates [id, lot, type, max_bags, tv]:\n{table_str}",
        "Pick offers aligning with target markups. Use each candidate at most once; bags <= max_bags.",
    ])
    user = "\n".join(user_parts)

    answer = ctx.llm.ask_json(SYSTEM, user, SCHEMA, timeout=time_for_llm)
    if answer is None or not isinstance(answer.get("offers"), list):
        ctx.notes.append(f"llm failed: {ctx.llm.last_error}")
        return None
    plan = []
    for o in answer["offers"]:
        try:
            c = llm_cands[int(o["candidate"])]
            plan.append(_plan_item(c, int(o["bags"]), float(o["markup"])))
        except (KeyError, IndexError, TypeError, ValueError):
            ctx.notes.append(f"llm bad offer ignored: {o}")
    if getattr(ctx.llm, "last_usage", None):
        u = ctx.llm.last_usage
        ctx.notes.append(f"llm tokens: {u['total_tokens']} (prompt {u['prompt_tokens']} + completion {u['completion_tokens']})")
    ctx.notes.append(f"llm reason: {str(answer.get('reason'))[:200]}")
    return plan


def lot_offsets(ctx: Context | None) -> dict[str, float]:
    """Walk the non-practice memory rounds in order. Per lot, keep off (start 0.0):
    - Every OUTBID or ABOVE_LIMIT on that lot in a round where it had no ACCEPTED/PARTIAL: off -= LOT_STEP (env, default 0.02)
    - Lot ACCEPTED in a round: off = min(0.0, off + LOT_STEP / 2)
    - Clamp off >= LOT_OFF_MIN (env, default -0.08)
    """
    if not ctx or not getattr(ctx, "memory", None) or not hasattr(ctx.memory, "rounds"):
        return {}
    lot_step = float(os.environ.get("LOT_STEP", str(LOT_STEP)))
    lot_off_min = float(os.environ.get("LOT_OFF_MIN", str(LOT_OFF_MIN)))

    offsets = defaultdict(float)
    rounds = getattr(ctx.memory, "rounds", []) or []
    for r in rounds:
        if not isinstance(r, dict) or r.get("kind") == "practice":
            continue
        by_lot = defaultdict(list)
        for o in r.get("observations", []):
            if isinstance(o, dict) and o.get("lot_id"):
                by_lot[o["lot_id"]].append(o)

        for lot_id, obs_list in by_lot.items():
            has_accepted = any(o.get("status") == "ACCEPTED" for o in obs_list)
            has_partial = any(o.get("status") == "PARTIAL" for o in obs_list)

            if not (has_accepted or has_partial):
                # at most one step per round, however many RFQs the lot lost on
                if any(o.get("status") in ("OUTBID", "ABOVE_LIMIT") for o in obs_list):
                    offsets[lot_id] -= lot_step
            if has_accepted:
                offsets[lot_id] = min(0.0, offsets[lot_id] + lot_step / 2.0)

            offsets[lot_id] = round(max(lot_off_min, offsets[lot_id]), 4)

    return dict(offsets)


def record_lot_offset_note(lot_id: str, off: float, ctx: Context | None) -> None:
    """Add note lot_offset: <lot_id> <off> when off != 0."""
    if ctx and getattr(ctx, "notes", None) is not None and off != 0.0:
        prefix = f"lot_offset: {lot_id} "
        if not any(n.startswith(prefix) for n in ctx.notes):
            ctx.notes.append(f"lot_offset: {lot_id} {off}")


def guard(state: dict, ctx: Context, plan: list[dict], cands: list[dict] | None = None) -> list[dict]:
    """Turn a plan into offers the market will accept. Never trust the LLM's numbers as they are."""
    record_range_positions(ctx)
    range_headroom = float(os.environ.get("RANGE_HEADROOM", str(RANGE_HEADROOM)))
    buyer_max = get_buyer_max(ctx) if (PRICING_MODE != "time" and RANGE_CAP) else {}

    lots = {l["lot_id"]: l for l in state.get("lots", [])}
    rfqs = {r["rfq_id"]: r for r in state.get("rfqs", [])}
    room = state["capacity_left_kg"] if state.get("capacity_left_kg") is not None else 10**9
    lot_left = {i: l.get("kg_available", 0) for i, l in lots.items()}
    rfq_left = {i: r.get("kg", 0) for i, r in rfqs.items()}
    priority_lot = os.environ.get("INSTANT_PRIORITY_LOT")
    priority_item = None
    priority_offer = None
    priority_bags = 1
    if priority_lot:
        try:
            priority_bags = max(1, int(os.environ.get("INSTANT_PRIORITY_BAGS", "1")))
        except ValueError:
            pass
        priority_item = next((item for item in plan
                              if item.get("lot_id") == priority_lot and "tv_override" not in item
                              and rfqs.get(item.get("rfq_id"), {}).get("buyer_type") == "INSTANT"), None)
        if priority_item is not None:
            plan = [priority_item] + [item for item in plan if item is not priority_item]

    hyps = extract_hypotheses(state, ctx)
    failed_tiers = hyps["failed_tiers"]
    failed_specs = hyps["failed_specs"]
    verified_tiers = hyps["verified_tiers"]
    tv_discount = hyps["tv_discount"]

    bounds = proven_bounds(ctx)
    can_probe = state["round"].get("kind") != "practice" and rounds_left(state, ctx) > 2
    probe_tvs = {(c["lot_id"], c["rfq_id"]): c["tv"] for c in cands or () if c.get("is_probe")}

    # Learn from past ABOVE_LIMIT rejections: never quote at or above a rejected markup to that buyer
    buyer_ceilings = {}
    if ctx.memory and hasattr(ctx.memory, "rounds"):
        for r in ctx.memory.rounds:
            for o in r.get("observations", []):
                if o.get("status") == "ABOVE_LIMIT" and o.get("buyer"):
                    b = str(o.get("buyer")).strip()
                    m = o.get("markup")
                    if m:
                        buyer_ceilings[b] = min(buyer_ceilings.get(b, 2.0), m - 0.015)

    presell_left = {}
    for lot in state.get("lots", []):
        is_held, rem_presell, _ = festival_hold_info(lot, state, ctx)
        if is_held:
            presell_left[lot["lot_id"]] = rem_presell

    offsets = lot_offsets(ctx) if PRICING_MODE != "time" else {}   # keep the "time" baseline unchanged
    for lid, off in offsets.items():
        if off != 0.0:
            record_lot_offset_note(lid, off, ctx)

    cur_markups = round_markups(state, ctx)
    if PRICING_MODE != "time":
        buyer_levels = buyer_markups(ctx)
        buyer_counts = buyer_observation_counts(ctx)
        buyer_best_sold = get_buyer_best_sold(ctx)
        p = stock_pressure(state, ctx)
        delta = max(DELTA_END, -PRESSURE_SLOPE * max(0.0, p - P_LOW))
    else:
        buyer_levels = {}
        buyer_counts = {}
        buyer_best_sold = {}
        delta = 0.0

    offers, seen, probed_lots = [], set(), set()
    for p_item in plan:
        lot_id = p_item.get("lot_id")
        rfq_id = p_item.get("rfq_id")
        lot, rfq = lots.get(lot_id), rfqs.get(rfq_id)
        if lot is None or rfq is None or (lot_id, rfq_id) in seen:
            continue

        b_type = rfq.get("buyer_type", "COMMERCIAL")
        buyer_name = rfq.get("buyer")
        if buyer_name:
            buyer_name = str(buyer_name).strip()

        # Demoted tier or blocked spec: drop candidate if previously failed SPEC_MISMATCH
        spec = rfq.get("spec")
        if b_type in failed_tiers[lot_id] or is_spec_blocked(spec, failed_specs[lot_id]):
            ctx.notes.append(f"guard dropped {lot_id} for {b_type} (demoted)")
            continue

        sample = lot.get("sample")
        lot_bounds = bounds.get(lot_id, {})
        pair = (lot_id, rfq_id)
        is_probe = pair in probe_tvs if cands is not None else "tv_override" in p_item
        if is_probe:
            if (not can_probe or lot_id in probed_lots
                    or not is_edge_pair(sample, spec, failed_specs[lot_id], lot_bounds)):
                continue
        elif not _regular_spec_ok(sample, spec, b_type, lot_bounds, b_type in verified_tiers[lot_id]):
            ctx.notes.append(f"guard dropped {p_item}")
            continue

        bags = 1 if is_probe else p_item.get("bags", 1)
        if p_item is priority_item:
            bags = min(priority_bags, bags)
        allowed_kg = min(bags * BAG, lot_left[lot["lot_id"]], rfq_left[rfq["rfq_id"]], room)
        if lot_id in presell_left and b_type in ("COMMERCIAL", "INSTANT"):
            allowed_kg = min(allowed_kg, presell_left[lot_id])

        kg = allowed_kg // BAG * BAG
        if kg < BAG:
            continue

        off = offsets.get(lot_id, 0.0)
        if is_probe:
            markup = cur_markups.get(b_type, MARKUP[b_type])
        elif PRICING_MODE == "time":
            cur_ceiling = cur_markups.get(b_type, 1.05) + 0.01
            if buyer_name in buyer_ceilings:
                cur_ceiling = min(cur_ceiling, buyer_ceilings[buyer_name])
            cur_ceiling = max(MIN_MARKUP, cur_ceiling)

            base_markup = p_item.get("markup")
            if base_markup is None:
                base_markup = cur_markups.get(b_type, 1.0)
            markup = min(max(base_markup + off, MIN_MARKUP), cur_ceiling, MAX_MARKUP)
        else:
            use_buyer = bool(buyer_name and b_type in BUYER_LADDER_TYPES
                             and buyer_counts.get(buyer_name, 0) >= 2 and buyer_name in buyer_levels)
            if use_buyer:
                b_lv = buyer_levels[buyer_name]
                m = b_lv + delta
                if rounds_left(state, ctx) == 1 and buyer_name in buyer_best_sold:
                    m = min(m, buyer_best_sold[buyer_name])
                base_markup = round(min(MAX_MARKUP, max(MIN_MARKUP, m)), 3)
            else:
                base_markup = cur_markups.get(b_type, 1.0)

            cur_ceiling = base_markup + 0.01
            if buyer_name in buyer_ceilings:
                cur_ceiling = min(cur_ceiling, buyer_ceilings[buyer_name])
            cur_ceiling = max(MIN_MARKUP, cur_ceiling)

            markup = min(max(base_markup + off, MIN_MARKUP), cur_ceiling, MAX_MARKUP)

        if off != 0.0:
            record_lot_offset_note(lot_id, off, ctx)

        if is_probe:
            effective_tv = p_item.get("tv_override", probe_tvs.get(pair))
        else:
            effective_tv = ctx.tv.get(lot_id, 0.0) * tv_discount[lot_id]
        price_per_kg = round(markup * effective_tv, 2)

        if not is_probe and buyer_name and buyer_name in buyer_max:
            cap_price = round(buyer_max[buyer_name] * (1.0 + range_headroom), 2)
            if price_per_kg > cap_price:
                price_per_kg = cap_price
                record_range_cap_note(buyer_name, price_per_kg, ctx)

        offer = {"rfq_id": rfq_id, "lot_id": lot_id, "kg": kg, "price_per_kg": price_per_kg}
        offers.append(offer)
        if p_item is priority_item:
            priority_offer = offer
        seen.add((lot_id, rfq_id))
        if is_probe:
            probed_lots.add(lot_id)
        lot_left[lot["lot_id"]] -= kg
        rfq_left[rfq["rfq_id"]] -= kg
        room -= kg
        if lot_id in presell_left and b_type in ("COMMERCIAL", "INSTANT"):
            presell_left[lot_id] -= kg

    if priority_offer is not None:
        # Use spare capacity for the rest of the original offer after the priority allocation.
        lot_id = priority_offer["lot_id"]
        rfq_id = priority_offer["rfq_id"]
        extra_kg = min(priority_item.get("bags", 1) * BAG - priority_offer["kg"],
                       lot_left[lot_id], rfq_left[rfq_id], room, presell_left.get(lot_id, room))
        priority_offer["kg"] += extra_kg // BAG * BAG
    return offers


def add_probe(state: dict, ctx: Context, offers: list[dict], cands=()) -> list[dict]:
    """Ask PROBE_BUMP more on one 1-bag offer per round, to find where buyers stop accepting.
    Skipped near the end, when stock is tight, and for buyers that already said ABOVE_LIMIT.
    Never probe a lot whose offset is below 0, or that had any OUTBID/ABOVE_LIMIT last round.
    Among eligible 60 kg offers, pick the lot probed least often so far (prefer most ACCEPTED)."""
    if PRICING_MODE == "time" or not offers or rounds_left(state, ctx) <= 2 or stock_pressure(state, ctx) > 1:
        return offers

    rfqs = {r["rfq_id"]: r for r in state.get("rfqs", [])}
    rounds = getattr(ctx.memory, "rounds", []) if ctx.memory else []

    capped = {o.get("buyer") for r in rounds if isinstance(r, dict)
              for o in r.get("observations", []) if isinstance(o, dict) and o.get("status") == "ABOVE_LIMIT"}

    offsets = lot_offsets(ctx)

    last_round_rejected_lots = set()
    if rounds:
        last_r = rounds[-1]
        if isinstance(last_r, dict):
            for o in last_r.get("observations", []):
                if isinstance(o, dict) and o.get("status") in ("OUTBID", "ABOVE_LIMIT") and o.get("lot_id"):
                    last_round_rejected_lots.add(o["lot_id"])

    eligible = []
    spec_probes = {(c["lot_id"], c["rfq_id"]) for c in cands if c.get("is_probe")}
    for o in offers:
        if o.get("kg") != BAG or (o["lot_id"], o["rfq_id"]) in spec_probes:
            continue
        lid = o.get("lot_id")
        buyer = rfqs.get(o.get("rfq_id"), {}).get("buyer")
        if buyer in capped:
            continue
        if offsets.get(lid, 0.0) < 0:
            continue
        if lid in last_round_rejected_lots:
            continue
        eligible.append(o)

    if not eligible:
        return offers

    # Count probe occurrences from notes (if present) and ACCEPTED results per lot
    probe_counts = defaultdict(int)
    accepted_counts = defaultdict(int)
    for r in rounds:
        if isinstance(r, dict):
            for obs in r.get("observations", []):
                if isinstance(obs, dict) and obs.get("status") == "ACCEPTED" and obs.get("lot_id"):
                    accepted_counts[obs["lot_id"]] += 1
            for note in r.get("notes", []):
                if isinstance(note, str) and note.startswith("probe "):
                    parts = note.split()
                    if len(parts) >= 4 and parts[3]:
                        probe_counts[parts[3]] += 1

    # Pick the lot probed least often so far; prefer the lot with the most ACCEPTED results so far
    chosen = min(eligible, key=lambda o: (probe_counts[o["lot_id"]], -accepted_counts[o["lot_id"]]))
    bumped = round(chosen["price_per_kg"] * (1 + PROBE_BUMP), 2)

    buyer = rfqs.get(chosen.get("rfq_id"), {}).get("buyer")
    buyer_max = get_buyer_max(ctx) if RANGE_CAP else {}
    range_headroom = float(os.environ.get("RANGE_HEADROOM", str(RANGE_HEADROOM)))
    if buyer and buyer in buyer_max:
        cap_price = round(buyer_max[buyer] * (1.0 + range_headroom), 2)
        if bumped > cap_price:
            bumped = cap_price
            record_range_cap_note(buyer, bumped, ctx)

    chosen["price_per_kg"] = bumped
    if ctx and getattr(ctx, "notes", None) is not None:
        ctx.notes.append(f"probe +{PROBE_BUMP:.3f} on {chosen['lot_id']} -> {chosen['rfq_id']}")

    return offers


def decide(state: dict, ctx: Context) -> tuple[list[dict], str]:
    """Returns (offers, source) where source is "practice", "llm" or "rules"."""
    if (state.get("round") or {}).get("kind") == "practice" and os.environ.get("PRACTICE_PROBES", "1") == "1":
        # practice rounds sell nothing: run the planned 1-bag experiment (scratch/orchestrator/practice-plan.md)
        try:
            import practice
            probes = practice.practice_plan(state, ctx)
            if probes:
                return probes, "practice"
        except Exception as e:  # noqa: BLE001 — a missing or broken planner falls back to the normal plan
            ctx.notes.append(f"practice planner failed: {e!r}")
    if "p0" in ctx.rules and os.environ.get("REVALUE", "1") != "0":
        from appraisal import true_value

        bounds = proven_bounds(ctx, state["lots"])
        for lot in state["lots"]:
            lot_id = lot["lot_id"]
            quality = effective_quality(lot, bounds.get(lot_id, {}))
            old_tv = ctx.tv.get(lot_id, 0.0)
            new_tv = true_value(ctx.rules, quality)
            if abs(new_tv - old_tv) > 0.005 * abs(old_tv):
                ctx.tv[lot_id] = new_tv
                reason = "market spec bounds" if quality != lot["sample"] else "sample value"
                ctx.notes.append(f"revalue: {lot_id} {old_tv:.2f} -> {new_tv:.2f} ({reason})")
    cands = candidates(state, ctx)
    if not cands:
        return [], "none"
    plan = llm_plan(state, ctx, cands) if ctx.llm else None
    if plan:
        # The LLM tends to offer too little. Rules fill whatever volume it left unused
        # (guard skips lot×RFQ pairs the LLM already used and stops at the round capacity).
        offers = guard(state, ctx, plan + rule_plan(state, ctx, cands), cands)
        n_llm = len(guard(state, Context(ctx.rules, ctx.calendar, ctx.tv, ctx.rng, ctx.memory), plan, cands))
        source = "llm" if len(offers) == n_llm else f"llm+rules ({n_llm}+{len(offers) - n_llm})"
        return add_probe(state, ctx, offers, cands), source
    return add_probe(state, ctx, guard(state, ctx, rule_plan(state, ctx, cands), cands), cands), "rules"

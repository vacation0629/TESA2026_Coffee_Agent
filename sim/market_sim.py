"""Deterministic, stdlib-only sealed-bid coffee market simulator."""

from __future__ import annotations

import copy
import json
import math
import os
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_BASE_BUYERS: dict[str, dict[str, Any]] = {
    "1 b1": {"type": "SPECIALTY", "spec": {"max_defect_pct": 3.0, "max_moisture_pct": 12.5, "min_screen": 16}, "limit": 1.22, "share": 0.5},
    "2 b2": {"type": "SPECIALTY", "spec": {"max_defect_pct": 3.0, "max_moisture_pct": 12.5, "min_screen": 17}, "limit": 1.25, "share": 0.5},
    "3 b3": {"type": "COMMERCIAL", "spec": {"max_defect_pct": 7.0, "max_moisture_pct": 12.5}, "limit": 1.045, "share": 0.5},
    # Buyer 4 has the same spec as buyer 3 (real market and sandbox: d<=7, m<=12.5); only its ceiling is looser.
    "4 b4": {"type": "COMMERCIAL", "spec": {"max_defect_pct": 7.0, "max_moisture_pct": 12.5, "min_screen": None}, "limit": 1.09, "share": 0.5},
    "5 b5": {"type": "INSTANT", "spec": {"max_defect_pct": 15.0, "max_moisture_pct": 14.0}, "limit": 0.975, "share": 0.55},
    "6 b6": {"type": "INSTANT", "spec": {"max_defect_pct": 15.0, "max_moisture_pct": 15.0}, "limit": 0.975, "share": 0.45},
}

_DAY18_LOTS = [
    {"lot_id": "LOT-1", "kg": 540, "true": {"defect_pct": 2.5, "moisture_pct": 11.0, "screen": 16}},
    {"lot_id": "LOT-2", "kg": 300, "true": {"defect_pct": 5.8, "moisture_pct": 11.5, "screen": 15}},
    {"lot_id": "LOT-3", "kg": 540, "true": {"defect_pct": 1.8, "moisture_pct": 12.8, "screen": 16}},
    {"lot_id": "LOT-4", "kg": 120, "true": {"defect_pct": 9.0, "moisture_pct": 13.0, "screen": 14}},
]

_DAY20_LOTS = [
    {"lot_id": "L1", "kg": 600, "true": {"defect_pct": 1.8, "moisture_pct": 11.2, "screen": 17}},
    {"lot_id": "L2", "kg": 540, "true": {"defect_pct": 2.7, "moisture_pct": 12.0, "screen": 16}},
    {"lot_id": "L3", "kg": 600, "true": {"defect_pct": 5.5, "moisture_pct": 11.8, "screen": 15}},
    {"lot_id": "L4", "kg": 480, "true": {"defect_pct": 9.0, "moisture_pct": 13.6, "screen": 14}},
    {"lot_id": "L5", "kg": 480, "true": {"defect_pct": 6.5, "moisture_pct": 12.3, "screen": 15}},
]


@dataclass
class SimConfig:
    rounds: int = 8
    practice_rounds: int = 1
    calendar: list[dict[str, Any]] = field(default_factory=lambda: [
        {"rounds": "1-8", "label": "normal", "demand_weight": 1.0, "specialty_share": None},
    ])
    n_competitors: int = 55
    capacity_factor: float = 1.5
    bag_kg: int = 60
    salvage_ratio: float = 0.8
    lot_set: list[dict[str, Any]] = field(default_factory=lambda: copy.deepcopy(_DAY18_LOTS))
    quality_shift_sd: float = 0.15
    noise_defect_sd: float = 0.46
    noise_moisture_sd: float = 0.40
    screen_flip_p: float = 0.26
    buyers: dict[str, dict[str, Any]] = field(default_factory=lambda: copy.deepcopy(_BASE_BUYERS))
    type_split_base: dict[str, float] = field(default_factory=lambda: {"SPECIALTY": 0.152, "COMMERCIAL": 0.449, "INSTANT": 0.399})
    demand_fraction: float = 0.90
    herd_instant_mean: float = 0.935   # calibrated to day 18 (teams asked ~0.92-0.95 on Instant)
    competitor_pace: float = 1.0       # calibrated to day 18 late-round offer decline (R8/R1 = 0.69)
    policy_mix: dict[str, float] = field(default_factory=lambda: {"herd": 0.60, "adaptive": 0.20, "dumper": 0.10, "random": 0.10, "hoarder": 0.0})
    rules: dict[str, Any] | None = field(default_factory=lambda: _default_rules())


def _default_rules() -> dict[str, Any]:
    path = Path(__file__).resolve().parents[1] / "scratch" / "orchestrator" / "appraisal-test" / "rules.json"
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def day18_config() -> SimConfig:
    return SimConfig(
        rounds=8,
        practice_rounds=1,
        calendar=[{"rounds": "1-8", "label": "normal", "demand_weight": 1.0, "specialty_share": None}],
        n_competitors=55,
        capacity_factor=1.5,
        bag_kg=60,
        salvage_ratio=0.8,
        lot_set=copy.deepcopy(_DAY18_LOTS),
        rules=_default_rules(),
    )


def day20_config(
    festival_weight: float = 1.4,
    festival_share: float = 0.35,
    hoarder_share: float = 0.0,
    lot_set: list[dict[str, Any]] | None = None,
    policy_mix: dict[str, float] | None = None,
) -> SimConfig:
    default_mix = {"herd": 0.60 - hoarder_share, "adaptive": 0.20, "dumper": 0.10, "random": 0.10, "hoarder": hoarder_share}
    return SimConfig(
        rounds=15,
        practice_rounds=2,
        calendar=[
            {"rounds": "1-5", "label": "normal", "demand_weight": 1.0, "specialty_share": None},
            {"rounds": "6-8", "label": "festival", "demand_weight": float(festival_weight), "specialty_share": float(festival_share)},
            {"rounds": "9-12", "label": "normal", "demand_weight": 1.0, "specialty_share": None},
            {"rounds": "13-14", "label": "wind-down", "demand_weight": 0.6, "specialty_share": None},
            {"rounds": "15", "label": "final", "demand_weight": 0.4, "specialty_share": None},
        ],
        n_competitors=55,
        capacity_factor=1.5,
        bag_kg=60,
        salvage_ratio=0.8,
        lot_set=copy.deepcopy(_DAY20_LOTS if lot_set is None else lot_set),
        policy_mix=copy.deepcopy(default_mix if policy_mix is None else policy_mix),
        rules=_default_rules(),
    )


def sandbox_lot_pool() -> list[dict[str, Any]]:
    """Return all true lot qualities recorded in sandbox game reveal files."""
    root = Path(__file__).resolve().parents[1] / "scratch" / "orchestrator"
    pool = []
    for path in sorted(root.glob("*/game*-reveal.json")):
        with path.open("r", encoding="utf-8") as f:
            reveal = json.load(f)
        for lot in reveal.get("lots", []):
            quality = lot.get("true")
            if isinstance(quality, dict) and all(k in quality for k in ("defect_pct", "moisture_pct", "screen")):
                pool.append({
                    "defect_pct": quality["defect_pct"],
                    "moisture_pct": quality["moisture_pct"],
                    "screen": quality["screen"],
                })
    return pool


def random_lot_set(rng: random.Random, n_lots: int = 5, total_kg: int = 2700) -> list[dict[str, Any]]:
    """Sample distinct sandbox qualities and split whole 60-kg bags evenly."""
    if n_lots <= 0 or total_kg < 0 or total_kg % 60:
        raise ValueError("n_lots must be positive and total_kg must be a non-negative multiple of 60")
    pool = sandbox_lot_pool()
    if n_lots > len(pool):
        raise ValueError(f"cannot sample {n_lots} distinct lots from a pool of {len(pool)}")
    total_bags = total_kg // 60
    base_bags, extra_bags = divmod(total_bags, n_lots)
    selected = rng.sample(pool, n_lots)
    return [
        {"lot_id": f"L{i + 1}", "kg": (base_bags + (i < extra_bags)) * 60, "true": quality}
        for i, quality in enumerate(selected)
    ]


def _range_numbers(value: Any) -> list[int]:
    if isinstance(value, int):
        return [value]
    if value is None:
        return []
    s = str(value).strip()
    if s.isdigit():
        return [int(s)]
    if "-" in s:
        a, b = s.split("-", 1)
        if a.strip().isdigit() and b.strip().isdigit():
            return list(range(int(a), int(b) + 1))
    return []


def _calendar_entry(calendar: list[dict[str, Any]], number: int) -> dict[str, Any] | None:
    for entry in calendar:
        if number in _range_numbers(entry.get("rounds")):
            return entry
    return None


def _festival_rounds(calendar: list[dict[str, Any]]) -> list[int]:
    nums = []
    for entry in calendar:
        if entry.get("specialty_share") is not None or float(entry.get("demand_weight", 1.0)) > 1.0:
            nums.extend(_range_numbers(entry.get("rounds")))
    return sorted(set(nums))


def _sample_team_lots(cfg: SimConfig, rng: random.Random, appraisal: Any) -> list[dict[str, Any]]:
    lots = []
    for base in cfg.lot_set:
        truth = base["true"]
        true_quality = {
            "defect_pct": round(max(0.0, float(truth["defect_pct"]) + rng.gauss(0.0, cfg.quality_shift_sd)), 2),
            "moisture_pct": round(max(0.0, float(truth["moisture_pct"]) + rng.gauss(0.0, cfg.quality_shift_sd)), 2),
            "screen": int(truth["screen"]),
        }
        sample_defect = round(max(0.0, true_quality["defect_pct"] + rng.gauss(0.0, cfg.noise_defect_sd)), 2)
        sample_moisture = round(max(0.0, true_quality["moisture_pct"] + rng.gauss(0.0, cfg.noise_moisture_sd)), 2)
        sample_screen = true_quality["screen"]
        if rng.random() < cfg.screen_flip_p:
            sample_screen += rng.choice((-1, 1))
        sample = {"defect_pct": sample_defect, "moisture_pct": sample_moisture, "screen": sample_screen}
        lots.append({
            "lot_id": str(base["lot_id"]),
            "kg": int(base["kg"]),
            "true": true_quality,
            "sample": sample,
            "true_tv": appraisal.true_value(cfg.rules, true_quality),
            "est_tv": appraisal.true_value(cfg.rules, sample),
            "remaining": int(base["kg"]),
        })
    return lots


def _weighted_policy(mix: dict[str, float], rng: random.Random) -> str:
    policies = [(name, max(0.0, float(weight))) for name, weight in mix.items() if float(weight) > 0]
    if not policies:
        return "herd"
    pick = rng.random() * sum(weight for _, weight in policies)
    for name, weight in policies:
        pick -= weight
        if pick <= 0:
            return name
    return policies[-1][0]


def _new_team(policy: str, cfg: SimConfig, rng: random.Random, appraisal: Any, *, is_ours: bool = False) -> dict[str, Any]:
    lots = _sample_team_lots(cfg, rng, appraisal)
    herd_markup = rng.gauss(1.00, 0.015)
    instant_markup = rng.gauss(cfg.herd_instant_mean, 0.015)
    adaptive = {"SPECIALTY": 1.06, "COMMERCIAL": 1.03, "INSTANT": 0.95}
    team = {
        "policy": policy,
        "lots": lots,
        "herd_markup": herd_markup,
        "instant_markup": instant_markup,
        "limits": {},
        "adaptive": adaptive,
        "rng": random.Random(rng.getrandbits(64)),
        "is_ours": is_ours,
        "revenue": 0.0,
        "kg_sold": 0,
        "true_value_total": sum(lot["true_tv"] * lot["kg"] for lot in lots),
    }
    if policy == "refined":
        starts = {"COMMERCIAL": 1.02, "INSTANT": 0.95, "SPECIALTY": 1.05}
        team["refined_ladder"] = {name: starts[buyer["type"]] for name, buyer in cfg.buyers.items()}
        team["refined_caps"] = {}
        team["refined_banned"] = set()
    return team


def _type_shares(cfg: SimConfig, number: int) -> dict[str, float]:
    entry = _calendar_entry(cfg.calendar, number)
    specialty = entry.get("specialty_share") if entry else None
    base = cfg.type_split_base
    if specialty is None:
        return {k: float(v) for k, v in base.items()}
    specialty = float(specialty)
    other_total = sum(float(base.get(t, 0.0)) for t in ("COMMERCIAL", "INSTANT"))
    remain = 1.0 - specialty
    return {
        "SPECIALTY": specialty,
        "COMMERCIAL": remain * float(base.get("COMMERCIAL", 0.0)) / other_total if other_total else remain / 2,
        "INSTANT": remain * float(base.get("INSTANT", 0.0)) / other_total if other_total else remain / 2,
    }


def _make_rounds(cfg: SimConfig, teams: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    total_kg = sum(lot["kg"] for team in teams for lot in team["lots"])
    round_defs = []
    for i in range(1, cfg.practice_rounds + 1):
        round_defs.append({"round_id": f"P{i}", "kind": "practice", "number": i, "weight": 1.0, "calendar_number": 1})
    for n in range(1, cfg.rounds + 1):
        entry = _calendar_entry(cfg.calendar, n)
        weight = float(entry.get("demand_weight", 1.0)) if entry else 1.0
        round_defs.append({"round_id": f"R{n}", "kind": "real", "number": n, "weight": weight, "calendar_number": n})
    # practice rounds sell nothing, so they are not part of the game's demand; they mirror round 1's demand
    weight_total = sum(r["weight"] for r in round_defs if r["kind"] == "real") or 1.0
    game_demand = cfg.demand_fraction * total_kg
    r1_weight = next((r["weight"] for r in round_defs if r["kind"] == "real"), 1.0)

    rounds = []
    for rnd in round_defs:
        w = rnd["weight"] if rnd["kind"] == "real" else r1_weight
        demand_kg = game_demand * w / weight_total
        shares = _type_shares(cfg, rnd["calendar_number"])
        rfqs = []
        nn = 1
        for buyer_name, buyer in cfg.buyers.items():
            buyer_type = buyer["type"]
            buyer_kg = demand_kg * shares.get(buyer_type, 0.0) * float(buyer["share"])
            split = rng.uniform(0.3, 0.7)
            first_bags = max(1, round(buyer_kg * split / cfg.bag_kg))
            second_bags = max(1, round(buyer_kg * (1.0 - split) / cfg.bag_kg))
            for bags in (first_bags, second_bags):
                rfqs.append({
                    "rfq_id": f"{rnd['round_id']}-{nn:02d}",
                    "buyer": buyer_name,
                    "buyer_type": buyer_type,
                    "kg": bags * cfg.bag_kg,
                    "bags": bags,
                    "spec": copy.deepcopy(buyer.get("spec", {})),
                    "limit": teams[0]["limits"][buyer_name],
                })
                nn += 1
        rounds.append({**rnd, "rfqs": rfqs})
    return rounds


def _spec_ok(quality: dict[str, Any], spec: dict[str, Any]) -> bool:
    if "max_defect_pct" in spec and quality["defect_pct"] > float(spec["max_defect_pct"]):
        return False
    if "max_moisture_pct" in spec and quality["moisture_pct"] > float(spec["max_moisture_pct"]):
        return False
    if spec.get("min_screen") is not None and quality["screen"] < int(spec["min_screen"]):
        return False
    return True


def _policy_markup(team: dict[str, Any], buyer_type: str, number: int, cfg: SimConfig, festival: bool, specialty_lot: bool, buyer_name: str | None = None) -> float:
    policy = team["policy"]
    if policy in ("herd", "hoarder"):
        value = team["instant_markup"] if buyer_type == "INSTANT" else team["herd_markup"]
        if policy == "hoarder" and festival and specialty_lot and buyer_type == "SPECIALTY":
            value += 0.04
        return value
    if policy == "adaptive":
        return team["adaptive"][buyer_type]
    if policy == "refined":
        starts = {"COMMERCIAL": 1.02, "INSTANT": 0.95, "SPECIALTY": 1.05}
        name = buyer_name
        value = team["refined_ladder"].get(name, starts[buyer_type])
        return min(value, team["refined_caps"].get(name, math.inf))
    if policy == "dumper":
        progress = (number - 1) / max(1, cfg.rounds - 1)
        return 1.05 + (0.86 - 1.05) * progress
    return team["rng"].uniform(0.92, 1.10)


def _competitor_offers(team: dict[str, Any], rnd: dict[str, Any], cfg: SimConfig, capacity_kg: int, first_festival: int | None) -> list[dict[str, Any]]:
    if team["policy"] == "refined":
        return _refined_competitor_offers(team, rnd, cfg, capacity_kg, first_festival)
    rng = team["rng"]
    rfqs = rnd["rfqs"]
    rfq_left = {r["rfq_id"]: r["kg"] for r in rfqs}
    room = capacity_kg
    offers: list[dict[str, Any]] = []
    practice = rnd["kind"] == "practice"
    number = 1 if practice else rnd["number"]
    rounds_left = cfg.rounds if practice else cfg.rounds - number + 1
    festival = (not practice) and first_festival is not None and number >= first_festival

    for lot in team["lots"]:
        left_bags = lot["remaining"] // cfg.bag_kg
        if left_bags <= 0 or room < cfg.bag_kg:
            continue
        volume_bags = left_bags if rounds_left <= 1 else math.ceil(left_bags / rounds_left * cfg.competitor_pace)
        volume_kg = min(left_bags * cfg.bag_kg, volume_bags * cfg.bag_kg)
        specialty_eligible = any(r["buyer_type"] == "SPECIALTY" and _spec_ok(lot["sample"], r["spec"]) for r in rfqs)
        hoarder_early = team["policy"] == "hoarder" and specialty_eligible and not festival

        eligible = [r for r in rfqs if _spec_ok(lot["sample"], r["spec"])]
        if hoarder_early:
            eligible = [r for r in eligible if r["buyer_type"] == "SPECIALTY"]
            volume_kg = min(volume_kg, cfg.bag_kg)
        if not eligible:
            continue

        # Routing chooses the best-paying buyer type, then splits that lot's planned
        # volume between that type's RFQs as space allows.
        type_scores: dict[str, float] = {}
        for rfq in eligible:
            markup = _policy_markup(team, rfq["buyer_type"], number, cfg, festival, specialty_eligible)
            score = markup * lot["est_tv"]
            type_scores[rfq["buyer_type"]] = max(type_scores.get(rfq["buyer_type"], -math.inf), score)
        best_score = max(type_scores.values())
        best_types = [t for t, score in type_scores.items() if score == best_score]
        chosen_type = rng.choice(best_types)
        chosen_rfqs = [r for r in eligible if r["buyer_type"] == chosen_type]
        rng.shuffle(chosen_rfqs)

        amount_left = volume_kg
        for rfq in chosen_rfqs:
            if amount_left < cfg.bag_kg or room < cfg.bag_kg:
                break
            kg = min(amount_left, lot["remaining"], rfq_left[rfq["rfq_id"]], room)
            kg = kg // cfg.bag_kg * cfg.bag_kg
            if kg < cfg.bag_kg:
                continue
            markup = _policy_markup(team, chosen_type, number, cfg, festival, specialty_eligible)
            offers.append({
                "lot_id": lot["lot_id"], "rfq_id": rfq["rfq_id"], "kg": kg,
                "price_per_kg": round(markup * lot["est_tv"], 2), "team": team,
                "lot": lot, "rfq": rfq, "filled_kg": 0, "status": None,
                "est_tv": lot["est_tv"],
            })
            amount_left -= kg
            room -= kg
            rfq_left[rfq["rfq_id"]] -= kg
    return offers


def _refined_spec_ok(quality: dict[str, Any], spec: dict[str, Any], buyer_type: str | None = None) -> bool:
    if "max_defect_pct" in spec and quality["defect_pct"] > float(spec["max_defect_pct"]) - 0.3:
        return False
    if "max_moisture_pct" in spec and quality["moisture_pct"] > float(spec["max_moisture_pct"]) - 0.25:
        return False
    if spec.get("min_screen") is not None:
        min_screen = int(spec["min_screen"])
        if buyer_type == "SPECIALTY":
            min_screen += 1
        if quality["screen"] < min_screen:
            return False
    return True


def _refined_competitor_offers(team: dict[str, Any], rnd: dict[str, Any], cfg: SimConfig, capacity_kg: int, first_festival: int | None) -> list[dict[str, Any]]:
    rng = team["rng"]
    rfqs = rnd["rfqs"]
    rfq_left = {r["rfq_id"]: r["kg"] for r in rfqs}
    room = capacity_kg
    offers: list[dict[str, Any]] = []
    practice = rnd["kind"] == "practice"
    number = 1 if practice else rnd["number"]
    rounds_left = cfg.rounds if practice else cfg.rounds - number + 1
    has_festival = first_festival is not None
    before_festival = has_festival and number < first_festival
    calendar_entry = _calendar_entry(cfg.calendar, number)
    in_festival = (
        not practice and calendar_entry is not None
        and (calendar_entry.get("specialty_share") is not None or float(calendar_entry.get("demand_weight", 1.0)) > 1.0)
    )
    final_two = not practice and rounds_left <= 2
    banned: set[tuple[str, str]] = team["refined_banned"]

    for lot in team["lots"]:
        left_bags = lot["remaining"] // cfg.bag_kg
        if left_bags <= 0 or room < cfg.bag_kg:
            continue

        eligible = [
            r for r in rfqs
            if (lot["lot_id"], r["buyer"]) not in banned
            and _refined_spec_ok(lot["sample"], r["spec"], r["buyer_type"])
        ]
        if not eligible:
            continue

        specialty_eligible = any(r["buyer_type"] == "SPECIALTY" for r in eligible)
        reserve_specialty = has_festival and specialty_eligible
        if reserve_specialty and (before_festival or in_festival):
            eligible = [r for r in eligible if r["buyer_type"] == "SPECIALTY"]
            if not eligible:
                continue

        if final_two:
            volume_kg = left_bags * cfg.bag_kg
        else:
            volume_bags = left_bags if rounds_left <= 1 else math.ceil(left_bags / rounds_left * cfg.competitor_pace)
            volume_kg = min(left_bags * cfg.bag_kg, volume_bags * cfg.bag_kg)
        if before_festival and reserve_specialty:
            volume_kg = min(volume_kg, cfg.bag_kg)

        # Route a whole lot's planned volume to the single best paying buyer.
        # The fixed 60-kg RFQ splits for a buyer remain interchangeable capacity.
        buyer_scores: dict[str, float] = {}
        for rfq in eligible:
            markup = _policy_markup(team, rfq["buyer_type"], number, cfg, in_festival, specialty_eligible, rfq["buyer"])
            if reserve_specialty and in_festival and not final_two and rfq["buyer_type"] == "SPECIALTY":
                markup += 0.03
            if final_two:
                markup -= 0.03
            cap = team["refined_caps"].get(rfq["buyer"], math.inf)
            markup = min(markup, cap)
            score = markup * lot["est_tv"]
            buyer_scores[rfq["buyer"]] = max(buyer_scores.get(rfq["buyer"], -math.inf), score)
        best_score = max(buyer_scores.values())
        best_buyers = [name for name, score in buyer_scores.items() if score == best_score]
        chosen_buyer = rng.choice(best_buyers)
        chosen_rfqs = [r for r in eligible if r["buyer"] == chosen_buyer]
        rng.shuffle(chosen_rfqs)

        amount_left = volume_kg
        for rfq in chosen_rfqs:
            if amount_left < cfg.bag_kg or room < cfg.bag_kg:
                break
            kg = min(amount_left, lot["remaining"], rfq_left[rfq["rfq_id"]], room)
            kg = kg // cfg.bag_kg * cfg.bag_kg
            if kg < cfg.bag_kg:
                continue
            markup = _policy_markup(team, rfq["buyer_type"], number, cfg, in_festival, specialty_eligible, chosen_buyer)
            if reserve_specialty and in_festival and not final_two and rfq["buyer_type"] == "SPECIALTY":
                markup += 0.03
            if final_two:
                markup -= 0.03
            markup = min(markup, team["refined_caps"].get(chosen_buyer, math.inf))
            offers.append({
                "lot_id": lot["lot_id"], "rfq_id": rfq["rfq_id"], "kg": kg,
                "price_per_kg": round(markup * lot["est_tv"], 2), "team": team,
                "lot": lot, "rfq": rfq, "filled_kg": 0, "status": None,
                "est_tv": lot["est_tv"], "applied_markup": markup,
            })
            amount_left -= kg
            room -= kg
            rfq_left[rfq["rfq_id"]] -= kg
    return offers


def _agent_env(strategy: Any, overrides: dict[str, Any] | None):
    """Apply documented strategy-module and process environment overrides."""
    old_attrs: dict[str, Any] = {}
    old_env: dict[str, str | None] = {}
    # env name -> strategy module constant, where they differ (reviewer fix: unknown names used to be ignored silently)
    alias = {"SELL_PACE": "PACE", "FEST_HOLD_BAGS": "HOLD_BAGS", "FEST_ROBUST_SCREEN": "ROBUST_S",
             "FEST_ROBUST_DEFECT": "ROBUST_D", "FEST_ROBUST_MOISTURE": "ROBUST_M"}
    runtime_env = {"PRACTICE_PROBES", "REVALUE", "EDGE_PROBES", "APPR_HEDGE", "RANGE_HEADROOM", "RANGE_MARGIN", "STEP_DOWN", "LOT_STEP", "LOT_OFF_MIN"}
    for key, value in (overrides or {}).items():
        env_key = str(key)
        attr = alias.get(env_key, env_key)
        old_env[env_key] = os.environ.get(env_key)
        os.environ[env_key] = str(value)
        if hasattr(strategy, attr):
            current = getattr(strategy, attr)
            if isinstance(current, (set, dict, list)):
                raise ValueError(f"override {env_key}: {attr} is a {type(current).__name__}; set it in the environment before import")
            if attr not in old_attrs:
                old_attrs[attr] = current
            setattr(strategy, attr, type(current)(value))
        elif env_key not in runtime_env:
            raise ValueError(f"override {env_key} matches no strategy constant and is not read at runtime")
    return old_attrs, old_env


def _restore_agent_env(strategy: Any, old_attrs: dict[str, Any], old_env: dict[str, str | None]) -> None:
    for attr, value in old_attrs.items():
        setattr(strategy, attr, value)
    for key, value in old_env.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _validated_agent_offers(offers: list[dict[str, Any]], state: dict[str, Any], bag_kg: int) -> list[dict[str, Any]]:
    lots = {l["lot_id"]: l for l in state["lots"]}
    rfqs = {r["rfq_id"]: r for r in state["rfqs"]}
    lot_left = {key: int(lot["kg_available"]) for key, lot in lots.items()}
    rfq_left = {key: int(rfq["kg"]) for key, rfq in rfqs.items()}
    room = int(state["capacity_left_kg"] or 0)
    valid = []
    for offer in offers or []:
        if not isinstance(offer, dict):
            continue
        lot_id, rfq_id = offer.get("lot_id"), offer.get("rfq_id")
        lot, rfq = lots.get(lot_id), rfqs.get(rfq_id)
        try:
            kg = int(offer.get("kg"))
            price = float(offer.get("price_per_kg"))
        except (TypeError, ValueError, OverflowError):
            continue
        if lot is None or rfq is None or kg <= 0 or kg % bag_kg or not math.isfinite(price):
            continue
        if kg > lot_left[lot_id] or kg > rfq_left[rfq_id] or kg > room:
            continue
        clean = {"lot_id": lot_id, "rfq_id": rfq_id, "kg": kg, "price_per_kg": price}
        valid.append(clean)
        lot_left[lot_id] -= kg
        rfq_left[rfq_id] -= kg
        room -= kg
    return valid


def _clear_round(offers: list[dict[str, Any]], rnd: dict[str, Any], cfg: SimConfig, rng: random.Random) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_rfq: dict[str, list[dict[str, Any]]] = {r["rfq_id"]: [] for r in rnd["rfqs"]}
    for offer in offers:
        offer["status"] = "OUTBID"
        offer["filled_kg"] = 0
        offer["_rank"] = None
        by_rfq[offer["rfq_id"]].append(offer)

    for rfq in rnd["rfqs"]:
        candidates = []
        for offer in by_rfq[rfq["rfq_id"]]:
            lot = offer["lot"]
            if not _spec_ok(lot["true"], rfq["spec"]):
                offer["status"] = "SPEC_MISMATCH"
                continue
            ratio = offer["price_per_kg"] / lot["true_tv"] if lot["true_tv"] else math.inf
            if ratio > rfq["limit"]:
                offer["status"] = "ABOVE_LIMIT"
                continue
            candidates.append((ratio, rng.random(), offer))

        # Offers are divided into bags before clearing so equal-price bids share
        # tight RFQs in a seeded random order.
        units = []
        for ratio, tie, offer in candidates:
            for _ in range(offer["kg"] // cfg.bag_kg):
                units.append((ratio, rng.random(), offer))
        units.sort(key=lambda item: (item[0], item[1]))
        remaining = rfq["kg"]
        for _, _, offer in units:
            if remaining < cfg.bag_kg:
                break
            offer["filled_kg"] += cfg.bag_kg
            remaining -= cfg.bag_kg

        for offer in by_rfq[rfq["rfq_id"]]:
            if offer["filled_kg"] >= offer["kg"]:
                offer["status"] = "ACCEPTED"
            elif offer["filled_kg"] > 0:
                offer["status"] = "PARTIAL"
            elif offer["status"] not in ("SPEC_MISMATCH", "ABOVE_LIMIT"):
                offer["status"] = "OUTBID"

    summaries = []
    for rfq in rnd["rfqs"]:
        rows = by_rfq[rfq["rfq_id"]]
        fills = [(o["price_per_kg"], o["filled_kg"]) for o in rows if o["filled_kg"] > 0]
        bought = sum(kg for _, kg in fills)
        total_fill_kg = bought
        summaries.append({
            "rfq_id": rfq["rfq_id"],
            "buyer": rfq["buyer"],
            "buyer_type": rfq["buyer_type"],
            "wanted_kg": rfq["kg"],
            "bought_kg": bought,
            "offers": len(rows),
            "price_min": min((price for price, _ in fills), default=None),
            "price_avg": (sum(price * kg for price, kg in fills) / total_fill_kg) if total_fill_kg else None,
            "price_max": max((price for price, _ in fills), default=None),
        })
    return offers, summaries


def _update_adaptive(team: dict[str, Any], offers: list[dict[str, Any]]) -> None:
    by_type: dict[str, list[str]] = {}
    for offer in offers:
        if offer["team"] is team:
            by_type.setdefault(offer["rfq"]["buyer_type"], []).append(offer["status"])
    for buyer_type, statuses in by_type.items():
        if "ABOVE_LIMIT" in statuses:
            team["adaptive"][buyer_type] -= 0.04
        elif "OUTBID" in statuses:
            team["adaptive"][buyer_type] -= 0.03
        elif statuses and all(status == "ACCEPTED" for status in statuses):
            team["adaptive"][buyer_type] += 0.02


def _update_refined(team: dict[str, Any], offers: list[dict[str, Any]]) -> None:
    """Update refined per-buyer ladders and permanently blacklist mismatches."""
    by_buyer: dict[str, list[dict[str, Any]]] = {}
    for offer in offers:
        if offer["team"] is not team:
            continue
        buyer = offer["rfq"]["buyer"]
        by_buyer.setdefault(buyer, []).append(offer)
        if offer["status"] == "SPEC_MISMATCH":
            team["refined_banned"].add((offer["lot_id"], buyer))

    for buyer, buyer_offers in by_buyer.items():
        statuses = [offer["status"] for offer in buyer_offers]
        ladder = team["refined_ladder"][buyer]
        if "ABOVE_LIMIT" in statuses:
            # Base the persistent ceiling on the actual markup that triggered it.
            failed_markups = [float(o.get("applied_markup", ladder)) for o in buyer_offers if o["status"] == "ABOVE_LIMIT"]
            cap = min(failed_markups) - 0.01
            team["refined_caps"][buyer] = min(team["refined_caps"].get(buyer, math.inf), cap)
            ladder -= 0.03
        elif "OUTBID" in statuses:
            ladder -= 0.02
        elif statuses and all(status == "ACCEPTED" for status in statuses):
            ladder += 0.015
        team["refined_ladder"][buyer] = min(ladder, team["refined_caps"].get(buyer, math.inf))


def _build_agent_state(rnd: dict[str, Any], team: dict[str, Any], capacity_kg: int, cfg: SimConfig, last_results: dict[str, Any]) -> dict[str, Any]:
    lots_state = []
    for lot in team["lots"]:
        lots_state.append({
            "lot_id": lot["lot_id"],
            "kg_total": lot["kg"],
            "kg_remaining": lot["remaining"],
            "kg_in_open_offers": 0,
            "kg_available": lot["remaining"],
            "sample": copy.deepcopy(lot["sample"]),
        })
    rfqs = [{k: copy.deepcopy(v) for k, v in r.items() if k != "limit"} for r in rnd["rfqs"]]
    return {
        "market": "sim",
        "phase": "ROUND_OPEN",
        "round": {"round_id": rnd["round_id"], "kind": rnd["kind"], "number": rnd["number"], "of": cfg.rounds},
        "lots": lots_state,
        "rfqs": rfqs,
        "round_capacity_kg": capacity_kg,
        "capacity_left_kg": capacity_kg,
        "last_results": last_results,
        "seconds_left": 300,
    }


def _result_rows(offers: list[dict[str, Any]], team: dict[str, Any], rnd: dict[str, Any], cfg: SimConfig) -> list[dict[str, Any]]:
    rows = []
    for i, offer in enumerate(offers, 1):
        if offer["team"] is not team:
            continue
        rows.append({
            "offer_id": f"{rnd['round_id']}-{i}",
            "rfq_id": offer["rfq_id"],
            "lot_id": offer["lot_id"],
            "kg": offer["kg"],
            "price_per_kg": offer["price_per_kg"],
            "status": offer["status"],
            "filled_kg": offer["filled_kg"],
        })
    return rows


def _round_ours(offers: list[dict[str, Any]], team: dict[str, Any], rnd: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for offer in offers:
        if offer["team"] is not team:
            continue
        rows.append({
            "lot_id": offer["lot_id"],
            "rfq_id": offer["rfq_id"],
            "buyer": offer["rfq"]["buyer"],
            "buyer_type": offer["rfq"]["buyer_type"],
            "kg": offer["kg"],
            "price_per_kg": offer["price_per_kg"],
            "status": offer["status"],
            "filled_kg": offer["filled_kg"],
            "markup": round(offer["price_per_kg"] / offer["est_tv"], 4) if offer["est_tv"] else None,
        })
    return rows


def run_game(cfg: SimConfig, seed: int = 1, our_agent: bool = True, agent_env: dict[str, Any] | None = None,
             switch_at: int | None = None, switch_dir: str | None = None) -> dict[str, Any]:
    """Run one complete deterministic game and return its round and score data."""
    if cfg.bag_kg <= 0 or cfg.rounds <= 0:
        raise ValueError("rounds and bag_kg must be positive")

    # Running `python -m sim.market_sim` puts the repository root on sys.path;
    # this also makes direct imports work when called from another directory.
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    import appraisal
    import strategy
    from memory import Memory

    root_rng = random.Random(seed)
    cfg = copy.deepcopy(cfg)
    if cfg.rules is None:
        cfg.rules = _default_rules()

    attr_restore, env_restore = _agent_env(strategy, agent_env) if our_agent else ({}, {})
    try:
        teams = []
        for _ in range(cfg.n_competitors):
            policy = _weighted_policy(cfg.policy_mix, root_rng)
            teams.append(_new_team(policy, cfg, root_rng, appraisal))
        our_policy = "herd" if not our_agent else "agent"
        ours = _new_team(our_policy, cfg, root_rng, appraisal, is_ours=True)
        all_teams = teams + [ours]

        # Buyer price ceilings vary by game, not by RFQ. Draw once per buyer.
        game_limits = {name: float(buyer["limit"]) * root_rng.uniform(0.98, 1.02) for name, buyer in cfg.buyers.items()}
        for team in all_teams:
            team["limits"] = game_limits.copy()

        round_defs = _make_rounds(cfg, all_teams, root_rng)
        total_bags = sum(lot["kg"] for lot in ours["lots"]) // cfg.bag_kg
        capacity_bags = math.ceil(cfg.capacity_factor * total_bags / cfg.rounds)
        capacity_kg = capacity_bags * cfg.bag_kg

        # Use the sampled lots, rather than the ready-made base set, for agent TV.
        agent_lots = [{"lot_id": l["lot_id"], "sample": copy.deepcopy(l["sample"])} for l in ours["lots"]]
        ours_tv = appraisal.estimate_lots(cfg.rules, agent_lots) if our_agent else {l["lot_id"]: l["est_tv"] for l in ours["lots"]}
        rules_full = {**cfg.rules, "timeline": {**cfg.rules.get("timeline", {}), "rounds": cfg.rounds, "practice_rounds": cfg.practice_rounds}}
        memory = Memory(None)
        last_results: dict[str, Any] = {}
        sim_rounds = []
        notes: list[list[str]] = []
        first_festival_list = _festival_rounds(cfg.calendar)
        first_festival = first_festival_list[0] if first_festival_list else None

        for rnd in round_defs:
            competitor_offers = []
            for team in teams:
                competitor_offers.extend(_competitor_offers(team, rnd, cfg, capacity_kg, first_festival))

            our_offers_internal = []
            round_notes: list[str] = []
            if our_agent:
                memory.record_results(last_results)
                state = _build_agent_state(rnd, ours, capacity_kg, cfg, last_results)
                agent_mod = strategy
                if switch_at and switch_dir and rnd["kind"] == "real" and rnd["number"] >= switch_at:
                    # hot-patch rehearsal: from this round on, decide with another build (same memory and tv)
                    import importlib.util
                    if "_fallback_mod" not in globals():
                        spec_ = importlib.util.spec_from_file_location("strategy_fallback", str(Path(switch_dir) / "strategy.py"))
                        mod_ = importlib.util.module_from_spec(spec_)
                        spec_.loader.exec_module(mod_)
                        globals()["_fallback_mod"] = mod_
                    agent_mod = globals()["_fallback_mod"]
                ctx = agent_mod.Context(rules_full, cfg.calendar, ours_tv, ours["rng"], memory, None, 300)
                decided, _source = agent_mod.decide(state, ctx)
                valid = _validated_agent_offers(decided, state, cfg.bag_kg)
                rfq_map = {r["rfq_id"]: r for r in rnd["rfqs"]}
                lot_map = {l["lot_id"]: l for l in ours["lots"]}
                for offer in valid:
                    internal = {
                        **offer, "team": ours, "lot": lot_map[offer["lot_id"]],
                        "rfq": rfq_map[offer["rfq_id"]], "filled_kg": 0, "status": None,
                        "est_tv": ours_tv.get(offer["lot_id"], 0.0),
                    }
                    our_offers_internal.append(internal)
                memory.record_sent(rnd["round_id"], valid, state, ours_tv)
                round_notes = list(ctx.notes)
            else:
                our_offers_internal = _competitor_offers(ours, rnd, cfg, capacity_kg, first_festival)

            all_offers = competitor_offers + our_offers_internal
            all_offers, market_summary = _clear_round(all_offers, rnd, cfg, root_rng)
            ours_rows = _round_ours(all_offers, ours, rnd)

            if rnd["kind"] == "real":
                for offer in all_offers:
                    if offer["team"] is ours and offer["filled_kg"] > 0:
                        ours["revenue"] += offer["price_per_kg"] * offer["filled_kg"]
                        ours["kg_sold"] += offer["filled_kg"]
                    elif offer["team"] is not ours and offer["filled_kg"] > 0:
                        team = offer["team"]
                        team["revenue"] += offer["price_per_kg"] * offer["filled_kg"]
                        team["kg_sold"] += offer["filled_kg"]
                for team in all_teams:
                    by_team_fills = [o for o in all_offers if o["team"] is team]
                    for lot in team["lots"]:
                        lot["remaining"] -= sum(o["filled_kg"] for o in by_team_fills if o["lot_id"] == lot["lot_id"])
            for team in teams:
                if team["policy"] == "adaptive":
                    _update_adaptive(team, all_offers)
                elif team["policy"] == "refined":
                    _update_refined(team, all_offers)

            sim_rounds.append({
                "round_id": rnd["round_id"],
                "kind": rnd["kind"],
                "number": rnd["number"],
                "market_summary": market_summary,
                "ours": ours_rows,
            })
            notes.append(round_notes)
            last_results = {
                "round_id": rnd["round_id"],
                "kind": rnd["kind"],
                "my_offers": _result_rows(all_offers, ours, rnd, cfg),
                "market_summary": market_summary,
            }

        true_value_total = ours["true_value_total"]
        salvage_value = sum(lot["remaining"] * lot["true_tv"] * cfg.salvage_ratio for lot in ours["lots"])
        our_result = {
            "revenue": round(ours["revenue"], 2),
            "salvage_value": round(salvage_value, 2),
            "kg_sold": int(ours["kg_sold"]),
            "kg_total": sum(lot["kg"] for lot in ours["lots"]),
            "true_value_total": round(true_value_total, 2),
            "pr": round((ours["revenue"] + salvage_value) / true_value_total, 6) if true_value_total else 0.0,
        }
        teams_pr = []
        for team in teams:
            salvage = sum(lot["remaining"] * lot["true_tv"] * cfg.salvage_ratio for lot in team["lots"])
            pr = (team["revenue"] + salvage) / team["true_value_total"] if team["true_value_total"] else 0.0
            teams_pr.append(round(pr, 6))
        return {
            "rounds": sim_rounds,
            "our": our_result,
            "teams_pr": teams_pr,
            "our_rank": 1 + sum(pr > our_result["pr"] for pr in teams_pr),
            "our_lots": [{"lot_id": l["lot_id"], "kg": l["kg"], "remaining": l["remaining"], "sample": l["sample"],
                          "true": l["true"], "true_tv": l["true_tv"]} for l in ours["lots"]],
            "notes": notes,
        }
    finally:
        if our_agent:
            _restore_agent_env(strategy, attr_restore, env_restore)


def _main() -> None:
    result = run_game(day18_config(), seed=1)
    for rnd in result["rounds"]:
        wanted = sum(r["wanted_kg"] for r in rnd["market_summary"])
        bought = sum(r["bought_kg"] for r in rnd["market_summary"])
        offers = sum(r["offers"] for r in rnd["market_summary"])
        ours_rows = rnd["ours"]
        cleared = sum(r["filled_kg"] for r in ours_rows)
        booked = rnd["kind"] == "real"
        sold = cleared if booked else 0
        revenue = sum(r["price_per_kg"] * r["filled_kg"] for r in ours_rows) if booked else 0.0
        result_text = f"our sold={sold}kg revenue={revenue:.2f} offers={len(ours_rows)}"
        if not booked:
            result_text += f" practice_clear={cleared}kg"
        if ours_rows:
            statuses: dict[str, int] = {}
            for row in ours_rows:
                statuses[row["status"]] = statuses.get(row["status"], 0) + 1
            result_text += " statuses=" + ",".join(f"{k}:{v}" for k, v in sorted(statuses.items()))
        print(f"{rnd['round_id']} wanted={wanted}kg bought={bought}kg offers={offers} | {result_text}")
    print(f"Game PR={result['our']['pr']:.4f} rank={result['our_rank']}/{len(result['teams_pr']) + 1} sold={result['our']['kg_sold']}kg")


if __name__ == "__main__":
    _main()

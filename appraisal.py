"""Estimate a lot's True Value (TV) from its Sample, using the formula the market publishes.

The formula and its numbers come from GET /v1/calendar -> "rules", so nothing is hard-coded here.
"""
import os


def grade(rules: dict, defect_pct: float) -> tuple[str, float]:
    for step in rules["defect_steps"]:
        if defect_pct <= step["max_defect_pct"]:
            return step["grade"], step["step"]
    last = rules["defect_steps"][-1]
    return last["grade"], last["step"]


def moisture_factor(rules: dict, m: float) -> float:
    mo = rules["moisture"]
    ref = mo["ref"]
    hard_limit = mo["hard_limit"]
    hard_factor = mo["hard_factor"]
    if m <= ref:
        return 1.0
    if m <= hard_limit:
        return (1 - m / 100) / (1 - ref / 100) - mo["penalty_per_pp"] * (m - ref)
    return hard_factor


def moisture_factor_smoothed(rules: dict, m: float) -> float:
    mo = rules["moisture"]
    ref = mo["ref"]
    hard_limit = mo["hard_limit"]
    hard_factor = mo["hard_factor"]
    if m <= ref:
        return 1.0
    if m <= hard_limit:
        return (1 - m / 100) / (1 - ref / 100) - mo["penalty_per_pp"] * (m - ref)
    # Borderline smoothing band (up to +0.40% noise past hard limit):
    # Convex decay reflects prior that real coffee lots are clustered under 15%
    tol = 0.40
    if m <= hard_limit + tol:
        limit_val = (1 - hard_limit / 100) / (1 - ref / 100) - mo["penalty_per_pp"] * (hard_limit - ref)
        t = (m - hard_limit) / tol
        w = t ** 1.4
        return limit_val * (1.0 - w) + hard_factor * w
    return hard_factor


def screen_factor(rules: dict, screen: int) -> float:
    factors = {int(k): v for k, v in rules["screen_factors"].items()}
    codes = sorted(factors)
    return factors[min(max(int(screen), codes[0]), codes[-1])]


def true_value(rules: dict, sample: dict) -> float:
    """TV = P0 × G(d) × M(m) × S(s), baht per kg."""
    d, m = sample["defect_pct"], sample["moisture_pct"]
    g = (1 - d / 100) * grade(rules, d)[1]
    return rules["p0"] * g * moisture_factor(rules, m) * screen_factor(rules, sample["screen"])


def estimate_value(rules: dict, sample: dict) -> float:
    """Estimate lot value hedging against sample noise across defect & moisture cliffs."""
    sigma_d = float(os.getenv("APPR_SIGMA_D", "0.45"))
    sigma_m = float(os.getenv("APPR_SIGMA_M", "0.40"))

    raw_weights = [0.054, 0.242, 0.399, 0.242, 0.054]
    total_w = sum(raw_weights)
    weights_1d = [w / total_w for w in raw_weights]
    offsets = [-2, -1, 0, 1, 2]

    s_d = sample["defect_pct"]
    s_m = sample["moisture_pct"]
    s = sample["screen"]

    d_scenarios = [(max(0.0, s_d + k * sigma_d), w) for k, w in zip(offsets, weights_1d)]
    m_scenarios = [(max(0.0, s_m + k * sigma_m), w) for k, w in zip(offsets, weights_1d)]

    num = 0.0
    den = 0.0
    for d, w_d in d_scenarios:
        for m, w_m in m_scenarios:
            w_i = w_d * w_m
            v_i = true_value(rules, {"defect_pct": d, "moisture_pct": m, "screen": s})
            num += w_i / v_i
            den += w_i / (v_i * v_i)

    return num / den if den != 0.0 else true_value(rules, sample)


def estimate_lots(rules: dict, lots: list[dict]) -> dict[str, float]:
    # Backtest on 25 sandbox games (scratch/orchestrator/appraisal-test/variants.md):
    # plain published formula 15.11/20 > weighted median 14.97 > old moisture smoothing 14.67 > hedge 12.61.
    # So use the plain formula; APPR_HEDGE=1 switches to the hedged estimator for experiments.
    fn = estimate_value if os.getenv("APPR_HEDGE") == "1" else true_value
    return {lot["lot_id"]: round(fn(rules, lot["sample"]), 2) for lot in lots}


def appraisal_items(rules: dict, lots: list[dict], tv: dict[str, float]) -> list[dict]:
    return [{"lot_id": lot["lot_id"], "grade": grade(rules, lot["sample"]["defect_pct"])[0],
             "est_value_per_kg": tv[lot["lot_id"]]} for lot in lots]

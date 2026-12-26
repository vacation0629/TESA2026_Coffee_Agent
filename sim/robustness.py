"""Paired robustness grid for day-20 market and agent settings.

Run with ``python -m sim.robustness [seeds]`` (defaults to 30 seeds).
"""

import argparse
import math
import os
import random
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Keep tuning-key loading identical to sim.experiments.py. These values must be
# present before the simulator or strategy module is imported.
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        if not key.strip().startswith(("MARKET", "TEAM", "LLM")):
            os.environ.setdefault(key.strip(), value.strip())

from sim.market_sim import day20_config, random_lot_set, run_game  # noqa: E402


MIXES = {
    "day18": None,
    "refined30": {"herd": 0.35, "adaptive": 0.15, "dumper": 0.10, "random": 0.10, "refined": 0.30},
    "refined60": {"herd": 0.15, "adaptive": 0.05, "dumper": 0.10, "random": 0.10, "refined": 0.60},
}
FESTIVALS = {
    "none": None,
    "mild": (1.2, 0.25),
    "strong": (1.4, 0.35),
}
SETUPS = {
    "default": {},
    "no_hold": {"FEST_ROBUST_SCREEN": "99"},
    "hold6": {"FEST_T_HIGH": "99", "FEST_T_LOW": "99", "FEST_HOLD_BAGS": "6"},
    "no_practice": {"PRACTICE_PROBES": "0"},
    "open105": {"FEST_OPEN": "1.05"},
}
BUYER_TYPES = ("COMMERCIAL", "INSTANT", "SPECIALTY")


def mean_sd(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0


def paired_delta(values: list[float], baseline: list[float]) -> tuple[float, float]:
    """Return mean paired difference and its paired t statistic."""
    differences = [value - base for value, base in zip(values, baseline)]
    if not differences:
        return 0.0, 0.0
    mean_diff = statistics.mean(differences)
    sd_diff = statistics.stdev(differences) if len(differences) > 1 else 0.0
    if sd_diff == 0:
        t_value = math.copysign(math.inf, mean_diff) if mean_diff else 0.0
    else:
        t_value = mean_diff / (sd_diff / math.sqrt(len(differences)))
    return mean_diff, t_value


def market_metrics(result: dict[str, Any]) -> dict[str, float]:
    real_rounds = [rnd for rnd in result.get("rounds", []) if rnd.get("kind") == "real"]
    round_fills = []
    spreads: dict[str, list[float]] = {buyer_type: [] for buyer_type in BUYER_TYPES}
    for rnd in real_rounds:
        summary = rnd.get("market_summary", [])
        wanted = sum(rfq.get("wanted_kg", 0) for rfq in summary)
        bought = sum(rfq.get("bought_kg", 0) for rfq in summary)
        round_fills.append(bought / wanted if wanted > 0 else 0.0)
        for rfq in summary:
            buyer_type = rfq.get("buyer_type")
            avg = rfq.get("price_avg")
            low, high = rfq.get("price_min"), rfq.get("price_max")
            if buyer_type in spreads and avg is not None and avg > 0 and low is not None and high is not None:
                spreads[buyer_type].append((high - low) / avg)
    values = {f"spread_{buyer_type}": statistics.mean(spreads[buyer_type]) if spreads[buyer_type] else 0.0
              for buyer_type in BUYER_TYPES}
    values["overall_fill"] = statistics.mean(round_fills) if round_fills else 0.0
    return values


def run_one(seed: int, cfg: Any, env: dict[str, str]) -> dict[str, Any]:
    result = run_game(cfg, seed=seed, our_agent=True, agent_env=env)
    own = result["our"]
    return {
        "seed": seed,
        "pr": own["pr"],
        "rank": result["our_rank"],
        "top3": result["our_rank"] <= 3,
        "unsold": own["kg_total"] - own["kg_sold"],
        "market": market_metrics(result),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    pr_mean, pr_sd = mean_sd([row["pr"] for row in rows])
    rank_mean, rank_sd = mean_sd([row["rank"] for row in rows])
    unsold_mean, unsold_sd = mean_sd([row["unsold"] for row in rows])
    return {
        "pr": pr_mean,
        "pr_sd": pr_sd,
        "rank": rank_mean,
        "rank_sd": rank_sd,
        "top3": statistics.mean([row["top3"] for row in rows]) if rows else 0.0,
        "unsold": unsold_mean,
        "unsold_sd": unsold_sd,
        "rows": rows,
    }


def _market_summary(rows: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    return {
        key: mean_sd([row["market"][key] for row in rows])
        for key in [*(f"spread_{buyer_type}" for buyer_type in BUYER_TYPES), "overall_fill"]
    }


def _fmt_mean_sd(mean: float, sd: float, digits: int = 4) -> str:
    return f"{mean:.{digits}f} ± {sd:.{digits}f}"


def _fmt_t(value: float) -> str:
    if math.isinf(value):
        return "+∞" if value > 0 else "−∞"
    return f"{value:+.2f}"


def build_report(data: dict[tuple[str, str, str], dict[str, dict[str, Any]]], seeds: int) -> str:
    lines = [
        f"# Simulator robustness report ({seeds} paired seeds)",
        "",
        "PR differences are setup minus default, paired by seed. Rank is out of 56 teams.",
        "",
    ]
    comparisons: dict[str, dict[str, int]] = {
        setup: {"worse": 0, "better": 0, "neither": 0}
        for setup in SETUPS if setup != "default"
    }

    lines += ["## Agent performance by market cell", ""]
    for key in sorted(data):
        mix, festival, lot_kind = key
        setups = data[key]
        default_pr = [row["pr"] for row in setups["default"]["rows"]]
        lines += [
            f"### {mix} · {festival} festival · {lot_kind} lots",
            "",
            "| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for setup in SETUPS:
            summary = setups[setup]
            if setup == "default":
                delta_text = "—"
            else:
                mean_diff, t_value = paired_delta([row["pr"] for row in summary["rows"]], default_pr)
                delta_text = f"{mean_diff:+.4f} (t = {_fmt_t(t_value)})"
                if t_value < -2:
                    comparisons[setup]["worse"] += 1
                elif t_value > 2:
                    comparisons[setup]["better"] += 1
                else:
                    comparisons[setup]["neither"] += 1
            lines.append(
                f"| {setup} | {_fmt_mean_sd(summary['pr'], summary['pr_sd'])} "
                f"| {_fmt_mean_sd(summary['rank'], summary['rank_sd'], 2)} "
                f"| {summary['top3']:.1%} "
                f"| {_fmt_mean_sd(summary['unsold'], summary['unsold_sd'], 0)} "
                f"| {delta_text} |"
            )
        lines.append("")

    lines += [
        "## Market under better-prepared teams",
        "",
        "Default agent setup, no festival, fixed day-20 lots. Market spread uses the validation definition: mean `(max − min) / avg` over priced RFQs; overall fill is the mean of per-round bought / wanted.",
        "",
        "| competitor mix | Commercial spread | Instant spread | Specialty spread | overall fill | our PR | our rank /56 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for mix in MIXES:
        setup = data[(mix, "none", "fixed")]["default"]
        market = _market_summary(setup["rows"])
        lines.append(
            f"| {mix} "
            f"| {_fmt_mean_sd(*market['spread_COMMERCIAL'])} "
            f"| {_fmt_mean_sd(*market['spread_INSTANT'])} "
            f"| {_fmt_mean_sd(*market['spread_SPECIALTY'])} "
            f"| {_fmt_mean_sd(*market['overall_fill'])} "
            f"| {_fmt_mean_sd(setup['pr'], setup['pr_sd'])} "
            f"| {_fmt_mean_sd(setup['rank'], setup['rank_sd'], 2)} |"
        )
    lines += [
        "",
        "## Paired setup comparison counts",
        "",
        "Counts cover all 18 mix × festival × lot-set cells. Worse/better means the paired t statistic is below −2 / above +2.",
        "",
        "| setup vs default | worse (t < −2) | better (t > 2) | neither |",
        "|---|---:|---:|---:|",
    ]
    for setup, counts in comparisons.items():
        lines.append(f"| {setup} | {counts['worse']} | {counts['better']} | {counts['neither']} |")
    lines.append("")
    return "\n".join(lines)


def run_robustness(seeds: int = 30) -> str:
    if seeds <= 0:
        raise ValueError("seeds must be positive")
    random_lots = {seed: random_lot_set(random.Random(seed)) for seed in range(1, seeds + 1)}
    data: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
    for mix_name, mix in MIXES.items():
        for festival_name, festival in FESTIVALS.items():
            for lot_kind in ("fixed", "random"):
                key = (mix_name, festival_name, lot_kind)
                setup_results: dict[str, dict[str, Any]] = {}
                setup_rows: dict[str, list[dict[str, Any]]] = {setup: [] for setup in SETUPS}
                for seed in range(1, seeds + 1):
                    lots = random_lots[seed] if lot_kind == "random" else None
                    if festival is None:
                        cfg = day20_config(lot_set=lots, policy_mix=mix, festival_weight=1.0, festival_share=0.0)
                        cfg.calendar = [{"rounds": "1-15", "label": "normal", "demand_weight": 1.0, "specialty_share": None}]
                    else:
                        weight, share = festival
                        cfg = day20_config(festival_weight=weight, festival_share=share, lot_set=lots, policy_mix=mix)
                    for setup_name, env in SETUPS.items():
                        row = run_one(seed, cfg, env)
                        setup_rows[setup_name].append(row)
                for setup_name, rows in setup_rows.items():
                    setup_results[setup_name] = summarize(rows)
                    if setup_name == "default":
                        setup_results[setup_name]["market"] = _market_summary(rows)
                    print(
                        f"[{mix_name}/{festival_name}/{lot_kind}/{setup_name}] complete: "
                        f"PR {setup_results[setup_name]['pr']:.4f} ± {setup_results[setup_name]['pr_sd']:.4f}, "
                        f"rank {setup_results[setup_name]['rank']:.2f}/56",
                        flush=True,
                    )
                data[key] = setup_results

    report = build_report(data, seeds)
    output = Path(__file__).resolve().parent / "robustness_report.md"
    output.write_text(report, encoding="utf-8")
    print(f"Wrote {output}")
    print(report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run paired simulator robustness grid")
    parser.add_argument("seeds", type=int, nargs="?", default=30, help="paired seeds to run (default: 30)")
    args = parser.parse_args()
    run_robustness(args.seeds)


if __name__ == "__main__":
    main()

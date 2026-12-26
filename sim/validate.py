"""sim/validate.py - Day-18 simulation validation report against day-18 targets."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sim.market_sim import day18_config, run_game  # type: ignore


def load_targets() -> Dict[str, Any]:
    """Load day-18 target statistics from targets_day18.json."""
    targets_file = Path(__file__).resolve().parent / "targets_day18.json"
    if targets_file.exists():
        with open(targets_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def mean_sd(values: List[float]) -> Tuple[float, float]:
    """Calculate mean and sample standard deviation (0.0 if len <= 1)."""
    if not values:
        return 0.0, 0.0
    m = statistics.mean(values)
    s = statistics.stdev(values) if len(values) > 1 else 0.0
    return m, s


def fmt_float(val: Optional[float], decimals: int = 3) -> str:
    """Format float with given decimals."""
    if val is None:
        return "N/A"
    return f"{val:.{decimals}f}"


def fmt_mean_sd(m: float, s: float, decimals: int = 3) -> str:
    """Format mean ± sd."""
    return f"{m:.{decimals}f} ± {s:.{decimals}f}"


def run_single_seed(seed: int, targets: Dict[str, Any]) -> Dict[str, Any]:
    """Run simulation for a single seed and compute metrics on REAL rounds only."""
    cfg = day18_config()
    res = run_game(cfg, seed=seed, our_agent=True)

    rounds = res.get("rounds", [])
    # Filter real rounds only
    real_rounds = [r for r in rounds if r.get("kind") == "real"]
    real_rounds.sort(key=lambda r: r.get("number", 0))

    # 1. Total wanted per round (mean over real rounds)
    wanted_per_round = [
        sum(rfq.get("wanted_kg", 0) for rfq in r.get("market_summary", []))
        for r in real_rounds
    ]
    seed_total_wanted = statistics.mean(wanted_per_round) if wanted_per_round else 0.0

    # 2. Wanted by type per round
    buyer_types = ["COMMERCIAL", "INSTANT", "SPECIALTY"]
    seed_wanted_by_type = {}
    for bt in buyer_types:
        w_per_rnd = [
            sum(
                rfq.get("wanted_kg", 0)
                for rfq in r.get("market_summary", [])
                if rfq.get("buyer_type") == bt
            )
            for r in real_rounds
        ]
        seed_wanted_by_type[bt] = statistics.mean(w_per_rnd) if w_per_rnd else 0.0

    # 3. Overall fill: sum(bought)/sum(wanted) per round, mean over rounds
    round_fills = []
    for r in real_rounds:
        b_sum = sum(rfq.get("bought_kg", 0) for rfq in r.get("market_summary", []))
        w_sum = sum(rfq.get("wanted_kg", 0) for rfq in r.get("market_summary", []))
        round_fills.append(b_sum / w_sum if w_sum > 0 else 0.0)
    seed_overall_fill = statistics.mean(round_fills) if round_fills else 0.0

    # 4. Fill by buyer (digit): per RFQ bought/wanted, mean over RFQs
    seed_fill_by_buyer = {}
    for d in ["1", "2", "3", "4", "5", "6"]:
        rfq_fills = []
        for r in real_rounds:
            for rfq in r.get("market_summary", []):
                buyer_str = str(rfq.get("buyer", ""))
                if buyer_str.startswith(d):
                    wanted = rfq.get("wanted_kg", 0)
                    bought = rfq.get("bought_kg", 0)
                    if wanted > 0:
                        rfq_fills.append(bought / wanted)
        seed_fill_by_buyer[d] = statistics.mean(rfq_fills) if rfq_fills else 0.0

    # 5. Offers per round total (mean over R1..R8)
    offers_per_round = [
        sum(rfq.get("offers", 0) for rfq in r.get("market_summary", []))
        for r in real_rounds
    ]
    seed_offers_mean = statistics.mean(offers_per_round) if offers_per_round else 0.0

    # 6. Late decline: offers R8 / offers R1
    if len(offers_per_round) >= 2 and offers_per_round[0] > 0:
        seed_late_decline = offers_per_round[-1] / offers_per_round[0]
    else:
        seed_late_decline = 0.0

    # 7. Price spread by type: (max - min) / avg over RFQs with a price, mean
    # 8. Tight RFQs: share of RFQs with spread < 0.02 (over RFQs with a price)
    seed_price_spread = {}
    seed_tight_rfqs = {}
    for bt in buyer_types:
        spreads = []
        tight_count = 0
        for r in real_rounds:
            for rfq in r.get("market_summary", []):
                if rfq.get("buyer_type") == bt:
                    p_avg = rfq.get("price_avg")
                    p_min = rfq.get("price_min")
                    p_max = rfq.get("price_max")
                    if (
                        p_avg is not None
                        and p_avg > 0
                        and p_min is not None
                        and p_max is not None
                    ):
                        spread = (p_max - p_min) / p_avg
                        spreads.append(spread)
                        if spread < 0.02:
                            tight_count += 1
        seed_price_spread[bt] = statistics.mean(spreads) if spreads else 0.0
        seed_tight_rfqs[bt] = (tight_count / len(spreads)) if spreads else 0.0

    # 9. Avg price path: per type mean price_avg per round, and divided by R1
    seed_price_path = {bt: [] for bt in buyer_types}
    for r in real_rounds:
        for bt in buyer_types:
            p_avgs = [
                rfq["price_avg"]
                for rfq in r.get("market_summary", [])
                if rfq.get("buyer_type") == bt
                and rfq.get("price_avg") is not None
                and rfq["price_avg"] > 0
            ]
            round_avg = statistics.mean(p_avgs) if p_avgs else None
            seed_price_path[bt].append(round_avg)

    seed_price_ratio = {bt: [] for bt in buyer_types}
    for bt in buyer_types:
        r1_price = (
            seed_price_path[bt][0] if len(seed_price_path[bt]) > 0 else None
        )
        for p in seed_price_path[bt]:
            if p is not None and r1_price is not None and r1_price > 0:
                seed_price_ratio[bt].append(p / r1_price)
            else:
                seed_price_ratio[bt].append(None)

    # 10. Our PR and rank
    our_data = res.get("our", {})
    our_pr = our_data.get("pr", 0.0)
    our_rank = res.get("our_rank", 0)

    return {
        "seed": seed,
        "total_wanted": seed_total_wanted,
        "wanted_by_type": seed_wanted_by_type,
        "overall_fill": seed_overall_fill,
        "fill_by_buyer": seed_fill_by_buyer,
        "offers_mean": seed_offers_mean,
        "late_decline": seed_late_decline,
        "price_spread": seed_price_spread,
        "tight_rfqs": seed_tight_rfqs,
        "price_path": seed_price_path,
        "price_ratio": seed_price_ratio,
        "our_pr": our_pr,
        "our_rank": our_rank,
    }


def run_validation(n_seeds: int = 20, output_path: Optional[Path] = None) -> str:
    """Run validation across n_seeds, build markdown report, write to file and return text."""
    targets = load_targets()

    # Collect per-seed metrics
    results: List[Dict[str, Any]] = []
    for s in range(1, n_seeds + 1):
        res = run_single_seed(s, targets)
        results.append(res)

    buyer_types = ["COMMERCIAL", "INSTANT", "SPECIALTY"]

    # --- Aggregate Metrics ---
    # 1. Total wanted
    tw_mean, tw_sd = mean_sd([r["total_wanted"] for r in results])
    tw_target = targets.get("total_wanted_per_round", [9480])[0]
    tw_pass = (tw_target * 0.98) <= tw_mean <= (tw_target * 1.02)
    tw_band = f"[{tw_target * 0.98:.1f}, {tw_target * 1.02:.1f}] (±2%)"

    # 2. Wanted by type
    w_type_targets = targets.get("wanted_per_round_by_type", {
        "COMMERCIAL": 4260,
        "INSTANT": 3780,
        "SPECIALTY": 1440,
    })
    w_type_rows = []
    for bt in buyer_types:
        m, s = mean_sd([r["wanted_by_type"][bt] for r in results])
        tgt = w_type_targets.get(bt, 0)
        passed = (tgt * 0.97) <= m <= (tgt * 1.03)
        band = f"[{tgt * 0.97:.1f}, {tgt * 1.03:.1f}] (±3%)"
        w_type_rows.append((f"wanted by type: {bt}", tgt, m, s, band, passed))

    # 3. Overall fill
    of_mean, of_sd = mean_sd([r["overall_fill"] for r in results])
    of_target = targets.get("fill_overall_mean", 0.855)
    of_pass = (of_target - 0.05) <= of_mean <= (of_target + 0.05)
    of_band = f"[{of_target - 0.05:.3f}, {of_target + 0.05:.3f}] (±0.05)"

    # 4. Fill by buyer (digit)
    buyer_targets = targets.get("fill_by_buyer_mean", {
        "1": 1.0,
        "2": 0.0,
        "3": 0.917,
        "4": 0.960,
        "5": 0.888,
        "6": 0.974,
    })
    buyer_fill_rows = []
    for d in ["1", "2", "3", "4", "5", "6"]:
        m, s = mean_sd([r["fill_by_buyer"][d] for r in results])
        tgt = buyer_targets.get(d, 0.0)
        if d == "1":
            passed = m >= 0.90
            band = "≥ 0.90"
        elif d == "2":
            passed = m <= 0.10
            band = "≤ 0.10"
        else:
            passed = abs(m - tgt) <= 0.10
            band = f"[{tgt - 0.10:.3f}, {tgt + 0.10:.3f}] (±0.10)"
        buyer_fill_rows.append((f"fill by buyer: {d}", tgt, m, s, band, passed))

    # 5. Offers per round total
    off_mean, off_sd = mean_sd([r["offers_mean"] for r in results])
    tgt_offers_list = targets.get("offers_per_round_total", [177, 183, 175, 177, 181, 171, 146, 122])
    off_target = statistics.mean(tgt_offers_list) if tgt_offers_list else 166.5
    off_pass = (off_target * 0.75) <= off_mean <= (off_target * 1.25)
    off_band = f"[{off_target * 0.75:.1f}, {off_target * 1.25:.1f}] (±25%)"

    # 6. Late decline (R8/R1)
    ld_mean, ld_sd = mean_sd([r["late_decline"] for r in results])
    ld_target = 0.69
    ld_pass = 0.50 <= ld_mean <= 0.85
    ld_band = "[0.50, 0.85]"

    # 7. Price spread by type
    spread_targets = targets.get("price_spread_mean_by_type", {
        "COMMERCIAL": 0.216,
        "INSTANT": 0.288,
        "SPECIALTY": 0.037,
    })
    spread_rows = []
    for bt in buyer_types:
        m, s = mean_sd([r["price_spread"][bt] for r in results])
        tgt = spread_targets.get(bt, 0.0)
        if bt == "COMMERCIAL":
            passed = 0.14 <= m <= 0.30
            band = "[0.14, 0.30]"
        elif bt == "INSTANT":
            passed = 0.20 <= m <= 0.38
            band = "[0.20, 0.38]"
        else:  # SPECIALTY
            passed = m <= 0.08
            band = "≤ 0.08"
        spread_rows.append((f"price spread: {bt}", tgt, m, s, band, passed))

    # 8. Tight RFQs
    tight_targets = targets.get("share_tight_rfqs_by_type", {
        "COMMERCIAL": 0.0,
        "INSTANT": 0.0,
        "SPECIALTY": 0.5,
    })
    tight_rows = []
    for bt in ["SPECIALTY", "COMMERCIAL", "INSTANT"]:
        m, s = mean_sd([r["tight_rfqs"][bt] for r in results])
        tgt = tight_targets.get(bt, 0.0)
        if bt == "SPECIALTY":
            passed = m >= 0.25
            band = "≥ 0.25"
        elif bt == "COMMERCIAL":
            passed = m <= 0.10
            band = "≤ 0.10"
        else:
            passed = m <= 0.10
            band = "≤ 0.10"
        tight_rows.append((f"tight RFQs: {bt}", tgt, m, s, band, passed))

    # Compile all summary rows
    # format: (name, target, mean, sd, band, passed)
    summary_entries = [
        ("total wanted per round", tw_target, tw_mean, tw_sd, tw_band, tw_pass),
        *w_type_rows,
        ("overall fill", of_target, of_mean, of_sd, of_band, of_pass),
        *buyer_fill_rows,
        ("offers per round total", off_target, off_mean, off_sd, off_band, off_pass),
        ("late decline", ld_target, ld_mean, ld_sd, ld_band, ld_pass),
        *spread_rows,
        *tight_rows,
    ]

    total_checks = len(summary_entries)
    passed_checks = sum(1 for e in summary_entries if e[5])

    # --- Build Markdown Report ---
    lines = []
    lines.append("# Day-18 Validation Report")
    lines.append("")
    lines.append(f"Simulation across **{n_seeds} seeds** (seeds 1 to {n_seeds}).")
    lines.append("")
    lines.append("## Summary Table")
    lines.append("")
    lines.append("| metric | target | sim mean ± sd | band | PASS/FAIL |")
    lines.append("|---|---|---|---|---|")

    for name, tgt, m, s, band, passed in summary_entries:
        status = "PASS" if passed else "**FAIL**"
        tgt_str = f"{tgt:.3f}" if isinstance(tgt, float) else f"{tgt}"
        sim_str = fmt_mean_sd(m, s, 3)
        lines.append(f"| {name} | {tgt_str} | {sim_str} | {band} | {status} |")

    lines.append("")
    lines.append(f"**Overall**: {passed_checks} / {total_checks} metrics PASSED.")
    lines.append("")

    # --- Price Path Table ---
    lines.append("## Average Price Path (Divided by R1)")
    lines.append("")
    lines.append("| buyer_type | round | target price | target / R1 | sim price (mean ± sd) | sim / R1 (mean ± sd) |")
    lines.append("|---|---|---|---|---|---|")

    tgt_price_path = targets.get("avg_price_by_type_per_round", {})
    n_rounds = len(results[0]["price_path"]["COMMERCIAL"]) if results else 8

    for bt in buyer_types:
        tgt_series = tgt_price_path.get(bt, [])
        tgt_r1 = tgt_series[0] if tgt_series else None

        for rnd_idx in range(n_rounds):
            round_label = f"R{rnd_idx + 1}"
            tgt_p = tgt_series[rnd_idx] if rnd_idx < len(tgt_series) else None
            tgt_p_str = fmt_float(tgt_p, 2)
            if tgt_p is not None and tgt_r1 is not None and tgt_r1 > 0:
                tgt_ratio_str = fmt_float(tgt_p / tgt_r1, 3)
            else:
                tgt_ratio_str = "N/A"

            # Sim price for round rnd_idx across seeds
            sim_p_vals = [
                r["price_path"][bt][rnd_idx]
                for r in results
                if rnd_idx < len(r["price_path"][bt]) and r["price_path"][bt][rnd_idx] is not None
            ]
            sim_p_m, sim_p_sd = mean_sd(sim_p_vals)
            sim_p_str = fmt_mean_sd(sim_p_m, sim_p_sd, 2) if sim_p_vals else "N/A"

            # Sim ratio for round rnd_idx across seeds
            sim_r_vals = [
                r["price_ratio"][bt][rnd_idx]
                for r in results
                if rnd_idx < len(r["price_ratio"][bt]) and r["price_ratio"][bt][rnd_idx] is not None
            ]
            sim_r_m, sim_r_sd = mean_sd(sim_r_vals)
            sim_r_str = fmt_mean_sd(sim_r_m, sim_r_sd, 3) if sim_r_vals else "N/A"

            lines.append(
                f"| {bt} | {round_label} | {tgt_p_str} | {tgt_ratio_str} | {sim_p_str} | {sim_r_str} |"
            )

    lines.append("")

    # --- Our Agent PR and Rank ---
    lines.append("## Our Agent Performance (Report Only)")
    lines.append("")
    our_prs = [r["our_pr"] for r in results]
    our_ranks = [r["our_rank"] for r in results]

    pr_m, pr_sd = mean_sd(our_prs)
    rk_m, rk_sd = mean_sd(our_ranks)

    lines.append("| Metric | Sim Mean ± SD | Min | Max |")
    lines.append("|---|---|---|---|")
    lines.append(f"| PR | {fmt_mean_sd(pr_m, pr_sd, 4)} | {min(our_prs):.4f} | {max(our_prs):.4f} |")
    lines.append(f"| Rank | {fmt_mean_sd(rk_m, rk_sd, 2)} | {min(our_ranks)} | {max(our_ranks)} |")
    lines.append("")

    report_markdown = "\n".join(lines)

    # Write report to file
    if output_path is None:
        output_path = Path(__file__).resolve().parent / "validation_report.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report_markdown)

    return report_markdown


def main() -> None:
    parser = argparse.ArgumentParser(description="Day-18 simulation validation report")
    parser.add_argument(
        "--seeds",
        type=int,
        default=20,
        help="Number of simulation seeds to evaluate (default: 20)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output report markdown path (default: sim/validation_report.md)",
    )
    args = parser.parse_args()

    out_p = Path(args.output).resolve() if args.output else None
    report = run_validation(n_seeds=args.seeds, output_path=out_p)
    print(report)
    sys.exit(0)


if __name__ == "__main__":
    main()

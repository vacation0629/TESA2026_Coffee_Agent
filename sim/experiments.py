"""Day-20 experiments on the calibrated simulator. Runs OUR agent with match-day .env tuning (no keys/URLs read).

    .venv/Scripts/python -m sim.experiments [seeds]
"""
import os, statistics as st, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():      # tuning knobs only
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        if not k.strip().startswith(("MARKET", "TEAM", "LLM")):
            os.environ.setdefault(k.strip(), v.strip())
from sim.market_sim import day18_config, day20_config, run_game   # noqa: E402

SEEDS = int(sys.argv[1]) if len(sys.argv) > 1 else 24


def batch(cfg, env=None, label=""):
    pr, rank, unsold, fest_kg = [], [], [], []
    for s in range(1, SEEDS + 1):
        r = run_game(cfg, seed=s, our_agent=True, agent_env=env)
        pr.append(r["our"]["pr"]); rank.append(r["our_rank"])
        unsold.append(r["our"]["kg_total"] - r["our"]["kg_sold"])
        fest_kg.append(sum(o["filled_kg"] for x in r["rounds"] if x["kind"] == "real" and 6 <= x["number"] <= 8
                           for o in x["ours"] if o["buyer_type"] == "SPECIALTY"))
    return {"label": label, "pr": st.mean(pr), "pr_sd": st.stdev(pr), "rank": st.mean(rank), "top3": sum(r <= 3 for r in rank) / len(rank),
            "unsold": st.mean(unsold), "fest_spec_kg": st.mean(fest_kg), "_pr": pr}


def row(b):
    return (f"| {b['label']} | {b['pr']:.4f} ± {b['pr_sd']:.4f} | {b['rank']:.1f} | {b['top3']:.0%} | {b['unsold']:.0f} | {b['fest_spec_kg']:.0f} |")


def paired(a, b):
    d = [x - y for x, y in zip(a["_pr"], b["_pr"])]
    m, s = st.mean(d), st.stdev(d)
    return f"{m:+.4f} (t = {m / (s / len(d) ** 0.5) if s else 0:.1f})"


if __name__ == "__main__":
    out = [f"# Day-20 simulator experiments ({SEEDS} seeds each, paired: same seeds = same markets)\n",
           "| setup | our PR | avg rank /56 | top-3 | kg unsold | Specialty kg sold R6-8 |", "|---|---|---|---|---|---|"]
    base = None
    results = []
    for fw, fs, hs, title in [(1.4, 0.35, 0.0, "festival w1.4 share0.35, no hoarders"),
                              (1.4, 0.35, 0.25, "festival w1.4 share0.35, 25% hoarders"),
                              (1.2, 0.25, 0.10, "mild festival w1.2 share0.25, 10% hoarders")]:
        out.append(f"| **{title}** | | | | | |")
        cfg = day20_config(festival_weight=fw, festival_share=fs, hoarder_share=hs)
        rows = [batch(cfg, {"FEST_HOLD_BAGS": "10"}, "agent (adaptive hold, default)"),
                batch(cfg, {"FEST_T_HIGH": "99", "FEST_T_LOW": "99", "FEST_HOLD_BAGS": "6"}, "agent, always hold 6"),
                batch(cfg, {"FEST_T_HIGH": "0", "FEST_T_LOW": "0", "FEST_HOLD_BAGS": "15"}, "agent, always hold 15"),
                batch(cfg, {"FEST_ROBUST_SCREEN": "99"}, "agent, no festival hold"),
                batch(cfg, {"FEST_OPEN": "1.05"}, "agent, festival open 1.05"),
                batch(cfg, {"PRACTICE_PROBES": "0"}, "agent, no practice probes")]
        for b in rows:
            out.append(row(b))
        for b in rows[1:]:
            out.append(f"|  ↳ vs default: {b['label']} | Δ PR {paired(b, rows[0])} | | | | |")
        results.append((title, rows))
    out.append("\n| **day-18 replica (no festival)** | | | | | |")
    d18 = batch(day18_config(), None, "agent on day-18 market")
    out.append(row(d18))
    text = "\n".join(out)
    print(text)
    (ROOT / "sim" / "experiments_report.md").write_text(text, encoding="utf-8")

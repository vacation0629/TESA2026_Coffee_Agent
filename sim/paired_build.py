"""Paired build comparison: run the CURRENT agent code on fixed seeds and save per-seed results.

    python -m sim.paired_build save <label> [seeds]     # e.g. before / after a code change
    python -m sim.paired_build compare <labelA> <labelB>

Same seeds + deterministic simulator = the two builds face exactly the same markets.
"""
import json
import os
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():      # tuning knobs only, never keys/URLs
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        if not k.strip().startswith(("MARKET", "TEAM", "LLM")):
            os.environ.setdefault(k.strip(), v.strip())
import sim.market_sim as M  # noqa: E402

OUT = ROOT / "sim" / "paired"
MIXES = {"day18": None,
         "refined30": {"herd": .35, "adaptive": .15, "dumper": .10, "random": .10, "refined": .30}}
FESTS = {"none": (1.0, None), "mild": (1.2, 0.25), "strong": (1.4, 0.35)}


def cfg_for(mix, fest, lots, seed):
    w, share = FESTS[fest]
    lot_set = M.random_lot_set(random.Random(seed)) if lots == "random" else None
    cfg = M.day20_config(festival_weight=w, festival_share=share if share else 0.0, lot_set=lot_set, policy_mix=MIXES[mix])
    if fest == "none":
        for e in cfg.calendar:
            e["demand_weight"] = 1.0 if e["rounds"] in ("6-8",) else e["demand_weight"]
            e["specialty_share"] = None
    return cfg


def save(label, seeds):
    res = {}
    for mix in MIXES:
        for fest in FESTS:
            for lots in ("fixed", "random"):
                cell = f"{mix}|{fest}|{lots}"
                res[cell] = []
                for s in range(1, seeds + 1):
                    r = M.run_game(cfg_for(mix, fest, lots, s), seed=s)
                    spec_fail = sum(1 for x in r["rounds"] for o in x["ours"] if o["status"] == "SPEC_MISMATCH" and x["kind"] == "real")
                    res[cell].append({"pr": r["our"]["pr"], "rank": r["our_rank"], "unsold": r["our"]["kg_total"] - r["our"]["kg_sold"], "spec_fail": spec_fail})
                print(cell, round(st.mean(x["pr"] for x in res[cell]), 4), flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{label}.json").write_text(json.dumps(res), encoding="utf-8")


def compare(a, b):
    A = json.loads((OUT / f"{a}.json").read_text(encoding="utf-8"))
    B = json.loads((OUT / f"{b}.json").read_text(encoding="utf-8"))
    print(f"| cell | PR {a} | PR {b} | Δ PR (paired t) | rank {a} → {b} | real-round spec failures {a} → {b} |")
    print("|---|---|---|---|---|---|")
    worse = better = 0
    for cell in A:
        pa, pb = [x["pr"] for x in A[cell]], [x["pr"] for x in B[cell]]
        d = [y - x for x, y in zip(pa, pb)]
        sd = st.stdev(d) if len(d) > 1 else 0
        t = st.mean(d) / (sd / len(d) ** 0.5) if sd else 0.0
        worse += t < -2
        better += t > 2
        sa = sum(x["spec_fail"] for x in A[cell]); sb = sum(x["spec_fail"] for x in B[cell])
        print(f"| {cell} | {st.mean(pa):.4f} | {st.mean(pb):.4f} | {st.mean(d):+.4f} (t = {t:+.1f}) | "
              f"{st.mean(x['rank'] for x in A[cell]):.1f} → {st.mean(x['rank'] for x in B[cell]):.1f} | {sa} → {sb} |")
    print(f"\ncells where {b} is significantly worse: {worse}; better: {better}; of {len(A)}")


if __name__ == "__main__":
    if sys.argv[1] == "save":
        save(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 30)
    else:
        compare(sys.argv[2], sys.argv[3])

"""Regime tuning: which fixed setting should change after we OBSERVE the market in R1-R3?

Observable on match day (from our own log): early sell-through = kg ACCEPTED / kg offered in R1-R3.
For every game we run the default and a grid of fixed settings on the same seed (paired), then group games by the
DEFAULT run's early sell-through and report, per group, the best setting and its paired gain over the default.

    python -m sim.regime_tuning [seeds_per_mix]
"""
import itertools
import json
import os
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        if not k.strip().startswith(("MARKET", "TEAM", "LLM")):
            os.environ.setdefault(k.strip(), v.strip())
import sim.market_sim as M  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
MIXES = {"day18": None,
         "refined30": {"herd": .35, "adaptive": .15, "dumper": .10, "random": .10, "refined": .30},
         "refined60": {"herd": .15, "adaptive": .05, "dumper": .10, "random": .10, "refined": .60}}
GRID = {"FILL_EST": ["0.5", "0.7", "0.9"], "SELL_PACE": ["1.4", "1.75", "2.2"], "STEP_UP": ["0.01", "0.015", "0.025"]}
DEFAULT = {"FILL_EST": "0.7", "SELL_PACE": "1.75", "STEP_UP": "0.015"}


def early_sell_through(r):
    off = acc = 0
    for x in r["rounds"]:
        if x["kind"] == "real" and x["number"] <= 3:
            for o in x["ours"]:
                off += o["kg"]
                acc += o["filled_kg"]
    return acc / off if off else 0.0


rows = []   # one per (mix, seed): early sell-through of default + PR per combo
combos = [dict(zip(GRID, vals)) for vals in itertools.product(*GRID.values())]
for mix_name, mix in MIXES.items():
    for s in range(1, N + 1):
        seed = 700 + s
        def cfg():
            return M.day20_config(1.4, 0.35, lot_set=M.random_lot_set(random.Random(seed)), policy_mix=mix)
        base = M.run_game(cfg(), seed=seed, agent_env=DEFAULT)
        row = {"mix": mix_name, "seed": seed, "est": early_sell_through(base), "pr": {}}
        for c in combos:
            key = ",".join(f"{k}={v}" for k, v in c.items())
            row["pr"][key] = base["our"]["pr"] if c == DEFAULT else M.run_game(cfg(), seed=seed, agent_env=c)["our"]["pr"]
        rows.append(row)
    print(f"{mix_name}: done ({N} seeds x {len(combos)} settings)", flush=True)

(ROOT / "sim" / "paired" / "regime_rows.json").write_text(json.dumps(rows), encoding="utf-8")
dkey = ",".join(f"{k}={v}" for k, v in DEFAULT.items())
ests = sorted(r["est"] for r in rows)
cuts = [ests[len(ests) // 3], ests[2 * len(ests) // 3]]
groups = {"LOW sell-through": [r for r in rows if r["est"] < cuts[0]],
          "MID sell-through": [r for r in rows if cuts[0] <= r["est"] < cuts[1]],
          "HIGH sell-through": [r for r in rows if r["est"] >= cuts[1]]}
print(f"\nearly sell-through (R1-R3, default settings) cut points: {cuts[0]:.0%} / {cuts[1]:.0%}")
print("| observed at R3 | games | mix share (day18/ref30/ref60) | best setting | Δ PR vs default (paired t) | default PR |")
print("|---|---|---|---|---|---|")
for gname, g in groups.items():
    best, bestd, bestt = dkey, 0.0, 0.0
    for key in g[0]["pr"]:
        d = [r["pr"][key] - r["pr"][dkey] for r in g]
        sd = st.stdev(d) if len(d) > 1 else 0
        t = st.mean(d) / (sd / len(d) ** 0.5) if sd else 0.0
        if st.mean(d) > bestd:
            best, bestd, bestt = key, st.mean(d), t
    share = "/".join(str(sum(r["mix"] == m for r in g)) for m in MIXES)
    rng = f"{min(r['est'] for r in g):.0%}–{max(r['est'] for r in g):.0%}"
    print(f"| {gname} ({rng}) | {len(g)} | {share} | {best} | {bestd:+.4f} (t {bestt:+.1f}) | {st.mean(r['pr'][dkey] for r in g):.4f} |")

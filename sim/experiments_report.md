# Day-20 simulator experiments (24 seeds each, paired: same seeds = same markets)

| setup | our PR | avg rank /56 | top-3 | kg unsold | Specialty kg sold R6-8 |
|---|---|---|---|---|---|
| **festival w1.4 share0.35, no hoarders** | | | | | |
| agent (adaptive hold, default) | 0.9759 ± 0.0101 | 5.5 | 42% | 12 | 220 |
| agent, always hold 6 | 0.9729 ± 0.0098 | 6.4 | 42% | 2 | 260 |
| agent, always hold 15 | 0.9759 ± 0.0101 | 5.5 | 42% | 12 | 220 |
| agent, no festival hold | 0.9730 ± 0.0121 | 7.1 | 38% | 8 | 165 |
| agent, festival open 1.05 | 0.9748 ± 0.0090 | 5.8 | 38% | 5 | 222 |
| agent, no practice probes | 0.9718 ± 0.0111 | 7.4 | 33% | 2 | 258 |
|  ↳ vs default: agent, always hold 6 | Δ PR -0.0030 (t = -2.1) | | | | |
|  ↳ vs default: agent, always hold 15 | Δ PR +0.0000 (t = 0.0) | | | | |
|  ↳ vs default: agent, no festival hold | Δ PR -0.0029 (t = -2.4) | | | | |
|  ↳ vs default: agent, festival open 1.05 | Δ PR -0.0011 (t = -1.5) | | | | |
|  ↳ vs default: agent, no practice probes | Δ PR -0.0041 (t = -1.7) | | | | |
| **festival w1.4 share0.35, 25% hoarders** | | | | | |
| agent (adaptive hold, default) | 0.9733 ± 0.0113 | 6.8 | 38% | 0 | 218 |
| agent, always hold 6 | 0.9713 ± 0.0101 | 8.2 | 25% | 5 | 228 |
| agent, always hold 15 | 0.9733 ± 0.0113 | 6.8 | 38% | 0 | 218 |
| agent, no festival hold | 0.9718 ± 0.0093 | 7.6 | 29% | 5 | 130 |
| agent, festival open 1.05 | 0.9722 ± 0.0093 | 7.1 | 33% | 0 | 225 |
| agent, no practice probes | 0.9719 ± 0.0080 | 7.4 | 12% | 2 | 258 |
|  ↳ vs default: agent, always hold 6 | Δ PR -0.0020 (t = -0.9) | | | | |
|  ↳ vs default: agent, always hold 15 | Δ PR +0.0000 (t = 0.0) | | | | |
|  ↳ vs default: agent, no festival hold | Δ PR -0.0014 (t = -0.8) | | | | |
|  ↳ vs default: agent, festival open 1.05 | Δ PR -0.0010 (t = -1.5) | | | | |
|  ↳ vs default: agent, no practice probes | Δ PR -0.0014 (t = -0.6) | | | | |
| **mild festival w1.2 share0.25, 10% hoarders** | | | | | |
| agent (adaptive hold, default) | 0.9761 ± 0.0098 | 6.3 | 38% | 0 | 205 |
| agent, always hold 6 | 0.9702 ± 0.0103 | 9.8 | 12% | 0 | 205 |
| agent, always hold 15 | 0.9761 ± 0.0098 | 6.3 | 38% | 0 | 205 |
| agent, no festival hold | 0.9715 ± 0.0100 | 8.5 | 21% | 0 | 110 |
| agent, festival open 1.05 | 0.9753 ± 0.0089 | 6.7 | 25% | 0 | 212 |
| agent, no practice probes | 0.9696 ± 0.0094 | 9.7 | 12% | 0 | 232 |
|  ↳ vs default: agent, always hold 6 | Δ PR -0.0059 (t = -2.9) | | | | |
|  ↳ vs default: agent, always hold 15 | Δ PR +0.0000 (t = 0.0) | | | | |
|  ↳ vs default: agent, no festival hold | Δ PR -0.0046 (t = -2.2) | | | | |
|  ↳ vs default: agent, festival open 1.05 | Δ PR -0.0008 (t = -0.7) | | | | |
|  ↳ vs default: agent, no practice probes | Δ PR -0.0065 (t = -3.1) | | | | |

| **day-18 replica (no festival)** | | | | | |
| agent on day-18 market | 0.9464 ± 0.0206 | 18.1 | 12% | 55 | 2 |
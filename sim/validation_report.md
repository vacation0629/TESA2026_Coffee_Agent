# Day-18 Validation Report

Simulation across **10 seeds** (seeds 1 to 10).

## Summary Table

| metric | target | sim mean ± sd | band | PASS/FAIL |
|---|---|---|---|---|
| total wanted per round | 9480 | 9465.000 ± 20.310 | [9290.4, 9669.6] (±2%) | PASS |
| wanted by type: COMMERCIAL | 4260 | 4251.750 ± 12.475 | [4132.2, 4387.8] (±3%) | PASS |
| wanted by type: INSTANT | 3780 | 3774.750 ± 12.273 | [3666.6, 3893.4] (±3%) | PASS |
| wanted by type: SPECIALTY | 1440 | 1438.500 ± 3.162 | [1396.8, 1483.2] (±3%) | PASS |
| overall fill | 0.855 | 0.856 ± 0.019 | [0.805, 0.905] (±0.05) | PASS |
| fill by buyer: 1 | 1.000 | 0.997 ± 0.005 | ≥ 0.90 | PASS |
| fill by buyer: 2 | 0.000 | 0.000 ± 0.000 | ≤ 0.10 | PASS |
| fill by buyer: 3 | 0.917 | 0.963 ± 0.017 | [0.817, 1.017] (±0.10) | PASS |
| fill by buyer: 4 | 0.960 | 0.975 ± 0.014 | [0.860, 1.060] (±0.10) | PASS |
| fill by buyer: 5 | 0.888 | 0.865 ± 0.025 | [0.788, 0.988] (±0.10) | PASS |
| fill by buyer: 6 | 0.974 | 0.913 ± 0.070 | [0.874, 1.074] (±0.10) | PASS |
| offers per round total | 166.500 | 169.975 ± 2.161 | [124.9, 208.1] (±25%) | PASS |
| late decline | 0.690 | 0.728 ± 0.036 | [0.50, 0.85] | PASS |
| price spread: COMMERCIAL | 0.216 | 0.189 ± 0.009 | [0.14, 0.30] | PASS |
| price spread: INSTANT | 0.288 | 0.256 ± 0.016 | [0.20, 0.38] | PASS |
| price spread: SPECIALTY | 0.037 | 0.039 ± 0.007 | ≤ 0.08 | PASS |
| tight RFQs: SPECIALTY | 0.500 | 0.306 ± 0.136 | ≥ 0.25 | PASS |
| tight RFQs: COMMERCIAL | 0.000 | 0.000 ± 0.000 | ≤ 0.10 | PASS |
| tight RFQs: INSTANT | 0.000 | 0.006 ± 0.013 | ≤ 0.10 | PASS |

**Overall**: 19 / 19 metrics PASSED.

## Average Price Path (Divided by R1)

| buyer_type | round | target price | target / R1 | sim price (mean ± sd) | sim / R1 (mean ± sd) |
|---|---|---|---|---|---|
| COMMERCIAL | R1 | 118.17 | 1.000 | 117.45 ± 0.99 | 1.000 ± 0.000 |
| COMMERCIAL | R2 | 117.92 | 0.998 | 115.48 ± 0.56 | 0.983 ± 0.007 |
| COMMERCIAL | R3 | 117.80 | 0.997 | 115.37 ± 0.87 | 0.982 ± 0.009 |
| COMMERCIAL | R4 | 120.88 | 1.023 | 115.44 ± 0.73 | 0.983 ± 0.010 |
| COMMERCIAL | R5 | 120.17 | 1.017 | 114.49 ± 0.89 | 0.975 ± 0.010 |
| COMMERCIAL | R6 | 119.25 | 1.009 | 116.42 ± 1.61 | 0.991 ± 0.018 |
| COMMERCIAL | R7 | 115.20 | 0.975 | 118.24 ± 1.48 | 1.007 ± 0.019 |
| COMMERCIAL | R8 | 114.03 | 0.965 | 119.08 ± 1.84 | 1.014 ± 0.020 |
| INSTANT | R1 | 102.84 | 1.000 | 115.30 ± 0.79 | 1.000 ± 0.000 |
| INSTANT | R2 | 106.48 | 1.035 | 101.80 ± 1.75 | 0.883 ± 0.018 |
| INSTANT | R3 | 107.53 | 1.046 | 103.20 ± 1.44 | 0.895 ± 0.011 |
| INSTANT | R4 | 107.19 | 1.042 | 109.68 ± 1.39 | 0.951 ± 0.012 |
| INSTANT | R5 | 110.72 | 1.077 | 112.76 ± 0.93 | 0.978 ± 0.006 |
| INSTANT | R6 | 104.28 | 1.014 | 111.99 ± 1.27 | 0.971 ± 0.014 |
| INSTANT | R7 | 103.95 | 1.011 | 111.24 ± 1.65 | 0.965 ± 0.018 |
| INSTANT | R8 | 98.91 | 0.962 | 110.75 ± 2.48 | 0.961 ± 0.022 |
| SPECIALTY | R1 | 127.50 | 1.000 | 124.65 ± 1.22 | 1.000 ± 0.000 |
| SPECIALTY | R2 | 125.02 | 0.981 | 124.72 ± 0.40 | 1.001 ± 0.010 |
| SPECIALTY | R3 | 122.75 | 0.963 | 124.65 ± 0.47 | 1.000 ± 0.008 |
| SPECIALTY | R4 | 122.40 | 0.960 | 123.57 ± 1.09 | 0.991 ± 0.016 |
| SPECIALTY | R5 | 124.21 | 0.974 | 123.74 ± 0.98 | 0.993 ± 0.013 |
| SPECIALTY | R6 | 122.41 | 0.960 | 123.39 ± 1.51 | 0.990 ± 0.015 |
| SPECIALTY | R7 | 118.42 | 0.929 | 121.94 ± 1.74 | 0.978 ± 0.014 |
| SPECIALTY | R8 | 115.53 | 0.906 | 122.02 ± 2.90 | 0.979 ± 0.027 |

## Our Agent Performance (Report Only)

| Metric | Sim Mean ± SD | Min | Max |
|---|---|---|---|
| PR | 0.9512 ± 0.0304 | 0.8758 | 0.9787 |
| Rank | 14.40 ± 16.19 | 2 | 53 |

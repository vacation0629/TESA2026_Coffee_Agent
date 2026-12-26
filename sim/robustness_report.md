# Simulator robustness report (30 paired seeds)

PR differences are setup minus default, paired by seed. Rank is out of 56 teams.

## Agent performance by market cell

### day18 · mild festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9704 ± 0.0113 | 10.13 ± 6.43 | 16.7% | 0 ± 0 | — |
| no_hold | 0.9713 ± 0.0117 | 9.40 ± 6.75 | 30.0% | 0 ± 0 | +0.0009 (t = +0.61) |
| hold6 | 0.9704 ± 0.0126 | 10.03 ± 6.99 | 26.7% | 0 ± 0 | +0.0001 (t = +0.03) |
| no_practice | 0.9699 ± 0.0109 | 9.30 ± 5.68 | 13.3% | 0 ± 0 | -0.0005 (t = -0.20) |
| open105 | 0.9708 ± 0.0108 | 9.50 ± 6.20 | 23.3% | 0 ± 0 | +0.0004 (t = +0.42) |

### day18 · mild festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9467 ± 0.0269 | 7.27 ± 6.60 | 30.0% | 220 ± 305 | — |
| no_hold | 0.9461 ± 0.0266 | 7.80 ± 6.73 | 26.7% | 220 ± 305 | -0.0005 (t = -0.47) |
| hold6 | 0.9458 ± 0.0265 | 8.17 ± 7.02 | 30.0% | 222 ± 304 | -0.0009 (t = -0.71) |
| no_practice | 0.9487 ± 0.0255 | 7.33 ± 5.75 | 36.7% | 224 ± 303 | +0.0021 (t = +0.85) |
| open105 | 0.9462 ± 0.0265 | 7.70 ± 6.64 | 26.7% | 220 ± 305 | -0.0005 (t = -1.75) |

### day18 · none festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9667 ± 0.0097 | 12.17 ± 6.33 | 3.3% | 0 ± 0 | — |
| no_hold | 0.9667 ± 0.0097 | 12.17 ± 6.33 | 3.3% | 0 ± 0 | +0.0000 (t = +0.00) |
| hold6 | 0.9667 ± 0.0097 | 12.17 ± 6.33 | 3.3% | 0 ± 0 | +0.0000 (t = +0.00) |
| no_practice | 0.9624 ± 0.0105 | 15.20 ± 6.51 | 3.3% | 0 ± 0 | -0.0043 (t = -3.06) |
| open105 | 0.9667 ± 0.0097 | 12.17 ± 6.33 | 3.3% | 0 ± 0 | +0.0000 (t = +0.00) |

### day18 · none festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9439 ± 0.0263 | 9.43 ± 7.39 | 20.0% | 222 ± 301 | — |
| no_hold | 0.9439 ± 0.0263 | 9.43 ± 7.39 | 20.0% | 222 ± 301 | +0.0000 (t = +0.00) |
| hold6 | 0.9439 ± 0.0263 | 9.43 ± 7.39 | 20.0% | 222 ± 301 | +0.0000 (t = +0.00) |
| no_practice | 0.9457 ± 0.0255 | 8.67 ± 5.89 | 16.7% | 220 ± 302 | +0.0018 (t = +0.96) |
| open105 | 0.9439 ± 0.0263 | 9.43 ± 7.39 | 20.0% | 222 ± 301 | +0.0000 (t = +0.00) |

### day18 · strong festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9752 ± 0.0094 | 5.77 ± 4.12 | 36.7% | 10 ± 45 | — |
| no_hold | 0.9724 ± 0.0117 | 7.50 ± 6.16 | 36.7% | 6 ± 33 | -0.0028 (t = -2.64) |
| hold6 | 0.9723 ± 0.0103 | 7.13 ± 5.84 | 40.0% | 2 ± 11 | -0.0030 (t = -2.29) |
| no_practice | 0.9723 ± 0.0108 | 7.40 ± 5.30 | 30.0% | 2 ± 11 | -0.0030 (t = -1.43) |
| open105 | 0.9739 ± 0.0085 | 6.23 ± 4.03 | 33.3% | 4 ± 22 | -0.0013 (t = -2.28) |

### day18 · strong festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9464 ± 0.0289 | 6.70 ± 6.56 | 43.3% | 222 ± 308 | — |
| no_hold | 0.9457 ± 0.0286 | 7.30 ± 6.93 | 43.3% | 222 ± 308 | -0.0008 (t = -0.62) |
| hold6 | 0.9459 ± 0.0287 | 7.33 ± 6.89 | 36.7% | 222 ± 308 | -0.0005 (t = -0.43) |
| no_practice | 0.9489 ± 0.0260 | 6.43 ± 4.71 | 36.7% | 220 ± 305 | +0.0024 (t = +1.13) |
| open105 | 0.9456 ± 0.0281 | 6.93 ± 6.46 | 30.0% | 222 ± 308 | -0.0008 (t = -2.80) |

### refined30 · mild festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9757 ± 0.0102 | 5.50 ± 4.73 | 46.7% | 10 ± 36 | — |
| no_hold | 0.9729 ± 0.0131 | 7.50 ± 6.98 | 36.7% | 10 ± 39 | -0.0028 (t = -1.48) |
| hold6 | 0.9729 ± 0.0126 | 7.03 ± 7.01 | 36.7% | 10 ± 36 | -0.0028 (t = -1.38) |
| no_practice | 0.9714 ± 0.0170 | 8.40 ± 7.81 | 30.0% | 6 ± 18 | -0.0043 (t = -1.31) |
| open105 | 0.9749 ± 0.0093 | 5.43 ± 4.01 | 40.0% | 8 ± 34 | -0.0008 (t = -1.34) |

### refined30 · mild festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9424 ± 0.0304 | 8.73 ± 6.41 | 20.0% | 278 ± 348 | — |
| no_hold | 0.9419 ± 0.0299 | 8.97 ± 6.92 | 26.7% | 282 ± 346 | -0.0005 (t = -0.78) |
| hold6 | 0.9413 ± 0.0294 | 9.50 ± 7.03 | 23.3% | 286 ± 343 | -0.0011 (t = -1.08) |
| no_practice | 0.9446 ± 0.0293 | 7.67 ± 6.97 | 33.3% | 258 ± 319 | +0.0022 (t = +1.00) |
| open105 | 0.9421 ± 0.0301 | 8.87 ± 6.31 | 23.3% | 278 ± 348 | -0.0003 (t = -1.11) |

### refined30 · none festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9678 ± 0.0122 | 9.50 ± 8.08 | 33.3% | 6 ± 24 | — |
| no_hold | 0.9678 ± 0.0122 | 9.50 ± 8.08 | 33.3% | 6 ± 24 | +0.0000 (t = +0.00) |
| hold6 | 0.9678 ± 0.0122 | 9.50 ± 8.08 | 33.3% | 6 ± 24 | +0.0000 (t = +0.00) |
| no_practice | 0.9683 ± 0.0146 | 10.03 ± 7.96 | 16.7% | 0 ± 0 | +0.0005 (t = +0.20) |
| open105 | 0.9678 ± 0.0122 | 9.50 ± 8.08 | 33.3% | 6 ± 24 | +0.0000 (t = +0.00) |

### refined30 · none festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9373 ± 0.0297 | 11.50 ± 8.34 | 10.0% | 294 ± 399 | — |
| no_hold | 0.9373 ± 0.0297 | 11.50 ± 8.34 | 10.0% | 294 ± 399 | +0.0000 (t = +0.00) |
| hold6 | 0.9373 ± 0.0297 | 11.50 ± 8.34 | 10.0% | 294 ± 399 | +0.0000 (t = +0.00) |
| no_practice | 0.9402 ± 0.0292 | 10.13 ± 8.02 | 20.0% | 280 ± 364 | +0.0029 (t = +1.29) |
| open105 | 0.9373 ± 0.0297 | 11.50 ± 8.34 | 10.0% | 294 ± 399 | +0.0000 (t = +0.00) |

### refined30 · strong festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9755 ± 0.0125 | 5.27 ± 5.06 | 46.7% | 12 ± 46 | — |
| no_hold | 0.9741 ± 0.0129 | 5.63 ± 5.45 | 46.7% | 18 ± 50 | -0.0014 (t = -0.98) |
| hold6 | 0.9726 ± 0.0133 | 6.47 ± 6.40 | 46.7% | 10 ± 45 | -0.0030 (t = -1.47) |
| no_practice | 0.9715 ± 0.0160 | 7.13 ± 6.21 | 30.0% | 12 ± 37 | -0.0040 (t = -1.36) |
| open105 | 0.9739 ± 0.0125 | 5.47 ± 5.09 | 50.0% | 12 ± 46 | -0.0016 (t = -2.18) |

### refined30 · strong festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9397 ± 0.0317 | 8.80 ± 6.13 | 20.0% | 314 ± 393 | — |
| no_hold | 0.9383 ± 0.0306 | 9.37 ± 6.17 | 20.0% | 320 ± 391 | -0.0013 (t = -1.92) |
| hold6 | 0.9382 ± 0.0307 | 9.93 ± 6.83 | 23.3% | 314 ± 394 | -0.0014 (t = -1.16) |
| no_practice | 0.9435 ± 0.0302 | 7.20 ± 5.67 | 36.7% | 274 ± 353 | +0.0038 (t = +1.75) |
| open105 | 0.9397 ± 0.0318 | 8.63 ± 5.77 | 20.0% | 314 ± 393 | +0.0000 (t = +0.04) |

### refined60 · mild festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9824 ± 0.0141 | 6.27 ± 5.77 | 36.7% | 8 ± 21 | — |
| no_hold | 0.9807 ± 0.0150 | 6.47 ± 5.17 | 30.0% | 6 ± 18 | -0.0016 (t = -0.89) |
| hold6 | 0.9803 ± 0.0144 | 6.17 ± 5.36 | 30.0% | 6 ± 18 | -0.0021 (t = -0.88) |
| no_practice | 0.9798 ± 0.0201 | 7.50 ± 5.16 | 23.3% | 4 ± 15 | -0.0026 (t = -0.66) |
| open105 | 0.9824 ± 0.0126 | 5.77 ± 5.18 | 40.0% | 8 ± 21 | +0.0000 (t = +0.02) |

### refined60 · mild festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9405 ± 0.0385 | 7.67 ± 6.66 | 33.3% | 396 ± 452 | — |
| no_hold | 0.9394 ± 0.0375 | 8.30 ± 6.88 | 33.3% | 396 ± 452 | -0.0011 (t = -1.44) |
| hold6 | 0.9393 ± 0.0374 | 8.03 ± 6.56 | 30.0% | 396 ± 452 | -0.0012 (t = -1.21) |
| no_practice | 0.9456 ± 0.0348 | 6.00 ± 5.45 | 43.3% | 318 ± 363 | +0.0051 (t = +1.77) |
| open105 | 0.9405 ± 0.0384 | 7.47 ± 6.37 | 33.3% | 396 ± 452 | -0.0000 (t = -0.01) |

### refined60 · none festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9745 ± 0.0142 | 6.60 ± 4.30 | 30.0% | 2 ± 11 | — |
| no_hold | 0.9745 ± 0.0142 | 6.60 ± 4.30 | 30.0% | 2 ± 11 | +0.0000 (t = +0.00) |
| hold6 | 0.9745 ± 0.0142 | 6.60 ± 4.30 | 30.0% | 2 ± 11 | +0.0000 (t = +0.00) |
| no_practice | 0.9734 ± 0.0149 | 7.17 ± 4.44 | 30.0% | 6 ± 24 | -0.0011 (t = -0.39) |
| open105 | 0.9745 ± 0.0142 | 6.60 ± 4.30 | 30.0% | 2 ± 11 | +0.0000 (t = +0.00) |

### refined60 · none festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9363 ± 0.0371 | 8.13 ± 6.51 | 23.3% | 404 ± 466 | — |
| no_hold | 0.9363 ± 0.0371 | 8.13 ± 6.51 | 23.3% | 404 ± 466 | +0.0000 (t = +0.00) |
| hold6 | 0.9363 ± 0.0371 | 8.13 ± 6.51 | 23.3% | 404 ± 466 | +0.0000 (t = +0.00) |
| no_practice | 0.9403 ± 0.0350 | 7.43 ± 7.42 | 36.7% | 350 ± 412 | +0.0040 (t = +1.41) |
| open105 | 0.9363 ± 0.0371 | 8.13 ± 6.51 | 23.3% | 404 ± 466 | +0.0000 (t = +0.00) |

### refined60 · strong festival · fixed lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9820 ± 0.0138 | 5.27 ± 3.76 | 40.0% | 8 ± 21 | — |
| no_hold | 0.9777 ± 0.0139 | 5.83 ± 3.94 | 33.3% | 4 ± 15 | -0.0043 (t = -2.43) |
| hold6 | 0.9771 ± 0.0134 | 6.17 ± 3.94 | 33.3% | 4 ± 15 | -0.0049 (t = -2.72) |
| no_practice | 0.9812 ± 0.0191 | 6.00 ± 4.26 | 36.7% | 6 ± 24 | -0.0007 (t = -0.19) |
| open105 | 0.9798 ± 0.0138 | 5.70 ± 4.04 | 40.0% | 6 ± 18 | -0.0021 (t = -3.32) |

### refined60 · strong festival · random lots

| setup | PR mean ± sd | rank /56 mean ± sd | top-3 | unsold kg mean ± sd | ΔPR vs default (paired t) |
|---|---:|---:|---:|---:|---:|
| default | 0.9391 ± 0.0393 | 7.07 ± 6.14 | 40.0% | 398 ± 461 | — |
| no_hold | 0.9391 ± 0.0393 | 6.93 ± 6.01 | 36.7% | 400 ± 459 | -0.0000 (t = -0.01) |
| hold6 | 0.9382 ± 0.0384 | 7.43 ± 6.13 | 33.3% | 398 ± 461 | -0.0009 (t = -1.15) |
| no_practice | 0.9420 ± 0.0361 | 6.13 ± 5.28 | 43.3% | 354 ± 398 | +0.0029 (t = +1.09) |
| open105 | 0.9388 ± 0.0390 | 7.07 ± 6.16 | 36.7% | 398 ± 461 | -0.0003 (t = -0.65) |

## Market under better-prepared teams

Default agent setup, no festival, fixed day-20 lots. Market spread uses the validation definition: mean `(max − min) / avg` over priced RFQs; overall fill is the mean of per-round bought / wanted.

| competitor mix | Commercial spread | Instant spread | Specialty spread | overall fill | our PR | our rank /56 |
|---|---:|---:|---:|---:|---:|---:|
| day18 | 0.2063 ± 0.0062 | 0.3402 ± 0.0172 | 0.0511 ± 0.0056 | 0.8960 ± 0.0166 | 0.9667 ± 0.0097 | 12.17 ± 6.33 |
| refined30 | 0.2021 ± 0.0069 | 0.3567 ± 0.0116 | 0.0641 ± 0.0109 | 0.9324 ± 0.0185 | 0.9678 ± 0.0122 | 9.50 ± 8.08 |
| refined60 | 0.1943 ± 0.0074 | 0.3569 ± 0.0096 | 0.0759 ± 0.0125 | 0.9454 ± 0.0130 | 0.9745 ± 0.0142 | 6.60 ± 4.30 |

## Paired setup comparison counts

Counts cover all 18 mix × festival × lot-set cells. Worse/better means the paired t statistic is below −2 / above +2.

| setup vs default | worse (t < −2) | better (t > 2) | neither |
|---|---:|---:|---:|
| no_hold | 2 | 0 | 16 |
| hold6 | 2 | 0 | 16 |
| no_practice | 1 | 0 | 17 |
| open105 | 4 | 0 | 14 |

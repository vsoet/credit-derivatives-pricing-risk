# V2 curve-family challenge: keep the simpler default

The independent truth has a hazard rate for each of 40 quarters, with a smooth component and a change point between the five fitted nodes. Inputs use a non-flat discount curve and externally fixed reference recovery. An independent quadrature engine generates the truth. Two paired cohorts use identical curves with ordinary quote noise or one extra large contaminated quote. Fit only integer-year tenors, and score the independently priced half-year tenors. The fixed seed (35112026), 20 cases per cohort, metrics and promotion gates were encoded before comparing results. No model setting was tuned after the run.

| Cohort | Huber median RMSE (bp) | Width-weighted L2 | Exact five-node midpoint bootstrap |
|:--|--:|--:|--:|
| Ordinary quote noise | 2.9742 | 2.7074 | 3.4439 |
| One contaminated quote | 3.3924 | 6.6495 | 3.5859 |

All fits completed in this sample. The contaminated paired mean error difference (Huber minus L2) had a bootstrap interval of −4.26 to −2.72 bp; the median RMSE was about 49% lower. But the median of per-case paired differences on ordinary noise was **+0.3022 bp**, just outside the predeclared **+0.30 bp** noninferiority tolerance. Keep Huber available for investigation, **do not make it the universal default**, and do not change the threshold after seeing the results. The apparent difference is also small enough that this pilot does not justify a data-dependent routing policy without a new untouched benchmark. The exact bootstrap sees only five node quotes, so its performance is not a matched loss-function comparison. [Signed trial records and gate outputs](v2_curve_challenge.json).

The same-time prototype and these held-out synthetic tenors do not establish chronological out-of-sample performance or trading value.

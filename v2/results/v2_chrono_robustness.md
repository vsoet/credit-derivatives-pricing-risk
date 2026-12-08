# Independent chronology robustness check

Run the same frozen hedge rule on two new 512-path, 24-month cohorts (normal and stress), with monthly and quarterly rebalancing and zero/base/double illustrative costs. At every cell both policies use identical market paths, cost rates and cash financing. The fixed policy does not rebalance. There was no refit, selection or strategy retuning. The cash-relative 95% loss averages the worst 26 observations per cohort. Paired resampling preserves the same path for both hedges; its interval quantifies synthetic sampling uncertainty only.

| Cohort, base costs | Fixed 95% ES loss | Monthly adaptive 95% ES loss | Quarterly adaptive 95% ES loss |
|---|---:|---:|---:|
| independent normal | 106,951 | 130,540 | 128,434 |
| independent stress | 169,667 | 225,286 | 244,566 |

**The fixed hedge retained lower tail loss in all 12 sensitivity comparisons**, even when transaction fees were set to zero. At base costs in stress, the monthly adaptive rule added about $55,619 of 95% ES loss (paired interval $34,158–$77,265); quarterly adjustment added about $74,899 (interval $42,575–$107,261). This weakens the explanation that only turnover cost made adaptive perform worse. It does not prove that every dynamic hedge would underperform or that the fixed book is suitable for live execution. Do not tune or promote this adaptive policy on the challenge paths.

[Audit with costs, regimes and confidence intervals](v2_chrono_robustness.json) · [Original monthly experiment](v2_chronological.md).

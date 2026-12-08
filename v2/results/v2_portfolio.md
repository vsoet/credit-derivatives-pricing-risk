# V2 portfolio: independent synthetic stress fixture

This is a multi-name **research fixture**, not a market-data calibration, optimizer, or trading strategy. The v1 pricing functions are used unchanged. All amounts are dollars and all prices are same-time PV. Two fictional reference entities, Aster and Birch, have recoveries of 40% and 25%. The issuer of each CLN and the CDS counterparties are still default-free. There is one deterministic USD discount curve, whose instantaneous forwards are 2.7%, 3.1%, 3.5%, and 3.9% over the intervals ending at 1, 3, 5, and 7 years. Positive CDS notional buys protection; negative CDS notional sells protection.

## Portfolio and equal-capital convention

| Position | Maturity | Signed notional or face |
|---|---:|---:|
| aster cln 5y | 5y | 1,000,000.00 |
| birch cln 3y | 3y | 650,000.00 |
| aster buy cds 5y | 5y | 1,000,000.00 |
| birch buy cds 5y | 5y | 525,000.00 |
| birch sell cds 1y | 1y | -80,000.00 |
| usd zcb short 4y | 4y | -400,000.00 |

The two CLNs and the CDS trades have contractual coupons fixed at their initial model par values. An equalizing cash position offsets the aggregate PV of whichever overlay is applied, so all three variants start at USD 1.65m. The cash offset is unchanged in instantaneous stress; no funding, transaction costs or carry are modeled. For position P&L, subtract each original mark from its own scenario mark. The total overlay change must equal the corresponding sum of signed position changes.

Known credit curves generate four quarterly CDS par quotes per name with independent cash-flow quadrature. Quotes are refitted only in scenarios marked refit; otherwise the original hazards are held fixed. Quoted spread shocks bump the calibration quotes, **not** the fixed contractual coupons. Rate bucket shocks affect one piecewise-constant **forward** segment, not a quoted OIS par node; they hold hazards fixed in the 1 bp bucket experiment. The combined scenario uses two name spread shocks and the same bumped discount curve for both portfolios. A rejected row is retained explicitly; no quote clipping.

## Representative P&L

| Scenario | CLNs only | CLNs + CDS | CLNs + CDS + rate overlay |
|---|---:|---:|---:|
| rates up 100bp refit | -61,639.78 | -61,639.78 | -47,784.65 |
| aster widen 25bp | -11,084.58 | -20.22 | -20.22 |
| birch widen 25bp | -4,500.95 | 960.21 | 960.21 |
| rates and both widen | -76,364.24 | -60,250.06 | -46,394.93 |
| aster immediate default | -600,000.00 | 0.00 | 0.00 |
| birch immediate default | -487,500.00 | -153,750.00 | -153,750.00 |

- The short zero-coupon bond reduces, but does not eliminate, the rate-up loss. Its forward-bucket sensitivity has a closed-form check: a +1 bp shock over (3,5] changes the 4-year signed PV by its base PV times exp(−0.0001 × 1 year)−1. Bumps after the latest maturity leave total PV unchanged.
- A covered reference default at 0+ pays the corresponding CLN's principal times recovery and settles its bought or sold CDSs at signed notional times loss given default. Elapsed accrual is zero. Other names and rates are unchanged. Aster has one-to-one matching CLN principal and protection, so the jump cancels (up to the numerical price of a par CDS); Birch's bought protection is partly offset by sold protection and its default leaves a USD 153,750 loss. No contagion or dividends are assumed.
- The CDS overlay notionals are illustrative, not optimized. Matched spread scenarios are not a complete definition of risk. Refit can shift quoted-to-model parameters without representing executable rebalancing.

Check the signed [full audit](v2_portfolio.json) and [position-level scenario marks](v2_portfolio_positions.csv). Twelve priced rows and one infeasible quote stress; max price disagreement against independent quadrature was USD 2.33e-10. Numerically distinct methods still share the model and fixture; this is not independent market validation.

From the project root, run `python -B python/v2_portfolio.py results/v2_portfolio.json` to regenerate JSON and CSV. Run `python -B -m unittest discover -s python -v` for tests.

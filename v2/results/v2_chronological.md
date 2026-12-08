# Chronological synthetic hedge test: fixed versus lagged rebalancing

A two-year, monthly scenario replay on 128 normal and 128 stressed paths. The fixed and lagged hedges trade the same six-position book on the same paths; the two CLNs are held until termination. Quotes, curves and default events are synthetic. This is not a historical backtest and does not model market liquidity, protection-seller failure, portfolio margin or actual fills.

## Cash accounting and simulation boundary

At each month end, credit coupons/default cash on the positions held coming into that month; apply prior-period funding to cash; set expired/defaulted contracts to zero; then fill the preset orders for the surviving overlays. The adaptive order at step i is determined by noisy signals at i−1, not i; an instrument that terminates before execution cannot be traded. Initial positions are funded from identical USD 2 million starting cash balances. Each fill exchanges the modeled dirty mark and incurs a separate nonnegative one-way cost. When default falls in a coupon month, the full period's CDS premium enters accrued settlement, not a second scheduled payment. Only one of those flows pays. The one-year CDS expires on schedule, and the policy does not replace it with a new contract. The two note maturities and zero-coupon overlay maturity are beyond the two-year horizon.

Input credit and rate processes are persistent synthetic states with common and idiosyncratic effects and noisy observables. Monthly defaults use supplied stress-frequency assumptions, separate from the hazard curves for conditional valuation. Events are collapsed to month ends. “Over cash” compares each path to its own all-cash account earning the same modeled funding rate. Terminal marks are not liquidated; terminal exit costs are not included. The pricing convention uses deterministic future rates and hazards conditional on the current state. The replay tests causality and ledger mechanics, not predictive validity.

## Paired result

| Cohort | Policy | Mean terminal P&L over cash (USD) | 95% ES loss over cash | Mean entry/rebalance cost | Mean max drawdown |
|---|---|---:|---:|---:|---:|
| normal | unhedged | 9,447 | 599,327 | 0 | 70,333 |
| normal | fixed | 4,714 | 113,110 | 520 | 31,531 |
| normal | lagged | -2,165 | 114,520 | 1,473 | 32,621 |
| stress | unhedged | -77,711 | 818,526 | 0 | 179,896 |
| stress | fixed | -14,969 | 182,995 | 520 | 70,574 |
| stress | lagged | -30,928 | 228,809 | 1,766 | 74,538 |

**The lagged rule did not beat the fixed hedge on stressed tail loss.** Its stressed 95% expected shortfall loss over cash was $228,809 versus $182,995 for the fixed hedge; it paid about $1,766 versus $520 in average fees. It also had lower mean terminal P&L over cash and a larger mean drawdown in both modeled cohorts. Expected shortfall here averages only the worst seven of 128 outcomes, so treat the differences as a useful synthetic counterexample rather than a precision estimate. Do not promote the adaptive rule or retune it on these paths.

Rebalance accounting reconciles below USD 1e−7 on every path, and changing the final observed signal cannot alter a final-month fill. [Audit](v2_chronological.json). Reproduce via the offline replay or `python -B python/v2_chronological.py`.

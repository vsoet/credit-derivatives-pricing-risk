# Dealer wrong-way risk at the same marginal default curve

The deterministic [collateral example](v2_netting.md) separates netting and
collateral chronology. Here the mark paths come from repricing two synthetic
CDS: bought USD 2m at five years (100 bp coupon; calm/stress hazard 1.8%/5.5%)
and sold USD 1.25m at three years (80 bp; 1.4%/3.5%). Marks include accrued
premium in the clean-counterparty continuation value. The horizon ends
before the next scheduled coupon. Reference-name default events are excluded
during the scenario horizon, each reference name's continuation mark uses its
state's frozen hazard, and the rates curve is a flat 3%. These are model
inputs, not inferred terms or market observations. The exercise does not
enforce dynamic no-arbitrage for the sequence of marks.

## Matching the dealer marginal

The exact tree has 16 histories from four regime changes. Entering stress
from calm has probability 20%; staying stressed has probability 75%.
In the independent arm the dealer has a constant 2% annual intensity.
In the dependent arm its conditional intensity on day d is k[d] in calm
and 4 k[d] in stress. If w[j,d-1] denotes the joint probability of path j
and dealer survival to the previous day, solve the monotone scalar equation:

    sum_j w[j,d-1] * (1 - exp(-k[d] * multiplier[j,d]))
        = S[d-1] * (1 - exp(-0.02/252)).

Update each survivor mass by subtracting its default probability that day.
This matches the **daily** dealer marginal, not just the terminal probability.
The maximum absolute difference to the target daily mass was 2.8e-20.
Over 24 business days the default probability is 0.190295% in both arms;
stress accounts for 32.10% of defaults independently and 64.35% with
dependence. Dealer recovery is 40% in both arms, margins and marks are
unchanged, and the same paths are used rather than independent simulation.
All scenarios are enumerated; there is no Monte Carlo sampling error. The
post-default exposure uses the exogenous continuation of the Markov path.

## Expected discounted dealer loss over 24 business days, USD

| Close-out delay | Separate, independent | Separate, dependent | Netted, independent | Netted, dependent | Netted + cash VM, independent | Netted + cash VM, dependent |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 days | 72.65 | 138.37 | 56.09 | 106.28 | 15.32 | 25.59 |
| 2 days | 75.82 | 134.08 | 58.58 | 103.09 | 20.48 | 28.01 |
| 5 days | 80.57 | 127.66 | 62.31 | 98.31 | 27.32 | 29.91 |

At a five-day close-out delay, dependence raised the netted, margined loss
from $27.32 to $29.91, or about 9.5%, without changing the dealer's default
curve. With no collateral, netted losses in the dependent arm fell as the
delay grew: defaults were disproportionately in stress and the latent regime
could revert before close-out. The margined results go the other way in
this example, but longer delay is not assumed to raise every loss measure
on every path. The [JSON audit](v2_netting_risk.json) also gives the default-
conditional losses, which are much larger than the probability-weighted values.

This is an explicitly bounded synthetic dealer-loss estimate, not market CVA.
Neither reference-default cash settlements inside the horizon nor simultaneous
events are modeled here, and the regime law is not calibrated. Do not read
the difference as a market price, a basis trade, or investment evidence.

```sh
python -B -m unittest discover -s python -p test_v2_netting_risk.py
python -B python/v2_netting_risk.py v2_netting_risk_example.json
```

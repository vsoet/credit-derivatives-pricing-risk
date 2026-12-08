# Default dependence in a ten-name synthetic credit basket

Synthetic credit-derivatives research extension. All names, inputs and trades are fictional. The two copulas use exactly the same marginal default curves.

## Five-year fair running spreads

In bp/year on each contract's own outstanding notional. These are running equivalents, not standard coupon/upfront quotes.

| Product | Gaussian .2 | Gaussian .7 | Student-t .2 | Student-t .7 |
|---|---|---|---|---|
| FtD | 1,095.23 | 549.73 | 908.84 | 505.39 |
| Equity 0–15% | 996.71 | 647.88 | 907.12 | 611.46 |
| Mezzanine 15–30% | 138.74 | 261.63 | 181.31 | 266.48 |
| Senior 30–60% | 5.80 | 74.26 | 14.93 | 85.48 |

For this basket, raising ρ makes the first default less likely while making large default clusters more likely. FtD and equity protection get cheaper; mezzanine and senior protection get more expensive. At the same ρ=.2 the t senior spread is 2.58 times the Gaussian spread. These signs are not a universal monotonicity result for arbitrary tranches.

| Scenario | At least one | At least six | Mean count | Lower-tail dependence |
|---|---|---|---|---|
| gaussian_0.2 | 61.19% | 1.05% | 1.201077 | 0.00% |
| gaussian_0.7 | 37.01% | 7.10% | 1.201077 | 0.00% |
| student_t_0.2 | 55.07% | 2.28% | 1.201077 | 12.75% |
| student_t_0.7 | 35.02% | 7.64% | 1.201077 | 39.07% |

The expected count is unchanged: E[N(t)] = sum of the marginal PDs. The parameter ρ is latent-driver correlation, not Pearson correlation of default indicators. For both elliptic copulas, pairwise Kendall rank correlation is 2 asin(ρ)/π. The lower-tail coefficient is a limit as uniform quantiles go to zero; it is not any of the finite-horizon event probabilities in the table.

### Illustrative correlation skew

Invert each t price into a Gaussian **compound** correlation, with unchanged curves. Search ρ from 0 to .95 with a 26-point scan and bracketed root solve. The listed roots are found roots, not a proof of uniqueness. This is not base correlation or market calibration.

| Product | Gaussian ρ matching t ρ=.2 | Gaussian ρ matching t ρ=.7 |
|---|---|---|
| FtD | 0.3476 | 0.7479 |
| Equity 0–15% | 0.3334 | 0.7475 |
| Mezzanine 15–30% | 0.3303 | 0.7368 |
| Senior 30–60% | 0.3204 | 0.7469 |

A single Gaussian ρ cannot exactly reproduce all of the t prices. The tranche-only differences in implied ρ are modest here and do not imply negligible spread risk.

## The single-name hedge breaks under dependence stress

For each row, sell USD 1m of protection on that product at the fair ρ=.2 coupon. Size an Elm 5y CDS protection purchase using a central ±1 bp parallel shock to Elm's 1y/3y/5y quotes with rebootstrap. The central CS01 residual is below a cent; an actual +1 bp move leaves at most USD 0.37 across rows. This is a single-name marginal hedge, not a hedge of the other nine names.

Freeze coupons and notionals. At the same valuation time increase ρ to .7, without changing **any** single-name quote, rates or recoveries. These are signed seller P&Ls:

| Product | Gaussian Elm CDS bought ($) | Gaussian shocked P&L ($) | t Elm CDS bought ($) | t shocked P&L ($) |
|---|---|---|---|---|
| FtD | 456,451 | +205,160.38 | 417,461 | +155,498.51 |
| Equity 0–15% | 555,202 | +139,887.72 | 523,419 | +119,953.57 |
| Mezzanine 15–30% | 181,341 | -54,008.72 | 183,042 | -37,315.88 |
| Senior 30–60% | 12,282 | -31,257.00 | 18,465 | -32,092.80 |

The single-name CDS marks do not move, so hedged and unhedged shock P&L are the same. This is a structural gap: a CDS references a marginal, not the joint law. A dependence-sensitive instrument may address that factor, but this study does not test an executable hedge.

## Model and implementation

**Marginals.** Reused the existing single-name hazard bootstrapper unchanged. Curves are piecewise constant through 1y, 3y and 5y; p_i(t)=1−exp(−integral_0^t λ_i(u)du). Discount is flat 3% continuous; recovery is constant 40%. Ten names are equally weighted. No extrapolation or market quote data.

| Fictional name | 1y (bp) | 3y (bp) | 5y (bp) | 5y implied PD |
|---|---|---|---|---|
| Aster | 48 | 64 | 79 | 6.45% |
| Birch | 60 | 78 | 95 | 7.70% |
| Cedar | 70 | 89 | 108 | 8.71% |
| Dahlia | 79 | 101 | 120 | 9.62% |
| Elm | 91 | 112 | 137 | 10.93% |
| Fir | 101 | 128 | 155 | 12.29% |
| Ginkgo | 114 | 145 | 173 | 13.61% |
| Hazel | 128 | 162 | 192 | 15.00% |
| Iris | 145 | 181 | 216 | 16.73% |
| Juniper | 169 | 208 | 249 | 19.06% |

**Copulas.** Let Z and ε_i be independent standard normal variables and X_i=√ρ Z+√(1−ρ) ε_i. The Gaussian default event by t is X_i≤Φ⁻¹(p_i(t)). For Student-t, divide every X_i by the **same** √(W/4) with W~χ²₄ independent of the normals, then compare against the univariate t₄ quantile. Conditional on Z and W, defaults are independent with probabilities Φ((√(W/4) t₄⁻¹(p_i)−√ρ Z)/√(1−ρ)). For Gaussian use scale one and Φ⁻¹. Conditioning on Z alone does not remove the t-model's shared scale. The Student-t lower-tail coefficient is 2 t_(ν+1)(−√((ν+1)(1−ρ)/(1+ρ))); Gaussian has zero lower-tail dependence for ρ<1. See [Demarta & McNeil](https://doi.org/10.1111/j.1751-5823.2005.tb00254.x).

**Loss recursion.** Given the factors, start with q_0=1 and update q_k^(i)=(1−p_i^*)q_k^(i−1)+p_i^*q_(k−1)^(i−1). Each default loses 6% of basket notional, so the count grid is exact for these inputs. Integrate the conditional distribution with 64 normal Gauss-Hermite nodes and for t an additional composite 108-point Gauss-Legendre quadrature on the scale density. The omitted χ²₄ upper tail beyond scale 5 is less than 10⁻²⁰. This is the equal-weight, equal-recovery specialization of [Andersen, Sidenius & Basu](https://www.risk.net/derivatives/credit-derivatives/1530334/all-your-hedges-one-basket).

**Cash flows.** For attachment A and detachment D, tranche loss fraction is min(max(L−A,0),D−A)/(D−A). The FtD stops all premium on first default and pays 60% of its contract notional once. Tranche protection pays the incremental loss; premium pays quarterly on remaining notional plus accrued premium on any decrement. Recursive pricing places defaults at subinterval midpoints, with 24 subintervals per quarter in the refined run. Fair spread is discounted protection PV divided by discounted premium annuity.

**Monte Carlo.** 250,000 paths per scenario, with common random numbers across scenarios. Transform the latent samples to marginal uniforms, invert the bootstrapped integrated hazards to get exact default times within 5y, and price event cash flows at those times. The spread estimator is a ratio of leg means with delta-method Monte Carlo intervals. The difference from recursion includes both sampling error and midpoint discretization.

## Validation and reproducibility

| Scenario | Max absolute MC difference (bp) | Max standardized MC difference (SE) | Max coarse-to-fine difference (bp) |
|---|---|---|---|
| gaussian_0.2 | 0.456 | 0.17 | 0.0020 |
| gaussian_0.7 | 1.038 | 0.47 | 0.0322 |
| student_t_0.2 | 0.336 | 0.33 | 0.0009 |
| student_t_0.7 | 2.655 | 1.25 | 0.0003 |

Largest bootstrap quote error: 9.13e-10 bp. Largest error in expected count vs. the sum of marginals: 1.64e-12 defaults. Eight checks cover independent enumeration, independent-binomial and FtD identities, loss allocation, bootstrap repricing, time inversion, MC agreement and the hedge breakdown.

With Python 3.13.5, NumPy 2.1.3, SciPy 1.15.3, from this folder:

    python -m pip install -r requirements.txt
    python -B basket.py --out replay-check --paths 250000
    python -B -m unittest -v

Results are in results/summary.json, results/comparisons.csv and the four expected-loss and count-distribution CSVs. This is a static default-time copula, not a dynamic spread/correlation or recovery process. There is no market calibration, counterparty risk, execution model or live trading.

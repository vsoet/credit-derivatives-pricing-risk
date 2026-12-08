# Uncollateralized CDS: counterparty CVA and wrong-way risk

Synthetic research extension. All entities and numbers are fictional; this is not an institutional valuation, legal closeout opinion, market quote or a regulatory capital calculation. This study is separate from the earlier V1 baseline. The study models **the CDS protection seller's credit risk**, not CLN issuer credit risk or a bilateral netting set.

## Main result

With the reference and dealer's five-year default probabilities fixed at 7.688% and 11.750%, raising Gaussian latent correlation from 0 to 0.7 lifts CVA from **1.4680 to 79.6867 bp of notional**, or **USD 146.80 to 7,968.67** for USD 1 million. On the same contract, the chance the original protection claim does not pay in full, conditional on reference default within five years, moves from 6.75% to 35.96%. This includes seller-first closeout: it does **not** mean the buyer gets zero recovery in those scenarios.

If the reference defaults halfway through a coupon period and the seller fails during the unpaid settlement window, the buyer loses about USD 359,289 of that particular claim per USD 1 million. That **event loss** is not CVA, which averages discounted losses over all scenarios.

## Correlation sweep

Five-year quarterly CDS, flat continuous 3% discounting, 40% reference and dealer recovery, and a modeled ten-business-day cash settlement window (10/260 year, not an ISDA holiday or auction schedule). Reference marginal uses V1's synthetic 1.00%, 1.50%, 2.00% intensities on [0,1], (1,3], (3,5]; dealer marginal uses constant 2.50%. Buyer is default-free and uncollateralized. Clean par is 94.8638 bp/year at this lag.

| Latent ρ | 5y default corr. | Live CVA (PV bp) | Pending CVA (PV bp) | Total CVA (PV bp) | Running equiv. (bp/yr) | Risky par (bp/yr) | No full original protection payment given ref default |
|---|---|---|---|---|---|---|---|
| -0.30 | -0.075 | 0.0000 | 0.0706 | 0.0706 | 0.0158 | 94.8480 | 1.94% |
| 0.00 | 0.000 | 1.2397 | 0.2282 | 1.4680 | 0.3282 | 94.5251 | 6.75% |
| 0.10 | 0.036 | 7.3797 | 0.3105 | 7.6902 | 1.7195 | 93.0810 | 9.12% |
| 0.20 | 0.078 | 14.7146 | 0.4141 | 15.1287 | 3.3827 | 91.3595 | 11.92% |
| 0.30 | 0.126 | 23.3403 | 0.5458 | 23.8861 | 5.3409 | 89.3369 | 15.19% |
| 0.40 | 0.180 | 33.4712 | 0.7152 | 34.1864 | 7.6440 | 86.9638 | 19.04% |
| 0.50 | 0.243 | 45.4613 | 0.9366 | 46.3979 | 10.3744 | 84.1583 | 23.58% |
| 0.60 | 0.314 | 59.9260 | 1.2323 | 61.1584 | 13.6748 | 80.7781 | 29.07% |
| 0.70 | 0.398 | 78.0467 | 1.6400 | 79.6867 | 17.8177 | 76.5505 | 35.96% |
| 0.80 | 0.498 | 102.5248 | 2.2289 | 104.7536 | 23.4226 | 70.8534 | 45.32% |
| 0.90 | 0.626 | 142.0900 | 3.1138 | 145.2038 | 32.4671 | 61.6941 | 60.55% |
| 0.95 | 0.710 | 179.2910 | 3.5059 | 182.7969 | 40.8728 | 53.1937 | 74.90% |

**Units matter.** Upfront CVA is PV loss divided by notional times 10,000. The running-equivalent charge divides CVA at the clean coupon by the clean premium annuity, then expresses it in annual bp. The actual fair running coupon solves clean PV minus coupon-sensitive CVA equal to zero; it is lower for a riskier seller because the buyer is buying weaker protection. The fair-coupon reduction at ρ=.7 is 18.3133 bp/year, not the 79.6867 bp upfront charge.

### Settlement convention, tail dependence and spread stress

All entries are upfront PV bp, evaluated at each contract's clean par coupon. Zero lag removes the unpaid-claim branch, not replacement risk. Student-t uses 4 degrees of freedom, the same marginal curves, and matched latent correlation (and hence Kendall rank correlation). Unlike Gaussian ρ=0, Student-t ρ=0 need not imply independence.

| Latent ρ | Gaussian 0d | Gaussian 10d | Gaussian 30d | Student-t 10d |
|---|---|---|---|---|
| 0.00 | 1.2412 | 1.4680 | 1.9194 | 16.1939 |
| 0.20 | 14.7315 | 15.1287 | 15.9076 | 32.2863 |
| 0.70 | 78.1367 | 79.6867 | 82.3908 | 101.3718 |
| 0.95 | 179.4976 | 182.7969 | 187.4636 | 200.8030 |

The following separate stress case refits all three reference par quotes after +100 bp while holding the original contracted coupon, dealer curve and recovery fixed. Its CVA is on that unchanged CDS, **not** at the widened contract's new clean par coupon. This is a comparative spread-level stress, not a joint stochastic spread/default model.

| Latent ρ | Baseline CVA (PV bp) | Wider reference CVA (PV bp) |
|---|---|---|
| 0.00 | 1.4680 | 16.2780 |
| 0.20 | 15.1287 | 35.3727 |
| 0.70 | 79.6867 | 105.3203 |
| 0.95 | 182.7969 | 158.0340 |

## Mathematical derivation

Let r be the reference default time, c the seller default time, s the fixed running coupon, L the modeled settlement lag, D(u)=exp(−0.03u), and A(u) the accrued premium year fraction since the previous coupon. The contractual net reference-event claim per unit notional is X_s(u)=0.60−s A(u). Scheduled coupons stop at reference default. For a bivariate Gaussian copula, draw correlated standard normals and map each through Φ then its own inverse default CDF. Conditional on seller default at c, the reference CDF at u is

    H_R(u | c) = Φ((Φ⁻¹(F_R(u)) − ρ Φ⁻¹(F_C(c))) / sqrt(1−ρ²)).

For the t sensitivity, conditional standardized reference latent variable is t_(ν+1), with location ρ z_C and scale sqrt((ν+z_C²)(1−ρ²)/(ν+1)); z_C is the univariate t_ν quantile at F_C(c). The reversed conditioning uses the same copula with marginals swapped. Latent ρ is not default-indicator Pearson correlation; the table computes the latter from the five-year joint CDF.

Define the time-zero discounted conditional future cash flow, **weighted** by the probability of reference survival to c given seller default at c:

    W_s(c) = integral_(c,T] D(u+L) X_s(u) dH_R(u | c)
             − s sum_(t_j>c) Δ_j D(t_j) [1−H_R(t_j | c)].

At seller-first closeout, the replacement mark is this value divided by D(c) and by the conditional probability of reference survival to c. Positive marks receive dealer recovery; negative marks are paid in full. At reference-first settlement the net claim remains exposed until r+L, even if that is just after the CDS maturity date. If the seller fails during the lag, the same recovery fraction applies and the haircut is discounted to scheduled payout. Joint default at exactly the same instant has zero probability under these continuous copulas.

    CVA_live = (1−R_C) integral_0^T [W_s(c)]⁺ f_C(c) dc
    CVA_pending = (1−R_C) integral_0^T D(u+L) [X_s(u)]⁺
                    × [H_C(u+L | u)−H_C(u | u)] f_R(u) du
    risky buyer PV = clean buyer PV − CVA_live − CVA_pending.

The two events are disjoint; reference-first settled claims are not charged again. The clean replacement convention conditions on observing seller default and reference survival. It is a modeling choice, not a claim about a particular negotiated closeout amount. Default dependence can move conditional exposure as well as the chances of which party defaults first. The framework is related to [Brigo & Chourdakis on CDS counterparty risk](https://www.ma.imperial.ac.uk/~dbrigo/CDS_Counterparty_fitchsolutions.pdf), but this implementation is a static copula, not their stochastic-intensity model. It excludes funding, risk margin, netting, collateral, common default atoms, closeout disputes, stochastic recovery, and a separate process for today's credit spreads.

## Numerical verification

All 72 headline values use deterministic quadrature, not Monte Carlo. The closed conditional CDF is integrated by parts on coupon intervals; quadrature is also split at hazard knots and refined near zero. Doubling the outer quadrature and raising the inner order changed the upfront number by at most 0.000013 bp over the sweep. This is an observed refinement error, not a rigorous interval bound.

An independent conditional-density implementation and direct event-order Monte Carlo agree within sampling uncertainty at the displayed Gaussian points. Monte Carlo uses 2 million paired default samples per point, and interpolates the density-based closeout mark within each coupon period rather than across coupon dates.

| Gaussian latent ρ | Deterministic CVA (PV bp) | MC CVA (PV bp) | MC SE (PV bp) |
|---|---|---|---|
| 0.00 | 1.4680 | 1.4660 | 0.0196 |
| 0.70 | 79.6867 | 79.8762 | 0.2272 |
| 0.95 | 182.7969 | 183.1729 | 0.4606 |

The eight tests cover reconciled V1 clean pricing, independent closed forms, full recovery, zero-lag effects, disjoint event order, independent density integration, quote refitting and the MC/quadrature comparisons.

## Reproduce

From this folder, with Python 3.13.5, NumPy 2.1.3, SciPy 1.15.3:

    python -m pip install -r requirements.txt
    python -B wwr.py --out replay-check
    python -B point_on_curve.py --rho 0.7 --settlement-days 10
    python -B -m unittest -v

The machine-readable deliverables are results/rho_sweep.csv and results/summary.json. No market data or trade venue is used.

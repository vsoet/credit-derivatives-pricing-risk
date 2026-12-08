# CIR credit + SOFR hedge replay

This is a synthetic research extension to the V1 five-year USD 1 million CLN case. No market data or real orders were used. Two independently seeded cohorts each contain 1,000 paired two-year paths. Each strategy sees the same hazard, rates and default times within its cohort. An additional separately seeded 1,000-path forced-default cohort measures gap risk, not event probabilities or unconditional P&L.

## The hedge and the rate shock

The original note coupon (3.968839%) and CDS fixed coupon (94.973092 bp) are held fixed. The original USD 1,008,239.36 CDS-only position is an explicit control. The new model fits the initial hazard to the initial five-year CDS coupon (one point, not the V1 piecewise credit curve). CIR kappa, theta and sigma are fixed assumptions of 0.45, 0.020 and 0.11, giving initial hazard 1.019268%. The matched initial hedge buys USD 1,008,079.54 of CDS protection and pays fixed on USD 969,139.68 of co-terminal five-year SOFR-style OIS at 3.011278%.

The two matched IRS strategies have identical initial holdings. Sensitivities first target partial credit exposure at fixed rates, then rate exposure of the **combined** CLN and CDS, not the CLN in isolation. Initial modeled short-rate-factor DV01 goes from USD -342.17/bp for the legacy hedge to under USD 0.01/bp for the matched IRS hedge. A +100 bp bump to the entire initial zero curve, holding hazard and contract coupons fixed, changes value by USD -43,923.88 without the IRS vs USD +159.76 with it. This is **not** an exact reproduction of the V1 USD -43,992.75 scenario, which refitted the hazard curve. Local DV01 neutrality does not imply neutrality to finite moves, curve twists or credit/rate dependence.

## P&L after cost

All values are USD in time-zero cash-account units, except variance in USD². Time-zero cash offsets the dirty mark of the entire starting portfolio. Terminal outcomes include prior carry and coupons, default settlement if applicable, and terminal marks. Hedges are bought/sold at mid plus or minus the stated costs; live hedges are unwound at the two-year horizon. The survivor CLN is marked, not sold. 95% ES is the mean loss in the worst 5% of paths, including fees.

| First cohort | Variance (USD²) | P&L SD | 95% ES loss | Mean bid-ask cost | Mean P&L |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy static CDS | 1,694,580,717 | 41,165 | 76,857 | 1,416 | 1,551 |
| Matched static CDS | 1,694,585,229 | 41,165 | 76,854 | 1,416 | 1,551 |
| Matched static CDS + IRS | 16,728,330 | 4,090 | 10,000 | 1,701 | -1,888 |
| Weekly CDS + IRS | 2,480,746 | 1,575 | 5,161 | 1,983 | -2,054 |

Adding the IRS without rebalancing explains most of the difference relative to the legacy hedge. Against the **same** static CDS + IRS starting book, weekly rebalancing reduced first-cohort variance by 85.2%, at an extra USD 282 in mean modeled trading cost. The paired 2,000-bootstrap-draw percentile interval for weekly minus static P&L SD is USD -3,243 to -1,661, conditional on this synthetic model.

| Independent 1,000-path replicate | Variance (USD²) | P&L SD | 95% ES loss | Mean bid-ask cost | Mean P&L |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy static CDS | 1,618,474,104 | 40,230 | 83,109 | 1,415 | -2,617 |
| Matched static CDS | 1,618,455,219 | 40,230 | 83,106 | 1,415 | -2,617 |
| Matched static CDS + IRS | 17,828,810 | 4,222 | 8,727 | 1,699 | -1,746 |
| Weekly CDS + IRS | 3,078,191 | 1,754 | 4,700 | 1,981 | -1,975 |

First-cohort 95% ES (matched static vs weekly) at zero/base/double fees was USD 8,479 vs 3,451, USD 10,000 vs 5,161, USD 11,521 vs 6,894. Fees are a transparent sensitivity, not observed bid-ask spreads.

## Default gap, separate from horizon P&L

For each default, compare the credit legs' immediate modeled cash settlement to their dirty live PV just before default, at the same estimated time and same factors. The IRS does not jump at reference default in this model; its value is realized at the next close. The ordinary runs saw 28 and 27 defaults; those conditional tail estimates are noisy. For additional resolution, force one intraday default per path using independently sampled times across the horizon. The resulting gaps are unweighted stress outcomes.

| Forced-default cohort | Median absolute gap ($) | 95th-percentile absolute gap ($) | 95th-percentile absolute gap with recovery basis ($) |
| --- | ---: | ---: | ---: |
| Legacy static CDS | 15,636 | 50,577 | 193,495 |
| Matched static CDS | 15,717 | 50,670 | 193,589 |
| Matched static CDS + IRS | 15,717 | 50,670 | 193,589 |
| Weekly CDS + IRS | 6,726 | 20,058 | 167,634 |

Recovery-basis stress changes **settlement only**: CLN recovery falls from 40% to 25%, while CDS settlement remains based on 40% and pre-default marks and positions are unchanged. It is not a calibrated recovery distribution. Matching a diffusion sensitivity does not lock a default payoff. The large residual recovery-basis gap is a material caution even in the weekly case.

## Model, timing and checks

- **Credit:** For horizon u, CIR gives S(u)=exp(log A(u)−B(u)λ), where B′=1−κB−σ²B²/2, (log A)′=−κθB, B(0)=log A(0)=0. Hence the first-default density is S(u)[κθB(u)+λB′(u)]. This is the same affine expectation as the [original Cox–Ingersoll–Ross bond formula](https://doi.org/10.2307/1911242), applied to an intensity rather than a short rate. There are no jumps in the *intensity* process here. The Cox event itself creates a discontinuous default settlement. Daily CIR states use the exact noncentral chi-squared transition; the integrated intensity uses linear interpolation across daily samples and a unit exponential crossing, so the default time is an approximation. Day count is a model grid with 260 business days per year and quarterly coupon dates every 65 steps, not a market calendar.
- **Rates:** Independent fitted one-factor Gaussian model r(t)=f0+σ_r²(1−e^(−at))²/(2a²)+x(t), with dx=−ax dt+σ_r dW, f0=3%, a=0.12 and σ_r=1%. With G(u)=Var(integral of the zero-initial OU factor over u), discount is exp(−f0 u−(1−e^(−a u))x(t)/a+[G(t)+G(u)−G(t+u)]/2). This fits the 3% initial curve. Factors use the same synthetic parameters for pricing and scenarios; there is no estimated physical risk premium.
- **Marks:** Joint discounted survival/default factors multiply because the two driving factors are independent. CLN pays scheduled coupons, surviving principal, or fractional recovery of par without coupon accrued on default. CDS pays protection less scheduled and default-accrued premium. Split Gaussian quadrature computes discounted default density and accrual on each remaining coupon interval, using analytic discount and survival factors rather than nested simulations. The OIS payer dirty PV per dollar is current realized overnight growth less the final discount factor and the PV of outstanding periodic fixed coupons. The model assumes one discount/projection curve and no counterparty valuation adjustment.
- **Execution:** Weekly means a decision at every fifth model business-day close, then an unchanged target order at the **following** close. If default is observed first, discard the pending credit/rates rebalance and unwind the existing rates position at that close. Holdings before the next close determine the gap. Bumps move the shared intensity or short-rate state separately. The CDS hedge matches CLN CS01 using the model par-spread Jacobian; the IRS matches combined book DV01. No new five-year maturity is rolled in at each rebalance: the initial co-terminal contracts' remaining maturity runs down. This clean same-maturity comparison excludes rolling basis and execution constraints. Base half-spreads are 2 bp on CDS risky annuity and 0.4 bp on IRS fixed-leg annuity, times traded notional. The mark-to-mid transaction has an equal and opposite cash entry; fees are taken separately.
- **Verification:** Eight tests cover the affine equations, integrated probability, initial par and independent bump checks, Gaussian cash-account identity, exact-transition moments, dated coupon cash flows, quadrature refinement, and no fills before a decision/cancellation during default. Tests and paths are bundled with the report. Findings do not establish executable prices, profitability, robustness to rate/credit correlation or market validation. A useful next trial would preserve these benchmarks while adding non-default spread jumps and a slope factor with multiple hedge tenors.

## Reproduce

Python 3.13.5 and NumPy 2.1.3:

    python -B -m unittest -v
    python -B cir_hedge.py --out replay-check --n 1000

Compare the fresh JSON with results/summary.json and the three CSV path ledgers. The JSON includes base/zero/double cost statistics, seeds, initial risk definitions and paired intervals. No packages beyond NumPy are needed.

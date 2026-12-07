# Credit Derivatives Pricing & Risk
## Steps 1–3: synthetic contract, CDS pricer and hazard bootstrap

Academic portfolio simulation. The reference name and CDS quotes are fictional. No affiliation with UBS, valuation of a live instrument, or ISDA-conformance claim.

### 1. Contract and model specification

| Item | Frozen synthetic convention |
|---|---|
| Currency and name | USD; one fictional senior corporate reference entity, alive at time zero |
| Time and settlement | Time is a year fraction from valuation, not a calendar date. Spot start at 0. Scheduled payments settle at their observation times; default payments settle immediately. No day-count calendar, business-day adjustment, settlement lag, step-in lag, or upfront exchange in the synthetic CDS. |
| CDS periods | Quarterly dates 0.25, 0.50, …, T, with full accrual 0.25; no stubs. Coverage is (0,T]. For default in a period starting at a, the CDS premium accrues by t−a. At a coupon endpoint use the default cash flow in place of the survival coupon (the continuous default law has no endpoint mass). |
| Reference recovery | Fixed at 40% of principal; CDS protection pays the complementary 60%. |
| Discounting | Flat continuously compounded risk-free rate of 3% for the fixture. The engine also supports deterministic piecewise-constant rates; no extrapolation. |
| Hazard | Piecewise constant, risk-neutral, nonnegative, per year. One hazard per interval ending at 1, 3, 5 and 7 years. Changes after a maturity have no effect on its CDS. |
| Note (specification only) | Long a USD 1 million five-year note. Quarterly coupons and principal if alive; 40% recovery of principal at reference default, no accrued note coupon. Issue coupon determined at par in Step 5. |
| Hedge (specification only) | Buy protection on a five-year CDS on the same name. Fixed contractual running coupon and one fixed notional to be sized in Step 6. |
| Exclusions | Default-free note issuer and CDS counterparty; no funding spread, fees, transaction costs, liquidity premia, or stochastic interest rates/recovery. |

Cash flows below are from the position holder's perspective. Unit PVs are USD per USD notional; multiply by notional for dollar PV.

| Event | CDS protection buyer (per 1 notional) | Note holder (per 1 principal) |
|---|---:|---:|
| Coupon date tᵢ, survives | −c × 0.25 | +q × 0.25 |
| Covered reference default at t in a period starting at a | +(1−R) − c(t−a); terminates | +R; terminates |
| Maturity, survives | Last premium only | +1 principal and last coupon |

Conditional on survival at valuation, the hazard definition gives S′(t)=−λ(t)S(t) almost everywhere and S(0)=1, so S(t)=exp(−∫₀ᵗλ(u)du). The default density is λ(t)S(t). A deterministic short rate similarly gives D(t)=exp(−∫₀ᵗr(u)du). S is continuous at each knot and non-increasing because the integrated nonnegative hazard is continuous and non-decreasing. The pricing-measure default probabilities here are not estimates of real-world credit events.

### 2. CDS pricing and the flat-curve benchmark

From discounted expectation the buyer PV is (1−R)B−c(A₀+A_d), where A₀ sums scheduled premium year fractions times D(tᵢ)S(tᵢ), B integrates discounted default density, and A_d is the same default integral weighted by time since the last coupon boundary. Par spread is (1−R)B/(A₀+A_d). See [Richard White, *The Pricing and Risk Management of Credit Default Swaps*, §§3–5](https://quant.opengamma.io/Pricing-and-Risk-Management-of-Credit-Default-Swaps-OpenGamma.pdf) for the reduced-form framework and its market-convention extension.

The implementation partitions each premium period at both curves' knots. On a subinterval starting at x of width w, D(x+u)S(x+u)=D(x)S(x)exp(−ku) with k=r+λ fixed. Thus the contribution to B is λ D(x)S(x) I₀; the contribution to A_d is λ D(x)S(x)[(x−a)I₀+I₁], with I₀=∫₀ʷexp(−ku)du and I₁=∫₀ʷu exp(−ku)du. Their limits at k=0 are w and w²/2; the implementation avoids cancellation near zero.

The independent flat benchmark uses the geometric sum over all payments. Set δ=0.25, p=exp(−kδ), m=T/δ and G=(1−pᵐ)/(1−p). Then A₀=δpG, A_d=λG[1−(1+kδ)p]/k², B=λ(1−pᵐ)/k, with the k=0 limits T, λTδ/2 and λT. High-precision evaluation tests the three legs separately. Continuous premiums instead give par spread (1−R)λ and are checked only as a separate benchmark, not used to generate the quarterly quotes.

### 3. Bootstrap and identification

The calibration data come from independent 16-point Gauss–Legendre integration on each smooth interval with known hazard segments. At each maturity the remaining unknown segment hazard is solved by bisection, holding the earlier calibrated segments fixed. At the synthetic rate, conditional on reaching that segment, raising the intensity moves default earlier in a common quantile coupling. Before maturity, the default-contingent buyer cash-flow PV as a function of default time decreases: protection is discounted more, and cumulative scheduled plus discounted accrued premiums are non-decreasing since rδ<1. Accrual joins continuously to the scheduled premium at coupon dates, and the buyer loses protection after maturity. This explains the nondecreasing buyer residual in the synthetic configuration; the root finder does not assume global uniqueness for arbitrary curve inputs. Inadmissible negative spreads and unbracketed roots are reported, not clipped.

| Tenor | Independent par spread (bp) | Fitted annual hazard | Survival through maturity |
|---:|---:|---:|---:|
| 1y | 60.225469 | 1.0000% | 99.0050% |
| 3y | 79.862866 | 1.5000% | 96.0789% |
| 5y | 94.973092 | 2.0000% | 92.3116% |
| 7y | 108.929129 | 2.5000% | 87.8095% |

- All 4 calibration instruments reprice: max absolute buyer PV **8.56e-14** per USD notional (limit 1e−10); max hazard recovery error **1.46e-13** per year (limit 1e−8).
- Across 8 flat cases, the largest absolute component error was **2.78e-17**. Independent quadrature on the calibrated curve differed by at most **1.42e-13** across all three components. An extra regression tests discount and hazard knots strictly inside coupon periods.
- The 2-year CDS was not calibrated. Its independently computed par spread was **74.962041 bp**; the fitted pricer matched to about 1.9e−11 bp. At a 100 bp fixed coupon, the buyer PV also matched within 4e−15 per USD notional.
- At the fitted curve, J = ∂(par spread)/∂(segment hazard) uses decimal annual rates on both sides. Its smallest singular value was **0.112890**, its 2-norm condition number **6.377**, and its local inverse amplification **8.8582** in the weakest quote direction. The Jacobian is lower triangular because later segments cannot affect earlier contracts. Halving the numerical differentiation step changed its entries by at most 3.5e−12.
- Bumping and refitting in the weakest direction with a **1 bp Euclidean quote shock** produced an **8.8595 bp Euclidean hazard move**, within **0.00184 bp** of the prediction. A similarly normalized parallel shock amplified by **1.6764**. The audit reports both directions, each one-tenor direction, and refinements to 0.5 and 0.1 bp. This is a local diagnostic for this fixture, not evidence that all curves calibrate stably.

[Reproduction commands](README.md#reproduce-everything).

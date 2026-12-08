# V2: unilateral credit risk of the CDS protection seller

This isolated synthetic comparison asks whether protection is still worth its counterparty-risk-free mark when the seller can default. It is **not** a general CVA system or a representation of any actual closeout agreement. The CDS buyer is default-free; the dealer is not the CLN issuer. There is no collateral, portfolio netting, delay, dynamic exposure, stochastic rates, or accounting of the buyer's own default. Recovery is an input sensitivity, not a legal assumption for a real contract.

## Contract and clock model

Take deterministic marginal hazards λ_R (reference), λ_D (dealer) and common intensity γ with 0 ≤ γ ≤ min(λ_R,λ_D) at every knot. The independent clocks have reference-only intensity λ_R−γ, dealer-only intensity λ_D−γ, and common intensity γ. Their first event terminates the trade. The discount factor times both-alive probability is W(t)=D(t)exp[−∫₀ᵗ(λ_R+λ_D−γ)(u)du]. With γ=0 the clocks are independent; nonzero γ preserves both marginal hazards while aligning some defaults.

From the buyer's viewpoint and with c a fixed quarterly running premium:

| Event before maturity | Signed cash from buyer's viewpoint |
|---|---|
| Neither clock event by a coupon date | Scheduled −0.25c while both are alive |
| Reference-only default at t | B(t)=(1−R_R)−c·elapsed year fraction |
| Dealer-only default at t | U(t)−(1−R_D)·max(U(t),0), with U(t) the surviving reference-only contract's dirty continuation mark |
| Common default at t | B(t)−(1−R_D)·max(B(t),0); no continuation claim |

Settlement is immediate. A negative amount is paid in full by the buyer. For dealer-only default, compute U(t) with the original contractual coupon dates, and restore already elapsed accrual to both the next scheduled premium if the reference survives and the accrued amount if it defaults before that date. The signed closeout already contains the elapsed accrual, so it is not paid again. At a common default the protection claim fixes now; it is not valued as a contract continuing beyond the event. Actual contracts may use different rules. For conceptual context see the [BIS discussion of counterparty exposures in CDS](https://www.bis.org/publications/measuring-counterparty-risk-exposures-cds-market).

## Why the deduction equals credit loss here

If the dealer paid both positive replacement and common-event claims in full, stopping the buyer's risk-free-with-respect-to-dealer contract at the dealer event does not change its expectation. For dealer-only default, U(t) is the conditional expected future cash flows given reference survival to t; replacing future flows by their mark follows from conditional expectation. The independent increments of the clocks make that continuation model use the same future marginal reference intensity. For a simultaneous event the full signed reference default payment already fixes at t; it is B(t). All other cash flows are unchanged. Subtract the credit loss only at these respective termination events.

Thus the dealer-only deduction is ∫ W(t)(λ_D−γ)(1−R_D)max(U(t),0)dt, and the common-event deduction is ∫ W(t)γ(1−R_D)max(B(t),0)dt. They are disjoint and each is nonnegative. Both vanish at full dealer recovery; absent dealer hazard, the entire value recovers the previous pricer; no positive exposure implies no deduction. This decomposition assumes these particular closeout rules and a deterministic intensity model.

## Fixed-marginal comparison

For USD 1 million of five-year protection at a 120 bp fixed coupon, reference recovery 40% and base dealer recovery 35%:

| Case | Dealer-only deduction | Common-event deduction | Buyer PV |
|---|---:|---:|---:|
| Default-free seller | 0.00 | 0.00 | 4,796.70 |
| Independent reference and seller | 205.08 | 0.00 | 4,591.63 |
| Shared clock with the same marginals | 140.82 | 9,545.03 | −4,889.15 |
| Shared clock; full seller recovery | 0.00 | 0.00 | 4,796.70 |

Values in USD. Common dependence can increase the chance that a protection payment is impaired precisely when needed. The example changes only the split of marginal intensity into individual and common clocks, not the marginal reference curve or fixed coupon. It is an illustrative sensitivity, not an estimated dealer/reference correlation.

The audit compares the deduction method with direct integration of each stopped signed cash flow and the surviving premiums. Its maximum observed discrepancy is 8.94e-17 per unit notional. Under flat rate r, constant hazards, and zero running coupon, let A(k,L)=(1−exp(−kL))/k (with continuous limit at k=0), k_R=r+λ_R and k_J=r+λ_R+λ_D−γ. Then U(t)=(1−R_R)λ_R A(k_R,T−t). Direct integration of its exponential terms gives the dealer-only deduction
`(1−R_D)(λ_D−γ)(1−R_R)λ_R [A(k_J,T)−exp(−k_R T)A(k_J−k_R,T)]/k_R`
for the nonzero benchmark k_R; the common deduction is
`(1−R_D)γ(1−R_R) A(k_J,T)`.
Both agree with the numerical implementation within 4.34e-19 per unit. Adaptive Gauss comparisons refine on sign-change kinks, but the reported discrepancies are numerical checks, not certified bounds for arbitrary stress inputs.

Regenerate `results/v2_cds_counterparty.json` with `python -B python/v2_cds_counterparty.py results/v2_cds_counterparty.json`.

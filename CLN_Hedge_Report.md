# Credit-linked note and paired CDS hedge: Steps 5–6

All amounts are synthetic USD at the same valuation time. The note issuer and CDS counterparty are assumed default-free. The Step 1 quarterly conventions, Step 3 fitted curve and 40% reference recovery are frozen. This is not a security recommendation, a live valuation, or a probability-weighted risk estimate. The external ISDA converter tests in Step 4 are separate from this synthetic experiment.

## Step 5: note price and independent checks

For notional N, fixed annual coupon q and maturity T=5, the cash-flow expectation is V=N(qA0 + D(T)S(T) + RB). Here A0 is the discounted scheduled coupon annuity conditional on survival, and B is the discounted reference-default probability. The note pays no accrued coupon on default. Solving V=N sets q=[1−D(T)S(T)−RB]/A0 = **3.968839%**. The USD 1,000,000 note reprices to par. Independent flat-hazard and default-free bond prices agree to within **USD 1.16e-10**.

| Segment (years) | Annual hazard | Default in segment conditional on entering alive | Cumulative default by end |
|:--|--:|--:|--:|
| 0–1 | 1.0000% | 0.9950% | 0.9950% |
| 1–3 | 1.5000% | 2.9554% | 3.9211% |
| 3–5 | 2.0000% | 3.9211% | 7.6884% |
| 5–7 | 2.5000% | 4.8771% | 12.1905% |

The expected undiscounted principal loss over five years is N(1−R)[1−S(5)] = **USD 46,130.19**. Integration of the undiscounted default density reproduces it. This is an expected principal loss under the assumed pricing measure, not the note’s market value or expected real-world loss.

## Step 6: one fixed hedge, same shocks

Buy **USD 1,008,239.36** of protection on a same-name five-year CDS at the baseline par running coupon of **94.973092 bp**. Central parallel bumps of 1, 0.5 and 0.25 bp produce essentially the same sizing (maximum difference below one cent). The 0.25 bp fit uses note sensitivity **−USD 450.92/bp** and CDS sensitivity **+USD 447.23/bp per million of protection**. Set h=−note sensitivity / CDS unit sensitivity, then freeze the note and CDS coupons and the hedge notional. Net the CDS entry mark against a cash balance; it is effectively zero here because the CDS starts at par.

For each shock, rebootstrap once and value both portfolios using that same curve; no passage of time, funding, or rebalancing. If C is per USD of protection, subtracting the portfolio changes gives hedged P&L − unhedged P&L = h(C_shock−C_base). The net first-order twist prediction is the dot product of the quote shock and net bucket sensitivities. The reported linear residual is full revaluation minus that prediction.

| Scenario | Note P&L | CDS contribution | Hedged P&L |
|:--|--:|--:|--:|
| parallel_+25bp | -11160.92 | 11160.93 | 0.0158 |
| parallel_-25bp | 11386.58 | -11386.56 | 0.0162 |
| parallel_+50bp | -22100.73 | 22100.80 | 0.0627 |
| steepener | -4509.16 | 4509.20 | 0.0362 |
| flattener | 4509.17 | -4509.18 | -0.0097 |
| curvature | 4527.43 | -4527.43 | 0.0071 |
| Immediate covered reference default | -600000.00 | 604943.62 | 4943.62 |

- The same-name, same-maturity hedge removes nearly all spread risk **in these assumptions**. It shares protection and premium cash-flow structure with the note. At flat rate r, differentiating D(t)S(t) and integrating gives D(T)S(T)=1−rI−B, where I=∫D(t)S(t)dt. The sum of one note and one unit CDS is then 1+(q−c)A0−rI−cAd. Continuous premiums and note coupons with q−c=r would cancel exactly. Quarterly payments and CDS accrual on default leave a small residual; the fitted hedge is not an exact cash-flow replication.
- The residual under parallel moves has both an even (curvature) and a possible odd component (finite-bump sizing). Halving the shock from 1 bp to 0.125 bp cuts the even component by a factor of approximately 4 at each halving. The twists retain small nonzero exposure; the flattener turns an unhedged gain into a roughly one-cent hedged loss. Shocking only the seven-year quote has no effect on these five-year positions.
- Immediate covered default is priced from settlement, not from a spread-sensitivity extrapolation. The note pays USD 400,000 recovery and the CDS pays USD 604,943.62 protection. Accrued CDS premium is included in the formula and is zero at 0+; nonzero elapsed accrual reduces the protection buyer’s net settlement. At time zero the hedge over-offsets the USD 600,000 principal jump by about USD 4,944.
- All 18 priced spread scenarios reconcile within USD 0.0000001. One deliberately inadmissible positive-quote stress is flagged (3-year quote below the attainable minimum); it is neither clipped nor priced. The CSV reports absolute-move reduction, increased losses, and the linear prediction alongside each priced scenario. This deterministic experiment says nothing about scenario likelihood, basis, liquidity or issuer/counterparty risk.

[Reproduction commands](README.md#reproduce-everything).

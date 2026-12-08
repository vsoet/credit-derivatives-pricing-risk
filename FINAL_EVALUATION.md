# Final portfolio evaluation

The project compares a fictional USD 1 million five-year credit-linked note with the same note plus one fixed five-year single-name CDS hedge. It asks which risks that hedge removes **under the stated model**. The historical USD converter is independently tested, but is not used for these synthetic portfolio marks.

## Frozen baseline and evidence

| Input or result | Value | Evidence |
|---|---:|---|
| Discounting and recovery | 3% flat continuously compounded; 40% reference recovery | [Baseline audit](results/closeout.json) |
| Synthetic 1/3/5/7-year quotes, bp | 60.225469 / 79.862866 / 94.973092 / 108.929129 | [Calibration audit](results/steps_1_to_3.json), curve |
| Calibrated hazard rates, per year | 1.0% / 1.5% / 2.0% / 2.5% | [Calibration audit](results/steps_1_to_3.json), curve |
| Note principal; fixed par coupon | USD 1,000,000; 3.968839% | [Note audit](results/steps_5_to_6.json), note initial PV and issue coupon |
| Fixed CDS coupon and protection | 94.973092 bp; USD 1,008,239.36 bought | [Note audit](results/steps_5_to_6.json), hedge sizing (0.25 bp) |
| Issuer and CDS counterparty | Assumed default-free | [Contract and model](MODEL_AND_CALIBRATION.md) |
| +50 bp parallel spread move | USD −22,100.73 note; USD +0.062699 hedged | [Original scenario CSV](results/step_6_scenarios.csv), parallel_+50bp |

Coupons and notional stay fixed; a cash position offsets the initial CDS mark. For same-date shocks cash is unchanged; for a default jump any cash position cancels between the pre-default mark and settlement at the same instant. Positive P&L is a gain to the long-note/protection-buyer portfolio. Rates are annual decimal rates except where explicitly shown as percentages or basis points. All dollar P&Ls are USD.

## Independent validation

The [synthetic model and calibration](MODEL_AND_CALIBRATION.md) derive the CDS legs from expected cash flows and compare them with closed forms and independent quadrature. The well-conditioned fixture reprices to 8.56e-14 per dollar notional, with a 2-year out-of-fit check. The smallest singular value of the quote-to-hazard Jacobian is 0.112890, so its differentiable local inverse amplifies the most sensitive quote direction by 8.8582 in Euclidean norm. A stress with nonnegative quotes nevertheless has no admissible 3-year hazard (the quote is below the attainable minimum at zero additional hazard); it is recorded, not clipped. The [note validation](CLN_Hedge_Report.md) checks par, flat-hazard and default-free marks, and computes undiscounted five-year expected principal loss independently.

The [historical June 21 reconciliation](https://github.com/vsoet/credit-derivatives-pricing-risk/blob/ac7fffe64d5a7d208038438b9b77916cb4231bc7/results/step_4_isda.md) and [June 22 second-date benchmark](https://github.com/vsoet/credit-derivatives-pricing-risk/blob/ac7fffe64d5a7d208038438b9b77916cb4231bc7/results/isda_usd_second_date.md) apply exact date/day-count gates and 1e-8 amount tolerance per dollar notional to the separate converter. They test historical dated USD cases only, not general ISDA conformance. The new portfolio stress marks were also checked against separately integrated cash flows.

## Why the spread hedge is close but not exact

Write I for the integral of DS over [0,T], A0 for the scheduled annuity, Ad for the default-accrual annuity, and B for the discounted default probability. With a flat rate r, integrating (DS)' = −(r+λ)DS gives DS(T)=1−rI−B. The unit note has value qA0+DS(T)+RB; one unit of bought CDS protection has value (1−R)B−c(A0+Ad). Their sum is **1+(q−c)A0−rI−cAd**. The default legs sum to a unit payment; scheduled coupon timing and accrual do not exactly offset. Continuous premiums on both contracts with q−c=r would instead give exact replication at unit notional. Our quarterly hedge is sized from the derivative of value, not from a contractual identity. At 40% recovery, its extra protection notional alone creates USD 4,943.62 of excess settlement at time zero.

The [original scenario table](results/step_6_scenarios.csv) includes 18 priced parallel and curve shocks, full bucket predictions, and one flagged inadmissible case. Under the steepener the hedge leaves +USD 0.0362 vs +USD 0.0229 from linear buckets; under the flattener it leaves −USD 0.0097 vs −USD 0.0229 linear. Those roughly 1.3-cent differences are second-order and higher repricing effects. Halving parallel shocks reduces the even P&L residual by factors 3.9999, 4.0000 and 4.0006, separating curvature from any small odd component due to finite-bump sizing. The 7-year quote alone does not affect either five-year position.

## Rate, recovery and combined stresses

The same shocked curve feeds both portfolios. Under fixed-hazard rate shocks, only discounting changes. Under refit rate shocks, the bumped discount curve is used to refit the unchanged par quotes. The 5-year CDS is then nearly par because its fixed coupon equals that unshocked quote; the note's future cash flows remain exposed to discounting. A recovery settlement shock changes both payoff fractions while fixing hazard. A calibration-recovery shock instead refits hazard at the original quotes under a different fitting assumption, but values both contracts at the original settlement recovery. These are different controlled experiments, not alternative names for the same shock.

| Stress | Note P&L | CDS contribution | Hedged P&L |
|---|---:|---:|---:|
| Parallel +25 bp | -11,160.92 | 11,160.93 | 0.02 |
| Rates +100 bp, fixed hazard | -43,913.01 | -80.94 | -43,993.94 |
| Rates −100 bp, fixed hazard | 46,076.18 | 84.77 | 46,160.95 |
| Rates +100 bp, refit | -43,992.75 | 0.00 | -43,992.75 |
| Rates −100 bp, refit | 46,162.19 | 0.00 | 46,162.19 |
| Settlement recovery 50%, fixed hazard | 7,079.20 | -7,137.53 | -58.33 |
| Settlement recovery 30%, fixed hazard | -7,079.20 | 7,137.53 | 58.33 |
| Calibration recovery 50%, refit | -8,507.82 | 8,507.83 | 0.01 |
| Calibration recovery 30%, refit | 6,147.29 | -6,147.29 | 0.00 |
| Spreads +25 bp and rates +100 bp, refit | -54,443.79 | 10,884.12 | -43,559.67 |

- **Rate exposure dominates.** A +100 bp rate move with refit leaves about USD 43,993 of hedged loss. With fixed hazard the CDS itself loses USD 80.94, increasing the note loss. A credit-spread hedge is not a rates hedge.
- **Settlement recovery changes payoff directly.** At fixed hazard a +10 percentage-point recovery change gives ΔΠ = (N−h)BΔR = −USD 58.33: the CDS has slightly more notional than the note. Recovery-driven hazard refits alone leave at most about two cents in the shown cases.
- **Combined shock is not additive.** The combined hedge loss is USD 43,559.67, USD 433.06 less loss than the sum of its two standalone shocks under the same refit convention. The interaction combines +USD 709.88 from note repricing and −USD 276.82 from the CDS; with the changed discount curve, the spread move does not have the original dollar sensitivity. This is a measured finite-shock interaction, not a cross-Greek estimate.
- Every priced row reconciles as hedged P&L minus note P&L equals hedge P&L; the CSV includes signed contribution, absolute-move reduction and loss-widening flags. The flat-rate settlement recovery shift and combined comparison are deliberately separate. No scenario probabilities are assigned.

## Reference default: compare to the live mark at settlement

| Event | Live note | Live CDS position | Note recovery | CDS protection | CDS accrued premium | Hedged jump P&L |
|---|---:|---:|---:|---:|---:|---:|
| At 0+ | 1,000,000.00 | -0.00 | 400,000.00 | 604,943.62 | 0.00 | 4,943.62 |
| Mid-first quarter (0.125 y) | 1,004,511.27 | -757.32 | 400,000.00 | 604,943.62 | -1,196.95 | -7.27 |

The mid-quarter case is a jump from a **conditional live dirty mark at the same date**, not total P&L since issuance. At t=0.125, the original premium period has already accrued 0.125 year; the buyer owes h × 0.0094973092 × 0.125 = USD 1,196.95. Add elapsed accrual to both the live CDS scheduled premium upon reaching the first coupon and its default accrual if default occurs before that coupon, weighted by the corresponding discounted survival/default probabilities. The note earns its full scheduled coupon only upon surviving the first coupon date and pays no accrual on default. Thus the live combined mark is USD 1,003,753.94 and net settlement is USD 1,003,746.67, a USD 7.27 loss. This differs from the USD 4,943.62 gain at 0+ because **both the live mark and the cash settlement change**.

[Full signed audit](results/closeout.json) · [Expanded stress CSV](results/closeout_stresses.csv) · [Reproduce](README.md#reproduce-everything)

## Boundaries

No claim about issuer or counterparty default, real-world loss probabilities, execution, basis, funding, liquidity or stochastic trading is needed to close the project. Those require a new model and evidence. The results constrain only the tests and assumptions stated here.

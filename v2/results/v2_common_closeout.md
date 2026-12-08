# When a CDS reference name and its dealer default together

This short-horizon conditional research example extends [netting with
delayed variation margin](v2_netting.md). It separates three risks: the
dealer fails while the reference is alive; a reference credit event has
happened but cash is still unpaid; or the same shock triggers both events.
A previous claim does not enter close-out if it has already been paid.
No legal interpretation of an actual master agreement is made here.

## Event convention

Use three independent exponential clocks with annual intensities
lambda_R - mu, lambda_D - mu, and mu. The reference defaults on its own or
the common clock; likewise the dealer. Increasing mu leaves marginal
hazards fixed. While both are alive, first events have total rate
a = lambda_R + lambda_D - mu. Over one business day of width b, the
probability of a first shared event is mu times the integral of exp(-a t).
For a first reference-only event at time t within a day, the dealer
subsequently defaults in that day with probability 1 - exp(-lambda_D(b-t)),
including the still-live common clock. Integrating this is not the same
as tying two events that merely fall in the same daily bucket. The
remaining no-dealer-default mass is carried into subsequent days together
with the originating reference day so collection status is known.

All event probabilities are integrated continuously. Cash claims are
evaluated on the end-of-day bucket grid; the study ends before any
scheduled coupon payment. At dealer default, live trades have dirty no-
counterparty-risk continuation values. A defaulted reference pays
signed (loss given default less running accrued coupon) times notional
if its settlement has not already occurred. Dealer default takes
priority over same-day settlement. Other reference events after dealer
close-out are not tracked. One name is defaultable within the exposure
experiment; the second name, in the cross-reference case, is taken as
alive and contributes only its continuation value. The study does not
claim a full joint market valuation.

Positive signed claims must be summed first within each declared set.
Negative trades in separate sets cannot offset them. The single-set
example optionally has $10,000 cash already held; it is a fixed
assumption rather than the result of a margin strategy. The dealer-credit
loss is 60% of the positive unsecured balance, discounted at 3%.

## 24 business days, synthetic USD

Bought $1m five-year protection and sold $750k at the same running
coupon. The same-name comparison changes only which name is referenced
by the sold protection, along with that name's applicable hazard curve.
Dealer and main reference marginal default probabilities are 0.237812%
and 0.332778%, respectively, throughout. Three-business-day cash settlement:

| Case, single eligible netting set with $10k cash held | No shared hazard | 1.25% shared annual hazard |
| --- | ---: | ---: |
| Offsetting trade references a different name | 42.90 | 436.51 |
| Offsetting trade references the defaulting name | 2.30 | 100.70 |

The different-name hedge retains continuation value instead of generating
an offsetting default claim. In that case the shared-event contribution is
$414.99 of the modeled $436.51. The 10-day cash lag raises the total to
$436.88 because more earlier reference claims are unpaid; the shared-event
component is unchanged. Exact opposite positions in the same set cancel
all modeled exposures, including shared events. If split into legally
separate sets, this perfect notional/contract match still has $459.76 of
probability-weighted buyer-side dealer loss in the example.

This experiment quantifies sensitivity to assumptions about joint events
and claim eligibility. It is not calibrated CVA or a forecast. In
particular there are no settlement disputes, maturity stubs, bilateral
own-default effects, post-dealer risk during a margin period, or
historical default data. [Audit](v2_common_closeout.json).

```sh
python -B -m unittest discover -s python -p test_v2_common_closeout.py
python -B python/v2_common_closeout.py v2_common_closeout_example.json
```

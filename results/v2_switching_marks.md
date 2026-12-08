# Challenge: transition-aware CDS marks

The [dealer wrong-way study](v2_netting_risk.md) repriced remaining CDS cash
flows assuming the observed hazard regime would last until maturity. This
challenge instead values the continuation in the same two-state Markov
model used to generate exposure scenarios. It leaves each joint dealer
default probability and path weight unchanged. Same netting, margin,
recovery and close-out time apply.

For state s on day d, q is the probability of the next state being stressed.
At a transition boundary, q is 0.20 from calm or 0.75 from stress. On other
days q is 0 or 1, so the state persists. Take transitions every six business
days through maturity and use current-state constant hazard h within each
business-day interval. If its length is b, the accrued fraction at the
start is a, the running coupon is c, and risk-free rate is r, a buyer mark
is computed backwards:

    V[d,s] = h ((1-R) I0 - c (a I0 + I1))
             + exp(-(r+h)b) ((1-q) V[d+1,0] + q V[d+1,1] - coupon_due)
    Ik = integral_0^b u^k exp(-(r+h)u) du.

The last-day continuation is zero. A coupon on a payment date is included at
the end of the previous day, not charged again in the current mark. With
switching disabled the method matches the continuous flat-hazard CDS
formula; equal hazards make switching irrelevant. A short one-switch Markov
case also matches independently priced piecewise hazard cash flows.

## Five-day close-out, USD

| Mark convention | Net + VM loss, independent | Net + VM loss, dependent | Increment due to dependence |
| --- | ---: | ---: | ---: |
| Frozen regime, original coupons | 27.32 | 29.91 | 2.58 |
| Transition-aware, original coupons | 13.08 | 13.37 | 0.29 |
| Transition-aware, matched trade-by-trade day-zero PV | 5.27 | 5.59 | 0.32 |

Same-coupon clean book PV changes from $5,935 to $70,176, so the simple
comparison mixes valuation level and state sensitivity. The third arm
matches each original clean PV to within $0.0000001 by changing the two
research coupons to 197.8595 and 135.4569 bp using coupon-PV linearity.
This is a matched initial mark sensitivity, not a comparison of identical
contracts or a calibration to a quote surface. The positive dependence
increment survives, but is much smaller in both transition-aware arms.
The matched arm never reaches the receive-only cash margin threshold in
this five-day experiment; its net-only and net-with-VM numbers coincide.

The entire comparison conditions on reference survival over the exposure
horizon. The thresholds and transition law are synthetic, no common reference
credit event is settled here, and these are not market CVA estimates.
See the [audit](v2_switching_marks.json) for all 18 policy/lag/model rows.

```sh
python -B -m unittest discover -s python -p test_v2_switching_marks.py
python -B python/v2_switching_marks.py v2_switching_marks_example.json
```

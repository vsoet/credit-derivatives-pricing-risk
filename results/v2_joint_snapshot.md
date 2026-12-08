# Pairing point-in-time USD credit quotes and discount curves

This source-only intake check joins the [quote ledger](v2_asof_ledger.md)
and a separately delivered [USD SOFR OIS discount-factor history](../data/v2_asof_discount_example.json)
on the same decision clock. It never creates an OIS curve from an overnight
fix. Curves must be complete whole snapshots with explicit source,
observation, delivery, origin, units, and quality. Discount factors are
positive dimensionless ratios with unit anchor at the valuation date.
The UTC-day anchor is explicit for this demo; a different market valuation
day policy needs its own adapter. Exact observed knots are preserved and
log-linear interpolation is only allowed between supplied knots. Negative
forward rates are not ruled out by the validator. CDS PV is not computed.

Only the configured source is used. No newer receipt, stale observation,
ambiguous latest snapshot, invalid schema, or inadequate horizon silently
falls back to an older curve. The fixture requires a three-calendar-day
buffer past stated maturity; this conservative screen is not a substitute
for actual contract cash flow and holiday calculations. Quote types and
dates must still pass pricing-convention validation separately.

| UTC decision | Credit roster complete | Discount curve | Both ready |
| --- | --- | --- | --- |
| 10:00 train | Yes | Ready | Yes |
| 10:20 validation | Yes | Too short; ends at maturity | No |
| 10:40 test | No | Too short | No |
| 11:00 test | No | Stale | No |
| 11:20 test | No | Overnight fix is not a discount curve | No |
| 11:25 test | Yes | Newly delivered full curve | Yes |

One complete quote panel was rejected because its discount curve did not
cover the required dates. Two of six decisions pass both checks. No market
data were acquired. The output records hashes of all three input files
including the exact replay decision plan and reports missing-data reasons.
The results demonstrate an intake guard, not estimates of fill probability,
trading returns, or actual data availability from a vendor.

```sh
python -B -m unittest discover -s python -p test_v2_joint_snapshot.py
python -B python/v2_joint_snapshot.py data/v2_asof_quotes_example.csv data/v2_asof_plan_example.json data/v2_asof_discount_example.json --out joint_demo.json
```

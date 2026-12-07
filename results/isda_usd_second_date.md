# Second-date USD SOFR reference check

The unchanged dated converter passed all eight frozen rows from the official [June 22, 2022 USD SOFR grid](https://www.cdsmodel.com/rfr-test-grids.html). The maximum discrepancy was **1.43e-16 per unit notional** (rounded conservatively), below the **1e-8** gate. Step-in, settlement dates and accrued day counts matched exactly. This is a held-out date/curve check of the existing spread-to-upfront path, not a full-model or live-trade claim.

## Selection and what changed

Use the same rule as the first-date validation, fixed before model comparison: shortest and longest grid maturities (June 20, 2023 and June 20, 2032), crossed with 10/1000 bp conventional spreads and 100/500 bp fixed running coupons at 40% recovery. Rows: **4, 598, 601, 1195, 5974, 6568, 6571, 7165**. The data fixture records the archive link and checksum and the exact source cells for the selected numeric cases and the 19 OIS inputs; it does not include the workbook. Fractions numerically indistinguishable from 2 accrued days in the workbook are stored as the exact integer.

| Trade date | SOFR spot (T+2 business days) | CDS step-in (T+1 calendar day) | Cash settlement (T+3 business days) | ACT/360 accrued days |
|---|---|---|---|---:|
| June 21, 2022 | June 23 | June 22 | June 24 | 1 |
| June 22, 2022 | June 24 | June 23 | June 27 | 2 |

The second settlement crosses a weekend. The June 20 Juneteenth holiday rolls the accrual boundary to June 21; retaining the same discount curve but replacing the CDS NYM calendar with weekdays-only changes the first accrual boundary to June 20 and yields **3** days for the second date.

## Residuals

| Field | Max absolute error per unit notional |
|---|---:|
| upfront | 1.2490e-16 |
| cash | 1.2224e-16 |
| price | 1.4211e-16 |
| accrued | 5.1739e-17 |

For clean price, divide reported price points by 100 before comparison. For USD cash and accrued, divide by the workbook's USD 10 million notional. The largest OIS par repricing difference was 4.6838e-16 in annual decimal rate units. All signed residuals are in `results/isda_usd_second_date.json`.

[Reproduction commands](../README.md#reproduce-everything).

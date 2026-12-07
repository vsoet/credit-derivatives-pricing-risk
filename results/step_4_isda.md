# Step 4: USD SOFR reference reconciliation

**Pass for all eight selected cases.** This validates the separate dated USD converter in `python/isda_usd.py` against one historical official workbook. It does not establish general ISDA compliance or convert the synthetic Step 1–3 engine to market conventions.

## Selection and source

The official [June 21, 2022 USD SOFR grid](https://www.cdsmodel.com/rfr-test-grids.html) was used without fitting to expected outputs. The manifest in `data/isda_usd_20220621.json` freezes the archive SHA-256, workbook/row IDs, the small set of expected reference values and the OIS inputs. Select the Cartesian product of the shortest and longest maturity, lowest and highest conventional spread, and 100 and 500 bp fixed coupon, at 40% recovery. The workbook uses USD 10 million of notional. Each row exercises the New York holiday boundary on June 20, 2022. The workbook's accrued-day outputs have floating-point representation noise around 1; the fixture stores the exact integer after normalizing that noise.

## Conventions and reasoning

1. **Build the discount curve from the official OIS inputs.** The [2022 RFR curve specification, §§3.2.1–3.2.2](https://www.cdsmodel.com/assets/cds-model/docs/RFR%20Interest%20Rate%20Curve%20Specification%20-%206%20Currencies%20%28August%209%2C%202022%29.pdf) defines USD spot as T+2 business days under NYM, ACT/360 accrual, annual payments and modified-following adjustments. Intermediate payments roll backward from the unadjusted swap maturity before each date is adjusted. Discount factors are log-linearly interpolated. Using spot-discounted factors, the overnight floating leg telescopes to 1−D(spot,maturity), and the fixed leg is the par quote times its discounted accrual sum. These equations determine the 19 nodes, starting at 1M. The first forward rate also extends back from spot to trade; divide every spot-basis discount factor by the spot-basis factor at trade. The audit independently recomputes each par swap rate from the resulting discount factors; the maximum absolute rate residual is 7.67e-16.
2. **Build distinct CDS dates.** Step-in is T+1 calendar day and settle is T+3 NYM business days. Quarter dates are the unadjusted 20ths of March, June, September and December and payments are rolled following. The initial accrual boundary is the latest adjusted quarter date on or before step-in. The last accrual end is unadjusted maturity +1 day; scheduled credit observations are accrual end minus one day. Accrual on default is integrated over each intersecting protection period with the historical half-day bias, split where discount forwards change. Protection ends on unadjusted maturity; loss given default is 1−R. See the [converter specification](https://www.cdsmodel.com/assets/cds-model/docs/ISDA%20Standard%20CDS%20Contract%20Converter%20Specification%20-%20Sept%204%2C%202009.pdf), [current fee settings for the applicable NYM override](https://www.cdsmodel.com/fee-computations.html) and [White, §§5.3–5.4 and Appendix A](https://quant.opengamma.io/Pricing-and-Risk-Management-of-Credit-Default-Swaps-OpenGamma.pdf). The historical bias is a convention for this reference reproduction, not part of the idealized synthetic quarterly engine.
3. **Convert the conventional spread to clean upfront.** Solve for a constant hazard such that, using the quoted spread as the running coupon, the clean buyer PV is zero. Then hold the hazard fixed and reprice at the contract coupon. Divide the trade-date dirty buyer PV by the settlement discount factor to obtain settlement cash per unit notional, positive when the protection buyer pays cash. Add ACT/360 accrued premium to settlement cash for clean upfront, and use clean price points = 100 × (1−clean upfront). This conventional quote uses a separate one-contract constant hazard; it is not the multi-tenor synthetic fixture's calibrated curve.

## Numerical results

In all cases, **step-in is June 22** and **cash settlement is June 24, 2022**. The holiday-adjusted accrual boundary is June 21, yielding one day of accrued premium. Repricing with weekdays only for CDS dates changes that boundary to June 20 and gives two accrued days, doubling accrued premium.

| Grid row | Maturity | Coupon (bp) | Spread (bp) | Clean upfront (% notional) | Clean price (points) | Accrued (USD) | Cash settlement (USD) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 4 | 2023-06-20 | 100 | 10 | -0.89319215 | 100.89319215 | 277.78 | -89596.99 |
| 598 | 2023-06-20 | 100 | 1000 | 8.23545589 | 91.76454411 | 277.78 | 823267.81 |
| 601 | 2023-06-20 | 500 | 10 | -4.86293507 | 104.86293507 | 1388.89 | -487682.40 |
| 1195 | 2023-06-20 | 500 | 1000 | 4.57525327 | 95.42474673 | 1388.89 | 456136.44 |
| 5974 | 2032-06-20 | 100 | 10 | -7.77342066 | 107.77342066 | 277.78 | -777619.84 |
| 6568 | 2032-06-20 | 100 | 1000 | 39.40894210 | 60.59105790 | 277.78 | 3940616.43 |
| 6571 | 2032-06-20 | 500 | 10 | -42.32195693 | 142.32195693 | 1388.89 | -4233584.58 |
| 7165 | 2032-06-20 | 500 | 1000 | 21.89385672 | 78.10614328 | 1388.89 | 2187996.78 |

All step-in dates, settlement dates and accrued-day counts agree exactly. Maximum absolute amount discrepancies per unit notional were **1.11e-16** for upfront, **2.84e-16** for clean price converted from points, **2.07e-17** for accrual, and **1.40e-16** for cash. The gate is 1e−8 in each unit-notional field. The saved audit provides each case's signed errors; small platform-dependent floating-point variations are possible.

[Reproduction commands](../README.md#reproduce-everything).

The audit is offline and requires no Excel installation, proprietary model executable or pricing service. This is a selected spread-to-upfront reference check for one USD grid; broader dates, reverse spread conversion, extra currencies, post-event trades and any production claim are outside scope.

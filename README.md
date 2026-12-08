# Credit Derivatives Pricing & Risk

**Live browser sandbox:** [edit CDS curves, stress the hedge, and explore tranche losses](https://vsoet.github.io/credit-derivatives-pricing-risk/sandbox/).

**Research extensions:** [CIR/SOFR hedging, copula baskets and CDS CVA](https://vsoet.github.io/credit-derivatives-pricing-risk/research/) · [source and tests](research/).

**V2 research release:** [synthetic examples, downloads and results](https://vsoet.github.io/credit-derivatives-pricing-risk/v2/) · [V2 source and reproduction](v2/).

How much of a five-year credit-linked note's risk can one credit default swap hedge? This project prices the CDS, infers a risk-neutral default curve from synthetic quotes, then prices and hedges a USD 1 million note. A 25 bp spread widening costs the unhedged note about USD 11,161. The fixed CDS hedge reduces that move to roughly two cents, while an immediate reference default leaves about USD 4,944 of hedged P&L.

**Start here:** [Note and hedge results](CLN_Hedge_Report.md) · [Model and calibration](MODEL_AND_CALIBRATION.md) · [Reproduce the experiments](#reproduce-everything)

**Final evaluation:** [Frozen baseline, all stress cases, and limits](FINAL_EVALUATION.md) · [Live project page](https://vsoet.github.io/credit-derivatives-pricing-risk/)

## What the experiments found

| Check | Result |
|---|---:|
| Quarterly CDS pricing vs. independent flat-curve formulas | 8 cases; max component error 2.78 × 10⁻¹⁷ |
| Four-node hazard calibration | Max absolute PV error 8.56 × 10⁻¹⁴ per dollar of notional |
| Independent 2-year CDS, excluded from calibration | 74.962041 bp par spread |
| Dated USD SOFR converter | 16/16 selected ISDA/S&P Global cases passed across two trade dates, including holiday and weekend boundaries |
| Five-year synthetic CLN at par | USD 1,000,000 principal at a **3.968839%** annual coupon |
| Fixed five-year CDS hedge | **USD 1,008,239.36** bought protection |
| +25 bp parallel spread shock | **−USD 11,160.92 unhedged; +USD 0.02 hedged** |
| Immediate covered reference default | **−USD 600,000.00 unhedged; +USD 4,943.62 hedged** |
| +100 bp rate shock, hazard curve refitted | **−USD 43,992.75 hedged** |
| Default halfway through the first quarter, versus same-date live marks | **−USD 7.27 hedged**, including USD 1,196.95 of CDS accrued premium |

The same-name, same-maturity CDS almost neutralizes spread sensitivity under these assumptions. It does **not** exactly replicate the note’s cash flows: the sensitivity-sized hedge over-offsets the immediate default loss. The [paired scenario CSV](results/step_6_scenarios.csv) separates the note P&L, CDS contribution and hedged P&L on every row.

## Six milestones

### 1. Specify the contracts and pricing model

One fictional USD reference name, 40% fixed reference recovery, deterministic discounting (flat 3% for the synthetic fixture), and nonnegative piecewise-constant risk-neutral hazard. Synthetic cash flows use aligned quarterly accrual, immediate default settlement, and no calendar conventions. The CDS buyer pays scheduled and default-accrued premium and receives loss given default; the note pays scheduled coupons and principal on survival or recovery of principal on default, without accrued coupon. The note issuer and CDS counterparty are assumed default-free. See the [full synthetic specification and cash-flow table](MODEL_AND_CALIBRATION.md).

With intensity λ and short rate r, survival is S(t) = exp(−∫₀ᵗ λ(u) du) and discounting is D(t) = exp(−∫₀ᵗ r(u) du). These follow from the linear differential equations for survival and discounting with initial value 1. The risk-neutral default density is λ(t)S(t), not a real-world default forecast.

### 2. Derive and check quarterly CDS pricing

Let A₀ = Σᵢ αᵢD(tᵢ)S(tᵢ), let B = ∫₀ᵀ D(t)λ(t)S(t) dt, and let A_d be that same default integral weighted by accrued time since the preceding coupon boundary. For recovery R and running coupon c, the protection buyer’s PV per dollar notional is (1−R)B−c(A₀+A_d). Setting it to zero gives the par spread. The implementation splits each accrual period at both curves’ knots and integrates the constant-rate exponential and its first moment. Independent geometric-sum formulas check all three components separately, including zero hazard and the r+λ→0 limit. [Derivation and flat benchmark](MODEL_AND_CALIBRATION.md) · [Audit](results/steps_1_to_3.json).

### 3. Bootstrap and diagnose identification

Generate 1-, 3-, 5-, and 7-year par spreads independently by quadrature from known hazards (1.0%, 1.5%, 2.0%, and 2.5% per year). Solve sequentially for each segment; cash flows of a contract ending at T depend only on the curve through T. The maximum recovery error was 1.46 × 10⁻¹³ per year. The 2-year contract is an independent, out-of-fit check on behavior inside a segment.

For J = ∂(par spreads)/∂(segment hazards), both axes use decimal annual rates. The smallest singular value is 0.112890, so the local inverse sensitivity in the most amplified direction is 1/σ_min ≈ 8.858. A 1 bp Euclidean quote-vector bump in that direction gave an 8.8595 bp hazard-vector move, within 0.00184 bp of the prediction. Repricing alone does not establish identification. [Calibration and numerical details](MODEL_AND_CALIBRATION.md) · [Full audit](results/steps_1_to_3.json).

### 4. Reconcile selected historical ISDA cases

A **separate dated USD converter** bootstraps discount factors from 19 SOFR OIS inputs and converts a conventional spread to upfront using a single-contract constant hazard. The eight cases from the [official June 21, 2022 USD SOFR grid](https://www.cdsmodel.com/rfr-test-grids.html) cover one- and ten-year maturities, two spreads and two running coupons. Step-in dates, cash settlement dates and accrued-day counts matched exactly; the maximum normalized amount error was below 3 × 10⁻¹⁶ against a 10⁻⁸ gate. This is a narrow historical regression, not a general ISDA compliance claim. [Conventions and row-by-row results](results/step_4_isda.md) · [Audit](results/step_4_isda.json).

### 5. Price the credit-linked note

For principal N and annual coupon q, discounted cash-flow expectation gives V = N[qA₀ + D(T)S(T) + RB]. The par coupon follows by solving V = N. Separate default-free and flat-intensity checks reproduce the valuation. Conditional segment default probability is 1−exp(−λⱼΔtⱼ); it is neither the annual hazard nor cumulative default probability. The five-year undiscounted expected principal loss under the pricing measure, N(1−R)[1−S(T)], was USD 46,130.19 and matched independent integration. [CLN and hedge report](CLN_Hedge_Report.md).

### 6. Size and stress one CDS hedge

Let C be the five-year CDS buyer PV per dollar of protection. With D∥ the derivative along a parallel quote bump, the fixed protection notional is h = −D∥V / D∥C, estimated by central bumps of 1, 0.5 and 0.25 bp. This cancels local parallel sensitivity by linearity when the CDS derivative is nonzero. Both positions use the same recalibrated curve per shock; coupons, hedge notional and the cash offset for entry value are fixed. Row by row, hedged P&L minus unhedged P&L equals h(C_shock−C_base). All 18 priced spread scenarios reconciled, one inadmissible shock was reported separately, and immediate default was priced from contractual settlement rather than spread sensitivity. [Analysis, including curve twists and residuals](CLN_Hedge_Report.md) · [Audit](results/steps_5_to_6.json) · [CSV](results/step_6_scenarios.csv).

## Reproduce everything

Run from the repository root with Python 3.10+ and NumPy. The pricing modules use the standard library; NumPy supports the independent numerical validation. The commands below use the checked-in compact historical fixture, not an external download. After installing dependencies the checks run offline. The five audit commands regenerate the checked-in JSON outputs and both scenario CSVs. Final verification used Python 3.13.5 and NumPy 2.1.3. Small platform-dependent differences are acceptable when the per-audit gates pass (1e-10 unit PV for synthetic curve repricing, 1e-8 unit amounts and exact dates/day counts for the official grids, and 1e-7 USD for paired stress reconciliation).

~~~sh
python -m pip install -r python/requirements.txt
python -B -m unittest discover -s python -v
python -B python/validate.py results/steps_1_to_3.json
python -B python/isda_audit.py results/step_4_isda.json
python -B python/isda_audit_second_date.py results/isda_usd_second_date.json
python -B python/cln_hedge.py results/steps_5_to_6.json
python -B python/closeout_stress.py results/closeout.json
~~~

The two portfolio commands also write [the spread-only CSV](results/step_6_scenarios.csv) and [the expanded stress CSV](results/closeout_stresses.csv). Historical provenance is recorded in the [June 21 manifest](data/isda_usd_20220621.json) and [June 22 manifest](data/isda_usd_20220622.json). Only the small benchmark selections, not the source workbooks, are included.

The second dated benchmark has a weekend-crossing settlement and two accrued days instead of one. See the [June 22 comparison](results/isda_usd_second_date.md) and [audit](results/isda_usd_second_date.json). For rate, recovery, combined and mid-period default marks, use the [final evaluation](FINAL_EVALUATION.md), [closeout audit](results/closeout.json) and [expanded stress CSV](results/closeout_stresses.csv).

## Explore the project

| Start with | Where to look |
|---|---|
| Understand the contracts, pricing formulas and hazard bootstrap | [Mathematical model and calibration](MODEL_AND_CALIBRATION.md) |
| Inspect the historical reference comparison | [ISDA reconciliation](results/step_4_isda.md) · [Fixture provenance](data/isda_usd_20220621.json) |
| Compare the note with and without the hedge | [Hedge analysis](CLN_Hedge_Report.md) · [Paired scenario data](results/step_6_scenarios.csv) |
| Find the implementation and tests | [Python source and tests](python/) |

## Scope

Standalone academic portfolio work; not affiliated with UBS or a live valuation or trading recommendation. The synthetic exercise does not model issuer/counterparty credit, funding costs, liquidity, or a probability distribution for spread shocks. The historical converter validation and the synthetic hedge experiment answer different questions and use different conventions.

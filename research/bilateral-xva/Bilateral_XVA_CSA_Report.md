# Study 03 companion: Bilateral XVA and CSA margining

A synthetic, reproducible USD study from the perspective of the **CLN issuer and protection buyer**. Study 03 itself is unchanged. This is a valuation experiment, not a desk-ready pricing, accounting or regulatory model.

## Results

**At ρ = 0.7, netted CDS CVA falls from $645.28 to $78.39 per $1 million (6.45 to 0.78 upfront bp) with daily zero-threshold VM and $25,000 of IM each way.** Across the same paths, the $566.89 CVA reduction has a Monte Carlo standard error of $3.49 (approximately $560.04–$573.74 for a two-sided 95% interval). The residual CVA itself has a standard error of $5.51, and $78.17 of the $78.39 comes from reference default during the margin window. An independent run estimated $79.18. These are simulation estimates, not analytical charges.

| CSA and closeout | CVA at ρ=0 ($) | CVA at ρ=.2 ($) | CVA at ρ=.7 ($) | CDS DVA at ρ=.7 ($) | VM funding at ρ=.7 ($) | IM carry at ρ=.7 ($) |
|---|---:|---:|---:|---:|---:|---:|
| Separate, no collateral, 10d | 484.53 | 535.79 | 735.87 | 154.42 | 0.00 | 0.00 |
| Netted, no collateral, 10d | 445.43 | 493.34 | 645.28 | 129.29 | 0.00 | 0.00 |
| Netted, threshold VM, 10d | 340.13 | 370.75 | 485.97 | 88.26 | 16.15 | 0.00 |
| Netted, zero-threshold VM, 10d | 16.81 | 22.99 | 93.08 | 14.02 | 33.41 | 0.00 |
| Netted, zero-threshold VM + IM, same-day | 0.30 | 2.60 | 4.74 | 0.00 | 33.44 | 829.67 |
| Netted, zero-threshold VM + IM, 10d | 11.15 | 15.48 | 78.39 | 0.00 | 33.41 | 830.74 |
| Netted, zero-threshold VM + IM, 20d | 26.17 | 36.28 | 154.48 | 0.00 | 33.37 | 831.92 |

- **Wrong-way risk remains under margining.** At fixed marginals the move from ρ=.2 to .7 adds $151.94 of uncollateralized netted CVA but $62.91 with tight VM + IM (59% less sensitivity for this shock). Same-day closeout with the same margin produces $4.74 of stress CVA; 20 days produces $154.48. This comparison isolates the window rather than applying a different discount to the same exposure.
- **Legal netting helps independently of the CSA.** At ρ=.7 and ten days, $735.87 gross/unmargined falls to $645.28 when the two CDS are legally netted. The funded note remains outside this netting set. The five-year model marginal PDs are 7.69% reference, 11.75% dealer and 8.61% issuer (analytic inputs); under ρ=.7 the simulated reference–dealer joint PD is 4.30% and the default-indicator correlation is .397.
- **Cheaper credit exposure does not imply cheaper hedging.** In stress, zero-threshold VM alone saves $552.20 versus netted/unmargined CVA, with $33.41 of VM funding cost. Adding $25,000 IM saves only a further $14.69 of CVA in this example but adds $830.74 of carry and reduces measured CDS DVA from $14.02 to zero in the sampled paths. Segregating reusable VM leaves credit exposures unchanged in this model but raises the VM funding estimate to $96.20. None of these numbers is a recommendation to waive IM.
- **Issuer risk remains outside the CSA.** At ρ=.7 the CLN contributes $44,632.87 of issuer DVA (the investor's modeled loss) and $17,254.65 of incremental funding benefit versus the synthetic treasury baseline. Net funding cost in the tight VM + IM arm is −$16,390.51 including that benefit; CDS VM and IM on their own **cost** $864.15.

## Book and legal perimeter

- The desk issues a five-year $1 million CLN and buys $1 million of five-year reference CDS protection. It also sells $550,000 of three-year protection at a 120 bp contractual coupon, so the dealer book has two offsetting trades but is not a perfect hedge. The CDS trades have the same dealer. The CLN investor is a different party: the funded note is never in the CDS CSA or its close-out netting set. Issuer DVA on the note is an economic benefit to the issuer, and an equal pre-tax valuation loss to an otherwise default-free investor under these model conventions. Investor credit risk is not modeled.
- Discounting is flat at 3%; the reference hazard is 1.0% through year 1, 1.5% through year 3 and 2.0% thereafter, matching Study 03. Dealer and issuer hazards are flat 2.5% and 1.8%. Recoveries are 40%. Coupons are quarterly with default accrual. Reference-driven settlements are due at that business day's close; an MPOR is not a separate ordinary settlement lag. The daily clean benchmark gives a CDS par coupon of 94.9647 bp and CLN coupon of 396.0918 bp. The funded CLN price excludes issue proceeds in the book-value column.
- For the issuer-triggered CLN closeout, the unsecured investor claim is the previous close's clean replacement value carried forward to that day, or actual note recovery cash if the reference default already happened that same day. No note CSA, margin period or close-out offset. The desk may still owe on an issuer-default CDS closeout; its own default does not turn a positive CDS asset into DVA.

## Three default times and market marks

Generate Z as a trivariate standard normal with correlation matrix [[1, ρ, .25], [ρ, 1, .30], [.25, .30, 1]]. Set each default time to H⁻¹(−log Φ(−Z)), using the name's own integrated hazard H. This preserves the same marginals under every scenario. The input ρ is a latent normal correlation, not the five-year default-indicator correlation. At year two the public market signal reveals whether 0.75 Z_ref + √(1−0.75²) ε is negative, with independent standard normal ε. In stress, the density of the reference uniform U=Φ(Z_ref) becomes 2 Φ(−0.75 Φ⁻¹(U)/√(1−0.75²)); the calm density is its complement to 2. The code integrates these densities over each default bucket to price future coupon, principal and default cash conditional on reference survival. It does not reveal the latent draw before year two. Clean marks exclude the dealer's and issuer's credit information by design: the dealer/issuer dependence affects exposures at default and not the clean reference pricer. This one-time market repricing is intentionally stylized, not continuous spread risk.

## Margin, closeout and signs

1. VM is the signed net clean dealer-book mark minus applicable threshold, floored at zero on each side separately. The threshold arm leaves up to $15,000 unsecured on the dealer side and $10,000 on the desk side. Calls settle at each model close; no MTA, disputes, holidays or collateral haircuts. Separate-set scenarios calculate margin and closeout deal by deal. The separate IM control starts with the same total fixed IM but releases the short trade's allocation at its own maturity.
2. Bilateral IM is $25,000 each way in the main margin arm, separately segregated. Only the survivor's applicable received collateral offsets its claim (e.g. posted desk IM covers a dealer claim against the desk). Excess is returned at par. Received IM is never reused; there is a separate received-VM reuse sensitivity.
3. The first dealer/desk default stops margin calls. Freeze the previous close's collateral and reprice at the closeout date with **10 model business days from the last margin exchange**, counting the event bucket. At closeout, add unpaid contractual coupons and reference settlement during that interval **once**, plus the still-live replacement mark. No new transfers during MPOR. Continuous event times choose the first party; the day grid prices cash. The 0-day control means close on the default day's close (not an instantaneous intraday closeout). If the second party also defaults before closeout, the study uses the first-way estate rule and does not reprice that estate's obligation. The CSV separately reports both defaults within ten model business days while there was a live netting set at the first event.
4. In time-zero dollars, let W be clean replacement plus suspended cash and C be signed VM, carried to closeout at the discount rate. CVA = E[LGD_dealer × (W − C − received IM)⁺ × dealer-first indicator]; CDS DVA = E[LGD_issuer × (−W + C − posted IM)⁺ × issuer-first indicator]. IM balances are also carried at the discount rate. The reference-default-window CVA column is a **subset** of total CVA, not an additional adjustment. At maturity, a surviving single-name contract no longer contributes credit exposure.
5. First-order, additive funding sensitivity: posted VM costs 60 bp annually above remuneration; reusable received VM earns a 20 bp funding credit; posted IM costs 80 bp; the funded note principal offsets a separate 40 bp treasury spread until the note ends. Positive funding cost reduces desk value. The note principal is funding, not collateral available to net the CDS. IM funding is reported separately (often called MVA). The aggregate column is −CVA + CDS DVA + CLN DVA − VM funding cost − IM carry + note funding benefit. It is not nonlinear, self-financing funding valuation, and the modeled funding and own-default benefits are not independently monetizable.

Methodology references: [Basel CRE50, definitions of netting set and MPOR](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/50/inforce/2019-12-15/published/2024-07-05), [Basel CRE52, margin period assumptions and exceptions](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/52/inforce/2023-01-01/published/2020-06-05), and [Pallavicini, Perini & Brigo, funding and collateral valuation](https://arxiv.org/abs/1210.3811). The assumed CSA and model clock are illustrative, not a Basel floor calculation, legal netting determination or ISDA closeout implementation. No live marks, real-world backtest, proprietary data or market calibration.

## Reproduce and audit

Tested with Python 3.13, NumPy 2.1.3, SciPy 1.15.3 and one OpenBLAS thread. Set `OPENBLAS_NUM_THREADS=1` (in PowerShell: `$env:OPENBLAS_NUM_THREADS='1'`). Then from this directory:

```text
python -m pip install -r requirements.txt
python -B -m unittest -v
python -B xva.py
python -B xva.py --seed 90383 --out independent
python -B xva.py --out replay
python -B check_replicates.py
```

The frozen outputs use 500,000 independent path draws per correlation, reused across margin scenarios and correlation values. The second seed re-runs all 30 cells. Replay matched both original files byte for byte on the tested environment. Across the documented CVA/DVA/funding/paired-savings metrics, the largest seed-to-seed difference was 2.26 combined Monte Carlo standard errors; those diagnostics are not simultaneous confidence bounds. Ten tests check timing and cash accounting, conditional marks, legal netting and funding identities, marginals, and the clean CDS coupon against independent continuous integration to within 0.01 bp. Results use upfront dollars unless labeled bp; one upfront bp per $1 million is $100. CSV columns ending in `_se_usd` contain Monte Carlo standard errors. `paired_cva_saved` uses the same paths and netted unmargined 10-day benchmark at each ρ.

# Study 01 extension: Jump-CIR and recovery-lock hedging

Wholly synthetic academic research. This is a companion to Study 01; it does not replace the original CIR benchmark or the browser sandbox.

## Findings

- **Jump-CIR produces credit jumps before default.** The ordinary 1,000-path, two-year jump run observed **482** pre-default jumps across 384 paths; the continuous CIR control had none. A jump-only mark freezes time, rates, and positions immediately around each change in intensity. The 95th percentile of the absolute jump mark was USD 3,044 for weekly fixed-payout protection vs USD 197 with the matching recovery swap and the CDS resized to hedge that book. These are mark changes on spread jumps, not settlements or cumulative P&L.
- **A same-index recovery swap removes the recovery draw from settlement, not the whole gap.** The 1,000 forced-default Jump-CIR scenarios reduced the 95th percentile of absolute gap from USD 397,308 with fixed-payout protection to USD 21,799 with a matching lock. The stress with a distinct recovery print half the time produced USD 470,511. It is deliberately severe, not a market estimate of basis.
- **The original USD 167,634 result reconciles on its exact 1,000 paths.** A 25% note recovery against the unchanged fixed 40% protection convention subtracts USD 150,000 from the original equal-recovery gap. A USD 1m lock paying 40% less that same 25% adds the USD 150,000 back, restoring the original USD 20,058 95th-percentile gap. This first check is cash-flow algebra with old marks, not a price for a tradable swap. Separately, re-running the 25%/40% stress with Jump-CIR marks and the newly priced swap reduced the gap from USD 171,948 to USD 21,799.

| Strategy | Forced-default 95th percentile absolute gap | Ordinary JCIR P&L SD | Ordinary JCIR 95% loss ES | Mean cost, ordinary JCIR |
|---|---:|---:|---:|---:|
| Static fixed-payout hedge + IRS | USD 393,790 | USD 35,727 | USD 44,952 | USD 1,734 |
| Weekly fixed-payout CDS + IRS | USD 397,308 | USD 35,848 | USD 39,136 | USD 2,156 |
| Weekly + matching recovery swap | USD 21,799 | USD 1,533 | USD 6,013 | USD 3,140 |
| Weekly + recovery swap with basis | USD 470,511 | USD 39,855 | USD 12,423 | USD 3,140 |
| Weekly vanilla auction CDS + IRS | USD 26,575 | USD 1,491 | USD 4,620 | USD 1,973 |

The forced run imposes uniformly sampled intraday defaults within a two-year horizon to get a usable gap sample. It does not estimate default probabilities or unconditional expected shortfall. The ordinary runs had 31 CIR defaults and 28 Jump-CIR defaults. P&L and expected shortfall are separate from the instantaneous gap. A vanilla auction-linked CDS pays 1−R and already cancels recovery exposure when its auction recovery matches the note's and protection notional equals note notional. At CS01-sized rather than exactly equal notionals, residual recovery delta is note notional minus CDS notional. In this calibration, the vanilla control performed similarly and cost less than fixed-payout protection plus a lock. Neither is a universal recommendation.

## Pricing model

Intensity has CIR diffusion and a compound Poisson process with exponentially distributed, positive jumps. Jump frequency is 0.25 per year and mean jump is 0.02 in intensity units. These parameters are illustrative. Reduce the diffusion long-run level from 0.020 to 0.00888889 so the unconditional conditional-mean drift stays κ(0.020−λ) in both models. Each initial intensity is fitted to the same five-year fixed-payout CDS coupon (CIR 1.019268%, Jump-CIR 1.066140%). This controls one quote and the drift, not the entire curve. CLN and CDS coupons, rates setup, quarterly cash flows and next-close weekly fills follow Study 01.

Using the [Duffie–Pan–Singleton affine transform](https://doi.org/10.1111/1468-0262.00164), write Ψ_b(u,x)=E[exp(−∫₀ᵘ λ_v dv−bλ_u) | λ₀=x]=exp(A_b(u)−B_b(u)x). With jump frequency ξ and exponential mean η,

    B' = 1 − κB − σ²B²/2, B(0)=b,
    A' = −κθB − ξηB/(1+ηB), A(0)=0.

Survival is Ψ₀. The exponentially weighted default density f_b(u,x)=−∂_b Ψ_b(u,x)=E[λ_u exp(−∫₀ᵘ λ_v dv−bλ_u) | λ₀=x]. Closed-form B, its terminal derivative and numerical quadrature for A and the time integrals give conditional prices without nested Monte Carlo. Gaussian short rates are independent of intensity in this synthetic model.

## Beta recovery and the lock

Let f₀ᴿ be Beta(2,3), with mean 0.40 and variance 0.04. At default intensity x, use the explicit density

    f(r | x) = f₀ᴿ(r) [1 + γ (exp(−b x) − m)(r−0.40)],    b=45.

Set m=E[exp(−b λ_τ) | τ≤5] under each fitted model, computed as integrated f_b divided by integrated f_0. Choose γ positive with a support-wide bound that keeps the density nonnegative. The additive term integrates to zero over r, and centering m makes the mixture **exactly Beta(2,3) conditional on actual default by five years** under the pricing law. It is not the unconditional distribution of forced stress recoveries; those sample different event intensities. The conditional mean is 0.40+γ·0.04·(exp(−b x)−m), strictly decreasing in x. Hence Cov(R,λ_τ | τ≤5)<0 for nondegenerate intensity. The forced cohort's sampled correlation was -0.225; the small natural-default samples are noisier. This is a model of dependence, not empirical recovery calibration.

Recovery-weighted default density is (0.40−γ·0.04·m) f_0 + γ·0.04 f_b. Integrate it once against the time discount curve. A no-premium swap that receives fixed K and pays realized recovery R on the same reference event uses K=PV(R times default indicator)/PV(default indicator); the modeled Jump-CIR strike is 40.034625%. A USD 1m notional swap held to default makes the combined note recovery and swap cash equal to USD 1m × K on every path if both contracts settle on the same recovery. The credit hedge is still resized on intensity sensitivity and the IRS on rates. With a distinct recovery proxy, residual recovery cash is USD 1m × (R_note−R_proxy), verified pathwise. In the basis illustration the proxy has the same conditional distribution, preserving both inception and live expected marks, but is a different draw on half the paths.

## Execution and verification

- Poisson jump times in each daily interval are sampled and ordered. Exact noncentral χ² CIR transitions are used on the subintervals and the jump is added at its actual sampled time. The Cox clock interpolates intensity and crosses an independent exponential threshold; the integrated hazard and intraday default time are approximations, and there is no hidden jump smearing. All strategies within a cohort use the same factors, events and recovery draws. CIR and Jump-CIR are separate scenario generators; the same seed does not make their paths identical.
- Recovery swaps on matched and proxy contracts are held at note notional. All other contract notionals use the one-business-day-lagged weekly rule (except the static arm). Default before the next close cancels the unfilled rebalance. Existing IRS closes at that close. Mark-to-mid cash entries are self-financing before hypothetical costs. CDS/IRS half-spreads are Study 01's; the added recovery-lock charge assumes a one-percentage-point half-width times discounted default probability on entry and live exit. It is not measured liquidity.
- Nine tests check the original no-jump limit, independent Riccati and derivative solutions, Beta marginal and monotonicity, par swap strike, exact recovery cancellation, pathwise basis, jump transitions/drift, and linear default crossing. Competing default legs and recovery indices are not general traded hedges; timing, legal settlement differences, liquidity, issuer credit and counterparty risk could materially change the conclusion.

## Reproduce

From this folder, with Python 3.13.5, NumPy 2.1.3 and SciPy 1.15.3:

    python -m pip install -r requirements.txt
    python -B jcir_recovery.py --out replay-check --paths 1000
    python -B -m unittest -v

The original-path identity is reproduced with python -B legacy_control.py when the previous CIR results folder is present. The full cohorts and per-jump fields are in results/. No outside data or trades were used.

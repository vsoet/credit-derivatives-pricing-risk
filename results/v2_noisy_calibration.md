# V2: Noisy CDS quote calibration

This is a seeded synthetic model experiment. It uses the same risk-neutral aligned-quarterly premium, accrual, and default-cash-flow equations as V1, not the dated ISDA converter. An independent reference implementation generates the latent truth and held-out marks. The synthetic quote surface contains ten potential training tenors and uses five positive annual hazard segments with knots at 1, 3, 5, 7 and 10 years. Each trial draws a new nonmonotone generating hazard curve, a flat discount rate, and a fixed recovery. Rate and recovery are supplied to the fitter, not estimated jointly. V1 code and results are unchanged.

## What the fitter does

- Obvious malformed inputs (crossed quotes, duplicate tenors, one absent side, invalid rates or unsupported maturities) are rejected rather than coerced. Two missing sides or an omitted tenor are valid missing data.
- Quotes are compared in basis points. For observed tenor i, the residual is (model par spread − bid/ask midpoint)/(bid/ask half-width with a 0.25 bp floor). The width is a **proxy** for noise scale, not an executable transaction cost or an estimate of implied volatility. The simulation deliberately gives its quote noise that heteroskedastic structure.
- Minimize the sum of Huber losses with transition 1.5, plus **0.4/2** times the squared changes in the slope of the log hazards across segment midpoints. A weak fixed ridge (weight 0.03²/2) anchors log hazards near the median-spread hazard proxy. Positive annual hazards are bounded at 1e-5 and 2. The weighting choice and penalty are fixed in the experiment. Independent tests check the vectorized exact interval integration against the existing V1 legs, including near-zero and negative combined discount/hazard rates.
- Report convergence, hazards at a bound, standardized residuals exceeding three scale units, and rank of the **quote** Jacobian without penalty rows. A sparse fit is a regularized estimate, not identification from sparse prices. A high residual is a review flag, not proof the publisher made an error.

**Arm A**, exact midpoint bootstrap, fits the five knot-tenor quotes with the V1 method, requiring all five and an admissible nonnegative solution. **Arm B**, width-weighted least squares, uses every available midpoint and the same penalties as the new method. **Arm C**, width-weighted Huber, changes only the loss. A versus C tests the whole method change; B versus C isolates the loss. We intentionally do not interpolate missing node quotes for the exact bootstrap baseline.

## Held-out comparison

24 independent generating curves, paired over all methods and all four controlled regimes, seed 784123. Maturities 1.5, 2.5, 4.5, 6.5, 8.5 and 9.5 years are never fit or tuned. Quotes are clean in the control; ordinary noise has normal standard deviation 0.8 times quote half-width. The missing regime drops two quote rows. The contamination regime injects a twelve-half-width error at one randomly picked tenor with alternating sign unless a negative move would make a bid inadmissible. There are 288 total fit attempts; failed attempts stay in the audit and are not imputed.

| Regime | Exact successful | WLS successful | Huber successful | Exact median held-out RMSE (bp) | WLS median (bp) | Huber median (bp) |
|---|---:|---:|---:|---:|---:|---:|
| clean | 24/24 | 24/24 | 24/24 | 1.20e-10 | 0.02 | 0.02 |
| noisy | 24/24 | 24/24 | 24/24 | 3.01 | 2.21 | 2.21 |
| missing | 6/24 | 24/24 | 24/24 | 3.04 | 2.85 | 2.85 |
| contaminated | 23/24 | 24/24 | 24/24 | 5.17 | 9.26 | 4.64 |

- With ordinary noise, Huber improves on exact bootstrap in **20 of 24** paired trials, but 19 of 24 Huber/WLS pairs are ties. Exact calibration is better on clean in-model prices.
- With missing quotes, the exact calibration baseline fails **18 of 24** cases because a calibration node is absent. The regularized methods fit all 24. Among the six directly comparable successes, Huber wins three; comparing the unpaired missing-regime medians would not establish superiority.
- With contamination, Huber beats WLS in **19 of 24** paired cases, and exact bootstrap in **17 of 23** common successes. The 90th-percentile held-out RMSE on success is **9.52 bp** for Huber, **17.56 bp** for WLS and **31.74 bp** for exact bootstrap, whose other attempt is explicitly inadmissible.

A paired RMSE difference within ±0.0001 bp is counted as a tie. This avoids awarding a win for solver rounding. The report keeps the raw signed differences in the means and medians.

The exact synthetic quotes, independently generated held-out marks, per-fit metrics and paired denominators are archived in `results/v2_noisy_calibration.json`. The distributions are descriptive: no inference about live liquidity, recovery or unseen data-generating mechanisms is implied.

## Recovery sensitivity / identification

Holding the same ten clean quotes and the risk-free rate fixed, setting recovery to 25%, 40% or 55% gives in-sample quote RMSE of about 0.02 bp in each case, while the terminal annual segment hazard changes from **2.23%** to **2.80%** to **3.78%**. That is why the prototype conditions on recovery instead of interpreting small residuals as evidence the recovery assumption is correct. Raw fitted hazard errors against generating truth are reported separately from pricing errors.

## Re-run

From the project root with the documented Python/NumPy environment:
```powershell
python -B -m unittest discover -s python -p 'test_v2_noisy_calibration.py' -v
python -B python/v2_noisy_calibration.py results/v2_noisy_calibration.json
```

Nonlinear IRLS is a local routine; convergence is not a global-optimality proof. No zero-coupon curve estimation, crossed-market repair, portfolio default dependence, market data ingestion, or jointly identified recovery is claimed by this audit.

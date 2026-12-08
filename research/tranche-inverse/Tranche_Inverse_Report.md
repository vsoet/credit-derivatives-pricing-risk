# Inverting synthetic index-tranche quotes
## Study 02 companion: implied loss laws, base correlation, and random-matrix shrinkage

**The same five exact synthetic mid-quotes admit a 1.36%–5.61% probability of portfolio losses above 30%.** Allowing prices anywhere in the quoted bid–ask bands widens that interval to **1.28%–5.68%**. The separate correlation experiment shows why fitting the correlation matrix alone is not enough: Marchenko–Pastur clipping improved correlation estimation in all four settings, without consistently improving senior expected tranche loss.

No CDX or iTraxx observations, constituent data or dealer quotes are used. These are index-style synthetic contracts and controlled experiments. The original Study 02 pricing and existing sandbox pricers are unchanged.

## 1. Five synthetic market-style quotes

The index contains 125 exchangeable equally weighted names with 40% fixed recovery, an annual constant marginal hazard of 1.6%, and a five-year default probability of 7.6884%. Discounting is flat at 3%. Protection and premiums settle quarterly; premium accrues on end-of-period remaining tranche notional, without accrued-on-default. This is not a complete street marking convention.

The quote is the upfront paid by the protection buyer, in basis points of **tranche** notional, at the specified fixed running coupon. A negative upfront, as for the unfitted 30–60% tranche, means the protection buyer receives cash initially under that coupon.

| Tranche | Running coupon (bp) | Synthetic upfront mid (bp) | Bid–ask half-width (bp) |
|---|---:|---:|---:|
| 0–3% | 500 | 2542.09 | 12 |
| 3–7% | 100 | 1896.25 | 9 |
| 7–10% | 100 | 1108.32 | 8 |
| 10–15% | 100 | 615.20 | 7 |
| 15–30% | 100 | 54.62 | 6 |

The latent quote generator mixes Clayton parameters 0.33 and 1.45, with weight 0.32 on the larger parameter. The displayed mids add fixed perturbations of +4, −3, +1.5, −2 and +2 upfront bp. This tests calibration with bounded quote noise, not robustness on anonymized dealer data.

## 2. The constrained inverse problem

Let K be the number of defaults by year five. Conditional on K=k, choose k names uniformly without replacement. Their default times are independently assigned from the marginal hazard distribution truncated at year five. At each earlier date t the conditional count is Binomial(k, F(t)/F(5)), nested in time on the same paths. Therefore E[K]/125=F(5) gives each name the specified survival curve on the modeled horizon. There are 126 terminal counts and only five quotes, normalization and the marginal moment condition.

For attachment a and detachment d the fractional tranche loss is g(L)=clip((L−a)/(d−a),0,1), with L=0.60K/125. For each possible terminal count we compute the conditional expected tranche-loss curve and discount its increments for protection and the surviving notional for premium. Consequently every upfront quote is a linear map A_i p of the terminal probability vector p. We impose p≥0, normalization, the index marginal, and every bid–ask inequality. These conditions construct one positive joint law for the modeled cash flows: expected losses are nondecreasing across dates, equity loss is increasing and concave in detachment, and tranche prices are additive when expressed as same-coupon portfolio-notional cash flows. This is not an arbitrage certificate for arbitrary maturities, discounting or conventions outside this model.

The selected regularized law minimizes squared mid errors in units of quote half-widths plus a weighted quadratic distance to a prior, with penalty 0.04 and positive prior floor 0.001 in the weights. We use low- and high-dependence Clayton priors. A separate feasible linear minimization of the gradient bounds the convex objective gaps by 3.3×10⁻⁶ under the numerical constraints. Neither prior is treated as observed data.

| Model | Max mid error (upfront bp) | Fits all quoted bands? | P(portfolio loss >30%) | Held-out 30–60% upfront (bp) |
|---|---:|:---:|---:|---:|
| Synthetic truth | 4.00 | Yes | 3.208% | −337.74 |
| Regularized, mild prior | 0.0015 | Yes | 3.373% | −338.91 |
| Regularized, systemic prior | 0.0030 | Yes | 3.169% | −338.41 |
| Single Clayton | 86.22 | No | 3.090% | −380.78 |
| Two-regime Clayton | 3.84 | Yes | 3.219% | −337.94 |

The Clayton default indicator law at the horizon uses shared gamma frailty V with shape 1/θ and scale one. Conditional on V, each name defaults independently with probability exp(−V(p₅^(−θ)−1)). The resulting joint k-name default probability is (k p₅^(−θ)−k+1)^(−1/θ). The fitted ordered mixture uses θ=0.322 and 1.376 with 33.9% weight on the latter. All four starts attained nearly identical objectives; the scaled Jacobian singular values were about 626, 57, and 2.14. This is a local sensitivity diagnostic, not a global uniqueness proof. The mixture is deliberately well specified against the synthetic generator. Frailty is used for the terminal indicators; the binomial-thinning clock, not a Clayton copula on the entire time-to-default vector, generates the time grid.

### What the five quotes actually identify

Each bound is a linear-program endpoint with a nonnegative probability witness, saved in `results/implied_laws.csv`. This is a scenario identification range, not a statistical confidence interval.

| Unfitted risk | Exact observed mids | Quote bands |
|---|---:|---:|
| P(portfolio loss >30%) | 1.364% to 5.612% | 1.284% to 5.685% |
| 30–60% upfront at 100 bp coupon | −339.24 to −337.24 bp | −346.45 to −330.04 bp |

The held-out tranche price is much better pinned than the digital tail probability. Near-identical mids do not resolve where beyond 30% the losses sit. An adverse fixture raises the 15–30% quote to 702.84 bp, below that tranche’s standalone feasible maximum; it is infeasible *jointly* at the original bands. The least common half-width multiplier in this model is 32.22. The solver reports infeasibility rather than forcing a curve.

## 3. Standalone Gaussian base-correlation diagnostic

At each date, Gaussian equity expected loss at detachment d is integrated over a standard-normal factor with fixed marginal F(t). Bootstrap the next detachment using the difference between its equity leg and the already-pinned attachment equity leg, under the **coupon of the tranche being calibrated**. Bracket price roots on [0, .98] and retain the lowest bracketed root if multiple appear; roots not crossing the grid are not certified absent. The base correlations at 3/7/10/15/30% are **.5715/.5754/.5796/.5892/.6223**. The bootstrapped quote residual on the calibration quadrature is below 3×10⁻¹⁰ upfront bp; doubling its quadrature order changes implied prices by at most **0.163 bp**, still well inside every bid–ask band. The five nodes pass strike concavity and calendar ETL checks at the modeled dates. That does not validate a continuous correlation interpolation or turn the skew into one joint copula. The coherent count-law fit above provides the joint-law guarantee in this study.

## 4. Random-matrix link: correlation error is not tail error

A separate Gaussian market-plus-five-sector data generator supplies a known population correlation for 50- and 125-name indexes. Each estimator sees only its finite training sample; no terminal credit path is used for fitting. Five-year PDs range from 4% to 12% (mean 8%) and stay fixed across methods, with 40% recovery. There are 12 training repeats per cell and 65,536 fresh common-random-number credit paths per repeat; all estimates are compared with the oracle using the same paths. Short-window raw sample matrices are rank deficient, which a symmetric square root handles without a ridge.

- **Sample:** demean and standardize columns on the training window.
- **MP clipping:** retain eigenvalues above (1+√(N/(T−1)))², replace the rest including numerical zeros by their average, and restore unit diagonal by congruence. This applies the white-noise MP edge as a heuristic, not as a theorem for the heterogeneous factor generator.
- **Ledoit–Wolf:** estimate shrinkage of the standardized sample covariance toward scaled identity, then normalize to correlation. This target can shrink genuine market dependence along with estimation noise.

Values below are averaged over training repeats. ETL errors are bp of **tranche** notional at year five, not upfront prices.

| Names / observations | Off-diagonal RMSE: Sample / MP / LW | 15–30% ETL mean absolute error: Sample / MP / LW |
|---|---:|---:|
| 50 / 38 | .1534 / .0953 / .1351 | 49.10 / 43.34 / 94.03 |
| 50 / 150 | .0777 / .0588 / .0724 | 29.41 / 26.34 / 29.58 |
| 125 / 94 | .0955 / .0633 / .0916 | 19.61 / 20.23 / 51.07 |
| 125 / 375 | .0494 / .0372 / .0485 | 18.15 / 17.42 / 18.35 |

At 125 names and 94 observations, MP reduces correlation RMSE by 0.0322 (repeat SE 0.0006), but its ETL mean absolute error is 0.62 bp worse (repeat SE 2.96 bp): no clear improvement in that tail metric. Ledoit–Wolf in this setting has a **−50.46 bp signed ETL bias**; its error on P(loss >30%) is 0.124 percentage points versus 0.055 (sample) and 0.054 (MP). This is a counterexample to selecting a risk estimator by matrix RMSE alone, not a claim that a particular shrinkage method always wins. Return correlation can be studied as a regularizer or prior, but this simulation assumes it equals latent credit dependence by construction; observed equity/credit correlations cannot be substituted for risk-neutral tranche dependence without a model and out-of-sample checks.

## Reproduce and validate

Tested on Windows, Python 3.13.5, NumPy 2.1.3, SciPy 1.15.3. Fourteen unit tests cover exact cash-flow reconstruction, Clayton marginal and bivariate checks, the positive-law constraints, quote infeasibility, Gaussian recovery of known base correlation, and the shrinkage estimators. Both calculation groups reproduced their generated JSON and CSV byte for byte on the test environment. The optional scikit-learn cross-check is not a runtime dependency.

```powershell
python -m pip install -r requirements.txt
$env:OPENBLAS_NUM_THREADS='1'
python -B -m unittest -v
python -B inverse.py
$env:OPENBLAS_NUM_THREADS='2'
python -B shrinkage.py
```

Methodology: [Marchenko–Pastur (1967)](https://www.mathnet.ru/eng/msb4101); [Laloux et al., spectral cleaning of financial correlations](https://arxiv.org/abs/cond-mat/9810255); [Ledoit–Wolf (2004)](https://doi.org/10.1016/S0047-259X(03)00096-4); [Marshall & Olkin (1988), multivariate frailty-mixture construction](https://doi.org/10.1080/01621459.1988.10478671). The frailty reference does not mean a Marshall–Olkin common-shock copula was fitted.

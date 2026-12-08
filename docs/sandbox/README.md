# Browser credit risk sandbox

The static GitHub Pages sandbox performs actual client-side computations. It does not query a remote pricing service, use Pyodide, download market data, or submit orders.

- **Curve and hedges.** Five CDS par inputs are treated as quarterly contracts with ACT-like model years, fractional recovery of par and continuous 3% risk-free discounting. Bootstrap nonnegative hazards at 1, 3, 5, 7 and 10 years using analytic cash-flow integrals and a bracketed root per segment. The shock adds `parallel + steepener*(T-5)/5` in bp at each tenor. Both base and shocked par CLN coupons are displayed; the stressed P&L uses the fixed *base* contractual coupons. CS01 ratios target a parallel ±1 bp quote bump; if only one side is admissible, the calculation is one-sided and labeled. The hedge used for P&L is never silently resized. Default marks are same-time pre-to-post settlement jumps at valuation time, with no premium accrued yet.
- **Basket.** Ten equal notionals, with either the ten five-year research PDs or ten copies of the stressed five-year marginal from the curve panel. Both Gaussian and t(ν) use the same selected marginals; the t shares a chi-square scale across names. Conditional Bernoulli-count recursion followed by composite Gauss-Legendre integration returns the discrete loss probability mass. The selected tranche ETL is E[clip((L−A)/(D−A),0,1)]. The heatmap samples a five-point-percent grid of attachments and detachments. In the browser, the basket runs in a Web Worker with a local fallback. No model here estimates executable prices or market-calibrated tail probabilities.

## Validation

From the repository root, run `node tests/sandbox.test.cjs`. The test uses the existing V1 fixture and a synthetic Python high-order reference in `tests/sandbox-basket-oracle.json`. The latter was regenerated independently with the research Python count recursion, 192 Gauss-Hermite nodes and 18 nodes per scale panel, rather than treating the coarser published table as exact. It also records the prior saved count law for comparison.

The browser files are here under `docs/sandbox/`. A local static server can serve `docs/`, or use the live Sandbox tab. No production authorization, credit data, or open-source license is implied.

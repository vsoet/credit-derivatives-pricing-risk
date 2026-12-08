# Browser credit risk sandbox

The static GitHub Pages sandbox performs actual client-side computations. It does not query a remote pricing service, use Pyodide, download market data, or submit orders.

- **Curve and hedges.** Five CDS par inputs are treated as quarterly contracts with ACT-like model years, fractional recovery of par and continuous 3% risk-free discounting. Bootstrap nonnegative hazards at 1, 3, 5, 7 and 10 years using analytic cash-flow integrals and a bracketed root per segment. The shock adds `parallel + steepener*(T-5)/5` in bp at each tenor. Both base and shocked par CLN coupons are displayed; the stressed P&L uses the fixed *base* contractual coupons. CS01 ratios target a parallel ±1 bp quote bump; if only one side is admissible, the calculation is one-sided and labeled. The hedge used for P&L is never silently resized. Default marks are same-time pre-to-post settlement jumps at valuation time, with no premium accrued yet.
- **Basket.** Ten equal notionals, with either the ten five-year research PDs or ten copies of the stressed five-year marginal from the curve panel. Both Gaussian and t(ν) use the same selected marginals; the t shares a chi-square scale across names. Conditional Bernoulli-count recursion followed by composite Gauss-Legendre integration returns the discrete loss probability mass. The selected tranche ETL is E[clip((L−A)/(D−A),0,1)]. The heatmap samples a five-point-percent grid of attachments and detachments. In the browser, the basket runs in a Web Worker with a local fallback. No model here estimates executable prices or market-calibrated tail probabilities.

## Validation

From the repository root, run `node tests/sandbox.test.cjs`. The test uses the existing V1 fixture and a synthetic Python high-order reference in `tests/sandbox-basket-oracle.json`. The latter was regenerated independently with the research Python count recursion, 192 Gauss-Hermite nodes and 18 nodes per scale panel, rather than treating the coarser published table as exact. It also records the prior saved count law for comparison.

The browser files are here under `docs/sandbox/`. A local static server can serve `docs/`, or use the live Sandbox tab. No production authorization, credit data, or open-source license is implied.

## Recovery-lock overlay and saved replay

The recovery-lock calculator links to the existing shocked book and keeps its hedge fixed. For note notional N, swap notional M, curve recovery R, note recovery Rn, settlement index Rs and strike K, default P&L before the lock is the curve default P&L plus N(Rn − R). The illustrative lock adds M(K − Rs), assuming zero pre-default swap mark and no costs. If the curve is invalid, the payoff remains available as settlement cash but the app suppresses total default P&L. Nothing here values the recovery swap or estimates an executable trade.

The Jump-CIR display steps through three selected, precomputed paths from the published companion study. It is not a new live simulation. The data include sampled daily marks (every four model days), exact simulated jump times/states, observed same-time hedge mark changes, and a terminal default marker if applicable. The model-implied running coupon comes from pricing the remaining fixed-payout CDS on either side of the jump. Replay is deliberately independent of all live controls.

From the repository root, run `node tests/sandbox-recovery.test.cjs` to verify settlement identities and replay provenance against the public ledger. To regenerate the replay, install the dependencies in `research/jump-recovery/requirements.txt` and run `python -B tests/export_jump_replay.py`.

## Collateral & Gap Risk

The explorer projects all 30 first-seed scenarios from the published bilateral XVA study. Changing correlation, margin window or policy selects a stored result, independently of live pricing. Only tested combinations are offered. CVA attributable to reference default in the window is a subset of total CDS CVA. Collateral funding adds VM financing and posted IM carry, excluding CLN funding benefits.

Run python -B tests/export_collateral_scenarios.py to regenerate the projection and node tests/sandbox-collateral.test.cjs to verify it against the study.

## Exact-fit tranche tail comparison

The two stored distributions reproduce the same five synthetic Study 02 companion quote mids. They are extremal for strict exceedance of a 30% loss, not for all cutoffs. The browser sums probability mass above the selected threshold in integer portfolio-loss basis points, independently of the live tranche pricer.

Regenerate with python -B tests/export_tranche_tail.py and check with node tests/sandbox-tranche-tail.test.cjs.

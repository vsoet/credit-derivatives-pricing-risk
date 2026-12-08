# V2: common-factor credit and rate stress

**This is a synthetic, instantaneous risk experiment, not a historical backtest.** Under the assumed scenario distribution, jointly perturb the existing two-name portfolio's hazard curves and USD forwards. Price surviving references conditionally under the same deterministic reduced-form convention as V1/V2; for a covered default replace each affected name's mark with contract settlement at time zero. These probabilities are assumed stress weights, neither inferred physical probabilities nor risk-neutral CDS default probabilities.

## Protocol

For independent standard normals F, ε_A, ε_B, ε_r draw the default latent score L_i = √ρ F + √(1−ρ) ε_i. A name defaults if L_i < Φ⁻¹(p_i). Each L_i is N(0,1), so marginal default probabilities remain exactly p_i = (1.5%,3.0%) for any ρ in [0,1]. A negative common state can trigger both defaults. The same state raises the surviving hazards by exp(clipped(−σ_F F−σ_i ε_i)); USD forwards get a shared shock σ_r(0.30F+√0.91 ε_r). This is not a dynamic, arbitrage-free joint evolution for trading; it is a deliberately transparent stress generator for separate live-mark and jump branches.

Freeze 1,600 training draws and two independent sets of 3,200 held-out draws. The dependency/volatility stress increases ρ from 0.25 to 0.60, and increases both credit and rate volatility; marginal default probabilities stay fixed. All alternatives see the same paths. Include illustrative one-time overlay costs of USD 190, 230, 45 and 55 per unit of the existing four overlay positions. No repeated turnover, live spreads, liquidity/slippage, fills, margin or funding costs are inferred. Equal initial capital is enforced by a cash offset for entry PV; entry fees are taken as P&L costs. The optimizer minimizes training mean-square P&L after modeled costs plus a small ridge, with each overlay scale limited to [0,1.5]. No parameters were retuned to the two test regimes.

## Results

| Portfolio | Holdout RMS P&L (USD) | Stress RMS | Holdout 95% ES loss | Stress 95% ES loss |
|---|---:|---:|---:|---:|
| unhedged | 107,408 | 129,318 | 418,567 | 484,727 |
| fixed cds | 35,282 | 51,088 | 108,341 | 125,425 |
| fixed cds and rate | 31,924 | 42,947 | 104,591 | 117,174 |
| trained constrained | 18,126 | 32,485 | 37,729 | 65,777 |

ES is the mean loss among the worst 5% sampled observations. The trained hedge sets the sold-protection leg to zero and hits the cap on the short-rate overlay, a sign that the constraints affect the answer. Joint defaults were 2/3,200 in the baseline holdout and 12/3,200 under the stress; those counts are noisy, not a calibrated joint-default estimate. Squared P&L differences versus the fixed credit-plus-rate overlay are paired path by path, with Monte Carlo standard errors in the [audit](v2_factor_risk.json). Those intervals account for simulation noise only, not for misspecified scenario probabilities. The apparent gain is a result under this synthetic generator, not evidence of profitable trading.

Contract exposure still needs a distinct analysis: same-name CDS may hedge a reference default without preventing loss on issuer/counterparty default. The next extension is a common framework that can compare those risk definitions and offsets without silently assuming that the dealer, note issuer and reference are interchangeable.

Reproduce with `python -B python/v2_factor_risk.py` (prints JSON), or use the offline V2 replay for all evidence.

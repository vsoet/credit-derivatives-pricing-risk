# V2 local research toolkit

Start with [the V2 research release](V2_RESEARCH_RELEASE.md) for scope and results. All bundled examples use synthetic inputs.

## Environment and commands

Use Python 3.13 with a separate environment; install NumPy 2.1.3 to match the verified environment. All demos then run offline.

~~~sh
python -m pip install numpy==2.1.3
python -B python/replay_v2.py --out replay-credit-v2
python -B python/v2_quote_input.py data/v2_quotes_example.csv --as-of 2026-12-07T12:00:00Z --max-age-hours 5
python -B python/v2_book.py data/v2_book_example.json
~~~

The replay output directory must be new. It contains three auditable V1 synthetic JSON files, both V1 CSVs, quote rejects, the seeded noisy and portfolio experiments, corporate-bond/issuer-credit fixtures, the multi-name integration, and a manifest of content hashes. Each experiment documents model limitations; exact floating-point output can differ across platforms.

## Bring your own inputs

- **Quote validation:** copy the exact header in [the CSV example](data/v2_quotes_example.csv). `as_of` is an ISO-8601 timestamp with a UTC offset; `maturity` is an ISO date. Use a separate row for each source, reference, maturity, convention and quote type. `PAR_SPREAD_BP` and `CONVENTIONAL_SPREAD_BP` are in basis points, not interchangeable; `CLEAN_UPFRONT_PCT` is percent of notional and may be signed. Bid, ask, and optionally decimal reference recovery must be in the documented units. Quality must be `observed`, `indicative`, or `synthetic`. Validation reports the latest eligible row by key and logs rejects including ambiguous ties; it does not impute quotes, choose across vendors, or make a freshness/quality guarantee. The two-name quote-to-book demo calibrates only its declared synthetic conventions, not arbitrary real calendars and quote sources.
- **Deterministic book valuation:** edit [the JSON example](data/v2_book_example.json). Use USD, positive increasing `nodes_years`, and decimal annual instantaneous forwards and hazard rates in `levels_annual`. Provide a curve and recovery for each named issuer or reference. Supported instrument kinds are `cln`, `vulnerable_cln`, `corporate_bond`, `cds`, and `risk_free_zcb`; unit PVs scale by signed notional. Positive CDS notional buys protection. Notes and CDS use synthetic quarterly payments; fixed-coupon bullet bonds declare frequency. Cash-flow and maturity conventions are not implicit market date conversions.
- **Scenario rules:** supply one additive rate shock in bp per forward segment, and optional nonnegative hazard multipliers by entity. These are curve shocks, not recalibrated quote shocks. A vulnerable note can specify an explicit common hazard and tie settlement. If a shock makes the common hazard exceed a marginal, it is rejected rather than clipped. No automatic FX, funding, margin, liquidity or counterparty valuation adjustment is provided. The plain `cln` assumes a default-free issuer; CDS marks assume default-free counterparties.
- **Evidence, not forecasts:** price under conditional model inputs and keep scenario probabilities labeled. The one-factor hedge evaluation uses synthetic distributions and illustrative entry costs, not actual fills or achievable profits. Do not redistribute market data unless separately permitted.


## Build the local installable candidate

This stages package-relative copies from the same source files; the V1 checkout is not rewritten. Use a short workspace or temporary path on Windows. In an isolated Python 3.13 environment:

~~~sh
python -m pip install setuptools==84.2.1 wheel==0.45.1
python -B python/package_v2.py --out package-source
python -m pip wheel --no-deps --no-build-isolation --wheel-dir wheels ./package-source
python -m pip install ./wheels/credit_research_toolkit-0.2.0-py3-none-any.whl
credit-research-book data/v2_book_example.json
credit-research-dated data/v2_dated_example.json
credit-research-calibrate data/v2_quotes_example.csv data/v2_calibration_example.json
credit-research-quotes data/v2_quotes_example.csv --as-of 2026-12-07T12:00:00Z --max-age-hours 5
~~~

The wheel packages the deterministic book and quote-check commands, model modules and the compact example inputs. Source-tree replay remains the authoritative research-evidence runner. The wheel contains synthetic inputs. GitHub hosts the project and release materials.



### Dated USD adapter

The historical CDS converter accepts conventional spreads only, not synthetic par quotes. In the dated JSON example, supply the OIS tenors and rates plus the holiday set, its provenance and its coverage. The adapter refuses dates outside declared calendar coverage and refuses maturity beyond the last OIS knot. The sample uses fictional quotes, OIS rates and a calendar with an invented holiday. It exercises the dated cash-flow convention. The historical reference checks are described in the pinned V1 closeout.



### Calibrating a caller-defined synthetic quarterly curve

Run `credit-research-calibrate data/v2_quotes_example.csv data/v2_calibration_example.json` after installing the wheel, or `python -B python/v2_calibrate.py data/v2_quotes_example.csv data/v2_calibration_example.json` from the source tree. A separate config fixes quote source, seniority, reference, as-of time, recovery, discount forwards, fit knots and the explicit date-to-year-fraction map. Width-weighted L2 is the default; Huber requires `"method":"huber_experimental"`. The CLI does not return a curve for a nonconverged or rank-deficient fit. Fit hazards and recovery can be passed in a supported book as conditional inputs. Calendar-dated conventional quotes must go through the separate dated converter, not this path.

The book also supports positive bought `cds_vulnerable_seller` notional with a distinct `dealer`, dealer recovery and optional common shock. This narrow unilateral close-out adjustment models protection-seller risk; it is not a general bilateral, collateralized or netted valuation adjustment. See [counterparty methodology and benchmarks](results/v2_cds_counterparty.md). Fixed common intensity in the example means changing the dealer marginal intensity also changes the probability that a common event occurs first; do not assume monotonic sensitivity in that setup.



### Source-only exposure and margin replays

The full V2 offline replay also regenerates the [netting and cash-margin hand audit](results/v2_netting.md) and the [exact paired wrong-way risk experiment](results/v2_netting_risk.md). Neither experiment is an installed pricing command or a component of the deterministic book's PV: netting-set inputs, outstanding claims and collateral cannot be inferred from a book of positions. The examples are deterministic synthetic research, not production CSA calculations.

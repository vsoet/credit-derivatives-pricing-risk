# Credit Derivatives Pricing & Risk V2

V2 is an offline USD credit-derivatives research toolkit. **All examples, market inputs and research outputs in this V2 directory are synthetic.** The dated demo uses fictional USD SOFR OIS inputs, CDS quotes and an invented closure. The earlier V1 study is separate; no historical grids, comparison outputs or internal research notes are included in the V2 downloads.

## Main results

- **Calibration:** Huber loss helped on contaminated synthetic quotes but missed its predeclared clean-data threshold. Width-weighted least squares remains the default. Similar quote fits under different fixed recoveries do not identify recovery and hazard separately.
- **Hedging:** The fixed hedge had lower 95% expected shortfall than the adaptive candidate in all 12 paired settings on 1,024 fresh synthetic paths, even with zero modeled transaction costs. At baseline costs on stressed paths, losses over cash were about $170k (fixed), $225k (monthly adaptive), and $245k (quarterly adaptive). This does not establish a result on market data.
- **Counterparty and portfolio:** The examples cover CDS, credit-linked notes, corporate bonds and a simple rate overlay. Synthetic studies show how the legal netting set, collateral delay, dealer/reference dependence and regime transitions can change losses. The model is not a general CVA or XVA engine.
- **Point-in-time inputs:** Only two of six illustrative decisions had both usable quotes and a complete discount curve already available. The checks do not forward-fill unavailable data or infer a trade from quote coverage.

The [results directory](results/) has per-study methods, limits and machine-readable outcomes. In particular: [calibration challenge](results/v2_curve_challenge.md), [hedge robustness](results/v2_chrono_robustness.md), [shared-default close-out](results/v2_common_closeout.md), and [point-in-time join](results/v2_joint_snapshot.md).

## Reproduce

From this directory, use **Python 3.13 and NumPy 2.1.3**. The release was checked on Windows with Python 3.13.5. The metadata deliberately does not claim other Python minors or NumPy versions. The shell examples assume a clean environment and fresh output paths.

```sh
python -m pip install -r python/requirements.txt
python -B python/replay_v2.py --out replay-check
python -m pip install -r python/requirements-build.txt
python -B python/package_v2.py --out package-tree
python -m pip wheel --no-deps --no-build-isolation --wheel-dir wheelhouse ./package-tree
python -m pip install --no-deps wheelhouse/credit_research_toolkit-0.2.0-py3-none-any.whl
```

The replay runs the tests, regenerates JSON/CSV studies and writes SHA-256 hashes. Archive hashes are integrity checks, not a promise of identical floating-point results across different numerical stacks. The dated CLI preserves the bounded USD conventional-spread route and requires a caller-supplied calendar; it does not infer a market calendar or extrapolate the discount curve. No official historical grids are fetched or required.

```sh
credit-research-book data/v2_book_example.json
credit-research-quotes data/v2_quotes_example.csv --as-of 2026-12-07T12:00:00Z --max-age-hours 5
credit-research-calibrate data/v2_quotes_example.csv data/v2_calibration_example.json
credit-research-dated data/v2_dated_example.json
```

Netting, collateral and chronological portfolio studies run through the source replay. They are not additional installed commands. Market-data validation, live execution, production use and profitability are outside the scope. No open-source license has been specified for this release.

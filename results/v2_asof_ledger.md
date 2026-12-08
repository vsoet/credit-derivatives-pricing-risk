# Point-in-time quote ledger

A decision can use a quote only after it could have received it. An
observation timestamp alone does not distinguish what was known then
from later corrections or cancellations. This source-only audit handles
caller-supplied two-sided quotes; it does not download data, construct
vendor event history, produce contract PVs, select a dealer, or imply
executable prices.

Use the exact [CSV schema](../data/v2_asof_quotes_example.csv) and a
[decision plan](../data/v2_asof_plan_example.json). Each quote ID belongs
to exactly one source and contractual series, including quote type,
currency, reference, seniority, maturity, and pricing convention. Quote
type fixes expected units (basis points or percent of notional). Use a
fresh ID when an actual observation is updated rather than corrected:

- **as_of** is the original observation timestamp for a quote ID and does
  not change when corrected. **available_at** is when the strategy first
  could have received that version; use a known offset for both. A
  timestamp written by a later historical extract is not a substitute.
- Each visible chain starts at revision 0 with PUBLISH, proceeds in strict
  availability order through contiguous CORRECT revisions, and may end
  with CANCEL. CANCEL repeats the contract identity and origin but has
  no bid, ask, or recovery payload. Unknown delivery times fail the whole
  audit because they cannot be assigned to a decision.
- At each decision, reconstruct only visible chains. Select the latest
  observation for each distinct series and validate its age against the
  original observation, not its correction date. A stale, ambiguous,
  cancelled, or invalid latest quote leaves that series missing instead
  of silently falling back. Other sources and quote types never fill it.
- The decision schedule is strictly increasing and uses fixed contiguous
  train, validation and test windows. Complete coverage means every
  caller-declared series has a usable, as-delivered input. It does not
  establish comparable contract mappings or fill eligibility. Use test
  windows only after freezing the modeling choices.

## Locked synthetic fixture

At 10:00 the Aster display uses its original 104 bp mid; at 10:20, the
late correction makes it 121 bp. At 10:40 and 11:00 the quote is missing:
it has been cancelled and a newer observation arriving at 11:05 is
unavailable even though its origin is 10:58. At 11:20 Aster is usable
again at 109 bp, but the fresh Birch quote arrives at 11:21 while the
previous quote is stale. Both required series are present at 11:25.
Coverage is **1/1 train, 1/1 validation, 1/4 test**. A second source and
an upfront quote are present but cannot fill a missing required spread.

Tests verify a hand-checkpoint, late revisions, stale observations,
ambiguous observations, fail-closed chains, and that appending or
changing only future-delivered events cannot modify earlier selections.
Input and decision-plan SHA-256 digests are in the [audit](v2_asof_ledger.json).
Raw history must stay outside the repo unless separately cleared for
redistribution.

```sh
python -B -m unittest discover -s python -p test_v2_asof_ledger.py
python -B python/v2_asof_ledger.py data/v2_asof_quotes_example.csv data/v2_asof_plan_example.json --out asof_demo.json
```

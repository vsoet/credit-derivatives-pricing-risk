# Multi-trade netting and delayed variation margin

This deterministic example isolates **conditional loss given dealer default**. It
is not CVA, a regulatory capital calculation, a model of the law, a CDS market
calibration, or a trading result. The [Basel terminology for margin period of
risk](https://www.bis.org/committees/bcbs/basel-consolidated-guidelines/module/cri/40)
motivates separating the last actual collateral exchange from the eventual
close-out. The [Basel framework on netting](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/52/inforce/2023-01-01/published/2020-06-05)
motivates keeping unrelated sets distinct. These sources are **not** used as
pricing equations or as evidence that particular contracts may be netted.

## Assumptions and event order

- Marks are signed USD values to the investor; both sample trades share one
  surviving investor and one defaulting dealer. They are derivatives, not notes
  or bonds netted with a CDS. The user declares a legally nettable set; the code
  cannot decide enforceability. To model distinct sets, call separately and sum
  losses, never marks or collateral.
- Receive-only USD cash variation margin. On a scheduled business day let
  target = max(net pre-default mark - threshold, 0). Call or return cash if
  the absolute change is nonzero and meets the minimum transfer amount. Settle
  after the fixed lag, without overlapping calls. No initial margin, interest,
  haircut, FX, bilateral default, disputes, or cross-set collateral.
- Start with no collateral. Before default, settle due transfers before
  evaluating the day's call. Default takes precedence over transfers and calls
  on that day; unsettled transfers do not reduce loss. Hold the last settled
  balance through close-out. The supplied close-out mark must already include
  amounts due and unpaid where appropriate; this stylized example has none.
- Positive unsecured claim is max(sum of close-out marks - collateral held, 0).
  Default loss is this claim times (1 - dealer recovery). Negative claims
  produce no dealer-credit loss; excess cash collateral is returned at par.
  Losses are measured at close-out, not discounted to valuation date.

## Hand-checked USD example

At day 3 the dealer defaults, and at day 5 the marks are +210,000 and -90,000.
Recovery is 40%. With daily calls, a 10,000 threshold, and a 5,000 transfer
minimum, the balance at default is 25,000 with a one-day transfer lag and
45,000 without that lag. Day 3's transfer never settles.

| Treatment of identical trades | Unsecured claim | Default loss |
| --- | ---: | ---: |
| Separate uncollateralized sets | 210,000 | 126,000 |
| One netting set, no collateral | 120,000 | 72,000 |
| One set, one-day collateral settlement lag | 95,000 | 57,000 |
| One set, same-day collateral settlement | 75,000 | 45,000 |
| One set, one-day settlement, close-out on default day instead | 50,000 | 30,000 |

The observed gap adds 27,000 of loss relative to immediate close-out on this
path. It need not do so on every path: a reversal instead leaves a negative
net mark, zero credit loss and a full 25,000 collateral return. Margin timing
and offsetting claims matter separately. No case was chosen to estimate an
average loss or to assign a default probability.

Run from the project root:

```sh
python -B -m unittest discover -s python -p test_v2_netting.py
python -B python/v2_netting.py v2_netting_example.json
```

A further research gate is to generate marks using revaluation of clean CDS,
couple default dates explicitly to those marks or their drivers, and compare
the same paths under each netting/margin policy. Use paired samples and report
Monte Carlo error. That would still require market data and an independent
close-out model before claiming usable CVA.

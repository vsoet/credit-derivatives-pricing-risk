"""Synthetic unilateral dealer close-out with explicit same-dealer netting and cash VM."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from math import fsum, isfinite
from pathlib import Path


@dataclass(frozen=True)
class MarginTerms:
    """One-way cash margin from dealer, on an integer business-day grid."""
    threshold: float = 0.0
    minimum_transfer: float = 0.0
    call_interval: int = 1
    settlement_lag: int = 0

    def __post_init__(self):
        if any(not isfinite(x) or x < 0 for x in (self.threshold, self.minimum_transfer)):
            raise ValueError("threshold and minimum transfer must be finite and nonnegative")
        if (type(self.call_interval) is not int or type(self.settlement_lag) is not int
                or self.call_interval < 1 or not 0 <= self.settlement_lag <= self.call_interval):
            raise ValueError("require integer 0 <= settlement lag <= call interval")


@dataclass(frozen=True)
class Closeout:
    gross_positive_marks: float
    net_mark: float
    collateral_held: float
    collateral_applied: float
    collateral_returned: float
    unsecured_exposure: float
    default_loss: float
    settlement_log: tuple[tuple[int, float], ...]


def closeout(marks, *, default_day: int, close_day: int, recovery: float,
             terms: MarginTerms | None = None) -> Closeout:
    """One dealer, one declared set of nettable trades. marks[day][trade] are USD.

    All pre-default marks are ex-cash. Caller must supply close-out claims inclusive
    of any unpaid amounts under its convention; this model does not accrue them.
    Start day 0 with no cash collateral. Default precedes payments/calls on its day.
    No collateral moves after default, and excess held collateral is returned whole.
    """
    if (type(default_day) is not int or type(close_day) is not int
            or not 0 <= default_day <= close_day < len(marks)):
        raise ValueError("default and close-out days must be ordered and in bounds")
    if not isfinite(recovery) or not 0 <= recovery <= 1:
        raise ValueError("recovery must lie in [0, 1]")
    n = len(marks[0])
    if not n or any(len(row) != n or any(not isfinite(x) for x in row) for row in marks):
        raise ValueError("marks must provide one finite column per trade on every day")
    held = 0.0
    pending = None
    log = []
    if terms is not None:
        for day in range(default_day):
            if pending is not None and pending[0] == day:
                held = pending[1]
                log.append((day, held))
                pending = None
            if day % terms.call_interval == 0:
                target = max(fsum(marks[day]) - terms.threshold, 0.0)
                difference = abs(target - held)
                if difference > 0 and difference >= terms.minimum_transfer:
                    if terms.settlement_lag == 0:
                        held = target
                        log.append((day, held))
                    else:
                        pending = (day + terms.settlement_lag, target)
    net = fsum(marks[close_day])
    gross = fsum(max(x, 0.0) for x in marks[close_day])
    applied = min(max(net, 0.0), held)
    unsecured = max(net - held, 0.0)
    return Closeout(gross, net, held, applied, held - applied, unsecured,
                    (1.0 - recovery) * unsecured, tuple(log))


def audit():
    # Clean USD derivative marks. Trade B offsets A across the same declared set.
    # A worsening gap moves the positive exposure up after the last settled call;
    # the alternate reversal fixture shows overcollateralization and returns.
    path = [(80000,-60000), (100000,-65000), (125000,-70000),
            (150000,-75000), (170000,-80000), (210000,-90000)]
    reversal = path[:5] + [(45000,-55000)]
    vm = MarginTerms(10000, 5000, 1, 1)
    immediate = MarginTerms(10000, 5000, 1, 0)
    def calc(terms=None, day=5, marks=path):
        return closeout(marks, default_day=3, close_day=day, recovery=.4, terms=terms)
    # Separate trades (or same dealer with legally separate uncollateralized sets).
    # Gross positive marks never offset liabilities in other sets.
    separate = fsum(closeout([(row[i],) for row in path], default_day=3,
                             close_day=5, recovery=.4).default_loss for i in range(2))
    cases = {
        "separate_sets_no_vm_loss_usd": separate,
        "single_set_no_vm": asdict(calc()),
        "single_set_lagged_vm": asdict(calc(vm)),
        "single_set_same_day_vm": asdict(calc(immediate)),
        "single_set_immediate_close_lagged_vm": asdict(calc(vm, day=3)),
        "single_set_reversal_lagged_vm": asdict(calc(vm, marks=reversal)),
    }
    expected = {"separate_sets_no_vm_loss_usd": 126000,
                "single_set_no_vm": 72000, "single_set_lagged_vm": 57000,
                "single_set_same_day_vm": 45000,
                "single_set_immediate_close_lagged_vm": 30000,
                "single_set_reversal_lagged_vm": 0}
    for key, value in expected.items():
        actual = cases[key] if key == "separate_sets_no_vm_loss_usd" else cases[key]["default_loss"]
        if abs(actual - value) > 1e-8:
            raise RuntimeError(f"hand audit mismatch on {key}: {actual} != {value}")
    return {"scope": "deterministic synthetic paths; not a CVA estimate", "unit": "USD",
            "default_day": 3, "close_day": 5, "recovery": .4,
            "lagged_vm_terms": asdict(vm), "marks": path, "reversal_final_marks": reversal[-1],
            "cases": cases, "hand_checked_default_losses": expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(), indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

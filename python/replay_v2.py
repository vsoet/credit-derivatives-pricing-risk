"""Run the current V2 offline prototypes in a new directory, with provenance."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
from pathlib import Path
import subprocess
import sys

import numpy

from replay_v1 import compare, read_csv

ROOT = Path(__file__).resolve().parents[1]


def hashes(items, base):
    return {p.relative_to(base).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(items)}


def fit_tolerance(path):
    """Scale numerical replay tolerances by the units of fitted outputs."""
    report, _, field = path.partition(".json.")
    parts = re.split(r"[.\[]", field)
    if report == "v2_noisy_calibration":
        if "fitted_hazard" in parts or "hazards" in parts:
            return 1e-8
        if any("rmse" in key and key.endswith("_bp") for key in parts):
            return 1e-4
    if report == "v2_curve_challenge" and "thresholds" not in parts:
        if (any("rmse" in key and "_bp" in key for key in parts)
                or {"median_bp", "mean_delta_bootstrap_ci_bp"}.intersection(parts)):
            return 1e-4
    if report == "v2_calibration_example":
        if "hazards" in parts or "levels_annual" in parts:
            return 1e-8
        if "fitted_par_bp" in parts:
            return 1e-4
    return 2e-8


def comparison_values(value):
    """Keep solver iteration counts in the audit but check their contract, not equality."""
    if isinstance(value, list):
        return [comparison_values(item) for item in value]
    if isinstance(value, dict):
        output = {key: comparison_values(item) for key, item in value.items()}
        if "iterations" in output:
            count = output["iterations"]
            if type(count) is not int or not 1 <= count <= 250:
                raise ValueError(f"Invalid solver iteration count: {count!r}")
            output["iterations"] = "within solver limit"
        return output
    return value


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True,help="new output directory")
    args=cli.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1")
    def run(*command):
        subprocess.run([sys.executable,"-B",*command],cwd=ROOT,env=env,check=True)
    run("python/replay_v1.py","--out",str(out/"baseline"))
    run("python/v2_quote_input.py","data/v2_quotes_example.csv","--as-of",
        "2026-12-07T12:00:00Z","--max-age-hours","5","--out",str(out/"quote_validation.json"))
    run("python/v2_noisy_calibration.py",str(out/"v2_noisy_calibration.json"))
    run("python/v2_portfolio.py",str(out/"v2_portfolio.json"))
    run("python/v2_integration.py","--out",str(out/"quote_to_book"))
    run("python/v2_factor_risk.py",str(out/"v2_factor_risk.json"))
    run("python/v2_chronological.py",str(out/"v2_chronological.json"))
    run("python/v2_chrono_robustness.py",str(out/"v2_chrono_robustness.json"))
    run("python/v2_credit_instruments.py",str(out/"v2_credit_instruments.json"))
    run("python/v2_curve_challenge.py",str(out/"v2_curve_challenge.json"))
    run("python/v2_book.py","data/v2_book_example.json","--out",str(out/"v2_book_example.json"))
    run("python/v2_calibrate.py","data/v2_quotes_example.csv","data/v2_calibration_example.json","--out",str(out/"v2_calibration_example.json"))
    run("python/v2_cds_counterparty.py",str(out/"v2_cds_counterparty.json"))
    run("python/v2_dated.py","data/v2_dated_example.json","--out",str(out/"v2_dated_example.json"))
    run("python/v2_netting.py",str(out/"v2_netting.json"))
    run("python/v2_netting_risk.py",str(out/"v2_netting_risk.json"))
    run("python/v2_switching_marks.py",str(out/"v2_switching_marks.json"))
    run("python/v2_common_closeout.py",str(out/"v2_common_closeout.json"))
    run("python/v2_asof_ledger.py","data/v2_asof_quotes_example.csv","data/v2_asof_plan_example.json",
        "--out",str(out/"v2_asof_ledger.json"))
    run("python/v2_joint_snapshot.py","data/v2_asof_quotes_example.csv","data/v2_asof_plan_example.json",
        "data/v2_asof_discount_example.json","--out",str(out/"v2_joint_snapshot.json"))
    frozen = sorted(p for p in (ROOT/"results").glob("v2_*") if p.suffix in {".json", ".csv"})
    if len(frozen) != 18:
        raise ValueError(f"Expected 18 frozen V2 outputs, found {len(frozen)}")
    for reference in frozen:
        generated = out/reference.name
        if reference.suffix == ".csv":
            compare(read_csv(reference), read_csv(generated), reference.name)
        else:
            compare(comparison_values(json.loads(reference.read_text(encoding="utf-8"))),
                    comparison_values(json.loads(generated.read_text(encoding="utf-8"))), reference.name,
                    abs_tolerance=fit_tolerance)
    print(f"Matched {len(frozen)} frozen V2 outputs.")
    meta=dict(scope="V2 offline research prototypes; not a market-validation certificate",
              python=platform.python_version(),numpy=numpy.__version__,os=platform.system(),
              seed_noisy_calibration=784123,
              frozen_v2_outputs=hashes(frozen, ROOT),
              files=hashes(list(out.rglob("*.json"))+list(out.rglob("*.csv")),out),
              example_input=hashes([ROOT/"data"/"v2_quotes_example.csv",ROOT/"data"/"v2_book_example.json",ROOT/"data"/"v2_dated_example.json",ROOT/"data"/"v2_calibration_example.json",ROOT/"data"/"v2_asof_quotes_example.csv",ROOT/"data"/"v2_asof_plan_example.json",ROOT/"data"/"v2_asof_discount_example.json"],ROOT),
              code_hashes=hashes(list((ROOT/"python").glob("v2_*.py"))+[ROOT/"python"/"replay_v1.py"],ROOT))
    (out/"v2_manifest.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")
    print("V2 offline checkpoint reproduced.")


if __name__=="__main__":
    main()

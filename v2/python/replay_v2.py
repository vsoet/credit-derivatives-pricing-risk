"""Run the current V2 offline prototypes in a new directory, with provenance."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import subprocess
import sys

import numpy

ROOT = Path(__file__).resolve().parents[1]


def hashes(items, base):
    return {p.relative_to(base).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(items)}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True,help="new output directory")
    args=cli.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1")
    def run(*command):
        subprocess.run([sys.executable,"-B",*command],cwd=ROOT,env=env,check=True)
    run("-m","unittest","discover","-s","python")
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
    meta=dict(scope="V2 offline research prototypes; not a market-validation certificate",
              python=platform.python_version(),numpy=numpy.__version__,os=platform.system(),
              seed_noisy_calibration=784123,
              files=hashes(list(out.rglob("*.json"))+list(out.rglob("*.csv")),out),
              example_input=hashes([ROOT/"data"/"v2_quotes_example.csv",ROOT/"data"/"v2_book_example.json",ROOT/"data"/"v2_dated_example.json",ROOT/"data"/"v2_calibration_example.json",ROOT/"data"/"v2_asof_quotes_example.csv",ROOT/"data"/"v2_asof_plan_example.json",ROOT/"data"/"v2_asof_discount_example.json"],ROOT),
              code_hashes=hashes(list((ROOT/"python").glob("v2_*.py"))+[ROOT/"python"/"replay_v2.py"],ROOT))
    (out/"v2_manifest.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")
    print("V2 offline checkpoint reproduced.")


if __name__=="__main__":
    main()

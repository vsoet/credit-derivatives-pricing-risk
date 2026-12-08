"""Clean offline V1 baseline replay, without modifying checked-in evidence."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = {
    "validate.py": "steps_1_to_3.json",
    "cln_hedge.py": "steps_5_to_6.json",
    "closeout_stress.py": "closeout.json",
}
CSVS = ("step_6_scenarios.csv", "closeout_stresses.csv")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(a, b, name="output", *, abs_tolerance=None):
    # This replay checks archived outputs; the financial gates remain in each audit.
    if type(a) is not type(b):
        raise ValueError(f"type differs: {name}")
    if isinstance(a, float):
        atol = 2e-8 if abs_tolerance is None else abs_tolerance(name)
        if not (math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=2e-11, abs_tol=atol)):
            raise ValueError(f"number differs: {name}: {a} vs {b}")
    elif isinstance(a, dict):
        if a.keys() != b.keys():
            raise ValueError(f"fields differ: {name}")
        for k in a:
            compare(a[k], b[k], f"{name}.{k}", abs_tolerance=abs_tolerance)
    elif isinstance(a, list):
        if len(a) != len(b):
            raise ValueError(f"row count differs: {name}")
        for idx, (u, v) in enumerate(zip(a, b)):
            compare(u, v, f"{name}[{idx}]", abs_tolerance=abs_tolerance)
    elif a != b:
        raise ValueError(f"value differs: {name}: {a!r} vs {b!r}")


def read_csv(path):
    def cell(s):
        if s is not None and s.strip():
            try:
                return float(s)
            except ValueError:
                pass
        return s

    with path.open(encoding="utf-8", newline="") as stream:
        return [{k: cell(v) for k, v in row.items()} for row in csv.DictReader(stream)]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path, help="new output directory")
    out = cli.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "python"], cwd=ROOT, check=True)
    checked = []
    for script, name in SCRIPTS.items():
        subprocess.run([sys.executable, "-B", str(ROOT/"python"/script), str(out/name)],
                       cwd=ROOT, check=True)
        baseline = ROOT/"results"/name
        compare(json.loads(baseline.read_text(encoding="utf-8")),
                json.loads((out/name).read_text(encoding="utf-8")), name)
        checked.append({"file": name, "semantic_match": True, "exact_bytes": digest(out/name)==digest(baseline),
                        "sha256": digest(out/name), "baseline_sha256": digest(baseline)})
    for name in CSVS:
        baseline = ROOT/"results"/name
        compare(read_csv(baseline), read_csv(out/name), name)
        checked.append({"file": name, "semantic_match": True, "exact_bytes": digest(out/name)==digest(baseline),
                        "sha256": digest(out/name), "baseline_sha256": digest(baseline)})
    inputs = {"python/" + name: digest(ROOT/"python"/name) for name in SCRIPTS}
    for name in ("cds.py", "isda_usd.py", "requirements.txt"):
        inputs["python/" + name] = digest(ROOT/"python"/name)
    payload = {"baseline_public_commit": "ac7fffe64d5a7d208038438b9b77916cb4231bc7",
               "environment": {"python": platform.python_version(), "numpy": np.__version__,
                               "os": platform.system()},
               "inputs": inputs, "outputs": checked}
    (out/"manifest.json").write_text(json.dumps(payload, indent=2)+"\n", encoding="utf-8")
    print(f"Replayed {len(checked)} V1 outputs; test suite and all replay comparisons passed.")


if __name__ == "__main__":
    main()

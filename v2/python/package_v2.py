"""Generate a namespaced, installable V2 CLI source tree without editing V1."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
MODULES = ("cds", "cln_hedge", "validate", "v2_credit_instruments", "v2_book",
           "v2_quote_input", "v2_noisy_calibration", "isda_usd", "v2_dated", "v2_calibrate", "v2_cds_counterparty")
PACKAGE = "credit_research_toolkit"
VERSION = "0.2.0"
METADATA = """[build-system]
requires = ["setuptools==84.2.1", "wheel==0.45.1"]
build-backend = "setuptools.build_meta"

[project]
name = "credit-research-toolkit"
version = "0.2.0"
description = "Offline USD credit-book valuation and quote-quality research tools"
requires-python = ">=3.13,<3.14"
dependencies = ["numpy==2.1.3"]

[project.scripts]
credit-research-book = "credit_research_toolkit.v2_book:main"
credit-research-quotes = "credit_research_toolkit.v2_quote_input:main"
credit-research-dated = "credit_research_toolkit.v2_dated:main"
credit-research-calibrate = "credit_research_toolkit.v2_calibrate:main"

[tool.setuptools.package-data]
credit_research_toolkit = ["examples/*.json", "examples/*.csv"]
"""


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare(out):
    out.mkdir(parents=True,exist_ok=False)
    pkg=out/PACKAGE
    pkg.mkdir()
    (pkg/"__init__.py").write_text(f'"""Offline research CLI; not a trading system."""\n__version__ = "{VERSION}"\n',
                                  encoding="utf-8")
    manifest={}
    for name in MODULES:
        source=ROOT/"python"/f"{name}.py"
        text=source.read_text(encoding="utf-8")
        tree=ast.parse(text)
        modules=set(MODULES)
        for node in ast.walk(tree):
            if isinstance(node,ast.Import) and any(alias.name in modules for alias in node.names):
                raise ValueError(f"Unsupported internal import style in {name}")
        # The V1 sources shipped with the research repository retain their direct
        # script entry points. Only installed copies get package-relative imports.
        out_code, changes=re.subn(r"(?m)^(\s*from )("+"|".join(MODULES)+r")( import\b)",
                                  r"\1.\2\3",text)
        expected=sum(isinstance(n,ast.ImportFrom) and n.level==0 and n.module in modules
                     for n in ast.walk(tree))
        if expected!=changes:
            raise ValueError(f"Internal import conversion count mismatch in {name}")
        candidate=pkg/source.name
        candidate.write_text(out_code,encoding="utf-8")
        manifest[source.relative_to(ROOT).as_posix()]={"source_sha256":digest(source),
                         "packaged_sha256":digest(candidate),"relative_imports":changes}
    (out/"pyproject.toml").write_text(METADATA,encoding="utf-8")
    ex=pkg/"examples"
    ex.mkdir()
    for name in ("v2_quotes_example.csv","v2_book_example.json","v2_dated_example.json","v2_calibration_example.json"):
        shutil.copyfile(ROOT/"data"/name,ex/name)
    (out/"source_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path,help="new source staging directory")
    prepare(parser.parse_args().out.resolve())


if __name__=="__main__":
    main()

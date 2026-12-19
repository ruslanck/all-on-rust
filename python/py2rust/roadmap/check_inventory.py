#!/usr/bin/env python3
"""Offline inventory invariants. Does not install/import the inventoried projects."""
import csv
import json
import re
import sys
import subprocess
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
VALIDATED = {"cpython-stdlib-index","project-description","wheel-index","installed-index","official-docs","official-source"}
FIELDS = ["rank","tier","kind","distribution","import_name","status","first_api","rust_approach","scope_limit","source_url","reference_version","identity_check","identity_evidence"]
def require(ok, message):
    if not ok:
        raise SystemExit(message)
def normalized(name):
    return re.sub(r"[-_.]+","-",name).lower()
def main():
    with (ROOT / "libraries.csv").open(encoding="utf-8",newline="") as src:
        reader = csv.DictReader(src)
        require(reader.fieldnames == FIELDS,"CSV header changed")
        rows = list(reader)
    external = [r for r in rows if r["kind"] == "pypi"]
    require(len(external) >= 250,"expected >=250 third-party distributions")
    require(len({normalized(r["distribution"]) for r in external}) == len(external),"duplicate distribution")
    require(len({r['import_name'] for r in rows}) == len(rows),"duplicate import")
    require([int(r["rank"]) for r in rows] == list(range(1,len(rows)+1)),"noncontiguous rank")
    require([r["kind"] for r in rows] == sorted([r["kind"] for r in rows],reverse=True),"expected stdlib first")
    require(sorted({r["tier"] for r in rows}) == ["P1","P2","P3","P4","P5","P6","S1","S2","S3"],"unknown/missing tier")
    require(len(set(r["tier"] for r in rows)) == 1+sum(a["tier"] != b["tier"] for a,b in zip(rows,rows[1:])),"tier out of order")
    for r in rows:
        imp = r["import_name"]
        require(all(p.isidentifier() for p in imp.split(".")),f"invalid import name: {imp}")
        require(all(r[k].strip() for k in ("kind","first_api","rust_approach","scope_limit","source_url","identity_check")),f"missing metadata: {imp}")
        require(r["status"] in {"native-subset","separate-converter","queued"}, f"unknown status: {imp}")
        require(r["identity_check"] in VALIDATED|{"pypi-project","catalogued"},f"unknown type of identity evidence: {imp}")
        u = urlparse(r["source_url"])
        if r["kind"]=="stdlib":
            require(not r["distribution"] and u.hostname=="docs.python.org",f"bad stdlib row: {imp}")
        else:
            require(r["kind"]=="pypi" and bool(r["distribution"]) and u.hostname=="pypi.org",f"bad package source: {imp}")
        if r["identity_check"] in VALIDATED:
            require(bool(r["identity_evidence"]),f"missing identity evidence: {imp}")
    frontend=ROOT.parent/"py2rust.py"
    if frontend.is_file():
        counts=json.loads(subprocess.check_output([sys.executable,str(frontend),"--list-modules"],text=True))["modules"]
        native={r["import_name"] for r in rows if r["status"]=="native-subset"}
        require(native==set(counts),"native-subset statuses must match compiler registry")
    print(f"{len(rows)} entries; {len(rows)-len(external)} stdlib; {len(external)} distinct PyPI distributions")
    print("statuses:",dict(Counter(r["status"] for r in rows)))
    print("package identity evidence:",dict(Counter(r["identity_check"] for r in external)))
if __name__=="__main__":
    main()

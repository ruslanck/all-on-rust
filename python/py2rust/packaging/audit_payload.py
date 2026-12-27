"""Audit exact copied Py2Rust engine, roadmap and examples. No packages/network."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

def require(test, message):
    if not test:
        raise SystemExit(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify(root, lock):
    root, lock = Path(root), Path(lock)
    snapshot = json.loads(lock.read_text(encoding="utf-8"))
    require(snapshot["schema_version"] == 1 and snapshot["release"] == "0.2.0", "Unexpected snapshot version")
    require(snapshot["source_commit"] == "001387d43e26e762af0311645358c424ee57c5cc", "Unexpected engine source commit")
    require(snapshot["source_tree"] == "5a672ea0ba4d83095a3430cdaf547363d10e3525", "Unexpected engine source tree")
    expected = snapshot["files"]
    require(len(expected) == 489, "Unexpected file count")
    actual = {}
    for p in root.rglob("*"):
        require(not p.is_symlink(), f"Symlink in payload: {p}")
        if p.is_file():
            relative = p.relative_to(root).as_posix()
            require(p.suffix.lower() not in {".exe", ".dll", ".pyd", ".so", ".pyc", ".bin"}, f"Generated executable or cache in engine: {relative}")
            actual[relative] = {"size": p.stat().st_size, "sha256": sha(p)}
    require(actual == expected, "Engine snapshot mismatch; missing=%r extra=%r altered=%r" % (
        sorted(set(expected)-set(actual)), sorted(set(actual)-set(expected)),
        sorted(k for k in expected.keys() & actual.keys() if actual[k] != expected[k])))
    with (root/"roadmap"/"libraries.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    counts = collections.Counter(x["status"] for x in rows)
    require(len(rows) == 362 and counts == snapshot["inventory_counts"] == {"native-subset":239,"separate-converter":1,"queued":122}, "Roadmap counts mismatch")
    modules = sorted(x["import_name"] for x in rows if x["status"] == "native-subset")
    require(modules == snapshot["modules"] and len(set(modules)) == 239, "Roadmap module set mismatch")
    # Execute only the exact pinned compiler, not any example or user's Python.
    proc = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(root/"py2rust.py"),"--list-modules"],
                          capture_output=True, timeout=60, encoding="utf-8", check=True)
    metadata = json.loads(proc.stdout)
    require(not proc.stderr and sorted(metadata["modules"]) == modules and all(m["status"]=="partial" for m in metadata["modules"].values()), "Compiler capability inventory mismatch")
    require(metadata["modules"]["numba"]["decorators"] == ["njit"], "Numba metadata regression")
    examples = root/"examples"/"libraries"
    receipt = json.loads((examples/"manifest.json").read_text(encoding="utf-8"))
    require(len(receipt) == 240 and [x["rank"] for x in receipt] == list(range(1,241)), "Examples inventory mismatch")
    require(collections.Counter(x["verification"]["status"] for x in receipt) == {"PASS":239,"STATIC_TELEBOT":1}, "Example reference receipts mismatch")
    for item in receipt:
        rank, verification = item["rank"], item["verification"]
        require(rows[rank-1]["import_name"] == item["module"] == verification["module"], f"Wrong example module {rank}")
        require(sha(examples/item["filename"]) == verification["source_sha256"], f"Example bytes changed: {rank}")
        if "artifact" in verification:
            require(sha(examples/"expected"/verification["artifact"]) == verification["artifact_sha256"], f"Reference artifact changed: {rank}")
    print("PASS exact engine payload (489 files), 239 native partial modules, 240 examples (239 Linux-native and one separate static telebot).")

if __name__ == "__main__":
    require(len(sys.argv)==3, "usage: audit_payload.py ENGINE_DIR ENGINE_SNAPSHOT_JSON")
    verify(sys.argv[1], sys.argv[2])

"""Offline bounded ordered graph cases against CPython 3.12.16 and standalone Rust."""
import argparse
import graphlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r"""
mod adapter {
%ADAPTER%
}
fn decode(s: &str) -> String {
    String::from_utf8((0..s.len()).step_by(2).map(|i|
        u8::from_str_radix(&s[i..i+2],16).unwrap()).collect()).unwrap()
}
fn hex(s: &str) -> String {
    use std::fmt::Write;
    let mut out = String::new();
    for b in s.bytes() { write!(&mut out,"{b:02x}").unwrap(); }
    out
}
fn main() {
    use std::io::{self, BufRead, Write};
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let entries = line.split(';').skip(1).map(|entry| {
            let mut fields = entry.split(',');
            (decode(fields.next().unwrap()), fields.map(decode).collect::<Vec<_>>())
        }).collect::<Vec<_>>();
        let deps = entries.iter().map(|(_, deps)| deps.iter().map(String::as_str).collect::<Vec<_>>()).collect::<Vec<_>>();
        let graph = entries.iter().zip(deps.iter()).map(|((node,_),d)| (node.as_str(), d.as_slice())).collect::<Vec<_>>();
        let (prefix,nodes) = match adapter::static_order(&graph) {
            Ok(nodes) => ("ok",nodes), Err(cycle) => ("cycle",cycle),
        };
        write!(output,"{}",prefix).unwrap();
        for n in nodes { write!(output,",{}",hex(&n)).unwrap(); }
        writeln!(output).unwrap();
    }
}
"""


def oracle(entries):
    try:
        return "ok", tuple(graphlib.TopologicalSorter(dict(entries)).static_order())
    except graphlib.CycleError as exc:
        return "cycle", tuple(exc.args[1])


def encoded(entries):
    def hexstr(s):
        return s.encode("utf-8").hex()
    return "".join(";" + ",".join(map(hexstr, (k, *deps))) for k, deps in entries)


def expected(entries):
    status, seq = oracle(entries)
    return status + "".join("," + s.encode("utf-8").hex() for s in seq)


def literal(entries):
    return "{" + ",".join(repr(k) + ":" + repr(deps) for k, deps in entries) + "}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    opts = parser.parse_args()
    if not __debug__ or sys.implementation.name != "cpython" or sys.version_info[:3] != (3,12,16):
        parser.error("use the pinned CPython 3.12.16 reference without -O")
    if not (rustc := shutil.which(opts.rustc)):
        parser.error("rustc not found")
    converter = opts.converter.resolve()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8"}
    rng = random.Random(50)
    names = ("", "b", "雪", "\x00")
    edges = [[], [("a", [])], [("a", ["b","b"])],
             [("a", ["b"]),("a", []),("c", ("a",))],
             [("a", []),("b",["a"]),("c", ["b","b"])],
             [("a", ["a"])], [("x", ["y"]), ("a", ["b"]), ("b", ["a"])],
             [("😀",["'\n"]), ("'\n",['"\x00']), ('"\x00',["😀"])],
             [("a"*65536,[])],
             [(str(i), [str(i-1)] if i else []) for i in range(256)],
             [("a",["b"]*4096)]]
    samples = list(edges)
    for mask in range(1<<16):
        samples.append([(key, [pred for j,pred in enumerate(names) if mask>>(i*4+j)&1])
                        for i,key in enumerate(names)])
    for _ in range(16384):
        records = []
        ns = list(names) + ["😀", "a'\n", "\u200b", "x", "é"]
        rng.shuffle(ns)
        for k in rng.choices(ns,k=rng.randrange(12)):
            deps = rng.choices(ns,k=rng.randrange(8))
            records.append((k, deps if rng.randrange(2) else tuple(deps)))
        samples.append(records)
    input_data = ("\n".join(map(encoded,samples))+"\n").encode()
    output_data = ("\n".join(map(expected,samples))+"\n").encode()
    cli = edges + rng.sample(samples, 300)
    dag = [records for records in cli if oracle(records)[0]=="ok"]
    cycle = [records for records in cli if oracle(records)[0]=="cycle"][:12]
    with tempfile.TemporaryDirectory(prefix="aor-graphlib-") as tmp:
        tmp=Path(tmp)
        def run(args, **kw):
            return subprocess.run([str(x) for x in args], cwd=tmp, env=env,
                                  capture_output=True, timeout=90, **kw)
        def build(src, flags):
            result=run([rustc, "--edition=2021", *flags, src, "-o", "native"])
            assert result.returncode==0,result.stderr.decode()
        def translate(body):
            (tmp/"input.py").write_text(body,encoding="utf-8")
            result=run([sys.executable,converter,"input.py","-o","out.rs"])
            assert result.returncode==0,result.stderr.decode()
            return run([sys.executable,"input.py"])
        (tmp/"harness.rs").write_text(HARNESS.replace("%ADAPTER%",(ROOT/"native/graphlib.rs").read_text()),encoding="utf-8")
        for flags in ([],["-O"]):
            build("harness.rs",flags)
            proc=run([tmp/"native"],input=input_data)
            assert proc.returncode==0,proc.stderr.decode()
            assert proc.stdout==output_data,"native graph output differs"
            # Limit emitted literals per binary, avoid huge optimizer workloads.
            for start in range(0,len(dag),16):
                body="from graphlib import TopologicalSorter as T\n"
                for records in dag[start:start+16]:
                    body+=f"x = tuple(T(graph={literal(records)}).static_order())\nprint(x,len(x),bool(x))\n"
                reference=translate(body)
                assert reference.returncode==0,reference.stderr.decode()
                build("out.rs",flags)
                result=run([tmp/"native"])
                assert result.returncode==0 and result.stdout==reference.stdout,(result.stderr,reference.stdout,result.stdout)
            for records in cycle:
                reference=translate("from graphlib import TopologicalSorter as T\nprint(tuple(T("+literal(records)+").static_order()))\n")
                assert reference.returncode!=0
                build("out.rs",flags)
                failure=run([tmp/"native"])
                token=reference.stderr.splitlines()[-1].removeprefix(b"graphlib.")
                assert failure.returncode!=0 and not failure.stdout and token in failure.stderr,(token,failure.stderr)
            print(f"{'optimized' if flags else 'debug'}: {len(samples)} native graphs, {len(dag)} CLI DAGs, {len(cycle)} exact cycle diagnostics")
    return 0


if __name__=="__main__":
    raise SystemExit(main())

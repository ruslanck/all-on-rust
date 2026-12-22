"""Compare the plain-XML native subset against pinned CPython 3.12.16."""

import argparse
from itertools import product
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
HEADER = "import xml.etree.ElementTree as ET\n"


def valid_documents():
    yield "<root/>"
    yield " \t\r\n<root><label/><label>second</label><other>🍂</other></root>\r"
    yield '<root a="1 > 0" b=\'漢字\'><label a="☃">先\r\n後\r</label\t></root>'
    text = ("", "word", " ", "\t\n", "\r", "\r\n", "x\r\ny\rz", "CAFÉ", "чай", "世界", "☺️", "🌿")
    endings = ("", "<z/>extra", "<z>inside<q/>else</z>tail", "<z/><label/>")
    for first, last, ending in product(text, text, endings):
        yield f"<root><label>{first}{ending}</label><label>{last}</label><other /></root>"
    rng = random.Random(37)
    for _ in range(96):
        tree = rng.choices(("<label/>", "<label>  </label>", "<other>ok</other>", "<other><label>child</label></other>",
                            "<label>first<child />last</label>"), k=rng.randrange(1, 25))
        yield "<root>" + "".join(tree) + "</root>"
    yield "<root><label>leaf" + "<n>" * 30 + "deep" + "</n>" * 30 + "</label></root>"
    yield "<root><label/>" + "<n/>" * 4094 + "</root>"
    yield "<root><label " + " ".join(f"k{i}=\"v\"" for i in range(32)) + ">yes</label></root>"
    yield "<" + "t" * 128 + "><label>maximum name</label></" + "t" * 128 + ">"
    prefix, suffix = "<root><label>é</label>", "</root>"
    yield prefix + " " * (65_536 - len((prefix + suffix).encode())) + suffix


def source_for(docs):
    return HEADER + "".join(
        f"root = ET.fromstring({xml!r})\n"
        "name = root.findtext('label')\n"
        "print(name, root.findtext('label', default='backup'), root.findtext('other', 'backup'), "
        "root.findtext('absent', None), name is None, None is not name, bool(name), name == '', "
        "name != None, sep='|')\n"
        for xml in docs
    )


def ordinary_errors():
    yield "", "expected an XML element"
    yield "<root><child/></wrong>", "mismatched XML end tag"
    yield "<root a='v' a='w'/>", "duplicate XML attribute"
    yield "<root/><sibling/>", "unexpected data after the XML root"
    yield "<root><child>", "unterminated XML element"
    yield "<root a=bare/>", "expected a quoted XML attribute"
    yield "<root><label>invalid]]>text</label></root>", "unexpected CDATA terminator"
    yield "<root>line\x00</root>", "character is not allowed in XML 1.0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--converter", type=Path, default=ROOT / "py2rust.py")
    options = parser.parse_args()
    if sys.version_info[:3] != (3, 12, 16):
        parser.error("use the pinned reference CPython 3.12.16")
    if not (rustc := shutil.which(options.rustc)):
        parser.error("rustc not found")
    rustc, converter = Path(rustc).resolve(), options.converter.resolve()
    env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "PYTHONOPTIMIZE"):
        env.pop(name, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    oracle = "import runpy,sys;sys.stdout.reconfigure(newline='\\n');runpy.run_path(sys.argv[1],run_name='__main__')"

    with tempfile.TemporaryDirectory(prefix="aor-xml-") as tmp:
        cwd = Path(tmp)
        src, rust = cwd / "xml input.py", cwd / "input.rs"
        exe = cwd / ("input.exe" if os.name == "nt" else "input")
        empty = cwd / "empty runtime"
        empty.mkdir()

        def run(args, *, native=False):
            return subprocess.run([str(x) for x in args], cwd=empty if native else cwd,
                                  env=env | {"PATH": ""} if native else env,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=100)

        def prepare(program):
            src.write_text(program, encoding="utf-8")
            converted = run([sys.executable, "-I", converter, src, "-o", rust])
            assert converted.returncode == 0, converted.stderr
            assert b"mod py_xml" in rust.read_bytes()

        def build_run(flags):
            built = run([rustc, "--edition=2021", *flags, rust, "-o", exe])
            assert built.returncode == 0, built.stderr
            return run([exe], native=True)

        docs = list(valid_documents())
        for mode, flags in (("debug", []), ("optimized", ["-O"])):
            for offset in range(0, len(docs), 72):
                prepare(source_for(docs[offset:offset + 72]))
                expected = run([sys.executable, "-I", "-c", oracle, src])
                assert expected.returncode == 0, expected.stderr
                src.unlink()
                actual = build_run(flags)
                assert actual.returncode == 0 and not actual.stderr, actual.stderr
                assert actual.stdout == expected.stdout, (mode, offset, actual.stdout[:500])
            for bad, reason in ordinary_errors():
                prepare(HEADER + f"ET.fromstring({bad!r})\n")
                expected = run([sys.executable, "-I", "-c", oracle, src])
                assert expected.returncode != 0 and b"ParseError" in expected.stderr, expected.stderr
                src.unlink()
                actual = build_run(flags)
                assert actual.returncode == 1 and not actual.stdout, actual.stderr
                assert b"xml input.py:2:1: runtime error: xml.etree.ElementTree.ParseError:" in actual.stderr
                assert reason.encode() in actual.stderr and b"XML byte offset" in actual.stderr, actual.stderr
            print(f"{mode}: {len(docs)} valid XML documents, 8 invalid structures; results match CPython 3.12.16")


if __name__ == "__main__":
    main()

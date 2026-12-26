"""Offline integration checks for the native standard-library adapters.

    python3 tests/smoke_adapters.py --rustc /path/to/rustc
    python3 smoke_adapters.py --converter ../python/py2rust/py2rust.py

The reference runs on CPython. Actual output comes from a Rust program
compiled and run in a separate empty directory with no Python on PATH.
All inputs and generated outputs are temporary. No dependency is installed.
"""

import argparse
import json
import math
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap


HERE = Path(__file__).resolve().parent
CONVERTER = next((p for p in (HERE.parent / "py2rust.py",
                             HERE.parent / "python" / "py2rust" / "py2rust.py") if p.is_file()),
                 HERE.parent / "py2rust.py")


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--converter", type=Path, default=CONVERTER)
    options.add_argument("--rustc", default="rustc")
    options.add_argument("--timeout", type=int, default=45)
    args = options.parse_args()
    if not __debug__:
        options.error("run without Python's -O flag")
    if args.timeout < 1:
        options.error("--timeout must be positive")
    compiler = shutil.which(args.rustc)
    if not compiler:
        options.error("rustc not found, specify --rustc")
    rustc = Path(compiler).absolute()
    converter = args.converter.resolve()
    if not converter.is_file():
        options.error(f"translator not found: {converter}")

    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    native_env = env | {"PATH": ""}
    elapsed = {"tested": 0, "native": 0}
    failures = []

    def run(argv, cwd, run_env=env):
        return subprocess.run([str(x) for x in argv], cwd=cwd, env=run_env,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=args.timeout)

    def desc(proc):
        return (f"exit={proc.returncode}; stdout={proc.stdout[-600:].decode('utf-8', 'replace')!r}; "
                f"stderr={proc.stderr[-1600:].decode('utf-8', 'replace')!r}")

    def check(name, fn, *pos, **kw):
        elapsed["tested"] += 1
        try:
            fn(*pos, **kw)
        except (AssertionError, OSError, subprocess.TimeoutExpired) as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}")
        else:
            print(f"PASS {name}")

    with tempfile.TemporaryDirectory(prefix="aor-adapters-") as tmp:
        root = Path(tmp)
        begin = 0

        def case(source):
            nonlocal begin
            begin += 1
            folder = root / f"case {begin:02d}"
            folder.mkdir()
            name = folder / "test input.py"
            name.write_text(textwrap.dedent(source).lstrip("\n"), encoding="utf-8")
            return folder, name

        def positive(source, *, to_stdout=False, angles=False, exact_floats=False, golden312=None,
                     synthetic_env=None):
            folder, path = case(source)
            # Force LF in the reference even on Windows, keeping every actual
            # word and control byte from string.whitespace / string.printable.
            command = (
                r"import runpy, sys; sys.stdout.reconfigure(newline='\n'); "
                "runpy.run_path(sys.argv[1], run_name='__main__')"
            )
            isolate = folder / "empty runtime directory"
            isolate.mkdir()
            expected = (run([sys.executable, "-X", "utf8", "-c", command, path], isolate, synthetic_env)
                        if synthetic_env is not None else run([sys.executable, "-c", command, path], folder))
            assert expected.returncode == 0, f"invalid CPython reference: {desc(expected)}"
            build = folder / "build"
            build.mkdir()
            rust = build / "program.rs"
            translate = run([sys.executable, converter, path, *([] if to_stdout else ["-o", rust])], folder)
            assert translate.returncode == 0, f"translation failed: {desc(translate)}"
            if to_stdout:
                rust.write_bytes(translate.stdout)
            assert rust.is_file() and rust.stat().st_size, "no generated Rust file"
            path.unlink()
            binary = build / ("program.exe" if os.name == "nt" else "program")
            compiled = run([rustc, "--edition=2021", "-O", rust, "-o", binary], build)
            assert compiled.returncode == 0, f"rustc failed: {desc(compiled)}"
            elapsed["native"] += 1
            executed = run([binary], isolate, run_env=native_env if synthetic_env is None else synthetic_env)
            assert executed.returncode == 0, f"native binary failed: {desc(executed)}"
            if angles or exact_floats:
                # Compare the values independently of float repr differences.
                a = list(map(float, executed.stdout.split()))
                b = list(map(float, expected.stdout.split()))
                assert len(a) == len(b) and b
                for actual, ref in zip(a, b):
                    if exact_floats:
                        assert actual.hex() == ref.hex(), (actual.hex(), ref.hex())
                        continue
                    # Permit tiny differences in the platform's atan2, but
                    # never a changed sign bit at zero.
                    assert math.isclose(actual, ref, rel_tol=2e-15, abs_tol=0.0), (actual, ref)
                    if ref == 0.0:
                        assert math.copysign(1, actual) == math.copysign(1, ref), (actual, ref)
                return
            # For version-sensitive vectors, an installation with newer stdlib
            # behavior must not silently change the target (CPython 3.12).
            if golden312 is not None and sys.version_info[:2] == (3, 12):
                assert expected.stdout == golden312, "fixture disagrees with reference CPython 3.12"
            want = expected.stdout if golden312 is None else golden312
            assert executed.stdout == want, f"expected {want!r}; actual {executed.stdout!r}"

        def runtime_reject(source, line, token=b"complex components must be finite", python_error=None):
            folder, path = case(source)
            if python_error is not None:
                oracle = run([sys.executable, "-I", path], folder)
                assert oracle.returncode != 0 and python_error in oracle.stderr, desc(oracle)
            rust = folder / "test.rs"
            binary = folder / ("test.exe" if os.name == "nt" else "test")
            translated = run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            path.unlink()
            elapsed["native"] += 1
            executed = run([binary], folder, run_env=native_env)
            assert executed.returncode != 0 and not executed.stdout, desc(executed)
            assert f"{path.name}:{line}:".encode() in executed.stderr, desc(executed)
            assert token in executed.stderr, desc(executed)

        def rejection(source, *, token=None, line=2, marker=None):
            folder, path = case(source)
            output = folder / "existing.rs"
            prior = b"// preserve this existing output file\n"
            for mode in ("stdout", "new", "existing"):
                if mode == "existing":
                    output.write_bytes(prior)
                argv = [sys.executable, converter, path, *([] if mode == "stdout" else ["-o", output])]
                result = run(argv, folder)
                why = result.stderr.decode("utf-8", "replace")
                re_location = rf"{re.escape(path.name)}:{line}:[1-9][0-9]*(?![0-9])"
                assert result.returncode != 0, f"unexpected success in {mode} mode: {desc(result)}"
                assert not result.stdout.strip(), f"partial Rust source in {mode} mode: {desc(result)}"
                assert re.search(re_location, why), f"missing input location: {desc(result)}"
                assert token is None or token in why, f"diagnostic omits {token!r}: {desc(result)}"
                if mode == "existing":
                    assert output.read_bytes() == prior, "overwrote a previous .rs"
                else:
                    assert not output.exists(), "wrote partial file for invalid source"
                if marker is not None:
                    assert not (folder / marker).exists(), "converter executed input Python"

        def verify_manifest():
            folder, source = case("print(1)\n")
            result = run([sys.executable, converter, "--list-modules"], folder)
            assert result.returncode == 0, desc(result)
            report = json.loads(result.stdout)
            assert report["schema_version"] == 1
            version = run([sys.executable, converter, "--version"], folder)
            assert version.returncode == 0 and version.stdout.decode().strip() == (
                "py2rust " + report["py2rust_version"]
            ), desc(version)
            manifest = {
                "argparse": ([], ["ArgumentParser"]),
                "ast": ([], ["parse", "dump", "walk"]),
                "doctest": ([], ["DocTestParser"]),
                "weakref": ([], ["ref"]),
                "matplotlib": ([], ["plot", "savefig"]),
                "random": ([], ["Random"]),
                "locale": ([], ["localeconv"]),
                "gettext": ([], ["NullTranslations"]),
                "platform": ([], ["system"]),
                "socket": ([], ["inet_aton", "inet_ntoa"]),
                "concurrent": ([], ["Future"]),
                "asyncio": ([], ["run", "sleep"]),
                "threading": ([], ["Event"]),
                "queue": ([], ["SimpleQueue"]),
                "unittest": ([], ["TestCase"]),
                "warnings": ([], ["simplefilter", "warn"]),
                "traceback": ([], ["format_exception_only"]),
                "dis": (["opname"], []),
                "keyword": ([], ["iskeyword", "issoftkeyword"]),
                "tokenize": (["tok_name"], ["generate_tokens"]),
                "inspect": ([], ["signature"]),
                "contextlib": ([], ["nullcontext"]),
                "logging": (["INFO"], ["StreamHandler", "getLogger", "LogRecord"]),
                "array": ([], ["array"]),
                "calendar": ([], ["isleap", "monthrange"]),
                "time": ([], ["gmtime"]),
                "zoneinfo": ([], ["ZoneInfo"]),
                "uuid": ([], ["UUID"]),
                "ipaddress": ([], ["IPv4Address"]),
                "pathlib": ([], ["PurePosixPath"]),
                "posixpath": ([], ["join", "basename"]),
                "ntpath": ([], ["splitdrive", "basename"]),
                "graphlib": ([], ["TopologicalSorter"]),
                "colorsys": ([], ["rgb_to_hsv"]),
                "io": ([], ["BytesIO", "StringIO"]),
                "os": ([], ["getcwd", "getenv"]),
                "sys": (["argv"], []),
                "gzip": ([], ["decompress"]),
                "zlib": ([], ["compress", "decompress"]),
                "bz2": ([], ["decompress"]),
                "lzma": ([], ["decompress"]),
                "zipfile": ([], ["ZipFile"]),
                "tarfile": ([], ["open"]),
                "sqlite3": ([], ["connect"]),
                "shutil": ([], ["copyfile"]),
                "tempfile": ([], ["TemporaryDirectory"]),
                "glob": ([], ["iglob"]),
                "codecs": ([], ["decode"]),
                "re": ([], ["fullmatch"]),
                "html": ([], ["escape"]),
                "lxml": ([], ["fromstring"]),
                "xml": ([], ["fromstring"]),
                "defusedxml": ([], ["fromstring"]),
                "email": ([], ["format_datetime"]),
                "urllib": ([], ["quote"]),
                "http": ([], ["HTTPStatus"]),
                "toml": ([], ["loads"]),
                "tomli": ([], ["loads"]),
                "tomli_w": ([], ["dumps"]),
                "tomlkit": ([], ["parse", "dumps"]),
                "tomllib": ([], ["loads"]),
                "configparser": ([], ["ConfigParser"]),
                "shlex": ([], ["split"]),
                "fnmatch": ([], ["fnmatchcase"]),
                "base64": ([], ["b64decode", "b64encode"]),
                "binascii": ([], ["hexlify", "unhexlify"]),
                "struct": ([], ["pack", "unpack"]),
                "bisect": ([], ["bisect_left", "bisect_right"]),
                "cmath": ([], ["phase"]),
                "collections": ([], ["Counter"]),
                "copy": ([], ["copy"]),
                "dataclasses": ([], []),
                "attrs": ([], ["field"]),
                "cattrs": ([], ["unstructure"]),
                "pydantic": ([], []),
                "annotated_types": ([], ["Gt", "MinLen"]),
                "typing_extensions": ([], ["get_origin", "get_args"]),
                "packaging": ([], ["Version"]),
                "platformdirs": ([], ["user_cache_dir"]),
                "dateutil": ([], ["relativedelta"]),
                "boltons": ([], ["chunked"]),
                "more_itertools": ([], ["chunked"]),
                "toolz": ([], ["partition_all"]),
                "cachetools": ([], ["LRUCache"]),
                "pyrsistent": ([], ["pvector"]),
                "frozenlist": ([], ["FrozenList"]),
                "sortedcontainers": ([], ["SortedList"]),
                "bidict": ([], ["bidict"]),
                "immutables": ([], ["Map"]),
                "rpds": ([], ["HashTrieMap"]),
                "frozendict": ([], ["frozendict"]),
                "multidict": ([], ["MultiDict"]),
                "yarl": ([], ["URL"]),
                "decorator": ([], ["decorator"]),
                "tqdm": ([], ["tqdm"]),
                "munch": ([], ["Munch"]),
                "addict": ([], ["Dict"]),
                "pendulum": ([], ["date"]),
                "dateparser": ([], ["parse"]),
                "yaml": ([], ["safe_dump", "safe_load"]),
                "ruamel.yaml": ([], ["YAML"]),
                "parsedatetime": ([], ["Calendar"]),
                "isodate": ([], ["parse_date"]),
                "iso8601": ([], ["parse_date"]),
                "pytz": ([], ["timezone"]),
                "pytz_deprecation_shim": ([], ["timezone"]),
                "holidays": ([], ["country_holidays"]),
                "tzdata": ([], []),
                "arrow": ([], ["get"]),
                "wrapt": ([], ["ObjectProxy"]),
                "structlog": ([], ["ReturnLogger"]),
                "loguru": ([], []),
                "colorlog": ([], ["ColoredFormatter"]),
                "typer": ([], ["Typer"]),
                "click": ([], ["echo"]),
                "rich": ([], ["Text"]),
                "termcolor": ([], ["colored"]),
                "colorama": (['Back.BLACK', 'Back.BLUE', 'Back.CYAN', 'Back.GREEN', 'Back.LIGHTBLACK_EX', 'Back.LIGHTBLUE_EX', 'Back.LIGHTCYAN_EX', 'Back.LIGHTGREEN_EX', 'Back.LIGHTMAGENTA_EX', 'Back.LIGHTRED_EX', 'Back.LIGHTWHITE_EX', 'Back.LIGHTYELLOW_EX', 'Back.MAGENTA', 'Back.RED', 'Back.RESET', 'Back.WHITE', 'Back.YELLOW', 'Fore.BLACK', 'Fore.BLUE', 'Fore.CYAN', 'Fore.GREEN', 'Fore.LIGHTBLACK_EX', 'Fore.LIGHTBLUE_EX', 'Fore.LIGHTCYAN_EX', 'Fore.LIGHTGREEN_EX', 'Fore.LIGHTMAGENTA_EX', 'Fore.LIGHTRED_EX', 'Fore.LIGHTWHITE_EX', 'Fore.LIGHTYELLOW_EX', 'Fore.MAGENTA', 'Fore.RED', 'Fore.RESET', 'Fore.WHITE', 'Fore.YELLOW', 'Style.BRIGHT', 'Style.DIM', 'Style.NORMAL', 'Style.RESET_ALL'], []),
                "tabulate": ([], ["tabulate"]),
                "babel": ([], ["format_decimal"]),
                "humanize": ([], ["intcomma"]),
                "inflection": ([], ["underscore", "camelize"]),
                "inflect": ([], ["engine"]),
                "slugify": ([], ["slugify"]),
                "text_unidecode": ([], ["unidecode"]),
                "unidecode": ([], ["unidecode"]),
                "wcwidth": ([], ["wcwidth", "wcswidth"]),
                "emoji": ([], ["demojize"]),
                "chardet": ([], ["detect"]),
                "charset_normalizer": ([], ["from_bytes"]),
                "idna": ([], ["encode", "decode"]),
                "datetime": ([], ["date"]),
                "decimal": ([], ["Decimal"]),
                "enum": ([], []),
                "fractions": ([], ["Fraction"]),
                "functools": ([], ["reduce"]),
                "heapq": ([], ["heappush", "heappop"]),
                "itertools": ([], ["repeat", "islice"]),
                "csv": ([], ["reader"]),
                "json": ([], ["dumps"]),
                "msgspec": ([], ["decode", "encode"]),
                "msgpack": ([], ["packb", "unpackb"]),
                "ujson": ([], ["dumps", "loads"]),
                "json5": ([], ["loads"]),
                "cbor2": ([], ["dumps", "loads"]),
                "jsonschema": ([], ["Draft202012Validator"]),
                "jmespath": ([], ["search"]),
                "xmltodict": ([], ["parse"]),
                "bs4": ([], ["BeautifulSoup"]),
                "jsonpointer": ([], ["resolve_pointer"]),
                "referencing": ([], ["Registry", "Resource"]),
                "fastjsonschema": ([], ["compile"]),
                "jsonpickle": ([], ["encode"]),
                "jsonpatch": ([], ["apply_patch"]),
                "orjson": ([], ["dumps", "loads"]),
                "simplejson": ([], ["dumps", "loads"]),
                "math": (["pi", "e", "tau"], ["sqrt", "isqrt", "floor", "ceil", "trunc", "fabs"]),
                "six": ([], ["iteritems"]),
                "numbers": ([], []),
                "operator": ([], [
                    "abs", "add", "concat", "contains", "eq", "floordiv", "ge", "gt", "index",
                    "le", "lt", "mod", "mul", "ne", "neg", "not_", "pos", "pow", "sub",
                    "truediv", "truth",
                ]),
                "statistics": ([], ["median"]),
                "string": ([
                    "ascii_letters", "ascii_lowercase", "ascii_uppercase", "digits",
                    "hexdigits", "octdigits", "printable", "punctuation", "whitespace",
                ], []),
                "stringprep": ([], ["in_table_a1"]),
                "textwrap": ([], ["dedent"]),
                "unicodedata": ([], ["normalize"]),
                "difflib": ([], ["SequenceMatcher"]),
                "pprint": ([], ["pformat"]),
                "typing": ([], ["cast"]),
                "types": ([], ["SimpleNamespace"]),
            }
            assert set(report["modules"]) == set(manifest)
            for name, (constants, functions) in manifest.items():
                actual = report["modules"][name]
                expected = {"status": "partial", "constants": sorted(constants),
                            "functions": sorted(functions)}
                if name == "fractions":
                    expected["required_result_attribute"] = {"Fraction": ["numerator", "denominator"]}
                if name == "decimal":
                    expected["required_result_method"] = {"Decimal": "as_tuple()"}
                    expected["as_tuple_fields"] = ["sign", "digits", "exponent"]
                if name == "decorator":
                    expected["required_use"] = 'one immediate top-level @decorator(caller) on a plain int-returning function with 0..4 required ordinary positional int parameters; preceding plain caller has unannotated callback plus identical int parameters and int return; direct callback calls only, no recursion, dynamic values, options, variadic or other decorators; static Rust original and wrapper preserve target signature'
                if name == "tqdm":
                    expected["required_use"] = 'immediate for over tqdm(one positional inline list/tuple display of 0..4096 int/i128 expressions, disable=True literal) or tqdm(range(1..3 positional int/i128 expressions), disable=True literal); range length <=4096, nonzero step, unshadowed builtin; evaluate inputs once in order, yield ints lazily with no progress output; no TQDM_ environment overrides, named sources, stored wrappers, options, enabled rendering or other APIs'
                if name == "munch":
                    expected["required_use"] = 'immediate Munch(one positional inline dict display).field; 0..4096 pairs, literal public ASCII keys 1..64 bytes excluding Python keywords and dict/Munch method names, nonbool signed i128 value expressions; evaluate all values once left-to-right, last duplicate wins, missing field raises AttributeError; no dynamic keys, stored Munch, mutation, other options or APIs'
                if name == "addict":
                    expected["required_use"] = 'immediate Dict(one positional inline dict display).existing_field; 1..4096 pairs, literal public ASCII keys 1..64 bytes excluding Python keywords and dict/Dict method names, nonbool signed i128 value expressions; evaluate all values once left-to-right, last duplicate wins; no dynamic keys, missing/autovivification, stored Dict, mutation, other options or APIs'
                if name == "pendulum":
                    expected["required_use"] = 'immediate date(year, month, day).add(days=n).isoformat(); four nonbool signed i128 int expressions, Gregorian years 0001..9999 and integer day arithmetic, constructor validation before evaluating days; no stored Date objects, other keywords, timezones or APIs'
                if name == "dateparser":
                    expected["required_use"] = "immediate parse(one positional str, languages=['en']).isoformat(); exact valid Gregorian ASCII YYYY-MM-DD, years 0001..9999; naive midnight ISO timestamp; no invalid dates, other parser forms, languages, arguments, stored datetime objects or APIs"
                if name == "yaml":
                    expected["required_use"] = 'safe_load(one positional explicit str literal): canonical ASCII signed i128 decimal or YAML 1.1 true/false/yes/no/on/off in lower/title/upper case, optional LF or LF...LF; safe_dump(one positional int or bool expression): exact canonical scalar with LF...LF; no other types, grammar, documents, tags, aliases, streams, options or API'
                if name == "ruamel.yaml":
                    expected["required_use"] = "immediate YAML(typ='safe').load(one positional literal str); 1..4096 ASCII bytes, signed decimal i128 (leading zeros decimal), exact true/True/TRUE false/False/FALSE, null/Null/NULL/~, alphabetic words separated by spaces (YAML 1.2 yes/on are strings); returns native int/bool/None/str; no dynamic input, other scalar forms, collections, tags, anchors, aliases, directives, streams, saved loaders, options or APIs"
                if name == "parsedatetime":
                    expected["required_use"] = 'immediate Calendar().parse(one str, sourceTime=inline naive datetime(3..6 positional signed i32 literals))[1] or [0][literal 0..8]; strict valid ASCII YYYY-MM-DD target year 1000..9999, source Gregorian years 0001..9999; successful date-only status and numeric struct_time fields, preserving source clock and weekday/year-day; no relative/invalid targets, clocks, options, stored objects or APIs'
                if name == "isodate":
                    expected["required_use"] = 'immediate parse_date(one positional str).isoformat(); exact ASCII YYYY-MM-DD, Gregorian years 0001..9999; numeric month 00 maps to default January in isodate 0.7.2; no other parser forms, stored date objects, arguments or APIs'
                if name == "iso8601":
                    expected["required_use"] = 'immediate parse_date(one positional str).isoformat(); exact ASCII YYYY-MM-DDTHH:MM:SS[.fraction 1..6 digits](Z|+00:00), Gregorian years 0001..9999 and ordinary time 00:00:00..23:59:59, canonical +00:00, six fractional digits only when nonzero, default Decimal context; no other parser forms, offsets, zones, stored datetime objects, parameters or APIs'
                if name == "pytz":
                    expected["required_use"] = "immediate timezone('UTC').localize(datetime(year,month,day[,hour,minute,second,microsecond])).isoformat(); UTC literal, 3..7 positional signed i32 nonbool integer literals, no keywords, Gregorian years 0001..9999, canonical +00:00, six fractional digits only when nonzero; no other zones, stored objects, timezone data, DST or APIs"
                if name == "pytz_deprecation_shim":
                    expected["required_use"] = "timezone('UTC').utcoffset(one positional None or inline datetime with signed i32 literals); immutable zero timedelta fields, display, truth, comparison and total_seconds; tzinfo absent, None or explicit UTC; no warnings for this API, no saved timezone, other zones, tzdata access, clock or APIs"
                if name == "holidays":
                    expected["required_use"] = "immediate literal valid ASCII 2024-MM-DD in/not in country_holidays('US', years=[2024]) or len(country_holidays('US', years=[2024])); one comparison, exact positional country and single years list keyword; native US federal calendar table from holidays 0.111; no mapping objects, names, other years/countries/options or APIs"
                if name == "tzdata":
                    expected["required_use"] = "immediate importlib.resources.files(imported tzdata module).joinpath(literal 'zoneinfo/UTC').read_bytes(); exact 111 bytes from tzdata 2026.6 pinned wheel, native embedded bytes value; only explicit importlib.resources imports and aliases for this chain, no filesystem/network/resource objects/other paths or APIs"
                if name == "arrow":
                    expected["required_use"] = 'immediate get(one positional str).isoformat(); exact ASCII YYYY-MM-DDTHH:MM:SS[.fraction 1..6 digits](Z|+00:00), valid Gregorian years 0001..9999, midnight 24:00:00 rollover, six fractional digits only when nonzero, canonical +00:00; no other parser forms, offsets, zones, stored Arrow objects, parameters or APIs'
                if name == "wrapt":
                    expected["required_use"] = 'immediate ObjectProxy(one positional int/i128, bool, str, or list[int] expression).__wrapped__; evaluate once and return original supported value, list aliases retained; 0..65536 UTF-8 bytes for str, 0..4096 list items; no stored proxy, forwarded attributes, proxy mutation, other types/options or APIs'
                if name == "structlog":
                    expected["required_use"] = 'immediate ReturnLogger().info(one positional str expression) -> unchanged str; zero-argument constructor, 0..65536 UTF-8 bytes, evaluate once; top-level structlog imports/aliases only, no stored logger, other levels/types/arguments/options, testing submodule, processors or logging I/O'
                if name == "loguru":
                    expected["required_use"] = 'standalone logger.remove(), add(one positional zero-argument io.StringIO buffer, format=one of five fixed literal formats), info(one positional str or literal format with one {} plus one positional str); remove default first, one active in-memory sink; Linux without LOGURU_ overrides; shared aliases/getvalue, preserve raw message and append LF; 0..65536 UTF-8 bytes message/record/stream; no real log I/O, background, other options or APIs'
                    expected["singleton_members"] = {"logger": ["remove", "add", "info"]}
                if name == "colorlog":
                    expected["required_use"] = 'immediate ColoredFormatter([literal fixed %-format], [force_color=literal bool]).format(logging.LogRecord(literal ASCII name, INFO or 20, literal ASCII pathname, literal nonnegative lineno, str, (), None)); message <=65536 UTF-8 bytes; four literal formats with optional %(reset)s suffix, default green INFO/reset and FORCE_COLOR/NO_COLOR presence; no stored formatter/record, other levels/options/fields or logging I/O'
                if name == "typer":
                    expected["required_use"] = 'static Typer() or Typer(add_completion=False), one top-level @app.command() function with required unshadowed positional str and None/omitted return annotation, final app() or exact __main__ guard; Linux explicit original script argv[0], basename 1..128 ASCII [A-Za-z0-9._-], one positional 0..4096 UTF-8 byte str or -- followed by str; no options/help/completion, dynamic command registration or other APIs'
                if name == "click":
                    expected["required_use"] = 'standalone echo(one positional str expression, file=io.StringIO() buffer expression, nl=True literal); zero-argument StringIO with click import, shared aliases, truth and getvalue(); strip complete ASCII CSI escape sequences, append LF; 0..65536 UTF-8 bytes per input, accumulated output <=65536 bytes; no disk, implicit stdout/stderr, context, other colors/options/stream types or CLI APIs'
                if name == "rich":
                    expected["required_use"] = 'immediate rich.text.Text(one positional str expression).plain -> str; 0..4096 UTF-8 bytes before filtering; remove exactly U+0007 U+0008 U+000B U+000C U+000D, preserve all other Unicode scalar values; evaluate once; no stored Text, styles, markup, spans, rendering, options or other APIs'
                if name == "termcolor":
                    expected["required_use"] = "colored(one positional str expression, literal 'red' positional or color='red', force_color=True) -> str; 0..4096 UTF-8 bytes, ANSI SGR red prefix ESC[31m and reset ESC[0m, preserve text exactly, evaluate once, ignore terminal and environment; no other types, colors, options, terminal configuration or other APIs"
                if name == "colorama":
                    expected["required_use"] = 'direct Fore/Back/Style.NAME string constants, from colorama import namespace or module aliases; 38 explicit ASCII ANSI SGR sequences (8 standard and 8 bright Fore/Back colors plus RESET, Style.BRIGHT/DIM/NORMAL/RESET_ALL); ordinary str values; no namespace values, mutation, reflection, init/deinit, terminal translation, options or other APIs'
                if name == "tabulate":
                    expected["required_use"] = "tabulate(one positional literal list/tuple table, tablefmt='plain') -> str; rows literal list/tuple, rectangular 1..64 rows x 1..16 columns, cells literal str 1..128 bytes printable ASCII 0x20..0x7e first ASCII letter and no trailing space, exclude case-insensitive nan/inf/infinity; text columns left-aligned, max width plus 2 spaces, no last-column padding or final newline; no dynamic cells, numeric parsing, empty/multiline/ANSI/Unicode cells, headers, other options or APIs"
                if name == "babel":
                    expected["required_use"] = "format_decimal(one positional signed i128 int expression, locale='en_US' literal) -> str; magnitude <=10**25-1, default Decimal context (precision28), comma groups and minus sign; numbers submodule only, evaluate once; no bool/float/Decimal, other locales/arguments/options, modified context or APIs"
                if name == "humanize":
                    expected["required_use"] = 'intcomma(one positional int expression) -> str; nonnegative signed-i128 0..i128::MAX, default English locale decimal ASCII comma groups of three; evaluate argument once; no bool, negative, other numeric types, string/bytes, kwargs/options, localization or other APIs'
                if name == "inflection":
                    expected["required_use"] = 'underscore(one positional str), camelize(one positional str) -> str; default options only; 1..4096 ASCII bytes, grammar [A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)* for underscore and only _ separators for camelize; acronym and lower/digit-to-upper boundaries, lowercase underscore; camelize uppercase segment first char, preserve remainder; no Unicode, namespace, leading digit, repeated/edge separators or other APIs'
                if name == "inflect":
                    expected["required_use"] = 'immediate engine().plural(one positional str) -> str; zero-argument default engine; explicit 139 lowercase ASCII ordinary English nouns, <=16 bytes, regular s/es/y and listed irregular/same forms only; no other words, case variants, Unicode, whitespace, counts, engine state, mutation or other API'
                if name == "slugify":
                    expected["required_use"] = "slugify(str) -> str for <=4096 bytes; ASCII alnum, SP TAB CR LF and -_./!?:; only; lowercase and collapse separators to default hyphen; exactly one positional str, no options/entities/Unicode"
                if name == "text_unidecode":
                    expected["required_use"] = "unidecode(str) -> str for <=4096 UTF-8 bytes; ASCII passthrough and selected conventional Russian Cyrillic letters; exactly one positional str; no options or general transliteration"
                if name == "unidecode":
                    expected["required_use"] = "unidecode(str) -> str for <=4096 UTF-8 bytes; ASCII passthrough and selected conventional Russian Cyrillic letters; exactly one positional str; no options or general transliteration"
                if name == "wcwidth":
                    expected["required_use"] = "wcwidth(str) -> int for empty or one Unicode scalar; wcswidth(str) -> int for <=4096 UTF-8 bytes; Unicode 18.0.0, default narrow ambiguous width and grapheme state; exactly one positional str; no options or terminal overrides"
                if name == "emoji":
                    expected["required_use"] = "demojize(str) -> str, exactly one positional str plus optional literal language='en'; <=4096 UTF-8 bytes, ASCII and Russian letters plus 86 specified emoji sequences with longest matching; no arbitrary Unicode, custom delimiters, options or general emoji vocabulary"
                if name == "chardet":
                    expected["required_use"] = "immediate detect(bytes)[literal encoding/confidence/mime_type], exactly one positional bytes argument; 1..4096 printable ASCII plus TAB/LF/CR, excluding escape/markup markers and binary magic; language and other keys/options unsupported; no general detector or dict"
                if name == "charset_normalizer":
                    expected["required_use"] = "immediate from_bytes(bytes).best().encoding -> str, exactly one positional bytes argument; up to 2560 bytes, strict UTF-8, optional UTF-8 BOM, empty or restricted ASCII or Russian lowercase single-script text; bounded punctuation/word lengths; no options or general encoding detection"
                if name == "idna":
                    expected["required_use"] = "encode(str) -> bytes, decode(str or ASCII bytes) -> str; one positional argument plus optional literal uts46=False only; ASCII LDH and bounded lowercase Latin-1/Russian Cyrillic IDNA2008 labels, canonical Punycode, ASCII dot only, up to 63 encoded bytes per label and 253 per domain (254 with trailing dot), no network/mapping/normalization"
                if name == "yarl":
                    expected["required_use"] = "URL(one positional str), 1..4096 ASCII bytes, lowercase http(s):// plus simple DNS host, no port/credentials/fragment/dot segments, printable ASCII percent decoding only; .path, .query first-str indexing/len/truth/getall(str) ordered fresh read-only list[str] display/len/truth/index, no default/mutation/other APIs"
                if name == "multidict":
                    expected["required_use"] = "MultiDict() or one positional inline list/tuple of 0..4096 inline list/tuple str/int pairs; keys <=4096 UTF-8 bytes; exact nonbool int/i128 values; positional getall(str) gives fresh list[int] in insertion order, duplicate keys preserved; missing KeyError; len counts all pairs, truth/aliases; no default, mutation, subscript, display, ordering, comparison or other APIs"
                if name == "frozendict":
                    expected["required_use"] = "frozendict() or one positional inline dict of 0..4096 str to nonbool int pairs; keys <=4096 UTF-8 bytes; duplicate keys last wins; positional get(str,int) with required explicit int default, str lookup, len/truth; no repr/formatting, ordering, comparison, mutation or other APIs"
                if name == "rpds":
                    expected["required_use"] = 'HashTrieMap() or one positional inline dict of 0..4096 str to nonbool int pairs; keys <=4096 UTF-8 bytes; duplicate keys last wins, all pairs evaluated once in order; positional insert(str,int) returns immutable map preserving old aliases; str lookup, len/truth; no repr/formatting, ordering, comparison, membership, mutation or other APIs'
                if name == "immutables":
                    expected["required_use"] = "Map() or one positional inline dict of 0..4096 str to nonbool int pairs; keys <=4096 UTF-8 bytes; duplicate keys last wins; positional set(str,int) returns immutable map preserving old aliases; str lookup, len/truth; no repr/formatting, ordering, comparison, mutation or other APIs"
                if name == "bidict":
                    expected["required_use"] = "bidict() or one positional inline dict of 0..4096 str pairs (each <=4096 UTF-8 bytes); last duplicate key wins before duplicate-value validation; read-only inverse, aliases, str lookup, len/truth; no object formatting, mutations, membership, comparisons or other APIs"
                if name == "pyrsistent":
                    expected["required_use"] = "pvector() or one positional inline list/tuple of 0..4096 exact nonbool int/i128 expressions; append(one positional int) returns a new immutable vector preserving old aliases; chaining, len/truth/index/display; max4096 elements, no slices, comparisons, membership, iteration, mutation or other APIs"
                if name == "frozenlist":
                    expected["required_use"] = "FrozenList() or one positional/items= inline int list/tuple or named list[int]; signed i128 nonbool, 0..4096 items, independent snapshot; named or immediate constructor freeze() and append(one positional int) return None; .frozen, len/truth/index/display, shared aliases; frozen append RuntimeError; no other mutation, comparisons, iteration or APIs"
                if name == "sortedcontainers":
                    expected["required_use"] = "SortedList() or one positional/iterable= inline list/tuple of 0..4096 exact int/i128 expressions; named or immediate constructor .add and .bisect_left one positional/value= int; shared aliases, len/truth/index/display; max4096 elements; no keyed sorting, membership/comparisons, iteration or other APIs"
                if name == "cachetools":
                    expected["required_use"] = "LRUCache(int maxsize positional or maxsize=; 0..4096), str key <=4096 UTF-8 bytes, exact int/i128 values; single subscript assignment/read/del, membership without touch, len/truth/maxsize/currsize, named clear(), shared aliases; no general map or other APIs"
                if name == "toolz":
                    expected["required_use"] = 'partition_all(int n, inline list/tuple of 0..4096 int/i128 expressions) in direct for; n within signed index-size range, n<=0 empty, n>4096 subset error; immutable int tuple groups, len/truth/index/eq-ne/display/iteration; no named source, saved iterator, kwargs or other APIs'
                if name == "boltons":
                    expected["required_use"] = 'chunked(inline int list/tuple or named list[int], int size) in direct for; 0..4096 signed i128 integer items, size 1..4096, source then size evaluated once, eager snapshot after size, fresh mutable list[int] per group, final partial; no stored outer list, count/fill/other options or APIs'
                if name == "more_itertools":
                    expected["required_use"] = 'chunked(inline list/tuple of 0..4096 int/i128 expressions, int n) in direct for; 0<=n<=4096, fresh mutable list[int] per lazy group, last partial; no named source, saved iterator, strict/other keywords or other APIs'
                if name == "dateutil":
                    expected["required_use"] = '(datetime.date.fromisoformat(literal ASCII YYYY-MM-DD) + relativedelta(months=1)).isoformat(); exact one literal int 1 keyword, proleptic Gregorian month-end clamp, year 1..9999; no standing dates/deltas, other operations or API'
                if name == "platformdirs":
                    expected["required_use"] = 'user_cache_dir(one str positional or appname=); Linux only; 1..255 UTF-8 bytes single component, no slash/backslash/dot components/ASCII controls; explicit absolute Unicode HOME and optional empty/absolute XDG_CACHE_HOME, each <=4096 UTF-8 bytes without ASCII controls; lexical read-only paths, no directory creation or passwd fallback, no other API'
                if name == "packaging":
                    expected["required_use"] = 'Version(one str positional or version=), ASCII PEP440 within 1024 bytes and u64 numeric components; immutable normalization/display/str/plain interpolation/truth, six comparisons between Versions, epoch/major/minor/micro, public/base_version and is_prerelease/is_postrelease/is_devrelease; no other API'
                if name == "typing_extensions":
                    expected["required_use"] = "get_origin/get_args of literal unshadowed list[int] positional or tp=; native list/int type descriptors and immutable singleton tuple; print/str/plain interpolation/truth, eq-ne, descriptor identity, tuple len and int index; no other generic or reflective typing APIs, validation, mutation or general tuple"
                if name == "annotated_types":
                    expected["required_use"] = "Gt(gt) or MinLen(min_length), one signed i128 int excluding bool as positional or exact keyword; immutable metadata records, field access/display/str/truth/eq-ne; accepts negative MinLen as nonvalidating reference does; no coercion, mutation, ordering, identity, other APIs or Annotated/validation integration"
                if name == "pydantic":
                    expected["class_bases"] = ["BaseModel"]
                    expected["required_use"] = "top-level BaseModel subclass with 1..64 required int/str fields; exact named arguments, read-only model and model_dump() mapping of these fields; no coercion, defaults, options, validators, mutation, other APIs or general dicts"
                if name == "cattrs":
                    expected["required_use"] = "unstructure(one positional supported attrs.define record with 1..64 required int/i128 fields); fresh ordered read-only dict subset, print/str/plain interpolation, len/truth, literal known str-key projections, equality/inequality independent of order/class; no dataclass, kwargs, dynamic keys, mutation, converters, hooks, iteration, other APIs or general dicts"
                if name == "attrs":
                    expected["decorators"] = ["define"]
                    expected["required_use"] = "single top-level @define or @define(); 1..64 required public ASCII int fields, optional zero-argument field() marker, positional i128 construction, read-only record fields/display/str/truth/equality; no defaults, options, mutation, hooks, ordering, reflection or legacy attr module"
                if name == "dataclasses":
                    expected["decorators"] = ["dataclass"]
                    expected["required_use"] = (
                        "bare @dataclass; required int fields, positional int construction, read-only records"
                    )
                if name == "enum":
                    expected["class_bases"] = ["IntEnum"]
                    expected["required_use"] = (
                        "top-level IntEnum with signed integer literal members; Class.MEMBER.name or .value"
                    )
                if name == "collections":
                    expected["required_result_method"] = {"Counter": "most_common(n)"}
                    expected["required_use"] = "Counter(inline int list/tuple).most_common(positional int n)"
                if name == "copy":
                    expected["required_use"] = "copy(one positional list[int]); fresh outer storage, exact i128 elements"
                if name == "functools":
                    expected["required_use"] = (
                        "reduce(direct binary int function, inline int list/tuple, positional int initializer)"
                    )
                if name == "itertools":
                    expected["required_use"] = "for loop header (possibly inside islice)"
                if name == "six":
                    expected["classinfo"] = ["string_types"]
                    expected["required_use"] = 'iteritems(inline str->int dict display) in direct for with two distinct simple name targets; 0..4096 pairs, keys <=4096 UTF-8 bytes, i128 nonbool values, first insertion order/last duplicate value, all inputs evaluated once left-to-right before loop; isinstance(supported str/int/bool/float/complex/bytes/None expression, imported string_types) with unshadowed builtin, evaluate once; no saved dict/iterator/type tuple, kwargs, unpacking dict, mutation, other types or APIs'
                if name == "numbers":
                    expected["classinfo"] = ["Integral"]
                    expected["required_use"] = (
                        "isinstance(int/bool/float/str value, imported Integral); no ABC registration"
                    )
                if name == "toml":
                    expected["required_use"] = 'loads(one positional ASCII TOML literal <=4096 bytes); LF/CRLF, spaces, comments, bare names 1..64, unique one-level tables and keys, canonical signed decimal i128/bool/restricted quoted ASCII str without escapes; known literal subscripts, len/truth, read-only; no files, duplicates or other syntax/API'
                if name == "tomli":
                    expected["required_use"] = 'loads(one positional ASCII TOML literal <=4096 bytes); LF/CRLF, spaces, comments, bare names 1..64, unique one-level tables and keys, canonical signed decimal i128/bool/restricted quoted ASCII str without escapes; known literal subscripts, len/truth, read-only; no files, duplicates or other syntax/API'
                if name == "tomli_w":
                    expected["required_use"] = 'dumps(one positional inline dict display of 0..64 distinct literal Unicode str keys <=256 UTF-8 bytes and typed str/i128/bool values); each value evaluated once in order, str <=4096 UTF-8 bytes; default key quoting and escaping, no kwargs, duplicates, floats, unpacking, nested values, files or other API'
                if name == "tomlkit":
                    expected["required_use"] = 'immediate dumps(parse(one positional ASCII TOML literal <=4096 bytes)); printable ASCII, LF/CRLF, comments, unique bare keys and one-level tables, canonical signed decimal i128/bool/restricted quoted str without escapes; unchanged source only, no stored documents or other grammar/API'
                if name == "tomllib":
                    expected["required_use"] = "loads(one positional TOML literal <=65536 UTF-8 bytes); bare names, one-level tables, bool/str/decimal i128; known literal subscripts, len/truth; no files"
                if name == "defusedxml":
                    expected["required_use"] = 'immediate defusedxml.ElementTree.fromstring(one positional valid literal plain XML str <=65536 UTF-8 bytes, optional exact forbid_dtd=True).tag/.text/get(simple literal ASCII attribute name); root depth1 max depth32, <=4096 elements, <=32 unique attrs/element, ASCII names [A-Za-z_][A-Za-z0-9_-]{0,127}, XML 1.0 allowed scalars, EOL/attribute whitespace normalization; root text before first child or None, absent attribute None; all references, DTD, namespaces, other markup, dynamic input, malformed XML, I/O, stored elements and other API rejected; narrower grammar, not general defusedxml security equivalence'
                if name == "lxml":
                    expected["required_use"] = 'immediate etree.fromstring(one positional literal XML str or strict UTF-8 bytes).tag/.text; one root, <=65536 UTF-8 bytes, ASCII names <=128 bytes, depth<=32, elements<=4096, <=32 unique quoted attributes per element; ordinary XML 1.0 raw characters, normalized CRLF/CR, first root text before child or None; no references, BOM prefix, DTD, declarations, comments, PI, CDATA, namespaces, other options, dynamic data, stored elements, I/O or APIs'
                if name == "xml":
                    expected["required_use"] = ("xml.etree.ElementTree.fromstring(one positional XML literal <=65536 UTF-8 bytes); "
                                                "Element.findtext(positional literal direct-child tag, optional literal str/None default); "
                                                "plain XML only, no references, namespaces, other markup or I/O")
                if name == "datetime":
                    expected["required_use"] = ("datetime.date.fromisoformat(one positional literal ASCII YYYY-MM-DD).isoformat(); "
                                                "immediate use only; no compact or week dates, clock or arithmetic")
                if name == "email":
                    expected["required_use"] = ("email.utils.format_datetime(inline datetime with signed i32 literals and explicit UTC "
                                                "tzinfo, optional literal bool usegmt); no other time zones or datetime operations")
                if name == "posixpath":
                    expected["required_use"] = (
                        "posixpath.join(1..8 positional str expressions or sole a=); "
                        "basename(one str expression, positional or p=); lexical POSIX only, no filesystem"
                    )
                if name == "matplotlib":
                    expected["required_use"] = 'matplotlib.pyplot only: one direct top-level plot(xs, ys), then one direct top-level savefig(literal "out.svg"); positional lists/tuples of int/float expressions or named list[int], no bool; equal lengths 2..127, finite abs<=1e6, nonconstant span >=1e-6*max(1,maxabs); snapshot at plot, default line geometry and fixed SVG viewBox, simple native ticks; exclusive new output, no overwrite/other paths/figure objects/GUI/config/other APIs; not pixel or full pyplot parity'
                if name == "random":
                    expected["required_use"] = 'Random(one positional nonnegative int expression in signed i128 range, not bool).random() -> float; immediate first 53-bit MT19937 result matching CPython 3.12.16 integer seeding, fresh generator every call; no stored generator/method, other seed types, default/system entropy, global state, cryptographic use or other APIs'
                if name == "locale":
                    expected["required_use"] = 'localeconv() zero-argument immediate subscript by one of the 18 known literal str field keys; fixed C locale only (CPython 3.12.16 Linux CHAR_MAX=127), str/int/fresh list[int] results; no whole dictionary, stored call, host locale/environment, files, setlocale or other APIs'
                if name == "gettext":
                    expected["required_use"] = 'NullTranslations() inline zero-argument constructor only; gettext(one positional str) -> str, ngettext(two positional str expressions and signed i128 int, not bool) -> str, singular if n == 1 else plural; all arguments evaluated left to right; no stored instance/method, fallback, catalog, locale, files, installation or other APIs'
                if name == "platform":
                    expected["required_use"] = 'system() no arguments -> str; Rust target OS linux -> Linux, windows -> Windows, macos -> Darwin, other targets fail at call; native target selection, not translator host; no environment access, commands, OS probes or other APIs'
                if name == "socket":
                    expected["required_use"] = 'inet_aton(one positional str expression): four canonical decimal ASCII octets 0..255, no leading zeros except 0; inet_ntoa(one positional bytes expression, exactly four bytes); native bytes/string conversion in network byte order; reject legacy short/octal/hex/whitespace and NUL, no sockets, network, DNS or other APIs'
                if name == "concurrent":
                    expected["required_use"] = 'concurrent.futures.Future() no arguments; set_result(one positional signed i128 int, not bool) -> None (no binding of None), result() -> int only completed; shared single-threaded state, aliases/reassignment, object truth, identity/equality with Future; repeat set_result emits InvalidStateError: FINISHED without object repr; pending result fails explicitly (no wait); no timeout, cancellation, executors, threads, formatting, ordering or other API'
                if name == "asyncio":
                    expected["required_use"] = 'Top-level typed async def (existing scalar/bytes positional arguments and return or None); direct run(name(args)) in module-level expressions only; await sleep(literal int 0) in coroutine returns None, no binding None; actual Rust single-task Future/yield, sequential runs; no stored coroutine, arbitrary await, nested run, tasks, timers, event-loop access, concurrency or other API'
                if name == "threading":
                    expected["required_use"] = 'Event() no arguments; single-threaded shared boolean flag initially false; set()/clear() -> None (no binding of None), is_set() -> bool, aliases/reassignment, object truth, Event-to-Event identity and equality; no waits, threads, timeout, synchronization, GIL, formatting, ordering or other API'
                if name == "queue":
                    expected["required_use"] = "SimpleQueue() no arguments; shared FIFO of up to 4096 signed i128 int values (not bool); put(one positional int expression) -> None (no binding of None), get_nowait() -> int (queue.Empty on empty), empty() -> bool, alias/reassignment and object truth; no blocking, concurrency, timeout, qsize, formatting, object comparisons or other API"
                if name == "weakref":
                    expected["required_use"] = "ref(one positional array('B') expression), no callback; stored/cloned weak refs, zero-arg dereference yields optional strong handle, aliases/reassignment and single-name del for array/ref/result; identity comparisons involving result with array/None/result, bool/truth; no repr, equality/hash of weak refs, optional array methods, other object types, cycles or other APIs"
                if name == "doctest":
                    expected["required_use"] = 'DocTestParser().get_examples(one positional literal printable ASCII/LF <=65536 bytes, <=4096 split lines, <=256 PS1 prompts) in direct simple for loop; zero-arg constructor; same-indent immediate >>> and ... prompts followed by space or empty, output indentation and blank lines; read-only Example.source/want/lineno/indent; no tabs/CR, doctest: directives, Traceback (, stored parser/result, example execution or other API'
                if name == "unittest":
                    expected["required_use"] = 'standalone TestCase().assertEqual(a, b): zero-argument immediate constructor, exactly two positional expressions of the same type int (i128), str (<=65536 UTF-8 bytes each), or list[int] (<=4096 items each); evaluate once left-to-right, native equality, AssertionError on mismatch; integer message exact, bounded first-difference diagnostics for str/list without CPython diffs or traceback; no msg, stored cases, inheritance, runner, other APIs'
                if name == "warnings":
                    expected["required_use"] = 'standalone simplefilter(one literal action default/ignore/always), warn(one str expression[, unshadowed builtin UserWarning]); fresh default, dedup by message and call line, reset on each filter call, <=65536 UTF-8 bytes per message and <=4096 registry entries; basename and line stderr without source text, no environment filters, other categories/actions, stacklevel, hooks or other APIs'
                if name == "traceback":
                    expected["required_use"] = "format_exception_only(ValueError([one str expression])) or format_exception_only(ValueError, ValueError([one str expression])); builtin ValueError only, immutable one-line list, Unicode scalar strings, no raise, traceback objects, notes, mutation or other APIs"
                if name == "dis":
                    expected["required_use"] = 'opname[one signed i128 int expression]; CPython 3.12.16 immutable 267-name table including placeholders, negative indices and IndexError bounds; no bool, slices, whole table, mutation, bytecode processing or other API'
                if name == "keyword":
                    expected["required_use"] = "iskeyword(one positional str expression), issoftkeyword(one positional str expression); exact case-sensitive CPython 3.12.16 hard/soft keyword tables (35/4), Unicode without normalization; no lists, mutation or other API"
                if name == "tokenize":
                    expected["required_use"] = "generate_tokens(io.StringIO(literal ASCII assignment <=4096 bytes).readline) in direct simple for loop; NAME, =, unsigned decimal/base-prefixed integer token with single underscore separators, spaces/tabs around = and trailing, optional LF/CRLF; native TokenInfo fields type/string/start/end/line/exact_type and print/str, tok_name[token.type or token.exact_type], coordinate literal index; no evaluation, stream/generator storage, other syntax or APIs"
                if name == "ast":
                    expected["required_use"] = "parse(one positional ASCII str literal <=4096 bytes, mode='eval'); immutable expression AST, Name/unsigned int 0..i128::MAX, unary +/- and binary +,-,*,/,//,%,**, <=256 nodes (including operators/context), <=32 depth (root=1); dump(node[, include_attributes=literal bool]) and direct for node in walk(tree), native fields/byte coordinates and BFS; no evaluation, runtime parsing, direct field access, mutation or other API"
                if name == "inspect":
                    expected["required_use"] = 'str(inspect.signature(f)): direct name of a static typed top-level function; 0..64 required positional/positional-only parameters, ASCII identifier names 1..64 bytes and non-keywords, int/float/complex/bool/str/bytes annotations and None return, unshadowed annotation builtins; no defaults, decorators, varargs, keyword-only args, stored Signature, runtime reflection or other API'
                if name == "contextlib":
                    expected["required_use"] = 'with nullcontext([one positional value]) [as ordinary_name]: single item; int/float/complex/bool/str/bytes/list[int], None or zero arguments without as; evaluate once, same-name scope and aliases retained; no context object storage, closing, exception interception, multiple items or other API'
                if name == "logging":
                    expected["required_use"] = 'INFO constant (20); LogRecord only as immediate colorlog formatter argument; getLogger(one positional ASCII literal name [A-Za-z0-9_-]{1,64}, not root), StreamHandler(); standalone addHandler(handler), warning(str); aliases and shared per-name registry, identity deduplication, default stderr/lastResort, <=256 loggers and <=256 attached handlers per logger, <=65536 UTF-8 bytes per message; fresh process, UTF-8 writable stderr, no hierarchy, format arguments, root/global configuration, files or other API'
                if name == "argparse":
                    expected["required_use"] = 'ArgumentParser() or ArgumentParser(prog=literal ASCII 1..24); standalone add_argument(literal public ASCII identifier 1..24) exactly once per parser, parse_args() on explicit startup argv, string field/Namespace repr/equality; default help and English usage, exit 0/2, POSIX basename, UTF-8 C locale 80 columns; no other options or APIs'
                if name == "sqlite3":
                    expected["required_use"] = "connect(literal ':memory:').execute(literal 'SELECT ?, ...', inline tuple/list of int or bool expressions).fetchone(); connection binding/alias permitted, 1..16 anonymous positional projections, SQL <=1024 UTF-8 bytes with ASCII case-insensitive SELECT, whitespace space/tab/CR/LF and optional terminal semicolon, INTEGER signed 64-bit, immutable integer tuple; no cursors retained, tables, general SQL, filesystem, native SQLite library or other API"
                if name == "tarfile":
                    expected["required_use"] = "open(fileobj=inline BytesIO(one positional bytes expression), mode='r:').getnames(); archive binding/alias permitted, read-only printable ASCII name list, uncompressed USTAR regular files/directories, unsigned header checksum and strict framing, input <=65536 bytes, <=126 members, 512-byte alignment; no links, GNU/PAX, compression, extraction or paths on disk"
                if name == "zipfile":
                    expected["required_use"] = 'ZipFile(inline BytesIO(one positional bytes expression)).namelist()/read(one positional str expression); archive binding/alias permitted, read-only printable ASCII name list, ZIP32 stored/deflate, strict framing and CRC on read; input <=65536 bytes, <=256 unique names of 1..1024 bytes, each output <=4194304 bytes; no extra fields, comments, data descriptors, encryption, ZIP64, multidisk or paths on disk'
                if name == "lzma":
                    expected["required_use"] = 'decompress(one positional bytes expression); one XZ stream with single LZMA2 filter, compressed/uncompressed chunks, NONE/CRC32/CRC64, strict framing/index; <=4096 blocks, <=65536 chunks, input <=4300000 bytes, output <=4194304 bytes; no SHA256, other filters, format variants, trailing bytes or other API'
                if name == "bz2":
                    expected["required_use"] = "decompress(one positional bytes expression); single BZh1-9 bzip2 stream, up to 4096 ordinary blocks, strict block/combined CRC and zero padding, input <=4300000 bytes, output <=4194304 bytes; no randomized blocks, trailing bytes or other API"
                if name == "zlib":
                    expected["required_use"] = 'compress/decompress(one positional bytes expression); RFC1950 default 32 KiB window, deterministic stored blocks for compress, stored/fixed/dynamic DEFLATE for decompress, strict Adler32; raw <=4194304 bytes, wire <=4198400 bytes; no dictionary, trailing bytes or other API'
                if name == "gzip":
                    expected["required_use"] = 'decompress(one positional bytes expression); single RFC1952 gzip member, stored/fixed/dynamic DEFLATE, strict CRC32/ISIZE and header CRC when present, compressed <=1048576 bytes, output <=4194304 bytes; no trailing bytes or other API'
                if name == "shutil":
                    expected["required_use"] = 'copyfile(two positional str expressions); Linux x86_64 private cwd (0700, current euid), regular source <=16777216 bytes, two basenames <=255 UTF-8 bytes, exclusive new 0600 destination, no symlinks or overwrite; requires procfs and umask permits owner-rw'
                if name == "tempfile":
                    expected["required_use"] = "TemporaryDirectory() in direct single with/as simple name; Linux x86_64 explicit absolute canonical private TMPDIR (0700, current euid), umask permits owner-rwx; verified owned empty directory only, no recursive removal or concurrent external mutation"
                if name == "glob":
                    expected["required_use"] = "iglob(one positional literal '*') in direct simple for loop; one working directory, visible Unicode names, <=4096 names/1048576 UTF-8 bytes, unspecified order"
                if name == "sys":
                    expected["required_use"] = ("argv: read-only list[str]; first runtime argument is the original script argv[0]; "
                                                "1..4096 Unicode scalar arguments, total <=1048576 UTF-8 bytes")
                if name == "os":
                    expected["required_use"] = ("getcwd(); getenv(positional str[, str or literal None]); "
                                                "Unicode scalar values, explicit read-only process queries; no other API")
                if name == "io":
                    expected["required_use"] = 'BytesIO() or BytesIO(one positional bytes expression <=65536 bytes); read([int or literal None]), seek(int[, int]), tell(); shared cursor, no files; StringIO inline tokenize literal reader, or zero-argument append-only buffer/truth/getvalue() with click/loguru import for explicit in-memory output'
                if name == "colorsys":
                    expected["required_use"] = 'rgb_to_hsv(three positional finite float expressions in [0,1]); immutable tuple of three floats, no int/bool coercion or other API'
                if name == "graphlib":
                    expected["required_use"] = 'tuple(TopologicalSorter(literal str graph).static_order()); <=256 mapping pairs and nodes, <=4096 dependency occurrences, <=65536 UTF-8 bytes; ordered list/tuple predecessors; no other API'
                if name == "ntpath":
                    expected["required_use"] = (
                        "ntpath.splitdrive(one str expression, positional or p=); "
                        "basename(one str expression, positional or p=); lexical Windows only, read-only tuple[str], no filesystem"
                    )
                if name == "pathlib":
                    expected["required_use"] = (
                        "pathlib.PurePosixPath(0..8 positional Unicode string literals, total <=65536 UTF-8 bytes)."
                        "name/suffix/parts; read-only tuple[str], no filesystem"
                    )
                if name == "ipaddress":
                    expected["required_use"] = (
                        "ipaddress.IPv4Address(one ASCII string literal <=65536 bytes, positional or address=).compressed; "
                        "CPython 3.12.16 strict decimal octets; immediate access only; no network"
                    )
                if name == "uuid":
                    expected["required_use"] = (
                        "uuid.UUID(one ASCII string literal <=65536 bytes, positional or hex=).hex; "
                        "CPython 3.12.16 parsing; immediate access only; no generation"
                    )
                if name == "zoneinfo":
                    expected["required_use"] = (
                        "ZoneInfo('UTC').utcoffset(one positional None or inline datetime with signed i32 literals); "
                        "zero timedelta; UTC only, no timezone database or clock"
                    )
                if name == "time":
                    expected["required_use"] = (
                        "time.gmtime(one positional signed integer literal); UTC, POSIX seconds "
                        "[-62135596800, 253402300799], CPython 3.12.16 Linux struct_time"
                    )
                if name == "calendar":
                    expected["required_use"] = (
                        "calendar.isleap(one positional int); calendar.monthrange(two positional int values); "
                        "signed i128, Gregorian, CPython 3.12.16 tuple display and literal indexing"
                    )
                if name == "http":
                    expected["required_use"] = ("http.HTTPStatus(one positional signed i128 integer literal).phrase; "
                                                "CPython 3.12.16 registry; immediate access only; no HTTP I/O")
                if name == "urllib":
                    expected["required_use"] = ("urllib.parse.quote(one str expression, optional literal str safe default '/'; "
                                                "UTF-8; no bytes, alternate encodings, decoding or I/O)")
                if name == "html":
                    expected["required_use"] = "escape(one positional str, optional literal bool quote default True; second positional or keyword); no unescape"
                if name == "configparser":
                    expected["required_use"] = "ConfigParser(interpolation=None); read_string(literal INI <=65536 UTF-8 bytes), get(literal ASCII section, literal ASCII option); no files or interpolation"
                if name == "shlex":
                    expected["required_use"] = "split(positional str[, literal False][, literal True]); literal default comments/posix may be named; read-only list[str], no shell execution"
                if name == "fnmatch":
                    expected["required_use"] = "fnmatchcase(positional str, literal str <=1024 Unicode scalars); *, ?, positive ASCII classes/ranges only; case-sensitive, no path normalization"
                if name == "re":
                    expected["required_use"] = "fullmatch(literal ASCII pattern <=1024, str); literal atoms, positive ASCII classes/ranges, ?, *, +; direct truth tests or identity with None only"
                if name == "codecs":
                    expected["required_use"] = "decode(positional bytes, literal 'utf-8', literal 'strict'); no other encodings or error handlers"
                if name == "array":
                    expected["required_use"] = "empty array(literal 'B'); append(positional int), tobytes(), len and truth; no other typecodes or initializers"
                if name == "struct":
                    expected["required_use"] = "pack(literal format, int) or unpack(literal format, bytes); <I, >I, <h only; unpack returns a singleton int tuple"
                if name == "binascii":
                    expected["required_use"] = "hexlify(one positional bytes); unhexlify(one positional bytes); no separators or whitespace"
                if name == "base64":
                    expected["required_use"] = "b64encode(positional bytes); b64decode(positional bytes, validate=True); standard alphabet only"
                if name == "csv":
                    expected["required_use"] = "for row in reader(inline list/tuple of str); default excel dialect only"
                if name == "simplejson":
                    expected["required_use"] = 'dumps(one positional None/bool/int/str/list[int], optional literal ensure_ascii=True/False); loads(one positional valid JSON str literal <=4096 UTF-8 bytes: null/bool/i128/Unicode scalar str/flat int array); no other arguments, invalid documents, dynamic decoding or I/O'
                if name == "orjson":
                    expected["required_use"] = 'dumps(one positional str/int/bool/None or inline flat dict 0..64 distinct literal Unicode str keys <=256 UTF-8 bytes and scalar values), returns bytes; str <=4096 UTF-8 bytes, int [-2^63,2^64-1], left-to-right once, default compact UTF-8; loads(one literal str/UTF-8 bytes <=4096 bytes, valid JSON scalar only str/int/bool/null in same range); no floats, arrays, nested values, duplicate keys, dynamic loads, surrogate code points, kwargs or other API'
                if name == "msgpack":
                    expected["required_use"] = 'packb(one positional typed str/bytes/int, optional literal bool use_bin_type, default True; payload <=4096 bytes, int [-2^63,2^64-1]); unpackb(one literal bytes <=4101 bytes, optional literal bool raw, default False; exactly one valid str/raw/bin/int scalar, payload <=4096 bytes, UTF-8 scalar str when raw=False); no collections, float/bool/null, trailing bytes, dynamic unpack, other options or APIs'
                if name == "jsonpatch":
                    expected["required_use"] = 'apply_patch(typed flat list[int] <=4096, literal patch list 0..64 add/remove/replace dicts, optional in_place literal bool default False); canonical one-level array /0../4096 or /- only add, signed i128 literal value, true mutates list aliases, false detached copy; inline flat literal object <=64 unique Unicode-scalar str keys <=256 UTF-8 bytes and literal str/i128/bool/null values, one RFC6901 token with ~0/~1, valid known remove/replace, add upserts, total key/path/string payload <=4096 bytes, intermediate <=64 fields; immediate known key/len/bool for object only, either in_place bool on fresh literal; no dynamic patch, nested/root paths, objects stored, other ops/hooks/options/files'
                if name == "jsonpickle":
                    expected["required_use"] = 'encode(one positional flat typed list[int] <=4096 elements, required unpicklable=literal False); signed i128 int elements, default stdlib JSON backend spacing, result str, argument evaluated once; no bool elements, decoding, other options/hook/classes/backend mutation/files'
                if name == "fastjsonschema":
                    expected["required_use"] = 'immediate compile(one literal schema dict)(one literal scalar/flat list/flat string-key dict); schema only optional type (one of seven JSON types) and required (unique literal str list <=64), instance finite f64/i128/bool/null/Unicode-scalar str or <=64 scalar fields/items, key <=256 UTF-8 bytes, aggregate key/string payload <=4096; scalar return unchanged, container immediate known literal key/in-range index or unshadowed len/bool; runtime type then required validation with reference exception message, no traceback parity; no nested values, references, other keywords/options, dynamic instances, stored validator/container or arbitrary loading'
                if name == "referencing":
                    expected["required_use"] = 'immediate Registry().with_resource(literal local ASCII urn, Resource.from_contents(inline flat literal object with exact draft2020-12 $schema) or Resource.opaque(inline flat literal object)); 1..16 registrations may chain; contents(literal known local urn) then known literal key/len/bool only; URIs <=256 ASCII bytes, rstrip # and last registration wins; <=64 unique Unicode-scalar string keys <=256 UTF-8 bytes, literal str/i128/bool/null values, aggregate key/string payload <=4096 bytes per resource; no dynamic input/storage, nesting, network, retrieval/crawl, other dialects/options/API'
                if name == "jsonpointer":
                    expected["required_use"] = 'resolve_pointer(one inline literal JSON tree, one literal Unicode-scalar pointer str <=4096 UTF-8 bytes / <=64 parts); depth <=8 from root 0, <=256 total value/container nodes, <=64 items/fields each, unique str keys <=256 UTF-8 bytes, aggregate key/string payload <=4096 bytes; scalar signed i128/finite f64/bool/null/str; empty path, ~0/~1, canonical ASCII array index, literal percent, reference errors with native exit; direct scalar result or container immediate known literal key/in-range index or unshadowed len/bool; no EndOfList, dynamic input, default, storage of containers, mutation, other options/API or traceback parity'
                if name == "bs4":
                    expected["required_use"] = "immediate BeautifulSoup(one literal HTML str <=4096 UTF-8 bytes, literal 'html.parser').find('title').get_text(); sole title fragment or html/head/title and optional simple-text body wrapper, fixed ASCII tag names case-insensitive, HTML ASCII whitespace, six fixed named references; preserves mixed Unicode text, normalizes whitespace-only title; no attributes/nested text markup, declarations/comments/PI, other refs, resource loading, dynamic input, stored soup or other API"
                if name == "xmltodict":
                    expected["required_use"] = 'parse(one positional literal XML str <=4096 UTF-8 bytes)[literal root][literal @attribute or #text] for attributed root; scalar str or None at attribute-free root; one element, ASCII names <=128 bytes, <=32 unique attrs; XML 1.0 chars, CR normalization, XML whitespace attributes, fixed five predefined entities only, default text stripping; no dynamic input, containers, nested elements, namespaces, DTD, declarations, PI/comments/CDATA, numeric/other entity refs, files, options/hooks or other API'
                if name == "jmespath":
                    expected["required_use"] = 'search(one literal ASCII field/index path, one literal JSON-like tree); bare [A-Za-z_][A-Za-z0-9_]* fields and dotted fields, bracket signed canonical decimal i32 indexes including negative/-0, <=256 path bytes/16 steps; literal scalar str/i128/bool/null or arrays/maps with unique str keys, root depth0 max depth8, <=256 total nodes, <=64 items per container, key <=256 UTF-8 bytes and aggregate keys/string values <=4096; scalar result or missing/null only; no selected containers, quoted fields, whitespace, projections/filters/slices/wildcards/functions, dynamic data/path, floats or other API'
                if name == "jsonschema":
                    expected["required_use"] = 'immediate Draft202012Validator(one literal schema dict).is_valid(one literal scalar/flat list/flat string-key dict); schema only optional type (one of seven JSON types) and required (unique literal str list <=64), instance finite f64/i128/bool/null/Unicode-scalar str or <=64 scalar fields/items, key <=256 UTF-8 bytes, aggregate key/string payload <=4096; no nested values, references, other keywords/options, dynamic instances, stored validator or arbitrary loading'
                if name == "cbor2":
                    expected["required_use"] = 'dumps(one positional str/bytes/int/bool/None expression, optional canonical literal bool); integer primitive [-2^64,2^64-1], text UTF-8/bytes payload <=4096, shortest definite encoding for default/canonical; loads(one positional literal bytes <=4105) one complete shortest-form primitive int/bool/null/str/bytes only, payload <=4096, strict UTF-8; no tags, floats, arrays/maps, nonminimal/trailing/indefinite input, dynamic loads or other API'
                if name == "json5":
                    expected["required_use"] = 'loads(one positional valid literal flat JSON5 object str <=4096 UTF-8 bytes); 0..64 unique decoded keys, bare ASCII identifier or single/double quoted key, str/signed i128/bool/null only; ASCII SP/TAB/CR/LF plus LS/PS, // and /* */ comments, optional trailing comma, JSON escapes and escaped quotes, BMP non-surrogate unicode escapes; no surrogate escapes, hex/floats/arrays/nesting/dynamic input/objects/options/files/other API; immediate known key or unshadowed len/bool'
                if name == "ujson":
                    expected["required_use"] = 'dumps(one inline literal dict; optional literal bool ensure_ascii/escape_forward_slashes), 0..64 unique Unicode-scalar literal str keys, literal str/signed i128/bool/None values, <=4096 total UTF-8 bytes of keys/string values; loads(one literal valid flat JSON object str <=4096 UTF-8 bytes), <=64 unique decoded keys, scalar values only; immediate known key subscript or direct len/bool; no stored mapping, duplicates, nested objects, arrays, floats, malformed JSON or other API'
                if name == "msgspec":
                    expected["required_use"] = 'msgspec.json.encode(one positional typed str <=4096 UTF-8 bytes, signed i128 int, bool, None or flat list[int] <=4096 elements) returns compact UTF-8 bytes; decode(one literal str/UTF-8 bytes <=4096 bytes; valid JSON null/bool/i128/Unicode scalar str/flat int-list, optional literal type=int/bool/str/list[int] exactly matching inferred type, unshadowed builtins); no floats, bytes encode, other options, dynamic decode, maps, nested values, surrogate code points, schemas or other API'
                if name == "json":
                    expected["required_use"] = "dumps(one positional None/bool/int/str/list[int], optional literal ensure_ascii=True/False)"
                if name == "stringprep":
                    expected["required_use"] = "in_table_a1(one positional str containing one Unicode scalar); Unicode 3.2.0"
                if name == "pprint":
                    expected["required_use"] = "pformat(one positional flat list[int], optional keyword width of type int; default 80)"
                if name == "difflib":
                    expected["required_result_method"] = {"SequenceMatcher": "ratio()"}
                    expected["required_use"] = "SequenceMatcher(None, positional str a, positional str b, autojunk=False).ratio()"
                if name == "unicodedata":
                    expected["required_use"] = "normalize(literal 'NFC', positional str); Unicode 15.0.0 scalar strings"
                if name == "textwrap":
                    expected["required_use"] = "dedent(one positional str); CPython 3.12 spaces/tabs and LF rules"
                if name == "typing":
                    expected["required_use"] = (
                        "cast(bare int/float/bool/str, value); preserves the actual value and its type"
                    )
                if name == "types":
                    expected["required_use"] = "SimpleNamespace() or explicit public int keyword fields; read-only"
                assert actual == expected, (name, actual)
            output = folder / "must-not-exist.rs"
            bad = run([sys.executable, converter, "--list-modules", source, "-o", output], folder)
            assert bad.returncode != 0 and not output.exists(), desc(bad)

        check("metadata enumerates actual partial modules and members", verify_manifest)
        posix_src = "import posixpath as PP\nfrom posixpath import join as J, basename as B\n"
        check("posixpath: dynamic strings, aliases, named args and absolute resets", positive, r"""
            import posixpath, math
            import posixpath as PP
            from posixpath import join, join as J, basename, basename as B
            root = "//home"
            leaf = "é" + "🦆"
            p = J(root, leaf, "..")
            print(p, bool(p), len(p), B(p))
            print(PP.join("a", "", "./", "..", "", "/b", "c//d", ""))
            print(posixpath.join(a=leaf), join("", "x"), J("foo", "/bar", ""), B(p=p))
            print(PP.basename("a////"), basename(""), PP.basename("a\\b/"), B("C:\\path"))
            print(J("x", B("a/b"), "\x00"), B(J(root, leaf)), math.sqrt(4.0))
            print(J(J("a","b"), B("c/d")) == "a/b/d")
        """)
        check("posixpath: string expressions in functions, loops and conditionals", positive, """
            import posixpath
            from posixpath import join, basename
            def make(a: str, b: str) -> str:
                return join(a, basename(b))
            s = "first/"
            for i in range(3):
                s = make(s, "d/" + s)
                print(s, bool(basename(s)), len(s))
            print(make("x", "z") if len(s) > 0 else "")
        """)
        for expression in (
            "J()", "J(2)", "J('a', b'b')", "J('x', None)", "J(a='x', p='y')",
            "J('x', a='y')", "J(p='x')", "J(*['a'])", "J(**{'a':'x'})",
            "J('1','2','3','4','5','6','7','8','9')", r"J('\ud800')",
            "B()", "B('a','b')", "B(1)", "B(b'a')", "B(p='a', q='b')",
            "B('a',p='b')", "B(x='a')", "B(*['a'])", "B(**{'p':'x'})",
            "PP.normpath('abc')", "PP.exists('a')", "PP.abspath('x')",
        ):
            check(f"posixpath: reject {expression}", rejection,
                  posix_src + f"print({expression})\n", line=3)
        for statement in (
            "from posixpath import *", "from posixpath import exists",
            "from posixpath import join as print", "import posixpath as __annotations__",
        ):
            check(f"posixpath: reject import {statement}", rejection, statement + "\n", line=1)
        # These fixture variables are deliberately synthetic: do not inherit real
        # environment variables when invoking a translated os query.
        if sys.platform.startswith("linux"):
            os_test_env = {"PATH": "", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                           "AOR_TEST_VALUE": "строка 😀", "AOR_TEST_EMPTY": "", "ключ": "значение"}
            check("os: cwd of the actual execution directory and alias imports", positive, """
                import os as O
                from os import getcwd as c
                print(O.getcwd(), c(), c() == O.getcwd(), len(c()) > 0)
            """, synthetic_env=os_test_env)
            check("os: getenv optional text, empty, missing, Unicode and literal None", positive, """
                import os as O
                from os import getenv as g
                a = g("AOR_TEST_VALUE")
                n = O.getenv("AOR_TEST_MISSING", None)
                print(a, n, n is None, None is not a, bool(n), bool(a))
                print(a == "строка 😀", n != a, a != None, n == None)
                print(a == "строка 😀" == g("AOR_TEST_VALUE"), a == "different" == n)
                print(g("AOR_TEST_EMPTY"), g("AOR_TEST_EMPTY", "fallback"), bool(g("AOR_TEST_EMPTY")))
                print(g("AOR_TEST_MISSING", "fallback"), g("ключ", ""), str(n), f"{a}:{n}")
                print(g("a=b", "fallback"), g("AOR_TEST_VALUE\\x00", "fallback"))
            """, synthetic_env=os_test_env)
            check("os: dynamic typed key/default evaluated in order", positive, """
                from os import getenv as g
                def key(s: str) -> str:
                    print("eval", s)
                    return s
                print(g(key("AOR_TEST_VALUE"), key("unused")))
                print(g(key("AOR_TEST_MISSING"), key("used")))
                print(g(key("AOR_TEST_EMPTY"), key("unused")))
                if g("AOR_TEST_EMPTY"):
                    print("not reached")
                if g("AOR_TEST_VALUE"):
                    print("truthy")
                x = g("AOR_TEST_VALUE", "fallback")
                print(x + "!", len(x))
            """, synthetic_env=os_test_env)
        for statement in (
            "O.getcwd(1)", "O.getcwd(x=1)", "g()", "g(1)", "g(True)", "g(b'X')",
            "g('X', 1)", "g('X', False)", "g('X', b'x')", "g('X', '', '')",
            "g(key='X')", "g('X', default='')", "g(*[])", "g(**{})",
            "O.environ", "O.getenvb(b'X')", "O.getcwdb()", "O.chdir('x')",
            "O.putenv('X','y')", "O.system('false')", "O.listdir('.')", "O.remove('x')",
            "g('X') + 'y'", "len(g('X'))", "g('X') < 'y'", "g('X') == 1",
            "g('X') is 'y'", "g('X')[0]", "from os import *", "from os import environ",
            "from os import getenv as print", "import os as __annotations__",
            "__annotations__=g('X')", "__builtins__=g('X')",
        ):
            check("os: atomic reject " + statement, rejection,
                  "import os as O\nfrom os import getenv as g\n" + statement + "\n", line=3)
        def os_runtime_inclusion():
            for source, used in (("print(7)", False), ("import os\nprint(7)", False),
                                 ("from os import getcwd as C\nprint(C())", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_os {" in out.stdout) == used
        check("os: runtime included only on actual use", os_runtime_inclusion)
        import gzip
        gz = gzip.compress(b"hello world" * 50 + bytes(range(256)), mtime=0)
        empty_gz = gzip.compress(b"", mtime=0)
        check("gzip: aliases, bytes expression and mixed codec chain", positive, f"""
            import gzip as G
            from gzip import decompress as D
            from binascii import hexlify, unhexlify
            def decode(wire: bytes) -> bytes:
                return D(wire)
            payload = {gz!r}
            print(len(decode(payload)), decode(payload)[-1])
            print(hexlify(G.decompress({empty_gz!r})))
            print(decode(unhexlify(hexlify(payload))) == G.decompress(payload))
            if False:
                print(D(b"bad"))
            """)
        bad_gz = gz[:-8] + bytes([gz[-8] ^ 1]) + gz[-7:]
        check("gzip: checked CRC failure", runtime_reject,
              f"from gzip import decompress as D\nprint(D({bad_gz!r}))\n",
              2, b"gzip CRC32 mismatch", python_error=b"BadGzipFile")
        for statement in (
            "D()", "D(b'a',b'b')", "D('text')", "D(1)", "D(data=b'a')",
            "D(*(b'a',))", "G.compress(b'a')", "G.open('x')",
            "from gzip import GzipFile", "from gzip import decompress as print", "f=D",
        ):
            check("gzip: atomic reject " + statement, rejection,
                  "import gzip as G\nfrom gzip import decompress as D\n" + statement + "\n", line=3)
        def gzip_runtime_inclusion():
            for source, used in (("print(7)", False), ("import gzip\nprint(7)", False),
                                 ("from gzip import decompress as D\nprint(D(b'x'))", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_gzip {" in out.stdout) == used
        check("gzip: runtime included only on actual use", gzip_runtime_inclusion)
        import zlib
        zwire = zlib.compress(b"hello world" * 50 + bytes(range(256)))
        check("zlib: aliases, roundtrip and mixed codec chain", positive, f"""
            import zlib as Z
            from zlib import compress as C, decompress as D
            from binascii import hexlify, unhexlify
            from gzip import decompress as G
            def decode(wire: bytes) -> bytes:
                return D(wire)
            payload = {zwire!r}
            raw = decode(payload)
            print(len(raw), raw[-1], Z.decompress(C(raw)) == raw)
            print(hexlify(D(C(b''))), D(unhexlify(hexlify(Z.compress(raw)))) == raw)
            print(D(C(G({gz!r}))) == G({gz!r}))
            if False:
                print(D(b"bad"))
            """)
        bad_z = zwire[:-1] + bytes([zwire[-1] ^ 1])
        check("zlib: checked Adler32 failure", runtime_reject,
              f"from zlib import decompress as D\nprint(D({bad_z!r}))\n",
              2, b"zlib Adler32 mismatch", python_error=b"zlib.error")
        for statement in (
            "D()", "D(b'a',15)", "D('text')", "D(data=b'a')",
            "D(*(b'a',))", "C(1)", "C(b'a',1)", "C(data=b'a')",
            "C(b'a',level=1)", "Z.compressobj()", "from zlib import crc32",
            "from zlib import compress as print", "f=C",
        ):
            check("zlib: atomic reject " + statement, rejection,
                  "import zlib as Z\nfrom zlib import compress as C, decompress as D\n" + statement + "\n", line=3)
        def zlib_runtime_inclusion():
            for source, used in (("print(7)", False), ("import zlib\nprint(7)", False),
                                 ("from zlib import compress as C\nprint(C(b'x'))", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_zlib {" in out.stdout) == used
                assert (b"inflate_zlib(" in out.stdout) == used
        check("zlib: runtime included only on actual use", zlib_runtime_inclusion)
        import bz2
        bwire = bz2.compress(b"hello world" * 50 + bytes(range(256)), compresslevel=1)
        empty_b = bz2.compress(b"")
        check("bz2: aliases, bytes expressions and mixed codec chain", positive, f"""
            import bz2 as B
            from bz2 import decompress as D
            from zlib import compress as C, decompress as Z
            from binascii import hexlify, unhexlify
            def decode(wire: bytes) -> bytes:
                return D(wire)
            payload = {bwire!r}
            raw = decode(payload)
            print(len(raw), raw[-1], D(unhexlify(hexlify(payload))) == raw)
            print(hexlify(B.decompress({empty_b!r})))
            print(Z(C(D(payload))) == raw)
            if False:
                print(D(b"bad"))
            """)
        bad_b = bwire[:10] + bytes([bwire[10] ^ 1]) + bwire[11:]
        check("bz2: checked block CRC failure", runtime_reject,
              f"from bz2 import decompress as D\nprint(D({bad_b!r}))\n",
              2, b"bzip2 block CRC mismatch", python_error=b"OSError")
        for statement in (
            "D()", "D(b'a', b'b')", "D('text')", "D(1)", "D(data=b'a')",
            "D(*(b'a',))", "B.compress(b'a')", "B.open('x')",
            "from bz2 import BZ2File", "from bz2 import decompress as print", "f=D",
        ):
            check("bz2: atomic reject " + statement, rejection,
                  "import bz2 as B\nfrom bz2 import decompress as D\n" + statement + "\n", line=3)
        def bz2_runtime_inclusion():
            for source, used in (("print(7)", False), ("import bz2\nprint(7)", False),
                                 ("from bz2 import decompress as D\nprint(D(b'x'))", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_bz2 {" in out.stdout) == used
        check("bz2: runtime included only on actual use", bz2_runtime_inclusion)
        import lzma
        xwire = lzma.compress(b"hello world" * 50 + bytes(range(256)), preset=1)
        empty_x = lzma.compress(b"")
        check("lzma: aliases, bytes expressions and mixed codec chain", positive, f"""
            import lzma as B
            from lzma import decompress as D
            from zlib import compress as C, decompress as Z
            from binascii import hexlify, unhexlify
            def decode(wire: bytes) -> bytes:
                return D(wire)
            payload = {xwire!r}
            raw = decode(payload)
            print(len(raw), raw[-1], D(unhexlify(hexlify(payload))) == raw)
            print(hexlify(B.decompress({empty_x!r})))
            print(Z(C(D(payload))) == raw)
            if False:
                print(D(b"bad"))
            """)
        bad_x = xwire[:8] + bytes([xwire[8] ^ 1]) + xwire[9:]
        check("lzma: checked stream header CRC failure", runtime_reject,
              f"from lzma import decompress as D\nprint(D({bad_x!r}))\n",
              2, b"XZ CRC32 mismatch", python_error=b"LZMAError")
        for statement in (
            "D()", "D(b'a', b'b')", "D('text')", "D(1)", "D(data=b'a')", "D(b'a', format=0)", "D(b'a', memlimit=1)",
            "D(*(b'a',))", "B.compress(b'a')", "B.open('x')",
            "from lzma import LZMAFile", "from lzma import decompress as print", "f=D",
        ):
            check("lzma: atomic reject " + statement, rejection,
                  "import lzma as B\nfrom lzma import decompress as D\n" + statement + "\n", line=3)
        def lzma_runtime_inclusion():
            for source, used in (("print(7)", False), ("import lzma\nprint(7)", False),
                                 ("from lzma import decompress as D\nprint(D(b'x'))", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_lzma {" in out.stdout) == used
        check("lzma: runtime included only on actual use", lzma_runtime_inclusion)
        import io
        import zipfile
        zbuffer = io.BytesIO()
        with zipfile.ZipFile(zbuffer, "w") as archive:
            archive.writestr("a.txt", b"stored")
            archive.writestr("folder/b's.txt", b"hello world" * 50,
                             compress_type=zipfile.ZIP_DEFLATED)
        zwire = zbuffer.getvalue()
        check("zipfile: aliases, archive binding and ordered name list", positive, f"""
            import io as I
            import zipfile as Z
            from io import BytesIO as B
            from zipfile import ZipFile as F
            from binascii import hexlify, unhexlify
            def decode(wire: bytes, name: str) -> bytes:
                return F(B(wire)).read(name)
            wire = {zwire!r}
            a = Z.ZipFile(I.BytesIO(unhexlify(hexlify(wire))))
            b = a
            names = b.namelist()
            print(names, len(names), bool(names), names[-1], names == a.namelist())
            print(decode(wire, "a.txt"))
            for name in names:
                print(name, len(b.read(name)))
            for name in F(B(wire)).namelist():
                print(name)
            buf = B(b"ok")
            print(buf.read(), b.read("a.txt"))
            if False:
                print(F(B(b"bad")).namelist())
            """)
        bad_zip = bytearray(zwire)
        bad_zip[30 + len("a.txt")] ^= 1
        check("zipfile: checked payload CRC failure", runtime_reject,
              f"from io import BytesIO as B\nfrom zipfile import ZipFile as F\nprint(F(B({bytes(bad_zip)!r})).read('a.txt'))\n",
              3, b"ZIP CRC32 mismatch", python_error=b"BadZipFile")
        check("zipfile: missing key", runtime_reject,
              f"from io import BytesIO as B\nfrom zipfile import ZipFile as F\nprint(F(B({zwire!r})).read('absent'))\n",
              3, b"KeyError", python_error=b"KeyError")
        for statement in (
            "F()", "F('x')", "F(b'x')", "F(B())", "F(B(b'x'), 'w')",
            "F(B(b'x'), mode='r')", "buf=B(b'x'); F(buf)", "F(B(b'x')).close()",
            "F(B(b'x')).read()", "F(B(b'x')).read(1)", "F(B(b'x')).read('a', None)",
            "F(B(b'x')).namelist(1)", "F(B(b'x')).extractall()", "from zipfile import ZipInfo",
            "from zipfile import ZipFile as print", "f=F", "print(F(B(b'x')))",
            "a=F(B(b'x')); print(a==a)", "a=F(B(b'x')); a.namelist()[0]='a'",
        ):
            check("zipfile: atomic reject " + statement, rejection,
                  "import zipfile as Z\nfrom zipfile import ZipFile as F\nfrom io import BytesIO as B\n" + statement + "\n", line=4)
        def zipfile_runtime_inclusion():
            for source, used in (("print(7)", False), ("import zipfile\nprint(7)", False),
                                 ("from io import BytesIO as B\nfrom zipfile import ZipFile as F\nprint(F(B(b'x')).namelist())", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_zipfile {" in out.stdout) == used
                assert (b"inflate_zip(" in out.stdout) == used
        check("zipfile: runtime included only on actual use", zipfile_runtime_inclusion)
        def matplotlib_svg_smoke():
            folder,path = case("""
                from matplotlib import pyplot as P
                from matplotlib.pyplot import savefig as Save
                xs = [0, 2, 4]
                P.plot(xs, (1, 5.0, 2))
                print(7)
                Save('out.svg')
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode==0, desc(translated)
            assert not (folder/"out.svg").exists()
            built=run([rustc,"--edition=2021",rust,"-o",binary], folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            isolate=folder/"isolated";isolate.mkdir()
            actual=run([binary],isolate,run_env=native_env)
            elapsed["native"] += 1
            assert actual.returncode==0 and actual.stdout==b"7\n" and not actual.stderr, desc(actual)
            out=isolate/"out.svg";data=out.read_bytes()
            assert b'viewBox="0 0 460.8 345.6"' in data
            assert b'd="M 73.832727 295.488000 L 236.160000 53.568000 L 398.487273 235.008000"' in data
            second=run([binary],isolate,run_env=native_env)
            assert second.returncode!=0 and b"requires a new exclusive out.svg" in second.stderr
            assert out.read_bytes()==data
        check("matplotlib: actual native SVG geometry and exclusive output", matplotlib_svg_smoke)
        mpl_prefix = "import matplotlib.pyplot as P\n"
        for statement in (
            "P.plot([1,2], [2,1])", "P.savefig('out.svg')", "P.savefig('out.svg'); P.plot([1,2],[2,1])",
            "P.plot([1,2],[2,1]); P.savefig('bad.svg')", "P.plot([1,2],[2,1]); P.savefig('../out.svg')",
            "P.plot([1,2],[2,1], 'r'); P.savefig('out.svg')", "P.plot([True,2],[2,1]); P.savefig('out.svg')",
            "P.plot([1],[2,1]); P.savefig('out.svg')", "P.plot([1,2],[2,1],linewidth=3); P.savefig('out.svg')",
            "P.plot([1,2],[2,1]); P.savefig('out.svg'); P.savefig('out.svg')", "P.show()", "import matplotlib",
            "from matplotlib import colors", "from matplotlib.pyplot import close", "from matplotlib.pyplot import *",
            "P=1", "line=P.plot([1,2],[2,1])", "P.plot([1,2],[2,1]); P.savefig('out.svg', dpi=72)",
        ):
            check("matplotlib: atomic reject "+statement,rejection,mpl_prefix+statement+"\n",line=2)
        check("matplotlib: invalid lengths rejected at runtime",runtime_reject,
              mpl_prefix+"P.plot([1,2],[1,2,3]); P.savefig('out.svg')\n",2,token=b"same number of points")
        def matplotlib_runtime_inclusion():
            for source, used in (("print(7)", False), ("import matplotlib.pyplot as P\nprint(7)", False),
                                 ("import matplotlib.pyplot as P\nP.plot([1,2],[1,2]); P.savefig('out.svg')", True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_matplotlib {" in out.stdout)==used
        check("matplotlib: runtime included only on actual use",matplotlib_runtime_inclusion)
        def attrs_native_smoke():
            folder,path = case("""
                import attrs as a
                from attrs import define as D, field as F
                @a.define
                class Point:
                    y: int = F()
                    x: int
                @D()
                class Other:
                    y: int
                    x: int = a.field()
                p = Point(-9, 3)
                q = p
                print(p, str(q), p.x, bool(q), p == Point(-9, 3), p != Other(-9, 3))
                print(Other(7, 5), p == q, f"p={p}")
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary], folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"] += 1
            # Verified separately against attrs 26.1.0 by attrs_conformance.py;
            # the standard smoke suite does not require any installed wheels.
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"Point(y=-9, x=3) Point(y=-9, x=3) 3 True True True\nOther(y=7, x=5) True p=Point(y=-9, x=3)\n", desc(actual)
        check("attrs: native record construction, representation and equality", attrs_native_smoke)
        def cattrs_native_smoke():
            folder,path = case("""
                import attrs as a
                import cattrs as C
                from cattrs import unstructure as U
                @a.define
                class First:
                    y: int = a.field()
                    x: int
                @a.define()
                class Reverse:
                    x: int
                    y: int = a.field()
                m = C.unstructure(First(-9, 3))
                n = U(Reverse(3, -9))
                print(m, n, m==n, m!=n, len(m), bool(n), m['x'], n['y'])
                k = m
                m = n
                print(k, m, k==m, m['x'], str(n), f"n={n}")
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary], folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"] += 1
            # Actual cattrs 26.2.1 oracle is exercised in cattrs_conformance.py.
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"{'y': -9, 'x': 3} {'x': 3, 'y': -9} True False 2 True 3 -9\n{'y': -9, 'x': 3} {'x': 3, 'y': -9} True 3 {'x': 3, 'y': -9} n={'x': 3, 'y': -9}\n", desc(actual)
        check("cattrs: literal projection, order, alias and mapping equality", cattrs_native_smoke)
        def pydantic_native_smoke():
            folder,path = case("""
                import pydantic as p
                from pydantic import BaseModel as B
                class First(p.BaseModel):
                    x: int
                    name: str
                class Reverse(B):
                    name: str
                    x: int
                def visit(n: int) -> int:
                    print(n)
                    return n
                m = First(name="hello", x=visit(3))
                d = m.model_dump()
                e = Reverse(x=3, name="hello").model_dump()
                print(d, e, d==e, d!=e, len(d), bool(m), m.x, d['name'])
                old = d
                d = e
                print(old, d, d['x'], f"v={d}")
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary], folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"] += 1
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"3\n{'x': 3, 'name': 'hello'} {'name': 'hello', 'x': 3} True False 2 True 3 hello\n{'x': 3, 'name': 'hello'} {'name': 'hello', 'x': 3} 3 v={'name': 'hello', 'x': 3}\n", desc(actual)
        check("pydantic: typed model and ordered snapshot", pydantic_native_smoke)
        def annotated_native_smoke():
            folder,path = case("""
                import annotated_types as A
                from annotated_types import Gt as G, MinLen as M
                def visit(n: int) -> int:
                    print(n)
                    return n
                g = G(gt=visit(-4))
                m = M(min_length=visit(-4))
                print(g, m, g.gt, m.min_length, str(g), bool(m), g==m, g!=m)
                old = g
                g = A.Gt(0)
                print(old, g, bool(g), (old and g).gt, f"m={m}", m==A.MinLen(-4))
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"] += 1
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"-4\n-4\nGt(gt=-4) MinLen(min_length=-4) -4 -4 Gt(gt=-4) True False True\nGt(gt=-4) Gt(gt=0) True 0 m=MinLen(min_length=-4) True\n", desc(actual)
        check("annotated_types: two native immutable metadata records", annotated_native_smoke)
        def typingext_native_smoke():
            folder,path = case("""
                import typing_extensions as T
                from typing_extensions import get_origin as O, get_args as A
                o = O(tp=list[int])
                a = T.get_args(list[int])
                print(o, a, a[0], a[-1], len(a), bool(a), bool(o))
                print(o is list, o is not int, a[0]==int, a==(int,), a!=A(list[int]), str(o), f"a={a}")
                x=a[0]
                x=o
                print(x,list,int)
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"<class 'list'> (<class 'int'>,) <class 'int'> <class 'int'> 1 True True\nTrue True True True False <class 'list'> a=(<class 'int'>,)\n<class 'list'> <class 'list'> <class 'int'>\n", desc(actual)
        check("typing_extensions: native list/int descriptors and tuple projection",typingext_native_smoke)
        te_prefix = "from typing_extensions import get_origin as O, get_args as A\n"
        for statement in ("O()", "O(list[str])", "A(int)", "A(list)", "A(list[list[int]])",
                          "O(list[int],list[int])", "O(x=list[int])", "A(*[list[int]])",
                          "A(list[int])[True]", "A(list[int])[:]", "len(O(list[int]))",
                          "A(list[int]) is A(list[int])", "O(list[int]) < int",
                          "O(list[int]).__name__", "a=A(list[int]);a[0]=int",
                          "from typing_extensions import Annotated",
                          "from typing_extensions import get_origin as print",
                          "__annotations__=A(list[int])","list=7; O(list[int])",
                          "O(list[int]); list=7", "__builtins__=7; A(list[int])"):
            check("typing_extensions: atomic reject "+statement,rejection,te_prefix+statement+"\n",line=2)
        def typingext_runtime_inclusion():
            for source,used in (("print(7)",False),("import typing_extensions\nprint(7)",False),
                                (te_prefix+"print(O(list[int]),A(list[int]))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_typingext {" in out.stdout)==used
        check("typing_extensions: runtime included only on actual use",typingext_runtime_inclusion)
        def packaging_native_smoke():
            folder,path = case("""
                import packaging.version
                from packaging.version import Version as V
                from packaging import version as P
                a = V(" V2!01.00_RC-2+LOCAL_001 ")
                print(a,a.public,a.base_version,a.epoch,a.major,a.minor,a.micro)
                print(a.is_prerelease,a.is_postrelease,a.is_devrelease,bool(a))
                print(P.Version(version="1.dev1") < V("1a1") < V("1") < V("1.post1"))
                print(packaging.version.Version("1.0.0") == V("1"), V("1+2") > V("1+a"))
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"2!1.0rc2+local.1 2!1.0rc2 2!1.0 2 1 0 0\nTrue False False True\nTrue\nTrue True\n", desc(actual)
        check("packaging: native PEP440 normalization and ordering",packaging_native_smoke)
        pv_prefix = "from packaging.version import Version as V\n"
        for statement in ('V()', 'V(1)', 'V(True)', 'V("1","2")','V(x="1")','V(*["1"])',
                          'V("1", version="2")','V("1").release','V("1").local','V("1").pre',
                          'V("1")[0]','len(V("1"))','V("1") is V("1")','V("1") == "1"',
                          'a=V("1");a.epoch=1','hash(V("1"))','repr(V("1"))',
                          'from packaging.version import parse','from packaging.version import Version as print',
                          '__annotations__=V("1")'):
            check("packaging: atomic reject "+statement,rejection,pv_prefix+statement+"\n",line=2)
        def packaging_runtime_inclusion():
            for source,used in (("print(7)",False),("import packaging.version\nprint(7)",False),
                                (pv_prefix+'print(V("1.0"))',True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_packaging {" in out.stdout)==used
        check("packaging: runtime included only on actual use",packaging_runtime_inclusion)
        def platformdirs_native_smoke():
            folder,path = case("""
                import platformdirs as P
                from platformdirs import user_cache_dir as U
                def name(s: str) -> str:
                    print("name",s)
                    return s
                print(P.user_cache_dir(name("Кэш")))
                b=U(appname="Project")
                print(b)
            """)
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            if sys.platform != "linux":
                got=run([binary],folder,run_env=native_env)
                assert got.returncode and b"unsupported Rust target OS" in got.stderr,desc(got)
                return
            isolated=native_env|{"HOME":"/synthetic/home///"}
            isolated.pop("XDG_CACHE_HOME",None)
            for xdg,base in ((None,"/synthetic/home/.cache"),("","/synthetic/home/.cache"),("//cache///","//cache//")):
                current=isolated.copy()
                if xdg is not None:current["XDG_CACHE_HOME"]=xdg
                actual=run([binary],folder,run_env=current)
                elapsed["native"]+=1
                assert actual.returncode==0 and not actual.stderr,desc(actual)
                assert actual.stdout==f"name Кэш\n{base}/Кэш\n{base}/Project\n".encode(),desc(actual)
        check("platformdirs: explicit Linux XDG lexical cache path",platformdirs_native_smoke)
        pd_prefix="from platformdirs import user_cache_dir as U\n"
        for statement in ('U()', 'U(None)', 'U(1)', 'U(True)', 'U("a","b")', 'U(name="a")',
                          'U(*["a"])', 'U(**{"appname":"a"})', 'U("a",appname="b")',
                          'U("a",ensure_exists=True)', 'U("a",version="1")',
                          'from platformdirs import user_data_dir', 'from platformdirs import user_cache_dir as print',
                          'from platformdirs import *'):
            check("platformdirs: atomic reject "+statement,rejection,pd_prefix+statement+"\n",line=2)
        def platformdirs_runtime_inclusion():
            for source,used in (("print(7)",False),("import platformdirs\nprint(7)",False),
                                (pd_prefix+'print(U("a"))',True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_platformdirs {" in out.stdout)==used
        check("platformdirs: runtime included only on actual use",platformdirs_runtime_inclusion)
        rd_prefix="from datetime import date as D\nfrom dateutil.relativedelta import relativedelta as R\n"
        def dateutil_native_smoke():
            folder,path=case(rd_prefix+"""
import dateutil.relativedelta
import dateutil.relativedelta as M
from dateutil import relativedelta as RM
print((D.fromisoformat("1900-01-31")+R(months=1)).isoformat())
print((D.fromisoformat("2000-01-31")+M.relativedelta(months=1)).isoformat())
print((D.fromisoformat("2024-12-31")+RM.relativedelta(months=1)).isoformat())
print((D.fromisoformat("9999-11-30")+dateutil.relativedelta.relativedelta(months=1)).isoformat())
print(D.fromisoformat("2024-02-29").isoformat())
print(False and bool((D.fromisoformat("0000-01-01")+R(months=1)).isoformat()))
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0, desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0, desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr, desc(actual)
            assert actual.stdout==b"1900-02-28\n2000-02-29\n2025-01-31\n9999-12-30\n2024-02-29\nFalse\n", desc(actual)
        check("dateutil: Gregorian clamp, rollover and alias forms",dateutil_native_smoke)
        for statement in ('R(months=1)', '(D.fromisoformat("20240101")+R(months=1)).isoformat()',
                          '(D.fromisoformat("2024-01-31")+R(months=True)).isoformat()',
                          '(D.fromisoformat("2024-01-31")+R(months=2)).isoformat()',
                          '(D.fromisoformat("2024-01-31")+R(months=1,days=1)).isoformat()',
                          '(D.fromisoformat("2024-01-31")-R(months=1)).isoformat()',
                          '(R(months=1)+D.fromisoformat("2024-01-31")).isoformat()',
                          '(D.fromisoformat("2024-01-31")+R(months=1)).isoformat(1)',
                          '(D.fromisoformat("2024-01-31")+R(months=1)).year',
                          'from dateutil import parser', 'from dateutil.relativedelta import *',
                          'import dateutil.relativedelta as print'):
            check("dateutil: atomic reject "+statement,rejection,rd_prefix+statement+"\n",line=3)
        for value,token in (("9999-12-31",b"ValueError: year 10000 is out of range"),
                            ("1900-02-29",b"ValueError: day is out of range for month")):
            check("dateutil: runtime reject "+value,runtime_reject,
                  rd_prefix+f'print((D.fromisoformat({value!r})+R(months=1)).isoformat())\n',3,token)
        def dateutil_runtime_inclusion():
            for source,used in (("print(7)",False),("import dateutil.relativedelta\nprint(7)",False),
                                (rd_prefix+'print(D.fromisoformat("2024-02-29").isoformat())',False),
                                (rd_prefix+'print((D.fromisoformat("2024-01-31")+R(months=1)).isoformat())',True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_dateutil {" in out.stdout)==used
        check("dateutil: runtime included only on actual use",dateutil_runtime_inclusion)
        boltons_prefix='import boltons.iterutils\nimport boltons.iterutils as B\nfrom boltons import iterutils as U\nfrom boltons.iterutils import chunked as C\nfrom heapq import heappush, heappop\n'
        def boltons_native_smoke():
            folder,path=case(boltons_prefix+'''def seen(i: int) -> int:
    print(i)
    return i
old=[7]
for g in C([seen(1),seen(2),seen(3)],seen(2)):
    alias=g
    heappush(alias,-1)
    print(old,g,alias)
    old=g
for g in U.chunked([],1):
    print(999)
for g in B.chunked((8,9),4096):
    print(g)
src=[2,3,4,5,6]
other=src
for g in boltons.iterutils.chunked(src,heappop(other)):
    heappush(src,-1)
    print(g)
print(len(src),src==other)
for g in C([1,2,3],2):
    print(g)
    break
print(g)
if False:
    for g in C([1],0):
        print(g)
''')
            rust=folder/'test.rs';binary=folder/'test';t=run([sys.executable,converter,path,'-o',rust],folder);assert t.returncode==0,desc(t)
            b=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert b.returncode==0,desc(b);path.unlink();elapsed['native']+=1
            got=run([binary],folder,run_env=native_env)
            expected=b'1\n2\n3\n2\n[7] [-1, 2, 1] [-1, 2, 1]\n[-1, 2, 1] [-1, 3] [-1, 3]\n[8, 9]\n[3, 5]\n[4, 6]\n6 True\n[1, 2]\n[1, 2]\n'
            assert got.returncode==0 and got.stdout==expected and not got.stderr,desc(got)
        check('boltons: fresh eager groups, remainder, named source snapshot, aliases and order',boltons_native_smoke)
        for statement in ('C([1],1)','g=C([1],1)','for g in C([1]):\n    print(g)',
                          'for g in C([1],1,2):\n    print(g)','for g in C([1],size=1):\n    print(g)',
                          'for g in C([True],1):\n    print(g)','for g in C([1],True):\n    print(g)',
                          'for g in C([1],1.0):\n    print(g)','for g in C([1],1,fill=0):\n    print(g)',
                          'for g in C([1],1,count=2):\n    print(g)','for g in C((1,*[2]),1):\n    print(g)',
                          'for g in C("abc",1):\n    print(g)','for g in C(range(3),1):\n    print(g)',
                          'for g in C(b"abc",1):\n    print(g)','for g in C(open("MUST_NOT_EXIST","w"),1):\n    print(g)',
                          'from boltons.iterutils import chunked_iter','from boltons.iterutils import *',
                          'from boltons.iterutils import chunked as print','from boltons import other','import boltons',
                          'import boltons.iterutils as __annotations__','C=1'):
            check('boltons: atomic reject '+statement,rejection,boltons_prefix+statement+'\n',line=6,marker='MUST_NOT_EXIST')
        check('boltons: display cap rejects',rejection,boltons_prefix+'for g in C(['+','.join(['1']*4097)+'],1):\n    print(g)\n',line=6)
        check('boltons: zero size even empty',runtime_reject,boltons_prefix+'for g in C([],0):\n    print(g)\n',6,b'ValueError: expected a positive integer chunk size')
        check('boltons: negative size',runtime_reject,boltons_prefix+'for g in C([1],-1):\n    print(g)\n',6,b'ValueError: expected a positive integer chunk size')
        check('boltons: size subset limit',runtime_reject,boltons_prefix+'for g in C([1],4097):\n    print(g)\n',6,b'size exceeds subset limit 4096')
        check('boltons: named source runtime cap',runtime_reject,boltons_prefix+'a=[]\nfor i in range(4097):\n    heappush(a,i)\nfor g in C(a,1):\n    print(g)\n',9,b'source exceeds subset limit 4096')
        def boltons_runtime_inclusion():
            for source,used in (('print(1)',False),(boltons_prefix+'print(1)',False),(boltons_prefix+'for g in C([1],1):\n    print(g)',True)):
                folder,path=case(source);out=run([sys.executable,converter,path],folder);assert out.returncode==0,desc(out);assert (b'mod py_boltons {' in out.stdout)==used
        check('boltons: runtime included only on actual use',boltons_runtime_inclusion)
        chunk_prefix="from more_itertools import chunked as C\n"
        check("more_itertools: chunked aliases, final group, empty zero and evaluation order", positive, chunk_prefix+"""
import more_itertools as M
from heapq import heappush

def value(i: int) -> int:
    print(i)
    return i
n=2
old=[7]
for group in C((value(1),value(2),value(3)),value(n)):
    print(group)
    alias=group
    heappush(alias,-1)
    print(group,old)
    old=group
for group in M.chunked([value(8)],value(0)):
    print(999)
for group in C([],1):
    print(999)
for group in M.chunked([1,2,3,4],n):
    print(group)
    break
print(group)
""")
        for statement in ('C([1],1)', 'g=C([1],1)', 'for g in C([1]):\n    print(g)',
                          'for g in C([1],1,False):\n    print(g)',
                          'for g in C([True],1):\n    print(g)',
                          'for g in C([1],True):\n    print(g)',
                          'for g in C([1],1,strict=False):\n    print(g)',
                          'items=[1]; \nfor g in C(items,1):\n    print(g)',
                          'for g in C((1,*[2]),1):\n    print(g)',
                          'from more_itertools import first', 'from more_itertools import *',
                          'from more_itertools import chunked as print'):
            check("more_itertools: atomic reject "+statement,rejection,chunk_prefix+statement+"\n",line=3 if statement.startswith("items=") else 2)
        check("more_itertools: negative size",runtime_reject,chunk_prefix+"for g in C([1],-1):\n    print(g)\n",2,b"ValueError: n must be at least 0",python_error=b"ValueError: n must be at least 0")
        check("more_itertools: size subset limit",runtime_reject,chunk_prefix+"for g in C([1],4097):\n    print(g)\n",2,b"size exceeds subset limit 4096")
        def chunk_runtime_inclusion():
            for source,used in (("print(7)",False),("import more_itertools\nprint(7)",False),
                                (chunk_prefix+'for c in C([1],1):\n    print(c)',True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_more_itertools {" in out.stdout)==used
        check("more_itertools: runtime included only on actual use",chunk_runtime_inclusion)
        part_prefix="from toolz import partition_all as P\n"
        def toolz_native_smoke():
            folder,path=case(part_prefix+"""
import toolz as T
def value(i: int) -> int:
    print(i)
    return i
for group in P(value(2), (value(1),value(3),value(4))):
    print(group,len(group),group[-1],bool(group),str(group),f"{group}")
    alias=group
    print(alias==group,alias!=group)
    for x in group:
        print(x)
for group in T.partition_all(value(0),[value(8)]):
    print(999)
for group in P(-1,[1]):
    print(999)
print(group)
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            assert actual.stdout==b"2\n1\n3\n4\n(1, 3) 2 3 True (1, 3) (1, 3)\nTrue False\n1\n3\n(4,) 1 4 True (4,) (4,)\nTrue False\n4\n0\n8\n(4,)\n",desc(actual)
        check("toolz: partition_all immutable tuples, aliases, evaluation order and signed size",toolz_native_smoke)
        for statement in ('P(1,[1])', 'g=P(1,[1])', 'for g in P(1):\n    print(g)',
                          'for g in P(1,[1],False):\n    print(g)',
                          'for g in P(1,[True]):\n    print(g)',
                          'for g in P(True,[1]):\n    print(g)',
                          'for g in P(1,seq=[1]):\n    print(g)',
                          'items=[1]; \nfor g in P(1,items):\n    print(g)',
                          'for g in P(1,(1,*[2])):\n    print(g)',
                          'for g in P(1,[1]):\n    g[0]=2',
                          'from toolz import partition', 'from toolz import *',
                          'from toolz import partition_all as print'):
            check("toolz: atomic reject "+statement,rejection,part_prefix+statement+"\n",line=3 if statement.startswith("items=") or "g[0]=2" in statement else 2)
        check("toolz: size subset limit",runtime_reject,part_prefix+"for g in P(4097,[1]):\n    print(g)\n",2,b"size exceeds subset limit 4096")
        check("toolz: tuple index error",runtime_reject,part_prefix+"for g in P(1,[1]):\n    print(g[-2])\n",3,b"IndexError: tuple index out of range")
        def toolz_runtime_inclusion():
            for source,used in (("print(7)",False),("import toolz\nprint(7)",False),
                                (part_prefix+'for c in P(1,[1]):\n    print(c)',True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_toolz {" in out.stdout)==used
        check("toolz: runtime included only on actual use",toolz_runtime_inclusion)
        cache_prefix="from cachetools import LRUCache as C\n"
        def cache_native_smoke():
            folder,path=case(cache_prefix+"""
import cachetools as M
from threading import Event
def value(n: int) -> int:
    print("value",n)
    return n
def key(s: str) -> str:
    print("key",s)
    return s
c=C(maxsize=2)
print(c.maxsize,c.currsize,len(c),bool(c))
c[key("a")]=value(1)
c[key("b")]=value(2)
b=c
print("a" in b, "x" not in b)
print(b["a"])
c["c"]=3
print("b" in c,b["c"],len(c))
b["a"]=7
c["d"]=8
print("c" in c,c["a"],c["d"],c.currsize)
del b["a"]
print(len(c),bool(b))
b.clear()
print(len(c),bool(c))
c=M.LRUCache(0)
print(c.maxsize,c.currsize,len(c),bool(c),"" in c)
e=Event()
e.clear()
print(e.is_set())
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            assert actual.stdout==b"2 0 0 False\nvalue 1\nkey a\nvalue 2\nkey b\nTrue True\n1\nFalse 3 2\nFalse 7 8 2\n1 True\n0 False\n0 0 0 False False\nFalse\n",desc(actual)
        check("cachetools: LRU aliases, membership, update, eviction and evaluation order",cache_native_smoke)
        for statement in ('C()', 'C(1,2)', 'C(1,getsizeof=None)', 'C(True)', 'C(1.0)',
                          'c=C(1);c[1]=7', 'c=C(1);c["a"]=True', 'c=C(1);c["a"]="a"',
                          'c=C(1);print(c==c)', 'c=C(1);print(c.get("x"))',
                          'c=C(1);print(c)', 'c=C(1);c["a"]+=1', 'c=C(1);c["a"]=c["b"]=1',
                          'from cachetools import *', 'from cachetools import LRUCache as print'):
            check("cachetools: atomic reject "+statement,rejection,cache_prefix+statement+"\n",line=2)
        check("cachetools: size subset limit",runtime_reject,cache_prefix+"c=C(-1)\n",2,b"maxsize outside subset range 0..4096")
        check("cachetools: zero insertion",runtime_reject,cache_prefix+'c=C(0)\nc["a"]=1\n',3,b"ValueError: value too large")
        check("cachetools: missing read",runtime_reject,cache_prefix+'c=C(1)\nprint(c["a"])\n',3,b"KeyError: missing LRUCache key")
        def cache_runtime_inclusion():
            for source,used in (("print(7)",False),("import cachetools\nprint(7)",False),
                                (cache_prefix+'c=C(1)\nprint(len(c))',True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_cachetools {" in out.stdout)==used
        check("cachetools: runtime included only on actual use",cache_runtime_inclusion)
        pvector_prefix="from pyrsistent import pvector as P\n"
        def pvector_native_smoke():
            folder,path=case(pvector_prefix+"""
import pyrsistent as M
def val(n: int) -> int:
    print("value",n)
    return n
x=P([val(1),val(2)])
y=x
z=x.append(val(3)).append(4)
print(x,y,z,len(z),z[-1],str(z))
x=z.append(5)
print(x,y,z)
print(M.pvector(),bool(M.pvector()),bool(P((1,))))
print(False and bool(P([1//0])))
""")
            rust=folder/'test.rs';binary=folder/'test';t=run([sys.executable,converter,path,'-o',rust],folder);assert t.returncode==0,desc(t)
            assert b'mod py_pyrsistent' in rust.read_bytes()
            b=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert b.returncode==0,desc(b);path.unlink();elapsed['native']+=1
            got=run([binary],folder,run_env=native_env)
            expected=b"value 1\nvalue 2\nvalue 3\npvector([1, 2]) pvector([1, 2]) pvector([1, 2, 3, 4]) 4 4 pvector([1, 2, 3, 4])\npvector([1, 2, 3, 4, 5]) pvector([1, 2]) pvector([1, 2, 3, 4])\npvector([]) False True\nFalse\n"
            assert got.returncode==0 and got.stdout==expected and not got.stderr,desc(got)
        check('pyrsistent: persistent vector, aliases, evaluation order and lazy',pvector_native_smoke)
        def pvector_capacity_smoke():
            folder,path=case(pvector_prefix+"""
x=P()
for i in range(4096):
    x=x.append(i)
print(len(x),x[0],x[-1])
""")
            rust=folder/'test.rs';binary=folder/'test';t=run([sys.executable,converter,path,'-o',rust],folder);assert t.returncode==0,desc(t)
            b=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert b.returncode==0,desc(b);path.unlink();elapsed['native']+=1
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and got.stdout==b'4096 0 4095\n' and not got.stderr,desc(got)
        check('pyrsistent: capacity and append loop',pvector_capacity_smoke)
        for statement in (
                'P(True)','P([True])','P([1.0])','P([1, "x"])','P([1],2)','P(iterable=[1])',
                'a=[1];x=P(a)','P(*[[1]])','P(**{"iterable":[1]})','P([*[1]])',
                'P([1]).append(True)','P().append()','P().append(1,2)','P().append(value=1)',
                'P([1]).set(0,2)','P([1]).extend([2])','P([1]).append(*[2])',
                'print(P([1])[:1])','print(P([1])[True])','print(P([1])==P([1]))',
                'print(1 in P([1]))','x=P([1]);x[0]=2','for x in P([1]):\n    print(x)',
                'x=P([1]);print(x.append)','from pyrsistent import pmap','from pyrsistent import *',
                'from pyrsistent import pvector as print','from pyrsistent import pvector as __builtins__',
                'P=1','__annotations__=P()','P(open("MUST_NOT_EXIST","w"))',
                'P(['+','.join(['1']*4097)+'])'):
            check('pyrsistent: atomic reject '+statement[:140],rejection,pvector_prefix+statement+'\n',line=2,marker='MUST_NOT_EXIST')
        check('pyrsistent: positive index error',runtime_reject,pvector_prefix+'print(P([1])[1])\n',2,b'IndexError: Index out of range: 1')
        check('pyrsistent: negative index error',runtime_reject,pvector_prefix+'print(P([1])[-2])\n',2,b'IndexError: Index out of range: -1')
        check('pyrsistent: capacity limit',runtime_reject,pvector_prefix+'x=P()\nfor i in range(4097):\n    x=x.append(i)\n',4,b'length exceeds subset limit 4096')
        def pvector_runtime_inclusion():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for imp in ('import pyrsistent\n','import pyrsistent as M\n','from pyrsistent import pvector as P\n'):
                path.write_text(imp+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_pyrsistent' not in b.stdout
        check('pyrsistent: unused imports leave generated source unchanged',pvector_runtime_inclusion)
        frozenlist_prefix='from frozenlist import FrozenList as F\nimport frozenlist as M\nfrom heapq import heappush\n'
        def frozenlist_native_smoke():
            folder,path=case(frozenlist_prefix+'''def val(n: int)->int:
    print(n)
    return n
src=[val(1),val(2)]
a=F(items=src)
b=a
heappush(src,0)
print(a,b,src,a.frozen,len(a),bool(b))
print(a.append(val(3)),b[-1],len(b))
print(a,b.freeze(),a.frozen,a,b.freeze())
print(M.FrozenList(), F((1,2)).append(3), F([1]).freeze())
print(str(a),f'a={a}',not F([]))
print(False and bool(b.append(1)))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_frozenlist' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            path.unlink();elapsed['native']+=1
            got=run([binary],folder,run_env=native_env);assert got.returncode==0 and not got.stderr,desc(got)
            want=b'1\n2\n<FrozenList(frozen=False, [1, 2])> <FrozenList(frozen=False, [1, 2])> [0, 2, 1] False 2 True\n3\nNone 3 3\n<FrozenList(frozen=True, [1, 2, 3])> None True <FrozenList(frozen=True, [1, 2, 3])> None\n<FrozenList(frozen=False, [])> None None\n<FrozenList(frozen=True, [1, 2, 3])> a=<FrozenList(frozen=True, [1, 2, 3])> True\nFalse\n'
            assert got.stdout==want,desc(got)
        check('frozenlist: snapshot, aliases, evaluation once, freeze and display',frozenlist_native_smoke)
        def frozenlist_capacity_smoke():
            folder,path=case(frozenlist_prefix+'''a=F()
for i in range(4096):
    a.append(i-2048)
print(a[0],a[-1],len(a),a.frozen)
a.freeze()
print(a.frozen,a[-4096],a[4095],bool(a))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1;got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'-2048 2047 4096 False\nTrue -2048 2047 True\n',desc(got)
        check('frozenlist: append capacity boundary', frozenlist_capacity_smoke)
        for statement in ('F(1)','F(None)','F([True])','F([1.0])','F(["x"])','F([*[]])','F(other=[])','F(F())',
                          'F(*[[1]])','F([1],[])','F([0] if True else [1])','F(open("MUST_NOT_EXIST","w"))',
                          'a=F();a.freeze(1)','a=F();a.freeze(x=1)','a=F();a.append()','a=F();a.append(True)',
                          'a=F();a.append(value=2)','a=F();a.append(*[1])','a=F();a.extend([1])','a=F();a.clear()',
                          'a=F();print(a==a)','a=F();print(a is a)','a=F();print(1 in a)','a=F();print(a[True])',
                          'a=F();print(a[:1])','a=F();a[0]=1','a=F();del a[0]','a=F();a.frozen=False',
                          'a=F();print(a._items)','a=F();saved=a.freeze','a=F();(a if True else F()).freeze()',
                          'from frozenlist import PyFrozenList','from frozenlist import *','from frozenlist import FrozenList as print',
                          'from frozenlist import FrozenList as __builtins__','F=3','__annotations__=F()'):
            check('frozenlist: atomic reject '+statement,rejection,frozenlist_prefix+statement+'\n',line=4,marker='MUST_NOT_EXIST')
        check('frozenlist: frozen append error',runtime_reject,frozenlist_prefix+'a=F();b=a;b.freeze();a.append(1)\n',4,b'RuntimeError: Cannot modify frozen list.')
        check('frozenlist: index error',runtime_reject,frozenlist_prefix+'print(F()[0])\n',4,b'IndexError: list index out of range')
        check('frozenlist: oversized index error',runtime_reject,frozenlist_prefix+'print(F()[170141183460469231731687303715884105727])\n',4,b'IndexError: cannot fit')
        check('frozenlist: append cap',runtime_reject,frozenlist_prefix+'a=F()\nfor i in range(4097):\n    a.append(i)\n',6,b'length exceeds subset limit 4096')
        check('frozenlist: named list cap',runtime_reject,frozenlist_prefix+'a=[]\nfor i in range(4097):\n    heappush(a,i)\nprint(F(a))\n',7,b'length exceeds subset limit 4096')
        def frozenlist_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(frozenlist_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_frozenlist' not in b.stdout
        check('frozenlist: unused imports do not change output',frozenlist_lazy)
        sorted_prefix="from sortedcontainers import SortedList as S\n"
        def sorted_native_smoke():
            folder,path=case(sorted_prefix+"""
import sortedcontainers as M
def val(n: int) -> int:
    print("value",n)
    return n
s=S([val(5),val(1),val(1)])
b=s
print(s,len(s),bool(s))
b.add(value=val(3))
print(s,s[-1],b.bisect_left(value=3))
print(s,s.add(2))
s=M.SortedList(iterable=(8,7))
print(s,b,S((3,4)).bisect_left(4))
c=S()
print(c,len(c),bool(c),c.bisect_left(0))
for i in range(5):
    c.add(4-i)
print(c,c[-5],c.bisect_left(3),str(c))
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=(b"value 5\nvalue 1\nvalue 1\nSortedList([1, 1, 5]) 3 True\n"
                      b"value 3\nSortedList([1, 1, 3, 5]) 5 2\nSortedList([1, 1, 2, 3, 5]) None\n"
                      b"SortedList([7, 8]) SortedList([1, 1, 2, 3, 5]) 1\n"
                      b"SortedList([]) 0 False 0\nSortedList([0, 1, 2, 3, 4]) 0 3 SortedList([0, 1, 2, 3, 4])\n")
            assert actual.stdout==expected,desc(actual)
        check("sortedcontainers: lower bound, duplicates, aliases and order",sorted_native_smoke)
        def sorted_capacity_smoke():
            folder,path=case(sorted_prefix+"""
s=S()
for i in range(4096):
    s.add((4095-i)//2)
print(len(s),s[0],s[-1],s.bisect_left(1234),s.bisect_left(4096))
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 0 2047 2468 4096\n",desc(actual)
        check("sortedcontainers: capacity and duplicate block boundary",sorted_capacity_smoke)
        for statement in ('S(True)', 'S(1)', 'S([True])', 'S((1,2.0))', 'S([1], key=None)',
                          'a=[1];s=S(a)', 's=S();s.add(True)', 's=S();s.bisect_left(1.0)',
                          's=S();s.add()', 's=S();s.bisect_left(1,2)', 's=S();s.remove(1)',
                          's=S();print(s==s)', 's=S();print(1 in s)', 's=S();print(s[:1])',
                          's=S();s[0]=1', 's=S();s.add(*[1])', 'S(**{"iterable":[1]})',
                          'from sortedcontainers import SortedDict', 'from sortedcontainers import *',
                          'from sortedcontainers import SortedList as print'):
            check("sortedcontainers: atomic reject "+statement,rejection,sorted_prefix+statement+"\n",line=2)
        check("sortedcontainers: index error",runtime_reject,sorted_prefix+"s=S()\nprint(s[0])\n",3,b"IndexError: list index out of range")
        check("sortedcontainers: negative index error",runtime_reject,sorted_prefix+"s=S([2])\nprint(s[-2])\n",3,b"IndexError: list index out of range")
        check("sortedcontainers: growth limit",runtime_reject,sorted_prefix+"s=S()\nfor i in range(4097):\n    s.add(i)\n",4,b"length exceeds subset limit 4096")
        def sorted_runtime_inclusion():
            for source,used in (("print(7)",False),("import sortedcontainers\nprint(7)",False),
                                (sorted_prefix+"s=S()\nprint(len(s))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_sorted {" in out.stdout)==used
        check("sortedcontainers: runtime included only on actual use",sorted_runtime_inclusion)
        bidict_prefix="from bidict import bidict as B\n"
        def bidict_native_smoke():
            folder,path=case(bidict_prefix+"""
import bidict as M
def val(s: str)->str:
    print("value",s)
    return s
a=B({val("x"):val("a"),val("y"):val("a"),val("x"):val("c")})
b=a.inverse
print(b["c"],b["a"],a["x"],len(a),bool(b))
c=b.inverse
a=M.bidict()
print(len(a),bool(a),c["x"],b["a"],B({"": "😃"}).inverse["😃"])
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=b"value x\nvalue a\nvalue y\nvalue a\nvalue x\nvalue c\nx y c 2 True\n0 False c y \n"
            assert actual.stdout==expected,desc(actual)
        check("bidict: forward/inverse, aliases, duplicate keys and evaluation order",bidict_native_smoke)
        def bidict_capacity_smoke():
            mapping="{"+",".join(repr("k"+str(i))+":"+repr("v"+str(i)) for i in range(4096))+"}"
            folder,path=case(bidict_prefix+"m=B("+mapping+")\nprint(len(m),m.inverse['v4095'],m['k0'])\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 k4095 v0\n",desc(actual)
        check("bidict: full 4096 pair capacity",bidict_capacity_smoke)
        for statement in ('B(True)', 'B(1)', 'B({"a":1})', 'B({1:"a"})', 'B({"a":True})',
                          'B(a="b")', 'B([("a","b")])', 'B({}, {})', 'B(**{"a":"b"})', 'B({**{}})',
                          'm=B();m["a"]="b"', 'm=B();del m["a"]', 'm=B();m.clear()', 'm=B();print(m.inv)',
                          'm=B();print(m==m)', 'm=B();print(m is m)', 'm=B();print("a" in m)',
                          'm=B();print(m)', 'm=B();print(m[0])', 'from bidict import frozenbidict',
                          'from bidict import *', 'from bidict import bidict as print'):
            check("bidict: atomic reject "+statement,rejection,bidict_prefix+statement+"\n",line=2)
        check("bidict: duplicate value",runtime_reject,bidict_prefix+'m=B({"a":"x","b":"x"})\n',2,b"ValueDuplicationError: duplicate bidict value")
        check("bidict: missing inverse key",runtime_reject,bidict_prefix+'m=B({"a":"b"}).inverse\nprint(m["z"])\n',3,b"KeyError: missing bidict key")
        check("bidict: string limit",runtime_reject,bidict_prefix+'m=B({"a":'+repr("x"*4097)+'})\n',2,b"bidict: string exceeds subset limit")
        def bidict_runtime_inclusion():
            for source,used in (("print(7)",False),("import bidict\nprint(7)",False),
                                (bidict_prefix+"m=B()\nprint(len(m))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_bidict {" in out.stdout)==used
        check("bidict: runtime included only on actual use",bidict_runtime_inclusion)
        imm_prefix="from immutables import Map as M\n"
        def imm_native_smoke():
            folder,path=case(imm_prefix+"""
import immutables as I
def key(s: str)->str:
    print("key",s)
    return s
def val(n: int)->int:
    print("val",n)
    return n
a=M({key("x"):val(1),key("y"):val(2),key("x"):val(3)})
alias=a
b=a.set(key("x"),val(4))
c=b.set("z",5).set("空",6)
a=I.Map()
print(alias["x"],b["x"],c["z"],c["空"],len(alias),len(c),len(a),bool(c),bool(a))
print(M({"x":1}).set("x",9)["x"])
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=b"key x\nval 1\nkey y\nval 2\nkey x\nval 3\nkey x\nval 4\n3 4 5 6 2 4 0 True False\n9\n"
            assert actual.stdout==expected,desc(actual)
        check("immutables: persistent set/alias, duplicate keys and evaluation order",imm_native_smoke)
        def imm_capacity_smoke():
            mapping="{"+",".join(repr("k"+str(i))+":"+str(i) for i in range(4096))+"}"
            folder,path=case(imm_prefix+"m=M("+mapping+")\nn=m.set('k4095', -5)\nprint(len(m),len(n),m['k4095'],n['k4095'])\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 4096 4095 -5\n",desc(actual)
        check("immutables: full 4096 capacity replacement",imm_capacity_smoke)
        for statement in ('M(True)', 'M(1)', 'M({"a":"b"})', 'M({1:2})', 'M({"a":True})',
                          'M(a=1)', 'M([("a",1)])', 'M({}, {})', 'M(**{"a":1})', 'M({**{}})',
                          'm=M();m["a"]=1', 'm=M();del m["a"]', 'm=M();m.delete("a")', 'm=M();m.set("a",True)',
                          'm=M();print(m==m)', 'm=M();print(m is m)', 'm=M();print("a" in m)',
                          'm=M();print(m)', 'm=M();print(m[0])', 'from immutables import MapMutation',
                          'from immutables import *', 'from immutables import Map as print',
                          'm=M();m.set(key="a",value=1)', 'm=M();m.set("a")'):
            check("immutables: atomic reject "+statement,rejection,imm_prefix+statement+"\n",line=2)
        check("immutables: missing key",runtime_reject,imm_prefix+'m=M({"a":1})\nprint(m["z"])\n',3,b"KeyError: missing immutables.Map key")
        check("immutables: key limit",runtime_reject,imm_prefix+'m=M({'+repr("x"*4097)+':1})\n',2,b"immutables.Map: key exceeds subset limit")
        check("immutables: insertion limit",runtime_reject,imm_prefix+'m=M({'+','.join(repr("k"+str(i))+":"+str(i) for i in range(4096))+'})\nm.set("new",1)\n',3,b"immutables.Map: entry count exceeds subset limit")
        def imm_runtime_inclusion():
            for source,used in (("print(7)",False),("import immutables\nprint(7)",False),
                                (imm_prefix+"m=M()\nprint(len(m))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_immutables {" in out.stdout)==used
        check("immutables: runtime included only on actual use",imm_runtime_inclusion)
        fr_prefix="from frozendict import frozendict as F\n"
        def fr_native_smoke():
            folder,path=case(fr_prefix+"""
import frozendict as fd
def key(s: str)->str:
    print("key",s)
    return s
def val(n: int)->int:
    print("val",n)
    return n
a=fd.frozendict({key("x"):val(1),key("y"):val(2),key("x"):val(3)})
alias=a
a=F()
print(alias.get(key("x"),val(4)),alias.get(key("z"),val(5)),alias["x"],len(alias),len(a),bool(alias),bool(a))
print(F({"x":1}).get("x",9))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=b"key x\nval 1\nkey y\nval 2\nkey x\nval 3\nkey x\nval 4\nkey z\nval 5\n3 5 3 2 0 True False\n1\n"
            assert actual.stdout==expected,desc(actual)
        check("frozendict: default evaluation, alias, duplicate keys and evaluation order",fr_native_smoke)
        def fr_capacity_smoke():
            mapping="{"+",".join(repr("k"+str(i))+":"+str(i) for i in range(4096))+"}"
            folder,path=case(fr_prefix+"m=F("+mapping+")\nprint(len(m),m['k4095'],m.get('k4095', -5),m.get('z', -5))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 4095 4095 -5\n",desc(actual)
        check("frozendict: full 4096 capacity",fr_capacity_smoke)
        for statement in ('F(True)', 'F(1)', 'F({"a":"b"})', 'F({1:2})', 'F({"a":True})',
                          'F(a=1)', 'F([("a",1)])', 'F({}, {})', 'F(**{"a":1})', 'F({**{}})',
                          'm=F();m["a"]=1', 'm=F();del m["a"]', 'm=F();m.set("a",2)', 'm=F();m.get("a",True)',
                          'm=F();print(m==m)', 'm=F();print(m is m)', 'm=F();print("a" in m)',
                          'm=F();print(m)', 'm=F();print(m[0])', 'from frozendict import FrozenDict',
                          'from frozendict import *', 'from frozendict import frozendict as print',
                          'm=F();m.get(key="a",default=1)', 'm=F();m.get("a")','m=F();m.get("a",None)'):
            check("frozendict: atomic reject "+statement,rejection,fr_prefix+statement+"\n",line=2)
        check("frozendict: missing key",runtime_reject,fr_prefix+'m=F({"a":1})\nprint(m["z"])\n',3,b"KeyError: missing frozendict key")
        check("frozendict: key limit",runtime_reject,fr_prefix+'m=F({'+repr("x"*4097)+':1})\n',2,b"frozendict: key exceeds subset limit")
        check("frozendict: get key limit",runtime_reject,fr_prefix+'m=F()\nprint(m.get('+repr("x"*4097)+',1))\n',3,b"frozendict: key exceeds subset limit")
        def fr_runtime_inclusion():
            for source,used in (("print(7)",False),("import frozendict\nprint(7)",False),
                                (fr_prefix+"m=F()\nprint(len(m))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_frozendict {" in out.stdout)==used
        check("frozendict: runtime included only on actual use",fr_runtime_inclusion)
        md_prefix="from multidict import MultiDict as M\n"
        def md_native_smoke():
            folder,path=case(md_prefix+"""
import multidict as md
from heapq import heappush
def key(s: str)->str:
    print("key",s)
    return s
def val(n: int)->int:
    print("val",n)
    return n
a=md.MultiDict([(key("x"),val(1)),[key("y"),val(2)],(key("x"),val(3))])
alias=a
a=M()
r=alias.getall(key("x"))
heappush(r,0)
print(r, alias.getall("x"),alias.getall("y"),len(alias),len(a),bool(alias),bool(a))
print(M([("x",1),("X",2),("x",3)]).getall("x"))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=b"key x\nval 1\nkey y\nval 2\nkey x\nval 3\nkey x\n[0, 3, 1] [1, 3] [2] 3 0 True False\n[1, 3]\n"
            assert actual.stdout==expected,desc(actual)
        check("MultiDict: duplicate order, fresh list, aliases and evaluation order",md_native_smoke)
        def md_capacity_smoke():
            pairs="["+",".join("("+repr("x" if i%2 else "y")+","+str(i)+")" for i in range(4096))+"]"
            folder,path=case(md_prefix+"m=M("+pairs+")\np=m.getall('x')\nprint(len(m),len(p),p[0],p[-1])\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 2048 1 4095\n",desc(actual)
        check("MultiDict: full 4096 capacity",md_capacity_smoke)
        for statement in ('M(True)', 'M(1)', 'M({"a":1})', 'M([(1,2)])', 'M([("a",True)])',
                          'M(a=1)', 'M([("a",)])', 'M([],[])', 'M(**{"a":1})', 'M([("a",1,2)])',
                          'm=M();m["a"]=1', 'm=M();del m["a"]', 'm=M();m.add("a",2)', 'm=M();m.getall("a",[])',
                          'm=M();print(m==m)', 'm=M();print(m is m)', 'm=M();print("a" in m)',
                          'm=M();print(m)', 'm=M();print(m["a"])', 'from multidict import CIMultiDict',
                          'from multidict import *', 'from multidict import MultiDict as print',
                          'm=M();m.getall(key="a")', 'm=M();m.getall()', 'm=M();m.getall(1)'):
            check("MultiDict: atomic reject "+statement,rejection,md_prefix+statement+"\n",line=2)
        check("MultiDict: missing key",runtime_reject,md_prefix+'m=M([("a",1)])\nprint(m.getall("z"))\n',3,b"KeyError: missing MultiDict key")
        check("MultiDict: input key limit",runtime_reject,md_prefix+'m=M([('+repr("x"*4097)+',1)])\n',2,b"MultiDict: key exceeds subset limit")
        check("MultiDict: query key limit",runtime_reject,md_prefix+'m=M()\nprint(m.getall('+repr("x"*4097)+'))\n',3,b"MultiDict: key exceeds subset limit")
        def md_runtime_inclusion():
            for source,used in (("print(7)",False),("import multidict\nprint(7)",False),
                                (md_prefix+"m=M()\nprint(len(m))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_multidict {" in out.stdout)==used
        check("MultiDict: runtime included only on actual use",md_runtime_inclusion)
        yarl_prefix="from yarl import URL as U\n"
        def yarl_native_smoke():
            folder,path=case(yarl_prefix+"""
import yarl as y
def seen(s: str)->str:
    print("seen",s)
    return s
u=U(seen("http://x.test/a+b/%2f?q=a+b&q=%2B&x&=v&&"))
q=u.query
old=q
u=y.URL("https://x.test?")
q=u.query
v=old.getall(seen("q"))
print(v,v[0],v[-1],len(v),bool(v),v==old.getall("q"))
print(old["q"],old[""],old["x"],len(old),bool(old),len(q),bool(q),u.path)
print(U("http://x.test/%25%3F").path)
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=b"seen http://x.test/a+b/%2f?q=a+b&q=%2B&x&=v&&\nseen q\n['a b', '+'] a b + 2 True True\na b v  4 True 0 False /\n/%?\n"
            assert actual.stdout==expected,desc(actual)
        check("yarl: decoded ASCII path, ordered query duplicates, aliases and evaluation",yarl_native_smoke)
        def yarl_capacity_smoke():
            source="http://x.test/?x="+("v"*(4096-len("http://x.test/?x=")))
            folder,path=case(yarl_prefix+"u=U("+repr(source)+")\nprint(len(u.query),len(u.query['x']))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==f"1 {len(source)-len('http://x.test/?x=')}\n".encode(),desc(actual)
        check("yarl: exact 4096 ASCII bytes",yarl_capacity_smoke)
        for statement in ('U()', 'U(1)', 'U(True)', 'U("http://x.test", encoded=True)',
                          'U(val="http://x.test")', 'U("http://x.test","x")', 'U(*[])',
                          'u=U("http://x.test");print(u)', 'u=U("http://x.test");print(u.query)',
                          'u=U("http://x.test");print(u.host)', 'u=U("http://x.test");print(u==u)',
                          'u=U("http://x.test");print(u is u)', 'u=U("http://x.test");u.path="/"',
                          'u=U("http://x.test");u.query["x"]="y"', 'u=U("http://x.test");u.query.getall("x",[])',
                          'u=U("http://x.test");u.query.getall(key="x")', 'u=U("http://x.test");u.query.getall()',
                          'u=U("http://x.test");u.query.getall(1)', 'u=U("http://x.test");print(u.query[1])',
                          'u=U("http://x.test");print("x" in u.query)', 'u=U("http://x.test");print(u.query.getall("x")[:1])',
                          'from yarl import *', 'from yarl import URL as print'):
            check("yarl: atomic reject "+statement,rejection,yarl_prefix+statement+"\n",line=2)
        check("yarl: out-of-subset URL",runtime_reject,yarl_prefix+'print(U("http://x.test/%00").path)\n',2,b"yarl URL: outside")
        check("yarl: missing query key",runtime_reject,yarl_prefix+'print(U("http://x.test").query.getall("x"))\n',2,b"KeyError: missing yarl query key")
        check("yarl: missing projection",runtime_reject,yarl_prefix+'print(U("http://x.test").query["x"])\n',2,b"KeyError: missing yarl query key")
        check("yarl: result list index",runtime_reject,yarl_prefix+'print(U("http://x.test?x=1").query.getall("x")[1])\n',2,b"IndexError: list index out of range")
        def yarl_runtime_inclusion():
            for source,used in (("print(7)",False),("import yarl\nprint(7)",False),
                                (yarl_prefix+"print(U('http://x.test').path)",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_yarl {" in out.stdout)==used
        check("yarl: runtime included only on actual use",yarl_runtime_inclusion)
        idna_prefix="import idna as I\nfrom idna import decode as D\n"
        def idna_native_smoke():
            folder,path=case(idna_prefix+"""
def seen(s: str)->str:
    print("seen",s)
    return s
a=I.encode(seen("bücher.de"),uts46=False)
print(a,D(a),len(a),bool(a))
print(I.encode("ABC.DE"), D(b"ABC.DE"),I.encode("москва.рф"))
print(D("XN--BCHER-KVA.DE."),I.encode("XN--BCHER-KVA.DE."))
print(D("москва.рф"),I.encode("ß"),D("xn--zca"))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            expected="seen bücher.de\nb'xn--bcher-kva.de' bücher.de 16 True\nb'ABC.DE' abc.de b'xn--80adxhks.xn--p1ai'\nbücher.de. b'XN--BCHER-KVA.DE.'\nмосква.рф b'xn--zca' ß\n".encode()
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("idna: case and Unicode IDNA2008 Punycode directions",idna_native_smoke)
        def idna_capacity_smoke():
            domain=".".join(["a"*63,"b"*63,"c"*63,"d"*61])
            folder,path=case(idna_prefix+"print(len(I.encode("+repr(domain)+")),len(I.encode("+repr(domain+'.')+")))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"253 254\n",desc(actual)
        check("idna: exact host length with/without trailing dot",idna_capacity_smoke)
        for statement in ('I.encode()', 'I.encode(1)', 'I.encode(True)', 'I.encode(b"a")', 'I.encode("a",True)', 'I.encode("a",uts46=True)', 'I.encode("a",uts46=0)', 'I.encode("a",strict=False)', 'I.encode("a",std3_rules=False)', 'I.encode("a",transitional=False)', 'I.encode(domain="a")', 'I.encode(*["a"])', 'I.encode("a",**{})', 'D()', 'D(True)', 'D("x",uts46=True)', 'from idna import *', 'from idna import alabel', 'from idna import encode as print','from idna import decode as __builtins__','import idna as __annotations__'):
            check("idna: atomic reject "+statement,rejection,idna_prefix+statement+"\n",line=3)
        check("idna: invalid hyphen positions",runtime_reject,idna_prefix+'print(I.encode("aa--b"))\n',3,b"IDNAError: outside")
        check("idna: malformed A-label",runtime_reject,idna_prefix+'print(D("xn--abc-"))\n',3,b"IDNAError: outside")
        check("idna: non-ASCII bytes",runtime_reject,idna_prefix+'print(D(b"\\xff"))\n',3,b"IDNAError: decode bytes")
        check("idna: out-of-scope Unicode",runtime_reject,idna_prefix+'print(I.encode("a。b"))\n',3,b"IDNAError: outside")
        def idna_runtime_inclusion():
            for source,used in (("print(7)",False),("import idna\nprint(7)",False),
                                (idna_prefix+"print(I.encode('example.test'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_idna {" in out.stdout)==used
        check("idna: runtime included only on actual use",idna_runtime_inclusion)
        cn_prefix='import charset_normalizer as C\nfrom charset_normalizer import from_bytes as F\n'
        def charset_native_smoke():
            folder,path=case(cn_prefix+'''def seen(b: bytes)->bytes:
    print(len(b))
    return b
print(C.from_bytes(seen(b"Hello, world!")).best().encoding)
print(F(b"").best().encoding,F(b"\\xef\\xbb\\xbf").best().encoding)
print(F(b"\\xd0\\xbc\\xd0\\xb8\\xd1\\x80").best().encoding)
print(F(b"\\r\\t\\n").best().encoding)
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"13\nascii\nutf_8 utf_8\nutf_8\nascii\n",desc(actual)
        check("charset_normalizer: native ASCII and UTF-8 bounded recognizer",charset_native_smoke)
        def charset_capacity_smoke():
            folder,path=case(cn_prefix+"print(F("+repr(b'a'*2560)+").best().encoding)\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"ascii\n",desc(actual)
        check("charset_normalizer: full bounded byte length",charset_capacity_smoke)
        for statement in ('F()', 'F(b"abc")', 'F(b"abc").best()', 'F(b"abc").best().language', 'F(1).best().encoding', 'F("abc").best().encoding', 'F(True).best().encoding', 'F(b"abc",steps=1).best().encoding','F(b"abc",1).best().encoding','F(sequences=b"abc").best().encoding','F(*[1]).best().encoding','F(b"abc").best(1).encoding','F(b"abc").best(x=1).encoding','from charset_normalizer import *','from charset_normalizer import detect','from charset_normalizer import from_bytes as print','import charset_normalizer as __annotations__'):
            check("charset_normalizer: atomic reject "+statement,rejection,cn_prefix+statement+"\n",line=3)
        for data in (b'abc\x00', b'coding: latin-1',b'\xff',b'a!\n\n\n\n',b'a'*2561):
            check("charset_normalizer: reject out-of-scope input",runtime_reject,cn_prefix+'print(F('+repr(data)+').best().encoding)\n',3,b"ValueError: outside supported charset_normalizer")
        def charset_runtime_inclusion():
            for source,used in (("print(7)",False),("import charset_normalizer\nprint(7)",False),(cn_prefix+"print(F(b'hello').best().encoding)",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_charset_normalizer {" in out.stdout)==used
        check("charset_normalizer: runtime included only on actual use",charset_runtime_inclusion)
        cd_prefix='import chardet as C\nfrom chardet import detect as D\n'
        def chardet_native_smoke():
            folder,path=case(cd_prefix+'''def seen(b: bytes)->bytes:
    print(len(b))
    return b
print(C.detect(seen(b"Hello, world!"))["encoding"])
print(D(b"hello")["confidence"], D(b"hello")["mime_type"])
print(D(b"\\t\\r\\n")["encoding"])
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"13\nascii\n1.0 text/plain\nascii\n",desc(actual)
        check("chardet: bounded ASCII projections",chardet_native_smoke)
        def chardet_capacity_smoke():
            folder,path=case(cd_prefix+"print(D("+repr(b'a'*4096)+")[\"encoding\"])\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"ascii\n",desc(actual)
        check("chardet: full bounded byte length",chardet_capacity_smoke)
        for statement in ('D()', 'D(b"abc")', 'D(b"abc")["language"]','D(b"abc")["other"]', 'D(b"abc")[0]', 'key="encoding"; D(b"abc")[key]', 'D(1)["encoding"]', 'D("abc")["encoding"]', 'D(True)["encoding"]', 'D(b"abc",compat_names=False)["encoding"]','D(b"abc",1)["encoding"]','D(byte_str=b"abc")["encoding"]','D(*[1])["encoding"]','D(b"abc").get("encoding")','from chardet import *','from chardet import detect_all','from chardet import detect as print','import chardet as __annotations__'):
            check("chardet: atomic reject "+statement,rejection,cd_prefix+statement+"\n",line=3)
        for data in (b'',b'abc\x00',b'\xff',b'+ZeVnLIqe-',b'<meta charset=utf-8>',b'MZhello',b'a'*257+b'ustar ',b'a'*4097):
            check("chardet: reject out-of-scope input",runtime_reject,cd_prefix+'print(D('+repr(data)+')["encoding"])\n',3,b"ValueError: outside supported chardet")
        def chardet_runtime_inclusion():
            for source,used in (("print(7)",False),("import chardet\nprint(7)",False),(cd_prefix+"print(D(b'hello')['encoding'])",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_chardet {" in out.stdout)==used
        check("chardet: runtime included only on actual use",chardet_runtime_inclusion)
        em_prefix='import emoji as E\nfrom emoji import demojize as D\n'
        def emoji_native_smoke():
            folder,path=case(em_prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
print(D(seen('Привет 😀❤️👍🏽'),language='en'))
print(E.demojize('abc1️⃣🇷🇺👩‍💻'))
print(D(''),D('plain 123 # *'))
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout=="12\nПривет :grinning_face::red_heart::thumbs_up_medium_skin_tone:\nabc:keycap_1::Russia::woman_technologist:\n plain 123 # *\n".encode(),desc(actual)
        check("emoji: supported longest-match sequences",emoji_native_smoke)
        def emoji_capacity_smoke():
            folder,path=case(em_prefix+"print(len(D("+repr('😀'*1024)+")))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==str(1024*len(':grinning_face:')).encode()+b"\n",desc(actual)
        check("emoji: full bounded byte length",emoji_capacity_smoke)
        for statement in ('D()', 'D(1)', 'D(True)','D(b"abc")','D(None)', 'D("a","b")','D(string="a")','D(*["a"])','D("a",language="ru")','lang="en";D("a",language=lang)','D("a",delimiters=("_","_"))','D("a",version=1)','D("a",handle_version="")','D("a",**{})','from emoji import *','from emoji import emojize','from emoji import demojize as print','import emoji as __annotations__'):
            check("emoji: atomic reject "+statement,rejection,em_prefix+statement+"\n",line=3)
        for data in ('🦄','é','\u200d','\ufe0e','\ufe0f','👍\u200d😀','👩\u200d','🇷','🇬🇧','1\ufe0f','\u20e3','👍🏼\ufe0f','😀'*1024+'a'):
            check("emoji: reject out-of-scope text",runtime_reject,em_prefix+'print(D('+repr(data)+'))\n',3,b"ValueError: outside supported emoji")
        def emoji_runtime_inclusion():
            for source,used in (("print(7)",False),("import emoji\nprint(7)",False),(em_prefix+"print(D('hello'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_emoji" in out.stdout)==used,desc(out)
        check("emoji: runtime included only on actual use",emoji_runtime_inclusion)
        width_prefix='import wcwidth as W\nfrom wcwidth import wcwidth as S,wcswidth as T\n'
        def wcwidth_native_smoke():
            folder,path=case(width_prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
print(S(seen('宽')),S(''),S('\\0'),S('\\u0301'),S('\\x1b'),W.wcwidth('a'))
print(T('a\\u0301'),T('👩‍💻'),T('🇺🇸'),T('👍🏽'),T('☀️'),T('😀︎'),T('क्‍ष'),T('a\\u200d\\x01'))
print(W.wcswidth(''),T('a\\n'),T('漢字'))
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"1\n2 0 0 0 -1 1\n1 2 2 2 2 2 2 1\n0 -1 4\n",desc(actual)
        check("wcwidth: default cell widths and stateful sequences",wcwidth_native_smoke)
        def wcwidth_capacity_smoke():
            folder,path=case(width_prefix+"print(T("+repr('😀'*1024)+"),T("+repr('a'*4096)+"))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"2048 4096\n",desc(actual)
        check("wcwidth: full bounded byte length",wcwidth_capacity_smoke)
        for statement in ('S()', 'S(1)', 'S(True)','S(b"abc")','S(None)', 'S("a","auto")','S(wc="a")','S(*["a"])','S("a",unicode_version="18.0.0")','S("a",ambiguous_width=1)','T("a",1)','T("a",n=None)','T("a",**{})','from wcwidth import *','from wcwidth import wcstwidth','from wcwidth import wcwidth as print','import wcwidth as __annotations__'):
            check("wcwidth: atomic reject "+statement,rejection,width_prefix+statement+"\n",line=3)
        for statement,marker in (('S("ab")',b"ValueError: wcwidth requires"),('S("a\\u0301")',b"ValueError: wcwidth requires"),('T('+repr('a'*4097)+')',b"ValueError: wcswidth input exceeds"),('T('+repr('😀'*1024+'a')+')',b"ValueError: wcswidth input exceeds")):
            check("wcwidth: reject out-of-scope text",runtime_reject,width_prefix+'print('+statement+')\n',3,marker)
        def wcwidth_runtime_inclusion():
            for source,used in (("print(7)",False),("import wcwidth\nprint(7)",False),(width_prefix+"print(S('a'))",True),(width_prefix+"print(T('hello'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_wcwidth" in out.stdout)==used,desc(out)
        check("wcwidth: runtime included only on actual use",wcwidth_runtime_inclusion)
        unidecode_prefix='import unidecode as U\nfrom unidecode import unidecode as S\n'
        def unidecode_native_smoke():
            folder,path=case(unidecode_prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
print(S(seen('Привет, мир!')),U.unidecode('Щука'),S(''))
print(S('Жук, хлеб, цвет, час, шум, рыба, эхо'))
print(S('ABC\\x00\\x7f'))
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"12\nPrivet, mir! Shchuka \nZhuk, khleb, tsvet, chas, shum, ryba, ekho\nABC\x00\x7f\n",desc(actual)
        check("unidecode: conventional Russian letters and ASCII",unidecode_native_smoke)
        def unidecode_capacity_smoke():
            folder,path=case(unidecode_prefix+"print(len(S("+repr('щ'*2048)+")),len(S("+repr('a'*4096)+")))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"8192 4096\n",desc(actual)
        check("unidecode: full bounded byte length",unidecode_capacity_smoke)
        for statement in ('S()', 'S(1)', 'S(True)','S(b"abc")','S(None)', 'S("a","strict")','S(string="a")','S(*["a"])','S("a",errors="ignore")','S("a",replace_str="?")','S("a",**{})','from unidecode import *','from unidecode import unidecode_expect_ascii','from unidecode import unidecode as print','import unidecode as __annotations__'):
            check("unidecode: atomic reject "+statement,rejection,unidecode_prefix+statement+"\n",line=3)
        for data in ('ё','й','я','ь','ъ','ю','漢','é','😀','а\u0301','a'*4097,'щ'*2048+'a'):
            check("unidecode: reject out-of-scope text",runtime_reject,unidecode_prefix+'print(S('+repr(data)+'))\n',3,b"ValueError: outside supported unidecode text subset")
        def unidecode_runtime_inclusion():
            for source,used in (("print(7)",False),("import unidecode\nprint(7)",False),(unidecode_prefix+"print(S('a'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_unidecode" in out.stdout)==used,desc(out)
        check("unidecode: runtime included only on actual use",unidecode_runtime_inclusion)
        text_unidecode_prefix='import text_unidecode as U\nfrom text_unidecode import unidecode as S\n'
        def text_unidecode_native_smoke():
            folder,path=case(text_unidecode_prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
print(S(seen('Привет, мир!')),U.unidecode('Щука'),S(''))
print(S('Жук, хлеб, цвет, час, шум, рыба, эхо'))
print(S('ABC\\x00\\x7f'))
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"12\nPrivet, mir! Shchuka \nZhuk, khleb, tsvet, chas, shum, ryba, ekho\nABC\x00\x7f\n",desc(actual)
        check("text_unidecode: conventional Russian letters and ASCII" ,text_unidecode_native_smoke)
        def text_unidecode_capacity_smoke():
            folder,path=case(text_unidecode_prefix+"print(len(S("+repr('щ'*2048)+")),len(S("+repr('a'*4096)+")))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"8192 4096\n",desc(actual)
        check("text_unidecode: full bounded byte length" ,text_unidecode_capacity_smoke)
        for statement in ('S()', 'S(1)', 'S(True)','S(b"abc")','S(None)', 'S("a","strict")','S(string="a")','S(*["a"])','S("a",errors="ignore")','S("a",replace_str="?")','S("a",**{})','from text_unidecode import *','from text_unidecode import unidecode_expect_ascii','from text_unidecode import unidecode as print','import text_unidecode as __annotations__'):
            check("text_unidecode: atomic reject "+statement,rejection,text_unidecode_prefix+statement+"\n",line=3)
        for data in ('ё','й','я','ь','ъ','ю','漢','é','😀','а\u0301','a'*4097,'щ'*2048+'a'):
            check("text_unidecode: reject out-of-scope text",runtime_reject,text_unidecode_prefix+'print(S('+repr(data)+'))\n',3,b"ValueError: outside supported text_unidecode text subset")
        def text_unidecode_runtime_inclusion():
            for source,used in (("print(7)",False),("import text_unidecode\nprint(7)",False),(text_unidecode_prefix+"print(S('a'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_text_unidecode" in out.stdout)==used,desc(out)
        check("text_unidecode: runtime included only on actual use" ,text_unidecode_runtime_inclusion)
        def separate_transliteration_modules():
            folder,path=case("from unidecode import unidecode as A\nfrom text_unidecode import unidecode as B\nprint(A('Щука'), B('Привет'))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            assert b"mod py_unidecode" in rust.read_bytes() and b"mod py_text_unidecode" in rust.read_bytes()
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"Shchuka Privet\n",desc(actual)
        check("text_unidecode: distinct legacy transliteration modules coexist",separate_transliteration_modules)
        decorator_prefix='from decorator import decorator as D\nfrom inspect import signature as S\n'
        decorator_fixture=decorator_prefix+'''def seen(x: int)->int:
    print("seen",x)
    return x
def caller(fn,x: int,y: int)->int:
    print("caller",x,y)
    if x==0:
        return 0
    return fn(x+1,y)+fn(y,x)
@D(caller)
def f(x: int,y: int)->int:
    print("target",x,y)
    return x-y
def helper(x: int,y: int)->int:
    return f(x,y)
print(helper(seen(4),seen(2)))
print(f(0,5))
print(str(S(f)))
if False:
    print(f(5,6))
'''
        def decorator_native_smoke():
            folder,path=case(decorator_fixture);rust=folder/'test.rs';binary=folder/('test.exe' if os.name=='nt' else 'test')
            translated=run([sys.executable,converter,path,'-o',rust],folder);assert translated.returncode==0,desc(translated)
            assert b'aor_decorated_original' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            path.unlink();actual=run([binary],folder,run_env=native_env);elapsed['native']+=1
            expected=b'seen 4\nseen 2\ncaller 4 2\ntarget 5 2\ntarget 2 4\n1\ncaller 0 5\n0\n(x: int, y: int) -> int\n'
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check('decorator: native original and wrapper, signature and repeated callback order',decorator_native_smoke)
        def decorator_zero():
            folder,path=case('''import decorator as M
def caller(fn)->int:
    return fn()+1
@M.decorator(caller)
def f()->int:
    return -170141183460469231731687303715884105728
print(f())
''')
            rust=folder/'test.rs';binary=folder/('test.exe' if os.name=='nt' else 'test')
            translated=run([sys.executable,converter,path,'-o',rust],folder);assert translated.returncode==0,desc(translated)
            built=run([rustc,'--edition=2021','-O',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            path.unlink();actual=run([binary],folder,run_env=native_env);elapsed['native']+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b'-170141183460469231731687303715884105727\n',desc(actual)
        check('decorator: zero-arity wrapped function and signed i128 edge',decorator_zero)
        decorator_simple='''from decorator import decorator as D
def caller(fn,x: int)->int:
    return fn(x)
@D(caller)
def f(x: int)->int:
    return x
'''
        for before, after, line in (
            ('@D(caller)','@D(caller, kwsyntax=True)',5),
            ('@D(caller)','@D()',5),
            ('@D(caller)','@D(caller, 1)',5),
            ('@D(caller)','@D',5),
            ('@D(caller)','@D(caller)\n@D(caller)',6),
            ('@D(caller)','@D(other)',5),
            ('@D(caller)','def before()->int:\n    return 0\n@D(caller)',7),
            ('def f(x: int)->int:', 'def f(x: int=0)->int:',5),
            ('def f(x: int)->int:', 'def f(x: int, /)->int:',5),
            ('def f(x: int)->int:', 'def f(*, x: int)->int:',5),
            ('def f(x: int)->int:', 'def f(*x: int)->int:',5),
            ('def f(x: int)->int:', 'def f(x: str)->int:',5),
            ('def f(x: int)->int:', 'def f(z: int)->int:',5),
            ('def f(x: int)->int:', 'def f(x: int)->bool:',5),
            ('def f(x: int)->int:', 'def f(x: int,y: int)->int:',5),
            ('def caller(fn,x: int)->int:', 'def caller(fn: int,x: int)->int:',2),
            ('def caller(fn,x: int)->int:', 'def caller(fn,x: int=1)->int:',2),
            ('return fn(x)','return fn(x=2)',3),
            ('return fn(x)','return fn(*[x])',3),
            ('return fn(x)','return fn()',3),
            ('return fn(x)','return fn(True)',3),
            ('return fn(x)','return fn',3),
            ('return fn(x)','return f(x)',3),
            ('return fn(x)','return caller(fn,x)',3),
            ('return fn(x)','fn=2\n    return x',3),
            ('return fn(x)','saved=fn\n    return x',3),
            ('return fn(x)','return fn(open("MUST_NOT_EXIST","w"))',3),
            ('return x\n','return f(x)\n',6),
        ):
            check('decorator: atomic reject '+after[:140],rejection,decorator_simple.replace(before,after,1),line=line,marker='MUST_NOT_EXIST')
        for tail in ('caller(1,2)','caller=1','x=caller','x=D(caller)','def later(caller: int)->int:\n    return 0','__builtins__=1','__annotations__=1','int=1'):
            line=7
            check('decorator: atomic forbidden caller/module access '+tail,rejection,decorator_simple+tail+'\n',line=line)
        for statement in ('D()','D(2)','from decorator import decorate','from decorator import *','import decorator as print','from decorator import decorator as __annotations__'):
            check('decorator: atomic unsupported use '+statement,rejection,'from decorator import decorator as D\n'+statement+'\n',line=2)
        def decorator_unused():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text('from decorator import decorator as D\nimport decorator as M\nprint(1)\n')
            b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'aor_decorated_original' not in b.stdout
        check('decorator: unused imports change no generated code',decorator_unused)
        tqdm_prefix='import tqdm as Q\nfrom tqdm import tqdm as T\n'
        def tqdm_native_smoke():
            folder,path=case(tqdm_prefix+'''def seen(v: int)->int:
    print('seen',v)
    return v
for x in T(range(seen(4),seen(-2),seen(-2)),disable=True):
    print(x)
for v in Q.tqdm([seen(5),seen(6),seen(7)],disable=True):
    print(v)
    break
for x in T((8,9,10),disable=True):
    if x == 9:
        continue
    print(x)
for x in T(range(170141183460469231731687303715884105727,-170141183460469231731687303715884105728,-170141183460469231731687303715884105728),disable=True):
    print(x)
for x in T(range(0),disable=True):
    print(999)
if False:
    for x in T(range(4097),disable=True):
        print(999)
print(x)
''')
            rust=folder/'test.rs';binary=folder/('test.exe' if os.name=='nt' else 'test')
            translated=run([sys.executable,converter,path,'-o',rust],folder);assert translated.returncode==0,desc(translated)
            assert b'mod py_tqdm' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            path.unlink();actual=run([binary],folder,run_env=native_env);elapsed['native']+=1
            expected=b'seen 4\nseen -2\nseen -2\n4\n2\n0\nseen 5\nseen 6\nseen 7\n5\n8\n10\n170141183460469231731687303715884105727\n-1\n-1\n'
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
            env={**native_env,'TQDM_DISABLE':'1'};actual=run([binary],folder,run_env=env)
            assert actual.returncode!=0 and actual.stdout==b'seen 4\nseen -2\nseen -2\n' and b'no TQDM_ environment overrides' in actual.stderr,desc(actual)
        check('tqdm: exact disabled iteration, eager once-only values and lazy loops, aliases and i128 ranges',tqdm_native_smoke)
        for statement in (
            'for x in T([1]):\n    pass','for x in T([1],disable=False):\n    pass','for x in T([1],disable=1):\n    pass',
            'for x in T([1],disable=True,total=1):\n    pass','for x in T(iterable=[1],disable=True):\n    pass','for x in T(*[[1]],disable=True):\n    pass','for x in T([1],**{}):\n    pass',
            'for x in T([True],disable=True):\n    pass','for x in T([1.0],disable=True):\n    pass','for x in T(["x"],disable=True):\n    pass','for x in T([*[]],disable=True):\n    pass',
            'for x in T({1,2},disable=True):\n    pass','for x in T("x",disable=True):\n    pass','for x in T(b"x",disable=True):\n    pass','for x in T([1 for i in range(2)],disable=True):\n    pass',
            'for x in T(range(),disable=True):\n    pass','for x in T(range(1,2,3,4),disable=True):\n    pass','for x in T(range(stop=2),disable=True):\n    pass','for x in T(range(True),disable=True):\n    pass','for x in T(range(*[2]),disable=True):\n    pass',
            'for x in T([1],disable=True):\n    pass\nelse:\n    pass','for a,b in T([1],disable=True):\n    pass','obj=T([1],disable=True)','print(T([1],disable=True))','T([1],disable=True)','T([1],disable=True).close()',
            'from tqdm import trange','from tqdm import *','from tqdm.auto import tqdm','import tqdm as print','from tqdm import tqdm as __annotations__',
            'for x in T([open("MUST_NOT_EXIST","w")],disable=True):\n    pass','for x in T('+repr([1]*4097)+',disable=True):\n    pass',
        ):
            check('tqdm: atomic reject '+statement[:140],rejection,tqdm_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('tqdm: named iterable rejected',rejection,tqdm_prefix+'a=[1,2]\nfor x in T(a,disable=True):\n    pass\n',line=4)
        check('tqdm: dynamic flag rejected',rejection,tqdm_prefix+'flag=True\nfor x in T([1],disable=flag):\n    pass\n',line=4)
        check('tqdm: shadowed builtins rejected',rejection,tqdm_prefix+'__builtins__=1\nfor x in T(range(2),disable=True):\n    pass\n',line=4)
        check('tqdm: range cap',runtime_reject,tqdm_prefix+'for x in T(range(4097),disable=True):\n    print(x)\n',3,b'limits iterable length to 4096')
        check('tqdm: descending range cap',runtime_reject,tqdm_prefix+'for x in T(range(4097,0,-1),disable=True):\n    print(x)\n',3,b'limits iterable length to 4096')
        check('tqdm: zero step',runtime_reject,tqdm_prefix+'for x in T(range(1,2,0),disable=True):\n    print(x)\n',3,b'ValueError: range() arg 3 must not be zero')
        def tqdm_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(tqdm_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_tqdm' not in b.stdout
        check('tqdm: unused import changes no generated code',tqdm_lazy)
        munch_prefix='from munch import Munch as D\nimport munch as A\n'
        def munch_native_smoke():
            folder,path=case(munch_prefix+'''def value(n: int) -> int:
    print("value", n)
    return n
print(D({"a":value(1), "b":value(2), "a":value(3)}).a)
print(A.Munch({"x":-170141183460469231731687303715884105728}).x)
print(D({"x":+170141183460469231731687303715884105727}).x)
a=D({"a":D({"x":value(4)}).x,"b":value(5)}).a
alias=a
a=8
print(alias,a)
print(D({BOUND_PAIRS}).a)
print(D({LONG_KEY:42}).LONG_ATTR)
print(False and bool(D({"a":1//0}).a))
print(True or bool(D({"a":1//0}).a))
print(False and bool(D({}).missing))
'''.replace('BOUND_PAIRS',','.join(f'"a":{i}' for i in range(4096))).replace('LONG_KEY',repr('a'*64)).replace('LONG_ATTR','a'*64))
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_munch' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'value 1\nvalue 2\nvalue 3\n3\n-170141183460469231731687303715884105728\n170141183460469231731687303715884105727\nvalue 4\nvalue 5\n4 8\n4095\n42\nFalse\nTrue\nFalse\n',desc(got)
        check('munch: native projection, all value evaluation, last duplicate, scalar and caps',munch_native_smoke)
        for statement in (
            'stored=D({"a":1})','print(D)','D({"a":1})','print(D().a)',
            'print(D({"a":1},{"b":2}).a)','print(D(a=1).a)','print(D(*[{"a":1}]).a)',
            'print(D({"a":1},**{}).a)','print(D({**{"a":1}}).a)','print(D([("a",1)]).a)',
            'print(D({1:2}).a)','print(D({"a":True}).a)','print(D({"a":"b"}).a)',
            'print(D({"a":1.0}).a)','print(D({"a":[1]}).a)','print(D({"a":{"b":2}}).a)',
            'print(D({"a":1})["a"])','D({"a":1}).a=2',
            'del D({"a":1}).a','D({"a":1}).a()','print(D({"a":1}).__class__)',
            'print(D({"a":1,"__parent":2}).a)','print(D({"a":1,"é":2}).a)',
            'print(D({"a":1,"class":2}).a)','print(D({"a":1,"keys":2}).a)',
            'print(D({"get":1}).get)','print(D({"fromDict":1}).fromDict)',
            'print(D({"a":1,"_a":2}).a)','print(D({"a":1,"a-b":2}).a)',
            'print(D({"a":1,"'+'a'*65+'":2}).a)',
            'from munch import *','from munch import other','from munch.munch import Munch',
            'import munch as print','from munch import Munch as __annotations__',
            'D=2','D(open("MUST_NOT_EXIST","w")).a',
            'print(D({'+','.join('"a":1' for _ in range(4097))+'}).a)',
        ):
            check('munch: atomic reject '+statement[:90],rejection,munch_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('munch: dynamic key rejected',rejection,munch_prefix+'k="a"\nprint(D({k:1}).a)\n',line=4)
        check('munch: unselected value division by zero',runtime_reject,munch_prefix+'print(D({"a":1,"b":1//0}).a)\n',3,b'division by zero')
        check('munch: overwritten value division by zero',runtime_reject,munch_prefix+'print(D({"a":1//0,"a":2}).a)\n',3,b'division by zero')
        check('munch: missing field on empty display',runtime_reject,munch_prefix+'print(D({}).missing)\n',3,b'AttributeError: missing')
        check('munch: missing field on nonempty display',runtime_reject,munch_prefix+'print(D({"a":1}).missing)\n',3,b'AttributeError: missing')
        check('munch: missing field evaluates values first',runtime_reject,munch_prefix+'print(D({"a":1//0}).missing)\n',3,b'division by zero')
        def munch_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(munch_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_munch' not in b.stdout
        check('munch: unused imports change no generated code',munch_lazy)
        addict_prefix='from addict import Dict as D\nimport addict as A\n'
        def addict_native_smoke():
            folder,path=case(addict_prefix+'''def value(n: int) -> int:
    print("value", n)
    return n
print(D({"a":value(1), "b":value(2), "a":value(3)}).a)
print(A.Dict({"x":-170141183460469231731687303715884105728}).x)
print(D({"x":+170141183460469231731687303715884105727}).x)
a=D({"a":D({"x":value(4)}).x,"b":value(5)}).a
alias=a
a=8
print(alias,a)
print(D({BOUND_PAIRS}).a)
print(D({LONG_KEY:42}).LONG_ATTR)
print(False and bool(D({"a":1//0}).a))
print(True or bool(D({"a":1//0}).a))
'''.replace('BOUND_PAIRS',','.join(f'"a":{i}' for i in range(4096))).replace('LONG_KEY',repr('a'*64)).replace('LONG_ATTR','a'*64))
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_addict' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'value 1\nvalue 2\nvalue 3\n3\n-170141183460469231731687303715884105728\n170141183460469231731687303715884105727\nvalue 4\nvalue 5\n4 8\n4095\n42\nFalse\nTrue\n',desc(got)
        check('addict: native projection, all value evaluation, last duplicate, scalar and caps',addict_native_smoke)
        for statement in (
            'stored=D({"a":1})','print(D)','D({"a":1})','print(D().a)','print(D({}).a)',
            'print(D({"a":1},{"b":2}).a)','print(D(a=1).a)','print(D(*[{"a":1}]).a)',
            'print(D({"a":1},**{}).a)','print(D({**{"a":1}}).a)','print(D([("a",1)]).a)',
            'print(D({1:2}).a)','print(D({"a":True}).a)','print(D({"a":"b"}).a)',
            'print(D({"a":1.0}).a)','print(D({"a":[1]}).a)','print(D({"a":{"b":2}}).a)',
            'print(D({"a":1}).b)','print(D({"a":1})["a"])','D({"a":1}).a=2',
            'del D({"a":1}).a','D({"a":1}).a()','print(D({"a":1}).__class__)',
            'print(D({"a":1,"__parent":2}).a)','print(D({"a":1,"é":2}).a)',
            'print(D({"a":1,"class":2}).a)','print(D({"a":1,"keys":2}).a)',
            'print(D({"get":1}).get)','print(D({"freeze":1}).freeze)',
            'print(D({"a":1,"_a":2}).a)','print(D({"a":1,"a-b":2}).a)',
            'print(D({"a":1,"'+'a'*65+'":2}).a)',
            'from addict import *','from addict import other','from addict.addict import Dict',
            'import addict as print','from addict import Dict as __annotations__',
            'D=2','D(open("MUST_NOT_EXIST","w")).a',
            'print(D({'+','.join('"a":1' for _ in range(4097))+'}).a)',
        ):
            check('addict: atomic reject '+statement[:90],rejection,addict_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('addict: dynamic key rejected',rejection,addict_prefix+'k="a"\nprint(D({k:1}).a)\n',line=4)
        check('addict: unselected value division by zero',runtime_reject,addict_prefix+'print(D({"a":1,"b":1//0}).a)\n',3,b'division by zero')
        check('addict: overwritten value division by zero',runtime_reject,addict_prefix+'print(D({"a":1//0,"a":2}).a)\n',3,b'division by zero')
        def addict_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(addict_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_addict' not in b.stdout
        check('addict: unused imports change no generated code',addict_lazy)
        pendulum_prefix='import pendulum as P\nfrom pendulum import date as D\n'
        def pendulum_native_smoke():
            folder,path=case(pendulum_prefix+'''def value(n: int) -> int:
    print("value", n)
    return n
print(D(value(2024),value(2),value(28)).add(days=value(2)).isoformat())
print(P.date(1,1,1).add(days=3652058).isoformat())
print(D(9999,12,31).add(days=-3652058).isoformat())
print(D(1900,3,1).add(days=-1).isoformat())
print(D(2000,3,1).add(days=-1).isoformat())
print(D(2024,12,31).add(days=1).isoformat())
print(D(2024,2,29).add(days=0).isoformat())
print(False and bool(D(value(0),1,1).add(days=1).isoformat()))
print(True or bool(D(value(0),1,1).add(days=1).isoformat()))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_pendulum' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'value 2024\nvalue 2\nvalue 28\nvalue 2\n2024-03-01\n9999-12-31\n0001-01-01\n1900-02-28\n2000-02-29\n2025-01-01\n2024-02-29\nFalse\nTrue\n',desc(got)
        check('pendulum: native calendar arithmetic and evaluation order',pendulum_native_smoke)
        for statement in (
            'stored=D(2024,1,1)','stored=D(2024,1,1).add(days=1)','print(D)','D()',
            'D(True,1,1).add(days=0).isoformat()','D(2024,True,1).add(days=0).isoformat()',
            'D(2024,1,True).add(days=0).isoformat()','D(2024,1,1).add(days=True).isoformat()',
            'D(2024.0,1,1).add(days=0).isoformat()','D(2024,1,1).add(days=1.5).isoformat()',
            'D(year=2024,month=1,day=1).add(days=1).isoformat()',
            'D(2024,1,1).add(1).isoformat()','D(2024,1,1).add().isoformat()',
            'D(2024,1,1).add(days=1,months=1).isoformat()','D(2024,1,1).add(months=1).isoformat()',
            'D(2024,1,1).subtract(days=1).isoformat()','D(2024,1,1).isoformat()',
            'D(2024,1,1).add(days=1).to_date_string()','D(2024,1,1).add(days=1).isoformat("x")',
            'D(2024,1,1).add(days=1).isoformat(timespec="x")','D(2024,1,1).add(days=1).year',
            'D(2024,1,1).add(days=1).isoformat','D(*[2024,1,1]).add(days=1).isoformat()',
            'D(2024,1,1).add(**{}).isoformat()','D(2024,1,1).add(days=1).isoformat(*[])',
            'P.now()','from pendulum import *','from pendulum import Date',
            'from pendulum.date import Date','import pendulum as print','D=2',
            'D(open("MUST_NOT_EXIST","w"),1,1).add(days=1).isoformat()',
        ):
            check('pendulum: atomic reject '+statement[:90],rejection,pendulum_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        for case_args,token in (
            ((0,1,1,1),b'ValueError: year 0 is out of range'),
            ((10000,1,1,1),b'ValueError: year 10000 is out of range'),
            ((2024,13,1,1),b'ValueError: month must be in 1..12'),
            ((2024,0,1,1),b'ValueError: month must be in 1..12'),
            ((1900,2,29,1),b'ValueError: day is out of range for month'),
            ((2024,1,0,1),b'ValueError: day is out of range for month'),
            ((1,1,1,-1),b'OverflowError: date value out of range'),
            ((9999,12,31,1),b'OverflowError: date value out of range'),
            ((1,1,1,1000000000),b'OverflowError: days=1000000000; must have magnitude <= 999999999'),
            ((1,1,1,-1000000000),b'OverflowError: days=-1000000000; must have magnitude <= 999999999'),
            ((1,1,1,2147483648),b'OverflowError: Python int too large to convert to C int'),
            ((4294967296,1,1,0),b'OverflowError: signed integer is greater than maximum'),
            ((1,-4294967296,1,0),b'OverflowError: signed integer is less than minimum'),
            ((1,1,2**64,0),b'OverflowError: Python int too large to convert to C long'),
        ):
            y,m,d,n=case_args
            check('pendulum: diagnostic '+str(case_args),runtime_reject,pendulum_prefix+f'print(D({y},{m},{d}).add(days={n}).isoformat())\n',3,token)
        check('pendulum: validate constructor before days evaluation',runtime_reject,pendulum_prefix+'print(D(0,1,1).add(days=1//0).isoformat())\n',3,b'ValueError: year 0 is out of range')
        def pendulum_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(pendulum_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_pendulum' not in b.stdout
        check('pendulum: unused imports change no generated code',pendulum_lazy)
        dateparser_prefix='import dateparser as DP\nfrom dateparser import parse as D\n'
        def dateparser_native_smoke():
            folder,path=case(dateparser_prefix+'''def date(s: str)->str:
    print("value",s)
    return s
print(D(date("2024-02-29"), languages=["en"]).isoformat())
print(DP.parse("0001-01-01", languages=["en"]).isoformat())
print(D("9999-12-31", languages=["en"]).isoformat())
print(D("2000-02-29", languages=["en"]).isoformat())
print(False and bool(D(date("invalid"), languages=["en"]).isoformat()))
print(True or bool(D(date("invalid"), languages=["en"]).isoformat()))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_dateparser' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'value 2024-02-29\n2024-02-29T00:00:00\n0001-01-01T00:00:00\n9999-12-31T00:00:00\n2000-02-29T00:00:00\nFalse\nTrue\n',desc(got)
        check('dateparser: native valid Gregorian complete dates',dateparser_native_smoke)
        for statement in (
            'stored=D("2024-01-01",languages=["en"])','print(D)','D()',
            'D(1,languages=["en"]).isoformat()','D(True,languages=["en"]).isoformat()',
            'D(b"2024-01-01",languages=["en"]).isoformat()','D("2024-01-02").isoformat()',
            'D("2024-01-02",languages=["ru"]).isoformat()','D("2024-01-02",languages=["en","es"]).isoformat()',
            'D("2024-01-02",languages=("en",)).isoformat()','D("2024-01-02",languages="en").isoformat()',
            'D("2024-01-02",languages=[]).isoformat()','D("2024-01-02",languages=["en"],settings={}).isoformat()',
            'D("2024-01-02",languages=["en"],date_formats=["%Y-%m-%d"]).isoformat()',
            'D(*["2024-01-02"],languages=["en"]).isoformat()','D("2024-01-02",**{"languages":["en"]}).isoformat()',
            'D("2024-01-02",languages=["en"]).isoformat(" ")',
            'D("2024-01-02",languages=["en"]).strftime("%Y")','D("2024-01-02",languages=["en"]).year',
            'D("2024-01-02",languages=["en"]).isoformat','from dateparser import *',
            'from dateparser import DateDataParser','from dateparser.search import search_dates',
            'import dateparser as print','from dateparser import parse as __annotations__',
            'D=2','D(open("MUST_NOT_EXIST","w"),languages=["en"]).isoformat()',
        ):
            check('dateparser: atomic reject '+statement[:90],rejection,dateparser_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        for s in ('0000-01-01','2024-00-01','2024-13-01','2024-01-00','2023-02-29',
                  '1900-02-29','2024-04-31','2024-12-32','20240101','2024-01',
                  '2024-W01-1','2024-001','2024','２０２４-01-01','2024-01-01\x00',
                  '2024-01-01\n','yesterday'):
            check('dateparser: reject date '+repr(s),runtime_reject,dateparser_prefix+f'print(D({s!r},languages=["en"]).isoformat())\n',3,b'in supported subset')
        def dateparser_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(dateparser_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_dateparser' not in b.stdout
        check('dateparser: unused imports change no generated code',dateparser_lazy)
        isodate_prefix='import isodate as I\nfrom isodate import parse_date as D\n'
        def isodate_native_smoke():
            folder,path=case(isodate_prefix+'''def date(s: str)->str:
    print("value",s)
    return s
print(D(date("2024-02-29")).isoformat())
print(I.parse_date("0001-01-01").isoformat())
print(D("9999-12-31").isoformat())
print(D("2024-00-31").isoformat())
print(D("2000-02-29").isoformat())
print(False and bool(D(date("invalid")).isoformat()))
print(True or bool(D(date("invalid")).isoformat()))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_isodate' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'value 2024-02-29\n2024-02-29\n0001-01-01\n9999-12-31\n2024-01-31\n2000-02-29\nFalse\nTrue\n',desc(got)
        check('isodate: native complete date parsing and default January',isodate_native_smoke)
        for statement in (
            'stored=D("2024-01-01")','print(D)','D()','D(1).isoformat()',
            'D(True).isoformat()','D(b"2024-01-01").isoformat()','D("2024", 4).isoformat()',
            'D("2024", defaultmonth=1).isoformat()','D(*["2024"]).isoformat()','D("2024",**{}).isoformat()',
            'D("2024").isoformat(" ")','D("2024").isoformat(timespec="seconds")','D("2024").strftime("%Y")',
            'D("2024").year','D("2024").isoformat','I.parse_datetime("2024-01-01T00:00:00Z")',
            'from isodate import *','from isodate import date_isoformat','from isodate.isodates import parse_date',
            'import isodate as print','from isodate import parse_date as __annotations__',
            'D=2','D(open("MUST_NOT_EXIST","w")).isoformat()',
        ):
            check('isodate: atomic reject '+statement[:90],rejection,isodate_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        for s,token in (
            ('0000-01-01',b'ValueError: year 0 is out of range'),
            ('0000-99-00',b'ValueError: year 0 is out of range'),
            ('2024-13-01',b'ValueError: month must be in 1..12'),
            ('2024-99-00',b'ValueError: month must be in 1..12'),
            ('2024-01-00',b'ValueError: day is out of range for month'),
            ('2024-00-00',b'ValueError: day is out of range for month'),
            ('2023-02-29',b'ValueError: day is out of range for month'),
            ('1900-02-29',b'ValueError: day is out of range for month'),
            ('2024-04-31',b'ValueError: day is out of range for month'),
            ('20240101',b'in supported subset'),('2024-W01-1',b'in supported subset'),
            ('2024-001',b'in supported subset'),('2024',b'in supported subset'),
            ('２０２４-01-01',b'in supported subset'),('2024-01-01\x00',b'in supported subset'),
        ):
            check('isodate: reject date '+repr(s),runtime_reject,isodate_prefix+f'print(D({s!r}).isoformat())\n',3,token)
        def isodate_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(isodate_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_isodate' not in b.stdout
        check('isodate: unused imports change no generated code',isodate_lazy)
        arrow_prefix='import arrow as A\nfrom arrow import get as G\n'
        def arrow_native_smoke():
            folder,path=case(arrow_prefix+'''def timestamp(s: str) -> str:
    print("value", s)
    return s
print(G(timestamp("2024-02-29T24:00:00Z")).isoformat())
print(A.get("0001-01-01T00:00:00+00:00").isoformat())
print(G("9999-12-31T23:59:59.999999Z").isoformat())
print(G("2024-02-29T12:23:34.1Z").isoformat())
print(G("2024-02-29T12:23:34.000000+00:00").isoformat())
print(False and bool(G(timestamp("invalid")).isoformat()))
print(True or bool(G(timestamp("invalid")).isoformat()))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_arrow' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'value 2024-02-29T24:00:00Z\n2024-03-01T00:00:00+00:00\n0001-01-01T00:00:00+00:00\n9999-12-31T23:59:59.999999+00:00\n2024-02-29T12:23:34.100000+00:00\n2024-02-29T12:23:34+00:00\nFalse\nTrue\n',desc(got)
        check('arrow: UTC timestamp native formatting and midnight rollover',arrow_native_smoke)
        for statement in (
            'stored=G("2024-01-01T00:00:00Z")','print(G)','G()','G(1).isoformat()',
            'G(True).isoformat()','G(b"2024-01-01").isoformat()','G("2024", "YYYY").isoformat()',
            'G("2024",tzinfo="UTC").isoformat()','G(*["2024"]).isoformat()','G("2024",**{}).isoformat()',
            'G("2024").isoformat(" ")','G("2024").isoformat(timespec="seconds")','G("2024").format()',
            'G("2024").datetime','G("2024").isoformat','A.now()','A.utcnow()',
            'from arrow import *','from arrow import Arrow','from arrow.api import get',
            'import arrow as print','from arrow import get as __annotations__',
            'G=2','G(open("MUST_NOT_EXIST","w")).isoformat()',
        ):
            check('arrow: atomic reject '+statement[:90],rejection,arrow_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        for s,token in (
            ('0000-01-01T00:00:00Z',b'ValueError: year 0 is out of range'),
            ('2024-13-01T00:00:00Z',b'ValueError: month must be in 1..12'),
            ('2023-02-29T00:00:00Z',b'ValueError: day is out of range for month'),
            ('2024-01-01T25:00:00Z',b'ValueError: hour must be in 0..23'),
            ('2024-01-01T00:60:00Z',b'ValueError: minute must be in 0..59'),
            ('2024-01-01T00:00:60Z',b'ValueError: second must be in 0..59'),
            ('2024-01-01T24:01:00Z',b'ParserError: Midnight at the end of day must not contain minutes'),
            ('2024-01-01T24:00:01Z',b'ParserError: Midnight at the end of day must not contain seconds'),
            ('2024-01-01T24:00:00.1Z',b'ParserError: Midnight at the end of day must not contain microseconds'),
            ('9999-12-31T24:00:00Z',b'OverflowError: date value out of range'),
            ('2024-01-01T00:00:00+01:00',b'in supported subset'),
            ('2024-01-01T00:00:00.1234567Z',b'in supported subset'),
            ('2024-01-01',b'in supported subset'),
            ('2024-01-01 00:00:00Z',b'in supported subset'),
            ('2024-01-01T00:00:00z',b'in supported subset'),
            ('２０２４-01-01T00:00:00Z',b'in supported subset'),
        ):
            check('arrow: reject timestamp '+s,runtime_reject,arrow_prefix+f'print(G({s!r}).isoformat())\n',3,token)
        def arrow_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(arrow_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_arrow' not in b.stdout
        check('arrow: unused imports change no generated code',arrow_lazy)
        iso8601_prefix='import iso8601 as I\nfrom iso8601 import parse_date as P\n'
        def iso8601_native_smoke():
            folder,path=case(iso8601_prefix+'''def timestamp(s: str) -> str:
    print("seen", s)
    return s
print(P(timestamp("2024-02-29T23:59:59Z")).isoformat())
print(I.parse_date("0001-01-01T00:00:00+00:00").isoformat())
print(P("9999-12-31T23:59:59.999999Z").isoformat())
print(P("2024-02-29T12:23:34.1Z").isoformat())
print(P("2024-02-29T12:23:34.000000+00:00").isoformat())
print(False and bool(P(timestamp("invalid")).isoformat()))
print(True or bool(P(timestamp("invalid")).isoformat()))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_iso8601' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'seen 2024-02-29T23:59:59Z\n2024-02-29T23:59:59+00:00\n0001-01-01T00:00:00+00:00\n9999-12-31T23:59:59.999999+00:00\n2024-02-29T12:23:34.100000+00:00\n2024-02-29T12:23:34+00:00\nFalse\nTrue\n',desc(got)
        check('iso8601: UTC timestamp native projection',iso8601_native_smoke)
        for statement in (
            'stored=P("2024-01-01T00:00:00Z")',
            'print(P)',
            'P()',
            'P(1).isoformat()',
            'P(True).isoformat()',
            'P(b"2024").isoformat()',
            'P("2024", None).isoformat()',
            'P("2024",default_timezone=None).isoformat()',
            'P(datestring="2024").isoformat()',
            'P(*["2024"]).isoformat()',
            'P("2024",**{}).isoformat()',
            'P("2024").isoformat(" ")',
            'P("2024").isoformat(timespec="seconds")',
            'P("2024").strftime("%Y")',
            'P("2024").year',
            'P("2024").isoformat',
            'I.is_iso8601("2024")',
            'I.UTC',
            'from iso8601 import *',
            'from iso8601 import UTC',
            'from iso8601.iso8601 import parse_date',
            'import iso8601 as print',
            'from iso8601 import parse_date as __annotations__',
            'P=2',
            'P(open("MUST_NOT_EXIST","w")).isoformat()',
            'P(None).isoformat()',
            'P("2024").isoformat(*[])',
        ):
            check('iso8601: atomic reject '+statement[:90],rejection,iso8601_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        for s,token in (
            ('0000-00-00T99:99:99Z', b'ParseError: year 0 is out of range'),
            ('2024-00-01T00:00:00Z', b'ParseError: month must be in 1..12'),
            ('2024-13-01T00:00:00Z', b'ParseError: month must be in 1..12'),
            ('2024-02-00T00:00:00Z', b'ParseError: day is out of range for month'),
            ('2023-02-29T00:00:00Z', b'ParseError: day is out of range for month'),
            ('1900-02-29T00:00:00Z', b'ParseError: day is out of range for month'),
            ('2024-04-31T00:00:00Z', b'ParseError: day is out of range for month'),
            ('2024-01-01T24:00:00Z', b'ParseError: hour must be in 0..23'),
            ('9999-12-31T24:00:00+00:00', b'ParseError: hour must be in 0..23'),
            ('2024-01-01T99:99:99Z', b'ParseError: hour must be in 0..23'),
            ('2024-01-01T00:60:99Z', b'ParseError: minute must be in 0..59'),
            ('2024-01-01T00:00:60Z', b'ParseError: second must be in 0..59'),
            ('', b'in supported subset'),
            ('2024-01-01', b'in supported subset'),
            ('2024-01-01T00:00:00', b'in supported subset'),
            ('2024-01-01T00:00:00+01:00', b'in supported subset'),
            ('2024-01-01 00:00:00Z', b'in supported subset'),
            ('2024-01-01T00:00:00.1234567Z', b'in supported subset'),
            ('2024-01-01T00:00:00.Z', b'in supported subset'),
            ('2024-01-01T00:00:00z', b'in supported subset'),
            ('２０２４-01-01T00:00:00Z', b'in supported subset'),
            ('2024-01-01T00:00:00Z\x00', b'in supported subset'),
            ('2024-01-01T00:00:00Z\n', b'in supported subset'),
            ('2024-01-01T00:00:00-00:00', b'in supported subset'),
            ('2024-01-01T00:00:00+0000', b'in supported subset'),
            ('2024-01-01T00:00:00,1Z', b'in supported subset'),
            ('2024-1-01T00:00:00Z', b'in supported subset'),
            ('2024-01-01T00:00:0Z', b'in supported subset'),
        ):
            check('iso8601: reject timestamp '+repr(s),runtime_reject,iso8601_prefix+f'print(P({s!r}).isoformat())\n',3,token)
        def iso8601_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(iso8601_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_iso8601' not in b.stdout
        check('iso8601: unused imports change no generated code',iso8601_lazy)
        pytz_prefix='import pytz as P\nfrom pytz import timezone as T\nfrom datetime import datetime as D\n'
        def pytz_native_smoke():
            folder,path=case(pytz_prefix+'''print(P.timezone('UTC').localize(D(2024,2,29,1,2,3,4)).isoformat())
print(T('UTC').localize(D(1,1,1)).isoformat())
print(T('UTC').localize(D(9999,12,31,23,59,59,999999)).isoformat())
print(T('UTC').localize(D(2000,2,29,12)).isoformat())
print(T('UTC').localize(D(1900,2,28,12,34)).isoformat())
print(T('UTC').localize(D(2020,1,2,3,4,5)).isoformat())
print(False and bool(T('UTC').localize(D(0,0,0)).isoformat()))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_pytz' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'2024-02-29T01:02:03.000004+00:00\n0001-01-01T00:00:00+00:00\n9999-12-31T23:59:59.999999+00:00\n2000-02-29T12:00:00+00:00\n1900-02-28T12:34:00+00:00\n2020-01-02T03:04:05+00:00\nFalse\n',desc(got)
        check('pytz: native UTC localize and default isoformat',pytz_native_smoke)
        for statement in (
            'stored=T("UTC")',
            'stored=T("UTC").localize(D(2024,1,1))',
            'T("GMT").localize(D(2024,1,1)).isoformat()',
            'T("utc").localize(D(2024,1,1)).isoformat()',
            'T(zone="UTC").localize(D(2024,1,1)).isoformat()',
            'T("UTC",None).localize(D(2024,1,1)).isoformat()',
            'T(*["UTC"]).localize(D(2024,1,1)).isoformat()',
            'T("UTC").localize(D(2024,1,1),is_dst=False).isoformat()',
            'T("UTC").localize(dt=D(2024,1,1)).isoformat()',
            'T("UTC").localize(D(2024,1,1,None)).isoformat()',
            'T("UTC").localize(D(2024,1)).isoformat()',
            'T("UTC").localize(D(2024,1,1,0,0,0,0,None)).isoformat()',
            'T("UTC").localize(D(2024,1,1,tzinfo=None)).isoformat()',
            'T("UTC").localize(D(2024,1,1,fold=0)).isoformat()',
            'T("UTC").localize(D(2024,1,1,True)).isoformat()',
            'T("UTC").localize(D(2024,1,1,1.0)).isoformat()',
            'T("UTC").localize(D(2024,1,1,1+1)).isoformat()',
            'T("UTC").localize(D(2147483648,1,1)).isoformat()',
            'T("UTC").localize(D(*[2024,1,1])).isoformat()',
            'T("UTC").localize(D(2024,1,1,**{})).isoformat()',
            'T("UTC").localize("2024").isoformat()',
            'T("UTC").localize(D(2024,1,1)).isoformat(" ")',
            'T("UTC").localize(D(2024,1,1)).isoformat(timespec="seconds")',
            'T("UTC").localize(D(2024,1,1)).strftime("%Y")',
            'T("UTC").localize(D(2024,1,1)).isoformat',
            'P.UTC',
            'from pytz import *',
            'from pytz import UTC',
            'import pytz as print',
            'from pytz import timezone as __annotations__',
            'T=2',
            'T("UTC").localize(open("MUST_NOT_EXIST","w")).isoformat()',
        ):
            check('pytz: atomic reject '+statement[:110],rejection,pytz_prefix+statement+'\n',line=4,marker='MUST_NOT_EXIST')
        for pytz_fields,token in (
            ((0,13,0,24,60,60,1000000),b'ValueError: year 0 is out of range'),
            ((10000,1,1),b'ValueError: year 10000 is out of range'),
            ((-2147483648,1,1),b'ValueError: year -2147483648 is out of range'),
            ((2024,0,1),b'ValueError: month must be in 1..12'),
            ((2024,13,1),b'ValueError: month must be in 1..12'),
            ((2024,2,0),b'ValueError: day is out of range for month'),
            ((1900,2,29),b'ValueError: day is out of range for month'),
            ((2024,4,31),b'ValueError: day is out of range for month'),
            ((2024,2,29,24,60,60,1000000),b'ValueError: hour must be in 0..23'),
            ((2024,2,29,0,60,60,1000000),b'ValueError: minute must be in 0..59'),
            ((2024,2,29,0,0,60,1000000),b'ValueError: second must be in 0..59'),
            ((2024,2,29,0,0,0,1000000),b'ValueError: microsecond must be in 0..999999'),
            ((2024,2,29,0,0,0,-1),b'ValueError: microsecond must be in 0..999999'),
        ):
            check('pytz: reject invalid datetime '+repr(pytz_fields),runtime_reject,pytz_prefix+f'print(T("UTC").localize(D{pytz_fields!r}).isoformat())\n',4,token)
        def pytz_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(pytz_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_pytz' not in b.stdout
        check('pytz: unused imports change no generated code',pytz_lazy)
        shim_prefix='import pytz_deprecation_shim as S\nfrom datetime import datetime as D, UTC, timezone as TZ\n'
        def shim_native_smoke():
            folder,path=case(shim_prefix+'''from pytz_deprecation_shim import timezone as T
a=S.timezone('UTC').utcoffset(None)
b=T('UTC').utcoffset(D(2000,2,29,tzinfo=TZ.utc,fold=1))
print(a, str(b), a.days, a.seconds, a.microseconds, a.total_seconds(), bool(a), not a, a==b, a!=b)
print(T('UTC').utcoffset(D(1,1,1)))
print(T('UTC').utcoffset(D(9999,12,31,23,59,59,999999,tzinfo=UTC)))
print(False and bool(T('UTC').utcoffset(D(0,1,1))))
print(True or bool(T('UTC').utcoffset(D(0,1,1))))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_zoneinfo' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'0:00:00 0:00:00 0 0 0 0.0 False True True False\n0:00:00\n0:00:00\nFalse\nTrue\n',desc(got)
        check('pytz_deprecation_shim: zero UTC offset native projection',shim_native_smoke)
        for expression, error in (
            ('D(0,1,1)', b'ValueError: year 0 is out of range'),
            ('D(2024,13,1)', b'ValueError: month must be in 1..12'),
            ('D(1900,2,29)', b'ValueError: day is out of range for month'),
            ('D(2024,1,1,24)', b'ValueError: hour must be in 0..23'),
            ('D(2024,1,1,0,60)', b'ValueError: minute must be in 0..59'),
            ('D(2024,1,1,0,0,60)', b'ValueError: second must be in 0..59'),
            ('D(2024,1,1,0,0,0,1000000)', b'ValueError: microsecond must be in 0..999999'),
            ('D(2024,1,1,fold=2)', b'ValueError: fold must be either 0 or 1'),
        ):
            check(f'pytz_deprecation_shim: runtime validation {expression}',runtime_reject,
                  shim_prefix+f'print(S.timezone("UTC").utcoffset({expression}))\n',3,error)
        for expression in (
            "S.timezone('UTC')", "S.timezone()", "S.timezone(key='UTC').utcoffset(None)",
            "S.timezone('GMT').utcoffset(None)", "S.timezone('Europe/Paris').utcoffset(None)",
            "S.timezone('U'+'TC').utcoffset(None)", "S.timezone('UTC').utcoffset()",
            "S.timezone('UTC').utcoffset(dt=None)", "S.timezone('UTC').utcoffset(3)",
            "S.timezone('UTC').utcoffset(D(2024,2,True))",
            "S.timezone('UTC').utcoffset(D(1,1,1,fold=1+0))",
            "S.timezone('UTC').utcoffset(D(1,1,1,tzinfo=TZ))",
            "S.timezone('UTC').utcoffset(D(1,1,1,0,0,0,0,UTC))",
            "S.timezone('UTC').utcoffset(D(9999999999,1,1))",
            "S.timezone('UTC').utcoffset(D(1,1,1,day=1))",
            "S.timezone('UTC').utcoffset(D(1,1))",
            "S.timezone('UTC').utcoffset(D(1,1,1,foo=0))",
            "S.timezone('UTC').dst(None)", "S.timezone('UTC').key",
            "S.timezone('UTC').utcoffset(None).total_seconds(0)",
            "S.timezone('UTC').utcoffset(None).foo",
            "S.timezone('UTC').utcoffset(None)[0]",
            "S.timezone('UTC').utcoffset(None) + 1",
        ):
            check(f'pytz_deprecation_shim: reject {expression}',rejection,shim_prefix+f'print({expression})\n',line=3)
        for statement in (
            'from pytz_deprecation_shim import *','from pytz_deprecation_shim import UTC',
            'from pytz_deprecation_shim import timezone as print','import pytz_deprecation_shim as __builtins__',
        ):
            check(f'pytz_deprecation_shim: reject import {statement}',rejection,statement+'\n',line=1)
        check('pytz_deprecation_shim: reject replacement annotation mapping',rejection,
              shim_prefix+"__annotations__=S.timezone('UTC').utcoffset(None)\n",line=3)
        tzdata_prefix='import tzdata as Z\nfrom importlib.resources import files as F\n'
        def tzdata_native_smoke():
            folder,path=case('''import importlib.resources
import importlib.resources as R
from importlib import resources as S
from importlib.resources import files as F
import tzdata as Z
a=importlib.resources.files(Z).joinpath('zoneinfo/UTC').read_bytes()
print(a, len(a), bool(a))
print(a==R.files(Z).joinpath('zoneinfo/UTC').read_bytes())
print(a==S.files(Z).joinpath('zoneinfo/UTC').read_bytes())
print(a==F(Z).joinpath('zoneinfo/UTC').read_bytes())
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            code=rust.read_bytes()
            assert b'mod py_tzdata' in code and b'Copyright (c) 2020, Paul Ganssle (Google)' in code and b'Copyright (c) 2026, Stan Ulbrych' in code
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b"b'TZif2\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x00TZif2\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x04\\x00\\x00\\x00\\x00\\x00\\x00UTC\\x00\\nUTC0\\n' 111 True\nTrue\nTrue\nTrue\n",desc(got)
        check('tzdata: exact 111 embedded UTC bytes and license notices',tzdata_native_smoke)
        for statement in (
            "print(Z)", "print(Z.__version__)", "print(F)", "print(F(Z))",
            "x=F(Z).joinpath('zoneinfo/UTC')",
            "print(F(Z).joinpath('zoneinfo/UTC').read_text())",
            "print(F(Z).joinpath('zoneinfo/UTC').read_bytes(1))",
            "print(F(Z).joinpath('zoneinfo/UTC').read_bytes(x=1))",
            "print(F(Z).joinpath('zoneinfo','UTC').read_bytes())",
            "print(F(Z).joinpath('zoneinfo/Etc/UTC').read_bytes())",
            "print(F(Z).joinpath('zoneinfo/../zoneinfo/UTC').read_bytes())",
            "print(F(Z).joinpath('/tmp/MUST_NOT_EXIST').read_bytes())",
            "print(F(Z).joinpath('zoneinfo/UTC'+'').read_bytes())",
            "print(F('tzdata').joinpath('zoneinfo/UTC').read_bytes())",
            "print(F(package=Z).joinpath('zoneinfo/UTC').read_bytes())",
            "print(F(Z,Z).joinpath('zoneinfo/UTC').read_bytes())",
            "F=1", "Z=1",
            "print(F(open('MUST_NOT_EXIST','w')).joinpath('zoneinfo/UTC').read_bytes())",
            "from importlib import import_module", "from importlib.resources import as_file",
            "from tzdata import __version__", "import importlib.metadata",
            "from importlib.resources import files as __builtins__",
            "print(Z.files(Z).joinpath('zoneinfo/UTC').read_bytes())",
        ):
            check('tzdata: atomic reject '+statement,rejection,tzdata_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def tzdata_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(tzdata_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_tzdata' not in b.stdout
        check('tzdata: unused imports change no generated code',tzdata_lazy)
        holidays_prefix='from holidays import country_holidays as H\n'
        def holidays_native_smoke():
            folder,path=case("""import holidays
import holidays as M
from holidays import country_holidays
from holidays import country_holidays as H
print('2024-01-01' in holidays.country_holidays('US',years=[2024]))
print('2024-02-29' not in M.country_holidays('US',years=[2024]))
print('2024-12-25' in country_holidays('US',years=[2024]))
print('2024-12-24' in H('US',years=[2024]))
print(len(H('US',years=[2024])))
""")
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            code=rust.read_bytes()
            assert b'mod py_holidays' in code and b'Copyright (c) Vacanza Team' in code
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'True\nTrue\nTrue\nFalse\n11\n',desc(got)
        check('holidays: literal US federal date membership and count',holidays_native_smoke)
        for statement in (
            "print(H)", "print(H('US',years=[2024]))", "print(H('US',years=[2024])['2024-01-01'])",
            "x=H('CA',years=[2024])", "print(len(H('US',years=[2023])))",
            "print(len(H('US',years=2024)))", "print(len(H('US',years=(2024,))))",
            "print(len(H('US',years=[2024],observed=False)))",
            "print(len(H('US',years=[2024],subdiv='CA')))",
            "print(len(H(country='US', years=[2024])))",
            "print('2023-12-31' in H('US',years=[2024]))",
            "print('2024-02-30' in H('US',years=[2024]))",
            "print('2024-01-1' in H('US',years=[2024]))",
            "print(b'2024-01-01' in H('US',years=[2024]))",
            "print('2024-01-01' in H('US',years=[2024]) in 'abc')",
            "print(H('US',years=[2024]) in 'abc')",
            "print('2024-01-01' in H('US',years=[2024], language='en_US'))",
            "print(len(H(open('MUST_NOT_EXIST','w'), years=[2024])))",
            "from holidays import US", "import holidays.countries", "from holidays import country_holidays as len",
            "H=1",
        ):
            check('holidays: atomic reject '+statement,rejection,holidays_prefix+statement+'\n',line=2,marker='MUST_NOT_EXIST')
        def holidays_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(holidays_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_holidays' not in b.stdout
        check('holidays: unused imports change no generated code',holidays_lazy)
        parsedatetime_prefix='import parsedatetime as P\nfrom parsedatetime import Calendar as C\nfrom datetime import datetime as D\n'
        def parsedatetime_native_smoke():
            folder,path=case(parsedatetime_prefix+'''def text(s: str)->str:
    print('once')
    return s
print(C().parse(text('2024-01-02'),sourceTime=D(2020,2,29,12,34,56))[1])
'''+''.join(f'print(P.Calendar().parse("2024-01-02",sourceTime=D(2020,2,29,12,34,56))[0][{i}])\n' for i in range(9))+
                '''print(C().parse('9999-12-31',sourceTime=D(1,1,1))[0][6])
print(C().parse('1000-01-01',sourceTime=D(9999,12,31))[0][7])
print(False and bool(C().parse('bad',sourceTime=D(0,0,0))[1]))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_parsedatetime' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'once\n1\n2024\n1\n2\n12\n34\n56\n5\n60\n-1\n0\n365\nFalse\n',desc(got)
        check('parsedatetime: native absolute date-only status and all numeric fields',parsedatetime_native_smoke)
        parsedatetime_call='C().parse("2024-01-02",sourceTime=D(2020,1,1))'
        for statement in (
            'stored=C()', 'stored='+parsedatetime_call, 'print('+parsedatetime_call+'[0])',
            'print('+parsedatetime_call+'[2])', 'print('+parsedatetime_call+'[True])',
            'print('+parsedatetime_call+'[-1])', 'print('+parsedatetime_call+'[0][9])',
            'print('+parsedatetime_call+'[0][-1])', 'print('+parsedatetime_call+'[0][True])',
            'print('+parsedatetime_call+'[0][1:3])', 'i=1\nprint('+parsedatetime_call+'[i])',
            'print('+parsedatetime_call+'[0].tm_year)',
            'print(C(1).parse("2024-01-02",sourceTime=D(2020,1,1))[1])',
            'print(C(version=1).parse("2024-01-02",sourceTime=D(2020,1,1))[1])',
            'print(C().parse("2024-01-02")[1])',
            'print(C().parse("2024-01-02",D(2020,1,1))[1])',
            'print(C().parse("2024-01-02",sourceTime=D(2020,1,1),version=1)[1])',
            'print(C().parse("2024-01-02",sourceTime=None)[1])',
            'print(C().parse("2024-01-02",sourceTime=D(2020,1,1,0,0,0,0))[1])',
            'print(C().parse("2024-01-02",sourceTime=D(2020,1,1,fold=0))[1])',
            'print(C().parse("2024-01-02",sourceTime=D(2020,1,True))[1])',
            'print(C().parse("2024-01-02",sourceTime=D(2020,1,1+0))[1])',
            'print(C().parse("2024-01-02",sourceTime=D(2147483648,1,1))[1])',
            'print(C().parse(1,sourceTime=D(2020,1,1))[1])',
            'print(C().parse("2024-01-02",sourceTime=open("MUST_NOT_EXIST","w"))[1])',
            'C=1', 'import parsedatetime as print', 'from parsedatetime import Calendar as __annotations__',
            'from parsedatetime import *', 'from parsedatetime import Constants',
        ):
            check('parsedatetime: atomic reject '+statement[:110],rejection,parsedatetime_prefix+statement+'\n',line=5 if '\n' in statement else 4,marker='MUST_NOT_EXIST')
        for parsedatetime_fields,token in (
            ((0,1,1),b'ValueError: year 0 is out of range'),
            ((2020,13,1),b'ValueError: month must be in 1..12'),
            ((1900,2,29),b'ValueError: day is out of range for month'),
            ((2020,2,29,24),b'ValueError: hour must be in 0..23'),
            ((2020,2,29,23,60),b'ValueError: minute must be in 0..59'),
            ((2020,2,29,23,59,-1),b'ValueError: second must be in 0..59'),
        ):
            check('parsedatetime: invalid source datetime '+repr(parsedatetime_fields),runtime_reject,parsedatetime_prefix+f'print(C().parse("2024-01-02",sourceTime=D{parsedatetime_fields!r})[1])\n',4,token)
        for msg,token in (
            ('today',b'parsedatetime subset requires strict ASCII YYYY-MM-DD'),
            ('2024-1-02',b'parsedatetime subset requires strict ASCII YYYY-MM-DD'),
            ('２０２４-01-02',b'parsedatetime subset requires strict ASCII YYYY-MM-DD'),
            ('2023-02-29',b'parsedatetime subset requires a valid Gregorian target date'),
            ('0999-12-31',b'parsedatetime subset requires a valid Gregorian target date'),
            ('2024-00-01',b'parsedatetime subset requires a valid Gregorian target date'),
        ):
            check('parsedatetime: unsupported target '+repr(msg),runtime_reject,parsedatetime_prefix+f'print(C().parse({msg!r},sourceTime=D(2020,1,1))[1])\n',4,token)
        def parsedatetime_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(parsedatetime_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_parsedatetime' not in b.stdout
        check('parsedatetime: unused imports change no generated code',parsedatetime_lazy)
        yaml_scalar_prefix='import yaml as Y\nfrom yaml import safe_load as L, safe_dump as D\n'
        def yaml_scalar_native_smoke():
            folder,path=case(yaml_scalar_prefix+'''def once(x:int)->int:
    print("once")
    return x
n=L('170141183460469231731687303715884105727')
print(n)
print(Y.safe_load('-170141183460469231731687303715884105728\\n...\\n'))
print(L('YES'))
print(L('Off\\n'))
print(D(once(-7)))
print(Y.safe_dump(L('true')))
print(D(False))
''')
            rust=folder/'test.rs'; binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_yaml_scalar' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'170141183460469231731687303715884105727\n-170141183460469231731687303715884105728\nTrue\nFalse\nonce\n-7\n...\n\ntrue\n...\n\nfalse\n...\n\n',desc(got)
        check('yaml: native bounded signed integer and YAML 1.1 boolean load/dump',yaml_scalar_native_smoke)
        for statement in (
            'L()', 'L("1", 2)', 'L(stream="1")', 'L(*["1"])',
            'L(1)', 'x="1"\nprint(L(x))', 'L("1"+"2")',
            'L("012")', 'L("+1")', 'L("-0")', 'L("1_000")', 'L("0x10")',
            'L("1.0")', 'L("2024-01-02")', 'L("Null")', 'L("~")', 'L("hello")',
            'L("TrUe")', 'L(" 1")', 'L("1\\r\\n")', 'L("1 # comment")',
            'L("1\\n\\n")', 'L("---\\n1")', 'L("1\\n...\\n2")',
            'L("[1]")', 'L("x: 1")', 'L("&anchor 1")', 'L("*anchor")',
            'L("!!int 1")','L("!!python/object/apply:os.system [MUST_NOT_EXIST]")',
            'L("170141183460469231731687303715884105728")',
            'L("-170141183460469231731687303715884105729")',
            'L("'+('9'*60)+'")', 'D()', 'D(1,2)', 'D(1, stream=None)', 'D("x")',
            'D(1.0)', 'D(None)', 'D([1])', 'D({"x":1})', 'D(open("MUST_NOT_EXIST","w"))',
            'import yaml as print', 'from yaml import safe_load as __annotations__',
            'from yaml import load', 'from yaml import *', 'L=1', 'print(L)', 'Y.load("1")',
        ):
            check('yaml: atomic reject '+statement[:110],rejection,yaml_scalar_prefix+statement+'\n',line=4 if '\n' in statement else 3,marker='MUST_NOT_EXIST')
        ruamel_prefix='from ruamel.yaml import YAML as C\n'
        def ruamel_native_smoke():
            folder,path=case('''import ruamel.yaml
import ruamel.yaml as R
from ruamel.yaml import YAML as C
from ruamel import yaml as Y
print(ruamel.yaml.YAML(typ='safe').load('0012'))
print(R.YAML(typ='safe').load('yes'))
print(C(typ='safe').load('True'))
print(Y.YAML(typ='safe').load('Null'))
print(C(typ='safe').load('a   b'))
print(C(typ='safe').load('on') == 'on')
print(C(typ='safe').load('-170141183460469231731687303715884105728'))
print(C(typ='safe').load('170141183460469231731687303715884105727'))
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_ruamel' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'12\nyes\nTrue\nNone\na   b\nTrue\n-170141183460469231731687303715884105728\n170141183460469231731687303715884105727\n',desc(got)
        check('ruamel.yaml: YAML1.2 literal scalar native types',ruamel_native_smoke)
        for statement in (
            'stored=C(typ="safe")','print(C)','print(C().load("yes"))',
            'print(C(typ="unsafe").load("yes"))','print(C(typ="rt").load("yes"))',
            'print(C(typ="safe",pure=True).load("yes"))','print(C("safe").load("yes"))',
            'print(C(typ="safe").load())','print(C(typ="safe").load("a","b"))',
            'print(C(typ="safe").load(stream="yes"))','print(C(typ="safe").load_all("yes"))',
            'print(C(typ="safe").dump("yes"))','x="yes"\nprint(C(typ="safe").load(x))',
            'print(C(typ="safe").load(open("MUST_NOT_EXIST","w")))',
            'print(C(typ="safe").load(123))','print(C(typ="safe").load(b"a"))',
            'print(C(typ="safe").load(**{}))','print(C(typ="safe").load(*["yes"]))',
            'from ruamel.yaml import *','from ruamel import other','import ruamel',
            'import ruamel.yaml as print','from ruamel.yaml import YAML as __annotations__',
        ):
            check('ruamel.yaml: atomic reject '+statement[:110],rejection,ruamel_prefix+statement+'\n',line=3 if '\n' in statement else 2,marker='MUST_NOT_EXIST')
        for token in ('', ' ', ' yes', 'yes ', 'a\nb','a\tb','а', '0x10','0o10','0b10','12_3','1.2','1e2','2024-01-02', '"yes"', "'yes'", 'a # x', '[1, 2]', '{x: 1}', 'x: 1', '&a yes','*a','!!str yes','!thing yes','%YAML 1.1','---','...','170141183460469231731687303715884105728','-170141183460469231731687303715884105729','a'*4097):
            check('ruamel.yaml: atomic scalar reject '+repr(token)[:80],rejection,ruamel_prefix+f'print(C(typ="safe").load({token!r}))\n',line=2)
        def ruamel_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(ruamel_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_ruamel' not in b.stdout
        check('ruamel.yaml: unused import changes no generated code',ruamel_lazy)
        wrapt_prefix='from wrapt import ObjectProxy as P\nimport wrapt as W\nfrom heapq import heappush\n'
        def wrapt_native_smoke():
            folder,path=case(wrapt_prefix+'''def seen(msg: str) -> str:
    print("once")
    return msg
v=P(seen("Привет😀\\x00")).__wrapped__
print(v,len(v))
print(W.ObjectProxy(True).__wrapped__)
print(P(-170141183460469231731687303715884105728).__wrapped__)
source=[1,3,7]
alias=P(source).__wrapped__
heappush(alias,0)
print(source,alias)
source=[9]
print(source,alias)
print(len(P(BOUND_TEXT).__wrapped__))
print(len(P(BOUND_LIST).__wrapped__))
print(False and bool(P(OVER_TEXT).__wrapped__))
'''.replace('BOUND_TEXT',repr('Ж'*32768)).replace('BOUND_LIST',repr([1]*4096)).replace('OVER_TEXT',repr('a'*65537)))
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_wrapt' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==('once\nПривет😀\x00 8\nTrue\n-170141183460469231731687303715884105728\n[0, 1, 7, 3] [0, 1, 7, 3]\n[9] [0, 1, 7, 3]\n32768\n4096\nFalse\n').encode(),desc(got)
        check('wrapt: native immediate unwrapping, once, shared list, scalar and caps',wrapt_native_smoke)
        for statement in (
            'stored=P(1)', 'print(P)', 'P(1)', 'P(). __wrapped__', 'P(1,2).__wrapped__',
            'P(wrapped=1).__wrapped__', 'P(*[1]).__wrapped__', 'P(1,**{}).__wrapped__',
            'P(None).__wrapped__', 'P(1.0).__wrapped__','P(1j).__wrapped__',
            'P(b"x").__wrapped__', 'P([True]).__wrapped__', 'P(["x"]).__wrapped__',
            'P({}).__wrapped__', 'P((1,2)).__wrapped__', 'P([1]).append(2)',
            'P(1).__class__', 'P(1).__wrapped__=2', 'del P(1).__wrapped__',
            'from wrapt import *','from wrapt import BaseObjectProxy','import wrapt.wrappers',
            'from wrapt.wrappers import ObjectProxy','import wrapt as print',
            'from wrapt import ObjectProxy as __annotations__','P=2','P(open("MUST_NOT_EXIST","w")).__wrapped__',
        ):
            check('wrapt: atomic reject '+statement,rejection,wrapt_prefix+statement+'\n',line=4,marker='MUST_NOT_EXIST')
        check('wrapt: string cap runtime reject',runtime_reject,wrapt_prefix+'print(P('+repr('a'*65537)+').__wrapped__)\n',4,b'65536-byte string subset')
        check('wrapt: list cap runtime reject',runtime_reject,wrapt_prefix+'print(P('+repr([1]*4097)+').__wrapped__)\n',4,b'4096-item list subset')
        def wrapt_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(wrapt_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_wrapt' not in b.stdout
        check('wrapt: unused imports change no generated code',wrapt_lazy)
        structlog_prefix='from structlog import ReturnLogger as R\nimport structlog as S\n'
        def structlog_native_smoke():
            folder,path=case(structlog_prefix+'''def seen(msg: str) -> str:
    print("seen")
    return msg
v=R().info(seen("Привет😀\\x00\\x1b[31m{a}"))
a=v
print(a, len(a), a==v, bool(a))
print(S.ReturnLogger().info(""))
print(False and bool(R().info(OVER)))
print(len(R().info(BOUND)))
'''.replace('OVER',repr('a'*65537)).replace('BOUND',repr('Ж'*32768)))
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_structlog' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            got=run([binary],folder,run_env=native_env);assert got.returncode==0 and not got.stderr,desc(got)
            value='Привет😀\x00\x1b[31m{a}';want=f'seen\n{value} {len(value)} True True\n\nFalse\n32768\n'.encode()
            assert got.stdout==want,desc(got)
        check('structlog: actual native unchanged string, aliases, evaluation once, lazy cap',structlog_native_smoke)
        for statement in (
            'saved=R()', 'print(R)', 'R()', 'R(1).info("x")', 'R(x="y").info("x")',
            'R(*()).info("x")', 'R(**{}).info("x")', 'R().info()', 'R().info(1)', 'R().info(True)',
            'R().info(b"x")', 'R().info(None)', 'R().info([1])', 'R().info("x","y")',
            'R().info("x",key="y")', 'R().info(msg="x")', 'R().info(*("x",))',
            'R().warning("x")', 'R().msg("x")', 'saved=R().info', 'R().info="x"',
            'from structlog import *','from structlog import get_logger','from structlog import ReturnLogger as print',
            'import structlog.testing','from structlog.testing import ReturnLogger', 'import structlog as __annotations__', 'R=2',
        ):
            check('structlog: atomic reject '+statement,rejection,structlog_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('structlog: byte cap runtime reject',runtime_reject,structlog_prefix+'print(R().info('+repr('a'*65537)+'))\n',3,b'65536-byte message subset')
        def structlog_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(structlog_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_structlog' not in b.stdout
        check('structlog: unused imports change no generated code',structlog_lazy)
        loguru_prefix='from loguru import logger as L\nimport loguru as G\nfrom io import StringIO as S\n'
        def loguru_native_smoke():
            folder,path=case(loguru_prefix+'''def seen(msg: str) -> str:
    print('once')
    return msg
s=S()
a=s
L.remove()
G.logger.add(s, format="{level}: {message}", colorize=False)
L.info("hi\\x1b[31mred\\x1b[0m\\x00")
G.logger.info("<b>{}</b>", seen("x{y}"))
old=a.getvalue()
L.remove()
L.info("nothing")
L.add(a, level="INFO", catch=False, format="{message}")
L.info("raw {}")
print(bool(s), old, s.getvalue())
''')
            rust=folder/'test.rs';binary=folder/'test'
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_loguru' in rust.read_bytes() and b'append_raw_loguru' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            got=run([binary],folder,run_env=native_env);assert got.returncode==0 and not got.stderr,desc(got)
            old=b'INFO: hi\x1b[31mred\x1b[0m\x00\nINFO: <b>x{y}</b>\n'
            assert got.stdout==b'once\nTrue '+old+b' '+old+b'raw {}\n\n',desc(got)
        check('loguru: actual native singleton, aliases, remove/readd and literal interpolation', loguru_native_smoke)
        for statement in (
            'print(L)', 'saved=L', 'saved=G.logger', 'L()', 'L.remove(0)', 'L.remove(handler_id=None)',
            'L.add(S())', 'L.add(S(), format="{time}")', 'L.add("MUST_NOT_EXIST", format="{message}")',
            'L.add(S(), format="{message}", colorize=True)', 'L.add(S(), format="{message}", level="DEBUG")',
            'L.add(S(), format="{message}", enqueue=True)', 'saved=L.add(S(), format="{message}")',
            'L.info(1)', 'L.info("{}",1)', 'L.info("{name}","x")', 'L.info("{{}}","x")',
            'L.info("{} {}","x")', 'x="{}";L.info(x,"y")', 'L.info("x",key="y")', 'L.info(*("x",))',
            'L.warning("x")', 'L.bind(name="x")', 'L.add(S("x"),format="{message}")',
            'from loguru import *','from loguru import other','from loguru import logger as print',
            'import loguru as __annotations__', 'L=2',
        ):
            check('loguru: atomic reject '+statement,rejection,loguru_prefix+statement+'\n',line=4,marker='MUST_NOT_EXIST')
        check('loguru: default handler rejected before remove',runtime_reject,loguru_prefix+'L.info("x")\n',4,b'logger.remove() before add/info')
        check('loguru: second active sink rejected',runtime_reject,loguru_prefix+'L.remove()\nL.add(S(), format="{message}")\nL.add(S(), format="{message}")\n',6,b'only one active StringIO sink')
        check('loguru: runtime message cap',runtime_reject,loguru_prefix+'L.remove()\nL.add(S(), format="{message}")\nL.info('+repr('a'*65537)+')\n',6,b'65536-byte message subset')
        def loguru_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(loguru_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_loguru' not in b.stdout
        check('loguru: unused imports change no generated code',loguru_lazy)
        colorlog_prefix='import colorlog as C\nfrom colorlog import ColoredFormatter as F\nfrom logging import INFO as I, LogRecord as R\nimport logging as L\n'
        def colorlog_native_smoke():
            folder,path=case(colorlog_prefix+'''def seen(msg: str) -> str:
    print('once')
    return msg
print(I, L.INFO)
print(F().format(R('srv', I, 'main.py', 0, seen('hi'), (), None)))
print(C.ColoredFormatter('%(log_color)s%(levelname)s: %(message)s',force_color=True).format(L.LogRecord('a',20,'',2147483647,'Привет 😀',(),None)))
print(F(fmt='%(log_color)s%(message)s%(reset)s',force_color=True).format(R('x',I,'',1,'x\\x1b[0m',(),None)))
print(F('%(log_color)s%(levelname)s:%(message)s',force_color=True).format(R('x',I,'',1,'\\x00\\x1b[0m',(),None)))
print(False and bool(F().format(R('x', I, '', 0, OVER, (), None))))
print(len(F(force_color=True).format(R('x',I,'',1,BOUND,(),None))))
'''.replace('OVER',repr('a'*65537)).replace('BOUND',repr('z'*65536)))
            rust=folder/'test.rs';binary=folder/'test'
            translated=run([sys.executable,converter,path,'-o',rust],folder);assert translated.returncode==0,desc(translated)
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            path.unlink();elapsed['native']+=1
            for no,force in ((None,None),('',None),('0',''),('','0')):
                e=dict(native_env)
                for key in ('NO_COLOR','FORCE_COLOR'):e.pop(key,None)
                if no is not None:e['NO_COLOR']=no
                if force is not None:e['FORCE_COLOR']=force
                first='INFO:srv:hi' if no is not None and force is None else '\x1b[32mINFO:srv:hi\x1b[0m'
                expected=('20 20\nonce\n'+first+'\n\x1b[32mINFO: Привет 😀\x1b[0m\n\x1b[32mx\x1b[0m\x1b[0m\n\x1b[32mINFO:\x00\x1b[0m\nFalse\n65552\n').encode()
                got=run([binary],folder,run_env=e);assert got.returncode==0 and got.stdout==expected and not got.stderr,desc(got)
        check('colorlog: fixed INFO, forced/default color, reset suffix, aliases and lazy bound',colorlog_native_smoke)
        colorlog_rec='R("x", I, "", 0, "hi", (), None)'
        for statement in (
            'stored=F()', 'stored='+colorlog_rec, 'print(F)', 'print(R)',
            'F().format()', 'F().format(20)', 'F().format(record='+colorlog_rec+')', 'F().format('+colorlog_rec+','+colorlog_rec+')',
            'F().formatMessage('+colorlog_rec+')', 'F().format(R("x",10,"",0,"hi",(),None))',
            'F().format(R("x",True,"",0,"hi",(),None))', 'F().format(R("x",20.0,"",0,"hi",(),None))',
            'F().format(R("x.y",I,"",0,"hi",(),None))', 'F().format(R("",I,"",0,"hi",(),None))',
            'F().format(R("x",I,"я",0,"hi",(),None))', 'F().format(R("x",I,"",-1,"hi",(),None))',
            'F().format(R("x",I,"",2147483648,"hi",(),None))', 'F().format(R("x",I,"",0,1,(),None))',
            'F().format(R("x",I,"",0,"hi",(1,),None))', 'F().format(R("x",I,"",0,"hi",[],None))',
            'F().format(R("x",I,"",0,"hi",(),True))', 'F().format(R("x",I,"",0,"hi",(),None,None))',
            'F().format(R("x",I,"",0,open("MUST_NOT_EXIST","w"),(),None))',
            'F("%(message)s").format('+colorlog_rec+')', 'F("%(log_color)s%(asctime)s").format('+colorlog_rec+')',
            'F(None).format('+colorlog_rec+')', 'F(force_color=1).format('+colorlog_rec+')',
            'F(no_color=True).format('+colorlog_rec+')', 'F(reset=False).format('+colorlog_rec+')',
            'F(log_colors={}).format('+colorlog_rec+')', 'F(stream=None).format('+colorlog_rec+')',
            'F(**{}).format('+colorlog_rec+')', 'F("%(log_color)s%(message)s",fmt="%(log_color)s%(message)s").format('+colorlog_rec+')',
            'from colorlog import LevelFormatter', 'from colorlog import *', 'from colorlog import ColoredFormatter as print',
        ):
            check('colorlog: atomic reject '+statement,rejection,colorlog_prefix+statement+'\n',line=5,marker='MUST_NOT_EXIST')
        check('colorlog: byte cap runtime reject',runtime_reject,colorlog_prefix+'print(F().format(R("x", I, "", 0, '+repr('a'*65537)+', (), None)))\n',5,b'ValueError: outside supported colorlog 65536-byte message subset')
        def colorlog_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(colorlog_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_colorlog' not in b.stdout
        check('colorlog: unused imports change no generated code',colorlog_lazy)
        typer_source="""import typer as T
app=T.Typer(add_completion=False)
@app.command()
def greet(name: str) -> None:
    print(name)
    print(len(name))
if __name__ == '__main__':
    app()
"""
        def typer_native_smoke():
            folder,path=case(typer_source);rust=folder/'test.rs'; binary=folder/'test'
            translated=run([sys.executable,converter,path,'-o',rust],folder);assert translated.returncode==0,desc(translated)
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            path.unlink();elapsed['native']+=1
            for vals,value in [([''],''),(['-'],'-'),(['Привет 😀'],'Привет 😀'),(['--','--help'],'--help'),(['x'*4096],'x'*4096),(['a b\t\n'],'a b\t\n')]:
                actual=run([binary,'command.py',*vals],folder,run_env=native_env)
                assert actual.returncode==0 and not actual.stderr and actual.stdout==(value+'\n'+str(len(value))+'\n').encode(),desc(actual)
            for vals in ([],['x','y'],['-v'],['--help'],['--'],['x'*4097]):
                actual=run([binary,'command.py',*vals],folder,run_env=native_env)
                assert actual.returncode!=0 and not actual.stdout and b'Typer subset requires one positional str' in actual.stderr and b'test input.py:8:' in actual.stderr,desc(actual)
            actual=run([binary,'command.py','x'],folder,run_env={**native_env,'_COMMAND.PY_COMPLETE':'complete_bash'})
            assert actual.returncode!=0 and not actual.stdout and b'no' in actual.stderr and b'shell completion' in actual.stderr,desc(actual)
        check('typer: static callback, argv unicode and --, supported bound and explicit errors',typer_native_smoke)
        for old,new,line in (
            ('add_completion=False','add_completion=True',2),('add_completion=False','help="x"',2),('app=T.','app=other=T.',2),
            ('@app.command()','@app.command',4),('@app.command()','@app.command("x")',4),('@app.command()','@other.command()',4),
            ('name: str','name: int',4),('name: str','name: str="a"',4),('name: str','name: str,other: str',4),
            ('name: str','*,name: str',4),('name: str','name: str,/',4),('name: str','*name: str',4),
            ('-> None','-> int',4),('print(name)','print(app)',4),('if __name__ == \'__main__\':','if True:',7),
            ('    app()','    app("x")',8),('    app()','    app(standalone_mode=False)',8),
            ('    app()','    result=app()',8),('    app()','    app()\n    app()',7),('def greet','def len',4),
            ('name: str','app: str',4),
        ):
            check('typer: atomic reject '+new,rejection,typer_source.replace(old,new),line=line,marker='MUST_NOT_EXIST')
        check('typer: reject multiple top-level actions',rejection,typer_source+'app()\n',line=2)
        check('typer: unsupported API',rejection,'from typer import run\nprint(1)\n',line=1)
        check('typer: reject dynamic app objects',rejection,'import typer\nprint(typer.Typer())\n',line=2)
        check('typer: never execute input',rejection,'import typer\napp=typer.Typer()\nopen("MUST_NOT_EXIST","w")\n',line=2,marker='MUST_NOT_EXIST')
        def typer_lazy_module():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text('import typer\nprint(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_typer' not in b.stdout
        check('typer: unused import changes no generated code',typer_lazy_module)
        click_prefix="import click as C\nfrom click import echo as E\nimport io as I\nfrom io import StringIO as S\n"
        def click_native_smoke():
            folder,path=case(click_prefix+"""def seen(text: str)->str:
    print('once')
    return text
b=S()
alias=b
print(b.getvalue() == '', bool(alias))
E(seen(MSG),file=b,nl=True)
old=b.getvalue()
C.echo('next',nl=True,file=alias)
print(old == EXPECTED)
print(b.getvalue() == EXPECTED2, alias.getvalue() == b.getvalue())
b=I.StringIO()
E('',file=b,nl=True)
print(b.getvalue()== '\\n',old == EXPECTED)
""".replace("MSG",repr("Привет\x1b[31mred\x1b[0m\x00\x1b]title\x07\x1b[" )).replace("EXPECTED2",repr("Приветred\x00\x1b]title\x07\x1b[\nnext\n")).replace("EXPECTED",repr("Приветred\x00\x1b]title\x07\x1b[\n")))
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"True True\nonce\nTrue\nTrue True\nTrue True\n",desc(actual)
        check("click: explicit StringIO buffer, CSI, aliases, independent snapshots",click_native_smoke)
        for statement in (
            "E('a')", "E('a',nl=True)", "E('a',file=b)", "E('a',file=b,nl=False)",
            "E('a',file=b,nl=1)", "E('a',b,True)", "E('a',file=b,nl=True,color=True)",
            "E('a',file=b,nl=True,err=True)", "E('a',file=None,nl=True)", "E('a',file=I.BytesIO(),nl=True)",
            "E(b'a',file=b,nl=True)", "E(1,file=b,nl=True)", "E(True,file=b,nl=True)",
            "E(message='a',file=b,nl=True)", "E(*['a'],file=b,nl=True)", "E('a',**{'file':b,'nl':True})",
            "E('a',file=b,nl=True,nl=True)", "print(E('a',file=b,nl=True))", "x=E('a',file=b,nl=True)",
            "print(b)", "print(b==b)", "b.write('a')", "b.seek(0)", "b.read()", "b.getvalue(1)", "b.getvalue(x=1)",
            "b.close()", "b=S('initial')", "b=S(newline='')", "from click import command", "from click import *",
            "from click import echo as print", "E('a', file=open('MUST_NOT_EXIST','w'), nl=True)",
        ):
            check("click: atomic reject "+statement,rejection,click_prefix+"b=S()\n"+statement+"\n",line=6,marker="MUST_NOT_EXIST")
        check("click: annotation shadowing",rejection,click_prefix+"__annotations__=1\nx: str='a'\n",line=6)
        check("click: input/output bound",runtime_reject,click_prefix+"b=S()\nE("+repr("x"*65536)+",file=b,nl=True)\n",6,b"ValueError: outside supported click 65536-byte text/output subset")
        check("click: cumulative stream bound",runtime_reject,click_prefix+"b=S()\nE("+repr("x"*65535)+",file=b,nl=True)\nE('',file=b,nl=True)\n",7,b"ValueError: outside supported click 65536-byte stream capacity")
        def click_lazy_module():
            folder,path=case("print(1)\n")
            a=run([sys.executable,converter,path],folder)
            assert a.returncode==0,desc(a)
            path.write_text("import click\nprint(1)\n",encoding="utf-8")
            b=run([sys.executable,converter,path],folder)
            assert b.returncode==0,desc(b)
            assert a.stdout==b.stdout and b"mod py_click {" not in b.stdout
        check("click: unused import changes no generated code",click_lazy_module)
        rich_prefix="import rich.text\nimport rich.text as R\nfrom rich.text import Text as T\nfrom rich import text as Q\n"
        def rich_native_smoke():
            folder,path=case(rich_prefix+"""def seen(text: str)->str:
    print('once')
    return text
text=TEXT
print(T(seen(text)).plain)
print(rich.text.Text('[bold]x[/bold]').plain)
print(R.Text('😀').plain)
print(Q.Text('').plain)
print(len(T(BOUND).plain))
print(T(Q.Text('a\\x07b').plain).plain == 'ab')
print(False and bool(T(OVER).plain))
""".replace("TEXT",repr("Привет\x00\x1b[0m\x07\x08\x0b\x0c\r\n\t\x7f")).replace("BOUND",repr("x"*4096)).replace("OVER",repr("\r"*4097)))
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            expected="once\nПривет\x00\x1b[0m\n\t\x7f\n[bold]x[/bold]\n😀\n\n4096\nTrue\nFalse\n".encode()
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("rich: immediate plain exact control filtering, aliases and composition",rich_native_smoke)
        for statement in (
            "T().plain", "T(text='x').plain", "T('x','red').plain", "T('x',style='red').plain",
            "T('x',spans=[]).plain", "T('x',**{}).plain", "T(*['x']).plain",
            "T(1).plain", "T(True).plain", "T(None).plain", "T(b'x').plain",
            "stored=T('x')", "stored=T", "stored=R", "T('x').markup", "T('x').spans",
            "T('x').plain='q'", "T('x').plain()", "T.from_markup('x').plain",
            "T.from_ansi('x').plain", "Q.Console()", "from rich.text import *", "from rich.text import Span",
            "from rich import Console", "from rich.text import Text as print", "import rich.text as __annotations__",
            "T(open('MUST_NOT_EXIST','w')).plain",
        ):
            check("rich: atomic reject "+statement,rejection,rich_prefix+statement+"\n",line=5,marker="MUST_NOT_EXIST")
        check("rich: bare package import",rejection,"import rich\nprint(1)\n",line=1)
        check("rich: annotation shadowing",rejection,rich_prefix+"__annotations__=1\nx: str=T('x').plain\n",line=6)
        check("rich: prefilter byte bound",runtime_reject,rich_prefix+"print(T("+repr("\r"*4097)+").plain)\n",5,b"ValueError: outside supported rich 4096-byte text subset")
        def rich_lazy_module():
            folder,path=case("print(1)\n")
            a=run([sys.executable,converter,path],folder)
            assert a.returncode==0,desc(a)
            path.write_text("import rich.text\nprint(1)\n",encoding="utf-8")
            b=run([sys.executable,converter,path],folder)
            assert b.returncode==0,desc(b)
            assert a.stdout==b.stdout and b"mod py_rich {" not in b.stdout
        check("rich: unused import changes no generated code",rich_lazy_module)
        termcolor_prefix="import termcolor as T\nfrom termcolor import colored as C\n"
        def termcolor_native_smoke():
            folder,path=case(termcolor_prefix+"""def seen(text: str)->str:
    print('once')
    return text
text='Привет\x00\x1b[0m'
print(C(seen(text), 'red', force_color=True))
print(T.colored('', color='red', force_color=True))
print(C('😀', force_color=True, color='red'))
print(len(C(BOUND,'red',force_color=True)))
""".replace("BOUND",repr("x"*4096)).replace(chr(0),r"\x00").replace(chr(27),r"\x1b"))
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            for overrides in ({},{"NO_COLOR":"1","FORCE_COLOR":"0","ANSI_COLORS_DISABLED":"1","TERM":"dumb"}):
                actual=run([binary],folder,run_env=native_env|overrides)
                elapsed["native"]+=1
                expected="once\n\x1b[31mПривет\x00\x1b[0m\x1b[0m\n\x1b[31m\x1b[0m\n\x1b[31m😀\x1b[0m\n4105\n".encode()
                assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("termcolor: forced red exact bytes, aliases and environment invariance",termcolor_native_smoke)
        for statement in (
            "C()", "C('a')", "C('a','red')", "C('a','red',force_color=False)", "C('a','red',force_color=1)",
            "C('a','blue',force_color=True)", "C('a','red','on_black',force_color=True)",
            "C('a','red',force_color=True,no_color=False)", "C('a','red',force_color=True,attrs=[])",
            "C('a','red',force_color=True,on_color=None)", "C('a','red',force_color=True,**{})",
            "C(*['a','red'],force_color=True)", "C(text='a',color='red',force_color=True)",
            "C('a','red',color='red',force_color=True)", "C('a','r'+'ed',force_color=True)",
            "C('a','red',force_color=2==2)", "C(1,'red',force_color=True)", "C(True,'red',force_color=True)",
            "C(b'a','red',force_color=True)", "C(None,'red',force_color=True)",
            "stored=C", "T.cprint('a','red',force_color=True)", "T.can_colorize(force_color=True)",
            "from termcolor import *", "from termcolor import fg", "from termcolor import colored as print",
            "import termcolor as __annotations__", "C(open('MUST_NOT_EXIST','w'),'red',force_color=True)",
        ):
            check("termcolor: atomic reject "+statement,rejection,termcolor_prefix+statement+"\n",line=3,marker="MUST_NOT_EXIST")
        check("termcolor: annotation shadowing",rejection,termcolor_prefix+"__annotations__=1\nx: str=C('x','red',force_color=True)\n",line=4)
        check("termcolor: byte bound",runtime_reject,termcolor_prefix+"print(C("+repr("Ж"*2049)+",'red',force_color=True))\n",3,b"ValueError: outside supported termcolor 4096-byte text subset")
        def termcolor_lazy_module():
            folder,path=case("print(1)\n")
            a=run([sys.executable,converter,path],folder)
            assert a.returncode==0,desc(a)
            path.write_text("import termcolor\nprint(1)\n",encoding="utf-8")
            b=run([sys.executable,converter,path],folder)
            assert b.returncode==0,desc(b)
            assert a.stdout==b.stdout and b"mod py_termcolor {" not in b.stdout
        check("termcolor: unused import changes no generated code",termcolor_lazy_module)
        colorama_prefix="import colorama as C\nfrom colorama import Fore as F, Back as B, Style as S\n"
        def colorama_native_smoke():
            folder,path=case(colorama_prefix+"""text=F.RED+'Привет'+B.LIGHTWHITE_EX+S.RESET_ALL
print(text)
print(C.Fore.LIGHTCYAN_EX+'x'+C.Back.RESET+C.Style.NORMAL, len(F.RED), F.RED == C.Fore.RED)
print(C.Fore.RESET+B.RED+S.BRIGHT+S.DIM)
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            expected="\x1b[31mПривет\x1b[107m\x1b[0m\n\x1b[96mx\x1b[49m\x1b[22m 5 True\n\x1b[39m\x1b[41m\x1b[1m\x1b[2m\n".encode()
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("colorama: exact raw ANSI bytes and aliases",colorama_native_smoke)
        def colorama_all_constants_smoke():
            names=['BLACK','RED','GREEN','YELLOW','BLUE','MAGENTA','CYAN','WHITE']
            cases=[]
            for group,base,light in [('Fore',30,90),('Back',40,100)]:
                cases.extend((group+'.'+name,base+i) for i,name in enumerate(names))
                cases.extend((group+'.LIGHT'+name+'_EX',light+i) for i,name in enumerate(names))
                cases.append((group+'.RESET',base+9))
            cases.extend(('Style.'+name,code) for name,code in [('BRIGHT',1),('DIM',2),('NORMAL',22),('RESET_ALL',0)])
            assert len(cases)==38
            folder,path=case(colorama_prefix+''.join(f"print(C.{name},end='')\n" for name,_ in cases))
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            expected=''.join(f"\x1b[{code}m" for _,code in cases).encode()
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("colorama: all 38 standard SGR strings",colorama_all_constants_smoke)
        for statement in (
            "print(F)", "print(C.Fore)", "stored=B", "stored=C.Style", "F()", "C.Fore()", "F.RED()",
            "C.Fore.RED()", "print(F.PURPLE)", "print(C.Style.UNKNOWN)", "print(B.LIGHTRED)",
            "print(F.__dict__)", "print(C.Fore.__class__)", "print(C.Fore.RED.foo)",
            "F.RED='bad'", "C.Back.BLUE='bad'", "F=1", "C=1",
            "getattr(F,'RED')", "getattr(C.Fore,'RED')", "C.init()", "C.init(autoreset=True)",
            "C.deinit()", "C.reinit()", "C.just_fix_windows_console()", "C.AnsiToWin32(None)",
            "from colorama import init", "from colorama import *", "from colorama import Fore as print",
            "import colorama as __annotations__", "from colorama.ansi import Fore", "import colorama.ansi",
        ):
            check("colorama: atomic reject "+statement,rejection,colorama_prefix+statement+"\n",line=3)
        check("colorama: annotation shadowing",rejection,colorama_prefix+"__annotations__=1\nx: str=F.RED\n",line=4)
        def colorama_lazy_constants():
            folder,path=case("print(7)\n")
            a=run([sys.executable,converter,path],folder)
            assert a.returncode==0,desc(a)
            path.write_text("import colorama\nprint(7)\n",encoding="utf-8")
            b=run([sys.executable,converter,path],folder)
            assert b.returncode==0,desc(b)
            assert a.stdout==b.stdout, "unused colorama import emitted runtime or constants"
        check("colorama: unused import changes no generated code",colorama_lazy_constants)
        tabulate_prefix="import tabulate as T\nfrom tabulate import tabulate as P\n"
        def tabulate_native_smoke():
            folder,path=case(tabulate_prefix+"""print(P([['Alice','A'],('Bob','Long name')],tablefmt='plain'))
text=T.tabulate((('N','Text','Long'),['Qwerty','a','B']),tablefmt='plain')
print(text)
print('X'+P([['A'],['Long string'],['B']],tablefmt='plain')+'Y')
print(P([['True','False'],['false','true']],tablefmt='plain'))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            expected=b"Alice  A\nBob    Long name\nN       Text  Long\nQwerty  a     B\nXA\nLong string\nBY\nTrue   False\nfalse  true\n"
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("tabulate: plain text column widths, aliases and line endings",tabulate_native_smoke)
        def tabulate_capacity_smoke():
            table=[["A"*128]*16 for _ in range(64)]
            folder,path=case(tabulate_prefix+"print(len(P("+repr(table)+",tablefmt='plain')))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"133055\n",desc(actual)
        check("tabulate: exact 64x16x128 capacity",tabulate_capacity_smoke)
        for statement in (
            "P()", "P([['A']])", "P([['A']],'plain')", "P([['A']],tablefmt='simple')",
            "P([['A']],tablefmt='plain',headers=['Header'])", "P([['A']],tablefmt='plain',disable_numparse=True)",
            "P([['A']],tablefmt='plain',stralign='center')", "P(tabular_data=[['A']],tablefmt='plain')",
            "P(*[[['A']]],tablefmt='plain')", "P([['A']],**{'tablefmt':'plain'})",
            "fmt='plain';P([['A']],tablefmt=fmt)", "P([],tablefmt='plain')", "P([[]],tablefmt='plain')",
            "P([['A'],['B','C']],tablefmt='plain')", "P(['A'],tablefmt='plain')",
            "P([[1]],tablefmt='plain')", "P([[True]],tablefmt='plain')", "P([[None]],tablefmt='plain')",
            "P([[b'A']],tablefmt='plain')", "P([['A'+'B']],tablefmt='plain')",
            "cell='A';P([[cell]],tablefmt='plain')", "row=['A'];P([row],tablefmt='plain')",
            "P([[*['A']]],tablefmt='plain')", "P([[f'A']],tablefmt='plain')",
            "f=P", "T.simple_separated_format(';')", "from tabulate import *",
            "from tabulate import simple_separated_format", "from tabulate import tabulate as print",
            "import tabulate as __annotations__",
        ):
            check("tabulate: atomic reject "+statement,rejection,tabulate_prefix+statement+"\n",line=3)
        check("tabulate: annotation shadowing",rejection,tabulate_prefix+"__annotations__=1\nx: str=P([['A']],tablefmt='plain')\n",line=4)
        for data in ('','0foo','123','-1',' A','A ','A\nB','A\rB','A\tB','A\x1b[31m','A\x00','кириллица','Aé','NaN','INF','Infinity','A'*129):
            check("tabulate: atomic reject out-of-scope cell",rejection,tabulate_prefix+"P([["+repr(data)+"]],tablefmt='plain')\n",line=3)
        for table in ([["A"]]*65,[["A"]*17]):
            check("tabulate: atomic reject oversize dimensions",rejection,tabulate_prefix+"P("+repr(table)+",tablefmt='plain')\n",line=3)
        def tabulate_runtime_inclusion():
            for source,used in (("print(7)",False),("import tabulate\nprint(7)",False),(tabulate_prefix+"print(P([['A']],tablefmt='plain'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_tabulate" in out.stdout)==used,desc(out)
        check("tabulate: runtime included only on actual use",tabulate_runtime_inclusion)
        babel_prefix="import babel.numbers\nimport babel.numbers as B\nfrom babel import numbers as N\nfrom babel.numbers import format_decimal as F\n"
        def babel_native_smoke():
            folder,path=case(babel_prefix+"""def seen(n:int)->int:
    print("seen",n)
    return n
print(F(seen(-1234567),locale='en_US'))
print(B.format_decimal(9999999999999999999999999,locale='en_US'))
print(N.format_decimal(-9999999999999999999999999,locale='en_US'))
print(babel.numbers.format_decimal(0,locale='en_US'))
print(False and bool(F(1//0,locale='en_US')))
print(True or bool(F(1//0,locale='en_US')))
""")
            rust=folder/'test.rs';binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_babel' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'seen -1234567\n-1,234,567\n9,999,999,999,999,999,999,999,999\n-9,999,999,999,999,999,999,999,999\n0\nFalse\nTrue\n',desc(got)
        check('babel: native signed en_US integer grouping, aliases and lazy evaluation',babel_native_smoke)
        for statement in (
            "F()", "F(1)", "F(1,'en_US')","F(1,locale='fr_FR')","F(1,locale='en-us')","F(1,locale=None)",
            "F(1,locale='en_US',group_separator=False)", "F(1,locale='en_US',format='#')",
            "F(1,locale='en_US',decimal_quantization=False)", "F(1,locale='en_US',numbering_system='latn')",
            "F(number=1,locale='en_US')","F(*[1],locale='en_US')","F(1,**{'locale':'en_US'})",
            "F(True,locale='en_US')","F(1.0,locale='en_US')","F('1',locale='en_US')","F(None,locale='en_US')",
            "F(b'1',locale='en_US')","F([1],locale='en_US')","F(1j,locale='en_US')",
            "f=F","B.format_currency(1,'USD',locale='en_US')","from babel.numbers import *",
            "from babel.numbers import format_currency","from babel import format_decimal","import babel as M",
            "import babel.numbers as print","from babel.numbers import format_decimal as __annotations__",
            "import babel.numbers as _private","F(open('MUST_NOT_EXIST','w'),locale='en_US')",
        ):
            check('babel: atomic reject '+statement,rejection,babel_prefix+statement+'\n',line=5,marker='MUST_NOT_EXIST')
        check('babel: dynamic locale rejected',rejection,babel_prefix+"loc='en_US'\nF(1,locale=loc)\n",line=6)
        check('babel: modified Decimal context unsupported',rejection,babel_prefix+"from decimal import getcontext\ngetcontext().prec=10\nF(1,locale='en_US')\n",line=5)
        check('babel: annotation shadowing rejected',rejection,babel_prefix+"__annotations__=1\nx: str=F(1,locale='en_US')\n",line=6)
        for value in (10**25,-10**25,(1<<127)-1,-(1<<127)):
            check('babel: magnitude beyond subset '+str(value),runtime_reject,babel_prefix+f"print(F({value},locale='en_US'))\n",5,b'magnitude exceeds subset limit 10**25-1')
        def babel_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(babel_prefix+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_babel' not in b.stdout
        check('babel: unused imports change no generated code',babel_lazy)
        humanize_prefix="import humanize as H\nfrom humanize import intcomma as I\n"
        def humanize_native_smoke():
            folder,path=case(humanize_prefix+"""def seen(n: int)->int:
    print(n)
    return n
n=1234567
print(I(seen(n)),H.intcomma(0),I(999),I(1000),I(170141183460469231731687303715884105727))
print('число: '+I(1000000+23), len(I(170141183460469231731687303715884105727)))
for i in range(3):
    print(I(1000+i))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            expected="1234567\n1,234,567 0 999 1,000 170,141,183,460,469,231,731,687,303,715,884,105,727\nчисло: 1,000,023 51\n1,000\n1,001\n1,002\n".encode()
            assert actual.returncode==0 and not actual.stderr and actual.stdout==expected,desc(actual)
        check("humanize: bounded intcomma groups and aliases",humanize_native_smoke)
        for statement in (
            "I()", "I(1,2)", "I(1,ndigits=0)",
            "I(value=1)", "I(*[1])", "I(**{})", "I(True)", "I(False)", "I(1.0)",
            "I('1234')", "I(b'1234')", "I(None)", "I([1])", "I(1j)",
            "I(170141183460469231731687303715884105728)",
            "I(-170141183460469231731687303715884105729)",
            "f=I", "H.naturalsize(1000)", "from humanize import *", "from humanize import intword",
            "from humanize import intcomma as print", "import humanize as __annotations__",
        ):
            check("humanize: atomic reject "+statement,rejection,humanize_prefix+statement+"\n",line=3)
        check("humanize: annotation shadowing",rejection,humanize_prefix+"__annotations__=1\nx: str=I(2)\n",line=4)
        for statement in ("print(I(-1))", "print(I(-1000))", "n=5; print(I(n-6))", "print(I(-170141183460469231731687303715884105728))"):
            check("humanize: reject negative int",runtime_reject,humanize_prefix+statement+"\n",3,b"ValueError: outside supported humanize nonnegative intcomma subset")
        def humanize_runtime_inclusion():
            for source,used in (("print(7)",False),("import humanize\nprint(7)",False),(humanize_prefix+"print(I(0))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_humanize" in out.stdout)==used,desc(out)
        check("humanize: runtime included only on actual use",humanize_runtime_inclusion)
        inflection_prefix="import inflection as I\nfrom inflection import underscore as U, camelize as C\n"
        def inflection_native_smoke():
            folder,path=case(inflection_prefix+"""def seen(w: str)->str:
    print(w)
    return w
word='myHTTP2Server'
print(U(seen(word)), I.underscore('Foo-Bar'))
print(C('api_v2_client'), I.camelize('a_2d'))
print(C(U('XMLHttpRequest')), U('HTTP2XX'), C('HTTP_server'), U('a1B2'))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"myHTTP2Server\nmy_http2_server foo_bar\nApiV2Client A2d\nXmlHttpRequest http2_xx HTTPServer a1_b2\n",desc(actual)
        check("inflection: bounded ASCII identifiers and aliases",inflection_native_smoke)
        def inflection_capacity_smoke():
            folder,path=case(inflection_prefix+"print(len(U("+repr("aB"*2048)+")),len(C("+repr("a_"*2047+"a1")+")))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"6144 2049\n",desc(actual)
        check("inflection: exact 4096-byte capacity",inflection_capacity_smoke)
        for statement in (
            "U()", "C()", "U('x','y')", "C('x',True)", "C('x',uppercase_first_letter=True)",
            "C('x',uppercase_first_letter=False)", "U(word='x')", "C(string='x')",
            "U(*['x'])", "C(**{})", "U(1)", "C(True)", "U(b'x')", "C(None)",
            "f=U", "f=C", "I.pluralize('cat')", "from inflection import *", "from inflection import tableize",
            "from inflection import underscore as print", "import inflection as __annotations__",
        ):
            check("inflection: atomic reject "+statement,rejection,inflection_prefix+statement+"\n",line=3)
        check("inflection: annotation shadowing",rejection,inflection_prefix+"__annotations__=1\nx: str=U('cat')\n",line=4)
        for data in ('','0foo','_foo','-foo','foo_','foo-','foo__bar','foo--bar','foo_-bar','foo bar','Foo::Bar','a/b','a.b','a\x00','кириллица','é','😀','a'*4097):
            check("inflection: reject out-of-scope underscore",runtime_reject,inflection_prefix+'print(U('+repr(data)+'))\n',3,b"ValueError: outside supported inflection underscore ASCII identifier subset")
        for data in ('','0foo','_foo','foo_','foo__bar','foo-bar','foo bar','Foo::Bar','a/b','a.b','a\x00','é','a'*4097):
            check("inflection: reject out-of-scope camelize",runtime_reject,inflection_prefix+'print(C('+repr(data)+'))\n',3,b"ValueError: outside supported inflection camelize ASCII identifier subset")
        def inflection_runtime_inclusion():
            for source,used in (("print(7)",False),("import inflection\nprint(7)",False),(inflection_prefix+"print(U('cat'))",True),(inflection_prefix+"print(C('cat'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_inflection" in out.stdout)==used,desc(out)
        check("inflection: runtime included only on actual use",inflection_runtime_inclusion)
        inflect_prefix="import inflect as I\nfrom inflect import engine as E\n"
        def inflect_native_smoke():
            folder,path=case(inflect_prefix+"""def seen(w: str)->str:
    print(w)
    return w
word='child'
print(E().plural(seen(word)), I.engine().plural('box'), E().plural('fish'))
print(E().plural('c'+'ity'), E().plural('person'))
print(E().plural('leaf'), E().plural('hero'), E().plural('boy'), E().plural('quiz'))
""")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"child\nchildren boxes fish\ncities people\nleaves heroes boys quizzes\n",desc(actual)
        check("inflect: bounded noun vocabulary and aliases",inflect_native_smoke)
        for statement in (
            "E()", "E('x').plural('cat')", "E(**{}).plural('cat')", "E(*[]).plural('cat')",
            "E().plural()", "E().plural('cat',2)", "E().plural('cat',count=2)", "E().plural(word='cat')",
            "E().plural(*['cat'])", "E().plural(**{})", "E().plural(1)", "E().plural(True)",
            "E().plural(b'cat')", "E().plural(None)", "E().plural", "E().plural_noun('cat')",
            "E().singular_noun('cats')", "stored=E(); stored.plural('cat')", "from inflect import *",
            "from inflect import plural", "from inflect import engine as print", "import inflect as __annotations__",
        ):
            check("inflect: atomic reject "+statement,rejection,inflect_prefix+statement+"\n",line=3)
        check("inflect: annotation shadowing",rejection,inflect_prefix+"__annotations__=1\nx: str=E().plural('cat')\n",line=4)
        for data in ('','Cat','CAT','chILd','cats','thief','unknown','cat ',' cat','two cats','cat\x00','кириллица','é','😀','a'*16,'a'*17):
            check("inflect: reject out-of-scope word",runtime_reject,inflect_prefix+'print(E().plural('+repr(data)+'))\n',3,b"ValueError: outside supported inflect lowercase English noun vocabulary")
        def inflect_runtime_inclusion():
            for source,used in (("print(7)",False),("import inflect\nprint(7)",False),(inflect_prefix+"print(E().plural('cat'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_inflect" in out.stdout)==used,desc(out)
        check("inflect: runtime included only on actual use",inflect_runtime_inclusion)
        slugify_prefix='import slugify as U\nfrom slugify import slugify as S\n'
        def slugify_native_smoke():
            folder,path=case(slugify_prefix+'''def seen(s: str)->str:
    print(len(s))
    return s
print(S(seen('  Hello WORLD  ')),U.slugify('A-B__C'),S(''))
print(S('! Test / File: 123; . Name?'))
print(S(' -_.!? / ;: '),S('x\\t\\r\\ny'))
''')
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"15\nhello-world a-b-c \ntest-file-123-name\n x-y\n",desc(actual)
        check("slugify: bounded ASCII defaults",slugify_native_smoke)
        def slugify_capacity_smoke():
            folder,path=case(slugify_prefix+"print(len(S("+repr('A'*4096)+")),len(S("+repr('- '*2048)+")))\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 0\n",desc(actual)
        check("slugify: full bounded byte length",slugify_capacity_smoke)
        for statement in ('S()', 'S(1)', 'S(True)','S(b"abc")','S(None)', 'S("a",True)','S(text="a")','S(*["a"])','S("a",separator="-")','S("a",allow_unicode=True)','S("a",**{})','from slugify import *','from slugify import smart_truncate','from slugify import slugify as print','import slugify as __annotations__'):
            check("slugify: atomic reject "+statement,rejection,slugify_prefix+statement+"\n",line=3)
        for data in ('a&b','&amp;','&#33;','<a>','a,b','1,000','a\'b','a"b','a#b','a+b','a\\b','a\x00b','a\v','a\f','кириллица','é','😀','a'*4097):
            check("slugify: reject out-of-scope text",runtime_reject,slugify_prefix+'print(S('+repr(data)+'))\n',3,b"ValueError: outside supported slugify ASCII subset")
        def slugify_runtime_inclusion():
            for source,used in (("print(7)",False),("import slugify\nprint(7)",False),(slugify_prefix+"print(S('a'))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_slugify" in out.stdout)==used,desc(out)
        check("slugify: runtime included only on actual use",slugify_runtime_inclusion)
        an_prefix = "from annotated_types import Gt as G, MinLen as M\n"
        for statement in ("G()", "M()", "G(1,2)", "G(True)", "M(False)", "G('1')", "M(1.0)",
                          "G(min_length=1)", "M(gt=1)", "G(1,gt=2)", "G(*[1])",
                          "G(1).min_length", "M(1).gt", "G(1)<G(2)", "G(1) is G(1)",
                          "G(1)==1", "g=G(1); g.gt=2", "m=M(1);del m.min_length",
                          "from annotated_types import Ge", "from annotated_types import Gt as print",
                          "__annotations__=G(3)"):
            check("annotated_types: atomic reject "+statement,rejection,an_prefix+statement+"\n",line=2)
        def annotated_runtime_inclusion():
            for source,used in (("print(7)",False),("import annotated_types\nprint(7)",False),
                                (an_prefix+"print(G(1),M(2))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_annotated {" in out.stdout)==used
        check("annotated_types: runtime included only on actual use", annotated_runtime_inclusion)
        pd_prefix = "from pydantic import BaseModel as B\nclass M(B):\n    x: int\n    s: str\n"
        for statement in ("M(1,'x')", "M(x='1',s='x')", "M(x=True,s='x')", "M(x=1,s=2)",
                          "M(x=1)", "M(x=1,s='x',z=1)", "M(x=1,s='x').model_dump(mode='json')",
                          "print(M(x=1,s='x').model_dump()['z'])", "m=M(x=1,s='x'); m.x=2",
                          "d=M(x=1,s='x').model_dump(); d['x']=7", "print(M(x=1,s='x'))",
                          "from pydantic import Field", "from pydantic import BaseModel as print"):
            check("pydantic: atomic reject "+statement,rejection,pd_prefix+statement+"\n",line=5)
        def pydantic_runtime_inclusion():
            for source, used in (("print(7)",False),("import pydantic\nprint(7)",False),
                                 (pd_prefix+"print(M(x=1,s='x').model_dump())",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_pydantic {" in out.stdout)==used
        check("pydantic: runtime included only on actual use",pydantic_runtime_inclusion)
        cat_prefix = "from attrs import define\nfrom cattrs import unstructure as U\n@define\nclass Pair:\n    x: int\n    y: int\n"
        for statement in ("U()", "U(Pair(1,2),Pair)", "U(Pair(1,2),unstructure_as=Pair)",
                          "U(1)", "U([1])", "U('x')", "U(Pair(1,2))['z']", "k='x'; U(Pair(1,2))[k]",
                          "U(Pair(1,2))[0]", "U(Pair(1,2)).get('x')", "U(Pair(1,2)).items()", "U(Pair(1,2))<U(Pair(1,2))",
                          "m=U(Pair(1,2)); m['x']=3", "m=U(Pair(1,2)); del m['x']", "U(U(Pair(1,2)))", "print(U)",
                          "for k in U(Pair(1,2)): print(k)", "__builtins__=U(Pair(1,2))", "from cattrs import Converter",
                          "from cattrs import unstructure as print"):
            check("cattrs: atomic reject "+statement,rejection,cat_prefix+statement+"\n",line=7)
        check("cattrs: excludes dataclass",rejection,
              "from cattrs import unstructure as U\nfrom dataclasses import dataclass\n@dataclass\nclass Pair: x: int\nprint(U(Pair(1)))\n",line=5)
        def cattrs_runtime_inclusion():
            for source, used in (("print(7)", False), ("import cattrs\nprint(7)", False),
                                 (cat_prefix+"print(U(Pair(1,2)))",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_cattrs {" in out.stdout)==used
        check("cattrs: runtime included only on actual use",cattrs_runtime_inclusion)
        at_import = "from attrs import define as D, field as F\n"
        at_decl = at_import + "@D\nclass Pair:\n    x: int = F()\n    y: int\n"
        for statement in ("print(Pair())", "print(Pair(1,2,3))", "print(Pair(1,True))",
                          "print(Pair(x=1,y=2))", "print(Pair(1,2).other)", "print(Pair(1,2)<Pair(2,3))",
                          "print(Pair(1,2) is Pair(1,2))", "print(repr(Pair(1,2)))", "F()", "D()"):
            check("attrs: atomic reject "+statement,rejection,at_decl+statement+"\n",line=6)
        for statement in ("x: int = 0", "x: int = F(default=0)", "x: int = F(factory=int)", "x: int = F(0)",
                          "x: str", "_x: int", "self: int", "int: int", "F: int", "mro: int", "x = F()"):
            check("attrs: invalid field "+statement,rejection,at_import+"@D\nclass Pair:\n    "+statement+"\n",line=4)
        for source,line in (("@D(frozen=True)\nclass P: x: int",3), ("@D\n@D\nclass P: x: int",4),
                            ("@D\nclass P(object): x: int",3), ("@D\nclass P: pass",3),
                            ("print(0)\n@D\nclass P: x: int",4)):
            check("attrs: invalid declaration "+source,rejection,at_import+source+"\n",line=line)
        check("random: exact first 53-bit result, aliases and dynamic seeds", positive, """
            import random
            import random as R
            from random import Random as New
            def tap(seed: int) -> int:
                print(seed)
                return seed
            def sample(seed: int) -> float:
                return New(seed).random()
            print(int(R.Random(tap(4294967296)).random()*9007199254740992.0))
            for seed in range(10):
                r: float = sample(seed)
                print(int(r*9007199254740992.0), r == random.Random(seed).random())
            print(int(New(170141183460469231731687303715884105727).random()*9007199254740992.0))
            print(False and bool(New(-1).random()))
        """)
        random_prefix = "import random as R\nfrom random import Random as New\n"
        for statement in (
            "x=New(1)", "New(1)", "New().random()", "New(None).random()",
            "New(True).random()", "New(1.0).random()", "New('1').random()",
            "New(seed=1).random()", "New(*[1]).random()", "New(1,2).random()",
            "New(1).random(1)", "New(1).random(**{})", "New(1).seed(2)",
            "New(1).random", "R.random()", "from random import SystemRandom",
            "from random import *", "New=1", "R=1",
        ):
            check("random: atomic reject "+statement, rejection, random_prefix+statement+"\n", line=3)
        check("random: negative seed rejected at runtime", runtime_reject,
              random_prefix+"print(New(-1).random())\n", 3, token=b"seed outside supported nonnegative signed i128 range")
        def random_runtime_inclusion():
            for source, used in (("print(7)", False), ("import random\nprint(7)", False),
                                 ("from random import Random as New\nprint(New(42).random())", True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_random {" in out.stdout)==used
        check("random: runtime included only on actual use", random_runtime_inclusion)
        check("locale: C projections, types and fresh grouping lists", positive, """
            import locale
            from heapq import heappush
            import locale as L
            from locale import localeconv as C
            print(locale.localeconv()["decimal_point"], L.localeconv()["thousands_sep"])
            print(C()["frac_digits"], C()["p_cs_precedes"])
            a = C()["grouping"]
            b = C()["mon_grouping"]
            heappush(a, 7)
            print(a, b, C()["grouping"], len(b), bool(b))
        """, synthetic_env=env | {"LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "1"})
        locale_prefix = "import locale as L\nfrom locale import localeconv as C\n"
        for statement in (
            "x=C()", "C()", "C('C')['decimal_point']", "C(**{})['decimal_point']",
            "C()['unknown']", "C()[1]", "C()['deci'+'mal_point']", "C()[:]",
            "C().get('decimal_point')", "C()['decimal_point']='x'",
            "L.setlocale(1,'C')", "from locale import CHAR_MAX", "from locale import *",
            "C=1", "L=1",
        ):
            check("locale: atomic reject "+statement, rejection, locale_prefix+statement+"\n", line=3)
        def locale_runtime_inclusion():
            for source, used in (("print(7)", False), ("import locale\nprint(7)", False),
                                 ("from locale import localeconv as C\nprint(C()['decimal_point'])", True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_locale {" in out.stdout)==used
        check("locale: runtime included only on actual use", locale_runtime_inclusion)
        check("gettext: inline null translation, aliases, strings and signed integers", positive, """
            import gettext
            import gettext as G
            from gettext import NullTranslations as N
            def announce(s: str) -> str:
                print("arg", s)
                return s
            def number(n: int) -> int:
                print("n", n)
                return n
            message: str = G.NullTranslations().gettext("Привет")
            print(message, len(message))
            print(N().ngettext(announce("one"), announce("many"), number(1)))
            for n in range(-2, 4):
                print(gettext.NullTranslations().ngettext("singular", "plural", n))
            print(False and bool(N().gettext("skip")), True or bool(N().gettext("skip")))
        """)
        gettext_prefix = "import gettext as G\nfrom gettext import NullTranslations as N\n"
        for statement in (
            "x=N()", "N().gettext()", "N().gettext(1)", "N().gettext(message='x')",
            "N().gettext(*['x'])", "N().gettext('x','y')", "N().ngettext('a','b',True)",
            "N().ngettext('a','b',1.0)", "N().ngettext('a','b')", "N().ngettext('a','b',1,n=2)",
            "N(None).gettext('a')", "N().add_fallback(N())", "G.gettext('a')",
            "from gettext import translation", "from gettext import *",
            "from gettext import NullTranslations as print", "N=1", "G=1",
        ):
            check("gettext: atomic reject "+statement, rejection, gettext_prefix+statement+"\n", line=3)
        def gettext_runtime_inclusion():
            for source, used in (("print(7)", False), ("import gettext\nprint(7)", False),
                                 ("from gettext import NullTranslations as N\nprint(N().gettext('x'))", True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_gettext {" in out.stdout)==used
        check("gettext: runtime included only on actual use", gettext_runtime_inclusion)
        check("platform: target OS name, aliases and typed strings", positive, """
            import platform
            import platform as P
            from platform import system as OS
            def name() -> str:
                return OS()
            x: str = name()
            print(x, len(x), x == P.system(), platform.system() == x)
            print("OS: " + P.system(), bool(OS()))
            print(False and bool(OS()), True or bool(P.system()))
        """)
        platform_prefix="import platform as P\nfrom platform import system as OS\n"
        for statement in (
            "OS(1)", "OS(*[])", "OS(**{})", "OS(name='Linux')", "P.machine()",
            "P.release()", "P.system", "from platform import uname",
            "from platform import *", "from platform import system as print",
            "import platform as __builtins__", "OS=1", "P=1",
        ):
            check("platform: atomic reject "+statement, rejection, platform_prefix+statement+"\n", line=3)
        def platform_runtime_inclusion():
            for source, used in (("print(7)", False), ("import platform\nprint(7)", False),
                                 ("from platform import system as OS\nprint(OS())", True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_platform {" in out.stdout)==used
                assert (b"std::env::consts::OS" in out.stdout)==used
        check("platform: runtime included only on actual use", platform_runtime_inclusion)
        check("socket: IPv4 network-order conversion, aliases, composition", positive, """
            import socket
            import socket as S
            from socket import inet_ntoa as text, inet_aton as packed
            def announce(s: str) -> str:
                print("once", s)
                return s
            a = packed(announce("192.0.2.255"))
            print(a, a[0], a[-1], len(a), text(a))
            print(socket.inet_ntoa(S.inet_aton("0.0.0.0")))
            print(text(packed("255.255.255.255")) == "255.255.255.255")
            print(False and bool(packed("bad")), True or bool(text(b"")))
        """)
        check("socket: invalid IPv4 range", runtime_reject, """
            import socket
            socket.inet_aton("256.0.0.1")
        """, 2, b"illegal IP address string passed to inet_aton", python_error=b"illegal IP address string passed to inet_aton")
        check("socket: legacy octal explicitly outside subset", runtime_reject, """
            import socket
            socket.inet_aton("01.2.3.4")
        """, 2, b"subset requires four canonical decimal ASCII octets")
        check("socket: packed length !=4", runtime_reject, """
            import socket
            socket.inet_ntoa(b"abc")
        """, 2, b"packed IP wrong length for inet_ntoa", python_error=b"packed IP wrong length for inet_ntoa")
        socket_prefix="import socket as S\nfrom socket import inet_aton as A, inet_ntoa as N\n"
        for statement in (
            "A()", "A('1.2.3.4', 1)", "A(address='1.2.3.4')", "A(*['1.2.3.4'])",
            "A(b'1.2.3.4')", "A(True)", "A(1.0)", "A(None)", "N()", "N('abcd')",
            "N(packed=b'abcd')", "N(b'abcd', 1)", "N(*[b'abcd'])", "N([1,2,3,4])",
            "S.socket()", "S.gethostbyname('example.invalid')", "from socket import socket",
            "from socket import *", "from socket import inet_aton as print",
        ):
            check("socket: atomic reject "+statement, rejection, socket_prefix+statement+"\n", line=3)
        def socket_runtime_inclusion():
            for source, used in (("print(7)", False), ("import socket\nprint(7)", False),
                                 ("from socket import inet_aton as A\nprint(A('1.2.3.4'))", True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_socket {" in out.stdout)==used
        check("socket: runtime included only on actual use", socket_runtime_inclusion)
        check("concurrent: completed Future, aliases and identity", positive, """
            import concurrent.futures
            import concurrent.futures as F
            from concurrent import futures as M
            from concurrent.futures import Future as C
            a=C()
            b=a
            c=F.Future()
            print(bool(a), a is b, a == b, a != c)
            print(b.set_result(5), a.result(), b.result())
            a=M.Future()
            a.set_result(-11)
            c.set_result(b.result()+a.result())
            print(b.result(), a.result(), c.result())
            d=concurrent.futures.Future()
            d.set_result(0)
            print(d.result(), bool(d), C() is C())
        """)
        check("concurrent: repeated set_result runtime failure", runtime_reject, """
            from concurrent.futures import Future as F
            a=F()
            a.set_result(2)
            a.set_result(3)
        """, 4, b"concurrent.futures.InvalidStateError: FINISHED", python_error=b"InvalidStateError: FINISHED")
        concurrent_prefix="import concurrent.futures as M\nfrom concurrent.futures import Future as F\na=F()\n"
        for statement in (
            "F(1)", "F(x=1)", "a.set_result()", "a.set_result(True)", "a.set_result(1.0)",
            "a.set_result(value=1)", "a.set_result(*[1])", "a.result(0)", "a.result(timeout=0)",
            "a.cancel()", "a.done()", "M.ThreadPoolExecutor()", "M.wait([])",
            "print(a)", "a < a", "a == 0", "a is None", "x=a.set_result(1)", "x=a.result",
            "from concurrent.futures import wait", "from concurrent import Future", "import concurrent",
        ):
            check("concurrent: atomic reject "+statement, rejection, concurrent_prefix+statement+"\n", line=4)
        def concurrent_runtime_inclusion():
            for source, used in (("print(7)",False),
                                 ("import concurrent.futures\nprint(7)",False),
                                 ("from concurrent.futures import Future as F\nprint(F().set_result(1))",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_concurrent {" in out.stdout)==used
        check("concurrent: runtime included only on actual use", concurrent_runtime_inclusion)
        check("asyncio: typed coroutine and sleep zero ordering", positive, """
            import asyncio as A
            from asyncio import sleep as pause, run as go
            def arg(n: int) -> int:
                print("arg", n)
                return n
            async def work(a: int, b: int) -> int:
                print("start", a, b)
                for i in range(a):
                    await pause(0)
                    print(i, await A.sleep(0))
                return a + b
            print(go(work(arg(3), arg(7))))
            print(A.run(work(0, -2)))
        """)
        asyncio_prefix = "import asyncio as A\nasync def job() -> int:\n    await A.sleep(0)\n    return 7\n"
        for statement in (
            "job()", "x=job()", "A.run(job)", "A.run(7)", "A.run(job(), debug=True)",
            "A.run(job(1))", "A.sleep(0)", "A.create_task(job())",
            "A.get_event_loop()", "A.run(job(), job())", "from asyncio import Task",
        ):
            check("asyncio: atomic reject "+statement, rejection, asyncio_prefix+statement+"\n", line=5)
        for expression in ("A.sleep(1)", "A.sleep(0.0)", "A.sleep(False)", "A.sleep(0, result=7)",
                           "A.sleep(delay=0)", "A.sleep()", "A.sleep(*[0])", "job()", "A.run(job())"):
            check("asyncio: reject await "+expression, rejection,
                  "import asyncio as A\nasync def job() -> None:\n    await "+expression+"\n", line=3)
        check("asyncio: reject nested run", rejection,
              "import asyncio as A\nasync def job() -> None:\n    pass\ndef f() -> None:\n    A.run(job())\n", line=5)
        def asyncio_runtime_inclusion():
            for source, used in (("print(7)",False),
                                 ("import asyncio\nprint(7)",False),
                                 (asyncio_prefix+"print(A.run(job()))\n",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_asyncio {" in out.stdout)==used
        check("asyncio: runtime included only on actual use", asyncio_runtime_inclusion)
        check("threading: Event shared flag and identity", positive, """
            import threading as T
            from threading import Event as E
            a=E()
            b=a
            c=T.Event()
            print(bool(a), a.is_set(), a is b, a == b, a == c)
            print(b.set(), a.is_set(), c.is_set())
            print(a.clear(), b.is_set(), bool(b))
            a.set()
            a=E()
            print(a.is_set(), b.is_set(), a is not b, a != b)
            print(E().set(), E().is_set(), E() is E())
            for i in range(10):
                a.set()
                print(a.is_set())
                a.clear()
                print(a.is_set())
        """)
        threading_imports = "import threading as T\nfrom threading import Event as E\na=E()\n"
        for statement in (
            "E(1)", "E(flag=True)", "T.Thread()", "T.Lock()", "a.wait()", "a.wait(1)",
            "a.isSet()", "a.set(1)", "a.clear(flag=True)", "a.is_set(*[])", "print(a)",
            "str(a)", "a < a", "a == 0", "a is None", "a._flag", "a._flag=True",
            "x=a.set()", "x=a.clear()", "x=a.set", "a=1", "from threading import Lock",
            "from threading import Event as bool", "x=E",
        ):
            check("threading: atomic reject "+statement, rejection, threading_imports+statement+"\n", line=4)
        def threading_runtime_inclusion():
            for source, used in (("print(7)",False),
                                 ("import threading\nprint(7)",False),
                                 ("from threading import Event as E\nprint(E().is_set())",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_threading {" in out.stdout)==used
        check("threading: runtime included only on actual use", threading_runtime_inclusion)
        check("queue: FIFO aliases and evaluation order", positive, """
            import queue as Q
            from queue import SimpleQueue as S
            q=S()
            a=q
            b=Q.SimpleQueue()
            print(bool(q), q.empty(), b.empty())
            print(q.put(8), a.put(-4), q.empty(), b.empty())
            print(a.get_nowait(), q.get_nowait(), q.empty())
            q.put(9)
            q.put(a.get_nowait())
            q=S()
            print(q.empty(), a.empty(), a.get_nowait(), a.empty())
            for i in range(4096):
                b.put(i)
            for i in range(4096):
                print(b.get_nowait())
            print(b.empty(), bool(S()))
            b.put(55)
            print(b.get_nowait(), b.empty())
        """)
        check("queue: empty runtime failure", runtime_reject, """
            import queue as Q
            q=Q.SimpleQueue()
            q.get_nowait()
        """, 3, b"queue.Empty", python_error=b"queue.Empty")
        check("queue: bounded capacity failure", runtime_reject, """
            from queue import SimpleQueue as S
            q=S()
            for i in range(4097):
                q.put(i)
        """, 4, b"SimpleQueue subset limit: at most 4096 pending values")
        queue_imports = "import queue as Q\nfrom queue import SimpleQueue as S\nq=S()\n"
        for statement in (
            "S(1)", "S(maxsize=3)", "Q.Queue()", "Q.LifoQueue()",
            "q.put()", "q.put(True)", "q.put(1.0)", "q.put('x')", "q.put([1])",
            "q.put(1, False)", "q.put(item=1)", "q.put(1, timeout=1)",
            "q.get_nowait(0)", "q.empty(1)", "q.get()", "q.put_nowait(1)", "q.qsize()",
            "print(q)", "print(q==q)", "print(q is q)", "print(len(q))",
            "from queue import Empty", "from queue import SimpleQueue as print", "r=S", "q=1",
        ):
            check("queue: atomic reject "+statement, rejection, queue_imports+statement+"\n", line=4)
        def queue_runtime_inclusion():
            for source, used in (("print(7)",False),
                                 ("import queue\nprint(7)",False),
                                 ("from queue import SimpleQueue as S\nq=S()\nprint(q.empty())",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_queue {" in out.stdout)==used
        check("queue: runtime included only on actual use", queue_runtime_inclusion)
        check("weakref: aliases and last strong drop", positive, """
            import array as A
            import weakref as W
            from weakref import ref as R
            a = A.array('B')
            b = a
            r = W.ref(a)
            alias = r
            other = R(a)
            print(bool(r), bool(r()), r() is None, r() is a, a is r(), r() is other())
            a.append(7)
            hold = r()
            print(bool(hold), hold is a, hold is other())
            a = A.array('B')
            del b
            print(alias() is not None, alias() is not a)
            del hold
            print(alias() is None, other() is None, bool(r()), bool(r))
            del a
            a = A.array('B')
            print(R(A.array('B'))() is None, R(a)() is a)
            del r
            print(alias() is None)
        """)
        weak_imports = "import array as A\nimport weakref as W\na=A.array('B')\nr=W.ref(a)\n"
        for statement in (
            "W.ref()", "W.ref(a, None)", "W.ref(a, callback=None)", "W.ref(object=a)",
            "W.ref([])", "W.ref('x')", "W.proxy(a)", "W.getweakrefs(a)", "r(1)",
            "print(r)", "print(r())", "print(r == r)", "print(r is r)", "print(r()==None)",
            "print(r() is None is r())", "r().append(1)", "len(r())", "del a, r",
            "x=1; del x", "del missing", "r=2", "r().tobytes()",
        ):
            check("weakref: atomic reject "+statement, rejection, weak_imports+statement+"\n", line=5)
        def weakref_runtime_inclusion():
            for source, used in (("print(7)",False),
                                 ("import weakref\nprint(7)",False),
                                 ("from array import array\nimport weakref\na=array('B')\nprint(len(a))",False),
                                 ("from array import array\nfrom weakref import ref\na=array('B')\nprint(ref(a)() is a)",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"pub mod weakref {" in out.stdout)==used
        check("weakref: runtime included only on actual use", weakref_runtime_inclusion)
        check("doctest: native example fields", positive, """
            import doctest as D
            from doctest import DocTestParser as P
            for ex in D.DocTestParser().get_examples("Heading\\n  >>> 1 + 2\\n  3  \\n\\n  >>> # comment\\n  >>> if True:\\n  ...     print(9)\\n  9"):
                print(ex.source, ex.want, ex.lineno, ex.indent)
            for ex in P().get_examples("    >>> x\\n    answer\\n"):
                print(ex.source, ex.want, ex.lineno, ex.indent)
        """)
        doctest_imports = "import doctest as D\nfrom doctest import DocTestParser as P\n"
        for statement in (
            "P()", "x=P().get_examples('>>> 1')", "print(P().get_examples('>>> 1'))",
            "for e in P().get_examples('>>>1'):\n    print(e.source)",
            "for e in P().get_examples('>>> 1\\t'):\n    print(e.source)",
            "for e in P().get_examples('>>> 1 # doctest: +SKIP'):\n    print(e.lineno)",
            "for e in P().get_examples('>>> 1'):\n    print(e.options)",
            "for e in P().get_examples('>>> 1'):\n    e.source='x'",
            "for e in P().get_examples('>>> 1'):\n    print(e)",
            "for e in P().get_examples('>>> 1'):\n    print(e==e)",
            "for e in P().get_examples('>>> 1', 'name'):\n    print(e.source)",
        ):
            check("doctest: atomic reject "+statement, rejection, doctest_imports+statement+"\n", line=3 if "\n" not in statement or ">>>1" in statement or "\\t" in statement or "doctest:" in statement or "'name'" in statement else 4)
        def doctest_runtime_inclusion():
            for source, used in (("print(7)",False),("import doctest\nprint(7)",False),
                                 ("from doctest import DocTestParser as P\nfor e in P().get_examples('>>> 1'):\n    print(e.lineno)",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_doctest {" in out.stdout)==used
        check("doctest: runtime included only on actual use", doctest_runtime_inclusion)
        check("unittest: native assertion and evaluate once", positive, """
            import unittest as U
            from unittest import TestCase as T
            def tap(x: int) -> int:
                print(x)
                return x
            U.TestCase().assertEqual(tap(4), tap(4))
            T().assertEqual("ёж", "ёж")
            a=[1,2]
            b=a
            T().assertEqual(a,b)
            U.TestCase().assertEqual(a,[1,2])
            print("ok")
        """)
        unittest_imports = "import unittest as U\nfrom unittest import TestCase as T\n"
        for statement in (
            "T()", "T('runTest').assertEqual(1,1)", "T().assertEqual(1)", "T().assertEqual(1,1,'msg')",
            "T().assertEqual(1,1,msg='msg')", "T().assertEqual(1,True)", "T().assertEqual(1,1.0)",
            "T().assertEqual('1',1)", "T().assertEqual([1],(1,))", "T().assertTrue(True)",
            "case=T()", "f=T().assertEqual", "print(T().assertEqual(1,1))",
            "x=T().assertEqual(1,1)", "T().assertEqual(*[1,1])",
        ):
            check("unittest: atomic reject "+statement, rejection, unittest_imports+statement+"\n", line=3)
        check("unittest: builtin shadow reject", rejection, "from unittest import TestCase as print\n", line=1)
        def unittest_runtime_inclusion():
            for source, used in (("print(7)",False),("import unittest\nprint(7)",False),
                                 ("from unittest import TestCase as T\nT().assertEqual(1,1)",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_unittest {" in out.stdout)==used
        check("unittest: runtime included only on actual use", unittest_runtime_inclusion)
        def warnings_differential():
            source = """import warnings as W
from warnings import warn as Notify, simplefilter as Filter
def send(s: str) -> None:
    Notify(s, UserWarning)
send("one")
send("one")
send("two")
Filter("default")
send("one")
W.simplefilter("ignore")
send("ignored")
W.simplefilter("always")
send("ёж")
send("ёж")
Filter("default")
send("one")
W.warn("one")
print("done")
"""
            folder, path = case(source)
            isolate = folder / "empty runtime directory"
            isolate.mkdir()
            ref = run([sys.executable, "-I", "-X", "utf8", "-c",
                       "exec(compile(" + repr(source) + ", " + repr(path.name) + ", 'exec'))"],
                      isolate)
            assert ref.returncode == 0, desc(ref)
            rust, binary = folder/"warnings.rs", folder/("warnings.exe" if os.name == "nt" else "warnings")
            result = run([sys.executable, converter, path, "-o", rust], folder)
            assert result.returncode == 0, desc(result)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            path.unlink()
            result = run([binary], isolate, native_env)
            elapsed["native"] += 1
            assert result.returncode == 0 and result.stdout == ref.stdout and result.stderr == ref.stderr, desc(result)
        check("warnings: UserWarning filtering and line deduplication", warnings_differential)
        warning_imports = "import warnings as W\nfrom warnings import warn as Notify, simplefilter as Filter\n"
        for statement in (
            "Notify()", "Notify(1)", "Notify('x', RuntimeWarning)", "Notify('x', category=UserWarning)",
            "Notify('x', UserWarning, 2)", "Notify(*['x'])", "Filter('error')", "Filter('once')",
            "Filter('module')", "Filter('ignore', UserWarning)", "Filter(action='always')",
            "a='default'; Filter(a)", "x=Notify('x')", "print(Filter('default'))", "W.resetwarnings()",
            "UserWarning='x'; Notify('x', UserWarning)",
        ):
            check("warnings: atomic reject "+statement, rejection, warning_imports+statement+"\n", line=3)
        check("warnings: future category shadow rejected", rejection,
              warning_imports+"Notify('x', UserWarning)\nUserWarning='x'\n", line=3)
        check("warnings: import alias builtin shadow rejected", rejection,
              "from warnings import warn as UserWarning\n", line=1)
        def warnings_runtime_inclusion():
            for source, used in (("print(7)",False),("import warnings\nprint(7)",False),
                                 ("from warnings import warn as W\nW('x')",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_warnings {" in out.stdout)==used
        check("warnings: runtime included only on actual use", warnings_runtime_inclusion)
        check("traceback: builtin ValueError messages, aliases, lists and loops", positive, r"""
            import traceback as T
            from traceback import format_exception_only as F
            def lookup(s: str) -> str:
                return F(ValueError(s))[0]
            s="ошибка\n'\t\"\x00"
            a=F(ValueError(s))
            b=T.format_exception_only(ValueError,ValueError(s))
            c=a
            print(a,b,c,len(c),bool(c),str(a),a==b,a!=b,lookup(s))
            print(a[-1], F(ValueError()), F(ValueError,ValueError()), F(ValueError('')))
            for line in c:
                print(line)
            for line in F(ValueError()):
                print(line)
            """)
        for index in ("1", "-2", "170141183460469231731687303715884105727",
                      "-170141183460469231731687303715884105728"):
            token = (b"cannot fit 'int' into an index-sized integer" if len(index)>5 else b"list index out of range")
            check("traceback: runtime boundary "+index, runtime_reject,
                  "import traceback as T\nprint(T.format_exception_only(ValueError())["+index+"])\n", 2, token, python_error=b"IndexError")
        traceback_imports="import traceback as T\nfrom traceback import format_exception_only as F\n"
        for statement in (
            "F()", "F(value=ValueError())", "F(ValueError('x','y'))", "F(ValueError(0))",
            "F(ValueError(True))", "F(ValueError(None))", "F(ValueError(b'x'))", "F(ValueError(*['x']))",
            "F(ValueError(message='x'))", "F(TypeError('x'))", "F(TypeError,ValueError())",
            "F(None,ValueError())", "F(ValueError)", "F('x')", "e=ValueError('x')",
            "raise ValueError('x')", "print(F(ValueError())[:])", "print(F(ValueError())[True])",
            "F(ValueError()).append('x')", "F(ValueError())[0]='x'", "print(F(ValueError())<F(ValueError()))",
            "T.format_exc()", "print(T.TracebackException)",
        ):
            check("traceback: atomic reject "+statement, rejection, traceback_imports+statement+"\n", line=3)
        for statement in ("from traceback import *", "from traceback import format_exc",
                          "import traceback as print", "from traceback import format_exception_only as ValueError"):
            check("traceback: atomic reject "+statement, rejection, statement+"\n", line=1)
        check("traceback: future global ValueError binding rejected", rejection,
              traceback_imports+"F(ValueError())\nValueError='x'\n", line=3)
        def traceback_runtime_inclusion():
            for source, used in (("print(7)",False),("import traceback\nprint(7)",False),
                                 ("from traceback import format_exception_only as F\nprint(F(ValueError()))",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_traceback {" in out.stdout)==used
        check("traceback: runtime included only on actual use", traceback_runtime_inclusion)
        check("dis: all opcode names including placeholders and negative indices", positive, """
            import dis as D
            from dis import opname as Names
            def lookup(i: int) -> str:
                return D.opname[i]
            for i in range(-267,267):
                print(i, lookup(i), Names[i])
            print(Names[1+2], D.opname[-1])
            """)
        for index in ("267", "-268", "170141183460469231731687303715884105727",
                      "-170141183460469231731687303715884105728"):
            token = (b"cannot fit 'int' into an index-sized integer" if len(index)>5 else b"list index out of range")
            check("dis: runtime boundary "+index, runtime_reject,
                  "import dis as D\nprint(D.opname["+index+"])\n", 2, token, python_error=b"IndexError")
        dis_imports = "import dis as D\nfrom dis import opname as Names\n"
        for statement in (
            "print(D.opname)", "print(Names)", "alias=Names", "print(D.opname[:])",
            "print(Names[0:2])", "print(Names[True])", "print(Names[1.0])",
            "print(Names['0'])", "print(Names[b'0'])", "print(Names[None])",
            "print(Names[1,2])", "Names[0]='x'", "D.opname=[]", "Names=[]",
            "Names.append('x')", "D.other(0)", "print(D.opmap)",
        ):
            check("dis: atomic reject "+statement, rejection, dis_imports+statement+"\n", line=3)
        for statement in ("from dis import *", "from dis import opmap", "import dis as print", "from dis import opname as __annotations__"):
            check("dis: atomic reject "+statement, rejection, statement+"\n", line=1)
        def dis_runtime_inclusion():
            for source, used in (("print(7)",False),("import dis\nprint(7)",False),
                                 ("from dis import opname as N\nprint(N[0])",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_dis {" in out.stdout)==used
        check("dis: runtime included only on actual use", dis_runtime_inclusion)
        check("keyword: complete hard and soft tables, dynamic strings/aliases", positive, r"""
            import keyword as K
            from keyword import iskeyword as H, issoftkeyword as S
            def check_word(s: str) -> bool:
                print(H(s), K.issoftkeyword(s), S(s), K.iskeyword(s))
                return H(s) or S(s)
            for i in range(3):
                word = "match" if i == 0 else "if" if i == 1 else "Match"
                print(check_word(word))
            print(check_word("ca" + "se"), check_word("TYPE"), check_word("тест"))
            print(H("False"), H("True"), H("None"), S("_"), S("type"))
            print(H(""), H(" if"), S("match\n"), S("match\x00"), H("ｉｆ"))
            """)
        keyword_imports = "import keyword as K\nfrom keyword import iskeyword as H, issoftkeyword as S\n"
        for statement in (
            "H()", "S('x','y')", "H(s='if')", "S(*['type'])", "H(**{})",
            "H(1)", "S(True)", "S(1.0)", "S(b'type')", "H(None)", "H([1])",
            "print(H)", "print(K.kwlist)", "print(K.softkwlist)", "K.other('if')",
            "K.iskeyword=1", "K.kwlist=[]",
        ):
            check("keyword: atomic reject " + statement, rejection,
                  keyword_imports+statement+"\n", line=3)
        for statement in ("from keyword import *", "from keyword import kwlist",
                          "from keyword import iskeyword as print", "import keyword as __annotations__"):
            check("keyword: atomic reject " + statement, rejection, statement+"\n", line=1)
        def keyword_runtime_inclusion():
            for source, used in (("print(7)",False),("import keyword\nprint(7)",False),
                                 ("from keyword import issoftkeyword as S\nprint(S('case'))",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_keyword {" in out.stdout)==used
        check("keyword: runtime included only on actual use",keyword_runtime_inclusion)
        check("tokenize: native assignment tokens, aliases, fields and coordinates", positive, r"""
            import tokenize as T
            import io as I
            from tokenize import generate_tokens as G, tok_name as Names
            from io import StringIO as S
            for tok in G(S("x = 0x_ff\t \r\n").readline):
                alias=tok
                print(tok, str(alias))
                print(T.tok_name[tok.type], Names[alias.exact_type], tok.type, tok.exact_type)
                print(tok.string, alias.line, tok.start, tok.end)
                print(tok.start[0], tok.start[-1], tok.end[-2], tok.end[1])
            print(tok, bool(tok))
            for tok in T.generate_tokens(I.StringIO("y=123  ").readline):
                print(tok)
            """)
        tokenize_imports = "import tokenize as T\nimport io as I\nfrom tokenize import generate_tokens as G, tok_name as N\nfrom io import StringIO as S\n"
        for statement in (
            "G(S('x=1').readline)", "S('x=1')", "print(N)", "for t in G(S('x=1').readline()): pass",
            "for t in G(S('x=1').readline, 1): pass", "for t in G(S(initial_value='x=1').readline): pass",
            "for t in G(S(' x=1').readline): pass", "for t in G(S('x=-1').readline): pass",
            "for t in G(S('x=1.5').readline): pass", "for t in G(S('x=1#hi').readline): pass",
            "for t in G(S('x=1\\r').readline): pass", "for t in G(S('x=1\\nx=2').readline): pass",
            "for t in G(S('x=0b2').readline): pass", "for t in G(S('x=1__2').readline): pass",
            "for t in G(S('я=1').readline): pass", "for t in G(S('x=1').readline): print(t[0])",
            "for t in G(S('x=1').readline): print(t.start[2])",
            "for t in G(S('x=1').readline): print(t==t)",
            "for t in G(S('x=1').readline): print(N[1])",
            "for t in G(S('x=1').readline): print(t.bad)",
        ):
            check("tokenize: atomic reject " + statement, rejection,
                  tokenize_imports+statement+"\n", line=5)
        def tokenize_runtime_inclusion():
            for source, used in (("print(7)",False),("import tokenize\nprint(7)",False),
                                 ("from io import StringIO as S\nfrom tokenize import generate_tokens as G\nfor t in G(S('x=1').readline): print(t)",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_tokenize {" in out.stdout)==used
        check("tokenize: runtime included only on actual use",tokenize_runtime_inclusion)
        check("ast: native node metadata, BFS, aliases and coordinates", positive, """
            import ast as A
            from ast import parse as P, dump as D, walk as W
            tree=P("x + 1",mode='eval')
            same=tree
            print(A.dump(tree))
            print(D(same,include_attributes=True))
            for n in W(tree):
                print(D(n,include_attributes=True))
            print(D(n), bool(n))
            q=P("1/0",mode='eval')
            print(D(q))
            for n in A.walk(P("-(x // 2)**3 + (4 % 5)", mode='eval')):
                print(D(n))
                if D(n) == "Mult()":
                    break
            """)
        for statement in (
            "P('x')", "P('x', 'eval')", "P('x',mode='exec')", "P('x', mode='eval', filename='a')",
            "x='x'; P(x,mode='eval')", "P('x(',mode='eval')", "P('x()',mode='eval')",
            "P('x.attr',mode='eval')", "P('True',mode='eval')", "P('1.5',mode='eval')",
            "P('я',mode='eval')", "P('x & y',mode='eval')", "P('x if y else z',mode='eval')",
            "P('x',mode='eval').body", "D(t,False)", "D(t,include_attributes=1)",
            "D(t,annotate_fields=False)", "D(t,indent=2)", "W(t)", "print(t)", "print(t==t)",
            "t.body=1", "from ast import literal_eval", "from ast import parse as print",
        ):
            check("ast: atomic reject "+statement, rejection,
                  "from ast import parse as P, dump as D, walk as W\nt=P('x + 1',mode='eval')\n"+statement+"\n", line=3)
        def ast_runtime_inclusion():
            for source, used in (("print(7)",False),("import ast\nprint(7)",False),
                                 ("from ast import parse as P, dump as D\nprint(D(P('x',mode='eval')))",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_ast {" in out.stdout)==used
        check("ast: runtime included only on actual use",ast_runtime_inclusion)
        if sys.version_info[:2] == (3,12):
            check("inspect: typed signatures with positional-only separators and aliases", positive, """
                import inspect as I
                from inspect import signature as S
                def empty() -> None:
                    pass
                def first(a: int, /, b: str, c: complex) -> bool:
                    return a > 0
                def only(_v: bytes, /) -> bytes:
                    return _v
                def normal(x_2: float, y: bool) -> float:
                    return x_2
                def wrapper() -> str:
                    return str(S(first))
                print(str(I.signature(empty)))
                text = str(S(first))
                print(text, text == wrapper())
                print(str(S(only)), str(I.signature(normal)))
                print("signature: " + text)
                """)
        for statement in (
            "x=S(f)", "print(S(f))", "S(f)", "str(S(f).parameters)",
            "str(S())", "str(S(f, f))", "str(S(f, follow_wrapped=False))",
            "str(S(obj=f))", "str(S(*[f]))", "str(S(**{}))",
            "str(S(1))", "str(S(f(1)))", "str(S(print))", "str(S(lambda: 0))",
            "str(S(missing))", "from inspect import getsource", "from inspect import signature as print",
            "from inspect import signature as __annotations__", "str(S(f), encoding='utf8')",
        ):
            check("inspect: atomic reject "+statement, rejection,
                  "import inspect as I\nfrom inspect import signature as S\ndef f(x: int) -> int: return x\n"+statement+"\n", line=4)
        for label, source, line in (
            ("default", "import inspect\ndef f(x: int=1) -> int: return x\nprint(str(inspect.signature(f)))", 2),
            ("decorated", "import inspect\n@print\ndef f(x: int) -> int: return x\nprint(str(inspect.signature(f)))", 3),
            ("shadow annotation", "import inspect\nimport math as complex\ndef f(x: complex) -> complex: return x\nprint(str(inspect.signature(f)))", 4),
            ("Unicode name", "import inspect\ndef f(имя: int) -> int: return имя\nprint(str(inspect.signature(f)))", 3),
            ("long name", "import inspect\ndef f("+("x"*65)+": int) -> None: pass\nprint(str(inspect.signature(f)))", 3),
            ("too many parameters", "import inspect\ndef f("+", ".join(f"x{i}: int" for i in range(65))+") -> None: pass\nprint(str(inspect.signature(f)))", 3),
            ("shadow builtins", "import inspect\ndef f() -> None: pass\n__builtins__=1\nprint(str(inspect.signature(f)))",4),
        ):
            check("inspect: atomic reject "+label,rejection,source+"\n",line=line)
        def inspect_runtime_inclusion():
            for source, used in (("print(7)",False),("import inspect\nprint(7)",False),
                                 ("from inspect import signature as S\ndef f() -> None: pass\nprint(str(S(f)))",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_inspect {" in out.stdout)==used
        check("inspect: runtime included only on actual use",inspect_runtime_inclusion)
        def contextlib_cli():
            folder, source = case("""
                import contextlib as C
                from contextlib import nullcontext as N
                import heapq
                def count(x: int) -> int:
                    print("enter", x)
                    return x
                def f(i: int) -> int:
                    with N(count(i)) as v:
                        return v + 1
                values = [1, 3]
                with C.nullcontext(values) as alias:
                    heapq.heappush(alias, 2)
                    print(alias, values)
                print(alias, values)
                with N("Привет") as text:
                    print(text)
                    with N(17) as inner:
                        print(inner)
                print(text, inner)
                with N(b"abc") as data:
                    print(data)
                with N(2.5) as real:
                    print(real)
                with N(3j) as z:
                    print(z)
                with N(True) as flag:
                    print(flag)
                with N(count(10)):
                    print("no target")
                with N(None):
                    pass
                with N():
                    print(f(42))
                for i in range(5):
                    with N(i) as local:
                        if i == 1:
                            continue
                        if i == 3:
                            break
                        print(local)
                print(local)
                """)
            expected = run([sys.executable, "-I", "-X", "utf8", source], folder)
            assert expected.returncode == 0, desc(expected)
            rust, binary = folder/"test.rs", folder/("test.exe" if os.name=="nt" else "test")
            translated = run([sys.executable, converter, source, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            actual = run([binary], folder, native_env)
            elapsed["native"] += 1
            assert (actual.returncode,actual.stdout,actual.stderr)==(expected.returncode,expected.stdout,expected.stderr), (desc(expected),desc(actual))
        if sys.version_info[:2] == (3,12):
            check("contextlib: nullcontext preserves value, aliases, scope and control", contextlib_cli)
        for statement in (
            "x=N(1)", "N()", "print(N(1))", "x=N(1).__enter__()",
            "with N(1,2): pass", "with N(enter_result=1): pass",
            "with N(*[1]): pass", "with N(**{}): pass", "with N(1) as (x,y): pass",
            "with N(1) as __builtins__: pass", "with N(1) as __annotations__: pass",
            "with N(1) as print: pass", "with N() as x: pass", "with N(None) as x: pass",
            "with N(1), N(2): pass", "with N(1) as x, N(2) as y: pass",
            "with N({'x':1}): pass", "with C.closing(1): pass", "from contextlib import closing",
            "from contextlib import nullcontext as print", "from contextlib import nullcontext as __annotations__",
            "with N(1) as N: pass", "x = 1; x = 's'",
        ):
            check("contextlib: atomic reject "+statement, rejection,
                  "import contextlib as C\nfrom contextlib import nullcontext as N\n"+statement+"\n", line=3)
        def contextlib_runtime_inclusion():
            for source, used in (("print(7)",False),("import contextlib\nprint(7)",False),
                                 ("from contextlib import nullcontext as N\nwith N(): pass",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_contextlib {" in out.stdout)==used
        check("contextlib: runtime included only on actual use", contextlib_runtime_inclusion)
        def logging_cli():
            folder, source = case("""
                import logging as L
                from logging import getLogger as G, StreamHandler as H
                def run(i: int) -> None:
                    logger = G('sample')
                    logger.warning('run %s '+str(i))
                    h = H()
                    logger.addHandler(h)
                    logger.addHandler(h)
                    logger.warning('hi 😀')
                a = L.getLogger('sample')
                h = L.StreamHandler()
                other = a
                other.addHandler(h)
                run(2)
                a.warning('Та же запись')
                if bool(h) and bool(other):
                    G('fresh').warning('fallback')
                print('done')
                """)
            expected = run([sys.executable, "-I", "-X", "utf8", source], folder)
            assert expected.returncode == 0, desc(expected)
            rust, binary = folder/"test.rs", folder/("test.exe" if os.name=="nt" else "test")
            translated = run([sys.executable, converter, source, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            actual = run([binary], folder, native_env)
            elapsed["native"] += 1
            assert (actual.returncode,actual.stdout,actual.stderr)==(expected.returncode,expected.stdout,expected.stderr), (desc(expected),desc(actual))
        if sys.platform.startswith("linux") and sys.version_info[:2] == (3,12):
            check("logging: shared logger, duplicate handler identity, stderr and fallback", logging_cli)
        for statement in (
            "G()", "G('')", "G('root')", "G('a.b')", "G('a b')", "G('я')",
            "G('x'*65)", "G(name='demo')", "G(2)", "n='demo'; G(n)",
            "H(2)", "H(stream=None)", "a=G('a'); a.warning()", "a=G('a'); a.warning(7)",
            "a=G('a'); a.warning('x=%s', 'y')", "a=G('a'); a.warning(msg='x')",
            "a=G('a'); a.warning('x', exc_info=True)", "a=G('a'); print(a.warning('x'))",
            "a=G('a'); a.addHandler()", "a=G('a'); a.addHandler(a)", "a=G('a'); a.addHandler(hdlr=H())",
            "a=G('a'); z=a.addHandler(H())", "a=G('a'); a.setLevel(20)", "a=G('a'); a.info('x')",
            "a=G('a'); a.removeHandler(H())", "h=H(); h.setFormatter(7)", "a=G('a'); print(a)",
            "h=H(); print(str(h))", "a=G('a'); print(a==a)", "h=H(); print(h==H())",
            "__annotations__=G('a')", "from logging import basicConfig", "from logging import getLogger as print",
        ):
            check("logging: atomic reject "+statement, rejection,
                  "from logging import getLogger as G, StreamHandler as H\n"+statement+"\n", line=2)
        def logging_runtime_inclusion():
            for source, used in (("print(7)",False),("import logging\nprint(7)",False),
                                 ("from logging import StreamHandler as H\nh=H()",True)):
                folder,path=case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode==0, desc(out)
                assert (b"mod py_logging {" in out.stdout)==used
        check("logging: runtime included only on actual use", logging_runtime_inclusion)
        def argparse_cli():
            folder, source = case("""
                import argparse as A
                from argparse import ArgumentParser as P
                import sys
                def build() -> str:
                    p=P()
                    other=p
                    if True:
                        other.add_argument('message')
                    args=p.parse_args()
                    print(args, str(args), bool(args), bool(other), args==p.parse_args())
                    return args.message
                print(build())
                p=A.ArgumentParser(prog='demo')
                p.add_argument('name')
                print(p.parse_args().name, sys.argv[-1])
                """)
            # Deliberately use a valid ASCII basename for default argparse prog.
            path = folder / "test.py"
            source.rename(path)
            native_env = {"PATH":"", "LC_ALL":"C.UTF-8", "COLUMNS":"80",
                          "PYTHONUTF8":"1", "PYTHONIOENCODING":"utf-8"}
            rust, binary = folder/"test.rs", folder/("test.exe" if os.name=="nt" else "test")
            translated = run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            for words in ([], ["hi"], [""], ["ä 😀"], ["-١٢"], ["--","--help"], ["--x"],
                          ["x","--"], ["x","--","z"], ["x","y"], ["--help"], ["-hh"],
                          ["--h=ok"], ["-hh=ok"], ["--x","z"], ["--x","--","-h"]):
                oracle = run([sys.executable, "-X", "utf8", path.name, *words], folder, native_env)
                actual = run([binary, path.name, *words], folder, native_env)
                elapsed["native"] += 1
                assert (actual.returncode,actual.stdout,actual.stderr)==(oracle.returncode,oracle.stdout,oracle.stderr), (words,desc(oracle),desc(actual))
        if sys.platform.startswith("linux") and sys.version_info[:2] == (3,12):
            check("argparse: default positional and help, native CLI stderr/stdout/status", argparse_cli)
        for statement in (
            "P('demo')", "P(prog=7)", "P(prog='a b')", "P(prog='x'*25)",
            "P(add_help=False)", "P(prog='demo', description='desc')",
            "P(**{})", "p=P(); p.add_argument()", "p=P(); p.add_argument('--flag')",
            "p=P(); p.add_argument('bad-name')", "p=P(); p.add_argument('_x')",
            "p=P(); p.add_argument('name',type=str)", "p=P(); p.add_argument('n', 'm')",
            "p=P(); n='name'; p.add_argument(n)", "p=P(); x=p.add_argument('name')",
            "p=P(); print(p.add_argument('name'))", "p=P(); p.parse_args([])",
            "p=P(); p.parse_args(args=[])", "p=P(); p.parse_known_args()",
            "p=P(); p.add_subparsers()", "p=P(); print(p)", "p=P(); print(p==p)",
            "p=P(); p.add_argument('name'); a=p.parse_args(); a.name='x'",
            "p=P(); p.add_argument('name'); a=p.parse_args(); print(a<a)",
            "from argparse import Namespace", "from argparse import ArgumentParser as print",
        ):
            check("argparse: atomic reject "+statement, rejection,
                  "from argparse import ArgumentParser as P\n"+statement+"\n", line=2)
        def argparse_runtime_inclusion():
            for source, used in (("print(7)",False),("import argparse\nprint(7)",False),
                                 ("from argparse import ArgumentParser as P\np=P()",True)):
                folder,path=case(source)
                out=run([sys.executable, converter, path], folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_argparse {" in out.stdout)==used
                assert (b"mod py_sys {" in out.stdout)==used
                assert (b"fn repr_arg(" in out.stdout)==used
        check("argparse: runtime included only on actual use", argparse_runtime_inclusion)
        check("sqlite3: parameters, aliases, evaluation order, integer row", positive, """
            import sqlite3 as S
            from sqlite3 import connect as C
            def tap(value: int) -> int:
                print(value)
                return value
            connection = C(':memory:')
            alias = connection
            one = S.connect(':memory:').execute('SELECT ?', (7,)).fetchone()
            row = alias.execute('  sElEcT  ? , ?, ? ;  ', [tap(-9223372036854775808), True, tap(9223372036854775807)]).fetchone()
            print(one, row, len(row), bool(row), row[-1], one[0], str(row), bool(connection))
            print(row < one, row != one, row == connection.execute('SELECT ?,?,?', [-9223372036854775808, 1, 9223372036854775807]).fetchone())
            snapshot = row
            for number in snapshot:
                print(number)
            for number in alias.execute('SELECT ?', (8,)).fetchone():
                print(number)
            if False:
                print(alias.execute('SELECT ?', (9223372036854775808,)).fetchone())
            """)
        check("sqlite3: sixteen bound projections", positive,
              "from sqlite3 import connect as C\nprint(C(':memory:').execute(" +
              repr("SELECT " + ",".join("?" for _ in range(16))) + ", " + repr(tuple(range(16))) + ").fetchone())\n")
        for value in (2**63, -2**63-1):
            check("sqlite3: integer overflow " + str(value), runtime_reject,
                  f"from sqlite3 import connect as C\nprint(C(':memory:').execute('SELECT ?', ({value},)).fetchone())\n",
                  2, b"OverflowError", python_error=b"OverflowError")
        for index in ("1", "-2", "2**63"):
            check("sqlite3: tuple index " + index, runtime_reject,
                  f"from sqlite3 import connect as C\nprint(C(':memory:').execute('SELECT ?', (5,)).fetchone()[{index}])\n",
                  2, b"IndexError", python_error=b"IndexError")
        for statement in (
            "C()", "C('example.db')", "C(database=':memory:')", "C(':memory:', 1)",
            "C(':memory:').cursor()", "C(':memory:').execute('SELECT ?', (1,))",
            "C(':memory:').execute('SELECT ?', (1,)).fetchone(1)",
            "C(':memory:').execute('SELECT 1', ()).fetchone()",
            "C(':memory:').execute('SELECT ? FROM table1', (1,)).fetchone()",
            "C(':memory:').execute('SELECT ?; SELECT ?', (1, 2)).fetchone()",
            "C(':memory:').execute('SELECT ?1', (1,)).fetchone()",
            "C(':memory:').execute('SELECT :value', (1,)).fetchone()",
            "C(':memory:').execute('SELECT /*x*/ ?', (1,)).fetchone()",
            "C(':memory:').execute('SELECT ?', (1, 2)).fetchone()",
            "C(':memory:').execute('SELECT ?', ('a',)).fetchone()",
            "C(':memory:').execute('SELECT ?', (None,)).fetchone()",
            "p=[1]; C(':memory:').execute('SELECT ?', p).fetchone()",
            "q='SELECT ?'; C(':memory:').execute(q, (1,)).fetchone()",
            "C(':memory:').execute('SELECT ?', (1,)).fetchall()",
            "print(C(':memory:'))", "c=C(':memory:'); print(c==c)",
            "r=C(':memory:').execute('SELECT ?', (1,)).fetchone(); r[0]=2",
            "from sqlite3 import Cursor", "from sqlite3 import connect as print",
        ):
            check("sqlite3: atomic reject " + statement, rejection,
                  "from sqlite3 import connect as C\n" + statement + "\n", line=2)
        def sqlite3_runtime_inclusion():
            for source, used in (("print(7)", False), ("import sqlite3\nprint(7)", False),
                                 ("from sqlite3 import connect as C\nprint(C(':memory:').execute('SELECT ?', (1,)).fetchone())", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_sqlite3 {" in out.stdout) == used
                assert b"mod py_tarfile {" not in out.stdout
        check("sqlite3: runtime included only on actual use", sqlite3_runtime_inclusion)
        import tarfile
        tbuffer = io.BytesIO()
        with tarfile.open(fileobj=tbuffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            i = tarfile.TarInfo("file-a")
            i.size = 3
            archive.addfile(i, io.BytesIO(b"abc"))
            i = tarfile.TarInfo("path/" + "q" * 100)
            archive.addfile(i)
            i = tarfile.TarInfo("folder")
            i.type = tarfile.DIRTYPE
            archive.addfile(i)
        twire = tbuffer.getvalue()[:3072+512]
        # Three member headers (one payload block) + exactly two zero blocks.
        twire = twire[:3072]
        check("tarfile: aliases, archive binding, prefix, directory, ordered names", positive, f"""
            import tarfile as T
            from io import BytesIO as B
            from tarfile import open as O
            from binascii import hexlify, unhexlify
            def decode(wire: bytes) -> str:
                return str(O(mode='r:', fileobj=B(wire)).getnames())
            wire = {twire!r}
            a = T.open(fileobj=B(unhexlify(hexlify(wire))), mode='r:')
            b = a
            names = b.getnames()
            print(names, len(names), bool(names), names[-1], names == a.getnames())
            print(decode(wire))
            for name in names:
                print(name)
            for name in O(mode='r:', fileobj=B(wire)).getnames():
                print(name)
            buf = B(b"ok")
            print(buf.read(), b.getnames()[0])
            if False:
                print(O(mode='r:', fileobj=B(b'bad')).getnames())
            """)
        bad_tar = bytearray(twire)
        bad_tar[0] ^= 1
        check("tarfile: checked header checksum", runtime_reject,
              f"from io import BytesIO as B\nfrom tarfile import open as O\nprint(O(fileobj=B({bytes(bad_tar)!r}), mode='r:').getnames())\n",
              3, b"checksum mismatch", python_error=b"ReadError")
        check("tarfile: empty archive names", positive,
              f"from io import BytesIO as B\nfrom tarfile import open as O\nprint(O(fileobj=B({bytes(1024)!r}), mode='r:').getnames())\n")
        for statement in (
            "O()", "O('x')", "O(B(b'x'))", "O(fileobj=B())", "O(fileobj=B(b'x'), mode='r')",
            "O(fileobj=B(b'x'), mode='r:gz')", "O(fileobj=B(b'x'), mode='r:', name=None)",
            "O(fileobj=B(b'x'), mode=B(b'r:'))", "buf=B(b'x'); O(fileobj=buf, mode='r:')",
            "O(fileobj=B(b'x'), mode='r:').close()", "O(fileobj=B(b'x'), mode='r:').getnames(1)",
            "O(fileobj=B(b'x'), mode='r:').extractall()", "from tarfile import TarInfo",
            "from tarfile import open as print", "f=O", "print(O(fileobj=B(b'x'), mode='r:'))",
            "a=O(fileobj=B(b'x'), mode='r:'); print(a==a)", "a=O(fileobj=B(b'x'), mode='r:'); a.getnames()[0]='a'",
        ):
            check("tarfile: atomic reject " + statement, rejection,
                  "import tarfile as T\nfrom tarfile import open as O\nfrom io import BytesIO as B\n" + statement + "\n", line=4)
        def tarfile_runtime_inclusion():
            for source, used in (("print(7)", False), ("import tarfile\nprint(7)", False),
                                 ("from io import BytesIO as B\nfrom tarfile import open as O\nprint(O(fileobj=B(b'x'), mode='r:').getnames())", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_tarfile {" in out.stdout) == used
                assert b"mod py_zipfile {" not in out.stdout
        check("tarfile: runtime included only on actual use", tarfile_runtime_inclusion)
        def shutil_positive():
            folder, path = case("""
                import shutil as S
                from shutil import copyfile as cp
                def lhs() -> str:
                    print("left")
                    return "source.dat"
                def rhs() -> str:
                    print("right")
                    return "копия🦀.dat"
                print(cp(lhs(), rhs()))
                print(S.copyfile("копия🦀.dat", "second.dat"))
            """)
            binary, rust = folder / "test", folder / "test.rs"
            data = bytes(range(256)) * 257
            reference, native = folder / "reference", folder / "native"
            for d in (reference, native):
                d.mkdir(mode=0o700)
                (d / "source.dat").write_bytes(data)
            expected = run([sys.executable,path], reference)
            assert expected.returncode == 0, desc(expected)
            translated = run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode == 0, desc(translated)
            assert sorted(p.name for p in native.iterdir()) == ["source.dat"]
            built = run([rustc,"--edition=2021","-O",rust,"-o",binary],folder)
            assert built.returncode == 0, desc(built)
            elapsed["native"] += 1
            actual = run([binary],native)
            assert actual.returncode == 0 and expected.stdout == actual.stdout, desc(actual)
            for name in ("source.dat","копия🦀.dat","second.dat"):
                assert (reference/name).read_bytes() == (native/name).read_bytes() == data
            assert (native/"копия🦀.dat").stat().st_mode & 0o777 == 0o600
        if sys.platform.startswith("linux") and os.uname().machine == "x86_64":
            check("shutil: exclusive byte copy in private synthetic cwd", shutil_positive)
        for statement in (
            "cp()", "cp('a')", "cp('a','b','c')", "cp(1,'b')", "cp('a',b'b')",
            "cp(src='a',dst='b')", "cp('a','b',follow_symlinks=False)",
            "cp(*('a','b'))", "from shutil import copy", "from shutil import copyfile as print",
            "S.copytree('a','b')", "f=cp",
        ):
            check("shutil: atomic reject " + statement, rejection,
                  "import shutil as S\nfrom shutil import copyfile as cp\n" + statement + "\n", line=3)
        def shutil_runtime_inclusion():
            for source, used in (("print(7)", False), ("import shutil\nprint(7)", False),
                                 ("from shutil import copyfile as C\nprint(C('a','b'))", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_shutil {" in out.stdout) == used
        check("shutil: runtime included only on actual use", shutil_runtime_inclusion)
        def tempfile_positive():
            folder, path = case("""
                from tempfile import TemporaryDirectory as T
                with T() as d:
                    print(d)
                print(d)
            """)
            isolate = folder / "private synthetic"
            isolate.mkdir(mode=0o700)
            env = {"PATH": "", "TMPDIR": str(isolate.resolve()), "PYTHONUTF8": "1"}
            oracle = run([sys.executable, path], folder, env)
            assert oracle.returncode == 0 and not list(isolate.iterdir()), desc(oracle)
            rust, binary = folder / "test.rs", folder / "test"
            translated = run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            elapsed["native"] += 1
            actual = run([binary], folder, env)
            assert actual.returncode == 0 and not list(isolate.iterdir()), desc(actual)
            for raw in (oracle.stdout, actual.stdout):
                first, second = raw.decode().splitlines()
                assert first == second and Path(first).parent == isolate.resolve()
                assert Path(first).name.startswith("tmp")
        if sys.platform.startswith("linux"):
            check("tempfile: private directory lifetime", tempfile_positive)
        for statement in (
            "T()", "x=T()", "with T():\n    pass",
            "with T(prefix='a') as d:\n    pass",
            "with T() as a, T() as b:\n    pass",
            "with T() as (a,b):\n    pass",
            "from tempfile import mkdtemp",
            "from tempfile import TemporaryDirectory as print",
        ):
            check("tempfile: reject " + statement, rejection,
                  "from tempfile import TemporaryDirectory as T\n" + statement + "\n", line=2)
        # Dedicated synthetic working directory; no actual cwd entries are read.
        def glob_positive(source, names):
            folder, path = case(source)
            synthetic_env = {"PATH": "", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
            isolate = folder / "synthetic directory"
            isolate.mkdir()
            for name in names:
                (isolate / name).touch()
            (isolate / ".hidden").touch()
            (isolate / "directory").mkdir()
            (isolate / "directory" / "inside").touch()
            (isolate / "dangling").symlink_to("absent")
            oracle = run([sys.executable, "-X", "utf8", path], isolate, synthetic_env)
            assert oracle.returncode == 0, desc(oracle)
            rust, binary = folder / "test.rs", folder / "test"
            translated = run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            path.unlink()
            elapsed["native"] += 1
            actual = run([binary], isolate, synthetic_env)
            assert actual.returncode == 0 and sorted(actual.stdout.splitlines()) == sorted(oracle.stdout.splitlines()), (desc(actual), desc(oracle))
        if sys.platform.startswith("linux"):
            check("glob: visible names only, directories and dangling symlinks", glob_positive, """
                import glob as G
                for a in G.iglob("*"):
                    print(a)
            """, ["x", "строка 😀", "a b", "a.b", "star*"])
            check("glob: aliased functions, repeated loops and continue", glob_positive, """
                from glob import iglob as scan
                count = 0
                for a in scan("*"):
                    if a == "skip":
                        continue
                    count += 1
                    print(a)
                print(count)
                for b in scan("*"):
                    print(b)
            """, ["skip", "z", "a"])
        for statement in (
            "G.iglob('*')", "print(I('*'))", "x=I('*')", "for x in I('a*'):\n    pass",
            "for x in I('**'):\n    pass", "for x in I('./*'):\n    pass",
            "for x in I('../*'):\n    pass", "for x in I(b'*'):\n    pass",
            "for x in I():\n    pass", "for x in I('*', True):\n    pass",
            "for x in I('*', recursive=True):\n    pass",
            "for x in I('*', include_hidden=True):\n    pass",
            "for x in I('*', root_dir='.'): \n    pass",
            "for x in I('*', dir_fd=1):\n    pass",
            "for x in I(pathname='*'):\n    pass",
            "for x in I('*'+''):\n    pass", "for x in I(*['*']):\n    pass",
            "for x in G.glob('*'):\n    pass", "from glob import glob", "from glob import *",
            "from glob import iglob as print", "import glob as __annotations__",
        ):
            statement = statement.replace("\\n", "\n")
            check("glob: atomic reject " + statement, rejection,
                  "import glob as G\nfrom glob import iglob as I\n" + statement + "\n", line=3)
        def glob_runtime_inclusion():
            for source, used in (
                    ("print(7)", False), ("import glob\nprint(7)", False),
                    ("from glob import iglob as G\nprint(7)", False),
                    ("from glob import iglob as G\nfor x in G('*'):\n    print(x)", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_glob {" in out.stdout) == used
        check("glob: runtime included only on actual use", glob_runtime_inclusion)
        # Every argument and environment entry is explicitly synthetic.
        def sys_positive(source, words):
            folder, path = case(source)
            synthetic_env = {"PATH": "", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
            oracle = run([sys.executable, "-X", "utf8", path.name, *words], folder, synthetic_env)
            assert oracle.returncode == 0, desc(oracle)
            rust, binary = folder / "test.rs", folder / "test"
            translated = run([sys.executable, converter, path, "-o", rust], folder)
            assert translated.returncode == 0, desc(translated)
            built = run([rustc, "--edition=2021", "-O", rust, "-o", binary], folder)
            assert built.returncode == 0, desc(built)
            path.unlink()
            elapsed["native"] += 1
            actual = run([binary, path.name, *words], folder, synthetic_env)
            assert actual.returncode == 0 and actual.stdout == oracle.stdout, (desc(actual), desc(oracle))
        if sys.platform.startswith("linux"):
            check("sys: explicit argv0, snapshot/alias, repr, Unicode/empty values, direct and indirect for", sys_positive, """
                import sys as S
                from sys import argv as A
                items = other = S.argv
                print(items, other, str(A), len(S.argv), bool(items), items == A, items != other)
                print(items[0], A[-1], S.argv[len(items)-1])
                print(f"{A}")
                for a in S.argv:
                    print(a)
                for b in items:
                    print(b)
                for c in A:
                    print(c)
            """, ["a b", "", "строка 😀", "'quote", '"quote', "\\newline\n"])
            check("sys: only argv0, length, dynamic index, function alias read, nested comparisons", sys_positive, """
                from sys import argv as A
                def x(i: int) -> str:
                    return A[i]
                a = A
                print(len(a), a[-1], x(0), a == A == a)
                if A:
                    print("truthy")
                for b in A:
                    print(b)
            """, [])
        for statement in (
            "S.argv()", "A()", "A[1:]", "S.argv[0:2]", "A[True]", "A[1.0]",
            "S.argv[0]='x'", "S.argv=[]", "A=[]", "a=A\na.append('x')",
            "A.append('x')", "A.pop()", "A.clear()", "A[0]+= 'x'", "del A[0]",
            "A == []", "A < S.argv", "A is S.argv", "A + A", "len(S.path)",
            "S.exit(0)", "from sys import path", "from sys import *",
            "from sys import argv as print", "import sys as __annotations__",
            "__annotations__=A", "__builtins__=A",
        ):
            check("sys: atomic reject " + statement, rejection,
                  "import sys as S\nfrom sys import argv as A\n" + statement + "\n",
                  line=4 if statement.startswith("a=A\n") else 3)
        def sys_runtime_inclusion():
            for source, used in (
                    ("print(7)", False), ("import sys\nprint(7)", False),
                    ("from sys import argv as A\nprint(7)", False),
                    ("from sys import argv as A\nprint(A)", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_sys {" in out.stdout) == used
        check("sys: runtime included only on actual use", sys_runtime_inclusion)
        io_src = "import io as I\nfrom io import BytesIO as B\n"
        check("io: alias cursor, independent buffers and immutable snapshots", positive, """
            import io as I
            from io import BytesIO as B
            from base64 import b64encode as enc
            data = b'abcdef'
            a = b = B(data)
            other = I.BytesIO(data)
            snap = a.read(2)
            print(snap, b.tell(), other.tell())
            print(b.seek(-1, 1), a.read(2), b.tell())
            print(b.seek(100), a.read(), b.tell(), a.read(0), b.tell())
            print(a.seek(-2, 2), b.read(None), b.tell(), snap)
            alias = b
            b = B(b'xyz')
            print(alias.tell(), b.tell(), bool(b), bool(I.BytesIO()))
            print(enc(alias.read()), enc(b.read()), bool(B().read()))
        """)
        check("io: cursor evaluation order, typed bytes and loops", positive, """
            from io import BytesIO as B
            def snapshot(data: bytes) -> bytes:
                return B(data).read(2)
            q = B(b'abcdef')
            print(q.seek(q.seek(1), q.seek(2)), q.tell())
            print(q.seek(0), q.read(q.seek(1)), q.tell())
            print(q.seek(0), q.seek(-100, 1), q.seek(-100, 2))
            print(q.seek(0), snapshot(q.read(3)), q.tell())
            for i in range(4):
                print(q.read(1), q.tell())
            if False:
                q.seek(-1)
            print((q if True else B()).tell(), B().read(None))
        """)
        max_ssize = sys.maxsize
        check("io: platform position extrema and no allocation for seek", positive,
              io_src + f"a=B(b'abc')\nprint(a.seek({max_ssize}), a.read(), a.tell())\n"
              + f"print(a.seek({-max_ssize-1}, 1), a.read({-max_ssize-1}), a.tell())\n")
        for expression, message in (
            ("B().seek(-1)", "ValueError: negative seek value -1"),
            ("B().seek(0, 3)", "ValueError: invalid whence (3, should be 0, 1 or 2)"),
            (f"B().read({max_ssize+1})", "OverflowError: cannot fit 'int' into an index-sized integer"),
            (f"B().read({-max_ssize-2})", "OverflowError: cannot fit 'int' into an index-sized integer"),
            (f"B().seek({max_ssize+1})", "OverflowError: Python int too large to convert to C ssize_t"),
            (f"B().seek({-max_ssize-2})", "OverflowError: Python int too large to convert to C ssize_t"),
            ("B().seek(0, 2147483648)", "OverflowError: Python int too large to convert to C int"),
            ("B().seek(0, -2147483649)", "OverflowError: Python int too large to convert to C int"),
            (f"B(b'x').seek({max_ssize}, 2)", "OverflowError: new position too large"),
        ):
            check("io: precise error " + expression, runtime_reject, io_src + expression + "\n",
                  3, message.encode(), python_error=message.encode())
        for statement in (
            "B(None)", "B('x')", "B(b'', b'')", "B(initial_bytes=b'')", "B(*[])",
            "B().read(True)", "B().read(1.0)", "B().read(size=1)", "B().read(1,2)",
            "B().seek()", "B().seek(True)", "B().seek(0, False)", "B().seek(0, whence=1)",
            "B().seek(0,1,2)", "B().tell(0)", "B().write(b'x')", "B().close()",
            "B().getvalue()", "B().readline()", "B().getbuffer()", "B().closed",
            "len(B())", "print(B())", "str(B())", "B() == B()", "B() is B()",
            "B()[0]", "I.open('x')", "from io import StringIO",
            "from io import BytesIO as print", "import io as __annotations__",
            "__annotations__=B()", "__builtins__=B()", "obj: B = B()",
        ):
            check("io: atomic reject " + statement, rejection, io_src + statement + "\n", line=3)
        def io_runtime_inclusion():
            for source, used in (("print(7)", False), ("import io\nprint(7)", False),
                                 ("from io import BytesIO as B\nprint(B().tell())", True)):
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b"mod py_io {" in out.stdout) == used
        check("io: runtime included only on actual use", io_runtime_inclusion)
        color_src = "import colorsys as C\nfrom colorsys import rgb_to_hsv as rgb\n"
        check("colorsys: tuples, aliases, comparison, getattr-free use, unpacking", positive, """
            import colorsys as C
            from colorsys import rgb_to_hsv as rgb
            x = rgb(0.9, 0.3, 0.5)
            i = -1
            print(x, x[0], x[i], len(x), bool(x), str(x), f"{x}")
            h,s,v = x
            print(h,s,v)
            [h,s,v] = C.rgb_to_hsv(0.0, 0.5, 1.0)
            print(h,s,v)
            print(x == rgb(0.9, 0.3, 0.5), x != rgb(1.0, 0.0, 0.0))
            print(x > rgb(1.0,0.0,0.0), x <= x)
            print(C.rgb_to_hsv(-0.0, 0.0, -0.0), rgb(0.0, -0.0, -0.0))
            if False:
                print(rgb(1.1, 0.0, 0.0))
        """)
        check("colorsys: dynamic floats and subnormals, strict bits", positive, """
            from colorsys import rgb_to_hsv as rgb
            def hue(r: float, g: float, b: float) -> float:
                return rgb(r,g,b)[0]
            print(hue(1.0, 0.0, 5e-324))
            h,s,v = rgb(5e-324, 1e-323, 1.5e-323)
            print(h,s,v)
            h,s,v = rgb(-0.0, -0.0, 0.0)
            print(h,s,v)
            for i in range(10):
                a = float(i) / 10.0
                x,y,z = rgb(a, 0.2, 0.9)
                print(x,y,z)
        """, exact_floats=True)
        for val in ("-0.1", "1.1", "1e308 * 1e308", "(1e308 * 1e308) - (1e308 * 1e308)"):
            check(f"colorsys: explicit runtime subset guard {val}", runtime_reject,
                  color_src + f"print(rgb({val}, 0.0, 0.0))\n", 3,
                  b"colorsys.rgb_to_hsv requires finite float inputs in [0, 1]")
        for idx in ("3", "-4", str(1<<63), str(-(1<<63)-1)):
            token = ("cannot fit 'int' into an index-sized integer" if abs(int(idx)) > ((1<<63)-1)
                     else "tuple index out of range")
            check(f"colorsys: index {idx}", runtime_reject,
                  color_src + f"print(rgb(1.0, 0.0, 0.0)[{idx}])\n", 3,
                  ("IndexError: "+token).encode(), python_error=("IndexError: "+token).encode())
        for expression in (
            "rgb()", "rgb(0.0)", "rgb(0.0,0.0)", "rgb(0.0,0.0,0.0,0.0)",
            "rgb(0,0.0,0.0)", "rgb(0.0,False,0.0)", "rgb('0.0',0.0,0.0)",
            "rgb(r=0.0,g=0.0,b=0.0)", "rgb(*[0,0,0])", "rgb(**{})",
            "C.hsv_to_rgb(0.0,0.0,0.0)", "rgb(0.0,0.0,0.0)[0:1]",
            "rgb(0.0,0.0,0.0)[1.0]", "rgb(0.0,0.0,0.0).append(0.0)",
        ):
            check(f"colorsys: reject {expression}", rejection,
                  color_src + f"print({expression})\n", line=3)
        for source in (
            "from colorsys import *", "from colorsys import hsv_to_rgb",
            "from colorsys import rgb_to_hsv as print", "import colorsys as __annotations__",
        ):
            check(f"colorsys: reject import {source}", rejection, source+"\n", line=1)
        check("colorsys: reject repeated unpack target", rejection,
              color_src+"a,b,a=rgb(0.0,0.0,0.0)\n", line=3)
        graph_src = "import graphlib as G\nfrom graphlib import TopologicalSorter as T\n"
        check("graphlib: order, aliases, tuple consumption, Unicode", positive, r"""
            import graphlib as G
            from graphlib import TopologicalSorter as T
            from pathlib import PurePosixPath as P
            x = tuple(T({"end":["b","a","a"], "c":(), "b":["c"]}).static_order())
            print(x, x[0], x[-1], len(x), bool(x), str(x), f"{x}")
            print(tuple(G.TopologicalSorter(graph={}).static_order()))
            print(tuple(T({"a": ["x"], "a":[], "z":["a"]}).static_order()) == P("a","z").parts)
            print(tuple(T({"😃":["雪","\x00",'"',"'"]}).static_order()))
            print(tuple(T({"a":[]}).static_order()) < tuple(T({"z":[]}).static_order()))
        """)
        check("graphlib: cycles in unexecuted branch", positive, """
            from graphlib import TopologicalSorter as T
            if False:
                print(tuple(T({"a":["a"]}).static_order()))
            print(tuple(T({"x":[]}).static_order()))
        """)
        for graph in (
            {"a":["a"]}, {"a":["b"],"b":["a"]}, {"x":[], "a":["b"],"b":["a"]},
            {"雪":["'"],"'":["雪"]},
        ):
            import graphlib
            try:
                tuple(graphlib.TopologicalSorter(graph).static_order())
            except graphlib.CycleError as exc:
                token = ("CycleError: " + str(exc)).encode()
            check(f"graphlib: exact cycle {graph!r}", runtime_reject,
                  graph_src + f"print(tuple(T({graph!r}).static_order()))\n", 3, token, python_error=token)
        for expression in (
            "T({})", "T({}).static_order()", "list(T({}).static_order())",
            "tuple(T().static_order())", "tuple(T(graph=None).static_order())",
            "tuple(T([]).static_order())", "tuple(T({1:[]}).static_order())",
            "tuple(T({'a':[1]}).static_order())", "tuple(T({'a':{'b'}}).static_order())",
            "tuple(T({'a':'b'}).static_order())", "tuple(T({**{}}).static_order())",
            "tuple(T({'a':[*[]]}).static_order())", "tuple(T({'a'+ 'b':[]}).static_order())",
            "tuple(T({}).static_order(1))", "tuple(T({}).static_order(x=1))",
            "tuple(T({}).get_ready())", "tuple(T({}, graph={}).static_order())",
            "tuple(T({}).static_order())[:1]", "tuple(T({}).static_order()).append('x')",
        ):
            check(f"graphlib: reject {expression}", rejection,
                  graph_src + f"print({expression})\n", line=3)
        for statement in (
            "from graphlib import *", "from graphlib import CycleError",
            "from graphlib import TopologicalSorter as print", "import graphlib as __annotations__",
        ):
            check(f"graphlib: reject import {statement}", rejection, statement + "\n", line=1)
        check("graphlib: reject shadowed tuple", rejection,
              graph_src + "tuple = 4\nprint(tuple(T({}).static_order()))\n", line=4)
        nt_src = "import ntpath as NP\nfrom ntpath import splitdrive as S, basename as B\n"
        check("ntpath: Windows drives, UNC, aliases, tuple use and Unicode", positive, r"""
            import ntpath, math
            import ntpath as NP
            from ntpath import splitdrive, splitdrive as S, basename, basename as B
            from pathlib import PurePosixPath as P
            name = "🦆:" + "dir\\é"
            pair = S(name)
            print(pair, pair[0], pair[-1], len(pair), bool(pair), f"{pair}")
            print(pair == P("🦆:", "dir\\é").parts, S("a:b") < S("z:a"))
            print(NP.splitdrive(p="//?/uNc/sérver/shäre/file"), ntpath.basename("/\\host\\share/file"))
            print(splitdrive("x:/dir"), B(p=name), basename("a\\b/"), math.sqrt(4.0))
            print(S(""), bool(S("")), S("//abc"), B("//server/share"))
            print(S("\x00:\x7f/'\""), B("é:foo"), S("//./pipe/thing"))
            i = -2
            print(pair[i+1], B(S("C:/tmp/file")[1]))
        """)
        check("ntpath: supported expressions and evaluation", positive, """
            from ntpath import splitdrive, basename
            def echo(s: str)->str:
                print(s)
                return s
            name = "x:/first/"
            print(splitdrive(echo(name)))
            for i in range(3):
                name = splitdrive(name)[0] + basename("a/file")
                print(name, basename(echo(name)), bool(splitdrive(name)))
            print(basename("x") if len(name)>0 else "")
        """)
        for value in (2, -3, 2**63, -(2**63)-1):
            try:
                ("", "")[value]
            except IndexError as exc:
                error = ("IndexError: " + str(exc)).encode()
            check(f"ntpath: tuple index {value}", runtime_reject,
                  nt_src + f"print(S('x')[{value}])\n", 3, error, python_error=error)
        for expression in (
            "S()", "S(2)", "S(b'a')", "S(None)", "S(p='x', q='y')",
            "S('x', p='y')", "S(x='x')", "S(*['a'])", "S(**{'p':'x'})",
            "S('x','y')", r"S('\ud800')", "S('a')[:1]", "S('a')[True]",
            "S('a').append('x')", "S('a') == ['','a']",
            "B()", "B('a','b')", "B(1)", "B(b'a')", "B(p='a', q='b')",
            "B('a',p='b')", "B(x='a')", "B(*['a'])", "B(**{'p':'x'})",
            "NP.normpath('abc')", "NP.exists('a')", "NP.abspath('x')",
            "NP.join('a','b')", "B(True)",
        ):
            check(f"ntpath: reject {expression}", rejection,
                  nt_src + f"print({expression})\n", line=3)
        for statement in (
            "from ntpath import *", "from ntpath import exists",
            "from ntpath import splitdrive as print", "import ntpath as __annotations__",
        ):
            check(f"ntpath: reject import {statement}", rejection, statement + "\n", line=1)
        path_src = "import pathlib as PL\nfrom pathlib import PurePosixPath as P\n"
        check("pathlib: name and suffix, joined literal paths, imports and string result", positive, """
            import pathlib, math
            import pathlib as PL
            from pathlib import PurePosixPath, PurePosixPath as P
            name = P("one", "/two/./three", "../archive.tar.gz/").name
            print(name, len(name), bool(name), name + "!")
            print(pathlib.PurePosixPath().suffix, PL.PurePosixPath("/").name)
            print(PurePosixPath("//", "a", "foo..txt").suffix, math.sqrt(4.0))
            print(P("a", "", "./", "..").name, P("a.").suffix, P(".hidden").suffix)
        """)
        check("pathlib: parts exact tuple display, aliases, indexing, truth and ordering", positive, r"""
            import pathlib as PL
            from pathlib import PurePosixPath as P
            a = P("//", "a/./b", "../file").parts
            b = a
            print(a, len(b), bool(a), a[0], b[-1], f"{a}")
            print(a == P("//a/b/../file").parts, a != P("/a/b/../file").parts)
            print(P("a").parts < P("a/b").parts, P("a/b").parts > P("a").parts)
            print(P().parts, bool(P(".").parts), P("///").parts)
            print(P("é/🦆/​/\x00/'\"").parts)
            i = -2
            print(a[i + 1])
        """)
        for value in (0, -1, 2**63, -(2**63)-1):
            try:
                ()[value]
            except IndexError as exc:
                error = ("IndexError: " + str(exc)).encode()
            check(f"pathlib: empty tuple index {value}", runtime_reject,
                  path_src + f"print(P().parts[{value}])\n", 3, error, python_error=error)
        for expression in (
            "P()", "P('a')", "P(4).name", "P(b'a').suffix", "P(None).parts",
            "P('a' + 'b').name", "P(path='a').parts", "P(*['a']).parts",
            "P(**{'path':'a'}).parts", "P('x', 'x', 'x', 'x', 'x', 'x', 'x', 'x', 'x').name",
            "P('a').parent", "P('a').suffixes", "P('a').name()",
            "P('a').resolve()", "PL.Path('a').name", "PL.PureWindowsPath('a').parts",
            "P('a').parts[:1]", "P('a').parts[True]",
            "P('a').parts.append('b')", "P('a').parts == ['a']",
            r"P('\ud800').name",
        ):
            check(f"pathlib: reject {expression}", rejection,
                  path_src + f"print({expression})\n", line=3)
        for statement in (
            "from pathlib import *", "from pathlib import Path", "from pathlib import PurePosixPath as print",
            "import pathlib as __builtins__",
        ):
            check(f"pathlib: reject import {statement}", rejection, statement + "\n", line=1)
        ipv4_src = "import ipaddress as IP\nfrom ipaddress import IPv4Address as I\n"
        check("ipaddress: four strict decimal octets, imports, aliases and string result", positive, """
            import ipaddress, math
            import ipaddress as IP
            from ipaddress import IPv4Address, IPv4Address as I
            s = IPv4Address(address="192.0.2.1").compressed
            print(s, len(s), bool(s))
            print(ipaddress.IPv4Address("0.0.0.0").compressed)
            print(IP.IPv4Address("255.255.255.255").compressed)
            print(I(address="1.10.100.254").compressed)
            print(s == I("192.0.2.1").compressed)
            print(f"{s}", math.sqrt(4.0))
        """)
        for value in ("", "1.2.3.", "1.2..3", "1.2.3", "1.2.3.4.5", "1.2.3.4/32",
                      "0.01.2.3", "0000.1.1.1", "256.0.0.0", "999.0.0.0",
                      "01x.2.3.4", "0000x.1.2.3", "a.02.333.4", "1.2.3.+4",
                      "1.2.3. 4", "1.2.3.4\t", "1.2.3.'", '1.2.3."',
                      "1.2.3.'\"\\\x1c", "1000.0000.."):
            import ipaddress as reference_ip
            try:
                reference_ip.IPv4Address(value)
            except reference_ip.AddressValueError as exc:
                error = ("ipaddress.AddressValueError: " + str(exc)).encode()
            else:
                raise AssertionError(f"invalid smoke fixture {value!r} is valid")
            check(f"ipaddress: runtime invalid {value!r}", runtime_reject,
                  ipv4_src + f"print(I({value!r}).compressed)\n", 3, error, python_error=error)
        for expression in (
            "I()", "I('1.2.3.4')", "I(1).compressed", "I(b'1234').compressed",
            "I(None).compressed", "I('1.2.3.' + '4').compressed",
            "I('１.2.3.4').compressed", "I('١.2.3.4').compressed",
            "I('1.2.3.4').packed", "I('1.2.3.4').compressed()",
            "IP.IPv6Address('::1').compressed", "IP.ip_address('1.2.3.4')",
            "I(*['1.2.3.4']).compressed", "I(**{'address':'1.2.3.4'}).compressed",
            "I(address='1.2.3.4', address='1.2.3.5').compressed",
            "I('1.2.3.4', address='1.2.3.5').compressed",
        ):
            check(f"ipaddress: reject {expression}", rejection,
                  ipv4_src + f"print({expression})\n", line=3)
        for statement in ("from ipaddress import *", "from ipaddress import IPv6Address",
                          "from ipaddress import IPv4Address as print", "import ipaddress as __builtins__"):
            check(f"ipaddress: reject import {statement}", rejection, statement + "\n", line=1)
        uuid_src = "import uuid as U\nfrom uuid import UUID as V\n"
        check("uuid: canonical hex, imports, aliases and ordinary string result", positive, """
            import uuid, math
            import uuid as U
            from uuid import UUID, UUID as V
            s = U.UUID(hex="urn:uuid:{00112233-4455-6677-8899-AABBCCDDEEFF}").hex
            print(s, len(s), bool(s))
            print(uuid.UUID("FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF").hex)
            print(UUID("00000000000000000000000000000000").hex)
            print(V(hex="12345678-9ABC-DEF0-1234-56789ABCDEF0").hex)
            print(s == V("00112233445566778899aabbccddeeff").hex)
            print(f"{s}", math.sqrt(4.0))
        """)
        check("uuid: CPython ASCII base 16 punctuation and normalization", positive, """
            from uuid import UUID
            print(UUID("0x_12345678901234567890123456789").hex)
            print(UUID("+FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF").hex)
            print(UUID(" 000000000000000000000000000000 ").hex)
            print(UUID("a_b_c_d_e_f_0_1_2_3_4_5_6_7_8_90").hex)
            print(UUID("{{}}urn:0000uuid:00000000-00000000-00000000-0000}{{").hex)
        """)
        for value in ("", "f"*31, "f"*33, "URN:"+"f"*32, "g"+"f"*31, "_"+"f"*31,
                      "0x__"+"f"*28, "f"*31+"_", "\x1c"+"f"*31, "\x1d"+"f"*31,
                      "\x1e"+"f"*31, "\x1f"+"f"*31, "'"+"f"*31, "'"*2+'"'+"f"*29):
            # For the runtime smoke only, generate the expected error by
            # executing the pinned CPython reference on our synthetic value.
            import uuid as reference_uuid
            try:
                reference_uuid.UUID(value)
            except ValueError as exc:
                error = ("ValueError: " + str(exc)).encode()
            else:
                raise AssertionError(f"invalid smoke fixture {value!r} is valid")
            check(f"uuid: runtime invalid {value!r}", runtime_reject,
                  uuid_src + f"print(V({value!r}).hex)\n", 3, error, python_error=error)
        for expression in (
            "V()", "V('0'*32)", "V('0'*32).hex", "V(1).hex", "V(b'0000000000000000').hex",
            "V(None).hex", "V('00000000000000000000000000000000', version=4).hex",
            "V(int=1).hex", "V(bytes=b'0000000000000000').hex", "V(hex='0'*32).hex",
            "V(hex='٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠٠').hex",
            "V('00000000000000000000000000000000').version", "V('0').hex()",
            "U.uuid4()", "U.NAMESPACE_DNS", "V(*['0']).hex", "V(**{'hex':'0'}).hex",
            "V(hex='0', hex='1').hex", "V('0', hex='1').hex",
        ):
            check(f"uuid: reject {expression}", rejection,
                  uuid_src + f"print({expression})\n", line=3)
        for statement in ("from uuid import *", "from uuid import uuid4",
                          "from uuid import UUID as print", "import uuid as __builtins__"):
            check(f"uuid: reject import {statement}", rejection, statement + "\n", line=1)
        zone_src = "import zoneinfo as Z\nfrom datetime import datetime as D, UTC, timezone\n"
        check("zoneinfo: UTC, None, literal datetime and aliases", positive, """
            import zoneinfo
            import zoneinfo as Z
            import datetime
            from zoneinfo import ZoneInfo, ZoneInfo as UTCZone
            from datetime import datetime as DT, UTC, timezone as TZ
            print(ZoneInfo("UTC").utcoffset(None))
            print(Z.ZoneInfo("UTC").utcoffset(DT(1,1,1)))
            print(UTCZone("UTC").utcoffset(datetime.datetime(9999,12,31,23,59,59,999999,tzinfo=datetime.UTC,fold=1)))
            print(zoneinfo.ZoneInfo("UTC").utcoffset(DT(year=2000,day=29,month=2,tzinfo=TZ.utc,fold=0)))
            print(UTCZone("UTC").utcoffset(DT(2024,2,29,tzinfo=UTC)))
            print(UTCZone("UTC").utcoffset(DT(1900,2,28,tzinfo=None)))
        """)
        check("zoneinfo: typed immutable UTC timedelta", positive, """
            from zoneinfo import ZoneInfo as Z
            from datetime import datetime
            a = Z("UTC").utcoffset(None)
            b = Z("UTC").utcoffset(datetime(2024,2,29))
            alias = a
            print(a, str(b), bool(a), not a, a == b, a != b, a < alias, a <= alias, a > b, a >= b)
            print(a.days, a.seconds, a.microseconds, a.total_seconds(), b.total_seconds() + 1.0, f"{a}")
            print(False and bool(Z("UTC").utcoffset(datetime(0,1,1))))
        """)
        for expression, error in (
            ("D(0,1,1)", b"ValueError: year 0 is out of range"),
            ("D(2024,13,1)", b"ValueError: month must be in 1..12"),
            ("D(1900,2,29)", b"ValueError: day is out of range for month"),
            ("D(2024,1,1,24)", b"ValueError: hour must be in 0..23"),
            ("D(2024,1,1,0,60)", b"ValueError: minute must be in 0..59"),
            ("D(2024,1,1,0,0,60)", b"ValueError: second must be in 0..59"),
            ("D(2024,1,1,0,0,0,1000000)", b"ValueError: microsecond must be in 0..999999"),
            ("D(2024,1,1,fold=2)", b"ValueError: fold must be either 0 or 1"),
        ):
            check(f"zoneinfo: runtime validation {expression}", runtime_reject,
                  zone_src + f'print(Z.ZoneInfo("UTC").utcoffset({expression}))\n', 3, error, python_error=error)
        for expression in (
            "Z.ZoneInfo('UTC')", "Z.ZoneInfo()", "Z.ZoneInfo(key='UTC').utcoffset(None)",
            "Z.ZoneInfo('GMT').utcoffset(None)", "Z.ZoneInfo('Europe/Paris').utcoffset(None)",
            "Z.ZoneInfo('U'+'TC').utcoffset(None)", "Z.ZoneInfo('UTC').utcoffset()",
            "Z.ZoneInfo('UTC').utcoffset(dt=None)", "Z.ZoneInfo('UTC').utcoffset(3)",
            "Z.ZoneInfo('UTC').utcoffset(D(2024,2,True))",
            "Z.ZoneInfo('UTC').utcoffset(D(1,1,1,fold=1+0))",
            "Z.ZoneInfo('UTC').utcoffset(D(1,1,1,tzinfo=timezone))",
            "Z.ZoneInfo('UTC').utcoffset(D(1,1,1,0,0,0,0,UTC))",
            "Z.ZoneInfo('UTC').utcoffset(D(9999999999,1,1))",
            "Z.ZoneInfo('UTC').utcoffset(D(1,1,1,day=1))",
            "Z.ZoneInfo('UTC').utcoffset(D(1,1))",
            "Z.ZoneInfo('UTC').utcoffset(D(1,1,1,foo=0))",
            "Z.ZoneInfo('UTC').dst(None)", "Z.ZoneInfo('UTC').key",
            "Z.ZoneInfo('UTC').utcoffset(None).total_seconds(0)",
            "Z.ZoneInfo('UTC').utcoffset(None).foo",
            "Z.ZoneInfo('UTC').utcoffset(None)[0]",
            "Z.ZoneInfo('UTC').utcoffset(None) + 1",
        ):
            check(f"zoneinfo: reject {expression}", rejection, zone_src + f"print({expression})\n", line=3)
        for statement in (
            "from zoneinfo import *", "from zoneinfo import available_timezones",
            "from zoneinfo import ZoneInfo as print", "import zoneinfo as __builtins__",
        ):
            check(f"zoneinfo: reject import {statement}", rejection, statement + "\n", line=1)
        check("zoneinfo: reject replacement annotation mapping", rejection,
              zone_src + "__annotations__=Z.ZoneInfo('UTC').utcoffset(None)\n", line=3)
        time_src = "import time as T\n"
        check("time: Gregorian boundaries, negative seconds and import aliases", positive, """
            import time
            import time as clock
            from time import gmtime, gmtime as utc
            print(time.gmtime(0), clock.gmtime(+1), gmtime(-1), utc(-0x10))
            print(utc(-62135596800), utc(253402300799))
            print(utc(-2203891201), utc(951782400), utc(4107542399), utc(2147483648))
        """)
        check("time: typed struct_time fields, display, indexing and tuple operations", positive, """
            from time import gmtime as utc
            p = utc(-1)
            alias = p
            i = -9
            print(p, str(p), p.tm_year, p.tm_mon, p.tm_mday, p.tm_hour, p.tm_min, p.tm_sec)
            print(p.tm_wday, p.tm_yday, p.tm_isdst, p.tm_zone, p.tm_gmtoff, p[i], p[-1], p[8])
            print(len(p), bool(p), p == alias, p < utc(0), p != utc(100), utc(0).tm_mon + utc(0)[0])
            print(f"{p}", p.tm_zone + "!", p.tm_yday == 365)
        """)
        check("time: receiver and subscript evaluate once in order", positive, """
            import time
            def offset() -> int:
                print("index")
                return -1
            def index_error_guard() -> int:
                print("wrong")
                return 10
            print(time.gmtime(1)[offset()])
            print(False and time.gmtime(1)[index_error_guard()] == 0)
        """)
        for index in (-10, 9, -(1 << 127), (1 << 127) - 1):
            error = (b"IndexError: tuple index out of range" if -10 <= index <= 9
                     else b"IndexError: cannot fit 'int' into an index-sized integer")
            check(f"time: runtime index {index}", runtime_reject,
                  time_src + f"print(T.gmtime(0)[{index}])\n", 2, error, python_error=error)
        for expression in (
            "T.gmtime()", "T.gmtime(None)", "T.gmtime(1.0)", "T.gmtime(True)",
            "T.gmtime(-True)", "T.gmtime('0')", "T.gmtime(0, 0)", "T.gmtime(secs=0)",
            "T.gmtime(*(0,))", "T.gmtime(0, **{})", "T.gmtime(0 + 1)", "T.gmtime(--1)",
            "T.gmtime(-62135596801)", "T.gmtime(253402300800)", "T.gmtime(2_000_000_000_000_000_000_000)",
            "T.gmtime(0).count(0)", "T.gmtime(0).n_fields", "T.gmtime(0)[:]",
            "T.gmtime(0)[False]", "T.gmtime", "T.struct_time((1970,1,1,0,0,0,3,1,0))",
            "T.time()", "T.localtime(0)", "T.sleep(0)", "T.strftime('%Y')", "T.tzset()",
        ):
            check(f"time: reject {expression}", rejection, time_src + f"print({expression})\n")
        for statement in (
            "from time import *", "from time import time", "from time import gmtime as print",
            "import time.nonexistent", "import time as __annotations__", "from time import gmtime as __builtins__",
        ):
            check(f"time: reject import {statement}", rejection, statement + "\n", line=1)
        check("time: reject dynamic timestamp", rejection,
              time_src + "secs = 0\nprint(T.gmtime(secs))\n", line=3)
        check("time: reject unpacking struct_time", rejection, time_src + "a, b = T.gmtime(0)\n")
        check("time: reject struct_time annotation mapping", rejection,
              time_src + "__annotations__ = T.gmtime(0)\n")
        calendar_src = "import calendar as cal\n"
        check("calendar: proleptic extremes and imported aliases", positive, """
            import calendar
            import calendar as cal
            from calendar import isleap as leap, monthrange as mr
            from calendar import isleap, monthrange
            print(leap(-400), cal.isleap(0), calendar.isleap(1900), isleap(2000))
            print(mr(-170141183460469231731687303715884105728, 2)[0])
            print(monthrange(170141183460469231731687303715884105727, 2)[-1])
        """)
        check("calendar: typed tuple fields, unpacking, comparison and evaluation order", positive, """
            import calendar as cal
            from datetime import date

            def year() -> int:
                print("year")
                return -100

            def month() -> int:
                print("month")
                return 2

            pair = cal.monthrange(year(), month())
            day, days = pair
            [other, count] = cal.monthrange(300, 2)
            print(day, int(day), float(day), bool(day), str(day), days, count, day == other)
            print(pair[-2], pair[-1], len(pair), bool(pair), pair == cal.monthrange(300, 2))
            print(day == 3, 5 > day, day < days, int(day) + days)
            print(date.fromisoformat("2000-02-29").isoformat())
            if False:
                print(cal.monthrange(0, 99)[1])
        """)
        if sys.version_info[:3] == (3, 12, 16):
            check("calendar: exact CPython tuple representation", positive, calendar_src + """
p = cal.monthrange(2024, 2)
print(p, str(p), f"{p}", p[0], str(p[0]))
print(cal.monthrange(2024, 4), cal.monthrange(2024, 12))
""")
        for expression, error in (
            ("cal.monthrange(0, 0)", b"calendar.IllegalMonthError: bad month number 0; must be 1-12"),
            ("cal.monthrange(-400, 13)", b"calendar.IllegalMonthError: bad month number 13; must be 1-12"),
            ("cal.monthrange(2024, -170141183460469231731687303715884105728)",
             b"calendar.IllegalMonthError: bad month number -170141183460469231731687303715884105728; must be 1-12"),
            ("cal.monthrange(0, 1)[2]", b"IndexError: tuple index out of range"),
            ("cal.monthrange(0, 1)[-3]", b"IndexError: tuple index out of range"),
            ("cal.monthrange(0, 1)[170141183460469231731687303715884105727]",
             b"IndexError: cannot fit 'int' into an index-sized integer"),
        ):
            check(f"calendar: runtime error {expression}", runtime_reject,
                  calendar_src + f"print({expression})\n", 2, error, python_error=error)
        for expression in (
            "cal.isleap()", "cal.isleap(1, 2)", "cal.isleap(2024.0)", "cal.isleap(True)",
            "cal.isleap(year=2024)", "cal.isleap(*[2024])",
            "cal.isleap(170141183460469231731687303715884105728)",
            "cal.monthrange(2024)", "cal.monthrange(2024, 1, 2)", "cal.monthrange(2024, True)",
            "cal.monthrange(2024, '1')", "cal.monthrange(year=2024, month=1)",
            "cal.monthrange(2024, 2)[True]", "cal.monthrange(2024, 2)[1.0]",
            "cal.monthrange(2024, 2)[0:1]", "cal.monthrange(2024, 2)[1-1]",
            "cal.monthrange(2024, 2)[0].name", "[cal.monthrange(2024, 2)[0]]",
            "cal.weekday(2024, 2, 1)", "cal.isleap",
        ):
            check(f"calendar: reject {expression}", rejection, calendar_src + f"print({expression})\n")
        for statement in (
            "from calendar import *", "from calendar import Day", "from calendar import monthrange as print",
            "import calendar as __annotations__", "import calendar.other",
        ):
            check(f"calendar: reject import {statement}", rejection, statement + "\n", line=1)
        check("calendar: reject dynamic tuple index", rejection,
              calendar_src + "p = cal.monthrange(2000, 1)\ni = 0\nprint(p[i])\n", line=4)
        check("calendar: reject repeated unpacking name", rejection,
              calendar_src + "a, a = cal.monthrange(2000, 1)\n", line=2)
        iso_src = "from datetime import date as CalendarDate\n"
        check("datetime: date boundaries and string result", positive, iso_src + """
stamp = CalendarDate.fromisoformat("2000-02-29").isoformat()
print(stamp, len(stamp), stamp == "2000-02-29")
print(CalendarDate.fromisoformat("0001-01-01").isoformat())
print(CalendarDate.fromisoformat("9999-12-31").isoformat())
if False:
    print(CalendarDate.fromisoformat("0000-01-01").isoformat())
""", to_stdout=True)
        check("datetime: direct and aliased date and module imports", positive, """
import datetime
import datetime as dt
from datetime import date
from datetime import date as D
print(datetime.date.fromisoformat("1900-03-01").isoformat())
print(dt.date.fromisoformat("2400-02-29").isoformat())
print(date.fromisoformat("2024-12-31").isoformat())
print(D.fromisoformat("2025-" "06-09").isoformat())
""")
        check("datetime: combines date and prior email UTC adapter", positive, """
from datetime import date, datetime, UTC, timezone
from email.utils import format_datetime
from urllib.parse import quote

def label() -> str:
    return date.fromisoformat("2026-12-22").isoformat()
print(format_datetime(datetime(2000, 2, 29, tzinfo=UTC), usegmt=True))
print(quote(label()))
print(format_datetime(datetime(1, 1, 1, tzinfo=timezone.utc)))
""")
        for value, error in (
            ("0000-00-00", b"year 0 is out of range"),
            ("2024-00-99", b"month must be in 1..12"),
            ("2024-13-01", b"month must be in 1..12"),
            ("2024-01-00", b"day is out of range for month"),
            ("2024-04-31", b"day is out of range for month"),
            ("1900-02-29", b"day is out of range for month"),
            ("2000-02-30", b"day is out of range for month"),
            ("9999-12-32", b"day is out of range for month"),
        ):
            error = b"ValueError: " + error
            check(f"datetime: invalid calendar date {value}", runtime_reject,
                  iso_src + f"print(CalendarDate.fromisoformat({value!r}).isoformat())\n",
                  2, error, python_error=error)
        for expression in (
            "CalendarDate(2024, 1, 1)", "CalendarDate.today()", "CalendarDate.fromordinal(1)",
            "CalendarDate.fromisoformat('2024-01-01')", "CalendarDate.fromisoformat('2024-01-01').isoformat",
            "CalendarDate.fromisoformat('2024-01-01').isoformat(1)",
            "CalendarDate.fromisoformat('2024-01-01').isoformat(sep='!')",
            "CalendarDate.fromisoformat('2024-01-01').strftime('%F')",
            "CalendarDate.fromisoformat('2024-01-01').year",
            "CalendarDate.fromisoformat().isoformat()",
            "CalendarDate.fromisoformat(*['2024-01-01']).isoformat()",
            "CalendarDate.fromisoformat(value='2024-01-01').isoformat()",
            "CalendarDate.fromisoformat('2024-01-01', '2024-01-02').isoformat()",
            "CalendarDate.fromisoformat(20240101).isoformat()",
            "CalendarDate.fromisoformat(b'2024-01-01').isoformat()",
            "CalendarDate.fromisoformat('20240101').isoformat()",
            "CalendarDate.fromisoformat('2024-W01-1').isoformat()",
            "CalendarDate.fromisoformat('-001-01-01').isoformat()",
            "CalendarDate.fromisoformat('+001-01-01').isoformat()",
            "CalendarDate.fromisoformat('2024-1-01').isoformat()",
            "CalendarDate.fromisoformat('２０２４-０１-０１').isoformat()",
            "CalendarDate.fromisoformat('2024-01-01 ').isoformat()",
            "CalendarDate.fromisoformat('2024-01-01' + '').isoformat()",
        ):
            check(f"datetime: reject unsupported form {expression}", rejection,
                  iso_src + f"print({expression})\n")
        for statement in (
            "from datetime import time", "from datetime import *", "from datetime import date as print",
            "from datetime import date as __annotations__", "import datetime.date",
        ):
            check(f"datetime: reject unsupported import {statement}", rejection, statement + "\n", line=1)
        check("datetime: reject dynamic date string", rejection,
              iso_src + "value = '2024-01-01'\nprint(CalendarDate.fromisoformat(value).isoformat())\n", line=3)
        check("datetime: reject import shadowing", rejection,
              iso_src + "CalendarDate = 404\n", line=2)
        http_src = "from http import HTTPStatus as Status\n"
        check("http: integer status and phrase result is a str", positive, http_src + """
p = Status(404).phrase
print(p, len(p), p == "Not Found")
print(Status(+4_18).phrase)
print(Status(0x67).phrase)
if False:
    print(Status(-1).phrase)
""", to_stdout=True)
        check("http: direct and aliased module and class imports", positive, """
import http
import http as h
from http import HTTPStatus
from http import HTTPStatus as S
print(http.HTTPStatus(200).phrase, h.HTTPStatus(451).phrase)
print(HTTPStatus(0o310).phrase, S(0b11001000).phrase)
""")
        check("http: composition of native phrase with urllib.quote", positive, """
from http import HTTPStatus as Status
from urllib.parse import quote
def label() -> str:
    return Status(203).phrase
print(quote(label(), safe=""))
print(quote(Status(404).phrase))
""")
        for code in (-((1 << 127)), -1, 0, 306, 509, 600, (1 << 127) - 1):
            message = f"ValueError: {code} is not a valid HTTPStatus".encode()
            check(f"http: invalid runtime status {code}", runtime_reject,
                  http_src + f"print(Status({code}).phrase)\n", 2, message, python_error=message)
        for expression in (
            "Status(404)", "Status.NOT_FOUND", "Status.NOT_FOUND.phrase", "Status(404).name",
            "Status(404).value", "Status(404).description", "Status(404).is_client_error",
            "Status(404).phrase()", "Status(True).phrase", "Status(200.0).phrase",
            "Status('200').phrase", "Status(None).phrase", "Status([200]).phrase",
            "Status(403 + 1).phrase", "Status(abs(404)).phrase", "Status(-(-200)).phrase",
            "Status(value=404).phrase", "Status(*[404]).phrase", "Status(404, 405).phrase",
            "Status().phrase", f"Status({1 << 127}).phrase",
            f"Status({-1 - (1 << 127)}).phrase",
        ):
            check(f"http: reject unsupported form {expression}", rejection,
                  http_src + f"print({expression})\n")
        for statement in (
            "from http import HTTPMethod", "from http import *", "import http.client",
            "import http.server", "import http.cookies", "from http import client",
            "from http import HTTPStatus as print", "from http import HTTPStatus as __annotations__",
        ):
            check(f"http: reject unsupported import {statement}", rejection, statement + "\n", line=1)
        check("http: reject dynamic status variable", rejection,
              http_src + "code = 404\nprint(Status(code).phrase)\n", line=3)
        check("http: reject import shadowing", rejection,
              http_src + "Status = 404\n", line=2)
        quote_src = "from urllib.parse import quote as encode\n"
        check("urllib: positional, keyword and default safe", positive, quote_src + r"""
part = encode("чай / a+b%")
print(part, len(part), part == "%D1%87%D0%B0%D0%B9%20/%20a%2Bb%25")
print(encode("café/茶~", ""))
print(encode(safe="😀é\ud800/% ", string="éa %/🧪"))
print(encode("a%2Fb +", safe="%+"))
""", to_stdout=True)
        check("urllib: dotted import, aliases, string expression evaluates once", positive, r"""
            import urllib.parse
            import urllib.parse as u
            from urllib import parse as p

            def label() -> str:
                print("once")
                return "value / café"

            print(urllib.parse.quote(label()))
            print(u.quote("A/-._~ 0", "é"))
            print(p.quote("\0\r\n\x7f", safe="\x7f"))
            print(p.quote("\U0010ffff", safe="\U0010ffff"))
        """)
        check("urllib: composition with html and a function argument", positive, """
            from urllib.parse import quote
            from html import escape

            def label(value: str) -> str:
                return escape(quote(string=value, safe="+/"))

            print(label("é/abc+ test 🚲"))
        """)
        for expression, message in (
            ("encode()", "requires the 'string' argument"),
            ("encode(b'abc')", None),
            ("encode(True)", None),
            ("encode(None)", None),
            ("encode('a', b'/')", "safe must be a literal str"),
            ("encode('a', safe=None)", "safe must be a literal str"),
            ("encode('a', safe='/' + '-')", "safe must be a literal str"),
            ("encode('a', safe=variable)", "safe must be a literal str"),
            ("encode('a', '/', safe=':')", "unexpected or duplicate argument"),
            ("encode('a', string='b')", "unexpected or duplicate argument"),
            ("encode('a', encoding='utf-8')", "unexpected or duplicate argument"),
            ("encode('a', errors='strict')", "unexpected or duplicate argument"),
            ("encode('a', '/', 'UTF-8')", "unsupported positional arguments"),
            ("encode(*values)", "unsupported positional arguments"),
            ("encode(**values)", "unexpected or duplicate argument"),
            (r"encode('\ud800')", "surrogates"),
            ("first_class = encode", None),
        ):
            check(f"urllib: reject unsupported form {expression}", rejection,
                  quote_src + expression + "\n", line=2, token=message)
        for statement in (
            "import urllib", "import urllib.request", "from urllib import request",
            "from urllib.parse import unquote", "from urllib.parse import quote_plus",
            "from urllib.parse import *", "from urllib.parse import quote as print",
            "from urllib.parse import quote as __annotations__",
        ):
            check(f"urllib: reject unsupported import {statement}", rejection, statement + "\n", line=1)
        check("urllib: method outside subset rejected", rejection, """
            import urllib.parse
            print(urllib.parse.unquote("a%20b"))
        """, line=2, token="unquote")
        check("urllib: argument naming does not accept invented keyword", rejection,
              quote_src + "encode(s='abc')\n", line=2, token="unexpected or duplicate argument")
        date_src = "from datetime import datetime as Date, UTC\nfrom email.utils import format_datetime as fmt\n"
        check("email: exact UTC date string and optional GMT argument", positive, date_src + """
date = fmt(Date(1, +1, 1, tzinfo=UTC))
print(date, date == "Mon, 01 Jan 0001 00:00:00 +0000")
print(fmt(Date(2000, 2, 29, 9, 8, 7, 999999, tzinfo=UTC), True))
print(fmt(usegmt=False, dt=Date(month=12, year=9999, day=31, tzinfo=UTC)))
""", to_stdout=True)
        check("email: module aliases, named members and timezone.utc", positive, """
            import datetime
            import datetime as d
            import email.utils
            import email.utils as u
            from email import utils as m
            from datetime import timezone as tz
            print(email.utils.format_datetime(datetime.datetime(1900, 3, 1, tzinfo=datetime.UTC)))
            print(u.format_datetime(d.datetime(2024, 2, 29, 0, 0, 1, tzinfo=d.timezone.utc)))
            print(m.format_datetime(d.datetime(2026, 12, 22, tzinfo=tz.utc), usegmt=True))
        """)
        for field, stamp, message in (
            ("year", "10000, 1, 1", b"year 10000 is out of range"),
            ("month", "2024, 13, 1", b"month must be in 1..12"),
            ("century", "1900, 2, 29", b"day is out of range for month"),
            ("month length", "2024, 4, 31", b"day is out of range for month"),
            ("hour", "2024, 1, 1, 24", b"hour must be in 0..23"),
            ("minute", "2024, 1, 1, 0, 60", b"minute must be in 0..59"),
            ("second", "2024, 1, 1, 0, 0, 60", b"second must be in 0..59"),
            ("microsecond", "2024, 1, 1, 0, 0, 0, -1", b"microsecond must be in 0..999999"),
        ):
            error = b"ValueError: " + message
            check(f"email: native rejects invalid {field}", runtime_reject,
                  date_src + f"fmt(Date({stamp}, tzinfo=UTC))\n", 3, error, python_error=error)
        for expression, message in (
            ("fmt(Date(2020, 1, 1))", "requires the 'tzinfo' argument"),
            ("fmt(Date(2020, 1, 1, tzinfo=None))", "must be explicit datetime.UTC"),
            ("fmt(Date(2020, 1, 1, 0, 0, 0, 0, UTC))", "unsupported positional arguments"),
            ("fmt(Date(2020, 1, 1, fold=0, tzinfo=UTC))", "unexpected or duplicate argument"),
            ("fmt(Date(True, 1, 1, tzinfo=UTC))", "signed 32-bit integer literal"),
            ("fmt(Date(1 + 1, 1, 1, tzinfo=UTC))", "signed 32-bit integer literal"),
            ("fmt(Date(2147483648, 1, 1, tzinfo=UTC))", "signed 32-bit integer literal"),
            ("fmt(Date(1, 1, 1, year=2, tzinfo=UTC))", "unexpected or duplicate argument"),
            ("fmt(Date(1, 1, 1, tzinfo=UTC), 1)", "usegmt must be a literal bool"),
            ("fmt(Date(1, 1, 1, tzinfo=UTC), True, usegmt=False)", "unexpected or duplicate argument"),
            ("fmt(**args)", "unexpected or duplicate argument"),
            ("fmt('2026-01-01')", "direct inline datetime"),
            ("Date(2026, 1, 1, tzinfo=UTC)", "supported only inside"),
            ("print(UTC)", "supported only inside"),
        ):
            check(f"email: reject unsupported form {expression}", rejection,
                  date_src + expression + "\n", line=3, token=message)
        for statement in (
            "import email", "from email import message", "import email.message",
            "from email.utils import parsedate", "from email.utils import *",
            "from datetime import timedelta",
            "from email.utils import format_datetime as __annotations__",
            "from datetime import UTC as str",
        ):
            check(f"email: reject unsupported import {statement}", rejection, statement + "\n", line=1)
        xe = "from xml.etree.ElementTree import fromstring as parse\n"
        check("xml: first direct child, aliases, mixed text, empty and missing", positive, xe + """
root = parse('<root><name lang="ru">чай<i />tail</name><name>other</name><empty/></root>')
alias = root
value = alias.findtext("name")
empty = alias.findtext("empty", default="-")
missing = alias.findtext("nonexistent", None)
print(value, value == "чай", empty == "", bool(empty), missing is None, None is not missing)
print(str(missing), bool(missing), alias.findtext("i", default="-"))
print(parse("<root><box><name>inside</name></box><name>direct</name></root>").findtext("name"))
""")
        check("xml: canonical alias and from package imports", positive, """
            import xml.etree.ElementTree as ET
            from xml.etree import ElementTree as etree
            import xml.etree.ElementTree
            print(ET.fromstring("<root/>").findtext("field", "extra") + "!")
            print(etree.fromstring("<root/>").findtext("field") is None)
            print(xml.etree.ElementTree.fromstring("<root><field>prefix</field></root>").findtext("field"))
        """, to_stdout=True)
        for document, reason in (
            ("<root><leaf>hi</root>", "mismatched XML end tag"),
            ("<root a='x' a='y'/>", "duplicate XML attribute"),
            ("<root/><root/>", "unexpected data after the XML root"),
            ("<root xmlns='plain'/>", "XML namespaces are unsupported"),
            ("<root><!----></root>", "comments"),
            ("<root>чай &amp; кофе</root>", "references are unsupported"),
            ("<n>" * 33 + "</n>" * 33, "32 levels"),
            ("<r>" + "<n/>" * 4096 + "</r>", "element limit of 4096"),
            ("<r " + " ".join(f"a{i}='a'" for i in range(33)) + "/>", "attribute limit of 32"),
        ):
            check(f"xml: native rejection {reason}", runtime_reject, xe + f"parse({document!r})\n", 2, reason.encode())
        for stmt in (
            "parse()", "parse('<r/>', None)", "parse(b'<r/>')", "parse(text='<r/>')",
            "parse('<r' + '/>')", "parse(*('<r/>',))", "parse('<r/>').findtext('a/b')",
            "parse('<r/>').findtext('.//a')", "parse('<r/>').findtext('a', namespaces=None)",
            "parse('<r/>').findtext('a', 1)", "parse('<r/>').findtext('a', None, None)",
            "parse('<r/>').findtext('a', 'b', default='c')", "parse('<r/>').findtext(tag)",
            "parse('<r/>').findtext('a', default=other)", "bool(parse('<r/>'))",
            "parse('<r/>').text", "parse('<r/>').find('a')", "parse('<r/>').append(1)",
            "parse('<r/>')[0]", "print(parse('<r/>'))", "parse = 'rebound'",
            "xml = parse('<r/>')\nxml.findtext('a') + 'text'",
        ):
            check(f"xml: reject unsupported expression or binding {stmt}", rejection, xe + stmt,
                  line=3 if stmt.startswith("xml =") else 2)
        for statement in (
            "import xml", "from xml import fromstring", "import xml.etree",
            "from xml.etree.ElementTree import parse", "from xml.etree.ElementTree import *",
            "from xml.etree import ElementTree as __annotations__",
        ):
            check(f"xml: reject unsupported import {statement}", rejection, statement + "\n", line=1)
        check("xml: reject UTF-8 length overflow atomically", rejection,
              xe + "parse(" + repr("<r>" + "茶" * 21844 + "</r>") + ")\n", token="65536", line=2)
        he = "from html import escape as esc\n"
        check("html: default and explicit quote modes with preescaped text", positive,
              he + "s = " + repr("<студия> 'ёж' & \"лиса\" &amp; &#x27;\0\r\n🌱") + "\n"
              + "print(esc(s), esc(s, True), esc(s, False), esc(s, quote=False))\n")
        check("html: module alias, user-function composition and exact str result", positive, """
            import html as h
            def label(value: str) -> str:
                return h.escape(value, quote=True)
            label_text = label("альфа & <бета>")
            print(len(label_text), bool(label_text), label_text == "альфа &amp; &lt;бета&gt;")
            print(f"метка: {label_text}")
            print(h.escape(""))
        """, to_stdout=True)
        check("html: expression with side effect evaluated exactly once", positive, """
            import html
            def title() -> str:
                print("once")
                return "чай & кофе"
            print(html.escape(title()))
        """)
        for stmt in (
            "esc()", "esc('s', True, False)", "esc('s', 1)", "esc('s', None)",
            "esc('s', flag)", "esc('s', quote=not True)", "esc('s', quote='True')",
            "esc('s', quote=False, quote=True)", "esc('s', True, quote=False)",
            "esc(s='s')", "esc('s', unknown=False)", "esc(*('s',))",
            "esc('s', **{'quote': False})", "esc(b's')", "esc(17)",
            "esc(True)", "esc(None)", "esc([1])", "esc = 'shadow'",
        ):
            check(f"html: reject unsupported call/binding {stmt}", rejection, he + stmt, line=2)
        check("html: reject import of unsupported unescape", rejection, "from html import unescape\n", line=1)
        check("html: reject qualified unsupported unescape", rejection, "import html\nhtml.unescape('x')\n", line=2)
        check("html: reject import shadowing builtin", rejection, "import html as print\n", line=1)
        check("html: reject member alias shadowing __annotations__", rejection,
              "from html import escape as __annotations__\n", line=1)
        check("html: reject shadowed annotation mapping", rejection,
              "import html\n__annotations__ = False\ns: str = html.escape('ok')\n", line=3)
        tl_legacy = "import toml as t\nfrom toml import loads as parse\n"
        def toml_legacy_native():
            folder,path=case(tl_legacy+"""
x=t.loads('label="desk # 1"\\n[Room]\\nflag=true\\nsize=-12\\n[empty]')
old=x
room=x['Room']
print(x['label'], room['flag'], room['size'], len(x), not x['empty'])
x=parse('label="new"\\n[empty]\\n[Room]\\nsize=+0\\nflag=false')
print(old['label'],x['label'],room['size'],x['Room']['size'],x['Room']['flag'])
print(len(parse(' # comment')), bool(parse('')))
print(parse('x=-170141183460469231731687303715884105728')['x'])
print(parse('x=170141183460469231731687303715884105727')['x'])
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_toml' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'desk # 1 True -12 3 True\ndesk # 1 new -12 0 False\n0 False\n-170141183460469231731687303715884105728\n170141183460469231731687303715884105727\n',desc(got)
        check('toml: bounded native literal mapping, alias and rebind',toml_legacy_native)
        for doc in (
            'a=1\na=2','[A]\n[A]','a=1\n[a]','[A]\nx=1\nx=2',
            'a=1_000','a=01','a=0x40','a=1.5','a=2024-01-02','a=nan','a=True',
            'a=[1]','a={b=1}','a.b=1','[a.b]','[[a]]','"a"=1','a=',
            'a="\\n"',"a='\\u0041'",'a="é"','a="["','a=\t1','a=1\r# bad','#\x00',
            'x=170141183460469231731687303715884105728','x=-170141183460469231731687303715884105729',
            'a'*65+'=1','['+'a'*65+']','#'+'x'*4096,
        ):
            check('toml: reject outside literal grammar '+repr(doc)[:90],rejection,tl_legacy+f"parse({doc!r})\n",line=3)
        for statement in (
            "parse()", "parse('a=1',1)", "parse(s='a=1')", "parse('a=1',_dict=dict)",
            "parse(*['a=1'])", "parse(b'a=1')", "parse('a='+'1')",
            "print(parse('a=1'))", "print(parse('a=1')['missing'])", "print(parse('a=1')[0])",
            "parse('a=1')['a']=2","print(parse('a=1').get('a'))",
            "t.load('MUST_NOT_EXIST')","t.dumps('a')","t.TomlDecoder()",
            "from toml import *","from toml import load","import toml as print",
            "from toml import loads as __builtins__","t=1","parse=2",'parse(open("MUST_NOT_EXIST","w"))',
        ):
            check('toml: atomic reject '+statement,rejection,tl_legacy+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def toml_legacy_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(tl_legacy+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_toml' not in b.stdout
        check('toml: unused imports do not embed parser',toml_legacy_lazy)
        tl_backport = "import tomli as t\nfrom tomli import loads as parse\n"
        def tomli_native_native():
            folder,path=case(tl_backport+"""
x=t.loads('label="desk # 1"\\n[Room]\\nflag=true\\nsize=-12\\n[empty]')
old=x
room=x['Room']
print(x['label'], room['flag'], room['size'], len(x), not x['empty'])
x=parse('label="new"\\n[empty]\\n[Room]\\nsize=+0\\nflag=false')
print(old['label'],x['label'],room['size'],x['Room']['size'],x['Room']['flag'])
print(len(parse(' # comment')), bool(parse('')))
print(parse('x=-170141183460469231731687303715884105728')['x'])
print(parse('x=170141183460469231731687303715884105727')['x'])
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_toml' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'desk # 1 True -12 3 True\ndesk # 1 new -12 0 False\n0 False\n-170141183460469231731687303715884105728\n170141183460469231731687303715884105727\n',desc(got)
        check('tomli: bounded native literal mapping, alias and rebind',tomli_native_native)
        for doc in (
            'a=1\na=2','[A]\n[A]','a=1\n[a]','[A]\nx=1\nx=2',
            'a=1_000','a=01','a=0x40','a=1.5','a=2024-01-02','a=nan','a=True',
            'a=[1]','a={b=1}','a.b=1','[a.b]','[[a]]','"a"=1','a=',
            'a="\\n"',"a='\\u0041'",'a="é"','a="["','a=\t1','a=1\r# bad','#\x00',
            'x=170141183460469231731687303715884105728','x=-170141183460469231731687303715884105729',
            'a'*65+'=1','['+'a'*65+']','#'+'x'*4096,
        ):
            check('tomli: reject outside literal grammar '+repr(doc)[:90],rejection,tl_backport+f"parse({doc!r})\n",line=3)
        for statement in (
            "parse()", "parse('a=1',1)", "parse(s='a=1')", "parse('a=1',parse_float=float)",
            "parse(*['a=1'])", "parse(b'a=1')", "parse('a='+'1')",
            "print(parse('a=1'))", "print(parse('a=1')['missing'])", "print(parse('a=1')[0])",
            "parse('a=1')['a']=2","print(parse('a=1').get('a'))",
            "t.load('MUST_NOT_EXIST')","t.dumps('a')","t.TOMLDecodeError()",
            "from tomli import *","from tomli import load","import tomli as print",
            "from tomli import loads as __builtins__","t=1","parse=2",'parse(open("MUST_NOT_EXIST","w"))',
        ):
            check('tomli: atomic reject '+statement,rejection,tl_backport+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def tomli_native_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(tl_backport+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_toml' not in b.stdout
        check('tomli: unused imports do not embed parser',tomli_native_lazy)
        tw = "import tomli_w as tw\nfrom tomli_w import dumps as write_toml\n"
        def tomli_w_native():
            folder,path=case(tw+"""
def first() -> str:
    print("first")
    return "a\\t\\n\\x7f🦀"
def second() -> int:
    print("second")
    return -5
print(write_toml({"sp ace":first(),"x":second(),"é":"\\x01\\x80","":True}))
print(tw.dumps({}))
print(tw.dumps({"min":-170141183460469231731687303715884105728, "max":170141183460469231731687303715884105727, "flag":False}))
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_tomli_w' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected='first\nsecond\n"sp ace" = "a\t\\n\\u007f🦀"\nx = -5\n"é" = "\\u0001\x80"\n"" = true\n\n\nmin = -170141183460469231731687303715884105728\nmax = 170141183460469231731687303715884105727\nflag = false\n\n'
            assert got.returncode==0 and not got.stderr and got.stdout==expected.encode(),desc(got)
        check('tomli_w: native mixed scalars, insertion order, escapes, evaluation order',tomli_w_native)
        for statement in (
            "write_toml()", "write_toml({},1)", "write_toml(obj={})", "write_toml({},multiline_strings=True)",
            "write_toml(*[{}])", "write_toml([])", "write_toml({**{}})", "write_toml({1:2})",
            "write_toml({'k':1,'k':2})", "write_toml({'k':1.5})", "write_toml({'k':None})",
            "write_toml({'k':b'hi'})", "write_toml({'k':[]})", "write_toml({'k':{}})",
            "write_toml({'k':2j})", "write_toml({'k':'\\ud800'})", "write_toml({'\\ud800':1})",
            "write_toml({('x'+'y'):1})", "write_toml({str(1):2})",
            "write_toml({'+':'x'*1},indent=2)", "tw.dump({},open('MUST_NOT_EXIST','w'))",
            "from tomli_w import *","from tomli_w import dump","import tomli_w as print",
            "from tomli_w import dumps as __builtins__","tw=1","write_toml=2",
            "write_toml({'k':open('MUST_NOT_EXIST','w')})",
            "write_toml("+repr({'x'*257:1})+")",
            "write_toml("+repr({'x':'x'*4097})+")",
            "write_toml("+repr({str(n):n for n in range(65)})+")",
        ):
            check('tomli_w: atomic reject '+statement[:90],rejection,tw+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def tomli_w_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(tw+'print(1)\n',encoding='utf-8');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_tomli_w' not in b.stdout
        check('tomli_w: unused imports do not embed serializer',tomli_w_lazy)
        tk_header = "import tomlkit as tk\nfrom tomlkit import parse as p, dumps as d\n"
        def tomlkit_native():
            docs=('', '  # note\r\n\n', 'x=+0', 'a= "desk # 1"  # note\r\n[Room]\nflag=true\r\nsize=-12\n[empty]', 'a = -170141183460469231731687303715884105728\n[0]\nR=false', "  v=' spaces  '\n", '#'+'x'*4095)
            folder,path=case(tk_header+''.join(f"print({a}({b}({doc!r})))\n" for doc,(a,b) in zip(docs,(('tk.dumps','p'),('d','tk.parse'),('d','p'),('tk.dumps','tk.parse'),('d','p'),('d','tk.parse'),('tk.dumps','p')))))
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_tomlkit' in rust.read_bytes() and b'mod py_toml {' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==('\n'.join(docs)+'\n').encode(),desc(got)
        check('tomlkit: unchanged native roundtrip preserves trivia',tomlkit_native)
        for doc in (
            'a=1\na=2','[A]\n[A]','a=1\n[a]','[A]\nx=1\nx=2',
            'a=1_000','a=01','a=0x40','a=1.5','a=2024-01-02','a=nan','a=True',
            'a=[1]','a={b=1}','a.b=1','[a.b]','[[a]]','"a"=1','a=',
            'a="\\n"',"a='\\u0041'",'a="é"','a="["','a=\t1','a=1\r# bad','#\x00',
            'x=170141183460469231731687303715884105728','x=-170141183460469231731687303715884105729',
            'a'*65+'=1','['+'a'*65+']','#'+'x'*4096,
        ):
            check('tomlkit: reject outside literal grammar '+repr(doc)[:90],rejection,tk_header+f"d(p({doc!r}))\n",line=3)
        for statement in (
            "p()", "p('a=1')", "d(p('a=1'),1)", "d(p(s='a=1'))", "d(p('a=1',1))",
            "d(*[p('a=1')])", "d(p(*['a=1']))", "d(p(b'a=1'))", "d(p('a='+'1'))",
            "d('a=1')", "d(p('a=1').get('a'))",
            "x=p('a=1')","d({'a':1})", "tk.load('MUST_NOT_EXIST')",
            "tk.dump('a')","tk.document()","from tomlkit import *",
            "from tomlkit import load","import tomlkit as print",
            "from tomlkit import parse as __builtins__","tk=1","p=2",'d(p(open("MUST_NOT_EXIST","w")))',
        ):
            check('tomlkit: atomic reject '+statement,rejection,tk_header+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def tomlkit_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(tk_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_tomlkit' not in b.stdout
        check('tomlkit: unused imports do not embed parser',tomlkit_inert)
        oj = "import orjson as o\nfrom orjson import dumps as d,loads as l\n"
        def orjson_native():
            folder,path=case(oj+"""
def first() -> str:
    print("first")
    return "a\\t\\n\\x7f🦀"
def second() -> int:
    print("second")
    return -5
print(d({"sp ace":first(),"x":second(),"é":"\\x01\\x80","":True,"null":None}))
print(o.dumps({}))
print(l('  "\\\\ud83e\\\\udd80\\\\t" \\n'))
print(o.loads(b'-9223372036854775808'), l("18446744073709551615"), l('null'), l("true"))
print(d(-9223372036854775808), d(18446744073709551615))
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_orjson' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected=("first\nsecond\n"+repr(b'{"sp ace":"a\\t\\n\x7f\xf0\x9f\xa6\x80","x":-5,"\xc3\xa9":"\\u0001\xc2\x80","":true,"null":null}')+"\n"
                      +"b'{}'\n🦀\t\n-9223372036854775808 18446744073709551615 None True\nb'-9223372036854775808' b'18446744073709551615'\n")
            assert got.returncode==0 and not got.stderr and got.stdout==expected.encode(),desc(got)
        check('orjson: native compact bytes and scalar loads, exact escapes and evaluation order',orjson_native)
        for n in ('-9223372036854775809','18446744073709551616'):
            check('orjson: runtime integer range '+n,runtime_reject,oj+f'print(d({n}))\n',
                  line=3,token=b'TypeError: Integer exceeds 64-bit range')
        for statement in (
            "d()", "d(1,2)", "d(obj=1)", "d(1,option=2)", "d(*[1])",
            "d([])", "d(1.5)", "d(1j)", "d(b'x')", "d({'x':{}})", "d({'x':[]})",
            "d({**{}})", "d({1:2})", "d({'x':1,'x':2})", "d({'x'+'y':1})",
            "d({'x':'\\ud800'})","d({'\\ud800':1})",
            "d("+repr({'x'*257:1})+")", "d("+repr({'x':'x'*4097})+")",
            "d("+repr({str(n):n for n in range(65)})+")",
            "l()", "l('1',2)", "l(obj='1')", "l('1',option=2)", "l(*['1'])", "l('1'+'2')",
            "l('[]')", "l('{}')", "l('1.5')", "l('NaN')", "l('Infinity')",
            "l('-9223372036854775809')", "l('18446744073709551616')", "l('01')", "l('+1')",
            "l('true false')","l('')","l('\\ufeff1')","l(b'\\xff')",
            'l(\'"\\\\ud800"\')', 'l(\'"\\\\udc00"\')', 'l(\'"\\ud800"\')',
            "l(" + repr(' '*4096+'1') + ")",
            "d(open('MUST_NOT_EXIST','w'))","l(open('MUST_NOT_EXIST','w'))",
            "from orjson import *","from orjson import dump","import orjson as print",
            "from orjson import dumps as __builtins__","o=1","d=2",
        ):
            check('orjson: atomic reject '+statement[:90],rejection,oj+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def orjson_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(oj+'print(1)\n',encoding='utf-8');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_orjson' not in b.stdout
        check('orjson: unused imports do not embed serializer',orjson_lazy)
        ms = "import msgspec as m\nimport msgspec.json as j\nfrom msgspec import json as jj\nfrom msgspec.json import encode as e,decode as d\n"
        def msgspec_native():
            folder,path=case(ms+"""
def first() -> int:
    print("first")
    return -2
print(m.json.encode(True), j.encode(-170141183460469231731687303715884105728))
print(jj.encode("a\\t\\n\\x7f🦀"), e([1,first(),3]), e(None))
a=d(b'[1, -2, 3]',type=list[int])
b=a
print(a,b,e(a),len(a))
print(d('  "\\\\ud83e\\\\udd80\\\\t" \\n', type=str),j.decode(b'false',type=bool))
print(d('null'),d('18446744073709551616',type=int))
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_msgspec' in rust.read_bytes() and b'mod py_simplejson' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected=("b'true' b'-170141183460469231731687303715884105728'\nfirst\n"+
                      repr(b'"a\\t\\n\x7f\xf0\x9f\xa6\x80"')+" b'[1,-2,3]' b'null'\n"
                      +"[1, -2, 3] [1, -2, 3] b'[1,-2,3]' 3\n🦀\t False\nNone 18446744073709551616\n")
            assert got.returncode==0 and not got.stderr and got.stdout==expected.encode(),desc(got)
        check('msgspec: native compact bytes and typed/untyped literal scalar/list decode',msgspec_native)
        for statement in (
            "e()", "e(1,2)", "e(obj=1)", "e(1,order='sorted')", "e(*[1])",
            "e(1.5)", "e(1j)", "e(b'x')", "e({'x':1})", "e([True])","e([1,'x'])","e([[1]])",
            "e('\\ud800')","e("+repr('x'*4097)+")",
            "e("+repr([0]*4097)+")",
            "d()", "d('1',2)", "d(buf='1')", "d('1',strict=False)", "d(*['1'])", "d('1'+'2')",
            "d('{}')", "d('[1,true]')", "d('[[]]')", "d('1.5')", "d('NaN')", "d('Infinity')",
            "d('-170141183460469231731687303715884105729')", "d('170141183460469231731687303715884105728')",
            "d('01')", "d('+1')", "d('true false')","d('')","d('\\ufeff1')","d(b'\\xff')",
            "d("+repr('"\\ud800"')+")", "d("+repr('"\\udc00"')+")", "d("+repr('"\ud800"')+")",
            "d(" + repr(' '*4096+'1') + ")",
            "d('true',type=int)", "d('1',type=bool)", "d('1',type=str)", "d('1',type=list[int])",
            "d('1',type=float)", "d('1',type=None)", "d('1',type=int,strict=True)", "d('[]',type=list[str])",
            "d('1',type=int,type=int)", "d('1',type='int')","m.encode(1)","m.json.Encoder()",
            "e(open('MUST_NOT_EXIST','w'))","d(open('MUST_NOT_EXIST','w'))",
            "from msgspec import *","from msgspec import encode","from msgspec.json import *",
            "from msgspec.json import Encoder","import msgspec as print",
            "from msgspec.json import encode as __builtins__","m=1","e=2",
        ):
            check('msgspec: atomic reject '+statement[:90],rejection,ms+statement+'\n',line=5,marker='MUST_NOT_EXIST')
        def msgspec_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(ms+'print(1)\n',encoding='utf-8');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_msgspec' not in b.stdout
        check('msgspec: unused imports do not embed serializer',msgspec_lazy)
        tl = "from tomllib import loads as parse\n"
        check("tomllib: look up typed root and table keys with alias", positive, tl + """
x = parse('color="blue"\\n[room]\\nChecked=true\\nlevel=+1_000')
alias = x
room = alias['room']
print(x['color'], room['Checked'], room['level']+21, len(alias), len(room), bool(room))
""")
        check("tomllib: same schema different order, same names and types", positive, tl + """
x = parse('n=-22\\nb=true\\n[a]\\nx="old"\\ny=1\\n[z]')
alias = x
x = parse('b=false\\nn=36\\n[z]\\n[a]\\ny=3\\nx="new"')
print(x['a']['x'], alias['a']['x'], x['n'], x['b'], len(x), not x['z'])
""")
        check("tomllib: root and empty table truth, case, loops and inline subscript", positive, tl + """
empty = parse('  # whitespace only')
print(len(empty),bool(empty))
x = parse('[A]\\n[ a ]\\nnumber=5\\nflag=false\\n')
print(len(x), bool(x['A']), x['a']['flag'])
for i in range(parse('n=3')['n']):
    print(i)
""")
        check("tomllib: escaped control/Unicode and non-escaped punctuation, CRLF", positive,
              tl + "x = parse(" + repr(
                  ' \t# comment 🦆\r\n[ \tA-\t ]#é\r\ny= "\\b\\t\\n\\f\\r\\"\\\\\\u0041\\U0001f986"\r\n'
                  "k = 'a\tb \u0085\u2028\u2029 #=\\x' # literal\r\n"
                  'm="\\\\uD800" # not a scalar escape\r\n') +
              ")\nprint(x['A-']['y'], x['A-']['k'], x['A-']['m'], len(x['A-']))\n")
        check("tomllib: short circuit does not evaluate duplicate file", positive, tl + """
print(False and bool(parse('x=1\\nx=2')))
print(True or bool(parse('[x]\\n[x]')))
q = parse('x=1') if 2 == 2 else parse('x=1\\nx=2')
print(q['x'])
""")
        for i, (doc, diag) in enumerate((
                ('a=1\na=2', "Cannot overwrite a value (at end of document)"),
                ('a=1\r\na=2 # hi', "Cannot overwrite a value (at line 2, column 4)"),
                ('[r]\nx="🦆"\nx="🦆"\r\n', "Cannot overwrite a value (at line 3, column 6)"),
                ('[a]\n [ a \t ]#suffix', "Cannot declare ('a',) twice (at line 2, column 8)"),
                ('x=true\n[x]', "Cannot overwrite a value (at line 2, column 3)"),
                ('[x]\na=false\na=true\n[x]', "Cannot overwrite a value (at line 3, column 7)"),
        )):
            error = ("tomllib.TOMLDecodeError: " + diag).encode()
            check(f"tomllib: exact native duplicate diagnostic {i}", runtime_reject,
                  tl + f"parse({doc!r})\n", line=2, token=error, python_error=error)
        for i, stmt in enumerate((
                "parse()", "parse('a=1', float)", "parse('a=1', parse_float=float)",
                "parse(s='a=1')", "parse(*['a=1'])", "parse(b'a=1')", "parse(80)",
                "parse('a=' + '1')", "parse(f'a=1')", "print(parse('x=1'))",
                "print(str(parse('x=1')))", "print(f\"{parse('x=1')}\")",
                "print(parse('a=1') == parse('a=1'))", "print(parse('a=1')['A'])",
                "print(parse('a=1')[1])", "print(parse('a=1')['a':])",
                "print(parse('a=1')['a'+''])", "print(parse('a=1')['a']['z'])",
                "parse('a=1')['a']=2", "parse('a=1').get('a')", "parse('a=1').keys()",
                "for k in parse('a=1'):\n    print(k)", "for k in parse('[a]')['a']:\n    print(k)",
                "__builtins__=parse('a=1')", "__annotations__=parse('a=1')",
        )):
            check(f"tomllib: reject unsupported API/use {i}", rejection, tl + stmt + "\n", line=2)
        for i, doc in enumerate((
                'a=+9223372036854775808123456789012345678901234567890123456789',
                'a=170141183460469231731687303715884105728', 'a=-170141183460469231731687303715884105729',
                'a=012', 'a=1_', 'a=0_1', 'a=1__2', 'a=0x40', 'a=0o40', 'a=0b10',
                'a=1.5', 'a=2e6', 'a=nan', 'a=True', 'a=2026-01-03', 'a=[1,2]',
                'a={ x=2 }', 'a.b=2', '[a.b]', '[[a]]', '["a"]', '"a"=1', "'a'=1",
                'é=1', '[]=1', 'a:1', 'a=', '[]', 'a=1 z=3', 'a="missing',
                'a="""no"""', "a='''x'''", 'a="\\e"', 'a="\\U0000DFFF"', 'a="\\U00110000"',
                'a="\\uD800"', 'a="\\u000"', 'a="x\ud800y"', 'a="x\x00y"', 'a="x\x7fy"',
                'a="x\ry"', 'a=1\r# no', '# \x01control', 'a = \u00a01', '\ufeffa=1',
                'a="' + 'я' * 32767 + '"',
        )):
            check(f"tomllib: reject unsupported literal grammar {i}", rejection,
                  tl + f"parse({doc!r})\n", line=2)
        for alias in ("len", "__annotations__", "__builtins__", "__class__", "True"):
            check(f"tomllib: reserved alias {alias}", rejection,
                  f"from tomllib import loads as {alias}\n", line=1)
        check("tomllib: reject unsupported load", rejection, "from tomllib import load\n", line=1)
        check("tomllib: reject variable shape/type change", rejection,
              tl + "x = parse('a=1')\nx = parse('a=true')\n", line=3)
        check("tomllib: reject shadowed annotation mapping", rejection,
              "import tomllib\n__annotations__=False\nok:bool=True\n", line=3)

        cfg = "from configparser import ConfigParser as Parser\np = Parser(interpolation=None)\n"
        check("configparser: imports, inheritance, empty values, alias mutation and rebinding", positive, cfg + """
p.read_string('[DEFAULT]\\nTitle=раньше\\nempty=default\\n[theme]\\nempty=\\n[Theme]\\nk=before')
alias = p
print(p.get('theme', 'TITLE'), p.get('theme', 'Empty'), len(p), bool(p))
print(alias.read_string('[DEFAULT]\\nTITLE: позже\\n[Theme]\\nk:after'))
print(p.get('theme', 'TITLE'), p.get('Theme','K'), p.get('DEFAULT', 'title'))
p = Parser(interpolation=None)
print(len(p), len(alias), alias.get('theme','title'))
""")
        check("configparser: explicit defaults, no interpolation, optional whitespace and literal punctuation", positive,
              cfg + "p.read_string(" + repr("\t; comment\r\n[DEFAULT]\t\r\nKey \t: \t %(other)s 100% #x ;y =: 🦆 \t\r\n[DEFAULT]\r\nother=!\r\n") +
              ")\nprint(p.get('DEFAULT','key'),len(p),bool(p))\n")
        check("configparser: independent objects, repeated source in loop and empty documents", positive, cfg + """
for i in range(3):
    p.read_string('[A]\\nname=value')
p.read_string('  # blank document')
print(len(p), p.get('A','name'), len(Parser(interpolation=None)))
""")
        for idx, (action, err) in enumerate((
                ("p.get('absent','X')", "configparser.NoSectionError: No section: 'absent'"),
                ("p.get('DEFAULT','X')", "configparser.NoOptionError: No option 'x' in section: 'DEFAULT'"),
                ("p.read_string('[A]\\n# ignored\\n[A]')", "configparser.DuplicateSectionError: While reading from '<string>' [line  3]: section 'A' already exists"),
                ("p.read_string('[A]\\nKEY=a\\nkey: b')", "configparser.DuplicateOptionError: While reading from '<string>' [line  3]: option 'key' in section 'A' already exists"),
                ("p.read_string('[DEFAULT]\\nKey=a\\n[DEFAULT]\\nkey=b')", "configparser.DuplicateOptionError: While reading from '<string>' [line  4]: option 'key' in section 'DEFAULT' already exists"))):
            check(f"configparser: runtime failure {idx}", runtime_reject, cfg + action + "\n",
                  line=3, token=err.encode(), python_error=err.encode())
        for i, body in enumerate((
                "Parser()", "Parser(None)", "Parser(interpolation=False)", "Parser(interpolation=None, strict=False)",
                "p.read_string()", "p.read_string('x', 'src')", "p.read_string(9)", "p.read_string(source='')",
                "p.get('A')", "p.get('A','B', fallback='c')", "p.get(section='A', option='B')",
                "p.get('','x')", "p.get('A', 'x y')", "p.get('A','я')", "p.read('/tmp/synthetic.ini')",
                "p.add_section('a')", "p.set('a','b','c')", "print(p)", "print(str(p))", "print(f'{p}')",
                "print(p == p)", "print(p['A'])", "p['A'] = 'B'", "p.optionxform = str",
                "for section in p:\n    print(section)", "p.getint('A','n')", "p.items()",
                "p.get('A', 'n' + 'a')", "p.read_string('[' + 'A]')", "p.read_string(*[''])")):
            check(f"configparser: reject out-of-scope use {i}", rejection, cfg + body + "\n", line=3)
        for i, doc in enumerate(("key=value", "[A]\n k=v", "[A]\nk=v\n  continued", "[A]\rX=1",
                                 "[]", "[not A]", "[A] junk", " [A]", "[a]\na b=x", "[a]\nno_value",
                                 "[A]\nα=v", "[a]\nx=a\x00b", "[A]\nx=a\u00a0b", "[a]\nx=\ud800",
                                 "#comment\nпривет", "[A]\nx=" + "а" * 32766)):
            check(f"configparser: reject unvalidated INI {i}", rejection, cfg + "p.read_string(" + repr(doc) + ")\n", line=3)
        for name in ("len", "__annotations__", "__builtins__", "__class__", "True"):
            check(f"configparser: reserved alias {name}", rejection,
                  f"from configparser import ConfigParser as {name}\n", line=1)
        check("configparser: rejected shadowed module annotations", rejection,
              "import configparser\n__annotations__=False\nok:bool=True\n", line=3)

        check("shlex: defaults, positional and keyword flags", positive, """
            import shlex as s
            from shlex import split as words
            text = 'green "snow leopard"'
            print(s.split(text), words(text, False), words(text, False, True))
            print(words(text, posix=True), words(text, comments=False))
            print(words(text, posix=True, comments=False), words(text, False, posix=True))
        """)
        check("shlex: empty quoted words, joined parts, Unicode and literal punctuation", positive,
              "from shlex import split as f\n" + "\n".join(f"print(f({v!r}))" for v in
                  ["", " \r\n\t ", "'' \"\" a''b 'c d'\"e\"", "'雪'🍵 e\u0301", "#abc a#b",
                   "a\x00b \x0b x\x0cy z\xa0t\u2028o", "a\\ b c\\\nd", "'a\\b' \"c\\zd\"", "\\\"\\'",
                   "a\t b\r c\n d", "\"a\\\\b\" \"a\\\"b\" \"a\\\nb\""]) + "\n")
        check("shlex: result aliases, len, truth, signed index, equality and iteration", positive, """
            from shlex import split as words
            tokens = words("red blue")
            same = tokens
            print(tokens[0], same[-1], len(tokens), bool(tokens), bool(words(" ")))
            print(tokens == words("red 'blue'"), tokens != words("blue red"))
            for color in tokens:
                print(color)
            for color in words("noon night"):
                print(color)
            print(f"{same}", str(tokens), not words(""))
        """)
        check("shlex: string representation chooses quotes and escapes from pinned Unicode", positive,
              "from shlex import split as f\nprint(f(" + repr(
                  "\"a'b\" 'a\"b' \"a'\\\"b\" 'a\\b' '\x00\x07\t\n\r\x7f\U0010ffff' '🦆\u200d'") + "))\n")
        check("shlex: evaluation occurs once, only on live branch", positive, """
            from shlex import split
            def marked(s: str) -> str:
                print("once")
                return s
            print(split(marked("a b"))[1])
            print(bool(False and bool(split("'"))))
        """)
        for idx, (v, msg) in enumerate([("'", "No closing quotation"), ('a"', "No closing quotation"),
                                       ("'x\\", "No closing quotation"), ("x\\", "No escaped character"),
                                       ('"x\\', "No escaped character")]):
            err = ("ValueError: " + msg).encode()
            check(f"shlex: precise EOF error {idx}", runtime_reject,
                  f"from shlex import split\nprint(split({v!r}))\n", line=2, token=err, python_error=err)
        for i, err in [(-2, b"IndexError: list index out of range"),
                       (2**80, b"IndexError: cannot fit 'int' into an index-sized integer")]:
            check(f"shlex: bad index {i}", runtime_reject,
                  f"import shlex\nprint(shlex.split('a')[{i}])\n", line=2, token=err, python_error=err)
        for idx, arguments in enumerate(["", "'a', True", "'a', False, False", "None", "2", "b'a'",
                                    "s='a'", "'a', bad=False", "'a',comments=0", "'a',posix=1",
                                    "'a',comments=flag", "'a',False,comments=False", "'a',False,True,False",
                                    "'a',**{}", "*['x']", "'a',posix=flag"]):
            check(f"shlex: reject unsupported arguments {idx}", rejection,
                  f"import shlex\nflag=True\nprint(shlex.split({arguments}))\n", line=3)
        for idx, body in enumerate(["x.append('a')", "print(x[:])", "print(x < x)",
                                    "x[0]='a'", "print(x[False])", "print(x.pop())", "print(x+x)",
                                    "print(shlex.quote('a'))", "print(shlex.join(x))"]):
            check(f"shlex: reject out-of-scope operation {idx}", rejection,
                  "import shlex\nx=shlex.split('a')\n" + body + "\n", line=3)
        for name in ("len", "__annotations__", "__builtins__", "ｉｆ"):
            check(f"shlex: reject reserved import name {name}", rejection,
                  f"from shlex import split as {name}\n", line=1)
        check("shlex: reject rebound annotation mapping", rejection,
              "import shlex\n__annotations__=False\nok:bool=bool(shlex.split('x'))\n", line=3)

        check("fnmatch: module alias, case-sensitive full match, result is a bool", positive, """
            import fnmatch as gl
            def fits(name: str) -> bool:
                return gl.fnmatchcase(name, '[a-z]*.rs')
            ok: bool = fits('main.rs')
            print(ok, not fits('Main.rs'), fits('.rs'), ok == True)
        """)
        check("fnmatch: from-import alias, wildcards include newline, slash and leading dot", positive,
              "from fnmatch import fnmatchcase as f\nprint(f('.a/b\\n.txt', '*?.txt'), f('aa/bb','a*b'),"
              " f('\\n','?'), f('','*'), f('','?'), f('',''), f('a',''))\n")
        check("fnmatch: Unicode scalars, no composition or case folding", positive, """
            from fnmatch import fnmatchcase
            print(fnmatchcase('🍵','?'), fnmatchcase('Ю','ю'), fnmatchcase('世界','世?'))
            print(fnmatchcase('é','?'), fnmatchcase('e\\u0301','?'), fnmatchcase('e\\u0301','??'))
            print(fnmatchcase('👩‍🔬','???'), fnmatchcase('Д','[A-z]'))
        """)
        check("fnmatch: class masks, boundaries and independent storage", positive, """
            from fnmatch import fnmatchcase as m
            print(m('A-7', '[ A-Z_]-[0-9]'), m('a-7', '[ A-Z_]-[0-9]'))
            print(m('^','[A-z]'), m(']','[A-z]'), m(' ','[ -A]'), m('0','[A-A0-9]'))
            print(m('a','[a-aa]'), m('aa','[aa]'), m('b','[bba]'))
        """)
        check("fnmatch: non-special punctuation, raw NUL and literal backslash", positive,
              "from fnmatch import fnmatchcase as f\n" + "\n".join(
                  f"print(f({text!r}, {pat!r}))" for text, pat in
                  [('x\\n\x00', r'x\?'+'\x00'), (']', ']'), ('a+$','a+$'), ('a!','!a'), ('\x00','?')]))
        check("fnmatch: argument evaluated once and ordinary bool short circuits", positive, """
            from fnmatch import fnmatchcase as pick
            def probe(s: str) -> str:
                print(s)
                return s
            def test(s: str) -> bool:
                return pick(probe(s), '*it')
            print(False and test('not evaluated'), True or test('not evaluated'))
            passed = test('hit')
            print(passed, 'yes' if passed else 'no', not test('miss'))
        """)
        check("fnmatch: repeated stars, complete anchoring and mixed predicates", positive, """
            import re
            import fnmatch
            print(fnmatch.fnmatchcase('ababa','***a*b*a'), fnmatch.fnmatchcase('ababa!', 'a*b*a'))
            print(fnmatch.fnmatchcase('a','*a*a*'), fnmatch.fnmatchcase('ab', '?**?'))
            print(re.fullmatch('[a-z]+','ab') is not None, fnmatch.fnmatchcase('Z','[a-z]'))
        """)
        check("fnmatch: 1024 scalars allowed even when UTF-8 is longer", positive,
              f"from fnmatch import fnmatchcase as f\nprint(f({'🦀'*1024!r}, {'🦀'*1024!r}), "
              f"f('', {'*'*1024!r}))\n")
        for idx, pat in enumerate(("[", "[]", "[ab", "[!a]", "[^b]", "[a-]", "[-a]", "[z-a]",
                                   "[0--9]", "[a-b-c]", "[é]", "[α-ω]", "[a!]", "[[a]", "[?]", "[*]",
                                   "[.]", "[a_!]", "[\\n]", "[\\]", "🍵"*1025, "*"*1025, "\ud800")):
            check(f"fnmatch: reject out-of-scope pattern {idx:02d}", rejection,
                  f"import fnmatch as m\nprint(m.fnmatchcase('a', {pat!r}))\n", line=2, token="fnmatch")
        for idx, expr in enumerate(("f('a')", "f('a','a',0)", "f(name='a', pat='a')", "f('a', pat='a')",
                                     "f(*('a','a'))", "f(b'a','a')", "f('a',b'a')", "f(11,'*')",
                                     "f('a', None)", "f('a', 'a' + 'b')", "f('a', p)")):
            check(f"fnmatch: reject argument shape/type {idx:02d}", rejection,
                  f"from fnmatch import fnmatchcase as f\np='a'\nprint({expr})\n", line=3)
        for name in ("fnmatch","filter","filterfalse","translate"):
            check(f"fnmatch: reject member {name}", rejection,
                  f"from fnmatch import {name}\n", line=1)
        for alias in ("str", "__builtins__", "__annotations__"):
            check(f"fnmatch: reject reserved import name {alias}", rejection,
                  f"from fnmatch import fnmatchcase as {alias}\n", line=1)
        check("fnmatch: reject rebound annotation mapping", rejection,
              "import fnmatch\n__annotations__=False\nok:bool=fnmatch.fnmatchcase('x','x')\n", line=3)

        # Fixed, self-authored programs. The bool is the test of match existence,
        # not a replacement for Python's Match object in expressions.
        check("re: anchored to the entire string and case-sensitive", positive, """
            import re
            print(bool(re.fullmatch('[A-Z]+[0-9]?', 'AB7')))
            print(bool(re.fullmatch('[A-Z]+[0-9]?', 'xAB7')))
            print(bool(re.fullmatch('[A-Z]+[0-9]?', 'AB77')))
            print(bool(re.fullmatch('[A-Z]+[0-9]?', 'AB')))
        """)
        check("re: empty, optional and overlapping greedy atoms", positive, """
            from re import fullmatch as f
            print(f('', '') is not None, f('', 'x') is None)
            print(f('[ab]*a?b+', 'ababbb') is not None, f('a*ab', 'ab') is not None)
            print(None is f('a+a', 'a'), None is not f('a+a', 'aaa'))
            print(f('z*[A-Za-z0-9_ ]?', '') is not None)
        """)
        check("re: truth contexts, while and ternary", positive, """
            import re as rx
            value = "a"
            if rx.fullmatch("a", value):
                print("yes")
            while rx.fullmatch("a+", value):
                value = value + "!"
            print("if" if rx.fullmatch("a+!", value) else "else")
            print(not rx.fullmatch("a", value), not rx.fullmatch("a!", value))
        """)
        check("re: text evaluated once, nested under short-circuit", positive, """
            from re import fullmatch
            def emit(s: str) -> str:
                print(s)
                return s
            print(bool(fullmatch('a?', emit('a'))))
            print(fullmatch('z', emit('b')) is None)
            print(False and bool(fullmatch('a', emit('not evaluated'))))
            print(True or bool(fullmatch('a', emit('not evaluated'))))
        """)
        check("re: Unicode subjects cannot match ASCII; binary control literals", positive,
              "import re\nprint(bool(re.fullmatch('a*', 'é')), bool(re.fullmatch('[A-z]', '_')),"
              " bool(re.fullmatch('\\x00\\n', '\\x00\\n')), bool(re.fullmatch('\\x7f', '\\x7f')))\n")
        check("re: maximum validated pattern length", positive,
              f"from re import fullmatch as f\nprint(bool(f({'a'*1024!r}, {'a'*1024!r})))\n")
        for idx, pattern in enumerate(("[a", "[]", "[^a]", "[z-a]", "[a-]", "[-a]", "[ab!]",
                                       "a++", "a??", "a+*", "*a", "(a)", "a|b", "a{2}", ".",
                                       "^", "$", "\\d", "[\\d]", "é", "a"*1025, "[[ab]]")):
            check(f"re: reject pattern {idx:02d}", rejection,
                  f"import re\nprint(bool(re.fullmatch({pattern!r}, 'a')))\n", token="re.fullmatch")
        for idx, expr in enumerate(("re.fullmatch('a', 'a')",
                                    "str(re.fullmatch('a','a'))", "re.fullmatch('a','a') == None",
                                    "bool(re.fullmatch('a', 1))", "bool(re.fullmatch('a', b'a'))",
                                    "bool(re.fullmatch('a', 'a', 0))", "bool(re.fullmatch('a', string='a'))",
                                    "bool(re.fullmatch(pattern='a', string='a'))", "bool(re.fullmatch('a'))",
                                    "bool(re.fullmatch('a' + 'b', 'ab'))", "bool(re.search('a', 'a'))",
                                    "re.fullmatch('a', 'a').group()", "re.fullmatch('a', 'a') is True",
                                    "None is re.fullmatch('a', 'a') is None")):
            check(f"re: reject result or call shape {idx:02d}", rejection,
                  f"import re\nresult = {expr}\n")
        for alias in ("int", "__builtins__", "__annotations__"):
            check(f"re: reject reserved import alias {alias}", rejection,
                  f"from re import fullmatch as {alias}\n", line=1)
        check("re: reject nonliteral pattern variable", rejection,
              "import re\np='ab'\nprint(bool(re.fullmatch(p,'ab')))\n", line=3)
        check("re: reject module-level rebound annotation mapping", rejection,
              "import re\n__annotations__=False\nok:bool=bool(re.fullmatch('x','x'))\n", line=3)
        # All CPython programs here are self-authored fixed fixtures, never user input.
        # Hex represents data, not text: keep input, output and intermediate types bytes.
        # CPython reference programs are compared with separately generated
        # binaries, with the input Python file deleted and PATH empty at runtime.
        codec_import = "from codecs import decode as read\n"
        check("codecs: UTF-8 positional signature and aliases", positive, r"""
            import codecs as text
            from codecs import decode as read
            for i in range(2):
                print(read(b'\xef\xbb\xbfA\x00\x7f\xc3\xa9\xe6\x97\xa5\xf0\x9f\x8c\x8d', 'utf-8', 'strict'))
                print(len(text.decode(b'\xf4\x8f\xbf\xbf', 'utf-8', 'strict')), bool(read(b'', 'utf-8', 'strict')))
        """, to_stdout=True)
        check("codecs: evaluate argument once; typing and text remain native", positive, r"""
            from codecs import decode as D
            from json import dumps
            def data() -> bytes:
                print("once")
                return b'e\xcc\x81'
            def read(value: bytes) -> str:
                return D(value, 'utf-8', 'strict')
            text: str = read(data())
            print(dumps(text), len(text), text == 'é')
        """)
        check("codecs: compatibility with bytes adapters; no eager invalid-data evaluation", positive, r"""
            from array import array
            from binascii import unhexlify
            import codecs
            from codecs import decode
            v = array('B')
            v.append(65)
            x = decode(v.tobytes(), 'utf-8', 'strict')
            y = codecs.decode(unhexlify(b'e29883'), "utf-8", "strict")
            if False:
                x = decode(b'\xff', 'utf-8', 'strict')
            print(x + y)
        """)
        # All of these errors are discovered by the translated call at run time;
        # CPython numbers input bytes, not decoded code points, in its messages.
        for data, why in [
                (b'\x80', "byte 0x80 in position 0: invalid start byte"),
                (b'\xf5', "byte 0xf5 in position 0: invalid start byte"),
                (b'\xc3\xa9\xff', "byte 0xff in position 2: invalid start byte"),
                (b'\xe0\x80\x80', "byte 0xe0 in position 0: invalid continuation byte"),
                (b'\xed\xa0', "byte 0xed in position 0: invalid continuation byte"),
                (b'\xf4\x90', "byte 0xf4 in position 0: invalid continuation byte"),
                (b'A\xf0\x90 \xff', "bytes in position 1-2: invalid continuation byte"),
                (b'\xf0\x90\x90A', "bytes in position 0-2: invalid continuation byte"),
                (b'\xc2', "byte 0xc2 in position 0: unexpected end of data"),
                (b'X\xf4\x8f\xbf', "bytes in position 1-3: unexpected end of data")]:
            error = ("UnicodeDecodeError: 'utf-8' codec can't decode " + why).encode()
            check("codecs: " + data.hex() + " exact reason/range/exception note", runtime_reject,
                  codec_import + f"read({data!r}, 'utf-8', 'strict')", 2,
                  error + b"\ndecoding with 'utf-8' codec failed", error)
        for tag, source, line in [
                ("no args", "read()", 2), ("defaults", "read(b'abc')", 2), ("default errors", "read(b'','utf-8')", 2),
                ("extra arg", "read(b'', 'utf-8','strict', True)", 2),
                ("encoding keyword", "read(b'', encoding='utf-8', errors='strict')", 2),
                ("errors keyword", "read(b'', 'utf-8', errors='strict')", 2),
                ("all keywords", "read(obj=b'',encoding='utf-8',errors='strict')", 2),
                ("starred", "read(*[1], 'utf-8', 'strict')", 2),
                ("kwargs", "read(b'', 'utf-8', **{})", 2),
                ("alias", "read(b'', 'utf8', 'strict')", 2),
                ("uppercase", "read(b'', 'UTF-8', 'strict')", 2),
                ("other text encoding", "read(b'', 'ascii', 'strict')", 2),
                ("BOM codec", "read(b'', 'utf-8-sig', 'strict')", 2),
                ("bytes codec", "read(b'', 'hex', 'strict')", 2),
                ("mode", "read(b'', 'utf-8', 'replace')", 2),
                ("surrogatepass", "read(b'', 'utf-8', 'surrogatepass')", 2),
                ("dynamic encoding", "e='utf-8'\nread(b'', e, 'strict')", 3),
                ("dynamic errors", "e='strict'\nread(b'', 'utf-8', e)", 3),
                ("encoding expression", "read(b'', 'utf-'+'8', 'strict')", 2),
                ("f-string mode", "read(b'', 'utf-8', f'strict')", 2),
                ("text", "read('text', 'utf-8', 'strict')", 2),
                ("array", "from array import array\nread(array('B'), 'utf-8', 'strict')", 3),
                ("none", "read(None, 'utf-8', 'strict')", 2),
                ("list", "read([], 'utf-8', 'strict')", 2),
                ("missing member", "from codecs import encode", 2),
                ("lookup", "import codecs\ncodecs.lookup('utf-8')", 3),
                ("star import", "from codecs import *", 2),
                ("as value", "f=read", 2), ("rebind function", "read=0", 2),
                ("nested not bytes", "read(read(b'', 'utf-8','strict'), 'utf-8','strict')", 2),
                ("alias hides builtin", "import codecs as bytes", 2),
                ("alias hides module annotations", "from codecs import decode as __annotations__", 2),
                ("clobbered annotations", "__annotations__=read(b'','utf-8','strict')\ns: str = 'q'", 3),
                ("local alias", "def f(read: str) -> str:\n    return read", 2)]:
            check("codecs: reject " + tag, rejection, codec_import + source, line=line)

        def codecs_runtime_inclusion():
            for source, used in [("print(7)", False), ("import codecs\nprint(7)", False),
                                 (codec_import + "print(read(b'', 'utf-8', 'strict'))", True)]:
                folder, path = case(source)
                out = run([sys.executable, converter, path], folder)
                assert out.returncode == 0, desc(out)
                assert (b'mod py_codecs {' in out.stdout) == used
        check("codecs: inline native decoder only on actual use", codecs_runtime_inclusion)

        array_import = "from array import array as A\n"
        check("array: empty plus all 256 octets and natural truth", positive, array_import + """
a = A('B')
empty = a.tobytes()
print(len(a), bool(a), not a, a.tobytes())
for i in range(256):
    a.append(i)
print(empty, a.tobytes(), len(a), bool(a), a.tobytes()[-1])
""")
        check("array: assignment shares storage, rebinding does not mutate prior handles", positive, """
            import array as buffers
            from array import array as New
            a = b = buffers.array('B')
            c = New('B')
            old = a.tobytes()
            b.append(19)
            frozen = a.tobytes()
            b = c
            b.append(23)
            print(old, frozen, a.tobytes(), b.tobytes(), c.tobytes())
            b = a
            print(b.append(255), frozen, c.tobytes(), a.tobytes())
        """)
        check("array: expression order, argument evaluated once, result is None", positive, array_import + """
def tick(n: int) -> int:
    print(n)
    return n
a = A('B')
print(a.tobytes(), a.append(tick(52)), a.tobytes(), a.append(len(a.tobytes())), a.tobytes())
print(A('B').append(4), A('B').tobytes())
""")
        check("array: conditional selects the original handle and loops retain snapshots", positive, array_import + """
a = A('B')
b = A('B')
for i in range(5):
    (a if i % 2 == 0 else b).append(i)
c = a or b
c.append(6)
print(a.tobytes(), b.tobytes(), (a and b).tobytes())
""")
        check("array: annotation of snapshots, typed helper and dead branch", positive, array_import + """
def sample(n: int) -> bytes:
    a = A('B')
    a.append(n)
    if n < 0:
        a.append(1000)
    return a.tobytes()
b: bytes = sample(88)
print(b)
""")
        for n in (-1, 256, 511, -(1 << 127), (1 << 127) - 1):
            err = (b"Python int too large to convert to C long" if abs(n).bit_length() > 100 else
                   b"unsigned byte integer is less than minimum" if n < 0 else b"unsigned byte integer is greater than maximum")
            check(f"array: CLI CPython bounds error {n}", runtime_reject,
                  array_import + f"a=A('B')\na.append({n})", 3, b"OverflowError: " + err, b"OverflowError: " + err)
        for title, source, line in [
            ("empty code list", "A()", 2), ("other type", "A('b')", 2),
            ("computed type", "t='B'\nA(t)", 3), ("bytes type code", "A(b'B')", 2),
            ("initializer", "A('B',[1, 2])", 2), ("bytes initializer", "A('B', b'x')", 2),
            ("constructor keyword", "A(typecode='B')", 2), ("star in ctor", "A(*['B'])", 2),
            ("append missing", "A('B').append()", 2), ("append extra", "A('B').append(1,2)", 2),
            ("bool value", "A('B').append(True)", 2), ("float value", "A('B').append(5.5)", 2),
            ("bytes value", "A('B').append(b'x')", 2), ("keyword value", "A('B').append(value=1)", 2),
            ("star value", "A('B').append(*[5])", 2), ("tobytes arg", "A('B').tobytes(1)", 2),
            ("tobytes keyword", "A('B').tobytes(order='C')", 2), ("unsupported method", "A('B').extend([4])", 2),
            ("index", "A('B')[0]", 2), ("write index", "a=A('B')\na[0]=1", 3), ("array equality", "A('B') == A('B')", 2),
            ("array print", "print(A('B'))", 2), ("array formatting", 'f"{A(\'B\')}"', 2),
            ("bare method", "fn = A('B').append", 2), ("other receiver", "a=[1]\na.append(2)", 3),
            ("unsupported member", "from array import typecodes", 2), ("builtin alias", "import array as int", 2),
            ("special alias", "from array import array as __annotations__", 2),
            ("annotation mapping", "__annotations__ = A('B')", 2),
            ("replaced map", "__annotations__=42\na: int=1", 3),
            ("constructor shadowed", "A=42", 2), ("local shadowing", "def f(A: int) -> int:\n    return A", 2),
            ("array annotation", "a: A = A('B')", 2), ("bare constructor", "make = A", 2),
            ("out-of-subset integer", f"A('B').append({1<<127})", 2),
        ]:
            check("array: atomic rejection " + title, rejection, array_import + source, line=line)

        def array_runtime_inclusion():
            for source, used in [("print(7)", False), ("import array\nprint(7)", False),
                                 ("from array import array as A\nprint(A('B').tobytes())", True)]:
                cwd, src = case(source)
                out = run([sys.executable, converter, src], cwd)
                assert out.returncode == 0, desc(out)
                assert (b'mod py_array {' in out.stdout) == used
        check("array: include Rust runtime only on actual use", array_runtime_inclusion)

        st_import = "from struct import pack as p, unpack as u\n"
        check("struct: both endian orders and typed length", positive, st_import + """
n = 0x01020384
a = p('<I', n)
b = p('>I', n)
print(a, b, len(a), a[0], b[-1], u('>I', a), u('<I', b))
""")
        check("struct: each integer boundary and sign extension", positive, st_import + """
print(p('<h', -32768), p('<h', -1), p('<h', 0), p('<h', 32767))
print(u('<h', p('<h', -32768)), u('<h', p('<h', 32767)))
print(p('<I', 0), p('>I', 4294967295), u('<I', p('>I', 4294967295))[0])
""")
        check("struct: tuple representation, value comparison, truth, negative index and binding", positive,
              st_import + r"""
v = u('<h', b'\x00\x00')
a = u('<I', b'\x00\x00\x00\x00')
neg = u('<h', p('<h', -2))
i = -1
print(v, str(neg), f'{a!s}', len(v), bool(v), not v, v[i], a[0])
print(v == a, neg != a, neg < v <= a, a > neg, a >= v)
alias = v
w, = alias
[y] = neg
print(w, y, (v if w else neg), (v and a), (v or neg))
for elem in alias:
    print(elem)
for val in u('<I', p('<I', 256)):
    print(val)
""")
        check("struct: aliases, side effects once, interop with other bytes adapters", positive, r"""
import struct as wire
from struct import unpack as read
from binascii import hexlify, unhexlify
def tick(n: int) -> int:
    print('pack', n)
    return n
def make(n: int) -> bytes:
    return wire.pack('>I', tick(n))
def passthrough(b: bytes) -> bytes:
    print('unpack', b)
    return b
def field(b: bytes) -> int:
    return read('>I', passthrough(b))[-1]
encoded: bytes = make(16909060)
print(hexlify(encoded), field(unhexlify(b'01020304')))
""")
        check("struct: invalid values in skipped branch produce no runtime errors", positive,
              st_import + "if False:\n    p('<I', -1)\n    u('<h', b'')\nprint(7)")
        for fmt, val in [("<I", -1), (">I", 4294967296), ("<h", -32769), ("<h", 32768),
                         (">I", -(2**127)), ("<h", 2**127-1)]:
            message = (b"struct.error: 'h' format requires -32768 <= number <= 32767" if fmt == "<h" else
                       b"struct.error: 'I' format requires 0 <= number <= 4294967295")
            check("struct: CLI out-of-range " + repr((fmt, val)), runtime_reject,
                  st_import + f"print(\n    p({fmt!r}, {val}))", 3, token=message, python_error=message)
        for fmt, length in [("<I", 0), (">I", 3), ("<I", 5), ("<h", 1), ("<h", 3)]:
            message = f"struct.error: unpack requires a buffer of {2 if fmt == '<h' else 4} bytes".encode()
            check("struct: CLI buffer length " + repr((fmt, length)), runtime_reject,
                  st_import + f"print(\n    u({fmt!r}, {bytes(length)!r})[0])",
                  3, token=message, python_error=message)
        for i in [1, -2, 2**100]:
            message = (b"IndexError: tuple index out of range" if i.bit_length() < 32 else
                       b"IndexError: cannot fit 'int' into an index-sized integer")
            check("struct: CLI singleton index " + str(i), runtime_reject,
                  st_import + f"print(u('<h', {bytes(2)!r})[{i}])", 2, token=message, python_error=message)
        for title, source, line in [
            ("implicit native", "p('I', 1)", 2), ("explicit native", "u('@I', b'')", 2),
            ("host standard", "p('=I', 1)", 2), ("network alias", "p('!I', 1)", 2),
            ("repeated", "p('<2I', 1)", 2), ("multiple fields", "p('<Ih', 1)", 2),
            ("unsupported signed order", "u('>h', b'')", 2),
            ("utf8 confusable", "p('＜I', 1)", 2), ("dynamic format", "f = '<I'\np(f, 1)", 3),
            ("byte format", "p(b'<I', 1)", 2), ("bool is not exact int", "p('<I', True)", 2),
            ("float", "p('<I', 2.0)", 2), ("wrong data type", "u('<I', '1234')", 2),
            ("other buffer type", "u('<I', bytearray(b'1234'))", 2), ("keyword", "u('<I', buffer=b'')", 2),
            ("asterisk", "p('<I', *[1])", 2), ("kwargs", "p('<I', **{})", 2),
            ("missing field", "p('<I')", 2), ("extra field", "p('<h', 1, 2)", 2),
            ("unpack count", "u('<I', b'', 3)", 2), ("constructor", "from struct import Struct", 2),
            ("calcsize", "import struct\nstruct.calcsize('<I')", 3),
            ("star import", "from struct import *", 2), ("module as builtin", "import struct as bool", 2),
            ("special alias", "from struct import unpack as __name__", 2),
            ("function as value", "fn = p", 2), ("slice", "u('<h', b'xx')[:1]", 2),
            ("other index type", "u('<h', b'xx')[0.0]", 2), ("more targets", "a, b = u('<h', b'xx')", 2),
            ("mutation", "a = u('<h', b'xx')\na[0] = 4", 3),
            ("annotations mapping", "__annotations__ = u('<h', b'xx')", 2),
            ("annotations overwritten by decoded field", "__annotations__, = u('<h', b'xx')\nx: int = 2", 3),
            ("annotations overwritten by iterated field", "for __annotations__ in u('<h', b'xx'):\n    pass\nx: int = 2", 4),
        ]:
            check("struct: atomic rejection " + title, rejection, st_import + source, line=line)

        def struct_runtime_inclusion():
            for source, have_struct, have_bytes in [
                ("import struct\nprint(7)", False, False),
                ("from struct import pack\nprint(b'abc')", False, True),
                ("from struct import unpack\nprint(unpack('<h', b'xx'))", True, True),
                ("from struct import pack\nprint(pack('>I', 1))", True, True),
                ("from binascii import hexlify\nprint(hexlify(b'ab'))", False, True),
            ]:
                cwd, src = case(source)
                out = run([sys.executable, converter, src], cwd)
                assert out.returncode == 0, desc(out)
                for module, want in [(b'py_struct', have_struct), (b'py_bytes', have_bytes)]:
                    assert (b'mod ' + module + b' {' in out.stdout) == want, (module, source)
        check("struct: independent on-demand Rust runtime", struct_runtime_inclusion)

        hex_import = "from binascii import hexlify as enc, unhexlify as dec\n"
        check("binascii: empty/leading zeros/unsigned high bytes and mixed-case input", positive,
              hex_import + r"""
print(enc(b''), dec(b''), enc(b'\x00\x01\xff\x80'))
print(dec(b'00fFaAbBcC09'), len(dec(b'ff')), dec(b'80')[0])
""")
        check("binascii: encode all bytes, round trip and use a stored alias", positive,
              hex_import + f"raw = {bytes(range(256))!r}\na = raw\nprint(enc(raw), dec(enc(raw)) == a, a)")
        check("binascii: typed function, module alias and once-only side effects", positive, r"""
import binascii as wire
def source(i: int) -> bytes:
    print(i)
    return b'a' if i == 1 else b'\x00'
def trip(i: int) -> bytes:
    return wire.unhexlify(wire.hexlify(source(i)))
for i in range(3):
    print(trip(i))
""")
        check("binascii: invalid data only fails on the executed branch", positive,
              hex_import + "print(b'x' or dec(b'!'), dec(b'--') if False else b'ok')")
        check("binascii: interoperate with base64 and flatten mixed chains", positive,
              hex_import + "from base64 import b64encode as b, b64decode as d\nprint("
              + "dec(enc(d(b(" * 40 + "b'x'" + "),validate=True)))" * 40 + ")")
        check("binascii: arguments can have hex-like variable/function names", positive,
              "import binascii as hx\ndef hexlify(arg: bytes) -> bytes:\n    return hx.unhexlify(arg)\n"
              "print(hexlify(b'78'), hx.hexlify(b'x'))")
        for raw, message in [(b'?', "Odd-length string"), (b'f', "Odd-length string"),
                             (b'!!A', "Odd-length string"), (b'00ff!', "Odd-length string"),
                             (b'!0', "Non-hexadecimal digit found"), (b'0 ', "Non-hexadecimal digit found"),
                             (b'0x', "Non-hexadecimal digit found"), (b'00\x00\xff', "Non-hexadecimal digit found")]:
            error = ("binascii.Error: " + message).encode()
            check(f"binascii: CLI error on {raw!r}", runtime_reject,
                  hex_import + f"print(enc(\n    dec({raw!r})))", 3, token=error, python_error=error)

        for label, src in [
            ("text encode", "enc('ab')"), ("text decode", "dec('ab')"), ("semicolon/group", "enc(b'ab', b':', 2)"),
            ("separator", "enc(b'ab', b':')"), ("keyword sep", "enc(b'a', sep=b':')"),
            ("keyword grouping", "enc(b'a', bytes_per_sep=2)"), ("keyword input", "enc(data=b'a')"),
            ("keyword decode", "dec(hexstr=b'61')"), ("empty call", "enc()"), ("two decode args", "dec(b'ab', 1)"),
            ("integer", "enc(1)"), ("list", "dec([0])"), ("star", "enc(*(b'abc',))"),
            ("other buffer type", "enc(bytearray(b'abc'))"), ("function used as value", "fn = dec"),
            ("alternate encode name", "from binascii import b2a_hex"),
            ("alternate decode name", "from binascii import a2b_hex"),
            ("unknown member", "import binascii as hx\nhx.hex(b'a')"), ("star import", "from binascii import *"),
            ("reserved alias", "import binascii as bytes"), ("special alias", "from binascii import hexlify as __name__"),
        ]:
            check("binascii: atomic rejection " + label, rejection, hex_import + src,
                  line=3 if label == "unknown member" else 2)

        def codec_runtime_inclusion():
            for source, have_hex, have_b64, have_bytes in [
                ("import binascii\nprint(7)", False, False, False),
                ("from binascii import unhexlify\nprint(b'abc')", False, False, True),
                ("from binascii import hexlify\nprint(hexlify(b'ab'))", True, False, True),
                ("from base64 import b64encode\nprint(b64encode(b'ab'))", False, True, True),
            ]:
                cwd, src = case(source)
                out = run([sys.executable, converter, src], cwd)
                assert out.returncode == 0, desc(out)
                for module, want in [(b'py_binascii', have_hex), (b'py_base64', have_b64), (b'py_bytes', have_bytes)]:
                    assert (b'mod ' + module + b' {' in out.stdout) == want, (module, source)
        check("binascii: independent on-demand Rust runtimes", codec_runtime_inclusion)
        # Standard Base64 only; the Rust program must implement the codec on bytes
        # produced at runtime, not fold literal arguments in the Python frontend.
        codec = "from base64 import b64encode as enc, b64decode as dec\n"
        check("base64: RFC 4648 vectors and literal result bytes", positive, codec + """
for n in range(7):
    b = b'' if n == 0 else b'f' if n == 1 else b'fo' if n == 2 else b'foo' if n == 3 else b'foob' if n == 4 else b'fooba' if n == 5 else b'foobar'
    e = enc(b)
    print(e, dec(e, validate=True), e == enc(dec(e, validate=True)))
""")
        check("base64: typed function and module alias; print genuine bytes", positive, r"""
import base64 as b
def unpack(s: bytes) -> bytes:
    return b.b64decode(s, validate=True)
b64: bytes = b.b64encode(b'\x00\xff\xfb')
print(b64, unpack(b64), unpack(b64)[-1], len(b64))
""")
        check("base64: all octets print and round trip", positive,
              codec + f"raw = {bytes(range(256))!r}\nprint(raw, enc(raw), raw == dec(enc(raw), validate=True))")
        check("bytes: standalone literals, quote choice and escaping, dynamic indexing", positive, r'''
def first(s: bytes, i: int) -> int:
    return s[i]
print(b'', b"'", b'"', b"""'"\\""", b"\a\b\t\n\v\f\r\x7f\x80")
s = b"\x00\xff"
for j in range(-2,2):
    print(first(s,j), f'{s}', str(s))
''')
        check("base64: discontinuous pad bits are a different case from nonzero discarded bits",
              positive, codec + "print(dec(b'//==',validate=True),dec(b'///=',validate=True))")
        check("bytes: bool, equality, lazy bool ops, aliases and variables called bytes", positive, codec + """
bytes = 8
a = b''
r = a or enc(b'abc')
s = r
r = enc(b'z')
print(bool(a), not s, s == b'YWJj', s != r, r and s, bytes, bool(b'\x01'))
""".replace("\x01", r"\x01"))
        check("base64: evaluate input once; outer calls don't duplicate it", positive, codec + """
def choose(i: int) -> bytes:
    print(i)
    return b'one' if i == 1 else b'two'
for i in range(3):
    print(dec(enc(choose(i)), validate=True))
""")
        check("base64: skipped decode does not raise", positive, codec + """
print(b'yes' or dec(b'!', validate=True))
print(dec(b'no!', validate=True) if False else b'ok')
""")
        check("base64: chain within Python parser depth", positive,
              codec + "print(" + "dec(enc(" * 75 + "b'x'" + "),validate=True)" * 75 + ")")
        check("bytes: annotations without codec calls", positive, """
def item(s:bytes)->bytes:
    return s
print(item(b''))
""")
        check("bytes: local variable annotation does not store in module metadata", positive, codec + """
def unpack() -> bytes:
    payload: bytes = b'x'
    return payload
__annotations__ = 1
print(unpack())
""")
        for raw, message in [
            (b"===", "Leading padding not allowed"), (b"AAAA=", "Excess padding not allowed"),
            (b"TQ==!", "Excess data after padding"), (b"ZA=A", "Discontinuous padding not allowed"),
            (b"A=!", "Only base64 data is allowed"), (b"--8=", "Only base64 data is allowed"),
            (b"AA=", "Incorrect padding"), (b"AAAAA===",
             "Invalid base64-encoded string: number of data characters (5) cannot be 1 more than a multiple of 4"),
        ]:
            error = ("binascii.Error: " + message).encode()
            check(f"base64: strict decode of {raw!r}", runtime_reject,
                  codec + f"print(dec({raw!r}, validate=True))", 2, token=error,
                  python_error=error if sys.version_info[:3] == (3, 12, 16) else None)
        for i, error in [(3, b"IndexError: index out of range"), (-4, b"IndexError: index out of range"),
                         (2**100, b"IndexError: cannot fit 'int' into an index-sized integer")]:
            check(f"bytes: signed index {i} out of range", runtime_reject, f"print(b'abc'[{i}])", 1,
                  token=error, python_error=error)
        for label, src, line in [
            ("encode str", "enc('foo')", 2), ("decode str", "dec('TQ==',validate=True)", 2),
            ("encode list", "enc([1,2])", 2), ("decode bool", "dec(True,validate=True)", 2),
            ("empty constructor", "enc(bytes())", 2), ("bytearray", "enc(bytearray(b'x'))", 2),
            ("keyword source", "enc(s=b'x')", 2), ("altchars encode", "enc(b'x',b'-_')", 2),
            ("explicit None", "enc(b'x', None)", 2), ("encode validate", "enc(b'x',validate=True)", 2),
            ("missing validate", "dec(b'TQ==')", 2), ("explicit false", "dec(b'',validate=False)", 2),
            ("truthy integer", "dec(b'',validate=1)", 2), ("variable flag", "v=True\ndec(b'',validate=v)", 3),
            ("positional flag", "dec(b'',True)", 2), ("duplicate validation", "dec(b'',validate=True,validate=True)", 2),
            ("unknown keyword", "dec(b'',strict=True)", 2), ("star expansion", "enc(*(b'x',))", 2),
            ("url-safe", "from base64 import urlsafe_b64encode", 2), ("b64decode value", "f=dec", 2),
            ("slice", "b'abc'[:1]", 2), ("mutation", "a=b'abc'\na[0]=1", 3),
            ("concatenation", "b'a'+b'b'", 2), ("comparison with str", "b'a' == 'a'", 2),
            ("ordering", "b'a' < b'b'", 2), ("bool index", "b'a'[True]", 2),
            ("bytes iteration", "for x in b'abc': print(x)", 2), ("builtin alias", "import base64 as bytes", 2),
            ("special alias", "from base64 import b64encode as __builtins__", 2),
            ("shadow module bytes annotation", "from math import sqrt as bytes\nx:bytes=b'a'", 3),
            ("rebound annotations mapping", "__annotations__=1\npacket:bytes=enc(b'x')", 3),
            ("annotated metadata target", "__annotations__:bytes=b'x'", 2),
            ("module resolution of annotations mapping", "def __annotations__()->int:\n return 1\nx:bytes=b'x'", 4),
            ("new bytes binding to metadata mapping", "__annotations__=b''\nx:int=1", 2),
        ]:
            check("base64/bytes: atomic rejection " + label, rejection, codec + src, line=line)

        # Default-excel reader, direct for header only.
        csv_import = "from csv import reader as read\n"
        check("csv: common records, blanks, trailing fields, CRLF and non-BMP", positive, csv_import + r"""
for row in read(['city,count,', '"Мир, 雪",23,🌙\r\n', '', '\r\n', ',,']):
    print(len(row), bool(row))
    for field in row:
        print(len(field), field)
""")
        check("csv: inline tuple, quoting across physical items, non-strict EOF", positive, r"""
            import csv as sheet
            for row in sheet.reader(('"ab', 'cd",x\r\n', '"a\r\n', 'b"extra,"half', '')):
                for field in row:
                    print(len(field), field)
        """)
        check("csv: empty outer tuple vs blank lines and empty quoted/unquoted fields", positive,
              csv_import + r"""
for row in read(()): print("unexpected")
for row in read(('', '\n', '""', ',')):
    print(len(row), bool(row))
    for field in row: print(len(field))
""", golden312=b'0 False\n0 False\n1 True\n0\n2 True\n0\n0\n')
        check("csv: dynamic source strings evaluated before first next, later malformed row not read",
              positive, r"""
            from csv import reader
            def line(s: str) -> str:
                print("build:", len(s))
                return s
            for row in reader([line("a,b"), line("bad\nline"), line("end")]):
                print(row[0], row[-1])
                break
        """, golden312=b'build: 3\nbuild: 8\nbuild: 3\na b\n')
        check("csv: escapes are literal unless doubled quotes, preserve NUL and whitespace", positive,
              csv_import + r'''
for row in read(['a\\, b,\tq,\\x,"a""b",\x00', ' "b",a"c","q" post', '\u2028,\ufeff,\u0301']):
    for field in row: print(len(field), field)
''')
        check("csv: row alias survives another record, replay and read-only equality", positive, csv_import + """
for row in read(['a,b']):
    old = row
for row in read(['a,b','x,y','']):
    if not row:
        continue
    print(old == row, old != row, row[-2], old[1])
    for cell in row:
        if cell == "a": continue
        print(cell)
    for cell in row: print(cell, end="|")
    print("")
print(old[0])
""")
        check("csv: nested readers and early function return before bad line", positive, r"""
            from csv import reader as rows
            def answer(a: str) -> str:
                for outer in rows((a, 'invalid\nrecord')):
                    for inner in rows([outer[-1]]):
                        return inner[1]
                return "missing"
            print(answer('first,"second,third"'))
        """, golden312=b'third\n')
        check("csv: dynamic index evaluated once, list length truth, no reparsing earlier row", positive, """
            import csv
            def idx(n: int) -> int:
                print("index")
                return n
            for row in csv.reader(["a,b,c"]):
                print(row[idx(-1)], row[idx(1)], row[idx(0)])
        """, golden312=b'index\nindex\nindex\nc b a\n')
        check("csv: input list eagerly evaluates an error even if loop would break", runtime_reject,
              csv_import + "def value(i:int) -> str:\n return str(1//i)\nfor row in read(['x',value(0)]): break",
              3, token=b"integer division by zero", python_error=b"ZeroDivisionError")
        check("csv: newline in unquoted field reports the reader call location", runtime_reject,
              csv_import + r"for row in read(['a,b\r\nc,d']): print(row[0])", 2,
              token=b"_csv.Error: new-line character seen in unquoted field", python_error=b"_csv.Error:")
        check("csv: Unicode codepoint field limit (not UTF-8 bytes)", positive,
              csv_import + "s = '🦆'\nfor _ in range(17): s = s+s\nfor row in read([s+',ok']): print(len(row[0]),row[-1])",
              golden312=b'131072 ok\n')
        check("csv: over field limit after different physical input", runtime_reject,
              csv_import + "s = '🦆'\nfor _ in range(17): s=s+s\nfor row in read(['\"'+s,'x\"']): pass",
              4, token=b"_csv.Error: field larger than field limit (131072)", python_error=b"field larger than")
        for idx, token in [(-2, b"IndexError: list index out of range"), (1, b"IndexError: list index out of range"),
                           (2**127-1, b"IndexError: cannot fit 'int' into an index-sized integer")]:
            check(f"csv: signed invalid index {idx}", runtime_reject,
                  csv_import + f"for row in read(['x']): print(row[{idx}])", 2, token=token, python_error=token)
        for label, src, line in [
            ("no args", "for row in read(): pass", 2),
            ("stored reader", "obj=read(['abc'])", 2),
            ("dynamic iterable", "data=[2]\nfor row in read(data): pass", 3),
            ("bare string", "for row in read('abc'): pass", 2),
            ("generator", "for row in read(str(i) for i in range(3)): pass", 2),
            ("mixed", "for row in read(['x',2]): pass", 2),
            ("bytes", "for row in read([b'x']): pass", 2),
            ("star items", "for row in read([*['abc']]): pass", 2),
            ("star args", "for row in read(*(['abc'],)): pass", 2),
            ("explicit dialect", "for row in read(['1'], 'excel'): pass", 2),
            ("keyword dialect", "for row in read(['1'], dialect='excel'): pass", 2),
            ("keyword lines", "for row in read(iterable=['1']): pass", 2),
            ("strict mode", "for row in read(['1'], strict=True): pass", 2),
            ("delimiter", "for row in read(['1'], delimiter=';'): pass", 2),
            ("single-pass iterator attribute", "print(read(['x']).line_num)", 2),
            ("unpacking target", "for a,b in read(['1,2']): pass", 2),
            ("slice", "for row in read(['a,b']): print(row[:])", 2),
            ("row ordered comparison", "for row in read(['a']): print(row<row)", 2),
            ("row modification", "for row in read(['a']): row[0]='b'", 2),
            ("row list method", "for row in read(['a']): row.append('b')", 2),
            ("row str", "for row in read(['q']): print(str(row))", 2),
            ("row print", "for row in read(['q']): print(row)", 2),
            ("row fstring", """for row in read(['q']): print(f'{row}')""", 2),
            ("standalone reader name", "fn=read", 2),
            ("builtin alias", "from csv import reader as int", 2),
            ("special alias", "import csv as __builtins__", 2),
            ("writer", "from csv import writer", 2),
            ("DictReader", "import csv\nfor row in csv.DictReader(['x']): pass", 3),
            ("surrogate input", r"for row in read(['\ud800']): pass", 2),
        ]:
            check("csv: atomic rejection " + label, rejection, csv_import + src, line=line)

        dump = "from json import dumps as d\n"
        uj_header = "import ujson as u\nfrom ujson import dumps as d, loads as l\n"
        def ujson_native():
            folder,path=case('import ujson as u\nfrom ujson import dumps as d, loads as l\nprint(d({}))\nprint(d({"к/люч":"/\\x7f🙂", "n":-170141183460469231731687303715884105728, "b":True,"N":None}))\nprint(u.dumps({"s":"Я🙂\\x7f/\\u2028\\x00\\t\\n"},ensure_ascii=False,escape_forward_slashes=False))\nprint(d({"/": "é😃\\u0080\\x7f\\\\\\"<>", "n":170141183460469231731687303715884105727},escape_forward_slashes=False))\nprint(u.loads(\'{"s":"\\\\ud83d\\\\ude00\\\\/\\\\u007f","n":-0,"b":true,"N":null}\')["s"])\nprint(l(\'{"n":170141183460469231731687303715884105727}\')["n"])\nprint(l(\'{"n":null}\')["n"],l(\'{"x":true}\')["x"])\nprint(len(l("{}")),bool(l("{}")),bool(l(\'{"k":true}\')),len(l(\'{"a":1,"b":false}\')))\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_ujson' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'{}\n{"\\u043a\\/\\u043b\\u044e\\u0447":"\\/\x7f\\ud83d\\ude42","n":-170141183460469231731687303715884105728,"b":true,"N":null}\n{"s":"\xd0\xaf\xf0\x9f\x99\x82\x7f/\xe2\x80\xa8\\u0000\\t\\n"}\n{"/":"\\u00e9\\ud83d\\ude03\\u0080\x7f\\\\\\"<>","n":170141183460469231731687303715884105727}\n\xf0\x9f\x98\x80/\x7f\n170141183460469231731687303715884105727\nNone True\n0 False True 2\n',desc(got)
        check('ujson: actual flat object compact dumps/decode/projections',ujson_native)
        for doc in (
            '', '[]', '1','null','"str"','{"a":1,"a":2}','{"a":1,"\\u0061":2}',
            '{"a":1.5}','{"a":1e9}','{"a":01}','{"a":+1}','{"a":NaN}','{"a":Infinity}',
            '{"a":[1]}','{"a":{"b":1}}','{"a":1,}','{"a":1} tail',
            '{"a":"\\ud800"}','{"a":"\\udc00"}','{"a":"\x01"}','{"a":"\\q"}',
            '{"x":170141183460469231731687303715884105728}',
            '{"x":-170141183460469231731687303715884105729}',
            '{"a":"'+'x'*4096+'"}','{'+','.join(f'"{i}":0' for i in range(65))+'}',
        ):
            check('ujson: reject outside checked object grammar '+repr(doc)[:90],rejection,uj_header+f"len(l({doc!r}))\n",line=3)
        for statement in (
            'd()', 'd({},1)', 'd([1])', 'd(1)', 'd({1:"a"})', 'd({"a":1,"a":2})',
            'd({"a":1.5})','d({"a":1+2})','d({"a":-True})','d({"a":{}})','d({"a":[]})',
            'd({"a":b"a"})','d({"a":"\\ud800"})','d({"\\udc00":0})',
            'd({"x":170141183460469231731687303715884105728})',
            'd({"x":-170141183460469231731687303715884105729})',
            'd({"a":'+repr('x'*4096)+'})',
            'd('+repr({str(i):0 for i in range(65)})+')',
            'd({}, ensure_ascii=1)','d({},escape_forward_slashes=1)',
            'd({},indent=2)','d({},sort_keys=True)','d({},encode_html_chars=True)',
            'd(**{})', 'd({**{}})','x=1\nd({"a":x})',
            'l("{}")','l("{}")["missing"]','l("{\\"a\\":1}")[0]',
            'l("{\\"a\\":1}").get("a")','l("{\\"a\\":1}",1)["a"]','len(l(b"{}"))','len(l(s="{}"))',
            'x="{}"\nlen(l(x))','u.load("MUST_NOT_EXIST")','u.dump({},"MUST_NOT_EXIST")',
            'd({"a":open("MUST_NOT_EXIST","w")})','from ujson import *','from ujson import load',
            'import ujson as print','from ujson import loads as __builtins__','d=2','u=2',
        ):
            check('ujson: atomic reject '+statement[:110],rejection,uj_header+statement+'\n',line=4 if '\n' in statement else 3,marker='MUST_NOT_EXIST')
        def ujson_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(uj_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_ujson' not in b.stdout
        check('ujson: unused imports do not embed parser',ujson_inert)
        j5_header = "import json5 as j\nfrom json5 import loads as l\n"
        def json5_native():
            folder,path=case('import json5 as j\nfrom json5 import loads as l\nprint(l("// hi\\n{a:+12, b:\'http://тест/😀\', c:true,}",)["a"])\nprint(l("{a: /* x */ -170141183460469231731687303715884105728}")["a"])\nprint(l(r"""{x:"a\\\'b\\"\\\\\\u0041",}""")["x"])\nprint(l("{ \'x\': \'quote\\"\', $foo:1, _k0: false, null: null, }")["x"])\nprint(l("{a: false,}")["a"],l("{null: null,}")["null"],len(l("{a:1, /* end */}")),bool(l("/* before */ {} // tail")))\nprint(l(\'{"x":"😃", // eof\\u2028}\')["x"])\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_json5' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'12\n-170141183460469231731687303715884105728\na\'b"\\A\nquote"\nFalse None 1 False\n\xf0\x9f\x98\x83\n',desc(got)
        check('json5: actual scalar object comments quoted/bare keys and trailing comma',json5_native)
        for doc in ('', '[]', '1', 'null', '"str"', '{a:1,a:2}', '{a:1,"\\u0061":2}', '{a:1.5}', '{a:1e9}', '{a:01}', '{a:+01}', '{a:NaN}', '{a:Infinity}', '{a:0x10}', '{a:[1]}', '{a:{b:1}}', '{,}', '{a:1,,}', '{a:1} tail', '{a:"\\ud800"}', '{a:"\\ud83d\\ude00"}', '{a:"\\udc00"}', '{a:"\x01"}', '{a:"\\q"}', '{a:"\\x20"}', '{a:"\\v"}', '{a:"\\0"}', '{a: - 1}', '{a:1/*x*/2}', '{a:1//x}', '{a:1}/*', '{é:1}', '{a\\u0062:1}', '{a\x0b:1}', '{a:170141183460469231731687303715884105728}', '{a:-170141183460469231731687303715884105729}', '{a:"'+'x'*4096+'"}', '{'+','.join(f'k{i}:0' for i in range(65))+'}'):
            check('json5: reject outside checked object grammar '+repr(doc)[:90],rejection,j5_header+f"len(l({doc!r}))\n",line=3)
        for statement in ('l()', 'l("{}",1)', 'l(s="{}")', 'l("{}",allow_duplicate_keys=False)', 'l("{}",parse_int=int)', 'len(l(b"{}"))', 'l("{}")', 'l("{}")["missing"]', 'l("{a:1}")[0]', 'l("{a:1}").get("a")', 'k="a"\nl("{a:1}")[k]', 'x="{}"\nlen(l(x))', 'j.load("MUST_NOT_EXIST")', 'j.dumps({})', 'from json5 import *', 'from json5 import load', 'import json5 as print', 'from json5 import loads as __builtins__', 'l=2', 'j=2', 'len=1\nprint(len(l("{}")))', 'bool=1\nprint(bool(l("{}")))', '__annotations__=False\nx:int=1'):
            check('json5: atomic reject '+statement[:110],rejection,j5_header+statement+'\n',line=4 if '\n' in statement and not statement.startswith(('len=','bool=')) else 3,marker='MUST_NOT_EXIST')
        def json5_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(j5_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_json5' not in b.stdout
        check('json5: unused imports do not embed parser',json5_inert)
        fj_header = "import fastjsonschema as f\nfrom fastjsonschema import compile as c\n"
        def fastjsonschema_native():
            folder,path=case('import fastjsonschema as f\nfrom fastjsonschema import compile as c\nprint(f.compile({"type":"integer"})(-170141183460469231731687303715884105728))\nprint(c({"type":"integer"})(2.0), c({"type":"number"})(-0.0), c({"type":"boolean"})(False))\nprint(c({"type":"null"})(None), c({"type":"string"})("Привет😀"))\nprint(c({"type":"object","required":["a","é"]})({"a":"x","é":True})["a"])\nprint(c({"type":"object","required":["a","é"]})({"a":"x","é":True})["é"])\nprint(c({"type":"array"})([1,"a",None,2.5])[-3], c({"type":"array"})([1,"a",None,2.5])[2])\nprint(len(c({"type":"object","required":["a"]})({"a":1})),bool(c({})([])),bool(c({"type":"number"})(0.0)),len(c({"type":"string"})("😀a")))\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_fastjsonschema' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'-170141183460469231731687303715884105728\n2.0 -0.0 False\nNone \xd0\x9f\xd1\x80\xd0\xb8\xd0\xb2\xd0\xb5\xd1\x82\xf0\x9f\x98\x80\nx\nTrue\na None\n1 False False 2\n',desc(got)
        check('fastjsonschema: actual fixed scalar/container validation and projection',fastjsonschema_native)
        def fastjsonschema_runtime_error(statement, message):
            folder,path=case(fj_header+'print("before")\n'+statement+'\nprint("after")\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==1 and got.stdout==b'before\n' and got.stderr.endswith(('runtime error: JsonSchemaValueException: '+message+'\n').encode()),desc(got)
        for statement,message in (("print(c({'type':'integer'})(True))", 'data must be integer'), ("print(c({'type':'integer'})(1.5))", 'data must be integer'), ("print(c({'type':'number'})(False))", 'data must be number'), ("print(len(c({'required':['z','a'],'type':'string'})({})))", 'data must be string'), ("print(len(c({'required':['z','a'],'type':'object'})({'z':1})))", "data must contain ['a'] properties"), ("print(bool(c({'required':['z','a']})({})))", "data must contain ['a', 'z'] properties"), ("print(c({'required': ['z', 'a', '😀', '\\x00', '\\n']})({'z':1})['z'])", "data must contain ['\\x00', '\\n', 'a', '😀'] properties")):
            check('fastjsonschema: runtime validation '+statement,fastjsonschema_runtime_error,statement,message)
        for statement in ('c({})', 'c({},1)(1)', 'c({},use_default=False)(1)', 'c({})()', 'c({})(1,2)', 'c({})(data=1)', 'c({"$ref":"https://example.test/schema"})(1)', 'c({"type":["integer","number"]})(1)', 'c({"type":"unknown"})(1)', 'c({"type":"number","type":"integer"})(1)', 'c({"properties":{}})(1)', 'c({"required":"a"})(1)', 'c({"required":["a","a"]})(1)', 'c({"required":[1]})(1)', 'c({})({})', 'c({})([])', 'x=c({})', 'c({})([[]])', 'len(c({})({1:2}))', 'len(c({})({"a":1,"a":2}))', 'len(c({})({"a":[]}))', 'c({})(1e999)', 'c({})(170141183460469231731687303715884105728)', 'c({})(-170141183460469231731687303715884105729)', 'c({})(b"a")', 'c({})(1j)', 'x=1\nc({})(x)', 's={}\nc(s)(1)', 'c({})(())', 'c({})({"a":1})["b"]', 'c({})([1])[1]', 'c({})([1])[True]', 'c({})([1])[-2]', 'c({})([1])[:]', 'k="a"\nc({})({"a":1})[k]', 'k=0\nc({})([1])[k]', 'len=1\nprint(len(c({})([])))', 'bool=1\nprint(bool(c({})({})))', '__annotations__=False\nx:int=1', 'from fastjsonschema import *', 'from fastjsonschema import compile', 'from fastjsonschema import compile as __builtins__', 'import fastjsonschema as print', 'f.compile_to_code({})', 'f.validate({},1)', 'c=2', 'f=2'):
            check('fastjsonschema: atomic reject '+statement[:110],rejection,fj_header+statement+'\n',line=4 if '\n' in statement and not statement.startswith(('len=','bool=','s={}')) else 3,marker='MUST_NOT_EXIST')
        def fastjsonschema_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(fj_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_fastjsonschema' not in b.stdout
        check('fastjsonschema: unused imports do not embed validator',fastjsonschema_inert)
        jp_header = "import jsonpointer as j\nfrom jsonpointer import resolve_pointer as r\n"
        def jsonpointer_native():
            folder,path=case('import jsonpointer as j\nfrom jsonpointer import resolve_pointer as r\nprint(r({\'a/b\': {\'~\': [False, \'Привет😀\', {\'\': -170141183460469231731687303715884105728}]}}, \'/a~1b/~0/2/\'))\nprint(j.resolve_pointer({\'~1\': True, \'/\': None}, \'/~01\'),r({\'~1\': True, \'/\': None},\'/~1\'))\nprint(r({\'%20\': \'percent\', \' \': \'space\'},\'/%20\'), r({\'%20\': \'percent\', \' \': \'space\'},\'/ \'))\nprint(r(2.0,\'\'),r(False,\'\'),r(None,\'\'),r("😀",""))\nprint(r({\'a\':[1,"x",None]},\'/a\')[-2],r({\'a\':{\'b\':True}},\'/a\')[\'b\'])\nprint(len(r({\'a\':[1,"x",None]},\'/a\')), bool(r({\'a\':{}},\'/a\')), len(r([1],\'\')),bool(r({\'x\':1},\'\')))\nprint(len(r({\'a\':\'😀B\'},\'/a\')),bool(r({\'x\':False},\'/x\')))\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_jsonpointer' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'-170141183460469231731687303715884105728\nTrue None\npercent space\n2.0 False None \xf0\x9f\x98\x80\nx True\n3 False 1 True\n2 False\n',desc(got)
        check('jsonpointer: native nested object/array escapes and projections',jsonpointer_native)
        def jsonpointer_runtime_error(statement, message):
            folder,path=case(jp_header+'print("before")\n'+statement+'\nprint("after")\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==1 and got.stdout==b'before\n' and got.stderr.endswith(('runtime error: JsonPointerException: '+message+'\n').encode()),desc(got)
        for statement,message in (("print(r({'a': {'b': [True, None, 'a\\x00😀']}},'/a/missing'))", "member 'missing' not found in {'b': [True, None, 'a\\x00😀']}"), ("print(r({},'foo~x'))", 'Found invalid escape ~x'), ("print(r({},'/~\\n'))", 'Found invalid escape ~\n'), ("print(r({},'/~'))", 'Found invalid escape ~'), ("print(r({},'foo'))", 'Location must start with /'), ("print(r([],'/01'))", "'01' is not a valid sequence index"), ("print(r([],'/-1'))", "'-1' is not a valid sequence index"), ("print(r([],'/١'))", "'١' is not a valid sequence index"), ("print(r([],'/99999999999999999999999999999999999999999999'))", "index '99999999999999999999999999999999999999999999' is out of bounds"), ("print(r([],'/1\\n'))", "'1\n' is not a valid sequence index"), ("print(r('abc','/0'))", "Cannot apply token '0' to non-container type <class 'str'>"), ("print(r(True,'/a'))", "Document '<class 'bool'>' does not support indexing, must be mapping/sequence or support __getitem__"), ("print(r(1.0,'/a'))", "Document '<class 'float'>' does not support indexing, must be mapping/sequence or support __getitem__"), ("print(r(None,'/x'))", "Document '<class 'NoneType'>' does not support indexing, must be mapping/sequence or support __getitem__"), ("print(r({'key': []},'/key/0'))", "index '0' is out of bounds")):
            check('jsonpointer: runtime error '+statement[:110],jsonpointer_runtime_error,statement,message)
        for statement in ('r({})', 'r({}, "/", None)', 'r({}, "/", default=None)', 'r(doc={},pointer="/")', 'r({},1)', 'r({},b"/")', 'r({},*["/"])', 'r({},**{})', 'r([], "/-")', 'r({"a":[]}, "/a/-/0")', 'r({},"")', 'r([],"")', 'r({"a":{}}, "/a")', 'r({"a":1}, "/missing")["a"]', 'len(r({}, "/missing"))', 'bool(r({}, "/missing"))', 'r({"a":{}}, "")["a"]', 'r([[1]], "")[0]', 'r({"a":1}, "")["b"]', 'r([1], "")[1]', 'r([1], "")[-2]', 'r([1], "")[True]', 'r([1], "")[:]', 'k="a"\nr({"a":1}, "")[k]', 'k=0\nr([1], "")[k]', 'p="/"\nr({"":1},p)', 'd={}\nr(d,"/a")', 'x=1\nr({"a":x},"/a")', 'r({"a":1,"a":2}, "/a")', 'r({1:2},"/1")', 'r({**{}}, "/a")', 'r([*[]], "/0")', 'r((1,2),"/0")', 'r(bytes(),"")', 'r(1e999,"")', 'r(170141183460469231731687303715884105728,"")', 'r(-170141183460469231731687303715884105729,"")', 'r("\\ud800","")', 'len=1\nprint(len(r([], "")))', 'bool=1\nprint(bool(r({}, "")))', '__annotations__=False\nx:int=1', 'from jsonpointer import *', 'from jsonpointer import set_pointer', 'from jsonpointer import resolve_pointer as __builtins__', 'import jsonpointer as print', 'j.set_pointer({},"/x",1)', 'j.JsonPointer("/")', 'r=2', 'j=2'):
            check('jsonpointer: atomic reject '+statement[:110],rejection,jp_header+statement+'\n',line=4 if '\n' in statement and not statement.startswith(('len=','bool=','d={}')) else 3,marker='MUST_NOT_EXIST')
        def jsonpointer_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(jp_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_jsonpointer' not in b.stdout
        check('jsonpointer: unused imports do not embed resolver',jsonpointer_inert)
        cb_header = "import cbor2 as c\nfrom cbor2 import dumps as d, loads as l\n"
        def cbor2_native():
            folder,path=case('import cbor2 as c\nfrom cbor2 import dumps as d, loads as l\ndef bump() -> int:\n    print("first")\n    return -18446744073709551616\ndef nothing() -> None:\n    print("none")\nprint(d(bump(),canonical=True))\nprint(d(nothing()))\nprint(d(None), c.dumps(None,canonical=False), l(b\'\\xf6\'))\nprint(d(True), c.dumps(True,canonical=True), l(b\'\\xf5\'))\nprint(d(False), c.dumps(False,canonical=False), l(b\'\\xf4\'))\nprint(d(-1), c.dumps(-1,canonical=True), l(b\' \'))\nprint(d(0), c.dumps(0,canonical=False), l(b\'\\x00\'))\nprint(d(23), c.dumps(23,canonical=True), l(b\'\\x17\'))\nprint(d(24), c.dumps(24,canonical=False), l(b\'\\x18\\x18\'))\nprint(d(255), c.dumps(255,canonical=True), l(b\'\\x18\\xff\'))\nprint(d(256), c.dumps(256,canonical=False), l(b\'\\x19\\x01\\x00\'))\nprint(d(65535), c.dumps(65535,canonical=True), l(b\'\\x19\\xff\\xff\'))\nprint(d(65536), c.dumps(65536,canonical=False), l(b\'\\x1a\\x00\\x01\\x00\\x00\'))\nprint(d(4294967295), c.dumps(4294967295,canonical=True), l(b\'\\x1a\\xff\\xff\\xff\\xff\'))\nprint(d(4294967296), c.dumps(4294967296,canonical=False), l(b\'\\x1b\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\'))\nprint(d(18446744073709551615), c.dumps(18446744073709551615,canonical=True), l(b\'\\x1b\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\'))\nprint(d(-18446744073709551616), c.dumps(-18446744073709551616,canonical=False), l(b\';\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\'))\nprint(d(-24), c.dumps(-24,canonical=True), l(b\'7\'))\nprint(d(-25), c.dumps(-25,canonical=False), l(b\'8\\x18\'))\nprint(d(-256), c.dumps(-256,canonical=True), l(b\'8\\xff\'))\nprint(d(-257), c.dumps(-257,canonical=False), l(b\'9\\x01\\x00\'))\nprint(d(-65536), c.dumps(-65536,canonical=True), l(b\'9\\xff\\xff\'))\nprint(d(-65537), c.dumps(-65537,canonical=False), l(b\':\\x00\\x01\\x00\\x00\'))\nprint(d(-4294967296), c.dumps(-4294967296,canonical=True), l(b\':\\xff\\xff\\xff\\xff\'))\nprint(d(-4294967297), c.dumps(-4294967297,canonical=False), l(b\';\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\'))\nprint(d(\'\'), c.dumps(\'\',canonical=True), l(b\'`\'))\nprint(d(\'é🙂\\x00\'), c.dumps(\'é🙂\\x00\',canonical=False), l(b\'g\\xc3\\xa9\\xf0\\x9f\\x99\\x82\\x00\'))\nprint(d(b\'\'), c.dumps(b\'\',canonical=True), l(b\'@\'))\nprint(d(b\'\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0\\xa1\\xa2\\xa3\\xa4\\xa5\\xa6\\xa7\\xa8\\xa9\\xaa\\xab\\xac\\xad\\xae\\xaf\\xb0\\xb1\\xb2\\xb3\\xb4\\xb5\\xb6\\xb7\\xb8\\xb9\\xba\\xbb\\xbc\\xbd\\xbe\\xbf\\xc0\\xc1\\xc2\\xc3\\xc4\\xc5\\xc6\\xc7\\xc8\\xc9\\xca\\xcb\\xcc\\xcd\\xce\\xcf\\xd0\\xd1\\xd2\\xd3\\xd4\\xd5\\xd6\\xd7\\xd8\\xd9\\xda\\xdb\\xdc\\xdd\\xde\\xdf\\xe0\\xe1\\xe2\\xe3\\xe4\\xe5\\xe6\\xe7\\xe8\\xe9\\xea\\xeb\\xec\\xed\\xee\\xef\\xf0\\xf1\\xf2\\xf3\\xf4\\xf5\\xf6\\xf7\\xf8\\xf9\\xfa\\xfb\\xfc\\xfd\\xfe\\xff\'), c.dumps(b\'\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0\\xa1\\xa2\\xa3\\xa4\\xa5\\xa6\\xa7\\xa8\\xa9\\xaa\\xab\\xac\\xad\\xae\\xaf\\xb0\\xb1\\xb2\\xb3\\xb4\\xb5\\xb6\\xb7\\xb8\\xb9\\xba\\xbb\\xbc\\xbd\\xbe\\xbf\\xc0\\xc1\\xc2\\xc3\\xc4\\xc5\\xc6\\xc7\\xc8\\xc9\\xca\\xcb\\xcc\\xcd\\xce\\xcf\\xd0\\xd1\\xd2\\xd3\\xd4\\xd5\\xd6\\xd7\\xd8\\xd9\\xda\\xdb\\xdc\\xdd\\xde\\xdf\\xe0\\xe1\\xe2\\xe3\\xe4\\xe5\\xe6\\xe7\\xe8\\xe9\\xea\\xeb\\xec\\xed\\xee\\xef\\xf0\\xf1\\xf2\\xf3\\xf4\\xf5\\xf6\\xf7\\xf8\\xf9\\xfa\\xfb\\xfc\\xfd\\xfe\\xff\',canonical=False), l(b\'Y\\x01\\x00\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0\\xa1\\xa2\\xa3\\xa4\\xa5\\xa6\\xa7\\xa8\\xa9\\xaa\\xab\\xac\\xad\\xae\\xaf\\xb0\\xb1\\xb2\\xb3\\xb4\\xb5\\xb6\\xb7\\xb8\\xb9\\xba\\xbb\\xbc\\xbd\\xbe\\xbf\\xc0\\xc1\\xc2\\xc3\\xc4\\xc5\\xc6\\xc7\\xc8\\xc9\\xca\\xcb\\xcc\\xcd\\xce\\xcf\\xd0\\xd1\\xd2\\xd3\\xd4\\xd5\\xd6\\xd7\\xd8\\xd9\\xda\\xdb\\xdc\\xdd\\xde\\xdf\\xe0\\xe1\\xe2\\xe3\\xe4\\xe5\\xe6\\xe7\\xe8\\xe9\\xea\\xeb\\xec\\xed\\xee\\xef\\xf0\\xf1\\xf2\\xf3\\xf4\\xf5\\xf6\\xf7\\xf8\\xf9\\xfa\\xfb\\xfc\\xfd\\xfe\\xff\'))\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_cbor2' in rust.read_bytes() and b'mod py_bytes' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'first\nb\';\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\'\nnone\nb\'\\xf6\'\nb\'\\xf6\' b\'\\xf6\' None\nb\'\\xf5\' b\'\\xf5\' True\nb\'\\xf4\' b\'\\xf4\' False\nb\' \' b\' \' -1\nb\'\\x00\' b\'\\x00\' 0\nb\'\\x17\' b\'\\x17\' 23\nb\'\\x18\\x18\' b\'\\x18\\x18\' 24\nb\'\\x18\\xff\' b\'\\x18\\xff\' 255\nb\'\\x19\\x01\\x00\' b\'\\x19\\x01\\x00\' 256\nb\'\\x19\\xff\\xff\' b\'\\x19\\xff\\xff\' 65535\nb\'\\x1a\\x00\\x01\\x00\\x00\' b\'\\x1a\\x00\\x01\\x00\\x00\' 65536\nb\'\\x1a\\xff\\xff\\xff\\xff\' b\'\\x1a\\xff\\xff\\xff\\xff\' 4294967295\nb\'\\x1b\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\' b\'\\x1b\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\' 4294967296\nb\'\\x1b\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\' b\'\\x1b\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\' 18446744073709551615\nb\';\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\' b\';\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\' -18446744073709551616\nb\'7\' b\'7\' -24\nb\'8\\x18\' b\'8\\x18\' -25\nb\'8\\xff\' b\'8\\xff\' -256\nb\'9\\x01\\x00\' b\'9\\x01\\x00\' -257\nb\'9\\xff\\xff\' b\'9\\xff\\xff\' -65536\nb\':\\x00\\x01\\x00\\x00\' b\':\\x00\\x01\\x00\\x00\' -65537\nb\':\\xff\\xff\\xff\\xff\' b\':\\xff\\xff\\xff\\xff\' -4294967296\nb\';\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\' b\';\\x00\\x00\\x00\\x01\\x00\\x00\\x00\\x00\' -4294967297\nb\'`\' b\'`\' \nb\'g\\xc3\\xa9\\xf0\\x9f\\x99\\x82\\x00\' b\'g\\xc3\\xa9\\xf0\\x9f\\x99\\x82\\x00\' \xc3\xa9\xf0\x9f\x99\x82\x00\nb\'@\' b\'@\' b\'\'\nb\'Y\\x01\\x00\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0\\xa1\\xa2\\xa3\\xa4\\xa5\\xa6\\xa7\\xa8\\xa9\\xaa\\xab\\xac\\xad\\xae\\xaf\\xb0\\xb1\\xb2\\xb3\\xb4\\xb5\\xb6\\xb7\\xb8\\xb9\\xba\\xbb\\xbc\\xbd\\xbe\\xbf\\xc0\\xc1\\xc2\\xc3\\xc4\\xc5\\xc6\\xc7\\xc8\\xc9\\xca\\xcb\\xcc\\xcd\\xce\\xcf\\xd0\\xd1\\xd2\\xd3\\xd4\\xd5\\xd6\\xd7\\xd8\\xd9\\xda\\xdb\\xdc\\xdd\\xde\\xdf\\xe0\\xe1\\xe2\\xe3\\xe4\\xe5\\xe6\\xe7\\xe8\\xe9\\xea\\xeb\\xec\\xed\\xee\\xef\\xf0\\xf1\\xf2\\xf3\\xf4\\xf5\\xf6\\xf7\\xf8\\xf9\\xfa\\xfb\\xfc\\xfd\\xfe\\xff\' b\'Y\\x01\\x00\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0\\xa1\\xa2\\xa3\\xa4\\xa5\\xa6\\xa7\\xa8\\xa9\\xaa\\xab\\xac\\xad\\xae\\xaf\\xb0\\xb1\\xb2\\xb3\\xb4\\xb5\\xb6\\xb7\\xb8\\xb9\\xba\\xbb\\xbc\\xbd\\xbe\\xbf\\xc0\\xc1\\xc2\\xc3\\xc4\\xc5\\xc6\\xc7\\xc8\\xc9\\xca\\xcb\\xcc\\xcd\\xce\\xcf\\xd0\\xd1\\xd2\\xd3\\xd4\\xd5\\xd6\\xd7\\xd8\\xd9\\xda\\xdb\\xdc\\xdd\\xde\\xdf\\xe0\\xe1\\xe2\\xe3\\xe4\\xe5\\xe6\\xe7\\xe8\\xe9\\xea\\xeb\\xec\\xed\\xee\\xef\\xf0\\xf1\\xf2\\xf3\\xf4\\xf5\\xf6\\xf7\\xf8\\xf9\\xfa\\xfb\\xfc\\xfd\\xfe\\xff\' b\'\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0\\xa1\\xa2\\xa3\\xa4\\xa5\\xa6\\xa7\\xa8\\xa9\\xaa\\xab\\xac\\xad\\xae\\xaf\\xb0\\xb1\\xb2\\xb3\\xb4\\xb5\\xb6\\xb7\\xb8\\xb9\\xba\\xbb\\xbc\\xbd\\xbe\\xbf\\xc0\\xc1\\xc2\\xc3\\xc4\\xc5\\xc6\\xc7\\xc8\\xc9\\xca\\xcb\\xcc\\xcd\\xce\\xcf\\xd0\\xd1\\xd2\\xd3\\xd4\\xd5\\xd6\\xd7\\xd8\\xd9\\xda\\xdb\\xdc\\xdd\\xde\\xdf\\xe0\\xe1\\xe2\\xe3\\xe4\\xe5\\xe6\\xe7\\xe8\\xe9\\xea\\xeb\\xec\\xed\\xee\\xef\\xf0\\xf1\\xf2\\xf3\\xf4\\xf5\\xf6\\xf7\\xf8\\xf9\\xfa\\xfb\\xfc\\xfd\\xfe\\xff\'\n',desc(got)
        check('cbor2: primitive definite encoding, canonical and native decode',cbor2_native)
        for raw in (
            b'', b'\x18', b'\x19\x01', b'\x1a\x00\x01', b'\x1b\x01',
            b'\x18\x17', b'\x19\x00\xff', b'\x1a\x00\x00\xff\xff',
            b'\x1b\x00\x00\x00\x00\xff\xff\xff\xff', b'\x38\x01',
            b'\x00\x01', b'\xf4\x00', b'\xf6\xf6', b'\xf7',
            b'\xf8\x14', b'\xf9\x3c\x00', b'\xfa\x00\x00\x00\x00', b'\xfb'+b'\x00'*8,
            b'\x1c',b'\x1d',b'\x1e',b'\x1f',b'\x5f\xff',b'\x7f\xff',b'\x9f\xff',
            b'\x80', b'\xa0', b'\xc0\x00', b'\xc2\x41\x01', b'\xc3\x41\x01',
            b'\x42\x00', b'\x41\x00\x01', b'\x58\x01\x00',
            b'\x61\xff', b'\x62\xc0\x80',b'\x63\xed\xa0\x80', b'\x64\xf4\x90\x80\x80',
            b'\x59\x10\x01'+b'a'*4097, b'\x79\x10\x01'+b'a'*4097, b'x'*4106,
        ):
            check('cbor2: reject outside shortest literal scalar '+repr(raw)[:90],rejection,cb_header+f"l({raw!r})\n",line=3)
        for statement in (
            'd()', 'd(1,True)', 'd(1,canonical=1)', 'd(1,tag_hook=None)',
            'd(1,canonical=True,canonical=False)', 'd(*[1])',
            'd(1.0)','d([1])','d({"a":1})','d(1j)',
            'd(18446744073709551616)','d(-18446744073709551617)','d(+18446744073709551616)',
            'd("\\ud800")', 'd('+repr('a'*4097)+')', 'd('+repr(b'a'*4097)+')',
            'l()', 'l("abc")', 'l(1)', 'l(b"\\x01",1)','l(b"\\x01",tag_hook=None)',
            'l(*[b"\\x01"])','x=b"\\x01"\nl(x)', 'l(d(1))',
            'c.dump(1,"MUST_NOT_EXIST")','c.load("MUST_NOT_EXIST")',
            'd(open("MUST_NOT_EXIST","w"))','from cbor2 import *','from cbor2 import CBORTag',
            'import cbor2 as print','from cbor2 import loads as __builtins__','d=2','c=2',
        ):
            check('cbor2: atomic reject '+statement[:110],rejection,cb_header+statement+'\n',line=4 if '\n' in statement else 3,marker='MUST_NOT_EXIST')
        check('cbor2: dynamic positive bignum is outside primitive domain',runtime_reject,
              cb_header+'x=18446744073709551616\nprint(d(x))\n',4,b'cbor2 integer outside supported primitive domain')
        check('cbor2: dynamic negative bignum is outside primitive domain',runtime_reject,
              cb_header+'x=-18446744073709551617\nprint(d(x))\n',4,b'cbor2 integer outside supported primitive domain')
        check('cbor2: dynamic UTF-8 payload cap',runtime_reject,
              cb_header+'x='+repr('a'*4097)+'\nprint(d(x))\n',4,b'cbor2 scalar payload exceeds 4096 bytes')
        check('cbor2: dynamic bytes payload cap',runtime_reject,
              cb_header+'x='+repr(b'a'*4097)+'\nprint(d(x))\n',4,b'cbor2 scalar payload exceeds 4096 bytes')
        def cbor2_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(cb_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_cbor2' not in b.stdout
        check('cbor2: unused imports do not embed codec',cbor2_inert)
        jp_header = "import jsonpickle as jp\nfrom jsonpickle import encode as e\n"
        def jsonpickle_native():
            folder,path=case(jp_header+"""import heapq as h
def once(n: int) -> int:
    print("once")
    return n
print(e([],unpicklable=False))
print(e([once(-170141183460469231731687303715884105728),170141183460469231731687303715884105727],unpicklable=False))
a=[1,4,8]
b=a
x=e(a,unpicklable=False)
h.heappush(b,-9)
print(x, jp.encode(a,unpicklable=False),e(b,unpicklable=False))
print(e([h.heappop(a),h.heappop(a)],unpicklable=False),e(b,unpicklable=False))
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_jsonpickle' in rust.read_bytes() and b'mod py_json' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected=b'[]\nonce\n[-170141183460469231731687303715884105728, 170141183460469231731687303715884105727]\n[1, 4, 8] [-9, 1, 8, 4] [-9, 1, 8, 4]\n[-9, 1] [4, 8]\n'
            assert got.returncode==0 and not got.stderr and got.stdout==expected,desc(got)
        check('jsonpickle: native list encoding preserves effects and aliases',jsonpickle_native)
        for statement in (
            'e()', 'e([])', 'e([],False)', 'e([],unpicklable=True)',
            'e([],unpicklable=0)', 'e([],unpicklable=not True)',
            'e([],unpicklable=False,unpicklable=False)',
            'e([],unpicklable=False,make_refs=False)', 'e([],unpicklable=False,keys=False)',
            'e([],unpicklable=False,indent=2)', 'e([],unpicklable=False,backend=None)',
            'e([],**{"unpicklable":False})','e(obj=[],unpicklable=False)','e(*[[]],unpicklable=False)',
            'e(1,unpicklable=False)','e(True,unpicklable=False)','e(None,unpicklable=False)',
            'e("x",unpicklable=False)','e(b"x",unpicklable=False)','e({"x":1},unpicklable=False)',
            'e((1,),unpicklable=False)','e([True],unpicklable=False)','e([1.5],unpicklable=False)',
            'e([[1]],unpicklable=False)','e([1,"x"],unpicklable=False)',
            'e([170141183460469231731687303715884105728],unpicklable=False)',
            'e('+repr([0]*4097)+',unpicklable=False)',
            'jp.decode("[]")','jp.set_preferred_backend("json")','jp.dumps([],unpicklable=False)',
            'e(open("MUST_NOT_EXIST","w"),unpicklable=False)',
            'import jsonpickle as print','from jsonpickle import decode','from jsonpickle import *',
            'from jsonpickle import encode as __annotations__',
            'e=2','jp=2',
            'flag=False\ne([],unpicklable=flag)',
        ):
            check('jsonpickle: reject '+statement[:110],rejection,jp_header+statement+'\n',line=4 if '\n' in statement else 3,marker='MUST_NOT_EXIST')
        check('jsonpickle: native dynamic length cap', runtime_reject,
              jp_header+'a='+repr([0]*4097)+'\nprint(e(a,unpicklable=False))\n',4,b'jsonpickle list exceeds 4096 elements')
        def jsonpickle_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(jp_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_jsonpickle' not in b.stdout
        check('jsonpickle: unused imports do not embed codec',jsonpickle_inert)
        js_schema_header='import jsonschema as js\nfrom jsonschema import Draft202012Validator as V\n'
        def jsonschema_native():
            folder,path=case("import jsonschema as js\nfrom jsonschema import Draft202012Validator as V\nprint(V({}).is_valid(None))\nprint(V({}).is_valid(True))\nprint(V({}).is_valid(False))\nprint(V({}).is_valid(-170141183460469231731687303715884105728))\nprint(V({}).is_valid(170141183460469231731687303715884105727))\nprint(V({}).is_valid(0))\nprint(V({}).is_valid(-0.0))\nprint(V({}).is_valid(1.0))\nprint(V({}).is_valid(1.25))\nprint(V({}).is_valid(5e-324))\nprint(V({}).is_valid(1.7976931348623157e+308))\nprint(V({}).is_valid(''))\nprint(V({}).is_valid('a\\x00é🦀'))\nprint(V({}).is_valid([]))\nprint(V({}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({}).is_valid({}))\nprint(V({}).is_valid({'a': True, '🦀': 1}))\nprint(V({}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'required': ['a']}).is_valid(None))\nprint(V({'required': ['a']}).is_valid(True))\nprint(V({'required': ['a']}).is_valid(False))\nprint(V({'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'required': ['a']}).is_valid(0))\nprint(V({'required': ['a']}).is_valid(-0.0))\nprint(V({'required': ['a']}).is_valid(1.0))\nprint(V({'required': ['a']}).is_valid(1.25))\nprint(V({'required': ['a']}).is_valid(5e-324))\nprint(V({'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'required': ['a']}).is_valid(''))\nprint(V({'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'required': ['a']}).is_valid([]))\nprint(V({'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'required': ['a']}).is_valid({}))\nprint(V({'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'required': ['🦀']}).is_valid(None))\nprint(V({'required': ['🦀']}).is_valid(True))\nprint(V({'required': ['🦀']}).is_valid(False))\nprint(V({'required': ['🦀']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'required': ['🦀']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'required': ['🦀']}).is_valid(0))\nprint(V({'required': ['🦀']}).is_valid(-0.0))\nprint(V({'required': ['🦀']}).is_valid(1.0))\nprint(V({'required': ['🦀']}).is_valid(1.25))\nprint(V({'required': ['🦀']}).is_valid(5e-324))\nprint(V({'required': ['🦀']}).is_valid(1.7976931348623157e+308))\nprint(V({'required': ['🦀']}).is_valid(''))\nprint(V({'required': ['🦀']}).is_valid('a\\x00é🦀'))\nprint(V({'required': ['🦀']}).is_valid([]))\nprint(V({'required': ['🦀']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'required': ['🦀']}).is_valid({}))\nprint(V({'required': ['🦀']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'required': ['🦀']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'required': ['🦀']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'required': []}).is_valid(None))\nprint(V({'required': []}).is_valid(True))\nprint(V({'required': []}).is_valid(False))\nprint(V({'required': []}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'required': []}).is_valid(170141183460469231731687303715884105727))\nprint(V({'required': []}).is_valid(0))\nprint(V({'required': []}).is_valid(-0.0))\nprint(V({'required': []}).is_valid(1.0))\nprint(V({'required': []}).is_valid(1.25))\nprint(V({'required': []}).is_valid(5e-324))\nprint(V({'required': []}).is_valid(1.7976931348623157e+308))\nprint(V({'required': []}).is_valid(''))\nprint(V({'required': []}).is_valid('a\\x00é🦀'))\nprint(V({'required': []}).is_valid([]))\nprint(V({'required': []}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'required': []}).is_valid({}))\nprint(V({'required': []}).is_valid({'a': True, '🦀': 1}))\nprint(V({'required': []}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'required': []}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(None))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(True))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(False))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(0))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(-0.0))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(1.0))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(1.25))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(5e-324))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(1.7976931348623157e+308))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid(''))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid('a\\x00é🦀'))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid([]))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid({}))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'required': ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '20', '21', '22', '23', '24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '34', '35', '36', '37', '38', '39', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49', '50', '51', '52', '53', '54', '55', '56', '57', '58', '59', '60', '61', '62', '63']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'null', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'null', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'null', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'null', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'null', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'null', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'null', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'null', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'boolean', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'integer', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'number', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'number', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'number', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'number', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'number', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'number', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'number', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'number', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'string', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'string', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'string', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'string', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'string', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'string', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'string', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'string', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'array', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'array', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'array', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'array', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'array', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'array', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'array', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'array', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(None))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(True))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(False))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(-170141183460469231731687303715884105728))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(170141183460469231731687303715884105727))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(0))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(-0.0))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(1.0))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(1.25))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(5e-324))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(1.7976931348623157e+308))\nprint(V({'type': 'object', 'required': ['a']}).is_valid(''))\nprint(V({'type': 'object', 'required': ['a']}).is_valid('a\\x00é🦀'))\nprint(V({'type': 'object', 'required': ['a']}).is_valid([]))\nprint(V({'type': 'object', 'required': ['a']}).is_valid([False, None, 1, 1.5, 'a']))\nprint(V({'type': 'object', 'required': ['a']}).is_valid({}))\nprint(V({'type': 'object', 'required': ['a']}).is_valid({'a': True, '🦀': 1}))\nprint(V({'type': 'object', 'required': ['a']}).is_valid({'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'}))\nprint(V({'type': 'object', 'required': ['a']}).is_valid({'0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10, '11': 11, '12': 12, '13': 13, '14': 14, '15': 15, '16': 16, '17': 17, '18': 18, '19': 19, '20': 20, '21': 21, '22': 22, '23': 23, '24': 24, '25': 25, '26': 26, '27': 27, '28': 28, '29': 29, '30': 30, '31': 31, '32': 32, '33': 33, '34': 34, '35': 35, '36': 36, '37': 37, '38': 38, '39': 39, '40': 40, '41': 41, '42': 42, '43': 43, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '59': 59, '60': 60, '61': 61, '62': 62, '63': 63}))\n")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_jsonschema' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'True\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nFalse\nTrue\nFalse\nFalse\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nFalse\nTrue\nFalse\nFalse\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nFalse\nFalse\nFalse\nTrue\nTrue\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nTrue\nTrue\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nTrue\nTrue\nTrue\nTrue\nTrue\nFalse\nFalse\nTrue\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nTrue\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nTrue\nTrue\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nTrue\nTrue\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nFalse\nTrue\nFalse\nFalse\n',desc(got)
        check('jsonschema: native Draft202012Validator type and required',jsonschema_native)
        for statement in ['V({})', 'V({}).is_valid()', 'V({}).is_valid(1,2)', 'V({}).is_valid(instance=1)', 'V(schema={}).is_valid(1)', 'V({},registry=None).is_valid(1)', 'V({"$ref":"https://example.invalid/a"}).is_valid(1)', 'V({"$dynamicRef":"https://example.invalid/a"}).is_valid(1)', 'V({"$schema":"https://example.invalid/a"}).is_valid(1)', 'V({"properties":{"a":{}}}).is_valid({})', 'V({"additionalProperties":False}).is_valid({})', 'V({"type":["integer","number"]}).is_valid(1)', 'V({"type":"invalid"}).is_valid(1)', 'V({"type":None}).is_valid(1)', 'V({"type":"integer","type":"number"}).is_valid(1)', 'V({"required":"a"}).is_valid({})', 'V({"required":["a","a"]}).is_valid({})', 'V({"required":["\\ud800"]}).is_valid({})', 'V({"required":[1]}).is_valid({})', 'V({"required":[\'a0\', \'a1\', \'a2\', \'a3\', \'a4\', \'a5\', \'a6\', \'a7\', \'a8\', \'a9\', \'a10\', \'a11\', \'a12\', \'a13\', \'a14\', \'a15\', \'a16\', \'a17\', \'a18\', \'a19\', \'a20\', \'a21\', \'a22\', \'a23\', \'a24\', \'a25\', \'a26\', \'a27\', \'a28\', \'a29\', \'a30\', \'a31\', \'a32\', \'a33\', \'a34\', \'a35\', \'a36\', \'a37\', \'a38\', \'a39\', \'a40\', \'a41\', \'a42\', \'a43\', \'a44\', \'a45\', \'a46\', \'a47\', \'a48\', \'a49\', \'a50\', \'a51\', \'a52\', \'a53\', \'a54\', \'a55\', \'a56\', \'a57\', \'a58\', \'a59\', \'a60\', \'a61\', \'a62\', \'a63\', \'a64\']}).is_valid({})', 'V({"required":[\'ééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé\']}).is_valid({})', 'V({"required":[\'000xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'001xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'002xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'003xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'004xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'005xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'006xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'007xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'008xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'009xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'010xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'011xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'012xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'013xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'014xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'015xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\', \'016xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\']}).is_valid({})', 'V({**{}}).is_valid(1)', 'V(True).is_valid(1)', 'V([]).is_valid(1)', 'V({}).is_valid(1+2)', 'V({}).is_valid(1j)', 'V({}).is_valid(b"abc")', 'V({}).is_valid((1,2))', 'V({}).is_valid({1,2})', 'V({}).is_valid([[1]])', 'V({}).is_valid({"x":{}})', 'V({}).is_valid({1:2})', 'V({}).is_valid({"a":1,"a":2})', 'V({}).is_valid({**{}})', 'V({}).is_valid([*[1]])', 'V({}).is_valid([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64])', "V({}).is_valid({'0': 0, '1': 0, '2': 0, '3': 0, '4': 0, '5': 0, '6': 0, '7': 0, '8': 0, '9': 0, '10': 0, '11': 0, '12': 0, '13': 0, '14': 0, '15': 0, '16': 0, '17': 0, '18': 0, '19': 0, '20': 0, '21': 0, '22': 0, '23': 0, '24': 0, '25': 0, '26': 0, '27': 0, '28': 0, '29': 0, '30': 0, '31': 0, '32': 0, '33': 0, '34': 0, '35': 0, '36': 0, '37': 0, '38': 0, '39': 0, '40': 0, '41': 0, '42': 0, '43': 0, '44': 0, '45': 0, '46': 0, '47': 0, '48': 0, '49': 0, '50': 0, '51': 0, '52': 0, '53': 0, '54': 0, '55': 0, '56': 0, '57': 0, '58': 0, '59': 0, '60': 0, '61': 0, '62': 0, '63': 0, '64': 0})", 'V({}).is_valid(-170141183460469231731687303715884105729)', 'V({}).is_valid(170141183460469231731687303715884105728)', 'V({}).is_valid(1e309)', 'V({}).is_valid(-1e309)', 'V({}).is_valid("\\ud800")', 'V({}).is_valid({"\\udfff":0})', "V({}).is_valid('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa')", "V({}).is_valid({'ééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé': 0})", "V({}).is_valid(['ééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé', 'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé'])", "V({}).is_valid({'a': 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'})", 'V({}).validate(1)', 'js.validate(1,{})', 'V({}).is_valid(open("MUST_NOT_EXIST","w"))', 'from jsonschema import *', 'from jsonschema import Draft7Validator', 'import jsonschema as print', 'from jsonschema import Draft202012Validator as __builtins__', 'V=2', 'js=2']:
            check('jsonschema: atomic reject '+statement[:110],rejection,js_schema_header+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('jsonschema: reject dynamic schema',rejection,js_schema_header+'s={}\nV(s).is_valid(1)\n',line=3)
        check('jsonschema: reject dynamic instance',rejection,js_schema_header+'x=1\nV({}).is_valid(x)\n',line=4)
        def jsonschema_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for decl in ('import jsonschema\n','import jsonschema as J\n','from jsonschema import Draft202012Validator\n','from jsonschema import Draft202012Validator as V\n'):
                path.write_text(decl+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_jsonschema' not in b.stdout
        check('jsonschema: unused imports do not embed validator',jsonschema_inert)
        ref_header = "import referencing as r\nfrom referencing import Registry as G, Resource as R\n"
        ref_chain = 'G().with_resource("urn:x",R.opaque({"a":1}))'
        ref_expr=ref_chain+'.contents("urn:x")'
        def referencing_native():
            folder,path=case(ref_header+"""
print(G().with_resource("urn:x",R.from_contents({"$schema":"https://json-schema.org/draft/2020-12/schema##","n":-170141183460469231731687303715884105728})).contents("urn:x#")["n"])
print(G().with_resource("urn:x#",R.opaque({"x":True})).with_resource("urn:x##",R.opaque({"x":None})).contents("urn:x")["x"])
print(r.Registry().with_resource("urn:z",r.Resource.opaque({"ключ":"Привет🦀"})).with_resource("urn:y",R.opaque({"k":3})).contents("urn:z#")["ключ"])
print(len(G().with_resource("urn:x",R.opaque({})).contents("urn:x")))
print(bool(G().with_resource("urn:x",R.opaque({"x":False})).contents("urn:x")))
print(G().with_resource("urn:x",R.opaque({"a":True})).contents("urn:x")["a"])
print(G().with_resource("urn:x",R.opaque({"n":170141183460469231731687303715884105727})).contents("urn:x")["n"])
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_referencing' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected='-170141183460469231731687303715884105728\nNone\nПривет🦀\n0\nTrue\nTrue\n170141183460469231731687303715884105727\n'.encode()
            assert got.returncode==0 and not got.stderr and got.stdout==expected,desc(got)
        check('referencing: literal local registry, dialect, latest wins and projections',referencing_native)
        for statement in (
            'G()', 'G(retrieve=None)', 'R.opaque({})', 'R.from_contents({})', ref_chain,
            ref_expr, ref_expr+'["missing"]', ref_expr+'[1]', ref_expr+'[True]',
            'G().contents("urn:x")["a"]',ref_chain+'.contents("urn:y")["a"]',
            ref_chain+'.contents()','G().with_resource("urn:x",R.opaque({"n":1})).contents(uri)["n"]',
            'G().with_resource("http://x",R.opaque({"a":1})).contents("http://x")["a"]',
            'G().with_resource("urn:x#frag",R.opaque({"a":1})).contents("urn:x#frag")["a"]',
            'G().with_resource("urn:Я",R.opaque({"a":1})).contents("urn:Я")["a"]',
            'G().with_resource('+repr('urn:'+'a'*253)+',R.opaque({"a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":1,"a":2})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({1:2})).contents("urn:x")[1]',
            'G().with_resource("urn:x",R.opaque({"a":1.5})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":[1]})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":{"b":1}})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":171000000000000000000000000000000000000})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":b"x"})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.from_contents({})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.from_contents({"$schema":"http://json-schema.org/draft-07/schema#","a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.from_contents({"$schema":True,"a":1})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({**{"a":1}})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":open("MUST_NOT_EXIST","w")})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque({"a":"\\ud800"})).contents("urn:x")["a"]',
            'G().with_resource("urn:x",R.opaque('+repr({'a':'x'*4096})+')).contents("urn:x")["a"]',
            'len(G().with_resource("urn:x",R.opaque('+repr({'k'*257:1})+')).contents("urn:x"))',
            'len(G().with_resource("urn:x",R.opaque('+repr({str(n):n for n in range(65)})+')).contents("urn:x"))',
            'len(G()'+'.with_resource("urn:x",R.opaque({}))'*17+'.contents("urn:x"))',
            'G().with_resource("urn:x",R.opaque({}),3).contents("urn:x")',
            ref_chain+'.crawl()',
            ref_chain+'.get_or_retrieve("urn:x")',
            ref_chain+'.contents("urn:x",extra=True)["a"]',
            'G(retrieve=None).with_resource("urn:x",R.opaque({"a":1})).contents("urn:x")["a"]',
            'from referencing import *','from referencing import Specification',
            'import referencing as print','from referencing import Registry as __annotations__',
            'G=2','R=2',
            'len=1\nprint(len('+ref_expr+'))',
            'bool=1\nprint(bool('+ref_expr+'))',
        ):
            check('referencing: reject '+statement[:110],rejection,ref_header+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        def referencing_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(ref_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_referencing' not in b.stdout
        check('referencing: unused imports do not embed registry',referencing_inert)
        rpds_prefix="from rpds import HashTrieMap as M\n"
        def rpds_native_smoke():
            folder,path=case(rpds_prefix+"""
import rpds as I
def key(s: str)->str:
    print("key",s)
    return s
def val(n: int)->int:
    print("val",n)
    return n
a=M({key("x"):val(1),key("y"):val(2),key("x"):val(3)})
alias=a
b=a.insert(key("x"),val(4))
c=b.insert("z",5).insert("空",6)
a=I.HashTrieMap()
print(alias["x"],b["x"],c["z"],c["空"],len(alias),len(c),len(a),bool(c),bool(a))
print(M({"x":1}).insert("x",9)["x"])
""")
            rust=folder/"test.rs"; binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr,desc(actual)
            expected=b"key x\nval 1\nkey y\nval 2\nkey x\nval 3\nkey x\nval 4\n3 4 5 6 2 4 0 True False\n9\n"
            assert actual.stdout==expected,desc(actual)
        check("rpds: persistent insert/alias, duplicate keys and evaluation order",rpds_native_smoke)
        def rpds_capacity_smoke():
            mapping="{"+",".join(repr("k"+str(i))+":"+str(i) for i in range(4096))+"}"
            folder,path=case(rpds_prefix+"m=M("+mapping+")\nn=m.insert('k4095', -5)\nprint(len(m),len(n),m['k4095'],n['k4095'])\n")
            rust=folder/"test.rs";binary=folder/("test.exe" if os.name=="nt" else "test")
            translated=run([sys.executable,converter,path,"-o",rust],folder)
            assert translated.returncode==0,desc(translated)
            built=run([rustc,"--edition=2021",rust,"-o",binary],folder)
            assert built.returncode==0,desc(built)
            path.unlink()
            actual=run([binary],folder,run_env=native_env)
            elapsed["native"]+=1
            assert actual.returncode==0 and not actual.stderr and actual.stdout==b"4096 4096 4095 -5\n",desc(actual)
        check("rpds: full 4096 capacity replacement",rpds_capacity_smoke)
        for statement in ('M(True)', 'M(1)', 'M({"a":"b"})', 'M({1:2})', 'M({"a":True})',
                          'M(a=1)', 'M([("a",1)])', 'M({}, {})', 'M(**{"a":1})', 'M({**{}})',
                          'm=M();m["a"]=1', 'm=M();del m["a"]', 'm=M();m.delete("a")', 'm=M();m.remove("a")', 'm=M();m.get("a",0)', 'm=M();m.items()', 'm=M();m.update({"x":1})', 'm=M();m.insert("a",1,2)', 'm=M();m.insert("a",True)',
                          'm=M();print(m==m)', 'm=M();print(m is m)', 'm=M();print("a" in m)',
                          'm=M();print(m)', 'm=M();print(m[0])', 'from rpds import HashTrieSet',
                          'from rpds import *', 'from rpds import HashTrieMap as print',
                          'm=M();m.insert(key="a",value=1)', 'm=M();m.insert("a")'):
            check("rpds: atomic reject "+statement,rejection,rpds_prefix+statement+"\n",line=2)
        check("rpds: input pair count cap",rejection,rpds_prefix+"M({"+",".join([''+"\"a\":1"]*4097)+"})\n",line=2)
        check("rpds: missing key",runtime_reject,rpds_prefix+'m=M({"a":1})\nprint(m["z"])\n',3,b"KeyError: missing rpds.HashTrieMap key")
        check("rpds: key limit",runtime_reject,rpds_prefix+'m=M({'+repr("x"*4097)+':1})\n',2,b"rpds.HashTrieMap: key exceeds subset limit")
        check("rpds: insertion limit",runtime_reject,rpds_prefix+'m=M({'+','.join(repr("k"+str(i))+":"+str(i) for i in range(4096))+'})\nm.insert("new",1)\n',3,b"rpds.HashTrieMap: entry count exceeds subset limit")
        def rpds_runtime_inclusion():
            for source,used in (("print(7)",False),("import rpds\nprint(7)",False),
                                (rpds_prefix+"m=M()\nprint(len(m))",True)):
                folder,path=case(source)
                out=run([sys.executable,converter,path],folder)
                assert out.returncode==0,desc(out)
                assert (b"mod py_rpds {" in out.stdout)==used
        check("rpds: runtime included only on actual use",rpds_runtime_inclusion)
        patch_header = "import jsonpatch as jp\nfrom jsonpatch import apply_patch as p\n"
        def jsonpatch_native():
            folder,path=case(patch_header+"""import heapq as h
def once(n:int)->int:
    print("first")
    return n
a=[2,4,8]
b=a
x=p(a,[{"op":"add","path":"/1","value":-2},{"op":"remove","path":"/0"},{"op":"replace","path":"/1","value":9}])
print(a,b,x)
y=jp.apply_patch(a,[{"op":"add","path":"/-","value":-8},{"op":"replace","path":"/0","value":1}],in_place=True)
print(a,b,y)
h.heappush(y,-3)
print(a,b,y,x)
print(p([once(1),2],[],in_place=True))
print(p({"a/b":None,"~x":1}, [{"op":"replace","path":"/a~1b","value":"Привет🦀"},{"op":"remove","path":"/~0x"}],in_place=True)["a/b"])
print(len(p({"":1}, [{"op":"remove","path":"/"}])))
print(bool(p({}, [{"op":"add","path":"/-","value":False}])))
print(p({"x":True}, [{"op":"replace","path":"/x","value":-170141183460469231731687303715884105728}])["x"])
print(p({"x":1},[{"op":"add","path":"/x","value":None}])["x"])
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_jsonpatch' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected=('[2, 4, 8] [2, 4, 8] [-2, 9, 8]\n[1, 4, 8, -8] [1, 4, 8, -8] [1, 4, 8, -8]\n'
                      '[-3, 1, 8, -8, 4] [-3, 1, 8, -8, 4] [-3, 1, 8, -8, 4] [-2, 9, 8]\nfirst\n[1, 2]\nПривет🦀\n0\nTrue\n'
                      '-170141183460469231731687303715884105728\nNone\n').encode()
            assert got.returncode==0 and not got.stderr and got.stdout==expected,desc(got)
        check('jsonpatch: native arrays, shared mutation and detached copy, object projections',jsonpatch_native)
        for statement in (
            'p()', 'p([])', 'p([],[],False)', 'p([],[],in_place=1)',
            'p([],[],in_place=False,other=True)', 'p([],[],in_place=False,in_place=True)',
            'p([],[],in_place=not True)','p([],{}','p([],())',
            'p([],"[]")','p([], [{}])','p([], [{"op":"test","path":"/0","value":1}])',
            'p([], [{"op":"copy","from":"/0","path":"/1"}])',
            'p([], [{"op":"move","from":"/0","path":"/1"}])',
            'p([], [{"op":"add","path":"/0"}])','p([], [{"op":"remove","path":"/0","value":1}])',
            'p([], [{"op":"add","op":"add","path":"/0","value":1}])',
            'p([], [{"op":"add","path":"/0","value":1,"extra":2}])',
            'p([], [{"op":"add","path":"/-","value":True}])',
            'p([], [{"op":"add","path":"/0","value":1.5}])',
            'p([], [{"op":"add","path":"/0","value":[1]}])',
            'p([], [{"op":"add","path":"/0","value":170141183460469231731687303715884105728}])',
            'p([], [{"op":"add","path":"/01","value":1}])',
            'p([], [{"op":"add","path":"/-1","value":1}])',
            'p([], [{"op":"add","path":"","value":1}])',
            'p([], [{"op":"add","path":"/1/2","value":1}])',
            'p([], [{"op":"add","path":"/4097","value":1}])',
            'p([], [{"op":"remove","path":"/-"}])',
            'p([], [{"op":"replace","path":"/-","value":1}])',
            'p([True],[])','p([1,"x"],[])','p(1,[])','p((1,),[])',
            'p('+repr([1]*4097)+',[])',
            'p([],'+repr([{"op":"add","path":"/-","value":1} for _ in range(65)])+')',
            'p({},[])','p({},[])["x"]','p({},[])[1]',
            'len(p({"x":1,"x":2},[]))', 'len(p({1:2},[]))','len(p({"x":[1]},[]))',
            'len(p({"x":1.5},[]))','len(p({"x":b"a"},[]))',
            'len(p({"x":1},[{"op":"remove","path":"/missing"}]))',
            'len(p({"x":1},[{"op":"replace","path":"/missing","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"/bad~2","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"/bad~","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"/nested/key","value":1}]))',
            'len(p({"x":1},[{"op":"add","path":"","value":1}]))',
            'len(p('+repr({'a':'x'*4096})+',[]))',
            'len(p('+repr({'k'*257:1})+',[]))',
            'len(p('+repr({str(n):n for n in range(65)})+',[]))',
            'len(p({},[{"op":"add","path":"/x","value":open("MUST_NOT_EXIST","w")}]))',
            'jp.JsonPatch([])','jp.make_patch({}, {})',
            'from jsonpatch import *','from jsonpatch import JsonPatch',
            'import jsonpatch as print','from jsonpatch import apply_patch as __annotations__',
            'p=2','jp=2',
            'flag=True\nprint(p([],[],in_place=flag))',
            'patch=[]\nprint(p([],patch))',
            'len=1\nprint(len(p({},[])))',
            'bool=1\nprint(bool(p({},[])))',
        ):
            line=4 if statement.startswith(('flag=','patch=')) else 3
            # Deliberately malformed syntax case retains the source line.
            check('jsonpatch: reject '+statement[:110],rejection,patch_header+statement+'\n',line=line,marker='MUST_NOT_EXIST')
        check('jsonpatch: add outside list diagnostic',runtime_reject,
              patch_header+'a=[]\nprint(p(a,[{"op":"add","path":"/1","value":1}],in_place=True))\n',4,
              b"JsonPatchConflict: can't insert outside of list")
        check('jsonpatch: remove outside list diagnostic',runtime_reject,
              patch_header+'a=[]\nprint(p(a,[{"op":"remove","path":"/0"}]))\n',4,
              b"JsonPatchPathNotFound: can't remove a non-existent object '0'")
        check('jsonpatch: replace outside list diagnostic',runtime_reject,
              patch_header+'a=[1]\nprint(p(a,[{"op":"replace","path":"/1","value":1}]))\n',4,
              b"JsonPatchPathNotFound: can't replace outside of list")
        check('jsonpatch: dynamic input list cap',runtime_reject,
              patch_header+'a='+repr([0]*4097)+'\nprint(p(a,[]))\n',4,b'jsonpatch list exceeds 4096 elements')
        check('jsonpatch: dynamic result list cap',runtime_reject,
              patch_header+'a='+repr([0]*4096)+'\nprint(p(a,[{"op":"add","path":"/-","value":0}]))\n',4,b'jsonpatch list exceeds 4096 elements')
        def jsonpatch_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(patch_header+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_jsonpatch' not in b.stdout
        check('jsonpatch: unused imports do not embed patcher',jsonpatch_inert)
        jm_header='import jmespath as j\nfrom jmespath import search as s\n'
        def jmespath_native():
            folder,path=case('import jmespath as j\nfrom jmespath import search as s\nprint(s(\'a[0].b\',{\'a\': [{\'b\': \'🦀\'}, {\'b\': 2}]}))\nprint(s(\'a[-1].b\',{\'a\': [{\'b\': \'a\'}, {\'b\': 170141183460469231731687303715884105727}]}))\nprint(s(\'[0][1].a\',[[\'x\', {\'a\': True}]]))\nprint(s(\'a[4].b\',{\'a\': []}))\nprint(s(\'a.b\',{\'a\': [1]}))\nprint(s(\'a[0]\',{\'a\': \'abc\'}))\nprint(s(\'a[-0]\',{\'a\': [None]}))\nprint(s(\'a\',{\'a\': -170141183460469231731687303715884105728}))\nprint(s(\'a\',{\'a\': \'\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\t\\n\\x0b\\x0c\\r\\x0e\\x0f\\x10\\x11\\x12\\x13\\x14\\x15\\x16\\x17\\x18\\x19\\x1a\\x1b\\x1c\\x1d\\x1e\\x1f !"#$%&\\\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\\x7f\\x80\\x81\\x82\\x83\\x84\\x85\\x86\\x87\\x88\\x89\\x8a\\x8b\\x8c\\x8d\\x8e\\x8f\\x90\\x91\\x92\\x93\\x94\\x95\\x96\\x97\\x98\\x99\\x9a\\x9b\\x9c\\x9d\\x9e\\x9f\\xa0¡¢£¤¥¦§¨©ª«¬\\xad®¯°±²³´µ¶·¸¹º»¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõö÷øùúûüýþÿЯёé😃\\U0010ffff\\u2028\\u2029\\ufeff\'}))\nprint(s(\'a\',{\'a\': \'ééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé\'}))\nprint(s(\'a\',{\'a\': False}))\nprint(s(\'a\',{\'a\': None}))\nprint(s(\'a\',{\'éééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé\': 1, \'\\x00\': 2}))\nprint(s(\'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\',{\'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\': 1}))\nprint(s(\'a.a.a.a.a.a.a.a.a.a.a.a.a.a.a.a\',{}))\nprint(s(\'a[0]\',None))\nprint(s(\'[0]\',1))\nprint(s(\'[0]\',True))\nprint(s(\'[0]\',\'test\'))\nprint(s(\'[0]\',{\'0\': \'a\'}))\nprint(s(\'[0]\',[]))\nprint(s(\'[-2147483648]\',[1]))\nprint(s(\'[2147483647]\',[1]))\nprint(s(\'[-64]\',[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63]))\nprint(s(\'[-65]\',[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63]))\nprint(s(\'[63]\',[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63]))\nprint(s(\'[64]\',[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63]))\nprint(s(\'k63\',{\'k0\': 0, \'k1\': 1, \'k2\': 2, \'k3\': 3, \'k4\': 4, \'k5\': 5, \'k6\': 6, \'k7\': 7, \'k8\': 8, \'k9\': 9, \'k10\': 10, \'k11\': 11, \'k12\': 12, \'k13\': 13, \'k14\': 14, \'k15\': 15, \'k16\': 16, \'k17\': 17, \'k18\': 18, \'k19\': 19, \'k20\': 20, \'k21\': 21, \'k22\': 22, \'k23\': 23, \'k24\': 24, \'k25\': 25, \'k26\': 26, \'k27\': 27, \'k28\': 28, \'k29\': 29, \'k30\': 30, \'k31\': 31, \'k32\': 32, \'k33\': 33, \'k34\': 34, \'k35\': 35, \'k36\': 36, \'k37\': 37, \'k38\': 38, \'k39\': 39, \'k40\': 40, \'k41\': 41, \'k42\': 42, \'k43\': 43, \'k44\': 44, \'k45\': 45, \'k46\': 46, \'k47\': 47, \'k48\': 48, \'k49\': 49, \'k50\': 50, \'k51\': 51, \'k52\': 52, \'k53\': 53, \'k54\': 54, \'k55\': 55, \'k56\': 56, \'k57\': 57, \'k58\': 58, \'k59\': 59, \'k60\': 60, \'k61\': 61, \'k62\': 62, \'k63\': 63}))\nprint(s(\'[0][0]\',[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61]]))\nprint(s(\'a\',{\'a\': \'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\'}))\nprint(s(\'[0][0][0][0][0][0][0][0]\',[[[[[[[[1]]]]]]]]))\nprint(s(\'_0\',{\'_0\': True}))\nprint(s(\'null\',{\'null\': \'not a literal\'}))\nprint(s(\'true\',{\'true\': 42}))\nprint(s(\'false\',{\'false\': \'word\'}))\nprint(s(\'x[0][0][0].a\',{\'x\': [[[{\'a\': False}]]]}))\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_jmespath' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'\xf0\x9f\xa6\x80\n170141183460469231731687303715884105727\nTrue\nNone\nNone\nNone\nNone\n-170141183460469231731687303715884105728\n\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~\x7f\xc2\x80\xc2\x81\xc2\x82\xc2\x83\xc2\x84\xc2\x85\xc2\x86\xc2\x87\xc2\x88\xc2\x89\xc2\x8a\xc2\x8b\xc2\x8c\xc2\x8d\xc2\x8e\xc2\x8f\xc2\x90\xc2\x91\xc2\x92\xc2\x93\xc2\x94\xc2\x95\xc2\x96\xc2\x97\xc2\x98\xc2\x99\xc2\x9a\xc2\x9b\xc2\x9c\xc2\x9d\xc2\x9e\xc2\x9f\xc2\xa0\xc2\xa1\xc2\xa2\xc2\xa3\xc2\xa4\xc2\xa5\xc2\xa6\xc2\xa7\xc2\xa8\xc2\xa9\xc2\xaa\xc2\xab\xc2\xac\xc2\xad\xc2\xae\xc2\xaf\xc2\xb0\xc2\xb1\xc2\xb2\xc2\xb3\xc2\xb4\xc2\xb5\xc2\xb6\xc2\xb7\xc2\xb8\xc2\xb9\xc2\xba\xc2\xbb\xc2\xbc\xc2\xbd\xc2\xbe\xc2\xbf\xc3\x80\xc3\x81\xc3\x82\xc3\x83\xc3\x84\xc3\x85\xc3\x86\xc3\x87\xc3\x88\xc3\x89\xc3\x8a\xc3\x8b\xc3\x8c\xc3\x8d\xc3\x8e\xc3\x8f\xc3\x90\xc3\x91\xc3\x92\xc3\x93\xc3\x94\xc3\x95\xc3\x96\xc3\x97\xc3\x98\xc3\x99\xc3\x9a\xc3\x9b\xc3\x9c\xc3\x9d\xc3\x9e\xc3\x9f\xc3\xa0\xc3\xa1\xc3\xa2\xc3\xa3\xc3\xa4\xc3\xa5\xc3\xa6\xc3\xa7\xc3\xa8\xc3\xa9\xc3\xaa\xc3\xab\xc3\xac\xc3\xad\xc3\xae\xc3\xaf\xc3\xb0\xc3\xb1\xc3\xb2\xc3\xb3\xc3\xb4\xc3\xb5\xc3\xb6\xc3\xb7\xc3\xb8\xc3\xb9\xc3\xba\xc3\xbb\xc3\xbc\xc3\xbd\xc3\xbe\xc3\xbf\xd0\xaf\xd1\x91\xc3\xa9\xf0\x9f\x98\x83\xf4\x8f\xbf\xbf\xe2\x80\xa8\xe2\x80\xa9\xef\xbb\xbf\n\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\xc3\xa9\nFalse\nNone\nNone\n1\nNone\nNone\nNone\nNone\nNone\nNone\nNone\nNone\nNone\n0\nNone\n63\nNone\n63\n0\nxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\n1\nTrue\nnot a literal\n42\nword\nFalse\n',desc(got)
        check('jmespath: scalar field/index paths and null outcomes',jmespath_native)
        for statement in ['s()', 's("a")', 's("a",{},1)', 's(expression="a",data={})', 's("a",{},options=None)', 's(*["a",{}])', 's("",{})', 's(1,{})', 's("é",{})', 's("a",{"a":[1]})', 's("a",{"a":{"b":1}})', 's("[0]",[[]])', 's("a",{"a":1.0})', 's("a",{"a":1j})', 's("a",{"a":b"a"})', 's("a",{"a":1+2})', 's("a",{"a":True,"a":False})', 's("a",{**{}})', 's("a",{1:2})', 's("a", (1,2))', 's("a",{1,2})', 's("a",[*[1]])', 's("a",{"a":"\\ud800"})', 's("a",{"\\udfff":0})', 's("a",{"a":170141183460469231731687303715884105728})', 's("a",{"a":-170141183460469231731687303715884105729})', 's("a",{\'x\': \'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\'})', 's("a",{\'ééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééééé\': 1})', 's("a",[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64])', 's("a",{\'0\': 0, \'1\': 1, \'2\': 2, \'3\': 3, \'4\': 4, \'5\': 5, \'6\': 6, \'7\': 7, \'8\': 8, \'9\': 9, \'10\': 10, \'11\': 11, \'12\': 12, \'13\': 13, \'14\': 14, \'15\': 15, \'16\': 16, \'17\': 17, \'18\': 18, \'19\': 19, \'20\': 20, \'21\': 21, \'22\': 22, \'23\': 23, \'24\': 24, \'25\': 25, \'26\': 26, \'27\': 27, \'28\': 28, \'29\': 29, \'30\': 30, \'31\': 31, \'32\': 32, \'33\': 33, \'34\': 34, \'35\': 35, \'36\': 36, \'37\': 37, \'38\': 38, \'39\': 39, \'40\': 40, \'41\': 41, \'42\': 42, \'43\': 43, \'44\': 44, \'45\': 45, \'46\': 46, \'47\': 47, \'48\': 48, \'49\': 49, \'50\': 50, \'51\': 51, \'52\': 52, \'53\': 53, \'54\': 54, \'55\': 55, \'56\': 56, \'57\': 57, \'58\': 58, \'59\': 59, \'60\': 60, \'61\': 61, \'62\': 62, \'63\': 63, \'64\': 64})', 's("a",[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62]])', 's("a",[[[[[[[[[1]]]]]]]]])', 's("a",open("MUST_NOT_EXIST","w"))', 'j.compile("a")', 'from jmespath import *', 'from jmespath import Options', 'import jmespath as print', 'from jmespath import search as __builtins__', 's=2', 'j=2', "s('a[+1]',{})", "s('a[01]',{})", "s('a[-01]',{})", "s('a[00]',{})", "s('a[]',{})", "s('a[1:2]',{})", "s('a[*]',{})", "s('*.a',{})", "s('a[?b]',{})", "s('length(a)',{})", "s('a || b',{})", "s('a | b',{})", "s('a[0]b',{})", "s('a.[0]',{})", "s('a..b',{})", "s('a.',{})", "s('.a',{})", "s('a[1.0]',{})", "s('a[2147483648]',{})", "s('a[-2147483649]',{})", 's(\'a["b"]\',{})', 's(\'"a"\',{})', 's(\'a."b"\',{})', "s('a b',{})", "s('a[ 0 ]',{})", "s('a.a.a.a.a.a.a.a.a.a.a.a.a.a.a.a.a',{})", "s('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',{})", "s('[0]*',{})", "s('[0].',{})", "s('a[-]',{})", "s('a[1',{})"]:
            check('jmespath: atomic reject '+statement[:110],rejection,jm_header+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('jmespath: reject dynamic path',rejection,jm_header+'p="a"\ns(p,{})\n',line=4)
        check('jmespath: reject dynamic data',rejection,jm_header+'x=1\ns("a",x)\n',line=4)
        def jmespath_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for decl in ('import jmespath\n','import jmespath as J\n','from jmespath import search\n','from jmespath import search as S\n'):
                path.write_text(decl+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_jmespath' not in b.stdout
        check('jmespath: unused imports do not embed parser',jmespath_inert)
        xd_header='import xmltodict as x\nfrom xmltodict import parse as p\n'
        def xmltodict_native():
            folder,path=case('import xmltodict as x\nfrom xmltodict import parse as p\nprint(x.parse(\'<a/>\')[\'a\'])\nprint(p(\'<a></a>\')[\'a\'])\nprint(x.parse(\'<a> \\t\\r\\n\\x85\\u3000 </a>\')[\'a\'])\nprint(p(\'<a> я🦀 &amp;lt; </a>\')[\'a\'])\nprint(x.parse(\'<a>&lt;&gt;&quot;&apos;&amp;</a>\')[\'a\'])\nprint(p(\'\\r\\n<a>first\\r\\nsecond\\rthird\\t</a>\\n\')[\'a\'])\nprint(x.parse(\'<r a="  \\t\\r\\nx\\r y  "> text </r>\')[\'r\'][\'@a\'])\nprint(p(\'<r a="  \\t\\r\\nx\\r y  "> text </r>\')[\'r\'][\'#text\'])\nprint(x.parse("<root-name.other _abc0 = \'&amp;lt; \\t &quot;\' />")[\'root-name.other\'][\'@_abc0\'])\nprint(p(\'<a a="" b="a">  </a>\')[\'a\'][\'@a\'])\nprint(x.parse(\'<a a="x" b="y">&lt;value&gt;</a>\')[\'a\'][\'#text\'])\nprint(p(\'<a a="x"></a >\')[\'a\'][\'@a\'])\nprint(x.parse(\'<a>\\u200b\\ufeff�\\U0010ffff</a>\')[\'a\'])\nprint(p(\'<a>xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx</a>\')[\'a\'])\nprint(x.parse(\'<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/>\')[\'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\'])\nprint(p(\'<a k0="v0" k1="v1" k2="v2" k3="v3" k4="v4" k5="v5" k6="v6" k7="v7" k8="v8" k9="v9" k10="v10" k11="v11" k12="v12" k13="v13" k14="v14" k15="v15" k16="v16" k17="v17" k18="v18" k19="v19" k20="v20" k21="v21" k22="v22" k23="v23" k24="v24" k25="v25" k26="v26" k27="v27" k28="v28" k29="v29" k30="v30" k31="v31" />\')[\'a\'][\'@k31\'])\nprint(x.parse(\'<ABC />\')[\'ABC\'])\nprint(p(\'<a.b\\tk0\\t=\\n"\\t\\r&gt;aa\\u2029"\\tk1 = \\\'&amp;&amp;\\u200b\\t\\u2028\\u2029\\u202f\\r\\nЯ\\u2029é\\\'\\tk2\\t=\\n"&lt;"\\tk3=\\\'\\r\\n&amp;\\U0010ffff&lt;\\u2028\\t&amp;lt;Я\\t\\r\\n\\u200a\\\'>\\u3000\\n\\u2029\\x85\\u200a</a.b\\t>\')[\'a.b\'][\'@k0\'])\nprint(x.parse(\'<a.b\\tk0\\t=\\n"\\t\\r&gt;aa\\u2029"\\tk1 = \\\'&amp;&amp;\\u200b\\t\\u2028\\u2029\\u202f\\r\\nЯ\\u2029é\\\'\\tk2\\t=\\n"&lt;"\\tk3=\\\'\\r\\n&amp;\\U0010ffff&lt;\\u2028\\t&amp;lt;Я\\t\\r\\n\\u200a\\\'>\\u3000\\n\\u2029\\x85\\u200a</a.b\\t>\')[\'a.b\'][\'@k1\'])\nprint(p(\'<a.b\\tk0\\t=\\n"\\t\\r&gt;aa\\u2029"\\tk1 = \\\'&amp;&amp;\\u200b\\t\\u2028\\u2029\\u202f\\r\\nЯ\\u2029é\\\'\\tk2\\t=\\n"&lt;"\\tk3=\\\'\\r\\n&amp;\\U0010ffff&lt;\\u2028\\t&amp;lt;Я\\t\\r\\n\\u200a\\\'>\\u3000\\n\\u2029\\x85\\u200a</a.b\\t>\')[\'a.b\'][\'@k2\'])\nprint(x.parse(\'<a.b\\tk0\\t=\\n"\\t\\r&gt;aa\\u2029"\\tk1 = \\\'&amp;&amp;\\u200b\\t\\u2028\\u2029\\u202f\\r\\nЯ\\u2029é\\\'\\tk2\\t=\\n"&lt;"\\tk3=\\\'\\r\\n&amp;\\U0010ffff&lt;\\u2028\\t&amp;lt;Я\\t\\r\\n\\u200a\\\'>\\u3000\\n\\u2029\\x85\\u200a</a.b\\t>\')[\'a.b\'][\'@k3\'])\nprint(p(\'<root\\tk0 = \\\'&quot;&apos;&gt; éЯ\\u2028\\t\\x85\\u2029\\r  \\n a�\\u202f�\\\'\\tk1=\\\'&gt;é\\x85 \\\'\\tk2\\t=\\n"&apos;\\U0010ffff\\r\\U0010ffff&amp;\\ufeff\\ufeff\\u205f&lt;\\t\\x85\\u3000é\\u2000\\u200b\\u2000\\t ">&gt;\\u200a&apos;\\n🦀\\u2028\\u2029&quot;&gt; \\u202f\\ufeff\\u202f&quot;&amp;\\u2028🦀🦀</root>\')[\'root\'][\'@k0\'])\nprint(x.parse(\'<root\\tk0 = \\\'&quot;&apos;&gt; éЯ\\u2028\\t\\x85\\u2029\\r  \\n a�\\u202f�\\\'\\tk1=\\\'&gt;é\\x85 \\\'\\tk2\\t=\\n"&apos;\\U0010ffff\\r\\U0010ffff&amp;\\ufeff\\ufeff\\u205f&lt;\\t\\x85\\u3000é\\u2000\\u200b\\u2000\\t ">&gt;\\u200a&apos;\\n🦀\\u2028\\u2029&quot;&gt; \\u202f\\ufeff\\u202f&quot;&amp;\\u2028🦀🦀</root>\')[\'root\'][\'@k1\'])\nprint(p(\'<root\\tk0 = \\\'&quot;&apos;&gt; éЯ\\u2028\\t\\x85\\u2029\\r  \\n a�\\u202f�\\\'\\tk1=\\\'&gt;é\\x85 \\\'\\tk2\\t=\\n"&apos;\\U0010ffff\\r\\U0010ffff&amp;\\ufeff\\ufeff\\u205f&lt;\\t\\x85\\u3000é\\u2000\\u200b\\u2000\\t ">&gt;\\u200a&apos;\\n🦀\\u2028\\u2029&quot;&gt; \\u202f\\ufeff\\u202f&quot;&amp;\\u2028🦀🦀</root>\')[\'root\'][\'@k2\'])\nprint(x.parse(\'<root\\tk0 = \\\'&quot;&apos;&gt; éЯ\\u2028\\t\\x85\\u2029\\r  \\n a�\\u202f�\\\'\\tk1=\\\'&gt;é\\x85 \\\'\\tk2\\t=\\n"&apos;\\U0010ffff\\r\\U0010ffff&amp;\\ufeff\\ufeff\\u205f&lt;\\t\\x85\\u3000é\\u2000\\u200b\\u2000\\t ">&gt;\\u200a&apos;\\n🦀\\u2028\\u2029&quot;&gt; \\u202f\\ufeff\\u202f&quot;&amp;\\u2028🦀🦀</root>\')[\'root\'][\'#text\'])\nprint(p("<a\\r\\nk0=\'\\u200a\\u200a\\r\\n&amp;\\r\\r\\n\\u2000\\u2029\\U0010ffff\'\\r\\nk1=\'🦀\\ré&quot;\\t\\u200a&gt;\\u205f\'>é\\ufeff&gt;\\u2000\\t\\u3000\\u202f&lt;\\u2000\\u200bé&apos;\\u205f\\x85\\r\\n\\u205f&amp;lt;\\x85 \\u2029</a\\r\\n>")[\'a\'][\'@k0\'])\nprint(x.parse("<a\\r\\nk0=\'\\u200a\\u200a\\r\\n&amp;\\r\\r\\n\\u2000\\u2029\\U0010ffff\'\\r\\nk1=\'🦀\\ré&quot;\\t\\u200a&gt;\\u205f\'>é\\ufeff&gt;\\u2000\\t\\u3000\\u202f&lt;\\u2000\\u200bé&apos;\\u205f\\x85\\r\\n\\u205f&amp;lt;\\x85 \\u2029</a\\r\\n>")[\'a\'][\'@k1\'])\nprint(p("<a\\r\\nk0=\'\\u200a\\u200a\\r\\n&amp;\\r\\r\\n\\u2000\\u2029\\U0010ffff\'\\r\\nk1=\'🦀\\ré&quot;\\t\\u200a&gt;\\u205f\'>é\\ufeff&gt;\\u2000\\t\\u3000\\u202f&lt;\\u2000\\u200bé&apos;\\u205f\\x85\\r\\n\\u205f&amp;lt;\\x85 \\u2029</a\\r\\n>")[\'a\'][\'#text\'])\nprint(x.parse(\'<a.b k0\\t=\\n\\\'Я\\u202f\\u3000\\t\\u3000\\ufeff\\U0010ffffa&lt;\\u2029\\u2000\\\' k1\\t=\\n"a&quot;�">🦀\\n&apos;a\\u2028&gt;&amp;\\u202fЯ\\u202f\\r \\u202f\\r&lt;</a.b >\')[\'a.b\'][\'@k0\'])\nprint(p(\'<a.b k0\\t=\\n\\\'Я\\u202f\\u3000\\t\\u3000\\ufeff\\U0010ffffa&lt;\\u2029\\u2000\\\' k1\\t=\\n"a&quot;�">🦀\\n&apos;a\\u2028&gt;&amp;\\u202fЯ\\u202f\\r \\u202f\\r&lt;</a.b >\')[\'a.b\'][\'@k1\'])\nprint(x.parse(\'<a.b k0\\t=\\n\\\'Я\\u202f\\u3000\\t\\u3000\\ufeff\\U0010ffffa&lt;\\u2029\\u2000\\\' k1\\t=\\n"a&quot;�">🦀\\n&apos;a\\u2028&gt;&amp;\\u202fЯ\\u202f\\r \\u202f\\r&lt;</a.b >\')[\'a.b\'][\'#text\'])\nprint(p(\'<a-b k0\\t=\\n\\\'&quot;&gt;�\\n&amp;lt;é\\t&amp;lt;\\na\\ufeff\\u205f&amp;lt;&amp;lt;\\r&lt;\\\' k1=\\\'&apos;\\u205f\\ra\\n\\ufeff\\u2000Я&gt;\\n&amp;lt;&lt;\\\' k2="a&amp;&lt;é🦀\\u205f\\u202fa\\u200aЯ" k3=\\\'&apos;\\\'>\\r\\u3000\\u200a�\\ufeffa\\r\\n\\u200a\\U0010ffff\\ufeff a\\u2000&amp; &amp;lt;\\x85\\tЯ\\x85</a-b>\')[\'a-b\'][\'@k0\'])\nprint(x.parse(\'<a-b k0\\t=\\n\\\'&quot;&gt;�\\n&amp;lt;é\\t&amp;lt;\\na\\ufeff\\u205f&amp;lt;&amp;lt;\\r&lt;\\\' k1=\\\'&apos;\\u205f\\ra\\n\\ufeff\\u2000Я&gt;\\n&amp;lt;&lt;\\\' k2="a&amp;&lt;é🦀\\u205f\\u202fa\\u200aЯ" k3=\\\'&apos;\\\'>\\r\\u3000\\u200a�\\ufeffa\\r\\n\\u200a\\U0010ffff\\ufeff a\\u2000&amp; &amp;lt;\\x85\\tЯ\\x85</a-b>\')[\'a-b\'][\'@k1\'])\nprint(p(\'<a-b k0\\t=\\n\\\'&quot;&gt;�\\n&amp;lt;é\\t&amp;lt;\\na\\ufeff\\u205f&amp;lt;&amp;lt;\\r&lt;\\\' k1=\\\'&apos;\\u205f\\ra\\n\\ufeff\\u2000Я&gt;\\n&amp;lt;&lt;\\\' k2="a&amp;&lt;é🦀\\u205f\\u202fa\\u200aЯ" k3=\\\'&apos;\\\'>\\r\\u3000\\u200a�\\ufeffa\\r\\n\\u200a\\U0010ffff\\ufeff a\\u2000&amp; &amp;lt;\\x85\\tЯ\\x85</a-b>\')[\'a-b\'][\'@k2\'])\nprint(x.parse(\'<a-b k0\\t=\\n\\\'&quot;&gt;�\\n&amp;lt;é\\t&amp;lt;\\na\\ufeff\\u205f&amp;lt;&amp;lt;\\r&lt;\\\' k1=\\\'&apos;\\u205f\\ra\\n\\ufeff\\u2000Я&gt;\\n&amp;lt;&lt;\\\' k2="a&amp;&lt;é🦀\\u205f\\u202fa\\u200aЯ" k3=\\\'&apos;\\\'>\\r\\u3000\\u200a�\\ufeffa\\r\\n\\u200a\\U0010ffff\\ufeff a\\u2000&amp; &amp;lt;\\x85\\tЯ\\x85</a-b>\')[\'a-b\'][\'@k3\'])\nprint(p(\'<a-b k0\\t=\\n\\\'&quot;&gt;�\\n&amp;lt;é\\t&amp;lt;\\na\\ufeff\\u205f&amp;lt;&amp;lt;\\r&lt;\\\' k1=\\\'&apos;\\u205f\\ra\\n\\ufeff\\u2000Я&gt;\\n&amp;lt;&lt;\\\' k2="a&amp;&lt;é🦀\\u205f\\u202fa\\u200aЯ" k3=\\\'&apos;\\\'>\\r\\u3000\\u200a�\\ufeffa\\r\\n\\u200a\\U0010ffff\\ufeff a\\u2000&amp; &amp;lt;\\x85\\tЯ\\x85</a-b>\')[\'a-b\'][\'#text\'])\nprint(x.parse(\'<a.b>&amp;</a.b >\')[\'a.b\'])\nprint(p(\'<a-b/>\')[\'a-b\'])\nprint(x.parse("<a2\\tk0 = \'\\u2028&apos;�\\r\\n\'\\tk1 = \'\\u2029Я\\n\\ufeff&apos;\\x85\'>\\u2028&amp;a</a2>")[\'a2\'][\'@k0\'])\nprint(p("<a2\\tk0 = \'\\u2028&apos;�\\r\\n\'\\tk1 = \'\\u2029Я\\n\\ufeff&apos;\\x85\'>\\u2028&amp;a</a2>")[\'a2\'][\'@k1\'])\nprint(x.parse("<a2\\tk0 = \'\\u2028&apos;�\\r\\n\'\\tk1 = \'\\u2029Я\\n\\ufeff&apos;\\x85\'>\\u2028&amp;a</a2>")[\'a2\'][\'#text\'])\nprint(p(\'<a2\\tk0\\t=\\n"\\u2028&quot;&apos;\\t&lt; \\u3000&amp;lt;&amp;\\u2028"\\tk1="&amp;\\u3000\\u2000a�\\x85🦀">&amp;lt;a\\rЯ\\x85\\u3000&gt;\\u200b&amp;\\r</a2\\t>\')[\'a2\'][\'@k0\'])\nprint(x.parse(\'<a2\\tk0\\t=\\n"\\u2028&quot;&apos;\\t&lt; \\u3000&amp;lt;&amp;\\u2028"\\tk1="&amp;\\u3000\\u2000a�\\x85🦀">&amp;lt;a\\rЯ\\x85\\u3000&gt;\\u200b&amp;\\r</a2\\t>\')[\'a2\'][\'@k1\'])\nprint(p(\'<a2\\tk0\\t=\\n"\\u2028&quot;&apos;\\t&lt; \\u3000&amp;lt;&amp;\\u2028"\\tk1="&amp;\\u3000\\u2000a�\\x85🦀">&amp;lt;a\\rЯ\\x85\\u3000&gt;\\u200b&amp;\\r</a2\\t>\')[\'a2\'][\'#text\'])\nprint(x.parse("<_name\\tk0\\t=\\n\'\\ufeff&amp;lt;\\ufeff🦀\'\\tk1=\'\\u205f\\u2000éЯ\\x85&apos;Я\\u200b\\u2000\\u202f�\\u3000\\u200aé\\u2028&quot;&apos;\'>&lt;\\U0010ffff\\t \\ufeff&lt;&amp;\\u202f\\u3000&gt;\\ufeff&quot;&apos; \\r\\n</_name>")[\'_name\'][\'@k0\'])\nprint(p("<_name\\tk0\\t=\\n\'\\ufeff&amp;lt;\\ufeff🦀\'\\tk1=\'\\u205f\\u2000éЯ\\x85&apos;Я\\u200b\\u2000\\u202f�\\u3000\\u200aé\\u2028&quot;&apos;\'>&lt;\\U0010ffff\\t \\ufeff&lt;&amp;\\u202f\\u3000&gt;\\ufeff&quot;&apos; \\r\\n</_name>")[\'_name\'][\'@k1\'])\nprint(x.parse("<_name\\tk0\\t=\\n\'\\ufeff&amp;lt;\\ufeff🦀\'\\tk1=\'\\u205f\\u2000éЯ\\x85&apos;Я\\u200b\\u2000\\u202f�\\u3000\\u200aé\\u2028&quot;&apos;\'>&lt;\\U0010ffff\\t \\ufeff&lt;&amp;\\u202f\\u3000&gt;\\ufeff&quot;&apos; \\r\\n</_name>")[\'_name\'][\'#text\'])\nprint(p(\'<a.b k0=\\\'\\u2000\\ufeff\\n\\r\\n\\u3000&lt;\\\' k1 = \\\'Я�\\u3000\\x85&apos;\\u200aЯ&apos;🦀\\n&quot;&quot;\\\' k2 = "\\r\\n\\n&amp;\\u202f\\u202f�\\u200a\\n \\r\\n 🦀é\\u2029\\n\\n&gt;🦀&lt;" k3\\t=\\n\\\'a\\u3000 �\\u2028&lt; \\u200b\\u205f\\U0010ffff\\U0010ffff\\u2000\\\'>&amp;&apos;\\u200b\\u3000\\u2029Я\\u3000</a.b>\')[\'a.b\'][\'@k0\'])\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_xmltodict' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'None\nNone\nNone\n\xd1\x8f\xf0\x9f\xa6\x80 &lt;\n<>"\'&\nfirst\nsecond\nthird\n    x  y  \ntext\n&lt;   "\n\n<value>\nx\n\xe2\x80\x8b\xef\xbb\xbf\xef\xbf\xbd\xf4\x8f\xbf\xbf\nxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\nNone\nv31\nNone\n  >aa\xe2\x80\xa9\n&&\xe2\x80\x8b \xe2\x80\xa8\xe2\x80\xa9\xe2\x80\xaf \xd0\xaf\xe2\x80\xa9e\xcc\x81\n<\n &\xf4\x8f\xbf\xbf<\xe2\x80\xa8 &lt;\xd0\xaf  \xe2\x80\x8a\n"\'> e\xcc\x81\xd0\xaf\xe2\x80\xa8 \xc2\x85\xe2\x80\xa9     a\xef\xbf\xbd\xe2\x80\xaf\xef\xbf\xbd\n>e\xcc\x81\xc2\x85 \n\'\xf4\x8f\xbf\xbf \xf4\x8f\xbf\xbf&\xef\xbb\xbf\xef\xbb\xbf\xe2\x81\x9f< \xc2\x85\xe3\x80\x80e\xcc\x81\xe2\x80\x80\xe2\x80\x8b\xe2\x80\x80  \n>\xe2\x80\x8a\'\n\xf0\x9f\xa6\x80\xe2\x80\xa8\xe2\x80\xa9"> \xe2\x80\xaf\xef\xbb\xbf\xe2\x80\xaf"&\xe2\x80\xa8\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\n\xe2\x80\x8a\xe2\x80\x8a &  \xe2\x80\x80\xe2\x80\xa9\xf4\x8f\xbf\xbf\n\xf0\x9f\xa6\x80 e\xcc\x81" \xe2\x80\x8a>\xe2\x81\x9f\ne\xcc\x81\xef\xbb\xbf>\xe2\x80\x80\t\xe3\x80\x80\xe2\x80\xaf<\xe2\x80\x80\xe2\x80\x8be\xcc\x81\'\xe2\x81\x9f\xc2\x85\n\xe2\x81\x9f&lt;\n\xd0\xaf\xe2\x80\xaf\xe3\x80\x80 \xe3\x80\x80\xef\xbb\xbf\xf4\x8f\xbf\xbfa<\xe2\x80\xa9\xe2\x80\x80\na"\xef\xbf\xbd\n\xf0\x9f\xa6\x80\n\'a\xe2\x80\xa8>&\xe2\x80\xaf\xd0\xaf\xe2\x80\xaf\n \xe2\x80\xaf\n<\n">\xef\xbf\xbd &lt;e\xcc\x81 &lt; a\xef\xbb\xbf\xe2\x81\x9f&lt;&lt; <\n\'\xe2\x81\x9f a \xef\xbb\xbf\xe2\x80\x80\xd0\xaf> &lt;<\na&<e\xcc\x81\xf0\x9f\xa6\x80\xe2\x81\x9f\xe2\x80\xafa\xe2\x80\x8a\xd0\xaf\n\'\n\xef\xbf\xbd\xef\xbb\xbfa\n\xe2\x80\x8a\xf4\x8f\xbf\xbf\xef\xbb\xbf a\xe2\x80\x80& &lt;\xc2\x85\t\xd0\xaf\n&\nNone\n\xe2\x80\xa8\'\xef\xbf\xbd \n\xe2\x80\xa9\xd0\xaf \xef\xbb\xbf\'\xc2\x85\n&a\n\xe2\x80\xa8"\' < \xe3\x80\x80&lt;&\xe2\x80\xa8\n&\xe3\x80\x80\xe2\x80\x80a\xef\xbf\xbd\xc2\x85\xf0\x9f\xa6\x80\n&lt;a\n\xd0\xaf\xc2\x85\xe3\x80\x80>\xe2\x80\x8b&\n\xef\xbb\xbf&lt;\xef\xbb\xbf\xf0\x9f\xa6\x80\n\xe2\x81\x9f\xe2\x80\x80e\xcc\x81\xd0\xaf\xc2\x85\'\xd0\xaf\xe2\x80\x8b\xe2\x80\x80\xe2\x80\xaf\xef\xbf\xbd\xe3\x80\x80\xe2\x80\x8ae\xcc\x81\xe2\x80\xa8"\'\n<\xf4\x8f\xbf\xbf\t \xef\xbb\xbf<&\xe2\x80\xaf\xe3\x80\x80>\xef\xbb\xbf"\'\n\xe2\x80\x80\xef\xbb\xbf  \xe3\x80\x80<\n',desc(got)
        check('xmltodict: native single element Unicode attribute and text projection',xmltodict_native)
        for idx,statement in enumerate(['p()', 'p(1)["a"]', 'p(b"<a/>")["a"]', 'p("<a/>",1)["a"]', 'p("<a/>",strip_whitespace=False)["a"]', 'p(xml_input="<a/>")["a"]', 'p(*["<a/>"])["a"]', 'p("<a/>")', 'p("<a/>")["bad"]', 'p("<a/>")[1]', 'p("<a/>")["a"]["#text"]', 'p("<a a=\\"x\\"/>")["a"]', 'p("<a a=\\"x\\"/>")["a"]["@b"]', 'p("<a a=\\"x\\"/>")["a"]["#text"]', 'p("<a>hi</a>")["a"]["@a"]', 's="<a/>"\np(s)["a"]', 'k="a"\np("<a/>")[k]', 'k="@a"\np(\'<a a="x"/>\')["a"][k]', 'p(open("MUST_NOT_EXIST","w"))["a"]', 'x.unparse({})', 'from xmltodict import *', 'from xmltodict import unparse', 'import xmltodict as print', 'from xmltodict import parse as __builtins__', 'p=2', 'x=2', "p('')['a']", "p(' ')['a']", "p('plain')['a']", "p('<a')['a']", "p('<a>')['a']", "p('<a />x')['a']", "p('<a>text')['a']", "p('<a>text</A>')['a']", "p('<a></a></b>')['a']", "p('<a/><b/>')['a']", "p('<a><b/></a>')['a']", "p('<a>before<b>nested</b>after</a>')['a']", "p('<a><a/></a>')['a']", "p('<a>1<2</a>')['a']", 'p(\'<?xml version="1.0"?><a/>\')[\'a\']', "p('<!DOCTYPE a><a/>')['a']", 'p(\'<!DOCTYPE a [<!ENTITY z "x">]><a>&z;</a>\')[\'a\']', 'p(\'<!DOCTYPE a SYSTEM "unread-file"><a/>\')[\'a\']', "p('<a><!--comment--></a>')['a']", "p('<a><![CDATA[x]]></a>')['a']", "p('<a><?p value?></a>')['a']", "p('<!--x--><a/>')['a']", 'p(\'<a xmlns="urn:x"/>\')[\'a\']', 'p(\'<a x:y="1"/>\')[\'a\']', "p('<x:a/>')['a']", 'p(\'<a xmlns:x="urn:x"/>\')[\'a\']', "p('<xmlns/>')['a']", "p('<a>]]></a>')['a']", "p('<a>&#9;</a>')['a']", "p('<a>&#x41;</a>')['a']", "p('<a>&unknown;</a>')['a']", "p('<a>&amp</a>')['a']", "p('<a>&</a>')['a']", "p('<a>&LT;</a>')['a']", 'p(\'<a a="&unknown;"/>\')[\'a\']', 'p(\'<a a="<"/>\')[\'a\']', "p('<a a=x/>')['a']", 'p(\'<a a="x"a="y"/>\')[\'a\']', 'p(\'<a a="x" a="y"/>\')[\'a\']', "p('<a a/>')['a']", 'p(\'<a a="x\\\'/>\')[\'a\']', 'p(\'<a a="x" / >\')[\'a\']', "p('<a / >')['a']", "p('< a/>')['a']", "p('<a>\\x00</a>')['a']", "p('<a>\\ud800</a>')['a']", "p('<a>\\ufffe</a>')['a']", "p('<a>\\uffff</a>')['a']", "p('<a>\\x1c</a>')['a']", "p('<a>xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx</a>')['a']", "p('<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/>')['a']", 'p(\'<a k0="v" k1="v" k2="v" k3="v" k4="v" k5="v" k6="v" k7="v" k8="v" k9="v" k10="v" k11="v" k12="v" k13="v" k14="v" k15="v" k16="v" k17="v" k18="v" k19="v" k20="v" k21="v" k22="v" k23="v" k24="v" k25="v" k26="v" k27="v" k28="v" k29="v" k30="v" k31="v" k32="v"/>\')[\'a\']', "p('<a>text</ a>')['a']", 'p(\'<a a="x"/>\\ufeff\')[\'a\']', "p('\\ufeff<a/>')['a']", "p('<é/>')['a']", 'p(\'<a a="x">\\x01</a>\')[\'a\']']):
            check('xmltodict: atomic reject '+str(idx)+' '+statement[:90],rejection,xd_header+statement+'\n',line=4 if '\n' in statement else 3,marker='MUST_NOT_EXIST')
        def xmltodict_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for decl in ('import xmltodict\n','import xmltodict as X\n','from xmltodict import parse\n','from xmltodict import parse as P\n'):
                path.write_text(decl+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_xmltodict' not in b.stdout
        check('xmltodict: unused imports do not embed parser',xmltodict_inert)
        defxml_header='import defusedxml.ElementTree\nimport defusedxml.ElementTree as ET\nfrom defusedxml import ElementTree as EL\nfrom defusedxml.ElementTree import fromstring as p\n'
        def defusedxml_native():
            folder,path=case('import defusedxml.ElementTree\nimport defusedxml.ElementTree as ET\nfrom defusedxml import ElementTree as EL\nfrom defusedxml.ElementTree import fromstring as p\nprint(defusedxml.ElementTree.fromstring(\'<a/>\').tag, defusedxml.ElementTree.fromstring(\'<a/>\').text, defusedxml.ElementTree.fromstring(\'<a/>\').get(\'x\'), defusedxml.ElementTree.fromstring(\'<a/>\').text is None, defusedxml.ElementTree.fromstring(\'<a/>\').get(\'x\') is None)\nprint(bool(defusedxml.ElementTree.fromstring(\'<a/>\').text), defusedxml.ElementTree.fromstring(\'<a/>\').get(\'x\') == \'\', defusedxml.ElementTree.fromstring(\'<a/>\').text != \'none\')\nprint(ET.fromstring(\'<a></a>\',forbid_dtd=True).tag, ET.fromstring(\'<a></a>\',forbid_dtd=True).text, ET.fromstring(\'<a></a>\',forbid_dtd=True).get(\'x\'), ET.fromstring(\'<a></a>\',forbid_dtd=True).text is None, ET.fromstring(\'<a></a>\',forbid_dtd=True).get(\'x\') is None)\nprint(EL.fromstring(\'<a><b/>tail</a>\',forbid_dtd=True).tag, EL.fromstring(\'<a><b/>tail</a>\',forbid_dtd=True).text, EL.fromstring(\'<a><b/>tail</a>\',forbid_dtd=True).get(\'missing\'), EL.fromstring(\'<a><b/>tail</a>\',forbid_dtd=True).text is None, EL.fromstring(\'<a><b/>tail</a>\',forbid_dtd=True).get(\'missing\') is None)\nprint(p(\'\\r\\n <root id=\\\'a\\r\\n\\tb\\\' q="\\\'" >Ё🦀<c/>tail</root >\\r\\n\').tag, p(\'\\r\\n <root id=\\\'a\\r\\n\\tb\\\' q="\\\'" >Ё🦀<c/>tail</root >\\r\\n\').text, p(\'\\r\\n <root id=\\\'a\\r\\n\\tb\\\' q="\\\'" >Ё🦀<c/>tail</root >\\r\\n\').get(\'id\'), p(\'\\r\\n <root id=\\\'a\\r\\n\\tb\\\' q="\\\'" >Ё🦀<c/>tail</root >\\r\\n\').text is None, p(\'\\r\\n <root id=\\\'a\\r\\n\\tb\\\' q="\\\'" >Ё🦀<c/>tail</root >\\r\\n\').get(\'id\') is None)\nprint(defusedxml.ElementTree.fromstring("<x k=\'\'>\\n\\r</x>",forbid_dtd=True).tag, defusedxml.ElementTree.fromstring("<x k=\'\'>\\n\\r</x>",forbid_dtd=True).text, defusedxml.ElementTree.fromstring("<x k=\'\'>\\n\\r</x>",forbid_dtd=True).get(\'k\'), defusedxml.ElementTree.fromstring("<x k=\'\'>\\n\\r</x>",forbid_dtd=True).text is None, defusedxml.ElementTree.fromstring("<x k=\'\'>\\n\\r</x>",forbid_dtd=True).get(\'k\') is None)\nprint(ET.fromstring("<a><b q=\'v\'>text</b></a>",forbid_dtd=True).tag, ET.fromstring("<a><b q=\'v\'>text</b></a>",forbid_dtd=True).text, ET.fromstring("<a><b q=\'v\'>text</b></a>",forbid_dtd=True).get(\'q\'), ET.fromstring("<a><b q=\'v\'>text</b></a>",forbid_dtd=True).text is None, ET.fromstring("<a><b q=\'v\'>text</b></a>",forbid_dtd=True).get(\'q\') is None)\nprint(EL.fromstring("<a v=\'x>y\' />").tag, EL.fromstring("<a v=\'x>y\' />").text, EL.fromstring("<a v=\'x>y\' />").get(\'v\'), EL.fromstring("<a v=\'x>y\' />").text is None, EL.fromstring("<a v=\'x>y\' />").get(\'v\') is None)\nprint(p(\'<a><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></a>\',forbid_dtd=True).tag, p(\'<a><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></a>\',forbid_dtd=True).text, p(\'<a><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></a>\',forbid_dtd=True).get(\'none\'), p(\'<a><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></a>\',forbid_dtd=True).text is None, p(\'<a><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x><x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></x></a>\',forbid_dtd=True).get(\'none\') is None)\nprint(defusedxml.ElementTree.fromstring(\'<a k0="v0" k1="v1" k2="v2" k3="v3" k4="v4" k5="v5" k6="v6" k7="v7" k8="v8" k9="v9" k10="v10" k11="v11" k12="v12" k13="v13" k14="v14" k15="v15" k16="v16" k17="v17" k18="v18" k19="v19" k20="v20" k21="v21" k22="v22" k23="v23" k24="v24" k25="v25" k26="v26" k27="v27" k28="v28" k29="v29" k30="v30" k31="v31"/>\',forbid_dtd=True).tag, defusedxml.ElementTree.fromstring(\'<a k0="v0" k1="v1" k2="v2" k3="v3" k4="v4" k5="v5" k6="v6" k7="v7" k8="v8" k9="v9" k10="v10" k11="v11" k12="v12" k13="v13" k14="v14" k15="v15" k16="v16" k17="v17" k18="v18" k19="v19" k20="v20" k21="v21" k22="v22" k23="v23" k24="v24" k25="v25" k26="v26" k27="v27" k28="v28" k29="v29" k30="v30" k31="v31"/>\',forbid_dtd=True).text, defusedxml.ElementTree.fromstring(\'<a k0="v0" k1="v1" k2="v2" k3="v3" k4="v4" k5="v5" k6="v6" k7="v7" k8="v8" k9="v9" k10="v10" k11="v11" k12="v12" k13="v13" k14="v14" k15="v15" k16="v16" k17="v17" k18="v18" k19="v19" k20="v20" k21="v21" k22="v22" k23="v23" k24="v24" k25="v25" k26="v26" k27="v27" k28="v28" k29="v29" k30="v30" k31="v31"/>\',forbid_dtd=True).get(\'k31\'), defusedxml.ElementTree.fromstring(\'<a k0="v0" k1="v1" k2="v2" k3="v3" k4="v4" k5="v5" k6="v6" k7="v7" k8="v8" k9="v9" k10="v10" k11="v11" k12="v12" k13="v13" k14="v14" k15="v15" k16="v16" k17="v17" k18="v18" k19="v19" k20="v20" k21="v21" k22="v22" k23="v23" k24="v24" k25="v25" k26="v26" k27="v27" k28="v28" k29="v29" k30="v30" k31="v31"/>\',forbid_dtd=True).text is None, defusedxml.ElementTree.fromstring(\'<a k0="v0" k1="v1" k2="v2" k3="v3" k4="v4" k5="v5" k6="v6" k7="v7" k8="v8" k9="v9" k10="v10" k11="v11" k12="v12" k13="v13" k14="v14" k15="v15" k16="v16" k17="v17" k18="v18" k19="v19" k20="v20" k21="v21" k22="v22" k23="v23" k24="v24" k25="v25" k26="v26" k27="v27" k28="v28" k29="v29" k30="v30" k31="v31"/>\',forbid_dtd=True).get(\'k31\') is None)\nprint(ET.fromstring(\'<a kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk="hello"/>\').tag, ET.fromstring(\'<a kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk="hello"/>\').text, ET.fromstring(\'<a kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk="hello"/>\').get(\'kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk\'), ET.fromstring(\'<a kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk="hello"/>\').text is None, ET.fromstring(\'<a kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk="hello"/>\').get(\'kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk\') is None)\nprint(EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).tag, EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).text, EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).get(\'xmlns_\'), EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).text is None, EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).get(\'xmlns_\') is None)\nprint(bool(EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).text), EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).get(\'xmlns_\') == \'\', EL.fromstring(\'\\t<_\\rxmlns_\\t=\\n\\\' ] ]> \\\' _ = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\tx0 = \\\'> >\\\'\\tx-x = \\\'\\ufeff\\\'>\\\'"</_ >\\r\',forbid_dtd=True).text != \'none\')\nprint(p(\'\\n <A A="> >" xmlns_ = "> >" >\\ud7ff\\ue000�\\U0010ffff<x-x\\ra\\t=\\n"Русский🦀é"\\r_9 = \\\'> >\\\'\\tA\\t=\\n""\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "\\u2028\\u2029\\x85\\x7f"\\r\\n/>é<_ a\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\\'\\t/><_9 x-x="é" >\\t\\n\\r\\r\\n</_9\\n>\\t\\n\\r\\r\\n</A >\',forbid_dtd=True).tag, p(\'\\n <A A="> >" xmlns_ = "> >" >\\ud7ff\\ue000�\\U0010ffff<x-x\\ra\\t=\\n"Русский🦀é"\\r_9 = \\\'> >\\\'\\tA\\t=\\n""\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "\\u2028\\u2029\\x85\\x7f"\\r\\n/>é<_ a\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\\'\\t/><_9 x-x="é" >\\t\\n\\r\\r\\n</_9\\n>\\t\\n\\r\\r\\n</A >\',forbid_dtd=True).text, p(\'\\n <A A="> >" xmlns_ = "> >" >\\ud7ff\\ue000�\\U0010ffff<x-x\\ra\\t=\\n"Русский🦀é"\\r_9 = \\\'> >\\\'\\tA\\t=\\n""\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "\\u2028\\u2029\\x85\\x7f"\\r\\n/>é<_ a\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\\'\\t/><_9 x-x="é" >\\t\\n\\r\\r\\n</_9\\n>\\t\\n\\r\\r\\n</A >\',forbid_dtd=True).get(\'A\'), p(\'\\n <A A="> >" xmlns_ = "> >" >\\ud7ff\\ue000�\\U0010ffff<x-x\\ra\\t=\\n"Русский🦀é"\\r_9 = \\\'> >\\\'\\tA\\t=\\n""\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "\\u2028\\u2029\\x85\\x7f"\\r\\n/>é<_ a\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\\'\\t/><_9 x-x="é" >\\t\\n\\r\\r\\n</_9\\n>\\t\\n\\r\\r\\n</A >\',forbid_dtd=True).text is None, p(\'\\n <A A="> >" xmlns_ = "> >" >\\ud7ff\\ue000�\\U0010ffff<x-x\\ra\\t=\\n"Русский🦀é"\\r_9 = \\\'> >\\\'\\tA\\t=\\n""\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "\\u2028\\u2029\\x85\\x7f"\\r\\n/>é<_ a\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\\'\\t/><_9 x-x="é" >\\t\\n\\r\\r\\n</_9\\n>\\t\\n\\r\\r\\n</A >\',forbid_dtd=True).get(\'A\') is None)\nprint(defusedxml.ElementTree.fromstring(\'\\t<A\\tx-x = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\r\\n>\\\'"<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t_9\\t=\\n\\\'x\\r\\ny\\\' >\\ufeff<x-x a = "> >"\\r\\n>é<name\\r\\n/>x\\r\\ny<A\\rx-x = \\\'q"\\\' x0 = \\\'\\u2028\\u2029\\x85\\x7f\\\' name\\t=\\n"\\\'q">Русский🦀é</A\\n> ] ]> <_9\\r\\nx0 = "\\ud7ff\\ue000�\\U0010ffff" xmlns_\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r_9\\t=\\n"> >" >\\ufeff</_9\\n> ] ]> </x-x\\n>\\\'"<_/>\\u2028\\u2029\\x85\\x7f<a>\\u2028\\u2029\\x85\\x7f<name\\r\\nA = \\\' ] ]> \\\'\\t_9 = "\\\'q"\\r\\n>\\ufeff</name>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\n_\\t=\\n\\\'\\\'\\r\\na\\t=\\n"\\ufeff" />\\\'"<A\\tx0 = "é" x-x = " "></A >\\t\\n\\r\\r\\n</a> ] ]> </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>é</A>\\r\').tag, defusedxml.ElementTree.fromstring(\'\\t<A\\tx-x = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\r\\n>\\\'"<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t_9\\t=\\n\\\'x\\r\\ny\\\' >\\ufeff<x-x a = "> >"\\r\\n>é<name\\r\\n/>x\\r\\ny<A\\rx-x = \\\'q"\\\' x0 = \\\'\\u2028\\u2029\\x85\\x7f\\\' name\\t=\\n"\\\'q">Русский🦀é</A\\n> ] ]> <_9\\r\\nx0 = "\\ud7ff\\ue000�\\U0010ffff" xmlns_\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r_9\\t=\\n"> >" >\\ufeff</_9\\n> ] ]> </x-x\\n>\\\'"<_/>\\u2028\\u2029\\x85\\x7f<a>\\u2028\\u2029\\x85\\x7f<name\\r\\nA = \\\' ] ]> \\\'\\t_9 = "\\\'q"\\r\\n>\\ufeff</name>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\n_\\t=\\n\\\'\\\'\\r\\na\\t=\\n"\\ufeff" />\\\'"<A\\tx0 = "é" x-x = " "></A >\\t\\n\\r\\r\\n</a> ] ]> </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>é</A>\\r\').text, defusedxml.ElementTree.fromstring(\'\\t<A\\tx-x = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\r\\n>\\\'"<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t_9\\t=\\n\\\'x\\r\\ny\\\' >\\ufeff<x-x a = "> >"\\r\\n>é<name\\r\\n/>x\\r\\ny<A\\rx-x = \\\'q"\\\' x0 = \\\'\\u2028\\u2029\\x85\\x7f\\\' name\\t=\\n"\\\'q">Русский🦀é</A\\n> ] ]> <_9\\r\\nx0 = "\\ud7ff\\ue000�\\U0010ffff" xmlns_\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r_9\\t=\\n"> >" >\\ufeff</_9\\n> ] ]> </x-x\\n>\\\'"<_/>\\u2028\\u2029\\x85\\x7f<a>\\u2028\\u2029\\x85\\x7f<name\\r\\nA = \\\' ] ]> \\\'\\t_9 = "\\\'q"\\r\\n>\\ufeff</name>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\n_\\t=\\n\\\'\\\'\\r\\na\\t=\\n"\\ufeff" />\\\'"<A\\tx0 = "é" x-x = " "></A >\\t\\n\\r\\r\\n</a> ] ]> </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>é</A>\\r\').get(\'missing\'), defusedxml.ElementTree.fromstring(\'\\t<A\\tx-x = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\r\\n>\\\'"<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t_9\\t=\\n\\\'x\\r\\ny\\\' >\\ufeff<x-x a = "> >"\\r\\n>é<name\\r\\n/>x\\r\\ny<A\\rx-x = \\\'q"\\\' x0 = \\\'\\u2028\\u2029\\x85\\x7f\\\' name\\t=\\n"\\\'q">Русский🦀é</A\\n> ] ]> <_9\\r\\nx0 = "\\ud7ff\\ue000�\\U0010ffff" xmlns_\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r_9\\t=\\n"> >" >\\ufeff</_9\\n> ] ]> </x-x\\n>\\\'"<_/>\\u2028\\u2029\\x85\\x7f<a>\\u2028\\u2029\\x85\\x7f<name\\r\\nA = \\\' ] ]> \\\'\\t_9 = "\\\'q"\\r\\n>\\ufeff</name>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\n_\\t=\\n\\\'\\\'\\r\\na\\t=\\n"\\ufeff" />\\\'"<A\\tx0 = "é" x-x = " "></A >\\t\\n\\r\\r\\n</a> ] ]> </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>é</A>\\r\').text is None, defusedxml.ElementTree.fromstring(\'\\t<A\\tx-x = \\\'\\u2028\\u2029\\x85\\x7f\\\'\\r\\n>\\\'"<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t_9\\t=\\n\\\'x\\r\\ny\\\' >\\ufeff<x-x a = "> >"\\r\\n>é<name\\r\\n/>x\\r\\ny<A\\rx-x = \\\'q"\\\' x0 = \\\'\\u2028\\u2029\\x85\\x7f\\\' name\\t=\\n"\\\'q">Русский🦀é</A\\n> ] ]> <_9\\r\\nx0 = "\\ud7ff\\ue000�\\U0010ffff" xmlns_\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r_9\\t=\\n"> >" >\\ufeff</_9\\n> ] ]> </x-x\\n>\\\'"<_/>\\u2028\\u2029\\x85\\x7f<a>\\u2028\\u2029\\x85\\x7f<name\\r\\nA = \\\' ] ]> \\\'\\t_9 = "\\\'q"\\r\\n>\\ufeff</name>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\n_\\t=\\n\\\'\\\'\\r\\na\\t=\\n"\\ufeff" />\\\'"<A\\tx0 = "é" x-x = " "></A >\\t\\n\\r\\r\\n</a> ] ]> </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>é</A>\\r\').get(\'missing\') is None)\nprint(ET.fromstring(\'\\t<x0\\tA=\\\'> >\\\'\\r_9\\t=\\n\\\'\\\' x-x = "\\\'q"\\r\\n>\\\'"</x0>\',forbid_dtd=True).tag, ET.fromstring(\'\\t<x0\\tA=\\\'> >\\\'\\r_9\\t=\\n\\\'\\\' x-x = "\\\'q"\\r\\n>\\\'"</x0>\',forbid_dtd=True).text, ET.fromstring(\'\\t<x0\\tA=\\\'> >\\\'\\r_9\\t=\\n\\\'\\\' x-x = "\\\'q"\\r\\n>\\\'"</x0>\',forbid_dtd=True).get(\'missing\'), ET.fromstring(\'\\t<x0\\tA=\\\'> >\\\'\\r_9\\t=\\n\\\'\\\' x-x = "\\\'q"\\r\\n>\\\'"</x0>\',forbid_dtd=True).text is None, ET.fromstring(\'\\t<x0\\tA=\\\'> >\\\'\\r_9\\t=\\n\\\'\\\' x-x = "\\\'q"\\r\\n>\\\'"</x0>\',forbid_dtd=True).get(\'missing\') is None)\nprint(EL.fromstring(\'<x0\\r\\nxmlns_ = "\\t\\n\\r\\r\\n"\\ta\\t=\\n\\\'é\\\'\\r_\\t=\\n"\\u2028\\u2029\\x85\\x7f"\\r\\n>é<name\\r\\n_9 = \\\'x\\r\\ny\\\'\\txmlns_\\t=\\n\\\'\\ufeff\\\' x-x=\\\'\\ufeff\\\'>\\ufeff</name\\n>\\\'"<_9 A="x\\r\\ny" zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n\\\' ] ]> \\\'\\rname = "\\t\\n\\r\\r\\n"\\t/>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\nxmlns_=\\\'\\t\\n\\r\\r\\n\\\'\\r\\n>é</zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\n> </x0 >\\r\',forbid_dtd=True).tag, EL.fromstring(\'<x0\\r\\nxmlns_ = "\\t\\n\\r\\r\\n"\\ta\\t=\\n\\\'é\\\'\\r_\\t=\\n"\\u2028\\u2029\\x85\\x7f"\\r\\n>é<name\\r\\n_9 = \\\'x\\r\\ny\\\'\\txmlns_\\t=\\n\\\'\\ufeff\\\' x-x=\\\'\\ufeff\\\'>\\ufeff</name\\n>\\\'"<_9 A="x\\r\\ny" zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n\\\' ] ]> \\\'\\rname = "\\t\\n\\r\\r\\n"\\t/>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\nxmlns_=\\\'\\t\\n\\r\\r\\n\\\'\\r\\n>é</zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\n> </x0 >\\r\',forbid_dtd=True).text, EL.fromstring(\'<x0\\r\\nxmlns_ = "\\t\\n\\r\\r\\n"\\ta\\t=\\n\\\'é\\\'\\r_\\t=\\n"\\u2028\\u2029\\x85\\x7f"\\r\\n>é<name\\r\\n_9 = \\\'x\\r\\ny\\\'\\txmlns_\\t=\\n\\\'\\ufeff\\\' x-x=\\\'\\ufeff\\\'>\\ufeff</name\\n>\\\'"<_9 A="x\\r\\ny" zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n\\\' ] ]> \\\'\\rname = "\\t\\n\\r\\r\\n"\\t/>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\nxmlns_=\\\'\\t\\n\\r\\r\\n\\\'\\r\\n>é</zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\n> </x0 >\\r\',forbid_dtd=True).get(\'a\'), EL.fromstring(\'<x0\\r\\nxmlns_ = "\\t\\n\\r\\r\\n"\\ta\\t=\\n\\\'é\\\'\\r_\\t=\\n"\\u2028\\u2029\\x85\\x7f"\\r\\n>é<name\\r\\n_9 = \\\'x\\r\\ny\\\'\\txmlns_\\t=\\n\\\'\\ufeff\\\' x-x=\\\'\\ufeff\\\'>\\ufeff</name\\n>\\\'"<_9 A="x\\r\\ny" zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n\\\' ] ]> \\\'\\rname = "\\t\\n\\r\\r\\n"\\t/>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\nxmlns_=\\\'\\t\\n\\r\\r\\n\\\'\\r\\n>é</zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\n> </x0 >\\r\',forbid_dtd=True).text is None, EL.fromstring(\'<x0\\r\\nxmlns_ = "\\t\\n\\r\\r\\n"\\ta\\t=\\n\\\'é\\\'\\r_\\t=\\n"\\u2028\\u2029\\x85\\x7f"\\r\\n>é<name\\r\\n_9 = \\\'x\\r\\ny\\\'\\txmlns_\\t=\\n\\\'\\ufeff\\\' x-x=\\\'\\ufeff\\\'>\\ufeff</name\\n>\\\'"<_9 A="x\\r\\ny" zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n\\\' ] ]> \\\'\\rname = "\\t\\n\\r\\r\\n"\\t/>\\u2028\\u2029\\x85\\x7f<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\r\\nxmlns_=\\\'\\t\\n\\r\\r\\n\\\'\\r\\n>é</zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\n> </x0 >\\r\',forbid_dtd=True).get(\'a\') is None)\nprint(p(\'\\n <_9\\r\\nx0="> >"\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\r\\n_\\t=\\n\\\'é\\\'>é<_\\r\\n></_>> ><xmlns_>\\ufeff<_9>\\\'"<_\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'Русский🦀é\\\' >\\u2028\\u2029\\x85\\x7f</_ > ] ]> <xmlns_\\r\\nx-x\\t=\\n\\\'x\\r\\ny\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' \\\'\\rA="Русский🦀é" xmlns_ = "">\\ufeff</xmlns_\\n> </_9 ></xmlns_>\\u2028\\u2029\\x85\\x7f<x0\\r\\nA\\t=\\n"\\u2028\\u2029\\x85\\x7f">> ><xmlns_\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' ] ]> \\\'\\r\\n_ = "Русский🦀é"\\rA\\t=\\n"é" >\\ufeff<xmlns_\\r\\na\\t=\\n\\\'q"\\\'\\r\\n>\\u2028\\u2029\\x85\\x7f</xmlns_\\n>Русский🦀é<_\\r\\n></_\\n>\\t\\n\\r\\r\\n</xmlns_\\n> ] ]> <a x0\\t=\\n"x\\r\\ny" > </a >\\\'"</x0 >\\\'"</_9 >\\n \').tag, p(\'\\n <_9\\r\\nx0="> >"\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\r\\n_\\t=\\n\\\'é\\\'>é<_\\r\\n></_>> ><xmlns_>\\ufeff<_9>\\\'"<_\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'Русский🦀é\\\' >\\u2028\\u2029\\x85\\x7f</_ > ] ]> <xmlns_\\r\\nx-x\\t=\\n\\\'x\\r\\ny\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' \\\'\\rA="Русский🦀é" xmlns_ = "">\\ufeff</xmlns_\\n> </_9 ></xmlns_>\\u2028\\u2029\\x85\\x7f<x0\\r\\nA\\t=\\n"\\u2028\\u2029\\x85\\x7f">> ><xmlns_\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' ] ]> \\\'\\r\\n_ = "Русский🦀é"\\rA\\t=\\n"é" >\\ufeff<xmlns_\\r\\na\\t=\\n\\\'q"\\\'\\r\\n>\\u2028\\u2029\\x85\\x7f</xmlns_\\n>Русский🦀é<_\\r\\n></_\\n>\\t\\n\\r\\r\\n</xmlns_\\n> ] ]> <a x0\\t=\\n"x\\r\\ny" > </a >\\\'"</x0 >\\\'"</_9 >\\n \').text, p(\'\\n <_9\\r\\nx0="> >"\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\r\\n_\\t=\\n\\\'é\\\'>é<_\\r\\n></_>> ><xmlns_>\\ufeff<_9>\\\'"<_\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'Русский🦀é\\\' >\\u2028\\u2029\\x85\\x7f</_ > ] ]> <xmlns_\\r\\nx-x\\t=\\n\\\'x\\r\\ny\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' \\\'\\rA="Русский🦀é" xmlns_ = "">\\ufeff</xmlns_\\n> </_9 ></xmlns_>\\u2028\\u2029\\x85\\x7f<x0\\r\\nA\\t=\\n"\\u2028\\u2029\\x85\\x7f">> ><xmlns_\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' ] ]> \\\'\\r\\n_ = "Русский🦀é"\\rA\\t=\\n"é" >\\ufeff<xmlns_\\r\\na\\t=\\n\\\'q"\\\'\\r\\n>\\u2028\\u2029\\x85\\x7f</xmlns_\\n>Русский🦀é<_\\r\\n></_\\n>\\t\\n\\r\\r\\n</xmlns_\\n> ] ]> <a x0\\t=\\n"x\\r\\ny" > </a >\\\'"</x0 >\\\'"</_9 >\\n \').get(\'missing\'), p(\'\\n <_9\\r\\nx0="> >"\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\r\\n_\\t=\\n\\\'é\\\'>é<_\\r\\n></_>> ><xmlns_>\\ufeff<_9>\\\'"<_\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'Русский🦀é\\\' >\\u2028\\u2029\\x85\\x7f</_ > ] ]> <xmlns_\\r\\nx-x\\t=\\n\\\'x\\r\\ny\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' \\\'\\rA="Русский🦀é" xmlns_ = "">\\ufeff</xmlns_\\n> </_9 ></xmlns_>\\u2028\\u2029\\x85\\x7f<x0\\r\\nA\\t=\\n"\\u2028\\u2029\\x85\\x7f">> ><xmlns_\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' ] ]> \\\'\\r\\n_ = "Русский🦀é"\\rA\\t=\\n"é" >\\ufeff<xmlns_\\r\\na\\t=\\n\\\'q"\\\'\\r\\n>\\u2028\\u2029\\x85\\x7f</xmlns_\\n>Русский🦀é<_\\r\\n></_\\n>\\t\\n\\r\\r\\n</xmlns_\\n> ] ]> <a x0\\t=\\n"x\\r\\ny" > </a >\\\'"</x0 >\\\'"</_9 >\\n \').text is None, p(\'\\n <_9\\r\\nx0="> >"\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\r\\n_\\t=\\n\\\'é\\\'>é<_\\r\\n></_>> ><xmlns_>\\ufeff<_9>\\\'"<_\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'Русский🦀é\\\' >\\u2028\\u2029\\x85\\x7f</_ > ] ]> <xmlns_\\r\\nx-x\\t=\\n\\\'x\\r\\ny\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' \\\'\\rA="Русский🦀é" xmlns_ = "">\\ufeff</xmlns_\\n> </_9 ></xmlns_>\\u2028\\u2029\\x85\\x7f<x0\\r\\nA\\t=\\n"\\u2028\\u2029\\x85\\x7f">> ><xmlns_\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = \\\' ] ]> \\\'\\r\\n_ = "Русский🦀é"\\rA\\t=\\n"é" >\\ufeff<xmlns_\\r\\na\\t=\\n\\\'q"\\\'\\r\\n>\\u2028\\u2029\\x85\\x7f</xmlns_\\n>Русский🦀é<_\\r\\n></_\\n>\\t\\n\\r\\r\\n</xmlns_\\n> ] ]> <a x0\\t=\\n"x\\r\\ny" > </a >\\\'"</x0 >\\\'"</_9 >\\n \').get(\'missing\') is None)\nprint(defusedxml.ElementTree.fromstring(\'\\r\\n<a x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\t_9="\\ufeff"\\r\\nx-x\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"> <x0>Русский🦀é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz > </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz >\\\'"</x0 ><A\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "Русский🦀é" name=" " >é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\txmlns_\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'>> ></zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>> ><x0\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\u2028\\u2029\\x85\\x7f\\\'>\\ufeff</x0>x\\r\\ny<xmlns_\\r_9\\t=\\n\\\'\\\'>\\t\\n\\r\\r\\n<A\\r\\nA = \\\'\\\' > ] ]> </A\\n>\\ufeff</xmlns_>\\ud7ff\\ue000�\\U0010ffff</A\\n>\\t\\n\\r\\r\\n<name\\ta = "> >"\\r\\nx0\\t=\\n\\\'Русский🦀é\\\' />\\t\\n\\r\\r\\n</a>\\n \',forbid_dtd=True).tag, defusedxml.ElementTree.fromstring(\'\\r\\n<a x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\t_9="\\ufeff"\\r\\nx-x\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"> <x0>Русский🦀é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz > </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz >\\\'"</x0 ><A\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "Русский🦀é" name=" " >é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\txmlns_\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'>> ></zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>> ><x0\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\u2028\\u2029\\x85\\x7f\\\'>\\ufeff</x0>x\\r\\ny<xmlns_\\r_9\\t=\\n\\\'\\\'>\\t\\n\\r\\r\\n<A\\r\\nA = \\\'\\\' > ] ]> </A\\n>\\ufeff</xmlns_>\\ud7ff\\ue000�\\U0010ffff</A\\n>\\t\\n\\r\\r\\n<name\\ta = "> >"\\r\\nx0\\t=\\n\\\'Русский🦀é\\\' />\\t\\n\\r\\r\\n</a>\\n \',forbid_dtd=True).text, defusedxml.ElementTree.fromstring(\'\\r\\n<a x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\t_9="\\ufeff"\\r\\nx-x\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"> <x0>Русский🦀é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz > </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz >\\\'"</x0 ><A\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "Русский🦀é" name=" " >é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\txmlns_\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'>> ></zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>> ><x0\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\u2028\\u2029\\x85\\x7f\\\'>\\ufeff</x0>x\\r\\ny<xmlns_\\r_9\\t=\\n\\\'\\\'>\\t\\n\\r\\r\\n<A\\r\\nA = \\\'\\\' > ] ]> </A\\n>\\ufeff</xmlns_>\\ud7ff\\ue000�\\U0010ffff</A\\n>\\t\\n\\r\\r\\n<name\\ta = "> >"\\r\\nx0\\t=\\n\\\'Русский🦀é\\\' />\\t\\n\\r\\r\\n</a>\\n \',forbid_dtd=True).get(\'x0\'), defusedxml.ElementTree.fromstring(\'\\r\\n<a x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\t_9="\\ufeff"\\r\\nx-x\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"> <x0>Русский🦀é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz > </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz >\\\'"</x0 ><A\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "Русский🦀é" name=" " >é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\txmlns_\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'>> ></zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>> ><x0\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\u2028\\u2029\\x85\\x7f\\\'>\\ufeff</x0>x\\r\\ny<xmlns_\\r_9\\t=\\n\\\'\\\'>\\t\\n\\r\\r\\n<A\\r\\nA = \\\'\\\' > ] ]> </A\\n>\\ufeff</xmlns_>\\ud7ff\\ue000�\\U0010ffff</A\\n>\\t\\n\\r\\r\\n<name\\ta = "> >"\\r\\nx0\\t=\\n\\\'Русский🦀é\\\' />\\t\\n\\r\\r\\n</a>\\n \',forbid_dtd=True).text is None, defusedxml.ElementTree.fromstring(\'\\r\\n<a x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\t_9="\\ufeff"\\r\\nx-x\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"> <x0>Русский🦀é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz > </zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz >\\\'"</x0 ><A\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz = "Русский🦀é" name=" " >é<zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\txmlns_\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\rx-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'>> ></zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz>> ><x0\\r\\nzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\'\\u2028\\u2029\\x85\\x7f\\\'>\\ufeff</x0>x\\r\\ny<xmlns_\\r_9\\t=\\n\\\'\\\'>\\t\\n\\r\\r\\n<A\\r\\nA = \\\'\\\' > ] ]> </A\\n>\\ufeff</xmlns_>\\ud7ff\\ue000�\\U0010ffff</A\\n>\\t\\n\\r\\r\\n<name\\ta = "> >"\\r\\nx0\\t=\\n\\\'Русский🦀é\\\' />\\t\\n\\r\\r\\n</a>\\n \',forbid_dtd=True).get(\'x0\') is None)\nprint(ET.fromstring(\'\\n <_9 zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"x\\r\\ny"\\ra=\\\'\\u2028\\u2029\\x85\\x7f\\\' />\\n \',forbid_dtd=True).tag, ET.fromstring(\'\\n <_9 zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"x\\r\\ny"\\ra=\\\'\\u2028\\u2029\\x85\\x7f\\\' />\\n \',forbid_dtd=True).text, ET.fromstring(\'\\n <_9 zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"x\\r\\ny"\\ra=\\\'\\u2028\\u2029\\x85\\x7f\\\' />\\n \',forbid_dtd=True).get(\'missing\'), ET.fromstring(\'\\n <_9 zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"x\\r\\ny"\\ra=\\\'\\u2028\\u2029\\x85\\x7f\\\' />\\n \',forbid_dtd=True).text is None, ET.fromstring(\'\\n <_9 zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"x\\r\\ny"\\ra=\\\'\\u2028\\u2029\\x85\\x7f\\\' />\\n \',forbid_dtd=True).get(\'missing\') is None)\nprint(EL.fromstring(\'\\n <name\\rA=" "\\r\\nx0 = \\\'> >\\\'\\t_="\\ufeff"\\rname = \\\'x\\r\\ny\\\'>\\u2028\\u2029\\x85\\x7f<a/><name/>x\\r\\ny<_9\\t_9 = "\\ufeff"\\r\\n>\\u2028\\u2029\\x85\\x7f</_9\\n>\\ud7ff\\ue000�\\U0010ffff</name >\\r\').tag, EL.fromstring(\'\\n <name\\rA=" "\\r\\nx0 = \\\'> >\\\'\\t_="\\ufeff"\\rname = \\\'x\\r\\ny\\\'>\\u2028\\u2029\\x85\\x7f<a/><name/>x\\r\\ny<_9\\t_9 = "\\ufeff"\\r\\n>\\u2028\\u2029\\x85\\x7f</_9\\n>\\ud7ff\\ue000�\\U0010ffff</name >\\r\').text, EL.fromstring(\'\\n <name\\rA=" "\\r\\nx0 = \\\'> >\\\'\\t_="\\ufeff"\\rname = \\\'x\\r\\ny\\\'>\\u2028\\u2029\\x85\\x7f<a/><name/>x\\r\\ny<_9\\t_9 = "\\ufeff"\\r\\n>\\u2028\\u2029\\x85\\x7f</_9\\n>\\ud7ff\\ue000�\\U0010ffff</name >\\r\').get(\'missing\'), EL.fromstring(\'\\n <name\\rA=" "\\r\\nx0 = \\\'> >\\\'\\t_="\\ufeff"\\rname = \\\'x\\r\\ny\\\'>\\u2028\\u2029\\x85\\x7f<a/><name/>x\\r\\ny<_9\\t_9 = "\\ufeff"\\r\\n>\\u2028\\u2029\\x85\\x7f</_9\\n>\\ud7ff\\ue000�\\U0010ffff</name >\\r\').text is None, EL.fromstring(\'\\n <name\\rA=" "\\r\\nx0 = \\\'> >\\\'\\t_="\\ufeff"\\rname = \\\'x\\r\\ny\\\'>\\u2028\\u2029\\x85\\x7f<a/><name/>x\\r\\ny<_9\\t_9 = "\\ufeff"\\r\\n>\\u2028\\u2029\\x85\\x7f</_9\\n>\\ud7ff\\ue000�\\U0010ffff</name >\\r\').get(\'missing\') is None)\nprint(p(\'\\t<xmlns_\\ra="\\t\\n\\r\\r\\n"\\tname=\\\'é\\\'\\rx-x="\\\'q"\\rx0=\\\' \\\'\\r\\n>\\\'"</xmlns_>\\n \',forbid_dtd=True).tag, p(\'\\t<xmlns_\\ra="\\t\\n\\r\\r\\n"\\tname=\\\'é\\\'\\rx-x="\\\'q"\\rx0=\\\' \\\'\\r\\n>\\\'"</xmlns_>\\n \',forbid_dtd=True).text, p(\'\\t<xmlns_\\ra="\\t\\n\\r\\r\\n"\\tname=\\\'é\\\'\\rx-x="\\\'q"\\rx0=\\\' \\\'\\r\\n>\\\'"</xmlns_>\\n \',forbid_dtd=True).get(\'x-x\'), p(\'\\t<xmlns_\\ra="\\t\\n\\r\\r\\n"\\tname=\\\'é\\\'\\rx-x="\\\'q"\\rx0=\\\' \\\'\\r\\n>\\\'"</xmlns_>\\n \',forbid_dtd=True).text is None, p(\'\\t<xmlns_\\ra="\\t\\n\\r\\r\\n"\\tname=\\\'é\\\'\\rx-x="\\\'q"\\rx0=\\\' \\\'\\r\\n>\\\'"</xmlns_>\\n \',forbid_dtd=True).get(\'x-x\') is None)\nprint(defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).tag, defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).text, defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).get(\'missing\'), defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).text is None, defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).get(\'missing\') is None)\nprint(bool(defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).text), defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).get(\'missing\') == \'\', defusedxml.ElementTree.fromstring(\'\\r\\n<xmlns_\\rzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz\\t=\\n"\\\'q"\\t_9\\t=\\n\\\'é\\\'\\r\\nname=" ] ]> "\\r\\na=\\\' \\\'\\r\\n> ] ]> <A x-x = \\\'\\ud7ff\\ue000�\\U0010ffff\\\'\\rname = " "\\tA=\\\' ] ]> \\\'\\r\\n>Русский🦀é<A\\r_9 = \\\'\\t\\n\\r\\r\\n\\\'\\tx0 = "\\\'q"\\r\\n>\\ud7ff\\ue000�\\U0010ffff</A\\n>é</A >x\\r\\ny<_9 >> ><xmlns_\\rxmlns_ = "\\t\\n\\r\\r\\n"\\ra = "> >"\\r_="\\t\\n\\r\\r\\n">\\t\\n\\r\\r\\n<name xmlns_ = "é"\\r\\na=" " A = "\\ud7ff\\ue000�\\U0010ffff" >x\\r\\ny</name\\n>\\ud7ff\\ue000�\\U0010ffff<x-x> </x-x >\\t\\n\\r\\r\\n<xmlns_\\r\\nxmlns_ = \\\'Русский🦀é\\\'\\r\\nA\\t=\\n" ] ]> " _9 = "\\ufeff" name = "x\\r\\ny"\\t/>> ></xmlns_\\n>Русский🦀é</_9 > </xmlns_>\\r\',forbid_dtd=True).text != \'none\')\nprint(ET.fromstring(\'<A\\r_9="\\t\\n\\r\\r\\n" a = \\\'é\\\'\\rA\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\' \\\'>x\\r\\ny</A>\\n \').tag, ET.fromstring(\'<A\\r_9="\\t\\n\\r\\r\\n" a = \\\'é\\\'\\rA\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\' \\\'>x\\r\\ny</A>\\n \').text, ET.fromstring(\'<A\\r_9="\\t\\n\\r\\r\\n" a = \\\'é\\\'\\rA\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\' \\\'>x\\r\\ny</A>\\n \').get(\'_9\'), ET.fromstring(\'<A\\r_9="\\t\\n\\r\\r\\n" a = \\\'é\\\'\\rA\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\' \\\'>x\\r\\ny</A>\\n \').text is None, ET.fromstring(\'<A\\r_9="\\t\\n\\r\\r\\n" a = \\\'é\\\'\\rA\\t=\\n\\\'\\t\\n\\r\\r\\n\\\'\\tzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz=\\\' \\\'>x\\r\\ny</A>\\n \').get(\'_9\') is None)\nprint(EL.fromstring(\'<_\\r\\nx0\\t=\\n\\\' ] ]> \\\'\\tname\\t=\\n\\\' \\\'>\\u2028\\u2029\\x85\\x7f<_\\r\\nx-x\\t=\\n\\\'\\u2028\\u2029\\x85\\x7f\\\'\\t_9=\\\' \\\'\\tx0=\\\'x\\r\\ny\\\'> ] ]> <x-x\\ta=\\\' \\\'\\r_9="> >"> ] ]> <xmlns_\\r\\na=\\\'\\t\\n\\r\\r\\n\\\' > </xmlns_\\n> ] ]> </x-x\\n></_>\\ufeff<a name\\t=\\n\\\'\\ud7ff\\ue000�\\U0010ffff\\\' x0 = "\\ud7ff\\ue000�\\U0010ffff"\\rA\\t=\\n\\\' ] ]> \\\' />> ></_>\\r\',forbid_dtd=True).tag, EL.fromstring(\'<_\\r\\nx0\\t=\\n\\\' ] ]> \\\'\\tname\\t=\\n\\\' \\\'>\\u2028\\u2029\\x85\\x7f<_\\r\\nx-x\\t=\\n\\\'\\u2028\\u2029\\x85\\x7f\\\'\\t_9=\\\' \\\'\\tx0=\\\'x\\r\\ny\\\'> ] ]> <x-x\\ta=\\\' \\\'\\r_9="> >"> ] ]> <xmlns_\\r\\na=\\\'\\t\\n\\r\\r\\n\\\' > </xmlns_\\n> ] ]> </x-x\\n></_>\\ufeff<a name\\t=\\n\\\'\\ud7ff\\ue000�\\U0010ffff\\\' x0 = "\\ud7ff\\ue000�\\U0010ffff"\\rA\\t=\\n\\\' ] ]> \\\' />> ></_>\\r\',forbid_dtd=True).text, EL.fromstring(\'<_\\r\\nx0\\t=\\n\\\' ] ]> \\\'\\tname\\t=\\n\\\' \\\'>\\u2028\\u2029\\x85\\x7f<_\\r\\nx-x\\t=\\n\\\'\\u2028\\u2029\\x85\\x7f\\\'\\t_9=\\\' \\\'\\tx0=\\\'x\\r\\ny\\\'> ] ]> <x-x\\ta=\\\' \\\'\\r_9="> >"> ] ]> <xmlns_\\r\\na=\\\'\\t\\n\\r\\r\\n\\\' > </xmlns_\\n> ] ]> </x-x\\n></_>\\ufeff<a name\\t=\\n\\\'\\ud7ff\\ue000�\\U0010ffff\\\' x0 = "\\ud7ff\\ue000�\\U0010ffff"\\rA\\t=\\n\\\' ] ]> \\\' />> ></_>\\r\',forbid_dtd=True).get(\'missing\'), EL.fromstring(\'<_\\r\\nx0\\t=\\n\\\' ] ]> \\\'\\tname\\t=\\n\\\' \\\'>\\u2028\\u2029\\x85\\x7f<_\\r\\nx-x\\t=\\n\\\'\\u2028\\u2029\\x85\\x7f\\\'\\t_9=\\\' \\\'\\tx0=\\\'x\\r\\ny\\\'> ] ]> <x-x\\ta=\\\' \\\'\\r_9="> >"> ] ]> <xmlns_\\r\\na=\\\'\\t\\n\\r\\r\\n\\\' > </xmlns_\\n> ] ]> </x-x\\n></_>\\ufeff<a name\\t=\\n\\\'\\ud7ff\\ue000�\\U0010ffff\\\' x0 = "\\ud7ff\\ue000�\\U0010ffff"\\rA\\t=\\n\\\' ] ]> \\\' />> ></_>\\r\',forbid_dtd=True).text is None, EL.fromstring(\'<_\\r\\nx0\\t=\\n\\\' ] ]> \\\'\\tname\\t=\\n\\\' \\\'>\\u2028\\u2029\\x85\\x7f<_\\r\\nx-x\\t=\\n\\\'\\u2028\\u2029\\x85\\x7f\\\'\\t_9=\\\' \\\'\\tx0=\\\'x\\r\\ny\\\'> ] ]> <x-x\\ta=\\\' \\\'\\r_9="> >"> ] ]> <xmlns_\\r\\na=\\\'\\t\\n\\r\\r\\n\\\' > </xmlns_\\n> ] ]> </x-x\\n></_>\\ufeff<a name\\t=\\n\\\'\\ud7ff\\ue000�\\U0010ffff\\\' x0 = "\\ud7ff\\ue000�\\U0010ffff"\\rA\\t=\\n\\\' ] ]> \\\' />> ></_>\\r\',forbid_dtd=True).get(\'missing\') is None)\nprint(p(\'\\r\\n<x0 name\\t=\\n\\\'x\\r\\ny\\\' x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r\\nx-x="Русский🦀é"\\r\\n/>\',forbid_dtd=True).tag, p(\'\\r\\n<x0 name\\t=\\n\\\'x\\r\\ny\\\' x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r\\nx-x="Русский🦀é"\\r\\n/>\',forbid_dtd=True).text, p(\'\\r\\n<x0 name\\t=\\n\\\'x\\r\\ny\\\' x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r\\nx-x="Русский🦀é"\\r\\n/>\',forbid_dtd=True).get(\'x0\'), p(\'\\r\\n<x0 name\\t=\\n\\\'x\\r\\ny\\\' x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r\\nx-x="Русский🦀é"\\r\\n/>\',forbid_dtd=True).text is None, p(\'\\r\\n<x0 name\\t=\\n\\\'x\\r\\ny\\\' x0\\t=\\n"\\ud7ff\\ue000�\\U0010ffff"\\r\\nx-x="Русский🦀é"\\r\\n/>\',forbid_dtd=True).get(\'x0\') is None)\nprint(defusedxml.ElementTree.fromstring("<x0\\ra = \'x\\r\\ny\'\\r\\n_\\t=\\n\'\'\\t/>\\n ").tag, defusedxml.ElementTree.fromstring("<x0\\ra = \'x\\r\\ny\'\\r\\n_\\t=\\n\'\'\\t/>\\n ").text, defusedxml.ElementTree.fromstring("<x0\\ra = \'x\\r\\ny\'\\r\\n_\\t=\\n\'\'\\t/>\\n ").get(\'missing\'), defusedxml.ElementTree.fromstring("<x0\\ra = \'x\\r\\ny\'\\r\\n_\\t=\\n\'\'\\t/>\\n ").text is None, defusedxml.ElementTree.fromstring("<x0\\ra = \'x\\r\\ny\'\\r\\n_\\t=\\n\'\'\\t/>\\n ").get(\'missing\') is None)\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_defusedxml' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'a None None True True\nFalse False True\na None None True True\na None None True True\nroot \xd0\x81\xf0\x9f\xa6\x80 a  b False False\nx \n\n  False False\na None None True True\na None x>y True False\na None None True True\na None v31 True False\na None hello True False\n_ \'"  ] ]>  False False\nTrue False True\nA \xed\x9f\xbf\xee\x80\x80\xef\xbf\xbd\xf4\x8f\xbf\xbf > > False False\nA \'" None False True\nx0 \'" None False True\nx0 e\xcc\x81 e\xcc\x81 False False\n_9 e\xcc\x81 None False True\na   \xed\x9f\xbf\xee\x80\x80\xef\xbf\xbd\xf4\x8f\xbf\xbf False False\n_9 None None True True\nname \xe2\x80\xa8\xe2\x80\xa9\xc2\x85\x7f None False True\nxmlns_ \'" \'q False False\nxmlns_  ] ]>  None False True\nTrue False True\nA x\ny      False False\n_ \xe2\x80\xa8\xe2\x80\xa9\xc2\x85\x7f None False True\nx0 None \xed\x9f\xbf\xee\x80\x80\xef\xbf\xbd\xf4\x8f\xbf\xbf True False\nx0 None None True True\n',desc(got)
        check('defusedxml: valid ordinary XML root tag, text and attributes',defusedxml_native)
        for n, statement in enumerate(["p('').tag", "p(' ').tag", "p('x<a/>').tag", "p('<a/>x').tag", "p('<a/><b/>').tag", "p('<a>').tag", "p('<a></b>').tag", "p('<a><b/></B>').tag", "p('<a x=a/>').tag", 'p(\'<a x="a" x="b"/>\').tag', 'p(\'<a x="a"y="b"/>\').tag', 'p(\'<a x="<"/>\').tag', 'p(\'<a x="v>\').tag', "p('<a x/>').tag", "p('<a/ >').tag", "p('<a:b/>').tag", 'p(\'<a xmlns="urn:x"/>\').tag', 'p(\'<a xmlns:x="urn:x"/>\').tag', 'p(\'<x:include href="file:///not-read"/>\').tag', "p('<!DOCTYPE a><a/>').tag", 'p(\'<!DOCTYPE a [<!ENTITY x "lit">]><a/>\').tag', 'p(\'<!DOCTYPE a SYSTEM "file:///not-read"><a/>\').tag', 'p(\'<?xml version="1.0"?><a/>\').tag', "p('<?x a?><a/>').tag", "p('<a><!--hello--></a>').tag", "p('<a><![CDATA[x]]></a>').tag", "p('<a/><!--x-->').tag", "p('<a><!x></a>').tag", "p('<a>&amp;</a>').tag", 'p(\'<a v="&lt;"/>\').tag', "p('<a>&#9;</a>').tag", "p('<a>&x;</a>').tag", "p('<a>]]></a>').tag", "p('<a>\\x00</a>').tag", "p('<a>\\ud800</a>').tag", "p('<a>\\ufffe</a>').tag", "p('<a>\\x01</a>').tag", "p('<a>\\r</a>\\x85').tag", "p('<é/>').tag", "p('<a.b/>').tag", "p('<1a/>').tag", "p('<aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/>').tag", "p('<a><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b><b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></b></a>').tag", 'p(\'<a k0="v" k1="v" k2="v" k3="v" k4="v" k5="v" k6="v" k7="v" k8="v" k9="v" k10="v" k11="v" k12="v" k13="v" k14="v" k15="v" k16="v" k17="v" k18="v" k19="v" k20="v" k21="v" k22="v" k23="v" k24="v" k25="v" k26="v" k27="v" k28="v" k29="v" k30="v" k31="v" k32="v"/>\').tag', 'p("<a/>")', 'x=p("<a/>")', 'p("<a/>").attrib', 'p("<a/>").findtext("x")', 'p("<a/>").get("x", "d")', 'p("<a/>").get(key="x")', 'p("<a/>").get("x:y")', 'p("<a/>").get("")', 'p("<a/>").get(None)', 'p("<a/>").text= "x"', 'p("<a/>",forbid_dtd=False).tag', 'p("<a/>",forbid_external=True).tag', 'p("<a/>",forbid_entities=True).tag', 'p("<a/>",forbid_dtd=1).tag', 'p("<a/>",forbid_dtd=ok()).tag', 'p("<a/>", **{}).tag', 'p(text="<a/>").tag', 'p().tag', 'p(*["<a/>"]).tag', 'p(b"<a/>").tag', 'p("<a/>",1).tag', 'x="<a/>"\np(x).tag', 'p(open("MUST_NOT_EXIST","w")).tag', 'from defusedxml.ElementTree import parse', 'from defusedxml import *', 'from defusedxml.ElementTree import *', 'import defusedxml', 'import defusedxml.ElementTree as print', 'from defusedxml.ElementTree import fromstring as __builtins__', 'p=2', 'ET=2', 'EL=2', 'defusedxml=2', 'p("<a/>").tail', 'p("<a/>").get(k)']):
            check('defusedxml: atomic reject '+str(n)+' '+statement[:95],rejection,defxml_header+statement+'\n',line=5+statement.count('\n'),marker='MUST_NOT_EXIST')
        def defusedxml_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for decl in defxml_header.splitlines():
                path.write_text(decl+'\nprint(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_defusedxml' not in b.stdout
        check('defusedxml: unused imports do not embed parser',defusedxml_inert)
        lx_header='import lxml.etree\nimport lxml.etree as E\nfrom lxml import etree as X\nfrom lxml.etree import fromstring as f\n'
        def lxml_native():
            folder,path=case('import lxml.etree\nimport lxml.etree as E\nfrom lxml import etree as X\nfrom lxml.etree import fromstring as f\nprint(f(\'<x/>\').tag)\nprint(X.fromstring(\'<x/>\').text)\nprint(f(\'<x></x>\').tag)\nprint(X.fromstring(\'<x></x>\').text)\nprint(f(\'\\t\\r\\n <x />\\n\\t\').tag)\nprint(X.fromstring(\'\\t\\r\\n <x />\\n\\t\').text)\nprint(f(\'<A.0-x_ a="\\t\\r\\n"> Hi </A.0-x_>\').tag)\nprint(X.fromstring(\'<A.0-x_ a="\\t\\r\\n"> Hi </A.0-x_>\').text)\nprint(f(\'<root>Привет 🐈<x>ignored</x>tail</root>\').tag)\nprint(X.fromstring(\'<root>Привет 🐈<x>ignored</x>tail</root>\').text)\nprint(f(\'<r><x/>tail</r>\').tag)\nprint(X.fromstring(\'<r><x/>tail</r>\').text)\nprint(f(\'<r>first<x/>after<y/>last</r>\').tag)\nprint(X.fromstring(\'<r>first<x/>after<y/>last</r>\').text)\nprint(f(\'<r>\\r\\r\\n\\t\\n</r>\').tag)\nprint(X.fromstring(\'<r>\\r\\r\\n\\t\\n</r>\').text)\nprint(f(\'<x a = "a\\\'b" b=\\\'a"b\\\' ></x >\').tag)\nprint(X.fromstring(\'<x a = "a\\\'b" b=\\\'a"b\\\' ></x >\').text)\nprint(f(\'<r>\\ufeff\\x85\\u2028\\u2029�\\U0010ffff</r>\').tag)\nprint(X.fromstring(\'<r>\\ufeff\\x85\\u2028\\u2029�\\U0010ffff</r>\').text)\nprint(f(\'<AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/>\').tag)\nprint(X.fromstring(\'<AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/>\').text)\nprint(f(\'<r a0="z" a1="z" a2="z" a3="z" a4="z" a5="z" a6="z" a7="z" a8="z" a9="z" a10="z" a11="z" a12="z" a13="z" a14="z" a15="z" a16="z" a17="z" a18="z" a19="z" a20="z" a21="z" a22="z" a23="z" a24="z" a25="z" a26="z" a27="z" a28="z" a29="z" a30="z" a31="z"/>\').tag)\nprint(X.fromstring(\'<r a0="z" a1="z" a2="z" a3="z" a4="z" a5="z" a6="z" a7="z" a8="z" a9="z" a10="z" a11="z" a12="z" a13="z" a14="z" a15="z" a16="z" a17="z" a18="z" a19="z" a20="z" a21="z" a22="z" a23="z" a24="z" a25="z" a26="z" a27="z" a28="z" a29="z" a30="z" a31="z"/>\').text)\nprint(f(\'<a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><b/></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a>\').tag)\nprint(X.fromstring(\'<a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><b/></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a>\').text)\nprint(f(\'<a1 b = "a\\\'b" Z0 = "" a1 = "" a-b.x = "\\t\\r\\n𐀀">море🌊<Z0 xml = "a > b" _root = "\\t\\r\\n𐀀" a = "a\\\'b" Z0 = "a > b"> \\r\\n\\t</Z0>abc<_root a = "a\\\'b"></_root>a[[]]b</a1>\').tag)\nprint(X.fromstring(\'<a1 b = "a\\\'b" Z0 = "" a1 = "" a-b.x = "\\t\\r\\n𐀀">море🌊<Z0 xml = "a > b" _root = "\\t\\r\\n𐀀" a = "a\\\'b" Z0 = "a > b"> \\r\\n\\t</Z0>abc<_root a = "a\\\'b"></_root>a[[]]b</a1>\').text)\nprint(f(b\'<_root xml = "a > b" a = "a > b" b = "a > b" a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80">\\xc2\\x85\\xe2\\x80\\xa8<xml a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80" b = "" xml = "" /> \\r\\n\\t</_root>\').tag)\nprint(X.fromstring(b\'<_root xml = "a > b" a = "a > b" b = "a > b" a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80">\\xc2\\x85\\xe2\\x80\\xa8<xml a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80" b = "" xml = "" /> \\r\\n\\t</_root>\').text)\nprint(f(\'<a1 xml = "">abc<a>море🌊</a>a[[]]b</a1 >\\r\\n\').tag)\nprint(X.fromstring(\'<a1 xml = "">abc<a>море🌊</a>a[[]]b</a1 >\\r\\n\').text)\nprint(f(b\' <Z0 a-b.x = "" xml = "\\t\\r\\n\\xf0\\x90\\x80\\x80" Z0 = "a\\\'b" a1 = "">\\xf0\\x9f\\x98\\x80<xml xml = "" b = "\\t\\r\\n\\xf0\\x90\\x80\\x80">a[[]]b<a1>\\xf0\\x9f\\x98\\x80<Z0 a1 = "a\\\'b" _root = "\\t\\r\\n\\xf0\\x90\\x80\\x80">\\xd0\\xbc\\xd0\\xbe\\xd1\\x80\\xd0\\xb5\\xf0\\x9f\\x8c\\x8a<b _root = "\\t\\r\\n\\xf0\\x90\\x80\\x80" />\\xd0\\xbc\\xd0\\xbe\\xd1\\x80\\xd0\\xb5\\xf0\\x9f\\x8c\\x8a</Z0 ></a1 >\\xd0\\x9f\\xd1\\x80\\xd0\\xb8\\xd0\\xb2\\xd0\\xb5\\xd1\\x82</xml >a[[]]b</Z0 >\\r\\n\').tag)\nprint(X.fromstring(b\' <Z0 a-b.x = "" xml = "\\t\\r\\n\\xf0\\x90\\x80\\x80" Z0 = "a\\\'b" a1 = "">\\xf0\\x9f\\x98\\x80<xml xml = "" b = "\\t\\r\\n\\xf0\\x90\\x80\\x80">a[[]]b<a1>\\xf0\\x9f\\x98\\x80<Z0 a1 = "a\\\'b" _root = "\\t\\r\\n\\xf0\\x90\\x80\\x80">\\xd0\\xbc\\xd0\\xbe\\xd1\\x80\\xd0\\xb5\\xf0\\x9f\\x8c\\x8a<b _root = "\\t\\r\\n\\xf0\\x90\\x80\\x80" />\\xd0\\xbc\\xd0\\xbe\\xd1\\x80\\xd0\\xb5\\xf0\\x9f\\x8c\\x8a</Z0 ></a1 >\\xd0\\x9f\\xd1\\x80\\xd0\\xb8\\xd0\\xb2\\xd0\\xb5\\xd1\\x82</xml >a[[]]b</Z0 >\\r\\n\').text)\nprint(f(\'\\t\\r\\n<a-b.x a = "\\t\\r\\n𐀀" Z0 = "a\\\'b" />\\r\\n\').tag)\nprint(X.fromstring(\'\\t\\r\\n<a-b.x a = "\\t\\r\\n𐀀" Z0 = "a\\\'b" />\\r\\n\').text)\nprint(f(b\'\\t\\r\\n<a1 a1 = "a > b" _root = "a\\\'b">\\xd0\\x9f\\xd1\\x80\\xd0\\xb8\\xd0\\xb2\\xd0\\xb5\\xd1\\x82</a1 >\').tag)\nprint(X.fromstring(b\'\\t\\r\\n<a1 a1 = "a > b" _root = "a\\\'b">\\xd0\\x9f\\xd1\\x80\\xd0\\xb8\\xd0\\xb2\\xd0\\xb5\\xd1\\x82</a1 >\').text)\nprint(f(\' <a-b.x xml = "\\t\\r\\n𐀀">abc<Z0 _root = "" xml = "\\t\\r\\n𐀀" Z0 = "a\\\'b">a > b<a-b.x /><Z0 _root = "a > b"><b a = "a > b" _root = "a\\\'b" b = "a > b">\\x85\\u2028<a-b.x a = "a\\\'b" />\\x85\\u2028<a-b.x xml = "" a1 = "\\t\\r\\n𐀀" />Привет</b>море🌊</Z0 >😀</Z0>a > b<a-b.x b = "" Z0 = "a > b" a = "" />a[[]]b</a-b.x >\').tag)\nprint(X.fromstring(\' <a-b.x xml = "\\t\\r\\n𐀀">abc<Z0 _root = "" xml = "\\t\\r\\n𐀀" Z0 = "a\\\'b">a > b<a-b.x /><Z0 _root = "a > b"><b a = "a > b" _root = "a\\\'b" b = "a > b">\\x85\\u2028<a-b.x a = "a\\\'b" />\\x85\\u2028<a-b.x xml = "" a1 = "\\t\\r\\n𐀀" />Привет</b>море🌊</Z0 >😀</Z0>a > b<a-b.x b = "" Z0 = "a > b" a = "" />a[[]]b</a-b.x >\').text)\nprint(f(b\'<a a = "\\t\\r\\n\\xf0\\x90\\x80\\x80" _root = "" a1 = "a\\\'b">\\xf0\\x9f\\x98\\x80<a1>\\xf0\\x9f\\x98\\x80</a1>a > b<a>\\n<Z0 a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80" Z0 = "" _root = "a\\\'b">\\xf0\\x9f\\x98\\x80</Z0 >a[[]]b<a-b.x />abc</a >\\xd0\\x9f\\xd1\\x80\\xd0\\xb8\\xd0\\xb2\\xd0\\xb5\\xd1\\x82</a>\\r\\n\').tag)\nprint(X.fromstring(b\'<a a = "\\t\\r\\n\\xf0\\x90\\x80\\x80" _root = "" a1 = "a\\\'b">\\xf0\\x9f\\x98\\x80<a1>\\xf0\\x9f\\x98\\x80</a1>a > b<a>\\n<Z0 a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80" Z0 = "" _root = "a\\\'b">\\xf0\\x9f\\x98\\x80</Z0 >a[[]]b<a-b.x />abc</a >\\xd0\\x9f\\xd1\\x80\\xd0\\xb8\\xd0\\xb2\\xd0\\xb5\\xd1\\x82</a>\\r\\n\').text)\nprint(f(\'\\t\\r\\n<a-b.x _root = "" b = "a\\\'b" Z0 = "a\\\'b" />\\r\\n\').tag)\nprint(X.fromstring(\'\\t\\r\\n<a-b.x _root = "" b = "a\\\'b" Z0 = "a\\\'b" />\\r\\n\').text)\nprint(f(b\'<xml a1 = "">\\xf0\\x9f\\x98\\x80</xml >\\r\\n\').tag)\nprint(X.fromstring(b\'<xml a1 = "">\\xf0\\x9f\\x98\\x80</xml >\\r\\n\').text)\nprint(f(\'<a />\\r\\n\').tag)\nprint(X.fromstring(\'<a />\\r\\n\').text)\nprint(f(b\'<a-b.x b = "a\\\'b" a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80"> \\r\\n\\t<a1 xml = "\\t\\r\\n\\xf0\\x90\\x80\\x80" _root = "a\\\'b" a1 = "\\t\\r\\n\\xf0\\x90\\x80\\x80" Z0 = "\\t\\r\\n\\xf0\\x90\\x80\\x80" /></a-b.x >\').tag)\nprint(X.fromstring(b\'<a-b.x b = "a\\\'b" a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80"> \\r\\n\\t<a1 xml = "\\t\\r\\n\\xf0\\x90\\x80\\x80" _root = "a\\\'b" a1 = "\\t\\r\\n\\xf0\\x90\\x80\\x80" Z0 = "\\t\\r\\n\\xf0\\x90\\x80\\x80" /></a-b.x >\').text)\nprint(f(\'<_root xml = "\\t\\r\\n𐀀" b = "\\t\\r\\n𐀀" />\').tag)\nprint(X.fromstring(\'<_root xml = "\\t\\r\\n𐀀" b = "\\t\\r\\n𐀀" />\').text)\nprint(f(b\'\\t\\r\\n<a-b.x a = "a\\\'b" Z0 = "a\\\'b" a1 = "a > b" a-b.x = "a > b" />\').tag)\nprint(X.fromstring(b\'\\t\\r\\n<a-b.x a = "a\\\'b" Z0 = "a\\\'b" a1 = "a > b" a-b.x = "a > b" />\').text)\nprint(f(\'\\t\\r\\n<xml a-b.x = "" xml = "\\t\\r\\n𐀀" a1 = "a > b" />\').tag)\nprint(X.fromstring(\'\\t\\r\\n<xml a-b.x = "" xml = "\\t\\r\\n𐀀" a1 = "a > b" />\').text)\nprint(f(\'<a1 b = "a\\\'b" a-b.x = "a > b" />\').tag)\nprint(X.fromstring(\'<a1 b = "a\\\'b" a-b.x = "a > b" />\').text)\nprint(f(b\'\\t\\r\\n<a xml = "a\\\'b" a = "\\t\\r\\n\\xf0\\x90\\x80\\x80" a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80"> \\r\\n\\t</a >\\r\\n\').tag)\nprint(X.fromstring(b\'\\t\\r\\n<a xml = "a\\\'b" a = "\\t\\r\\n\\xf0\\x90\\x80\\x80" a-b.x = "\\t\\r\\n\\xf0\\x90\\x80\\x80"> \\r\\n\\t</a >\\r\\n\').text)\nprint(f(\' <a-b.x a = "a\\\'b" a-b.x = "a > b">a > b</a-b.x >\\r\\n\').tag)\nprint(X.fromstring(\' <a-b.x a = "a\\\'b" a-b.x = "a > b">a > b</a-b.x >\\r\\n\').text)\nprint(f(\'<a-b.x xml = "a > b" a1 = "">a\\\'b"c<a-b.x a1 = "a > b" a-b.x = "\\t\\r\\n𐀀">Привет</a-b.x>\\n</a-b.x >\\r\\n\').tag)\nprint(X.fromstring(\'<a-b.x xml = "a > b" a1 = "">a\\\'b"c<a-b.x a1 = "a > b" a-b.x = "\\t\\r\\n𐀀">Привет</a-b.x>\\n</a-b.x >\\r\\n\').text)\n')
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_lxml' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'x\nNone\nx\nNone\nx\nNone\nA.0-x_\n Hi \nroot\n\xd0\x9f\xd1\x80\xd0\xb8\xd0\xb2\xd0\xb5\xd1\x82 \xf0\x9f\x90\x88\nr\nNone\nr\nfirst\nr\n\n\n\t\n\nx\nNone\nr\n\xef\xbb\xbf\xc2\x85\xe2\x80\xa8\xe2\x80\xa9\xef\xbf\xbd\xf4\x8f\xbf\xbf\nAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\nNone\nr\nNone\na\nNone\na1\n\xd0\xbc\xd0\xbe\xd1\x80\xd0\xb5\xf0\x9f\x8c\x8a\n_root\n\xc2\x85\xe2\x80\xa8\na1\nabc\nZ0\n\xf0\x9f\x98\x80\na-b.x\nNone\na1\n\xd0\x9f\xd1\x80\xd0\xb8\xd0\xb2\xd0\xb5\xd1\x82\na-b.x\nabc\na\n\xf0\x9f\x98\x80\na-b.x\nNone\nxml\n\xf0\x9f\x98\x80\na\nNone\na-b.x\n \n\t\n_root\nNone\na-b.x\nNone\nxml\nNone\na1\nNone\na\n \n\t\na-b.x\na > b\na-b.x\na\'b"c\n',desc(got)
        check('lxml: bounded XML tag and text reference golden',lxml_native)
        for statement in ['f().tag', 'f("<a/>",None).text', 'f(text="<a/>").tag', 'f("<a/>",parser=None).tag', 'f("<a/>",base_url="x").tag', 'f(*["<a/>"]).tag', 'f("<a/>")', 'f("<a/>").attrib', 'f("<a/>").findtext("a")', 'f("<a/>").get("a")', 'f(open("MUST_NOT_EXIST","w")).tag', 'f("<a/>"+"").tag', 'f(1).text', 'f(None).tag', 'f(b"\\xff").tag', 'f("<x>\\ud800</x>").text', 'f("<x>\\x00</x>").tag', 'f("<x>\\ufffe</x>").tag', 'f("\\ufeff<x/>").tag', 'f("<?xml version=\'1.0\'?><x/>").tag', 'f("<!DOCTYPE x><x/>").tag', 'f("<!DOCTYPE x SYSTEM \'file:///MUST_NOT_EXIST\'><x/>").tag', 'f("<x>&amp;</x>").text', 'f("<x>&#x41;</x>").tag', 'f("<x><!--comment--></x>").text', 'f("<x><?p q?></x>").tag', 'f("<x><![CDATA[t]]></x>").text', 'X.parse("MUST_NOT_EXIST")', 'X.XMLParser()', 'X.fromstring("<a/>").xpath(".")', 'from lxml.etree import *', 'from lxml import fromstring', 'from lxml.etree import parse', 'import lxml', 'import lxml.etree as print', 'from lxml import etree as __builtins__', 'f=1', 'E=1']:
            check('lxml: atomic reject '+statement[:110],rejection,lx_header+statement+'\n',line=5,marker='MUST_NOT_EXIST')
        check('lxml: reject oversize literal',rejection,lx_header+'f('+repr('<a>'+'x'*65530+'</a>')+').tag\n',line=5)
        check('lxml: reject dynamic source',rejection,lx_header+'x="<a/>"\nf(x).tag\n',line=6)
        for i,xml in enumerate(['', ' ', '<a>', '<a></b>', '<>', '<a><b></a>', '<a></a><b/>', '<a/>tail', 'tail<a/>', '<a:a/>', '<a xmlns="urn:x"/>', '<a xmlns:x="urn:x"/>', '<a><a xmlns="urn:x"/></a>', '<a a="b" a="c"/>', '<a a=b/>', '<a a="x"b="y"/>', '<a a="<"/>', '<a a="not closed/>', '<a>]]></a>', '<a></a x>', '<a/ >', '< a/>', '<-a/>', '<é/>', '<a\xa0/>', '<AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/>', '<r a0="z" a1="z" a2="z" a3="z" a4="z" a5="z" a6="z" a7="z" a8="z" a9="z" a10="z" a11="z" a12="z" a13="z" a14="z" a15="z" a16="z" a17="z" a18="z" a19="z" a20="z" a21="z" a22="z" a23="z" a24="z" a25="z" a26="z" a27="z" a28="z" a29="z" a30="z" a31="z" a32="z"/>', '<a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><a><b/></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a></a>']):
            check('lxml: runtime invalid XML '+str(i),runtime_reject,lx_header+'print(f('+repr(xml)+').tag)\n',5,token=b'lxml subset XML error')
        def lxml_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for decl in ('import lxml.etree\n','import lxml.etree as E\n','from lxml import etree\n','from lxml.etree import fromstring\n'):
                path.write_text(decl+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_lxml' not in b.stdout
        check('lxml: unused imports do not embed parser',lxml_inert)
        bs_header='import bs4 as b\nfrom bs4 import BeautifulSoup as B\n'
        def bs4_native():
            folder,path=case("import bs4 as b\nfrom bs4 import BeautifulSoup as B\nprint(b.BeautifulSoup('<title></title>', 'html.parser').find('title').get_text())\nprint(B('<title> </title>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<title> \\r\\n\\t \\x0c </title>', 'html.parser').find('title').get_text())\nprint(B('<title>\\r</title>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<title>\\x0c</title>', 'html.parser').find('title').get_text())\nprint(B('<title> \\u3000\\x85\\xa0 </title>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<title>  a\\r\\nb\\r\\t \\n  </title>', 'html.parser').find('title').get_text())\nprint(B('<title>Я🦀 &amp;lt; &nbsp; &apos;&quot;&gt;&lt;</title>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<title>greater > and \\ufeff\\ufffe\\uffff\\U0010ffff</title>', 'html.parser').find('title').get_text())\nprint(B('\\n<HTML><head ><TITLE >Hello</title \\t></HEAD><body>abc &lt; &nbsp;</BODY></HTML >\\r', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<html><head><title></title></head></html>', 'html.parser').find('title').get_text())\nprint(B('<html><head><title>\\n\\t</title></head><body></body></html>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<title>xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx</title>', 'html.parser').find('title').get_text())\nprint(B('<title>🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀🦀x</title>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\r\\n<hTMl\\r\\n> <heAd\\t\\x0c>\\t\\x0c<TiTLE\\t\\x0c>�</tItLE\\t\\x0c> </heAD >\\t\\x0c</htML > ', 'html.parser').find('title').get_text())\nprint(B('\\t\\x0c<TItLE\\t\\x0c>\\ufeff</TiTle>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\n  <TItLe\\t\\x0c>\\u2029&gt;&gt;&lt;&apos;>&nbsp;🦀&gt; \\uffffa\\x0c\\n\\t\\U0010ffffa🦀&amp;\\x85</TiTLe>', 'html.parser').find('title').get_text())\nprint(B(' <hTML>\\t\\x0c<hEaD\\r\\n> <TitLe\\t\\x0c>>\\r</tiTLE></hEAD >\\r\\n<body>Я&apos;é\\x85</Body\\n  >\\r\\n</hTMl >\\t\\x0c', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<TItle\\r\\n>é&lt;\\x0c&quot;&amp;Я&amp;nbsp; </tItlE\\r\\n> ', 'html.parser').find('title').get_text())\nprint(B('\\r\\n<TItlE\\n  >\\u2028&nbsp;&apos;\\r\\n\\r\\n&amp;&nbsp;\\r\\ufeff\\r \\x85\\u2029&gt;&quot;\\r\\nЯé</TitLE> ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup(' <hTml > <HEAd\\n  > <TItle\\t\\x0c>\\u2028🦀\\t&apos;>\\r\\ufeffa\\x0c\\x85\\x85🦀&amp;nbsp;</TITLe>\\r\\n</hEaD\\t\\x0c> </Html\\n  > ', 'html.parser').find('title').get_text())\nprint(B('\\r\\n<tITle\\t\\x0c>🦀\\u3000\\U0010ffff\\u2029Я\\r\\x85\\u2028&amp;nbsp;&nbsp;�🦀�</TiTLE\\r\\n>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\t\\x0c<tItLE >&nbsp;&gt;&lt;é\\uffff\\x85a\\t🦀\\uffff\\uffff&amp;&amp;nbsp;&quot;&apos;>&apos;\\nééé\\x85\\x0c\\t</TITlE\\t\\x0c>\\r\\n', 'html.parser').find('title').get_text())\nprint(B(' <HTmL><hEAd\\r\\n>\\t\\x0c<TItLe\\r\\n></titLe\\n  > </HEAD\\n  >\\r\\n<boDy\\t\\x0c>\\u2029\\U0010ffffЯ\\x0c\\u2028&lt; \\t</BOdy\\r\\n> </htMl\\t\\x0c> ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\n  <TItle >&quot;\\ufeff>\\r\\n&gt;\\ufeff�>&amp;\\r\\n</TiTLE\\r\\n>\\r\\n', 'html.parser').find('title').get_text())\nprint(B('\\t\\x0c<title >\\n</titLe >\\n  ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\t\\x0c<hTml\\r\\n><Head>\\r\\n<TitLE >\\t\\r\\n\\x85&nbsp;a&nbsp;\\u3000&lt;&lt;&amp;nbsp;\\x0c\\u2028&amp;&gt;é🦀\\u2028\\x85é&quot;&lt;\\r\\n\\uffff &amp;nbsp;</tItLe\\n  >\\t\\x0c</HEad>\\n  \\n  </hTml > ', 'html.parser').find('title').get_text())\nprint(B('\\r\\n<Title\\r\\n>&amp;\\t\\u2029\\x85&gt;🦀&quot;\\t\\x0c\\u2028é&amp;&gt;\\u3000🦀éé\\r� &nbsp;\\n\\uffffa\\U0010ffff</TitLe\\t\\x0c>\\r\\n', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<title\\r\\n>&amp;nbsp;&gt; Я&gt;\\U0010ffff </TiTlE>\\r\\n', 'html.parser').find('title').get_text())\nprint(B('\\t\\x0c<hTmL\\n  ><hEAD\\t\\x0c>\\t\\x0c<Title\\r\\n>&quot;\\ufeff>&nbsp;\\u2028\\x85�\\ufeff&amp;&apos;&amp;nbsp;\\U0010ffff&apos;a</tITle\\n  ></head>\\r\\n<BODy\\r\\n>&nbsp;\\uffff&lt;�\\x0c&nbsp;&gt;��&quot;\\uffff\\u2028\\n&amp;nbsp; &gt;\\x0c&apos;é</boDY\\t\\x0c></htMl>', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\r\\n<TitLe\\n  >\\u3000 \\U0010ffff&lt;&nbsp;&quot;&amp;nbsp;>&lt;&gt;&lt;&quot;\\u3000\\uffff&lt;\\ufeff🦀é&gt;\\x0c\\x0c\\u3000&nbsp;&amp;nbsp;&gt;&amp;nbsp;</tITLE\\t\\x0c>\\r\\n', 'html.parser').find('title').get_text())\nprint(B('\\n  <titLe\\r\\n>\\x0cé</TItLe\\r\\n> ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<Html >\\r\\n<HEAD\\t\\x0c>\\n  <TITLe\\t\\x0c></tItLe> </heAd >\\r\\n\\r\\n</hTML\\n  >\\r\\n', 'html.parser').find('title').get_text())\nprint(B('\\t\\x0c<tiTLe >&apos;\\ufeff&nbsp;Я�\\u2028&lt;\\u2028�\\uffff\\uffff\\n\\x0c&amp;nbsp;&lt;>\\x0c>\\r&lt;</titlE >\\t\\x0c', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\n  <TITLE\\r\\n>&gt;\\U0010ffff\\t>\\t\\uffff\\r\\n&apos;\\u3000\\u2029\\u2028\\r\\x85&lt;Я\\u2029 \\U0010ffff\\U0010ffff\\x0ca&quot;\\U0010ffff\\t&lt;</tItle\\n  > ', 'html.parser').find('title').get_text())\nprint(B('\\r\\n<hTml\\n  ><HEAd ><tiTlE\\r\\n>\\r\\na \\x85&lt;é&apos;\\x85&apos;\\ufeff&lt;\\x0c\\ufeff\\u3000a\\n&gt;\\ré&lt;&amp;nbsp;\\t</TITLE\\r\\n></hEAd\\r\\n>\\n  <BoDy\\t\\x0c>\\n&nbsp;\\t\\n\\r\\n&amp;nbsp;&amp;nbsp; \\u3000a\\x0c</body\\n  >\\t\\x0c</HTml\\n  > ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\n  <TITle\\r\\n>\\u2029> &amp;\\uffff\\ta�🦀&quot;>>\\x85\\n>Я&lt; éé�</TitLE>\\t\\x0c', 'html.parser').find('title').get_text())\nprint(B(' <TitlE\\t\\x0c></TItLE\\n  >\\n  ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\r\\n<html\\t\\x0c>\\t\\x0c<HeAD >\\r\\n<TItLe>&gt;\\U0010ffff\\r\\u2028\\r\\n>\\n�&apos;\\U0010ffff\\x0c&lt;\\uffff>&lt;\\x0cé\\U0010ffff\\u2028&apos;</tiTLe> </HEAD\\t\\x0c>\\r\\n\\n  </HTMl >\\n  ', 'html.parser').find('title').get_text())\nprint(B('\\t\\x0c<TitLe\\t\\x0c>\\ufeffa\\u2028 \\u3000\\n &lt;&amp;\\r\\u2029\\U0010ffff&amp;nbsp;\\x85 \\x0c\\U0010ffff&amp;\\x0c\\uffff&amp;\\r\\n\\n\\x0c\\U0010ffff</tITLe\\n  > ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<tItle>\\uffff\\n&quot;�\\n&amp;&amp;nbsp;&lt;�\\n&nbsp;🦀&lt;&gt;&amp;nbsp;Я>\\n&amp;\\n</tITlE\\n  >', 'html.parser').find('title').get_text())\nprint(B('\\r\\n<HTmL\\n  >\\r\\n<HEAD\\t\\x0c><title\\t\\x0c>\\r\\n&amp;nbsp;&gt;a\\r&amp;\\U0010ffff&lt;\\t\\ufeff&amp;</tItlE\\n  >\\t\\x0c</head >\\t\\x0c<boDy\\t\\x0c>Яa\\x85� \\rЯ\\r\\n&amp;nbsp;</BODy\\t\\x0c> </hTml\\t\\x0c>\\r\\n', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('\\t\\x0c<tiTLe>é&amp;nbsp;\\r\\n&quot; &amp;\\u2029\\t\\x85\\x85ЯЯ&amp;\\u3000&gt;Я\\u3000</TItLe\\t\\x0c>\\n  ', 'html.parser').find('title').get_text())\nprint(B('<tITle > �\\uffff\\r\\n&amp;\\n\\u3000a\\n&apos;\\U0010ffff&lt;&gt;&apos;\\x0c\\uffff\\r &apos;\\r\\n🦀\\tЯ\\u2028\\n</TITLE >\\n  ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<hTmL > <HeAd\\r\\n> <TiTlE\\n  >\\n&apos;\\r\\n\\U0010ffff\\r\\n\\t\\r\\n�\\x85\\uffff&lt;&quot;\\r&lt;\\n\\u3000&amp;a\\ufeff&amp;nbsp;</tItle\\r\\n>\\n  </HEaD\\r\\n>\\t\\x0c\\t\\x0c</HTML >\\r\\n', 'html.parser').find('title').get_text())\nprint(B('\\r\\n<tITLE\\r\\n>\\n>&amp;nbsp;\\U0010ffff>�Я&amp;\\t\\r\\n🦀\\uffff\\x0c\\n\\u2029\\x85é\\u2028\\x85\\r</tItLe\\t\\x0c> ', 'html.parser').find('title').get_text())\nprint(b.BeautifulSoup('<tItLe>&amp;nbsp;\\ufeff\\t \\U0010ffff</tItLE\\n  >', 'html.parser').find('title').get_text())\nprint(B(' <HTmL\\n  >\\t\\x0c<HeAd>\\n  <TitLe\\t\\x0c>🦀\\x85\\r\\uffff\\u2029&amp;nbsp;a\\u3000é&nbsp;</TITle> </heAd\\t\\x0c>\\r\\n<bODy >\\x85</Body\\r\\n> </htML\\t\\x0c> ', 'html.parser').find('title').get_text())\n")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            assert b'mod py_bs4' in rust.read_bytes()
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            assert got.returncode==0 and not got.stderr and got.stdout==b'\n \n\n\n \n \n \xe3\x80\x80\xc2\x85\xc2\xa0 \n  a\r\nb\r\t \n  \n\xd0\xaf\xf0\x9f\xa6\x80 &lt; \xc2\xa0 \'"><\ngreater > and \xef\xbb\xbf\xef\xbf\xbe\xef\xbf\xbf\xf4\x8f\xbf\xbf\nHello\n\n\n\nxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\n\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80\xf0\x9f\xa6\x80x\n\xef\xbf\xbd\n\xef\xbb\xbf\n\xe2\x80\xa9>><\'>\xc2\xa0\xf0\x9f\xa6\x80> \xef\xbf\xbfa\x0c\n\t\xf4\x8f\xbf\xbfa\xf0\x9f\xa6\x80&\xc2\x85\n>\r\ne\xcc\x81<\x0c"&\xd0\xaf&nbsp; \n\xe2\x80\xa8\xc2\xa0\'\r\n\r\n&\xc2\xa0\r\xef\xbb\xbf\r \xc2\x85\xe2\x80\xa9>"\r\n\xd0\xafe\xcc\x81\n\xe2\x80\xa8\xf0\x9f\xa6\x80\t\'>\r\xef\xbb\xbfa\x0c\xc2\x85\xc2\x85\xf0\x9f\xa6\x80&nbsp;\n\xf0\x9f\xa6\x80\xe3\x80\x80\xf4\x8f\xbf\xbf\xe2\x80\xa9\xd0\xaf\r\xc2\x85\xe2\x80\xa8&nbsp;\xc2\xa0\xef\xbf\xbd\xf0\x9f\xa6\x80\xef\xbf\xbd\n\xc2\xa0><e\xcc\x81\xef\xbf\xbf\xc2\x85a\t\xf0\x9f\xa6\x80\xef\xbf\xbf\xef\xbf\xbf&&nbsp;"\'>\'\ne\xcc\x81e\xcc\x81e\xcc\x81\xc2\x85\x0c\t\n\n"\xef\xbb\xbf>\r\n>\xef\xbb\xbf\xef\xbf\xbd>&\r\n\n\n\n\t\r\n\xc2\x85\xc2\xa0a\xc2\xa0\xe3\x80\x80<<&nbsp;\x0c\xe2\x80\xa8&>e\xcc\x81\xf0\x9f\xa6\x80\xe2\x80\xa8\xc2\x85e\xcc\x81"<\r\n\xef\xbf\xbf &nbsp;\n&\t\xe2\x80\xa9\xc2\x85>\xf0\x9f\xa6\x80"\t\x0c\xe2\x80\xa8e\xcc\x81&>\xe3\x80\x80\xf0\x9f\xa6\x80e\xcc\x81e\xcc\x81\r\xef\xbf\xbd \xc2\xa0\n\xef\xbf\xbfa\xf4\x8f\xbf\xbf\n&nbsp;> \xd0\xaf>\xf4\x8f\xbf\xbf \n"\xef\xbb\xbf>\xc2\xa0\xe2\x80\xa8\xc2\x85\xef\xbf\xbd\xef\xbb\xbf&\'&nbsp;\xf4\x8f\xbf\xbf\'a\n\xe3\x80\x80 \xf4\x8f\xbf\xbf<\xc2\xa0"&nbsp;><><"\xe3\x80\x80\xef\xbf\xbf<\xef\xbb\xbf\xf0\x9f\xa6\x80e\xcc\x81>\x0c\x0c\xe3\x80\x80\xc2\xa0&nbsp;>&nbsp;\n\x0ce\xcc\x81\n\n\'\xef\xbb\xbf\xc2\xa0\xd0\xaf\xef\xbf\xbd\xe2\x80\xa8<\xe2\x80\xa8\xef\xbf\xbd\xef\xbf\xbf\xef\xbf\xbf\n\x0c&nbsp;<>\x0c>\r<\n>\xf4\x8f\xbf\xbf\t>\t\xef\xbf\xbf\r\n\'\xe3\x80\x80\xe2\x80\xa9\xe2\x80\xa8\r\xc2\x85<\xd0\xaf\xe2\x80\xa9 \xf4\x8f\xbf\xbf\xf4\x8f\xbf\xbf\x0ca"\xf4\x8f\xbf\xbf\t<\n\r\na \xc2\x85<e\xcc\x81\'\xc2\x85\'\xef\xbb\xbf<\x0c\xef\xbb\xbf\xe3\x80\x80a\n>\re\xcc\x81<&nbsp;\t\n\xe2\x80\xa9> &\xef\xbf\xbf\ta\xef\xbf\xbd\xf0\x9f\xa6\x80">>\xc2\x85\n>\xd0\xaf< e\xcc\x81e\xcc\x81\xef\xbf\xbd\n\n>\xf4\x8f\xbf\xbf\r\xe2\x80\xa8\r\n>\n\xef\xbf\xbd\'\xf4\x8f\xbf\xbf\x0c<\xef\xbf\xbf><\x0ce\xcc\x81\xf4\x8f\xbf\xbf\xe2\x80\xa8\'\n\xef\xbb\xbfa\xe2\x80\xa8 \xe3\x80\x80\n <&\r\xe2\x80\xa9\xf4\x8f\xbf\xbf&nbsp;\xc2\x85 \x0c\xf4\x8f\xbf\xbf&\x0c\xef\xbf\xbf&\r\n\n\x0c\xf4\x8f\xbf\xbf\n\xef\xbf\xbf\n"\xef\xbf\xbd\n&&nbsp;<\xef\xbf\xbd\n\xc2\xa0\xf0\x9f\xa6\x80<>&nbsp;\xd0\xaf>\n&\n\n\r\n&nbsp;>a\r&\xf4\x8f\xbf\xbf<\t\xef\xbb\xbf&\ne\xcc\x81&nbsp;\r\n" &\xe2\x80\xa9\t\xc2\x85\xc2\x85\xd0\xaf\xd0\xaf&\xe3\x80\x80>\xd0\xaf\xe3\x80\x80\n \xef\xbf\xbd\xef\xbf\xbf\r\n&\n\xe3\x80\x80a\n\'\xf4\x8f\xbf\xbf<>\'\x0c\xef\xbf\xbf\r \'\r\n\xf0\x9f\xa6\x80\t\xd0\xaf\xe2\x80\xa8\n\n\n\'\r\n\xf4\x8f\xbf\xbf\r\n\t\r\n\xef\xbf\xbd\xc2\x85\xef\xbf\xbf<"\r<\n\xe3\x80\x80&a\xef\xbb\xbf&nbsp;\n\n>&nbsp;\xf4\x8f\xbf\xbf>\xef\xbf\xbd\xd0\xaf&\t\r\n\xf0\x9f\xa6\x80\xef\xbf\xbf\x0c\n\xe2\x80\xa9\xc2\x85e\xcc\x81\xe2\x80\xa8\xc2\x85\r\n&nbsp;\xef\xbb\xbf\t \xf4\x8f\xbf\xbf\n\xf0\x9f\xa6\x80\xc2\x85\r\xef\xbf\xbf\xe2\x80\xa9&nbsp;a\xe3\x80\x80e\xcc\x81\xc2\xa0\n',desc(got)
        check('bs4: native bounded title Unicode whitespace and fixed entities',bs4_native)
        for idx,statement in enumerate(['B()', 'B("<title>x</title>")', 'B("<title>x</title>","html.parser")', 'B("<title>x</title>","html.parser").find("title")', 'B("<title>x</title>","html.parser").find("body").get_text()', 'B("<title>x</title>","html.parser").find(name="title").get_text()', 'B("<title>x</title>","html.parser").find("title",recursive=False).get_text()', 'B("<title>x</title>","html.parser").find("title").get_text(strip=True)', 'B("<title>x</title>","html.parser").find("title").get_text(" ")', 'B("<title>x</title>","html.parser").find("title").text', 'B("<title>x</title>","html.parser").select("title")', 'B("<title>x</title>","lxml").find("title").get_text()', 'B("<title>x</title>","html5lib").find("title").get_text()', 'B(b"<title>x</title>","html.parser").find("title").get_text()', 'B("<title>x</title>",features="html.parser").find("title").get_text()', 'B("<title>x</title>","html.parser",parse_only=None).find("title").get_text()', 'B(*["<title>x</title>","html.parser"]).find("title").get_text()', 's="<title>x</title>"\nB(s,"html.parser").find("title").get_text()', 'q="title"\nB("<title>x</title>","html.parser").find(q).get_text()', 'B(open("MUST_NOT_EXIST","w"),"html.parser").find("title").get_text()', 'from bs4 import *', 'from bs4 import Tag', 'import bs4 as print', 'from bs4 import BeautifulSoup as __builtins__', 'B=2', 'b=2', "print(B('', 'html.parser').find('title').get_text())", "print(B('plain', 'html.parser').find('title').get_text())", "print(B(' <title>x</title>tail', 'html.parser').find('title').get_text())", "print(B('<title>', 'html.parser').find('title').get_text())", "print(B('<title>x', 'html.parser').find('title').get_text())", "print(B('<title>x</Title', 'html.parser').find('title').get_text())", "print(B('<title/>', 'html.parser').find('title').get_text())", "print(B('< title>x</title>', 'html.parser').find('title').get_text())", "print(B('<title>x</ title>', 'html.parser').find('title').get_text())", 'print(B("<title lang=\'en\'>x</title>", \'html.parser\').find(\'title\').get_text())', "print(B('<title a>x</title>', 'html.parser').find('title').get_text())", "print(B('<title>x</title><title>y</title>', 'html.parser').find('title').get_text())", "print(B('<title><b>x</b></title>', 'html.parser').find('title').get_text())", "print(B('<title>x<y</title>', 'html.parser').find('title').get_text())", "print(B('<title>x</title >!', 'html.parser').find('title').get_text())", "print(B('<TITLEX>x</TITLEX>', 'html.parser').find('title').get_text())", "print(B('<titlex>x</titlex>', 'html.parser').find('title').get_text())", "print(B('<title>x</titlex>', 'html.parser').find('title').get_text())", "print(B('<html><title>x</title></html>', 'html.parser').find('title').get_text())", "print(B('<html><head></head><body><title>x</title></body></html>', 'html.parser').find('title').get_text())", "print(B('<html><head><title>x</title></head><body><p>body</p></body></html>', 'html.parser').find('title').get_text())", 'print(B(\'<html lang="en"><head><title>x</title></head></html>\', \'html.parser\').find(\'title\').get_text())', "print(B('<html><head><meta /><title>x</title></head></html>', 'html.parser').find('title').get_text())", "print(B('<html><head><title>x</title><title>y</title></head></html>', 'html.parser').find('title').get_text())", "print(B('<html><head><title>x</title></head><body>x</body><body>y</body></html>', 'html.parser').find('title').get_text())", "print(B('<html><head><title>x</title></head>body</html>', 'html.parser').find('title').get_text())", "print(B('<html><head><title>x</title></head>', 'html.parser').find('title').get_text())", "print(B('<!DOCTYPE html><html><head><title>x</title></head></html>', 'html.parser').find('title').get_text())", 'print(B(\'<!DOCTYPE html SYSTEM "unread-file"><title>x</title>\', \'html.parser\').find(\'title\').get_text())', "print(B('<!--x--><title>x</title>', 'html.parser').find('title').get_text())", "print(B('<title><!--x-->y</title>', 'html.parser').find('title').get_text())", "print(B('<title><![CDATA[x]]></title>', 'html.parser').find('title').get_text())", "print(B('<title><?x?></title>', 'html.parser').find('title').get_text())", "print(B('<title>&copy;</title>', 'html.parser').find('title').get_text())", "print(B('<title>&#x41;</title>', 'html.parser').find('title').get_text())", "print(B('<title>&#65;</title>', 'html.parser').find('title').get_text())", "print(B('<title>&AMP;</title>', 'html.parser').find('title').get_text())", "print(B('<title>&amp</title>', 'html.parser').find('title').get_text())", "print(B('<title>&</title>', 'html.parser').find('title').get_text())", "print(B('<title>&unknown;</title>', 'html.parser').find('title').get_text())", "print(B('<title>\\x00</title>', 'html.parser').find('title').get_text())", "print(B('<title>\\x0b</title>', 'html.parser').find('title').get_text())", "print(B('<title>\\x7f</title>', 'html.parser').find('title').get_text())", "print(B('<title>\\ud800</title>', 'html.parser').find('title').get_text())", "print(B('\\xa0<title>x</title>', 'html.parser').find('title').get_text())", "print(B('<title\\xa0>x</title>', 'html.parser').find('title').get_text())", "print(B('<title>x</title\\x85>', 'html.parser').find('title').get_text())", "print(B('<title>xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx</title>', 'html.parser').find('title').get_text())", "print(B('<html><head><title>x</title></head><body>&#1;</body></html>', 'html.parser').find('title').get_text())"]):
            check('bs4: atomic reject '+str(idx)+' '+statement[:90],rejection,bs_header+statement+'\n',line=4 if '\n' in statement else 3,marker='MUST_NOT_EXIST')
        def bs4_inert():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for decl in ('import bs4\n','import bs4 as X\n','from bs4 import BeautifulSoup\n','from bs4 import BeautifulSoup as S\n'):
                path.write_text(decl+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_bs4' not in b.stdout
        check('bs4: unused imports do not embed parser',bs4_inert)
        check("json: null/bools/integers including both i128 endpoints", positive,
              dump+'print(d(None), d(True), d(False), d(0), d(-7))\n'
              +'print(d(-170141183460469231731687303715884105728), '
              +'d(170141183460469231731687303715884105727, ensure_ascii=False))',
              golden312=b'null true false 0 -7\n-170141183460469231731687303715884105728 '
                        b'170141183460469231731687303715884105727\n')
        check("json: short escapes, mandatory escapes, raw slash, ASCII boundary", positive,
              dump+'s = \'\\x00\\x01\\b\\t\\n\\v\\f\\r\\x1f "\\\\/\\x7e\\x7f\'\n'
              +'print(d(s), d(s, ensure_ascii=True), d(s, ensure_ascii=False), sep="\\n")')
        check("json: BMP/non-BMP, no Unicode normalization and literal quote escaping", positive,
              'import json as мод\nfrom json import dumps as д\nfrom json import dumps as д\n'
              +'s = "Я/𐀀😀\\U0010ffffe\\u0301\\u2028\\u2029"\n'
              +'print(мод.dumps(s), д(s,ensure_ascii=False), sep="\\n")',
              golden312=(r'"\u042f/\ud800\udc00\ud83d\ude00\udbff\udfffe\u0301\u2028\u2029"'+'\n'
                         +'"Я/𐀀😀\U0010ffffe\u0301\u2028\u2029"\n').encode())
        check("json: mutable aliased int list reflected in later calls, earlier encoded string stable", positive,
              dump+'import heapq as h\nx = [4, 8]\ny = x\ns = d(y)\n'
              +'print(d(h.heappush(x,-3)), d(y,ensure_ascii=False), s, d([]))',
              golden312=b'null [-3, 8, 4] [4, 8] []\n')
        check("json: null inputs preserve effects, dynamic strings/booleans/integers evaluated once", positive,
              dump+'def say(s: str) -> str:\n print("once")\n return s\n'
              +'def emit() -> None:\n print("emit")\n'
              +'print(d(emit()), d(say("x")), d(2*3), d(7==6), sep=":")\n'
              +'print(d(print("shown")), d(not False,ensure_ascii=True))',
              golden312=b'emit\nonce\nnull:"x":6:false\nshown\nnull true\n')
        check("json: result behaves as str, nested dumps and short circuit", positive,
              dump+'t=d(d("Я",ensure_ascii=False))\nprint(t, len(t), t+"!", t==d(d("Я",ensure_ascii=False)))\n'
              +'print(False and bool(d(print("never"))),True or bool(d(print("never"))))')
        check("json: local function named dumps remains distinct", positive,
              'import json as j\ndef dumps(a: int) -> int:\n return a+2\nprint(j.dumps([dumps(5),-2]))',
              to_stdout=True, golden312=b'[7, -2]\n')
        check("json: earlier list item evaluated first even when following operand changes it", positive,
              dump+'import heapq as h\nxs=[1,4,8]\nprint(d([h.heappop(xs),h.heappop(xs)]), d(xs))',
              golden312=b'[1, 4] [8]\n')
        check("json: expression failure keeps input coordinates, no output", runtime_reject,
              dump+'import heapq as h\nempty=[]\nprint(d(h.heappop(empty)))', 4,
              token=b'IndexError:', python_error=b'IndexError:')
        for label, src, line in [
            ("no positional value", "d()", 2), ("two positional values", "d(1,False)", 2),
            ("keyword obj", "d(obj=2)", 2), ("starred call", "d(*[1])", 2),
            ("expanded kwargs", "d(3, **{'ensure_ascii':True})", 2),
            ("other keyword default", "d([], indent=None)", 2), ("compact separators", "d(1,separators=(',',':'))", 2),
            ("falsey non-bool", "d('x',ensure_ascii=0)", 2), ("dynamic flag", "x=True\nd('x',ensure_ascii=x)", 3),
            ("foldable flag", "d(1,ensure_ascii=not False)", 2), ("duplicate flag", "d(1,ensure_ascii=True,ensure_ascii=False)", 2),
            ("int outside i128", "d(170141183460469231731687303715884105728)", 2),
            ("float", "d(1.0)", 2), ("bytes", "d(b'x')", 2), ("complex", "d(3j)", 2),
            ("dict", "d({'x':1})", 2), ("tuple", "d((1,2))", 2), ("set", "d({1,2})", 2),
            ("nested list", "d([1,[2]])", 2), ("bool list", "d([1,True])", 2), ("str list", "d(['s'])", 2),
            ("lone high surrogate", r'd("\ud800")', 2), ("lone low surrogate", r'd("\udfff",ensure_ascii=False)', 2),
            ("explicit surrogate pair", r'd("\ud83d\ude00")', 2), ("first-class callable", "f=d", 2),
            ("from loads", "from json import loads", 2), ("module load", "import json\njson.load(4)", 3),
            ("special alias", "from json import dumps as __name__", 2), ("builtin alias", "import json as str", 2),
            ("module reassignment", "import json as j\nj=1", 3),
        ]:
            check("json: atomic rejection " + label, rejection, dump+src, line=line)

        sj = "import simplejson as s\nfrom simplejson import dumps as d, loads as l\n"
        def simplejson_native():
            folder,path=case(sj+"""
import heapq as h
def emit() -> None:
    print("once")
print(d(None), d(True), d(False), d(-170141183460469231731687303715884105728))
print(d(l('true')), d(l('false')), d(l('null')), l(' -0 '))
print(d(l('"\\\\uD83E\\\\uDD86"')), d(l('"Я/é"'), ensure_ascii=False))
print(d(l('"\\\\b\\\\t\\\\n\\\\r\\\\f\\\\/\\\\u0000"')))
x=l('[-2, 1, 3]')
y=x
h.heappush(y,4)
print(d(x),d(l('[]')), len(x), x[-1])
print(d(l('[1, -2, 3]')))
print(d(emit()))
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            code=rust.read_bytes();assert b'mod py_simplejson' in code and b'mod py_json' in code
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected=('null true false -170141183460469231731687303715884105728\ntrue false null 0\n'+r'"\ud83e\udd86"'+' "Я/é"\n'+r'"\b\t\n\r\f/\u0000"'+'\n[-2, 1, 3, 4] [] 4 4\n[1, -2, 3]\nonce\nnull\n').encode()
            assert got.returncode==0 and not got.stderr and got.stdout==expected,desc(got)
        check('simplejson: native encode/decode, unicode escapes, alias/fresh arrays and evaluation once',simplejson_native)
        for doc in (
            '', ' ', 'True','None','NaN','Infinity','-Infinity','1.5','1e2','+1','01','-01',
            '{}','{"x":1}','[[],1]','[true]','["a"]','[null]','[1,]','[1.2]','[1,2',
            '170141183460469231731687303715884105728','-170141183460469231731687303715884105729',
            '[170141183460469231731687303715884105728]','"\\uD800"','"\\uDC00"','"\\uD800x"','"\\uDC00\\uD800"',
            '"\x00"','"\\x20"','"\\u00gg"','"unclosed','1 2','\ufeff1','\u00a01','"'+('é'*2048)+'"',
        ):
            check('simplejson: reject unsupported JSON literal '+repr(doc)[:90],rejection,sj+f"l({doc!r})\n",line=3)
        for statement in (
            "l()","l('1',2)","l(s='1')","l('1',parse_int=int)","l(*['1'])","l(b'1')",
            "x='1'\nl(x)","l('1'+'2')","d(1.0)","d({'x':1})","d((1,2))","d([True])","d([1,[2]])",
            "d(1,2)","d(obj=2)","d(1,indent=2)","d(1,ensure_ascii=0)","d(1,ensure_ascii=not True)",
            "d(170141183460469231731687303715884105728)","d(b'1')","s.load('MUST_NOT_EXIST')",
            "from simplejson import *","from simplejson import load","import simplejson as str",
            "from simplejson import dumps as __builtins__","d=1","s=2","l(open('MUST_NOT_EXIST','w'))",
        ):
            check('simplejson: atomic reject '+statement,rejection,sj+statement+'\n',line=4 if statement.startswith("x='1'") else 3,marker='MUST_NOT_EXIST')
        def simplejson_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(sj+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_simplejson' not in b.stdout and b'mod py_json' not in b.stdout
        check('simplejson: unused imports do not embed runtime',simplejson_lazy)
        mp = "import msgpack as m\nfrom msgpack import packb as p, unpackb as u\n"
        def msgpack_native():
            folder,path=case(mp+"""
def echo(s: str) -> str:
    print("once")
    return s
print(p(echo("Я")) == b'\\xa2\\xd0\\xaf')
print(p(b'abc') == b'\\xc4\\x03abc', p(b'abc',use_bin_type=False) == b'\\xa3abc')
print(p(-33) == b'\\xd0\\xdf',p(128)==b'\\xcc\\x80',p(65536)==b'\\xce\\x00\\x01\\x00\\x00')
print(p(-9223372036854775808)==b'\\xd3\\x80\\x00\\x00\\x00\\x00\\x00\\x00\\x00')
print(p(18446744073709551615)==b'\\xcf\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff')
print(u(b'\\xcc\\x80'), u(b'\\xd3\\x80\\x00\\x00\\x00\\x00\\x00\\x00\\x00'))
print(u(b'\\xcf\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff'), u(b'\\xd0\\xff'))
print(u(b'\\xa3abc'), u(b'\\xa3abc',raw=True),u(b'\\xc4\\x03abc'))
print(u(b'\\xdb\\x00\\x00\\x00\\x03abc'),u(b'\\xc6\\x00\\x00\\x00\\x02\\xff\\x00',raw=True))
print(u(b'\\xa1\\xff',raw=True),p('')==b'\\xa0',p(b'')==b'\\xc4\\x00')
s="01234567890123456789012345678901"
print(p(s)[0],p(s,use_bin_type=False)[0])
""")
            rust=folder/'test.rs'; binary=folder/('test.exe' if os.name=='nt' else 'test')
            tr=run([sys.executable,converter,path,'-o',rust],folder);assert tr.returncode==0,desc(tr)
            code=rust.read_bytes();assert b'mod py_msgpack' in code and b'mod py_bytes' in code
            built=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert built.returncode==0,desc(built)
            elapsed['native']+=1
            path.unlink()
            got=run([binary],folder,run_env=native_env)
            expected=b"once\nTrue\nTrue True\nTrue True True\nTrue\nTrue\n128 -9223372036854775808\n18446744073709551615 -1\nabc b'abc' b'abc'\nabc b'\\xff\\x00'\nb'\\xff' True True\n217 218\n"
            assert got.returncode==0 and not got.stderr and got.stdout==expected,desc(got)
        check('msgpack: native scalar widths, raw/bin, UTF8, exact bytes and once',msgpack_native)
        for doc in (
            b'',b'\xc0',b'\xc1',b'\xc2',b'\xc3',b'\xca\0\0\0\0',b'\xcb'+bytes(8),
            b'\x90',b'\x80',b'\xd4\0\0',b'\xc7\0\0',b'\xa1',b'\xa0x',
            b'\xa1\xff',b'\xa3\xed\xa0\x80',b'\xa4\xf4\x90\x80\x80',b'\xc4',b'\xc4\x02x',
            b'\xc5\x10\x01'+b'x'*4097,b'\xdb\xff\xff\xff\xff',b'\xcc',b'\xcf'+bytes(7),b'\xd3'+bytes(9),b'\x01\x02',
        ):
            check('msgpack: reject unsupported or malformed scalar '+repr(doc)[:90],rejection,mp+f"u({doc!r})\n",line=3)
        for statement in (
            "u()","u(b'1',False)","u(p(1))","u('x')","u(b'1',raw=0)","u(b'1',raw=not True)",
            "u(b'1',use_list=True)","u(b'1',object_hook=print)","u(*[b'1'])","x=b'1'\nu(x)",
            "p()","p(1,False)","p(True)","p(None)","p(1.0)","p([])","p({'x':1})","p(1,use_bin_type=0)",
            "p(1,raw=True)","p(1,use_bin_type=not False)","p('"+'x'*4097+"')",
            "m.Unpacker()","m.pack(1,'MUST_NOT_EXIST')","from msgpack import *","from msgpack import load",
            "import msgpack as str","from msgpack import packb as __builtins__","m=1","p=2","u(open('MUST_NOT_EXIST','w'))",
        ):
            check('msgpack: atomic reject '+statement[:90],rejection,mp+statement+'\n',line=4 if statement.startswith("x=b'1'") else 3,marker='MUST_NOT_EXIST')
        check("msgpack: reject integer above u64 at runtime",runtime_reject,
              mp+"n=18446744073709551616\nprint(p(n))",4,token=b'msgpack integer outside')
        check("msgpack: reject integer below i64 at runtime",runtime_reject,
              mp+"n=-9223372036854775809\nprint(p(n))",4,token=b'msgpack integer outside')
        def msgpack_lazy():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            path.write_text(mp+'print(1)\n');b=run([sys.executable,converter,path],folder)
            assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_msgpack' not in b.stdout
        check('msgpack: unused imports do not embed runtime',msgpack_lazy)
        # Table A.1 is fixed to Unicode 3.2, not Python's default modern UCD.
        a1 = "from stringprep import in_table_a1 as q\n"
        check("stringprep A.1: assigned, newly assigned, unassigned, noncharacters, private use and null", positive,
              a1 + 'print(q("A"),q("😀"),q("\\u0221"),q("\\u0378"),q("\\ue000"),q("\\x00"))\n'
              + 'print(q("\\ufdcf"),q("\\ufdd0"),q("\\ufdef"),q("\\ufdf0"),q("\\ufffe"),q("\\U0010ffff"))',
              golden312=b"False True True True False False\nTrue False False False False False\n")
        check("stringprep A.1: Unicode aliases, repeated import, dynamic str; bool reuse and evaluation order", positive,
              'import stringprep as с\nfrom stringprep import in_table_a1 as ч\nfrom stringprep import in_table_a1 as ч\n'
              'def echo(s: str) -> str:\n print("once")\n return s\n'
              'x = ч(echo("😀"))\nprint(x, not x, с.in_table_a1("A"), str(x))\n'
              'print(False and ч(echo("")),True or ч(echo("xy")))',
              golden312=b"once\nTrue False False True\nFalse True\n")
        check("stringprep A.1: user function with same member name stays distinct", positive,
              'import stringprep as u\ndef in_table_a1(s: str) -> bool:\n return not u.in_table_a1(s)\n'
              'print(in_table_a1("A"), u.in_table_a1("A"))', golden312=b"True False\n")
        check("stringprep A.1: scalar after independent NFC composition", positive,
              a1+'from unicodedata import normalize\nprint(q(normalize("NFC", "e\\u0301")))')
        a1_type_error = b"TypeError: category() argument must be a unicode character, not str"
        for label, src, line in [
            ("empty", 'print(q(""))', 2),
            ("two ASCII scalars", 'print(q("ab"))', 2),
            ("emoji plus modifier", 'print(q("👍🏻"))', 2),
            ("decomposed text", 'print(q("e\\u0301"))', 2),
            ("two computed scalars", 's = "😀"\nprint(q(s+s))', 3),
        ]:
            check("stringprep A.1: runtime " + label, runtime_reject, a1+src, line,
                  token=a1_type_error, python_error=a1_type_error)
        for label, src, line in [
            ("zero arguments", "q()", 2), ("two arguments", "q('a','b')", 2),
            ("keyword", "q(code='A')", 2), ("keyword spread", "q(**{'code':'A'})", 2),
            ("starred", "q(*['A'])", 2), ("wrong int", "q(65)", 2), ("wrong bool", "q(True)", 2),
            ("wrong bytes", "q(b'A')", 2), ("wrong none", "q(None)", 2), ("wrong list", "q([65])", 2),
            ("wrong float", "q(65.0)", 2), ("result passed as str", "q(q('A'))", 2),
            ("lone high surrogate", r'q("\ud800")', 2), ("lone low surrogate", r'q("\udfff")', 2),
            ("explicit surrogate pair", r'q("\ud83d\ude00")', 2), ("first-class function", "g=q", 2),
            ("unavailable member", "from stringprep import in_table_b1", 2),
            ("no other mapping", "import stringprep as s\ns.map_table_b2('a')", 3),
            ("builtin alias", "import stringprep as len", 2),
            ("special alias", "from stringprep import in_table_a1 as __name__", 2),
            ("module reassignment", "import stringprep as p\np='A'", 3),
            ("parameter shadows alias", "def only(q: str) -> str:\n return q\nprint(only('a'))", 2),
        ]:
            check("stringprep A.1: atomic rejection " + label, rejection, a1+src, line=line)

        pp = "from pprint import pformat as fmt\n"
        check("pformat: brackets, negative width, exact fit, singleton and empty goldens", positive,
              pp + "for w in range(-1, 0):\n print(fmt([],width=w))\n print(fmt([-12],width=w))\n"
              + "print(fmt([-12,3],width=8))\nprint(fmt([-12,3],width=7))\nprint(fmt([1,2],width=1))",
              golden312=b"[]\n[-12]\n[-12, 3]\n[-12,\n 3]\n[1,\n 2]\n")
        digits26 = ",".join("0" for _ in range(26))
        # repr length 3*n for zeros: 78. Turn two zeros into 10s -> 80,
        # three -> 81. Use aliases and compare the actual string as a string.
        check("pformat: default width 80 and one past the closing bracket", positive,
              "import pprint as м\nfrom pprint import pformat as п\nfrom pprint import pformat as п\n"
              + f"a=[{digits26.replace('0','10',2)}]\nb=[{digits26.replace('0','10',3)}]\n"
              + 'print(м.pformat(a) == str(a), п(b) == str(b), len(п(b)) - len(str(b)))',
              golden312=b"True False 25\n")
        check("pformat: width expression mutates same heap, arguments once, in order", positive,
              pp + "from heapq import heappop as pop\nimport copy\n"
              + "def logged(x: int) -> int:\n print(x)\n return x\n"
              + "h=[1,2,3]\nother=h\nprint(fmt(h,width=pop(other)))\nprint(h)\n"
              + "print(fmt(copy.copy(h),width=pop(h)))\nprint(h)\n"
              + "print(fmt([logged(-2), logged(5)],width=logged(3)))\n"
              + 'print(False and (fmt([logged(77)],width=0) == ""))',
              golden312=b"[2,\n 3]\n[2, 3]\n[2,\n 3]\n[3]\n-2\n5\n3\n[-2,\n 5]\nFalse\n")
        lo, hi = -(1 << 127), (1 << 127) - 1
        check("pformat: i128 width bounds, signs, dynamic width, string operators", positive,
              pp + f'xs=[{lo},0,{hi}]\nwide={hi}\nsmall={lo}\n'
              + 'print(fmt(xs,width=wide))\nprint("!" + fmt(xs,width=small) + "!")\n'
              + 'print(fmt([1, -3], width=len("python")))\nprint(xs)')
        check("pformat: unrelated function with same member name remains callable", positive,
              "import pprint as lib\ndef pformat(x: int) -> int:\n return x+1\n"
              'print(pformat(8), lib.pformat([3,5], width=6))')
        for label, src, line, msg in [
            ("zero rejected even for empty list", "print(fmt([],width=0))", 2, b"ValueError: width must be != 0"),
            ("dynamic zero", "x=-2\nprint(fmt([5,2],width=x+2))", 3, b"ValueError: width must be != 0"),
            ("bad list evaluated before zero width", "print(fmt([1//0],width=0))", 2, b"ZeroDivisionError"),
            ("width error before rendering", "print(fmt([1,2],width=2//0))", 2, b"ZeroDivisionError"),
        ]:
            check("pformat: runtime " + label, runtime_reject, pp+src, line,
                  token=b"integer division by zero" if msg == b"ZeroDivisionError" else msg, python_error=msg)
        for label, src, line in [
            ("missing list", "fmt()", 2), ("two positional args", "fmt([1],2)", 2),
            ("object keyword", "fmt(object=[1])", 2), ("starred list", "fmt(*[[1,2]])", 2),
            ("expanded kwargs", "fmt([1],**{'width':1})", 2), ("unknown option", "fmt([],foo=2)", 2),
            ("repeat option", "fmt([],width=1,width=2)", 2),
            ("indent", "fmt([2],indent=1)", 2), ("depth", "fmt([],depth=None)", 2),
            ("compact", "fmt([],compact=False)", 2), ("sort_dicts", "fmt([],sort_dicts=True)", 2),
            ("underscore_numbers", "fmt([],underscore_numbers=False)", 2),
            ("string width", "fmt([],width='3')", 2), ("float width", "fmt([],width=2.5)", 2),
            ("bool width", "fmt([],width=True)", 2), ("big width", f"fmt([],width={hi+1})", 2),
            ("tuple", "fmt((1,2))", 2), ("mapping", "fmt({1:2})", 2), ("none", "fmt(None)", 2),
            ("bare int", "fmt(1)", 2), ("nested list", "fmt([[1,2]])", 2),
            ("bool item", "fmt([1,True])", 2), ("float item", "fmt([1,2.0])", 2),
            ("large item", f"fmt([{lo-1}])", 2), ("generator", "fmt(i for i in [1,2])", 2),
            ("PrettyPrinter", "from pprint import PrettyPrinter", 2),
            ("pprint routine", "import pprint as p\np.pprint([1])", 3),
            ("module shadows a builtin", "import pprint as list", 2),
            ("from alias shadows a builtin", "from pprint import pformat as str", 2),
            ("as a value", "g=fmt", 2),
        ]:
            check("pformat: atomic rejection " + label, rejection, pp+src, line=line)

        sm = "from difflib import SequenceMatcher as M\n"
        pairs = [
            ("", ""), ("é", ""), ("", "😎"), ("abc", "ABC"), ("xyz", "xxxyzxx"), ("中😺", "😺中"),
            ("tide", "diet"), ("diet", "tide"), ("ab", "acab"), ("abbbba", "baaab"),
            ("a ba\r\n", "ba\ra"), ("é", "e\u0301"), ("A😺B", "A😸B"), ("x\x00\U0010ffff", "y\x00\U0010ffff"),
            ("x" + "r" * 203, "y" + "r" * 203), ("X" + "aba" * 80 + "Y", "Z" + "bab" * 80 + "Q"),
            (" ab:ab: a", " a:ba: ab"), ("👩\u200d💻👩", "👩👩\u200d💻"),
        ]
        check("SequenceMatcher.ratio: Unicode scalar counts, tie order, empty and popular runs", positive,
              sm + "def score(a: str, b: str) -> float:\n return M(None, a, b, autojunk=False).ratio()\n"
              + "".join(f"print(score({a!r}, {b!r}))\n" for a, b in pairs), exact_floats=True)
        check("SequenceMatcher.ratio: aliases, order, once-only evaluation and inactive branches", positive, r"""
            import difflib as diff
            from difflib import SequenceMatcher as Сравнить
            from difflib import SequenceMatcher as Сравнить
            def side(label: str) -> str:
                print(label)
                return label + "!"
            q = diff.SequenceMatcher(None, side("L"), side("R"), autojunk=False).ratio()
            print(q, False and (Сравнить(None, side("bad1"), side("bad2"), autojunk=False).ratio() > 0.0))
            print(Сравнить(None, side("R"), side("L"), autojunk=False).ratio() == q)
        """)
        check("SequenceMatcher.ratio: left input fails before right input is evaluated", runtime_reject,
              sm + 'def right() -> str:\n print("must not run")\n return "b"\n'
              + 'print(M(None, str(1 // 0), right(), autojunk=False).ratio())',
              5, token=b"zero", python_error=b"ZeroDivisionError")
        check("SequenceMatcher.ratio: namespace does not capture an unrelated function", positive,
              'import difflib as d\ndef SequenceMatcher(n: int) -> int:\n return n+1\n'
              'print(SequenceMatcher(3), d.SequenceMatcher(None,"a","a",autojunk=False).ratio())')
        for why, src, line in [
            ("implicit option", 'M(None,"a","b").ratio()', 2),
            ("enabled option", 'M(None,"a","b",autojunk=True).ratio()', 2),
            ("int is not False", 'M(None,"a","b",autojunk=0).ratio()', 2),
            ("variable False", 'x=False\nM(None,"a","b",autojunk=x).ratio()', 3),
            ("positional option", 'M(None,"a","b",False).ratio()', 2),
            ("unknown keyword", 'M(None,"a","b",autojunk=False,extra=1).ratio()', 2),
            ("variable junk", 'x=False\nM(x,"a","b",autojunk=False).ratio()', 3),
            ("filter", 'M(str,"a","b",autojunk=False).ratio()', 2),
            ("int left", 'M(None,1,"",autojunk=False).ratio()', 2),
            ("list right", 'M(None,"",[],autojunk=False).ratio()', 2),
            ("keyword a/b", 'M(None,a="a",b="b",autojunk=False).ratio()', 2),
            ("missing third argument", 'M(None,"a",autojunk=False).ratio()', 2),
            ("starred constructor", 'M(None,*["a"],"b",autojunk=False).ratio()', 2),
            ("expanded kwargs", 'M(None,"","",**{"autojunk": False}).ratio()', 2),
            ("object stored", 'x=M(None,"a","b",autojunk=False)', 2),
            ("bare method", 'x=M(None,"a","b",autojunk=False).ratio', 2),
            ("ratio positional", 'M(None,"a","b",autojunk=False).ratio(1)', 2),
            ("ratio keyword", 'M(None,"a","b",autojunk=False).ratio(x=1)', 2),
            ("other method", 'M(None,"a","b",autojunk=False).quick_ratio()', 2),
            ("another API", "import difflib as d\nd.get_close_matches('a',[])", 3),
            ("star import", "from difflib import *", 2),
            ("module as builtin", "import difflib as print", 2),
            ("member as builtin", "from difflib import SequenceMatcher as str", 2),
            ("lone surrogate", r'M(None,"a","\ud800",autojunk=False).ratio()', 2),
        ]:
            check("SequenceMatcher.ratio: atomic rejection: " + why, rejection, sm + src, line=line)

        # Exact byte-level goldens keep the target UCD stable when a newer
        # Python is used as the frontend. On 3.12 also compare to the oracle.
        nfc_cases = [
            ("", ""), ("ascii\r\n\x00", "ascii\r\n\x00"),
            ("Cafe\u0301", "Café"), ("е\u0308", "ё"), ("и\u0306", "й"),
            ("A\u030a\u0301", "\u01fa"), ("\u212b", "Å"), ("\u2126", "Ω"),
            ("A\u030b\u030a", "A\u030b\u030a"),  # equal CCC blocks composition
            ("A\u0316\u030a", "Å\u0316"),       # lower CCC does not block it
            ("\u0301\u0316\u0300", "\u0316\u0301\u0300"),
            ("\u0958", "\u0915\u093c"), ("\u0344", "\u0308\u0301"),
            ("\u0f73", "\u0f71\u0f72"), ("\u09c7\u09be", "\u09cb"),
            ("\u1100\u1161", "가"), ("\u1100\u1161\u11a8", "각"),
            ("가\u11a8", "각"), ("\u1112\u1175\u11c2", "힣"),
            ("\u1100\u0316\u1161", "\u1100\u0316\u1161"),
            ("Ａﬁ①", "Ａﬁ①"), ("👩\u200d💻✈\ufe0f", "👩\u200d💻✈\ufe0f"),
            ("a\U0001e4ec\u0323", "ạ\U0001e4ec"),  # CCC 232 since 15.0
            ("\U000105d2\u0307", "\U000105d2\u0307"),  # unassigned in 15.0
            ("\U0010ffffA\u0301\x00", "\U0010ffffÁ\x00"),
        ]
        nfc_lead = "from unicodedata import normalize as n\n"
        check("unicodedata.normalize: NFC 15.0 ordering, blocking, Hangul, exclusions, UTF-8/EOF", positive,
              nfc_lead + "".join(f'print(n("NFC", {src!r}))\n' for src, _ in nfc_cases),
              golden312="".join(dst + "\n" for _, dst in nfc_cases).encode("utf-8"))
        check("unicodedata.normalize: explicit imports, Unicode aliases, dynamic str results", positive, r"""
            import unicodedata as ud
            from unicodedata import normalize
            from unicodedata import normalize as склеить
            from unicodedata import normalize as склеить
            def word(s: str) -> str:
                return удлинить(s) + "\u0301"
            def удлинить(s: str) -> str:
                return s + "е"
            x = word("мор")
            y = склеить("NFC", x)
            print(y == ud.normalize("NFC", x), len(normalize("NFC", x)), x)
            print(склеить("NFC", "A" + "\u0300"), normalize("NFC", y), sep="!")
        """)
        check("unicodedata.normalize: dynamic argument evaluated once and only on a live branch", positive, r"""
            import unicodedata as ud
            from unicodedata import normalize as n
            def mark(i: int) -> str:
                print(i)
                return "e\u0301" + str(i)
            print(n("NFC", ud.normalize("NFC", mark(1))))
            print(n("NFC", mark(2)) if False else mark(3))
        """)
        check("unicodedata.normalize: an unrelated function named normalize remains callable", positive, r"""
            import unicodedata as u
            def normalize(s: str) -> str:
                return s + "!"
            print(normalize("e\u0301"), u.normalize("NFC", "e\u0301"))
        """)
        deep = "word"
        for level in range(200):
            deep = ("u.normalize('NFC', " if level % 2 else "n('NFC', ") + deep + ")"
        check("unicodedata.normalize: 200 checked nested NFC operations collapse", positive,
              nfc_lead + "import unicodedata as u\nword='и\\u0306'\nx=" + deep + "\nprint(x)")
        check("unicodedata.normalize: dynamic input error is not swallowed", runtime_reject,
              nfc_lead + "from heapq import heappop\nempty=[]\nx=n('NFC',str(heappop(empty)))",
              4, b"IndexError", b"IndexError")
        check("unicodedata.normalize: never execute input to discover a form", rejection,
              nfc_lead + "n(open('nfc-marker','w'), 'hello')", marker="nfc-marker")
        for label, src, line in [
            ("NFD", "n('NFD','x')", 2), ("NFKC", "n('NFKC','Ａ')", 2), ("NFKD", "n('NFKD','')", 2),
            ("empty form and empty text", "n('', '')", 2), ("lowercase", "n('nfc','')", 2),
            ("computed form", "n('NF' + 'C','')", 2), ("variable form", "form='NFC'\nn(form,'e')", 3),
            ("bytes form", "n(b'NFC','')", 2), ("bool input", "n('NFC',True)", 2),
            ("int input", "n('NFC',5)", 2), ("bytes input", "n('NFC',b'x')", 2),
            ("list input", "n('NFC',[3])", 2), ("none input", "n('NFC',None)", 2),
            ("surrogate", r"n('NFC','\ud800')", 2), ("one argument", "n('NFC')", 2),
            ("extra argument", "n('NFC','x','y')", 2), ("keyword", "n('NFC', unistr='x')", 2),
            ("unpack", "n(*('NFC','x'))", 2), ("kwargs", "n(**{})", 2),
            ("inner form", "n('NFC',n('NFKD','s'))", 2), ("inner arity", "n('NFC',n())", 2),
            ("inner keyword", "n('NFC',n(form='NFC', unistr='x'))", 2),
            ("inner unpack", "n('NFC',n('NFC',*['x']))", 2),
            ("other API", "import unicodedata as u\nu.name('a')", 3),
            ("other import", "from unicodedata import ucd_3_2_0", 2),
            ("version attr", "import unicodedata as u\nprint(u.unidata_version)", 3),
            ("star import", "from unicodedata import *", 2),
            ("relative import", "from .unicodedata import normalize", 2),
            ("late import", "x=1\nimport unicodedata", 3), ("stored callable", "f=n", 2),
            ("builtin alias", "import unicodedata as print", 2), ("special alias", "import unicodedata as __doc__", 2),
            ("normalized keyword alias", "from unicodedata import normalize as ｉｆ", 2),
            ("shadow parameter", "def f(n:str)->str:\n    return n", 2),
            ("shadow binding", "n='x'", 2), ("different import alias", "import math as n", 2),
        ]:
            check("unicodedata.normalize: atomically rejects " + label, rejection, nfc_lead + src, line=line)

        # These byte-level golden vectors pin the 3.12 rules even on Python
        # 3.14+, which changed the meaning of whitespace-only lines.
        vectors = [
            ("", ""), (" \t", ""), ("\t\n \n\t ", "\n\n"), ("\n\n", "\n\n"),
            ("\t\n  a\n  b", "\na\nb"), ("  a\n\n    b\n", "a\n\n  b\n"),
            ("  a\n\tb\n", "  a\n\tb\n"), (" \ta\n  b", "\ta\n b"),
            ("\t  a\n\t b\n\t", " a\nb\n"), ("x\n \t\n  y", "x\n\n  y"),
            ("  x\r\n  \r\n  y\r\n", "x\r\n\r\ny\r\n"),
            ("  a\r\n\r\n  b", "  a\r\n\r\n  b"), ("  x\r  y", "x\r  y"),
            ("  x\n\v\n  y", "  x\n\v\n  y"), ("  x\n\f\n  y", "  x\n\f\n  y"),
            ("  a\n\u00a0\n  b", "  a\n\u00a0\n  b"), ("  x\u2028  y", "x\u2028  y"),
            ("  天\n  e\u0301\n   🙂 ", "天\ne\u0301\n 🙂 "),
            ("\tx \r\n\t\x00 \t", "x \r\n\x00 \t"),
        ]
        check("textwrap.dedent: byte-exact CPython 3.12 whitespace, LF/EOF and Unicode goldens", positive,
              "from textwrap import dedent as d\n" + "".join(
                  f"print(d({sample!r}))\n" for sample, _ in vectors),
              golden312="".join(result + "\n" for _, result in vectors).encode("utf-8"))
        check("textwrap.dedent: local/qualified/direct imports, composed strings and ordinary str result", positive,
              r"""
            import textwrap as tw
            from textwrap import dedent
            from textwrap import dedent as _d
            from textwrap import dedent as _d
            from typing import cast
            def clean(msg: str) -> str:
                return _d(msg)
            raw = "  пирог\n    чай"
            print(tw.dedent(raw) == clean(raw), len(dedent(raw)), bool(_d("  ")))
            prefix = "\t "
            print(clean(cast(int, prefix + "я\n" + prefix + "ты")), raw, sep="|")
            print(f"итог: {_d('  привет')}")
        """)
        check("textwrap.dedent: evaluate a source exactly once and only on a live branch", positive, r"""
            from textwrap import dedent as d
            def get(x: int) -> str:
                print(x)
                return "  " + str(x)
            first = d(d(get(1)))
            print(first, d(get(2)) if first else d(get(3)))
        """)
        check("textwrap.dedent: no implicit global dedent, legal unrelated function of same name", positive, """
            import textwrap as tw
            def dedent(x: str) -> str:
                return "user:" + x
            print(dedent("  x"), tw.dedent("  x"))
        """)
        deep = "'  x'"
        for level in range(200):
            deep = ("cli.dedent(" if level % 2 else "strip_indent(") + deep + ")"
        check("textwrap.dedent: 200 direct or aliased calls do not overflow the Rust parser", positive,
              "import textwrap as cli\nfrom textwrap import dedent as strip_indent\nx=" + deep + "\nprint(x)")
        lead = "from textwrap import dedent as d\n"
        check("textwrap.dedent: runtime error from the single evaluated source is not swallowed", runtime_reject,
              lead + "from heapq import heappop\nempty=[]\nx=d(str(heappop(empty)))", 4, b"IndexError", b"IndexError")
        check("textwrap.dedent: invalid input code is never executed while translating", rejection,
              lead + "d(open('dedent-marker','w'))", marker="dedent-marker")
        for label, expr in [
                ("integer", "2"), ("float", "1.5"), ("bool", "True"), ("None", "None"),
                ("complex", "2j"), ("bytes", "b' x'"), ("list", "[2]"), ("tuple", "(1,2)"),
                ("object", "{}"), ("stored callable", "d"), ("lone surrogate", r"'\ud800'")]:
            check("textwrap.dedent: rejects " + label, rejection, lead + f"res=d({expr})")
        for label, src, line in [
                ("missing argument", "d()", 2), ("two arguments", "d('x', 'y')", 2),
                ("keyword", "d(text=' x')", 2), ("unpacking", "d(*[' x'])", 2),
                ("mapping unpack", "d(**{'text':' x'})", 2), ("nested keyword", "d(d(text='x'))", 2),
                ("nested arity", "d(d())", 2), ("nested unpack", "d(d(*['x']))", 2),
                ("module as callable", "import textwrap as tw\nx=tw('x')", 3),
                ("stored function", "saved=d", 2), ("another function", "import textwrap as tw\ntw.wrap('x')", 3),
                ("unimplemented API", "from textwrap import indent", 2), ("star import", "from textwrap import *", 2),
                ("relative import", "from .textwrap import dedent", 2), ("late import", "x=1\nimport textwrap", 3),
                ("reused variable", "d=7", 2), ("reused as parameter", "def fun(d:str)->str:\n    return d", 2),
                ("reused as function", "def d(x:str)->str:\n    return x", 2),
                ("incompatible import", "import math as d", 2), ("module attr write", "import textwrap\ntextwrap.dedent=2", 3),
                ("builtin alias", "from textwrap import dedent as bytes", 2), ("special alias", "import textwrap as __name__", 2),
                ("normalized keyword alias", "from textwrap import dedent as ｉｆ", 2)]:
            check("textwrap.dedent: atomically rejects " + label, rejection, lead + src, line=line)
        check("copy.copy: detached list versus normal assignment aliases, both mutation directions", positive, """
            import copy
            from heapq import heappush, heappop
            source = [1, 6, 3, 10]
            alias = source
            result = copy.copy(source)
            peer = result
            print(source == result, result[-1], str(result), len(result))
            heappush(alias, -3)
            print(source, alias, result, peer)
            heappush(peer, 0)
            print(source, alias, result, peer)
            print(heappop(source), heappop(result))
            print(source, alias, result, peer)
        """)
        check("copy.copy: aliases, rebinding a source, chain assignment, snapshots of snapshots", positive, """
            import copy as cm
            from copy import copy as clone
            from copy import copy as clone
            from heapq import heappush
            primary = []
            previous = primary
            primary = clone(primary)
            lhs = rhs = cm.copy(primary)
            fork = clone(clone(lhs))
            heappush(previous, 7)
            heappush(primary, 11)
            heappush(lhs, -4)
            heappush(fork, 1)
            print(previous, primary, lhs, rhs, fork, bool(clone([])))
        """, to_stdout=True)
        check("copy.copy: preserves exact integer bounds, duplicates and non-heap order", positive, """
            from copy import copy
            import heapq
            unsorted = [7, -170141183460469231731687303715884105728, 0, 7, 170141183460469231731687303715884105727]
            snapshot = copy(unsorted)
            print(snapshot, snapshot == unsorted)
            print(heapq.heappop(snapshot))
            print(snapshot, unsorted, f"{copy([3,3,2,1])}")
        """)
        check("copy.copy: evaluate list elements once in source order, preserving chosen branches", positive, """
            import copy as mod
            from copy import copy as snapshot
            from heapq import heappop, heappush
            from typing import cast
            h = [2, 4, 8, 6]
            empty = []
            xs = snapshot([heappop(h), heappop(h)] if True else [heappop(empty)])
            print(xs, h)
            ys = mod.copy(cast(int, xs))
            heappush(ys, -2)
            print(xs, ys)
            print(snapshot(h), heappop(h), h)
            print(False and bool(snapshot([heappop(empty)])), True or bool(snapshot([heappop(empty)])))
        """)
        check("copy.copy: inside a function and loop; independent storage on every evaluation", positive, """
            from copy import copy
            from heapq import heappush, heappop
            def f(x: int) -> int:
                a = [x, x + 1]
                b = copy(a)
                total = 0
                for n in range(5):
                    c = copy(b)
                    heappush(c, -n - 1)
                    total = total + heappop(c)
                    print(a, b, c)
                return total
            print(f(2))
        """)
        check("copy.copy: iterating a stored snapshot is unaffected by mutations of its source", positive, """
            from copy import copy
            from itertools import islice
            from heapq import heappop
            source = [1, 3, 5]
            snapshot = copy(source)
            for item in islice(snapshot, 3):
                print(item, heappop(source))
            print(source, snapshot)
        """)
        check("copy is not an implicit builtin and remains available as a user function name", positive, """
            def copy(x: int) -> int:
                return x + 3
            print(copy(7))
        """)
        chain = "a"
        for i in range(200):
            chain = ("clone(" if i % 2 else "cp.copy(") + chain + ")"
        check("copy.copy: 200 nested native snapshots do not overflow compiler expression depth", positive,
              "from copy import copy as clone\nimport copy as cp\nfrom heapq import heappush\n"
              f"a=[9,7,5]\nb={chain}\nheappush(b,-100)\nprint(a,b)\n")
        head = "from copy import copy as clone\n"
        check("copy.copy: operand failures remain observable at their source", runtime_reject,
              head + "from heapq import heappop\nempty=[]\nxs=clone([heappop(empty)])",
              4, b"IndexError", b"IndexError")
        check("copy.copy: empty copied list index retains normal runtime error", runtime_reject,
              head + "i=0\nprint(clone([])[i])", 3, b"IndexError", b"IndexError")
        check("copy.copy: unsupported operand code is never executed during translation", rejection,
              head + "x=clone([open('copy-marker','w')])", marker="copy-marker")
        for label, expr in [
                ("dict", "{1:2}"), ("empty dict", "{}"), ("tuple", "(1,2)"), ("empty tuple", "()"),
                ("str", "'x'"), ("bool", "True"), ("int", "1"), ("None", "None"),
                ("float", "1.5"), ("complex", "1j"), ("nested list", "[[1]]"), ("bool in list", "[False]"),
                ("mixed list", "[1, 2.]"), ("out-of-range int", "[170141183460469231731687303715884105728]"),
                ("generator", "(i for i in range(2))"), ("stored callable", "clone")]:
            check(f"copy.copy: rejects {label}, atomically", rejection, head + f"res=clone({expr})")
        for label, src, line in [
                ("missing operand", "x=clone()", 2), ("two arguments", "x=clone([],[])", 2),
                ("keyword", "x=clone(x=[1])", 2), ("unpacking", "x=clone(*[[1]])", 2),
                ("nested keyword", "x=clone(clone(x=[]))", 2), ("nested arity", "x=clone(clone())", 2),
                ("nested unpack", "x=clone(clone(*[[1]]))", 2),
                ("assignment to import", "clone=4", 2), ("param shadows import", "def f(clone:int)->int:\n    return clone", 2),
                ("function shadows import", "def clone()->int:\n    return 3", 2),
                ("changing module alias", "import math as clone", 2),
                ("module as callable", "import copy as cp\nx=cp([])", 3),
                ("namespace instance", "from types import SimpleNamespace as N\nx=clone(N(a=2))", 3),
                ("non-int result list", "from collections import Counter as C\nx=clone(C([1]).most_common(1))", 3),
                ("decimal digits", "from decimal import Decimal as D\nx=clone(D('2').as_tuple().digits)", 3),
                ("deepcopy", "import copy\nx=copy.deepcopy([1])", 3),
                ("deepcopy import", "from copy import deepcopy", 2),
                ("star import", "from copy import *", 2),
                ("dunder alias", "from copy import copy as __name__", 2),
                ("builtin alias", "import copy as bytes", 2)]:
            check(f"copy.copy: rejects {label} without producing Rust", rejection, head + src, line=line)
        six_prefix = 'import six as S\nfrom six import iteritems as I, string_types as T\n'
        def six_native_smoke():
            folder,path=case(six_prefix+'''def key(x: int) -> str:
    print("key",x)
    return str(x)
def val(x: int) -> int:
    print("val",x)
    return x
k="old"
v=99
for k,v in I({key(1):val(10),key(2):val(20),key(1):val(30),"🌎":val(40)}):
    print(k,v)
print(k,v)
for [k,v] in S.iteritems({}):
    print("bad")
print(k,v)
for k,v in I({"a":2,"b":3,"c":4}):
    print(k,v)
    if v==2:
        continue
    break
print(k,v)
print(isinstance("a",T),isinstance(7,S.string_types),isinstance(b"a",T),isinstance(None,T),isinstance(1j,T),isinstance(1.0,T),isinstance(False,T))
print(isinstance(isinstance(str(val(2)),T),T),False and isinstance(val(3),T),isinstance(val(4),T))
''')
            rust=folder/'test.rs';binary=folder/'test';t=run([sys.executable,converter,path,'-o',rust],folder);assert t.returncode==0,desc(t)
            assert b'mod py_six' in rust.read_bytes()
            b=run([rustc,'--edition=2021',rust,'-o',binary],folder);assert b.returncode==0,desc(b);path.unlink();elapsed['native']+=1
            got=run([binary],folder,run_env=native_env)
            expected='key 1\nval 10\nkey 2\nval 20\nkey 1\nval 30\nval 40\n1 30\n2 20\n🌎 40\n🌎 40\n🌎 40\na 2\nb 3\nb 3\nTrue False False False False False False\nval 2\nval 4\nFalse False False\n'.encode()
            assert got.returncode==0 and got.stdout==expected and not got.stderr,desc(got)
        check('six: native insertion order, duplicate, type selector, evaluation once and lazy',six_native_smoke)
        for statement in (
                'v=I({"a":1})','print(I({"a":1}))','for k in I({"a":1}):\n    print(k)',
                'for k,k in I({}):\n    print(k)','for k,v,w in I({}):\n    print(k)',
                'for k,*v in I({}):\n    print(k)','for k,v in I():\n    print(k)',
                'for k,v in I({},{}):\n    print(k)','for k,v in I(d={}):\n    print(k)',
                'for k,v in I(*[{}]):\n    print(k)','for k,v in I({**{}}):\n    print(k)',
                'for k,v in I({1:2}):\n    print(k)','for k,v in I({"a":True}):\n    print(k)',
                'for k,v in I({"a":"b"}):\n    print(k)','for k,v in I([1]):\n    print(k)',
                'for k,v in I(open("MUST_NOT_EXIST","w")):\n    print(k)',
                'for k,v in I({}):\n    pass\nelse:\n    pass',
                'for k,v in I({'+','.join(['"a":1']*4097)+'}):\n    print(k)',
                'print(T)','print(S.string_types)','x=T','T()','print(isinstance([1],T))',
                'print(isinstance(1,T, T))','print(isinstance(1,classinfo=T))',
                'print(isinstance(*[1],T))','print(isinstance(1,(T,)))',
                'from six import *','from six import PY3','from six.moves import range',
                'import six as print','from six import string_types as __builtins__',
                'T=1','I=1','S=1'):
            check('six: atomic reject '+statement[:140],rejection,six_prefix+statement+'\n',line=3,marker='MUST_NOT_EXIST')
        check('six: key cap runtime reject',runtime_reject,six_prefix+'for k,v in I({'+repr('я'*2049)+':2}):\n    print(k)',3,b'key exceeds 4096 UTF-8 bytes')
        check('six: string check preserves argument failure',runtime_reject,six_prefix+'print(isinstance(1//0,T))',3,b'division by zero')
        def six_runtime_inclusion():
            folder,path=case('print(1)\n');a=run([sys.executable,converter,path],folder)
            for imp in ('import six\n','import six as S\n','from six import iteritems as I\n','from six import string_types as T\n'):
                path.write_text(imp+'print(1)\n');b=run([sys.executable,converter,path],folder)
                assert a.returncode==b.returncode==0 and a.stdout==b.stdout and b'mod py_six' not in b.stdout
        check('six: unused imports leave generated source unchanged',six_runtime_inclusion)
        check("numbers.Integral: four scalar types, aliases and i128 endpoints", positive, """
            import numbers
            import numbers as ns
            from numbers import Integral as _I
            from numbers import Integral
            from numbers import Integral
            low = -170141183460469231731687303715884105728
            high = 170141183460469231731687303715884105727
            print(isinstance(low, numbers.Integral), isinstance(high, _I), isinstance(0, ns.Integral))
            print(isinstance(False, Integral), isinstance(True, numbers.Integral))
            print(isinstance(4.0, Integral), isinstance(-0.0, _I), isinstance(1e-300, ns.Integral))
            flag: bool = isinstance("12", ns.Integral)
            print(flag, isinstance("", _I), isinstance("壹", _I), isinstance(flag, _I))
        """)
        check("numbers.Integral: evaluate once in order and only on a live branch", positive, """
            from numbers import Integral as I
            def tap(x: int) -> int:
                print("visit", x)
                return x
            def test(x: float) -> bool:
                return isinstance(x, I)
            print(isinstance(tap(1), I), isinstance(str(tap(2)), I), isinstance(float(tap(3)), I))
            result = isinstance(isinstance(str(tap(4)), I), I)
            print(result, test(0.0), False and isinstance(tap(5), I), True or isinstance(tap(6), I))
            print(f"{isinstance(tap(7), I)}" if result else str(isinstance(tap(8), I)))
        """, to_stdout=True)
        check("numbers.Integral: consuming values changes the shared heap even for false tests", positive, """
            from numbers import Integral
            from heapq import heappop
            h = [2, 4, 8, 6]
            alias = h
            while isinstance(heappop(h), Integral) and len(h) > 2:
                print(alias)
            print(isinstance(str(heappop(alias)), Integral), h, isinstance(bool(heappop(h)), Integral), h)
        """)
        check("numbers.Integral: test actual cast/former adapter values, not the written hints", positive, """
            import numbers as n
            from typing import cast
            from types import SimpleNamespace
            from enum import IntEnum
            class Level(IntEnum):
                HIGH = 8
            print(isinstance(cast(int, "7"), n.Integral), isinstance(cast(str, 7), n.Integral))
            print(isinstance(SimpleNamespace(x=3).x, n.Integral), isinstance(Level.HIGH.value, n.Integral))
            print(isinstance(Level.HIGH.name, n.Integral), isinstance(3 > 2, n.Integral))
        """)
        check("numbers.Integral: 200 parenthesized tests produce a flat native expression", positive,
              "from numbers import Integral as I\nflag = " + "isinstance(" * 200
              + "'0'" + ", I)" * 200 + "\nprint(flag)")
        check("isinstance remains available as an ordinary user function name", positive, """
            import numbers
            def isinstance(x: int, y: int) -> int:
                return x - y
            print(isinstance(8, 2))
        """)
        check("isinstance remains available as a parameter or ordinary variable", positive, """
            def f(isinstance: int) -> int:
                return isinstance * 2
            isinstance = 11
            print(f(isinstance), isinstance)
        """)
        check("previously supported imported callable named isinstance keeps its behavior", positive, """
            from operator import abs as isinstance
            print(isinstance(-42))
        """)
        num_import = "from numbers import Integral as I\n"
        for expr, token, cls in (
                ("isinstance(1 // 0, I)", b"division by zero", b"ZeroDivisionError"),
                ("isinstance(str([][0]), I)", b"IndexError", b"IndexError"),
                ("isinstance(isinstance(float(1 // 0), I), I)", b"division by zero", b"ZeroDivisionError")):
            check(f"numbers.Integral preserves argument error in {expr}", runtime_reject,
                  num_import + "print(\n    " + expr + ")", 3, token, cls)
        for other in ("1j", "None", "[1, 2]", "I", "123_456_789_123_456_789_123_456_789_123_456_789_123_456_789"):
            check(f"numbers.Integral rejects unsupported value {other}", rejection,
                  num_import + "print(isinstance(" + other + ", I))")
        for other in ("int", "bool", "I if True else I", "(I, int)", "'Integral'", "42",
                      "1 + 2", "I | int", "I()", "None", "I.__class__", "missing"):
            check(f"numbers.Integral rejects unsupported class information {other}", rejection,
                  num_import + "print(isinstance(1, " + other + "))", token="explicitly imported")
        for expr in ("isinstance()", "isinstance(1)", "isinstance(1, I, I)", "isinstance(*[1], I)",
                     "isinstance(1, classinfo=I)", "isinstance(1, I, **{})", "I", "I(1)",
                     "I.register(int)", "issubclass(int, I)", "isinstance"):
            check(f"numbers.Integral rejects unsupported operation {expr}", rejection,
                  num_import + "print(" + expr + ")")
        for src, line in (
                ("from numbers import Number", 1), ("from numbers import *", 1),
                ("import numbers as int", 1), ("from numbers import Integral as isinstance", 1),
                ("import numbers as __annotations__", 1), ("from numbers import Integral as ｉｆ", 1),
                ("print(isinstance(1, Integral))", 1), ("import math as n\nprint(isinstance(1, n.Integral))", 2),
                ("import numbers as n\nprint(isinstance(1, n.Real))", 2),
                (num_import + "J = I\nprint(isinstance(1, J))", 2),
                (num_import + "I = 3", 2), (num_import + "isinstance = 3\nprint(isinstance(1, I))", 3),
                (num_import + "def f(isinstance: int) -> bool:\n    return isinstance(1, I)", 3),
                (num_import + "def f() -> bool:\n    ok = isinstance(1, I)\n    isinstance = 3\n    return ok", 3),
                (num_import + "def f() -> bool:\n    return isinstance(1, I)\nisinstance = 1", 3),
                (num_import + "def f() -> bool:\n    return isinstance(1, I)\n__builtins__ = 1", 3),
                (num_import + "def f(I: int) -> bool: return isinstance(1, I)", 2),
                ("def f(I: int) -> bool: return isinstance(1, I)\n" + num_import, 1),
                (num_import + "import math as __builtins__\ndef f() -> bool: return isinstance(1, I)", 3),
                ("import numbers as n\nn.Integral = 1", 2),
                (num_import + "from enum import IntEnum\nclass E(IntEnum):\n    A = 1\nprint(isinstance(E.A, I))", 5)):
            check("numbers.Integral imports, shadowing and declarations: " + src.strip(), rejection, src, line=line)
        check("numbers.Integral never executes an unsupported argument at translation time", rejection,
              num_import + "print(isinstance(open('marker', 'w'), I))", marker="marker")
        check("SimpleNamespace: empty, keyword-only fields, aliases and representation", positive, """
            import types as t
            from types import SimpleNamespace as N
            from operator import truth
            e = t.SimpleNamespace()
            obj = N(z=2, self=-9, mro=7, A1=3)
            alias = obj
            print(e, bool(e), not e, truth(obj), obj, str(alias), f"{alias}")
            print(obj.z + obj.self, obj.mro * alias.A1, N(x=N(y=27).y).x)
            print(N(lo=-170141183460469231731687303715884105728, hi=170141183460469231731687303715884105727))
        """)
        check("SimpleNamespace: equality by mapping, ordered prints, reassignment and typed branches", positive, """
            from types import SimpleNamespace as N
            from operator import eq, ne
            p = N(y=3, x=4)
            old = p
            p = N(x=4, y=3)
            print(old, p, old == p, ne(p, old), old != N(x=3, y=4))
            print(eq(N(), N()), N() == N(x=1), N(a=9) != N(b=9))
            for i in range(2):
                pick = p if i else old
                print(pick, pick.x, pick.y, pick and old, pick or p)
        """, to_stdout=True)
        check("SimpleNamespace: evaluate keywords once left-to-right even when shape decides equality", positive, """
            from types import SimpleNamespace as N
            def mark(n: int) -> int:
                print(n)
                return n
            print(N(z=mark(1), a=mark(2)).z)
            print(N(x=mark(3)) == N(y=mark(4)))
            print(N(x=mark(5)) == N(x=mark(6)) == N(x=mark(7)))
            print(bool(N(b=mark(8), a=mark(9))))
        """)
        ns_import = "from types import SimpleNamespace as N\n"
        for expr, token, cls in (
                ("N(a=1, b=1 // 0).a", b"division by zero", b"ZeroDivisionError"),
                ("N(b=[][0], a=1 // 0)", b"IndexError", b"IndexError"),
                ("N(a=1) != N(b=1 // 0)", b"division by zero", b"ZeroDivisionError"),
                ("bool(N(x=1 // 0))", b"division by zero", b"ZeroDivisionError")):
            check(f"SimpleNamespace: runtime error and source location in {expr}", runtime_reject,
                  ns_import + "print(" + expr + ")", 2, token, cls)
        for bad in ("N(1)", "N(*[])", "N(**{})", "N(x=1, **{'a': 2})",
                    "N(x=1, x=2)", "N(x=1, ｘ=2)", "N(ｉｆ=1)", "N(_x=1)", "N(__dict__=1)",
                    "N(имя=1)", "N(x=True)", "N(x=1.5)", "N(x='1')", "N(x=[])",
                    "N(x=None)", "N(x=N(y=2))", "N(x=1).y", "N().__dict__", "N().__class__",
                    "N() < N()", "N(x=1) is N(x=1)", "N() == 1", "N() == None",
                    "len(N())", "repr(N())", "N()[0]", "N", "N(x=1).x()"):
            check(f"SimpleNamespace rejects unsupported expression {bad}", rejection,
                  ns_import + "print(" + bad + ")")
        for stmt in ("obj.x = 2", "obj.x += 1", "del obj.x", "obj.y = 1",
                     "obj = N(y=1)", "obj = 3", "print(obj.__dict__)"):
            check(f"SimpleNamespace rejects mutation or incompatible shape: {stmt}", rejection,
                  ns_import + "obj = N(x=1)\n" + stmt, line=3)
        for source, line in (
                ("from types import ModuleType", 1), ("import types\nprint(types.MappingProxyType({}))", 2),
                ("from types import SimpleNamespace as str", 1), ("import types as __annotations__", 1),
                ("from types import SimpleNamespace as ｉｆ", 1), (ns_import + "N = 9", 2),
                (ns_import + "def f(N: int) -> int: return 1", 2),
                ("def f(N: int) -> int: return 1\n" + ns_import, 1),
                (ns_import + "def f() -> int:\n    x = N(v=1).v\n    N = 2\n    return x", 4)):
            check("SimpleNamespace import and binding boundaries: " + source.strip(),
                  rejection, source, line=line)
        check("SimpleNamespace never executes unsupported keyword values during translation", rejection,
              ns_import + "print(N(x=open('marker', 'w')))", marker="marker")
        check("typing.cast and its import aliases preserve actual scalar types", positive, """
            import typing
            import typing as t
            from typing import cast
            from typing import cast as keep
            from typing import cast as _keep
            def preserve(v: int) -> int:
                return _keep(str, v)
            print(typing.cast(int, "7") + "0", t.cast(str, 12) + 1)
            print(cast(bool, 0.125) + 0.5, keep(float, True), preserve(-5))
            print(keep(int, None), keep(int, complex(1, -2)))
            print(keep(float, -170141183460469231731687303715884105728))
            print(f"{keep(int, 'чай')}", keep(bool, -0.0))
        """)
        check("typing.cast aliases an existing mutable list; mutation and rebinding differ", positive, """
            from typing import cast
            from heapq import heappush, heappop
            h = [2, 5]
            alias = cast(str, cast(bool, h))
            print(cast(int, h), heappush(alias, 1), cast(str, h))
            print(heappop(alias), h, cast(float, alias)[-1])
            h = [91]
            heappush(alias, 0)
            print(alias, h)
        """)
        check("typing.cast evaluates a nested value once and only on a live branch", positive, """
            from typing import cast as c
            def mark(n: int) -> int:
                print("visit", n)
                return n
            def observe(n: int) -> None:
                print("observe", n)
            print(c(str, mark(1)), c(float, c(bool, mark(2))))
            print(False and c(int, bool(mark(3))), True or c(str, bool(mark(4))))
            print(c(float, mark(5)) if True else c(str, mark(6)))
            print(c(int, observe(7)))
        """, to_stdout=True)
        check("typing.cast preserves record and adapter result operations", positive, """
            from typing import cast
            from dataclasses import dataclass
            from decimal import Decimal
            from collections import Counter
            @dataclass
            class Point:
                x: int
            print(cast(float, Point(5)).x, cast(int, Point(5)) == Point(5))
            print(cast(str, Counter([1, 2, 1]).most_common(1))[0][1])
            print(cast(bool, Decimal("-2.500").as_tuple()).digits)
        """)
        check("typing.cast nesting remains neutral", positive,
              "from typing import cast as c\nprint(" + "c(str," * 170 + "7" + ")" * 170 + " + 1)")
        cast_import = "from typing import cast\n"
        for expr, token, cls in (
                ("cast(str, cast(bool, 1 // 0))", b"division by zero", b"ZeroDivisionError"),
                ("cast(str, [10])[2]", b"IndexError", b"IndexError"),
                ("cast(float, cast(int, [])[0])", b"IndexError", b"IndexError")):
            check(f"typing.cast preserves native error and original source for {expr}",
                  runtime_reject, cast_import + "print(\n    " + expr + ")", 3, token, cls)
        for arg in ("'int'", "complex", "list", "tuple", "list[int]", "object", "None", "42",
                    "missing", "1 // 0", "int(3)", "str if True else int", "t.Any"):
            check(f"typing.cast omits no evaluated type expression: {arg}", rejection,
                  "import typing as t\nprint(t.cast(" + arg + ", 5))", token="first argument")
        for bad in ("cast()", "cast(int)", "cast(int, 1, 2)", "cast(int, val=2)",
                    "cast(typ=int, val=2)", "cast(*[1, 2])", "cast(int, **{})", "cast"):
            check(f"typing.cast rejects unsupported direct use: {bad}", rejection,
                  cast_import + "print(" + bad + ")")
        check("typing.cast does not execute its rejected type expression", rejection,
              cast_import + "print(cast(open('marker', 'w'), 2))", token="first argument", marker="marker")
        for code, line in (
                ("from typing import Any", 1),
                ("import typing as t\nprint(t.get_origin(int))", 2),
                ("from typing import cast as int", 1),
                ("from typing import cast as __annotations__\nx: int = 0", 1),
                ("import typing as __name__", 1),
                ("from typing import cast as complex", 1),
                (cast_import + "str = 1\nprint(cast(str, 1))", 2),
                (cast_import + "def f(float: int) -> int: return cast(float, 1)", 2),
                (cast_import + "def f() -> int:\n    x = cast(int, 3)\n    int = 0\n    return x", 4),
                (cast_import + "for bool in range(1):\n    print(cast(bool, 2))", 2),
                (cast_import + "def f() -> int: return cast(bool, 'bad')", 2),
                (cast_import + "x: int = cast(int, 'bad')", 2),
                (cast_import + "cast = 1", 2)):
            check(f"typing.cast rejects unsupported APIs, shadowing or type mismatch: {code.strip()}",
                  rejection, code, line=line)

        check("dataclass import aliases, ordered representation, inference and class identity", positive, """
            import dataclasses as dc
            from dataclasses import dataclass as record
            import operator as op
            @dc.dataclass
            class Point:
                "A static two-field record."
                y: int
                x: int
            @record
            class Other:
                y: int
                x: int
            p = sibling = Point(-9, 3)
            print(p, str(sibling), f"p={p}", p.x, p.y, Point(10, -5).y)
            print(p == sibling, p == Point(-9, 3), p != Point(3, -9), p == Other(-9, 3))
            print(op.ne(p, Other(-9, 3)), op.eq(sibling, p), op.truth(p), not p)
            p = Point(0, 0)
            print(sibling, p, (sibling and p).x, (p or sibling).y, len(str(p)))
        """, to_stdout=True)
        check("dataclass declaration and field namespaces, signed i128 range and nesting", positive, """
            from dataclasses import dataclass
            @dataclass
            class Marker:
                int: int
                self: int
                print: int
                match: int
            def score(v: int) -> int:
                k = Marker(-170141183460469231731687303715884105728, v, v, 3)
                return k.self + Marker(1, 2, k.match, 4).print
            print(score(7))
            print(Marker(170141183460469231731687303715884105727, -7, 0, 1))
        """)
        check("dataclass constructors evaluate every argument once and left-to-right", positive, """
            from dataclasses import dataclass
            @dataclass
            class Pair:
                a: int
                b: int
            @dataclass
            class Tag:
                x: int
            def mark(n: int) -> int:
                print("visit", n)
                return n
            print(Pair(mark(1), mark(2)).a, bool(Tag(mark(3))))
            print(Tag(mark(4)) == Pair(mark(5), mark(6)))
            print(Tag(mark(7)) == Tag(mark(8)) == Tag(mark(9)))
        """)
        dc_import = "from dataclasses import dataclass\n"
        dc_decl = dc_import + "@dataclass\nclass Pair:\n    x: int\n    y: int\n"
        for use in ("Pair(1, 1 // 0).x", "bool(Pair(1, 1 // 0))",
                    "Pair(1, 2) != Pair(1 // 0, 2)"):
            check(f"dataclass propagates construction errors before {use}", runtime_reject,
                  dc_decl + f"print({use})", 6, b"division by zero", b"ZeroDivisionError")
        for bad in ("Pair()", "Pair(1)", "Pair(1, 2, 3)", "Pair(x=1, y=2)",
                    "Pair(*[1, 2])", "Pair(True, 0)", "Pair(1, 2.0)", "Pair(1, '1')",
                    "Pair(1, [])", "Pair(1, 2).z", "Pair.x", "Pair", "bool(Pair)",
                    "Pair(1, 2) < Pair(1, 2)", "Pair(1, 2) is Pair(1, 2)",
                    "repr(Pair(1, 2))", "Pair(1, 2) == 1", "dataclass(Pair)"):
            check(f"dataclass rejects unsupported use: {bad}", rejection,
                  dc_decl + f"print({bad})\n", line=6)
        for stmt in ("p.x = 2", "p.x += 1", "del p.x", "print(p.__dict__)",
                     "print(p.__class__)", "print(p[0])", "p = 3"):
            check(f"dataclass excludes field writes, dynamic use and type changes: {stmt}",
                  rejection, dc_decl + "p = Pair(1, 2)\n" + stmt + "\n", line=7)
        for body in ("x: int = 0", "x: bool", "x: 'int'", "x = 0", "x: list[int]",
                     "_x: int", "mro: int", "ｉｆ: int", "Ｔｒｕｅ: int", "x: int\n    x: int",
                     "def __post_init__(self): pass", "pass"):
            # A class containing only "pass" is rejected at the pass statement.
            line = 5 if body.endswith("\n    x: int") else 4
            check(f"dataclass rejects out-of-scope field/body: {body!r}", rejection,
                  dc_import + "@dataclass\nclass P:\n    " + body + "\n", line=line)
        for source, line in (
            ("@dataclass()\nclass P: x: int", 3),
            ("@dataclass(frozen=True)\nclass P: x: int", 3),
            ("@dataclass\n@dataclass\nclass P: x: int", 4),
            ("@dataclass\nclass P(object): x: int", 3),
            ("@dataclass\nclass P(metaclass=type): x: int", 3),
            ("@dataclass\nclass _P: x: int", 3),
            ("@dataclass\nclass ｉｆ: x: int", 3),
            ("@dataclass\nclass float: x: int", 3),
            ("def int(x: int) -> int: return x\n@dataclass\nclass P: x: int", 2),
            ("@unbound\nclass P: x: int", 3),
            ("print(0)\n@dataclass\nclass P: x: int", 4),
            ("if False:\n    @dataclass\n    class P: x: int", 4),
            ("@dataclass\nclass P: x: int\nP = 1", 4),
            ("@dataclass\nclass P: x: int\ndataclass = 1", 4),
            ("def f(P: int) -> int: return P\n@dataclass\nclass P: x: int", 2),
            ("@dataclass\nclass P: x: int\ndef f() -> int:\n    if False: P = 0\n    return P(1).x", 5),
            ("@dataclass\nclass P: x: int\n@dataclass\nclass P: y: int", 5),
        ):
            check(f"dataclass rejects unsupported declarations or bindings: {source.strip()}",
                  rejection, dc_import + source + "\n", line=line)
        check("dataclass rejects executable defaults without evaluating them", rejection,
              dc_import + "@dataclass\nclass P:\n    x: int = open('must-not-be-created', 'w')",
              marker="must-not-be-created", line=4)
        check("dataclass import name cannot normalize to a reserved keyword", rejection,
              "from dataclasses import dataclass as ｉｆ", line=1)
        check("from dataclasses import field is not implemented", rejection,
              "from dataclasses import field", line=1, token="unsupported")
        check("IntEnum resolves aliases to the first name within each individual class", positive, """
            import enum as en
            from enum import IntEnum as Kind
            class Status(en.IntEnum):
                "Only literal assignments follow this docstring."
                OK = 0xC8
                ok_again = +200
                Other = 42
                Other2 = 0b101010
            class Score(Kind):
                First = 200
                Second = 201
                same = 0xc8
            print(Status.ok_again.name, Status.ok_again.value, Status.Other2.name)
            print(Score.same.name, Score.First.value, Score.Second.name)
        """)
        check("IntEnum signed boundaries, signed zero, numeric literal formats", positive, """
            from enum import IntEnum
            class Bounds(IntEnum):
                Low = -170141183460469231731687303715884105728
                High = 170141183460469231731687303715884105727
                zero = -0
                another = +0b0
                lo_alias = -0x80000000000000000000000000000000
                hi_alias = +0x7FFF_FFFF_FFFF_FFFF_FFFF_FFFF_FFFF_FFFF
            print(Bounds.lo_alias.name, Bounds.Low.value, Bounds.High.value, Bounds.hi_alias.name)
            print(Bounds.another.name, Bounds.zero.value, bool(Bounds.zero.value))
        """)
        check("IntEnum metadata produces usable str/int scalars in functions and statements", positive, """
            import enum
            class Colour(enum.IntEnum):
                RED = 5
                ALIAS = 5
                Blue = -3
            def label() -> str:
                return Colour.ALIAS.name + "!"
            def value() -> int:
                return Colour.Blue.value + 10
            n: int = Colour.ALIAS.value
            s: str = Colour.Blue.name
            print(label(), len(s), n + value(), f"{Colour.RED.name}={Colour.ALIAS.value}")
            print(s == "Blue", bool(Colour.RED.value), [n, Colour.Blue.value][0])
        """)
        check("IntEnum public member identifiers in a separate namespace", positive, """
            from enum import IntEnum as Base
            class E(Base):
                E = 42
                print = 7
                real = 8
                from_bytes = 9
            print(E.E.name, E.print.name, E.real.value, E.from_bytes.name)
        """)
        enum_import = "from enum import IntEnum\n"
        enum_decl = enum_import + "class E(IntEnum):\n    A = 7\n"
        check("IntEnum metadata does not hide runtime errors in subsequent scalar operations",
              runtime_reject, enum_decl + "print(E.A.value // (E.A.value - 7))\n",
              python_error=b"ZeroDivisionError", token=b"zero", line=4)
        for expr in ("True", "False", "1.5", "'7'", "(7,)", "1+2", "A", "auto()", "--1",
                     "0x80000000000000000000000000000000",
                     "-170141183460469231731687303715884105729"):
            check(f"IntEnum rejects nonliteral, non-int or out-of-range value {expr}", rejection,
                  enum_decl + "    B = " + expr + "\n", line=4, token="IntEnum")
        for target in ("_private", "__private", "__module__", "_ignore_", "mro", "name", "value",
                       "Ж", "A", "x = y", "x, y", "x: int"):
            check(f"IntEnum rejects special, repeated or non-simple member {target}", rejection,
                  enum_decl + "    " + target + " = 9\n", line=4, token="IntEnum")
        for expr in ("E", "E.A", "E.A + 1", "E.A.real", "E.B.name", "E(7).name",
                     "E['A'].value", "E.A is E.A", "E.A.value()", "IntEnum('F', 'A B')"):
            check(f"IntEnum excludes unimplemented general enum operations: {expr}", rejection,
                  enum_decl + f"print({expr})\n", line=4)
        for source, line in (
            ("class E(IntEnum):\n    pass\n", 3),
            ("@staticmethod\nclass E(IntEnum): A = 1\n", 3),
            ("class E(int, IntEnum): A = 1\n", 2),
            ("class E(IntEnum, metaclass=type): A = 1\n", 2),
            ("class E: A = 1\n", 2),
            ("class complex(IntEnum): A = 1\n", 2),
            ("class _Private(IntEnum): A = 1\n", 2),
            ("print(0)\nclass E(IntEnum): A = 1\n", 3),
            ("if False:\n    class E(IntEnum): A = 1\n", 3),
            ("def show() -> None:\n    class E(IntEnum): A = 1\n", 3),
            ("class E(IntEnum): A = 1\nclass E(IntEnum): B = 2\n", 3),
            ("class E(IntEnum): A = 1\nE = 2\n", 3),
            ("class E(IntEnum): A = 1\nE.A = 2\n", 3),
            ("def f(E: int) -> int: return E.A.value\nclass E(IntEnum): A = 1\n", 2),
            ("class E(IntEnum): A = 1\ndef f() -> int:\n    if False: E = 0\n    return E.A.value\n", 4),
            ("class E(IntEnum): A = 1\ndef E() -> int: return 4\n", 3),
        ):
            check(f"IntEnum rejects unsafe or unsupported declarations/bindings: {source.strip()}", rejection,
                  enum_import + source, line=line)
        check("IntEnum refuses executable member initializers without evaluating them", rejection,
              enum_import + "class E(IntEnum):\n    A = open('must-not-be-created', 'w')\n",
              marker="must-not-be-created", line=3, token="integer literal")
        check("Counter ranks by frequency and breaks ties by first occurrence, not value", positive, """
            import collections as cl
            from collections import Counter as C
            for n in range(-2, 8):
                print(cl.Counter([9, 2, -4, 8, 2, 9, -4, 2, 8, 8]).most_common(n))
                print(C((7, 6, 5, 6, 5, 7)).most_common(n))
        """)
        check("Counter accepts the entire signed i128 range for keys and n", positive, """
            from collections import Counter as C
            lo = -170141183460469231731687303715884105728
            hi = 170141183460469231731687303715884105727
            print(C([]).most_common(lo), C(()).most_common(hi))
            print(C([lo, hi, 0, hi]).most_common(hi), C([lo]).most_common(lo))
            print(C((hi,)).most_common(1), C((0,)).most_common(0))
        """)
        check("Counter constructs inputs left to right then evaluates n, even for empty results",
              positive, """
            from collections import Counter as C
            def mark(x: int) -> int:
                print("visit", x)
                return x
            def first(x: int) -> int:
                return C((mark(9), mark(x), mark(9))).most_common(mark(2))[0][0]
            print(C([first(8), mark(5), mark(8)]).most_common(mark(0)))
            print(C([]).most_common(mark(-5)))
        """)
        check("Counter exposes actual pairs, signed indexing, length, truth and formatting", positive, """
            from collections import Counter
            hits = other = Counter([7, -1, 7, 5, -1, 9]).most_common(3)
            pair = other[-1]
            i = -2
            print(len(hits), hits[i], len(pair), pair[i], pair[-1], hits[0][1] + hits[1][1])
            print(bool(hits), bool(pair), str(pair), f"{hits}")
            empty = Counter(()).most_common(1)
            print(bool(empty), not empty, len(empty), empty or hits)
            print(pair != hits[0], hits[0] > hits[1], hits == other, empty < hits)
        """)
        counter = "from collections import Counter as C\n"
        check("Counter input error precedes evaluation of n", runtime_reject,
              counter + "print(C([1 // 0]).most_common(\n    1 % 0))",
              2, b"division by zero", b"ZeroDivisionError")
        check("Counter does not skip evaluation of n with an empty source", runtime_reject,
              counter + "print(C([]).most_common(\n    1 // 0))",
              3, b"division by zero", b"ZeroDivisionError")
        for expr, msg in [
                ("C(()).most_common(5)[0]", b"IndexError: list"),
                ("C([1]).most_common(1)[-170141183460469231731687303715884105728]", b"IndexError: list"),
                ("C([1]).most_common(1)[0][2]", b"IndexError: tuple"),
                ("bool(C([1]).most_common(1)[2])", b"IndexError: list"),
        ]:
            check(f"Counter checks out-of-range pair/list indices: {expr}", runtime_reject,
                  counter + "print(" + expr + ")", 2, msg, b"IndexError")
        for expr, msg in [
                ("C([1])", "immediate .most_common"), ("C([1]).elements()", "only .most_common"),
                ("C().most_common(1)", "one positional inline"), ("C(1, 2).most_common(1)", "one positional inline"),
                ("C(a=2).most_common(1)", "one positional inline"), ("C(*[1]).most_common(1)", "one positional inline"),
                ("C(data).most_common(1)", "inline list or tuple"), ("C({1: 2}).most_common(1)", "inline list or tuple"),
                ("C('abc').most_common(1)", "inline list or tuple"), ("C(range(3)).most_common(1)", "inline list or tuple"),
                ("C([True]).most_common(1)", "expected int"), ("C((1.5,)).most_common(1)", "expected int"),
                ("C([*data]).most_common(1)", "Starred"), ("C([1]).most_common()", "one positional int"),
                ("C([1]).most_common(1, 2)", "one positional int"), ("C([1]).most_common(n=2)", "only positional"),
                ("C([1]).most_common(*[2])", "only positional"), ("C(()).most_common(None)", "expected int"),
                ("C([1]).most_common(True)", "expected int"), ("C([]).most_common(0.5)", "expected int"),
                ("hits[:]", "slices"), ("hits[0][0:1]", "slices"), ("hits[True]", "expected int"),
                ("hits[0] + 1", "operand types"), ("hits[0] = 4", "simple variable names"),
                ("hits.append(3)", "unsupported function call"), ("hits is hits", "unsupported comparison"),
        ]:
            check(f"Counter rejects unsupported shape: {expr}", rejection,
                  counter + "data = [1]\nhits = C([1]).most_common(1)\n" + expr, line=4, token=msg)
        check("Counter translator never evaluates a source expression", rejection,
              counter + "C([open('counter-marker', 'w')]).most_common(0)", marker="counter-marker")
        check("reduce evaluates display elements, initializer, then callback from the left", positive, """
            import functools as ft
            from functools import reduce as fold
            def marked(x: int) -> int:
                print("value", x)
                return x
            def digit(acc: int, n: int, /) -> int:
                print("step", acc, n)
                return acc * 10 + n
            def go(x: int) -> int:
                return ft.reduce(digit, (marked(x), marked(2), marked(3)), marked(4))
            print(go(1), fold(digit, [8], 7))
        """)
        check("reduce skips callback on empty inputs and preserves full i128 initializer", positive, """
            from functools import reduce
            def divide(acc: int, item: int) -> int:
                return acc // item
            def mark(n: int) -> int:
                print("initial", n)
                return n
            lo = -170141183460469231731687303715884105728
            hi = 170141183460469231731687303715884105727
            print(reduce(divide, [], mark(lo)), reduce(divide, (), mark(hi)))
            print(reduce(divide, (2,), -7))
        """)
        check("reduce composes native adapter results and other folds", positive, """
            from functools import reduce as fold
            from operator import add
            from heapq import heappop
            def step(a: int, b: int) -> int:
                return add(a, b)
            h = [2, 4, 3]
            print(fold(step, [heappop(h), fold(step, (10,), heappop(h))], heappop(h)), h)
        """)
        sig = "from functools import reduce as fold\ndef sub(a: int, b: int) -> int: return a - b\n"
        deep = "1"
        for _ in range(50):
            deep = f"fold(sub, [{deep}], 8)"
        check("nested reduce displays generate ordinary Rust, not nested macros", positive,
              sig + f"print({deep})")
        check("reduce reports a callback failure at the arithmetic operation", runtime_reject,
              "from functools import reduce\ndef bad(a: int, b: int) -> int: return a // b\n"
              "print(reduce(bad, [5, 0], 20))", 2, b"integer division by zero", b"ZeroDivisionError")
        check("reduce completes the display before it evaluates the initializer", runtime_reject,
              sig + "print(fold(sub, [1 // 0], 1 % 0))", 3, b"integer division by zero", b"ZeroDivisionError")
        check("reduce checks overflow in intermediate callback results", runtime_reject,
              sig + "print(fold(sub, [-1, 1], 170141183460469231731687303715884105727))",
              2, b"outside the supported signed 128-bit range")
        for expression, message in [
            ("fold(sub, [5])", "3 positional"), ("fold(sub, [1], 2, 3)", "3 positional"),
            ("fold(sub, [1], initial=2)", "only positional"), ("fold(sub, *[1], 2)", "only positional"),
            ("fold(lambda a,b: a-b, [1], 2)", "direct name"),
            ("fold(abs, [], 2)", "direct name"), ("fold(missing, [], 0)", "direct name"),
            ("fold(sub, range(3), 0)", "inline list or tuple"),
            ("fold(sub, data, 0)", "inline list or tuple"),
            ("fold(sub, (x for x in [1]), 0)", "inline list or tuple"),
            ("fold(sub, [True], 0)", "expected int, got bool"),
            ("fold(sub, (2.5,), 0)", "expected int, got float"),
            ("fold(sub, (), False)", "expected int, got bool"),
        ]:
            check(f"reduce rejects unsupported shape: {expression}", rejection,
                  sig + "data = [1]\n" + expression, line=4, token=message)
        for signature in ["x: int", "a: int, b: float", "a: int, b: int, c: int"]:
            check(f"reduce rejects callback signature: {signature}", rejection,
                  f"from functools import reduce\ndef f({signature}) -> int: return 0\nreduce(f, [], 0)",
                  line=3, token="(int, int) -> int")
        check("reduce rejects a non-integer callback result even on empty input", rejection,
              "from functools import reduce\ndef f(a: int, b: int) -> bool: return True\nreduce(f, [], 0)",
              line=3, token="(int, int) -> int")
        check("reduce does not admit callbacks with default parameters", rejection,
              "from functools import reduce\ndef f(a: int, b: int = 0) -> int: return a\nreduce(f, [], 0)",
              token="required positional")
        check("reduce never uses a global callback in place of a shadowing parameter", rejection,
              sig + "def outer(sub: int) -> int: return fold(sub, [], 0)", line=3, token="already declared")
        check("reduce rejects imported operator even under an alias", rejection,
              "from operator import add as op\nfrom functools import reduce\nreduce(op, (), 0)",
              line=3, token="direct name")
        check("standalone function values are still unsupported", rejection,
              sig + "copy = sub\nfold(copy, (1,), 2)", line=3, token="unsupported name")
        check("unimplemented functools APIs are not exposed", rejection,
              "import functools as ft\nft.partial(abs, 1)", token="unsupported functools")
        check("reduce does not execute a display expression during translation", rejection,
              sig + "fold(sub, [open('reduce-marker', 'w')], 0)", line=3, marker="reduce-marker")
        check("itertools handles empty inputs and bounds, preserves loop binding", positive, """
            from itertools import repeat as copies, islice as head
            x = 4321
            for x in copies(7, -9223372036854775808): print("unexpected")
            for x in head((), 9223372036854775807): print("unexpected")
            for x in head([7], 0): print("unexpected")
            print(x)
            for n in range(-2, 8):
                for stop in range(7):
                    for x in head(copies(n, n), stop): print(x, end=";")
                    print("end", n, stop)
            for x in head((-170141183460469231731687303715884105728, 0,
                           170141183460469231731687303715884105727), 9223372036854775807): print(x)
            print(x)
        """)
        check("huge repeats run lazily with finite islice, break and continue", positive, """
            import itertools as streams
            def f(value: int) -> int:
                for x in streams.repeat(value, 9223372036854775807):
                    return x
                return 0
            limit = 9223372036854775807
            seen = 0
            for x in streams.islice(streams.islice(streams.repeat(f(99), limit), limit), 3):
                seen += 1
                if seen == 1: continue
                print(x)
            for x in streams.repeat(-3, limit):
                print(x)
                break
            print(seen, x)
        """)
        check("repeat/islice evaluate their arguments once in source order", positive, """
            import itertools as it
            def tap(value: int) -> int:
                print(value, end=";")
                return value
            for item in it.islice(it.repeat(tap(40), tap(9)), tap(2)): print(item)
            for item in it.islice([tap(4), tap(5), tap(6)], tap(0)): print("unexpected")
            for item in it.islice((tap(3), tap(8)), tap(1)): print(item)
        """)
        # A wrapper type for each nested call exceeded stock rustc's query
        # recursion limit even though this Python program was valid.
        deep = "r(tap(77), 9223372036854775807)"
        for i in range(190):
            bound = "tap(2)" if i == 63 else f"tap({i + 3})" if i % 31 == 0 else "9223372036854775807"
            deep = f"s({deep}, {bound})"
        check("190 nested islice calls compile at stock rustc limits", positive,
              "from itertools import repeat as r, islice as s\n"
              "def tap(x: int) -> int:\n    print(x, end=';')\n    return x\n"
              + f"for item in {deep}: print(item)")
        check("named list iteration reads live values and keeps original object after rebinding", positive, """
            from itertools import islice
            from heapq import heappop, heappush
            h = [2, 4, 6]
            alias = h
            for x in islice(h, 6):
                print(x)
                heappush(alias, x + 7)
                h = []
            print(alias, h)
            h = [1, 2, 3, 4, 5]
            for x in islice(h, heappop(h) + 10):
                print(x, heappop(h))
            print(h)
        """)
        for expr, tag in [
                ("repeat(1, 9223372036854775808)", b"OverflowError"),
                ("repeat(1, -9223372036854775809)", b"OverflowError"),
                ("islice([9], -1)", b"ValueError"),
                ("islice((), 9223372036854775808)", b"ValueError"),
                ("islice(islice((), 0), -1)", b"ValueError"),
                ("islice(repeat(4, 9223372036854775808), 0)", b"OverflowError")]:
            check(f"itertools bounds checked when iterators are created: {expr}", runtime_reject,
                  "from itertools import repeat, islice\nfor x in " + expr + ": pass", 2, tag, tag)
        for expr, reason in [
                ("r(3)", "2 positional"), ("r(3, times=2)", "2 positional"),
                ("r(*[3, 2])", "2 positional"), ("r(True, 3)", "expected int"),
                ("r(1, 2.0)", "expected int"), ("r('hello', 1)", "expected int"),
                ("s([2], 0, 1)", "2 positional"), ("s([2], None)", "expected int"),
                ("s([1.0], 1)", "expected int"), ("s([True], 1)", "expected int"),
                ("s('hello', 2)", "islice source"), ("s(range(3), 2)", "islice source"),
                ("s((x for x in range(5)), 2)", "islice source"),
                ("s((), stop=0)", "2 positional"), ("s(r(1), 2)", "2 positional")]:
            check(f"itertools refuses unsupported header: {expr}", rejection,
                  "from itertools import islice as s, repeat as r\nfor x in " + expr + ": pass", token=reason)
        for statement, reason in [
                ("it = r(1, 5)", "for loop header"), ("print(s([1],2))", "for loop header"),
                ("f = s", "direct call"), ("for x in allit.count(1): pass", "unsupported itertools")]:
            check(f"itertools declines first-class iterators or unsupported functions: {statement}",
                  rejection, "import itertools as allit\nfrom itertools import repeat as r, islice as s\n"
                  + statement, line=3, token=reason)
        check("itertools converter never executes a side effect in a bound", rejection,
              "from itertools import repeat\nfor x in repeat(5, open('iter-marker','w')): pass",
              marker="iter-marker")
        check("heapq aliases, push return, pop order, signed bounds and ties", positive, """
            import heapq as q
            from heapq import heappush as push, heappop as pop
            h = []
            alias = h
            lo = -170141183460469231731687303715884105728
            hi = 170141183460469231731687303715884105727
            print(push(h, hi))
            push(alias, lo)
            q.heappush(h, 9007199254740993)
            push(alias, 9007199254740992)
            push(alias, lo)
            print(h, alias, h[0], alias[-1], len(alias), bool(alias))
            while h:
                print(q.heappop(alias), h, len(h))
            print(h, bool(h))
        """)
        check("heapq does not silently heapify arbitrary input or change tie layout", positive, """
            from heapq import heappop, heappush
            h = [9, 4, 4, 1, 0, 7, 5]
            print(h, heappop(h))
            print(h)
            heappush(h, 2)
            print(h)
            while h:
                print(heappop(h), h)
            h = [0, 1, 1, 4, 2, 3, 5]
            print(heappop(h), h)
        """)
        check("shared references, rebinding, short-circuit and nested same-heap evaluation", positive, """
            from heapq import heappush as push, heappop as pop
            h = same = [2, 4, 5]
            detached = same
            h = [20]
            push(same, pop(same))
            print(same, pop(detached), same, h)
            independent = [3]
            print(push(h, pop(independent)), independent, h)
            print(False and bool(pop(independent)), bool(same) or bool(pop(independent)))
            print(same, pop(detached), h, end=str(pop(h)))
            print(f"{same}", h)
        """)
        check("list print snapshots only after evaluating positional and named arguments", positive, """
            from heapq import heappop as pop, heappush as push
            h = [1, 2, 3]
            print(h, pop(h), h, sep=str(pop(h)))
            print(h, push(h, 0), h)
            print(h, h[pop(h)], str(h), f"{h}")
            print(h == [3], [] < h, h >= [])
        """)
        check("list expressions run in order; one heap can be local to a typed function", positive, """
            from heapq import heappop as pop, heappush as push
            def tap(x: int) -> int:
                print(x)
                return x
            def work(i: int) -> int:
                h = [tap(i), tap(i+1)]
                push(h, tap(pop(h) - 1))
                return pop(h)
            print(work(9), work(20))
        """)
        check("empty heap pop reports IndexError with source position", runtime_reject,
              "from heapq import heappop\nh = []\nprint(heappop(h))", 3, b"IndexError: index out of range",
              b"IndexError")
        check("empty inner pop is not masked by the outer push", runtime_reject,
              "import heapq as q\nh=[]\nq.heappush(h, q.heappop(h))", 3, b"IndexError", b"IndexError")
        check("out-of-bounds list read is an IndexError", runtime_reject,
              "import heapq\nh=[2]\nprint(h[-2])", 3, b"IndexError: list index out of range", b"IndexError")
        for expression, error in (
            ("q.heappop([])", "named list[int]"),
            ("q.heappush((1,), 2)", "named list[int]"),
            ("q.heappush(h, True)", "expected int"),
            ("q.heappush(h, 2.5)", "expected int"),
            ("q.heappush(h, h)", "expected int"),
            ("q.heappop()", "1 positional"),
            ("q.heappush(h)", "2 positional"),
            ("q.heappush(h, 3, 4)", "2 positional"),
            ("q.heappush(h, item=3)", "only positional"),
            ("q.heappush(h, *[2])", "only positional"),
            ("q.heapify(h)", "unsupported heapq call"),
            ("q.heappushpop(h, 3)", "unsupported heapq call"),
            ("q.heappop", "direct call"),
            ("h.append(4)", "unsupported function call"),
            ("h[:]", "list slices"),
            ("q.heappush(h, open('heap-marker','w'))", "unsupported function call"),
        ):
            check(f"explicitly rejected heap form: {expression}", rejection,
                  "import heapq as q\nh = [2]\n" + expression, line=3, token=error, marker="heap-marker")
        check("heapq requires a list, not a scalar variable", rejection,
              "from heapq import heappop\nh=7\nheappop(h)", line=3, token="expected list[int]")
        check("list initialization does not silently convert bool", rejection,
              "import heapq\nh=[1, False]", token="expected int")
        check("list initialization does not silently convert float", rejection,
              "import heapq\nh=[1, 4.0]", token="expected int")
        check("no item assignment in list subset", rejection,
              "import heapq\nh=[2]\nh[0]=1", line=3, token="assignment targets")
        check("bisect defaults, bounds, duplicate runs, and unsorted input", positive, """
            import bisect as b
            from bisect import bisect_right as right
            for x in range(-4, 8):
                print(b.bisect_left([], x), right((), x))
                print(b.bisect_left([2], x), right((2,), x))
                print(b.bisect_left([-3, -1, 0, 0, 2, 2, 2, 6], x),
                      right((-3, -1, 0, 0, 2, 2, 2, 6), x))
                print(b.bisect_left([3, -1, 4, -2, 3], x), right((3, -1, 4, -2, 3), x))
        """)
        check("bisect compares full signed i128 without rounding to float", positive, """
            from bisect import bisect_left as left, bisect_right as right
            a = -170141183460469231731687303715884105728
            z = 170141183460469231731687303715884105727
            n = 9007199254740992
            print(left([a, a, n, n+1, z, z], a), right((a, a, n, n+1, z, z), a))
            print(left([a, a, n, n+1, z, z], n+1), right((a, a, n, n+1, z, z), n))
            print(left([a, a, n, n+1, z, z], z), right((a, a, n, n+1, z, z), z))
        """)
        check("bisect evaluates every item then target once, including empty input", positive, """
            from bisect import bisect_left as left, bisect_right as right
            def mark(n: int) -> int:
                print(n)
                return n
            print(left([mark(-1), mark(3), mark(5), mark(7)], mark(8)))
            print(right((mark(-1), mark(3), mark(5), mark(7)), mark(-2)))
            print(left([], mark(4)), right((), mark(6)))
        """)
        check("bisect does not skip an item that would fail, even if never probed", runtime_reject,
              "from bisect import bisect_left\nprint(bisect_left([1//0, 1, 3, 5], 8))",
              2, b"integer division by zero", b"ZeroDivisionError")
        for expression, error in (
            ("b.bisect_left(range(4), 2)", "list or tuple display"),
            ("b.bisect_right([1, 2.0], 1)", "expected int"),
            ("b.bisect_left([False], 0)", "expected int"),
            ("b.bisect_right((), True)", "expected int"),
            ("b.bisect_left([], 1.0)", "expected int"),
            ("b.bisect_left([0], 1, 0)", "2 positional arguments"),
            ("b.bisect_right((0,), 1, 0, 1)", "2 positional arguments"),
            ("b.bisect_left([0], 1, key=None)", "only positional"),
            ("b.bisect([], 1)", "unsupported bisect call"),
            ("b.insort([1, 2], 2)", "unsupported bisect call"),
            ("b.bisect_right([*[1, 2]], 2)", "Starred"),
            ("b.bisect_left([open('bisect-marker', 'w')], 1)", "unsupported function call"),
        ):
            check(f"explicitly rejected bisect form: {expression}", rejection,
                  "import bisect as b\nprint(" + expression + ")", token=error, marker="bisect-marker")
        dhead = "from decimal import Decimal as D\n"
        emax, etiny = 999_999_999_999_999_999, -1_999_999_999_999_999_997
        texts = ["0", "-0", "+0.000", "-.00", "-0E+4", "+000.10e+3", "12.",
                 ".0500", "0.00120e-2", "000001230.45000E-02", "1e1000000",
                 "9" * 150 + ".00100", "-000020E+" + "0" * 90 + "001",
                 f".1e{emax + 1}", f"-0.0e{emax + 1}", f"1e{etiny}",
                 f"100e{emax - 2}", f"0.0e{etiny + 1}"]
        check("Decimal tuple, all fields, and both index forms match exact CPython output", positive,
              "import decimal as dec\n" + dhead + "\n".join(
                  f"t = dec.Decimal({s!r}).as_tuple()\n"
                  f"print(t, D({s!r}).as_tuple().exponent, t.sign, t.digits, "
                  "t[+0], t[1], t[2], t[-3], t[-2], t[-1], t.digits[-1])"
                  for s in texts))
        check("digit tuples are values with lengths, indexing, truth and lexicographic order", positive,
              dhead + textwrap.dedent("""
                  a = D("0.001200").as_tuple()
                  b = D("0.0012").as_tuple()
                  alias = digits = a.digits
                  print(a, a == b, a != b, a < b, a >= b, b < a)
                  print(digits, str(a), f"{alias}", digits == alias, digits > b.digits)
                  print(len(a), bool(a), not digits, len(digits), digits and b.digits)
                  for pos in range(-len(digits), len(digits)):
                      print(digits[pos])
                  a = b
                  print(a, digits, alias, len(D("-0").as_tuple().digits))
              """))
        check("Decimal evaluates computed strings and index expressions once, in order", positive,
              dhead + textwrap.dedent("""
                  def part(s: str) -> str:
                      print(s)
                      return s
                  def idx() -> int:
                      print("index")
                      return -1
                  print(D(part("-0.") + part("700")).as_tuple().digits[idx()])
                  print(bool(D(part("1")).as_tuple()), len(D(part("2")).as_tuple()))
                  print(D("invalid").as_tuple().sign if False else 3)
              """))
        for value in ["", "+.", "1e+", "1.2.3", "3e2x"]:
            check(f"invalid decimal syntax: {value!r}", runtime_reject,
                  dhead + f"print(D({value!r}).as_tuple())", 2, b"InvalidOperation", b"InvalidOperation")
        for value in [f"10e{emax}", f"0e{emax + 1}", f".1e{etiny}", "1e-" + "9"*50]:
            check(f"Decimal machine range is checked: {value!r}", runtime_reject,
                  dhead + f"print(D({value!r}).as_tuple().sign)", 2, b"exponent range", b"InvalidOperation")
        for value in ["NaN88", "-sNaN01", "+InFiNiTy", "01_2", " 12 ", "١٢.٠"]:
            check(f"Decimal excludes alternate valid CPython spelling {value!r}", runtime_reject,
                  dhead + f"print(D({value!r}).as_tuple())", 2, b"unsupported")
        for index in ("2", "-3", str(-(1 << 127))):
            check(f"digit tuple index {index} out of range", runtime_reject,
                  dhead + f'print(D("12").as_tuple().digits[{index}])', 2, b"IndexError", b"IndexError")
        for src, reason in [
                ('x = D("1")', "immediate"),
                ('print(D(value="1").as_tuple())', "positional str"),
                ('print(D(*(1,)).as_tuple())', "positional str"),
                ('print(D(1).as_tuple())', "expected str"),
                ('print(D("1").as_tuple(1))', "no arguments"),
                ('print(D("1").sqrt())', "as_tuple()"),
                ('print(D("1").as_tuple().other)', "attribute"),
                ('print(D("1").as_tuple()[9])', "literal index"),
                ('n=1; print(D("1").as_tuple()[n])', "literal index"),
                ('print(D("1").as_tuple().digits[:1])', "slices"),
                ('print(D("1").as_tuple().digits[1.0])', "expected int"),
                ('D("1").as_tuple().digits[0] = 9', "assignment targets"),
                ('print(D("1").as_tuple() + 1)', "operand types"),
                ('print(D)', "direct call")]:
            check(f"unsupported Decimal form {src} preserves output", rejection, dhead + src, token=reason)
        check("Decimal source expressions are never executed at translation time", rejection,
              dhead + "print(D(open('dec-marker','w')).as_tuple().sign)", marker="dec-marker")
        check("Fraction normalizes signs, zeros and common factors under either import spelling", positive, """
            import fractions as fr
            from fractions import Fraction as F
            def projected(n: int, d: int) -> int:
                return fr.Fraction(n, d).numerator + F(n, d).denominator
            for n in range(-8, 9):
                for d in range(-8, 9):
                    if d:
                        print(F(n, d).numerator, fr.Fraction(n, d).denominator, projected(n, d))
            print(F(F(12, -9).numerator, 10).denominator)
        """)
        check("Fraction evaluates operands once left-to-right and only on the chosen branch", positive, """
            from fractions import Fraction
            def traced(value: int) -> int:
                print(value)
                return value
            result: int = Fraction(traced(14), traced(-21)).numerator
            print(result, Fraction(1, 0).denominator if False else 9)
        """)
        low, high = -(1 << 127), (1 << 127) - 1
        frac_pairs = [(low, 1), (low, low), (low, -2), (low, high),
                      (0, low), (2, low), (high, -1), (-high, high), (low + 1, high - 2)]
        check("Fraction reduces in unsigned magnitudes without negating i128::MIN", positive,
              "from fractions import Fraction as F\n" + "\n".join(
                  f"print(F({n},{d}).numerator, F({n},{d}).denominator)" for n, d in frac_pairs))
        check("Fraction zero denominator is detected at runtime as in Python", runtime_reject,
              "from fractions import Fraction\nx = 2\nprint(Fraction(3, x-2).numerator)",
              3, b"ZeroDivisionError", b"ZeroDivisionError")
        check("Fraction 0/0 is an error too", runtime_reject,
              "from fractions import Fraction as F\nprint(F(0,0).denominator)",
              2, b"ZeroDivisionError", b"ZeroDivisionError")
        check("Fraction normalized numerator must fit even when reading the denominator", runtime_reject,
              f"from fractions import Fraction as F\nprint(F({low}, -1).denominator)",
              2, b"numerator is outside i128")
        check("Fraction normalized denominator must fit even when reading the numerator", runtime_reject,
              f"from fractions import Fraction as F\nprint(F(-1, {low}).numerator)",
              2, b"denominator is outside i128")
        for label, src, reason in [
                ("stored fraction", "r = F(2, 3)", "immediate"),
                ("float", "print(F(1, 2.0).numerator)", "expected int"),
                ("bool", "print(F(True, 2).denominator)", "expected int"),
                ("string", "print(F('1/2').numerator)", "2 positional"),
                ("keyword", "print(F(1, denominator=2).numerator)", "2 positional"),
                ("unpacking", "print(F(*(1, 2)).numerator)", "2 positional"),
                ("third argument", "print(F(1, 2, 3).denominator)", "2 positional"),
                ("other attribute", "print(F(1, 2).real)", ".numerator or .denominator"),
                ("bare constructor", "constructor = F", "direct call")]:
            check(f"unsupported Fraction {label} leaves output intact", rejection,
                  "from fractions import Fraction as F\n" + src, token=reason)
        check("Fraction arguments are parsed, never executed by the converter", rejection,
              "from fractions import Fraction as F\nprint(F(open('frac-marker','w'),2).numerator)",
              marker="frac-marker")
        check("median preserves result types, aliases and element evaluation order", positive, """
            import statistics as stat
            from statistics import median as middle
            import math

            def tap(value: int) -> int:
                print(value, end=";")
                return value

            def calc(a: int, b: int) -> float:
                return stat.median([tap(a), tap(b), tap(4), tap(20)])

            odd: int = middle((9, -2, 7))
            print(odd, middle((1,)), middle([7, 2, 7, 3, 5]))
            even: float = middle((8, 6))
            print(even, calc(2, 8), middle([5, 5]))
            x: float = middle([1.5, 0.5, -2.0])
            print(x, middle((8.5, -4.5,)), stat.median([x + 1.0, math.sqrt(4), x]))
        """)
        lo, hi = -(1 << 127), (1 << 127) - 1
        edge = 1 << 53
        pairs = [
            (lo, lo), (hi, hi), (lo, lo + 1), (hi, hi - 1), (lo, hi),
            (lo + 5, hi), (hi, 2), (lo, -1), (lo, 0), (hi, 0), (-1, 1),
            (edge, edge + 2), (edge + 1, edge + 2), (edge + 1, edge + 9),
            (-edge - 1, -edge - 2), (-edge - 1, -edge - 9),
            ((1 << 126) + 1, -(1 << 126)),
        ]
        integer_grid = "from statistics import median as mid\n" + "\n".join(
            f"print(mid([{a}, {b}]))" for a, b in pairs
        )
        check("even i128 median rounds the exact sum, including out-of-range intermediate sums",
              positive, integer_grid, exact_floats=True)
        check("odd i128 median does not round to float", positive,
              f"from statistics import median\nprint(median([{lo}, {lo + 1}, {hi}]))\n"
              f"print(median(({hi}, {hi - 1}, {hi}, {lo}, {lo})))")
        samples = [
            "-0.0", "0.0", "-5e-324", "5e-324", "-1.0", "1.0",
            "-1.7976931348623157e308", "1.7976931348623157e308",
        ]
        float_grid = "from statistics import median as mid\n" + "\n".join(
            f"print(mid([{a}, {b}]))" for a in samples for b in samples
        )
        float_grid += "\n" + "\n".join(
            f"print(mid({seq!r}))"
            for seq in (
                [0.0, -0.0, 0.0], [-0.0, 0.0, -0.0], [-0.0],
                [3.0, 0.0, -2.0, -0.0, 0.0], [-0.0, 0.0] * 25 + [-0.0],
                [-0.0, 0.0] * 25 + [0.0], [-1.0] * 100 + [0.0, -0.0, 0.0] + [1.0] * 100,
                )
        )
        check("float median matches exact values and zero signs, including overflow and subnormals",
              positive, float_grid, exact_floats=True)
        check("empty statistics.median list rejected", rejection,
              "from statistics import median\nprint(median([]))", token="no median for empty data")
        check("empty statistics.median tuple rejected", rejection,
              "from statistics import median\nprint(median(()))", token="no median for empty data")
        check("mixed statistics.median values rejected", rejection,
              "from statistics import median\nprint(median([1, 2.0]))", token="all int or all float")
        check("statistics.median booleans rejected", rejection,
              "from statistics import median\nprint(median((True, False)))", token="all int or all float")
        check("statistics.median complex values rejected", rejection,
              "from statistics import median\nprint(median((1j,)))", token="all int or all float")
        check("statistics.median iterative input rejected", rejection,
              "from statistics import median\nprint(median(range(4)))", token="list or tuple display")
        check("statistics.median argument unpacking rejected", rejection,
              "from statistics import median\nprint(median([*(1, 2)]))", token="Starred")
        check("statistics.median wrong arity rejected", rejection,
              "import statistics as stat\nprint(stat.median([1], [2]))", token="expects 1")
        check("unsupported statistics member rejected", rejection,
              "import statistics as stat\nprint(stat.median_low([1]))", token="median_low")
        check("unsupported statistics from-import rejected", rejection,
              "import statistics\nfrom statistics import mean", token="mean")
        check("statistics.median function value rejected", rejection,
              "from statistics import median\nx = median", token="direct call")
        check("statistics.median nonfinite literal rejected", rejection,
              "from statistics import median\nprint(median([1e999]))", token="non-finite")
        check("statistics.median infinity input diagnosed at runtime", runtime_reject,
              "from statistics import median\nprint(median([1e308 * 2.0]))",
              2, b"statistics.median requires finite float elements")
        check("statistics.median NaN input diagnosed at runtime", runtime_reject,
              "from statistics import median\nx = 1e308 * 2.0\nprint(median([x-x, 0.0]))",
              3, b"statistics.median requires finite float elements")
        # All sign combinations, axes, quadrants, extremely large magnitudes,
        # and subnormals. Sources are synthetic constants, never user programs.
        vals = ("0.0", "-0.0", "1.0", "-1.0", "3.0", "-4.0", "1.79e308", "-5e-324")
        grid = "from cmath import phase as angle\n" + "\n".join(
            f"print(angle(complex({r}, {i})))" for r in vals for i in vals
            if not (i == "-5e-324" and r in {"3.0", "1.79e308"}))
        check("cmath.phase matches CPython on 62 finite component pairs", positive, grid, angles=True)
        check("phase via imaginary literals, real inputs, complex variables and typed functions", positive, """
            import cmath as cm
            def measure(z: complex) -> float:
                return cm.phase(z)
            def point(x: int, y: float) -> complex:
                return complex(x, y)
            z: complex = -0j
            print(measure(z), measure(0j), measure(+z), measure(-z))
            print(measure(3+4j), measure(-2-0j), measure(complex(-2, -0.0)))
            print(cm.phase(False), cm.phase(-0.0), cm.phase(-1), cm.phase(1))
            print(measure(complex()), measure(complex(z)), measure(point(-3, -4.0)))
        """, angles=True)
        check("complex truth, formatting, equality and argument evaluation order", positive, """
            from cmath import phase
            def number(x: float) -> float:
                print(x)
                return x
            z = complex(number(-1.0), number(-0.0))
            print(z, f"{z}", not z, z == complex(-1, 0), z != 4j)
            print(bool(-0j), complex(0, -0.0), complex(-0.0, False))
        """)
        check("old alias named complex still calls the math adapter", positive, """
            import math as complex
            print(complex.sqrt(9))
        """)
        check("old variable named complex is not overwritten by new builtin", positive, "complex = 4\nprint(complex)")
        check("shadowed constructor is not silently treated as a builtin", rejection,
              "complex = 4\nprint(complex(5))", token="shadowed")
        check("a later assignment also shadows a function local", rejection,
              "def f() -> int:\n    z = complex(4)\n    complex = 5\n    return 1\nprint(f())",
              token="shadowed")
        check("nonfinite imaginary literal", rejection, "import cmath\nprint(cmath.phase(1e999j))",
              token="non-finite")
        check("unsupported cmath member", rejection, "import cmath\nprint(cmath.sqrt(4j))", token="sqrt")
        check("unsupported complex product", rejection, "import cmath\nprint(cmath.phase((1+2j)*2))",
              token="addition and subtraction")
        check("reject complex ordering", rejection, "import cmath\nprint(0j < 1j)", token="ordering")
        check("reject constructor with string", rejection, "import cmath\nprint(complex('1j'))",
              token="real numbers")
        check("reject two complex components", rejection, "import cmath\nprint(complex(1j, 2j))",
              token="real numbers")
        check("reject extra phase argument", rejection, "import cmath\nprint(cmath.phase(1, 2))",
              token="expects 1")
        check("complex overflow in a real input is diagnosed at runtime", runtime_reject,
              "from cmath import phase\nprint(phase(1e308 * 2.0))", 2)
        check("complex addition cannot leak a nonfinite pair", runtime_reject,
              "from cmath import phase\nz = complex(1e308, 0)\nprint(phase(z+z))", 3)
        check("phase distinguishes a nonzero angle underflow from exact zero", runtime_reject,
              "from cmath import phase\nprint(phase(complex(3., -5e-324)))", 2, b"cmath.phase range error")
        check("mixed module aliases and pre-existing math adapter", positive, """
            import math as m
            import operator as op
            import string as letters
            from math import isqrt as root
            from operator import add as plus
            from string import digits as numbers

            print(m.sqrt(16), root(26), plus(12, op.add(7, 1)))
            print(letters.ascii_letters, numbers)
        """, to_stdout=True)

        check("module and from-import aliases preserve string constants exactly", positive, """
            import string as s
            from string import ascii_lowercase as a, digits as d
            from string import whitespace as ws
            import math as m

            print(a, s.ascii_uppercase, s.ascii_letters)
            print(d, s.hexdigits, s.octdigits)
            print(s.punctuation, s.printable, ws)
            print(m.ceil(1.25), len(s.ascii_letters))
        """)

        check("all seven binary numerical operator functions", positive, """
            import operator as op
            from operator import truediv as ratio, pow as power

            print(op.add(7, 5), op.sub(10.0, 2), op.mul(2, 1.5), ratio(-5, 2))
            print(op.floordiv(-7, 3), op.mod(-7, 3), op.floordiv(7, -3), op.mod(7, -3))
            print(power(2, 7), power(-2, 3), op.add("abc", "🦀"))
        """)

        check("all six comparison functions, including None equality", positive, """
            import operator as op
            from operator import eq, ne as different

            print(op.lt(-3, 5), op.le(2, 2), eq("ё", "ё"), different(2.5, 2.0))
            print(op.ge(-1.0, 0.0), op.gt("я", "а"), op.eq(None, None), op.ne(None, None))
        """)

        check("unary operations, truthiness and integer index", positive, """
            import operator as op
            from operator import not_ as logical_not

            print(op.neg(-4), op.pos(-7), op.abs(-3.5), op.abs(-0.0), op.abs(True))
            print(op.truth(False), op.truth(0.0), op.truth(0), op.truth(None), op.truth("x"))
            print(logical_not(""), logical_not(-8), op.index(False), op.index(True), op.index(-27))
        """)

        check("string concat and contains preserve operand order and Unicode", positive, """
            from operator import concat, contains as member

            print(concat("Ёж", "🦀"))
            print(member("Ёж🦀", "🦀"), member("🦀", "Ёж"), member("🐈", ""), member("", ""))
        """)

        check("identical imports are idempotent and arguments evaluated once in order", positive, """
            import operator as op
            import operator as op
            from operator import truediv as ratio
            from operator import truediv as ratio
            import math as m

            def lhs() -> int:
                print("left")
                return 8

            def rhs() -> int:
                print("right")
                return 4

            print(ratio(lhs(), rhs()), op.neg(7), m.trunc(6.7))
        """)

        check("same alias cannot be rebound to a different module", rejection, """
            import operator as obj
            import string as obj
            print(obj.digits)
        """)
        check("unknown operator member rejected without a partial output", rejection, """
            import operator as op
            print(op.attrgetter("field"))
        """, token="attrgetter")
        check("unknown string member rejected without a partial output", rejection, """
            import string as s
            print(s.Template("not supported"))
        """, token="Template")
        check("unknown from-import rejected without a partial output", rejection, """
            # from import should reject unknown names before emitting any code
            from operator import definitely_not_a_member as nope
            print(nope)
        """, token="definitely_not_a_member")
        check("unsupported string.capwords explicitly rejected", rejection, """
            import string
            print(string.capwords("a b"))
        """, token="capwords")
        check("operator call with the wrong arity is rejected", rejection, """
            import operator
            print(operator.add(1, 2, 3))
        """)
        check("operator index with a float cannot silently truncate", rejection, """
            import operator
            print(operator.index(3.5))
        """)
        check("mixed numeric operator comparison stays outside the supported subset", rejection, """
            import operator
            print(operator.eq(9007199254740993, 9007199254740992.0))
        """)
        check("translator does not execute input Python", rejection, """
            import operator
            open("must-not-be-created", "w")
        """, marker="must-not-be-created")

    print(f"{elapsed['tested'] - len(failures)}/{elapsed['tested']} checks passed; "
          f"{elapsed['native']} native programs run.")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())

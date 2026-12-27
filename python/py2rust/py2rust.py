#!/usr/bin/env python3
"""Translate an explicitly supported subset of Python to standalone Rust source."""
import sys

# A source named math.py, ast.py, etc. may be next to this CLI. Do not
# resolve its imports from the script directory as it is data, not code.
if __name__ == "__main__" and not getattr(sys.flags, "safe_path", sys.flags.isolated):
    del sys.path[:1]

import argparse
import ast
import builtins
from bisect import bisect_left
from dataclasses import dataclass
from enum import Enum
import json
import keyword
import math
import os
from pathlib import Path
import re
import tempfile
import tokenize


VERSION = "0.4.0"
INT_MIN = -(1 << 127)
INT_MAX = (1 << 127) - 1
INTRINSICS = {"print", "range", "abs", "len", "int", "float", "bool", "str"}
OPERATOR_BINARY = {
    "add": ast.Add, "sub": ast.Sub, "mul": ast.Mult, "truediv": ast.Div,
    "floordiv": ast.FloorDiv, "mod": ast.Mod, "pow": ast.Pow,
}
OPERATOR_UNARY = {"neg": ast.USub, "pos": ast.UAdd, "not_": ast.Not}
OPERATOR_COMPARE = {
    "eq": ast.Eq, "ne": ast.NotEq, "lt": ast.Lt, "le": ast.LtE, "gt": ast.Gt, "ge": ast.GtE,
}
COMPARE_RUST = {
    ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
}

_ASCII_LOWER = "abcdefghijklmnopqrstuvwxyz"
_ASCII_UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_ASCII_DIGITS = "0123456789"
_ASCII_WHITESPACE = " \t\n\r\v\f"
_ASCII_PUNCTUATION = "".join(
    chr(code)
    for low, high in ((33, 48), (58, 65), (91, 97), (123, 127))
    for code in range(low, high)
)
STRING_CONSTANTS = {
    "ascii_lowercase": _ASCII_LOWER,
    "ascii_uppercase": _ASCII_UPPER,
    "ascii_letters": _ASCII_LOWER + _ASCII_UPPER,
    "digits": _ASCII_DIGITS,
    "hexdigits": _ASCII_DIGITS + "abcdefABCDEF",
    "octdigits": "01234567",
    "punctuation": _ASCII_PUNCTUATION,
    "whitespace": _ASCII_WHITESPACE,
    "printable": _ASCII_DIGITS + _ASCII_LOWER + _ASCII_UPPER
    + _ASCII_PUNCTUATION + _ASCII_WHITESPACE,
}


class Type(Enum):
    INT = ("int", "i128")
    FLOAT = ("float", "f64")
    DRAWSVG_DRAWING = ("drawsvg Drawing", "py_drawsvg::Drawing")
    PIL_PIXEL = ("Pillow RGB pixel tuple[int, int, int]", "py_pillow::Pixel")
    CSS_SPECIFICITY = ("cssselect2 specificity tuple[int, int, int]", "py_cssselect2::Specificity")
    HSV = ("colorsys tuple[float, float, float]", "py_colorsys::Hsv")
    COMPLEX = ("complex", "py_rt::Complex")
    BOOL = ("bool", "bool")
    STR = ("str", "String")
    QRCODE = ("qrcode.QRCode", "py_qrcode::Code")
    QRMATRIX = ("qrcode matrix", "py_qrcode::Matrix")
    QRROW = ("qrcode matrix row", "py_qrcode::Row")
    MARKUP = ("markupsafe.Markup", "py_markupsafe::Markup")
    NONE = ("None", "()")
    INT_LIST = ("list[int]", "py_rt::IntList")
    YARL_URL = ("yarl.URL", "py_yarl::Url")
    YARL_QUERY = ("yarl.URL.query", "py_yarl::Query")
    YARL_VALUES = ("yarl query list[str]", "py_yarl::Values")
    MULTI_DICT = ("multidict.MultiDict[str, int]", "py_multidict::MultiDict")
    FROZEN_DICT = ("frozendict[str, int]", "py_frozendict::FrozenDict")
    IMMUTABLE_MAP = ("immutables.Map[str, int]", "py_immutables::Map")
    RPDS_MAP = ("rpds.HashTrieMap[str, int]", "py_rpds::HashTrieMap")
    BIDICT = ("bidict.bidict[str, str]", "py_bidict::Map")
    PVECTOR = ("pyrsistent.PVector[int]", "py_pyrsistent::PVector")
    FROZEN_LIST = ("frozenlist.FrozenList[int]", "py_frozenlist::FrozenList")
    CHESS_BOARD = ("chess.Board", "py_chess::Board")
    SORTED_LIST = ("sortedcontainers.SortedList[int]", "py_sorted::SortedList")
    LRU_CACHE = ("cachetools.LRUCache[str, int]", "py_cachetools::Cache")
    TOOLZ_GROUP = ("toolz integer tuple", "py_toolz::Group")
    BYTES = ("bytes", "py_bytes::Bytes")
    BYTE_ARRAY = ("array('B')", "py_array::UnsignedBytes")
    WEAK_ARRAY_REF = ("weakref.ref(array('B'))", "py_array::weakref::Ref")
    WEAK_ARRAY_RESULT = ("array('B') or None", "Option<py_array::UnsignedBytes>")
    CONCURRENT_FUTURE = ("concurrent.futures.Future[int]", "py_concurrent::Future")
    EVENT = ("threading.Event", "py_threading::Event")
    SIMPLE_QUEUE = ("queue.SimpleQueue[int]", "py_queue::SimpleQueue")
    IO_BUFFER = ("io.BytesIO", "py_io::Buffer")
    CLICK_STREAM = ("io.StringIO (click output stream)", "py_click::Stream")
    ZIP_ARCHIVE = ("zipfile.ZipFile", "py_zipfile::Archive")
    ZIP_NAMES = ("zipfile name list", "py_zipfile::Names")
    TAR_ARCHIVE = ("tarfile.TarFile", "py_tarfile::Archive")
    TAR_NAMES = ("tarfile name list", "py_tarfile::Names")
    TRACEBACK_LINES = ("traceback exception-only list[str]", "py_traceback::Lines")
    LOGGING_LOGGER = ("logging.Logger", "py_logging::Logger")
    LOGGING_HANDLER = ("logging.StreamHandler", "py_logging::Handler")
    AST_NODE = ("ast.AST", "py_ast::Node")
    DOCTEST_EXAMPLE = ("doctest.Example", "py_doctest::Example")
    TOKEN_INFO = ("tokenize.TokenInfo", "py_tokenize::Token")
    TOKEN_COORD = ("token coordinate pair", "py_tokenize::Coord")
    ARGPARSE_PARSER = ("argparse.ArgumentParser", "py_argparse::Parser")
    ARGPARSE_NAMESPACE = ("argparse.Namespace", "py_argparse::Namespace")
    SQL_CONNECTION = ("sqlite3.Connection", "py_sqlite3::Connection")
    SQL_ROW = ("sqlite3 tuple[int, ...]", "py_sqlite3::Row")
    STRUCT_ONE = ("tuple[int]", "py_struct::One")
    STRUCT_TIME = ("time.struct_time", "py_time::StructTime")
    ZONE_OFFSET = ("UTC timedelta", "py_zoneinfo::Offset")
    MONTH_RANGE = ("calendar monthrange tuple", "py_calendar::MonthRange")
    CALENDAR_DAY = ("calendar.Day", "i128")
    CONFIG = ("ConfigParser", "py_config::Parser")
    XML_ELEMENT = ("XML Element", "py_xml::Element")
    XML_TEXT = ("XML text or None", "Option<String>")
    ENV_TEXT = ("environment text or None", "Option<String>")
    SYS_ARGV = ("sys.argv list[str]", "py_sys::Arguments")
    TOKENS = ("shlex list[str]", "py_shlex::Tokens")
    SQLPARSE_NAMES = ("sqlparse list[str]", "py_sqlparse::Names")
    DOTENV_MAP = ("dotenv OrderedDict[str, str]", "py_dotenv::Map")
    NUMPY_ARRAY = ("numpy int64 array", "py_numpy::Array")
    NUMPY_SHAPE = ("numpy 1D shape tuple", "py_numpy::Shape")
    NUMPY_SCALAR = ("numpy int64 scalar", "py_numpy::Scalar")
    PANDAS_SERIES = ("pandas nullable Int64 Series", "py_pandas::Series")
    PANDAS_SCALAR = ("pandas Int64 sum scalar", "py_pandas::Scalar")
    POLARS_SERIES = ("polars nullable Int64 Series", "py_polars::Series")
    POLARS_LIST = ("polars list[int or None]", "py_polars::List")
    POLARS_CELL = ("polars int or None cell", "py_polars::Cell")
    PYARROW_ARRAY = ("pyarrow nullable int64 Array", "py_pyarrow::Array")
    PYARROW_LIST = ("pyarrow list[int or None]", "py_pyarrow::List")
    PYARROW_CELL = ("pyarrow int or None cell", "py_pyarrow::Cell")
    DUCKDB_ROWS = ("duckdb one-row result list", "py_duckdb::Rows")
    DUCKDB_ROW = ("duckdb one-int tuple", "py_duckdb::Row")
    LLVM_INT_TYPE = ("llvmlite IntType", "py_llvmlite::IntType")
    SYMPY_SYMBOL = ("sympy Symbol", "py_sympy::Symbol")
    SYMPY_POLY = ("sympy bounded polynomial", "py_sympy::Poly")
    MPMATH_INTEGER = ("mpmath positive integer mpf", "py_mpmath::Mpf")
    MPMATH_ROOT = ("mpmath bounded square root", "py_mpmath::Root")
    SKLEARN_MATRIX = ("sklearn transformed matrix", "py_sklearn::Matrix")
    STATSMODELS_STATS = ("statsmodels bounded weighted statistics", "py_statsmodels::Stats")
    SKIMAGE_GRAY = ("skimage grayscale image", "py_skimage::Gray")
    CV2_RGB = ("cv2 RGB image", "py_cv2::Rgb")
    NETWORKX_GRAPH = ("networkx Graph", "py_networkx::Graph")
    RUSTWORKX_GRAPH = ("rustworkx PyGraph", "py_rustworkx::Graph")
    ANYTREE_NODE = ("anytree Node", "py_anytree::Node")
    ANYTREE_PATH = ("anytree path tuple", "py_anytree::Path")
    TREELIB_TREE = ("treelib Tree", "py_treelib::Tree")
    TREELIB_NODE = ("treelib Node", "py_treelib::Node")
    TREELIB_CHILDREN = ("treelib child snapshot", "py_treelib::Children")
    EINOPS_MATRIX = ("einops transposed matrix", "py_einops::Matrix")
    NETWORKX_NEIGHBORS = ("networkx neighbor snapshot", "py_networkx::Neighbors")
    PATH_PARTS = ("pathlib tuple[str]", "py_pathlib::Parts")
    CSV_ROW = ("CSV list[str]", "py_csv::Row")
    COUNT_PAIRS = ("list[tuple[int, int]]", "py_rt::CountPairs")
    COUNT_PAIR = ("tuple[int, int]", "py_rt::CountPair")
    DECIMAL_TUPLE = ("DecimalTuple", "py_rt::DecimalTuple")
    DIGITS = ("tuple of decimal digits", "py_rt::Digits")
    ANNOTATED_GT = ("annotated_types.Gt", "py_annotated::Constraint")
    ANNOTATED_MINLEN = ("annotated_types.MinLen", "py_annotated::Constraint")
    TYPE_DESCRIPTOR = ("builtin type descriptor", "py_typingext::Descriptor")
    TYPE_ARGS = ("singleton tuple of int type descriptor", "py_typingext::Args")
    PACKAGING_VERSION = ("packaging.version.Version", "py_packaging::Version")

    @property
    def py(self) -> str:
        return self.value[0]

    @property
    def rs(self) -> str:
        return self.value[1]


# Decimal tuple values are inferred, not names implicitly added to Python scope.
HINTS = {k.py: k for k in (Type.INT, Type.FLOAT, Type.COMPLEX, Type.BOOL, Type.STR)}
NUMBER = {Type.INT, Type.FLOAT}
FRACTION_FIELDS = {"numerator": 0, "denominator": 1}
_TOML_NAME = r"[A-Za-z0-9_-]+"
_TOML_LEAD = r"[ \t]*"
_TOML_TAIL = r"[ \t]*(?:#.*)?"
_TOML_ESCAPE = r'\\(?:[btnfr"\\]|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})'
_TOML_BLANK = re.compile(_TOML_TAIL)
_TOML_TABLE = re.compile(rf"{_TOML_LEAD}\[[ \t]*({_TOML_NAME})[ \t]*\]{_TOML_TAIL}")
_TOML_FORBIDDEN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_TOML_ESCAPES = re.compile(_TOML_ESCAPE)
_TOML_QUOTED = r'"(?:[^"\\]|' + _TOML_ESCAPE + r')*"|\'[^\']*\''
_TOML_PAIR = re.compile(
    rf"{_TOML_LEAD}(?P<key>{_TOML_NAME})[ \t]*=[ \t]*"
    rf"(?:(?P<flag>true|false)|(?P<num>[+-]?(?:0|[1-9](?:_?[0-9])*))"
    rf"|(?P<string>{_TOML_QUOTED})){_TOML_TAIL}"
)
DECIMAL_FIELDS = {"sign": Type.INT, "digits": Type.DIGITS, "exponent": Type.INT}


@dataclass(frozen=True)
class RecordType:
    """One declaration's static shape; native values carry their exact schema."""
    py: str
    fields: tuple[str, ...]
    symbol: str
    origin: str = "dataclass"
    rs = "py_rt::IntRecord"


@dataclass(frozen=True)
class NamespaceType:
    # Field order is an instance property, not part of the type. This lets two
    # branches build the same fields in different orders without losing either.
    fields: frozenset[str]
    rs = "py_rt::IntNamespace"

    @property
    def py(self) -> str:
        return "SimpleNamespace(" + ", ".join(sorted(self.fields)) + ")"


@dataclass(frozen=True)
class TomlTableType:
    """Immutable schema, independent of declaration order and value contents."""

    fields: tuple[tuple[str, "Type | TomlTableType"], ...]
    py = "TOML table"
    rs = "py_toml::Table"

    def field(self, name: str) -> "Type | TomlTableType | None":
        index = bisect_left(self.fields, name, key=lambda pair: pair[0])
        if index < len(self.fields) and self.fields[index][0] == name:
            return self.fields[index][1]
        return None


@dataclass(frozen=True)
class AttrMapType:
    # The static key set determines supported projections. Insertion order is
    # an independent native instance property, like Python dict's order.
    fields: frozenset[str]
    py = "cattrs unstructured int mapping"
    rs = "py_cattrs::IntDict"


@dataclass(frozen=True)
class PydanticModelType:
    py: str
    fields: tuple[tuple[str, Type], ...]
    rs = "py_pydantic::Model"


@dataclass(frozen=True)
class PydanticMapType:
    fields: frozenset[tuple[str, Type]]
    py = "pydantic model_dump mapping"
    rs = "py_pydantic::Map"


Kind = Type | RecordType | NamespaceType | TomlTableType | AttrMapType | PydanticModelType | PydanticMapType


@dataclass(frozen=True)
class Value:
    kind: Kind
    text: str


@dataclass(frozen=True)
class Variable:
    rust_name: str
    kind: Kind
    param_name: str | None = None


@dataclass(frozen=True)
class Function:
    node: ast.FunctionDef | ast.AsyncFunctionDef
    rust_name: str
    arguments: tuple[tuple[str, Type], ...]
    result: Type


class TranslationError(Exception):
    def __init__(self, path: str, line: int, column: int, reason: str):
        super().__init__(f"{path}:{line}:{column}: error: {reason}")


def rust_string(value: str) -> str:
    pieces = ['"']
    escapes = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    for c in value:
        if c in escapes:
            pieces.append(escapes[c])
        elif c.isprintable():
            pieces.append(c)
        else:
            pieces.append(f"\\u{{{ord(c):x}}}")
    pieces.append('"')
    return "".join(pieces)


@dataclass(frozen=True)
class ModuleAdapter:
    """Static lowering metadata, not a loaded Python module."""

    constants: dict[str, Value]
    functions: dict[str, int]
    class_bases: tuple[str, ...] = ()
    decorators: tuple[str, ...] = ()
    classinfo: tuple[str, ...] = ()


# Standard ANSI SGR code arithmetic; Colorama itself is never imported.
# A namespace is a compile-time selector, not a stored Python object.
_COLOR_NAMES = ("BLACK", "RED", "GREEN", "YELLOW", "BLUE", "MAGENTA", "CYAN", "WHITE")
COLORAMA_CODES = {}
for _group, _base, _light in (("Fore", 30, 90), ("Back", 40, 100)):
    _palette = {name: _base + i for i, name in enumerate(_COLOR_NAMES)}
    _palette.update({"LIGHT" + name + "_EX": _light + i for i, name in enumerate(_COLOR_NAMES)})
    _palette["RESET"] = _base + 9
    COLORAMA_CODES[_group] = _palette
COLORAMA_CODES["Style"] = {"BRIGHT": 1, "DIM": 2, "NORMAL": 22, "RESET_ALL": 0}
COLORAMA_CONSTANTS = {
    f"{namespace}.{name}": Value(Type.STR, f"String::from({rust_string(chr(27) + '[' + str(code) + 'm')})")
    for namespace, palette in COLORAMA_CODES.items() for name, code in palette.items()
}

MAKO_IMPORT = "mako.template"
MAKO_PACKAGE = ("mako", "<package>")
DEFUSEDXML_IMPORT = "defusedxml.ElementTree"
DEFUSEDXML_PACKAGE = ("defusedxml", "<package>")
PIL_IMAGE_IMPORT = "PIL.Image"
PIL_PACKAGE = ("PIL", "<package>")
IMAGEIO_IMPORT = "imageio.v3"
IMAGEIO_PACKAGE = ("imageio", "<package>")
REPORTLAB_IMPORT = "reportlab.pdfgen.canvas"
REPORTLAB_PACKAGE = ("reportlab", "<package>")
FONTTOOLS_IMPORT = "fontTools.ttLib"
FONTTOOLS_PACKAGE = ("fontTools", "<package>")
PDFMINER_IMPORT = "pdfminer.high_level"
PDFMINER_PACKAGE = ("pdfminer", "<package>")
DOCUTILS_IMPORT = "docutils.core"
DOCUTILS_PACKAGE = ("docutils", "<package>")
STRIPRTF_IMPORT = "striprtf.striprtf"
STRIPRTF_PACKAGE = ("striprtf", "<package>")
LXML_IMPORT = "lxml.etree"
LXML_PACKAGE = ("lxml", "<package>")
LXML_REQUIRED_USE = 'immediate etree.fromstring(one positional literal XML str or strict UTF-8 bytes).tag/.text; one root, <=65536 UTF-8 bytes, ASCII names <=128 bytes, depth<=32, elements<=4096, <=32 unique quoted attributes per element; ordinary XML 1.0 raw characters, normalized CRLF/CR, first root text before child or None; no references, BOM prefix, DTD, declarations, comments, PI, CDATA, namespaces, other options, dynamic data, stored elements, I/O or APIs'
XML_IMPORT = "xml.etree.ElementTree"
XML_PACKAGE = ("xml", "<package>")
XML_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,127}")
XML_REQUIRED_USE = ("xml.etree.ElementTree.fromstring(one positional XML literal <=65536 UTF-8 bytes); "
                    "Element.findtext(positional literal direct-child tag, optional literal str/None default); "
                    "plain XML only, no references, namespaces, other markup or I/O")
EMAIL_IMPORT = "email.utils"
EMAIL_PACKAGE = ("email", "<package>")
EMAIL_REQUIRED_USE = ("email.utils.format_datetime(inline datetime with signed i32 literals and explicit UTC "
                      "tzinfo, optional literal bool usegmt); no other time zones or datetime operations")
URLLIB_IMPORT = "urllib.parse"
URLLIB_PACKAGE = ("urllib", "<package>")
MATPLOTLIB_IMPORT = "matplotlib.pyplot"
MATPLOTLIB_PACKAGE = ("matplotlib", "<package>")
COLORLOG_REQUIRED_USE = 'immediate ColoredFormatter([literal fixed %-format], [force_color=literal bool]).format(logging.LogRecord(literal ASCII name, INFO or 20, literal ASCII pathname, literal nonnegative lineno, str, (), None)); message <=65536 UTF-8 bytes; four literal formats with optional %(reset)s suffix, default green INFO/reset and FORCE_COLOR/NO_COLOR presence; no stored formatter/record, other levels/options/fields or logging I/O'
TYPER_REQUIRED_USE = 'static Typer() or Typer(add_completion=False), one top-level @app.command() function with required unshadowed positional str and None/omitted return annotation, final app() or exact __main__ guard; Linux explicit original script argv[0], basename 1..128 ASCII [A-Za-z0-9._-], one positional 0..4096 UTF-8 byte str or -- followed by str; no options/help/completion, dynamic command registration or other APIs'
WRAPT_REQUIRED_USE = 'immediate ObjectProxy(one positional int/i128, bool, str, or list[int] expression).__wrapped__; evaluate once and return original supported value, list aliases retained; 0..65536 UTF-8 bytes for str, 0..4096 list items; no stored proxy, forwarded attributes, proxy mutation, other types/options or APIs'
STRUCTLOG_REQUIRED_USE = 'immediate ReturnLogger().info(one positional str expression) -> unchanged str; zero-argument constructor, 0..65536 UTF-8 bytes, evaluate once; top-level structlog imports/aliases only, no stored logger, other levels/types/arguments/options, testing submodule, processors or logging I/O'
DECORATOR_REQUIRED_USE = 'one immediate top-level @decorator(caller) on a plain int-returning function with 0..4 required ordinary positional int parameters; preceding plain caller has unannotated callback plus identical int parameters and int return; direct callback calls only, no recursion, dynamic values, options, variadic or other decorators; static Rust original and wrapper preserve target signature'
TQDM_REQUIRED_USE = 'immediate for over tqdm(one positional inline list/tuple display of 0..4096 int/i128 expressions, disable=True literal) or tqdm(range(1..3 positional int/i128 expressions), disable=True literal); range length <=4096, nonzero step, unshadowed builtin; evaluate inputs once in order, yield ints lazily with no progress output; no TQDM_ environment overrides, named sources, stored wrappers, options, enabled rendering or other APIs'
LOGURU_REQUIRED_USE = 'standalone logger.remove(), add(one positional zero-argument io.StringIO buffer, format=one of five fixed literal formats), info(one positional str or literal format with one {} plus one positional str); remove default first, one active in-memory sink; Linux without LOGURU_ overrides; shared aliases/getvalue, preserve raw message and append LF; 0..65536 UTF-8 bytes message/record/stream; no real log I/O, background, other options or APIs'
CLICK_REQUIRED_USE = 'standalone echo(one positional str expression, file=io.StringIO() buffer expression, nl=True literal); zero-argument StringIO with click import, shared aliases, truth and getvalue(); strip complete ASCII CSI escape sequences, append LF; 0..65536 UTF-8 bytes per input, accumulated output <=65536 bytes; no disk, implicit stdout/stderr, context, other colors/options/stream types or CLI APIs'
BABEL_IMPORT = "babel.numbers"
BABEL_PACKAGE = ("babel", "<package>")
BABEL_REQUIRED_USE = "format_decimal(one positional signed i128 int expression, locale='en_US' literal) -> str; magnitude <=10**25-1, default Decimal context (precision28), comma groups and minus sign; numbers submodule only, evaluate once; no bool/float/Decimal, other locales/arguments/options, modified context or APIs"
BOLTONS_IMPORT = "boltons.iterutils"
BOLTONS_PACKAGE = ("boltons", "<package>")
MUNCH_REQUIRED_USE = 'immediate Munch(one positional inline dict display).field; 0..4096 pairs, literal public ASCII keys 1..64 bytes excluding Python keywords and dict/Munch method names, nonbool signed i128 value expressions; evaluate all values once left-to-right, last duplicate wins, missing field raises AttributeError; no dynamic keys, stored Munch, mutation, other options or APIs'
ADDICT_REQUIRED_USE = 'immediate Dict(one positional inline dict display).existing_field; 1..4096 pairs, literal public ASCII keys 1..64 bytes excluding Python keywords and dict/Dict method names, nonbool signed i128 value expressions; evaluate all values once left-to-right, last duplicate wins; no dynamic keys, missing/autovivification, stored Dict, mutation, other options or APIs'
PENDULUM_REQUIRED_USE = 'immediate date(year, month, day).add(days=n).isoformat(); four nonbool signed i128 int expressions, Gregorian years 0001..9999 and integer day arithmetic, constructor validation before evaluating days; no stored Date objects, other keywords, timezones or APIs'
DATEPARSER_REQUIRED_USE = "immediate parse(one positional str, languages=['en']).isoformat(); exact valid Gregorian ASCII YYYY-MM-DD, years 0001..9999; naive midnight ISO timestamp; no invalid dates, other parser forms, languages, arguments, stored datetime objects or APIs"
RUAMEL_IMPORT = "ruamel.yaml"
RUAMEL_PACKAGE = ("ruamel.yaml", "<package>")
MSGSPEC_PACKAGE = ("msgspec", "<json-package>")
RUAMEL_REQUIRED_USE = "immediate YAML(typ='safe').load(one positional literal str); 1..4096 ASCII bytes, signed decimal i128 (leading zeros decimal), exact true/True/TRUE false/False/FALSE, null/Null/NULL/~, alphabetic words separated by spaces (YAML 1.2 yes/on are strings); returns native int/bool/None/str; no dynamic input, other scalar forms, collections, tags, anchors, aliases, directives, streams, saved loaders, options or APIs"
PARSEDATETIME_REQUIRED_USE = 'immediate Calendar().parse(one str, sourceTime=inline naive datetime(3..6 positional signed i32 literals))[1] or [0][literal 0..8]; strict valid ASCII YYYY-MM-DD target year 1000..9999, source Gregorian years 0001..9999; successful date-only status and numeric struct_time fields, preserving source clock and weekday/year-day; no relative/invalid targets, clocks, options, stored objects or APIs'
YAML_REQUIRED_USE = 'safe_load(one positional explicit str literal): canonical ASCII signed i128 decimal or YAML 1.1 true/false/yes/no/on/off in lower/title/upper case, optional LF or LF...LF; safe_dump(one positional int or bool expression): exact canonical scalar with LF...LF; no other types, grammar, documents, tags, aliases, streams, options or API'
ISODATE_REQUIRED_USE = 'immediate parse_date(one positional str).isoformat(); exact ASCII YYYY-MM-DD, Gregorian years 0001..9999; numeric month 00 maps to default January in isodate 0.7.2; no other parser forms, stored date objects, arguments or APIs'
ISO8601_REQUIRED_USE = 'immediate parse_date(one positional str).isoformat(); exact ASCII YYYY-MM-DDTHH:MM:SS[.fraction 1..6 digits](Z|+00:00), Gregorian years 0001..9999 and ordinary time 00:00:00..23:59:59, canonical +00:00, six fractional digits only when nonzero, default Decimal context; no other parser forms, offsets, zones, stored datetime objects, parameters or APIs'
PYTZ_REQUIRED_USE = "immediate timezone('UTC').localize(datetime(year,month,day[,hour,minute,second,microsecond])).isoformat(); UTC literal, 3..7 positional signed i32 nonbool integer literals, no keywords, Gregorian years 0001..9999, canonical +00:00, six fractional digits only when nonzero; no other zones, stored objects, timezone data, DST or APIs"
HOLIDAYS_REQUIRED_USE = "immediate literal valid ASCII 2024-MM-DD in/not in country_holidays('US', years=[2024]) or len(country_holidays('US', years=[2024])); one comparison, exact positional country and single years list keyword; native US federal calendar table from holidays 0.111; no mapping objects, names, other years/countries/options or APIs"
TZDATA_REQUIRED_USE = "immediate importlib.resources.files(imported tzdata module).joinpath(literal 'zoneinfo/UTC').read_bytes(); exact 111 bytes from tzdata 2026.6 pinned wheel, native embedded bytes value; only explicit importlib.resources imports and aliases for this chain, no filesystem/network/resource objects/other paths or APIs"
ARROW_REQUIRED_USE = 'immediate get(one positional str).isoformat(); exact ASCII YYYY-MM-DDTHH:MM:SS[.fraction 1..6 digits](Z|+00:00), valid Gregorian years 0001..9999, midnight 24:00:00 rollover, six fractional digits only when nonzero, canonical +00:00; no other parser forms, offsets, zones, stored Arrow objects, parameters or APIs'
SIX_REQUIRED_USE = 'iteritems(inline str->int dict display) in direct for with two distinct simple name targets; 0..4096 pairs, keys <=4096 UTF-8 bytes, i128 nonbool values, first insertion order/last duplicate value, all inputs evaluated once left-to-right before loop; isinstance(supported str/int/bool/float/complex/bytes/None expression, imported string_types) with unshadowed builtin, evaluate once; no saved dict/iterator/type tuple, kwargs, unpacking dict, mutation, other types or APIs'
BOLTONS_REQUIRED_USE = 'chunked(inline int list/tuple or named list[int], int size) in direct for; 0..4096 signed i128 integer items, size 1..4096, source then size evaluated once, eager snapshot after size, fresh mutable list[int] per group, final partial; no stored outer list, count/fill/other options or APIs'
RICH_IMPORT = "rich.text"
RICH_PACKAGE = ("rich", "<package>")
RICH_REQUIRED_USE = 'immediate rich.text.Text(one positional str expression).plain -> str; 0..4096 UTF-8 bytes before filtering; remove exactly U+0007 U+0008 U+000B U+000C U+000D, preserve all other Unicode scalar values; evaluate once; no stored Text, styles, markup, spans, rendering, options or other APIs'
TERMCOLOR_REQUIRED_USE = "colored(one positional str expression, literal 'red' positional or color='red', force_color=True) -> str; 0..4096 UTF-8 bytes, ANSI SGR red prefix ESC[31m and reset ESC[0m, preserve text exactly, evaluate once, ignore terminal and environment; no other types, colors, options, terminal configuration or other APIs"
COLORAMA_REQUIRED_USE = 'direct Fore/Back/Style.NAME string constants, from colorama import namespace or module aliases; 38 explicit ASCII ANSI SGR sequences (8 standard and 8 bright Fore/Back colors plus RESET, Style.BRIGHT/DIM/NORMAL/RESET_ALL); ordinary str values; no namespace values, mutation, reflection, init/deinit, terminal translation, options or other APIs'
TABULATE_REQUIRED_USE = "tabulate(one positional literal list/tuple table, tablefmt='plain') -> str; rows literal list/tuple, rectangular 1..64 rows x 1..16 columns, cells literal str 1..128 bytes printable ASCII 0x20..0x7e first ASCII letter and no trailing space, exclude case-insensitive nan/inf/infinity; text columns left-aligned, max width plus 2 spaces, no last-column padding or final newline; no dynamic cells, numeric parsing, empty/multiline/ANSI/Unicode cells, headers, other options or APIs"
HUMANIZE_REQUIRED_USE = 'intcomma(one positional int expression) -> str; nonnegative signed-i128 0..i128::MAX, default English locale decimal ASCII comma groups of three; evaluate argument once; no bool, negative, other numeric types, string/bytes, kwargs/options, localization or other APIs'
INFLECTION_REQUIRED_USE = 'underscore(one positional str), camelize(one positional str) -> str; default options only; 1..4096 ASCII bytes, grammar [A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)* for underscore and only _ separators for camelize; acronym and lower/digit-to-upper boundaries, lowercase underscore; camelize uppercase segment first char, preserve remainder; no Unicode, namespace, leading digit, repeated/edge separators or other APIs'
INFLECT_REQUIRED_USE = 'immediate engine().plural(one positional str) -> str; zero-argument default engine; explicit 139 lowercase ASCII ordinary English nouns, <=16 bytes, regular s/es/y and listed irregular/same forms only; no other words, case variants, Unicode, whitespace, counts, engine state, mutation or other API'
SLUGIFY_REQUIRED_USE = "slugify(str) -> str for <=4096 bytes; ASCII alnum, SP TAB CR LF and -_./!?:; only; lowercase and collapse separators to default hyphen; exactly one positional str, no options/entities/Unicode"
TEXT_UNIDECODE_REQUIRED_USE = "unidecode(str) -> str for <=4096 UTF-8 bytes; ASCII passthrough and selected conventional Russian Cyrillic letters; exactly one positional str; no options or general transliteration"
UNIDECODE_REQUIRED_USE = "unidecode(str) -> str for <=4096 UTF-8 bytes; ASCII passthrough and selected conventional Russian Cyrillic letters; exactly one positional str; no options or general transliteration"
WCWIDTH_REQUIRED_USE = "wcwidth(str) -> int for empty or one Unicode scalar; wcswidth(str) -> int for <=4096 UTF-8 bytes; Unicode 18.0.0, default narrow ambiguous width and grapheme state; exactly one positional str; no options or terminal overrides"
EMOJI_REQUIRED_USE = "demojize(str) -> str, exactly one positional str plus optional literal language='en'; <=4096 UTF-8 bytes, ASCII and Russian letters plus 86 specified emoji sequences with longest matching; no arbitrary Unicode, custom delimiters, options or general emoji vocabulary"
CHARDET_REQUIRED_USE = "immediate detect(bytes)[literal encoding/confidence/mime_type], exactly one positional bytes argument; 1..4096 printable ASCII plus TAB/LF/CR, excluding escape/markup markers and binary magic; language and other keys/options unsupported; no general detector or dict"
CHARSET_NORMALIZER_REQUIRED_USE = "immediate from_bytes(bytes).best().encoding -> str, exactly one positional bytes argument; up to 2560 bytes, strict UTF-8, optional UTF-8 BOM, empty or restricted ASCII or Russian lowercase single-script text; bounded punctuation/word lengths; no options or general encoding detection"
IDNA_REQUIRED_USE = "encode(str) -> bytes, decode(str or ASCII bytes) -> str; one positional argument plus optional literal uts46=False only; ASCII LDH and bounded lowercase Latin-1/Russian Cyrillic IDNA2008 labels, canonical Punycode, ASCII dot only, up to 63 encoded bytes per label and 253 per domain (254 with trailing dot), no network/mapping/normalization"
YARL_REQUIRED_USE = "URL(one positional str), 1..4096 ASCII bytes, lowercase http(s):// plus simple DNS host, no port/credentials/fragment/dot segments, printable ASCII percent decoding only; .path, .query first-str indexing/len/truth/getall(str) ordered fresh read-only list[str] display/len/truth/index, no default/mutation/other APIs"
MULTIDICT_REQUIRED_USE = "MultiDict() or one positional inline list/tuple of 0..4096 inline list/tuple str/int pairs; keys <=4096 UTF-8 bytes; exact nonbool int/i128 values; positional getall(str) gives fresh list[int] in insertion order, duplicate keys preserved; missing KeyError; len counts all pairs, truth/aliases; no default, mutation, subscript, display, ordering, comparison or other APIs"
FROZENDICT_REQUIRED_USE = "frozendict() or one positional inline dict of 0..4096 str to nonbool int pairs; keys <=4096 UTF-8 bytes; duplicate keys last wins; positional get(str,int) with required explicit int default, str lookup, len/truth; no repr/formatting, ordering, comparison, mutation or other APIs"
IMMUTABLES_REQUIRED_USE = "Map() or one positional inline dict of 0..4096 str to nonbool int pairs; keys <=4096 UTF-8 bytes; duplicate keys last wins; positional set(str,int) returns immutable map preserving old aliases; str lookup, len/truth; no repr/formatting, ordering, comparison, mutation or other APIs"
BIDICT_REQUIRED_USE = "bidict() or one positional inline dict of 0..4096 str pairs (each <=4096 UTF-8 bytes); last duplicate key wins before duplicate-value validation; read-only inverse, aliases, str lookup, len/truth; no object formatting, mutations, membership, comparisons or other APIs"
PYRSISTENT_REQUIRED_USE = "pvector() or one positional inline list/tuple of 0..4096 exact nonbool int/i128 expressions; append(one positional int) returns a new immutable vector preserving old aliases; chaining, len/truth/index/display; max4096 elements, no slices, comparisons, membership, iteration, mutation or other APIs"
FROZENLIST_REQUIRED_USE = "FrozenList() or one positional/items= inline int list/tuple or named list[int]; signed i128 nonbool, 0..4096 items, independent snapshot; named or immediate constructor freeze() and append(one positional int) return None; .frozen, len/truth/index/display, shared aliases; frozen append RuntimeError; no other mutation, comparisons, iteration or APIs"
SORTED_REQUIRED_USE = "SortedList() or one positional/iterable= inline list/tuple of 0..4096 exact int/i128 expressions; named or immediate constructor .add and .bisect_left one positional/value= int; shared aliases, len/truth/index/display; max4096 elements; no keyed sorting, membership/comparisons, iteration or other APIs"
CACHE_REQUIRED_USE = "LRUCache(int maxsize positional or maxsize=; 0..4096), str key <=4096 UTF-8 bytes, exact int/i128 values; single subscript assignment/read/del, membership without touch, len/truth/maxsize/currsize, named clear(), shared aliases; no general map or other APIs"
TOOLZ_REQUIRED_USE = 'partition_all(int n, inline list/tuple of 0..4096 int/i128 expressions) in direct for; n within signed index-size range, n<=0 empty, n>4096 subset error; immutable int tuple groups, len/truth/index/eq-ne/display/iteration; no named source, saved iterator, kwargs or other APIs'
MORE_ITERTOOLS_REQUIRED_USE = 'chunked(inline list/tuple of 0..4096 int/i128 expressions, int n) in direct for; 0<=n<=4096, fresh mutable list[int] per lazy group, last partial; no named source, saved iterator, strict/other keywords or other APIs'
DATEUTIL_IMPORT = "dateutil.relativedelta"
DATEUTIL_PACKAGE = ("dateutil", "<package>")
DATEUTIL_REQUIRED_USE = "(datetime.date.fromisoformat(literal ASCII YYYY-MM-DD) + relativedelta(months=1)).isoformat(); exact one literal int 1 keyword, proleptic Gregorian month-end clamp, year 1..9999; no standing dates/deltas, other operations or API"
PACKAGING_IMPORT = "packaging.version"
PACKAGING_PACKAGE = ("packaging", "<package>")
CONCURRENT_IMPORT = "concurrent.futures"
CONCURRENT_PACKAGE = ("concurrent", "<package>")
URLLIB_REQUIRED_USE = ("urllib.parse.quote(one str expression, optional literal str safe default '/'; "
                       "UTF-8; no bytes, alternate encodings, decoding or I/O)")
HTTP_REQUIRED_USE = ("http.HTTPStatus(one positional signed i128 integer literal).phrase; "
                     "CPython 3.12.16 registry; immediate access only; no HTTP I/O")
DATE_REQUIRED_USE = ("datetime.date.fromisoformat(one positional literal ASCII YYYY-MM-DD).isoformat(); "
                     "immediate use only; no compact or week dates, clock or arithmetic")
CALENDAR_REQUIRED_USE = ("calendar.isleap(one positional int); calendar.monthrange(two positional int values); "
                         "signed i128, Gregorian, CPython 3.12.16 tuple display and literal indexing")
TIME_REQUIRED_USE = ("time.gmtime(one positional signed integer literal); UTC, POSIX seconds "
                     "[-62135596800, 253402300799], CPython 3.12.16 Linux struct_time")
SHIM_REQUIRED_USE = "timezone('UTC').utcoffset(one positional None or inline datetime with signed i32 literals); immutable zero timedelta fields, display, truth, comparison and total_seconds; tzinfo absent, None or explicit UTC; no warnings for this API, no saved timezone, other zones, tzdata access, clock or APIs"
ZONEINFO_REQUIRED_USE = ("ZoneInfo('UTC').utcoffset(one positional None or inline datetime with signed i32 literals); "
                         "zero timedelta; UTC only, no timezone database or clock")
IPADDRESS_REQUIRED_USE = ("ipaddress.IPv4Address(one ASCII string literal <=65536 bytes, positional or address=).compressed; "
                          "CPython 3.12.16 strict decimal octets; immediate access only; no network")
PATHLIB_REQUIRED_USE = ("pathlib.PurePosixPath(0..8 positional Unicode string literals, total <=65536 UTF-8 bytes)."
                        "name/suffix/parts; read-only tuple[str], no filesystem")
POSIXPATH_REQUIRED_USE = ("posixpath.join(1..8 positional str expressions or sole a=); "
                           "basename(one str expression, positional or p=); lexical POSIX only, no filesystem")
NTPATH_REQUIRED_USE = ("ntpath.splitdrive(one str expression, positional or p=); "
                       "basename(one str expression, positional or p=); lexical Windows only, read-only tuple[str], no filesystem")
IO_REQUIRED_USE = 'BytesIO() or BytesIO(one positional bytes expression <=65536 bytes); read([int or literal None]), seek(int[, int]), tell(); shared cursor, no files; StringIO inline tokenize literal reader, or zero-argument append-only buffer/truth/getvalue() with click/loguru import for explicit in-memory output'
ASYNCIO_REQUIRED_USE = 'Top-level typed async def (existing scalar/bytes positional arguments and return or None); direct run(name(args)) in module-level expressions only; await sleep(literal int 0) in coroutine returns None, no binding None; actual Rust single-task Future/yield, sequential runs; no stored coroutine, arbitrary await, nested run, tasks, timers, event-loop access, concurrency or other API'
MATPLOTLIB_REQUIRED_USE = 'matplotlib.pyplot only: one direct top-level plot(xs, ys), then one direct top-level savefig(literal "out.svg"); positional lists/tuples of int/float expressions or named list[int], no bool; equal lengths 2..127, finite abs<=1e6, nonconstant span >=1e-6*max(1,maxabs); snapshot at plot, default line geometry and fixed SVG viewBox, simple native ticks; exclusive new output, no overwrite/other paths/figure objects/GUI/config/other APIs; not pixel or full pyplot parity'
RANDOM_REQUIRED_USE = 'Random(one positional nonnegative int expression in signed i128 range, not bool).random() -> float; immediate first 53-bit MT19937 result matching CPython 3.12.16 integer seeding, fresh generator every call; no stored generator/method, other seed types, default/system entropy, global state, cryptographic use or other APIs'
LOCALE_REQUIRED_USE = 'localeconv() zero-argument immediate subscript by one of the 18 known literal str field keys; fixed C locale only (CPython 3.12.16 Linux CHAR_MAX=127), str/int/fresh list[int] results; no whole dictionary, stored call, host locale/environment, files, setlocale or other APIs'
GETTEXT_REQUIRED_USE = 'NullTranslations() inline zero-argument constructor only; gettext(one positional str) -> str, ngettext(two positional str expressions and signed i128 int, not bool) -> str, singular if n == 1 else plural; all arguments evaluated left to right; no stored instance/method, fallback, catalog, locale, files, installation or other APIs'
PLATFORM_REQUIRED_USE = 'system() no arguments -> str; Rust target OS linux -> Linux, windows -> Windows, macos -> Darwin, other targets fail at call; native target selection, not translator host; no environment access, commands, OS probes or other APIs'
SOCKET_REQUIRED_USE = 'inet_aton(one positional str expression): four canonical decimal ASCII octets 0..255, no leading zeros except 0; inet_ntoa(one positional bytes expression, exactly four bytes); native bytes/string conversion in network byte order; reject legacy short/octal/hex/whitespace and NUL, no sockets, network, DNS or other APIs'
CONCURRENT_REQUIRED_USE = 'concurrent.futures.Future() no arguments; set_result(one positional signed i128 int, not bool) -> None (no binding of None), result() -> int only completed; shared single-threaded state, aliases/reassignment, object truth, identity/equality with Future; repeat set_result emits InvalidStateError: FINISHED without object repr; pending result fails explicitly (no wait); no timeout, cancellation, executors, threads, formatting, ordering or other API'
THREADING_REQUIRED_USE = 'Event() no arguments; single-threaded shared boolean flag initially false; set()/clear() -> None (no binding of None), is_set() -> bool, aliases/reassignment, object truth, Event-to-Event identity and equality; no waits, threads, timeout, synchronization, GIL, formatting, ordering or other API'
QUEUE_REQUIRED_USE = "SimpleQueue() no arguments; shared FIFO of up to 4096 signed i128 int values (not bool); put(one positional int expression) -> None (no binding of None), get_nowait() -> int (queue.Empty on empty), empty() -> bool, alias/reassignment and object truth; no blocking, concurrency, timeout, qsize, formatting, object comparisons or other API"
WEAKREF_REQUIRED_USE = "ref(one positional array('B') expression), no callback; stored/cloned weak refs, zero-arg dereference yields optional strong handle, aliases/reassignment and single-name del for array/ref/result; identity comparisons involving result with array/None/result, bool/truth; no repr, equality/hash of weak refs, optional array methods, other object types, cycles or other APIs"
DOCTEST_REQUIRED_USE = 'DocTestParser().get_examples(one positional literal printable ASCII/LF <=65536 bytes, <=4096 split lines, <=256 PS1 prompts) in direct simple for loop; zero-arg constructor; same-indent immediate >>> and ... prompts followed by space or empty, output indentation and blank lines; read-only Example.source/want/lineno/indent; no tabs/CR, doctest: directives, Traceback (, stored parser/result, example execution or other API'
UNITTEST_REQUIRED_USE = 'standalone TestCase().assertEqual(a, b): zero-argument immediate constructor, exactly two positional expressions of the same type int (i128), str (<=65536 UTF-8 bytes each), or list[int] (<=4096 items each); evaluate once left-to-right, native equality, AssertionError on mismatch; integer message exact, bounded first-difference diagnostics for str/list without CPython diffs or traceback; no msg, stored cases, inheritance, runner, other APIs'
WARNINGS_REQUIRED_USE = 'standalone simplefilter(one literal action default/ignore/always), warn(one str expression[, unshadowed builtin UserWarning]); fresh default, dedup by message and call line, reset on each filter call, <=65536 UTF-8 bytes per message and <=4096 registry entries; basename and line stderr without source text, no environment filters, other categories/actions, stacklevel, hooks or other APIs'
TRACEBACK_REQUIRED_USE = "format_exception_only(ValueError([one str expression])) or format_exception_only(ValueError, ValueError([one str expression])); builtin ValueError only, immutable one-line list, Unicode scalar strings, no raise, traceback objects, notes, mutation or other APIs"
DIS_REQUIRED_USE = 'opname[one signed i128 int expression]; CPython 3.12.16 immutable 267-name table including placeholders, negative indices and IndexError bounds; no bool, slices, whole table, mutation, bytecode processing or other API'
KEYWORD_REQUIRED_USE = 'iskeyword(one positional str expression), issoftkeyword(one positional str expression); exact case-sensitive CPython 3.12.16 hard/soft keyword tables (35/4), Unicode without normalization; no lists, mutation or other API'
TOKENIZE_REQUIRED_USE = "generate_tokens(io.StringIO(literal ASCII assignment <=4096 bytes).readline) in direct simple for loop; NAME, =, unsigned decimal/base-prefixed integer token with single underscore separators, spaces/tabs around = and trailing, optional LF/CRLF; native TokenInfo fields type/string/start/end/line/exact_type and print/str, tok_name[token.type or token.exact_type], coordinate literal index; no evaluation, stream/generator storage, other syntax or APIs"
_TOKENIZE_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*[ \t]*=[ \t]*(?:0[xX]_?[0-9A-Fa-f](?:_?[0-9A-Fa-f])*|0[bB]_?[01](?:_?[01])*|0[oO]_?[0-7](?:_?[0-7])*|[0-9](?:_?[0-9])*)[ \t]*(?:\r?\n)?")
AST_REQUIRED_USE = "parse(one positional ASCII str literal <=4096 bytes, mode='eval'); immutable expression AST, Name/unsigned int 0..i128::MAX, unary +/- and binary +,-,*,/,//,%,**, <=256 nodes (including operators/context), <=32 depth (root=1); dump(node[, include_attributes=literal bool]) and direct for node in walk(tree), native fields/byte coordinates and BFS; no evaluation, runtime parsing, direct field access, mutation or other API"
INSPECT_REQUIRED_USE = 'str(inspect.signature(f)): direct name of a static typed top-level function; 0..64 required positional/positional-only parameters, ASCII identifier names 1..64 bytes and non-keywords, int/float/complex/bool/str/bytes annotations and None return, unshadowed annotation builtins; no defaults, decorators, varargs, keyword-only args, stored Signature, runtime reflection or other API'
CONTEXTLIB_REQUIRED_USE = 'with nullcontext([one positional value]) [as ordinary_name]: single item; int/float/complex/bool/str/bytes/list[int], None or zero arguments without as; evaluate once, same-name scope and aliases retained; no context object storage, closing, exception interception, multiple items or other API'
LOGGING_REQUIRED_USE = 'INFO constant (20); LogRecord only as immediate colorlog formatter argument; getLogger(one positional ASCII literal name [A-Za-z0-9_-]{1,64}, not root), StreamHandler(); standalone addHandler(handler), warning(str); aliases and shared per-name registry, identity deduplication, default stderr/lastResort, <=256 loggers and <=256 attached handlers per logger, <=65536 UTF-8 bytes per message; fresh process, UTF-8 writable stderr, no hierarchy, format arguments, root/global configuration, files or other API'
ARGPARSE_REQUIRED_USE = 'ArgumentParser() or ArgumentParser(prog=literal ASCII 1..24); standalone add_argument(literal public ASCII identifier 1..24) exactly once per parser, parse_args() on explicit startup argv, string field/Namespace repr/equality; default help and English usage, exit 0/2, POSIX basename, UTF-8 C locale 80 columns; no other options or APIs'
SQLITE3_REQUIRED_USE = "connect(literal ':memory:').execute(literal 'SELECT ?, ...', inline tuple/list of int or bool expressions).fetchone(); connection binding/alias permitted, 1..16 anonymous positional projections, SQL <=1024 UTF-8 bytes with ASCII case-insensitive SELECT, whitespace space/tab/CR/LF and optional terminal semicolon, INTEGER signed 64-bit, immutable integer tuple; no cursors retained, tables, general SQL, filesystem, native SQLite library or other API"
TARFILE_REQUIRED_USE = "open(fileobj=inline BytesIO(one positional bytes expression), mode='r:').getnames(); archive binding/alias permitted, read-only printable ASCII name list, uncompressed USTAR regular files/directories, unsigned header checksum and strict framing, input <=65536 bytes, <=126 members, 512-byte alignment; no links, GNU/PAX, compression, extraction or paths on disk"
ZIPFILE_REQUIRED_USE = 'ZipFile(inline BytesIO(one positional bytes expression)).namelist()/read(one positional str expression); archive binding/alias permitted, read-only printable ASCII name list, ZIP32 stored/deflate, strict framing and CRC on read; input <=65536 bytes, <=256 unique names of 1..1024 bytes, each output <=4194304 bytes; no extra fields, comments, data descriptors, encryption, ZIP64, multidisk or paths on disk'
LZMA_REQUIRED_USE = 'decompress(one positional bytes expression); one XZ stream with single LZMA2 filter, compressed/uncompressed chunks, NONE/CRC32/CRC64, strict framing/index; <=4096 blocks, <=65536 chunks, input <=4300000 bytes, output <=4194304 bytes; no SHA256, other filters, format variants, trailing bytes or other API'
BZ2_REQUIRED_USE = 'decompress(one positional bytes expression); single BZh1-9 bzip2 stream, up to 4096 ordinary blocks, strict block/combined CRC and zero padding, input <=4300000 bytes, output <=4194304 bytes; no randomized blocks, trailing bytes or other API'
ZLIB_REQUIRED_USE = 'compress/decompress(one positional bytes expression); RFC1950 default 32 KiB window, deterministic stored blocks for compress, stored/fixed/dynamic DEFLATE for decompress, strict Adler32; raw <=4194304 bytes, wire <=4198400 bytes; no dictionary, trailing bytes or other API'
GZIP_REQUIRED_USE = 'decompress(one positional bytes expression); single RFC1952 gzip member, stored/fixed/dynamic DEFLATE, strict CRC32/ISIZE and header CRC when present, compressed <=1048576 bytes, output <=4194304 bytes; no trailing bytes or other API'
SHUTIL_REQUIRED_USE = 'copyfile(two positional str expressions); Linux x86_64 private cwd (0700, current euid), regular source <=16777216 bytes, two basenames <=255 UTF-8 bytes, exclusive new 0600 destination, no symlinks or overwrite; requires procfs and umask permits owner-rw'
TEMPFILE_REQUIRED_USE = "TemporaryDirectory() in direct single with/as simple name; Linux x86_64 explicit absolute canonical private TMPDIR (0700, current euid), umask permits owner-rwx; verified owned empty directory only, no recursive removal or concurrent external mutation"
GLOB_REQUIRED_USE = "iglob(one positional literal '*') in direct simple for loop; one working directory, visible Unicode names, <=4096 names/1048576 UTF-8 bytes, unspecified order"
SYS_REQUIRED_USE = ("argv: read-only list[str]; first runtime argument is the original script argv[0]; "
                    "1..4096 Unicode scalar arguments, total <=1048576 UTF-8 bytes")
OS_REQUIRED_USE = ("getcwd(); getenv(positional str[, str or literal None]); "
                   "Unicode scalar values, explicit read-only process queries; no other API")
COLORSYS_REQUIRED_USE = "rgb_to_hsv(three positional finite float expressions in [0,1]); immutable tuple of three floats, no int/bool coercion or other API"
GRAPHLIB_REQUIRED_USE = 'tuple(TopologicalSorter(literal str graph).static_order()); <=256 mapping pairs and nodes, <=4096 dependency occurrences, <=65536 UTF-8 bytes; ordered list/tuple predecessors; no other API'
UUID_REQUIRED_USE = ("uuid.UUID(one ASCII string literal <=65536 bytes, positional or hex=).hex; "
                     "CPython 3.12.16 parsing; immediate access only; no generation")
TIME_FIELDS = ("tm_year", "tm_mon", "tm_mday", "tm_hour", "tm_min", "tm_sec",
               "tm_wday", "tm_yday", "tm_isdst")
DATE_ISO_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
EMAIL_DATETIME_INPUTS = {"datetime", "timezone", "UTC"}
EMAIL_DATETIME_FIELDS = ("year", "month", "day", "hour", "minute", "second", "microsecond")

MODULES: dict[str, ModuleAdapter] = {
    "doctest": ModuleAdapter({}, {"DocTestParser": 0}),
    "tokenize": ModuleAdapter({"tok_name": Value(Type.STR, "")}, {"generate_tokens": 1}),
    "ast": ModuleAdapter({}, {"parse": 1, "dump": 1, "walk": 1}),
    "inspect": ModuleAdapter({}, {"signature": 1}),
    "contextlib": ModuleAdapter({}, {"nullcontext": 1}),
    "logging": ModuleAdapter({"INFO": Value(Type.INT, "20i128")}, {"getLogger": 1, "StreamHandler": 0, "LogRecord": 7}),
    "argparse": ModuleAdapter({}, {"ArgumentParser": 0}),
    "array": ModuleAdapter({}, {"array": 1}),
    "base64": ModuleAdapter({}, {"b64encode": 1, "b64decode": 1}),
    "binascii": ModuleAdapter({}, {"hexlify": 1, "unhexlify": 1}),
    "bisect": ModuleAdapter({}, {"bisect_left": 2, "bisect_right": 2}),
    "calendar": ModuleAdapter({}, {"isleap": 1, "monthrange": 2}),
    "cmath": ModuleAdapter({}, {"phase": 1}),
    "codecs": ModuleAdapter({}, {"decode": 3}),
    "collections": ModuleAdapter({}, {"Counter": 1}),
    "copy": ModuleAdapter({}, {"copy": 1}),
    "csv": ModuleAdapter({}, {"reader": 1}),
    "dataclasses": ModuleAdapter({}, {}, decorators=("dataclass",)),
    "attrs": ModuleAdapter({}, {"field": 0}, decorators=("define",)),
    "cattrs": ModuleAdapter({}, {"unstructure": 1}),
    "pydantic": ModuleAdapter({}, {}, class_bases=("BaseModel",)),
    "annotated_types": ModuleAdapter({}, {"Gt": 1, "MinLen": 1}),
    "typing_extensions": ModuleAdapter({}, {"get_origin": 1, "get_args": 1}),
    "munch": ModuleAdapter({}, {"Munch": 1}),
    "addict": ModuleAdapter({}, {"Dict": 1}),
    "pendulum": ModuleAdapter({}, {"date": 3}),
    "dateparser": ModuleAdapter({}, {"parse": 1}),
    "yaml": ModuleAdapter({}, {"safe_load": 1, "safe_dump": 1}),
    "ruamel.yaml": ModuleAdapter({}, {"YAML": 0}),
    "parsedatetime": ModuleAdapter({}, {"Calendar": 0}),
    "isodate": ModuleAdapter({}, {"parse_date": 1}),
    "iso8601": ModuleAdapter({}, {"parse_date": 1}),
    "pytz": ModuleAdapter({}, {"timezone": 1}),
    "holidays": ModuleAdapter({}, {"country_holidays": 1}),
    "tzdata": ModuleAdapter({}, {}),
    "arrow": ModuleAdapter({}, {"get": 1}),
    "six": ModuleAdapter({}, {"iteritems": 1}, classinfo=("string_types",)),
    "boltons": ModuleAdapter({}, {"chunked": 2}),
    "more_itertools": ModuleAdapter({}, {"chunked": 2}),
    "toolz": ModuleAdapter({}, {"partition_all": 2}),
    "cachetools": ModuleAdapter({}, {"LRUCache": 1}),
    "colorlog": ModuleAdapter({}, {"ColoredFormatter": 0}),
    "typer": ModuleAdapter({}, {"Typer": 0}),
    "wrapt": ModuleAdapter({}, {"ObjectProxy": 1}),
    "structlog": ModuleAdapter({}, {"ReturnLogger": 0}),
    "decorator": ModuleAdapter({}, {"decorator": 1}),
    "tqdm": ModuleAdapter({}, {"tqdm": 1}),
    "loguru": ModuleAdapter({}, {}),
    "click": ModuleAdapter({}, {"echo": 1}),
    "rich": ModuleAdapter({}, {"Text": 1}),
    "termcolor": ModuleAdapter({}, {"colored": 2}),
    "colorama": ModuleAdapter(COLORAMA_CONSTANTS, {}),
    "tabulate": ModuleAdapter({}, {"tabulate": 1}),
    "babel": ModuleAdapter({}, {"format_decimal": 1}),
    "humanize": ModuleAdapter({}, {"intcomma": 1}),
    "inflection": ModuleAdapter({}, {"underscore": 1, "camelize": 1}),
    "inflect": ModuleAdapter({}, {"engine": 0}),
    "slugify": ModuleAdapter({}, {"slugify": 1}),
    "text_unidecode": ModuleAdapter({}, {"unidecode": 1}),
    "unidecode": ModuleAdapter({}, {"unidecode": 1}),
    "wcwidth": ModuleAdapter({}, {"wcwidth": 1, "wcswidth": 1}),
    "emoji": ModuleAdapter({}, {"demojize": 1}),
    "chardet": ModuleAdapter({}, {"detect": 1}),
    "charset_normalizer": ModuleAdapter({}, {"from_bytes": 1}),
    "idna": ModuleAdapter({}, {"encode": 1, "decode": 1}),
    "yarl": ModuleAdapter({}, {"URL": 1}),
    "multidict": ModuleAdapter({}, {"MultiDict": 1}),
    "frozendict": ModuleAdapter({}, {"frozendict": 1}),
    "immutables": ModuleAdapter({}, {"Map": 1}),
    "rpds": ModuleAdapter({}, {"HashTrieMap": 1}),
    "bidict": ModuleAdapter({}, {"bidict": 1}),
    "pyrsistent": ModuleAdapter({}, {"pvector": 1}),
    "frozenlist": ModuleAdapter({}, {"FrozenList": 1}),
    "sortedcontainers": ModuleAdapter({}, {"SortedList": 1}),
    "dateutil": ModuleAdapter({}, {"relativedelta": 1}),
    "platformdirs": ModuleAdapter({}, {"user_cache_dir": 1}),
    "packaging": ModuleAdapter({}, {"Version": 1}),
    "datetime": ModuleAdapter({}, {"date": 1}),
    "decimal": ModuleAdapter({}, {"Decimal": 1}),
    "difflib": ModuleAdapter({}, {"SequenceMatcher": 3}),
    "email": ModuleAdapter({}, {"format_datetime": 1}),
    "enum": ModuleAdapter({}, {}, ("IntEnum",)),
    "fractions": ModuleAdapter({}, {"Fraction": 2}),
    "functools": ModuleAdapter({}, {"reduce": 3}),
    "heapq": ModuleAdapter({}, {"heappush": 2, "heappop": 1}),
    "html": ModuleAdapter({}, {"escape": 1}),
    "http": ModuleAdapter({}, {"HTTPStatus": 1}),
    "chess": ModuleAdapter({}, {"Board": 0}),
    "striprtf": ModuleAdapter({}, {"rtf_to_text": 1}),
    "lxml": ModuleAdapter({}, {"fromstring": 1}),
    "xml": ModuleAdapter({}, {"fromstring": 1}),
    "defusedxml": ModuleAdapter({}, {"fromstring": 1}),
    "itertools": ModuleAdapter({}, {"repeat": 2, "islice": 2}),
    "json": ModuleAdapter({}, {"dumps": 1}),
    "msgspec": ModuleAdapter({}, {"encode": 1, "decode": 1}),
    "msgpack": ModuleAdapter({}, {"packb": 1, "unpackb": 1}),
    "ujson": ModuleAdapter({}, {"dumps": 1, "loads": 1}),
    "json5": ModuleAdapter({}, {"loads": 1}),
    "cbor2": ModuleAdapter({}, {"dumps": 1, "loads": 1}),
    "jsonschema": ModuleAdapter({}, {"Draft202012Validator": 1}),
    "jmespath": ModuleAdapter({}, {"search": 2}),
    "html5lib": ModuleAdapter({}, {"parseFragment": 1}),
    "cssselect2": ModuleAdapter({}, {"compile_selector_list": 1}),
    "markdown_it": ModuleAdapter({}, {"MarkdownIt": 1}),
    "jinja2": ModuleAdapter({}, {"Environment": 1}),
    "PIL": ModuleAdapter({}, {"new": 1}),
    "docutils": ModuleAdapter({}, {"publish_parts": 1}),
    "docx": ModuleAdapter({}, {"Document": 0}),
    "pptx": ModuleAdapter({}, {"Presentation": 0}),
    "frontmatter": ModuleAdapter({}, {"loads": 1}),
    "feedparser": ModuleAdapter({}, {"parse": 1}),
    "vobject": ModuleAdapter({}, {"readOne": 1}),
    "icalendar": ModuleAdapter({}, {"Calendar": 0}),
    "odf": ModuleAdapter({}, {"OpenDocumentText": 0, "P": 0}),
    "xlwt": ModuleAdapter({}, {"Workbook": 0}),
    "openpyxl": ModuleAdapter({}, {"Workbook": 0}),
    "xlrd": ModuleAdapter({}, {"open_workbook": 1}),
    "xlsxwriter": ModuleAdapter({}, {"Workbook": 2}),
    "fpdf": ModuleAdapter({}, {"FPDF": 1}),
    "reportlab": ModuleAdapter({}, {"Canvas": 1}),
    "pypdf": ModuleAdapter({}, {"PdfReader": 1}),
    "pdfplumber": ModuleAdapter({}, {"open": 1}),
    "pdfminer": ModuleAdapter({}, {"extract_text": 1}),
    "drawsvg": ModuleAdapter({}, {"Drawing": 2, "Rectangle": 4}),
    "cairosvg": ModuleAdapter({}, {"svg2png": 1}),
    "tifffile": ModuleAdapter({}, {"imread": 1}),
    "png": ModuleAdapter({}, {"Reader": 1}),
    "fontTools": ModuleAdapter({}, {"TTFont": 1}),
    "svgpathtools": ModuleAdapter({}, {"parse_path": 1}),
    "segno": ModuleAdapter({}, {"make_qr": 1}),
    "imageio": ModuleAdapter({}, {"imread": 1}),
    "imageio_ffmpeg": ModuleAdapter({}, {"count_frames_and_secs": 1}),
    "svgwrite": ModuleAdapter({}, {"Drawing": 0}),
    "qrcode": ModuleAdapter({"ERROR_CORRECT_L": Value(Type.INT,"1_i128")}, {"QRCode": 0}),
    "barcode": ModuleAdapter({}, {"get_barcode_class": 1}),
    "pygments": ModuleAdapter({}, {"lex": 2}),
    "mako": ModuleAdapter({}, {"Template": 1}),
    "mistune": ModuleAdapter({}, {"create_markdown": 0}),
    "bsdiff4": ModuleAdapter({}, {"diff": 2, "patch": 2}),
    "lark": ModuleAdapter({}, {"Lark": 1}),
    "parsimonious": ModuleAdapter({}, {"Grammar": 1}),
    "parsy": ModuleAdapter({}, {"string": 1}),
    "pycparser": ModuleAdapter({}, {"CParser": 0}),
    "sqlparse": ModuleAdapter({}, {"split": 1}),
    "sqlglot": ModuleAdapter({}, {"parse_one": 1}),
    "dotenv": ModuleAdapter({}, {"dotenv_values": 0}),
    "numpy": ModuleAdapter({}, {"array": 1, "int64": 1, "sum": 1}),
    "scipy": ModuleAdapter({}, {"expit": 1}),
    "pandas": ModuleAdapter({}, {"Series": 1}),
    "polars": ModuleAdapter({}, {"Series": 1, "Int64": 0}),
    "pyarrow": ModuleAdapter({}, {"array": 1, "int64": 0}),
    "duckdb": ModuleAdapter({}, {"connect": 1}),
    "numexpr": ModuleAdapter({}, {"evaluate": 1}),
    "bottleneck": ModuleAdapter({}, {"nanmean": 1}),
    "numba": ModuleAdapter({}, {}, decorators=("njit",)),
    "llvmlite": ModuleAdapter({}, {"IntType": 1}),
    "sympy": ModuleAdapter({}, {"Symbol": 1, "Add": 1, "diff": 2}),
    "mpmath": ModuleAdapter({}, {"mpf": 1, "sqrt": 1}),
    "sklearn": ModuleAdapter({}, {"StandardScaler": 0}),
    "statsmodels": ModuleAdapter({}, {"DescrStatsW": 1}),
    "skimage": ModuleAdapter({}, {"rgb2gray": 1}),
    "cv2": ModuleAdapter({}, {"cvtColor": 2, "COLOR_BGR2RGB": 0}),
    "networkx": ModuleAdapter({}, {"Graph": 0}),
    "igraph": ModuleAdapter({}, {"Graph": 0}),
    "rustworkx": ModuleAdapter({}, {"PyGraph": 0}),
    "anytree": ModuleAdapter({}, {"Node": 1}),
    "treelib": ModuleAdapter({}, {"Tree": 0}),
    "xarray": ModuleAdapter({}, {"DataArray": 1}),
    "einops": ModuleAdapter({}, {"rearrange": 2}),
    "opt_einsum": ModuleAdapter({}, {"contract": 3}),
    "pyparsing": ModuleAdapter({"nums": Value(Type.STR, '"0123456789".to_owned()')}, {"Word": 1}),
    "markdownify": ModuleAdapter({}, {"markdownify": 1}),
    "html2text": ModuleAdapter({}, {"html2text": 1}),
    "markdown": ModuleAdapter({}, {"markdown": 1}),
    "markupsafe": ModuleAdapter({}, {"escape": 1}),
    "cssselect": ModuleAdapter({}, {"GenericTranslator": 0}),
    "xmltodict": ModuleAdapter({}, {"parse": 1}),
    "bs4": ModuleAdapter({}, {"BeautifulSoup": 2}),
    "webencodings": ModuleAdapter({}, {"lookup": 1}),
    "tinycss2": ModuleAdapter({}, {"parse_declaration_list": 1}),
    "soupsieve": ModuleAdapter({}, {"select": 2}),
    "jsonpointer": ModuleAdapter({}, {"resolve_pointer": 2}),
    "referencing": ModuleAdapter({}, {"Registry": 0, "Resource": 0}),
    "fastjsonschema": ModuleAdapter({}, {"compile": 1}),
    "jsonpickle": ModuleAdapter({}, {"encode": 1}),
    "jsonpatch": ModuleAdapter({}, {"apply_patch": 2}),
    "orjson": ModuleAdapter({}, {"dumps": 1, "loads": 1}),
    "simplejson": ModuleAdapter({}, {"dumps": 1, "loads": 1}),
    "math": ModuleAdapter(
        {
            name: Value(Type.FLOAT, f"std::f64::consts::{rust_name}")
            for name, rust_name in {"pi": "PI", "e": "E", "tau": "TAU"}.items()
        },
        dict.fromkeys(("sqrt", "isqrt", "floor", "ceil", "trunc", "fabs"), 1),
    ),
    "numbers": ModuleAdapter({}, {}, classinfo=("Integral",)),
    "operator": ModuleAdapter(
        {},
        {
            **dict.fromkeys(OPERATOR_BINARY, 2),
            **dict.fromkeys(OPERATOR_COMPARE, 2),
            **dict.fromkeys(OPERATOR_UNARY, 1),
            "abs": 1, "truth": 1, "index": 1, "concat": 2, "contains": 2,
        },
    ),
    "pprint": ModuleAdapter({}, {"pformat": 1}),
    "re": ModuleAdapter({}, {"fullmatch": 2}),
    "time": ModuleAdapter({}, {"gmtime": 1}),
    "pytz_deprecation_shim": ModuleAdapter({}, {"timezone": 1}),
    "zoneinfo": ModuleAdapter({}, {"ZoneInfo": 1}),
    "uuid": ModuleAdapter({}, {"UUID": 1}),
    "ipaddress": ModuleAdapter({}, {"IPv4Address": 1}),
    "pathlib": ModuleAdapter({}, {"PurePosixPath": 0}),
    "posixpath": ModuleAdapter({}, {"join": 1, "basename": 1}),
    "ntpath": ModuleAdapter({}, {"splitdrive": 1, "basename": 1}),
    "graphlib": ModuleAdapter({}, {"TopologicalSorter": 1}),
    "colorsys": ModuleAdapter({}, {"rgb_to_hsv": 3}),
    "io": ModuleAdapter({}, {"BytesIO": 0, "StringIO": 1}),
    "os": ModuleAdapter({}, {"getcwd": 0, "getenv": 1}),
    "gzip": ModuleAdapter({}, {"decompress": 1}),
    "bz2": ModuleAdapter({}, {"decompress": 1}),
    "lzma": ModuleAdapter({}, {"decompress": 1}),
    "zipfile": ModuleAdapter({}, {"ZipFile": 1}),
    "tarfile": ModuleAdapter({}, {"open": 0}),
    "sqlite3": ModuleAdapter({}, {"connect": 1}),
    "zlib": ModuleAdapter({}, {"compress": 1, "decompress": 1}),
    "shutil": ModuleAdapter({}, {"copyfile": 2}),
    "tempfile": ModuleAdapter({}, {"TemporaryDirectory": 0}),
    "glob": ModuleAdapter({}, {"iglob": 1}),
    "sys": ModuleAdapter({"argv": Value(Type.SYS_ARGV, "")}, {}),
    "toml": ModuleAdapter({}, {"loads": 1}),
    "tomli": ModuleAdapter({}, {"loads": 1}),
    "tomli_w": ModuleAdapter({}, {"dumps": 1}),
    "tomlkit": ModuleAdapter({}, {"parse": 1, "dumps": 1}),
    "tomllib": ModuleAdapter({}, {"loads": 1}),
    "configparser": ModuleAdapter({}, {"ConfigParser": 0}),
    "shlex": ModuleAdapter({}, {"split": 1}),
    "unittest": ModuleAdapter({}, {"TestCase": 0}),
    "warnings": ModuleAdapter({}, {"simplefilter": 1, "warn": 1}),
    "traceback": ModuleAdapter({}, {"format_exception_only": 1}),
    "dis": ModuleAdapter({"opname": Value(Type.STR, "")}, {}),
    "keyword": ModuleAdapter({}, {"iskeyword": 1, "issoftkeyword": 1}),
    "fnmatch": ModuleAdapter({}, {"fnmatchcase": 2}),
    "struct": ModuleAdapter({}, {"pack": 2, "unpack": 2}),
    "statistics": ModuleAdapter({}, {"median": 1}),
    "string": ModuleAdapter(
        {name: Value(Type.STR, f"String::from({rust_string(text)})")
         for name, text in STRING_CONSTANTS.items()},
        {},
    ),
    "stringprep": ModuleAdapter({}, {"in_table_a1": 1}),
    "textwrap": ModuleAdapter({}, {"dedent": 1}),
    "weakref": ModuleAdapter({}, {"ref": 1}),
    "asyncio": ModuleAdapter({}, {"run": 1, "sleep": 1}),
    "matplotlib": ModuleAdapter({}, {"plot": 2, "savefig": 1}),
    "random": ModuleAdapter({}, {"Random": 1}),
    "locale": ModuleAdapter({}, {"localeconv": 0}),
    "gettext": ModuleAdapter({}, {"NullTranslations": 0}),
    "platform": ModuleAdapter({}, {"system": 0}),
    "socket": ModuleAdapter({}, {"inet_aton": 1, "inet_ntoa": 1}),
    "concurrent": ModuleAdapter({}, {"Future": 0}),
    "threading": ModuleAdapter({}, {"Event": 0}),
    "queue": ModuleAdapter({}, {"SimpleQueue": 0}),
    "types": ModuleAdapter({}, {"SimpleNamespace": 0}),  # zero positional arguments
    "typing": ModuleAdapter({}, {"cast": 2}),
    "unicodedata": ModuleAdapter({}, {"normalize": 2}),
    "urllib": ModuleAdapter({}, {"quote": 1}),
}


# Only these bytes -> bytes operations share the chain lowering below.
BYTE_CODEC_CALLS = frozenset({("base64", "b64encode"), ("base64", "b64decode"),
                              ("binascii", "hexlify"), ("binascii", "unhexlify"), ("gzip", "decompress"), ("zlib", "compress"),
                              ("zlib", "decompress"), ("bz2", "decompress"), ("lzma", "decompress")})


def capabilities() -> dict:
    return {
        "schema_version": 1,
        "py2rust_version": VERSION,
        "modules": {
            name: {
                "status": "partial",
                "constants": sorted(adapter.constants),
                "functions": sorted(adapter.functions),
                **({"required_use": "empty array(literal 'B'); append(positional int), tobytes(), len and truth; no other typecodes or initializers"}
                   if name == "array" else {}),
                **({"decorators": list(adapter.decorators),
                    "required_use": "bare @dataclass; required int fields, positional int construction, read-only records"}
                   if name == "dataclasses" else {}),
                **({"decorators": ["define"],
                    "required_use": "single top-level @define or @define(); 1..64 required public ASCII int fields, optional zero-argument field() marker, positional i128 construction, read-only record fields/display/str/truth/equality; no defaults, options, mutation, hooks, ordering, reflection or legacy attr module"}
                   if name == "attrs" else {}),
                **({"required_use": 'user_cache_dir(one str positional or appname=); Linux only; 1..255 UTF-8 bytes single component, no slash/backslash/dot components/ASCII controls; explicit absolute Unicode HOME and optional empty/absolute XDG_CACHE_HOME, each <=4096 UTF-8 bytes without ASCII controls; lexical read-only paths, no directory creation or passwd fallback, no other API'}
                   if name == "platformdirs" else {}),
                **({"required_use": "Version(one str positional or version=), ASCII PEP440 within 1024 bytes and u64 numeric components; immutable normalization/display/str/plain interpolation/truth, six comparisons between Versions, epoch/major/minor/micro, public/base_version and is_prerelease/is_postrelease/is_devrelease; no other API"}
                   if name == "packaging" else {}),
                **({"required_use": "get_origin/get_args of literal unshadowed list[int] positional or tp=; native list/int type descriptors and immutable singleton tuple; print/str/plain interpolation/truth, eq-ne, descriptor identity, tuple len and int index; no other generic or reflective typing APIs, validation, mutation or general tuple"}
                   if name == "typing_extensions" else {}),
                **({"required_use": "Gt(gt) or MinLen(min_length), one signed i128 int excluding bool as positional or exact keyword; immutable metadata records, field access/display/str/truth/eq-ne; accepts negative MinLen as nonvalidating reference does; no coercion, mutation, ordering, identity, other APIs or Annotated/validation integration"}
                   if name == "annotated_types" else {}),
                **({"required_use": "unstructure(one positional supported attrs.define record with 1..64 required int/i128 fields); fresh ordered read-only dict subset, print/str/plain interpolation, len/truth, literal known str-key projections, equality/inequality independent of order/class; no dataclass, kwargs, dynamic keys, mutation, converters, hooks, iteration, other APIs or general dicts"}
                   if name == "cattrs" else {}),
                **({"class_bases": list(adapter.class_bases),
                    "required_use": ("top-level BaseModel subclass with 1..64 required int/str fields; exact named arguments, read-only model and model_dump() mapping of these fields; no coercion, defaults, options, validators, mutation, other APIs or general dicts"
                                     if name == "pydantic" else "top-level IntEnum with signed integer literal members; Class.MEMBER.name or .value")}
                   if adapter.class_bases else {}),
                **({"classinfo": list(adapter.classinfo),
                    "required_use": "isinstance(int/bool/float/str value, imported Integral); no ABC registration"}
                   if adapter.classinfo else {}),
                **({"required_result_attribute": {"Fraction": list(FRACTION_FIELDS)}}
                   if name == "fractions" else {}),
                **({"required_result_method": {"Counter": "most_common(n)"},
                    "required_use": "Counter(inline int list/tuple).most_common(positional int n)"}
                   if name == "collections" else {}),
                **({"required_use": "b64encode(positional bytes); b64decode(positional bytes, validate=True); standard alphabet only"}
                   if name == "base64" else {}),
                **({"required_use": "pack(literal format, int) or unpack(literal format, bytes); <I, >I, <h only; unpack returns a singleton int tuple"}
                   if name == "struct" else {}),
                **({"required_use": "decode(positional bytes, literal 'utf-8', literal 'strict'); no other encodings or error handlers"}
                   if name == "codecs" else {}),
                **({"required_use": "escape(one positional str, optional literal bool quote default True; second positional or keyword); no unescape"}
                   if name == "html" else {}),
                **({"required_use": 'immediate parseFragment(one positional literal HTML str, optional literal bool namespaceHTMLElements=True)[literal nonbool int index -4096..4096].tag/.text or unshadowed len(parseFragment(...)); <=65536 UTF-8 bytes and <=4096 direct flat explicitly paired div/span/p/b/i/em/strong/u elements (ASCII case-insensitive, optional SP/TAB/LF/CR before >), raw XML-compatible scalar text, CRLF/CR normalized LF, direct-child order, default XHTML namespace or bare lowercase tag, absent text None, outside text ignored; no attributes, references, special markup, self-closing, nesting, malformed HTML recovery, bytes/dynamic input, custom container/treebuilder/options, stored fragment/element, I/O or APIs'} if name == "html5lib" else {}),
                **({"required_use": 'immediate compile_selector_list(one positional literal ASCII selector list of 1..4096 bytes)[literal nonbool int -64..64].specificity or unshadowed len(...); 1..64 comma-separated simple compounds, optional type identifier or *, then up to 64 #id/.class suffixes (if no type or * require >=1 suffix); identifiers [A-Za-z_][A-Za-z0-9_-]{0,127}, CSS whitespace only outside compounds, exact id/class/type count tuple incl repeated suffixes; read-only tuple print/str/len/truth/literal signed i128 integer index, no matching, escapes, comments, namespaces, other selectors, dynamic data/options, stored compiled selectors, tuple comparison/unpacking/mutation or other APIs'} if name == "cssselect2" else {}),
                **({"required_use": 'immediate create_markdown()(one positional literal Unicode str), zero-arg factory, <=4096 UTF-8 bytes/64 lines after CRLF/CR->LF; plain paragraph lines ASCII alnum or non-whitespace XML-compatible Unicode >=U+00A0 initial, no leading ASCII space or >=2 trailing spaces, one trailing space stripped; blank lines <=3 SP; fixed HTML paragraph tags and LF, escape & < > double quote, apostrophe unchanged; no block/inline markup, raw HTML/entities, links/URLs, extensions/options, dynamic input, stored parser or other API'} if name == "mistune" else {}),
                **({"required_use": "immediate MarkdownIt('commonmark').render(one positional literal Unicode str); 1..65536 UTF-8 bytes/512 lines, CRLF/CR normalized LF, one or more flat ATX headings 1..6 # or unordered -/+/* or canonical ordered 0..999999999 . or ) list items; exactly one space then plain body <=4096 bytes, ASCII initial alnum or non-whitespace XML-compatible Unicode >=U+00A0, restricted punctuation and literal spaced ampersand, no trailing space; blank lines empty/ASCII spaces, same list style across blanks loose, distinct list styles require blank separator or heading, first ordered number determines start, no nested numeric-list body; fixed escaped HTML LF output, no inline markup, entities, raw HTML, URLs, links, nesting, options/hooks/plugins, dynamic input, stored parser or other API"} if name == "markdown_it" else {}),
                **({"required_use": 'immediate mako.template.Template(one positional literal Unicode str).render(name=one typed ordinary str); source/name <=65536 UTF-8 bytes each, <=256 exact ${name} placeholders, literal text excludes angle brackets, hash, percent, backslash, dollar/braces outside placeholder and C0/C1/DEL except TAB/CR/LF; preserve source EOL/BOM and raw name verbatim, result <=1048576 UTF-8 bytes, evaluate name once even without placeholders; no autoescaping, template controls/evaluation/imports/filters/loader/resources, dynamic template, stored template, other kwargs/API'} if name == "mako" else {}),
                **({"required_use": 'immediate Environment(autoescape=True).from_string(one literal Unicode str).render(name=one typed ordinary str); source/name <=65536 UTF-8 bytes each, up to 256 exact {{ name }} placeholders, plain literal text excluding raw angle brackets, braces outside placeholders and C0/C1/DEL except TAB/CR/LF, normalize source CRLF/CR to LF and remove one final LF, exact MarkupSafe escaping of name (& < > apostrophe double quote), result <=1048576 UTF-8 bytes. No other kwargs, parser/template storage, Markup values, dynamic template, attributes/calls/filters/blocks/comments/loaders/reflection/arbitrary execution or other API'} if name == "jinja2" else {}),
                **({"required_use": "immediate PIL.Image.new('RGB', (width,height), (r,g,b)).getpixel((x,y)); all positional literal ordinary ints, width/height 1..256, RGB 0..255, 0<=x<width, 0<=y<height. Native uniform RGB representation, pixel tuple print/str/len/bool/signed literal indexing; no stored images, dynamic arguments, options, other modes, mutation, comparison, decoding/encoding/save or I/O"} if name == "PIL" else {}),
                **({"required_use": "immediate core.publish_parts(literal str source as one positional or source keyword, writer_name='html5', settings_overrides=exact literal six-key mapping: file_insertion_enabled=False, raw_enabled=False, stylesheet_path='', embed_stylesheet=False, halt_level=2, _disable_config=True)[literal 'title' or 'html_title']; source <=4096 UTF-8 bytes, normalize CRLF/CR to LF, exactly title and underline lines with optional final LF, title1..512 ASCII alnum/Russian letters at ends, same plus restricted ASCII space/punctuation inside (no www.), uniform = or - underline at least scalar count <=512. Escaped title or fixed h1 HTML plus LF. No directives, raw/file insertion/includes/network/links/inline markup, arbitrary settings/eval, dynamic source, stored parts, document rendering or other API"} if name == "docutils" else {}),
                **({"required_use": "whole top-level 1..16 complete six-statement sequences only: d=Document(); p=d.add_paragraph(literal str); print(p.text); b=io.BytesIO(); d.save(b); print(base64.b64encode(b.getvalue()).decode('ascii')). Ordinary distinct public ASCII nonbuiltin nonimport names; rebind across complete groups. Text0..256 XML-compatible scalars U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF, no ASCII controls/DEL/C1 or surrogate/FFFE/FFFF. Empty paragraph zero runs, nonempty one run, exact Unicode text/space preservation/XML escaping. Genuine canonical DOCX stored ZIP32 3 OPC parts and fixed default section, exact CRC/offsets; print paragraph text and Base64 semantic document/paragraph/run parity not byte/style/metadata identity. No arbitrary DOCX loading/state/markup/other formatting/macros/hyperlinks/resources/files/network"} if name == "docx" else {}),
                **({"required_use": "whole top-level 1..16 complete six-statement sequences only: w=Workbook(); sh=w.add_sheet('Sheet1'); sh.write(0,0,ordinary signed int literal); b=io.BytesIO(); w.save(b); print(base64.b64encode(b.getvalue()).decode('ascii')). Ordinary distinct public ASCII nonbuiltin nonimport names; rebind across complete groups. Exact literal 0 row/column, Sheet1, one unary sign permitted on value magnitude<=999999999999999, no bool/floats. Genuine canonical CFB v3 5632 bytes, one directory sector, 4096-byte BIFF8 Workbook regular stream and one FAT sector; exact global/sheet BOF/BOUNDSHEET/DIMENSIONS/ROW/NUMBER/EOF plus fixed metadata records and offsets, Base64 semantics Sheet1/A1 numeric type/value not byte/metadata identity. No arbitrary XLS input/parser, state, formulas, other cells/sheets/options/macros/external resources/files/network"} if name == "xlwt" else {}),
                **({"required_use": "whole top-level 1..16 complete five-statement sequences only: w=Workbook(); w.active['A1']= literal str or signed int; b=io.BytesIO(); w.save(b); print(base64.b64encode(b.getvalue()).decode('ascii')). Ordinary distinct public ASCII nonbuiltin nonimport names; rebind across complete groups. Text1..256 scalars U+0020..007E/U+00A0..00FF/U+0400..04FF, no initial '=' or exact seven spreadsheet error tokens. Ordinary signed integer literal including one unary sign, magnitude<=999999999999999, no bool. Canonical real one-sheet one-cell XLSX stored ZIP32 and OOXML, exact CRC/offsets and XML escaping, Base64 semantics Sheet/A1 type/value not byte/metadata identity. No arbitrary load_workbook, state, formulas, other cells/sheets/options/markup/macros/resources/files/network"} if name == "openpyxl" else {}),
                **({"required_use": "whole top-level 1..16 complete five-statement sequences only: p=FPDF(unit='pt',format='Letter'); p.add_page(); p.set_font('Helvetica',size=12); p.cell(w=0,h=12,text=literal str); print(base64.b64encode(p.output()).decode('ascii')). Public ASCII nonbuiltin nonimport names; rebind across complete groups; exact literal kwargs, text1..256 scalars U+0020..007E or U+00A0..00FF including literal parentheses/backslash. Native one-page PDF1.4 Helvetica12 WinAnsi canonical xref/stream, MediaBox612x792 text at31.18,754.05; Base64 emitted semantic page/text/font/coords, not byte/metadata identity. No arbitrary FPDF state, stored results, byte introspection, other geometry/fonts/options/markup/actions/formats/resources/files/network"} if name == "fpdf" else {}),
                **({"required_use": "whole top-level 1..16 complete six-statement sequences only: buf=io.BytesIO(); c=Canvas(buf,pagesize=(612,792),invariant=1,pageCompression=0); c.setFont('Helvetica',12); c.drawString(72,720,literal str); c.save(); print(base64.b64encode(buf.getvalue()).decode('ascii')). Ordinary distinct names within group, rebind allowed across complete groups; exact literal ordinary ints/options, text1..256 ASCII32..126 excluding parentheses/backslash. Native one-page PDF1.4 Helvetica12 WinAnsi canonical xref/stream, MediaBox612x792 text at72,720; Base64 emitted semantic page/text/font/coords, not byte/metadata identity. No arbitrary buffers/Canvas state observation, stored results, byte introspection, other geometry/fonts/options/markup/actions/formats/resources/files/network"} if name == "reportlab" else {}),
                **({"required_use": 'immediate PdfReader(inline io.BytesIO(one positional literal PDF bytes)).pages[0/-1 signed literal].extract_text() or unshadowed len(... .pages); max1024 wire bytes, exact synthetic PDF1.4 LF five objects Catalog/Pages/Page/Type1 Helvetica WinAnsiEncoding/single uncompressed text stream, fixed MediaBox and F1/font/BT Td Tj ET; text1..256 ASCII32..126 excluding parentheses/backslash, preserve spaces no LF. Exact object order/length/xref offsets/free entry/trailer/startxref/EOF validated before translation and native revalidated. No dynamic source, stored reader/pages/page, encryption/actions/links/JavaScript/attachments/metadata/general PDF/fonts/filters/options/resources/files/network'} if name == "pypdf" else {}),
                **({"required_use": "Drawing(literal width,height), named Drawing bindings/aliases, append(inline Rectangle(literal x,y,width,height,fill=literal '#RRGGBB')), as_svg() after exactly one append; dimensions1..256, x/y0..255, all nonbool integer constants, rect inside drawing, six ASCII hex digits preserve case. Native shared state, append returns None, repeated as_svg snapshots exact SVG text. Static syntax/ranges and native containment/empty/repeated append checks; no stored Rectangle, other geometry/options/markup/resources/files/network/mutation apart from one append or drawing introspection/comparison/truth/formatting"} if name == "drawsvg" else {}),
                **({"required_use": 'direct unshadowed print(base64.b64encode(cairosvg.svg2png(bytestring=literal bytes)).decode(\'ascii\')) exactly one positional print arg/default LF, no kwargs except bytestring constructor. Canonical ASCII <svg xmlns="http://www.w3.org/2000/svg" width="W" height="H"><rect x="X" y="Y" width="RW" height="RH" fill="#RRGGBB"/></svg> exact order/quotes/spaces, decimal 1..256 dimensions canonical, X/Y0..255, rect inside, 6 hex digits either case; max256 bytes. Native PNG RGB8 if fully opaque, RGBA8 otherwise transparent black background, exact decoded pixel semantics, not byte/base64 identity; deterministic stored DEFLATE, no other XML/CSS/links/entities/options/dynamic source/resources/files/stored result/byte introspection'} if name == "cairosvg" else {}),
                **({"required_use": 'immediate tifffile.imread(inline io.BytesIO(one positional literal TIFF bytes)) .shape[signed literal axis -2..1], str(... .dtype), int(...[known signed literal row,column]); no stored ndarray/dtype/scalar/BytesIO source. Classic II/MM, magic42, IFD offset8 exactly ten sorted count1 tags 256/257/273/278/279 LONG, 258/259/262/277/284 SHORT with zero padding; width/height1..256, bits8/compression1/photometric1/samples1/planar1, rows=height, strip offset134, count=width*height, next IFD0, exact wire length134+pixels. Native revalidates entire wire and projects row-major grayscale8. No paths/files/network/multi-page/compression/metadata/dynamic input/other options/plugins/mutation or general TIFF decoder'} if name == "tifffile" else {}),
                **({"required_use": "immediate Reader(bytes=literal PNG bytes).read()[0/1 or -4/-3] dimensions; [3/-1][literal greyscale/alpha/planes/bitdepth/interlace] or [3/-1]['size'][0/1/-2/-1]; unshadowed list(list(...read()[2/-2])[signed literal row index -256..255]) returns fresh list[int]. Entire PNG checked for every projection: grayscale8 color0 noninterlaced, dimensions1..256, wire <=1048576 bytes, <=1024 chunks, signature/IHDR/one or more consecutive IDAT/IEND only, no ancillary/trailing, strict CRC/zlib Adler32/default 32KiB window, filters0..4 and exact decoded row lengths, shared inflate <=4MiB. No filesystem/network/dynamic source, other options/format, stored reader/tuple/generator/meta/bytearray, arbitrary runtime or general malformed/diagnostic parity"} if name == "png" else {}),
                **({"required_use": 'immediate TTFont(io.BytesIO(literal bytes),checkChecksums=2).getBestCmap()[literal Unicode scalar nonbool int] or unshadowed len(...); wire<=16384, canonical TrueType SFNT1.0 six sorted tables cmap/glyf/head/loca/maxp/post, contiguous aligned zero pad/checksums incl head adjustment and global sum, fixed synthetic head/no outlines, maxp v1 numGlyphs1..64 all other fields zero, short all-zero loca and empty glyf, post format2 .notdef and sequential unique custom ASCII identifiers1..32, cmap single Windows platform3 encoding10 format12 lang0 sorted singleton scalar groups0..64 valid nonzero glyph IDs, missing key KeyError decimal. No arbitrary fonts, outlines/instructions/shaping, dynamic bytes, files/network, options, stored font/cmap or other APIs'} if name == "fontTools" else {}),
                **({"required_use": 'immediate parse_path(one positional literal ASCII str).length() without options; 1..128 source bytes, exactly one explicit absolute M x y L x y segment, tokens separated by SP/TAB/LF/CR (optional same outer whitespace), coordinates canonical 1..4 decimal digits optional +/- including signed zero, no leading zero except 0, magnitude<=1024, exact f64 Euclidean length including 0.0 on tested Linux CPython/Rust hypot. No decimal/exponent, comma, adjacent commands, implicit/multiple/relative segments, curves/arcs/closepath, dynamic data, stored path, SVG document/rendering, files/network or other API'} if name == "svgpathtools" else {}),
                **({"required_use": "immediate make_qr(one positional literal ASCII str or bytes 1..17 octets 0..127, version=1,error='L',mode='byte',mask=0,boost_error=False,encoding='iso-8859-1' exact six literal kwargs in any order).matrix[row][col] ordinary int 0/1, unshadowed list(matrix[row]) fresh list[int], unshadowed len(matrix) or len(matrix[row]) int21; signed literal row/col -21..20 nonbool. Genuine common QR version1 L mask0 byte encoder, 21x21 no quiet border. No empty/nonASCII/dynamic input, MicroQR, automatic mode/mask/version/ECC boost, other options, ECI, stored QR/matrix/bytearray, image output/files/network or other API"} if name == "segno" else {}),
                **({"required_use": 'immediate pdfminer.high_level.extract_text(inline io.BytesIO(one positional literal canonical PDF bytes)), one positional argument/no kwargs; identical bounded pypdf synthetic PDF1.4 LF one-page five-object grammar max1024 wire bytes, fixed Catalog/Pages/Page/Type1 Helvetica WinAnsiEncoding/uncompressed BT Td Tj ET single text run, text1..256 ASCII32..126 excluding parentheses/backslash, full canonical object order/length/xref/trailer/startxref/EOF checked before translation and native revalidated. Preserve exact text including leading/trailing/repeated spaces; append LF+form feed if all ASCII spaces, otherwise LF LF form feed per PDFMiner reference. No arbitrary PDFs, dynamic source, stored stream/parser, other layouts/options, encryption/actions/links/JavaScript/attachments/metadata/fonts/filters/resources/files/network or other API'} if name == "pdfminer" else {}),
                **({"required_use": "immediate pdfplumber.open(inline io.BytesIO(one literal canonical PDF bytes)).pages[0/-1 signed literal].chars, only unshadowed len(chars) or immediate known signed literal glyph index and literal field 'text', 'y0', 'y1', 'top', 'bottom', 'doctop', 'height', 'size'; exact fixed vertical coordinates from Helvetica descent -207/1000, baseline720, font12 and page height792; exactly same bounded canonical pypdf grammar, one page fixed Helvetica WinAnsiEncoding Tj text1..256 ASCII32..126 except parentheses/backslash, max1024 wire bytes, full static and native validation; no horizontal coordinates/other glyph fields, stored objects/dicts, tables/layout inference, dynamic source, arbitrary PDF/files/network/actions/JavaScript/encryption/attachments/resources/options or other API"} if name == "pdfplumber" else {}),
                **({"required_use": 'immediate xlrd.open_workbook(file_contents=literal bytes).sheet_by_index(0).cell_value(0,0), exact ordinary nonbool int literals0, no extra kwargs. Canonical raw BIFF2 30..285 bytes fixed BOF version2 worksheet0x10 and CODEPAGE1252; one A1 LABEL record (id4 length8+N, row/col0, three zero attrs, u8 N0..255, bytes20..7E/A0..FF) -> str incl empty, or INTEGER record(id2 length9 same zero attrs LE unsigned16) -> exact float; final empty EOF, no other records/trailing. Whole wire/type static and native validation; no CFB/OLE/XLSX/unknown records/formulas/macros/external resources/dynamic source/stored book/sheet/options/files/network or general XLS parser'} if name == "xlrd" else {}),
                **({"required_use": "whole top-level 1..16 complete six-statement sequences only: b=io.BytesIO(); w=Workbook(b,{'in_memory':True}); s=w.add_worksheet(); s.write_string(0,0,literal str); w.close(); print(base64.b64encode(b.getvalue()).decode('ascii')). Ordinary distinct public ASCII nonbuiltin nonimport names; rebind across complete groups. Text1..256 scalars U+0020..007E/U+00A0..00FF/U+0400..04FF; reject ASCII case-insensitive _xHHHH_ (4 hex digits) and x005f_ anywhere, preserving exact reader text; initial '=' and error/URL-like text explicitly string type. Row/col ordinary integer literal zero, exact single-key literal in_memory True dict, no options/kwargs. Canonical real one-sheet one-cell XLSX stored ZIP32 and OOXML shared string, exact CRC/offsets and XML escaping, Base64 semantics Sheet1/A1 type/value/default style/no hyperlink not byte/metadata identity. No arbitrary state/load, formulas/other cells/sheets/formats/macros/resources/files/network"} if name == "xlsxwriter" else {}),
                **({"required_use": "whole top-level 1..16 complete eight-statement sequences only: p=Presentation(); s=p.slides.add_slide(p.slide_layouts[6]); t=s.shapes.add_textbox(x,y,w,h); t.text=literal str; print(len(p.slides),len(s.shapes),t.left,t.top,t.width,t.height,t.text); b=io.BytesIO(); p.save(b); print(base64.b64encode(b.getvalue()).decode('ascii')). Ordinary distinct public ASCII nonbuiltin nonimport names; rebind complete groups. x/y ordinary nonnegative integer literals, w/h positive integer literals, x+w<=9144000/y+h<=6858000 EMU, no unary/boolean/dynamic. Text0..256 XML-compatible scalars U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF, exclude ASCII case-insensitive _xHHHH_ escape-like sequences, controls/surrogates/FFFE/FFFF. One blank slide default size 9144000x6858000, one TextBox 1 nonplaceholder shape type17, empty text zero runs else one run; exact text/space/geometry/slide count projection plus Base64 canonical real stored ZIP32 OPC/PresentationML including minimal master/layout/theme and internal relationships. Semantics not byte/style/template/metadata identity. No arbitrary PPTX load/state/other layouts/shapes/options/formatting/links/media/macros/resources/files/network"} if name == "pptx" else {}),
                **({"required_use": "whole top-level 1..16 complete five-statement sequences only: d=OpenDocumentText(); d.text.addElement(P(text=literal str)); b=io.BytesIO(); d.save(b); print(base64.b64encode(b.getvalue()).decode('ascii')). Explicit from odf.opendocument import OpenDocumentText and from odf.text import P with optional aliases; ordinary distinct public ASCII nonbuiltin nonimport names, rebind complete groups. Text0..256 XML-compatible scalars HT/LF/CR/U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF, controls/DEL/C1 and all plane-terminal noncharacters (low16 FFFE/FFFF) excluded. Genuine bounded ODF1.2 one-paragraph ODT stored ZIP32, mimetype first, content/styles/meta/manifest, exact CRC/offsets and XML escaping. Semantic reopened text including spaces and XML line normalization CRLF/CR to LF, not byte/style/metadata identity. No arbitrary ODT load/state/markup/other formatting/macros/links/resources/files/network"} if name == "odf" else {}),
                **({"required_use": "main-scope Board() zero arguments, named same-type variables/shared aliases/rebind, and immediate Board().fen() or named board.fen() zero args -> ordinary str. Only standalone named board.push_uci(one positional literal exact [a-h][1-8][a-h][1-8]); one legal initial White pawn/knight move per Board (20 legal moves, runtime fail on illegal or second move). Algorithmic standard start board and FEN, w/b, KQkq, legal default en passant '-', halfmove pawn0/knight1, fullmove1. No returned Move, arbitrary FEN/options, further moves, other board state/projections/mutation, equality/identity/display/truth/len, engine/network or generalized chess rules"} if name == "chess" else {}),
                **({"required_use": 'rtf_to_text(one positional literal printable ASCII str 1..4096 bytes), exact header {\\rtf1\\ansi then one ASCII delimiter space, balanced outer final brace, ordinary nested groups depth<=16 including outer. Plain printable ASCII; escaped backslash/braces; exact lowercase controls par/line->LF, tab->TAB, b/b0/b1/i/i0/i1/ul/ulnone/plain consume no text, maximal letters and digits, one optional delimiter space, signed numeric parameters excluded. Empty body allowed. Raw case-insensitive \\pict/\\bin/\\fonttbl/\\field substrings excluded even if escaped (reference preprocessing). Strict runtime rejection of malformed/header/unknown/control symbols, trailing data and overdepth; no codepages, destinations, object/embed, fields, links, binary, arbitrary RTF, dynamic source, kwargs/files/network'} if name == "striprtf" else {}),
                **({"required_use": 'immediate frontmatter.loads(one positional literal str), exact --- LF opener, 0..32 unique flat key: scalar LF lines and exact --- LF closer, body<=4096 UTF8 bytes/document<=8192 UTF8 bytes. Keys ASCII [a-z][a-z0-9_]{0,31} excluding true,false,null,yes,no,on,off. Scalars explicit double-quoted 0..256 XML-compatible Unicode scalars U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF excluding doublequote/backslash/U+2028/U+2029, canonical 0 or signed nonzero decimal up to18 digits (no plus/-0/leading zero), exact lowercase true/false/null. Body ordinary same XML-compatible Unicode or LF/tab (quote/backslash/U+2028/U+2029 admitted), Python str.strip whitespace normalization. Immediate .content, unshadowed len(.metadata) or literal known key via .metadata[key] or post[key], types str/int/bool/None, full static/native validation. No stored post/mapping, general YAML/tags/anchors/aliases/merge/nested types/comments/directives/dynamic/options/resources/files/network/execution'} if name == "frontmatter" else {}),
                **({"required_use": 'immediate readOne(one positional literal Unicode str).name, .fn.name or .fn.value -> ordinary str; canonical exact uppercase BEGIN:VCARD, VERSION:3.0, N:;;;; (fixed empty), FN:<TEXT>, END:VCARD; mandatory final uniform LF or CRLF, document<=2048 UTF8 bytes. FN only 0..16 folded continuation lines SP/HT marker plus nonempty remainder, remove exactly one marker then decode one-pass escapes backslash-backslash, backslash-n/N, backslash-comma, backslash-semicolon. Decoded text0..256 Unicode scalars, raw HT/U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF excluding raw comma/semicolon/colon/slash/@, no other/dangling escapes or malformed EOL. Unfolded ASCII-case-insensitive quoted-printable substring excluded (reference preprocessing). Exact static/native parser, no other fields/params/URI/contact stores/encoded resources/dynamic input/kwargs/files/network or stored component/property objects'} if name == "vobject" else {}),
                **({"required_use": "immediate unshadowed str(Calendar.from_ical(one literal Unicode str or strict UTF8 bytes).walk('VEVENT')[0]['SUMMARY']); ordinary literal index 0, no kwargs. Canonical exact uppercase BEGIN:VCALENDAR, VERSION:2.0, PRODID:1..128 ASCII [A-Za-z0-9 ._/-] no leading/trailing space, BEGIN:VEVENT, SUMMARY:<TEXT>, END:VEVENT, END:VCALENDAR; mandatory final uniform LF or CRLF, document<=2048 UTF8 bytes. SUMMARY only 0..16 folded continuation lines SP/HT marker plus nonempty remainder; remove exactly one marker then decode TEXT escapes backslash-backslash, backslash-n/N, backslash-comma, backslash-semicolon in one pass. Decoded text0..256 Unicode scalars, raw HT/U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF excluding raw comma/semicolon, no other/dangling escapes, C0/C1/DEL or malformed EOL. Exact static/native parser, no other fields/components/params/dates/timezones/alarms/URI/attachments/dynamic input/file/resources/network or stored calendar/property objects"} if name == "icalendar" else {}),
                **({"required_use": 'html2text(one positional literal Unicode str), exact lowercase <p>label</p> or <p><a href="#id">label</a></p> with ASCII [a-z][a-z0-9_-]{0,31} local id, default skips link and emits label. No attrs besides exact local href, no other nesting/exterior. Input<=4096 UTF8 bytes, label0..64 scalars default78 width (no wrapping), or0..256 scalars with exact keyword bodywidth=0. Raw ASCII32..126 excluding angle brackets, ampersand, slash/backslash, colon/@, square brackets/backtick/pipe; U+00A0..00FF and U+0400..04FF only. No entities/TAB/LF. Collapse ASCII SP/NBSP runs, leading trim, escape initial + before SP, - before SP or -, ASCII digits plus dot before SP. Default trailing trim except unescaped leading - or * not ** (skipwrap), append LF LF; bodywidth=0 preserve one trailing SP when nonempty, append LF. Empty/all spaces only suffix. Exact static/native parser, no arbitrary HTML/URI/external links/resources/dynamic input/other kwargs/files/network'} if name == "html2text" else {}),
                **({"required_use": 'immediate feedparser.parse(one positional literal strict UTF8 RSS bytes).feed.title, unshadowed len(... .entries), or ... .entries[0].title with ordinary literal index 0 and nonempty entries. Canonical exact <rss version="2.0"><channel><title>T</title> followed by 0..16 <item><title>T</title></item> then </channel></rss>, no other whitespace/elements/attributes/prolog; document<=16384 bytes. Titles decoded0..256 Unicode scalars, HT/LF/CR/U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF excluding raw <>&; five exact predefined entities &amp; &lt; &gt; &apos; &quot; one-pass only. XML CRLF/CR normalize LF, then Python str.strip whitespace; preserve interior/Unicode. Full strict static/native parser, not general XML/RSS validity. No DTD/arbitrary entities/numeric refs/PI/comments/CDATA/namespaces/XInclude/links/other fields/dynamic input/URL/file/network/resources or stored feed/entry objects'} if name == "feedparser" else {}),
                **({"required_use": "immediate Word(nums).parse_string(one positional literal ASCII str, optional exact keyword parse_all=True/False; default False), Word direct imported constructor with exactly direct imported nums constant, no other options. Source1..1024 bytes ASCII printable32..126 and SP/TAB/LF/CR only. Skip leading default whitespace SP/TAB/LF/CR; first contiguous 1..64 ASCII digits, exact lexeme and leading zeros retained; parse_all=False ignores admitted suffix, True requires all remaining bytes default whitespace. Immediate known signed integer literal index0/-1 or unshadowed len(ParseResults); exact one token. Standalone nums constant '0123456789' exposed; constructor still requires direct binding. Full static/native validation, no stored parser/results, arbitrary grammar/callbacks/parse actions/other combinators/options/dynamic/files/network/execution"} if name == "pyparsing" else {}),
                **({"required_use": 'immediate Grammar(one positional literal str).parse(one positional literal str).text/.start/.end; exact single PEG rule start = "A" / "B" with fixed ASCII spaces and quotes, no newline/other syntax; A,B each 1..64 Unicode scalars, input1..256 scalars, ordinary U+0020..007E/U+00A0..D7FF/U+E000..FFFD/U+10000..10FFFF excluding doublequote/backslash. Native PEG first successful literal prefix (A before B), parse requires full input consumed; reject no match or incomplete first-prefix even if second would fully match. Exact text, start0, end Unicode scalar count. Static/native validation, no stored grammar/node, kwargs, arbitrary rules/regex/quantifiers/callbacks/dynamic input/files/network/execution'} if name == "parsimonious" else {}),
                **({"required_use": 'immediate string(one positional literal Unicode-scalar str).parse(one positional literal Unicode-scalar str), both 0..256 UTF-8 bytes, exact whole match with no normalization, empty allowed. Static and native bounds/match checks; ordinary str result. No stored parser, parse_partial, dynamic input, kwargs, callbacks, combinators, files/network/execution'} if name == "parsy" else {}),
                **({"required_use": 'immediate zero-argument CParser().parse(one positional literal ASCII str).ext[0].name, exact single uninitialized int declaration plus semicolon; input1..256 ASCII bytes, WS ASCII SP/TAB/LF only, require WS after int, optional WS elsewhere, name lowercase ASCII [a-z][a-z0-9_]{0,63} minus explicit conservative C keyword list; no comments/preprocessing, pointers/arrays/functions/initializers/other AST projections/options/dynamic/stored parser or AST/files/network/compilation/execution of C'} if name == "pycparser" else {}),
                **({"required_use": 'sqlparse.split(one positional literal ASCII str), input 1..4096 bytes; 1..16 case-insensitive SELECT statements, SP/TAB/LF/CR whitespace only outside quotes; SELECT requires WS followed by exactly one unsigned 1..16 digit literal or single-quoted payload of 0..128 logical units (printable ASCII except single quote/backslash, doubled single quote counts one); optional whitespace before semicolon; semicolon required between statements, final optional; preserves exact statement spelling and interior spaces/semicolon, trims surrounding whitespace. Native read-only list[str] print/len/integer indexing/iteration/equality of same type. No comments outside quotes, other SQL syntax, dynamic input, kwargs/options, mutation, I/O/database/network/SQL execution'} if name == "sqlparse" else {}),
                **({"required_use": 'immediate sqlglot.parse_one(one positional literal ASCII str).sql() with default dialect and no options, input 1..512 bytes. Exactly SELECT column FROM table with case-insensitive keywords, WS SP/TAB/LF/CR only, require WS between tokens, optional one trailing semicolon and surrounding WS. Column one ASCII letter or col_ followed by 1..28 ASCII letters/digits/underscores or id/name/age/price; table one ASCII letter or tbl_ followed by 1..28 ASCII letters/digits/underscores or users/customers/orders/items; identifier rules ASCII case-insensitive, exact identifier case preserved. Canonical string SELECT <column> FROM <table>, no semicolon. No stored AST, other dialects/options, additional grammar, dynamic input, files/network/database/SQL execution'} if name == "sqlglot" else {}),
                **({"required_use": 'dotenv_values(stream=io.StringIO(one positional literal ASCII str), interpolate=False) exactly these two keywords, either order, zero positional arguments; imported io module or module alias only for immediate StringIO, no stored stream. Input 0..4096 bytes, 0..32 assignment lines, LF/CRLF, optional final EOL, no blank lines except empty entire input; key [A-Z][A-Z0-9_]{0,31}, value [A-Za-z0-9_.:/@+\\-]{0,64}; exact key/value strings, duplicates last value wins retaining first insertion position. Native read-only OrderedDict print matching CPython 3.12.16 pin, len/truth, literal key lookup (same grammar), iteration in insertion order. No mutation/equality/get, blank lines/comments/quotes/interpolation, environment reads or changes, files/network/database/external execution/dynamic source'} if name == "dotenv" else {}),
                **({"required_use": 'array(one positional literal flat list[0..256 signed64 int], dtype=direct imported numpy.int64) exactly one required dtype keyword; ordinary int constants with optional one unary +/- only, no bool, dynamic list, tuple, nested arrays or other options. Native read-only stored or immediate 1D buffer; len(array), .shape one-field tuple (print/str/len/truth/int index), .sum(dtype=numpy.int64) or sum(array,dtype=numpy.int64) only, same imported dtype marker, full modular two-complement signed64 addition, zero for empty array. Native int64 scalar print/str/int/bool only. No array formatting/truth/index/mutation, scalar arithmetic, comparisons, other dtypes/shapes/options, dtype marker use outside dtype keyword, broadcasting, external NumPy/runtime/files/network'} if name == "numpy" else {}),
                **({"required_use": 'immediate scipy.special.expit(numpy.array(one positional literal flat list[0..256 finite f64 floats], dtype=direct module numpy.float64)) with no expit kwargs, exact dtype keyword; ordinary finite float literals with optional unary +/- only, no int/bool, no separately stored float64 array or expit result. Immediate len(result), result.shape[known literal 0/-1], float(result[one signed literal int128 index]) only, unshadowed builtins, native full f64 buffer and 1/(1+exp(-x)) matching pinned Linux overflow-to-zero behavior; ordinary int/float projections; numeric verification <=4 ULP for nonzero finite values, exact zero equivalence, no exact text claim beyond stable golden. NumPy2.5.5 cp312 x86_64 reference only, no broad NumPy changes. No other dtype/options/dynamic values/other SciPy methods/general ndarray/mutation/files/network/external SciPy runtime'} if name == "scipy" else {}),
                **({"required_use": "Series(one positional flat literal list[0..256 signed64 int constants or None], dtype='Int64') exactly one required dtype keyword, ordinary int constants with optional single unary +/- or literal None; no bool, dynamic list, tuple, index/options. Native read-only stored or immediate nullable integer series (aliases allowed), len and .sum(skipna=True) exactly one required literal True keyword; skip None and wrap signed64 addition modulo 2^64, empty/all-null zero. Result int64 scalar print/str/int/bool only. No series formatting/truth/index/attributes/mutation, scalar arithmetic/comparisons, other dtype/options/methods, external pandas/NumPy runtime/files/network"} if name == "pandas" else {}),
                **({"required_use": 'Series(one positional flat literal list[0..256 signed64 int constants or None],dtype=direct imported polars.Int64), exactly one required dtype keyword, ordinary int constants with optional single unary +/- or literal None; no bool, dynamic list, tuple, name/options. Native read-only stored or immediate nullable Series, aliases; len, zero-arg sum (ordinary int, skip None, modular signed64 wrap, empty/all-null zero), zero-arg to_list read-only snapshot preserving all values and order. List print/str/len/bool, typed integer indices (negative allowed), direct ordered for; cell int/None union print/str/bool/int (None conversion raises TypeError) and identity with None only. No mutation, general list operations, other comparisons, Series formatting/truth/index/attributes, dtype marker outside dtype option, other Polars methods or engine/external runtime/files/network'} if name == "polars" else {}),
                **({"required_use": 'array(one positional flat literal list[0..256 signed64 int constants or None],type=direct imported zero-argument pyarrow.int64()), exactly one required type keyword, ordinary int constants with optional single unary +/- or literal None; no bool, dynamic list, tuple, size/mask/options. Native read-only stored or immediate nullable int64 Array, aliases, dense signed64 data plus LSB validity bitmap, len and zero-arg to_pylist read-only snapshot preserving all values/order. List print/str/len/bool, typed integer indices (negative allowed), direct ordered for; cell int/None union print/str/bool/int (None conversion raises TypeError) and identity with None only. No mutation, general list operations, other comparisons, Array formatting/truth/index/attributes, dtype marker outside type option, other Arrow methods/types/offsets/buffers/IPC/files/network or external runtime'} if name == "pyarrow" else {}),
                **({"required_use": "immediate duckdb.connect(one positional literal ':memory:').execute(exact literal 'SELECT ?', literal one-element list of signed64 int).fetchall(), no keywords/options, ordinary integer literal with optional one unary +/- only, no bool/None/tuple/dynamic data. Exact case/spacing, one read-only parameter-only SELECT placeholder; independent native checked projection, never interprets or executes SQL. Read-only result list of one tuple containing one ordinary int, stored result/row and aliases, print/str/len/bool/typed integer indexing/direct ordered for on list and tuple; no mutation/comparisons/general list/tuple operations. No stored connection/results cursor, other SQL, actual database, runtime DuckDB/files/network/extensions"} if name == "duckdb" else {}),
                **({"required_use": "immediate numexpr.evaluate(exact literal 'a + b',local_dict={'a':numpy.array(literal finite f64 list,dtype=numpy.float64),'b':same}), exactly one required local_dict keyword and exactly distinct literal a/b keys either order, no unpack; both lists 0..256 equal length, ordinary finite float literals with optional unary +/- only, no int/bool, dtype direct imported numpy module float64, no other options. Native IEEE binary64 elementwise addition, signed zero/subnormal/overflow +/-infinity preserved, bit-exact reference numerical projections. Immediate len(result), result.shape[known literal 0/-1], float(result[signed literal int128]) only, unshadowed builtins, ordinary int/float projections; decimal text identity not claimed beyond stable goldens. No general expression evaluation, implicit locals/globals, broadcasting, dynamic inputs, mutation, stored arrays/result, other dtype/options/methods, files/network/external NumExpr/NumPy runtime"} if name == "numexpr" else {}),
                **({"required_use": 'immediate bottleneck.nanmean(numpy.array(one positional flat literal list[0..256 finite f64 floats or direct module numpy.nan],dtype=direct module numpy.float64)), one positional nanmean arg/no kwargs, exact dtype kw on array, ordinary finite float literals with optional unary +/- only or canonical positive quiet NaN marker, no int/bool, no axis/options. Native sequential left-to-right binary64 addition from +0.0, skip NaN and count, divide by count, empty/all-NaN canonical +qNaN, signed zeros/subnormal/overflow +/-inf preserved as actually pinned, ordinary Python float result. Numeric proof bit-exact for finite/infinity/signed zero and NaN text plus explicit native canonical bits. No generic ndarray, stored source arrays, dynamic input, input infinity/other NaN construction, other reductions/options/methods, files/network/external Bottleneck/NumPy runtime'} if name == "bottleneck" else {}),
                **({"decorators": list(adapter.decorators), "required_use": 'static top-level bare imported @numba.njit (or direct imported njit alias), 1..16 specialized functions before executable statements; public ASCII nonbuiltin function and two distinct ordinary required positional parameter names, exact builtin float annotations for both and -> float return; exactly one return first_arg + second_arg, no other statements/decorator/options/generics/async/defaults/posonly/kwonly/varargs. Direct named module-scope calls with exactly two finite float literals, optional one unary +/- each, no keyword/dynamic/aliased callable/reflection. Native specialized Rust function, IEEE binary64 sum preserving signed zero, subnormal and overflow +/-inf; ordinary Python float result. No runtime JIT, arbitrary Python execution, external Numba/LLVM runtime, other signatures/operations/options/attributes/files/network'} if name == "numba" else {}),
                **({"required_use": 'explicit llvmlite.ir.IntType(one positional literal ordinary int width1..1024), optional single unary +, no bool/zero/negative/dynamic/options; explicit ir module import (including from llvmlite import ir) or direct IntType import, aliases. Native read-only stored or immediate IntType values, print/str exact i<width> and .width ordinary int projection. No truth/comparison/identity/other attributes/methods, general LLVM IR types/building/parsing/binding/JIT, runtime llvmlite/LLVM/files/network/execution'} if name == "llvmlite" else {}),
                **({"required_use": 'one top-level directly assigned Symbol(one literal lowercase ASCII public name [a-z][a-z0-9_]{0,15}, exclude explicit Python keywords/builtin names), no options; read-only stored Symbol and aliases. Add(1..32 positional literal monomials) only at module scope: nonnegative integer literal coefficient0..1000000, stored Symbol name, same Symbol**nonnegative literal degree0..8, or coefficient*Symbol/power (left coefficient only); one direct symbol variable per Add, no negative/bool/dynamic/options/other syntax. Native bounded coefficient polynomial combines like terms/zero, canonical positive descending degrees, omit coefficient1 on variable, ordinary decimal constants, zero=0. diff(one Add or stored Poly expression, one stored Symbol direct name) module scope only, repeated derivative supported, exact same logical single Symbol, native coefficient differentiation; read-only Symbol/Poly print/str only. No raw symbolic operations outside Add grammar, CAS/general expression parsing/evaluation, mutation, comparison/truth/identity, dynamic input, files/network/external SymPy runtime'} if name == "sympy" else {}),
                **({"required_use": 'one first executable module-level mp.dps=ordinary integer literal10..17, via imported mp or mpmath.mp, after imports; no other context access or change. mpf(one ordinary positive int literal1..1000000) and sqrt(one bounded mpf integer object, direct or read-only stored alias) module scope only, no keywords, bool/unary/dynamic/noninteger/negative/zero. Native exact positive integer and binary precision-rounded sqrt (37..60 bits), correctly rounded decimal significant-digit text and trailing-zero trimming incl .0. Read-only mpf/sqrt objects and aliases, print/str only; no sqrt of result, arithmetic, other projections, general arbitrary precision, context access, external runtime, files/network'} if name == "mpmath" else {}),
                **({"required_use": 'StandardScaler().fit(numpy.array(literal rectangular float64 train,dtype=direct numpy module float64)).transform(numpy.array(literal rectangular float64 test,dtype=direct numpy module float64)), exactly zero-arg constructor and one positional matrix per method, no options; both 1..16 rows and 1..8 columns, same column count. Every cell ordinary finite integer-valued float literal -1000000..1000000 with optional single unary +/-, including signed zero; no int/bool/dynamic/dataframe or stored source matrices. Native default per-column mean and population variance from exact bounded integer sum and sum of squares; zero variance scale1, otherwise sqrt, subtract mean/divide scale. Read-only result matrix/aliases, len, shape[signed literal axis 0/1/-1/-2] and float(result[signed literal row,col each -16..15]) only, ordinary int/float projections; unshadowed len/float, exact zero value/sign, nonzero numerical tolerance relative and absolute 1e-12; no general ndarray, other methods/options, stored scaler, training, mutation, whole-matrix formatting, external runtime or I/O'} if name == "sklearn" else {}),
                **({"required_use": 'DescrStatsW(one positional literal float64 data list or direct numpy.array of such list with exact dtype=numpy.float64 keyword, exactly one required weights keyword holding same list/array grammar), 1..256 equal-length flat cells; ordinary finite integer-valued float literals data -1000000..1000000 incl signed zero, weights1..1000000, optional single unary +/-; no int/bool, other keywords or positional weights, dynamic/stored sources. Native exact bounded integer weighted sum and sum of weights, binary64 division, one-cell signed zero preserved, multi-cell exact cancellation produces +0 as pinned; bit-exact reference numerical results. Read-only stored Stats/aliases or immediate .mean only returns ordinary float, no stored general ndarray or arbitrary statistical methods/inference, mutation, other dtype/options, external runtime or I/O'} if name == "statsmodels" else {}),
                **({"required_use": 'rgb2gray(one positional direct numpy.array(literal rectangular H×W×3 float64 RGB list,dtype=direct numpy module float64)), H/W1..16, exactly 3 channels, ordinary finite float literals with optional single unary +/-, signed zero or positive normal binary64 >=2.2250738585072014e-308 and <=1; no ints/bools, subnormal input channels, negatives, NaN/Inf, options or stored source arrays. Native per-pixel RGB weights .2125,.7154,.0721, output float64 with exact +0 for zero pixels and numerical tolerance rel1e-12/abs1e-323, no exact text claim beyond stable golden. Read-only grayscale result/aliases, len, shape[signed literal axis 0/1/-1/-2] and float(result[signed literal row,col each -16..15]) only, unshadowed len/float; no general ndarray, other channel axes/methods/options, mutation, whole-matrix formatting, files/network or external runtime'} if name == "skimage" else {}),
                **({"required_use": 'cvtColor(one direct numpy.array(literal rectangular H×W×3 uint8 BGR list,dtype=direct numpy module uint8), direct imported cv2.COLOR_BGR2RGB), H/W1..16 and exactly 3 channels; ordinary integer literal 0..255 only, no signs/bool/float, stored input, raw code 4, alternate color codes, options or dynamic values. Native exact byte channel permutation. Read-only result/aliases, len, shape[signed literal axis 0/1/2/-1/-2/-3] and int(result[signed literal row,col,channel each -16..15]) only, unshadowed len/int. No general ndarray, other conversion, mutation, whole-matrix formatting, files/network/camera or external runtime'} if name == "cv2" else {}),
                **({"required_use": 'Graph() zero args, 1..16 direct simple public nonbuiltin module-level assignments; shared named aliases. At most 256 direct module-level standalone add_edge(two positional literal ASCII node names [A-Za-z][A-Za-z0-9_]{0,31}) calls across program; 64 distinct nodes per graph, undirected insertion-ordered adjacency, duplicate/reversed edges preserve order, self-loop appears once. Immediate unshadowed list(graph.neighbors(one literal node name)) on named stored Graph, module-scope, eager read-only snapshot, missing node raises NetworkXError. len(Graph) node count, snapshot print/str/len and signed literal index -64..63 only. No raw iterator, dynamic nodes, graph formatting/truth/comparison, other methods/degree/edge attributes/options, mutation of snapshot, directed/multi-edge graphs, external runtime/I/O/network'} if name == "networkx" else {}),
                **({"required_use": 'immediate Graph.Ring(one ordinary positional integer literal 3..256).degree(), zero degree args and no kwargs anywhere, imported igraph module or directly imported Graph and aliases. Default undirected circular cycle only; native degree list by iterating cycle edges and counting both endpoints, fresh ordinary native list[int] with existing supported list operations (print/str/len/bool/index, aliases). No stored graph, dynamic n/bool/float/unary signs, other graph constructors/methods/options, directed/noncircular/mutual rings, external runtime/I/O/network'} if name == "igraph" else {}),
                **({"required_use": 'PyGraph() zero args, up to 16 direct simple public nonbuiltin module-level assignments; shared named aliases. Up to 512 total direct module-level standalone or simple assigned mutation calls: add_node(one positional literal None or ASCII str [A-Za-z][A-Za-z0-9_]{0,31}), add_edge(two signed i128 integer literals with optional single unary +/- or ordinary named int variables, third positional literal None), no kwargs. Native bounded storage up to 64 nodes/256 edges per graph; stable append indices, default undirected multigraph, duplicate/reversed edges and self-loops retained separately; node and edge indices ordinary int. Endpoint conversion negative/overflow and nonexistent indices pinned x64 errors, graph capacity checked. Named graph num_edges() module-scope no args, ordinary int. No payload inspection, other graph methods/options/constructor, graph truth/format/comparison, arbitrary dynamic expressions/callbacks, runtime Python/rustworkx/NumPy, I/O/network'} if name == "rustworkx" else {}),
                **({"required_use": 'Node(one positional literal ASCII name [A-Za-z][A-Za-z0-9_]{0,31}, optional exact parent=literal None or already existing named Node), up to 64 direct simple public nonbuiltin module-level assignments. Immutable native shared Node identities with strong parent links, aliases and rebinding preserve older ancestry, distinct nodes with same name remain distinct, no parent/name changes. Node.name ordinary str, Node.path read-only root-to-node tuple snapshot (stored aliases or immediate), len(path), path[signed literal integer -64..63] returns Node, node is/is not/eq/ne another Node only. No raw tuple/node formatting, truth, path comparisons, iteration/slicing, mutation, other tree attributes/methods/options/custom attributes/callbacks, external runtime/I/O/network'} if name == "anytree" else {}),
                **({"required_use": 'Tree() zero args, up to 16 direct simple public nonbuiltin module-level assignments, shared named aliases. Up to 256 direct module-level standalone or simple assigned create_node(two positional literal ASCII tag/id [A-Za-z][A-Za-z0-9_]{0,31}, optional exact parent=literal existing identifier or None); max64 nodes per tree, one root, duplicate ID/second root/missing parent errors in reference order. Native insertion-ordered child adjacency and stable shared Node identity. Named tree.children(one literal ID), no kwargs, fresh read-only snapshot of immediate children in insertion order, missing node error; len(tree) node count, len(children), children[signed literal integer -64..63] returns Node, Node.tag/identifier ordinary str and Node is/isnot/eq/ne another Node only. No raw object formatting/truth, children comparison/iteration/slicing/mutation, other tree/Node methods/attrs/options/data/callbacks/reparent, external runtime/I/O/network'} if name == "treelib" else {}),
                **({"required_use": 'immediate DataArray(one positional literal flat list[1..256 finite integer-valued float64 cells -1000000..1000000], exactly one required dims=[one literal ASCII dimension name [A-Za-z][A-Za-z0-9_]{0,31}]).mean(dim=exact same literal name).item(), ordinary float literals with optional single unary +/-, signed zero accepted; no int/bool, other keywords/positional arguments, missing/multiple dims, empty/NaN/Inf, fractional/dynamic cells. Imported xarray module/direct DataArray aliases. Native exact bounded integer sum and binary64 division, positive zero for zero sum including signed zero, bit-exact reference numerical result (ordinary float, decimal text identity not claimed beyond stable golden). No stored DataArray or scalar xarray object, coordinates, dtype/skipna/other options/methods, external runtime/I/O/network'} if name == "xarray" else {}),
                **({"required_use": 'rearrange(one direct numpy.array(literal rectangular H×W signed64 integer list,dtype=direct numpy module int64), exact positional literal pattern "h w -> w h"), H/W1..16, ordinary signed64 integer literals with optional single unary +/-, no bool/float/dynamic/source arrays, no options. Native exact transpose by row-column permutation. Read-only result/aliases, len, shape[signed literal axis 0/1/-1/-2] and int(result[signed literal row,col each -16..15]) only, unshadowed len/int. No general ndarray, other patterns/axis lengths/options/methods, raw NumPy scalar, whole-matrix formatting, mutation, external runtime/I/O/network'} if name == "einops" else {}),
                **({"required_use": 'immediate float(contract(exact positional literal pattern "i,i->", two direct numpy.array(literal flat list of finite integral-valued float64 cells -1000000..1000000,dtype=direct numpy module float64))) or contract(...).item(), zero item args, unshadowed float builtin. Both lists equal length0..256; ordinary float literals with optional single unary +/-, signed zero accepted; no int/bool, fractional/NaN/Inf/dynamic cells, stored arrays or scalar ndarray, options/other pattern. Native exact bounded integer products/sum then binary64 conversion for multi/empty, direct IEEE binary64 product for one element preserves signed zero; positive zero for multi/empty zero sum, bit-exact reference numerical result (ordinary float, decimal text identity not claimed beyond stable golden). No general ndarray, einsum planner/other patterns/options, external runtime/I/O/network'} if name == "opt_einsum" else {}),
                **({"required_use": LXML_REQUIRED_USE} if name == "lxml" else {}),
                **({"required_use": "immediate get_barcode_class('ean13')(one positional literal str of exactly 12 or 13 ASCII digits).get_fullcode() -> str; lower-case ean13 literal, no other args/options, first 12 digits preserved including leading zero, check digit computed with alternating left-to-right weights 1 and 3, (10-sum%10)%10; a supplied 13th ASCII digit is ignored and recomputed per reference (not validation). No Unicode digits, shorter/longer/dynamic data, stored class/barcode/writer, other symbologies, images/SVG, files/paths/network/rendering or other API"} if name == "barcode" else {}),
                **({"required_use": 'QRCode(version=1,error_correction=imported ERROR_CORRECT_L,box_size=1,border=0,mask_pattern=0) exact five literal keywords; named inferred QRCode, aliases share state; one add_data(QRData(one positional literal bytes 1..17 ASCII,mode=imported MODE_8BIT_BYTE),optimize=0), then one make(fit=False), get_matrix() after explicit make. Native QR Model2 version1-L byte mode, 19 data and7 RS ECC words GF256, finder/separators/timing/format/dark module, mask0 zigzag, 21x21 bool entries. Read-only distinct matrix/row snapshots, aliases, print/str/plain interpolation, len/truth and known signed literal -21..20 index -> row/bool. No auto mode/fit/mask selection, dynamic settings/data, empty/high-byte payload, repeated mutation, stored QRData, comparisons/identity, matrix mutation/iteration, image/export/files/network or other API'} if name == "qrcode" else {}),
                **({"required_use": "immediate Drawing().rect(insert=(x,y),size=(w,h),fill='#RRGGBB').tostring(); exact keyword set in any order, or two positional literal tuples and only fill keyword; zero-argument Drawing() and tostring(), ordinary nonbool signed integer literals x/y -1000000..1000000, w/h 0..1000000, exact ASCII '#' + six hex digits with case preserved. Serialize one rect element string only, exact sorted fill/height/width/x/y attributes, decimal integers, double quotes, self-closing space, no namespace or final LF; no stored drawing/rectangle, full document/DOM, dynamic values, other modes/options/attributes, arbitrary XML/CSS/refs/paths, rendering or I/O"} if name == "svgwrite" else {}),
                **({"required_use": "immediate count_frames_and_secs(one literal positional 'clip.avi')[signed literal 0/-2 or 1/-1] returns ordinary int frame count or float seconds; Linux x86_64 owner-private cwd0700, owned nonsymlink regular single-link fixed basename, O_PATH/NOFOLLOW verified inode reopened via procfs, bounded read-only <=4194304 bytes, no same-UID mutation/race. Strict synthetic RIFF AVI only: RIFF AVI form, LIST hdrl(avih56, LIST strl(strh56,strf40)), LIST movi of exact 00db frame chunks and no other data/index/audio; single positive-height DIB BGR24, width/height1..64, frames1..256, integer fps in 1,2,4,5,10,20,25,50,100; exact main/stream/bitmap header fields, aligned stride and frame sizes/count, duration n/fps (pinned FFmpeg hundredths). No stored tuple, other filename/paths, options, codecs, generic AVI, rendering/playback, writes, network, subprocess or runtime FFmpeg"} if name == "imageio_ffmpeg" else {}),
                **({"required_use": "immediate imageio.v3.imread(one explicit literal PNG bytes, extension='.png', plugin='pillow' both required) .shape[signed literal axis -3..2] -> int, str(... .dtype) -> 'uint8', int(...[known signed literal row,column,channel]) -> ordinary int; no stored ndarray/dtype/NumPy scalar. Strict PNG wire <=1048576 bytes, 1..256 width/height, RGB8 noninterlaced color2, compression/filter method0, exactly signature + IHDR13 + 1..1022 consecutive IDAT (combined nonempty) + empty final IEND, max1024 chunks, CRC all chunks, no ancillary/trailing, default32KiB dictionary-free zlib with strict DEFLATE/Adler32 and exact decoded scanlines, filters0..4, row-major RGB. Literal framing/CRC/IHDR/index checked before emission; bounded native full decode validates compression/filter and scanlines. No paths/files/network, dynamic input, arbitrary plugins/options, full ndarray API or general image decoder"} if name == "imageio" else {}),
                **({"required_use": "len(list(lex(literal, PythonLexer()))) or list(lex(...))[signed literal known in-range index][1] text or str(list(lex(...))[signed literal known in-range index][0]) token type name; exact PythonLexer() no options from pygments.lexers; source ASCII 1..4096 UTF-8 bytes, 1..16 nonblank assignment lines, CRLF/CR normalize LF, optional one terminal LF; lines SP/TAB* lowercase ASCII name [a-z][a-z0-9_]{0,63} excluding hard keywords and fixed special-name roster, SP/TAB* '=' SP/TAB* optional adjacent +/- then canonical decimal 0 or 1..64 digits starting 1..9, SP/TAB*; preserve grouped horizontal whitespace, Name/Operator/Literal.Number.Integer/Text/Text.Whitespace, one LF token each line. Only immediate projections with unshadowed list/len/str; no lexer/generator/list/tuple/token storage, dynamic source, general Python lexer, execution, I/O, options/hooks or other API"} if name == "pygments" else {}),
                **({"required_use": 'escape(one positional typed ordinary Unicode-scalar str <=4096 UTF-8 bytes) returns bounded immutable distinct Markup; exact & < > apostrophe double-quote escapes, other scalars unchanged; escape(Markup) preserves escaped content without re-escaping (identity unsupported); inferred same-type aliases/rebind, plain str/print/interpolation, len scalar count and truth; str(Markup) loses marker and re-escape obeys ordinary-string cap; reject unsupported constructors, raw safe assertions, objects/__html__/hooks/options, comparisons/identity, concatenation/methods, indexing/iteration, markup templates, rendering, I/O; no general HTML security claim'} if name == "markupsafe" else {}),
                **({"required_use": 'patch(old_literal,diff(same_old_literal,new_literal)) immediate nested call only; exactly positional ordinary bytes literals 0..256 bytes each and matching old values. Native real BSDIFF40 one positional overlap delta modulo256, extra tail, seek0, standard BZip2 streams with deterministic bounded encoder and strict canonical apply via existing bounded decoder. Restored bytes exact; diff wire need not match upstream optimizer. No standalone diff, arbitrary patch, dynamic data/options/files/network'} if name == "bsdiff4" else {}),
                **({"required_use": "Lark(exact fixed arithmetic grammar literal,parser='lalr').parse(one ASCII literal expression).pretty() immediate only. Grammar start/sum/product/atom, binary + - * / left associative, usual precedence, parentheses, NUMBER ASCII [0-9]+ lexeme retained, spaces/tabs ignored. Expression<=1024 bytes, 1..16 digits per token, 1..64 number tokens, <=256 total tokens, parentheses depth<=16, bounded output<=32768 bytes exact tree pretty. No evaluation, general grammar/lexer/options/transformers/callbacks/dynamic parse/stored parser/tree/resources/files/network"} if name == "lark" else {}),
                **({"required_use": 'markdownify(one positional literal Unicode str), exact whole one lowercase strong/b/em/i tag pair, no attrs/nesting/exterior text. Input<=4096 UTF8 bytes, decoded text0..256 scalars, raw ASCII32..126 excluding angle brackets, ampersand, slash/backslash, colon/@, square brackets/backtick; U+00A1..00FF and U+0400..04FF only. Exact nonrecursive entities &amp; &quot; &#39; (no other/raw ampersand). Collapse ASCII space runs, empty/all spaces -> empty, retain one leading/trailing ASCII space for nonempty; wrap core ** for strong/b or * for em/i, escape each * and _ with backslash. Exact static/native parser, no arbitrary HTML, markup/options/nesting, URI/links/resources/dynamic input/kwargs/files/network'} if name == "markdownify" else {}),
                **({"required_use": "markdown(one positional literal Unicode-scalar str <=4096 UTF-8 bytes); CRLF/CR normalize LF, <=64 normalized lines, blank line 0..3 ASCII spaces; ATX headings col0 1..6 hashes + ASCII space(s) + nonempty plain text, trim body ASCII spaces, optional 1..6 closing hashes after space(s) at line end; plain paragraph lines no indent, <=1 trailing space, group by blank line/heading, preserve soft LF; reject leading -+>= or decimal digits+'. ' in paragraph, inline markup chars #*_backtick[]backslash~, URL-like substrings :// www. mailto: file: http: https: ftp: (case-insensitive), '<' only before ASCII space, '&' only before ASCII space or end (after heading trim); reject controls except LF/CR incl DEL, non-ASCII whitespace, entities, raw HTML, links, extensions/kwargs/dynamic input/other syntax; emit escaped HTML text, no rendering or I/O"} if name == "markdown" else {}),
                **({"required_use": "immediate GenericTranslator().css_to_xpath(one positional typed str expression); default descendant-or-self:: prefix only; ASCII selector 1..1024 bytes, one compound optional tag identifier or '*', 0..16 class/id qualifiers (at least tag or qualifier), identifiers [A-Za-z_][A-Za-z0-9_-]{0,63}; exact left-associative case-preserving XPath string, literal invalid grammar rejected at translation, dynamic invalid selector native diagnostic; no whitespace/combinators/groups/namespaces/escapes/attributes/pseudo, XPath evaluation, stored translator, kwargs/options or other API"} if name == "cssselect" else {}),
                **({"required_use": "immediate len(select(literal tag.class, BeautifulSoup(literal HTML str <=65536 UTF-8 bytes,'html.parser'))) or select(...)[known literal signed i128 index].get_text(); exact 2 positional args, tag one of div/span/section/article/main/p/b/i/em/strong/ul/ol/li/h1..h6/a, class [A-Za-z_][A-Za-z0-9_-]{0,63} case-sensitive; balanced paired lowercase tags, max depth32/4096 tags/32 unique quoted attrs per tag, lowercase ASCII attr names <=64, Unicode-scalar text (reject ASCII controls other than TAB/LF/CR/FF, including DEL), class split Python Unicode whitespace, descendant text in document order with bs4 ASCII-whitespace-only runs normalized LF or SP; no entities, self-closing/void/raw-text tags, namespaces, other markup, malformed/dynamic input, stored DOM, full CSS or other API"} if name == "soupsieve" else {}),
                **({"required_use": XML_REQUIRED_USE} if name == "xml" else {}),
                **({"required_use": 'immediate defusedxml.ElementTree.fromstring(one positional valid literal plain XML str <=65536 UTF-8 bytes, optional exact forbid_dtd=True).tag/.text/get(simple literal ASCII attribute name); root depth1 max depth32, <=4096 elements, <=32 unique attrs/element, ASCII names [A-Za-z_][A-Za-z0-9_-]{0,127}, XML 1.0 allowed scalars, EOL/attribute whitespace normalization; root text before first child or None, absent attribute None; all references, DTD, namespaces, other markup, dynamic input, malformed XML, I/O, stored elements and other API rejected; narrower grammar, not general defusedxml security equivalence'} if name == "defusedxml" else {}),
                **({"required_use": EMAIL_REQUIRED_USE} if name == "email" else {}),
                **({"required_use": URLLIB_REQUIRED_USE} if name == "urllib" else {}),
                **({"required_use": HTTP_REQUIRED_USE} if name == "http" else {}),
                **({"required_use": DATE_REQUIRED_USE} if name == "datetime" else {}),
                **({"required_use": MUNCH_REQUIRED_USE} if name == "munch" else {}),
                **({"required_use": ADDICT_REQUIRED_USE} if name == "addict" else {}),
                **({"required_use": PENDULUM_REQUIRED_USE} if name == "pendulum" else {}),
                **({"required_use": DATEPARSER_REQUIRED_USE} if name == "dateparser" else {}),
                **({"required_use": YAML_REQUIRED_USE} if name == "yaml" else {}),
                **({"required_use": RUAMEL_REQUIRED_USE} if name == "ruamel.yaml" else {}),
                **({"required_use": PARSEDATETIME_REQUIRED_USE} if name == "parsedatetime" else {}),
                **({"required_use": ISODATE_REQUIRED_USE} if name == "isodate" else {}),
                **({"required_use": ISO8601_REQUIRED_USE} if name == "iso8601" else {}),
                **({"required_use": PYTZ_REQUIRED_USE} if name == "pytz" else {}),
                **({"required_use": HOLIDAYS_REQUIRED_USE} if name == "holidays" else {}),
                **({"required_use": TZDATA_REQUIRED_USE} if name == "tzdata" else {}),
                **({"required_use": ARROW_REQUIRED_USE} if name == "arrow" else {}),
                **({"required_use": SIX_REQUIRED_USE} if name == "six" else {}),
                **({"required_use": BOLTONS_REQUIRED_USE} if name == "boltons" else {}),
                **({"required_use": MORE_ITERTOOLS_REQUIRED_USE} if name == "more_itertools" else {}),
                **({"required_use": CACHE_REQUIRED_USE} if name == "cachetools" else {}),
                **({"required_use": COLORLOG_REQUIRED_USE} if name == "colorlog" else {}),
                **({"required_use": TYPER_REQUIRED_USE} if name == "typer" else {}),
                **({"required_use": WRAPT_REQUIRED_USE} if name == "wrapt" else {}),
                **({"required_use": STRUCTLOG_REQUIRED_USE} if name == "structlog" else {}),
                **({"required_use": DECORATOR_REQUIRED_USE} if name == "decorator" else {}),
                **({"required_use": TQDM_REQUIRED_USE} if name == "tqdm" else {}),
                **({"required_use": LOGURU_REQUIRED_USE, "singleton_members": {"logger": ["remove", "add", "info"]}} if name == "loguru" else {}),
                **({"required_use": CLICK_REQUIRED_USE} if name == "click" else {}),
                **({"required_use": RICH_REQUIRED_USE} if name == "rich" else {}),
                **({"required_use": TERMCOLOR_REQUIRED_USE} if name == "termcolor" else {}),
                **({"required_use": COLORAMA_REQUIRED_USE} if name == "colorama" else {}),
                **({"required_use": TABULATE_REQUIRED_USE} if name == "tabulate" else {}),
                **({"required_use": BABEL_REQUIRED_USE} if name == "babel" else {}),
                **({"required_use": HUMANIZE_REQUIRED_USE} if name == "humanize" else {}),
                **({"required_use": INFLECTION_REQUIRED_USE} if name == "inflection" else {}),
                **({"required_use": INFLECT_REQUIRED_USE} if name == "inflect" else {}),
                **({"required_use": SLUGIFY_REQUIRED_USE} if name == "slugify" else {}),
                **({"required_use": TEXT_UNIDECODE_REQUIRED_USE} if name == "text_unidecode" else {}),
                **({"required_use": UNIDECODE_REQUIRED_USE} if name == "unidecode" else {}),
                **({"required_use": WCWIDTH_REQUIRED_USE} if name == "wcwidth" else {}),
                **({"required_use": EMOJI_REQUIRED_USE} if name == "emoji" else {}),
                **({"required_use": CHARDET_REQUIRED_USE} if name == "chardet" else {}),
                **({"required_use": CHARSET_NORMALIZER_REQUIRED_USE} if name == "charset_normalizer" else {}),
                **({"required_use": IDNA_REQUIRED_USE} if name == "idna" else {}),
                **({"required_use": YARL_REQUIRED_USE} if name == "yarl" else {}),
                **({"required_use": MULTIDICT_REQUIRED_USE} if name == "multidict" else {}),
                **({"required_use": FROZENDICT_REQUIRED_USE} if name == "frozendict" else {}),
                **({"required_use": IMMUTABLES_REQUIRED_USE} if name == "immutables" else {}),
                **({"required_use": 'HashTrieMap() or one positional inline dict of 0..4096 str to nonbool int pairs; keys <=4096 UTF-8 bytes; duplicate keys last wins, all pairs evaluated once in order; positional insert(str,int) returns immutable map preserving old aliases; str lookup, len/truth; no repr/formatting, ordering, comparison, membership, mutation or other APIs'} if name == "rpds" else {}),
                **({"required_use": BIDICT_REQUIRED_USE} if name == "bidict" else {}),
                **({"required_use": PYRSISTENT_REQUIRED_USE} if name == "pyrsistent" else {}),
                **({"required_use": FROZENLIST_REQUIRED_USE} if name == "frozenlist" else {}),
                **({"required_use": SORTED_REQUIRED_USE} if name == "sortedcontainers" else {}),
                **({"required_use": TOOLZ_REQUIRED_USE} if name == "toolz" else {}),
                **({"required_use": DATEUTIL_REQUIRED_USE} if name == "dateutil" else {}),
                **({"required_use": CALENDAR_REQUIRED_USE} if name == "calendar" else {}),
                **({"required_use": TIME_REQUIRED_USE} if name == "time" else {}),
                **({"required_use": SHIM_REQUIRED_USE} if name == "pytz_deprecation_shim" else {}),
                **({"required_use": ZONEINFO_REQUIRED_USE} if name == "zoneinfo" else {}),
                **({"required_use": UUID_REQUIRED_USE} if name == "uuid" else {}),
                **({"required_use": IPADDRESS_REQUIRED_USE} if name == "ipaddress" else {}),
                **({"required_use": PATHLIB_REQUIRED_USE} if name == "pathlib" else {}),
                **({"required_use": POSIXPATH_REQUIRED_USE} if name == "posixpath" else {}),
                **({"required_use": NTPATH_REQUIRED_USE} if name == "ntpath" else {}),
                **({"required_use": IO_REQUIRED_USE} if name == "io" else {}),
                **({"required_use": OS_REQUIRED_USE} if name == "os" else {}),
                **({"required_use": BZ2_REQUIRED_USE} if name == "bz2" else {}),
                **({"required_use": TARFILE_REQUIRED_USE} if name == "tarfile" else {}),
                **({"required_use": DOCTEST_REQUIRED_USE} if name == "doctest" else {}),
                **({"required_use": WEAKREF_REQUIRED_USE} if name == "weakref" else {}),
                **({"required_use": ASYNCIO_REQUIRED_USE} if name == "asyncio" else {}),
                **({"required_use": MATPLOTLIB_REQUIRED_USE} if name == "matplotlib" else {}),
                **({"required_use": RANDOM_REQUIRED_USE} if name == "random" else {}),
                **({"required_use": LOCALE_REQUIRED_USE} if name == "locale" else {}),
                **({"required_use": GETTEXT_REQUIRED_USE} if name == "gettext" else {}),
                **({"required_use": PLATFORM_REQUIRED_USE} if name == "platform" else {}),
                **({"required_use": SOCKET_REQUIRED_USE} if name == "socket" else {}),
                **({"required_use": CONCURRENT_REQUIRED_USE} if name == "concurrent" else {}),
                **({"required_use": THREADING_REQUIRED_USE} if name == "threading" else {}),
                **({"required_use": QUEUE_REQUIRED_USE} if name == "queue" else {}),
                **({"required_use": UNITTEST_REQUIRED_USE} if name == "unittest" else {}),
                **({"required_use": WARNINGS_REQUIRED_USE} if name == "warnings" else {}),
                **({"required_use": TRACEBACK_REQUIRED_USE} if name == "traceback" else {}),
                **({"required_use": DIS_REQUIRED_USE} if name == "dis" else {}),
                **({"required_use": KEYWORD_REQUIRED_USE} if name == "keyword" else {}),
                **({"required_use": TOKENIZE_REQUIRED_USE} if name == "tokenize" else {}),
                **({"required_use": AST_REQUIRED_USE} if name == "ast" else {}),
                **({"required_use": INSPECT_REQUIRED_USE} if name == "inspect" else {}),
                **({"required_use": CONTEXTLIB_REQUIRED_USE} if name == "contextlib" else {}),
                **({"required_use": LOGGING_REQUIRED_USE} if name == "logging" else {}),
                **({"required_use": ARGPARSE_REQUIRED_USE} if name == "argparse" else {}),
                **({"required_use": SQLITE3_REQUIRED_USE} if name == "sqlite3" else {}),
                **({"required_use": ZIPFILE_REQUIRED_USE} if name == "zipfile" else {}),
                **({"required_use": LZMA_REQUIRED_USE} if name == "lzma" else {}),
                **({"required_use": ZLIB_REQUIRED_USE} if name == "zlib" else {}),
                **({"required_use": GZIP_REQUIRED_USE} if name == "gzip" else {}),
                **({"required_use": SHUTIL_REQUIRED_USE} if name == "shutil" else {}),
                **({"required_use": TEMPFILE_REQUIRED_USE} if name == "tempfile" else {}),
                **({"required_use": GLOB_REQUIRED_USE} if name == "glob" else {}),
                **({"required_use": SYS_REQUIRED_USE} if name == "sys" else {}),
                **({"required_use": COLORSYS_REQUIRED_USE} if name == "colorsys" else {}),
                **({"required_use": GRAPHLIB_REQUIRED_USE} if name == "graphlib" else {}),
                **({"required_use": 'loads(one positional ASCII TOML literal <=4096 bytes); LF/CRLF, spaces, comments, bare names 1..64, unique one-level tables and keys, canonical signed decimal i128/bool/restricted quoted ASCII str without escapes; known literal subscripts, len/truth, read-only; no files, duplicates or other syntax/API'} if name == "toml" else {}),
                **({"required_use": 'loads(one positional ASCII TOML literal <=4096 bytes); LF/CRLF, spaces, comments, bare names 1..64, unique one-level tables and keys, canonical signed decimal i128/bool/restricted quoted ASCII str without escapes; known literal subscripts, len/truth, read-only; no files, duplicates or other syntax/API'} if name == "tomli" else {}),
                **({"required_use": 'dumps(one positional str/int/bool/None or inline flat dict 0..64 distinct literal Unicode str keys <=256 UTF-8 bytes and scalar values), returns bytes; str <=4096 UTF-8 bytes, int [-2^63,2^64-1], left-to-right once, default compact UTF-8; loads(one literal str/UTF-8 bytes <=4096 bytes, valid JSON scalar only str/int/bool/null in same range); no floats, arrays, nested values, duplicate keys, dynamic loads, surrogate code points, kwargs or other API'} if name == "orjson" else {}),
                **({"required_use": 'msgspec.json.encode(one positional typed str <=4096 UTF-8 bytes, signed i128 int, bool, None or flat list[int] <=4096 elements) returns compact UTF-8 bytes; decode(one literal str/UTF-8 bytes <=4096 bytes; valid JSON null/bool/i128/Unicode scalar str/flat int-list, optional literal type=int/bool/str/list[int] exactly matching inferred type, unshadowed builtins); no floats, bytes encode, other options, dynamic decode, maps, nested values, surrogate code points, schemas or other API'} if name == "msgspec" else {}),
                **({"required_use": 'dumps(one positional inline dict display of 0..64 distinct literal Unicode str keys <=256 UTF-8 bytes and typed str/i128/bool values); each value evaluated once in order, str <=4096 UTF-8 bytes; default key quoting and escaping, no kwargs, duplicates, floats, unpacking, nested values, files or other API'} if name == "tomli_w" else {}),
                **({"required_use": 'immediate dumps(parse(one positional ASCII TOML literal <=4096 bytes)); printable ASCII, LF/CRLF, comments, unique bare keys and one-level tables, canonical signed decimal i128/bool/restricted quoted str without escapes; unchanged source only, no stored documents or other grammar/API'} if name == "tomlkit" else {}),
                **({"required_use": 'loads(one positional valid literal flat JSON5 object str <=4096 UTF-8 bytes); 0..64 unique decoded keys, bare ASCII identifier or single/double quoted key, str/signed i128/bool/null only; ASCII SP/TAB/CR/LF plus LS/PS, // and /* */ comments, optional trailing comma, JSON escapes and escaped quotes, BMP non-surrogate unicode escapes; no surrogate escapes, hex/floats/arrays/nesting/dynamic input/objects/options/files/other API; immediate known key or unshadowed len/bool'} if name == "json5" else {}),
                **({"required_use": 'dumps(one inline literal dict; optional literal bool ensure_ascii/escape_forward_slashes), 0..64 unique Unicode-scalar literal str keys, literal str/signed i128/bool/None values, <=4096 total UTF-8 bytes of keys/string values; loads(one literal valid flat JSON object str <=4096 UTF-8 bytes), <=64 unique decoded keys, scalar values only; immediate known key subscript or direct len/bool; no stored mapping, duplicates, nested objects, arrays, floats, malformed JSON or other API'} if name == "ujson" else {}),
                **({"required_use": 'packb(one positional typed str/bytes/int, optional literal bool use_bin_type, default True; payload <=4096 bytes, int [-2^63,2^64-1]); unpackb(one literal bytes <=4101 bytes, optional literal bool raw, default False; exactly one valid str/raw/bin/int scalar, payload <=4096 bytes, UTF-8 scalar str when raw=False); no collections, float/bool/null, trailing bytes, dynamic unpack, other options or APIs'} if name == "msgpack" else {}),
                **({"required_use": 'dumps(one positional str/bytes/int/bool/None expression, optional canonical literal bool); integer primitive [-2^64,2^64-1], text UTF-8/bytes payload <=4096, shortest definite encoding for default/canonical; loads(one positional literal bytes <=4105) one complete shortest-form primitive int/bool/null/str/bytes only, payload <=4096, strict UTF-8; no tags, floats, arrays/maps, nonminimal/trailing/indefinite input, dynamic loads or other API'} if name == "cbor2" else {}),
                **({"required_use": 'encode(one positional flat typed list[int] <=4096 elements, required unpicklable=literal False); signed i128 int elements, default stdlib JSON backend spacing, result str, argument evaluated once; no bool elements, decoding, other options/hook/classes/backend mutation/files'} if name == "jsonpickle" else {}),
                **({"required_use": 'immediate compile(one literal schema dict)(one literal scalar/flat list/flat string-key dict); schema only optional type (one of seven JSON types) and required (unique literal str list <=64), instance finite f64/i128/bool/null/Unicode-scalar str or <=64 scalar fields/items, key <=256 UTF-8 bytes, aggregate key/string payload <=4096; scalar return unchanged, container immediate known literal key/in-range index or unshadowed len/bool; runtime type then required validation with reference exception message, no traceback parity; no nested values, references, other keywords/options, dynamic instances, stored validator/container or arbitrary loading'} if name == "fastjsonschema" else {}),
                **({"required_use": 'resolve_pointer(one inline literal JSON tree, one literal Unicode-scalar pointer str <=4096 UTF-8 bytes / <=64 parts); depth <=8 from root 0, <=256 total value/container nodes, <=64 items/fields each, unique str keys <=256 UTF-8 bytes, aggregate key/string payload <=4096 bytes; scalar signed i128/finite f64/bool/null/str; empty path, ~0/~1, canonical ASCII array index, literal percent, reference errors with native exit; direct scalar result or container immediate known literal key/in-range index or unshadowed len/bool; no EndOfList, dynamic input, default, storage of containers, mutation, other options/API or traceback parity'} if name == "jsonpointer" else {}),
                **({"required_use": 'immediate Draft202012Validator(one literal schema dict).is_valid(one literal scalar/flat list/flat string-key dict); schema only optional type (one of seven JSON types) and required (unique literal str list <=64), instance finite f64/i128/bool/null/Unicode-scalar str or <=64 scalar fields/items, key <=256 UTF-8 bytes, aggregate key/string payload <=4096; no nested values, references, other keywords/options, dynamic instances, stored validator or arbitrary loading'} if name == "jsonschema" else {}),
                **({"required_use": 'immediate Registry().with_resource(literal local ASCII urn, Resource.from_contents(inline flat literal object with exact draft2020-12 $schema) or Resource.opaque(inline flat literal object)); 1..16 registrations may chain; contents(literal known local urn) then known literal key/len/bool only; URIs <=256 ASCII bytes, rstrip # and last registration wins; <=64 unique Unicode-scalar string keys <=256 UTF-8 bytes, literal str/i128/bool/null values, aggregate key/string payload <=4096 bytes per resource; no dynamic input/storage, nesting, network, retrieval/crawl, other dialects/options/API'} if name == "referencing" else {}),
                **({"required_use": 'apply_patch(typed flat list[int] <=4096, literal patch list 0..64 add/remove/replace dicts, optional in_place literal bool default False); canonical one-level array /0../4096 or /- only add, signed i128 literal value, true mutates list aliases, false detached copy; inline flat literal object <=64 unique Unicode-scalar str keys <=256 UTF-8 bytes and literal str/i128/bool/null values, one RFC6901 token with ~0/~1, valid known remove/replace, add upserts, total key/path/string payload <=4096 bytes, intermediate <=64 fields; immediate known key/len/bool for object only, either in_place bool on fresh literal; no dynamic patch, nested/root paths, objects stored, other ops/hooks/options/files'} if name == "jsonpatch" else {}),
                **({"required_use": 'immediate len/bool(parse_declaration_list(one literal ASCII CSS <=4096 bytes, skip_whitespace=True, skip_comments=True)) or known literal signed index .name/.lower_name/.important/.source_line/.source_column; 0..64 simple declarations, ASCII CSS identifier properties and one identifier/decimal with optional identifier or percent suffix/3,4,6,8 hex-digit hash value, <=128 bytes each, optional !important and whitespace, semicolon separators; CRLF/CR/FF normalized to LF; no comments, escapes, nested/multi-token values, URLs/resources, dynamic input, stored objects or other API'} if name == "tinycss2" else {}),
                **({"required_use": 'immediate lookup(one positional typed str <=4096 UTF-8 bytes).name; entire webencodings 0.6.1 table 228 labels/40 canonical names, trim ASCII SP/HT/LF/FF/CR then ASCII lowercase; evaluate once, unknown label exact AttributeError message + native exit, size cap diagnostic; no Encoding object/storage, codec lookup/encoding/decoding, other options or API'} if name == "webencodings" else {}),
                **({"required_use": "immediate BeautifulSoup(one literal HTML str <=4096 UTF-8 bytes, literal 'html.parser').find('title').get_text(); sole title fragment or html/head/title and optional simple-text body wrapper, fixed ASCII tag names case-insensitive, HTML ASCII whitespace, six fixed named references; preserves mixed Unicode text, normalizes whitespace-only title; no attributes/nested text markup, declarations/comments/PI, other refs, resource loading, dynamic input, stored soup or other API"} if name == "bs4" else {}),
                **({"required_use": 'parse(one positional literal XML str <=4096 UTF-8 bytes)[literal root][literal @attribute or #text] for attributed root; scalar str or None at attribute-free root; one element, ASCII names <=128 bytes, <=32 unique attrs; XML 1.0 chars, CR normalization, XML whitespace attributes, fixed five predefined entities only, default text stripping; no dynamic input, containers, nested elements, namespaces, DTD, declarations, PI/comments/CDATA, numeric/other entity refs, files, options/hooks or other API'} if name == "xmltodict" else {}),
                **({"required_use": 'search(one literal ASCII field/index path, one literal JSON-like tree); bare [A-Za-z_][A-Za-z0-9_]* fields and dotted fields, bracket signed canonical decimal i32 indexes including negative/-0, <=256 path bytes/16 steps; literal scalar str/i128/bool/null or arrays/maps with unique str keys, root depth0 max depth8, <=256 total nodes, <=64 items per container, key <=256 UTF-8 bytes and aggregate keys/string values <=4096; scalar result or missing/null only; no selected containers, quoted fields, whitespace, projections/filters/slices/wildcards/functions, dynamic data/path, floats or other API'} if name == "jmespath" else {}),
                **({"required_use": "loads(one positional TOML literal <=65536 UTF-8 bytes); bare names, one-level tables, bool/str/decimal i128; known literal subscripts, len/truth; no files"}
                   if name == "tomllib" else {}),
                **({"required_use": "ConfigParser(interpolation=None); read_string(literal INI <=65536 UTF-8 bytes), get(literal ASCII section, literal ASCII option); no files or interpolation"}
                   if name == "configparser" else {}),
                **({"required_use": "split(positional str[, literal False][, literal True]); literal default comments/posix may be named; read-only list[str], no shell execution"}
                   if name == "shlex" else {}),
                **({"required_use": "fnmatchcase(positional str, literal str <=1024 Unicode scalars); *, ?, positive ASCII classes/ranges only; case-sensitive, no path normalization"}
                   if name == "fnmatch" else {}),
                **({"required_use": "fullmatch(literal ASCII pattern <=1024, str); literal atoms, positive ASCII classes/ranges, ?, *, +; direct truth tests or identity with None only"}
                   if name == "re" else {}),
                **({"required_use": "hexlify(one positional bytes); unhexlify(one positional bytes); no separators or whitespace"}
                   if name == "binascii" else {}),
                **({"required_use": "for row in reader(inline list/tuple of str); default excel dialect only"}
                   if name == "csv" else {}),
                **({"required_use": "dumps(one positional None/bool/int/str/list[int], optional literal ensure_ascii=True/False)"}
                   if name == "json" else {}),
                **({"required_use": 'dumps(one positional None/bool/int/str/list[int], optional literal ensure_ascii=True/False); loads(one positional valid JSON str literal <=4096 UTF-8 bytes: null/bool/i128/Unicode scalar str/flat int array); no other arguments, invalid documents, dynamic decoding or I/O'} if name == "simplejson" else {}),
                **({"required_use": "pformat(one positional flat list[int], optional keyword width of type int; default 80)"}
                   if name == "pprint" else {}),
                **({"required_use": "copy(one positional list[int]); fresh outer storage, exact i128 elements"}
                   if name == "copy" else {}),
                **({"required_result_method": {"SequenceMatcher": "ratio()"},
                    "required_use": "SequenceMatcher(None, positional str a, positional str b, autojunk=False).ratio()"}
                   if name == "difflib" else {}),
                **({"required_result_method": {"Decimal": "as_tuple()"},
                    "as_tuple_fields": list(DECIMAL_FIELDS)} if name == "decimal" else {}),
                **({"required_use": "reduce(direct binary int function, inline int list/tuple, positional int initializer)"}
                   if name == "functools" else {}),
                **({"required_use": "for loop header (possibly inside islice)"}
                   if name == "itertools" else {}),
                **({"required_use": "in_table_a1(one positional str containing one Unicode scalar); Unicode 3.2.0"}
                   if name == "stringprep" else {}),
                **({"required_use": "dedent(one positional str); CPython 3.12 spaces/tabs and LF rules"}
                   if name == "textwrap" else {}),
                **({"required_use": "SimpleNamespace() or explicit public int keyword fields; read-only"}
                   if name == "types" else {}),
                **({"required_use": "cast(bare int/float/bool/str, value); preserves the actual value and its type"}
                   if name == "typing" else {}),
                **({"required_use": "normalize(literal 'NFC', positional str); Unicode 15.0.0 scalar strings"}
                   if name == "unicodedata" else {}),
            }
            for name, adapter in MODULES.items()
        },
    }


class Scope:
    def __init__(self, compiler: "Compiler", signature: Function | None = None):
        self.compiler = compiler
        self.signature = signature
        self.variables: dict[str, Variable] = {}
        self.loop_depth = 0
        # Older accepted programs may bind a variable/parameter named complex.
        # Even a later assignment makes a name local throughout a Python function.
        self.builtin_stores = compiler.builtin_stores(signature.node.body) if signature else set()
        if signature:
            for index, (name, kind) in enumerate(signature.arguments):
                self.variables[name] = Variable(
                    compiler.ident("v", name), kind, f"arg_{index}"
                )

    def bind(self, name: ast.Name, kind: Kind) -> Variable:
        self.compiler.check_bindable(name, name.id)
        if (self.signature is None and name.id in {"__warningregistry__", "__name__", "__builtins__"}
                and any(mod == "warnings" for mod, _ in self.compiler.imports.values())):
            self.compiler.error(name, "cannot replace special module warning state")
        if (self.signature is None and name.id in {"__annotations__", "__builtins__"}
                and isinstance(kind, TomlTableType)):
            self.compiler.error(name, "cannot use a TOML table as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.LRU_CACHE:
            self.compiler.error(name, "cannot use LRUCache as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.YARL_URL, Type.YARL_QUERY, Type.YARL_VALUES):
            self.compiler.error(name, "cannot use yarl objects as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.MULTI_DICT:
            self.compiler.error(name, "cannot use MultiDict as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.FROZEN_DICT:
            self.compiler.error(name, "cannot use frozendict as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.IMMUTABLE_MAP:
            self.compiler.error(name, "cannot use immutables.Map as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.RPDS_MAP:
            self.compiler.error(name, "cannot use rpds.HashTrieMap as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.EINOPS_MATRIX:
            self.compiler.error(name,"cannot use einops values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.TREELIB_TREE,Type.TREELIB_NODE,Type.TREELIB_CHILDREN):
            self.compiler.error(name,"cannot use treelib values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.ANYTREE_NODE,Type.ANYTREE_PATH):
            self.compiler.error(name,"cannot use anytree values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.RUSTWORKX_GRAPH:
            self.compiler.error(name,"cannot use rustworkx values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.NETWORKX_GRAPH,Type.NETWORKX_NEIGHBORS):
            self.compiler.error(name,"cannot use networkx values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.CV2_RGB:
            self.compiler.error(name,"cannot use cv2 values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.SKIMAGE_GRAY:
            self.compiler.error(name,"cannot use skimage values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.STATSMODELS_STATS:
            self.compiler.error(name,"cannot use statsmodels values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.SKLEARN_MATRIX:
            self.compiler.error(name,"cannot use sklearn values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.MPMATH_INTEGER,Type.MPMATH_ROOT):
            self.compiler.error(name,"cannot use mpmath values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.SYMPY_SYMBOL,Type.SYMPY_POLY):
            self.compiler.error(name,"cannot use sympy values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind==Type.LLVM_INT_TYPE:
            self.compiler.error(name,"cannot use llvmlite IntType as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW):
            self.compiler.error(name,"cannot use duckdb values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.PYARROW_ARRAY,Type.PYARROW_LIST,Type.PYARROW_CELL):
            self.compiler.error(name,"cannot use pyarrow values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.POLARS_SERIES,Type.POLARS_LIST,Type.POLARS_CELL):
            self.compiler.error(name,"cannot use polars values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.PANDAS_SERIES,Type.PANDAS_SCALAR):
            self.compiler.error(name,"cannot use pandas values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.NUMPY_ARRAY,Type.NUMPY_SHAPE,Type.NUMPY_SCALAR):
            self.compiler.error(name,"cannot use numpy values as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.BIDICT:
            self.compiler.error(name, "cannot use bidict as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.PVECTOR:
            self.compiler.error(name, "cannot use pvector as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.FROZEN_LIST:
            self.compiler.error(name, "cannot use FrozenList as special module state")
        if kind == Type.CHESS_BOARD and (self.signature is not None or not self.compiler.public_record_name(name.id) or name.id in vars(builtins)):
            self.compiler.error(name,"chess Board requires main-scope public ASCII nonbuiltin variable name")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.SORTED_LIST:
            self.compiler.error(name, "cannot use SortedList as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.TOOLZ_GROUP:
            self.compiler.error(name, "cannot use a toolz tuple as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.PACKAGING_VERSION:
            self.compiler.error(name, "cannot use packaging Version as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.TYPE_DESCRIPTOR, Type.TYPE_ARGS):
            self.compiler.error(name, "cannot use typing_extensions descriptors as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.ANNOTATED_GT, Type.ANNOTATED_MINLEN):
            self.compiler.error(name, "cannot use annotated_types metadata as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and isinstance(kind, (PydanticModelType, PydanticMapType)):
            self.compiler.error(name, "cannot use pydantic objects as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and isinstance(kind, AttrMapType):
            self.compiler.error(name, "cannot use a cattrs mapping as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.ZONE_OFFSET:
            self.compiler.error(name, "cannot use a UTC timedelta as a special module mapping")
        if self.signature is None and name.id == "__annotations__" and kind == Type.CONFIG:
            self.compiler.error(name, "cannot replace the module annotation mapping with a ConfigParser")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.DRAWSVG_DRAWING:
            self.compiler.error(name,"cannot use drawsvg Drawing as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind in (Type.QRCODE,Type.QRMATRIX,Type.QRROW):
            self.compiler.error(name,"cannot use qrcode objects as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.PIL_PIXEL:
            self.compiler.error(name, "cannot use Pillow pixel tuple as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.CSS_SPECIFICITY:
            self.compiler.error(name, "cannot use cssselect2 specificity as special module state")
        if self.signature is None and name.id == "__annotations__" and kind in (Type.STRUCT_ONE, Type.MONTH_RANGE, Type.STRUCT_TIME, Type.HSV):
            self.compiler.error(name, "cannot replace the module annotation mapping with a tuple")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.CONCURRENT_FUTURE:
            self.compiler.error(name, "cannot use a Future as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.EVENT:
            self.compiler.error(name, "cannot use an Event as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.SIMPLE_QUEUE:
            self.compiler.error(name, "cannot use a SimpleQueue as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.WEAK_ARRAY_REF, Type.WEAK_ARRAY_RESULT):
            self.compiler.error(name, "cannot use weakref values as special module mappings")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.DOCTEST_EXAMPLE:
            self.compiler.error(name, "cannot use doctest examples as special module mappings")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.TOKEN_INFO, Type.TOKEN_COORD):
            self.compiler.error(name, "cannot use tokenize values as special module mappings")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.LOGGING_LOGGER, Type.LOGGING_HANDLER):
            self.compiler.error(name, "cannot use logging objects as special module mappings")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.ARGPARSE_PARSER, Type.ARGPARSE_NAMESPACE):
            self.compiler.error(name, "cannot use argparse objects as special module mappings")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.SQL_CONNECTION, Type.SQL_ROW):
            self.compiler.error(name, "cannot use a SQLite object as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.TRACEBACK_LINES:
            self.compiler.error(name, "cannot use traceback result as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.TAR_ARCHIVE, Type.TAR_NAMES):
            self.compiler.error(name, "cannot use a TAR object as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind in (Type.ZIP_ARCHIVE, Type.ZIP_NAMES):
            self.compiler.error(name, "cannot use a ZIP object as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__", "__name__", "__warningregistry__"} and kind == Type.CLICK_STREAM:
            self.compiler.error(name, "cannot use a click StringIO stream as special module state")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.IO_BUFFER:
            self.compiler.error(name, "cannot use BytesIO as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.SYS_ARGV:
            self.compiler.error(name, "cannot use sys.argv as a special module mapping")
        if self.signature is None and name.id in {"__annotations__", "__builtins__"} and kind == Type.ENV_TEXT:
            self.compiler.error(name, "cannot use environment text as a special module mapping")
        if self.signature is None and name.id == "__annotations__" and kind == Type.BYTE_ARRAY:
            self.compiler.error(name, "cannot replace the module annotation mapping with an array")
        if self.signature is None and name.id == "__annotations__" and kind == Type.BYTES:
            self.compiler.error(name, "cannot replace the module annotation mapping with bytes")
        if kind == Type.NONE:
            self.compiler.error(name, "None cannot be stored in a variable")
        prior = self.variables.get(name.id)
        if prior is not None:
            if prior.kind != kind:
                self.compiler.error(
                    name, f"cannot change {name.id!r} from {prior.kind.py} to {kind.py}"
                )
            return prior
        variable = Variable(self.compiler.ident("v", name.id), kind)
        self.variables[name.id] = variable
        return variable

    def declarations(self) -> list[str]:
        declarations = []
        for variable in self.variables.values():
            initial = f"Some({variable.param_name})" if variable.param_name else "None"
            declarations.append(
                f"let mut {variable.rust_name}: Option<{variable.kind.rs}> = {initial};"
            )
        return declarations


class Compiler:
    def __init__(self, source: str, source_path: Path):
        self.source_lines = source.split("\n")
        self.source_path = source_path
        self.serial = 0
        self.needs_nfc = False
        self.needs_matcher = False
        self.needs_csv = False
        self.needs_bytes = False
        self.needs_array = False
        self.needs_weakref = False
        self.needs_asyncio = False
        self.needs_matplotlib = False
        self.needs_cattrs = False
        self.needs_pydantic = False
        self.needs_annotated = False
        self.needs_typingext = False
        self.needs_platformdirs = False
        self.needs_packaging = False
        self.matplotlib_plot = None
        self.matplotlib_save = None
        self.needs_random = False
        self.needs_locale = False
        self.needs_gettext = False
        self.needs_platform = False
        self.needs_socket = False
        self.needs_concurrent = False
        self.needs_threading = False
        self.needs_queue = False
        self.needs_io = False
        self.needs_zipfile = False
        self.needs_tarfile = False
        self.needs_sqlite3 = False
        self.needs_os = False
        self.needs_shutil = False
        self.needs_tempfile = False
        self.needs_glob = False
        self.needs_ast = False
        self.needs_doctest = False
        self.needs_tokenize = False
        self.needs_unittest = False
        self.needs_warnings = False
        self.needs_traceback = False
        self.needs_dis = False
        self.needs_keyword = False
        self.needs_inspect = False
        self.needs_contextlib = False
        self.needs_logging = False
        self.needs_argparse = False
        self.needs_sys = False
        self.needs_codecs = False
        self.needs_re = False
        self.needs_html = False
        self.needs_vobject = False
        self.needs_icalendar = False
        self.needs_feedparser = False
        self.needs_frontmatter = False
        self.needs_pdfplumber = False
        self.needs_pdfminer = False
        self.needs_xlrd = False
        self.needs_xlsxwriter = False
        self.needs_odf = False
        self.needs_pptx = False
        self.needs_docx = False
        self.needs_xlwt = False
        self.needs_openpyxl = False
        self.needs_fpdf = False
        self.needs_reportlab = False
        self.needs_pypdf = False
        self.needs_drawsvg = False
        self.needs_cairosvg = False
        self.needs_tifffile = False
        self.needs_segno = False
        self.needs_svgpathtools = False
        self.needs_fonttools = False
        self.needs_pypng = False
        self.needs_docutils = False
        self.needs_imageio = False
        self.needs_imageio_ffmpeg = False
        self.needs_svgwrite = False
        self.needs_qrcode = False
        self.needs_barcode = False
        self.needs_pillow = False
        self.needs_jinja2 = False
        self.needs_pygments = False
        self.needs_mako = False
        self.needs_markdown_it = False
        self.needs_mistune = False
        self.needs_cssselect2 = False
        self.needs_html2text = False
        self.needs_bsdiff4 = False
        self.needs_parsimonious = False
        self.needs_parsy = False
        self.needs_pycparser = False
        self.needs_sqlparse = False
        self.needs_sqlglot = False
        self.needs_dotenv = False
        self.needs_numpy = False
        self.needs_scipy = False
        self.needs_pandas = False
        self.needs_polars = False
        self.needs_pyarrow = False
        self.needs_duckdb = False
        self.needs_numexpr = False
        self.needs_bottleneck = False
        self.needs_numba = False
        self.needs_llvmlite = False
        self.needs_sympy = False
        self.needs_mpmath = False
        self.needs_sklearn = False
        self.needs_statsmodels = False
        self.needs_skimage = False
        self.needs_cv2 = False
        self.needs_networkx = False
        self.needs_igraph = False
        self.needs_rustworkx = False
        self.needs_anytree = False
        self.needs_treelib = False
        self.needs_xarray = False
        self.needs_einops = False
        self.needs_opt_einsum = False
        self.treelib_constructors=set()
        self.treelib_mutators=set()
        self.treelib_mutation_count=0
        self.anytree_constructors=set()
        self.rustworkx_constructors=set()
        self.rustworkx_mutators=set()
        self.rustworkx_mutation_count=0
        self.networkx_constructors=set()
        self.networkx_edges=set()
        self.networkx_edge_count=0
        self.mpmath_dps: int | None = None
        self.sympy_symbol_call: ast.Call | None = None
        self.numba_functions: set[str] = set()
        self.needs_pyparsing = False
        self.needs_lark = False
        self.needs_markdownify = False
        self.needs_markdown = False
        self.needs_markupsafe = False
        self.needs_html5lib = False
        self.needs_cssselect = False
        self.needs_chess = False
        self.needs_striprtf = False
        self.needs_lxml = False
        self.needs_soupsieve = False
        self.needs_xml = False
        self.needs_defusedxml = False
        self.needs_email = False
        self.needs_urllib = False
        self.needs_http = False
        self.needs_date = False
        self.needs_munch = False
        self.needs_addict = False
        self.needs_pendulum = False
        self.needs_dateparser = False
        self.needs_yaml_scalar = False
        self.needs_ruamel = False
        self.needs_parsedatetime = False
        self.needs_isodate = False
        self.needs_iso8601 = False
        self.needs_pytz = False
        self.needs_holidays = False
        self.needs_tzdata = False
        self.needs_arrow = False
        self.needs_six = False
        self.needs_boltons = False
        self.needs_more_itertools = False
        self.needs_toolz = False
        self.needs_cachetools = False
        self.needs_colorlog = False
        self.needs_typer = False
        self.typer_app: str | None = None
        self.typer_callback: str | None = None
        self.typer_invocation: ast.Call | None = None
        self.needs_wrapt = False
        self.needs_structlog = False
        self.needs_tqdm = False
        self.needs_loguru = False
        self.needs_click = False
        self.needs_rich = False
        self.needs_termcolor = False
        self.needs_tabulate = False
        self.needs_babel = False
        self.needs_humanize = False
        self.needs_inflection = False
        self.needs_inflect = False
        self.needs_slugify = False
        self.needs_text_unidecode = False
        self.needs_unidecode = False
        self.needs_wcwidth = False
        self.needs_emoji = False
        self.needs_chardet = False
        self.needs_charset_normalizer = False
        self.needs_idna = False
        self.needs_yarl = False
        self.needs_multidict = False
        self.needs_frozendict = False
        self.needs_immutables = False
        self.needs_rpds = False
        self.needs_bidict = False
        self.needs_pyrsistent = False
        self.needs_frozenlist = False
        self.needs_sorted = False
        self.needs_dateutil = False
        self.needs_calendar = False
        self.needs_time = False
        self.needs_zoneinfo = False
        self.needs_uuid = False
        self.needs_ipaddress = False
        self.needs_pathlib = False
        self.needs_posixpath = False
        self.needs_ntpath = False
        self.needs_ntpath_pair = False
        self.needs_graphlib = False
        self.needs_colorsys = False
        self.needs_toml = False
        self.needs_tomlkit = False
        self.needs_ujson = False
        self.needs_json5 = False
        self.needs_cbor2 = False
        self.needs_jsonschema = False
        self.needs_jmespath = False
        self.needs_xmltodict = False
        self.needs_bs4 = False
        self.needs_webencodings = False
        self.needs_tinycss2 = False
        self.needs_jsonpointer = False
        self.needs_referencing = False
        self.needs_fastjsonschema = False
        self.needs_jsonpickle = False
        self.needs_jsonpatch = False
        self.needs_msgpack = False
        self.needs_tomli_w = False
        self.needs_config = False
        self.needs_shlex = False
        self.needs_fnmatch = False
        self.needs_struct = False
        self.used_byte_codecs: set[str] = set()
        self.needs_json = False
        self.needs_msgspec = False
        self.needs_orjson = False
        self.needs_simplejson_loads = False
        self.needs_pprint = False
        self.needs_a1 = False
        self.functions: dict[str, Function] = {}
        self.async_functions: dict[str, Function] = {}
        # (module, None) binds the module; (module, member) binds one symbol.
        self.imports: dict[str, tuple[str, str | None]] = {}
        self.enums: dict[str, dict[str, str]] = {}
        self.records: dict[str, RecordType] = {}
        self.pydantic_models: dict[str, PydanticModelType] = {}
        self.enum_constants: list[str] = []
        self.main_builtin_stores: set[str] = set()

    @staticmethod
    def builtin_stores(body: list[ast.stmt]) -> set[str]:
        # complex and isinstance could be ordinary variables in older versions;
        # a replacement module __builtins__ also makes builtin lookup ambiguous.
        return {n.id for stmt in body for n in ast.walk(stmt) if isinstance(n, ast.Name)
                and n.id in {"complex", "bytes", "isinstance", "tuple", "ValueError", "UserWarning", "__builtins__", "__annotations__", "list", "int"} and isinstance(n.ctx, ast.Store)}

    def shadowed_builtin(self, name: str, scope: Scope) -> bool:
        return (name in self.imports or name in scope.variables or name in scope.builtin_stores
                or bool(scope.signature and name in self.main_builtin_stores))

    def typingext_guard(self, node: ast.AST, scope: Scope, names: tuple[str, ...]) -> None:
        # Only the new adapter uses this conservative lexical guard. Later
        # local/global assignments and replacement builtins are rejected; the
        # compiler must not erase a potentially dynamic generic expression.
        for name in (*names, "__builtins__"):
            if (self.declared(name) or name in scope.variables or name in scope.builtin_stores
                    or name in self.main_builtin_stores):
                self.error(node, f"typing_extensions requires unshadowed builtin {name!r}")

    def position(self, node: ast.AST) -> tuple[int, int]:
        line = getattr(node, "lineno", 1)
        offset = getattr(node, "col_offset", 0)
        prefix = self.source_lines[line - 1].encode("utf-8")[:offset]
        return line, len(prefix.decode("utf-8", "ignore")) + 1

    def location(self, node: ast.AST) -> str:
        line, column = self.position(node)
        return f"({line}, {column})"

    def error(self, node: ast.AST, reason: str) -> None:
        line, column = self.position(node)
        raise TranslationError(str(self.source_path), line, column, reason)

    def ident(self, tag: str, source_name: str = "") -> str:
        self.serial += 1
        tail = re.sub(r"[^a-zA-Z0-9_]", "_", source_name).strip("_").lower()
        return f"py_{tag}_{self.serial}" + (f"_{tail}" if tail else "")

    def declared(self, name: str) -> bool:
        return name == self.typer_app or name in self.functions or name in self.async_functions or name in self.imports or name in self.enums or name in self.records or name in self.pydantic_models

    def check_bindable(self, node: ast.AST, name: str) -> None:
        if self.declared(name) or name in INTRINSICS or name == "__debug__":
            self.error(node, f"{name!r} is reserved or already declared in this subset")

    def require(self, value: Value, want: Kind, node: ast.AST) -> str:
        if value.kind != want:
            self.error(node, f"expected {want.py}, got {value.kind.py}")
        return value.text

    def hint(self, node: ast.AST | None, owner: ast.AST, *, allow_none: bool = False) -> Type:
        if isinstance(node, ast.Name) and node.id == "bytes":
            if self.declared("bytes") or self.declared("__builtins__") or "bytes" in self.main_builtin_stores or "__builtins__" in self.main_builtin_stores:
                self.error(node, "a shadowed bytes annotation is not supported")
            self.needs_bytes = True
            return Type.BYTES
        if isinstance(node, ast.Name) and node.id in HINTS:
            return HINTS[node.id]
        if allow_none and isinstance(node, ast.Constant) and node.value is None:
            return Type.NONE
        options = "int, float, complex, bool or str, or bytes" + (" (or None as a return type)" if allow_none else "")
        self.error(node if node is not None else owner, f"expected a type annotation: {options}")
        raise AssertionError("unreachable")

    def validate_module(self, node: ast.AST, name: str) -> ModuleAdapter:
        adapter = MODULES.get(name)
        if adapter is None:
            available = ", ".join(sorted(MODULES))
            self.error(node, f"unsupported import {name!r}; available adapters: {available}")
        return adapter

    def register_import(self, node: ast.Import | ast.ImportFrom, *, after_code: bool) -> None:
        bindings = []
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in ("qrcode.util","qrcode.constants"):
                    bindings.append((alias,("qrcode","<util>" if alias.name.endswith(".util") else "<constants>") if alias.asname else ("qrcode",None)))
                    continue
                if alias.name == "importlib.resources":
                    # Context-only bindings; these never expose a general importlib adapter.
                    bindings.append((alias, ("tzdata", "<resources>" if alias.asname else "<importlib>")))
                    continue
                if alias.name == "msgspec":
                    bindings.append((alias, MSGSPEC_PACKAGE))
                    continue
                if alias.name == "msgspec.json":
                    bindings.append((alias, ("msgspec", None) if alias.asname else MSGSPEC_PACKAGE))
                    continue
                if alias.name == RUAMEL_IMPORT:
                    bindings.append((alias, (RUAMEL_IMPORT, None) if alias.asname else RUAMEL_PACKAGE))
                    continue
                if alias.name == "ruamel":
                    self.error(alias, "import the supported ruamel.yaml module explicitly")
                if alias.name == BABEL_IMPORT:
                    bindings.append((alias, ("babel", None) if alias.asname else BABEL_PACKAGE))
                    continue
                if alias.name == "babel":
                    self.error(alias, "import the supported babel.numbers module explicitly")
                if alias.name == BOLTONS_IMPORT:
                    bindings.append((alias, ("boltons", None) if alias.asname else BOLTONS_PACKAGE))
                    continue
                if alias.name == "boltons":
                    self.error(alias, "import the supported boltons.iterutils module explicitly")
                if alias.name == RICH_IMPORT:
                    bindings.append((alias, ("rich", None) if alias.asname else RICH_PACKAGE))
                    continue
                if alias.name == "rich":
                    self.error(alias, "import the supported rich.text module explicitly")
                if alias.name == MATPLOTLIB_IMPORT:
                    bindings.append((alias, ("matplotlib", None) if alias.asname else MATPLOTLIB_PACKAGE))
                    continue
                if alias.name == "matplotlib":
                    self.error(alias, f"import the supported {MATPLOTLIB_IMPORT} module explicitly")
                if alias.name == DATEUTIL_IMPORT:
                    bindings.append((alias, ("dateutil", None) if alias.asname else DATEUTIL_PACKAGE))
                    continue
                if alias.name == "dateutil":
                    self.error(alias, f"import the supported {DATEUTIL_IMPORT} module explicitly")
                if alias.name == PACKAGING_IMPORT:
                    bindings.append((alias, ("packaging", None) if alias.asname else PACKAGING_PACKAGE))
                    continue
                if alias.name == "packaging":
                    self.error(alias, "import the supported packaging.version module explicitly")
                if alias.name == CONCURRENT_IMPORT:
                    bindings.append((alias, ("concurrent", None) if alias.asname else CONCURRENT_PACKAGE))
                    continue
                if alias.name == "concurrent":
                    self.error(alias, f"import the supported {CONCURRENT_IMPORT} module explicitly")
                if alias.name == MAKO_IMPORT:
                    bindings.append((alias, ("mako", None) if alias.asname else MAKO_PACKAGE))
                    continue
                if alias.name == "mako":
                    self.error(alias, "import the supported mako.template module explicitly")
                if alias.name == DEFUSEDXML_IMPORT:
                    bindings.append((alias, ("defusedxml", None) if alias.asname else DEFUSEDXML_PACKAGE))
                    continue
                if alias.name == "defusedxml":
                    self.error(alias, f"import the supported {DEFUSEDXML_IMPORT} module explicitly")
                if alias.name == PIL_IMAGE_IMPORT:
                    bindings.append((alias, ("PIL", None) if alias.asname else PIL_PACKAGE))
                    continue
                if alias.name == "PIL":
                    self.error(alias, "import the supported PIL.Image module explicitly")
                if alias.name == IMAGEIO_IMPORT or alias.name=="imageio":
                    bindings.append((alias,("imageio",None) if alias.name==IMAGEIO_IMPORT and alias.asname else IMAGEIO_PACKAGE))
                    continue
                if alias.name=="skimage":
                    self.error(alias,"import explicit skimage.color module")
                if alias.name=="skimage.color":
                    bindings.append((alias,("skimage","<color>" if alias.asname else "<root>")))
                    continue
                if alias.name in ("statsmodels","statsmodels.stats","statsmodels.api"):
                    self.error(alias,"import explicit statsmodels.stats.weightstats module")
                if alias.name=="statsmodels.stats.weightstats":
                    bindings.append((alias,("statsmodels","<weightstats>" if alias.asname else "<root>")))
                    continue
                if alias.name=="sklearn":
                    self.error(alias,"import explicit sklearn.preprocessing module")
                if alias.name=="sklearn.preprocessing":
                    bindings.append((alias,("sklearn","<preprocessing>" if alias.asname else "<root>")))
                    continue
                if alias.name=="llvmlite":
                    self.error(alias,"import explicit llvmlite.ir module")
                if alias.name=="llvmlite.ir":
                    bindings.append((alias,("llvmlite","<ir>" if alias.asname else "<root>")))
                    continue
                if alias.name in ("scipy","scipy.special"):
                    bindings.append((alias,("scipy","<special>" if alias.name=="scipy.special" and alias.asname else "<root>")))
                    continue
                if alias.name == REPORTLAB_IMPORT:
                    bindings.append((alias,("reportlab",None) if alias.asname else REPORTLAB_PACKAGE))
                    continue
                if alias.name == "reportlab":
                    self.error(alias,"import the supported reportlab.pdfgen.canvas module explicitly")
                if alias.name == FONTTOOLS_IMPORT:
                    bindings.append((alias, ("fontTools", None) if alias.asname else FONTTOOLS_PACKAGE))
                    continue
                if alias.name == "fontTools":
                    self.error(alias, "import the supported fontTools.ttLib module explicitly")
                if alias.name == PDFMINER_IMPORT:
                    bindings.append((alias, ("pdfminer", None) if alias.asname else PDFMINER_PACKAGE))
                    continue
                if alias.name == "pdfminer":
                    self.error(alias, "import the supported pdfminer.high_level module explicitly")
                if alias.name == DOCUTILS_IMPORT:
                    bindings.append((alias, ("docutils", None) if alias.asname else DOCUTILS_PACKAGE))
                    continue
                if alias.name == "docutils":
                    self.error(alias, "import the supported docutils.core module explicitly")
                if alias.name == STRIPRTF_IMPORT:
                    bindings.append((alias, ("striprtf", None) if alias.asname else STRIPRTF_PACKAGE))
                    continue
                if alias.name == "striprtf":
                    self.error(alias, "import the supported striprtf.striprtf module explicitly")
                if alias.name == LXML_IMPORT:
                    bindings.append((alias, ("lxml", None) if alias.asname else LXML_PACKAGE))
                    continue
                if alias.name == "lxml":
                    self.error(alias, "import the supported lxml.etree module explicitly")
                if alias.name == XML_IMPORT:
                    bindings.append((alias, ("xml", None) if alias.asname else XML_PACKAGE))
                    continue
                if alias.name == EMAIL_IMPORT:
                    bindings.append((alias, ("email", None) if alias.asname else EMAIL_PACKAGE))
                    continue
                if alias.name == URLLIB_IMPORT:
                    bindings.append((alias, ("urllib", None) if alias.asname else URLLIB_PACKAGE))
                    continue
                if alias.name == "odf":
                    self.error(alias,"use explicit from odf.opendocument import OpenDocumentText and from odf.text import P")
                if alias.name == "xml":
                    self.error(alias, f"import the supported {XML_IMPORT} module explicitly")
                if alias.name == "email":
                    self.error(alias, f"import the supported {EMAIL_IMPORT} module explicitly")
                if alias.name == "urllib":
                    self.error(alias, f"import the supported {URLLIB_IMPORT} module explicitly")
                self.validate_module(alias, alias.name)
                bindings.append((alias, (alias.name, None)))
        else:
            module = "." * node.level + (node.module or "")
            if module == "qrcode":
                for alias in node.names:
                    if alias.name in ("util","constants"):
                        bindings.append((alias,("qrcode","<"+alias.name+">")))
                    elif alias.name in ("QRCode","ERROR_CORRECT_L"):
                        bindings.append((alias,("qrcode",alias.name)))
                    else:
                        self.error(alias,"qrcode exposes only QRCode, ERROR_CORRECT_L, util and constants")
            elif module in ("odf.opendocument","odf.text","odf"):
                expected={"odf.opendocument":"OpenDocumentText","odf.text":"P"}.get(module)
                for alias in node.names:
                    if alias.name!=expected:self.error(alias,"odf requires explicit OpenDocumentText or P submodule import")
                    bindings.append((alias,("odf",alias.name)))
            elif module in ("skimage","skimage.color"):
                for alias in node.names:
                    if module=="skimage" and alias.name=="color":bindings.append((alias,("skimage","<color>")))
                    elif module=="skimage.color" and alias.name=="rgb2gray":bindings.append((alias,("skimage","rgb2gray")))
                    else:self.error(alias,"skimage exposes only color.rgb2gray")
            elif module in ("statsmodels","statsmodels.stats","statsmodels.stats.weightstats"):
                for alias in node.names:
                    if module=="statsmodels.stats" and alias.name=="weightstats":bindings.append((alias,("statsmodels","<weightstats>")))
                    elif module=="statsmodels.stats.weightstats" and alias.name=="DescrStatsW":bindings.append((alias,("statsmodels","DescrStatsW")))
                    else:self.error(alias,"statsmodels exposes only stats.weightstats.DescrStatsW")
            elif module in ("sklearn","sklearn.preprocessing"):
                for alias in node.names:
                    if module=="sklearn" and alias.name=="preprocessing":bindings.append((alias,("sklearn","<preprocessing>")))
                    elif module=="sklearn.preprocessing" and alias.name=="StandardScaler":bindings.append((alias,("sklearn","StandardScaler")))
                    else:self.error(alias,"sklearn exposes only preprocessing.StandardScaler")
            elif module=="mpmath":
                for alias in node.names:
                    if alias.name=="mp":bindings.append((alias,("mpmath","<mp>")))
                    elif alias.name in ("mpf","sqrt"):bindings.append((alias,("mpmath",alias.name)))
                    else:self.error(alias,"mpmath exposes only mp, mpf, and sqrt")
            elif module in ("llvmlite","llvmlite.ir"):
                for alias in node.names:
                    if module=="llvmlite" and alias.name=="ir":bindings.append((alias,("llvmlite","<ir>")))
                    elif module=="llvmlite.ir" and alias.name=="IntType":bindings.append((alias,("llvmlite","IntType")))
                    else:self.error(alias,"llvmlite exposes only ir.IntType")
            elif module in ("scipy","scipy.special"):
                for alias in node.names:
                    if module=="scipy" and alias.name=="special":bindings.append((alias,("scipy","<special>")))
                    elif module=="scipy.special" and alias.name=="expit":bindings.append((alias,("scipy","expit")))
                    else:self.error(alias,"scipy exposes only special.expit")
            elif module in ("pycparser","pycparser.c_parser"):
                for alias in node.names:
                    if alias.name=="CParser":
                        bindings.append((alias,("pycparser","CParser")))
                    elif module=="pycparser" and alias.name=="c_parser":
                        bindings.append((alias,("pycparser","<c_parser>")))
                    else:self.error(alias,"pycparser exposes only CParser and c_parser")
            elif module == "parsimonious.grammar":
                for alias in node.names:
                    if alias.name!="Grammar":self.error(alias,"parsimonious.grammar exposes only Grammar")
                    bindings.append((alias,("parsimonious","Grammar")))
            elif module == "qrcode.util":
                for alias in node.names:
                    if alias.name not in ("QRData","MODE_8BIT_BYTE"):
                        self.error(alias,"qrcode.util exposes only QRData and MODE_8BIT_BYTE")
                    bindings.append((alias,("qrcode","<"+alias.name+">")))
            elif module == "qrcode.constants":
                for alias in node.names:
                    if alias.name!="ERROR_CORRECT_L":
                        self.error(alias,"qrcode.constants exposes only ERROR_CORRECT_L")
                    bindings.append((alias,("qrcode","ERROR_CORRECT_L")))
            elif module == "importlib":
                for alias in node.names:
                    if alias.name != "resources":
                        self.error(alias, "importlib supports only resources for the tzdata UTC subset")
                    bindings.append((alias, ("tzdata", "<resources>")))
            elif module == "pygments.lexers":
                for alias in node.names:
                    if alias.name != "PythonLexer":
                        self.error(alias,"pygments.lexers exposes only PythonLexer")
                    bindings.append((alias,("pygments","<PythonLexer>")))
            elif module == "importlib.resources":
                for alias in node.names:
                    if alias.name != "files":
                        self.error(alias, "importlib.resources supports only files for the tzdata UTC subset")
                    bindings.append((alias, ("tzdata", "<files>")))
            elif module == "loguru":
                for alias in node.names:
                    if alias.name != "logger":
                        self.error(alias, "loguru exposes only the logger singleton in this subset")
                    bindings.append((alias, ("loguru", "logger")))
            elif module == "msgspec":
                for alias in node.names:
                    if alias.name != "json":
                        self.error(alias, "msgspec exposes only the json module in this subset")
                    bindings.append((alias, ("msgspec", None)))
            elif module == "msgspec.json":
                for alias in node.names:
                    if alias.name not in ("encode", "decode"):
                        self.error(alias, "msgspec.json exposes only encode and decode in this subset")
                    bindings.append((alias, ("msgspec", alias.name)))
            elif module == "ruamel":
                for alias in node.names:
                    if alias.name != "yaml":
                        self.error(alias, "ruamel exposes only the yaml module in this subset")
                    bindings.append((alias, (RUAMEL_IMPORT, None)))
            elif module == "babel":
                for alias in node.names:
                    if alias.name != "numbers":
                        self.error(alias, "babel exposes only the numbers module in this subset")
                    bindings.append((alias, ("babel", None)))
            elif module == "boltons":
                for alias in node.names:
                    if alias.name != "iterutils":
                        self.error(alias, "boltons exposes only the iterutils module in this subset")
                    bindings.append((alias, ("boltons", None)))
            elif module == "rich":
                for alias in node.names:
                    if alias.name != "text":
                        self.error(alias, "rich exposes only the text module in this subset")
                    bindings.append((alias, ("rich", None)))
            elif module == "matplotlib":
                for alias in node.names:
                    if alias.name != "pyplot":
                        self.error(alias, "matplotlib exposes only the pyplot module in this subset")
                    bindings.append((alias, ("matplotlib", None)))
            elif module == "dateutil":
                for alias in node.names:
                    if alias.name != "relativedelta":
                        self.error(alias, "dateutil exposes only the relativedelta module in this subset")
                    bindings.append((alias, ("dateutil", None)))
            elif module == "packaging":
                for alias in node.names:
                    if alias.name != "version":
                        self.error(alias, "packaging exposes only the version module in this subset")
                    bindings.append((alias, ("packaging", None)))
            elif module == "concurrent":
                for alias in node.names:
                    if alias.name != "futures":
                        self.error(alias, "concurrent exposes only the futures module in this subset")
                    bindings.append((alias, ("concurrent", None)))
            elif module == "mako":
                for alias in node.names:
                    if alias.name != "template":
                        self.error(alias,"mako exposes only the template module in this subset")
                    bindings.append((alias,("mako",None)))
            elif module == "defusedxml":
                for alias in node.names:
                    if alias.name != "ElementTree":
                        self.error(alias, "defusedxml exposes only the ElementTree module in this subset")
                    bindings.append((alias, ("defusedxml", None)))
            elif module == "PIL":
                for alias in node.names:
                    if alias.name != "Image":
                        self.error(alias,"PIL exposes only Image in this subset")
                    bindings.append((alias,("PIL",None)))
            elif module == "PIL.Image":
                self.error(node,"import PIL.Image as a module, not individual members")
            elif module == "imageio":
                for alias in node.names:
                    if alias.name!="v3":
                        self.error(alias,"imageio exposes only v3 in this subset")
                    bindings.append((alias,("imageio",None)))
            elif module == "reportlab.pdfgen":
                for alias in node.names:
                    if alias.name!="canvas":self.error(alias,"reportlab.pdfgen exposes only canvas module")
                    bindings.append((alias,("reportlab",None)))
            elif module == "fontTools":
                for alias in node.names:
                    if alias.name != "ttLib":
                        self.error(alias, "fontTools exposes only ttLib in this subset")
                    bindings.append((alias, ("fontTools", None)))
            elif module == "pdfminer":
                for alias in node.names:
                    if alias.name != "high_level":
                        self.error(alias, "pdfminer exposes only high_level in this subset")
                    bindings.append((alias, ("pdfminer", None)))
            elif module == "docutils":
                for alias in node.names:
                    if alias.name != "core":
                        self.error(alias, "docutils exposes only the core module in this subset")
                    bindings.append((alias, ("docutils", None)))
            elif module == "striprtf":
                for alias in node.names:
                    if alias.name != "striprtf":
                        self.error(alias, "striprtf exposes only the striprtf submodule in this subset")
                    bindings.append((alias, ("striprtf", None)))
            elif module == "lxml":
                for alias in node.names:
                    if alias.name != "etree":
                        self.error(alias, "lxml exposes only the etree module in this subset")
                    bindings.append((alias, ("lxml", None)))
            elif module == "xml.etree":
                for alias in node.names:
                    if alias.name != "ElementTree":
                        self.error(alias, "xml.etree exposes only the ElementTree module in this subset")
                    bindings.append((alias, ("xml", None)))
            elif module == "email":
                for alias in node.names:
                    if alias.name != "utils":
                        self.error(alias, "email exposes only the utils module in this subset")
                    bindings.append((alias, ("email", None)))
            elif module == "urllib":
                for alias in node.names:
                    if alias.name != "parse":
                        self.error(alias, "urllib exposes only the parse module in this subset")
                    bindings.append((alias, ("urllib", None)))
            elif module == "colorama":
                for alias in node.names:
                    if alias.name not in COLORAMA_CODES:
                        self.error(alias, "colorama exposes only Fore, Back and Style namespaces")
                    bindings.append((alias, (module, alias.name)))
            elif module == "datetime":
                for alias in node.names:
                    if alias.name != "date" and alias.name not in EMAIL_DATETIME_INPUTS:
                        self.error(alias, "datetime exposes only date and the email.utils.format_datetime constructor and UTC markers")
                    bindings.append((alias, (module, alias.name)))
            else:
                if module == "xml":
                    self.error(node, f"import from the supported {XML_IMPORT} module explicitly")
                canonical = {REPORTLAB_IMPORT:"reportlab", IMAGEIO_IMPORT:"imageio", MAKO_IMPORT: "mako", DEFUSEDXML_IMPORT: "defusedxml", FONTTOOLS_IMPORT: "fontTools", PDFMINER_IMPORT: "pdfminer", DOCUTILS_IMPORT: "docutils", STRIPRTF_IMPORT: "striprtf", LXML_IMPORT: "lxml", XML_IMPORT: "xml", EMAIL_IMPORT: "email", URLLIB_IMPORT: "urllib", CONCURRENT_IMPORT: "concurrent", MATPLOTLIB_IMPORT: "matplotlib", RICH_IMPORT: "rich", BOLTONS_IMPORT: "boltons", BABEL_IMPORT: "babel", PACKAGING_IMPORT: "packaging", DATEUTIL_IMPORT: "dateutil"}.get(module, module)
                adapter = self.validate_module(node, canonical)
                for alias in node.names:
                    if (alias.name not in adapter.constants and alias.name not in adapter.functions
                            and alias.name not in adapter.class_bases and alias.name not in adapter.decorators
                            and alias.name not in adapter.classinfo):
                        self.error(alias, f"unsupported {module} member {alias.name!r}")
                    bindings.append((alias, (canonical, alias.name)))
        if after_code:
            self.error(node, "place imports before executable statements")
        for alias, binding in bindings:
            name = binding[0] if binding in (REPORTLAB_PACKAGE, PDFMINER_PACKAGE, FONTTOOLS_PACKAGE, PIL_PACKAGE, MAKO_PACKAGE, DEFUSEDXML_PACKAGE, DOCUTILS_PACKAGE, STRIPRTF_PACKAGE, LXML_PACKAGE, XML_PACKAGE, EMAIL_PACKAGE, URLLIB_PACKAGE, CONCURRENT_PACKAGE, MATPLOTLIB_PACKAGE, RICH_PACKAGE, BOLTONS_PACKAGE, BABEL_PACKAGE, PACKAGING_PACKAGE, DATEUTIL_PACKAGE) else alias.asname or alias.name
            if binding==IMAGEIO_PACKAGE:
                name=alias.asname or "imageio"
            if binding==("qrcode",None) and alias.name in ("qrcode.util","qrcode.constants"):
                name="qrcode"
            if binding == MSGSPEC_PACKAGE and alias.name == "msgspec.json":
                name = "msgspec"
            if binding == RUAMEL_PACKAGE:
                name = "ruamel"
            if binding == ("tzdata", "<importlib>"):
                name = "importlib"
            if binding[0] == "toml" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "toml imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "tomli" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "tomli imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "tomli_w" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "tomli_w imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "tomlkit" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "tomlkit imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "simplejson" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "simplejson imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "orjson" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "orjson imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "jsonpatch" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "jsonpatch imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "jsonpickle" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "jsonpickle imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "fastjsonschema" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "fastjsonschema imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "referencing" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "referencing imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "rpds" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "rpds imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "jsonpointer" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "jsonpointer imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "soupsieve" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "soupsieve imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "tinycss2" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "tinycss2 imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "webencodings" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "webencodings imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "bs4" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "bs4 imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "xmltodict" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "xmltodict imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "defusedxml" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "defusedxml imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "cssselect" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "cssselect imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "markupsafe" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "markupsafe imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "markdown" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "markdown imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "mistune" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "mistune imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "mako" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "mako imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "pygments" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "pygments imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "PIL" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "PIL imports need a public ASCII name not shadowing builtins")
            if binding[0] == "barcode" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"barcode imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "qrcode" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"qrcode imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "svgwrite" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"svgwrite imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "imageio_ffmpeg" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"imageio_ffmpeg imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "imageio" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"imageio imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "html2text" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"html2text imports need a public ASCII name not shadowing builtins")
            if binding[0] == "bsdiff4" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"bsdiff4 imports need a public ASCII name not shadowing builtins")
            if binding==("llvmlite","<root>") and alias.name=="llvmlite.ir" and not alias.asname:
                name="llvmlite"
            if binding==("skimage","<root>") and alias.name=="skimage.color" and not alias.asname:
                name="skimage"
            if binding[0] == "opt_einsum" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"opt_einsum imports need a public ASCII name not shadowing builtins")
            if binding[0] == "einops" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"einops imports need a public ASCII name not shadowing builtins")
            if binding[0] == "xarray" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"xarray imports need a public ASCII name not shadowing builtins")
            if binding[0] == "treelib" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"treelib imports need a public ASCII name not shadowing builtins")
            if binding[0] == "anytree" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"anytree imports need a public ASCII name not shadowing builtins")
            if binding[0] == "rustworkx" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"rustworkx imports need a public ASCII name not shadowing builtins")
            if binding[0] == "igraph" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"igraph imports need a public ASCII name not shadowing builtins")
            if binding[0] == "networkx" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"networkx imports need a public ASCII name not shadowing builtins")
            if binding[0] == "cv2" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"cv2 imports need a public ASCII name not shadowing builtins")
            if binding[0] == "skimage" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"skimage imports need a public ASCII name not shadowing builtins")
            if binding==("statsmodels","<root>") and alias.name=="statsmodels.stats.weightstats" and not alias.asname:
                name="statsmodels"
            if binding[0] == "statsmodels" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"statsmodels imports need a public ASCII name not shadowing builtins")
            if binding==("sklearn","<root>") and alias.name=="sklearn.preprocessing" and not alias.asname:
                name="sklearn"
            if binding[0] == "sklearn" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"sklearn imports need a public ASCII name not shadowing builtins")
            if binding[0] == "mpmath" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"mpmath imports need a public ASCII name not shadowing builtins")
            if binding[0] == "sympy" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"sympy imports need a public ASCII name not shadowing builtins")
            if binding[0] == "llvmlite" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"llvmlite imports need a public ASCII name not shadowing builtins")
            if binding==("scipy","<root>") and alias.name=="scipy.special" and not alias.asname:
                name="scipy"
            if binding[0] == "scipy" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"scipy imports need a public ASCII name not shadowing builtins")
            if binding[0] == "bottleneck" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"bottleneck imports need a public ASCII name not shadowing builtins")
            if binding[0] == "numba" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"numba imports need a public ASCII name not shadowing builtins")
            if binding[0] == "numexpr" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"numexpr imports need a public ASCII name not shadowing builtins")
            if binding[0] == "duckdb" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"duckdb imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pyarrow" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"pyarrow imports need a public ASCII name not shadowing builtins")
            if binding[0] == "polars" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"polars imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pandas" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"pandas imports need a public ASCII name not shadowing builtins")
            if binding[0] == "numpy" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"numpy imports need a public ASCII name not shadowing builtins")
            if binding[0] == "dotenv" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"dotenv imports need a public ASCII name not shadowing builtins")
            if binding[0] == "sqlglot" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"sqlglot imports need a public ASCII name not shadowing builtins")
            if binding[0] == "sqlparse" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"sqlparse imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pycparser" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"pycparser imports need a public ASCII name not shadowing builtins")
            if binding[0] == "parsy" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"parsy imports need a public ASCII name not shadowing builtins")
            if binding[0] == "parsimonious" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"parsimonious imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pyparsing" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"pyparsing imports need a public ASCII name not shadowing builtins")
            if binding[0] == "lark" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"lark imports need a public ASCII name not shadowing builtins")
            if binding[0] == "markdownify" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"markdownify imports need a public ASCII name not shadowing builtins")
            if binding[0] == "vobject" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"vobject imports need a public ASCII name not shadowing builtins")
            if binding[0] == "icalendar" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"icalendar imports need a public ASCII name not shadowing builtins")
            if binding[0] == "feedparser" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"feedparser imports need a public ASCII name not shadowing builtins")
            if binding[0] == "frontmatter" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"frontmatter imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pdfplumber" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "pdfplumber imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pdfminer" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "pdfminer imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "xlrd" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"xlrd imports need a public ASCII name not shadowing builtins")
            if binding[0] == "xlsxwriter" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"xlsxwriter imports need a public ASCII name not shadowing builtins")
            if binding[0] == "odf" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"odf imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pptx" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"pptx imports need a public ASCII name not shadowing builtins")
            if binding[0] == "docx" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"docx imports need a public ASCII name not shadowing builtins")
            if binding[0] == "xlwt" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"xlwt imports need a public ASCII name not shadowing builtins")
            if binding[0] == "openpyxl" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"openpyxl imports need a public ASCII name not shadowing builtins")
            if binding[0] == "fpdf" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"fpdf imports need a public ASCII name not shadowing builtins")
            if binding[0] == "reportlab" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"reportlab imports need a public ASCII name not shadowing builtins")
            if binding[0] == "pypdf" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"pypdf imports need a public ASCII name not shadowing builtins")
            if binding[0] == "drawsvg" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"drawsvg imports need a public ASCII name not shadowing builtins")
            if binding[0] == "cairosvg" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"cairosvg imports need a public ASCII name not shadowing builtins")
            if binding[0] == "tifffile" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias,"tifffile imports need a public ASCII name not shadowing builtins")
            if binding[0] == "segno" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "segno imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "svgpathtools" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "svgpathtools imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "fontTools" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "fontTools imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "png" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "png imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "docutils" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "docutils imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "jinja2" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "jinja2 imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "markdown_it" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "markdown_it imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "cssselect2" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "cssselect2 imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "html5lib" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "html5lib imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "chess" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "chess imports need a public ASCII name not shadowing builtins")
            if binding[0] == "striprtf" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "striprtf imports need a public ASCII name not shadowing builtins")
            if binding[0] == "lxml" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "lxml imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "jmespath" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "jmespath imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "jsonschema" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "jsonschema imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "cbor2" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "cbor2 imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "json5" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "json5 imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "ujson" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "ujson imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "msgpack" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "msgpack imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "msgspec" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "msgspec imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "frozenlist" and (not self.public_record_name(name) or name in vars(builtins)):
                self.error(alias, "frozenlist imports need a public ASCII name that does not shadow a builtin")
            if binding[0] == "typing" and (
                    name in vars(builtins) or (name.startswith("__") and name.endswith("__"))):
                # For example, binding __annotations__ would change the behavior
                # of a later annotated assignment even if cast itself is erased.
                self.error(alias, "typing imports cannot shadow builtin or special module names")
            if binding[0] in {"decorator", "tqdm", "structlog", "loguru", "colorlog", "typer", "click", "rich", "termcolor", "colorama", "tabulate", "humanize", "inflection", "inflect", "slugify", "text_unidecode", "unidecode", "wcwidth", "emoji", "chardet", "charset_normalizer", "idna", "matplotlib", "random", "locale", "gettext", "platform", "socket", "concurrent", "asyncio", "threading", "queue", "argparse", "logging", "contextlib", "inspect", "ast", "doctest", "tokenize", "keyword", "dis", "traceback", "unittest", "warnings", "array", "base64", "binascii", "bz2", "calendar", "codecs", "colorsys", "configparser", "copy", "csv", "datetime", "difflib", "email", "fnmatch", "glob", "graphlib", "gzip", "html", "http", "io", "ipaddress", "json", "lzma", "numbers", "ntpath", "os", "pathlib", "posixpath", "pprint", "re", "shlex", "shutil", "sqlite3", "stringprep", "struct", "sys", "tarfile", "tempfile", "textwrap", "time", "tomllib", "unicodedata", "urllib", "uuid", "xml", "zipfile", "zlib", "zoneinfo"} and (name in vars(builtins) or keyword.iskeyword(name)
                    or (name.startswith("__") and name.endswith("__"))):
                self.error(alias, f"{binding[0]} imports cannot use keywords or shadow builtin or special module names")
            if binding[0] in {"pytz_deprecation_shim", "pyrsistent", "six", "wrapt", "boltons", "addict", "babel", "munch", "enum", "dataclasses", "types", "attrs", "cattrs", "pydantic", "annotated_types", "typing_extensions", "platformdirs", "packaging", "dateutil", "more_itertools", "toolz", "cachetools", "sortedcontainers", "bidict", "immutables", "frozendict", "multidict", "yarl", "holidays", "tzdata", "pytz", "iso8601", "arrow", "isodate", "dateparser", "pendulum", "parsedatetime", "yaml", "ruamel.yaml"}:
                allowed_name = self.public_ascii_name if binding[0] == "enum" else self.public_record_name
                if not allowed_name(name) or name in vars(builtins):
                    self.error(alias, f"{binding[0]} imports need a public ASCII name that does not shadow a builtin")
            if self.imports.get(name) == binding:
                continue
            # This one import is the same operation as the reserved builtin.
            if not (name == "abs" and binding == ("operator", "abs") and not self.declared(name)):
                self.check_bindable(alias, name)
            self.imports[name] = binding

    @staticmethod
    def public_ascii_name(name: str) -> bool:
        return re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) is not None

    @classmethod
    def public_record_name(cls, name: str) -> bool:
        # The parser normalizes identifiers (e.g. full-width ｉｆ becomes "if").
        # CPython cannot generate a dataclass initializer with a keyword parameter.
        return cls.public_ascii_name(name) and not keyword.iskeyword(name)

    def register_dataclass(self, node: ast.ClassDef) -> None:
        if node.bases or node.keywords or getattr(node, "type_params", []):
            self.error(node, "this @dataclass accepts no bases, class options or type parameters")
        self.check_bindable(node, node.name)
        if not self.public_record_name(node.name) or node.name in vars(builtins):
            self.error(node, "@dataclass needs a public ASCII class name that does not shadow a builtin")
        fields: dict[str, None] = {}
        for stmt in self.strip_docstring(node.body):
            if (not isinstance(stmt, ast.AnnAssign) or not stmt.simple
                    or not isinstance(stmt.target, ast.Name) or stmt.value is not None
                    or not isinstance(stmt.annotation, ast.Name) or stmt.annotation.id != "int"):
                self.error(stmt, "@dataclass fields must be simple 'field: int' declarations without defaults")
            name = stmt.target.id
            # E.g. mro resolves on the metaclass and may become an inherited
            # default in CPython; don't claim such fields are required.
            if not self.public_record_name(name) or hasattr(type, name):
                self.error(stmt.target, f"unsupported or inherited @dataclass field name {name!r}")
            if name in fields:
                self.error(stmt.target, f"duplicate @dataclass field {name!r}")
            fields[name] = None
        if not fields:
            self.error(node, "@dataclass requires at least one annotated int field")
        self.records[node.name] = RecordType(node.name, tuple(fields), self.ident("schema", node.name).upper())

    def register_attrs(self, node: ast.ClassDef) -> None:
        if node.bases or node.keywords or getattr(node, "type_params", []):
            self.error(node, "this @attrs.define accepts no bases, class options or type parameters")
        self.check_bindable(node, node.name)
        if not self.public_record_name(node.name) or node.name in vars(builtins):
            self.error(node, "@attrs.define needs a public ASCII class name that does not shadow a builtin")
        fields: dict[str, None] = {}
        for stmt in self.strip_docstring(node.body):
            if (not isinstance(stmt, ast.AnnAssign) or not stmt.simple
                    or not isinstance(stmt.target, ast.Name)
                    or not isinstance(stmt.annotation, ast.Name) or stmt.annotation.id != "int"):
                self.error(stmt, "@attrs.define requires annotated int fields, optionally '= field()'")
            name = stmt.target.id
            # A class namespace assignment could shadow a later field() marker
            # or annotation. This deliberately narrow subset excludes such names.
            if (not self.public_record_name(name) or hasattr(type, name)
                    or name in self.imports or name in {"int", "self"}):
                self.error(stmt.target, f"unsupported, inherited or shadowing @attrs.define field name {name!r}")
            if name in fields:
                self.error(stmt.target, f"duplicate @attrs.define field {name!r}")
            if stmt.value is not None:
                call = stmt.value
                if (not isinstance(call, ast.Call) or self.module_member(call.func) != ("attrs", "field")
                        or call.args or call.keywords):
                    self.error(call, "@attrs.define accepts only an imported attrs.field() marker without arguments; no defaults or options")
            fields[name] = None
            if len(fields) > 64:
                self.error(stmt, "@attrs.define supports at most 64 required fields")
        if not fields:
            self.error(node, "@attrs.define requires at least one annotated int field")
        self.records[node.name] = RecordType(node.name, tuple(fields), self.ident("schema", node.name).upper(), "attrs")

    def register_pydantic(self, node: ast.ClassDef) -> None:
        if (len(node.bases) != 1 or self.module_member(node.bases[0]) != ("pydantic", "BaseModel")
                or node.decorator_list or node.keywords or getattr(node, "type_params", [])):
            self.error(node, "pydantic requires a sole imported BaseModel base without options/decorators")
        self.check_bindable(node, node.name)
        if not self.public_record_name(node.name) or node.name in vars(builtins):
            self.error(node, "BaseModel needs a non-builtin public ASCII class name")
        fields: dict[str, Type] = {}
        # Static public members of pinned BaseModel 2.13.4. No runtime import.
        inherited = ('construct', 'copy', 'dict', 'from_orm', 'json', 'model_computed_fields', 'model_config', 'model_construct', 'model_copy', 'model_dump', 'model_dump_json', 'model_extra', 'model_fields', 'model_fields_set', 'model_json_schema', 'model_parametrized_name', 'model_post_init', 'model_rebuild', 'model_validate', 'model_validate_json', 'model_validate_strings', 'parse_file', 'parse_obj', 'parse_raw', 'schema', 'schema_json', 'update_forward_refs', 'validate')
        for stmt in self.strip_docstring(node.body):
            if (not isinstance(stmt, ast.AnnAssign) or not stmt.simple
                    or not isinstance(stmt.target, ast.Name) or stmt.value is not None
                    or not isinstance(stmt.annotation, ast.Name) or stmt.annotation.id not in {"int", "str"}):
                self.error(stmt, "BaseModel requires simple int or str fields, without defaults or options")
            name = stmt.target.id
            if (not self.public_record_name(name) or hasattr(type, name)
                    or name in inherited or name.startswith("model_")
                    or name in self.imports or name in {"int", "str", "self"} or name in fields):
                self.error(stmt.target, f"unsupported, inherited or duplicate BaseModel field {name!r}")
            fields[name] = Type.INT if stmt.annotation.id == "int" else Type.STR
            if len(fields) > 64:
                self.error(stmt, "BaseModel supports at most 64 fields")
        if not fields:
            self.error(node, "BaseModel requires at least one int or str field")
        self.pydantic_models[node.name] = PydanticModelType(node.name, tuple(fields.items()))

    @staticmethod
    def record_schema(record: RecordType) -> str:
        labels = ", ".join(map(rust_string, record.fields))
        return (f"static {record.symbol}: py_rt::IntRecordSchema = py_rt::IntRecordSchema "
                f"{{ name: {rust_string(record.py)}, fields: &[{labels}] }};")

    def register_enum(self, node: ast.ClassDef) -> None:
        if (len(node.bases) != 1
                or self.module_member(node.bases[0]) != ("enum", "IntEnum")
                or node.decorator_list or node.keywords or getattr(node, "type_params", [])):
            self.error(node, "class needs the single imported IntEnum base without decorators or a bare imported @dataclass")
        self.check_bindable(node, node.name)
        if not self.public_ascii_name(node.name) or node.name in vars(builtins):
            self.error(node, "IntEnum needs a public ASCII class name that does not shadow a builtin")
        members: dict[str, str] = {}
        canonical: dict[int, str] = {}
        for stmt in self.strip_docstring(node.body):
            if (not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1
                    or not isinstance(stmt.targets[0], ast.Name)):
                self.error(stmt, "IntEnum body requires one simple member assignment per statement")
            target = stmt.targets[0]
            name = target.id
            if not self.public_ascii_name(name) or name in {"mro", "name", "value"}:
                self.error(target, f"unsupported or reserved IntEnum member name {name!r}")
            if name in members:
                self.error(target, f"duplicate IntEnum member name {name!r}")
            literal = stmt.value
            sign = 1
            if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
                sign = -1 if isinstance(literal.op, ast.USub) else 1
                literal = literal.operand
            if not isinstance(literal, ast.Constant) or type(literal.value) is not int:
                self.error(stmt.value, "IntEnum member requires an integer literal, optionally signed")
            value = sign * literal.value
            if not INT_MIN <= value <= INT_MAX:
                self.error(stmt.value, "IntEnum member is outside the signed 128-bit range")
            if value not in canonical:
                symbol = self.ident("member", name).upper()
                canonical[value] = symbol
                self.enum_constants.append(
                    f"const {symbol}: py_rt::IntEnumMember = py_rt::IntEnumMember "
                    f"{{ name: {rust_string(name)}, value: {value}_i128 }};"
                )
            members[name] = canonical[value]
        if not members:
            self.error(node, "IntEnum requires at least one integer literal member")
        self.enums[node.name] = members

    def register_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.check_bindable(node, node.name)
        is_async = isinstance(node, ast.AsyncFunctionDef)
        if is_async:
            if not any(mod == "asyncio" for mod, _ in self.imports.values()):
                self.error(node, "async def requires an explicit preceding asyncio import")
            if node.name in vars(builtins) or node.name.startswith("__"):
                self.error(node, "async function name must not shadow a builtin or special name")
        args = node.args
        if any(self.module_member(d.func if isinstance(d,ast.Call) else d)==("numba","njit")
               for d in node.decorator_list):
            invalid="numba requires bare @njit on typed two-float function returning first_arg + second_arg"
            if (is_async or len(node.decorator_list)!=1
                    or self.module_member(node.decorator_list[0])!=("numba","njit")
                    or getattr(node,"type_params",[]) or args.posonlyargs or len(args.args)!=2
                    or args.defaults or args.kwonlyargs or args.kw_defaults or args.vararg or args.kwarg
                    or not self.public_record_name(node.name) or node.name in vars(builtins)
                    or len(self.numba_functions)>=16):
                self.error(node,invalid)
            x,y=args.args
            if (x.arg==y.arg or node.name in (x.arg,y.arg)
                    or not all(self.public_record_name(a.arg) and a.arg not in vars(builtins) for a in (x,y))
                    or not all(isinstance(a,ast.Name) and a.id=="float" for a in (x.annotation,y.annotation,node.returns))
                    or self.declared("float") or self.declared("__builtins__")):
                self.error(node,invalid)
            self.check_bindable(x,x.arg);self.check_bindable(y,y.arg)
            if (len(node.body)!=1 or not isinstance(ret:=node.body[0],ast.Return)
                    or not isinstance(op:=ret.value,ast.BinOp) or not isinstance(op.op,ast.Add)
                    or not isinstance(op.left,ast.Name) or op.left.id!=x.arg
                    or not isinstance(op.right,ast.Name) or op.right.id!=y.arg):
                self.error(node,invalid)
            self.needs_numba=True;self.numba_functions.add(node.name)
            self.functions[node.name]=Function(node,self.ident("f",node.name),((x.arg,Type.FLOAT),(y.arg,Type.FLOAT)),Type.FLOAT)
            return
        if node.decorator_list or getattr(node, "type_params", []):
            self.error(node, "decorators and generic functions are not supported")
        if args.defaults or args.kwonlyargs or args.vararg or args.kwarg:
            self.error(node, "functions support only required positional arguments")
        seen: set[str] = set()
        signature = []
        for argument in [*args.posonlyargs, *args.args]:
            if argument.arg in seen or argument.arg == node.name:
                self.error(argument, f"unsupported duplicate or shadowing argument {argument.arg!r}")
            self.check_bindable(argument, argument.arg)
            kind = self.hint(argument.annotation, argument)
            signature.append((argument.arg, kind))
            seen.add(argument.arg)
        result = self.hint(node.returns, node, allow_none=True)
        target = self.async_functions if is_async else self.functions
        target[node.name] = Function(node, self.ident("f", node.name), tuple(signature), result)

    def read_variable(self, name: ast.Name, scope: Scope) -> Value:
        variable = scope.variables.get(name.id)
        if variable is None:
            self.error(name, f"unknown or unsupported name {name.id!r}")
        if (variable.kind in (Type.BYTE_ARRAY, Type.WEAK_ARRAY_REF, Type.WEAK_ARRAY_RESULT)
                and any(mod == "weakref" for mod, _ in self.imports.values())):
            message = (f"UnboundLocalError: cannot access local variable {name.id!r} where it is not associated with a value"
                       if scope.signature else f"NameError: name {name.id!r} is not defined")
            return Value(variable.kind, f"{variable.rust_name}.clone().unwrap_or_else(|| py_rt::fail({self.location(name)}, {rust_string(message)}))")
        return Value(
            variable.kind,
            f"py_rt::read(&{variable.rust_name}, {rust_string(name.id)}, {self.location(name)})",
        )

    def constant(self, node: ast.Constant) -> Value:
        value = node.value
        if type(value) is bool:
            return Value(Type.BOOL, "true" if value else "false")
        if type(value) is int:
            if not (INT_MIN <= value <= INT_MAX):
                self.error(node, "integer literal is outside the supported signed 128-bit range")
            return Value(Type.INT, f"{value}_i128")
        if type(value) is float:
            if not math.isfinite(value):
                self.error(node, "non-finite float literals are not supported")
            return Value(Type.FLOAT, f"{value!r}_f64")
        if type(value) is complex:
            if not (math.isfinite(value.real) and math.isfinite(value.imag)):
                self.error(node, "non-finite complex literals are not supported")
            return Value(Type.COMPLEX, f"py_rt::complex({value.real!r}_f64, "
                         f"{value.imag!r}_f64, {self.location(node)})")
        if type(value) is bytes:
            self.needs_bytes = True
            # One Rust byte-string literal, not a Rust expression per octet.
            escaped = "".join(f"\\x{n:02x}" for n in value)
            return Value(Type.BYTES, f'py_bytes::Bytes::from_slice(b"{escaped}")')
        if type(value) is str:
            if any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                self.error(node, "lone Unicode surrogates cannot be represented in Rust strings")
            return Value(Type.STR, f"String::from({rust_string(value)})")
        if value is None:
            return Value(Type.NONE, "()")
        self.error(node, "this literal type is unsupported")
        raise AssertionError("unreachable")

    def module_member(self, node: ast.AST) -> tuple[str, str] | None:
        if isinstance(node, ast.Name):
            binding = self.imports.get(node.id)
            if binding is not None and binding[1] is not None and binding not in (REPORTLAB_PACKAGE, PDFMINER_PACKAGE, FONTTOOLS_PACKAGE, IMAGEIO_PACKAGE, PIL_PACKAGE, MAKO_PACKAGE, DEFUSEDXML_PACKAGE, DOCUTILS_PACKAGE, STRIPRTF_PACKAGE, LXML_PACKAGE, XML_PACKAGE, EMAIL_PACKAGE, URLLIB_PACKAGE, CONCURRENT_PACKAGE, MATPLOTLIB_PACKAGE, RICH_PACKAGE, BOLTONS_PACKAGE, BABEL_PACKAGE, PACKAGING_PACKAGE, DATEUTIL_PACKAGE, RUAMEL_PACKAGE, MSGSPEC_PACKAGE):
                return binding[0], binding[1]
        elif isinstance(node, ast.Attribute):
            receiver = node.value
            if isinstance(receiver, ast.Name):
                binding = self.imports.get(receiver.id)
                if binding==("skimage","<color>") and node.attr=="rgb2gray":
                    return "skimage","rgb2gray"
                if binding==("statsmodels","<weightstats>") and node.attr=="DescrStatsW":
                    return "statsmodels","DescrStatsW"
                if binding==("sklearn","<preprocessing>") and node.attr=="StandardScaler":
                    return "sklearn","StandardScaler"
                if binding==("llvmlite","<ir>") and node.attr=="IntType":
                    return "llvmlite","IntType"
                if binding==("scipy","<special>") and node.attr=="expit":
                    return "scipy","expit"
                if binding==("pycparser","<c_parser>") and node.attr=="CParser":
                    return "pycparser","CParser"
                if binding==("qrcode","<util>") and node.attr in ("QRData","MODE_8BIT_BYTE"):
                    return "qrcode","<"+node.attr+">"
                if binding==("qrcode","<constants>") and node.attr=="ERROR_CORRECT_L":
                    return "qrcode",node.attr
                if binding is not None and binding[1] is None:
                    return binding[0], node.attr
            elif (isinstance(receiver,ast.Attribute) and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==("qrcode",None)):
                if receiver.attr=="util" and node.attr in ("QRData","MODE_8BIT_BYTE"):
                    return "qrcode","<"+node.attr+">"
                if receiver.attr=="constants" and node.attr=="ERROR_CORRECT_L":
                    return "qrcode",node.attr
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="color"
                    and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==("skimage","<root>")
                    and node.attr=="rgb2gray"):
                return "skimage","rgb2gray"
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="weightstats"
                    and isinstance(receiver.value,ast.Attribute) and receiver.value.attr=="stats"
                    and isinstance(receiver.value.value,ast.Name)
                    and self.imports.get(receiver.value.value.id)==("statsmodels","<root>")
                    and node.attr=="DescrStatsW"):
                return "statsmodels","DescrStatsW"
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="preprocessing"
                    and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==("sklearn","<root>")
                    and node.attr=="StandardScaler"):
                return "sklearn","StandardScaler"
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="ir"
                    and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==("llvmlite","<root>")
                    and node.attr=="IntType"):
                return "llvmlite","IntType"
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="special"
                    and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==("scipy","<root>")
                    and node.attr=="expit"):
                return "scipy","expit"
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="c_parser"
                    and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==("pycparser",None)
                    and node.attr=="CParser"):
                return "pycparser","CParser"
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="canvas"
                    and isinstance(receiver.value,ast.Attribute) and receiver.value.attr=="pdfgen"
                    and isinstance(receiver.value.value,ast.Name)
                    and self.imports.get(receiver.value.value.id)==REPORTLAB_PACKAGE):
                return "reportlab",node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "template"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == MAKO_PACKAGE):
                return "mako", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "ElementTree"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == DEFUSEDXML_PACKAGE):
                return "defusedxml", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "Image"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == PIL_PACKAGE):
                return "PIL", node.attr
            elif (isinstance(receiver,ast.Attribute) and receiver.attr=="v3"
                    and isinstance(receiver.value,ast.Name)
                    and self.imports.get(receiver.value.id)==IMAGEIO_PACKAGE):
                return "imageio",node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "ttLib"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == FONTTOOLS_PACKAGE):
                return "fontTools", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "high_level"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == PDFMINER_PACKAGE):
                return "pdfminer", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "core"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == DOCUTILS_PACKAGE):
                return "docutils", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "striprtf"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == STRIPRTF_PACKAGE):
                return "striprtf", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "etree"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == LXML_PACKAGE):
                return "lxml", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "ElementTree"
                    and isinstance(receiver.value, ast.Attribute) and receiver.value.attr == "etree"
                    and isinstance(receiver.value.value, ast.Name)
                    and self.imports.get(receiver.value.value.id) == XML_PACKAGE):
                return "xml", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "json"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == MSGSPEC_PACKAGE):
                return "msgspec", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "yaml"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == RUAMEL_PACKAGE):
                return RUAMEL_IMPORT, node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "numbers"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == BABEL_PACKAGE):
                return "babel", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "iterutils"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == BOLTONS_PACKAGE):
                return "boltons", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "text"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == RICH_PACKAGE):
                return "rich", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "pyplot"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == MATPLOTLIB_PACKAGE):
                return "matplotlib", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "relativedelta"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == DATEUTIL_PACKAGE):
                return "dateutil", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "version"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == PACKAGING_PACKAGE):
                return "packaging", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "futures"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == CONCURRENT_PACKAGE):
                return "concurrent", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "utils"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == EMAIL_PACKAGE):
                return "email", node.attr
            elif (isinstance(receiver, ast.Attribute) and receiver.attr == "parse"
                    and isinstance(receiver.value, ast.Name)
                    and self.imports.get(receiver.value.id) == URLLIB_PACKAGE):
                return "urllib", node.attr
        return None

    def addict_field(self, node: ast.Attribute, scope: Scope) -> Value:
        constructor = node.value
        if len(constructor.args) != 1 or constructor.keywords or isinstance(constructor.args[0], ast.Starred):
            self.error(node, "addict requires immediate Dict(one positional inline dict).existing_field")
        source = constructor.args[0]
        if (not isinstance(source, ast.Dict) or not 1 <= len(source.keys) <= 4096
                or any(k is None for k in source.keys)):
            self.error(source, "addict requires an inline dict of 1..4096 explicit pairs")
        # Public attributes of dict and pinned addict.Dict 2.4.0 take
        # precedence over key access. No private, dynamic or missing keys.
        reserved = {"clear", "copy", "deepcopy", "freeze", "fromkeys", "get",
                    "items", "keys", "pop", "popitem", "setdefault", "to_dict",
                    "unfreeze", "update", "values"}
        def safe(name: str) -> bool:
            return (re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name) is not None
                    and not keyword.iskeyword(name) and name not in reserved)
        if not safe(node.attr):
            self.error(node, "addict supports only public non-method ASCII field names")
        index = None
        values = []
        all_literal = all(
            (isinstance(v, ast.Constant) and type(v.value) is int)
            or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
            for v in source.values)
        for i, (key, value) in enumerate(zip(source.keys, source.values)):
            if not isinstance(key, ast.Constant) or type(key.value) is not str or not safe(key.value):
                self.error(key, "addict keys must be literal public non-method ASCII names (1..64 bytes)")
            if key.value == node.attr:
                index = i
            v = self.require(self.expr(value, scope), Type.INT, value)
            if all_literal:
                num = value.value if isinstance(value, ast.Constant) else (
                    -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                values.append(f"{num}_i128")
            else:
                values.append(v)
        if index is None:
            self.error(node, "missing addict field: autovivification is unsupported")
        self.needs_addict = True
        # All values, even overwritten or unselected entries, are evaluated
        # exactly once in source order before projecting the last matching key.
        return Value(Type.INT, f"py_addict::field(&[{', '.join(values)}], {index}usize, {self.location(node)})")

    def munch_field(self, node: ast.Attribute, scope: Scope) -> Value:
        constructor = node.value
        if len(constructor.args) != 1 or constructor.keywords or isinstance(constructor.args[0], ast.Starred):
            self.error(node, "munch requires immediate Munch(one positional inline dict).field")
        source = constructor.args[0]
        if (not isinstance(source, ast.Dict) or not 0 <= len(source.keys) <= 4096
                or any(k is None for k in source.keys)):
            self.error(source, "munch requires an inline dict of 0..4096 explicit pairs")
        # Public attributes of dict and pinned munch.Munch 4.0.0 take
        # precedence over key access. No private or dynamic keys.
        reserved = {"clear", "copy", "fromDict", "fromJSON", "fromkeys", "get",
                    "items", "keys", "pop", "popitem", "setdefault", "toDict",
                    "toJSON", "update", "values", "fromYAML", "toYAML"}
        def safe(name: str) -> bool:
            return (re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", name) is not None
                    and not keyword.iskeyword(name) and name not in reserved)
        if not safe(node.attr):
            self.error(node, "munch supports only public non-method ASCII field names")
        index = None
        values = []
        all_literal = all(
            (isinstance(v, ast.Constant) and type(v.value) is int)
            or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
            for v in source.values)
        for i, (key, value) in enumerate(zip(source.keys, source.values)):
            if not isinstance(key, ast.Constant) or type(key.value) is not str or not safe(key.value):
                self.error(key, "munch keys must be literal public non-method ASCII names (1..64 bytes)")
            if key.value == node.attr:
                index = i
            v = self.require(self.expr(value, scope), Type.INT, value)
            if all_literal:
                num = value.value if isinstance(value, ast.Constant) else (
                    -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                values.append(f"{num}_i128")
            else:
                values.append(v)

        self.needs_munch = True
        # All values, even overwritten or unselected entries, are evaluated
        # exactly once in source order before projecting the last matching key.
        # A missing public field fails at runtime after all values have been evaluated.
        chosen = "None" if index is None else f"Some({index}usize)"
        return Value(Type.INT, f"py_munch::field(&[{', '.join(values)}], {chosen}, {rust_string(node.attr)}, {self.location(node)})")

    def expr(self, node: ast.expr, scope: Scope) -> Value:
        if isinstance(node, ast.Await):
            if scope.signature is None or not isinstance(scope.signature.node, ast.AsyncFunctionDef):
                self.error(node, "await is supported only inside a declared async function")
            source = node.value
            if (not isinstance(source, ast.Call) or self.module_member(source.func) != ("asyncio", "sleep")
                    or len(source.args) != 1 or source.keywords
                    or not isinstance(source.args[0], ast.Constant)
                    or type(source.args[0].value) is not int or source.args[0].value != 0):
                self.error(node, "await requires asyncio.sleep(literal integer 0) with no keywords")
            self.needs_asyncio = True
            return Value(Type.NONE, "py_asyncio::sleep_zero().await")
        if isinstance(node, ast.Constant):
            return self.constant(node)
        if (isinstance(node, ast.Tuple) and len(node.elts) == 1
                and isinstance(node.elts[0], ast.Name) and node.elts[0].id == "int"
                and any(mod == "typing_extensions" for mod, _ in self.imports.values())):
            self.typingext_guard(node, scope, ("int",))
            self.needs_typingext = True
            return Value(Type.TYPE_ARGS, "py_typingext::Args")
        if isinstance(node, ast.List):
            items = [self.require(self.expr(e, scope), Type.INT, e) for e in node.elts]
            return Value(Type.INT_LIST, f"py_rt::IntList::new(vec![{', '.join(items)}])")
        if isinstance(node, ast.Attribute):
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="fn"
                    and isinstance(parsed:=node.value.value,ast.Call)
                    and self.module_member(parsed.func)==("vobject","readOne")):
                if node.attr not in ("name","value"):self.error(node,"vobject supports immediate .fn.name or .fn.value")
                return self.vobject_projection(node,parsed,"fn_"+node.attr)
            if (isinstance(parsed:=node.value,ast.Call) and self.module_member(parsed.func)==("vobject","readOne")):
                if node.attr!="name":self.error(node,"vobject supports immediate .name, .fn.name or .fn.value")
                return self.vobject_projection(node,parsed,"name")
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("defusedxml", "fromstring")):
                if node.attr not in ("tag", "text"):
                    self.error(node, "defusedxml requires immediate .tag, .text or .get(literal key)")
                code = self.defusedxml_parse(node.value)
                return Value(Type.STR if node.attr == "tag" else Type.XML_TEXT, f"{code}.{node.attr}()")
            namespace = self.module_member(node.value)
            if namespace is not None and namespace[0] == "colorama" and namespace[1] in COLORAMA_CODES:
                name = namespace[1] + "." + node.attr
                if name not in COLORAMA_CONSTANTS:
                    self.error(node, f"unsupported colorama constant {name!r}")
                return COLORAMA_CONSTANTS[name]
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("webencodings", "lookup")):
                call = node.value
                if node.attr != "name" or len(call.args) != 1 or call.keywords or isinstance(call.args[0], ast.Starred):
                    self.error(node, "webencodings requires immediate lookup(one positional str).name")
                src = self.require(self.expr(call.args[0], scope), Type.STR, call.args[0])
                self.needs_webencodings = True
                return Value(Type.STR, f"py_webencodings::lookup_name(&({src}), {self.location(call)})")
            if isinstance(node.value, ast.Subscript) and self.tinycss2_call(node.value.value):
                return self.tinycss2_projection(node)
            if isinstance(node.value, ast.Subscript) and self.cssselect2_call(node.value.value):
                return self.cssselect2_projection(node)
            if isinstance(node.value, ast.Subscript) and self.html5lib_call(node.value.value):
                return self.html5lib_projection(node)
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("lxml", "fromstring")):
                return self.lxml_projection(node)
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("munch", "Munch")):
                return self.munch_field(node, scope)
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("addict", "Dict")):
                return self.addict_field(node, scope)
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("wrapt", "ObjectProxy")):
                constructor = node.value
                if (node.attr != "__wrapped__" or len(constructor.args) != 1
                        or constructor.keywords or isinstance(constructor.args[0], ast.Starred)):
                    self.error(node, "wrapt requires immediate ObjectProxy(one positional supported value).__wrapped__")
                src = self.expr(constructor.args[0], scope)
                if src.kind not in (Type.INT, Type.BOOL, Type.STR, Type.INT_LIST):
                    self.error(constructor.args[0], "wrapt supports only int, bool, str and list[int] values")
                self.needs_wrapt = True
                helper = {Type.INT: "scalar", Type.BOOL: "scalar", Type.STR: "text", Type.INT_LIST: "int_list"}[src.kind]
                args = src.text if src.kind in (Type.INT, Type.BOOL) else f"{src.text}, {self.location(node)}"
                return Value(src.kind, f"py_wrapt::{helper}({args})")
            if (node.attr == "plain" and isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("rich", "Text")):
                constructor = node.value
                if (len(constructor.args) != 1 or constructor.keywords
                        or isinstance(constructor.args[0], ast.Starred)):
                    self.error(node, "rich requires immediate Text(one positional str).plain without options")
                src = self.require(self.expr(constructor.args[0], scope), Type.STR, constructor.args[0])
                self.needs_rich = True
                return Value(Type.STR, f"py_rich::plain({src}, {self.location(node)})")
            if (node.attr == "encoding" and isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Attribute)
                    and node.value.func.attr == "best"
                    and isinstance(node.value.func.value, ast.Call)
                    and self.module_member(node.value.func.value.func) == ("charset_normalizer", "from_bytes")):
                best, constructor = node.value, node.value.func.value
                if best.args or best.keywords or len(constructor.args) != 1 or constructor.keywords or isinstance(constructor.args[0], ast.Starred):
                    self.error(node, "charset_normalizer requires immediate from_bytes(one positional bytes).best().encoding without options")
                src = self.require(self.expr(constructor.args[0], scope), Type.BYTES, constructor.args[0])
                self.needs_charset_normalizer = self.needs_bytes = True
                return Value(Type.STR, f"py_charset_normalizer::encoding({src}, {self.location(node)})")
            member = node.value
            if (isinstance(member, ast.Attribute) and isinstance(member.value, ast.Name)
                    and member.value.id in self.enums):
                symbol = self.enums[member.value.id].get(member.attr)
                if symbol is None:
                    self.error(member, f"unknown IntEnum member {member.attr!r}")
                if node.attr == "name":
                    return Value(Type.STR, f"{symbol}.name.to_owned()")
                if node.attr == "value":
                    return Value(Type.INT, f"{symbol}.value")
                self.error(node, "IntEnum members expose only .name and .value in this subset")
            if isinstance(member, ast.Name) and member.id in self.enums:
                self.error(node, "IntEnum member needs an immediate .name or .value")
        if (isinstance(node,ast.Attribute) and isinstance(parsed:=node.value,ast.Call)
                and isinstance(parsed.func,ast.Attribute) and isinstance(construct:=parsed.func.value,ast.Call)
                and self.module_member(construct.func)==("parsimonious","Grammar")):
            return self.parsimonious_projection(node,parsed,construct)
        if (isinstance(node,ast.Attribute) and isinstance(item:=node.value,ast.Subscript)
                and isinstance(ext:=item.value,ast.Attribute) and ext.attr=="ext"
                and isinstance(parsed:=ext.value,ast.Call)
                and isinstance(parsed.func,ast.Attribute)
                and isinstance(construct:=parsed.func.value,ast.Call)
                and self.module_member(construct.func)==("pycparser","CParser")):
            invalid="pycparser requires immediate CParser().parse(literal int declaration).ext[0].name"
            if (node.attr!="name" or not isinstance(item.slice,ast.Constant)
                    or type(item.slice.value) is not int or item.slice.value!=0
                    or parsed.func.attr!="parse" or construct.args or construct.keywords
                    or len(parsed.args)!=1 or parsed.keywords
                    or not isinstance(source:=parsed.args[0],ast.Constant) or type(source.value) is not str):
                self.error(node,invalid)
            s=source.value
            if not s.isascii() or not 1<=len(s)<=256:self.error(source,invalid)
            m=re.fullmatch(r"[ \t\n]*int[ \t\n]+([a-z][a-z0-9_]{0,63})[ \t\n]*;[ \t\n]*",s)
            if m is None or m.group(1) in ('int', 'auto', 'break', 'case', 'char', 'const', 'continue', 'default', 'do', 'double', 'else', 'enum', 'extern', 'float', 'for', 'goto', 'if', 'long', 'register', 'return', 'short', 'signed', 'sizeof', 'static', 'struct', 'switch', 'typedef', 'union', 'unsigned', 'void', 'volatile', 'while', 'inline', 'restrict', 'asm', 'alignas', 'alignof', 'bool', 'constexpr', 'false', 'nullptr', 'static_assert', 'thread_local', 'true', 'typeof', 'typeof_unqual'):self.error(source,invalid)
            self.needs_pycparser=True
            return Value(Type.STR,f"py_pycparser::name({rust_string(s)}, {self.location(node)})")
        if isinstance(node,ast.Attribute) and isinstance(node.value,ast.Attribute) and node.value.attr=="feed" and self.feedparser_call(node.value.value):
            if node.attr!="title":self.error(node,"feedparser supports only immediate feed.title")
            wire,_=self.feedparser_literal(node.value.value)
            return Value(Type.STR,f"py_feedparser::feed_title({wire}, {self.location(node)})")
        if isinstance(node,ast.Attribute) and isinstance(entry:=node.value,ast.Subscript) and self.feedparser_entries(entry.value):
            if (node.attr!="title" or not isinstance(entry.slice,ast.Constant)
                    or type(entry.slice.value) is not int or entry.slice.value!=0):
                self.error(node,"feedparser requires immediate entries[0].title")
            wire,count=self.feedparser_literal(entry.value.value)
            if not count:self.error(entry,"feedparser entries[0] requires at least one item")
            return Value(Type.STR,f"py_feedparser::first_title({wire}, {self.location(node)})")
        if isinstance(node,ast.Attribute) and self.frontmatter_call(node.value):
            if node.attr!="content":self.error(node,"frontmatter requires immediate content or known metadata projection")
            wire,_=self.frontmatter_literal(node.value)
            return Value(Type.STR,f"py_frontmatter::content({wire}, {self.location(node)})")
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Call)
                and self.module_member(node.value.func) == ("fractions", "Fraction")):
            return self.fraction_attribute(node, scope)
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Call)
                and self.module_member(node.value.func) == ("http", "HTTPStatus")):
            return self.http_status_phrase(node)
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Call)
                and self.module_member(node.value.func) == ("uuid", "UUID")):
            return self.uuid_hex(node)
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Call)
                and self.module_member(node.value.func) == ("ipaddress", "IPv4Address")):
            return self.ipaddress_compressed(node)
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Call)
                and self.module_member(node.value.func) == ("pathlib", "PurePosixPath")):
            return self.pathlib_property(node)
        binding = self.module_member(node)
        if binding is not None:
            module, member = binding
            if module == "datetime":
                if member == "date":
                    self.error(node, "use datetime.date.fromisoformat(literal).isoformat() immediately")
                self.error(node, "datetime is supported only inside email.utils.format_datetime")
            adapter = MODULES[module]
            if member in adapter.constants:
                if (module, member) == ("dis", "opname"):
                    self.error(node, "dis.opname requires immediate integer indexing")
                if (module, member) == ("tokenize", "tok_name"):
                    self.error(node, "tokenize.tok_name requires immediate indexing by token.type or token.exact_type")
                if (module, member) == ("sys", "argv"):
                    self.needs_sys = True
                    return Value(Type.SYS_ARGV, f"py_sys::argv({self.location(node)})")
                return adapter.constants[member]
            if member in adapter.functions:
                self.error(node, f"{module}.{member} is only supported in a direct call")
            if member in adapter.decorators:
                self.error(node, f"{module}.{member} is only supported as a bare class decorator")
            if member in adapter.class_bases:
                self.error(node, f"{module}.{member} is only supported as a class base")
            if member in adapter.classinfo:
                self.error(node, f"{module}.{member} is only supported as the second argument of isinstance")
            self.error(node, f"unsupported {module} member {member!r}")
        if isinstance(node, ast.Name):
            if (node.id in {"list", "int"} and node.id not in scope.variables
                    and any(mod == "typing_extensions" for mod, _ in self.imports.values())):
                self.typingext_guard(node, scope, (node.id,))
                self.needs_typingext = True
                variant = "List" if node.id == "list" else "Int"
                return Value(Type.TYPE_DESCRIPTOR, f"py_typingext::Descriptor::{variant}")
            return self.read_variable(node, scope)
        if isinstance(node, ast.Attribute):
            obj = self.expr(node.value, scope)
            if obj.kind==Type.TREELIB_NODE:
                if node.attr in ("tag","identifier"):return Value(Type.STR,f"({obj.text}).{node.attr}()")
                self.error(node,"treelib Node exposes only tag and identifier")
            if obj.kind in (Type.TREELIB_TREE,Type.TREELIB_CHILDREN):
                self.error(node,"treelib tree/children attributes are outside bounded subset")
            if obj.kind==Type.ANYTREE_NODE:
                if node.attr=="name":return Value(Type.STR,f"({obj.text}).name()")
                if node.attr=="path":return Value(Type.ANYTREE_PATH,f"({obj.text}).path()")
                self.error(node,"anytree Node exposes only name and path")
            if obj.kind==Type.ANYTREE_PATH:self.error(node,"anytree path attributes are outside bounded subset")
            if obj.kind == Type.YARL_URL:
                if node.attr not in ("path", "query"):
                    self.error(node, "only yarl URL.path and URL.query are supported")
                kind = Type.STR if node.attr == "path" else Type.YARL_QUERY
                return Value(kind, f"({obj.text}).{node.attr}()")
            if obj.kind==Type.STATSMODELS_STATS:
                if node.attr!="mean":self.error(node,"statsmodels exposes only bounded DescrStatsW.mean")
                return Value(Type.FLOAT,f"({obj.text}).mean()")
            if obj.kind==Type.LLVM_INT_TYPE:
                if node.attr!="width":self.error(node,"llvmlite IntType exposes only width")
                return Value(Type.INT,f"({obj.text}).width()")
            if obj.kind==Type.PYARROW_ARRAY:self.error(node,"pyarrow Array attributes are outside bounded subset")
            if obj.kind==Type.POLARS_SERIES:self.error(node,"polars Series attributes are outside bounded subset")
            if obj.kind==Type.PANDAS_SERIES:self.error(node,"pandas Series attributes are outside bounded subset")
            if obj.kind==Type.NUMPY_ARRAY:
                if node.attr!="shape":self.error(node,"numpy array exposes only shape and sum(dtype=int64)")
                return Value(Type.NUMPY_SHAPE,f"({obj.text}).shape()")
            if obj.kind == Type.BIDICT:
                if node.attr != "inverse":
                    self.error(node, "only bidict.inverse is supported")
                return Value(Type.BIDICT, f"({obj.text}).inverse()")
            if obj.kind == Type.FROZEN_LIST:
                if node.attr != "frozen":
                    self.error(node, "only FrozenList.frozen is supported")
                return Value(Type.BOOL, f"({obj.text}).frozen()")
            if obj.kind == Type.LRU_CACHE:
                if node.attr not in ("maxsize", "currsize"):
                    self.error(node, "only LRUCache maxsize and currsize attributes are supported")
                return Value(Type.INT, f"({obj.text}).{node.attr}()")
            if obj.kind == Type.PACKAGING_VERSION:
                fields = dict.fromkeys(("epoch", "major", "minor", "micro"), Type.INT)
                fields.update(dict.fromkeys(("public", "base_version"), Type.STR))
                fields.update(dict.fromkeys(("is_prerelease", "is_postrelease", "is_devrelease"), Type.BOOL))
                if node.attr not in fields:
                    self.error(node, "unsupported packaging Version attribute")
                return Value(fields[node.attr], f"({obj.text}).{node.attr}()")
            if obj.kind == Type.DOCTEST_EXAMPLE:
                fields = {"source": Type.STR, "want": Type.STR, "lineno": Type.INT, "indent": Type.INT}
                if node.attr not in fields:
                    self.error(node, "unsupported doctest Example field")
                return Value(fields[node.attr], f"({obj.text}).{node.attr}()")
            if obj.kind == Type.TOKEN_INFO:
                fields = {"type": (Type.INT, "kind"), "exact_type": (Type.INT, "exact_type"),
                          "string": (Type.STR, "string"), "line": (Type.STR, "line"),
                          "start": (Type.TOKEN_COORD, "start"), "end": (Type.TOKEN_COORD, "end")}
                if node.attr not in fields:
                    self.error(node, "unsupported tokenize TokenInfo field")
                kind, method = fields[node.attr]
                return Value(kind, f"({obj.text}).{method}()")
            if obj.kind == Type.ARGPARSE_NAMESPACE:
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,23}", node.attr):
                    self.error(node, "argparse requires a public ASCII string field")
                return Value(Type.STR, f"({obj.text}).field({rust_string(node.attr)}, {self.location(node)})")
            if isinstance(obj.kind, NamespaceType):
                if node.attr not in obj.kind.fields:
                    self.error(node, f"SimpleNamespace has no supported field {node.attr!r}")
                return Value(Type.INT, f"({obj.text}).int_field({rust_string(node.attr)})")
            if obj.kind in (Type.ANNOTATED_GT, Type.ANNOTATED_MINLEN):
                name = "gt" if obj.kind == Type.ANNOTATED_GT else "min_length"
                if node.attr != name:
                    self.error(node, f"only annotated_types field {name!r} is supported")
                return Value(Type.INT, f"({obj.text}).value()")
            if isinstance(obj.kind, PydanticModelType):
                field = dict(obj.kind.fields).get(node.attr)
                if field is None:
                    self.error(node, f"unknown BaseModel field {node.attr!r}")
                method = "int_at" if field == Type.INT else "str_at"
                return Value(field, f"({obj.text}).{method}({rust_string(node.attr)})")
            if isinstance(obj.kind, RecordType) and node.attr in obj.kind.fields:
                index = obj.kind.fields.index(node.attr)
                return Value(Type.INT, f"({obj.text}).int_at({index})")
            if obj.kind == Type.ZONE_OFFSET and node.attr in {"days", "seconds", "microseconds"}:
                return Value(Type.INT, f"({obj.text}).{node.attr}()")
            if obj.kind == Type.STRUCT_TIME:
                if node.attr in TIME_FIELDS:
                    return Value(Type.INT, f"({obj.text}).field({TIME_FIELDS.index(node.attr)})")
                if node.attr == "tm_zone":
                    return Value(Type.STR, f"({obj.text}).zone()")
                if node.attr == "tm_gmtoff":
                    return Value(Type.INT, f"({obj.text}).gmtoff()")
            if obj.kind == Type.DECIMAL_TUPLE and node.attr in DECIMAL_FIELDS:
                return Value(DECIMAL_FIELDS[node.attr], f"({obj.text}).{node.attr}")
            self.error(node, f"unsupported attribute {node.attr!r} of {obj.kind.py}")
        if isinstance(node, ast.Subscript):
            key = node.slice
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.sklearn_result(node.value.value,scope)):
                idx=self.sklearn_index(key,True)
                obj=self.require(self.expr(node.value.value,scope),Type.SKLEARN_MATRIX,node.value.value)
                return Value(Type.INT,f"({obj}).shape({idx}_i128, {self.location(node)})")
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.einops_result(node.value.value,scope)):
                idx=self.einops_index(key,True)
                obj=self.require(self.expr(node.value.value,scope),Type.EINOPS_MATRIX,node.value.value)
                return Value(Type.INT,f"({obj}).shape({idx}_i128, {self.location(node)})")
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.cv2_result(node.value.value,scope)):
                idx=self.cv2_index(key,True)
                obj=self.require(self.expr(node.value.value,scope),Type.CV2_RGB,node.value.value)
                return Value(Type.INT,f"({obj}).shape({idx}_i128, {self.location(node)})")
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.skimage_result(node.value.value,scope)):
                idx=self.skimage_index(key,True)
                obj=self.require(self.expr(node.value.value,scope),Type.SKIMAGE_GRAY,node.value.value)
                return Value(Type.INT,f"({obj}).shape({idx}_i128, {self.location(node)})")
            if self.pyparsing_result(node.value):
                return self.pyparsing_token(node.value,key)
            if self.frontmatter_call(node.value):
                return self.frontmatter_project(node.value,key)
            if self.frontmatter_metadata(node.value):
                return self.frontmatter_project(node.value.value,key)
            if isinstance(node.value, ast.Subscript) and self.pdfplumber_chars(node.value.value):
                return self.pdfplumber_glyph(node.value,key)
            if isinstance(node.value, ast.Subscript) and self.segno_matrix(node.value.value):
                return self.segno_cell(node.value, key)
            if self.fonttools_cmap(node.value):
                return self.fonttools_lookup(node.value, key)
            if (isinstance(node.value,ast.Call)
                    and self.module_member(node.value.func)==("imageio_ffmpeg","count_frames_and_secs")):
                return self.imageio_ffmpeg_projection(node.value,key)
            if (isinstance(node.value, ast.Subscript) and isinstance(node.value.value, ast.Subscript)
                    and self.pypng_read(node.value.value.value)):
                return self.pypng_size(node.value.value, node.value.slice, key)
            if isinstance(node.value, ast.Subscript) and self.pypng_read(node.value.value):
                return self.pypng_metadata(node.value, key)
            if self.pypng_read(node.value):
                return self.pypng_dimension(node.value, key)
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.numexpr_call(node.value.value)):
                wire=self.numexpr_wire(node.value.value);axis=self.numexpr_index(key,True)
                return Value(Type.INT,f"({wire}).shape({axis}_i128, {self.location(node)})")
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.scipy_expit(node.value.value)):
                wire=self.scipy_wire(node.value.value);axis=self.scipy_index(key,True)
                return Value(Type.INT,f"({wire}).shape({axis}_i128, {self.location(node)})")
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.tifffile_call(node.value.value)):
                wire,_,_=self.tifffile_literal(node.value.value)
                axis=self.tifffile_index(key,2)
                return Value(Type.INT,f"py_tifffile::shape({wire}, {axis}_i128, {self.location(node)})")
            if (isinstance(node.value,ast.Attribute) and node.value.attr=="shape"
                    and self.imageio_call(node.value.value)):
                wire,_,_=self.imageio_literal(node.value.value)
                axis=self.imageio_index(key,3)
                return Value(Type.INT,f"py_imageio::shape({wire}, {axis}_i128, {self.location(node)})")
            if isinstance(node.value,ast.Subscript) and self.pygments_list(node.value.value):
                if not (isinstance(key,ast.Constant) and type(key.value) is int and key.value==1):
                    self.error(node,"pygments text requires immediate [known index][1]; token type requires str(...[0])")
                return self.pygments_project(node.value,scope,"token_text")
            if self.xmltodict_call(node.value):
                return self.xmltodict_project(node.value, key, None)
            if isinstance(node.value, ast.Subscript) and self.xmltodict_call(node.value.value):
                return self.xmltodict_project(node.value.value, node.value.slice, key)
            if self.jsonpointer_call(node.value):
                return self.jsonpointer_projection(node.value, key)
            if self.fastjsonschema_call(node.value):
                return self.fastjsonschema_projection(node.value, key)
            if self.jsonpatch_object_call(node.value):
                return self.jsonpatch_projection(node.value, key)
            if self.referencing_contents_call(node.value):
                return self.referencing_projection(node.value, key)
            if self.json5_load_call(node.value):
                return self.json5_projection(node.value, key)
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("docutils", "publish_parts")):
                return self.docutils_projection(node.value, key)
            if self.ujson_load_call(node.value):
                return self.ujson_projection(node.value, key)
            if self.parsedatetime_call(node.value):
                if not (isinstance(key, ast.Constant) and type(key.value) is int and key.value == 1):
                    self.error(node, "parsedatetime requires immediate parse(...)[1] or parse(...)[0][literal 0..8]")
                return self.parsedatetime_projection(node.value, 9, scope)
            if isinstance(node.value, ast.Subscript) and self.parsedatetime_call(node.value.value):
                first = node.value.slice
                if not (isinstance(first, ast.Constant) and type(first.value) is int and first.value == 0
                        and isinstance(key, ast.Constant) and type(key.value) is int and 0 <= key.value <= 8):
                    self.error(node, "parsedatetime requires immediate parse(...)[0][literal 0..8]")
                return self.parsedatetime_projection(node.value.value, key.value, scope)
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("chardet", "detect")):
                call = node.value
                if len(call.args) != 1 or call.keywords or isinstance(call.args[0], ast.Starred):
                    self.error(call, "chardet detects only exactly one positional bytes argument, without options")
                if not isinstance(key, ast.Constant) or type(key.value) is not str:
                    self.error(key, "chardet.detect requires immediate literal encoding/confidence/mime_type projection")
                methods = {"encoding": (Type.STR, "encoding"), "confidence": (Type.FLOAT, "confidence"), "mime_type": (Type.STR, "mime_type")}
                if key.value not in methods:
                    self.error(key, "chardet supports only encoding/confidence/mime_type; language is not supported")
                src = self.require(self.expr(call.args[0], scope), Type.BYTES, call.args[0])
                kind, method = methods[key.value]
                self.needs_chardet = self.needs_bytes = True
                return Value(kind, f"py_chardet::{method}({src}, {self.location(node)})")
            if (isinstance(node.value, ast.Call)
                    and self.module_member(node.value.func) == ("locale", "localeconv")):
                if node.value.args or node.value.keywords:
                    self.error(node.value, "locale.localeconv requires zero arguments")
                if not isinstance(key, ast.Constant) or type(key.value) is not str:
                    self.error(key, "localeconv requires a literal C locale field key")
                field = key.value
                if field in {"decimal_point", "thousands_sep", "int_curr_symbol", "currency_symbol",
                             "mon_decimal_point", "mon_thousands_sep", "positive_sign", "negative_sign"}:
                    kind, method = Type.STR, "string"
                elif field in {"int_frac_digits", "frac_digits", "p_cs_precedes", "p_sep_by_space",
                               "n_cs_precedes", "n_sep_by_space", "p_sign_posn", "n_sign_posn"}:
                    kind, method = Type.INT, "integer"
                elif field in {"grouping", "mon_grouping"}:
                    kind, method = Type.INT_LIST, "grouping"
                else:
                    self.error(key, f"unknown fixed C locale field {field!r}")
                self.needs_locale = True
                return Value(kind, f"py_locale::{method}({rust_string(field)})")
            if self.module_member(node.value) == ("dis", "opname"):
                if isinstance(key, ast.Slice):
                    self.error(node, "dis.opname slices are unsupported")
                idx = self.require(self.expr(key, scope), Type.INT, key)
                self.needs_dis = True
                return Value(Type.STR, f"py_dis::opname({idx}, {self.location(node)})")
            if self.module_member(node.value) == ("tokenize", "tok_name"):
                if not isinstance(key, ast.Attribute) or key.attr not in ("type", "exact_type"):
                    self.error(node, "tokenize.tok_name requires immediate indexing by token.type or token.exact_type")
                token = self.require(self.expr(key.value, scope), Type.TOKEN_INFO, key.value)
                method = "kind" if key.attr == "type" else "exact_type"
                return Value(Type.STR, f"py_tokenize::tok_name(({token}).{method}())")
            obj = self.expr(node.value, scope)
            if obj.kind == Type.TYPE_ARGS:
                if isinstance(key, ast.Slice):
                    self.error(node, "get_args singleton tuple slicing is unsupported")
                idx = self.require(self.expr(key, scope), Type.INT, key)
                return Value(Type.TYPE_DESCRIPTOR, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind == Type.TOKEN_COORD:
                literal = key
                sign = 1
                if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
                    sign = -1 if isinstance(literal.op, ast.USub) else 1
                    literal = literal.operand
                if not (isinstance(literal, ast.Constant) and type(literal.value) is int
                        and -2 <= sign * literal.value <= 1):
                    self.error(key, "token coordinate requires a signed literal index from -2 to 1")
                return Value(Type.INT, f"({obj.text}).field({(sign * literal.value) % 2})")
            if isinstance(obj.kind, PydanticMapType):
                if not (isinstance(key, ast.Constant) and type(key.value) is str):
                    self.error(key, "model_dump mapping requires a known literal str key")
                field = dict(obj.kind.fields).get(key.value)
                if field is None:
                    self.error(key, "unknown model_dump mapping key")
                method = "int_at" if field == Type.INT else "str_at"
                return Value(field, f"({obj.text}).{method}({rust_string(key.value)})")
            if isinstance(obj.kind, AttrMapType):
                if not (isinstance(key, ast.Constant) and type(key.value) is str):
                    self.error(key, "cattrs mapping requires a literal str field key")
                if key.value not in obj.kind.fields:
                    self.error(key, f"cattrs mapping key {key.value!r} is absent from the static schema")
                return Value(Type.INT, f"({obj.text}).int_at({rust_string(key.value)})")
            if isinstance(obj.kind, TomlTableType):
                if not (isinstance(key, ast.Constant) and type(key.value) is str
                        and re.fullmatch(_TOML_NAME, key.value)):
                    self.error(key, "TOML subscript requires a literal bare key [A-Za-z0-9_-]+")
                field = obj.kind.field(key.value)
                if field is None:
                    self.error(key, f"TOML key {key.value!r} is absent from the literal schema")
                method = ("table" if isinstance(field, TomlTableType) else
                          {Type.INT: "int", Type.BOOL: "boolean", Type.STR: "string"}[field])
                return Value(field, f"({obj.text}).{method}({rust_string(key.value)})")
            if obj.kind in (Type.QRMATRIX,Type.QRROW):
                index=self.cssselect2_index(key,-21,20,"qrcode matrix")
                return Value(Type.QRROW if obj.kind==Type.QRMATRIX else Type.BOOL,
                             f"({obj.text}).at({index}_i128, {self.location(node)})")
            if obj.kind == Type.PIL_PIXEL:
                index=self.cssselect2_index(key,INT_MIN,INT_MAX,"Pillow pixel tuple")
                rendered="i128::MIN" if index==INT_MIN else f"{index}_i128"
                return Value(Type.INT,f"({obj.text}).at({rendered}, {self.location(node)})")
            if obj.kind == Type.CSS_SPECIFICITY:
                index = self.cssselect2_index(key, INT_MIN, INT_MAX, "specificity tuple")
                rendered = "i128::MIN" if index == INT_MIN else f"{index}_i128"
                return Value(Type.INT, f"({obj.text}).at({rendered}, {self.location(node)})")
            if obj.kind == Type.MONTH_RANGE:
                literal = key
                sign = 1
                if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
                    sign = -1 if isinstance(literal.op, ast.USub) else 1
                    literal = literal.operand
                if not (isinstance(literal, ast.Constant) and type(literal.value) is int):
                    self.error(key, "calendar.monthrange tuple requires a signed integer literal index")
                signed = sign * literal.value
                if not INT_MIN <= signed <= INT_MAX:
                    self.error(key, "calendar.monthrange index is outside the signed 128-bit range")
                index = "i128::MIN" if signed == INT_MIN else f"{signed}_i128"
                kind = Type.CALENDAR_DAY if signed in (0, -2) else Type.INT
                return Value(kind, f"({obj.text}).at({index}, {self.location(node)})")
            if obj.kind in (Type.YARL_QUERY, Type.YARL_VALUES):
                if isinstance(key, ast.Slice):
                    self.error(node, "yarl query slices are unsupported")
                idx = self.require(self.expr(key, scope), Type.STR if obj.kind == Type.YARL_QUERY else Type.INT, key)
                return Value(Type.STR, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind == Type.FROZEN_DICT:
                idx = self.require(self.expr(key, scope), Type.STR, key)
                return Value(Type.INT, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind in (Type.IMMUTABLE_MAP, Type.RPDS_MAP):
                idx = self.require(self.expr(key, scope), Type.STR, key)
                return Value(Type.INT, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind==Type.TREELIB_CHILDREN:
                idx=self.cssselect2_index(key,-64,63,"treelib child snapshot")
                return Value(Type.TREELIB_NODE,f"({obj.text}).at({idx}_i128, {self.location(node)})")
            if obj.kind==Type.ANYTREE_PATH:
                idx=self.cssselect2_index(key,-64,63,"anytree path")
                return Value(Type.ANYTREE_NODE,f"({obj.text}).at({idx}_i128, {self.location(node)})")
            if obj.kind==Type.NETWORKX_NEIGHBORS:
                idx=self.cssselect2_index(key,-64,63,"networkx neighbor snapshot")
                return Value(Type.STR,f"({obj.text}).at({idx}_i128, {self.location(node)})")
            if obj.kind==Type.NUMPY_SHAPE:
                if isinstance(key,ast.Slice):self.error(node,"numpy shape slices are unsupported")
                idx=self.require(self.expr(key,scope),Type.INT,key)
                return Value(Type.INT,f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW):
                if isinstance(key,ast.Slice):self.error(node,"duckdb result slices are unsupported")
                idx=self.require(self.expr(key,scope),Type.INT,key)
                kind=Type.DUCKDB_ROW if obj.kind==Type.DUCKDB_ROWS else Type.INT
                return Value(kind,f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind==Type.PYARROW_ARRAY:self.error(node,"pyarrow Array element indexing is unsupported")
            if obj.kind==Type.PYARROW_LIST:
                if isinstance(key,ast.Slice):self.error(node,"pyarrow list slices are unsupported")
                idx=self.require(self.expr(key,scope),Type.INT,key)
                return Value(Type.PYARROW_CELL,f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind==Type.POLARS_SERIES:self.error(node,"polars Series element indexing is unsupported")
            if obj.kind==Type.POLARS_LIST:
                if isinstance(key,ast.Slice):self.error(node,"polars list slices are unsupported")
                idx=self.require(self.expr(key,scope),Type.INT,key)
                return Value(Type.POLARS_CELL,f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind==Type.PANDAS_SERIES:self.error(node,"pandas Series element indexing is unsupported")
            if obj.kind==Type.NUMPY_ARRAY:self.error(node,"numpy array element indexing is unsupported")
            if obj.kind == Type.DOTENV_MAP:
                if not isinstance(key,ast.Constant) or type(key.value) is not str or re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}",key.value) is None:
                    self.error(node,"dotenv lookup requires one literal bounded uppercase key")
                return Value(Type.STR,f"({obj.text}).at({rust_string(key.value)}, {self.location(node)})")
            if obj.kind == Type.BIDICT:
                idx = self.require(self.expr(key, scope), Type.STR, key)
                return Value(Type.STR, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind == Type.LRU_CACHE:
                idx = self.require(self.expr(key, scope), Type.STR, key)
                return Value(Type.INT, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind == Type.PVECTOR:
                if isinstance(key, ast.Slice):
                    self.error(node, "pvector slices are not supported")
                idx = self.require(self.expr(key, scope), Type.INT, key)
                return Value(Type.INT, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind == Type.FROZEN_LIST:
                if isinstance(key, ast.Slice):
                    self.error(node, "FrozenList slices are unsupported")
                idx = self.require(self.expr(key, scope), Type.INT, key)
                return Value(Type.INT, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind in (Type.TOOLZ_GROUP, Type.SORTED_LIST):
                if isinstance(key, ast.Slice):
                    self.error(node, "toolz group slices are not supported" if obj.kind == Type.TOOLZ_GROUP else "SortedList slices are not supported")
                idx = self.require(self.expr(key, scope), Type.INT, key)
                return Value(Type.INT, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind in (Type.DIGITS, Type.INT_LIST, Type.COUNT_PAIRS, Type.COUNT_PAIR, Type.CSV_ROW, Type.TOKENS, Type.SQLPARSE_NAMES, Type.SYS_ARGV, Type.ZIP_NAMES, Type.TAR_NAMES, Type.TRACEBACK_LINES, Type.SQL_ROW, Type.PATH_PARTS, Type.BYTES, Type.STRUCT_ONE, Type.STRUCT_TIME, Type.HSV):
                if isinstance(key, ast.Slice):
                    which = {Type.DIGITS: "digit tuple", Type.COUNT_PAIR: "pair", Type.BYTES: "bytes", Type.STRUCT_ONE: "tuple", Type.SQL_ROW: "tuple", Type.PATH_PARTS: "tuple", Type.STRUCT_TIME: "struct_time", Type.HSV: "tuple"}.get(obj.kind, "list")
                    self.error(node, f"{which} slices are not supported")
                idx = self.require(self.expr(key, scope), Type.INT, key)
                kind = {Type.COUNT_PAIRS: Type.COUNT_PAIR, Type.CSV_ROW: Type.STR, Type.TOKENS: Type.STR, Type.SQLPARSE_NAMES: Type.STR, Type.SYS_ARGV: Type.STR, Type.ZIP_NAMES: Type.STR, Type.TAR_NAMES: Type.STR, Type.TRACEBACK_LINES: Type.STR, Type.PATH_PARTS: Type.STR, Type.HSV: Type.FLOAT}.get(obj.kind, Type.INT)
                return Value(kind, f"({obj.text}).at({idx}, {self.location(node)})")
            if obj.kind == Type.DECIMAL_TUPLE:
                # The record is heterogeneous. Choosing the field at translation
                # time is safe only for a plain in-range integer literal.
                factor = 1
                if isinstance(key, ast.UnaryOp) and isinstance(key.op, (ast.UAdd, ast.USub)):
                    factor = -1 if isinstance(key.op, ast.USub) else 1
                    key = key.operand
                if isinstance(key, ast.Constant) and type(key.value) is int:
                    idx = factor * key.value
                    if -3 <= idx < 3:
                        field = tuple(DECIMAL_FIELDS)[idx]
                        return Value(DECIMAL_FIELDS[field], f"({obj.text}).{field}")
                self.error(node, "DecimalTuple requires a literal index from -3 to 2")
            self.error(node, f"subscripts of {obj.kind.py} are unsupported")
        if isinstance(node, ast.UnaryOp):
            if (
                isinstance(node.op, ast.USub)
                and isinstance(node.operand, ast.Constant)
                and type(node.operand.value) is int
                and node.operand.value == -INT_MIN
            ):
                return Value(Type.INT, "i128::MIN")
            if isinstance(node.op, ast.Not) and self.is_fullmatch(node.operand):
                return Value(Type.BOOL, f"!({self.re_test(node.operand, scope)})")
            return self.unary(node.op, self.expr(node.operand, scope), node)
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Pow) and isinstance(node.right, ast.UnaryOp):
                exp = node.right
                if (
                    isinstance(exp.op, ast.USub) and isinstance(exp.operand, ast.Constant)
                    and type(exp.operand.value) is int and exp.operand.value > 0
                ):
                    self.error(node.right, "negative integer powers are not in the supported subset")
            return self.binary(node.op, self.expr(node.left, scope), self.expr(node.right, scope), node)
        if isinstance(node, ast.Compare):
            return self.compare(node, scope)
        if isinstance(node, ast.BoolOp):
            values = [self.expr(item, scope) for item in node.values]
            result = values[-1]
            for value in reversed(values[:-1]):
                if value.kind != result.kind:
                    self.error(node, "and/or operands must all have the same type")
                tmp = self.ident("bool")
                condition = self.truth(Value(value.kind, tmp), node)
                if isinstance(node.op, ast.Or):
                    condition = f"!({condition})"
                result = Value(
                    value.kind,
                    f"{{ let {tmp} = {value.text}; if {condition} "
                    f"{{ {result.text} }} else {{ {tmp} }} }}",
                )
            return result
        if isinstance(node, ast.IfExp):
            condition = self.condition(node.test, scope)
            yes = self.expr(node.body, scope)
            no = self.expr(node.orelse, scope)
            self.require(no, yes.kind, node.orelse)
            return Value(yes.kind, f"if {condition} {{ {yes.text} }} else {{ {no.text} }}")
        if isinstance(node, ast.JoinedStr):
            return self.fstring(node, scope)
        if isinstance(node, ast.Call):
            return self.call(node, scope)
        self.error(node, f"unsupported expression {type(node).__name__}")
        raise AssertionError("unreachable")

    def truth(self, value: Value, node: ast.AST) -> str:
        if value.kind == Type.CHESS_BOARD:
            self.error(node,"chess Board truth is outside subset")
        if value.kind == Type.DRAWSVG_DRAWING:
            self.error(node,"drawsvg Drawing truth is unsupported")
        s = value.text
        if value.kind==Type.EINOPS_MATRIX:self.error(node,"einops matrix truth is outside bounded subset")
        if value.kind in (Type.TREELIB_TREE,Type.TREELIB_NODE,Type.TREELIB_CHILDREN):self.error(node,"treelib object truth is outside bounded subset")
        if value.kind in (Type.ANYTREE_NODE,Type.ANYTREE_PATH):self.error(node,"anytree object truth is outside bounded subset")
        if value.kind==Type.RUSTWORKX_GRAPH:self.error(node,"rustworkx graph truth is outside bounded subset")
        if value.kind in (Type.NETWORKX_GRAPH,Type.NETWORKX_NEIGHBORS):self.error(node,"networkx object truth is outside bounded subset")
        if value.kind==Type.CV2_RGB:self.error(node,"cv2 RGB truth is outside bounded subset")
        if value.kind==Type.SKIMAGE_GRAY:self.error(node,"skimage grayscale truth is outside bounded subset")
        if value.kind==Type.STATSMODELS_STATS:self.error(node,"statsmodels object truth is outside bounded subset")
        if value.kind==Type.SKLEARN_MATRIX:self.error(node,"sklearn matrix truth is outside bounded subset")
        if value.kind in (Type.MPMATH_INTEGER,Type.MPMATH_ROOT):self.error(node,"mpmath truth is outside bounded subset")
        if value.kind in (Type.SYMPY_SYMBOL,Type.SYMPY_POLY):self.error(node,"sympy truth is outside bounded subset")
        if value.kind==Type.LLVM_INT_TYPE:self.error(node,"llvmlite IntType truth is outside bounded subset")
        if value.kind in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW):return f"{{ let _ = {s}; true }}"
        if value.kind==Type.PYARROW_ARRAY:self.error(node,"pyarrow Array truth is outside bounded subset")
        if value.kind==Type.PYARROW_LIST:return f"({s}).len()!=0"
        if value.kind==Type.PYARROW_CELL:return f"({s}).truth()"
        if value.kind==Type.POLARS_SERIES:self.error(node,"polars Series truth is outside bounded subset")
        if value.kind==Type.POLARS_LIST:return f"({s}).len()!=0"
        if value.kind==Type.POLARS_CELL:return f"({s}).truth()"
        if value.kind==Type.PANDAS_SERIES:self.error(node,"pandas Series truth is outside bounded subset")
        if value.kind==Type.PANDAS_SCALAR:return f"({s}).truth()"
        if value.kind==Type.NUMPY_ARRAY:self.error(node,"numpy array truth is outside bounded subset")
        if value.kind==Type.NUMPY_SHAPE:return f"{{ let _ = {s}; true }}"
        if value.kind==Type.NUMPY_SCALAR:return f"({s}).truth()"
        if value.kind==Type.QRCODE:
            self.error(node,"qrcode QRCode object truth is outside subset")
        if value.kind in (Type.QRMATRIX,Type.QRROW):
            return f"{{ let _ = {s}; true }}"
        if value.kind == Type.MARKUP:
            return f"({s}).truth()"
        if value.kind in (Type.CSS_SPECIFICITY,Type.PIL_PIXEL):
            return f"{{ let _ = {s}; true }}"
        if value.kind in (Type.ANNOTATED_GT, Type.ANNOTATED_MINLEN, Type.TYPE_DESCRIPTOR, Type.TYPE_ARGS, Type.PACKAGING_VERSION):
            return f"{{ let _ = {s}; true }}"
        if value.kind in (Type.CONCURRENT_FUTURE, Type.EVENT, Type.SIMPLE_QUEUE, Type.WEAK_ARRAY_REF):
            return f"{{ let _ = {s}; true }}"
        if value.kind == Type.WEAK_ARRAY_RESULT:
            return f"({s}).as_ref().is_some_and(|array| array.len() != 0)"
        if value.kind in (Type.CLICK_STREAM, Type.IO_BUFFER, Type.ZIP_ARCHIVE, Type.TAR_ARCHIVE, Type.SQL_CONNECTION, Type.ARGPARSE_PARSER, Type.ARGPARSE_NAMESPACE, Type.LOGGING_LOGGER, Type.LOGGING_HANDLER, Type.AST_NODE, Type.DOCTEST_EXAMPLE, Type.TOKEN_INFO, Type.TOKEN_COORD):
            return f"{{ let _ = {s}; true }}"
        if value.kind == Type.XML_ELEMENT:
            self.error(node, "XML Element truth tests are unsupported; test a .findtext() result")
        if value.kind in (Type.XML_TEXT, Type.ENV_TEXT):
            return f"({s}).is_some_and(|text| !text.is_empty())"
        if value.kind == Type.BOOL:
            return s
        if value.kind in (Type.INT, Type.CALENDAR_DAY):
            return f"({s}) != 0"
        if value.kind == Type.FLOAT:
            return f"({s}) != 0.0"
        if value.kind == Type.COMPLEX:
            return f"({s}).truth()"
        if value.kind == Type.ZONE_OFFSET:
            return f"({s}).truth()"
        if value.kind == Type.STR:
            return f"!({s}).is_empty()"
        if value.kind == Type.FROZEN_LIST:
            return f"({s}).len() != 0"
        if value.kind == Type.YARL_URL:
            return f"{{ let _ = {s}; true }}"
        if value.kind in (Type.YARL_QUERY, Type.YARL_VALUES, Type.MULTI_DICT, Type.FROZEN_DICT, Type.DOTENV_MAP, Type.IMMUTABLE_MAP, Type.RPDS_MAP, Type.BIDICT, Type.LRU_CACHE, Type.PVECTOR, Type.SORTED_LIST, Type.TOOLZ_GROUP, Type.INT_LIST, Type.COUNT_PAIRS, Type.CSV_ROW, Type.TOKENS, Type.SQLPARSE_NAMES, Type.SYS_ARGV, Type.ZIP_NAMES, Type.TAR_NAMES, Type.TRACEBACK_LINES, Type.SQL_ROW, Type.PATH_PARTS, Type.BYTES, Type.BYTE_ARRAY, Type.CONFIG):
            return f"({s}).len() != 0"
        if isinstance(value.kind, (TomlTableType, AttrMapType, PydanticMapType)):
            return f"({s}).len() != 0"
        if isinstance(value.kind, (RecordType, NamespaceType, PydanticModelType)) or value.kind in (Type.DECIMAL_TUPLE, Type.DIGITS, Type.COUNT_PAIR, Type.STRUCT_ONE, Type.MONTH_RANGE, Type.STRUCT_TIME, Type.HSV):
            # These tuples are nonempty; records have default object truth. Evaluate even if always true.
            return f"{{ let _ = {s}; true }}"
        return f"{{ {s}; false }}"

    def stringify(self, value: Value, node: ast.AST) -> str:
        if value.kind == Type.CHESS_BOARD:
            self.error(node,"chess Board object display is unsupported; use fen()")
        if value.kind==Type.QRCODE:
            self.error(node,"qrcode QRCode object display is unsupported; use get_matrix()")
        if value.kind in (Type.QRMATRIX,Type.QRROW):
            return f"({value.text}).text()"
        if value.kind == Type.DRAWSVG_DRAWING:
            self.error(node,"drawsvg Drawing requires as_svg() for formatting")
        if value.kind == Type.MARKUP:
            return f"({value.text}).text()"
        if value.kind in (Type.CSS_SPECIFICITY,Type.PIL_PIXEL):
            return f"({value.text}).to_string()"
        if value.kind in (Type.YARL_URL, Type.YARL_QUERY):
            self.error(node, "whole yarl URL/query formatting is unsupported")
        if value.kind == Type.YARL_VALUES:
            return f"({value.text}).text()"
        if value.kind == Type.MULTI_DICT:
            self.error(node, "MultiDict object formatting is unsupported")
        if value.kind == Type.FROZEN_DICT:
            self.error(node, "frozendict object formatting is unsupported")
        if value.kind == Type.IMMUTABLE_MAP:
            self.error(node, "immutables.Map object formatting is unsupported")
        if value.kind == Type.RPDS_MAP:
            self.error(node, "rpds.HashTrieMap object formatting is unsupported")
        if value.kind==Type.EINOPS_MATRIX:self.error(node,"einops matrix formatting is unsupported")
        if value.kind in (Type.TREELIB_TREE,Type.TREELIB_NODE,Type.TREELIB_CHILDREN):self.error(node,"treelib object formatting is unsupported")
        if value.kind in (Type.ANYTREE_NODE,Type.ANYTREE_PATH):self.error(node,"anytree object formatting is unsupported")
        if value.kind==Type.RUSTWORKX_GRAPH:self.error(node,"rustworkx graph formatting is unsupported")
        if value.kind==Type.NETWORKX_GRAPH:self.error(node,"networkx Graph formatting is unsupported")
        if value.kind==Type.NETWORKX_NEIGHBORS:return f"({value.text}).text()"
        if value.kind==Type.CV2_RGB:self.error(node,"cv2 RGB formatting is unsupported")
        if value.kind==Type.SKIMAGE_GRAY:self.error(node,"skimage grayscale formatting is unsupported")
        if value.kind==Type.STATSMODELS_STATS:self.error(node,"statsmodels object formatting is unsupported")
        if value.kind==Type.SKLEARN_MATRIX:self.error(node,"sklearn matrix formatting is unsupported")
        if value.kind in (Type.MPMATH_INTEGER,Type.MPMATH_ROOT):return f"({value.text}).text()"
        if value.kind in (Type.SYMPY_SYMBOL,Type.SYMPY_POLY):return f"({value.text}).text()"
        if value.kind==Type.LLVM_INT_TYPE:return f"({value.text}).text()"
        if value.kind in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW):return f"({value.text}).text()"
        if value.kind==Type.PYARROW_ARRAY:self.error(node,"pyarrow Array formatting is unsupported")
        if value.kind in (Type.PYARROW_LIST,Type.PYARROW_CELL):return f"({value.text}).text()"
        if value.kind==Type.POLARS_SERIES:self.error(node,"polars Series formatting is unsupported")
        if value.kind in (Type.POLARS_LIST,Type.POLARS_CELL):return f"({value.text}).text()"
        if value.kind==Type.PANDAS_SERIES:self.error(node,"pandas Series formatting is unsupported")
        if value.kind==Type.PANDAS_SCALAR:return f"({value.text}).text()"
        if value.kind==Type.NUMPY_ARRAY:self.error(node,"numpy array formatting is unsupported")
        if value.kind in (Type.NUMPY_SHAPE,Type.NUMPY_SCALAR):return f"({value.text}).text()"
        if value.kind == Type.DOTENV_MAP:
            return f"({value.text}).text()"
        if value.kind == Type.BIDICT:
            self.error(node, "bidict object formatting is unsupported")
        if value.kind == Type.FROZEN_LIST:
            return f"({value.text}).to_string()"
        if value.kind == Type.LRU_CACHE:
            self.error(node, "LRUCache object formatting is unsupported")
        if value.kind in (Type.PVECTOR, Type.SORTED_LIST, Type.TOOLZ_GROUP, Type.ANNOTATED_GT, Type.ANNOTATED_MINLEN, Type.TYPE_DESCRIPTOR, Type.TYPE_ARGS, Type.PACKAGING_VERSION):
            return f"({value.text}).to_string()"
        if value.kind == Type.CONCURRENT_FUTURE:
            self.error(node, "Future objects cannot be formatted in this subset")
        if value.kind == Type.EVENT:
            self.error(node, "Event objects cannot be formatted in this subset")
        if value.kind == Type.SIMPLE_QUEUE:
            self.error(node, "SimpleQueue objects cannot be formatted in this subset")
        if value.kind in (Type.WEAK_ARRAY_REF, Type.WEAK_ARRAY_RESULT):
            self.error(node, "weakref values cannot be formatted in this subset")
        if value.kind == Type.DOCTEST_EXAMPLE:
            self.error(node, "whole doctest Examples cannot be formatted; read their fields")
        if value.kind in (Type.TOKEN_INFO, Type.TOKEN_COORD):
            return f"({value.text}).to_string()"
        if value.kind == Type.AST_NODE:
            self.error(node, "AST nodes cannot be formatted directly; use ast.dump()")
        if value.kind == Type.XML_ELEMENT:
            self.error(node, "an XML Element cannot be formatted; use .findtext()")
        if value.kind in (Type.XML_TEXT, Type.ENV_TEXT):
            return f'({value.text}).unwrap_or_else(|| String::from("None"))'
        if isinstance(value.kind, TomlTableType):
            self.error(node, "a whole TOML table cannot be formatted in this subset; print its fields")
        if value.kind == Type.CONFIG:
            self.error(node, "a ConfigParser cannot be formatted in this subset; use .get()")
        if value.kind in (Type.LOGGING_LOGGER, Type.LOGGING_HANDLER):
            self.error(node, "logging objects cannot be formatted in this subset")
        if value.kind == Type.ARGPARSE_PARSER:
            self.error(node, "an ArgumentParser cannot be formatted in this subset")
        if value.kind == Type.ARGPARSE_NAMESPACE:
            return f"({value.text}).text()"
        if value.kind == Type.SQL_CONNECTION:
            self.error(node, "a SQLite connection cannot be formatted; use execute(...).fetchone()")
        if value.kind == Type.TAR_ARCHIVE:
            self.error(node, "a TAR archive cannot be formatted; use getnames")
        if value.kind == Type.ZIP_ARCHIVE:
            self.error(node, "a ZIP archive cannot be formatted; use namelist or read")
        if value.kind == Type.CLICK_STREAM:
            self.error(node, "a StringIO stream cannot be formatted; use getvalue()")
        if value.kind == Type.IO_BUFFER:
            self.error(node, "a whole BytesIO buffer cannot be formatted in this subset")
        if value.kind == Type.BYTE_ARRAY:
            self.error(node, "a whole array cannot be formatted in this subset; use .tobytes()")
        if value.kind in (Type.BYTES, Type.TOKENS, Type.SQLPARSE_NAMES, Type.SYS_ARGV, Type.ZIP_NAMES, Type.TAR_NAMES, Type.TRACEBACK_LINES, Type.PATH_PARTS):
            return f"({value.text}).text()"
        if value.kind == Type.CSV_ROW:
            self.error(node, "a whole CSV row cannot be formatted in this subset; print its fields instead")
        if value.kind == Type.STR:
            return value.text
        if value.kind in (Type.INT, Type.CALENDAR_DAY):
            return f"({value.text}).to_string()"
        if value.kind == Type.FLOAT:
            return f"py_rt::fstr({value.text})"
        if value.kind == Type.COMPLEX:
            return f"({value.text}).text()"
        if value.kind == Type.ZONE_OFFSET:
            return f"({value.text}).to_string()"
        if isinstance(value.kind, PydanticModelType):
            self.error(node, "print BaseModel.model_dump(), not the model itself")
        if isinstance(value.kind, (RecordType, NamespaceType, AttrMapType, PydanticMapType)) or value.kind in (Type.DECIMAL_TUPLE, Type.DIGITS, Type.INT_LIST, Type.COUNT_PAIRS, Type.COUNT_PAIR, Type.STRUCT_ONE, Type.MONTH_RANGE, Type.STRUCT_TIME, Type.SQL_ROW, Type.HSV):
            return f"({value.text}).to_string()"
        if value.kind == Type.BOOL:
            return f'String::from(if {value.text} {{ "True" }} else {{ "False" }})'
        return f'{{ let _ = {value.text}; String::from("None") }}'

    def to_float(self, value: Value, node: ast.AST) -> str:
        if value.kind == Type.INT:
            return f"({value.text}) as f64"
        return self.require(value, Type.FLOAT, node)

    def real_component(self, value: Value, node: ast.AST) -> str:
        if value.kind == Type.BOOL:
            return f"if {value.text} {{ 1.0_f64 }} else {{ 0.0_f64 }}"
        if value.kind not in NUMBER:
            self.error(node, "complex components must be real numbers (int, float or bool)")
        return self.to_float(value, node)

    def as_complex(self, value: Value, node: ast.AST) -> Value:
        if value.kind == Type.COMPLEX:
            return value
        real = self.real_component(value, node)
        return Value(Type.COMPLEX, f"py_rt::complex({real}, 0.0_f64, {self.location(node)})")

    def unary(self, op: ast.unaryop, value: Value, node: ast.AST) -> Value:
        if isinstance(op, ast.Not):
            return Value(Type.BOOL, f"!({self.truth(value, node)})")
        if not isinstance(op, (ast.UAdd, ast.USub)):
            self.error(node, f"unsupported unary operator {type(op).__name__}")
        if value.kind == Type.COMPLEX:
            return value if isinstance(op, ast.UAdd) else Value(Type.COMPLEX, f"({value.text}).neg()")
        if value.kind not in NUMBER:
            self.error(node, "unary + and - require an int or float")
        if isinstance(op, ast.UAdd):
            return value
        if value.kind == Type.INT:
            return Value(Type.INT, f"py_rt::neg({value.text}, {self.location(node)})")
        return Value(Type.FLOAT, f"-({value.text})")

    def binary(self, op: ast.operator, left: Value, right: Value, node: ast.AST) -> Value:
        a, b = left.text, right.text
        loc = self.location(node)
        if isinstance(op, ast.Add) and left.kind == right.kind == Type.STR:
            return Value(Type.STR, f"({a}) + &({b})")
        if Type.COMPLEX in (left.kind, right.kind):
            operation = {ast.Add: "add", ast.Sub: "sub"}.get(type(op))
            if operation is None:
                self.error(node, "only addition and subtraction are supported for complex operands")
            a, b = self.as_complex(left, node).text, self.as_complex(right, node).text
            return Value(Type.COMPLEX, f"({a}).{operation}({b}, {loc})")
        if left.kind not in NUMBER or right.kind not in NUMBER:
            self.error(node, "this operator does not support these operand types")
        ints = left.kind == right.kind == Type.INT
        if isinstance(op, ast.Div):
            if ints:
                return Value(Type.FLOAT, f"py_rt::int_div({a}, {b}, {loc})")
            return Value(
                Type.FLOAT, f"py_rt::float_div({self.to_float(left, node)}, "
                f"{self.to_float(right, node)}, {loc})",
            )
        int_operations = {
            ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul",
            ast.FloorDiv: "floor_div", ast.Mod: "modulo", ast.Pow: "pow",
        }
        if ints and type(op) in int_operations:
            return Value(Type.INT, f"py_rt::{int_operations[type(op)]}({a}, {b}, {loc})")
        float_operations = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}
        if type(op) in float_operations:
            a = self.to_float(left, node)
            b = self.to_float(right, node)
            return Value(Type.FLOAT, f"({a}) {float_operations[type(op)]} ({b})")
        self.error(node, f"unsupported operator {type(op).__name__} for these numbers")
        raise AssertionError("unreachable")

    def comparison(
        self, op: ast.cmpop, left: Value, right: Value, node: ast.AST
    ) -> Value:
        if Type.CHESS_BOARD in (left.kind,right.kind):
            self.error(node,"chess Board comparison and identity are outside subset")
        if Type.MARKUP in (left.kind, right.kind):
            self.error(node, "Markup comparisons and identity are unsupported; use str(Markup) for ordinary string comparisons")
        if Type.DRAWSVG_DRAWING in (left.kind,right.kind):
            self.error(node,"drawsvg Drawing comparisons unsupported")
        if any(v.kind in (Type.QRCODE,Type.QRMATRIX,Type.QRROW) for v in (left,right)):
            self.error(node,"qrcode object/matrix/row comparison or identity outside subset")
        if Type.PIL_PIXEL in (left.kind,right.kind):
            self.error(node,"whole Pillow pixel tuple comparisons unsupported")
        if Type.CSS_SPECIFICITY in (left.kind, right.kind):
            self.error(node, "whole specificity tuple comparisons are unsupported; compare integer fields")
        if Type.CONCURRENT_FUTURE in (left.kind, right.kind):
            if (left.kind != right.kind or
                    not isinstance(op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq))):
                self.error(node, "Future supports only identity/equality with another Future")
            test = f"({left.text}).same(&({right.text}))"
            return Value(Type.BOOL, f"!({test})" if isinstance(op, (ast.IsNot, ast.NotEq)) else test)
        if Type.EVENT in (left.kind, right.kind):
            if (left.kind != right.kind or
                    not isinstance(op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq))):
                self.error(node, "Event supports only identity/equality with another Event")
            test = f"({left.text}).same(&({right.text}))"
            return Value(Type.BOOL, f"!({test})" if isinstance(op, (ast.IsNot, ast.NotEq)) else test)
        if Type.CLICK_STREAM in (left.kind, right.kind):
            self.error(node, "click StringIO comparisons are unsupported; compare getvalue() snapshots")
        if Type.SIMPLE_QUEUE in (left.kind, right.kind):
            self.error(node, "SimpleQueue object comparisons are unsupported")
        if Type.WEAK_ARRAY_REF in (left.kind, right.kind):
            self.error(node, "weak reference object comparisons are unsupported")
        if Type.WEAK_ARRAY_RESULT in (left.kind, right.kind):
            if (not isinstance(op, (ast.Is, ast.IsNot)) or
                    any(v.kind not in (Type.WEAK_ARRAY_RESULT, Type.BYTE_ARRAY, Type.NONE) for v in (left, right))):
                self.error(node, "weakref result supports only identity with array, result or None")
            def option(v: Value) -> str:
                if v.kind == Type.NONE:
                    return f"{{ let _ = {v.text}; None }}"
                if v.kind == Type.BYTE_ARRAY:
                    return f"Some({v.text})"
                return v.text
            test = f"py_array::weakref::same(&{option(left)}, &{option(right)})"
            return Value(Type.BOOL, f"!({test})" if isinstance(op, ast.IsNot) else test)
        if any(kind in (Type.YARL_URL, Type.YARL_QUERY) for kind in (left.kind, right.kind)):
            self.error(node, "whole yarl URL/query comparison or membership is unsupported")
        if Type.YARL_VALUES in (left.kind, right.kind):
            if left.kind != right.kind or not isinstance(op, (ast.Eq, ast.NotEq)):
                self.error(node, "yarl query value lists support only same-type == and !=")
            return Value(Type.BOOL, f"({left.text}) {COMPARE_RUST[type(op)]} ({right.text})")
        if Type.MULTI_DICT in (left.kind, right.kind):
            self.error(node, "MultiDict comparison and membership are unsupported")
        if Type.FROZEN_DICT in (left.kind, right.kind):
            self.error(node, "frozendict comparison and membership are unsupported")
        if Type.IMMUTABLE_MAP in (left.kind, right.kind):
            self.error(node, "immutables.Map comparison and membership are unsupported")
        if Type.RPDS_MAP in (left.kind, right.kind):
            self.error(node, "rpds.HashTrieMap comparison and membership are unsupported")
        if Type.EINOPS_MATRIX in (left.kind,right.kind):self.error(node,"einops matrix comparison and identity are unsupported")
        if any(v.kind in (Type.TREELIB_TREE,Type.TREELIB_CHILDREN) for v in (left,right)):
            self.error(node,"treelib Tree/children comparison and identity are unsupported")
        if Type.TREELIB_NODE in (left.kind,right.kind):
            if (left.kind!=right.kind or not isinstance(op,(ast.Is,ast.IsNot,ast.Eq,ast.NotEq))):
                self.error(node,"treelib supports Node identity/equality with another Node only")
            test=f"({left.text}).same(&({right.text}))"
            return Value(Type.BOOL,f"!({test})" if isinstance(op,(ast.IsNot,ast.NotEq)) else test)
        if Type.ANYTREE_PATH in (left.kind,right.kind):self.error(node,"anytree path comparison and identity are unsupported")
        if Type.ANYTREE_NODE in (left.kind,right.kind):
            if (left.kind!=right.kind or not isinstance(op,(ast.Is,ast.IsNot,ast.Eq,ast.NotEq))):
                self.error(node,"anytree supports Node identity/equality with another Node only")
            test=f"({left.text}).same(&({right.text}))"
            return Value(Type.BOOL,f"!({test})" if isinstance(op,(ast.IsNot,ast.NotEq)) else test)
        if Type.RUSTWORKX_GRAPH in (left.kind,right.kind):self.error(node,"rustworkx graph comparison and identity are unsupported")
        if any(v.kind in (Type.NETWORKX_GRAPH,Type.NETWORKX_NEIGHBORS) for v in (left,right)):self.error(node,"networkx object comparison and identity are unsupported")
        if Type.CV2_RGB in (left.kind,right.kind):self.error(node,"cv2 RGB comparison and identity are unsupported")
        if Type.SKIMAGE_GRAY in (left.kind,right.kind):self.error(node,"skimage grayscale comparison and identity are unsupported")
        if Type.STATSMODELS_STATS in (left.kind,right.kind):self.error(node,"statsmodels object comparison and identity are unsupported")
        if Type.SKLEARN_MATRIX in (left.kind,right.kind):self.error(node,"sklearn matrix comparison and identity are unsupported")
        if any(k in (Type.MPMATH_INTEGER,Type.MPMATH_ROOT) for k in (left.kind,right.kind)):
            self.error(node,"mpmath comparison and identity are unsupported")
        if any(k in (Type.SYMPY_SYMBOL,Type.SYMPY_POLY) for k in (left.kind,right.kind)):
            self.error(node,"sympy comparison and identity are unsupported")
        if Type.LLVM_INT_TYPE in (left.kind,right.kind):self.error(node,"llvmlite IntType comparisons and identity are unsupported")
        if any(k in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW) for k in (left.kind,right.kind)):
            self.error(node,"duckdb result comparisons and membership are unsupported")
        if any(k in (Type.PYARROW_ARRAY,Type.PYARROW_LIST) for k in (left.kind,right.kind)):
            self.error(node,"pyarrow Array/list comparisons and membership are unsupported")
        if Type.PYARROW_CELL in (left.kind,right.kind):
            if not isinstance(op,(ast.Is,ast.IsNot)) or {left.kind,right.kind}!={Type.PYARROW_CELL,Type.NONE}:
                self.error(node,"pyarrow cell supports only identity with None")
            test=(f"{{ let c={left.text}; let _={right.text}; c.is_none() }}"
                  if left.kind==Type.PYARROW_CELL else f"{{ let _={left.text}; ({right.text}).is_none() }}")
            return Value(Type.BOOL,f"!({test})" if isinstance(op,ast.IsNot) else test)
        if any(k in (Type.POLARS_SERIES,Type.POLARS_LIST) for k in (left.kind,right.kind)):
            self.error(node,"polars Series/list comparisons and membership are unsupported")
        if Type.POLARS_CELL in (left.kind,right.kind):
            if not isinstance(op,(ast.Is,ast.IsNot)) or {left.kind,right.kind}!={Type.POLARS_CELL,Type.NONE}:
                self.error(node,"polars cell supports only identity with None")
            test=(f"{{ let c={left.text}; let _={right.text}; c.is_none() }}"
                  if left.kind==Type.POLARS_CELL else f"{{ let _={left.text}; ({right.text}).is_none() }}")
            return Value(Type.BOOL,f"!({test})" if isinstance(op,ast.IsNot) else test)
        if any(k in (Type.PANDAS_SERIES,Type.PANDAS_SCALAR) for k in (left.kind,right.kind)):
            self.error(node,"pandas value comparisons and membership are unsupported")
        if any(k in (Type.NUMPY_ARRAY,Type.NUMPY_SHAPE,Type.NUMPY_SCALAR) for k in (left.kind,right.kind)):
            self.error(node,"numpy value comparisons and membership are unsupported")
        if Type.DOTENV_MAP in (left.kind,right.kind):
            self.error(node,"dotenv comparison and membership are unsupported")
        if Type.BIDICT in (left.kind, right.kind):
            self.error(node, "bidict comparison and membership are unsupported")
        if Type.PVECTOR in (left.kind, right.kind):
            self.error(node, "pvector comparison and membership are unsupported")
        if Type.FROZEN_LIST in (left.kind, right.kind):
            self.error(node, "FrozenList comparison and membership are unsupported")
        if Type.SORTED_LIST in (left.kind, right.kind):
            self.error(node, "SortedList comparison and membership are unsupported")
        if Type.LRU_CACHE in (left.kind, right.kind):
            if left.kind != Type.STR or right.kind != Type.LRU_CACHE or not isinstance(op, (ast.In, ast.NotIn)):
                self.error(node, "LRUCache supports only str membership comparisons")
            test = f"({right.text}).contains({left.text}, {self.location(node)})"
            return Value(Type.BOOL, f"!({test})" if isinstance(op, ast.NotIn) else test)
        if Type.TOOLZ_GROUP in (left.kind, right.kind):
            if left.kind != right.kind or not isinstance(op, (ast.Eq, ast.NotEq)):
                self.error(node, "toolz group supports only == and != between groups")
            return Value(Type.BOOL, f"({left.text}) {COMPARE_RUST[type(op)]} ({right.text})")
        if Type.PACKAGING_VERSION in (left.kind, right.kind):
            if left.kind != right.kind or not isinstance(op, (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                self.error(node, "packaging Version supports only six comparisons between Version objects")
            token = COMPARE_RUST[type(op)]
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        if left.kind in (Type.TYPE_DESCRIPTOR, Type.TYPE_ARGS) or right.kind in (Type.TYPE_DESCRIPTOR, Type.TYPE_ARGS):
            if left.kind == right.kind == Type.TYPE_DESCRIPTOR and isinstance(op, (ast.Eq, ast.NotEq, ast.Is, ast.IsNot)):
                token = "==" if isinstance(op, (ast.Eq, ast.Is)) else "!="
            elif left.kind == right.kind == Type.TYPE_ARGS and isinstance(op, (ast.Eq, ast.NotEq)):
                token = "==" if isinstance(op, ast.Eq) else "!="
            else:
                self.error(node, "typing_extensions supports descriptor equality/identity and tuple equality only")
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        token = COMPARE_RUST.get(type(op))
        if token is None:
            self.error(node, f"unsupported comparison {type(op).__name__}")
        metadata = (Type.ANNOTATED_GT, Type.ANNOTATED_MINLEN)
        if left.kind in metadata or right.kind in metadata:
            if not (left.kind in metadata and right.kind in metadata and isinstance(op, (ast.Eq, ast.NotEq))):
                self.error(node, "annotated_types metadata supports only == and != between supported records")
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        if isinstance(left.kind, (PydanticModelType, PydanticMapType)) or isinstance(right.kind, (PydanticModelType, PydanticMapType)):
            if not (isinstance(left.kind, PydanticMapType) and isinstance(right.kind, PydanticMapType)
                    and isinstance(op, (ast.Eq, ast.NotEq))):
                self.error(node, "only == and != between supported model_dump mappings are supported")
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        if isinstance(left.kind, AttrMapType) or isinstance(right.kind, AttrMapType):
            if not (isinstance(left.kind, AttrMapType) and isinstance(right.kind, AttrMapType)
                    and isinstance(op, (ast.Eq, ast.NotEq))):
                self.error(node, "cattrs mappings support only equality/inequality with another supported mapping")
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        if isinstance(left.kind, NamespaceType) and isinstance(right.kind, NamespaceType):
            if not isinstance(op, (ast.Eq, ast.NotEq)):
                self.error(node, "SimpleNamespace supports == and != but not ordering")
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        if isinstance(left.kind, RecordType) and isinstance(right.kind, RecordType):
            if not isinstance(op, (ast.Eq, ast.NotEq)):
                if left.kind.origin == "attrs" or right.kind.origin == "attrs":
                    self.error(node, "these @attrs.define records support equality but not ordering")
                self.error(node, "these @dataclass records support equality but not ordering")
            # No short-cut based on class alone: both expressions must run.
            return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")
        if Type.DOCTEST_EXAMPLE in (left.kind, right.kind):
            self.error(node, "whole doctest Example comparisons are unsupported")
        if any(kind in (Type.TOKEN_INFO, Type.TOKEN_COORD) for kind in (left.kind, right.kind)):
            self.error(node, "whole tokenize value comparisons are unsupported")
        if Type.AST_NODE in (left.kind, right.kind):
            self.error(node, "AST node comparisons are unsupported")
        if Type.XML_ELEMENT in (left.kind, right.kind):
            self.error(node, "comparing XML Elements is unsupported")
        if Type.XML_TEXT in (left.kind, right.kind):
            if (not isinstance(op, (ast.Eq, ast.NotEq)) or
                    any(v.kind not in (Type.XML_TEXT, Type.STR, Type.NONE) for v in (left, right))):
                self.error(node, "XML text supports == and != with str, None or another XML text value")
            def option(v: Value) -> str:
                if v.kind == Type.NONE:
                    return f"{{ let _ = {v.text}; None::<String> }}"
                return f"Some({v.text})" if v.kind == Type.STR else v.text
            return Value(Type.BOOL, f"({option(left)}) {token} ({option(right)})")
        if Type.ENV_TEXT in (left.kind, right.kind):
            if (not isinstance(op, (ast.Eq, ast.NotEq)) or
                    any(v.kind not in (Type.ENV_TEXT, Type.STR, Type.NONE) for v in (left, right))):
                self.error(node, "environment text supports == and != with str, None or another environment text value")
            def option(v: Value) -> str:
                if v.kind == Type.NONE:
                    return f"{{ let _ = {v.text}; None::<String> }}"
                return f"Some(({v.text}).clone())" if v.kind == Type.STR else v.text
            return Value(Type.BOOL, f"({option(left)}) {token} ({option(right)})")
        if left.kind != right.kind and {left.kind, right.kind} != {Type.INT, Type.CALENDAR_DAY}:
            self.error(node, "comparison operands must have the same type")
        if isinstance(left.kind, TomlTableType):
            self.error(node, "comparing TOML tables is unsupported")
        if left.kind == Type.CONFIG:
            self.error(node, "comparing ConfigParser objects is unsupported")
        if left.kind in (Type.LOGGING_LOGGER, Type.LOGGING_HANDLER):
            self.error(node, "logging object comparisons are unsupported")
        if left.kind == Type.ARGPARSE_PARSER:
            self.error(node, "ArgumentParser comparisons are unsupported")
        if left.kind == Type.ARGPARSE_NAMESPACE and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "argparse Namespace supports only == and !=")
        if left.kind == Type.SQL_CONNECTION:
            self.error(node, "SQLite connection comparisons are unsupported")
        if left.kind == Type.TAR_ARCHIVE:
            self.error(node, "TAR archive comparisons are unsupported")
        if left.kind == Type.TRACEBACK_LINES and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "traceback result lists support only == and !=")
        if left.kind == Type.TAR_NAMES and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "TAR name lists support only == and !=")
        if left.kind == Type.ZIP_ARCHIVE:
            self.error(node, "ZIP archive comparisons are unsupported")
        if left.kind == Type.ZIP_NAMES and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "ZIP name lists support only == and !=")
        if left.kind == Type.IO_BUFFER:
            self.error(node, "whole BytesIO buffer comparisons are unsupported")
        if left.kind == Type.BYTE_ARRAY:
            self.error(node, "whole-array comparisons are not supported; compare .tobytes() snapshots")
        if left.kind == Type.BYTES and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "bytes support only == and != in this subset")
        if left.kind == Type.SYS_ARGV and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "sys.argv supports only == and != in this subset")
        if left.kind == Type.SQLPARSE_NAMES and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node,"sqlparse list supports only == and !=")
        if left.kind == Type.TOKENS and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "token lists support only == and != in this subset")
        if left.kind == Type.CSV_ROW and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "CSV rows support only == and != in this subset")
        if left.kind == Type.NONE and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "only == and != are supported on None")
        if left.kind == Type.COMPLEX and not isinstance(op, (ast.Eq, ast.NotEq)):
            self.error(node, "complex values do not support ordering")
        return Value(Type.BOOL, f"({left.text}) {token} ({right.text})")

    def holidays_country_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("holidays", "country_holidays")

    def holidays_validate(self, node: ast.Call) -> None:
        if (len(node.args) != 1
                or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not str or node.args[0].value != "US"
                or len(node.keywords) != 1 or node.keywords[0].arg != "years"
                or not isinstance(node.keywords[0].value, ast.List)
                or len(node.keywords[0].value.elts) != 1
                or not isinstance(node.keywords[0].value.elts[0], ast.Constant)
                or type(node.keywords[0].value.elts[0].value) is not int
                or node.keywords[0].value.elts[0].value != 2024):
            self.error(node, "holidays requires exact country_holidays('US', years=[2024])")

    def compare(self, node: ast.Compare, scope: Scope) -> Value:
        if any(self.holidays_country_call(x) for x in [node.left, *node.comparators]):
            if (len(node.ops) != 1 or not isinstance(node.ops[0], (ast.In, ast.NotIn))
                    or not self.holidays_country_call(node.comparators[0])):
                self.error(node, "holidays supports only a single literal date in/not in comparison")
            self.holidays_validate(node.comparators[0])
            key = node.left
            if (not isinstance(key, ast.Constant) or type(key.value) is not str
                    or not re.fullmatch(r"2024-[0-9]{2}-[0-9]{2}", key.value)):
                self.error(key, "holidays requires a valid literal ASCII 2024-MM-DD date")
            month, day = int(key.value[5:7]), int(key.value[8:10])
            if not 1 <= month <= 12 or not 1 <= day <= (31,29,31,30,31,30,31,31,30,31,30,31)[month-1]:
                self.error(key, "holidays requires a valid literal ASCII 2024-MM-DD date")
            self.needs_holidays = True
            pred = f"py_holidays::contains({month}, {day})"
            return Value(Type.BOOL, f"!({pred})" if isinstance(node.ops[0], ast.NotIn) else pred)
        # Match objects are never represented as bool values in user code.
        if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Is, ast.IsNot)):
            a, b = node.left, node.comparators[0]
            for result, other in ((a, b), (b, a)):
                if self.is_fullmatch(result) and isinstance(other, ast.Constant) and other.value is None:
                    test = self.re_test(result, scope)
                    return Value(Type.BOOL, test if isinstance(node.ops[0], ast.IsNot) else f"!({test})")
        values = [self.expr(item, scope) for item in [node.left, *node.comparators]]
        if len(node.ops) != 1 and any(v.kind == Type.LRU_CACHE for v in values):
            self.error(node, "chained LRUCache membership is unsupported")
        if len(node.ops) != 1 and any(v.kind == Type.WEAK_ARRAY_RESULT for v in values):
            self.error(node, "chained weakref result comparisons are unsupported")
        if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Is, ast.IsNot)):
            a, b = node.left, node.comparators[0]
            for value, other in ((values[0], b), (values[1], a)):
                if value.kind in (Type.XML_TEXT, Type.ENV_TEXT) and isinstance(other, ast.Constant) and other.value is None:
                    predicate = "is_some" if isinstance(node.ops[0], ast.IsNot) else "is_none"
                    return Value(Type.BOOL, f"({value.text}).{predicate}()")
        names = [self.ident("cmp") for _ in values]
        result = "true"
        for i in reversed(range(len(node.ops))):
            a, b = values[i], values[i + 1]
            test = self.comparison(
                node.ops[i], Value(a.kind, names[i]), Value(b.kind, names[i + 1]), node
            ).text
            if i + 1 < len(node.ops):
                test = f"({test}) && {result}"
            result = f"{{ let {names[i+1]} = {b.text}; {test} }}"
        return Value(Type.BOOL, f"{{ let {names[0]} = {values[0].text}; {result} }}")

    def fstring(self, node: ast.JoinedStr, scope: Scope) -> Value:
        parts = []
        for piece in node.values:
            if isinstance(piece, ast.FormattedValue):
                if piece.conversion not in (-1, ord("s")) or piece.format_spec is not None:
                    self.error(piece, "f-strings support interpolation without format specifiers")
                parts.append(self.stringify(self.expr(piece.value, scope), piece.value))
            elif isinstance(piece, ast.Constant) and type(piece.value) is str:
                parts.append(self.constant(piece).text)
            else:
                self.error(piece, "unsupported f-string element")
        if not parts:
            return Value(Type.STR, "String::new()")
        return Value(Type.STR, f"[{', '.join(parts)}].concat()")

    def cairosvg_output(self,node:ast.Call,scope:Scope)->Value|None:
        # Recognize the exact output expression inside a single print. Other
        # byte/string operations cannot silently claim Cairo PNG byte parity.
        if len(node.args)!=1 or node.keywords:
            return None
        outer=node.args[0]
        if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute)
                or outer.func.attr!="decode" or not isinstance(enc:=outer.func.value,ast.Call)
                or self.module_member(enc.func)!=("base64","b64encode")
                or len(enc.args)!=1 or enc.keywords or not isinstance(svg:=enc.args[0],ast.Call)
                or self.module_member(svg.func)!=("cairosvg","svg2png")):
            return None
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin("print",scope) or self.declared("print")):
            self.error(node,"CairoSVG output requires unshadowed print")
        if (len(outer.args)!=1 or outer.keywords or not isinstance(outer.args[0],ast.Constant)
                or type(outer.args[0].value) is not str or outer.args[0].value!="ascii"):
            self.error(outer,"CairoSVG requires immediate base64 decode('ascii')")
        if (svg.args or len(svg.keywords)!=1 or svg.keywords[0].arg!="bytestring"
                or not isinstance(arg:=svg.keywords[0].value,ast.Constant) or type(arg.value) is not bytes):
            self.error(svg,"CairoSVG requires one literal bytestring keyword")
        wire=arg.value
        invalid="CairoSVG source outside canonical rectangle grammar"
        if len(wire)>256:
            self.error(arg,invalid)
        match=re.fullmatch(rb'<svg xmlns="http://www\.w3\.org/2000/svg" width="([1-9][0-9]{0,2})" height="([1-9][0-9]{0,2})"><rect x="(0|[1-9][0-9]{0,2})" y="(0|[1-9][0-9]{0,2})" width="([1-9][0-9]{0,2})" height="([1-9][0-9]{0,2})" fill="#([0-9A-Fa-f]{6})"/></svg>',wire)
        if match is None:
            self.error(arg,invalid)
        w,h,x,y,rw,rh=(int(v) for v in match.groups()[:6])
        if (not all(1<=n<=256 for n in (w,h,rw,rh)) or not 0<=x<=255 or not 0<=y<=255 or x+rw>w or y+rh>h):
            self.error(arg,invalid)
        self.needs_cairosvg=self.needs_bytes=True
        self.used_byte_codecs.update(("zlib","base64"))
        data='b"'+''.join(f"\\x{n:02x}" for n in wire)+'"'
        return Value(Type.NONE,f'{{ let t=py_cairosvg::render({data},{self.location(node)}); py_rt::print(&[t]," ","\\n"); }}')

    def print_call(self, node: ast.Call, scope: Scope) -> Value:
        output=self.cairosvg_output(node,scope)
        if output is not None:
            return output
        # print(a, mutate(a), sep=...) evaluates every argument before
        # displaying any object. Preserve mutable aliases, not snapshots.
        args = [self.expr(arg, scope) for arg in node.args]
        names = [self.ident("print") for _ in args]
        defaults = {"sep": 'String::from(" ")', "end": 'String::from("\\n")'}
        code = [f"let {name} = {arg.text};" for name, arg in zip(names, args)]
        seen: set[str] = set()
        for keyword in node.keywords:
            name = keyword.arg
            if name not in defaults or name in seen:
                self.error(keyword, "print supports only sep= and end= keyword arguments")
            seen.add(name)
            value = self.expr(keyword.value, scope)
            if value.kind == Type.NONE:
                text = f"{{ {value.text}; {defaults[name]} }}"
            else:
                text = self.require(value, Type.STR, keyword.value)
            code.append(f"let py_{name} = {text};")
        for name, value in defaults.items():
            if name not in seen:
                code.append(f"let py_{name} = {value};")
        values = [self.stringify(Value(arg.kind, name), src) for name, arg, src in zip(names, args, node.args)]
        code.append(f"let py_values: &[String] = &[{', '.join(values)}];")
        code.append("py_rt::print(py_values, &py_sep, &py_end);")
        return Value(Type.NONE, "{ " + " ".join(code) + " }")

    def math_call(self, member: str, node: ast.Call, arg: Value) -> Value:
        loc = self.location(node)
        if member == "isqrt":
            value = self.require(arg, Type.INT, node.args[0])
            return Value(Type.INT, f"py_rt::isqrt({value}, {loc})")
        if member in {"floor", "ceil", "trunc"}:
            if arg.kind == Type.INT:
                return arg
            value = self.require(arg, Type.FLOAT, node.args[0])
            return Value(Type.INT, f"py_rt::float_to_int(({value}).{member}(), {loc})")
        if member in {"sqrt", "fabs"}:
            value = self.to_float(arg, node.args[0])
            if member == "sqrt":
                return Value(Type.FLOAT, f"py_rt::sqrt({value}, {loc})")
            return Value(Type.FLOAT, f"({value}).abs()")
        self.error(node, f"unsupported math call {member!r}")
        raise AssertionError("unreachable")

    def operator_call(self, member: str, node: ast.Call, values: list[Value]) -> Value:
        if member in OPERATOR_BINARY:
            return self.binary(OPERATOR_BINARY[member](), values[0], values[1], node)
        if member in OPERATOR_COMPARE:
            return self.comparison(OPERATOR_COMPARE[member](), values[0], values[1], node)
        if member in OPERATOR_UNARY:
            return self.unary(OPERATOR_UNARY[member](), values[0], node)
        first = values[0]
        if member == "abs":
            return self.single_builtin("abs", node, first)
        if member == "truth":
            return Value(Type.BOOL, self.truth(first, node))
        if member == "index":
            if first.kind == Type.BOOL:
                return self.single_builtin("int", node, first)
            return Value(Type.INT, self.require(first, Type.INT, node.args[0]))
        if member in {"concat", "contains"}:
            a = self.require(first, Type.STR, node.args[0])
            b = self.require(values[1], Type.STR, node.args[1])
            if member == "concat":
                return self.binary(ast.Add(), first, values[1], node)
            # Rust evaluates receiver before the argument, as Python evaluates a, b.
            return Value(Type.BOOL, f"({a}).contains(({b}).as_str())")
        raise AssertionError(f"unimplemented operator adapter: {member}")

    def bisect_call(self, member: str, node: ast.Call, scope: Scope) -> Value:
        sequence, key = node.args
        if not isinstance(sequence, (ast.List, ast.Tuple)):
            self.error(sequence, f"bisect.{member} requires a list or tuple display in this subset")
        # A Vec display preserves left-to-right evaluation, including elements
        # never selected by the search. Evaluate the target only after all of it.
        items = [self.require(self.expr(e, scope), Type.INT, e) for e in sequence.elts]
        target = self.require(self.expr(key, scope), Type.INT, key)
        after_equals = "true" if member == "bisect_right" else "false"
        return Value(Type.INT,
                     f"py_rt::bisect_int(vec![{', '.join(items)}], {target}, {after_equals})")

    def median_call(self, node: ast.Call, scope: Scope) -> Value:
        sequence = node.args[0]
        if not isinstance(sequence, (ast.List, ast.Tuple)):
            self.error(sequence, "statistics.median requires a list or tuple display in this subset")
        if not sequence.elts:
            self.error(sequence, "statistics.median: no median for empty data")

        values = []
        element_kind = None
        for item in sequence.elts:
            value = self.expr(item, scope)
            if value.kind not in NUMBER or (
                element_kind is not None and value.kind != element_kind
            ):
                self.error(item, "statistics.median requires all int or all float elements")
            element_kind = value.kind
            values.append(value.text)

        # A display has a known length; the odd int case must remain an int.
        # Rust evaluates the Vec elements in source order before sorting.
        data = f"vec![{', '.join(values)}]"
        if element_kind == Type.FLOAT:
            return Value(Type.FLOAT, f"py_rt::median_float({data}, {self.location(node)})")
        if len(values) % 2:
            return Value(Type.INT, f"py_rt::median_int_odd({data})")
        return Value(Type.FLOAT, f"py_rt::median_int_even({data})")

    def fraction_attribute(self, node: ast.Attribute, scope: Scope) -> Value:
        # Match the imported constructor, not arbitrary objects sharing its name.
        # Only the int projection escapes; Fraction is not a first-class type.
        call = node.value
        if node.attr not in FRACTION_FIELDS:
            self.error(node, "a Fraction supports only .numerator or .denominator in this subset")
        if (len(call.args) != 2 or call.keywords
                or any(isinstance(arg, ast.Starred) for arg in call.args)):
            self.error(call, "fractions.Fraction expects 2 positional int arguments")
        n, d = [self.require(self.expr(arg, scope), Type.INT, arg) for arg in call.args]
        index = FRACTION_FIELDS[node.attr]
        return Value(Type.INT, f"py_rt::fraction_pair({n}, {d}, {self.location(call)}).{index}")

    def reduce_call(self, node: ast.Call, scope: Scope) -> Value:
        callback, source, initial = node.args
        fn = self.functions.get(callback.id) if isinstance(callback, ast.Name) else None
        if fn is None or callback.id in scope.variables:
            self.error(callback, "functools.reduce requires the direct name of a user-defined function")
        if tuple(kind for _, kind in fn.arguments) != (Type.INT, Type.INT) or fn.result != Type.INT:
            self.error(callback, "functools.reduce callback must have signature (int, int) -> int")
        if not isinstance(source, (ast.List, ast.Tuple)):
            self.error(source, "functools.reduce requires an inline list or tuple of int expressions")
        items = [self.require(self.expr(e, scope), Type.INT, e) for e in source.elts]
        start = self.require(self.expr(initial, scope), Type.INT, initial)
        # Keep the display eager. Sequential pushes also avoid embedding nested
        # reduce calls in nested vec! macro invocations or large stack arrays.
        name = self.ident("reduce_items")
        pushes = " ".join(f"{name}.push({item});" for item in items)
        display = f"{{ let mut {name} = Vec::with_capacity({len(items)}); {pushes} {name} }}"
        return Value(Type.INT, f"py_rt::reduce_int({fn.rust_name}, {display}, {start})")

    def counter_call(self, constructor: ast.Call, method: str, node: ast.Call, scope: Scope) -> Value:
        if method != "most_common":
            self.error(node.func, "collections.Counter supports only .most_common(n) in this subset")
        if len(node.args) != 1:
            self.error(node, "most_common(n) expects one positional int argument")
        if (len(constructor.args) != 1 or constructor.keywords
                or isinstance(constructor.args[0], ast.Starred)):
            self.error(constructor, "collections.Counter expects one positional inline list or tuple")
        source = constructor.args[0]
        if not isinstance(source, (ast.List, ast.Tuple)):
            self.error(source, "collections.Counter requires an inline list or tuple of int expressions")
        items = [self.require(self.expr(e, scope), Type.INT, e) for e in source.elts]
        n = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
        # All elements and the Counter itself must be evaluated before n. Use
        # statements rather than nested vec! macros for long or nested calls.
        values = self.ident("counter_items")
        counts = self.ident("counts")
        pushes = " ".join(f"{values}.push({item});" for item in items)
        return Value(Type.COUNT_PAIRS,
                     f"{{ let mut {values} = Vec::with_capacity({len(items)}); {pushes} "
                     f"let {counts} = py_rt::counter_int({values}); {counts}.most_common({n}) }}")

    def namespace_call(self, node: ast.Call, scope: Scope) -> Value:
        if node.args:
            self.error(node, "SimpleNamespace only accepts explicit keyword fields in this subset")
        # Emit a statement per field, in Python evaluation order. No nested
        # vec! macro expansion, stack-sized array, or duplicate evaluations.
        fields: set[str] = set()
        entries = self.ident("ns_entries")
        lines = [f"let mut {entries} = Vec::with_capacity({len(node.keywords)});"]
        for field in node.keywords:
            key = field.arg
            if key is None:
                self.error(field, "SimpleNamespace does not support ** expansion")
            if not self.public_record_name(key) or key in fields:
                self.error(field, f"unsupported or repeated SimpleNamespace field {key!r}")
            fields.add(key)
            value = self.require(self.expr(field.value, scope), Type.INT, field.value)
            lines.append(f"{entries}.push(({rust_string(key)}, {value}));")
        lines.append(f"py_rt::IntNamespace::new({entries})")
        return Value(NamespaceType(frozenset(fields)), "{ " + " ".join(lines) + " }")

    def adapter_call(self, module: str, member: str, node: ast.Call, scope: Scope) -> Value:
        count = MODULES[module].functions.get(member)
        if count is None:
            self.error(node.func, f"unsupported {module} call {member!r}")
        if len(node.args) != count:
            suffix = "" if count == 1 else "s"
            self.error(node, f"{module}.{member} expects {count} positional argument{suffix}")
        if (module, member) == ("unicodedata", "normalize"):
            # NFC is idempotent. Validate *all* adjacent calls and then lower
            # one operation; the single live string expression still executes.
            while True:
                if node.keywords or len(node.args) != 2 or any(isinstance(a, ast.Starred) for a in node.args):
                    self.error(node, "unicodedata.normalize expects 2 positional arguments")
                form, arg = node.args
                if not isinstance(form, ast.Constant) or form.value != "NFC":
                    self.error(form, "unicodedata.normalize requires the literal 'NFC' in this subset")
                if not isinstance(arg, ast.Call) or self.module_member(arg.func) != (module, member):
                    break
                node = arg
            value = self.require(self.expr(arg, scope), Type.STR, arg)
            self.needs_nfc = True
            return Value(Type.STR, f"py_nfc::normalize({value})")
        if module == "keyword":
            arg = node.args[0]
            text = self.require(self.expr(arg, scope), Type.STR, arg)
            self.needs_keyword = True
            return Value(Type.BOOL, f"py_keyword::{member}(&({text}))")
        if (module, member) == ("stringprep", "in_table_a1"):
            arg = node.args[0]
            text = self.require(self.expr(arg, scope), Type.STR, arg)
            self.needs_a1 = True
            return Value(Type.BOOL, f"py_stringprep::in_table_a1(&({text}), {self.location(node)})")
        if (module, member) == ("textwrap", "dedent"):
            # Once the longest common indent and all horizontal-only lines have
            # been removed, dedent is idempotent. Validate every nested call,
            # then evaluate the original string expression exactly once.
            arg = node.args[0]
            while isinstance(arg, ast.Call) and self.module_member(arg.func) == ("textwrap", "dedent"):
                if arg.keywords or len(arg.args) != 1 or isinstance(arg.args[0], ast.Starred):
                    self.error(arg, "textwrap.dedent expects 1 positional argument")
                arg = arg.args[0]
            text = self.require(self.expr(arg, scope), Type.STR, arg)
            return Value(Type.STR, f"py_rt::dedent({text})")
        if (module, member) == ("copy", "copy"):
            # Lower a chain of direct copies as a flat loop rather than building
            # a recursively nested Rust expression. Each step still allocates a
            # new outer list, and the innermost source is evaluated only once.
            arg, depth = node.args[0], 1
            while isinstance(arg, ast.Call) and self.module_member(arg.func) == ("copy", "copy"):
                if arg.keywords or len(arg.args) != 1 or isinstance(arg.args[0], ast.Starred):
                    self.error(arg, "copy.copy expects 1 positional argument")
                arg, depth = arg.args[0], depth + 1
            source = self.require(self.expr(arg, scope), Type.INT_LIST, arg)
            first = f"({source}).shallow_copy()"
            if depth == 1:
                return Value(Type.INT_LIST, first)
            temp = self.ident("copy")
            return Value(Type.INT_LIST, f"{{ let mut {temp} = {first}; "
                         f"for _ in 1..{depth} {{ {temp} = {temp}.shallow_copy(); }} {temp} }}")
        if (module, member) == ("typing", "cast"):
            hint, value = node.args
            # Only erase a lookup guaranteed to be side-effect-free: the compiler
            # reserves these four builtins in both local and module bindings.
            if not isinstance(hint, ast.Name) or hint.id not in {"int", "float", "bool", "str"}:
                self.error(hint, "typing.cast requires bare int, float, bool or str as its first argument")
            # No conversion, runtime type check, copy or duplicate evaluation.
            return self.expr(value, scope)
        if module == "functools":
            return self.reduce_call(node, scope)
        if module == "bisect":
            return self.bisect_call(member, node, scope)
        if module == "itertools":
            self.error(node, f"itertools.{member} is only supported inside a for loop header")
        if module == "heapq":
            first = node.args[0]
            if not isinstance(first, ast.Name):
                self.error(first, f"heapq.{member} requires a named list[int] in this subset")
            heap = self.require(self.expr(first, scope), Type.INT_LIST, first)
            if member == "heappush":
                item = self.require(self.expr(node.args[1], scope), Type.INT, node.args[1])
                return Value(Type.NONE, f"({heap}).push({item})")
            return Value(Type.INT, f"({heap}).pop({self.location(node)})")
        if module == "statistics" and member == "median":
            return self.median_call(node, scope)
        if module == "fractions" and member == "Fraction":
            self.error(node, "fractions.Fraction must have an immediate .numerator or .denominator")
        if module == "decimal" and member == "Decimal":
            self.error(node, "decimal.Decimal requires an immediate .as_tuple() in this subset")
        if module == "collections":
            self.error(node, "collections.Counter requires an immediate .most_common(n) in this subset")
        values = [self.expr(arg, scope) for arg in node.args]
        if module == "colorsys":
            args = [self.require(value, Type.FLOAT, arg) for value, arg in zip(values, node.args)]
            self.needs_colorsys = True
            return Value(Type.HSV, f"py_colorsys::checked_rgb_to_hsv({args[0]}, {args[1]}, {args[2]}, {self.location(node)})")
        if module == "calendar":
            args = [self.require(value, Type.INT, arg) for value, arg in zip(values, node.args)]
            self.needs_calendar = True
            if member == "isleap":
                return Value(Type.BOOL, f"py_calendar::isleap({args[0]})")
            assert member == "monthrange"
            return Value(Type.MONTH_RANGE, f"py_calendar::monthrange({args[0]}, {args[1]}, {self.location(node)})")
        if module == "math":
            return self.math_call(member, node, values[0])
        if module == "cmath" and member == "phase":
            arg = self.as_complex(values[0], node.args[0])
            return Value(Type.FLOAT, f"({arg.text}).phase({self.location(node)})")
        if module == "operator":
            return self.operator_call(member, node, values)
        raise AssertionError(f"unimplemented module adapter: {module}")

    def single_builtin(self, name: str, node: ast.Call, arg: Value) -> Value:
        loc = self.location(node)
        if name == "len":
            if arg.kind in (Type.TREELIB_TREE,Type.TREELIB_CHILDREN):return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind==Type.ANYTREE_PATH:return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind in (Type.NETWORKX_GRAPH,Type.NETWORKX_NEIGHBORS):return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW):return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind in (Type.PYARROW_ARRAY,Type.PYARROW_LIST):return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind in (Type.POLARS_SERIES,Type.POLARS_LIST):return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind==Type.PANDAS_SERIES:return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind in (Type.NUMPY_ARRAY,Type.NUMPY_SHAPE):return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind in (Type.QRMATRIX,Type.QRROW):
                return Value(Type.INT,f"({arg.text}).len()")
            if arg.kind == Type.MARKUP:
                return Value(Type.INT, f"({arg.text}).len()")
            if arg.kind in (Type.CSS_SPECIFICITY,Type.PIL_PIXEL):
                return Value(Type.INT, f"({arg.text}).len()")
            if arg.kind == Type.FROZEN_LIST:
                return Value(Type.INT, f"({arg.text}).len()")
            if arg.kind == Type.TYPE_ARGS:
                return Value(Type.INT, f"({arg.text}).len()")
            if isinstance(arg.kind, (TomlTableType, AttrMapType, PydanticMapType)):
                return Value(Type.INT, f"({arg.text}).len()")
            if arg.kind in (Type.YARL_QUERY, Type.YARL_VALUES, Type.MULTI_DICT, Type.FROZEN_DICT, Type.DOTENV_MAP, Type.IMMUTABLE_MAP, Type.RPDS_MAP, Type.BIDICT, Type.LRU_CACHE, Type.PVECTOR, Type.SORTED_LIST, Type.TOOLZ_GROUP, Type.DECIMAL_TUPLE, Type.DIGITS, Type.INT_LIST, Type.COUNT_PAIRS, Type.COUNT_PAIR, Type.CSV_ROW, Type.TOKENS, Type.SQLPARSE_NAMES, Type.SYS_ARGV, Type.ZIP_NAMES, Type.TAR_NAMES, Type.TRACEBACK_LINES, Type.SQL_ROW, Type.PATH_PARTS, Type.BYTES, Type.STRUCT_ONE, Type.MONTH_RANGE, Type.STRUCT_TIME, Type.BYTE_ARRAY, Type.CONFIG, Type.HSV):
                return Value(Type.INT, f"({arg.text}).len()")
            value = self.require(arg, Type.STR, node.args[0])
            return Value(Type.INT, f"({value}).chars().count() as i128")
        if name == "abs":
            if arg.kind == Type.INT:
                return Value(Type.INT, f"py_rt::abs({arg.text}, {loc})")
            if arg.kind == Type.BOOL:
                return Value(Type.INT, f"if {arg.text} {{ 1_i128 }} else {{ 0_i128 }}")
            value = self.require(arg, Type.FLOAT, node.args[0])
            return Value(Type.FLOAT, f"({value}).abs()")
        if name == "int":
            if arg.kind==Type.PYARROW_CELL:return Value(Type.INT,f"({arg.text}).integer({loc})")
            if arg.kind==Type.POLARS_CELL:return Value(Type.INT,f"({arg.text}).integer({loc})")
            if arg.kind==Type.PANDAS_SCALAR:return Value(Type.INT,f"({arg.text}).integer()")
            if arg.kind==Type.NUMPY_SCALAR:return Value(Type.INT,f"({arg.text}).integer()")
            if arg.kind in (Type.INT, Type.CALENDAR_DAY):
                return Value(Type.INT, arg.text)
            if arg.kind == Type.BOOL:
                return Value(Type.INT, f"if {arg.text} {{ 1_i128 }} else {{ 0_i128 }}")
            value = self.require(arg, Type.FLOAT, node.args[0])
            return Value(Type.INT, f"py_rt::float_to_int({value}, {loc})")
        if name == "float":
            if arg.kind == Type.CALENDAR_DAY:
                return Value(Type.FLOAT, f"({arg.text}) as f64")
            if arg.kind == Type.BOOL:
                return Value(Type.FLOAT, f"if {arg.text} {{ 1.0_f64 }} else {{ 0.0_f64 }}")
            return Value(Type.FLOAT, self.to_float(arg, node.args[0]))
        if name == "bool":
            return Value(Type.BOOL, self.truth(arg, node))
        if name == "str":
            return Value(Type.STR, self.stringify(arg, node.args[0]))
        self.error(node, f"unsupported function {name!r}")
        raise AssertionError("unreachable")

    def six_string_test(self, node: ast.Call, scope: Scope) -> Value:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores):
            self.error(node, "six.string_types requires unshadowed builtin isinstance")
        nested = False
        while True:
            if (node.keywords or len(node.args) != 2 or any(isinstance(a, ast.Starred) for a in node.args)
                    or self.module_member(node.args[1]) != ("six", "string_types")):
                self.error(node, "six.string_types requires exactly two positional arguments")
            value_node = node.args[0]
            if not (isinstance(value_node, ast.Call) and isinstance(value_node.func, ast.Name)
                    and value_node.func.id == "isinstance" and len(value_node.args) == 2
                    and self.module_member(value_node.args[1]) == ("six", "string_types")):
                break
            nested, node = True, value_node
        value = self.expr(value_node, scope)
        if value.kind not in (Type.STR, Type.INT, Type.BOOL, Type.FLOAT, Type.COMPLEX, Type.BYTES, Type.NONE):
            self.error(value_node, "six.string_types supports only str/int/bool/float/complex/bytes/None")
        result = "true" if not nested and value.kind == Type.STR else "false"
        return Value(Type.BOOL, f"{{ let _ = {value.text}; {result} }}")

    def integral_test(self, node: ast.Call, scope: Scope) -> Value:
        # A chain of Integral tests only evaluates one source expression. Every
        # outer test receives an actual bool, which is an Integral in Python.
        # Validate all class arguments without nesting hundreds of Rust blocks.
        nested = False
        while True:
            if (node.keywords or len(node.args) != 2
                    or any(isinstance(a, ast.Starred) for a in node.args)):
                self.error(node, "isinstance requires exactly two positional arguments")
            value_node, classinfo = node.args
            if self.module_member(classinfo) != ("numbers", "Integral"):
                self.error(classinfo, "isinstance requires an explicitly imported numbers.Integral")
            if not (isinstance(value_node, ast.Call) and isinstance(value_node.func, ast.Name)
                    and value_node.func.id == "isinstance"):
                break
            nested, node = True, value_node
        value = self.expr(value_node, scope)
        if value.kind not in (Type.INT, Type.BOOL, Type.FLOAT, Type.STR):
            self.error(value_node, "numbers.Integral check supports only int, bool, float, or str values")
        result = "true" if nested or value.kind in (Type.INT, Type.BOOL) else "false"
        # The static type decides the answer, not whether the input runs: keep
        # all native side effects and runtime errors, including those for False.
        return Value(Type.BOOL, f"{{ let _ = {value.text}; {result} }}")

    def msgpack_call(self, method: str, node: ast.Call, scope: Scope) -> Value:
        packing = method == "packb"
        kw = "use_bin_type" if packing else "raw"
        flag = packing
        if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            self.error(node, f"msgpack.{method} requires one positional argument")
        if node.keywords:
            if len(node.keywords) != 1 or node.keywords[0].arg != kw:
                self.error(node, f"msgpack.{method} accepts only optional keyword {kw}")
            literal = node.keywords[0].value
            if not isinstance(literal, ast.Constant) or type(literal.value) is not bool:
                self.error(literal, f"msgpack {kw} requires a literal bool")
            flag = literal.value
        arg = node.args[0]
        self.needs_msgpack = self.needs_bytes = True
        if packing:
            v = self.expr(arg, scope)
            suffix = {Type.STR: "str", Type.BYTES: "bytes", Type.INT: "int"}.get(v.kind)
            if suffix is None:
                self.error(arg, "msgpack.packb supports only typed str, bytes or int")
            if isinstance(arg, ast.Constant) and type(arg.value) in (str, bytes):
                payload = arg.value.encode("utf-8") if type(arg.value) is str else arg.value
                if len(payload) > 4096:
                    self.error(arg, "msgpack payload exceeds 4096 bytes")
            return Value(Type.BYTES, f"py_msgpack::pack_{suffix}({v.text}, {str(flag).lower()}, {self.location(node)})")
        # Validate a complete bounded literal and infer its static type.
        # The target program independently decodes the original data.
        if (not isinstance(arg, ast.Constant) or type(arg.value) is not bytes
                or not 1 <= len(arg.value) <= 4101):
            self.error(arg, "msgpack.unpackb requires a bytes literal of 1..4101 bytes")
        data = arg.value
        tag = data[0]
        integer_sizes = {0xcc: 2, 0xcd: 3, 0xce: 5, 0xcf: 9, 0xd0: 2, 0xd1: 3, 0xd2: 5, 0xd3: 9}
        if tag <= 127 or tag >= 0xe0 or tag in integer_sizes:
            if len(data) != integer_sizes.get(tag, 1):
                self.error(arg, "msgpack.unpackb needs exactly one complete integer")
            kind, suffix = Type.INT, "int"
        else:
            width = {0xc4: 1, 0xc5: 2, 0xc6: 4, 0xd9: 1, 0xda: 2, 0xdb: 4}.get(tag)
            if 0xa0 <= tag <= 0xbf:
                header, size = 1, tag & 31
            elif width is not None and len(data) >= 1 + width:
                header, size = 1 + width, int.from_bytes(data[1:1+width], "big")
            else:
                self.error(arg, "msgpack.unpackb supports only complete str/raw/bin/int scalar bytes")
            if size > 4096 or len(data) != header + size:
                self.error(arg, "msgpack.unpackb needs exactly one complete payload of at most 4096 bytes")
            if flag or tag in (0xc4, 0xc5, 0xc6):
                kind, suffix = Type.BYTES, "bytes"
            else:
                try:
                    data[header:].decode("utf-8", "strict")
                except UnicodeError:
                    self.error(arg, "msgpack.unpackb raw=False needs Unicode scalar UTF-8 string data")
                kind, suffix = Type.STR, "str"
        value = self.require(self.expr(arg, scope), Type.BYTES, arg)
        return Value(kind, f"py_msgpack::unpack_{suffix}({value}, {self.location(node)})")

    def msgspec_call(self, method: str, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            self.error(node, f"msgspec.json.{method} requires exactly one positional argument")
        arg = node.args[0]
        if method == "encode":
            if node.keywords:
                self.error(node, "msgspec.json.encode accepts no options in this subset")
            val = self.expr(arg, scope)
            names = {Type.STR: "str", Type.INT: "int", Type.BOOL: "bool",
                     Type.NONE: "null", Type.INT_LIST: "int_list"}
            encoder = names.get(val.kind)
            if encoder is None:
                self.error(arg, "msgspec.json.encode supports str, signed i128, bool, None, and flat list[int]")
            if isinstance(arg, ast.Constant) and type(arg.value) is str and len(arg.value.encode("utf-8")) > 4096:
                self.error(arg, "msgspec string exceeds 4096 UTF-8 bytes")
            if isinstance(arg, ast.List) and len(arg.elts) > 4096:
                self.error(arg, "msgspec list exceeds 4096 elements")
            self.needs_msgspec = self.needs_json = self.needs_bytes = True
            extra = f", {self.location(node)}" if val.kind in (Type.STR, Type.INT_LIST) else ""
            return Value(Type.BYTES, f"py_msgspec::encode_{encoder}({val.text}{extra})")
        if len(node.keywords) > 1 or any(k.arg != "type" for k in node.keywords):
            self.error(node, "msgspec.json.decode accepts only optional literal type=")
        if not isinstance(arg, ast.Constant) or type(arg.value) not in (str, bytes):
            self.error(arg, "msgspec.json.decode requires one literal str or UTF-8 bytes")
        try:
            doc = arg.value.decode("utf-8") if isinstance(arg.value, bytes) else arg.value
            encoded = doc.encode("utf-8")
        except UnicodeError:
            self.error(arg, "msgspec.json.decode requires Unicode scalar UTF-8 text")
        if len(encoded) > 4096:
            self.error(arg, "msgspec.json.decode literal must not exceed 4096 UTF-8 bytes")
        # Validate data and infer its static type only; the Rust binary
        # parses the original JSON with the shared verified subset parser.
        try:
            value = json.loads(doc)
        except (ValueError, RecursionError):
            self.error(arg, "msgspec.json.decode requires valid JSON in the supported grammar")
        if type(value) is int and INT_MIN <= value <= INT_MAX:
            kind, decoder = Type.INT, "int"
        elif type(value) is bool:
            kind, decoder = Type.BOOL, "bool"
        elif value is None:
            kind, decoder = Type.NONE, "null"
        elif type(value) is str and not any(0xd800 <= ord(c) <= 0xdfff for c in value):
            kind, decoder = Type.STR, "str"
        elif type(value) is list and all(type(n) is int and INT_MIN <= n <= INT_MAX for n in value):
            kind, decoder = Type.INT_LIST, "int_list"
        else:
            self.error(arg, "msgspec.json.decode supports only JSON null/bool/i128/string/flat i128 array")
        if node.keywords:
            annotation = node.keywords[0].value
            if isinstance(annotation, ast.Name) and annotation.id in ("int", "bool", "str"):
                names = (annotation.id,)
                wanted = {"int": Type.INT, "bool": Type.BOOL, "str": Type.STR}[annotation.id]
            elif (isinstance(annotation, ast.Subscript)
                  and isinstance(annotation.value, ast.Name) and annotation.value.id == "list"
                  and isinstance(annotation.slice, ast.Name) and annotation.slice.id == "int"):
                names, wanted = ("list", "int"), Type.INT_LIST
            else:
                self.error(annotation, "msgspec.json.decode type= supports only literal int/bool/str/list[int]")
            for name in (*names, "__builtins__"):
                if (self.declared(name) or name in scope.variables or name in scope.builtin_stores
                        or name in self.main_builtin_stores):
                    self.error(annotation, f"msgspec.json.decode requires unshadowed builtin {name!r}")
            if kind != wanted:
                self.error(annotation, "msgspec.json.decode type= must exactly match the supported JSON type")
        self.needs_simplejson_loads = True
        return Value(kind, f"py_simplejson::load_{decoder}({rust_string(doc)})")

    def orjson_call(self, method: str, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            self.error(node, f"orjson.{method} requires exactly one positional argument")
        arg = node.args[0]
        self.needs_orjson = self.needs_bytes = True
        if method == "loads":
            if not isinstance(arg, ast.Constant) or type(arg.value) not in (str, bytes):
                self.error(arg, "orjson.loads requires one literal str or UTF-8 bytes")
            try:
                doc = arg.value.decode("utf-8") if isinstance(arg.value, bytes) else arg.value
                encoded = doc.encode("utf-8")
            except UnicodeError:
                self.error(arg, "orjson.loads requires Unicode scalar UTF-8 text")
            if len(encoded) > 4096:
                self.error(arg, "orjson.loads literal must not exceed 4096 UTF-8 bytes")
            # Validate and infer a scalar type, but do not embed the parsed
            # value: the Rust binary independently parses the original JSON.
            try:
                value = json.loads(doc)
            except (ValueError, RecursionError):
                self.error(arg, "orjson.loads requires valid JSON in the supported scalar grammar")
            if type(value) is int and -(1 << 63) <= value <= (1 << 64) - 1:
                kind, decoder = Type.INT, "int"
            elif type(value) is bool:
                kind, decoder = Type.BOOL, "bool"
            elif value is None:
                kind, decoder = Type.NONE, "null"
            elif type(value) is str and not any(0xd800 <= ord(c) <= 0xdfff for c in value):
                kind, decoder = Type.STR, "str"
            else:
                self.error(arg, "orjson.loads supports only JSON string, bool, null, and integer in [-2^63,2^64-1]")
            return Value(kind, f"py_orjson::loads_{decoder}({rust_string(doc)}, {self.location(node)})")
        scalar = {Type.STR: "Str", Type.INT: "Int", Type.BOOL: "Bool", Type.NONE: "Null"}
        def lower(expr: ast.expr) -> str:
            val = self.expr(expr, scope)
            constructor = scalar.get(val.kind)
            if constructor is None:
                self.error(expr, "orjson.dumps supports typed str, int, bool, and None scalars")
            if isinstance(expr, ast.Constant) and type(expr.value) is str and len(expr.value.encode("utf-8")) > 4096:
                self.error(expr, "orjson.dumps string exceeds 4096 UTF-8 bytes")
            return f"py_orjson::Scalar::{constructor}({val.text})"
        if isinstance(arg, ast.Dict):
            if len(arg.keys) > 64 or any(k is None for k in arg.keys):
                self.error(arg, "orjson.dumps requires 0..64 explicit inline dictionary pairs")
            pairs = []
            seen: set[str] = set()
            for k, v in zip(arg.keys, arg.values):
                if (not isinstance(k, ast.Constant) or type(k.value) is not str
                        or any(0xd800 <= ord(c) <= 0xdfff for c in k.value)
                        or len(k.value.encode("utf-8")) > 256):
                    self.error(k, "orjson keys must be literal Unicode scalar strings of at most 256 UTF-8 bytes")
                if k.value in seen:
                    self.error(k, "orjson duplicate keys are outside the supported subset")
                seen.add(k.value)
                pairs.append(f"({rust_string(k.value)}, {lower(v)})")
            return Value(Type.BYTES, f"py_orjson::dumps_map(vec![{', '.join(pairs)}], {self.location(node)})")
        return Value(Type.BYTES, f"py_orjson::dumps({lower(arg)}, {self.location(node)})")

    def json_call(self, node: ast.Call, scope: Scope, module: str = "json") -> Value:
        if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            self.error(node, f"{module}.dumps requires one positional value")
        if len(node.keywords) > 1 or any(k.arg != "ensure_ascii" for k in node.keywords):
            self.error(node, f"{module}.dumps accepts only the optional keyword ensure_ascii")
        ascii_flag = "true"
        if node.keywords:
            flag = node.keywords[0].value
            if not isinstance(flag, ast.Constant) or type(flag.value) is not bool:
                self.error(flag, "ensure_ascii must be literal True or False")
            ascii_flag = "true" if flag.value else "false"
        arg = node.args[0]
        value = self.expr(arg, scope)
        methods = {Type.NONE: "null", Type.BOOL: "boolean", Type.INT: "integer",
                   Type.STR: "string", Type.INT_LIST: "int_list"}
        method = methods.get(value.kind)
        if method is None:
            self.error(arg, f"{module}.dumps supports only None, bool, int, str or flat list[int]")
        # Even a statically None-valued expression must run exactly once.
        # The only optional argument is a literal and has no evaluation effects.
        self.needs_json = True
        extra = f", {ascii_flag}" if value.kind == Type.STR else ""
        return Value(Type.STR, f"py_json::{method}({value.text}{extra})")

    def simplejson_loads(self, node: ast.Call) -> Value:
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            self.error(node, "simplejson.loads needs one positional JSON string literal")
        arg = node.args[0]
        if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
            self.error(arg, "simplejson.loads needs a JSON string literal, not a computed value")
        doc = arg.value
        if any(0xd800 <= ord(c) <= 0xdfff for c in doc):
            self.error(arg, "simplejson.loads input must contain only Unicode scalars")
        if len(doc) > 4096 or len(doc.encode("utf-8")) > 4096:
            self.error(arg, "simplejson.loads input must be at most 4096 UTF-8 bytes")
        # Parse only bounded literal data to validate the grammar and infer
        # the static result type. The native binary parses the original text
        # itself; no Python evaluation, default hooks or values are emitted.
        try:
            value = json.loads(doc)
        except (ValueError, RecursionError):
            self.error(arg, "simplejson.loads needs valid bounded JSON in the supported grammar")
        if value is None:
            kind, method = Type.NONE, "load_null"
        elif type(value) is bool:
            kind, method = Type.BOOL, "load_bool"
        elif type(value) is int and INT_MIN <= value <= INT_MAX:
            kind, method = Type.INT, "load_int"
        elif type(value) is str and not any(0xd800 <= ord(c) <= 0xdfff for c in value):
            kind, method = Type.STR, "load_str"
        elif type(value) is list and all(type(n) is int and INT_MIN <= n <= INT_MAX for n in value):
            kind, method = Type.INT_LIST, "load_int_list"
        else:
            self.error(arg, "simplejson.loads supports only null, bool, signed i128, Unicode scalar string or flat i128 array")
        self.needs_simplejson_loads = True
        return Value(kind, f"py_simplejson::{method}({rust_string(doc)})")

    @staticmethod
    def ujson_scalar_text(s: str) -> bool:
        return not any(0xd800 <= ord(c) <= 0xdfff for c in s)

    def ujson_dump(self, node: ast.Call) -> Value:
        if len(node.args) != 1 or not isinstance(node.args[0], ast.Dict):
            self.error(node, "ujson.dumps requires one inline literal dict")
        options = {"ensure_ascii": "true", "escape_forward_slashes": "true"}
        used: set[str] = set()
        for kw in node.keywords:
            if (kw.arg not in options or kw.arg in used or not isinstance(kw.value, ast.Constant)
                    or type(kw.value.value) is not bool):
                self.error(kw, "ujson.dumps accepts only unique literal bool ensure_ascii and escape_forward_slashes")
            used.add(kw.arg)
            options[kw.arg] = "true" if kw.value.value else "false"
        arg = node.args[0]
        if len(arg.keys) > 64:
            self.error(arg, "ujson dict requires at most 64 pairs")
        pairs: list[str] = []
        seen: set[str] = set()
        total = 0
        for key, value in zip(arg.keys, arg.values):
            if (not isinstance(key, ast.Constant) or type(key.value) is not str
                    or not self.ujson_scalar_text(key.value) or key.value in seen):
                self.error(arg, "ujson dict keys must be unique Unicode-scalar str literals")
            seen.add(key.value)
            total += len(key.value.encode("utf-8"))
            sign, literal = 1, value
            if isinstance(value, ast.UnaryOp) and isinstance(value.op, (ast.UAdd, ast.USub)):
                sign, literal = (-1 if isinstance(value.op, ast.USub) else 1), value.operand
                if not isinstance(literal, ast.Constant) or type(literal.value) is not int:
                    self.error(value, "ujson signed literals must be integers")
            if not isinstance(literal, ast.Constant):
                self.error(value, "ujson dict values must be scalar literals")
            item = literal.value
            if type(item) is int:
                item *= sign
                if not INT_MIN <= item <= INT_MAX:
                    self.error(value, "ujson integer outside signed i128 range")
                code = "Integer(i128::MIN)" if item == INT_MIN else f"Integer({item}_i128)"
            elif type(item) is bool:
                code = "Boolean(true)" if item else "Boolean(false)"
            elif item is None:
                code = "Null"
            elif type(item) is str and self.ujson_scalar_text(item):
                total += len(item.encode("utf-8"))
                code = f"Text(String::from({rust_string(item)}))"
            else:
                self.error(value, "ujson dict values need literal str/signed i128/bool/None")
            if total > 4096:
                self.error(arg, "ujson dict keys and string values exceed total 4096 UTF-8 bytes")
            pairs.append(f"({rust_string(key.value)}, py_ujson::Scalar::{code})")
        self.needs_ujson = True
        return Value(Type.STR, f"py_ujson::dumps(&[{', '.join(pairs)}], {options['ensure_ascii']}, {options['escape_forward_slashes']})")

    def json5_load_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("json5", "loads")

    def json5_load_literal(self, node: ast.Call) -> tuple[str, dict[str, object]]:
        # Independently validate a bounded, static grammar. Runtime Rust
        # parses the original source again; no third-party Python is executed.
        if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not str):
            self.error(node, "json5.loads requires one positional literal str")
        arg = node.args[0]
        doc = arg.value
        if not self.ujson_scalar_text(doc) or len(doc.encode("utf-8")) > 4096:
            self.error(arg, "json5 object requires Unicode scalars and at most 4096 UTF-8 bytes")
        i = 0
        whitespace = " \t\r\n\u2028\u2029"
        def ws():
            nonlocal i
            while i < len(doc):
                if doc[i] in whitespace:
                    i += 1
                elif doc.startswith("//", i):
                    end = re.search(r"[\r\n\u2028\u2029]", doc[i+2:])
                    i = len(doc) if end is None else i+2+end.start()
                elif doc.startswith("/*", i):
                    end = doc.find("*/", i+2)
                    if end < 0:
                        raise ValueError()
                    i = end+2
                else:
                    break
        def eat(token):
            nonlocal i
            if doc.startswith(token, i):
                i += len(token)
                return True
            return False
        def take(pattern):
            nonlocal i
            m = re.match(pattern, doc[i:])
            if m is None:
                raise ValueError()
            i += len(m[0])
            return m[0]
        def string():
            nonlocal i
            delim = take("[\"']")
            out = []
            escapes = {'"': '"', "'": "'", '\\': '\\', '/': '/', 'b': '\b',
                       'f': '\f', 'n': '\n', 'r': '\r', 't': '\t'}
            while i < len(doc):
                c = doc[i]
                i += 1
                if c == delim:
                    return "".join(out)
                if c == '\\':
                    if i >= len(doc):
                        raise ValueError()
                    c = doc[i]
                    i += 1
                    if c == 'u':
                        n = int(take(r"[0-9A-Fa-f]{4}"), 16)
                        if 0xd800 <= n <= 0xdfff:
                            raise ValueError()
                        out.append(chr(n))
                    elif c in escapes:
                        out.append(escapes[c])
                    else:
                        raise ValueError()
                elif ord(c) < 32:
                    raise ValueError()
                else:
                    out.append(c)
            raise ValueError()
        def scalar():
            ws()
            if doc[i:i+1] in {'"', "'"}:
                return string()
            for word, value in (("true", True), ("false", False), ("null", None)):
                if eat(word):
                    return value
            raw = take(r"[+-]?(?:0|[1-9][0-9]*)")
            if len(raw) > 40:
                raise ValueError()
            n = int(raw)
            if not INT_MIN <= n <= INT_MAX:
                raise ValueError()
            return n
        obj = {}
        try:
            ws()
            if not eat("{"):
                raise ValueError()
            ws()
            if not eat("}"):
                while True:
                    ws()
                    key = string() if doc[i:i+1] in {'"', "'"} else take(r"[A-Za-z_$][A-Za-z0-9_$]*")
                    if key in obj or len(obj) == 64:
                        raise ValueError()
                    ws()
                    if not eat(":"):
                        raise ValueError()
                    obj[key] = scalar()
                    ws()
                    if eat("}"):
                        break
                    if not eat(","):
                        raise ValueError()
                    ws()
                    if eat("}"):
                        break
            ws()
            if i != len(doc):
                raise ValueError()
        except ValueError:
            self.error(arg, "json5 malformed or unsupported literal flat object")
        return doc, obj

    def json5_projection(self, node: ast.Call, key: ast.expr) -> Value:
        doc, obj = self.json5_load_literal(node)
        if not isinstance(key, ast.Constant) or type(key.value) is not str or key.value not in obj:
            self.error(key, "json5 object subscript requires a known literal str key")
        kind, method = {int: (Type.INT, "int_at"), bool: (Type.BOOL, "bool_at"),
                        str: (Type.STR, "str_at"), type(None): (Type.NONE, "null_at")}[type(obj[key.value])]
        self.needs_json5 = True
        return Value(kind, f"py_json5::loads({rust_string(doc)}, {self.location(node)}).{method}({rust_string(key.value)})")

    def ujson_load_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("ujson", "loads")

    def ujson_load_literal(self, node: ast.Call) -> tuple[str, dict[str, object]]:
        # Check only bounded, static input and infer scalar result types. This
        # deliberately strict JSON grammar is narrower than permissive UltraJSON.
        if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not str):
            self.error(node, "ujson.loads requires one positional literal JSON str")
        arg = node.args[0]
        doc = arg.value
        if not self.ujson_scalar_text(doc) or len(doc.encode("utf-8")) > 4096:
            self.error(arg, "ujson JSON literal requires Unicode scalars and at most 4096 UTF-8 bytes")
        def bad(_):
            raise ValueError("outside scalar object domain")
        def integer(raw):
            if len(raw) > 40 or not INT_MIN <= int(raw) <= INT_MAX:
                raise ValueError("integer out of range")
            return int(raw)
        def unique(pairs):
            if len(pairs) > 64 or len({key for key, _ in pairs}) != len(pairs):
                raise ValueError("duplicate key or too many pairs")
            return dict(pairs)
        try:
            obj = json.loads(doc, parse_int=integer, parse_float=bad, parse_constant=bad,
                             object_pairs_hook=unique)
        except (ValueError, RecursionError):
            self.error(arg, "ujson malformed or unsupported literal JSON object")
        if type(obj) is not dict:
            self.error(arg, "ujson requires a flat JSON object")
        for key, value in obj.items():
            if (not self.ujson_scalar_text(key) or type(value) not in (str, int, bool, type(None))
                    or (type(value) is str and not self.ujson_scalar_text(value))):
                self.error(arg, "ujson object needs Unicode-scalar keys and str/i128/bool/null values only")
        return doc, obj

    def ujson_projection(self, node: ast.Call, key: ast.expr) -> Value:
        doc, obj = self.ujson_load_literal(node)
        if not isinstance(key, ast.Constant) or type(key.value) is not str or key.value not in obj:
            self.error(key, "ujson object subscript needs a known literal str key")
        kind, method = {int: (Type.INT, "int_at"), bool: (Type.BOOL, "bool_at"),
                        str: (Type.STR, "str_at"), type(None): (Type.NONE, "null_at")}[type(obj[key.value])]
        self.needs_ujson = True
        return Value(kind, f"py_ujson::loads({rust_string(doc)}, {self.location(node)}).{method}({rust_string(key.value)})")

    def jsonpatch_object_call(self, node: ast.AST) -> bool:
        return (isinstance(node, ast.Call) and self.module_member(node.func) == ("jsonpatch", "apply_patch")
                and bool(node.args) and isinstance(node.args[0], ast.Dict))

    def jsonpatch_arguments(self, node: ast.Call):
        if (len(node.args) != 2 or any(isinstance(a, ast.Starred) for a in node.args)
                or not isinstance(node.args[1], ast.List) or len(node.args[1].elts) > 64):
            self.error(node, "jsonpatch requires two positional arguments and a literal patch list of 0..64 operations")
        in_place = "false"
        if node.keywords:
            if (len(node.keywords) != 1 or node.keywords[0].arg != "in_place"
                    or not isinstance(node.keywords[0].value, ast.Constant)
                    or type(node.keywords[0].value.value) is not bool):
                self.error(node, "jsonpatch accepts only optional in_place=literal bool")
            in_place = str(node.keywords[0].value.value).lower()
        operations = []
        for operation in node.args[1].elts:
            if not isinstance(operation, ast.Dict):
                self.error(operation, "jsonpatch operation must be an inline dict")
            fields = {}
            for k, v in zip(operation.keys, operation.values):
                if (not isinstance(k, ast.Constant) or type(k.value) is not str or k.value in fields
                        or k.value not in {"op", "path", "value"}):
                    self.error(k if k is not None else operation, "jsonpatch operation allows only unique op/path/value keys")
                fields[k.value] = v
            op, path = fields.get("op"), fields.get("path")
            if (not isinstance(op, ast.Constant) or type(op.value) is not str
                    or op.value not in {"add", "remove", "replace"}):
                self.error(operation, "jsonpatch supports only add/remove/replace")
            expected = {"op","path"} if op.value == "remove" else {"op","path","value"}
            if set(fields) != expected:
                self.error(operation, "jsonpatch operation requires exact op/path/value fields")
            if (not isinstance(path, ast.Constant) or type(path.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in path.value)
                    or len(path.value.encode("utf-8")) > 513):
                self.error(operation, "jsonpatch path must be a bounded literal Unicode-scalar string")
            operations.append((op.value, path, fields.get("value")))
        return in_place, operations

    def jsonpatch_scalar(self, node: ast.AST, integer_only=False):
        if isinstance(node, ast.Constant):
            value = node.value
        elif (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub))
              and isinstance(node.operand, ast.Constant) and type(node.operand.value) is int):
            value = -node.operand.value if isinstance(node.op, ast.USub) else node.operand.value
        else:
            self.error(node, "jsonpatch patch values must be literal scalars")
        if type(value) is int and INT_MIN <= value <= INT_MAX:
            return value, f"Int({value}_i128)"
        if not integer_only:
            if value is None:
                return value, "Null"
            if type(value) is bool:
                return value, f"Bool({str(value).lower()})"
            if (type(value) is str and not any(0xd800 <= ord(c) <= 0xdfff for c in value)
                    and len(value.encode("utf-8")) <= 4096):
                return value, f"Text({rust_string(value)})"
        self.error(node, "jsonpatch supports literal signed i128 only for arrays, scalar str/int/bool/null for objects")

    def jsonpatch_array(self, node: ast.Call, scope: Scope) -> Value:
        in_place, operations = self.jsonpatch_arguments(node)
        rendered = []
        for operation, path, val in operations:
            token = path.value
            if token != "/-" or operation != "add":
                if not re.fullmatch(r"/(?:0|[1-9][0-9]{0,3})", token) or int(token[1:]) > 4096:
                    self.error(path, "jsonpatch array path must be /0 through /4096 or /- for add")
            args = rust_string(token)
            if val is not None:
                n,_ = self.jsonpatch_scalar(val, integer_only=True)
                args += f", {n}_i128"
            rendered.append(f"py_rt::py_jsonpatch::ArrayOp::{operation.title()}({args})")
        doc = node.args[0]
        if isinstance(doc, ast.List) and len(doc.elts) > 4096:
            self.error(doc, "jsonpatch list exceeds 4096 elements")
        data = self.require(self.expr(doc, scope), Type.INT_LIST, doc)
        self.needs_jsonpatch = True
        return Value(Type.INT_LIST, f"py_rt::py_jsonpatch::array({data}, &[{', '.join(rendered)}], {in_place}, {self.location(node)})")

    def jsonpatch_object(self, node: ast.Call):
        in_place, operations = self.jsonpatch_arguments(node)
        doc = node.args[0]
        if len(doc.keys) > 64:
            self.error(doc, "jsonpatch object exceeds 64 fields")
        fields = {}
        pairs = []
        total = 0
        prefix = "py_rt::py_jsonpatch::"
        for key, val in zip(doc.keys,doc.values):
            if (not isinstance(key, ast.Constant) or type(key.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in key.value)
                    or len(key.value.encode("utf-8")) > 256 or key.value in fields):
                self.error(key if key is not None else doc, "jsonpatch object requires unique literal Unicode-scalar keys <=256 bytes")
            name = key.value
            value, scalar = self.jsonpatch_scalar(val)
            fields[name] = value
            total += len(name.encode("utf-8")) + (len(value.encode("utf-8")) if type(value) is str else 0)
            pairs.append(f"({rust_string(name)}, {prefix}Scalar::{scalar})")
        rendered = []
        for operation, path, val in operations:
            raw = path.value
            if not re.fullmatch(r"/(?:[^~/]|~[01])*",raw):
                self.error(path, "jsonpatch object path must be one RFC6901 token with valid ~0/~1 escapes")
            key = raw[1:].replace("~1","/").replace("~0","~")
            if len(key.encode("utf-8")) > 256:
                self.error(path, "jsonpatch object key exceeds 256 UTF-8 bytes")
            total += len(raw.encode("utf-8"))
            if operation != "add" and key not in fields:
                self.error(path, "jsonpatch remove/replace object field must exist")
            args = rust_string(raw)
            if val is None:
                fields.pop(key)
            else:
                value, scalar = self.jsonpatch_scalar(val)
                fields[key] = value
                if type(value) is str:
                    total += len(value.encode("utf-8"))
                args += f", {prefix}Scalar::{scalar}"
            if len(fields) > 64:
                self.error(path, "jsonpatch object exceeds 64 fields")
            rendered.append(f"{prefix}ObjectOp::{operation.title()}({args})")
        if total > 4096:
            self.error(doc, "jsonpatch object key/path/string payload exceeds 4096 bytes")
        self.needs_jsonpatch = True
        return f"{prefix}object(&[{', '.join(pairs)}], &[{', '.join(rendered)}], {in_place}, {self.location(node)})", fields

    def jsonpatch_projection(self, node: ast.Call, key: ast.expr) -> Value:
        code, fields = self.jsonpatch_object(node)
        if not isinstance(key, ast.Constant) or type(key.value) is not str or key.value not in fields:
            self.error(key, "jsonpatch object result requires a known literal string key")
        kind, method = {int:(Type.INT,"int_at"),bool:(Type.BOOL,"bool_at"),
                        str:(Type.STR,"str_at"),type(None):(Type.NONE,"null_at")}[type(fields[key.value])]
        return Value(kind, f"{code}.{method}({rust_string(key.value)}, {self.location(key)})")

    def jsonpickle_encode(self, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            self.error(node, "jsonpickle.encode requires one positional flat list[int]")
        if (len(node.keywords) != 1 or node.keywords[0].arg != "unpicklable"
                or not isinstance(node.keywords[0].value, ast.Constant)
                or node.keywords[0].value.value is not False):
            self.error(node, "jsonpickle.encode requires explicit unpicklable=False")
        arg = node.args[0]
        if isinstance(arg, ast.List) and len(arg.elts) > 4096:
            self.error(arg, "jsonpickle list exceeds 4096 elements")
        value = self.require(self.expr(arg, scope), Type.INT_LIST, arg)
        self.needs_jsonpickle = self.needs_json = True
        return Value(Type.STR, f"py_jsonpickle::encode({value}, {self.location(node)})")

    def cbor2_dump(self, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            self.error(node, "cbor2.dumps requires exactly one positional scalar")
        canonical = "false"
        if node.keywords:
            if (len(node.keywords) != 1 or node.keywords[0].arg != "canonical"
                    or not isinstance(node.keywords[0].value, ast.Constant)
                    or type(node.keywords[0].value.value) is not bool):
                self.error(node, "cbor2.dumps accepts only optional canonical=literal bool")
            canonical = "true" if node.keywords[0].value.value else "false"
        arg = node.args[0]
        # Reject known out-of-domain literals before emitting any Rust; dynamic
        # expressions are evaluated once, checked by the native encoder.
        if isinstance(arg, ast.Constant):
            v = arg.value
            if type(v) is int and not -(1 << 64) <= v < (1 << 64):
                self.error(arg, "cbor2 integer outside primitive domain [-2^64,2^64-1]")
            if type(v) is str and (any(0xd800 <= ord(c) <= 0xdfff for c in v)
                                    or len(v.encode("utf-8")) > 4096):
                self.error(arg, "cbor2 string requires Unicode scalars and at most 4096 UTF-8 bytes")
            if type(v) is bytes and len(v) > 4096:
                self.error(arg, "cbor2 bytes payload exceeds 4096 bytes")
        elif (isinstance(arg, ast.UnaryOp) and isinstance(arg.op, (ast.UAdd, ast.USub))
              and isinstance(arg.operand, ast.Constant) and type(arg.operand.value) is int):
            n = -arg.operand.value if isinstance(arg.op, ast.USub) else arg.operand.value
            if not -(1 << 64) <= n < (1 << 64):
                self.error(arg, "cbor2 integer outside primitive domain [-2^64,2^64-1]")
        value = self.expr(arg, scope)
        method = {Type.STR: "text", Type.BYTES: "bytes", Type.INT: "int",
                  Type.BOOL: "bool", Type.NONE: "none"}.get(value.kind)
        if method is None:
            self.error(arg, "cbor2.dumps supports only str/bytes/int/bool/None scalars")
        self.needs_cbor2 = self.needs_bytes = True
        return Value(Type.BYTES, f"py_cbor2::dump_{method}({value.text}, {canonical}, {self.location(node)})")

    def cbor2_load(self, node: ast.Call) -> Value:
        # Validate a complete bounded literal primitive, infer its type, and
        # leave actual data decoding to the Rust implementation. No arbitrary
        # C/Python decoder is imported or used on the input.
        if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not bytes):
            self.error(node, "cbor2.loads requires one positional literal bytes")
        arg = node.args[0]
        data = arg.value
        if not 1 <= len(data) <= 4105:
            self.error(arg, "cbor2 requires a complete shortest primitive of 1..4105 bytes")
        major, ai = data[0] >> 5, data[0] & 31
        if major == 7:
            if len(data) != 1 or data[0] not in (0xf4, 0xf5, 0xf6):
                self.error(arg, "cbor2 supports only primitive bool/null simple values")
            kind, method = (Type.NONE, "none") if data[0] == 0xf6 else (Type.BOOL, "bool")
        else:
            if major > 3 or ai > 27:
                self.error(arg, "cbor2 allows only shortest definite scalar int/str/bytes")
            width = 0 if ai < 24 else 1 << (ai - 24)
            if len(data) < 1 + width:
                self.error(arg, "cbor2 truncated scalar header")
            n = ai if width == 0 else int.from_bytes(data[1:1+width], "big")
            if width and n < {1: 24, 2: 256, 4: 65536, 8: 4294967296}[width]:
                self.error(arg, "cbor2 nonminimal scalar header is outside checked grammar")
            length = len(data) - 1 - width
            if major < 2:
                if length != 0:
                    self.error(arg, "cbor2 trailing bytes are outside checked grammar")
                kind, method = Type.INT, "int"
            else:
                if n != length or n > 4096:
                    self.error(arg, "cbor2 requires exact definite payload length at most 4096 bytes")
                if major == 3:
                    try:
                        data[1+width:].decode("utf-8", "strict")
                    except UnicodeDecodeError:
                        self.error(arg, "cbor2 text payload requires valid UTF-8 scalars")
                    kind, method = Type.STR, "text"
                else:
                    kind, method = Type.BYTES, "bytes"
        escaped = "".join(f"\\x{b:02x}" for b in data)
        self.needs_cbor2 = self.needs_bytes = True
        return Value(kind, f'py_cbor2::load_{method}(b"{escaped}", {self.location(node)})')

    def jsonpointer_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("jsonpointer", "resolve_pointer")

    def jsonpointer_validate(self, node: ast.Call) -> tuple[str, bool, object]:
        if (len(node.args) != 2 or node.keywords
                or any(isinstance(a, ast.Starred) for a in node.args)):
            self.error(node, "jsonpointer.resolve_pointer requires two positional literal arguments")
        def text(value, cap):
            if (not isinstance(value, ast.Constant) or type(value.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in value.value)
                    or len(value.value.encode("utf-8")) > cap):
                self.error(value if value is not None else node, f"jsonpointer requires literal Unicode scalar string <= {cap} UTF-8 bytes")
            return value.value
        pointer = text(node.args[1], 4096)
        if pointer.count("/") > 64:
            self.error(node.args[1], "jsonpointer path exceeds 64 parts")
        count = 0
        total = 0
        prefix = "py_jsonpointer::Node::"
        def tree(item, depth):
            nonlocal count, total
            count += 1
            if count > 256 or depth > 8:
                self.error(item, "jsonpointer document exceeds 256 nodes or depth 8")
            if isinstance(item, ast.List):
                if len(item.elts) > 64:
                    self.error(item, "jsonpointer array exceeds 64 entries")
                items = [tree(v, depth+1) for v in item.elts]
                return prefix + "Array(&[" + ", ".join(code for code, _ in items) + "])", [v for _, v in items]
            if isinstance(item, ast.Dict):
                if len(item.keys) > 64:
                    self.error(item, "jsonpointer object exceeds 64 entries")
                fields = []
                obj = {}
                for k, v in zip(item.keys, item.values):
                    key = text(k, 256)
                    if key in obj:
                        self.error(k, "jsonpointer object keys must be unique")
                    total += len(key.encode("utf-8"))
                    code, val = tree(v, depth+1)
                    obj[key] = val
                    fields.append(f"({rust_string(key)}, {code})")
                # The reference's default verbose missing-key diagnostic
                # contains repr of the literal dict in insertion order.
                return prefix + "Object(&[" + ", ".join(fields) + f"], {rust_string(repr(obj))})", obj
            if isinstance(item, ast.Constant):
                n = item.value
            elif (isinstance(item, ast.UnaryOp) and isinstance(item.op, (ast.UAdd, ast.USub))
                    and isinstance(item.operand, ast.Constant) and type(item.operand.value) in (int, float)):
                n = -item.operand.value if isinstance(item.op, ast.USub) else item.operand.value
            else:
                self.error(item, "jsonpointer document requires literal JSON values only")
            if n is None:
                return prefix + "Null", n
            if type(n) is bool:
                return prefix + "Bool(" + str(n).lower() + ")", n
            if type(n) is int:
                if not INT_MIN <= n <= INT_MAX:
                    self.error(item, "jsonpointer integer outside signed i128 range")
                return prefix + f"Int({n}_i128)", n
            if type(n) is float:
                if not math.isfinite(n):
                    self.error(item, "jsonpointer number must be finite")
                return prefix + f"Float({n!r}_f64)", n
            if type(n) is str:
                st = text(item, 4096)
                total += len(st.encode("utf-8"))
                return prefix + f"Text({rust_string(st)})", st
            self.error(item, "jsonpointer document requires literal JSON values only")
        doc, val = tree(node.args[0], 0)
        if total > 4096:
            self.error(node.args[0], "jsonpointer key/string payload exceeds 4096 UTF-8 bytes")
        # Infer static leaf type and identify intentional rejection of
        # EndOfList. Rust reparses the original path and walks the full tree.
        valid = not bool(re.search(r"~[^01]|~$", pointer)) and (not pointer or pointer.startswith("/"))
        # Python '$' also matches the position before a final newline;
        # that case is already caught by ~[^01].
        if valid and pointer:
            for raw in pointer[1:].split("/"):
                part = raw.replace("~1", "/").replace("~0", "~")
                if type(val) is dict:
                    if part not in val:
                        valid = False
                        break
                    val = val[part]
                elif type(val) is list:
                    if part == "-":
                        self.error(node.args[1], "jsonpointer EndOfList is outside checked domain")
                    if not re.fullmatch(r"0|[1-9][0-9]*", part):
                        valid = False
                        break
                    # At most 64 items; longer decimal strings cannot fit.
                    if len(part) > 2 or int(part) >= len(val):
                        valid = False
                        break
                    val = val[int(part)]
                else:
                    valid = False
                    break
        self.needs_jsonpointer = True
        return f"py_jsonpointer::resolve({doc}, {rust_string(pointer)}, {self.location(node)})", valid, val

    @staticmethod
    def jsonpointer_scalar(code: str, value: object) -> Value:
        kind, method = {int: (Type.INT, "int_value"), bool: (Type.BOOL, "bool_value"),
                        str: (Type.STR, "str_value"), float: (Type.FLOAT, "float_value"),
                        type(None): (Type.NONE, "null_value")}[type(value)]
        return Value(kind, f"{code}.{method}()")

    def jsonpointer_result(self, node: ast.Call) -> Value:
        code, valid, value = self.jsonpointer_validate(node)
        if not valid:
            return Value(Type.NONE, f"{code}.unreachable_value()")
        if type(value) in {dict, list}:
            self.error(node, "jsonpointer container results require immediate known key/index or len/bool")
        return self.jsonpointer_scalar(code, value)

    def jsonpointer_projection(self, node: ast.Call, key: ast.expr) -> Value:
        code, valid, value = self.jsonpointer_validate(node)
        if not valid:
            self.error(node, "jsonpointer invalid pointer is supported only as direct failing call")
        if type(value) is dict:
            if not isinstance(key, ast.Constant) or type(key.value) is not str or key.value not in value:
                self.error(key, "jsonpointer object projection requires a known literal str key")
            val = value[key.value]
            selected = f"{code}.field({rust_string(key.value)})"
        elif type(value) is list:
            if isinstance(key, ast.Constant) and type(key.value) is int:
                idx = key.value
            elif (isinstance(key, ast.UnaryOp) and isinstance(key.op, (ast.UAdd, ast.USub))
                    and isinstance(key.operand, ast.Constant) and type(key.operand.value) is int):
                idx = -key.operand.value if isinstance(key.op, ast.USub) else key.operand.value
            else:
                self.error(key, "jsonpointer array projection requires a literal integer index")
            if not -len(value) <= idx < len(value):
                self.error(key, "jsonpointer array projection requires an in-range literal index")
            val = value[idx]
            selected = f"{code}.at({idx}_i128)"
        else:
            self.error(key, "jsonpointer subscript projection requires a list or object result")
        if type(val) in {dict, list}:
            self.error(key, "jsonpointer projection must select a scalar")
        return self.jsonpointer_scalar(selected, val)

    def fastjsonschema_call(self, node: ast.AST) -> bool:
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Call)
                and self.module_member(node.func.func) == ("fastjsonschema", "compile"))

    def fastjsonschema_validate(self, node: ast.Call) -> tuple[str, object]:
        ctor = node.func
        if (len(ctor.args) != 1 or ctor.keywords or not isinstance(ctor.args[0], ast.Dict)
                or len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred)):
            self.error(node, "fastjsonschema requires immediate compile(literal schema dict)(literal instance)")
        schema = ctor.args[0]
        def text(value, cap):
            if (not isinstance(value, ast.Constant) or type(value.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in value.value)
                    or len(value.value.encode("utf-8")) > cap):
                self.error(value if value is not None else node, f"fastjsonschema requires literal Unicode scalar string <= {cap} UTF-8 bytes")
            return value.value
        kind = None
        required = []
        seen = set()
        for key_node, val in zip(schema.keys, schema.values):
            key = text(key_node, 256)
            if key in seen or key not in {"type", "required"}:
                self.error(key_node, "fastjsonschema schema allows only unique type and required keys")
            seen.add(key)
            if key == "type":
                kind = text(val, 32)
                if kind not in {"null", "boolean", "integer", "number", "string", "array", "object"}:
                    self.error(val, "fastjsonschema type must name one of the seven JSON types")
            else:
                if not isinstance(val, ast.List) or len(val.elts) > 64:
                    self.error(val, "fastjsonschema required must be a literal list of <=64 unique string keys")
                required = [text(x, 256) for x in val.elts]
                if len(required) != len(set(required)) or sum(len(k.encode("utf-8")) for k in required) > 4096:
                    self.error(val, "fastjsonschema required keys must be unique and total <=4096 UTF-8 bytes")
        total = 0
        def scalar(item):
            nonlocal total
            if isinstance(item, ast.Constant):
                n = item.value
            elif (isinstance(item, ast.UnaryOp) and isinstance(item.op, (ast.UAdd, ast.USub))
                    and isinstance(item.operand, ast.Constant) and type(item.operand.value) in (int, float)):
                n = -item.operand.value if isinstance(item.op, ast.USub) else item.operand.value
            else:
                self.error(item, "fastjsonschema instance must contain literal JSON scalars only")
            prefix = "py_fastjsonschema::Scalar::"
            if n is None:
                return prefix + "Null", n
            if type(n) is bool:
                return prefix + "Bool(" + str(n).lower() + ")", n
            if type(n) is int:
                if not INT_MIN <= n <= INT_MAX:
                    self.error(item, "fastjsonschema instance integer outside signed i128 range")
                return prefix + f"Int({n}_i128)", n
            if type(n) is float:
                if not math.isfinite(n):
                    self.error(item, "fastjsonschema instance number must be finite")
                return prefix + f"Float({n!r}_f64)", n
            if type(n) is str:
                st = text(item, 4096)
                total += len(st.encode("utf-8"))
                return prefix + f"Text({rust_string(st)})", st
            self.error(item, "fastjsonschema instance must contain literal JSON scalars only")
        data = node.args[0]
        if isinstance(data, ast.List):
            if len(data.elts) > 64:
                self.error(data, "fastjsonschema flat instance list exceeds 64 items")
            items = [scalar(x) for x in data.elts]
            rendered = "py_fastjsonschema::Instance::Array(&[" + ", ".join(x[0] for x in items) + "])"
            value = [x[1] for x in items]
        elif isinstance(data, ast.Dict):
            if len(data.keys) > 64:
                self.error(data, "fastjsonschema flat instance object exceeds 64 fields")
            pairs = []
            value = {}
            for k, v in zip(data.keys, data.values):
                name = text(k, 256)
                if name in value:
                    self.error(k, "fastjsonschema instance object keys must be unique")
                total += len(name.encode("utf-8"))
                code, scalar_value = scalar(v)
                value[name] = scalar_value
                pairs.append(f"({rust_string(name)}, {code})")
            rendered = "py_fastjsonschema::Instance::Object(&[" + ", ".join(pairs) + "])"
        else:
            code, value = scalar(data)
            rendered = "py_fastjsonschema::Instance::Scalar(" + code + ")"
        if total > 4096:
            self.error(data, "fastjsonschema instance key/string payload exceeds 4096 UTF-8 bytes")
        self.needs_fastjsonschema = True
        t = "None" if kind is None else f"Some({rust_string(kind)})"
        keys = ", ".join(f"({rust_string(k)}, {rust_string(repr(k))})" for k in required)
        return f"py_fastjsonschema::validate({t}, &[{keys}], {rendered}, {self.location(node)})", value

    @staticmethod
    def fastjsonschema_scalar(code: str, value: object) -> Value:
        kind, method = {int: (Type.INT, "int_value"), bool: (Type.BOOL, "bool_value"),
                        str: (Type.STR, "str_value"), float: (Type.FLOAT, "float_value"),
                        type(None): (Type.NONE, "null_value")}[type(value)]
        return Value(kind, f"{code}.{method}()")

    def fastjsonschema_projection(self, node: ast.Call, key: ast.expr) -> Value:
        code, value = self.fastjsonschema_validate(node)
        if type(value) is dict:
            if not isinstance(key, ast.Constant) or type(key.value) is not str or key.value not in value:
                self.error(key, "fastjsonschema object projection requires a known literal str key")
            return self.fastjsonschema_scalar(f"{code}.field({rust_string(key.value)})", value[key.value])
        if type(value) is list:
            if isinstance(key, ast.Constant) and type(key.value) is int:
                idx = key.value
            elif (isinstance(key, ast.UnaryOp) and isinstance(key.op, (ast.UAdd, ast.USub))
                    and isinstance(key.operand, ast.Constant) and type(key.operand.value) is int):
                idx = -key.operand.value if isinstance(key.op, ast.USub) else key.operand.value
            else:
                self.error(key, "fastjsonschema array projection requires a literal integer index")
            if not -len(value) <= idx < len(value):
                self.error(key, "fastjsonschema array projection requires an in-range literal index")
            return self.fastjsonschema_scalar(f"{code}.at({idx}_i128)", value[idx])
        self.error(key, "fastjsonschema subscript projection requires a flat list or object result")

    def referencing_contents_call(self, node: ast.AST) -> bool:
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "contents"):
            return False
        chain = node.func.value
        # Recognize the chain without accepting unrelated contents methods.
        while isinstance(chain, ast.Call) and isinstance(chain.func, ast.Attribute) and chain.func.attr == "with_resource":
            chain = chain.func.value
        return isinstance(chain, ast.Call) and self.module_member(chain.func) == ("referencing", "Registry")

    def referencing_contents(self, node: ast.Call) -> tuple[str, dict[str, object]]:
        def uri(arg):
            if (not isinstance(arg, ast.Constant) or type(arg.value) is not str
                    or len(arg.value) > 256 or not re.fullmatch(r"urn:[A-Za-z0-9][A-Za-z0-9_.:-]*#*", arg.value)):
                self.error(arg, "referencing requires a literal local ASCII urn <=256 bytes")
            return arg.value
        if len(node.args) != 1 or node.keywords:
            self.error(node, "referencing contents requires one positional literal local urn")
        lookup = uri(node.args[0])
        chain = node.func.value
        regs = []
        while isinstance(chain, ast.Call) and isinstance(chain.func, ast.Attribute) and chain.func.attr == "with_resource":
            if len(regs) >= 16 or len(chain.args) != 2 or chain.keywords:
                self.error(chain, "referencing allows 1..16 with_resource(literal urn, inline Resource) calls")
            regs.append(chain.args)
            chain = chain.func.value
        if not regs or chain.args or chain.keywords:
            self.error(chain, "referencing Registry() must be empty and register at least one resource")
        def text(arg, cap):
            if (not isinstance(arg, ast.Constant) or type(arg.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in arg.value)
                    or len(arg.value.encode("utf-8")) > cap):
                self.error(arg if arg is not None else node, f"referencing requires literal Unicode scalar string <= {cap} UTF-8 bytes")
            return arg.value
        rendered = []
        fields_by_uri = {}
        for address, resource in reversed(regs):
            address_text = uri(address)
            if (not isinstance(resource, ast.Call) or not isinstance(resource.func, ast.Attribute)
                    or self.module_member(resource.func.value) != ("referencing", "Resource")
                    or resource.func.attr not in ("from_contents", "opaque")
                    or len(resource.args) != 1 or resource.keywords
                    or not isinstance(resource.args[0], ast.Dict)):
                self.error(resource, "referencing supports only inline Resource.from_contents/opaque(literal flat object)")
            document = resource.args[0]
            if len(document.keys) > 64:
                self.error(document, "referencing resource exceeds 64 fields")
            fields = {}
            pairs = []
            total = 0
            for key, val in zip(document.keys, document.values):
                name = text(key, 256)
                if name in fields:
                    self.error(key, "referencing resource keys must be unique")
                total += len(name.encode("utf-8"))
                if isinstance(val, ast.Constant):
                    value = val.value
                elif (isinstance(val, ast.UnaryOp) and isinstance(val.op, (ast.UAdd, ast.USub))
                      and isinstance(val.operand, ast.Constant) and type(val.operand.value) is int):
                    value = -val.operand.value if isinstance(val.op, ast.USub) else val.operand.value
                else:
                    self.error(val, "referencing resource requires literal scalar field values")
                if value is None:
                    scalar = "Null"
                elif type(value) is bool:
                    scalar = "Bool(" + str(value).lower() + ")"
                elif type(value) is int and INT_MIN <= value <= INT_MAX:
                    scalar = f"Int({value}_i128)"
                elif type(value) is str:
                    value = text(val, 4096)
                    total += len(value.encode("utf-8"))
                    scalar = f"Text({rust_string(value)})"
                else:
                    self.error(val, "referencing supports literal signed i128/bool/null/Unicode-scalar str fields")
                fields[name] = value
                pairs.append(f"({rust_string(name)}, py_referencing::Scalar::{scalar})")
            if total > 4096:
                self.error(document, "referencing resource key/string payload exceeds 4096 UTF-8 bytes")
            if resource.func.attr == "from_contents":
                dialect = fields.get("$schema")
                if type(dialect) is not str or dialect.rstrip("#") != "https://json-schema.org/draft/2020-12/schema":
                    self.error(document, "referencing Resource.from_contents requires the exact draft2020-12 $schema")
            fields_by_uri[address_text.rstrip("#")] = fields
            rendered.append(f"({rust_string(address_text)}, &[{', '.join(pairs)}])")
        fields = fields_by_uri.get(lookup.rstrip("#"))
        if fields is None:
            self.error(node.args[0], "referencing contents requires a known registered local urn")
        self.needs_referencing = True
        return f"py_referencing::contents(&[{', '.join(rendered)}], {rust_string(lookup)}, {self.location(node)})", fields

    def referencing_projection(self, node: ast.Call, key: ast.expr) -> Value:
        code, fields = self.referencing_contents(node)
        if not isinstance(key, ast.Constant) or type(key.value) is not str or key.value not in fields:
            self.error(key, "referencing contents needs known literal string key")
        kind, method = {int:(Type.INT,"int_at"),bool:(Type.BOOL,"bool_at"),
                        str:(Type.STR,"str_at"),type(None):(Type.NONE,"null_at")}[type(fields[key.value])]
        return Value(kind, f"{code}.{method}({rust_string(key.value)}, {self.location(key)})")

    def jsonschema_validate(self, node: ast.Call) -> Value:
        ctor = node.func.value
        if (node.func.attr != "is_valid" or len(ctor.args) != 1 or ctor.keywords
                or len(node.args) != 1 or node.keywords
                or not isinstance(ctor.args[0], ast.Dict)
                or isinstance(node.args[0], ast.Starred)):
            self.error(node, "jsonschema requires immediate Draft202012Validator(literal schema dict).is_valid(literal instance)")
        schema = ctor.args[0]
        def text(value, cap):
            if (not isinstance(value, ast.Constant) or type(value.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in value.value)
                    or len(value.value.encode("utf-8")) > cap):
                self.error(value if value is not None else node, f"jsonschema requires literal Unicode scalar string <= {cap} UTF-8 bytes")
            return value.value
        kind = None
        required = []
        seen = set()
        for key_node, val in zip(schema.keys, schema.values):
            key = text(key_node, 256)
            if key in seen or key not in {"type", "required"}:
                self.error(key_node, "jsonschema schema allows only unique type and required keys")
            seen.add(key)
            if key == "type":
                kind = text(val, 32)
                if kind not in {"null", "boolean", "integer", "number", "string", "array", "object"}:
                    self.error(val, "jsonschema type must name one of the seven JSON types")
            else:
                if not isinstance(val, ast.List) or len(val.elts) > 64:
                    self.error(val, "jsonschema required must be a literal list of <=64 unique string keys")
                required = [text(x, 256) for x in val.elts]
                if len(required) != len(set(required)) or sum(len(k.encode("utf-8")) for k in required) > 4096:
                    self.error(val, "jsonschema required keys must be unique and total <=4096 UTF-8 bytes")
        total = 0
        def scalar(item):
            nonlocal total
            if isinstance(item, ast.Constant):
                n = item.value
            elif (isinstance(item, ast.UnaryOp) and isinstance(item.op, (ast.UAdd, ast.USub))
                    and isinstance(item.operand, ast.Constant) and type(item.operand.value) in (int, float)):
                n = -item.operand.value if isinstance(item.op, ast.USub) else item.operand.value
            else:
                self.error(item, "jsonschema instance must contain literal JSON scalars only")
            prefix = "py_jsonschema::Scalar::"
            if n is None:
                return prefix + "Null"
            if type(n) is bool:
                return prefix + "Bool(" + str(n).lower() + ")"
            if type(n) is int:
                if not INT_MIN <= n <= INT_MAX:
                    self.error(item, "jsonschema instance integer outside signed i128 range")
                return prefix + f"Int({n}_i128)"
            if type(n) is float:
                if not math.isfinite(n):
                    self.error(item, "jsonschema instance number must be finite")
                return prefix + f"Float({n!r}_f64)"
            if type(n) is str:
                st = text(item, 4096)
                total += len(st.encode("utf-8"))
                return prefix + f"Text({rust_string(st)})"
            self.error(item, "jsonschema instance must contain literal JSON scalars only")
        data = node.args[0]
        if isinstance(data, ast.List):
            if len(data.elts) > 64:
                self.error(data, "jsonschema flat instance list exceeds 64 items")
            rendered = "py_jsonschema::Instance::Array(&[" + ", ".join(scalar(x) for x in data.elts) + "])"
        elif isinstance(data, ast.Dict):
            if len(data.keys) > 64:
                self.error(data, "jsonschema flat instance object exceeds 64 fields")
            pairs = []
            seen = set()
            for k, v in zip(data.keys, data.values):
                name = text(k, 256)
                if name in seen:
                    self.error(k, "jsonschema instance object keys must be unique")
                seen.add(name)
                total += len(name.encode("utf-8"))
                pairs.append(f"({rust_string(name)}, {scalar(v)})")
            rendered = "py_jsonschema::Instance::Object(&[" + ", ".join(pairs) + "])"
        else:
            rendered = "py_jsonschema::Instance::Scalar(" + scalar(data) + ")"
        if total > 4096:
            self.error(data, "jsonschema instance key/string payload exceeds 4096 UTF-8 bytes")
        self.needs_jsonschema = True
        t = "None" if kind is None else f"Some({rust_string(kind)})"
        keys = ", ".join(map(rust_string, required))
        return Value(Type.BOOL, f"py_jsonschema::is_valid({t}, &[{keys}], {rendered})")

    def bs4_title(self, node: ast.Call, find: ast.Call, soup: ast.Call) -> Value:
        if node.args or node.keywords:
            self.error(node, "bs4 title get_text requires no arguments or options")
        if (len(find.args) != 1 or find.keywords or not isinstance(find.args[0], ast.Constant)
                or type(find.args[0].value) is not str or find.args[0].value != "title"):
            self.error(find, "bs4 requires immediate .find('title')")
        if (len(soup.args) != 2 or soup.keywords or not isinstance(soup.args[0], ast.Constant)
                or type(soup.args[0].value) is not str or not isinstance(soup.args[1], ast.Constant)
                or type(soup.args[1].value) is not str or soup.args[1].value != "html.parser"):
            self.error(soup, "bs4.BeautifulSoup requires positional literal HTML str and 'html.parser'")
        source = soup.args[0].value
        if any((ord(c)<32 and c not in " \t\r\n\f") or c=="\x7f" or 0xd800<=ord(c)<=0xdfff for c in source) or len(source.encode("utf-8"))>4096:
            self.error(soup, "bs4 HTML outside size/character limits")
        # Validate a rigid grammar, without invoking or loading any HTML
        # parser; the generated Rust reparses the original source.
        i = 0
        spaces = " \t\r\n\f"
        def bad():
            self.error(soup, "bs4 HTML outside bounded title grammar")
        def skip():
            nonlocal i
            while i<len(source) and source[i] in spaces:
                i+=1
        def tag(name, close=False):
            nonlocal i
            token = ("</" if close else "<")+name
            part=source[i:i+len(token)]
            if not part.isascii() or part.lower()!=token:
                return False
            j=i+len(token)
            while j<len(source) and source[j] in spaces:
                j+=1
            if j>=len(source) or source[j]!=">":
                return False
            i=j+1
            return True
        def expect(name, close=False):
            if not tag(name,close):
                bad()
        def content(name):
            nonlocal i
            end=source.find("<",i)
            if end<0 or re.search(r"&(?!amp;|lt;|gt;|quot;|apos;|nbsp;)",source[i:end]):
                bad()
            i=end
            expect(name,True)
        skip()
        wrapped=tag("html")
        if wrapped:
            skip()
            expect("head")
            skip()
        expect("title")
        content("title")
        skip()
        if wrapped:
            expect("head",True)
            skip()
            if tag("body"):
                content("body")
                skip()
            expect("html",True)
            skip()
        if i!=len(source):
            bad()
        self.needs_bs4 = True
        return Value(Type.STR, f"py_bs4::title_text({rust_string(source)}, {self.location(soup)})")

    def xmltodict_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("xmltodict", "parse")

    def xmltodict_project(self, node: ast.Call, root_key: ast.AST, field_key: ast.AST | None) -> Value:
        if len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant) or type(node.args[0].value) is not str:
            self.error(node, "xmltodict.parse requires one positional literal XML str, no options")
        source = node.args[0].value
        if any(not (c in "\t\r\n" or 0x20 <= ord(c) <= 0xd7ff or 0xe000 <= ord(c) <= 0xfffd
                    or 0x10000 <= ord(c) <= 0x10ffff) for c in source) or len(source.encode("utf-8")) > 4096:
            self.error(node, "xmltodict XML outside size/character limits")
        # Validate a small grammar without invoking a general XML parser.
        # The Rust output receives the original XML and parses it independently.
        doc = source.replace("\r\n", "\n").replace("\r", "\n")
        i = 0
        def bad():
            self.error(node, "xmltodict XML outside bounded single-element grammar")
        def take(token):
            nonlocal i
            if doc.startswith(token, i):
                i += len(token)
                return True
            return False
        def space():
            nonlocal i
            start = i
            while i < len(doc) and doc[i] in " \t\n":
                i += 1
            return i != start
        def name():
            nonlocal i
            m = re.match(r"[A-Za-z_][A-Za-z0-9_.-]*", doc[i:])
            if m is None or len(m.group()) > 128 or m.group() == "xmlns":
                bad()
            i += len(m.group())
            return m.group()
        def decode(raw, attr):
            if "<" in raw or (not attr and "]]>" in raw):
                bad()
            if attr:
                raw = raw.replace("\t", " ").replace("\n", " ")
            # Validate every ampersand and decode once, without recursion.
            entities = {"amp":"&", "lt":"<", "gt":">", "apos":"'","quot":'"'}
            if re.search(r"&(?!amp;|lt;|gt;|apos;|quot;)", raw):
                bad()
            return re.sub(r"&(amp|lt|gt|apos|quot);", lambda m: entities[m.group(1)], raw)
        space()
        if not take("<"):
            bad()
        root = name()
        attrs = {}
        text = ""
        while True:
            separated = space()
            if take("/>"):
                break
            if take(">"):
                end = doc.find("<", i)
                if end < 0:
                    bad()
                text = decode(doc[i:end], False).strip()
                i = end
                if not take("</") or name() != root:
                    bad()
                space()
                if not take(">"):
                    bad()
                break
            if not separated or len(attrs) == 32:
                bad()
            key = name()
            if "@"+key in attrs:
                bad()
            space()
            if not take("="):
                bad()
            space()
            if i >= len(doc) or doc[i] not in "'\"":
                bad()
            quote = doc[i]
            i += 1
            end = doc.find(quote, i)
            if end < 0:
                bad()
            attrs["@"+key] = decode(doc[i:end], True)
            i = end+1
        space()
        if i != len(doc):
            bad()
        if not isinstance(root_key, ast.Constant) or type(root_key.value) is not str or root_key.value != root:
            self.error(root_key, "xmltodict requires immediate known literal root key")
        args = f"{rust_string(source)}, {rust_string(root)}"
        loc = self.location(node)
        self.needs_xmltodict = True
        if attrs:
            if text:
                attrs["#text"] = text
            if not isinstance(field_key, ast.Constant) or type(field_key.value) is not str or field_key.value not in attrs:
                self.error(field_key if field_key is not None else root_key, "xmltodict attributed root requires immediate known literal @attribute or #text")
            return Value(Type.STR, f"py_xmltodict::field({args}, {rust_string(field_key.value)}, {loc})")
        if field_key is not None:
            self.error(field_key, "xmltodict attribute-free root is a scalar, not an object")
        if text:
            return Value(Type.STR, f"py_xmltodict::root_scalar({args}, {loc})")
        return Value(Type.NONE, f"py_xmltodict::root_null({args}, {loc})")

    def jmespath_search(self, node: ast.Call) -> Value:
        if len(node.args) != 2 or node.keywords or any(isinstance(x, ast.Starred) for x in node.args):
            self.error(node, "jmespath.search requires two positional arguments: literal path and data")
        path_node, data_node = node.args
        if (not isinstance(path_node, ast.Constant) or type(path_node.value) is not str
                or not path_node.value.isascii() or not 1 <= len(path_node.value) <= 256):
            self.error(path_node, "jmespath path must be literal ASCII of 1..256 bytes")
        path = path_node.value
        steps = []
        i = 0
        while i < len(path):
            field = False
            if i == 0 and path[i] != "[":
                field = True
            elif path[i] == ".":
                field = True
                i += 1
            if field:
                m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", path[i:])
                if m is None:
                    self.error(path_node, "jmespath invalid bare field step")
                steps.append(m.group())
                i += len(m.group())
            else:
                m = re.match(r"\[(-?(?:0|[1-9][0-9]*))\]", path[i:])
                if m is None:
                    self.error(path_node, "jmespath invalid canonical bracket index step")
                number = m.group(1)
                if len(number) > 11 or not -(1 << 31) <= int(number) < (1 << 31):
                    self.error(path_node, "jmespath index outside signed i32")
                steps.append(int(number))
                i += len(m.group())
            if len(steps) > 16:
                self.error(path_node, "jmespath path exceeds 16 steps")

        count = payload = 0
        def string_literal(item, cap):
            if (not isinstance(item, ast.Constant) or type(item.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in item.value)
                    or len(item.value.encode("utf-8")) > cap):
                self.error(item if item is not None else node, "jmespath expected bounded literal Unicode scalar string")
            return item.value
        def tree(item, depth):
            nonlocal count, payload
            count += 1
            if count > 256 or depth > 8:
                self.error(item, "jmespath literal data exceeds 256 nodes or depth 8")
            prefix = "py_jmespath::Node::"
            if isinstance(item, ast.Dict):
                if len(item.keys) > 64:
                    self.error(item, "jmespath object exceeds 64 entries")
                values = {}
                code = []
                for key, val in zip(item.keys, item.values):
                    k = string_literal(key, 256)
                    if k in values:
                        self.error(key, "jmespath data keys must be unique")
                    payload += len(k.encode("utf-8"))
                    value, rendered = tree(val, depth + 1)
                    values[k] = value
                    code.append(f"({rust_string(k)}, {rendered})")
                return values, prefix + "Object(&[" + ", ".join(code) + "])"
            if isinstance(item, ast.List):
                if len(item.elts) > 64:
                    self.error(item, "jmespath array exceeds 64 items")
                pairs = [tree(v, depth + 1) for v in item.elts]
                return [v for v, _ in pairs], prefix + "Array(&[" + ", ".join(c for _, c in pairs) + "])"
            if isinstance(item, ast.Constant):
                n = item.value
            elif (isinstance(item, ast.UnaryOp) and isinstance(item.op, (ast.UAdd, ast.USub))
                    and isinstance(item.operand, ast.Constant) and type(item.operand.value) is int):
                n = -item.operand.value if isinstance(item.op, ast.USub) else item.operand.value
            else:
                self.error(item, "jmespath data requires literal JSON scalar/list/object")
            if n is None:
                return None, prefix + "Null"
            if type(n) is bool:
                return n, prefix + "Bool(" + str(n).lower() + ")"
            if type(n) is int:
                if not INT_MIN <= n <= INT_MAX:
                    self.error(item, "jmespath data integer outside signed i128 range")
                return n, prefix + f"Int({n}_i128)"
            if type(n) is str:
                st = string_literal(item, 4096)
                payload += len(st.encode("utf-8"))
                return st, prefix + f"Text({rust_string(st)})"
            self.error(item, "jmespath data requires literal JSON scalar/list/object")
        value, rendered = tree(data_node, 0)
        if payload > 4096:
            self.error(data_node, "jmespath key/string payload exceeds 4096 UTF-8 bytes")
        # Infer only the static Rust result type from bounded literal shape.
        # The generated code reparses the original path and looks up the
        # original data in Rust rather than embedding the selected value.
        for step in steps:
            if type(step) is str:
                value = value.get(step) if type(value) is dict else None
            else:
                value = value[step] if type(value) is list and -len(value) <= step < len(value) else None
        kind, method = {type(None): (Type.NONE, "null"), bool: (Type.BOOL, "bool"),
                        int: (Type.INT, "int"), str: (Type.STR, "text")}.get(type(value), (None, None))
        if kind is None:
            self.error(node, "jmespath selected container is outside scalar-result subset")
        self.needs_jmespath = True
        return Value(kind, f"py_jmespath::search_{method}({rust_string(path)}, &{rendered}, {self.location(node)})")

    def pprint_call(self, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            self.error(node, "pprint.pformat requires one positional list[int] argument")
        if len(node.keywords) > 1 or any(k.arg != "width" for k in node.keywords):
            self.error(node, "pprint.pformat accepts only the optional keyword width")
        value = self.require(self.expr(node.args[0], scope), Type.INT_LIST, node.args[0])
        width = "80_i128"
        if node.keywords:
            arg = node.keywords[0].value
            width = self.require(self.expr(arg, scope), Type.INT, arg)
        # The list operand captures its shared handle, not a snapshot. Rust
        # evaluates width second, before the callee reads the list's contents.
        self.needs_pprint = True
        return Value(Type.STR, f"py_pretty::pformat({value}, {width}, {self.location(node)})")

    def sequence_ratio(self, ctor: ast.Call, method: ast.Attribute, node: ast.Call, scope: Scope) -> Value:
        if method.attr != "ratio":
            self.error(method, "difflib.SequenceMatcher supports only the immediate .ratio() method")
        if node.args or node.keywords:
            self.error(node, "ratio() takes no arguments")
        if len(ctor.args) != 3 or any(isinstance(arg, ast.Starred) for arg in ctor.args):
            self.error(ctor, "SequenceMatcher requires three positional arguments: None, str a, str b")
        junk, a, b = ctor.args
        if not isinstance(junk, ast.Constant) or junk.value is not None:
            self.error(junk, "SequenceMatcher requires literal None for isjunk")
        if len(ctor.keywords) != 1 or ctor.keywords[0].arg != "autojunk":
            self.error(ctor, "SequenceMatcher requires the explicit keyword autojunk=False")
        option = ctor.keywords[0].value
        if not isinstance(option, ast.Constant) or option.value is not False:
            self.error(option, "autojunk must be the literal False")
        # Rust evaluates its two call operands once, left to right, like Python.
        left = self.require(self.expr(a, scope), Type.STR, a)
        right = self.require(self.expr(b, scope), Type.STR, b)
        self.needs_matcher = True
        return Value(Type.FLOAT, f"py_matcher::ratio({left}, {right})")

    def byte_codec_call(self, node: ast.Call, scope: Scope) -> Value:
        # Lower even long chains (including mixed encode/decode) to sequential
        # statements: evaluate the input once, and report each original call site.
        ops = []
        while isinstance(node, ast.Call):
            binding = self.module_member(node.func)
            if binding not in BYTE_CODEC_CALLS:
                break
            module, name = binding
            if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
                self.error(node, f"{module}.{name} requires exactly one positional bytes argument")
            if name != "b64decode" and node.keywords:
                self.error(node, f"{name} takes no keyword arguments in this subset")
            if name == "b64decode":
                if not (len(node.keywords) == 1 and node.keywords[0].arg == "validate"
                        and isinstance(node.keywords[0].value, ast.Constant)
                        and node.keywords[0].value.value is True):
                    self.error(node, "b64decode requires exactly the keyword validate=True (literal)")
            ops.append((module, name, self.location(node)))
            node = node.args[0]
        src = self.require(self.expr(node, scope), Type.BYTES, node)
        self.needs_bytes = True
        temp = self.ident("codec")
        code = [f"let mut {temp} = {src};"]
        for module, name, pos in reversed(ops):
            self.used_byte_codecs.add(module)
            where = f", {pos}" if name in {"b64decode", "unhexlify", "decompress", "compress"} else ""
            code.append(f"{temp} = py_{module}::{name}({temp}{where});")
        return Value(Type.BYTES, "{ " + " ".join(code) + " " + temp + " }")

    def struct_call(self, name: str, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 2 or node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            self.error(node, f"struct.{name} requires exactly two positional arguments")
        fmt, arg = node.args
        formats = {"<I": "U32Le", ">I": "U32Be", "<h": "I16Le"}
        if not (isinstance(fmt, ast.Constant) and type(fmt.value) is str and fmt.value in formats):
            self.error(fmt, "struct format must be a literal '<I', '>I' or '<h'")
        packing = name == "pack"
        value = self.require(self.expr(arg, scope), Type.INT if packing else Type.BYTES, arg)
        self.needs_struct = self.needs_bytes = True
        return Value(Type.BYTES if packing else Type.STRUCT_ONE,
                     f"py_struct::Format::{formats[fmt.value]}.{name}({value}, {self.location(node)})")

    def is_fullmatch(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("re", "fullmatch")

    def condition(self, node: ast.AST, scope: Scope) -> str:
        if self.is_fullmatch(node):
            return self.re_test(node, scope)
        return self.truth(self.expr(node, scope), node)

    def re_test(self, node: ast.Call, scope: Scope) -> str:
        if len(node.args) != 2 or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            self.error(node, "re.fullmatch requires two positional arguments: literal ASCII pattern, str")
        expr, subject = node.args
        if not (isinstance(expr, ast.Constant) and type(expr.value) is str
                and expr.value.isascii() and len(expr.value) <= 1024):
            self.error(expr, "re.fullmatch requires a literal ASCII pattern of at most 1024 characters")
        pattern = expr.value
        repeats = {"?": "Opt", "*": "Star", "+": "Plus"}
        def class_member(ch: str) -> bool:
            return ch.isalnum() or ch in "_ "  # pattern is already ASCII
        def invalid():
            self.error(expr, "unsupported re.fullmatch pattern; use ASCII literals, positive [a-z] classes, ?, * or +")
        pos = 0
        atoms = []
        while pos < len(pattern):
            c = pattern[pos]
            pos += 1
            if c == "[":
                mask = 0
                while pos < len(pattern) and pattern[pos] != "]":
                    lo = hi = ord(pattern[pos])
                    if not class_member(pattern[pos]):
                        invalid()
                    pos += 1
                    if pos < len(pattern) and pattern[pos] == "-":
                        pos += 1
                        if pos >= len(pattern) or not class_member(pattern[pos]):
                            invalid()
                        hi = ord(pattern[pos])
                        pos += 1
                        if hi < lo:
                            invalid()
                    mask |= ((1 << (hi - lo + 1)) - 1) << lo
                if not mask or pos == len(pattern):
                    invalid()
                pos += 1
            else:
                if c in r".^$*+?{}[]\|()":
                    invalid()
                mask = 1 << ord(c)
            quantifier = "One"
            if pos < len(pattern) and pattern[pos] in repeats:
                quantifier = repeats[pattern[pos]]
                pos += 1
            atoms.append(f"(0x{mask:x}u128, py_re::Repeat::{quantifier})")
        value = self.require(self.expr(subject, scope), Type.STR, subject)
        self.needs_re = True
        return f"py_re::fullmatch(&[{', '.join(atoms)}], &({value}))"

    def fnmatchcase(self, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 2 or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            self.error(node, "fnmatch.fnmatchcase requires two positional arguments: str, literal pattern")
        subject, expr = node.args
        if not (isinstance(expr, ast.Constant) and type(expr.value) is str and len(expr.value) <= 1024
                and all(not 0xd800 <= ord(c) <= 0xdfff for c in expr.value)):
            self.error(expr, "fnmatch.fnmatchcase requires a literal pattern of at most 1024 Unicode scalars")
        pattern = expr.value
        atoms = []
        star = "py_fnmatch::Atom::Star"

        def member(c: str) -> bool:
            return c.isascii() and (c.isalnum() or c in "_ ")

        def bad_class():
            self.error(expr, "unsupported fnmatch.fnmatchcase class; use positive ASCII letters, digits, "
                             "space, underscore and ascending ranges with those endpoints")

        i = 0
        while i < len(pattern):
            c = pattern[i]
            i += 1
            if c == "*":
                if not atoms or atoms[-1] != star:
                    atoms.append(star)
            elif c == "?":
                atoms.append("py_fnmatch::Atom::Any")
            elif c == "[":
                mask = 0
                while i < len(pattern) and pattern[i] != "]":
                    if not member(pattern[i]):
                        bad_class()
                    lo = hi = ord(pattern[i])
                    i += 1
                    if i < len(pattern) and pattern[i] == "-":
                        i += 1
                        if i >= len(pattern) or not member(pattern[i]) or ord(pattern[i]) < lo:
                            bad_class()
                        hi = ord(pattern[i])
                        i += 1
                    mask |= ((1 << (hi - lo + 1)) - 1) << lo
                if not mask or i == len(pattern):
                    bad_class()
                i += 1
                atoms.append(f"py_fnmatch::Atom::Class(0x{mask:x}u128)")
            else:
                atoms.append(f"py_fnmatch::Atom::Literal(0x{ord(c):x}u32)")
        value = self.require(self.expr(subject, scope), Type.STR, subject)
        self.needs_fnmatch = True
        return Value(Type.BOOL, f"py_fnmatch::fnmatchcase(&({value}), &[{', '.join(atoms)}])")

    def legacy_toml_loads(self, node: ast.Call, module: str = "toml") -> Value:
        # toml 0.10.2 and tomli 2.5.0 share this deliberately restricted,
        # only-valid-documents grammar; never advertise equivalent error handling.
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            self.error(node, f"{module}.loads needs one positional ASCII TOML string literal")
        arg = node.args[0]
        if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
            self.error(arg, f"{module}.loads needs an ASCII TOML string literal, not a computed value")
        doc = arg.value
        if not doc.isascii() or len(doc) > 4096:
            self.error(arg, f"{module} literal must be ASCII and at most 4096 bytes")
        root_names: set[str] = set()
        keys = root_names
        name = r"[A-Za-z0-9_-]{1,64}"
        tail = r" *(?:#.*)?"
        text = r"[A-Za-z0-9 _.,:/@+!?=#%&*(){}<>;-]*"
        pair = re.compile(rf" *(?P<key>{name}) *= *(?:true|false|(?P<num>[+-]?(?:0|[1-9][0-9]*))|\"{text}\"|'{text}'){tail}")
        table = re.compile(rf" *\[ *({name}) *\]{tail}")
        for line_no, line in enumerate(doc.replace("\r\n", "\n").split("\n"), 1):
            if any(not " " <= c <= "~" for c in line):
                self.error(arg, f"{module} unsupported character on line {line_no}")
            if re.fullmatch(tail, line):
                continue
            group = table.fullmatch(line)
            if group is not None:
                if group[1] in root_names:
                    self.error(arg, f"{module} duplicate table or scalar collision on line {line_no}")
                root_names.add(group[1])
                keys = set()
                continue
            field = pair.fullmatch(line)
            if field is None:
                self.error(arg, f"{module} unsupported literal grammar on line {line_no}")
            if field["key"] in keys:
                self.error(arg, f"{module} duplicate key on line {line_no}")
            if field["num"] is not None:
                raw = field["num"]
                if len(raw) > 40 or not INT_MIN <= int(raw) <= INT_MAX:
                    self.error(arg, f"{module} integer outside signed i128 range on line {line_no}")
            keys.add(field["key"])
        # Actual parsing stays in the existing native parser. Its runtime
        # diagnostic paths are unreachable for the validated overlapping grammar.
        return self.toml_loads(node)

    def tomli_w_dumps(self, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            self.error(node, "tomli_w.dumps needs one positional inline dictionary")
        source = node.args[0]
        if (not isinstance(source, ast.Dict) or len(source.keys) > 64
                or any(k is None for k in source.keys)):
            self.error(source, "tomli_w.dumps requires 0..64 explicit inline dictionary pairs")
        seen: set[str] = set()
        pairs = []
        scalar = {Type.STR: "Str", Type.INT: "Int", Type.BOOL: "Bool"}
        for k, v in zip(source.keys, source.values):
            if (not isinstance(k, ast.Constant) or type(k.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in k.value)
                    or len(k.value.encode("utf-8")) > 256):
                self.error(k, "tomli_w keys must be literal Unicode scalar strings of at most 256 UTF-8 bytes")
            if k.value in seen:
                self.error(k, "tomli_w duplicate keys are outside the supported subset")
            seen.add(k.value)
            val = self.expr(v, scope)
            constructor = scalar.get(val.kind)
            if constructor is None:
                self.error(v, "tomli_w values must be typed str, signed i128 int, or bool")
            if isinstance(v, ast.Constant) and type(v.value) is str and len(v.value.encode("utf-8")) > 4096:
                self.error(v, "tomli_w string exceeds 4096 UTF-8 bytes")
            pairs.append(f"({rust_string(k.value)}, py_tomli_w::Scalar::{constructor}({val.text}))")
        # Vec elements evaluate once in insertion order; serialization only
        # begins after the entire dictionary's scalar expressions finish.
        self.needs_tomli_w = True
        return Value(Type.STR, f"py_tomli_w::dumps(vec![{', '.join(pairs)}], {self.location(node)})")

    def tomlkit_roundtrip(self, node: ast.Call) -> Value:
        # Only the immediate, unmodified parse/dumps composition is represented.
        # The checked source is parsed again by the standalone Rust binary,
        # then serialized by retaining its original lexemes and trivia.
        if len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Call):
            self.error(node, "tomlkit requires immediate dumps(parse(one positional literal str))")
        parse = node.args[0]
        if (self.module_member(parse.func) != ("tomlkit", "parse") or len(parse.args) != 1
                or parse.keywords or not isinstance(parse.args[0], ast.Constant)
                or type(parse.args[0].value) is not str):
            self.error(parse, "tomlkit.parse needs one positional ASCII TOML string literal")
        arg = parse.args[0]
        doc = arg.value
        if not doc.isascii() or len(doc) > 4096:
            self.error(arg, "tomlkit literal must be ASCII and at most 4096 bytes")
        root_names: set[str] = set()
        keys = root_names
        name = r"[A-Za-z0-9_-]{1,64}"
        tail = r" *(?:#.*)?"
        text = r"[A-Za-z0-9 _.,:/@+!?=#%&*(){}<>;-]*"
        pair = re.compile(rf" *(?P<key>{name}) *= *(?:true|false|(?P<num>[+-]?(?:0|[1-9][0-9]*))|\"{text}\"|'{text}'){tail}")
        table = re.compile(rf" *\[ *({name}) *\]{tail}")
        for line_no, line in enumerate(doc.replace("\r\n", "\n").split("\n"), 1):
            if any(not " " <= c <= "~" for c in line):
                self.error(arg, f"tomlkit unsupported character on line {line_no}")
            if re.fullmatch(tail, line):
                continue
            group = table.fullmatch(line)
            if group is not None:
                if group[1] in root_names:
                    self.error(arg, f"tomlkit duplicate table or scalar collision on line {line_no}")
                root_names.add(group[1])
                keys = set()
                continue
            field = pair.fullmatch(line)
            if field is None:
                self.error(arg, f"tomlkit unsupported literal grammar on line {line_no}")
            if field["key"] in keys:
                self.error(arg, f"tomlkit duplicate key on line {line_no}")
            if field["num"] is not None:
                raw = field["num"]
                if len(raw) > 40 or not INT_MIN <= int(raw) <= INT_MAX:
                    self.error(arg, f"tomlkit integer outside signed i128 range on line {line_no}")
            keys.add(field["key"])
        self.needs_toml = True
        self.needs_tomlkit = True
        return Value(Type.STR, f"py_tomlkit::roundtrip({rust_string(doc)}, {self.location(node)})")

    def toml_loads(self, node: ast.Call) -> Value:
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            self.error(node, "tomllib.loads needs one positional TOML string literal")
        arg = node.args[0]
        if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
            self.error(arg, "tomllib.loads needs a TOML string literal, not a computed value")
        doc = arg.value
        if len(doc) > 65536 or len(doc.encode("utf-8", "surrogatepass")) > 65536:
            self.error(arg, "TOML string exceeds 65536 UTF-8 bytes")
        if any(0xd800 <= ord(c) <= 0xdfff for c in doc):
            self.error(arg, "TOML text must contain only Unicode scalars")

        # Validate the lexical subset and infer heterogeneous access types.
        # Nothing here evaluates the user's Python or converts valid TOML
        # values into Rust expressions; the generated binary parses the source.
        root: dict[str, Type] = {}
        nested: dict[str, dict[str, Type]] = {}
        current = root
        for line_no, line in enumerate(doc.replace("\r\n", "\n").split("\n"), 1):
            if _TOML_FORBIDDEN.search(line):
                self.error(arg, f"unsupported control character on TOML line {line_no}")
            if _TOML_BLANK.fullmatch(line):
                continue
            table = _TOML_TABLE.fullmatch(line)
            if table is not None:
                current = nested.setdefault(table[1], {})
                continue
            pair = _TOML_PAIR.fullmatch(line)
            if pair is None:
                self.error(arg, f"unsupported TOML line {line_no}; need bare keys, one-level tables and scalar values")
            if pair["flag"] is not None:
                field = Type.BOOL
            elif pair["num"] is not None:
                raw = pair["num"].replace("_", "")
                if len(raw) > 40 or not INT_MIN <= int(raw) <= INT_MAX:
                    self.error(arg, f"TOML integer on line {line_no} is outside signed i128 range")
                field = Type.INT
            else:
                token = pair["string"]
                if token.startswith('"'):
                    for escape in _TOML_ESCAPES.finditer(token):
                        if escape[0][1] in "uU":
                            cp = int(escape[0][2:], 16)
                            if cp > 0x10ffff or 0xd800 <= cp <= 0xdfff:
                                self.error(arg, f"invalid Unicode scalar escape on TOML line {line_no}")
                field = Type.STR
            # Keep the first known type, even in a document with duplicates.
            # The Rust parser, not the translator, diagnoses each conflict on
            # the executed path (and also reports its exact source coordinate).
            current.setdefault(pair["key"], field)
        fields: dict[str, Type | TomlTableType] = dict(root)
        for key, items in nested.items():
            fields.setdefault(key, TomlTableType(tuple(sorted(items.items()))))
        self.needs_toml = True
        return Value(TomlTableType(tuple(sorted(fields.items()))),
                     f"py_toml::loads({rust_string(doc)}, {self.location(node)})")

    def config_literal(self, node: ast.expr, *, document: bool) -> str:
        # Validate a deliberately small INI grammar; actual parsing, state and
        # duplicate/missing lookup diagnostics belong to the standalone binary.
        if not (isinstance(node, ast.Constant) and type(node.value) is str):
            self.error(node, "configparser requires a string literal, not a computed value")
        text = node.value
        name = r"[A-Za-z0-9_.-]+"
        if not document:
            if not re.fullmatch(name, text):
                self.error(node, "configparser names must match [A-Za-z0-9_.-]+")
            return rust_string(text)
        if len(text) > 65536 or len(text.encode("utf-8", "surrogatepass")) > 65536:
            self.error(node, "read_string literal exceeds 65536 UTF-8 bytes")
        section = False
        for line_num, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
            # Reject bare CR, surrogate code points, controls and exotic whitespace.
            # Otherwise Python/Rust whitespace classifications need not agree.
            if not all(c == "\t" or c.isprintable() for c in line):
                self.error(node, f"unsupported character on INI line {line_num}")
            clean = line.strip(" \t")
            if not clean or clean[0] in "#;":
                continue
            if line[0] not in " \t":
                if re.fullmatch(r"\[" + name + r"\]", clean):
                    section = True
                    continue
                if section and re.fullmatch(name + r"[ \t]*[=:].*", clean):
                    continue
            self.error(node, f"unsupported INI line {line_num}; use unindented sections and key=value options")
        return rust_string(text)

    def soupsieve_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("soupsieve", "select")

    def soupsieve_parse(self, node: ast.Call) -> tuple[str,int]:
        tags = {"div","span","section","article","main","p","b","i","em","strong",
                "ul","ol","li","h1","h2","h3","h4","h5","h6","a"}
        if len(node.args) != 2 or node.keywords or any(isinstance(v, ast.Starred) for v in node.args):
            self.error(node, "soupsieve.select requires two positional arguments: literal tag.class and inline soup")
        selector, soup = node.args
        if not isinstance(selector, ast.Constant) or type(selector.value) is not str:
            self.error(selector, "soupsieve selector must be literal tag.class")
        m = re.fullmatch(r"([a-z][a-z0-9]*)\.([A-Za-z_][A-Za-z0-9_-]{0,63})",selector.value)
        if not m or m[1] not in tags:
            self.error(selector, "soupsieve selector outside bounded tag.class grammar")
        want_tag,want_class = m.groups()
        if (not isinstance(soup, ast.Call) or self.module_member(soup.func) != ("bs4", "BeautifulSoup")
                or len(soup.args) != 2 or soup.keywords
                or not isinstance(soup.args[1], ast.Constant) or type(soup.args[1].value) is not str
                or soup.args[1].value != "html.parser"):
            self.error(soup, "soupsieve.select requires inline BeautifulSoup(literal HTML str, 'html.parser')")
        arg = soup.args[0]
        if (not isinstance(arg, ast.Constant) or type(arg.value) is not str
                or len(arg.value)>65536 or any(0xd800<=ord(c)<=0xdfff for c in arg.value)
                or len(arg.value.encode("utf-8"))>65536):
            self.error(arg, "soupsieve requires literal Unicode scalar HTML <=65536 UTF-8 bytes")
        source = arg.value
        if "&" in source or any((ord(c)<32 and c not in "\t\n\r\f") or c=="\x7f" for c in source):
            self.error(arg, "soupsieve HTML rejects references and disallowed scalar values")
        # No general parser or execution of the input: only a complete bounded
        # token grammar and a static count for the projected index type.
        stack = []
        at = nodes = count = 0
        name_re = re.compile(r"[a-z][a-z0-9_-]{0,63}")
        space_re = re.compile(r"[ \t\n\r\f]*")
        attr_re = re.compile(r"""([a-z][a-z0-9_-]{0,63})[ \t\n\r\f]*=[ \t\n\r\f]*(?:"([^"<]*)"|'([^'<]*)')""")
        while at<len(source):
            if source[at]!="<":
                end = source.find("<",at)
                at = len(source) if end<0 else end
                continue
            if source.startswith("</",at):
                name = name_re.match(source,at+2)
                if not name or not stack or name.group()!=stack[-1]:
                    self.error(arg,"soupsieve unbalanced or invalid HTML closing tag")
                at = space_re.match(source,name.end()).end()
                if not source.startswith(">",at):
                    self.error(arg,"soupsieve malformed HTML closing tag")
                stack.pop();at+=1
                continue
            name = name_re.match(source,at+1)
            if not name or name.group() not in tags:
                self.error(arg,"soupsieve only bounded lowercase paired HTML tags are supported")
            nodes+=1
            if nodes>4096 or len(stack)>=32:
                self.error(arg,"soupsieve HTML depth/tag count limit exceeded")
            at=name.end()
            attrs=set()
            class_hit=False
            while True:
                sep=space_re.match(source,at).end()
                if source.startswith(">",sep):
                    at=sep+1
                    break
                attr=attr_re.match(source,sep) if sep>at else None
                if not attr or attr[1]=="xmlns" or attr[1] in attrs or len(attrs)>=32:
                    self.error(arg,"soupsieve malformed, duplicate, namespace or excessive HTML attributes")
                attrs.add(attr[1])
                if attr[1]=="class":
                    value=attr[2] if attr[2] is not None else attr[3]
                    class_hit=want_class in value.split()
                at=attr.end()
            if name.group()==want_tag and class_hit:
                count+=1
            stack.append(name.group())
        if stack:
            self.error(arg,"soupsieve unclosed HTML elements")
        self.needs_soupsieve=True
        return f"py_soupsieve::select({rust_string(source)}, {rust_string(selector.value)}, {self.location(node)})", count

    def markdown_render(self, node: ast.Call) -> Value:
        if (len(node.args)!=1 or node.keywords or not isinstance(node.args[0],ast.Constant)
                or type(node.args[0].value) is not str):
            self.error(node,"markdown requires one positional literal str, no extensions or options")
        arg=node.args[0];source=arg.value
        if (len(source)>4096 or any(0xd800<=ord(c)<=0xdfff for c in source)
                or len(source.encode("utf-8"))>4096):
            self.error(arg,"markdown requires Unicode scalar str <=4096 UTF-8 bytes")
        if any((ord(c)<32 and c not in "\r\n") or ord(c)==127
                or (c.isspace() and c not in " \r\n") for c in source):
            self.error(arg,"markdown disallowed control or whitespace")
        lines=source.replace("\r\n","\n").replace("\r","\n").split("\n")
        if len(lines)>64:
            self.error(arg,"markdown exceeds 64 lines")
        def plain(text):
            if (not text or any(c in "#*_`[]\\~" for c in text)
                    or any(v in text.lower() for v in ("://","www.","mailto:","file:","http:","https:","ftp:"))):
                self.error(arg,"markdown unsupported inline markup, empty heading or URL-like text")
            for i,c in enumerate(text):
                nxt=text[i+1:i+2]
                if (c=="<" and nxt!=" ") or (c=="&" and nxt not in (" ","")):
                    self.error(arg,"markdown raw markup or entity-like text outside restricted grammar")
        for line in lines:
            if not line.strip(" "):
                if len(line)>3:
                    self.error(arg,"markdown blank line exceeds 3 spaces")
                continue
            if line.startswith("#"):
                n=len(line)-len(line.lstrip("#"))
                if not 1<=n<=6 or line[n:n+1]!=" ":
                    self.error(arg,"markdown ATX heading requires 1..6 hashes followed by ASCII space")
                body=line[n:].lstrip(" ")
                trailing=len(body)-len(body.rstrip("#"))
                if trailing:
                    if trailing>6 or trailing==len(body) or body[-trailing-1]!=" ":
                        self.error(arg,"markdown closing heading hashes require preceding space and line end")
                    body=body[:-trailing]
                plain(body.rstrip(" "))
            else:
                if (line.startswith((" ","-","+",">","="))
                        or line.endswith("  ") or re.match(r"[0-9]+\. ",line)):
                    self.error(arg,"markdown indentation, block markup or hard line break outside subset")
                plain(line)
        self.needs_markdown=True
        return Value(Type.STR,f"py_markdown::markdown({rust_string(source)}, {self.location(node)})")

    def defusedxml_parse(self, node: ast.Call) -> str:
        # Validate the entire grammar without invoking an XML backend on the input.
        # The emitted native parser independently enforces the same limits.
        if (len(node.args) != 1 or isinstance(node.args[0], ast.Starred)
                or (node.keywords and (len(node.keywords) != 1
                    or node.keywords[0].arg != "forbid_dtd"
                    or not isinstance(node.keywords[0].value, ast.Constant)
                    or node.keywords[0].value.value is not True))):
            self.error(node, "defusedxml requires one positional literal XML str, optional forbid_dtd=True")
        arg = node.args[0]
        if (not isinstance(arg, ast.Constant) or type(arg.value) is not str
                or len(arg.value) > 65536
                or any(0xd800 <= ord(c) <= 0xdfff for c in arg.value)
                or len(arg.value.encode("utf-8")) > 65536):
            self.error(arg, "defusedxml requires a Unicode scalar XML literal <=65536 UTF-8 bytes")
        source = arg.value
        st = source.replace("\r\n", "\n").replace("\r", "\n")
        if "&" in st or any(not (ord(c) in (9,10) or 32 <= ord(c) <= 0xd7ff
                       or 0xe000 <= ord(c) <= 0xfffd or 0x10000 <= ord(c) <= 0x10ffff) for c in st):
            self.error(arg, "defusedxml restricted XML forbids all references and disallowed XML scalars")
        stack = []
        root = False
        at = elements = 0
        # The accepted token grammar has no productions for declarations, entities,
        # namespaces, comment/CDATA/PI or any file/network input.
        name_re = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,127}")
        space_re = re.compile(r"[ \t\n]*")
        attr_re = re.compile(r"""([A-Za-z_][A-Za-z0-9_-]{0,127})[ \t\n]*=[ \t\n]*(?:"([^"<]*)"|'([^'<]*)')""")
        while at < len(st):
            if st[at] != "<":
                end = st.find("<", at)
                if end < 0:
                    end = len(st)
                segment = st[at:end]
                if (not stack and segment.strip(" \t\n")) or "]]>" in segment:
                    self.error(arg, "defusedxml unexpected XML text outside root or CDATA terminator")
                at = end
                continue
            if st.startswith("</", at):
                end_name = name_re.match(st, at + 2)
                if not end_name or not stack or stack[-1] != end_name.group():
                    self.error(arg, "defusedxml mismatched or invalid XML end tag")
                at = space_re.match(st, end_name.end()).end()
                if at >= len(st) or st[at] != ">":
                    self.error(arg, "defusedxml malformed XML end tag")
                stack.pop()
                at += 1
                continue
            if not stack and root:
                self.error(arg, "defusedxml exactly one XML root is required")
            start_name = name_re.match(st, at + 1)
            if not start_name:
                self.error(arg, "defusedxml expected plain XML start tag, no DTD or other markup")
            elements += 1
            if len(stack) >= 32 or elements > 4096:
                self.error(arg, "defusedxml XML depth or element count limit exceeded")
            root = True
            at = start_name.end()
            attrs = set()
            while True:
                sep = space_re.match(st, at).end()
                if st.startswith("/>", sep):
                    at = sep + 2
                    break
                if st.startswith(">", sep):
                    at = sep + 1
                    stack.append(start_name.group())
                    break
                attr = attr_re.match(st, sep) if sep > at else None
                if not attr or attr[1] == "xmlns" or attr[1] in attrs or len(attrs) == 32:
                    self.error(arg, "defusedxml malformed, duplicate, namespace or excessive XML attributes")
                attrs.add(attr[1])
                at = attr.end()
        if stack or not root:
            self.error(arg, "defusedxml incomplete or absent XML root")
        self.needs_defusedxml = True
        return f"py_defusedxml::fromstring({rust_string(source)}, {self.location(node)})"

    def tinycss2_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("tinycss2", "parse_declaration_list")

    def tinycss2_parse(self, node: ast.Call):
        if (len(node.args)!=1 or not isinstance(node.args[0],ast.Constant) or type(node.args[0].value) is not str
                or len(node.keywords)!=2 or {k.arg for k in node.keywords}!={"skip_whitespace","skip_comments"}
                or any(not isinstance(k.value,ast.Constant) or type(k.value.value) is not bool or not k.value.value for k in node.keywords)):
            self.error(node,"tinycss2 needs literal CSS str and both literal skip_whitespace=True, skip_comments=True")
        source=node.args[0].value
        if len(source)>4096 or any(not (c in "\t\n\r\f" or " "<=c<="~") for c in source):
            self.error(node,"tinycss2 CSS outside byte/character limits")
        # Validate a small ASCII grammar without importing the reference
        # tokenizer; the Rust program parses the original literal again.
        doc=source.replace("\r\n","\n").replace("\r","\n").replace("\f","\n")
        ident=r"(?:[A-Za-z_][A-Za-z0-9_-]*|-[A-Za-z_][A-Za-z0-9_-]*|--[A-Za-z0-9_-]*)"
        number=r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:%|"+ident+r")?"
        value=r"(?:"+ident+r"|"+number+r"|#(?:[A-Fa-f0-9]{3}|[A-Fa-f0-9]{4}|[A-Fa-f0-9]{6}|[A-Fa-f0-9]{8}))"
        count=0
        for segment in doc.split(";"):
            st=segment.strip(" \t\n")
            if not st:
                continue
            count+=1
            if count>64:
                self.error(node,"tinycss2 declaration limit exceeded")
            name,sep,body=st.partition(":")
            name=name.strip(" \t\n")
            if not sep or len(name)>128 or re.fullmatch(ident,name) is None:
                self.error(node,"tinycss2 invalid simple property name")
            token,bang,flag=body.partition("!")
            token=token.strip(" \t\n")
            if bang and flag.strip(" \t\n").lower()!="important":
                self.error(node,"tinycss2 invalid important flag")
            if len(token)>128 or re.fullmatch(value,token) is None:
                self.error(node,"tinycss2 value outside bounded single-token grammar")
        self.needs_tinycss2=True
        return f"py_tinycss2::parse({rust_string(source)}, {self.location(node)})",count

    def tinycss2_projection(self,node:ast.Attribute)->Value:
        field_types={"name":Type.STR,"lower_name":Type.STR,"important":Type.BOOL,"source_line":Type.INT,"source_column":Type.INT}
        if node.attr not in field_types:
            self.error(node,"tinycss2 supports only immediate declaration metadata fields")
        code,count=self.tinycss2_parse(node.value.value)
        key=node.value.slice
        sign=1
        if isinstance(key,ast.UnaryOp) and isinstance(key.op,(ast.UAdd,ast.USub)):
            sign=-1 if isinstance(key.op,ast.USub) else 1
            key=key.operand
        if not isinstance(key,ast.Constant) or type(key.value) is not int or not -count<=sign*key.value<count:
            self.error(node.value.slice,"tinycss2 requires an in-range literal signed declaration index")
        return Value(field_types[node.attr],f"{code}.{node.attr}({sign*key.value}_i128)")

    def mistune_render(self,node:ast.Call)->Value:
        factory=node.func
        if factory.args or factory.keywords or len(node.args)!=1 or node.keywords or not isinstance(node.args[0],ast.Constant) or type(node.args[0].value) is not str:
            self.error(node,"mistune requires immediate create_markdown()(one positional literal str), no factory options")
        arg=node.args[0]
        source=arg.value
        def visible(c):
            return ((0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff)
                    and not c.isspace())
        if len(source)>4096 or any(not (c in "\r\n" or " "<=c<="~" or visible(c)) for c in source) or len(source.encode("utf-8"))>4096:
            self.error(arg,"mistune literal exceeds Markdown byte/character limits")
        lines=source.replace("\r\n","\n").replace("\r","\n").split("\n")
        if len(lines)>64:
            self.error(arg,"mistune Markdown exceeds 64 lines")
        for line in lines:
            if not line.strip(" "):
                if len(line)>3:
                    self.error(arg,"mistune blank line exceeds 3 spaces")
                continue
            if not ((line[0].isascii() and line[0].isalnum()) or visible(line[0])) or line.endswith("  "):
                self.error(arg,"mistune indentation/block markup or hard break outside subset")
            if re.match(r"[0-9]+[.)](?: |$)",line):
                self.error(arg,"mistune ordered list marker outside paragraph subset")
            if any(c in "#*_\x60[]\\~ /@" and c!=" " for c in line):
                self.error(arg,"mistune inline markup or URL-like text outside paragraph subset")
            lower=line.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"))
            if any(v in lower for v in ("www.","mailto:","file:","http:","https:","ftp:")):
                self.error(arg,"mistune URL-like text outside paragraph subset")
            for i,c in enumerate(line):
                if c in "<&" and line[i+1:i+2] not in (" ",""):
                    self.error(arg,"mistune raw markup or entity-like text outside paragraph subset")
        self.needs_mistune=True
        return Value(Type.STR,f"py_mistune::markdown({rust_string(source)}, {self.location(node)})")

    def mako_render(self,node:ast.Call,scope:Scope)->Value:
        template=node.func.value
        if (node.func.attr!="render" or len(template.args)!=1 or template.keywords
                or not isinstance(template.args[0],ast.Constant) or type(template.args[0].value) is not str):
            self.error(node,"mako requires immediate Template(one positional literal str).render(name=str)")
        arg=template.args[0]
        source=arg.value
        if len(source)>65536 or any(0xd800<=ord(c)<=0xdfff for c in source) or len(source.encode("utf-8"))>65536:
            self.error(arg,"mako template exceeds 65536 UTF-8 bytes or contains a Unicode surrogate")
        # Only exact fixed substitution tokens and plain text are admitted.
        # Neither the reference package nor a general expression parser is
        # invoked on this source; native Rust validates the same grammar.
        parts=source.split("${name}")
        if len(parts)-1>256:
            self.error(arg,"mako template exceeds 256 placeholders")
        if any(c in "<>#%\\${}" or ((ord(c)<32 or 127<=ord(c)<=159) and c not in "\t\r\n")
               for part in parts for c in part):
            self.error(arg,"mako template outside literal substitution grammar")
        if node.args or len(node.keywords)!=1 or node.keywords[0].arg!="name":
            self.error(node,"mako render requires exactly one name keyword with ordinary str")
        name=self.require(self.expr(node.keywords[0].value,scope),Type.STR,node.keywords[0].value)
        self.needs_mako=True
        return Value(Type.STR,f"py_mako::render({rust_string(source)}, &({name}), {self.location(node)})")

    @staticmethod
    def pygments_builtin_names():
        return ('abs', 'aiter', 'all', 'and', 'any', 'as', 'assert', 'async', 'await', 'bin', 'bool', 'break', 'breakpoint', 'bytearray', 'bytes', 'callable', 'chr', 'class', 'classmethod', 'cls', 'compile', 'complex', 'continue', 'def', 'del', 'delattr', 'dict', 'dir', 'divmod', 'elif', 'else', 'enumerate', 'eval', 'except', 'filter', 'finally', 'float', 'for', 'format', 'from', 'frozendict', 'frozenset', 'getattr', 'global', 'globals', 'hasattr', 'hash', 'hex', 'id', 'if', 'import', 'in', 'input', 'int', 'is', 'isinstance', 'issubclass', 'iter', 'lambda', 'len', 'list', 'locals', 'map', 'max', 'memoryview', 'min', 'next', 'nonlocal', 'not', 'object', 'oct', 'open', 'or', 'ord', 'pass', 'pow', 'print', 'property', 'raise', 'range', 'repr', 'return', 'reversed', 'round', 'self', 'sentinel', 'set', 'setattr', 'slice', 'sorted', 'staticmethod', 'str', 'sum', 'super', 'try', 'tuple', 'type', 'vars', 'while', 'with', 'yield', 'zip')

    def pygments_builtin(self,node:ast.AST,scope:Scope,names:tuple[str,...])->None:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or any(self.shadowed_builtin(name,scope) or self.declared(name) for name in names)):
            self.error(node,"pygments immediate projections require unshadowed builtins list/len/str")

    def pygments_list(self,node:ast.AST)->bool:
        return (isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="list"
                and len(node.args)==1 and not node.keywords and isinstance(arg:=node.args[0],ast.Call)
                and self.module_member(arg.func)==("pygments","lex"))

    def pygments_source(self,node:ast.Call,scope:Scope)->tuple[str,int]:
        self.pygments_builtin(node,scope,("list",))
        call=node.args[0]
        if (len(call.args)!=2 or call.keywords or not isinstance(call.args[0],ast.Constant)
                or type(call.args[0].value) is not str):
            self.error(call,"pygments lex requires literal ASCII str and immediate PythonLexer() positional arguments")
        ctor=call.args[1]
        if (not isinstance(ctor,ast.Call) or not isinstance(ctor.func,ast.Name)
                or self.module_member(ctor.func)!=("pygments","<PythonLexer>") or ctor.args or ctor.keywords):
            self.error(ctor,"pygments requires immediate PythonLexer() imported from pygments.lexers with no options")
        arg=call.args[0];source=arg.value
        if not source.isascii() or not 1<=len(source)<=4096:
            self.error(arg,"pygments literal must be ASCII 1..4096 bytes")
        lines=source.replace("\r\n","\n").replace("\r","\n").removesuffix("\n").split("\n")
        if len(lines)>16:
            self.error(arg,"pygments literal exceeds 16 assignment lines")
        count=0
        for line in lines:
            m=re.fullmatch(r"([ \t]*)([a-z][a-z0-9_]{0,63})([ \t]*)=([ \t]*)([+-]?)(0|[1-9][0-9]{0,63})([ \t]*)",line)
            if not m or m[2] in self.pygments_builtin_names():
                self.error(arg,"pygments literal outside bounded assignment grammar")
            count+=4+sum(bool(m[i]) for i in (1,3,4,5,7))
        self.needs_pygments=True
        return rust_string(source),count

    def pygments_project(self,node:ast.Subscript,scope:Scope,method:str)->Value:
        source,count=self.pygments_source(node.value,scope)
        literal=node.slice;sign=1
        if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.USub,ast.UAdd)):
            sign=-1 if isinstance(literal.op,ast.USub) else 1
            literal=literal.operand
        if (not isinstance(literal,ast.Constant) or type(literal.value) is not int
                or not -count<=sign*literal.value<count):
            self.error(node.slice,"pygments requires known in-range signed integer literal index")
        index=sign*literal.value
        return Value(Type.STR,f"py_pygments::{method}({source}, {index}_i128, {self.location(node)})")

    def feedparser_call(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("feedparser","parse")

    def feedparser_entries(self,node:ast.AST)->bool:
        return isinstance(node,ast.Attribute) and node.attr=="entries" and self.feedparser_call(node.value)

    def feedparser_literal(self,node:ast.Call)->tuple[str,int]:
        if (len(node.args)!=1 or node.keywords or not isinstance(arg:=node.args[0],ast.Constant) or type(arg.value) is not bytes):
            self.error(node,"feedparser requires one positional literal UTF8 RSS bytes")
        invalid="feedparser outside bounded canonical RSS title grammar"
        if len(arg.value)>16384:self.error(arg,invalid)
        try:text=arg.value.decode("utf-8")
        except UnicodeError:self.error(arg,invalid)
        def take(rest,tag):
            if not rest.startswith(tag):self.error(arg,invalid)
            return rest[len(tag):]
        def title(rest):
            rest=take(rest,"<title>")
            raw,sep,rest=rest.partition("</title>")
            if not sep:self.error(arg,invalid)
            i=count=0
            while i<len(raw):
                c=raw[i];n=ord(c);count+=1
                if count>256 or not (c in "\t\n\r" or 32<=n<=126 or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff) or c in "<>":
                    self.error(arg,invalid)
                if c=="&":
                    entity=next((e for e in ("&amp;","&lt;","&gt;","&apos;","&quot;") if raw.startswith(e,i)),None)
                    if entity is None:self.error(arg,invalid)
                    i+=len(entity)
                else:i+=1
            return rest
        rest=title(take(text,'<rss version="2.0"><channel>'));count=0
        while rest.startswith("<item>"):
            if count==16:self.error(arg,invalid)
            rest=take(title(take(rest,"<item>")),"</item>");count+=1
        if rest!="</channel></rss>":self.error(arg,invalid)
        self.needs_feedparser=True
        wire='b"'+''.join(f"\\x{n:02x}" for n in arg.value)+'"'
        return wire,count

    def parsimonious_projection(self,node:ast.Attribute,parsed:ast.Call,construct:ast.Call)->Value:
        if node.attr not in ("text","start","end") or parsed.func.attr!="parse":
            self.error(node,"parsimonious requires immediate Grammar(...).parse(...).text/start/end")
        def value(call):
            if (len(call.args)!=1 or call.keywords or not isinstance(arg:=call.args[0],ast.Constant) or type(arg.value) is not str):
                self.error(call,"parsimonious requires one positional literal str without options")
            return arg
        grammar=value(construct);source=value(parsed);g=grammar.value;x=source.value
        invalid="parsimonious outside bounded literal ordered-choice grammar"
        def plain(c):
            n=ord(c)
            return c not in '"\\' and (32<=n<=126 or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff)
        if not g.startswith('start = "') or not g.endswith('"'):
            self.error(grammar,invalid)
        a,sep,b=g[9:-1].partition('" / "')
        if not sep or any(not 1<=len(s)<=64 or not all(plain(c) for c in s) for s in (a,b)):
            self.error(grammar,invalid)
        if not 1<=len(x)<=256 or not all(plain(c) for c in x):self.error(source,invalid)
        # Ordered prefix choice, no retry when the first success consumes
        # only a prefix and the complete parse later rejects the suffix.
        chosen=a if x.startswith(a) else b if x.startswith(b) else None
        if chosen!=x:self.error(source,"parsimonious no complete ordered-choice match")
        self.needs_parsimonious=True
        ty=Type.STR if node.attr=="text" else Type.INT
        return Value(ty,f"py_parsimonious::{node.attr}({rust_string(g)}, {rust_string(x)}, {self.location(node)})")

    def pyparsing_result(self,node:ast.AST)->bool:
        return (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="parse_string"
                and isinstance(construct:=node.func.value,ast.Call) and self.module_member(construct.func)==("pyparsing","Word"))

    def pyparsing_literal(self,node:ast.Call)->tuple[str,bool]:
        construct=node.func.value
        if len(construct.args)!=1 or construct.keywords or self.module_member(construct.args[0])!=("pyparsing","nums"):
            self.error(construct,"pyparsing requires exact Word(direct imported nums) without options")
        if len(node.args)!=1 or not isinstance(arg:=node.args[0],ast.Constant) or type(arg.value) is not str:
            self.error(node,"pyparsing requires one positional literal ASCII str")
        all_=False
        if node.keywords:
            if (len(node.keywords)!=1 or node.keywords[0].arg!="parse_all" or not isinstance(option:=node.keywords[0].value,ast.Constant)
                    or type(option.value) is not bool):self.error(node,"pyparsing supports only exact keyword parse_all=True/False")
            all_=option.value
        source=arg.value
        invalid="pyparsing outside bounded Word(nums) grammar"
        if not source.isascii() or not 1<=len(source)<=1024 or any(not 32<=ord(c)<=126 and c not in '\t\n\r' for c in source):
            self.error(arg,invalid)
        rest=source.lstrip(' \t\n\r');m=re.match(r"[0-9]+",rest)
        if m is None or len(m.group())>64 or (all_ and rest[m.end():].strip(' \t\n\r')):
            self.error(arg,invalid)
        self.needs_pyparsing=True
        return rust_string(source),all_

    def pyparsing_token(self,node:ast.Call,key:ast.AST)->Value:
        source,all_=self.pyparsing_literal(node)
        literal=key;sign=1
        if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.UAdd,ast.USub)):
            sign=-1 if isinstance(literal.op,ast.USub) else 1;literal=literal.operand
        if not (isinstance(literal,ast.Constant) and type(literal.value) is int and sign*literal.value in (0,-1)):
            self.error(key,"pyparsing result index requires known signed integer literal 0 or -1")
        return Value(Type.STR,f"py_pyparsing::token({source}, {str(all_).lower()}, {self.location(node)})")

    def frontmatter_call(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("frontmatter","loads")

    def frontmatter_metadata(self,node:ast.AST)->bool:
        return isinstance(node,ast.Attribute) and node.attr=="metadata" and self.frontmatter_call(node.value)

    def frontmatter_literal(self,node:ast.Call)->tuple[str,dict]:
        if (len(node.args)!=1 or node.keywords or not isinstance(arg:=node.args[0],ast.Constant) or type(arg.value) is not str):
            self.error(node,"frontmatter requires one positional literal str without options")
        text=arg.value
        def ordinary(c):
            n=ord(c);return 0x20<=n<=0x7e or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff
        def size(value):
            try:return len(value.encode('utf-8'))
            except UnicodeEncodeError:self.error(arg,"frontmatter invalid Unicode scalar")
        invalid="frontmatter outside bounded canonical grammar"
        if size(text)>8192 or not text.startswith("---\n"):
            self.error(arg,invalid)
        rest=text[4:];fields={}
        while True:
            line,sep,rest=rest.partition('\n')
            if not sep:self.error(arg,invalid)
            if line=="---":break
            key,sep,value=line.partition(': ')
            if (not sep or len(fields)==32 or not re.fullmatch(r"[a-z][a-z0-9_]{0,31}",key)
                    or key in ("true","false","null","yes","no","on","off") or key in fields):
                self.error(arg,invalid)
            if value in ('true','false','null'):
                fields[key]={'true':True,'false':False,'null':None}[value]
            elif len(value)>=2 and value[0]==value[-1]=='"':
                inner=value[1:-1]
                if len(inner)>256 or any(not ordinary(c) or c in '"\\\u2028\u2029' for c in inner):self.error(arg,invalid)
                fields[key]=inner
            elif re.fullmatch(r"0|-?[1-9][0-9]{0,17}",value):
                fields[key]=int(value)
            else:self.error(arg,invalid)
        if size(rest)>4096 or any(not ordinary(c) and c not in '\n\t' for c in rest):self.error(arg,invalid)
        self.needs_frontmatter=True
        return rust_string(text),fields

    def frontmatter_project(self,node:ast.Call,key:ast.AST)->Value:
        wire,fields=self.frontmatter_literal(node)
        if not (isinstance(key,ast.Constant) and type(key.value) is str and key.value in fields):
            self.error(key,"frontmatter requires known literal metadata key")
        kind,method={str:(Type.STR,"str_at"),int:(Type.INT,"int_at"),bool:(Type.BOOL,"bool_at"),type(None):(Type.NONE,"null_at")}[type(fields[key.value])]
        return Value(kind,f"py_frontmatter::{method}({wire}, {rust_string(key.value)}, {self.location(node)})")

    def pdfplumber_chars(self,node:ast.AST)->bool:
        return (isinstance(node,ast.Attribute) and node.attr=="chars" and isinstance(page:=node.value,ast.Subscript)
                and isinstance(pages:=page.value,ast.Attribute) and pages.attr=="pages"
                and isinstance(opened:=pages.value,ast.Call) and self.module_member(opened.func)==("pdfplumber","open"))

    def pdfplumber_wire(self,node:ast.Attribute)->str:
        page=node.value
        self.pypdf_index(page.slice)
        wire=self.pypdf_literal(page.value.value)
        self.needs_pdfplumber=True
        return wire

    def pdfplumber_glyph(self,node:ast.Subscript,key:ast.AST)->Value:
        if not (isinstance(key,ast.Constant) and type(key.value) is str and key.value in ("text","y0","y1","top","bottom","doctop","height","size")):
            self.error(key,"pdfplumber requires literal text or supported vertical glyph field")
        wire=self.pdfplumber_wire(node.value)
        data=node.value.value.value.value.args[0].args[0].value
        start=b"BT\n/F1 12 Tf\n72 720 Td\n("
        begin=data.index(start)+len(start)
        n=data.index(b")",begin)-begin
        index=self.tifffile_index(node.slice,n)
        if key.value=="text":
            return Value(Type.STR,f"py_pdfplumber::glyph({wire}, {index}_i128, {self.location(node)})")
        return Value(Type.FLOAT,f'py_pdfplumber::coord({wire}, {index}_i128, "{key.value}", {self.location(node)})')

    def pypdf_reader(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("pypdf","PdfReader")

    def pypdf_pages(self,node:ast.AST)->bool:
        return isinstance(node,ast.Attribute) and node.attr=="pages" and self.pypdf_reader(node.value)

    def pypdf_literal(self,node:ast.Call)->str:
        if (len(node.args)!=1 or node.keywords or not isinstance(source:=node.args[0],ast.Call)
                or self.module_member(source.func)!=("io","BytesIO") or len(source.args)!=1 or source.keywords
                or not isinstance(arg:=source.args[0],ast.Constant) or type(arg.value) is not bytes):
            self.error(node,"pypdf requires immediate PdfReader(inline io.BytesIO(one literal bytes))")
        wire=arg.value
        invalid="pypdf wire outside canonical one-page PDF grammar"
        if not 603<=len(wire)<=1024:
            self.error(arg,invalid)
        # Reconstruct the one admitted wire grammar for exact comparison,
        # not a general PDF parse, and do not call the reference package.
        objects=(
            b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
            b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
        )
        expected=bytearray(b"%PDF-1.4\n");offsets=[]
        for obj in objects:
            offsets.append(len(expected));expected+=obj
        if not wire.startswith(expected):
            self.error(arg,invalid)
        start=b"BT\n/F1 12 Tf\n72 720 Td\n("
        end=b") Tj\nET\n"
        marker=wire.find(start,len(expected))
        if marker<0:
            self.error(arg,invalid)
        begin=marker+len(start);stop=wire.find(b")",begin)
        if stop<0:
            self.error(arg,invalid)
        text=wire[begin:stop]
        if not 1<=len(text)<=256 or any(n<32 or n>126 or n in b"()\\" for n in text):
            self.error(arg,invalid)
        stream=start+text+end
        offsets.append(len(expected))
        expected+=b"5 0 obj\n<< /Length "+str(len(stream)).encode("ascii")+b" >>\nstream\n"+stream+b"endstream\nendobj\n"
        xref=len(expected)
        expected+=b"xref\n0 6\n0000000000 65535 f \n"
        for off in offsets:expected+=f"{off:010d} 00000 n \n".encode("ascii")
        expected+=b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(xref).encode("ascii")+b"\n%%EOF\n"
        if expected!=wire:
            self.error(arg,invalid)
        self.needs_pypdf=True
        return 'b"'+''.join(f"\\x{n:02x}" for n in wire)+'"'

    def pypdf_index(self,node:ast.AST)->None:
        literal=node;sign=1
        if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.USub,ast.UAdd)):
            sign=-1 if isinstance(literal.op,ast.USub) else 1
            literal=literal.operand
        if not (isinstance(literal,ast.Constant) and type(literal.value) is int and sign*literal.value in (0,-1)):
            self.error(node,"pypdf page index requires signed literal 0 or -1")

    def tifffile_call(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("tifffile","imread")

    def tifffile_builtin(self,node:ast.AST,scope:Scope,name:str)->None:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin(name,scope) or self.declared(name)):
            self.error(node,"tifffile projections require unshadowed builtin int/str")

    def tifffile_index(self,node:ast.AST,n:int)->int:
        literal=node;sign=1
        if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.USub,ast.UAdd)):
            sign=-1 if isinstance(literal.op,ast.USub) else 1
            literal=literal.operand
        if not (isinstance(literal,ast.Constant) and type(literal.value) is int
                and -n<=sign*literal.value<n):
            self.error(node,"tifffile index must be known in-range nonbool integer literal")
        return sign*literal.value

    def tifffile_literal(self,node:ast.Call)->tuple[str,int,int]:
        if (len(node.args)!=1 or node.keywords or not isinstance(source:=node.args[0],ast.Call)
                or self.module_member(source.func)!=("io","BytesIO") or len(source.args)!=1 or source.keywords
                or not isinstance(arg:=source.args[0],ast.Constant) or type(arg.value) is not bytes):
            self.error(node,"tifffile requires immediate imread(inline io.BytesIO(one literal bytes))")
        # No Python TIFF parser, codecs, files, or general IFD walking.
        # Validate canonical layout statically; Rust revalidates every call.
        wire=arg.value
        invalid="tifffile wire outside restricted canonical grayscale TIFF grammar"
        if not 135<=len(wire)<=65670 or wire[:2] not in (b"II",b"MM"):
            self.error(arg,invalid)
        endian="little" if wire[:2]==b"II" else "big"
        def number(n,k):return int.from_bytes(wire[n:n+k],endian)
        if number(2,2)!=42 or number(4,4)!=8 or number(8,2)!=10 or number(130,4)!=0:
            self.error(arg,invalid)
        values=[]
        for i,(tag,kind) in enumerate(((256,4),(257,4),(258,3),(259,3),(262,3),(273,4),(277,3),(278,4),(279,4),(284,3))):
            off=10+12*i
            if (number(off,2)!=tag or number(off+2,2)!=kind or number(off+4,4)!=1
                    or (kind==3 and number(off+10,2)!=0)):
                self.error(arg,invalid)
            values.append(number(off+8,2 if kind==3 else 4))
        w,h,bits,compression,photo,strip,samples,rows,count,planar=values
        if (not 1<=w<=256 or not 1<=h<=256 or (bits,compression,photo,strip,samples,rows,count,planar)!=(8,1,1,134,1,h,w*h,1)
                or len(wire)!=134+w*h):
            self.error(arg,invalid)
        self.needs_tifffile=True
        return 'b"'+''.join(f"\\x{n:02x}" for n in wire)+'"',h,w

    def barcode_fullcode(self,node:ast.Call,construct:ast.Call,factory:ast.Call)->Value:
        if (node.func.attr!="get_fullcode" or node.args or node.keywords
                or len(factory.args)!=1 or factory.keywords
                or not isinstance(factory.args[0],ast.Constant) or type(factory.args[0].value) is not str
                or factory.args[0].value!="ean13" or len(construct.args)!=1 or construct.keywords):
            self.error(node,"barcode requires immediate get_barcode_class('ean13')(one literal digits).get_fullcode()")
        arg=construct.args[0]
        if not (isinstance(arg,ast.Constant) and type(arg.value) is str
                and re.fullmatch(r"[0-9]{12,13}",arg.value)):
            self.error(arg,"barcode ean13 requires literal exactly 12 or 13 ASCII digits")
        self.needs_barcode=True
        return Value(Type.STR,f"py_barcode::ean13({rust_string(arg.value)}, {self.location(node)})")

    def qrcode_constructor(self,node:ast.Call)->Value:
        settings={"version":1,"box_size":1,"border":0,"mask_pattern":0}
        if (node.args or len(node.keywords)!=5 or {k.arg for k in node.keywords}!=set(settings)|{"error_correction"}):
            self.error(node,"qrcode requires explicit version=1,error_correction=ERROR_CORRECT_L,box_size=1,border=0,mask_pattern=0")
        opts={k.arg:k.value for k in node.keywords}
        if (any(not isinstance(opts[k],ast.Constant) or type(opts[k].value) is not int or opts[k].value!=v
                for k,v in settings.items()) or self.module_member(opts["error_correction"])!=("qrcode","ERROR_CORRECT_L")):
            self.error(node,"qrcode requires literal fixed version1-L mask0 box1 border0")
        self.needs_qrcode=True
        return Value(Type.QRCODE,"py_qrcode::Code::new()")

    def qrcode_method(self,node:ast.Call,scope:Scope,receiver:ast.Name)->Value:
        code=self.require(self.expr(receiver,scope),Type.QRCODE,receiver)
        method=node.func.attr
        if method=="add_data":
            if (len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="optimize"
                    or not isinstance(node.keywords[0].value,ast.Constant)
                    or type(node.keywords[0].value.value) is not int or node.keywords[0].value.value!=0):
                self.error(node,"qrcode add_data requires one inline forced QRData and optimize=0")
            data=node.args[0]
            if (not isinstance(data,ast.Call) or self.module_member(data.func)!=("qrcode","<QRData>")
                    or len(data.args)!=1 or len(data.keywords)!=1 or data.keywords[0].arg!="mode"
                    or self.module_member(data.keywords[0].value)!=("qrcode","<MODE_8BIT_BYTE>")):
                self.error(data,"qrcode requires inline QRData(literal bytes,mode=MODE_8BIT_BYTE)")
            arg=data.args[0]
            if not (isinstance(arg,ast.Constant) and type(arg.value) is bytes and 1<=len(arg.value)<=17 and arg.value.isascii()):
                self.error(arg,"qrcode requires literal 1..17 ASCII bytes")
            escaped="".join(f"\\x{n:02x}" for n in arg.value)
            return Value(Type.NONE,f'({code}).add_data(b"{escaped}", {self.location(node)})')
        if method=="make":
            if (node.args or len(node.keywords)!=1 or node.keywords[0].arg!="fit"
                    or not isinstance(node.keywords[0].value,ast.Constant) or node.keywords[0].value.value is not False):
                self.error(node,"qrcode make requires fit=False literal")
            return Value(Type.NONE,f"({code}).make({self.location(node)})")
        if method=="get_matrix" and not node.args and not node.keywords:
            return Value(Type.QRMATRIX,f"({code}).matrix({self.location(node)})")
        self.error(node,"qrcode supports only add_data, make, get_matrix in the bounded subset")

    def svgwrite_rect(self,node:ast.Call,rect:ast.Call,ctor:ast.Call)->Value:
        if (ctor.args or ctor.keywords or rect.func.attr!="rect" or node.func.attr!="tostring"
                or node.args or node.keywords):
            self.error(node,"svgwrite requires immediate Drawing().rect(...).tostring() without constructor or tostring options")
        keywords={k.arg:k.value for k in rect.keywords}
        if len(rect.args)==0 and len(rect.keywords)==3 and set(keywords)=={"insert","size","fill"}:
            insert,size,fill=(keywords[k] for k in ("insert","size","fill"))
        elif len(rect.args)==2 and len(rect.keywords)==1 and set(keywords)=={"fill"}:
            insert,size=rect.args;fill=keywords["fill"]
        else:
            self.error(rect,"svgwrite rect requires exactly insert/size/fill or two positional tuples plus fill")
        def pair(arg,lo,hi):
            if not isinstance(arg,ast.Tuple) or len(arg.elts)!=2:
                self.error(arg,"svgwrite geometry requires literal two-int tuples")
            vals=[]
            for item in arg.elts:
                literal=item;sign=1
                if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.USub,ast.UAdd)):
                    sign=-1 if isinstance(literal.op,ast.USub) else 1
                    literal=literal.operand
                if not (isinstance(literal,ast.Constant) and type(literal.value) is int
                        and lo<=sign*literal.value<=hi):
                    self.error(item,"svgwrite geometry requires bounded signed nonbool integer literals")
                vals.append(sign*literal.value)
            return vals
        x,y=pair(insert,-1000000,1000000)
        w,h=pair(size,0,1000000)
        if not (isinstance(fill,ast.Constant) and type(fill.value) is str
                and re.fullmatch(r"#[0-9A-Fa-f]{6}",fill.value)):
            self.error(fill,"svgwrite fill requires exact ASCII #RRGGBB literal")
        self.needs_svgwrite=True
        return Value(Type.STR,f"py_svgwrite::rect({x}_i128, {y}_i128, {w}_i128, {h}_i128, {rust_string(fill.value)}, {self.location(node)})")

    def imageio_ffmpeg_projection(self,node:ast.Call,key:ast.AST)->Value:
        if (len(node.args)!=1 or node.keywords or not isinstance(node.args[0],ast.Constant)
                or type(node.args[0].value) is not str or node.args[0].value!="clip.avi"):
            self.error(node,"imageio_ffmpeg requires one positional literal 'clip.avi'")
        literal=key;sign=1
        if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.USub,ast.UAdd)):
            sign=-1 if isinstance(literal.op,ast.USub) else 1
            literal=literal.operand
        if not (isinstance(literal,ast.Constant) and type(literal.value) is int
                and -2<=sign*literal.value<=1):
            self.error(key,"imageio_ffmpeg requires known signed tuple index 0/-2 or 1/-1")
        self.needs_imageio_ffmpeg=True
        if sign*literal.value in (0,-2):
            return Value(Type.INT,f"py_imageio_ffmpeg::frames({self.location(node)})")
        return Value(Type.FLOAT,f"py_imageio_ffmpeg::seconds({self.location(node)})")

    def imageio_call(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("imageio","imread")

    def imageio_builtin(self,node:ast.AST,scope:Scope,name:str)->None:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin(name,scope) or self.declared(name)):
            self.error(node,"imageio projections require unshadowed builtin int/str")

    def imageio_index(self,node:ast.AST,n:int)->int:
        literal=node;sign=1
        if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,(ast.USub,ast.UAdd)):
            sign=-1 if isinstance(literal.op,ast.USub) else 1
            literal=literal.operand
        if not (isinstance(literal,ast.Constant) and type(literal.value) is int
                and -n<=sign*literal.value<n):
            self.error(node,"imageio index must be known in-range nonbool integer literal")
        return sign*literal.value

    def imageio_literal(self,node:ast.Call)->tuple[str,int,int]:
        if (len(node.args)!=1 or not isinstance(node.args[0],ast.Constant) or type(node.args[0].value) is not bytes
                or len(node.keywords)!=2 or {k.arg for k in node.keywords}!={"extension","plugin"}):
            self.error(node,"imageio.v3.imread needs one literal PNG bytes argument, extension='.png', plugin='pillow'")
        opts={k.arg:k.value for k in node.keywords}
        if any(not isinstance(opts[k],ast.Constant) or type(opts[k].value) is not str or opts[k].value!=v
                for k,v in (("extension",".png"),("plugin","pillow"))):
            self.error(node,"imageio requires literal extension='.png', plugin='pillow'")
        # Structural validation only; bounded native Rust validates zlib/filter
        # and allocates/decodes pixels. Never execute or open the input in Python.
        import binascii
        arg=node.args[0];wire=arg.value
        if len(wire)>1048576 or wire[:8]!=b"\x89PNG\r\n\x1a\n":
            self.error(arg,"imageio invalid PNG signature or wire size")
        at=8;chunks=0;idats=0;size=0;h=w=0;ended=False
        while at<len(wire):
            chunks+=1
            if chunks>1024 or len(wire)-at<12:
                self.error(arg,"imageio truncated PNG chunk or chunk cap")
            n=int.from_bytes(wire[at:at+4],"big")
            if n>len(wire)-at-12:
                self.error(arg,"imageio truncated PNG chunk data")
            kind=wire[at+4:at+8];body=wire[at+8:at+8+n]
            if (binascii.crc32(wire[at+4:at+8+n])&0xffffffff)!=int.from_bytes(wire[at+8+n:at+12+n],"big"):
                self.error(arg,"imageio PNG chunk CRC mismatch")
            at+=12+n
            if kind==b"IHDR" and chunks==1 and n==13:
                w=int.from_bytes(body[:4],"big");h=int.from_bytes(body[4:8],"big")
                if not (1<=w<=256 and 1<=h<=256 and body[8:]==bytes([8,2,0,0,0])):
                    self.error(arg,"imageio PNG dimensions or format outside bounded RGB8 subset")
            elif kind==b"IDAT" and chunks>1 and w:
                idats+=1;size+=n
            elif kind==b"IEND" and idats>0 and n==0 and at==len(wire):
                ended=True;break
            else:
                self.error(arg,"imageio PNG requires exactly IHDR, consecutive IDAT, final empty IEND")
        if not ended or not size:
            self.error(arg,"imageio PNG requires nonempty IDAT stream and final IEND")
        self.needs_imageio=self.needs_bytes=True
        self.used_byte_codecs.add("zlib")
        escaped="".join(f"\\x{n:02x}" for n in wire)
        return 'b"'+escaped+'"',h,w

    def segno_matrix(self, node: ast.AST) -> bool:
        return (isinstance(node, ast.Attribute) and node.attr == "matrix" and isinstance(node.value, ast.Call)
                and self.module_member(node.value.func) == ("segno", "make_qr"))

    def segno_source(self, matrix: ast.Attribute) -> str:
        ctor = matrix.value
        if len(ctor.args) != 1 or len(ctor.keywords) != 6:
            self.error(ctor, "Segno requires one literal payload and six exact version1-L byte mask0 keywords")
        expected = {"version":1,"error":"L","mode":"byte","mask":0,"boost_error":False,"encoding":"iso-8859-1"}
        seen = set()
        for kw in ctor.keywords:
            if (kw.arg not in expected or kw.arg in seen or not isinstance(kw.value, ast.Constant)
                    or type(kw.value.value) is not type(expected[kw.arg]) or kw.value.value != expected[kw.arg]):
                self.error(kw, "Segno requires exact version=1,error='L',mode='byte',mask=0,boost_error=False,encoding='iso-8859-1'")
            seen.add(kw.arg)
        arg = ctor.args[0]
        if not isinstance(arg, ast.Constant) or type(arg.value) not in (str, bytes):
            self.error(arg, "Segno requires one literal ASCII str or bytes payload")
        data = arg.value
        if not 1 <= len(data) <= 17 or not data.isascii():
            self.error(arg, "Segno byte payload requires 1..17 ASCII octets")
        if type(data) is str:
            data = data.encode("ascii")
        escaped = "".join(f"\\x{n:02x}" for n in data)
        self.needs_segno = True
        return f'b"{escaped}"'

    def segno_index(self, key: ast.expr) -> int:
        factor = 1
        literal = key
        if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
            factor = -1 if isinstance(literal.op, ast.USub) else 1
            literal = literal.operand
        if (not isinstance(literal, ast.Constant) or type(literal.value) is not int
                or not -21 <= factor * literal.value <= 20):
            self.error(key, "Segno matrix requires signed literal index -21..20")
        return factor * literal.value % 21

    def segno_cell(self, row: ast.Subscript, col: ast.expr) -> Value:
        y = self.segno_index(row.slice)
        x = self.segno_index(col)
        source = self.segno_source(row.value)
        return Value(Type.INT, f"py_segno::cell({source}, {y}usize, {x}usize, {self.location(row)})")

    def segno_builtin(self, node: ast.Call, scope: Scope, name: str) -> Value:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin(name, scope) or self.declared(name)
                or name in self.main_builtin_stores):
            self.error(node, "Segno matrix requires unshadowed list or len")
        arg = node.args[0]
        if isinstance(arg, ast.Subscript):
            y = self.segno_index(arg.slice)
            source = self.segno_source(arg.value)
            if name == "list":
                return Value(Type.INT_LIST, f"py_segno::row({source}, {y}usize, {self.location(node)})")
        else:
            source = self.segno_source(arg)
        return Value(Type.INT, f"py_segno::len({source}, {self.location(node)})")

    def svgpathtools_length(self, node: ast.Call) -> Value:
        source_call = node.func.value
        if (node.func.attr != "length" or node.args or node.keywords
                or len(source_call.args) != 1 or source_call.keywords
                or not isinstance(source_call.args[0], ast.Constant)
                or type(source_call.args[0].value) is not str):
            self.error(node, "svgpathtools requires immediate parse_path(one literal ASCII str).length() with no options")
        arg = source_call.args[0]
        source = arg.value
        if len(source) > 128 or not source.isascii():
            self.error(arg, "svgpathtools source requires at most 128 ASCII bytes")
        self.needs_svgpathtools = True
        return Value(Type.FLOAT, f"py_svgpathtools::length({rust_string(source)}, {self.location(node)})")

    def fonttools_cmap(self, node: ast.AST) -> bool:
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("fontTools", "TTFont"))

    def fonttools_source(self, cmap: ast.Call) -> str:
        ctor = cmap.func.value
        if (cmap.func.attr != "getBestCmap" or cmap.args or cmap.keywords
                or len(ctor.args) != 1 or len(ctor.keywords) != 1
                or ctor.keywords[0].arg != "checkChecksums"):
            self.error(cmap, "fontTools requires immediate TTFont(io.BytesIO(literal bytes),checkChecksums=2).getBestCmap()")
        check = ctor.keywords[0].value
        if not (isinstance(check, ast.Constant) and type(check.value) is int and check.value == 2):
            self.error(check, "fontTools requires literal checkChecksums=2")
        stream = ctor.args[0]
        if (not isinstance(stream, ast.Call) or self.module_member(stream.func) != ("io", "BytesIO")
                or len(stream.args) != 1 or stream.keywords):
            self.error(stream, "fontTools requires inline io.BytesIO(one literal bytes)")
        arg = stream.args[0]
        if not isinstance(arg, ast.Constant) or type(arg.value) is not bytes:
            self.error(arg, "fontTools requires literal synthetic SFNT bytes")
        if len(arg.value) > 16384:
            self.error(arg, "fontTools literal exceeds 16384 bytes")
        self.needs_fonttools = True
        self.needs_bytes = True
        return self.constant(arg).text

    def fonttools_lookup(self, cmap: ast.Call, key: ast.expr) -> Value:
        factor = 1
        literal = key
        if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
            factor = -1 if isinstance(literal.op, ast.USub) else 1
            literal = literal.operand
        if (not isinstance(literal, ast.Constant) or type(literal.value) is not int
                or not 0 <= factor * literal.value <= 0x10ffff
                or 0xd800 <= factor * literal.value <= 0xdfff):
            self.error(key, "fontTools cmap requires literal Unicode scalar codepoint integer")
        wire = self.fonttools_source(cmap)
        return Value(Type.STR, f"py_fonttools::lookup({wire}, {factor * literal.value}u32, {self.location(cmap)})")

    def pypng_read(self, node: ast.AST) -> bool:
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("png", "Reader"))

    def pypng_index(self, key: ast.expr, lower: int, upper: int) -> int:
        factor = 1
        literal = key
        if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
            factor = -1 if isinstance(literal.op, ast.USub) else 1
            literal = literal.operand
        if (not isinstance(literal, ast.Constant) or type(literal.value) is not int
                or not lower <= factor * literal.value <= upper):
            self.error(key, f"PyPNG requires signed literal integer index {lower}..{upper}")
        return factor * literal.value

    def pypng_source(self, read: ast.Call) -> str:
        ctor = read.func.value
        if (read.func.attr != "read" or read.args or read.keywords or ctor.args
                or len(ctor.keywords) != 1 or ctor.keywords[0].arg != "bytes"):
            self.error(read, "PyPNG requires immediate Reader(bytes=literal bytes).read() without other options")
        arg = ctor.keywords[0].value
        if not isinstance(arg, ast.Constant) or type(arg.value) is not bytes:
            self.error(arg, "PyPNG requires literal bytes PNG input")
        if len(arg.value) > 1048576:
            self.error(arg, "PyPNG literal exceeds 1048576 bytes")
        self.needs_pypng = True
        self.needs_bytes = True
        self.used_byte_codecs.add("zlib")
        return self.constant(arg).text

    def pypng_dimension(self, read: ast.Call, key: ast.expr) -> Value:
        axis = self.pypng_index(key, -4, 3) % 4
        if axis not in (0, 1):
            self.error(key, "PyPNG dimensions require width/height index; row and metadata need immediate projections")
        wire = self.pypng_source(read)
        return Value(Type.INT, f"py_pypng::dimension({wire}, {axis}usize, {self.location(read)})")

    def pypng_metadata(self, indexed: ast.Subscript, key: ast.expr) -> Value:
        if self.pypng_index(indexed.slice, -4, 3) % 4 != 3:
            self.error(indexed, "PyPNG metadata requires read()[3/-1]")
        if not isinstance(key, ast.Constant) or type(key.value) is not str:
            self.error(key, "PyPNG requires literal metadata key")
        field = key.value
        wire = self.pypng_source(indexed.value)
        if field in ("greyscale", "alpha"):
            alpha = "true" if field == "alpha" else "false"
            return Value(Type.BOOL, f"py_pypng::flag({wire}, {alpha}, {self.location(indexed)})")
        fields = {"planes": 0, "bitdepth": 1, "interlace": 2}
        if field not in fields:
            self.error(key, "unsupported PyPNG metadata key or stored size tuple")
        return Value(Type.INT, f"py_pypng::metadata({wire}, {fields[field]}usize, {self.location(indexed)})")

    def pypng_size(self, indexed: ast.Subscript, field: ast.expr, key: ast.expr) -> Value:
        if (self.pypng_index(indexed.slice, -4, 3) % 4 != 3
                or not isinstance(field, ast.Constant) or type(field.value) is not str or field.value != "size"):
            self.error(field, "PyPNG nested projection requires read()[3/-1]['size']")
        axis = self.pypng_index(key, -2, 1) % 2
        wire = self.pypng_source(indexed.value)
        return Value(Type.INT, f"py_pypng::dimension({wire}, {axis}usize, {self.location(indexed)})")

    def pypng_row_shape(self, node: ast.Call) -> bool:
        return (isinstance(node.func, ast.Name) and node.func.id == "list"
                and len(node.args) == 1 and not node.keywords
                and isinstance(indexed := node.args[0], ast.Subscript)
                and isinstance(inner := indexed.value, ast.Call)
                and isinstance(inner.func, ast.Name) and inner.func.id == "list"
                and len(inner.args) == 1 and not inner.keywords
                and isinstance(rows := inner.args[0], ast.Subscript) and self.pypng_read(rows.value))

    def pypng_row(self, node: ast.Call, scope: Scope) -> Value:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin("list", scope) or self.declared("list")
                or "list" in self.main_builtin_stores):
            self.error(node, "PyPNG row projection requires unshadowed list")
        indexed = node.args[0]
        rows = indexed.value.args[0]
        if self.pypng_index(rows.slice, -4, 3) % 4 != 2:
            self.error(rows, "PyPNG rows require read()[2/-2]")
        index = self.pypng_index(indexed.slice, -256, 255)
        wire = self.pypng_source(rows.value)
        return Value(Type.INT_LIST, f"py_pypng::row({wire}, {index}_i128, {self.location(node)})")

    def docutils_projection(self, node: ast.Call, key: ast.expr) -> Value:
        if not (isinstance(key, ast.Constant) and type(key.value) is str
                and key.value in ("title", "html_title")):
            self.error(key, "docutils.publish_parts requires immediate literal title or html_title projection")
        kwargs = {kw.arg: kw.value for kw in node.keywords}
        if len(kwargs) != len(node.keywords):
            self.error(node, "docutils duplicate keywords are unsupported")
        if len(node.args) == 1 and set(kwargs) == {"writer_name", "settings_overrides"}:
            arg = node.args[0]
        elif not node.args and set(kwargs) == {"source", "writer_name", "settings_overrides"}:
            arg = kwargs["source"]
        else:
            self.error(node, "docutils.publish_parts requires literal source, writer_name='html5', exact settings_overrides")
        writer = kwargs["writer_name"]
        if not (isinstance(writer, ast.Constant) and type(writer.value) is str and writer.value == "html5"):
            self.error(writer, "docutils requires literal writer_name='html5'")
        settings = kwargs["settings_overrides"]
        expected = {"file_insertion_enabled": False, "raw_enabled": False, "stylesheet_path": "",
                    "embed_stylesheet": False, "halt_level": 2, "_disable_config": True}
        if not isinstance(settings, ast.Dict) or len(settings.keys) != len(expected):
            self.error(settings, "docutils requires the exact six safe literal settings")
        seen = set()
        for k, v in zip(settings.keys, settings.values):
            if (not isinstance(k, ast.Constant) or type(k.value) is not str
                    or k.value not in expected or k.value in seen or not isinstance(v, ast.Constant)
                    or type(v.value) is not type(expected[k.value]) or v.value != expected[k.value]):
                self.error(settings, "docutils requires the exact six safe literal settings")
            seen.add(k.value)
        if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
            self.error(arg, "docutils requires one literal Unicode source str")
        source = arg.value
        if (len(source) > 4096 or any(0xd800 <= ord(c) <= 0xdfff for c in source)
                or len(source.encode("utf-8")) > 4096):
            self.error(arg, "docutils source exceeds 4096 UTF-8 bytes or contains a Unicode surrogate")
        self.needs_docutils = True
        html = "true" if key.value == "html_title" else "false"
        return Value(Type.STR, f"py_docutils::render({rust_string(source)}, {html}, {self.location(node)})")

    def jinja2_render(self, node: ast.Call, scope: Scope) -> Value:
        template_call = node.func.value
        constructor = template_call.func.value
        if (node.func.attr != "render" or template_call.func.attr != "from_string"
                or constructor.args or len(constructor.keywords) != 1
                or constructor.keywords[0].arg != "autoescape"
                or not isinstance(constructor.keywords[0].value, ast.Constant)
                or constructor.keywords[0].value.value is not True):
            self.error(node, "jinja2 requires immediate Environment(autoescape=True).from_string(literal str).render(name=str)")
        if (len(template_call.args) != 1 or template_call.keywords
                or not isinstance(template_call.args[0], ast.Constant)
                or type(template_call.args[0].value) is not str):
            self.error(template_call, "jinja2 from_string requires one positional literal str")
        arg = template_call.args[0]
        source = arg.value
        if len(source) > 65536 or any(0xd800 <= ord(c) <= 0xdfff for c in source):
            self.error(arg, "jinja2 template exceeds size or contains a Unicode surrogate")
        if len(source.encode("utf-8")) > 65536:
            self.error(arg, "jinja2 template exceeds 65536 UTF-8 bytes")
        if node.args or len(node.keywords) != 1 or node.keywords[0].arg != "name":
            self.error(node, "jinja2 render requires exactly one name keyword with ordinary str")
        name = self.require(self.expr(node.keywords[0].value, scope), Type.STR, node.keywords[0].value)
        self.needs_jinja2 = True
        return Value(Type.STR, f"py_jinja2::render({rust_string(source)}, &({name}), {self.location(node)})")

    def markdown_it_render(self, node: ast.Call) -> Value:
        constructor = node.func.value
        if (node.func.attr != "render" or len(constructor.args) != 1
                or constructor.keywords or not isinstance(constructor.args[0], ast.Constant)
                or type(constructor.args[0].value) is not str
                or constructor.args[0].value != "commonmark"):
            self.error(node, "markdown_it requires immediate MarkdownIt('commonmark').render(literal str) without options")
        if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not str):
            self.error(node, "markdown_it render requires one positional literal str")
        arg = node.args[0]
        source = arg.value
        if (not 1 <= len(source) <= 65536 or any(not (
                ord(c) in (10, 13) or 0x20 <= ord(c) <= 0x7e
                or ((0xa0 <= ord(c) <= 0xd7ff or 0xe000 <= ord(c) <= 0xfffd
                     or 0x10000 <= ord(c) <= 0x10ffff) and not c.isspace())
                ) for c in source)):
            self.error(arg, "markdown_it literal exceeds character or size limits")
        if len(source.encode("utf-8")) > 65536:
            self.error(arg, "markdown_it literal exceeds 65536 UTF-8 bytes")
        if any(c in source for c in ("<", "/", "@", "\\", "[", "]", "`", "_")) or "www." in source.lower():
            self.error(arg, "markdown_it raw HTML, links, URLs, escapes and other inline markup are unsupported")
        self.needs_markdown_it = True
        return Value(Type.STR, f"py_markdown_it::render({rust_string(source)}, {self.location(node)})")

    def cssselect2_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("cssselect2", "compile_selector_list")

    def cssselect2_literal(self, node: ast.Call) -> str:
        if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not str):
            self.error(node, "cssselect2 compile_selector_list requires one positional literal ASCII str")
        arg = node.args[0]
        source = arg.value
        if not source.isascii() or not 1 <= len(source) <= 4096:
            self.error(arg, "cssselect2 selector list must be ASCII of 1..4096 bytes")
        if "\\" in source or "/*" in source:
            self.error(arg, "cssselect2 escapes and comments are unsupported")
        self.needs_cssselect2 = True
        return rust_string(source)

    def cssselect2_index(self, node: ast.AST, lower: int, upper: int, what: str) -> int:
        literal = node
        sign = 1
        if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
            sign = -1 if isinstance(literal.op, ast.USub) else 1
            literal = literal.operand
        if (not isinstance(literal, ast.Constant) or type(literal.value) is not int
                or not lower <= sign * literal.value <= upper):
            self.error(node, f"cssselect2 {what} index must be a nonbool integer literal in range")
        return sign * literal.value

    def cssselect2_projection(self, node: ast.Attribute) -> Value:
        if node.attr != "specificity":
            self.error(node, "cssselect2 supports only immediate indexed .specificity")
        source = self.cssselect2_literal(node.value.value)
        index = self.cssselect2_index(node.value.slice, -64, 64, "selector list")
        return Value(Type.CSS_SPECIFICITY, f"py_cssselect2::specificity({source}, {index}_i128, {self.location(node)})")

    def html5lib_call(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("html5lib", "parseFragment")

    def html5lib_literal(self, node: ast.Call) -> tuple[str, str]:
        if (len(node.args) != 1 or not isinstance(node.args[0], ast.Constant)
                or type(node.args[0].value) is not str):
            self.error(node, "html5lib parseFragment requires one positional literal HTML str")
        namespace = True
        if node.keywords:
            if (len(node.keywords) != 1 or node.keywords[0].arg != "namespaceHTMLElements"
                    or not isinstance(node.keywords[0].value, ast.Constant)
                    or type(node.keywords[0].value.value) is not bool):
                self.error(node, "html5lib allows only the literal bool namespaceHTMLElements keyword")
            namespace = node.keywords[0].value.value
        arg = node.args[0]
        source = arg.value
        if (len(source) > 65536 or any(not (
                ord(c) in (9, 10, 13) or 0x20 <= ord(c) <= 0xd7ff
                or 0xe000 <= ord(c) <= 0xfffd or 0x10000 <= ord(c) <= 0x10ffff
                ) for c in source)):
            self.error(arg, "html5lib fragment exceeds character or size limits")
        if len(source.encode("utf-8")) > 65536:
            self.error(arg, "html5lib fragment exceeds 65536 UTF-8 bytes")
        if any(token in source for token in ("&", "<!", "<?")):
            self.error(arg, "html5lib references, DTD, comments and special markup are unsupported")
        self.needs_html5lib = True
        return rust_string(source), "true" if namespace else "false"

    def html5lib_projection(self, node: ast.Attribute) -> Value:
        if node.attr not in ("tag", "text"):
            self.error(node, "html5lib supports only immediate indexed .tag or .text")
        source, namespace = self.html5lib_literal(node.value.value)
        key = node.value.slice
        sign = 1
        if isinstance(key, ast.UnaryOp) and isinstance(key.op, (ast.UAdd, ast.USub)):
            sign = -1 if isinstance(key.op, ast.USub) else 1
            key = key.operand
        if (not isinstance(key, ast.Constant) or type(key.value) is not int
                or not -4096 <= sign * key.value <= 4096):
            self.error(node.value.slice, "html5lib index must be a nonbool integer literal in -4096..4096")
        index = sign * key.value
        kind = Type.STR if node.attr == "tag" else Type.XML_TEXT
        return Value(kind, f"py_html5lib::{node.attr}({source}, {namespace}, {index}_i128, {self.location(node)})")

    def lxml_projection(self, node: ast.Attribute) -> Value:
        call = node.value
        if node.attr not in ("tag", "text"):
            self.error(node, "lxml supports only immediate .tag or .text")
        if len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Constant):
            self.error(call, "lxml etree.fromstring requires one positional literal XML str or UTF-8 bytes")
        arg = call.args[0]
        source = arg.value
        if type(source) is bytes:
            if len(source) > 65536:
                self.error(arg, "lxml XML literal exceeds 65536 UTF-8 bytes")
            try:
                source = source.decode("utf-8", "strict")
            except UnicodeDecodeError:
                self.error(arg, "lxml XML bytes must be strict UTF-8")
        elif type(source) is not str:
            self.error(arg, "lxml etree.fromstring requires literal XML str or strict UTF-8 bytes")
        if (len(source) > 65536 or any(not (
                ord(c) in (9, 10, 13) or 0x20 <= ord(c) <= 0xd7ff
                or 0xe000 <= ord(c) <= 0xfffd or 0x10000 <= ord(c) <= 0x10ffff
                ) for c in source)):
            self.error(arg, "lxml XML literal exceeds character or size limits")
        if len(source.encode("utf-8")) > 65536:
            self.error(arg, "lxml XML literal exceeds 65536 UTF-8 bytes")
        if source.startswith("\ufeff") or any(token in source for token in ("&", "<!", "<?")):
            self.error(arg, "lxml rejects BOM, XML references, DTD, declarations and special markup")
        self.needs_lxml = True
        kind = Type.STR if node.attr == "tag" else Type.XML_TEXT
        return Value(kind, f"py_lxml::{node.attr}({rust_string(source)}, {self.location(node)})")

    def xml_fromstring(self, node: ast.Call) -> Value:
        if len(node.args) != 1 or node.keywords:
            self.error(node, "XML fromstring needs one positional XML str literal")
        arg = node.args[0]
        if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
            self.error(arg, "XML fromstring needs a literal str, not bytes or a computed value")
        if len(arg.value) > 65_536:
            self.error(arg, "XML literal exceeds 65536 UTF-8 bytes")
        if any(0xD800 <= ord(c) <= 0xDFFF for c in arg.value):
            self.error(arg, "XML literal cannot contain lone Unicode surrogates")
        if len(arg.value.encode("utf-8")) > 65_536:
            self.error(arg, "XML literal exceeds 65536 UTF-8 bytes")
        self.needs_xml = True
        return Value(Type.XML_ELEMENT, f"py_xml::fromstring({rust_string(arg.value)}, {self.location(node)})")

    def xml_findtext(self, node: ast.Call, scope: Scope) -> Value:
        if (not 1 <= len(node.args) <= 2 or any(isinstance(arg, ast.Starred) for arg in node.args)
                or (node.keywords and (len(node.args) != 1 or len(node.keywords) != 1
                                       or node.keywords[0].arg != "default"))):
            self.error(node, "XML findtext needs a positional tag and optional literal default, no namespaces")
        key = node.args[0]
        if not isinstance(key, ast.Constant) or type(key.value) is not str or not XML_NAME.fullmatch(key.value):
            self.error(key, "XML findtext requires a literal simple ASCII direct-child name (not a path)")
        default = (node.args[1] if len(node.args) == 2 else node.keywords[0].value if node.keywords else None)
        receiver = self.require(self.expr(node.func.value, scope), Type.XML_ELEMENT, node.func.value)
        call = f"({receiver}).findtext({rust_string(key.value)})"
        if default is None or (isinstance(default, ast.Constant) and default.value is None):
            return Value(Type.XML_TEXT, call)
        if not isinstance(default, ast.Constant) or type(default.value) is not str:
            self.error(default, "XML findtext default must be literal str or None")
        fallback = self.constant(default).text
        return Value(Type.STR, f"({call}).unwrap_or_else(|| {fallback})")

    def restricted_arguments(self, node: ast.Call, fields: tuple[str, ...], positional: int,
                       required: tuple[str, ...], api: str) -> dict[str, ast.expr]:
        if len(node.args) > positional or any(isinstance(arg, ast.Starred) for arg in node.args):
            self.error(node, f"unsupported positional arguments for {api}")
        values = dict(zip(fields, node.args))
        for arg in node.keywords:
            if arg.arg not in fields or arg.arg in values:
                self.error(arg, f"unexpected or duplicate argument for {api}: {arg.arg!r}")
            values[arg.arg] = arg.value
        for name in required:
            if name not in values:
                self.error(node, f"{api} requires the {name!r} argument")
        return values

    def email_i32(self, value: ast.expr, field: str) -> int:
        sign = 1
        literal = value
        if isinstance(value, ast.UnaryOp) and isinstance(value.op, (ast.UAdd, ast.USub)):
            sign = -1 if isinstance(value.op, ast.USub) else 1
            literal = value.operand
        if isinstance(literal, ast.Constant) and type(literal.value) is int:
            n = sign * literal.value
            if -(1 << 31) <= n < (1 << 31):
                return n
        self.error(value, f"datetime {field} must be a signed 32-bit integer literal")
        raise AssertionError("unreachable")

    def email_format_datetime(self, node: ast.Call) -> Value:
        args = self.restricted_arguments(node, ("dt", "usegmt"), 2, ("dt",), EMAIL_IMPORT + ".format_datetime")
        dt = args["dt"]
        if not (isinstance(dt, ast.Call) and self.module_member(dt.func) == ("datetime", "datetime")):
            self.error(dt, "format_datetime requires a direct inline datetime(...) constructor")
        fields = EMAIL_DATETIME_FIELDS
        values = self.restricted_arguments(dt, fields + ("tzinfo",), len(fields), fields[:3] + ("tzinfo",), "datetime")
        timezone = values["tzinfo"]
        if not (self.module_member(timezone) == ("datetime", "UTC")
                or isinstance(timezone, ast.Attribute) and timezone.attr == "utc"
                and self.module_member(timezone.value) == ("datetime", "timezone")):
            self.error(timezone, "datetime tzinfo must be explicit datetime.UTC or datetime.timezone.utc")
        flag = args.get("usegmt")
        if flag is not None and not (isinstance(flag, ast.Constant) and type(flag.value) is bool):
            self.error(flag, "format_datetime usegmt must be a literal bool")
        gmt = "true" if flag is not None and flag.value else "false"
        parts = ", ".join(str(self.email_i32(values[field], field) if field in values else 0) for field in fields)
        self.needs_email = True
        return Value(Type.STR, f"py_email::format_datetime([{parts}], {gmt}, {self.location(dt)})")

    def http_status_phrase(self, node: ast.Attribute) -> Value:
        constructor = node.value
        assert isinstance(constructor, ast.Call)
        if node.attr != "phrase":
            self.error(node, "http.HTTPStatus exposes only immediate .phrase in this subset")
        if len(constructor.args) != 1 or constructor.keywords or isinstance(constructor.args[0], ast.Starred):
            self.error(constructor, "http.HTTPStatus requires one positional signed i128 integer literal")
        arg = literal = constructor.args[0]
        sign = 1
        if isinstance(arg, ast.UnaryOp) and isinstance(arg.op, (ast.UAdd, ast.USub)):
            sign = -1 if isinstance(arg.op, ast.USub) else 1
            literal = arg.operand
        if not (isinstance(literal, ast.Constant) and type(literal.value) is int):
            self.error(arg, "http.HTTPStatus requires a signed i128 integer literal")
        code = sign * literal.value
        if not INT_MIN <= code <= INT_MAX:
            self.error(arg, "http.HTTPStatus integer literal exceeds i128")
        self.needs_http = True
        rust_code = "i128::MIN" if code == INT_MIN else f"{code}i128"
        return Value(Type.STR, f"py_http::phrase({rust_code}, {self.location(constructor)})")

    def pathlib_property(self, node: ast.Attribute) -> Value:
        constructor = node.value
        assert isinstance(constructor, ast.Call)
        if node.attr not in ("name", "suffix", "parts"):
            self.error(node, "pathlib.PurePosixPath exposes only immediate .name, .suffix and .parts in this subset")
        if constructor.keywords or len(constructor.args) > 8:
            self.error(constructor, "pathlib.PurePosixPath requires 0..8 positional string literals")
        literals = []
        size = 0
        for arg in constructor.args:
            if not (isinstance(arg, ast.Constant) and type(arg.value) is str):
                self.error(arg, "pathlib.PurePosixPath requires positional string literals")
            if any(0xD800 <= ord(c) <= 0xDFFF for c in arg.value):
                self.error(arg, "pathlib.PurePosixPath literals cannot contain lone Unicode surrogates")
            size += len(arg.value.encode("utf-8"))
            if size > 65536:
                self.error(arg, "pathlib.PurePosixPath literals exceed 65536 UTF-8 bytes in total")
            literals.append(rust_string(arg.value))
        self.needs_pathlib = True
        kind = Type.PATH_PARTS if node.attr == "parts" else Type.STR
        return Value(kind, f"py_pathlib::{node.attr}(&[{', '.join(literals)}])")

    def ipaddress_compressed(self, node: ast.Attribute) -> Value:
        constructor = node.value
        assert isinstance(constructor, ast.Call)
        if node.attr != "compressed":
            self.error(node, "ipaddress.IPv4Address exposes only immediate .compressed in this subset")
        args = self.restricted_arguments(constructor, ("address",), 1, ("address",), "ipaddress.IPv4Address")
        arg = args["address"]
        if not (isinstance(arg, ast.Constant) and type(arg.value) is str
                and arg.value.isascii() and len(arg.value) <= 65536):
            self.error(arg, "ipaddress.IPv4Address requires an ASCII string literal of at most 65536 bytes")
        self.needs_ipaddress = True
        return Value(Type.STR, f"py_ipaddress::compressed({rust_string(arg.value)}, {self.location(constructor)})")

    def uuid_hex(self, node: ast.Attribute) -> Value:
        constructor = node.value
        assert isinstance(constructor, ast.Call)
        if node.attr != "hex":
            self.error(node, "uuid.UUID exposes only immediate .hex in this subset")
        args = self.restricted_arguments(constructor, ("hex",), 1, ("hex",), "uuid.UUID")
        arg = args["hex"]
        if not (isinstance(arg, ast.Constant) and type(arg.value) is str
                and arg.value.isascii() and len(arg.value) <= 65536):
            self.error(arg, "uuid.UUID requires an ASCII string literal of at most 65536 bytes")
        self.needs_uuid = True
        return Value(Type.STR, f"py_uuid::hex({rust_string(arg.value)}, {self.location(constructor)})")

    def dateutil_isoformat(self, node: ast.Call, addition: ast.BinOp) -> Value:
        left, right = addition.left, addition.right
        assert isinstance(left, ast.Call) and isinstance(right, ast.Call)
        assert isinstance(node.func, ast.Attribute)
        if node.func.attr != "isoformat" or node.args or node.keywords:
            self.error(node, "dateutil month addition exposes only immediate .isoformat() without arguments")
        if not isinstance(addition.op, ast.Add):
            self.error(addition, "dateutil supports only addition of one month")
        if len(left.args) != 1 or left.keywords:
            self.error(left, "datetime.date.fromisoformat requires exactly one positional string literal")
        arg = left.args[0]
        if not (isinstance(arg, ast.Constant) and type(arg.value) is str
                and DATE_ISO_PATTERN.fullmatch(arg.value)):
            self.error(arg, "datetime.date.fromisoformat requires a literal str in ASCII YYYY-MM-DD form")
        if (right.args or len(right.keywords) != 1 or right.keywords[0].arg != "months"
                or not isinstance(right.keywords[0].value, ast.Constant)
                or type(right.keywords[0].value.value) is not int or right.keywords[0].value.value != 1):
            self.error(right, "dateutil.relativedelta requires the sole keyword months=1 (literal int)")
        self.needs_dateutil = True
        return Value(Type.STR, f"py_dateutil::add_one_month({rust_string(arg.value)}, {self.location(left)}, {self.location(addition)})")

    def date_isoformat(self, node: ast.Call, constructor: ast.Call) -> Value:
        assert isinstance(node.func, ast.Attribute)
        if node.func.attr != "isoformat" or node.args or node.keywords:
            self.error(node, "datetime.date.fromisoformat exposes only immediate .isoformat() without arguments")
        if len(constructor.args) != 1 or constructor.keywords:
            self.error(constructor, "datetime.date.fromisoformat requires exactly one positional string literal")
        arg = constructor.args[0]
        if not (isinstance(arg, ast.Constant) and type(arg.value) is str
                and DATE_ISO_PATTERN.fullmatch(arg.value)):
            self.error(arg, "datetime.date.fromisoformat requires a literal str in ASCII YYYY-MM-DD form")
        self.needs_date = True
        return Value(Type.STR, f"py_date::parse_iso_date({rust_string(arg.value)}, {self.location(constructor)})")

    def posixpath_call(self, node: ast.Call, scope: Scope, member: str) -> Value:
        api = f"posixpath.{member}"
        if member == "basename":
            fields = self.restricted_arguments(node, ("p",), 1, ("p",), api)
            arg = fields["p"]
            value = self.require(self.expr(arg, scope), Type.STR, arg)
            self.needs_posixpath = True
            return Value(Type.STR, f"py_posixpath::basename(&({value}))")
        if node.keywords:
            if node.args or len(node.keywords) != 1 or node.keywords[0].arg != "a":
                self.error(node, f"{api} accepts positional str expressions or the sole keyword a=")
            args = [node.keywords[0].value]
        else:
            args = node.args
        if not (1 <= len(args) <= 8) or any(isinstance(arg, ast.Starred) for arg in args):
            self.error(node, f"{api} requires 1..8 positional str expressions")
        values = [self.require(self.expr(arg, scope), Type.STR, arg) for arg in args]
        self.needs_posixpath = True
        joined = ", ".join(f"&({value})" for value in values)
        return Value(Type.STR, f"py_posixpath::join(&[{joined}])")

    def ntpath_call(self, node: ast.Call, scope: Scope, member: str) -> Value:
        api = f"ntpath.{member}"
        fields = self.restricted_arguments(node, ("p",), 1, ("p",), api)
        arg = fields["p"]
        value = self.require(self.expr(arg, scope), Type.STR, arg)
        self.needs_ntpath = True
        if member == "splitdrive":
            self.needs_ntpath_pair = True
            return Value(Type.PATH_PARTS, f"py_pathlib::from_pair(py_ntpath::splitdrive(&({value})))")
        return Value(Type.STR, f"py_ntpath::basename(&({value}))")

    def graphlib_order(self, node: ast.Call, order: ast.Call, constructor: ast.Call, scope: Scope) -> Value:
        if (node.keywords or len(node.args) != 1 or self.shadowed_builtin("tuple", scope)
                or self.declared("tuple") or self.declared("__builtins__")
                or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores):
            self.error(node, "graphlib requires immediate consumption by the unshadowed tuple builtin")
        if order.args or order.keywords:
            self.error(order, "graphlib static_order() takes no arguments")
        graph = self.restricted_arguments(constructor, ("graph",), 1, ("graph",),
                                          "graphlib.TopologicalSorter")["graph"]
        if not isinstance(graph, ast.Dict) or len(graph.keys) > 256:
            self.error(graph, "graphlib needs a literal dict with at most 256 mapping pairs")
        names = set()
        size = count = 0
        def name(arg):
            nonlocal size
            if (not isinstance(arg, ast.Constant) or type(arg.value) is not str
                    or any(0xd800 <= ord(c) <= 0xdfff for c in arg.value)):
                self.error(graph if arg is None else arg, "graphlib nodes must be Unicode scalar str literals")
            names.add(arg.value)
            size += len(arg.value.encode("utf-8"))
            if size > 65536 or len(names) > 256:
                self.error(arg, "graphlib exceeds 256 distinct nodes or 65536 UTF-8 literal bytes")
            return rust_string(arg.value)
        entries = []
        for key, deps in zip(graph.keys, graph.values):
            key_text = name(key)
            if not isinstance(deps, (ast.List, ast.Tuple)):
                self.error(deps, "graphlib predecessors must be an ordered literal list or tuple of str")
            count += len(deps.elts)
            if count > 4096:
                self.error(deps, "graphlib exceeds 4096 predecessor occurrences")
            values = ", ".join(name(dep) for dep in deps.elts)
            entries.append(f"({key_text}, &[{values}])")
        self.needs_graphlib = True
        return Value(Type.PATH_PARTS,
                     f"py_pathlib::graph_order(&[{', '.join(entries)}], {self.location(node)})")

    def urllib_quote(self, node: ast.Call, scope: Scope) -> Value:
        api = URLLIB_IMPORT + ".quote"
        args = self.restricted_arguments(node, ("string", "safe"), 2, ("string",), api)
        safe = args.get("safe")
        if safe is not None and not (isinstance(safe, ast.Constant) and type(safe.value) is str):
            self.error(safe, f"{api} safe must be a literal str")
        # CPython ignores all non-ASCII code points in a str safe argument.
        # Filter before rust_string: even surrogate code points, if present
        # only in this erased argument, are ignored rather than materialized.
        safe_text = "/" if safe is None else "".join(c for c in safe.value if c.isascii())
        value = args["string"]
        source = self.require(self.expr(value, scope), Type.STR, value)
        self.needs_urllib = True
        return Value(Type.STR, f"py_urllib::quote(&({source}), {rust_string(safe_text)})")

    def time_gmtime(self, node: ast.Call) -> Value:
        if len(node.args) != 1 or node.keywords:
            self.error(node, "time.gmtime requires one positional signed integer literal")
        arg = literal = node.args[0]
        sign = 1
        if isinstance(literal, ast.UnaryOp) and isinstance(literal.op, (ast.UAdd, ast.USub)):
            sign = -1 if isinstance(literal.op, ast.USub) else 1
            literal = literal.operand
        if not (isinstance(literal, ast.Constant) and type(literal.value) is int):
            self.error(arg, "time.gmtime requires one positional signed integer literal")
        seconds = sign * literal.value
        if not -62_135_596_800 <= seconds <= 253_402_300_799:
            self.error(arg, "time.gmtime supports POSIX seconds from -62135596800 to 253402300799 (UTC years 0001-9999)")
        self.needs_time = True
        return Value(Type.STRUCT_TIME, f"py_time::gmtime({seconds}_i64)")

    def zoneinfo_utcoffset(self, node: ast.Call, constructor: ast.Call) -> Value:
        assert isinstance(node.func, ast.Attribute)
        if node.func.attr != "utcoffset":
            self.error(node, "zoneinfo.ZoneInfo exposes only immediate .utcoffset(...) for UTC")
        if (len(constructor.args) != 1 or constructor.keywords
                or not isinstance(constructor.args[0], ast.Constant)
                or type(constructor.args[0].value) is not str or constructor.args[0].value != "UTC"):
            self.error(constructor, "zoneinfo.ZoneInfo requires the single positional literal 'UTC'")
        if len(node.args) != 1 or node.keywords:
            self.error(node, "UTC utcoffset requires one positional None or inline datetime")
        dt = node.args[0]
        if isinstance(dt, ast.Constant) and dt.value is None:
            parts = "None"
        else:
            if not (isinstance(dt, ast.Call) and self.module_member(dt.func) == ("datetime", "datetime")):
                self.error(dt, "UTC utcoffset requires None or a direct inline datetime(...) constructor")
            fields = EMAIL_DATETIME_FIELDS
            values = self.restricted_arguments(dt, fields + ("tzinfo", "fold"), len(fields), fields[:3], "datetime")
            tz = values.get("tzinfo")
            if tz is not None and not (
                    isinstance(tz, ast.Constant) and tz.value is None
                    or self.module_member(tz) == ("datetime", "UTC")
                    or isinstance(tz, ast.Attribute) and tz.attr == "utc"
                    and self.module_member(tz.value) == ("datetime", "timezone")):
                self.error(tz, "UTC utcoffset datetime tzinfo must be None, datetime.UTC or datetime.timezone.utc")
            fields = fields + ("fold",)
            parts = "Some([" + ", ".join(str(self.email_i32(values[field], field) if field in values else 0)
                                         for field in fields) + "])"
        self.needs_zoneinfo = True
        return Value(Type.ZONE_OFFSET, f"py_zoneinfo::utcoffset({parts}, {self.location(dt)})")

    def shim_utcoffset(self, node: ast.Call, constructor: ast.Call) -> Value:
        assert isinstance(node.func, ast.Attribute)
        if node.func.attr != "utcoffset":
            self.error(node, "pytz_deprecation_shim.timezone exposes only immediate .utcoffset(...) for UTC")
        if (len(constructor.args) != 1 or constructor.keywords
                or not isinstance(constructor.args[0], ast.Constant)
                or type(constructor.args[0].value) is not str or constructor.args[0].value != "UTC"):
            self.error(constructor, "pytz_deprecation_shim.timezone requires the single positional literal 'UTC'")
        if len(node.args) != 1 or node.keywords:
            self.error(node, "UTC utcoffset requires one positional None or inline datetime")
        dt = node.args[0]
        if isinstance(dt, ast.Constant) and dt.value is None:
            parts = "None"
        else:
            if not (isinstance(dt, ast.Call) and self.module_member(dt.func) == ("datetime", "datetime")):
                self.error(dt, "UTC utcoffset requires None or a direct inline datetime(...) constructor")
            fields = EMAIL_DATETIME_FIELDS
            values = self.restricted_arguments(dt, fields + ("tzinfo", "fold"), len(fields), fields[:3], "datetime")
            tz = values.get("tzinfo")
            if tz is not None and not (
                    isinstance(tz, ast.Constant) and tz.value is None
                    or self.module_member(tz) == ("datetime", "UTC")
                    or isinstance(tz, ast.Attribute) and tz.attr == "utc"
                    and self.module_member(tz.value) == ("datetime", "timezone")):
                self.error(tz, "UTC utcoffset datetime tzinfo must be None, datetime.UTC or datetime.timezone.utc")
            fields = fields + ("fold",)
            parts = "Some([" + ", ".join(str(self.email_i32(values[field], field) if field in values else 0)
                                         for field in fields) + "])"
        self.needs_zoneinfo = True
        return Value(Type.ZONE_OFFSET, f"py_zoneinfo::utcoffset({parts}, {self.location(dt)})")

    def ast_parse(self, node: ast.Call) -> Value:
        if (len(node.args) != 1 or len(node.keywords) != 1
                or node.keywords[0].arg != "mode"
                or not isinstance(node.keywords[0].value, ast.Constant)
                or type(node.keywords[0].value.value) is not str
                or node.keywords[0].value.value != "eval"):
            self.error(node, "ast.parse requires one positional literal source and explicit mode='eval'")
        source = node.args[0]
        if (not isinstance(source, ast.Constant) or type(source.value) is not str
                or not source.value.isascii() or len(source.value) > 4096):
            self.error(node, "ast.parse source must be a literal ASCII str of at most 4096 bytes")
        try:
            # Only parse metadata. Never compile to Python bytecode or execute.
            tree = ast.parse(source.value, mode="eval", feature_version=(3, 12))
        except (SyntaxError, ValueError, RecursionError):
            self.error(node, "invalid ast.parse expression syntax")
        count = 0

        def lower(part: ast.AST, depth: int) -> str:
            nonlocal count
            count += 1
            if depth > 32 or count > 256:
                self.error(node, "ast.parse exceeds 32 levels or 256 AST nodes")
            cls = type(part)
            # Field order follows CPython's _fields. Only immutable metadata
            # from an explicitly allowed node schema is lowered.
            children: list[tuple[str, str]] = []
            if cls is ast.Expression:
                children = [("body", lower(part.body, depth + 1))]
            elif cls is ast.Name:
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", part.id):
                    self.error(node, "ast.parse supports only ASCII identifiers")
                children = [("id", "py_ast::Field::Identifier(" + rust_string(part.id) + ")"),
                            ("ctx", lower(part.ctx, depth + 1))]
            elif cls is ast.Constant:
                if type(part.value) is not int or not 0 <= part.value <= INT_MAX or part.kind is not None:
                    self.error(node, "ast.parse supports only unsigned integer constants through i128::MAX")
                children = [("value", f"py_ast::Field::Integer({part.value}_i128)")]
            elif cls is ast.UnaryOp:
                children = [("op", lower(part.op, depth + 1)),
                            ("operand", lower(part.operand, depth + 1))]
            elif cls is ast.BinOp:
                children = [("left", lower(part.left, depth + 1)),
                            ("op", lower(part.op, depth + 1)),
                            ("right", lower(part.right, depth + 1))]
            elif cls not in (ast.Load, ast.UAdd, ast.USub, ast.Add, ast.Sub, ast.Mult,
                             ast.Div, ast.FloorDiv, ast.Mod, ast.Pow):
                self.error(node, "ast.parse unsupported expression node: " + cls.__name__)
            span = "None"
            if cls in (ast.Name, ast.Constant, ast.UnaryOp, ast.BinOp):
                span = f"Some(py_ast::Span({part.lineno}, {part.col_offset}, {part.end_lineno}, {part.end_col_offset}))"
            fields = ", ".join(f"({rust_string(name)}, {value})" for name, value in children)
            return "py_ast::Field::Node(py_ast::Node::new(" + rust_string(cls.__name__) + f", vec![{fields}], {span}))"
        # The root is constructed as an actual native node, not a preformatted
        # dump. Strip the outer, generated Field::Node wrapper for the root.
        lowered = lower(tree, 1)
        prefix = "py_ast::Field::Node("
        assert lowered.startswith(prefix) and lowered.endswith(")")
        self.needs_ast = True
        return Value(Type.AST_NODE, lowered[len(prefix):-1])

    def ast_dump(self, node: ast.Call, scope: Scope) -> Value:
        if len(node.args) != 1 or len(node.keywords) > 1:
            self.error(node, "ast.dump expects one positional AST and optional include_attributes=literal bool")
        attributes = "false"
        if node.keywords:
            arg = node.keywords[0]
            if (arg.arg != "include_attributes" or not isinstance(arg.value, ast.Constant)
                    or type(arg.value.value) is not bool):
                self.error(node, "ast.dump supports only include_attributes=literal bool")
            attributes = "true" if arg.value.value else "false"
        source = self.require(self.expr(node.args[0], scope), Type.AST_NODE, node.args[0])
        self.needs_ast = True
        return Value(Type.STR, f"({source}).dump({attributes})")

    def inspect_signature(self, node: ast.Call, signature: ast.Call, scope: Scope) -> Value:
        if (node.keywords or self.shadowed_builtin("str", scope)
                or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores):
            self.error(node, "inspect.signature requires an unshadowed str builtin")
        if (len(signature.args) != 1 or signature.keywords
                or not isinstance(signature.args[0], ast.Name)
                or signature.args[0].id not in self.functions):
            self.error(signature, "inspect.signature requires one direct static function name")
        fn = self.functions[signature.args[0].id]
        if signature.args[0].id in self.numba_functions:self.error(signature,"numba dispatcher reflection is unsupported")
        if len(fn.arguments) > 64:
            self.error(signature, "inspect.signature supports at most 64 positional parameters")
        annotations = {Type.INT: "Int", Type.FLOAT: "Float", Type.COMPLEX: "Complex",
                       Type.BOOL: "Bool", Type.STR: "Str", Type.BYTES: "Bytes", Type.NONE: "None"}
        def annotation(kind: Type) -> str:
            if kind not in annotations or (kind != Type.NONE and self.declared(kind.py)):
                self.error(signature, "inspect.signature requires unshadowed builtin type annotations")
            return "py_inspect::Annotation::" + annotations[kind]
        entries = []
        for name, kind in fn.arguments:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", name) or keyword.iskeyword(name):
                self.error(signature, "inspect.signature requires non-keyword ASCII parameter names of 1..64 bytes")
            entries.append(f"({rust_string(name)}, {annotation(kind)})")
        result = annotation(fn.result)
        self.needs_inspect = True
        return Value(Type.STR, f"py_inspect::format_signature(&[{', '.join(entries)}], {len(fn.node.args.posonlyargs)}, {result})")

    def traceback_format_exception_only(self, node: ast.Call, scope: Scope) -> Value:
        if node.keywords or len(node.args) not in (1, 2):
            self.error(node, "traceback.format_exception_only requires one inline builtin ValueError, or ValueError and an inline builtin ValueError")
        if (self.shadowed_builtin("ValueError", scope) or self.declared("ValueError")
                or "ValueError" in self.main_builtin_stores
                or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores):
            self.error(node, "traceback format requires unshadowed builtin ValueError")
        if len(node.args) == 2 and not (isinstance(node.args[0], ast.Name) and node.args[0].id == "ValueError"):
            self.error(node.args[0], "legacy traceback form requires the builtin ValueError type")
        exc = node.args[-1]
        if (not isinstance(exc, ast.Call) or not isinstance(exc.func, ast.Name)
                or exc.func.id != "ValueError" or exc.keywords or len(exc.args) > 1
                or any(isinstance(arg, ast.Starred) for arg in exc.args)):
            self.error(exc, "traceback requires inline ValueError() or ValueError(one positional str expression)")
        msg = self.require(self.expr(exc.args[0], scope), Type.STR, exc.args[0]) if exc.args else 'String::new()'
        self.needs_traceback = True
        return Value(Type.TRACEBACK_LINES, f"py_traceback::format_value_error(&({msg}))")

    def is_immutable_map_receiver(self, node: ast.AST, scope: Scope) -> bool:
        # Recognize only the typed map variable or a Map/set chain, without
        # evaluating or speculatively translating unrelated receivers.
        if isinstance(node, ast.Name):
            return node.id in scope.variables and scope.variables[node.id].kind == Type.IMMUTABLE_MAP
        if isinstance(node, ast.Call):
            if self.module_member(node.func) == ("immutables", "Map"):
                return True
            return (isinstance(node.func, ast.Attribute) and node.func.attr == "set"
                    and self.is_immutable_map_receiver(node.func.value, scope))
        return False

    def is_rpds_map_receiver(self, node: ast.AST, scope: Scope) -> bool:
        # Recognize only the typed map variable or a HashTrieMap/insert chain, without
        # evaluating or speculatively translating unrelated receivers.
        if isinstance(node, ast.Name):
            return node.id in scope.variables and scope.variables[node.id].kind == Type.RPDS_MAP
        if isinstance(node, ast.Call):
            if self.module_member(node.func) == ("rpds", "HashTrieMap"):
                return True
            return (isinstance(node.func, ast.Attribute) and node.func.attr == "insert"
                    and self.is_rpds_map_receiver(node.func.value, scope))
        return False

    def is_pvector_receiver(self, node: ast.AST, scope: Scope) -> bool:
        if isinstance(node, ast.Name):
            return node.id in scope.variables and scope.variables[node.id].kind == Type.PVECTOR
        if isinstance(node, ast.Call):
            if self.module_member(node.func) == ("pyrsistent", "pvector"):
                return True
            return (isinstance(node.func, ast.Attribute) and node.func.attr == "append"
                    and self.is_pvector_receiver(node.func.value, scope))
        return False

    def is_frozendict_receiver(self, node: ast.AST, scope: Scope) -> bool:
        if isinstance(node, ast.Name):
            return node.id in scope.variables and scope.variables[node.id].kind == Type.FROZEN_DICT
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("frozendict", "frozendict")

    def is_multi_dict_receiver(self, node: ast.AST, scope: Scope) -> bool:
        if isinstance(node, ast.Name):
            return node.id in scope.variables and scope.variables[node.id].kind == Type.MULTI_DICT
        return isinstance(node, ast.Call) and self.module_member(node.func) == ("multidict", "MultiDict")

    def is_yarl_query_receiver(self, node: ast.AST, scope: Scope) -> bool:
        if isinstance(node, ast.Name):
            return node.id in scope.variables and scope.variables[node.id].kind == Type.YARL_QUERY
        if isinstance(node, ast.Attribute) and node.attr == "query":
            receiver = node.value
            if isinstance(receiver, ast.Name):
                return receiver.id in scope.variables and scope.variables[receiver.id].kind == Type.YARL_URL
            return isinstance(receiver, ast.Call) and self.module_member(receiver.func) == ("yarl", "URL")
        return False

    def colorlog_format(self, node: ast.Call, constructor: ast.Call, scope: Scope) -> Value:
        # All formatter/record fields are compile-time literals except the
        # message. No generic logging.Formatter or user-defined format field.
        fmt = "%(log_color)s%(levelname)s:%(name)s:%(message)s"
        force = False
        if len(constructor.args) > 1 or any(isinstance(arg, ast.Starred) for arg in constructor.args):
            self.error(constructor, "colorlog formatter accepts one fixed literal format and optional force_color=literal bool")
        keywords = {kw.arg: kw.value for kw in constructor.keywords}
        if len(keywords) != len(constructor.keywords) or not set(keywords).issubset({"fmt", "force_color"}) or (constructor.args and "fmt" in keywords):
            self.error(constructor, "colorlog formatter supports only fixed fmt and force_color=literal bool")
        fmt_node = constructor.args[0] if constructor.args else keywords.get("fmt")
        if fmt_node is not None:
            if not isinstance(fmt_node, ast.Constant) or type(fmt_node.value) is not str:
                self.error(fmt_node, "colorlog requires a fixed literal format")
            fmt = fmt_node.value
        if "force_color" in keywords:
            flag = keywords["force_color"]
            if not isinstance(flag, ast.Constant) or type(flag.value) is not bool:
                self.error(flag, "colorlog force_color must be a literal bool")
            force = flag.value
        explicit_reset = fmt.endswith("%(reset)s")
        if explicit_reset:
            fmt = fmt[:-len("%(reset)s")]
        formats = {
            "%(log_color)s%(levelname)s:%(name)s:%(message)s": "Name",
            "%(log_color)s%(levelname)s: %(message)s": "Space",
            "%(log_color)s%(levelname)s:%(message)s": "Compact",
            "%(log_color)s%(message)s": "Message",
        }
        if fmt not in formats:
            self.error(constructor, "colorlog requires one of the four documented fixed literal formats")
        if len(node.args) != 1 or node.keywords:
            self.error(node, "colorlog.format requires one immediate INFO logging.LogRecord")
        record = node.args[0]
        if (not isinstance(record, ast.Call) or self.module_member(record.func) != ("logging", "LogRecord")
                or len(record.args) != 7 or record.keywords or any(isinstance(arg, ast.Starred) for arg in record.args)):
            self.error(record, "colorlog requires immediate logging.LogRecord(name, INFO, pathname, lineno, str, (), None)")
        name, level, pathname, lineno, msg, args, exc = record.args
        if (not isinstance(name, ast.Constant) or type(name.value) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name.value)):
            self.error(name, "colorlog requires literal ASCII logger name 1..64 bytes")
        if not (self.module_member(level) == ("logging", "INFO") or (isinstance(level, ast.Constant) and type(level.value) is int and level.value == 20)):
            self.error(level, "colorlog supports only literal INFO level or 20")
        if (not isinstance(pathname, ast.Constant) or type(pathname.value) is not str
                or not re.fullmatch(r"[ -~]{0,4096}", pathname.value)):
            self.error(pathname, "colorlog requires literal printable ASCII pathname 0..4096 bytes")
        if not isinstance(lineno, ast.Constant) or type(lineno.value) is not int or not 0 <= lineno.value <= 2147483647:
            self.error(lineno, "colorlog requires literal nonnegative lineno <=2147483647")
        if not isinstance(args, ast.Tuple) or args.elts or not isinstance(exc, ast.Constant) or exc.value is not None:
            self.error(record, "colorlog requires empty argument tuple and literal None exc_info")
        value = self.require(self.expr(msg, scope), Type.STR, msg)
        self.needs_colorlog = True
        reset_flag = "true" if explicit_reset else "false"
        force_flag = "true" if force else "false"
        return Value(Type.STR, f"py_colorlog::format({rust_string(name.value)}, {value}, py_colorlog::Layout::{formats[fmt]}, {reset_flag}, {force_flag}, {self.location(node)})")

    def yaml_scalar_call(self, node: ast.Call, member: str, scope: Scope) -> Value:
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            self.error(node, "yaml scalar adapter requires one positional argument and no options")
        arg = node.args[0]
        if member == "safe_load":
            if not (isinstance(arg, ast.Constant) and type(arg.value) is str):
                self.error(arg, "yaml.safe_load requires an explicit scalar string literal")
            source = arg.value
            if len(source) > 45 or not source.isascii():
                self.error(arg, "yaml.safe_load scalar literal outside bounded ASCII grammar")
            body = source.removesuffix("\n...\n") if source.endswith("\n...\n") else source.removesuffix("\n")
            boolean_words = ("true", "false", "yes", "no", "on", "off")
            if body in {variant for word in boolean_words for variant in (word, word.capitalize(), word.upper())}:
                kind, method = Type.BOOL, "load_bool"
            elif re.fullmatch(r"0|-?[1-9][0-9]*", body) and INT_MIN <= int(body) <= INT_MAX:
                kind, method = Type.INT, "load_int"
            else:
                self.error(arg, "yaml.safe_load accepts only canonical signed i128 decimal or exact YAML 1.1 boolean literals")
            self.needs_yaml_scalar = True
            return Value(kind, f"py_yaml_scalar::{method}({rust_string(source)})")
        value = self.expr(arg, scope)
        if value.kind not in (Type.INT, Type.BOOL):
            self.error(arg, "yaml.safe_dump accepts only int or bool scalar expressions")
        self.needs_yaml_scalar = True
        method = "dump_int" if value.kind == Type.INT else "dump_bool"
        return Value(Type.STR, f"py_yaml_scalar::{method}({value.text})")

    def parsedatetime_call(self, node: ast.AST) -> bool:
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("parsedatetime", "Calendar"))

    def parsedatetime_projection(self, node: ast.Call, field: int, scope: Scope) -> Value:
        constructor = node.func.value
        if (node.func.attr != "parse" or constructor.args or constructor.keywords
                or len(node.args) != 1 or isinstance(node.args[0], ast.Starred)
                or len(node.keywords) != 1 or node.keywords[0].arg != "sourceTime"):
            self.error(node, "parsedatetime requires Calendar().parse(one str, sourceTime=inline datetime)")
        source = node.keywords[0].value
        if (not isinstance(source, ast.Call)
                or self.module_member(source.func) != ("datetime", "datetime")
                or not 3 <= len(source.args) <= 6 or source.keywords
                or any(isinstance(arg, ast.Starred) for arg in source.args)):
            self.error(source, "parsedatetime requires direct naive datetime with 3..6 positional signed i32 literals")
        values = [self.email_i32(arg, name) for arg, name in zip(source.args, EMAIL_DATETIME_FIELDS)]
        values += [0] * (6 - len(values))
        number_fields = ", ".join(map(str, values))
        value = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
        self.needs_parsedatetime = True
        return Value(Type.INT, f"py_parsedatetime::parse_field({value}, [{number_fields}], {field}, {self.location(source)}, {self.location(node)})")

    def tzdata_files_call(self, node: ast.AST) -> bool:
        if not isinstance(node, ast.Call):
            return False
        f = node.func
        if isinstance(f, ast.Name):
            return self.imports.get(f.id) == ("tzdata", "<files>")
        if isinstance(f, ast.Attribute) and f.attr == "files":
            if isinstance(f.value, ast.Name):
                return self.imports.get(f.value.id) == ("tzdata", "<resources>")
            if (isinstance(f.value, ast.Attribute) and f.value.attr == "resources"
                    and isinstance(f.value.value, ast.Name)):
                return self.imports.get(f.value.value.id) == ("tzdata", "<importlib>")
        return False

    def pillow_pixel(self,node:ast.Call)->Value:
        inner=node.func.value
        if node.func.attr!="getpixel" or len(inner.args)!=3 or inner.keywords or len(node.args)!=1 or node.keywords:
            self.error(node,"Pillow requires immediate Image.new('RGB', literal size, literal color).getpixel(literal coords)")
        mode=inner.args[0]
        if not isinstance(mode,ast.Constant) or type(mode.value) is not str or mode.value!="RGB":
            self.error(mode,"Pillow requires literal RGB mode")
        def ints(arg,n,lo,hi):
            if not isinstance(arg,ast.Tuple) or len(arg.elts)!=n:
                self.error(arg,"Pillow requires a fixed integer tuple literal")
            out=[]
            for e in arg.elts:
                if not isinstance(e,ast.Constant) or type(e.value) is not int or not lo<=e.value<=hi:
                    self.error(e,"Pillow integer literal outside restricted bounds")
                out.append(e.value)
            return out
        w,h=ints(inner.args[1],2,1,256)
        red,green,blue=ints(inner.args[2],3,0,255)
        x,y=ints(node.args[0],2,0,255)
        if x>=w or y>=h:
            self.error(node.args[0],"Pillow coordinate outside image")
        self.needs_pillow=True
        vals=", ".join(f"{n}_i128" for n in (w,h,red,green,blue,x,y))
        return Value(Type.PIL_PIXEL,f"py_pillow::getpixel({vals}, {self.location(node)})")

    def drawsvg_int(self,node:ast.AST,lo:int,hi:int)->int:
        if not isinstance(node,ast.Constant) or type(node.value) is not int or not lo<=node.value<=hi:
            self.error(node,"drawsvg requires nonbool integer literal in restricted bounds")
        return node.value

    def drawsvg_ctor(self,node:ast.Call)->Value:
        if len(node.args)!=2 or node.keywords:
            self.error(node,"drawsvg Drawing requires two positional literal dimensions")
        w,h=(self.drawsvg_int(a,1,256) for a in node.args)
        self.needs_drawsvg=True
        return Value(Type.DRAWSVG_DRAWING,f"py_drawsvg::Drawing::new({w}_i128,{h}_i128,{self.location(node)})")

    def drawsvg_method(self,node:ast.Call,scope:Scope)->Value:
        receiver=self.require(self.expr(node.func.value,scope),Type.DRAWSVG_DRAWING,node.func.value)
        if node.func.attr=="as_svg":
            if node.args or node.keywords:
                self.error(node,"drawsvg as_svg requires no arguments")
            return Value(Type.STR,f"({receiver}).as_svg({self.location(node)})")
        if node.func.attr!="append" or len(node.args)!=1 or node.keywords:
            self.error(node,"drawsvg Drawing only supports append(inline Rectangle(...)) and as_svg()")
        rect=node.args[0]
        if (not isinstance(rect,ast.Call) or self.module_member(rect.func)!=("drawsvg","Rectangle")
                or len(rect.args)!=4 or len(rect.keywords)!=1 or rect.keywords[0].arg!="fill"):
            self.error(rect,"drawsvg append requires inline Rectangle(x,y,width,height,fill=literal hex color)")
        x,y,w,h=(self.drawsvg_int(a,0 if i<2 else 1,255 if i<2 else 256) for i,a in enumerate(rect.args))
        fill=rect.keywords[0].value
        if not isinstance(fill,ast.Constant) or type(fill.value) is not str or not re.fullmatch(r"#[0-9A-Fa-f]{6}",fill.value):
            self.error(fill,"drawsvg requires literal #RRGGBB fill")
        color=rust_string(fill.value)
        return Value(Type.NONE,f"({receiver}).append({x}_i128,{y}_i128,{w}_i128,{h}_i128,{color},{self.location(node)})")

    def xlrd_projection(self,node:ast.Call,sheet:ast.Call,book:ast.Call)->Value:
        def zero(n):return isinstance(n,ast.Constant) and type(n.value) is int and n.value==0
        if node.func.attr!="cell_value" or len(node.args)!=2 or node.keywords or not all(zero(n) for n in node.args):
            self.error(node,"xlrd requires immediate sheet_by_index(0).cell_value(0,0)")
        if sheet.func.attr!="sheet_by_index" or len(sheet.args)!=1 or sheet.keywords or not zero(sheet.args[0]):
            self.error(sheet,"xlrd requires literal sheet index 0")
        if (book.args or len(book.keywords)!=1 or book.keywords[0].arg!="file_contents"
                or not isinstance(arg:=book.keywords[0].value,ast.Constant) or type(arg.value) is not bytes):
            self.error(book,"xlrd requires one file_contents=literal raw BIFF2 bytes keyword")
        wire=arg.value
        invalid="xlrd wire outside canonical one-cell raw BIFF2 grammar"
        if not (30<=len(wire)<=285 and wire.startswith(b"\x09\x00\x04\x00\x02\x00\x10\x00\x42\x00\x02\x00\xe4\x04")
                and wire.endswith(b"\x0a\x00\x00\x00")):
            self.error(arg,invalid)
        kind=int.from_bytes(wire[14:16],"little")
        n=int.from_bytes(wire[16:18],"little")
        payload=wire[18:-4]
        if len(payload)!=n or n<8 or payload[:7]!=b"\x00"*7:
            self.error(arg,invalid)
        if kind==4 and len(payload[8:])==payload[7] and all(0x20<=b<=0x7e or 0xa0<=b<=0xff for b in payload[8:]):
            ty=Type.STR;method="text"
        elif kind==2 and n==9:
            ty=Type.FLOAT;method="integer"
        else:
            self.error(arg,invalid)
        self.needs_xlrd=True
        data='b"'+''.join(f"\\x{n:02x}" for n in wire)+'"'
        return Value(ty,f"py_xlrd::{method}({data}, {self.location(node)})")

    def vobject_projection(self,node:ast.Attribute,parsed:ast.Call,method:str)->Value:
        invalid="vobject outside bounded synthetic vCard FN grammar"
        if (len(parsed.args)!=1 or parsed.keywords or not isinstance(src:=parsed.args[0],ast.Constant) or type(src.value) is not str):
            self.error(parsed,"vobject readOne requires one positional literal Unicode str")
        wire=src.value
        try:size=len(wire.encode("utf-8"))
        except UnicodeError:self.error(src,invalid)
        if size>2048 or not wire.endswith("\n"):self.error(src,invalid)
        eol="\r\n" if "\r" in wire else "\n"
        if not wire.endswith(eol):self.error(src,invalid)
        lines=wire[:-len(eol)].split(eol)
        if (not 5<=len(lines)<=21 or lines[:3]!=["BEGIN:VCARD","VERSION:3.0","N:;;;;"]
                or not lines[3].startswith("FN:") or lines[-1]!="END:VCARD"):
            self.error(src,invalid)
        folds=lines[4:-1]
        if any(len(line)<2 or line[0] not in " \t" for line in folds):self.error(src,invalid)
        raw=lines[3][3:]+''.join(line[1:] for line in folds)
        if "quoted-printable" in raw.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")):
            self.error(src,invalid)
        ix=count=0
        while ix<len(raw):
            c=raw[ix];ix+=1;count+=1;n=ord(c)
            if (count>256 or not (c=="\t" or 32<=n<=126 or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff) or c in ",;:/@"):
                self.error(src,invalid)
            if c=="\\":
                if ix==len(raw) or raw[ix] not in "\\nN,;":self.error(src,invalid)
                ix+=1
        self.needs_vobject=True
        return Value(Type.STR,f"py_vobject::{method}({rust_string(wire)}, {self.location(node)})")

    def icalendar_projection(self,node:ast.Call,arg:ast.Subscript,walk:ast.Call,parsed:ast.Call,scope:Scope)->Value:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin("str",scope) or self.declared("str")):
            self.error(node,"icalendar SUMMARY requires unshadowed str")
        def literal(n,val):return isinstance(n,ast.Constant) and type(n.value) is type(val) and n.value==val
        if not literal(arg.slice,"SUMMARY") or not literal(arg.value.slice,0):
            self.error(arg,"icalendar requires literal index 0 and SUMMARY key")
        if walk.func.attr!="walk" or len(walk.args)!=1 or walk.keywords or not literal(walk.args[0],"VEVENT"):
            self.error(walk,"icalendar requires immediate walk('VEVENT')")
        if (parsed.func.attr!="from_ical" or len(parsed.args)!=1 or parsed.keywords
                or not isinstance(src:=parsed.args[0],ast.Constant) or type(src.value) not in (str,bytes)):
            self.error(parsed,"icalendar requires Calendar.from_ical(one literal str or UTF8 bytes)")
        try:
            wire=src.value.decode("utf-8") if type(src.value) is bytes else src.value
            size=len(wire.encode("utf-8"))
        except UnicodeError:self.error(src,"icalendar requires strict UTF8 Unicode scalar text")
        invalid="icalendar outside bounded one-event SUMMARY grammar"
        if size>2048 or not wire.endswith("\n"):
            self.error(src,invalid)
        eol="\r\n" if "\r" in wire else "\n"
        if not wire.endswith(eol):self.error(src,invalid)
        lines=wire[:-len(eol)].split(eol)
        if (not 7<=len(lines)<=23 or lines[:2]!=["BEGIN:VCALENDAR","VERSION:2.0"]
                or not lines[2].startswith("PRODID:") or lines[3]!="BEGIN:VEVENT"
                or not lines[4].startswith("SUMMARY:") or lines[-2:]!=["END:VEVENT","END:VCALENDAR"]):
            self.error(src,invalid)
        prod=lines[2][7:]
        if not re.fullmatch(r"[A-Za-z0-9 ._/-]{1,128}",prod) or prod.startswith(" ") or prod.endswith(" "):
            self.error(src,invalid)
        folds=lines[5:-2]
        if any(len(line)<2 or line[0] not in " \t" for line in folds):self.error(src,invalid)
        raw=lines[4][8:]+''.join(line[1:] for line in folds)
        ix=count=0
        while ix<len(raw):
            c=raw[ix];ix+=1;count+=1;n=ord(c)
            if (count>256 or not (c=="\t" or 32<=n<=126 or 0xa0<=n<=0xd7ff or 0xe000<=n<=0xfffd or 0x10000<=n<=0x10ffff) or c in ",;"):
                self.error(src,invalid)
            if c=="\\":
                if ix==len(raw) or raw[ix] not in "\\nN,;":self.error(src,invalid)
                ix+=1
        self.needs_icalendar=True
        return Value(Type.STR,f"py_icalendar::summary({rust_string(wire)}, {self.location(node)})")

    def treelib_tree(self,node:ast.AST,scope:Scope)->bool:
        return isinstance(node,ast.Name) and node.id in scope.variables and scope.variables[node.id].kind==Type.TREELIB_TREE
    def treelib_literal(self,node:ast.AST)->str:
        if not isinstance(node,ast.Constant) or type(node.value) is not str or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}",node.value) is None:
            self.error(node,"treelib requires an ASCII literal tag/identifier [A-Za-z][A-Za-z0-9_]{0,31}")
        return rust_string(node.value)

    def rustworkx_graph(self,node:ast.AST,scope:Scope)->bool:
        return isinstance(node,ast.Name) and node.id in scope.variables and scope.variables[node.id].kind==Type.RUSTWORKX_GRAPH
    def rustworkx_payload(self,node:ast.AST)->str:
        if isinstance(node,ast.Constant) and node.value is None:return "None"
        if not isinstance(node,ast.Constant) or type(node.value) is not str or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}",node.value) is None:
            self.error(node,"rustworkx requires literal None or bounded ASCII node payload")
        return f"Some({rust_string(node.value)})"
    def rustworkx_index(self,node:ast.AST,scope:Scope)->str:
        if isinstance(node,ast.Name):
            return self.require(self.expr(node,scope),Type.INT,node)
        n=self.cssselect2_index(node,INT_MIN,INT_MAX,"rustworkx endpoint")
        return "i128::MIN" if n==INT_MIN else f"{n}_i128"

    def networkx_name(self,node:ast.AST)->str:
        if not isinstance(node,ast.Constant) or type(node.value) is not str or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}",node.value) is None:
            self.error(node,"networkx requires an ASCII literal node name [A-Za-z][A-Za-z0-9_]{0,31}")
        return rust_string(node.value)

    def networkx_graph(self,node:ast.AST,scope:Scope)->bool:
        return isinstance(node,ast.Name) and node.id in scope.variables and scope.variables[node.id].kind==Type.NETWORKX_GRAPH

    def opt_einsum_result(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("opt_einsum","contract")
    def opt_einsum_projection(self,inner:ast.Call)->str:
        invalid="opt_einsum requires contract('i,i->',np.array(literal integral float64 list,dtype=np.float64),same)"
        if (len(inner.args)!=3 or inner.keywords or not isinstance(pattern:=inner.args[0],ast.Constant)
                or type(pattern.value) is not str or pattern.value!="i,i->"):
            self.error(inner,invalid)
        arrays=[]
        for ctor in inner.args[1:]:
            if (not isinstance(ctor,ast.Call) or self.module_member(ctor.func)!=("numpy","array")
                    or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                    or not isinstance(ctor.keywords[0].value,ast.Attribute) or self.module_member(ctor.keywords[0].value)!=("numpy","float64")
                    or not isinstance(src:=ctor.args[0],ast.List) or len(src.elts)>256):
                self.error(ctor,invalid)
            values=[]
            for item in src.elts:
                literal=item;negative=False
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    negative=isinstance(item.op,ast.USub);literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                    self.error(item,invalid)
                n=-literal.value if negative else literal.value
                if not n.is_integer() or not -1000000<=n<=1000000:self.error(item,invalid)
                values.append(f"{n!r}_f64")
            arrays.append(values)
        a,b=arrays
        if len(a)!=len(b):self.error(inner,"opt_einsum dot requires equal literal lengths0..256")
        self.needs_opt_einsum=True
        return f"py_opt_einsum::dot(&[{', '.join(a)}], &[{', '.join(b)}], {self.location(inner)})"

    def einops_result(self,node:ast.AST,scope:Scope)->bool:
        return (isinstance(node,ast.Call) and self.module_member(node.func)==("einops","rearrange")) or (
                isinstance(node,ast.Name) and node.id in scope.variables and scope.variables[node.id].kind==Type.EINOPS_MATRIX)
    def einops_index(self,node:ast.AST,shape:bool=False)->int:
        n=self.cssselect2_index(node,-16,15,"einops matrix")
        if shape and n not in (0,1,-1,-2):self.error(node,"einops shape index must be 0/1/-1/-2")
        return n
    def einops_input(self,ctor:ast.AST)->tuple[list[str],int,int]:
        invalid="einops requires np.array(literal rectangular H×W signed64 integer list,dtype=np.int64)"
        if (not isinstance(ctor,ast.Call) or self.module_member(ctor.func)!=("numpy","array")
                or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                or not isinstance(ctor.keywords[0].value,ast.Attribute)
                or self.module_member(ctor.keywords[0].value)!=("numpy","int64")
                or not isinstance(src:=ctor.args[0],ast.List) or not 1<=len(src.elts)<=16):
            self.error(ctor,invalid)
        cols=None;values=[]
        for row in src.elts:
            if not isinstance(row,ast.List) or not 1<=len(row.elts)<=16:self.error(row,invalid)
            if cols is None:cols=len(row.elts)
            if len(row.elts)!=cols:self.error(row,invalid)
            for cell in row.elts:
                literal=cell;sign=1
                if isinstance(cell,ast.UnaryOp) and isinstance(cell.op,(ast.UAdd,ast.USub)):
                    sign=-1 if isinstance(cell.op,ast.USub) else 1;literal=cell.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not int:self.error(cell,invalid)
                n=sign*literal.value
                if not -(1<<63)<=n<(1<<63):self.error(cell,invalid)
                values.append("i64::MIN" if n==-(1<<63) else f"{n}_i64")
        return values,len(src.elts),cols

    def cv2_result(self,node:ast.AST,scope:Scope)->bool:
        return (isinstance(node,ast.Call) and self.module_member(node.func)==("cv2","cvtColor")) or (
                isinstance(node,ast.Name) and node.id in scope.variables and scope.variables[node.id].kind==Type.CV2_RGB)
    def cv2_index(self,node:ast.AST,shape:bool=False)->int:
        n=node;sign=1
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            sign=-1 if isinstance(node.op,ast.USub) else 1;n=node.operand
        if not isinstance(n,ast.Constant) or type(n.value) is not int or not -16<=sign*n.value<=15:
            self.error(node,"cv2 index requires signed literal -16..15")
        idx=sign*n.value
        if shape and idx not in (0,1,2,-1,-2,-3):self.error(node,"cv2 shape index must be 0/1/2/-1/-2/-3")
        return idx
    def cv2_input(self,ctor:ast.AST)->tuple[list[str],int,int]:
        invalid="cv2 requires np.array(literal rectangular H×W×3 uint8 BGR,dtype=np.uint8)"
        if (not isinstance(ctor,ast.Call) or self.module_member(ctor.func)!=("numpy","array")
                or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                or not isinstance(ctor.keywords[0].value,ast.Attribute)
                or self.module_member(ctor.keywords[0].value)!=("numpy","uint8")
                or not isinstance(src:=ctor.args[0],ast.List) or not 1<=len(src.elts)<=16):
            self.error(ctor,invalid)
        cols=None;values=[]
        for row in src.elts:
            if not isinstance(row,ast.List) or not 1<=len(row.elts)<=16:self.error(row,invalid)
            if cols is None:cols=len(row.elts)
            if len(row.elts)!=cols:self.error(row,invalid)
            for pixel in row.elts:
                if not isinstance(pixel,ast.List) or len(pixel.elts)!=3:self.error(pixel,invalid)
                for cell in pixel.elts:
                    if not isinstance(cell,ast.Constant) or type(cell.value) is not int or not 0<=cell.value<=255:self.error(cell,invalid)
                    values.append(f"{cell.value}_u8")
        return values,len(src.elts),cols

    def skimage_result(self,node:ast.AST,scope:Scope)->bool:
        return (isinstance(node,ast.Call) and self.module_member(node.func)==("skimage","rgb2gray")) or (
                isinstance(node,ast.Name) and node.id in scope.variables and scope.variables[node.id].kind==Type.SKIMAGE_GRAY)

    def skimage_index(self,node:ast.AST,shape:bool=False)->int:
        n=node;sign=1
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            sign=-1 if isinstance(node.op,ast.USub) else 1;n=node.operand
        if not isinstance(n,ast.Constant) or type(n.value) is not int or not -16<=sign*n.value<=15:
            self.error(node,"skimage index requires signed literal -16..15")
        idx=sign*n.value
        if shape and idx not in (0,1,-1,-2):self.error(node,"skimage shape index must be 0/1/-1/-2")
        return idx

    def skimage_input(self,ctor:ast.AST)->tuple[list[str],int,int]:
        invalid="skimage requires np.array(literal rectangular H×W×3 normal finite float64 RGB,dtype=np.float64)"
        if (not isinstance(ctor,ast.Call) or self.module_member(ctor.func)!=("numpy","array")
                or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                or not isinstance(ctor.keywords[0].value,ast.Attribute)
                or self.module_member(ctor.keywords[0].value)!=("numpy","float64")
                or not isinstance(src:=ctor.args[0],ast.List) or not 1<=len(src.elts)<=16):
            self.error(ctor,invalid)
        cols=None;values=[]
        for row in src.elts:
            if not isinstance(row,ast.List) or not 1<=len(row.elts)<=16:
                self.error(row,invalid)
            if cols is None:cols=len(row.elts)
            if len(row.elts)!=cols:self.error(row,invalid)
            for pixel in row.elts:
                if not isinstance(pixel,ast.List) or len(pixel.elts)!=3:self.error(pixel,invalid)
                for cell in pixel.elts:
                    literal=cell;negative=False
                    if isinstance(cell,ast.UnaryOp) and isinstance(cell.op,(ast.UAdd,ast.USub)):
                        negative=isinstance(cell.op,ast.USub);literal=cell.operand
                    if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                        self.error(cell,invalid)
                    n=-literal.value if negative else literal.value
                    if n!=0.0 and not 2.2250738585072014e-308<=n<=1.0:self.error(cell,invalid)
                    values.append(f"{n!r}_f64")
        return values,len(src.elts),cols

    def statsmodels_input(self,node:ast.AST,weights:bool)->list[str]:
        invalid="statsmodels requires bounded literal integral-valued float64 data and positive weights"
        src=node
        if isinstance(node,ast.Call):
            if (self.module_member(node.func)!=("numpy","array")
                    or len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="dtype"
                    or not isinstance(node.keywords[0].value,ast.Attribute)
                    or self.module_member(node.keywords[0].value)!=("numpy","float64")):
                self.error(node,invalid)
            src=node.args[0]
        if not isinstance(src,ast.List) or not 1<=len(src.elts)<=256:
            self.error(src,invalid)
        values=[]
        for item in src.elts:
            literal=item;negative=False
            if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                negative=isinstance(item.op,ast.USub);literal=item.operand
            if (not isinstance(literal,ast.Constant) or type(literal.value) is not float
                    or not math.isfinite(literal.value) or not literal.value.is_integer()):
                self.error(item,invalid)
            n=-literal.value if negative else literal.value
            if not (1 if weights else -1000000)<=n<=1000000:self.error(item,invalid)
            values.append(f"{n!r}_f64")
        return values

    def sklearn_chain(self,node:ast.AST)->bool:
        return (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
                and isinstance(fit:=node.func.value,ast.Call) and isinstance(fit.func,ast.Attribute)
                and isinstance(ctor:=fit.func.value,ast.Call)
                and self.module_member(ctor.func)==("sklearn","StandardScaler"))

    def sklearn_result(self,node:ast.AST,scope:Scope)->bool:
        return self.sklearn_chain(node) or (isinstance(node,ast.Name) and node.id in scope.variables
                and scope.variables[node.id].kind==Type.SKLEARN_MATRIX)

    def sklearn_index(self,node:ast.AST,shape:bool=False)->int:
        n=node;sign=1
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            sign=-1 if isinstance(node.op,ast.USub) else 1;n=node.operand
        if not isinstance(n,ast.Constant) or type(n.value) is not int or not -16<=sign*n.value<=15:
            self.error(node,"sklearn index requires signed literal -16..15")
        idx=sign*n.value
        if shape and idx not in (0,1,-1,-2):self.error(node,"sklearn shape index must be 0/1/-1/-2")
        return idx

    def sklearn_input(self,ctor:ast.AST)->tuple[list[str],int,int]:
        invalid="sklearn requires np.array(literal rectangular finite integer-valued float64 matrix,dtype=np.float64)"
        if (not isinstance(ctor,ast.Call) or self.module_member(ctor.func)!=("numpy","array")
                or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                or not isinstance(ctor.keywords[0].value,ast.Attribute)
                or self.module_member(ctor.keywords[0].value)!=("numpy","float64")
                or not isinstance(src:=ctor.args[0],ast.List) or not 1<=len(src.elts)<=16):
            self.error(ctor,invalid)
        cols=None;values=[]
        for row in src.elts:
            if not isinstance(row,ast.List) or not 1<=len(row.elts)<=8:
                self.error(row,invalid)
            if cols is None:cols=len(row.elts)
            if len(row.elts)!=cols:self.error(row,invalid)
            for cell in row.elts:
                literal=cell;negative=False
                if isinstance(cell,ast.UnaryOp) and isinstance(cell.op,(ast.UAdd,ast.USub)):
                    negative=isinstance(cell.op,ast.USub);literal=cell.operand
                if (not isinstance(literal,ast.Constant) or type(literal.value) is not float
                        or not math.isfinite(literal.value) or not literal.value.is_integer()
                        or abs(literal.value)>1000000):
                    self.error(cell,invalid)
                n=-literal.value if negative else literal.value
                values.append(f"{n!r}_f64")
        return values,len(src.elts),cols

    def scipy_expit(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("scipy","expit")

    def scipy_wire(self,node:ast.Call)->str:
        invalid="scipy requires immediate special.expit(numpy.array(literal finite f64 list,dtype=numpy.float64))"
        if (len(node.args)!=1 or node.keywords or not isinstance(ctor:=node.args[0],ast.Call)
                or self.module_member(ctor.func)!=("numpy","array")
                or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                or not isinstance(ctor.keywords[0].value,ast.Attribute)
                or self.module_member(ctor.keywords[0].value)!=("numpy","float64")
                or not isinstance(src:=ctor.args[0],ast.List) or len(src.elts)>256):
            self.error(node,invalid)
        values=[]
        for item in src.elts:
            literal=item;negative=False
            if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                negative=isinstance(item.op,ast.USub);literal=item.operand
            if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                self.error(item,invalid)
            n=-literal.value if negative else literal.value
            values.append(f"{n!r}_f64")
        self.needs_scipy=True
        return f"py_scipy::expit(&[{', '.join(values)}], {self.location(node)})"

    def scipy_index(self,node:ast.AST,shape:bool=False)->int:
        n=node;sign=1
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            sign=-1 if isinstance(node.op,ast.USub) else 1;n=node.operand
        if not isinstance(n,ast.Constant) or type(n.value) is not int or not INT_MIN<=sign*n.value<=INT_MAX:
            self.error(node,"scipy projection index requires signed literal int128")
        i=sign*n.value
        if shape and i not in (0,-1):self.error(node,"scipy shape index must be 0 or -1")
        return i

    def scipy_builtin(self,node:ast.AST,scope:Scope,name:str)->None:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin(name,scope) or self.declared(name)):
            self.error(node,"scipy projections require unshadowed float/len builtins")

    def duckdb_chain(self,node:ast.AST)->bool:
        return (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
                and isinstance(executed:=node.func.value,ast.Call) and isinstance(executed.func,ast.Attribute)
                and isinstance(conn:=executed.func.value,ast.Call)
                and self.module_member(conn.func)==("duckdb","connect"))

    def numexpr_call(self,node:ast.AST)->bool:
        return isinstance(node,ast.Call) and self.module_member(node.func)==("numexpr","evaluate")

    def numexpr_wire(self,node:ast.Call)->str:
        invalid="numexpr requires evaluate('a + b',local_dict={'a':numpy.array(literal finite f64 list,dtype=numpy.float64),'b':same})"
        if (len(node.args)!=1 or not isinstance(expr:=node.args[0],ast.Constant) or type(expr.value) is not str
                or expr.value!="a + b" or len(node.keywords)!=1 or node.keywords[0].arg!="local_dict"
                or not isinstance(mapping:=node.keywords[0].value,ast.Dict) or len(mapping.keys)!=2):
            self.error(node,invalid)
        arrays={}
        for key,ctor in zip(mapping.keys,mapping.values):
            if (not isinstance(key,ast.Constant) or type(key.value) is not str or key.value not in ("a","b")
                    or key.value in arrays or not isinstance(ctor,ast.Call)
                    or self.module_member(ctor.func)!=("numpy","array")
                    or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                    or not isinstance(ctor.keywords[0].value,ast.Attribute)
                    or self.module_member(ctor.keywords[0].value)!=("numpy","float64")
                    or not isinstance(src:=ctor.args[0],ast.List) or len(src.elts)>256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                literal=item;negative=False
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    negative=isinstance(item.op,ast.USub);literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                    self.error(item,invalid)
                n=-literal.value if negative else literal.value
                values.append(f"{n!r}_f64")
            arrays[key.value]=values
        if set(arrays)!={"a","b"} or len(arrays["a"])!=len(arrays["b"]):self.error(node,invalid)
        self.needs_numexpr=True
        a,b=arrays["a"],arrays["b"]
        return f"py_numexpr::evaluate({rust_string(expr.value)}, &[{', '.join(a)}], &[{', '.join(b)}], {self.location(node)})"

    def numexpr_index(self,node:ast.AST,shape:bool=False)->int:
        n=node;sign=1
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            sign=-1 if isinstance(node.op,ast.USub) else 1;n=node.operand
        if not isinstance(n,ast.Constant) or type(n.value) is not int or not INT_MIN<=sign*n.value<=INT_MAX:
            self.error(node,"numexpr projection index requires signed literal int128")
        i=sign*n.value
        if shape and i not in (0,-1):self.error(node,"numexpr shape index must be 0 or -1")
        return i

    def numexpr_builtin(self,node:ast.AST,scope:Scope,name:str)->None:
        if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                or "__builtins__" in scope.builtin_stores
                or self.shadowed_builtin(name,scope) or self.declared(name)):
            self.error(node,"numexpr projections require unshadowed float/len builtins")

    def call(self, node: ast.Call, scope: Scope) -> Value:
        if (isinstance(node.func,ast.Name) and node.func.id=="float" and len(node.args)==1
                and self.opt_einsum_result(node.args[0])):
            if (node.keywords or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin("float",scope) or self.declared("float")):
                self.error(node,"opt_einsum requires unshadowed float(contract(...))")
            return Value(Type.FLOAT,self.opt_einsum_projection(node.args[0]))
        if (isinstance(node.func,ast.Attribute) and node.func.attr=="item" and self.opt_einsum_result(node.func.value)):
            if node.args or node.keywords:self.error(node,"opt_einsum requires zero-argument scalar item()")
            return Value(Type.FLOAT,self.opt_einsum_projection(node.func.value))
        if (isinstance(node.func,ast.Name) and node.func.id in ("int","len") and len(node.args)==1 and not node.keywords
                and (self.einops_result(node.args[0],scope) or
                     (isinstance(arg:=node.args[0],ast.Subscript) and self.einops_result(arg.value,scope)))):
            name=node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name,scope) or self.declared(name)):
                self.error(node,"einops projections require unshadowed len/int builtins")
            arg=node.args[0]
            if name=="len" and self.einops_result(arg,scope):
                obj=self.require(self.expr(arg,scope),Type.EINOPS_MATRIX,arg)
                return Value(Type.INT,f"({obj}).len()")
            if (name=="int" and isinstance(arg,ast.Subscript) and self.einops_result(arg.value,scope)
                    and isinstance(arg.slice,ast.Tuple) and len(arg.slice.elts)==2):
                row,col=(self.einops_index(n) for n in arg.slice.elts)
                obj=self.require(self.expr(arg.value,scope),Type.EINOPS_MATRIX,arg.value)
                return Value(Type.INT,f"({obj}).at({row}_i128, {col}_i128, {self.location(arg)})")
            self.error(node,"einops supports len(matrix), shape[axis], and int(matrix[row,col]) only")
        if (isinstance(node.func,ast.Attribute) and node.func.attr=="item"
                and isinstance(mean:=node.func.value,ast.Call) and isinstance(mean.func,ast.Attribute)
                and mean.func.attr=="mean" and isinstance(ctor:=mean.func.value,ast.Call)
                and self.module_member(ctor.func)==("xarray","DataArray")):
            invalid="xarray requires immediate DataArray(literal finite integral float64 list,dims=[literal name]).mean(dim=same).item()"
            if (node.args or node.keywords or mean.args or len(mean.keywords)!=1 or mean.keywords[0].arg!="dim"
                    or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dims"
                    or not isinstance(dims:=ctor.keywords[0].value,ast.List) or len(dims.elts)!=1
                    or not isinstance(dim:=dims.elts[0],ast.Constant) or type(dim.value) is not str
                    or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}",dim.value) is None
                    or not isinstance(axis:=mean.keywords[0].value,ast.Constant) or type(axis.value) is not str or axis.value!=dim.value
                    or not isinstance(src:=ctor.args[0],ast.List) or not 1<=len(src.elts)<=256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                literal=item;negative=False
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    negative=isinstance(item.op,ast.USub);literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                    self.error(item,invalid)
                n=-literal.value if negative else literal.value
                if not n.is_integer() or not -1000000<=n<=1000000:self.error(item,invalid)
                values.append(f"{int(n)}_i64")
            self.needs_xarray=True
            return Value(Type.FLOAT,f"py_xarray::mean(&[{', '.join(values)}], {self.location(node)})")
        if isinstance(node.func,ast.Attribute) and self.treelib_tree(node.func.value,scope):
            method=node.func.attr
            if scope.signature is not None:self.error(node,"treelib named tree calls require module scope")
            obj=self.require(self.expr(node.func.value,scope),Type.TREELIB_TREE,node.func.value)
            if method=="children" and len(node.args)==1 and not node.keywords:
                arg=self.treelib_literal(node.args[0])
                return Value(Type.TREELIB_CHILDREN,f"({obj}).children({arg}, {self.location(node)})")
            if (method!="create_node" or node not in self.treelib_mutators or len(node.args)!=2 or len(node.keywords)>1):
                self.error(node,"treelib requires direct top-level create_node or children(literal identifier)")
            self.treelib_mutation_count+=1
            if self.treelib_mutation_count>256:self.error(node,"treelib allows at most 256 create_node calls")
            tag,ident=(self.treelib_literal(n) for n in node.args)
            parent="None"
            if node.keywords:
                kw=node.keywords[0]
                if kw.arg!="parent":self.error(kw,"treelib accepts only parent=literal identifier or None")
                if not (isinstance(kw.value,ast.Constant) and kw.value.value is None):
                    parent=f"Some({self.treelib_literal(kw.value)})"
            return Value(Type.TREELIB_NODE,f"({obj}).create_node({tag}, {ident}, {parent}, {self.location(node)})")
        if isinstance(node.func,ast.Attribute) and self.rustworkx_graph(node.func.value,scope):
            method=node.func.attr
            if scope.signature is not None or node.keywords:
                self.error(node,"rustworkx named graph calls require module scope and no keywords")
            obj=self.require(self.expr(node.func.value,scope),Type.RUSTWORKX_GRAPH,node.func.value)
            if method=="num_edges" and not node.args:
                return Value(Type.INT,f"({obj}).num_edges()")
            if method not in ("add_node","add_edge") or node not in self.rustworkx_mutators:
                self.error(node,"rustworkx requires direct top-level mutation or num_edges()")
            self.rustworkx_mutation_count+=1
            if self.rustworkx_mutation_count>512:self.error(node,"rustworkx allows at most 512 top-level mutation calls")
            if method=="add_node" and len(node.args)==1:
                return Value(Type.INT,f"({obj}).add_node({self.rustworkx_payload(node.args[0])}, {self.location(node)})")
            if (method=="add_edge" and len(node.args)==3 and isinstance(node.args[2],ast.Constant) and node.args[2].value is None):
                a,b=(self.rustworkx_index(arg,scope) for arg in node.args[:2])
                return Value(Type.INT,f"({obj}).add_edge({a}, {b}, {self.location(node)})")
            self.error(node,"rustworkx requires add_node(literal payload) or add_edge(two indices, None)")
        if (isinstance(node.func,ast.Attribute) and node.func.attr=="degree"
                and isinstance(ring:=node.func.value,ast.Call) and isinstance(ring.func,ast.Attribute)
                and ring.func.attr=="Ring" and self.module_member(ring.func.value)==("igraph","Graph")):
            invalid="igraph requires immediate Graph.Ring(literal int 3..256).degree() with default options"
            if node.args or node.keywords or len(ring.args)!=1 or ring.keywords:
                self.error(node,invalid)
            n=ring.args[0]
            if not isinstance(n,ast.Constant) or type(n.value) is not int or not 3<=n.value<=256:
                self.error(n,invalid)
            self.needs_igraph=True
            return Value(Type.INT_LIST,f"py_igraph::ring_degree({n.value}_usize, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="list" and len(node.args)==1 and not node.keywords
                and isinstance(inner:=node.args[0],ast.Call) and isinstance(inner.func,ast.Attribute)
                and inner.func.attr=="neighbors" and self.networkx_graph(inner.func.value,scope)):
            if (scope.signature is not None or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin("list",scope) or self.declared("list")
                    or len(inner.args)!=1 or inner.keywords):
                self.error(node,"networkx requires unshadowed list(named_graph.neighbors(one literal node))")
            name=self.networkx_name(inner.args[0])
            obj=self.require(self.expr(inner.func.value,scope),Type.NETWORKX_GRAPH,inner.func.value)
            return Value(Type.NETWORKX_NEIGHBORS,f"({obj}).neighbors({name}, {self.location(inner)})")
        if isinstance(node.func,ast.Attribute) and self.networkx_graph(node.func.value,scope):
            if (node.func.attr!="add_edge" or node not in self.networkx_edges or scope.signature is not None
                    or len(node.args)!=2 or node.keywords):
                self.error(node,"networkx Graph supports standalone top-level add_edge and immediate list(neighbors) only")
            self.networkx_edge_count+=1
            if self.networkx_edge_count>256:self.error(node,"networkx allows at most 256 top-level edge calls")
            a,b=(self.networkx_name(arg) for arg in node.args)
            obj=self.require(self.expr(node.func.value,scope),Type.NETWORKX_GRAPH,node.func.value)
            return Value(Type.NONE,f"({obj}).add_edge({a}, {b}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id in ("int","len") and len(node.args)==1 and not node.keywords
                and (self.cv2_result(node.args[0],scope) or
                     (isinstance(arg:=node.args[0],ast.Subscript) and self.cv2_result(arg.value,scope)))):
            name=node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name,scope) or self.declared(name)):
                self.error(node,"cv2 projections require unshadowed len/int builtins")
            arg=node.args[0]
            if name=="len" and self.cv2_result(arg,scope):
                obj=self.require(self.expr(arg,scope),Type.CV2_RGB,arg)
                return Value(Type.INT,f"({obj}).len()")
            if (name=="int" and isinstance(arg,ast.Subscript) and self.cv2_result(arg.value,scope)
                    and isinstance(arg.slice,ast.Tuple) and len(arg.slice.elts)==3):
                row,col,channel=(self.cv2_index(n) for n in arg.slice.elts)
                obj=self.require(self.expr(arg.value,scope),Type.CV2_RGB,arg.value)
                return Value(Type.INT,f"({obj}).at({row}_i128, {col}_i128, {channel}_i128, {self.location(arg)})")
            self.error(node,"cv2 supports len(rgb), shape[axis], and int(rgb[row,col,channel]) only")
        if (isinstance(node.func,ast.Name) and node.func.id in ("float","len") and len(node.args)==1 and not node.keywords
                and (self.skimage_result(node.args[0],scope) or
                     (isinstance(arg:=node.args[0],ast.Subscript) and self.skimage_result(arg.value,scope)))):
            name=node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name,scope) or self.declared(name)):
                self.error(node,"skimage projections require unshadowed len/float builtins")
            arg=node.args[0]
            if name=="len" and self.skimage_result(arg,scope):
                obj=self.require(self.expr(arg,scope),Type.SKIMAGE_GRAY,arg)
                return Value(Type.INT,f"({obj}).len()")
            if (name=="float" and isinstance(arg,ast.Subscript) and self.skimage_result(arg.value,scope)
                    and isinstance(arg.slice,ast.Tuple) and len(arg.slice.elts)==2):
                row,col=(self.skimage_index(n) for n in arg.slice.elts)
                obj=self.require(self.expr(arg.value,scope),Type.SKIMAGE_GRAY,arg.value)
                return Value(Type.FLOAT,f"({obj}).at({row}_i128, {col}_i128, {self.location(arg)})")
            self.error(node,"skimage supports len(gray), shape[axis], and float(gray[row,col]) only")
        if (isinstance(node.func,ast.Name) and node.func.id in ("float","len") and len(node.args)==1 and not node.keywords
                and (self.sklearn_result(node.args[0],scope) or
                     (isinstance(arg:=node.args[0],ast.Subscript) and self.sklearn_result(arg.value,scope)))):
            name=node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name,scope) or self.declared(name)):
                self.error(node,"sklearn projections require unshadowed len/float builtins")
            arg=node.args[0]
            if name=="len" and self.sklearn_result(arg,scope):
                obj=self.require(self.expr(arg,scope),Type.SKLEARN_MATRIX,arg)
                return Value(Type.INT,f"({obj}).len()")
            if (name=="float" and isinstance(arg,ast.Subscript) and self.sklearn_result(arg.value,scope)
                    and isinstance(arg.slice,ast.Tuple) and len(arg.slice.elts)==2):
                row,col=(self.sklearn_index(n) for n in arg.slice.elts)
                obj=self.require(self.expr(arg.value,scope),Type.SKLEARN_MATRIX,arg.value)
                return Value(Type.FLOAT,f"({obj}).at({row}_i128, {col}_i128, {self.location(arg)})")
            self.error(node,"sklearn supports len(matrix), shape[axis], and float(matrix[row,col]) only")
        if self.sklearn_chain(node):
            fit=node.func.value;ctor=fit.func.value
            if (node.func.attr!="transform" or len(node.args)!=1 or node.keywords
                    or fit.func.attr!="fit" or len(fit.args)!=1 or fit.keywords or ctor.args or ctor.keywords):
                self.error(node,"sklearn requires default StandardScaler().fit(literal matrix).transform(literal matrix)")
            train,r,c=self.sklearn_input(fit.args[0]);test,t,d=self.sklearn_input(node.args[0])
            if c!=d:self.error(node,"sklearn fit and transform matrix column counts must match")
            self.needs_sklearn=True
            return Value(Type.SKLEARN_MATRIX,f"py_sklearn::transform(&[{', '.join(train)}], {r}_usize, {c}_usize, &[{', '.join(test)}], {t}_usize, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.numexpr_call(node.args[0])):
            self.numexpr_builtin(node,scope,"len")
            return Value(Type.INT,f"({self.numexpr_wire(node.args[0])}).len()")
        if (isinstance(node.func,ast.Name) and node.func.id=="float" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Subscript) and self.numexpr_call(arg.value)):
            self.numexpr_builtin(node,scope,"float")
            wire=self.numexpr_wire(arg.value);idx=self.numexpr_index(arg.slice)
            lit="i128::MIN" if idx==INT_MIN else f"{idx}_i128"
            return Value(Type.FLOAT,f"({wire}).at({lit}, {self.location(arg)})")
        if self.duckdb_chain(node):
            invalid="duckdb requires immediate connect(':memory:').execute('SELECT ?', [literal signed64 int]).fetchall()"
            executed=node.func.value;conn=executed.func.value
            if (node.func.attr!="fetchall" or node.args or node.keywords
                    or executed.func.attr!="execute" or len(executed.args)!=2 or executed.keywords
                    or len(conn.args)!=1 or conn.keywords
                    or not isinstance(db:=conn.args[0],ast.Constant) or type(db.value) is not str or db.value!=":memory:"
                    or not isinstance(sql:=executed.args[0],ast.Constant) or type(sql.value) is not str or sql.value!="SELECT ?"
                    or not isinstance(params:=executed.args[1],ast.List) or len(params.elts)!=1):
                self.error(node,invalid)
            item=params.elts[0];literal=item;sign=1
            if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                sign=-1 if isinstance(item.op,ast.USub) else 1;literal=item.operand
            if not isinstance(literal,ast.Constant) or type(literal.value) is not int:self.error(item,invalid)
            n=sign*literal.value
            if not -(1<<63)<=n<(1<<63):self.error(item,invalid)
            self.needs_duckdb=True
            return Value(Type.DUCKDB_ROWS,f"py_duckdb::select({rust_string(db.value)}, {rust_string(sql.value)}, {n}_i128, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.scipy_expit(node.args[0])):
            self.scipy_builtin(node,scope,"len")
            return Value(Type.INT,f"({self.scipy_wire(node.args[0])}).len()")
        if (isinstance(node.func,ast.Name) and node.func.id=="float" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Subscript) and self.scipy_expit(arg.value)):
            self.scipy_builtin(node,scope,"float")
            wire=self.scipy_wire(arg.value);idx=self.scipy_index(arg.slice)
            lit="i128::MIN" if idx==INT_MIN else f"{idx}_i128"
            return Value(Type.FLOAT,f"({wire}).at({lit}, {self.location(arg)})")
        if (isinstance(node.func,ast.Attribute) and node.func.attr=="parse"
                and isinstance(construct:=node.func.value,ast.Call)
                and self.module_member(construct.func)==("parsy","string")):
            invalid="parsy requires immediate string(literal).parse(literal) with exact whole match"
            if any(len(call.args)!=1 or call.keywords or not isinstance(call.args[0],ast.Constant)
                    or type(call.args[0].value) is not str for call in (construct,node)):
                self.error(node,invalid)
            literal,source=(construct.args[0].value,node.args[0].value)
            if any(any(0xd800<=ord(c)<=0xdfff for c in s) or len(s.encode('utf-8'))>256 for s in (literal,source)):
                self.error(node,invalid)
            if literal!=source:self.error(node,invalid)
            self.needs_parsy=True
            return Value(Type.STR,f"py_parsy::parse({rust_string(literal)}, {rust_string(source)}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.pyparsing_result(node.args[0])):
            if (self.shadowed_builtin("len",scope) or self.declared("len") or self.declared("__builtins__")
                    or "__builtins__" in self.main_builtin_stores or "__builtins__" in scope.builtin_stores):
                self.error(node,"pyparsing result count requires unshadowed len")
            source,all_=self.pyparsing_literal(node.args[0])
            return Value(Type.INT,f"py_pyparsing::count({source}, {str(all_).lower()}, {self.location(node)})")
        if (isinstance(node.func,ast.Attribute) and node.func.attr=="pretty"
                and isinstance(parsed:=node.func.value,ast.Call)
                and isinstance(parsed.func,ast.Attribute) and parsed.func.attr=="parse"
                and isinstance(construct:=parsed.func.value,ast.Call)
                and self.module_member(construct.func)==("lark","Lark")):
            invalid="lark requires immediate fixed Lark(grammar,parser='lalr').parse(literal).pretty()"
            if (node.args or node.keywords or len(parsed.args)!=1 or parsed.keywords
                    or len(construct.args)!=1 or len(construct.keywords)!=1
                    or construct.keywords[0].arg!="parser"
                    or not isinstance(construct.keywords[0].value,ast.Constant)
                    or construct.keywords[0].value.value!="lalr"):
                self.error(node,invalid)
            grammar=construct.args[0]
            if not isinstance(grammar,ast.Constant) or type(grammar.value) is not str or grammar.value!='start: sum\n?sum: sum "+" product -> add\n    | sum "-" product -> sub\n    | product\n?product: product "*" atom -> mul\n        | product "/" atom -> div\n        | atom\n?atom: NUMBER -> number\n     | "(" sum ")"\nNUMBER: /[0-9]+/\n%ignore /[ \\t]+/\n':
                self.error(grammar,invalid)
            source=parsed.args[0]
            if not isinstance(source,ast.Constant) or type(source.value) is not str:
                self.error(source,invalid)
            expression=source.value
            invalid="lark outside bounded fixed arithmetic grammar"
            if not expression.isascii() or len(expression)>1024:
                self.error(source,invalid)
            i=numbers=tokens=depth=0
            expect_atom=True
            while i<len(expression):
                c=expression[i];i+=1
                if c in " \t":continue
                tokens+=1
                if tokens>256:self.error(source,invalid)
                if "0"<=c<="9":
                    if not expect_atom:self.error(source,invalid)
                    begin=i-1
                    while i<len(expression) and "0"<=expression[i]<="9":i+=1
                    numbers+=1
                    if numbers>64 or i-begin>16:self.error(source,invalid)
                    expect_atom=False
                elif c=="(":
                    depth+=1
                    if not expect_atom or depth>16:self.error(source,invalid)
                elif c==")":
                    if expect_atom or depth==0:self.error(source,invalid)
                    depth-=1
                elif c in "+-*/":
                    if expect_atom:self.error(source,invalid)
                    expect_atom=True
                else:self.error(source,invalid)
            if expect_atom or depth or not numbers:self.error(source,invalid)
            self.needs_lark=True
            return Value(Type.STR,f"py_lark::pretty({rust_string(expression)}, {self.location(node)})")
        if (isinstance(node.func,ast.Attribute) and isinstance(parsed:=node.func.value,ast.Call)
                and self.module_member(parsed.func)==("sqlglot","parse_one")):
            invalid="sqlglot requires immediate parse_one(literal simple SELECT column FROM table).sql()"
            if (node.func.attr!="sql" or node.args or node.keywords or len(parsed.args)!=1 or parsed.keywords
                    or not isinstance(src:=parsed.args[0],ast.Constant) or type(src.value) is not str):
                self.error(node,invalid)
            s=src.value
            if (not s.isascii() or not 1<=len(s)<=512
                    or re.fullmatch(r"[ \t\r\n]*SELECT[ \t\r\n]+(?:[A-Z]|col_[A-Z0-9_]{1,28}|id|name|age|price)[ \t\r\n]+FROM[ \t\r\n]+(?:[A-Z]|tbl_[A-Z0-9_]{1,28}|users|customers|orders|items)[ \t\r\n]*;?[ \t\r\n]*",s,re.ASCII|re.IGNORECASE) is None):
                self.error(src,invalid)
            self.needs_sqlglot=True
            return Value(Type.STR,f"py_sqlglot::canonical({rust_string(s)}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.feedparser_entries(node.args[0])):
            if (self.shadowed_builtin("len",scope) or self.declared("len") or self.declared("__builtins__")
                    or "__builtins__" in self.main_builtin_stores or "__builtins__" in scope.builtin_stores):
                self.error(node,"feedparser entry count requires unshadowed len")
            wire,_=self.feedparser_literal(node.args[0].value)
            return Value(Type.INT,f"py_feedparser::entry_count({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="str" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Subscript) and isinstance(arg.value,ast.Subscript)
                and isinstance(walk:=arg.value.value,ast.Call) and isinstance(walk.func,ast.Attribute)
                and isinstance(parsed:=walk.func.value,ast.Call) and isinstance(parsed.func,ast.Attribute)
                and self.module_member(parsed.func.value)==("icalendar","Calendar")):
            return self.icalendar_projection(node,arg,walk,parsed,scope)
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.frontmatter_metadata(node.args[0])):
            if (self.shadowed_builtin("len",scope) or self.declared("len") or self.declared("__builtins__")
                    or "__builtins__" in self.main_builtin_stores or "__builtins__" in scope.builtin_stores):
                self.error(node,"frontmatter metadata count requires unshadowed len")
            wire,_=self.frontmatter_literal(node.args[0].value)
            return Value(Type.INT,f"py_frontmatter::count({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Attribute) and isinstance(sheet:=node.func.value,ast.Call)
                and isinstance(sheet.func,ast.Attribute) and isinstance(book:=sheet.func.value,ast.Call)
                and self.module_member(book.func)==("xlrd","open_workbook")):
            return self.xlrd_projection(node,sheet,book)
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.pdfplumber_chars(node.args[0])):
            if (self.shadowed_builtin("len",scope) or self.declared("len") or self.declared("__builtins__")
                    or "__builtins__" in self.main_builtin_stores or "__builtins__" in scope.builtin_stores):
                self.error(node,"pdfplumber glyph count requires unshadowed len")
            wire=self.pdfplumber_wire(node.args[0])
            return Value(Type.INT,f"py_pdfplumber::count({wire}, {self.location(node)})")
        if self.module_member(node.func) == ("pdfminer", "extract_text"):
            # Reuse the exact canonical PDF input validator, not a second parser.
            # Guard the call shape here to retain a meaningful adapter diagnostic.
            if (len(node.args) != 1 or node.keywords or not isinstance(source := node.args[0], ast.Call)
                    or self.module_member(source.func) != ("io", "BytesIO") or len(source.args) != 1
                    or source.keywords or not isinstance(arg := source.args[0], ast.Constant)
                    or type(arg.value) is not bytes):
                self.error(node, "pdfminer requires extract_text(inline io.BytesIO(one literal canonical PDF bytes)) without options")
            wire = self.pypdf_literal(node)
            self.needs_pdfminer = True
            return Value(Type.STR, f"py_pdfminer::extract_text({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="len" and len(node.args)==1 and not node.keywords
                and self.pypdf_pages(node.args[0])):
            if (self.shadowed_builtin("len",scope) or self.declared("len") or self.declared("__builtins__")
                    or "__builtins__" in self.main_builtin_stores or "__builtins__" in scope.builtin_stores):
                self.error(node,"pypdf page count requires unshadowed len")
            wire=self.pypdf_literal(node.args[0].value)
            return Value(Type.INT,f"py_pypdf::page_count({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Attribute) and isinstance(page:=node.func.value,ast.Subscript)
                and self.pypdf_pages(page.value)):
            if node.func.attr!="extract_text" or node.args or node.keywords:
                self.error(node,"pypdf requires immediate pages[0/-1].extract_text()")
            self.pypdf_index(page.slice)
            wire=self.pypdf_literal(page.value.value)
            return Value(Type.STR,f"py_pypdf::parse_text({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Attribute) and isinstance(construct:=node.func.value,ast.Call)
                and isinstance(factory:=construct.func,ast.Call)
                and self.module_member(factory.func)==("barcode","get_barcode_class")):
            return self.barcode_fullcode(node,construct,factory)
        if (isinstance(node.func, ast.Name) and node.func.id in ("list", "len")
                and len(node.args) == 1 and not node.keywords
                and ((isinstance(node.args[0], ast.Subscript) and self.segno_matrix(node.args[0].value))
                     or (node.func.id == "len" and self.segno_matrix(node.args[0])))):
            return self.segno_builtin(node, scope, node.func.id)
        if self.module_member(node.func)==("drawsvg","Drawing"):
            return self.drawsvg_ctor(node)
        if self.module_member(node.func)==("drawsvg","Rectangle"):
            self.error(node,"drawsvg Rectangle only supported inline in Drawing.append")
        if (isinstance(node.func,ast.Attribute)
                and isinstance(receiver:=node.func.value,ast.Name)
                and receiver.id in scope.variables and scope.variables[receiver.id].kind==Type.DRAWSVG_DRAWING):
            return self.drawsvg_method(node,scope)
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("svgpathtools", "parse_path")):
            return self.svgpathtools_length(node)
        if (isinstance(node.func,ast.Attribute) and isinstance(rect:=node.func.value,ast.Call)
                and isinstance(rect.func,ast.Attribute) and isinstance(ctor:=rect.func.value,ast.Call)
                and self.module_member(ctor.func)==("svgwrite","Drawing")):
            return self.svgwrite_rect(node,rect,ctor)
        if (isinstance(node.func, ast.Name) and node.func.id == "len" and len(node.args) == 1
                and not node.keywords and self.fonttools_cmap(node.args[0])):
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores
                    or self.shadowed_builtin("len", scope) or self.declared("len")):
                self.error(node, "fontTools cmap requires unshadowed len")
            wire = self.fonttools_source(node.args[0])
            return Value(Type.INT, f"py_fonttools::len({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="str" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Attribute) and arg.attr=="dtype" and self.tifffile_call(arg.value)):
            self.tifffile_builtin(node,scope,"str")
            wire,_,_=self.tifffile_literal(arg.value)
            return Value(Type.STR,f"py_tifffile::dtype({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="int" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Subscript) and self.tifffile_call(arg.value)):
            self.tifffile_builtin(node,scope,"int")
            wire,h,w=self.tifffile_literal(arg.value)
            if not isinstance(arg.slice,ast.Tuple) or len(arg.slice.elts)!=2:
                self.error(arg,"tifffile pixel requires row,column literal tuple")
            y,x=(self.tifffile_index(v,n) for v,n in zip(arg.slice.elts,(h,w)))
            return Value(Type.INT,f"py_tifffile::pixel({wire}, {y}_i128, {x}_i128, {self.location(node)})")
        if self.pypng_row_shape(node):
            return self.pypng_row(node, scope)
        if (isinstance(node.func,ast.Name) and node.func.id=="str" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Attribute) and arg.attr=="dtype" and self.imageio_call(arg.value)):
            self.imageio_builtin(node,scope,"str")
            wire,_,_=self.imageio_literal(arg.value)
            return Value(Type.STR,f"py_imageio::dtype({wire}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="int" and len(node.args)==1 and not node.keywords
                and isinstance(arg:=node.args[0],ast.Subscript) and self.imageio_call(arg.value)):
            self.imageio_builtin(node,scope,"int")
            wire,h,w=self.imageio_literal(arg.value)
            if not isinstance(arg.slice,ast.Tuple) or len(arg.slice.elts)!=3:
                self.error(arg,"imageio pixel requires row,column,channel literal tuple")
            y,x,c=(self.imageio_index(v,n) for v,n in zip(arg.slice.elts,(h,w,3)))
            return Value(Type.INT,f"py_imageio::pixel({wire}, {y}_i128, {x}_i128, {c}_i128, {self.location(node)})")
        if (isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Call)
                and self.module_member(node.func.value.func)==("PIL","new")):
            return self.pillow_pixel(node)
        if (isinstance(node.func, ast.Name) and node.func.id=="len" and len(node.args)==1
                and not node.keywords and self.pygments_list(node.args[0])):
            self.pygments_builtin(node,scope,("list","len"))
            source,_=self.pygments_source(node.args[0],scope)
            return Value(Type.INT,f"py_pygments::len({source}, {self.location(node)})")
        if (isinstance(node.func,ast.Name) and node.func.id=="str" and len(node.args)==1
                and not node.keywords and isinstance(arg:=node.args[0],ast.Subscript)
                and isinstance(arg.value,ast.Subscript) and self.pygments_list(arg.value.value)
                and isinstance(arg.slice,ast.Constant) and type(arg.slice.value) is int and arg.slice.value==0):
            self.pygments_builtin(node,scope,("list","str"))
            return self.pygments_project(arg.value,scope,"token_type")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func)==("mako","Template")):
            return self.mako_render(node,scope)
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and isinstance(node.func.value.func.value, ast.Call)
                and self.module_member(node.func.value.func.value.func) == ("jinja2", "Environment")):
            return self.jinja2_render(node, scope)
        if isinstance(node.func, ast.Call) and self.module_member(node.func.func)==("mistune","create_markdown"):
            return self.mistune_render(node)
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("markdown_it", "MarkdownIt")):
            return self.markdown_it_render(node)
        if (isinstance(node.func, ast.Name) and node.func.id in {"len","bool"}
                and len(node.args)==1 and not node.keywords and self.tinycss2_call(node.args[0])):
            name=node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name,scope)):
                self.error(node,"tinycss2 result length/truth requires unshadowed builtin len/bool")
            code,_=self.tinycss2_parse(node.args[0])
            return Value(Type.INT if name=="len" else Type.BOOL,f"{code}.len()" if name=="len" else f"({code}.len() != 0)")
        if (isinstance(node.func, ast.Name) and node.func.id == "len"
                and len(node.args) == 1 and not node.keywords and self.cssselect2_call(node.args[0])):
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin("len", scope)):
                self.error(node, "cssselect2 list length requires the unshadowed builtin len")
            source = self.cssselect2_literal(node.args[0])
            return Value(Type.INT, f"py_cssselect2::len({source}, {self.location(node)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("cssselect", "GenericTranslator")):
            inner = node.func.value
            if (node.func.attr != "css_to_xpath" or inner.args or inner.keywords
                    or len(node.args)!=1 or node.keywords or isinstance(node.args[0], ast.Starred)):
                self.error(node, "cssselect requires immediate GenericTranslator().css_to_xpath(one positional str), no prefix override")
            arg=node.args[0]
            if isinstance(arg, ast.Constant) and type(arg.value) is str:
                st=arg.value
                ident=r"[A-Za-z_][A-Za-z0-9_-]{0,63}"
                if not (1<=len(st)<=1024 and st.isascii()
                        and re.fullmatch(r"(?:"+ident+r"|\*)?(?:[.#]"+ident+r"){0,16}",st)):
                    self.error(arg, "cssselect literal selector outside bounded tag/class/id grammar")
            value=self.require(self.expr(arg,scope),Type.STR,arg)
            self.needs_cssselect=True
            return Value(Type.STR, f"py_cssselect::css_to_xpath({value}, {self.location(node)})")
        if (isinstance(node.func, ast.Name) and node.func.id == "len"
                and len(node.args) == 1 and not node.keywords and self.html5lib_call(node.args[0])):
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin("len", scope)):
                self.error(node, "html5lib length requires the unshadowed builtin len")
            source, namespace = self.html5lib_literal(node.args[0])
            return Value(Type.INT, f"py_html5lib::len({source}, {namespace}, {self.location(node)})")
        if (isinstance(node.func, ast.Name) and node.func.id == "len"
                and len(node.args) == 1 and not node.keywords and self.soupsieve_call(node.args[0])):
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin("len", scope)):
                self.error(node, "soupsieve result length requires unshadowed builtin len")
            code, _ = self.soupsieve_parse(node.args[0])
            return Value(Type.INT, f"{code}.len()")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Subscript)
                and self.soupsieve_call(node.func.value.value)):
            if node.func.attr != "get_text" or node.args or node.keywords:
                self.error(node, "soupsieve requires immediate [known literal index].get_text()")
            code, count = self.soupsieve_parse(node.func.value.value)
            key = node.func.value.slice
            literal = key
            sign = 1
            if isinstance(literal, ast.UnaryOp) and isinstance(literal.op,(ast.UAdd,ast.USub)):
                sign = -1 if isinstance(literal.op,ast.USub) else 1
                literal = literal.operand
            if not isinstance(literal, ast.Constant) or type(literal.value) is not int:
                self.error(key, "soupsieve selection index requires signed integer literal")
            index = literal.value * sign
            if not -count <= index < count:
                self.error(key, "soupsieve selection index must be statically in bounds")
            return Value(Type.STR, f"{code}.at_text({index}_i128, {self.location(node)})")
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "get_text"
                and isinstance(node.func.value, ast.Call) and isinstance(node.func.value.func, ast.Attribute)
                and node.func.value.func.attr == "find" and isinstance(node.func.value.func.value, ast.Call)
                and self.module_member(node.func.value.func.value.func) == ("bs4", "BeautifulSoup")):
            return self.bs4_title(node, node.func.value, node.func.value.func.value)
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("defusedxml", "fromstring")):
            if (node.func.attr != "get" or len(node.args) != 1 or node.keywords
                    or not isinstance(node.args[0], ast.Constant)
                    or type(node.args[0].value) is not str
                    or not XML_NAME.fullmatch(node.args[0].value)):
                self.error(node, "defusedxml requires immediate .get(one literal simple ASCII attribute name)")
            code = self.defusedxml_parse(node.func.value)
            return Value(Type.XML_TEXT, f"{code}.get({rust_string(node.args[0].value)})")
        if (isinstance(node.func, ast.Name) and node.func.id in {"len", "bool"}
                and len(node.args) == 1 and not node.keywords and self.jsonpointer_call(node.args[0])):
            name = node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name, scope)):
                self.error(node, "jsonpointer result projection requires the unshadowed builtin len/bool")
            code, valid, value = self.jsonpointer_validate(node.args[0])
            if not valid:
                self.error(node, "jsonpointer invalid pointer is supported only as direct failing call")
            if type(value) in {dict, list}:
                size = f"{code}.len()"
                return Value(Type.INT if name == "len" else Type.BOOL,
                             size if name == "len" else f"({size} != 0)")
            # Normal scalar builtins below perform the established checks.
        if self.fastjsonschema_call(node):
            code, value = self.fastjsonschema_validate(node)
            if type(value) in {dict, list}:
                self.error(node, "fastjsonschema container results require immediate known key/index or len/bool")
            return self.fastjsonschema_scalar(f"{code}.scalar()", value)
        if (isinstance(node.func, ast.Name) and node.func.id in {"len", "bool"}
                and len(node.args) == 1 and not node.keywords and self.fastjsonschema_call(node.args[0])
                and len(node.args[0].args) == 1 and isinstance(node.args[0].args[0], (ast.Dict, ast.List))):
            name = node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name, scope)):
                self.error(node, "fastjsonschema container projection requires the unshadowed builtin len/bool")
            code, _ = self.fastjsonschema_validate(node.args[0])
            count = f"{code}.len()"
            return Value(Type.INT if name == "len" else Type.BOOL,
                         count if name == "len" else f"({count} != 0)")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("jsonschema", "Draft202012Validator")):
            return self.jsonschema_validate(node)
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == (RUAMEL_IMPORT, "YAML")):
            ctor = node.func.value
            if (node.func.attr != "load" or len(node.args) != 1 or node.keywords or ctor.args
                    or len(ctor.keywords) != 1 or ctor.keywords[0].arg != "typ"
                    or not isinstance(ctor.keywords[0].value, ast.Constant)
                    or type(ctor.keywords[0].value.value) is not str or ctor.keywords[0].value.value != "safe"):
                self.error(node, "ruamel.yaml requires immediate YAML(typ='safe').load(one positional literal str)")
            arg = node.args[0]
            if (not isinstance(arg, ast.Constant) or type(arg.value) is not str
                    or not arg.value.isascii() or not 1 <= len(arg.value) <= 4096):
                self.error(arg, "ruamel.yaml load requires literal ASCII str of 1..4096 bytes")
            token = arg.value
            if token in ("true", "True", "TRUE", "false", "False", "FALSE"):
                kind, method = Type.BOOL, "load_boolean"
            elif token in ("null", "Null", "NULL", "~"):
                kind, method = Type.NONE, "load_null"
            elif re.fullmatch(r"[+-]?[0-9]+", token):
                digits = token.lstrip("+-").lstrip("0") or "0"
                if len(digits) > 39:
                    self.error(arg, "ruamel.yaml decimal integer exceeds signed i128 range")
                n = int(digits) * (-1 if token.startswith("-") else 1)
                if not -(1 << 127) <= n < (1 << 127):
                    self.error(arg, "ruamel.yaml decimal integer exceeds signed i128 range")
                kind, method = Type.INT, "load_integer"
            elif re.fullmatch(r"[A-Za-z]+(?: +[A-Za-z]+)*", token):
                kind, method = Type.STR, "load_string"
            else:
                self.error(arg, "ruamel.yaml scalar outside safe YAML 1.2 subset")
            self.needs_ruamel = True
            return Value(kind, f"py_ruamel::{method}({rust_string(token)}, {self.location(node)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and self.tzdata_files_call(node.func.value.func.value)):
            join = node.func.value
            files = join.func.value
            if (node.func.attr != "read_bytes" or node.args or node.keywords
                    or join.func.attr != "joinpath" or len(join.args) != 1 or join.keywords
                    or not isinstance(join.args[0], ast.Constant)
                    or type(join.args[0].value) is not str or join.args[0].value != "zoneinfo/UTC"
                    or len(files.args) != 1 or files.keywords
                    or not isinstance(files.args[0], ast.Name)
                    or self.imports.get(files.args[0].id) != ("tzdata", None)):
                self.error(node, "tzdata requires immediate files(imported tzdata module).joinpath(literal 'zoneinfo/UTC').read_bytes()")
            self.needs_tzdata = self.needs_bytes = True
            return Value(Type.BYTES, "py_tzdata::utc_resource()")
        if (isinstance(node.func, ast.Name) and node.func.id in {"len", "bool"}
                and len(node.args) == 1 and not node.keywords and self.jsonpatch_object_call(node.args[0])):
            name = node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name, scope)):
                self.error(node, "jsonpatch object projection requires the unshadowed builtin len/bool")
            code, _ = self.jsonpatch_object(node.args[0])
            count = f"{code}.len()"
            return Value(Type.INT if name == "len" else Type.BOOL,
                         count if name == "len" else f"({count} != 0)")
        if (isinstance(node.func, ast.Name) and node.func.id in {"len", "bool"}
                and len(node.args) == 1 and not node.keywords and self.referencing_contents_call(node.args[0])):
            name = node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name, scope)):
                self.error(node, "referencing object projection requires the unshadowed builtin len/bool")
            code, _ = self.referencing_contents(node.args[0])
            count = f"{code}.len()"
            return Value(Type.INT if name == "len" else Type.BOOL,
                         count if name == "len" else f"({count} != 0)")
        if (isinstance(node.func, ast.Name) and node.func.id in {"len", "bool"}
                and len(node.args) == 1 and not node.keywords and self.json5_load_call(node.args[0])):
            name = node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name, scope)):
                self.error(node, "json5 object projection requires the unshadowed builtin len/bool")
            source, _ = self.json5_load_literal(node.args[0])
            self.needs_json5 = True
            count = f"py_json5::loads({rust_string(source)}, {self.location(node.args[0])}).len()"
            return Value(Type.INT if name == "len" else Type.BOOL,
                         count if name == "len" else f"({count} != 0)")
        if (isinstance(node.func, ast.Name) and node.func.id in {"len", "bool"}
                and len(node.args) == 1 and not node.keywords and self.ujson_load_call(node.args[0])):
            name = node.func.id
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin(name, scope)):
                self.error(node, "ujson object projection requires the unshadowed builtin len/bool")
            source, _ = self.ujson_load_literal(node.args[0])
            self.needs_ujson = True
            count = f"py_ujson::loads({rust_string(source)}, {self.location(node.args[0])}).len()"
            return Value(Type.INT if name == "len" else Type.BOOL,
                         count if name == "len" else f"({count} != 0)")
        if (isinstance(node.func, ast.Name) and node.func.id == "len"
                and len(node.args) == 1 and not node.keywords and self.holidays_country_call(node.args[0])):
            if (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                    or "__builtins__" in scope.builtin_stores or self.shadowed_builtin("len", scope)):
                self.error(node, "holidays len requires the unshadowed builtin len")
            self.holidays_validate(node.args[0])
            self.needs_holidays = True
            return Value(Type.INT, "py_holidays::count()")
        if self.tzdata_files_call(node):
            self.error(node, "importlib.resources.files supports only the immediate tzdata UTC resource chain")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and isinstance(node.func.value.func.value, ast.Call)
                and self.module_member(node.func.value.func.value.func) == ("pytz", "timezone")):
            localize = node.func.value
            zone = localize.func.value
            if (node.func.attr != "isoformat" or node.args or node.keywords
                    or localize.func.attr != "localize" or len(localize.args) != 1 or localize.keywords
                    or len(zone.args) != 1 or zone.keywords
                    or not isinstance(zone.args[0], ast.Constant)
                    or type(zone.args[0].value) is not str or zone.args[0].value != "UTC"):
                self.error(node, "pytz requires immediate timezone('UTC').localize(inline datetime(...)).isoformat()")
            dt = localize.args[0]
            if (not isinstance(dt, ast.Call) or self.module_member(dt.func) != ("datetime", "datetime")
                    or not 3 <= len(dt.args) <= 7 or dt.keywords
                    or any(isinstance(arg, ast.Starred) for arg in dt.args)):
                self.error(dt, "pytz localize requires direct naive datetime with 3..7 positional signed i32 literals")
            values = [self.email_i32(arg, field) for field, arg in zip(EMAIL_DATETIME_FIELDS, dt.args)]
            values += [0] * (7 - len(values))
            fields = ", ".join(map(str, values))
            self.needs_pytz = True
            return Value(Type.STR, f"py_pytz::localize_iso([{fields}], {self.location(dt)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("iso8601", "parse_date")):
            inner = node.func.value
            if (node.func.attr != "isoformat" or node.args or node.keywords
                    or len(inner.args) != 1 or inner.keywords
                    or isinstance(inner.args[0], ast.Starred)):
                self.error(node, "iso8601 requires immediate parse_date(one positional str).isoformat()")
            value = self.require(self.expr(inner.args[0], scope), Type.STR, inner.args[0])
            self.needs_iso8601 = True
            return Value(Type.STR, f"py_iso8601::isoformat({value}, {self.location(inner)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and isinstance(node.func.value.func.value, ast.Call)
                and self.module_member(node.func.value.func.value.func) == ("pendulum", "date")):
            addition = node.func.value
            constructor = addition.func.value
            if (node.func.attr != "isoformat" or node.args or node.keywords
                    or addition.func.attr != "add" or addition.args or len(addition.keywords) != 1
                    or addition.keywords[0].arg != "days"
                    or len(constructor.args) != 3 or constructor.keywords
                    or any(isinstance(arg, ast.Starred) for arg in constructor.args)):
                self.error(node, "pendulum requires immediate date(year,month,day).add(days=n).isoformat()")
            date_args = [self.require(self.expr(arg, scope), Type.INT, arg) for arg in constructor.args]
            amount = addition.keywords[0].value
            days = self.require(self.expr(amount, scope), Type.INT, amount)
            self.needs_pendulum = True
            return Value(Type.STR, f"py_pendulum::add_days_iso(py_pendulum::date({', '.join(date_args)}, {self.location(constructor)}), {days}, {self.location(addition)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("dateparser", "parse")):
            inner = node.func.value
            if (node.func.attr != "isoformat" or node.args or node.keywords
                    or len(inner.args) != 1 or isinstance(inner.args[0], ast.Starred)
                    or len(inner.keywords) != 1 or inner.keywords[0].arg != "languages"
                    or not isinstance(inner.keywords[0].value, ast.List)
                    or len(inner.keywords[0].value.elts) != 1
                    or not isinstance(inner.keywords[0].value.elts[0], ast.Constant)
                    or inner.keywords[0].value.elts[0].value != "en"):
                self.error(node, "dateparser requires immediate parse(one positional str, languages=['en']).isoformat()")
            value = self.require(self.expr(inner.args[0], scope), Type.STR, inner.args[0])
            self.needs_dateparser = True
            return Value(Type.STR, f"py_dateparser::isoformat({value}, {self.location(inner)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("isodate", "parse_date")):
            inner = node.func.value
            if (node.func.attr != "isoformat" or node.args or node.keywords
                    or len(inner.args) != 1 or inner.keywords
                    or isinstance(inner.args[0], ast.Starred)):
                self.error(node, "isodate requires immediate parse_date(one positional str).isoformat()")
            value = self.require(self.expr(inner.args[0], scope), Type.STR, inner.args[0])
            self.needs_isodate = True
            return Value(Type.STR, f"py_isodate::isoformat({value}, {self.location(inner)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("arrow", "get")):
            inner = node.func.value
            if (node.func.attr != "isoformat" or node.args or node.keywords
                    or len(inner.args) != 1 or inner.keywords
                    or isinstance(inner.args[0], ast.Starred)):
                self.error(node, "arrow requires immediate get(one positional str).isoformat()")
            value = self.require(self.expr(inner.args[0], scope), Type.STR, inner.args[0])
            self.needs_arrow = True
            return Value(Type.STR, f"py_arrow::isoformat({value}, {self.location(inner)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("structlog", "ReturnLogger")):
            constructor = node.func.value
            if node.func.attr != "info" or constructor.args or constructor.keywords:
                self.error(node, "structlog supports only immediate zero-argument ReturnLogger().info(str)")
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "structlog ReturnLogger().info requires exactly one positional str")
            message = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_structlog = True
            return Value(Type.STR, f"py_structlog::info({message}, {self.location(node)})")
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "format"
                and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("colorlog", "ColoredFormatter")):
            return self.colorlog_format(node, node.func.value, scope)
        name = node.func.id if isinstance(node.func, ast.Name) else None
        if ((name in scope.variables and scope.variables[name].kind == Type.WEAK_ARRAY_REF)
                or (isinstance(node.func, ast.Call) and
                    self.module_member(node.func.func) == ("weakref", "ref"))):
            if node.args or node.keywords:
                self.error(node, "weakref dereference takes no arguments")
            reference = self.require(self.expr(node.func, scope), Type.WEAK_ARRAY_REF, node.func)
            return Value(Type.WEAK_ARRAY_RESULT, f"({reference}).get()")
        if name == "print":
            return self.print_call(node, scope)
        if name == "str" and len(node.args) == 1:
            signature = node.args[0]
            if isinstance(signature, ast.Call) and self.module_member(signature.func) == ("inspect", "signature"):
                return self.inspect_signature(node, signature, scope)
        if name == "tuple" and len(node.args) == 1:
            order = node.args[0]
            if (isinstance(order, ast.Call) and isinstance(order.func, ast.Attribute)
                    and order.func.attr == "static_order"
                    and isinstance(constructor := order.func.value, ast.Call)
                    and self.module_member(constructor.func) == ("graphlib", "TopologicalSorter")):
                return self.graphlib_order(node, order, constructor, scope)
        binding = self.module_member(node.func)
        if binding == ("asyncio", "run"):
            if scope.signature is not None:
                self.error(node, "asyncio.run is supported only at module level, not within a function")
            if len(node.args) != 1 or node.keywords:
                self.error(node, "asyncio.run requires one immediate coroutine call and no keywords")
            source = node.args[0]
            if (not isinstance(source, ast.Call) or not isinstance(source.func, ast.Name)
                    or source.func.id not in self.async_functions):
                self.error(source, "asyncio.run requires a direct call of a declared async function")
            fn = self.async_functions[source.func.id]
            if source.keywords or len(source.args) != len(fn.arguments) or any(
                    isinstance(arg, ast.Starred) for arg in source.args):
                self.error(source, "coroutine call requires the declared positional arguments only")
            values = [self.require(self.expr(arg, scope), kind, arg)
                      for arg, (_, kind) in zip(source.args, fn.arguments)]
            self.needs_asyncio = True
            return Value(fn.result, f"py_asyncio::run({fn.rust_name}({', '.join(values)}))")
        if binding == ("asyncio", "sleep"):
            self.error(node, "asyncio.sleep is supported only as await sleep(literal integer 0)")
        if name in self.async_functions:
            self.error(node, "coroutine calls require immediate module-level asyncio.run")
        if binding in (("colorlog", "ColoredFormatter"), ("logging", "LogRecord")):
            self.error(node, "colorlog formatter and INFO LogRecord are supported only in immediate format call")
        if binding == ("munch", "Munch"):
            self.error(node, "munch Munch is supported only in immediate public field reads")
        if binding == ("pendulum", "date"):
            self.error(node, "pendulum.date is supported only in immediate .add(days=n).isoformat() calls")
        if binding == ("dateparser", "parse"):
            self.error(node, "dateparser.parse is supported only in immediate .isoformat() calls")
        if binding in (("yaml", "safe_load"), ("yaml", "safe_dump")):
            return self.yaml_scalar_call(node, binding[1], scope)
        if binding == (RUAMEL_IMPORT, "YAML"):
            self.error(node, "ruamel.yaml YAML requires immediate safe load of a supported literal scalar")
        if binding == ("parsedatetime", "Calendar"):
            self.error(node, "parsedatetime Calendar requires immediate numeric parse projections")
        if binding == ("isodate", "parse_date"):
            self.error(node, "isodate.parse_date is supported only in immediate .isoformat() calls")
        if binding == ("iso8601", "parse_date"):
            self.error(node, "iso8601.parse_date is supported only in immediate .isoformat() calls")
        if binding == ("holidays", "country_holidays"):
            self.error(node, "holidays country_holidays is supported only in immediate literal date membership or len()")
        if binding == ("pytz", "timezone"):
            self.error(node, "pytz.timezone is supported only in immediate UTC .localize(...).isoformat() calls")
        if binding == ("arrow", "get"):
            self.error(node, "arrow.get is supported only in immediate .isoformat() calls")
        if binding == ("addict", "Dict"):
            self.error(node, "addict Dict is supported only in immediate existing-field reads")
        if binding == ("wrapt", "ObjectProxy"):
            self.error(node, "wrapt ObjectProxy may be used only in immediate .__wrapped__ read")
        if binding == ("structlog", "ReturnLogger"):
            self.error(node, "structlog ReturnLogger may be used only in immediate .info(str) call")
        if binding == ("typer", "Typer"):
            self.error(node, "Typer requires one static top-level app declaration and command")
        if (isinstance(node.func, ast.Attribute)
                and self.module_member(node.func.value) == ("loguru", "logger")):
            self.error(node, "loguru.logger methods require standalone remove/add/info statements")
        if binding == ("loguru", "logger"):
            self.error(node, "loguru.logger is a singleton used only through standalone remove/add/info")
        if binding == ("click", "echo"):
            self.error(node, "click.echo requires a standalone statement with explicit file=StringIO buffer and nl=True")
        if binding == ("rich", "Text"):
            self.error(node, "rich.Text is supported only in immediate Text(str).plain")
        if binding == ("termcolor", "colored"):
            if (len(node.args) not in (1, 2)
                    or any(isinstance(arg, ast.Starred) for arg in node.args)):
                self.error(node, "termcolor.colored requires one positional str, literal red and force_color=True")
            keywords = {kw.arg: kw.value for kw in node.keywords}
            if len(keywords) != len(node.keywords):
                self.error(node, "termcolor.colored duplicate keywords are unsupported")
            if len(node.args) == 2 and set(keywords) == {"force_color"}:
                color = node.args[1]
            elif len(node.args) == 1 and set(keywords) == {"color", "force_color"}:
                color = keywords["color"]
            else:
                self.error(node, "termcolor.colored requires literal red and force_color=True only")
            force = keywords["force_color"]
            if (not isinstance(color, ast.Constant) or type(color.value) is not str
                    or color.value != "red" or not isinstance(force, ast.Constant)
                    or force.value is not True):
                self.error(node, "termcolor.colored requires literal 'red' and force_color=True")
            value = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_termcolor = True
            return Value(Type.STR, f"py_termcolor::red({value}, {self.location(node)})")
        if binding == ("tabulate", "tabulate"):
            if (len(node.args) != 1 or len(node.keywords) != 1
                    or node.keywords[0].arg != "tablefmt"
                    or not isinstance(node.keywords[0].value, ast.Constant)
                    or type(node.keywords[0].value.value) is not str
                    or node.keywords[0].value.value != "plain"):
                self.error(node, "tabulate requires one positional literal table and tablefmt='plain' only")
            table = node.args[0]
            if not isinstance(table, (ast.List, ast.Tuple)) or not 1 <= len(table.elts) <= 64:
                self.error(table, "tabulate requires a literal table with 1..64 rows")
            columns = None
            rows = []
            for row in table.elts:
                if not isinstance(row, (ast.List, ast.Tuple)) or not 1 <= len(row.elts) <= 16:
                    self.error(row, "tabulate rows must be literal lists/tuples with 1..16 cells")
                if columns is None:
                    columns = len(row.elts)
                if len(row.elts) != columns:
                    self.error(row, "tabulate requires a rectangular table")
                cells = []
                for cell in row.elts:
                    if (not isinstance(cell, ast.Constant) or type(cell.value) is not str
                            or not re.fullmatch(r"[A-Za-z][ -~]{0,127}", cell.value)
                            or cell.value.endswith(" ")
                            or cell.value.lower() in {"nan", "inf", "infinity"}):
                        self.error(cell, "tabulate requires a literal printable ASCII text cell (1..128 bytes, first letter, no trailing space or numeric special)")
                    cells.append(rust_string(cell.value))
                rows.append("&[" + ", ".join(cells) + "]")
            self.needs_tabulate = True
            return Value(Type.STR, f"py_tabulate::plain(&[{', '.join(rows)}], {self.location(node)})")
        if binding == ("babel", "format_decimal"):
            if (len(node.args) != 1 or isinstance(node.args[0], ast.Starred)
                    or len(node.keywords) != 1 or node.keywords[0].arg != "locale"
                    or not isinstance(node.keywords[0].value, ast.Constant)
                    or node.keywords[0].value.value != "en_US"):
                self.error(node, "babel.numbers.format_decimal requires one positional int and literal locale='en_US'")
            value = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
            self.needs_babel = True
            return Value(Type.STR, f"py_babel::format_decimal({value}, {self.location(node)})")
        if binding == ("humanize", "intcomma"):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "humanize.intcomma requires exactly one positional int without options")
            value = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
            self.needs_humanize = True
            return Value(Type.STR, f"py_humanize::intcomma({value}, {self.location(node)})")
        if binding in (("inflection", "underscore"), ("inflection", "camelize")):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, f"inflection.{binding[1]} requires exactly one positional str without options")
            value = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_inflection = True
            return Value(Type.STR, f"py_inflection::{binding[1]}({value}, {self.location(node)})")
        if binding == ("inflect", "engine"):
            self.error(node, "inflect.engine() is supported only in immediate .plural(str)")
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "plural"
                and isinstance(constructor := node.func.value, ast.Call)
                and self.module_member(constructor.func) == ("inflect", "engine")):
            if constructor.args or constructor.keywords:
                self.error(constructor, "inflect.engine requires zero arguments")
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "inflect.engine().plural requires exactly one positional str without options")
            value = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_inflect = True
            return Value(Type.STR, f"py_inflect::plural({value}, {self.location(node)})")
        if binding == ("slugify", "slugify"):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "slugify requires exactly one positional str without options")
            src = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_slugify = True
            return Value(Type.STR, f"py_slugify::slugify({src}, {self.location(node)})")
        if binding == ("text_unidecode", "unidecode"):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "text_unidecode requires exactly one positional str without options")
            src = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_text_unidecode = True
            return Value(Type.STR, f"py_text_unidecode::unidecode({src}, {self.location(node)})")
        if binding == ("unidecode", "unidecode"):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "unidecode requires exactly one positional str without options")
            src = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_unidecode = True
            return Value(Type.STR, f"py_unidecode::unidecode({src}, {self.location(node)})")
        if binding in (("wcwidth", "wcwidth"), ("wcwidth", "wcswidth")):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "wcwidth requires exactly one positional str without options")
            src = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_wcwidth = True
            return Value(Type.INT, f"py_wcwidth::{binding[1]}({src}, {self.location(node)})")
        if binding == ("emoji", "demojize"):
            if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
                self.error(node, "emoji.demojize requires exactly one positional str")
            if node.keywords and (len(node.keywords) != 1 or node.keywords[0].arg != "language"
                or not isinstance(node.keywords[0].value, ast.Constant)
                or node.keywords[0].value.value != "en"):
                self.error(node, "emoji.demojize supports only optional literal language='en'")
            src = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_emoji = True
            return Value(Type.STR, f"py_emoji::demojize({src}, {self.location(node)})")
        if binding == ("chardet", "detect"):
            self.error(node, "chardet supports only immediate detect(bytes)[literal encoding/confidence/mime_type]")
        if binding == ("charset_normalizer", "from_bytes"):
            self.error(node, "charset_normalizer supports only immediate from_bytes(bytes).best().encoding")
        if binding in (("idna", "encode"), ("idna", "decode")):
            if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
                self.error(node, "idna requires exactly one positional domain")
            if node.keywords and (len(node.keywords) != 1 or node.keywords[0].arg != "uts46"
                or not isinstance(node.keywords[0].value, ast.Constant)
                or node.keywords[0].value.value is not False):
                self.error(node, "idna supports only optional literal uts46=False")
            src = self.expr(node.args[0], scope)
            encode = binding[1] == "encode"
            if src.kind != Type.STR and (encode or src.kind != Type.BYTES):
                self.error(node, "idna encode requires str; decode requires str or ASCII bytes")
            self.needs_idna = self.needs_bytes = True
            method = "encode" if encode else ("decode_bytes" if src.kind == Type.BYTES else "decode")
            return Value(Type.BYTES if encode else Type.STR, f"py_idna::{method}({src.text}, {self.location(node)})")
        if binding == ("yarl", "URL"):
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "yarl URL requires exactly one positional str; no options")
            source = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_yarl = True
            return Value(Type.YARL_URL, f"py_yarl::Url::new({source}, {self.location(node)})")
        if isinstance(node.func, ast.Attribute) and self.is_yarl_query_receiver(node.func.value, scope):
            if node.func.attr != "getall" or len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "yarl query supports only getall(key) with exactly one positional str; no default")
            receiver_node = node.func.value
            receiver = self.require(self.expr(receiver_node, scope), Type.YARL_QUERY, receiver_node)
            key = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            return Value(Type.YARL_VALUES, f"({receiver}).getall({key}, {self.location(node)})")
        if binding == ("multidict", "MultiDict"):
            items = []
            if not node.args and not node.keywords:
                pass
            elif len(node.args) == 1 and not node.keywords:
                source = node.args[0]
                if not isinstance(source, (ast.List, ast.Tuple)) or len(source.elts) > 4096:
                    self.error(source, "MultiDict requires inline list/tuple of 0..4096 str/int pairs")
                pairs = []
                for item in source.elts:
                    if not isinstance(item, (ast.List, ast.Tuple)) or len(item.elts) != 2 or any(
                            isinstance(arg, ast.Starred) for arg in item.elts):
                        self.error(item, "MultiDict requires each inline pair to be a list/tuple of exactly two elements")
                    pairs.append(item.elts)
                all_literal = all(isinstance(key, ast.Constant) and type(key.value) is str
                                  for key, _ in pairs) and all(
                    (isinstance(v, ast.Constant) and type(v.value) is int)
                    or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                        and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
                    for _, v in pairs)
                for key, value in pairs:
                    k = self.require(self.expr(key, scope), Type.STR, key)
                    v = self.require(self.expr(value, scope), Type.INT, value)
                    if all_literal:
                        # Keep large literal sequences in static data.
                        # Checked expressions above validate signed i128 bounds.
                        num = value.value if isinstance(value, ast.Constant) else (
                            -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                        items.append(f"({rust_string(key.value)}, {num}_i128)")
                    else:
                        items.append(f"({k}, {v})")
                if all_literal:
                    self.needs_multidict = True
                    return Value(Type.MULTI_DICT, f"py_multidict::MultiDict::new_literals(&[{', '.join(items)}], {self.location(node)})")
            else:
                self.error(node, "MultiDict requires no argument or one positional inline list/tuple of str/int pairs")
            self.needs_multidict = True
            return Value(Type.MULTI_DICT, f"py_multidict::MultiDict::new(vec![{', '.join(items)}], {self.location(node)})")
        if (isinstance(node.func, ast.Attribute)
                and self.is_multi_dict_receiver(node.func.value, scope)):
            if node.func.attr != "getall" or len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "MultiDict supports only getall(key) with exactly one positional str argument; no default")
            receiver_node = node.func.value
            receiver = self.require(self.expr(receiver_node, scope), Type.MULTI_DICT, receiver_node)
            key = node.args[0]
            k = self.require(self.expr(key, scope), Type.STR, key)
            return Value(Type.INT_LIST, f"({receiver}).getall({k}, {self.location(node)})")
        if binding == ("frozendict", "frozendict"):
            items = []
            if not node.args and not node.keywords:
                pass
            elif len(node.args) == 1 and not node.keywords:
                source = node.args[0]
                if not isinstance(source, ast.Dict) or len(source.keys) > 4096 or any(key is None for key in source.keys):
                    self.error(source, "frozendict requires inline dict of 0..4096 str/int pairs without unpacking")
                all_literal = all(isinstance(key, ast.Constant) and type(key.value) is str
                                  for key in source.keys) and all(
                    (isinstance(v, ast.Constant) and type(v.value) is int)
                    or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                        and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
                    for v in source.values)
                for key, value in zip(source.keys, source.values):
                    k = self.require(self.expr(key, scope), Type.STR, key)
                    v = self.require(self.expr(value, scope), Type.INT, value)
                    if all_literal:
                        # Keep large literal dictionaries in static data.
                        # The checked expression above validates signed i128 bounds.
                        num = value.value if isinstance(value, ast.Constant) else (
                            -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                        items.append(f"({rust_string(key.value)}, {num}_i128)")
                    else:
                        items.append(f"({k}, {v})")
                if all_literal:
                    self.needs_frozendict = True
                    return Value(Type.FROZEN_DICT, f"py_frozendict::FrozenDict::new_literals(&[{', '.join(items)}], {self.location(node)})")
            else:
                self.error(node, "frozendict requires no argument or one positional inline str/int dict")
            self.needs_frozendict = True
            return Value(Type.FROZEN_DICT, f"py_frozendict::FrozenDict::new(vec![{', '.join(items)}], {self.location(node)})")
        if (isinstance(node.func, ast.Attribute)
                and self.is_frozendict_receiver(node.func.value, scope)):
            if node.func.attr != "get" or len(node.args) != 2 or node.keywords or any(
                    isinstance(arg, ast.Starred) for arg in node.args):
                self.error(node, "frozendict supports only get(key, default) with two positional str/int arguments; explicit integer default required")
            receiver_node = node.func.value
            receiver = self.require(self.expr(receiver_node, scope), Type.FROZEN_DICT, receiver_node)
            key, default = node.args
            k = self.require(self.expr(key, scope), Type.STR, key)
            v = self.require(self.expr(default, scope), Type.INT, default)
            return Value(Type.INT, f"({receiver}).get({k}, {v}, {self.location(node)})")
        if binding == ("immutables", "Map"):
            items = []
            if not node.args and not node.keywords:
                pass
            elif len(node.args) == 1 and not node.keywords:
                source = node.args[0]
                if not isinstance(source, ast.Dict) or len(source.keys) > 4096 or any(key is None for key in source.keys):
                    self.error(source, "immutables.Map requires inline dict of 0..4096 str/int pairs without unpacking")
                all_literal = all(isinstance(key, ast.Constant) and type(key.value) is str
                                  for key in source.keys) and all(
                    (isinstance(v, ast.Constant) and type(v.value) is int)
                    or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                        and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
                    for v in source.values)
                for key, value in zip(source.keys, source.values):
                    k = self.require(self.expr(key, scope), Type.STR, key)
                    v = self.require(self.expr(value, scope), Type.INT, value)
                    if all_literal:
                        # Keep large literal dictionaries in static data.
                        # The checked expression above validates signed i128 bounds.
                        num = value.value if isinstance(value, ast.Constant) else (
                            -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                        items.append(f"({rust_string(key.value)}, {num}_i128)")
                    else:
                        items.append(f"({k}, {v})")
                if all_literal:
                    self.needs_immutables = True
                    return Value(Type.IMMUTABLE_MAP, f"py_immutables::Map::new_literals(&[{', '.join(items)}], {self.location(node)})")
            else:
                self.error(node, "immutables.Map requires no argument or one positional inline str/int dict")
            self.needs_immutables = True
            return Value(Type.IMMUTABLE_MAP, f"py_immutables::Map::new(vec![{', '.join(items)}], {self.location(node)})")
        if (isinstance(node.func, ast.Attribute)
                and self.is_immutable_map_receiver(node.func.value, scope)):
            if node.func.attr != "set" or len(node.args) != 2 or node.keywords or any(
                    isinstance(arg, ast.Starred) for arg in node.args):
                self.error(node, "immutables.Map supports only set(key, value) with positional str/int arguments")
            receiver_node = node.func.value
            receiver = self.require(self.expr(receiver_node, scope), Type.IMMUTABLE_MAP, receiver_node)
            key, value = node.args
            k = self.require(self.expr(key, scope), Type.STR, key)
            v = self.require(self.expr(value, scope), Type.INT, value)
            return Value(Type.IMMUTABLE_MAP, f"({receiver}).set({k}, {v}, {self.location(node)})")
        if binding == ("rpds", "HashTrieMap"):
            items = []
            if not node.args and not node.keywords:
                pass
            elif len(node.args) == 1 and not node.keywords:
                source = node.args[0]
                if not isinstance(source, ast.Dict) or len(source.keys) > 4096 or any(key is None for key in source.keys):
                    self.error(source, "rpds.HashTrieMap requires inline dict of 0..4096 str/int pairs without unpacking")
                all_literal = all(isinstance(key, ast.Constant) and type(key.value) is str
                                  for key in source.keys) and all(
                    (isinstance(v, ast.Constant) and type(v.value) is int)
                    or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                        and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
                    for v in source.values)
                for key, value in zip(source.keys, source.values):
                    k = self.require(self.expr(key, scope), Type.STR, key)
                    v = self.require(self.expr(value, scope), Type.INT, value)
                    if all_literal:
                        # Keep large literal dictionaries in static data.
                        # The checked expression above validates signed i128 bounds.
                        num = value.value if isinstance(value, ast.Constant) else (
                            -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                        items.append(f"({rust_string(key.value)}, {num}_i128)")
                    else:
                        items.append(f"({k}, {v})")
                if all_literal:
                    self.needs_rpds = True
                    return Value(Type.RPDS_MAP, f"py_rpds::HashTrieMap::new_literals(&[{', '.join(items)}], {self.location(node)})")
            else:
                self.error(node, "rpds.HashTrieMap requires no argument or one positional inline str/int dict")
            self.needs_rpds = True
            return Value(Type.RPDS_MAP, f"py_rpds::HashTrieMap::new(vec![{', '.join(items)}], {self.location(node)})")
        if (isinstance(node.func, ast.Attribute)
                and self.is_rpds_map_receiver(node.func.value, scope)):
            if node.func.attr != "insert" or len(node.args) != 2 or node.keywords or any(
                    isinstance(arg, ast.Starred) for arg in node.args):
                self.error(node, "rpds.HashTrieMap supports only insert(key, value) with positional str/int arguments")
            receiver_node = node.func.value
            receiver = self.require(self.expr(receiver_node, scope), Type.RPDS_MAP, receiver_node)
            key, value = node.args
            k = self.require(self.expr(key, scope), Type.STR, key)
            v = self.require(self.expr(value, scope), Type.INT, value)
            return Value(Type.RPDS_MAP, f"({receiver}).insert({k}, {v}, {self.location(node)})")
        if binding == ("bidict", "bidict"):
            items = []
            if not node.args and not node.keywords:
                pass
            elif len(node.args) == 1 and not node.keywords:
                source = node.args[0]
                if not isinstance(source, ast.Dict) or len(source.keys) > 4096 or any(key is None for key in source.keys):
                    self.error(source, "bidict requires inline dict of 0..4096 str pairs without unpacking")
                all_literal = all(isinstance(item, ast.Constant) and type(item.value) is str
                                  for item in (*source.keys, *source.values))
                for key, value in zip(source.keys, source.values):
                    k = self.require(self.expr(key, scope), Type.STR, key)
                    v = self.require(self.expr(value, scope), Type.STR, value)
                    if all_literal:
                        # Keep large literal dictionaries in static data instead
                        # of thousands of optimized String allocation expressions.
                        items.append(f"({rust_string(key.value)}, {rust_string(value.value)})")
                    else:
                        items.append(f"({k}, {v})")
                if all_literal:
                    self.needs_bidict = True
                    return Value(Type.BIDICT, f"py_bidict::Map::new_literals(&[{', '.join(items)}], {self.location(node)})")
            else:
                self.error(node, "bidict requires no argument or one positional inline str dict")
            self.needs_bidict = True
            return Value(Type.BIDICT, f"py_bidict::Map::new(vec![{', '.join(items)}], {self.location(node)})")
        if binding == ("pyrsistent", "pvector"):
            items = []
            if not node.args and not node.keywords:
                pass
            elif len(node.args) == 1 and not node.keywords:
                source = node.args[0]
                if not isinstance(source, (ast.List, ast.Tuple)) or len(source.elts) > 4096:
                    self.error(source, "pvector requires inline list/tuple of 0..4096 integers")
                items = [self.require(self.expr(item, scope), Type.INT, item) for item in source.elts]
            else:
                self.error(node, "pvector requires no argument or one positional inline int list/tuple")
            self.needs_pyrsistent = True
            return Value(Type.PVECTOR, f"py_pyrsistent::PVector::new(vec![{', '.join(items)}], {self.location(node)})")
        if (isinstance(node.func, ast.Attribute)
                and self.is_pvector_receiver(node.func.value, scope)):
            if (node.func.attr != "append" or len(node.args) != 1
                    or node.keywords or isinstance(node.args[0], ast.Starred)):
                self.error(node, "pvector supports only append(one positional int)")
            receiver_node = node.func.value
            receiver = self.require(self.expr(receiver_node, scope), Type.PVECTOR, receiver_node)
            arg = node.args[0]
            value = self.require(self.expr(arg, scope), Type.INT, arg)
            return Value(Type.PVECTOR, f"({receiver}).append({value}, {self.location(node)})")
        if binding == ("frozenlist", "FrozenList"):
            self.needs_frozenlist = True
            if not node.args and not node.keywords:
                return Value(Type.FROZEN_LIST, f"py_frozenlist::FrozenList::new(vec![], {self.location(node)})")
            if len(node.args) == 1 and not node.keywords:
                source = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "items":
                source = node.keywords[0].value
            else:
                self.error(node, "FrozenList requires zero arguments or one inline int list/tuple or named list[int]")
            if isinstance(source, (ast.List, ast.Tuple)):
                if len(source.elts) > 4096:
                    self.error(source, "FrozenList requires 0..4096 integer elements")
                items = [self.require(self.expr(item, scope), Type.INT, item) for item in source.elts]
                return Value(Type.FROZEN_LIST, f"py_frozenlist::FrozenList::new(vec![{', '.join(items)}], {self.location(node)})")
            if isinstance(source, ast.Name):
                value = self.require(self.expr(source, scope), Type.INT_LIST, source)
                return Value(Type.FROZEN_LIST, f"py_frozenlist::FrozenList::from_list({value}, {self.location(node)})")
            self.error(source, "FrozenList source must be inline int list/tuple or named list[int]")
        if (isinstance(node.func, ast.Attribute)
                and ((isinstance(receiver_node := node.func.value, ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind == Type.FROZEN_LIST)
                     or (isinstance(receiver_node, ast.Call)
                         and self.module_member(receiver_node.func) == ("frozenlist", "FrozenList")))):
            receiver = self.require(self.expr(receiver_node, scope), Type.FROZEN_LIST, receiver_node)
            if node.func.attr == "freeze":
                if node.args or node.keywords:
                    self.error(node, "FrozenList.freeze requires zero arguments")
                return Value(Type.NONE, f"({receiver}).freeze()")
            if node.func.attr == "append":
                if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                    self.error(node, "FrozenList.append requires one positional integer")
                value = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
                return Value(Type.NONE, f"({receiver}).append({value}, {self.location(node)})")
            self.error(node, "FrozenList supports only freeze and append methods")
        if binding == ("sortedcontainers", "SortedList"):
            items = []
            if not node.args and not node.keywords:
                pass
            else:
                if len(node.args) == 1 and not node.keywords:
                    source = node.args[0]
                elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "iterable":
                    source = node.keywords[0].value
                else:
                    self.error(node, "SortedList requires no argument or one inline int list/tuple")
                if not isinstance(source, (ast.List, ast.Tuple)) or len(source.elts) > 4096:
                    self.error(source, "SortedList requires an inline list/tuple of 0..4096 integers")
                items = [self.require(self.expr(item, scope), Type.INT, item) for item in source.elts]
            self.needs_sorted = True
            return Value(Type.SORTED_LIST, f"py_sorted::SortedList::new(vec![{', '.join(items)}], {self.location(node)})")
        if (isinstance(node.func, ast.Attribute)
                and ((isinstance(receiver_node := node.func.value, ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind == Type.SORTED_LIST)
                     or (isinstance(receiver_node, ast.Call)
                         and self.module_member(receiver_node.func) == ("sortedcontainers", "SortedList")))):
            if node.func.attr not in ("add", "bisect_left"):
                self.error(node, "SortedList supports only add and bisect_left")
            if len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred):
                arg = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "value":
                arg = node.keywords[0].value
            else:
                self.error(node, "SortedList method requires one int positional or value= argument")
            receiver = self.require(self.expr(receiver_node, scope), Type.SORTED_LIST, receiver_node)
            value = self.require(self.expr(arg, scope), Type.INT, arg)
            if node.func.attr == "add":
                return Value(Type.NONE, f"({receiver}).add({value}, {self.location(node)})")
            return Value(Type.INT, f"({receiver}).bisect_left({value})")
        if binding == ("cachetools", "LRUCache"):
            if len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred):
                arg = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "maxsize":
                arg = node.keywords[0].value
            else:
                self.error(node, "LRUCache requires one int positional or maxsize= argument")
            value = self.require(self.expr(arg, scope), Type.INT, arg)
            self.needs_cachetools = True
            return Value(Type.LRU_CACHE, f"py_cachetools::Cache::new({value}, {self.location(node)})")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                and node.func.value.id in scope.variables and scope.variables[node.func.value.id].kind == Type.LRU_CACHE):
            if node.func.attr != "clear" or node.args or node.keywords:
                self.error(node, "only named LRUCache.clear() without arguments is supported")
            receiver = self.read_variable(node.func.value, scope)
            return Value(Type.NONE, f"({receiver.text}).clear()")
        if binding and binding[0] == "packaging":
            if binding[1] != "Version":
                self.error(node, "only packaging.version.Version is supported")
            if len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred):
                arg = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "version":
                arg = node.keywords[0].value
            else:
                self.error(node, "Version needs one str positional or version= argument")
            value = self.require(self.expr(arg, scope), Type.STR, arg)
            self.needs_packaging = True
            return Value(Type.PACKAGING_VERSION, f"py_packaging::Version::parse(&({value}), {self.location(node)})")
        if binding and binding[0] == "typing_extensions":
            if binding[1] not in ("get_origin", "get_args"):
                self.error(node, "only typing_extensions.get_origin and get_args are supported")
            if len(node.args) == 1 and not node.keywords:
                arg = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "tp":
                arg = node.keywords[0].value
            else:
                self.error(node, "typing_extensions needs one list[int] positional or tp= argument")
            if not (isinstance(arg, ast.Subscript) and isinstance(arg.value, ast.Name)
                    and arg.value.id == "list" and isinstance(arg.slice, ast.Name) and arg.slice.id == "int"):
                self.error(arg, "typing_extensions supports only the literal builtin list[int] generic")
            self.typingext_guard(arg, scope, ("list", "int"))
            self.needs_typingext = True
            if binding[1] == "get_origin":
                return Value(Type.TYPE_DESCRIPTOR, "py_typingext::Descriptor::List")
            return Value(Type.TYPE_ARGS, "py_typingext::Args")
        if binding and binding[0] == "annotated_types":
            member = binding[1]
            if member not in ("Gt", "MinLen"):
                self.error(node, "only annotated_types.Gt and MinLen are supported")
            field = "gt" if member == "Gt" else "min_length"
            if len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred):
                arg = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == field:
                arg = node.keywords[0].value
            else:
                self.error(node, f"{member} requires exactly one int or {field}=int argument")
            value = self.require(self.expr(arg, scope), Type.INT, arg)
            self.needs_annotated = True
            kind = Type.ANNOTATED_GT if member == "Gt" else Type.ANNOTATED_MINLEN
            return Value(kind, f"py_annotated::Constraint::{member}({value})")
        if binding and binding[0] == "cattrs":
            if binding[1] != "unstructure":
                self.error(node, "only cattrs.unstructure is supported")
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, "cattrs.unstructure requires exactly one positional attrs record")
            record = self.expr(node.args[0], scope)
            if not isinstance(record.kind, RecordType) or record.kind.origin != "attrs":
                self.error(node.args[0], "cattrs.unstructure requires a supported attrs.define record")
            labels = ", ".join(map(rust_string, record.kind.fields))
            self.needs_cattrs = True
            return Value(AttrMapType(frozenset(record.kind.fields)),
                         f"py_cattrs::IntDict::unstructure({record.text}, &[{labels}])")
        if binding and binding[0] == "attrs":
            self.error(node, "attrs.define is only a static class decorator; attrs.field() only an annotated required field marker")
        if binding and binding[0] == "matplotlib":
            self.error(node, "matplotlib supports only standalone top-level pyplot.plot(xs, ys) and pyplot.savefig('out.svg')")
        if binding == ("random", "Random"):
            self.error(node, "random requires immediate Random(nonnegative int).random()")
        if (isinstance(node.func, ast.Attribute)
                and isinstance(constructor := node.func.value, ast.Call)
                and self.module_member(constructor.func) == ("random", "Random")):
            if (len(constructor.args) != 1 or constructor.keywords
                    or isinstance(constructor.args[0], ast.Starred)):
                self.error(constructor, "random.Random requires one explicit positional integer seed")
            if node.func.attr != "random" or node.args or node.keywords:
                self.error(node, "only immediate Random(seed).random() with zero method arguments is supported")
            seed_node = constructor.args[0]
            seed = self.require(self.expr(seed_node, scope), Type.INT, seed_node)
            self.needs_random = True
            return Value(Type.FLOAT, f"py_random::first({seed}, {self.location(constructor)})")
        if binding == ("locale", "localeconv"):
            self.error(node, "localeconv requires immediate indexing by a known literal C locale field key")
        if binding == ("gettext", "NullTranslations"):
            self.error(node, "gettext requires an inline zero-argument NullTranslations().gettext(...) or .ngettext(...)")
        if (isinstance(node.func, ast.Attribute)
                and isinstance(constructor := node.func.value, ast.Call)
                and self.module_member(constructor.func) == ("gettext", "NullTranslations")):
            if constructor.args or constructor.keywords:
                self.error(constructor, "gettext.NullTranslations requires zero arguments")
            method = node.func.attr
            if method not in ("gettext", "ngettext"):
                self.error(node, "only inline NullTranslations().gettext or .ngettext is supported")
            types = (Type.STR,) if method == "gettext" else (Type.STR, Type.STR, Type.INT)
            if (node.keywords or len(node.args) != len(types)
                    or any(isinstance(arg, ast.Starred) for arg in node.args)):
                self.error(node, f"NullTranslations.{method} requires exactly {len(types)} positional arguments")
            args = [self.require(self.expr(arg, scope), kind, arg)
                    for arg, kind in zip(node.args, types)]
            self.needs_gettext = True
            return Value(Type.STR, f"py_gettext::{method}({', '.join(args)})")
        if binding == ("platformdirs", "user_cache_dir"):
            if len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred):
                arg = node.args[0]
            elif not node.args and len(node.keywords) == 1 and node.keywords[0].arg == "appname":
                arg = node.keywords[0].value
            else:
                self.error(node, "platformdirs.user_cache_dir requires one str positional or appname= argument")
            value = self.require(self.expr(arg, scope), Type.STR, arg)
            self.needs_platformdirs = True
            return Value(Type.STR, f"py_platformdirs::user_cache_dir(&({value}), {self.location(node)})")
        if binding == ("platform", "system"):
            if node.args or node.keywords:
                self.error(node, "platform.system takes no arguments in this subset")
            self.needs_platform = True
            return Value(Type.STR, f"py_platform::system({self.location(node)})")
        if binding in {("socket", "inet_aton"), ("socket", "inet_ntoa")}:
            method = binding[1]
            if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
                self.error(node, f"socket.{method} requires one positional argument")
            source = node.args[0]
            is_aton = method == "inet_aton"
            value = self.require(self.expr(source, scope), Type.STR if is_aton else Type.BYTES, source)
            self.needs_socket = self.needs_bytes = True
            arg = f"&({value})" if is_aton else value
            return Value(Type.BYTES if is_aton else Type.STR,
                         f"py_socket::{method}({arg}, {self.location(node)})")
        if binding == ("concurrent", "Future"):
            if node.args or node.keywords:
                self.error(node, "concurrent.futures.Future takes no arguments in this subset")
            self.needs_concurrent = True
            return Value(Type.CONCURRENT_FUTURE, "py_concurrent::Future::new()")
        if (binding is None and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"set_result", "result"}
                and any(mod == "concurrent" for mod, _ in self.imports.values())):
            receiver = self.require(self.expr(node.func.value, scope), Type.CONCURRENT_FUTURE, node.func.value)
            method = node.func.attr
            if (node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args)
                    or len(node.args) != (1 if method == "set_result" else 0)):
                self.error(node, "Future requires set_result(one positional int) or completed result()")
            if method == "set_result":
                arg = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
                return Value(Type.NONE, f"({receiver}).set_result({arg}, {self.location(node)})")
            return Value(Type.INT, f"({receiver}).result({self.location(node)})")
        if binding == ("threading", "Event"):
            if node.args or node.keywords:
                self.error(node, "threading.Event takes no arguments in this subset")
            self.needs_threading = True
            return Value(Type.EVENT, "py_threading::Event::new()")
        if (binding is None and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"set", "clear", "is_set"}
                and any(mod == "threading" for mod, _ in self.imports.values())):
            receiver = self.require(self.expr(node.func.value, scope), Type.EVENT, node.func.value)
            if node.args or node.keywords:
                self.error(node, "Event.set(), clear() and is_set() take no arguments")
            method = node.func.attr
            return Value(Type.BOOL if method == "is_set" else Type.NONE, f"({receiver}).{method}()")
        if binding == ("queue", "SimpleQueue"):
            if node.args or node.keywords:
                self.error(node, "queue.SimpleQueue takes no arguments in this subset")
            self.needs_queue = True
            return Value(Type.SIMPLE_QUEUE, "py_queue::SimpleQueue::new()")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"put", "get_nowait", "empty"}
                and any(mod == "queue" for mod, _ in self.imports.values())):
            receiver = self.require(self.expr(node.func.value, scope), Type.SIMPLE_QUEUE, node.func.value)
            method = node.func.attr
            if (node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args)
                    or len(node.args) != (1 if method == "put" else 0)):
                self.error(node, "SimpleQueue requires put(one positional int), get_nowait() or empty()")
            if method == "put":
                arg = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
                # Evaluate receiver and argument exactly once, in source order;
                # no borrow is held while evaluating the potentially mutating argument.
                return Value(Type.NONE, f"({receiver}).put({arg}, {self.location(node)})")
            if method == "get_nowait":
                return Value(Type.INT, f"({receiver}).get_nowait({self.location(node)})")
            return Value(Type.BOOL, f"({receiver}).empty()")
        if binding == ("weakref", "ref"):
            if (len(node.args) != 1 or node.keywords
                    or isinstance(node.args[0], ast.Starred)):
                self.error(node, "weakref.ref accepts one positional array('B') expression; no callback")
            obj = self.require(self.expr(node.args[0], scope), Type.BYTE_ARRAY, node.args[0])
            self.needs_weakref = self.needs_array = self.needs_bytes = True
            return Value(Type.WEAK_ARRAY_REF, f"py_array::weakref::Ref::new({obj})")
        if binding == ("doctest", "DocTestParser"):
            self.error(node, "doctest requires direct for in DocTestParser().get_examples(literal)")
        if binding == ("unittest", "TestCase"):
            self.error(node, "unittest requires a standalone TestCase().assertEqual(a, b) call")
        if binding in {("warnings", "warn"), ("warnings", "simplefilter")}:
            self.error(node, "warnings calls are supported only as stand-alone statements")
        if binding == ("traceback", "format_exception_only"):
            return self.traceback_format_exception_only(node, scope)
        if binding == ("tokenize", "generate_tokens"):
            self.error(node, "tokenize.generate_tokens is supported only in a direct simple for loop")
        if binding == ("io", "StringIO"):
            if not any(mod in {"click", "loguru"} for mod, _ in self.imports.values()):
                self.error(node, "io.StringIO is supported only inline inside tokenize.generate_tokens")
            if node.args or node.keywords:
                self.error(node, "click StringIO output buffer must be constructed with no arguments")
            self.needs_click = True
            return Value(Type.CLICK_STREAM, "py_click::Stream::new()")
        if binding == ("ast", "parse"):
            return self.ast_parse(node)
        if binding == ("ast", "dump"):
            return self.ast_dump(node, scope)
        if binding == ("ast", "walk"):
            self.error(node, "ast.walk is supported only in a direct for loop")
        if binding == ("inspect", "signature"):
            self.error(node, "inspect.signature requires immediate str(inspect.signature(f))")
        if binding == ("graphlib", "TopologicalSorter"):
            self.error(node, "use tuple(graphlib.TopologicalSorter(literal graph).static_order()) immediately")
        if binding == ("defusedxml", "fromstring"):
            self.error(node, "defusedxml requires immediate .tag, .text or .get(literal key); no stored elements")
        if binding == ("soupsieve", "select"):
            self.error(node, "soupsieve.select requires immediate len(...) or [known literal index].get_text()")
        if binding == ("mistune", "create_markdown"):
            self.error(node, "mistune.create_markdown requires immediate call with literal paragraph text")
        if binding == ("mako", "Template"):
            self.error(node, "mako Template requires immediate render(name=ordinary str)")
        if binding in (("pygments","lex"),("pygments","<PythonLexer>")):
            self.error(node,"pygments lex requires immediate list length or indexed type/text projection; no stored lexer")
        if binding == ("PIL","new"):
            self.error(node,"Pillow requires immediate getpixel; no stored image")
        if binding == ("vobject","readOne"):
            self.error(node,"vobject readOne requires immediate .name, .fn.name or .fn.value")
        if binding == ("icalendar","Calendar"):
            self.error(node,"icalendar requires immediate Calendar.from_ical SUMMARY str projection")
        if binding == ("feedparser","parse"):
            self.error(node,"feedparser requires immediate feed.title, len(entries) or entries[0].title")
        if binding == ("frontmatter","loads"):
            self.error(node,"frontmatter requires immediate content/metadata projection")
        if binding == ("pdfplumber","open"):
            self.error(node,"pdfplumber requires immediate chars len or glyph text/vertical coordinate projection")
        if binding == ("xlsxwriter","Workbook"):
            self.error(node,"xlsxwriter Workbook requires complete top-level XLSX output sequence")
        if binding in (("odf","OpenDocumentText"),("odf","P")):
            self.error(node,"odf requires complete top-level ODT output sequence")
        if binding == ("pptx","Presentation"):
            self.error(node,"pptx Presentation requires complete top-level PPTX output sequence")
        if binding == ("docx","Document"):
            self.error(node,"docx Document requires complete top-level DOCX output sequence")
        if binding == ("xlwt","Workbook"):
            self.error(node,"xlwt Workbook requires complete top-level XLS output sequence")
        if binding == ("openpyxl","Workbook"):
            self.error(node,"openpyxl Workbook requires complete top-level XLSX output sequence")
        if binding == ("fpdf","FPDF"):
            self.error(node,"fpdf FPDF requires complete top-level PDF output sequence")
        if binding == ("xlrd","open_workbook"):
            self.error(node,"xlrd requires immediate sheet_by_index(0).cell_value(0,0)")
        if binding == ("reportlab","Canvas"):
            self.error(node,"reportlab Canvas requires complete top-level PDF output sequence")
        if binding == ("pypdf","PdfReader"):
            self.error(node,"pypdf requires immediate page text or page count projection")
        if binding == ("cairosvg","svg2png"):
            self.error(node,"CairoSVG supports only immediate printed Base64 PNG text")
        if binding == ("tifffile","imread"):
            self.error(node,"tifffile requires immediate shape/dtype/int(pixel) projection")
        if binding==("barcode","get_barcode_class"):
            self.error(node,"barcode requires immediate get_barcode_class('ean13')(literal digits).get_fullcode()")
        if binding==("qrcode","QRCode"):
            return self.qrcode_constructor(node)
        if binding==("qrcode","<QRData>"):
            self.error(node,"qrcode QRData requires immediate add_data(...,optimize=0)")
        if (isinstance(node.func,ast.Attribute) and isinstance(receiver:=node.func.value,ast.Name)
                and receiver.id in scope.variables and scope.variables[receiver.id].kind==Type.QRCODE):
            return self.qrcode_method(node,scope,receiver)
        if binding == ("svgwrite", "Drawing"):
            self.error(node,"svgwrite requires immediate Drawing().rect(...).tostring()")
        if binding == ("imageio_ffmpeg", "count_frames_and_secs"):
            self.error(node,"imageio_ffmpeg requires immediate [0] frame count or [1] seconds projection")
        if binding == ("imageio", "imread"):
            self.error(node,"imageio.v3.imread requires immediate indexed shape or str(dtype) or int(pixel) projection")
        if binding == ("segno", "make_qr"):
            self.error(node, "Segno make_qr requires immediate matrix cell, row list or len projection; no QR storage")
        if binding == ("svgpathtools", "parse_path"):
            self.error(node, "svgpathtools requires immediate parse_path(literal ASCII str).length(); no stored path")
        if binding == ("fontTools", "TTFont"):
            self.error(node, "fontTools TTFont requires immediate getBestCmap literal codepoint or len; no stored font")
        if binding == ("png", "Reader"):
            self.error(node, "PyPNG requires immediate Reader(bytes=literal bytes).read() supported projection; no reader storage")
        if binding == ("docutils", "publish_parts"):
            self.error(node, "docutils.publish_parts requires immediate literal title or html_title projection; no stored parts")
        if binding == ("jinja2", "Environment"):
            self.error(node, "jinja2 Environment requires immediate from_string(literal str).render(name=str)")
        if binding == ("markdown_it", "MarkdownIt"):
            self.error(node, "MarkdownIt requires immediate .render(literal str); no stored parser")
        if binding == ("cssselect2", "compile_selector_list"):
            self.error(node, "cssselect2 requires immediate indexed .specificity or len; no stored compiled selectors")
        if binding == ("html5lib", "parseFragment"):
            self.error(node, "html5lib requires immediate indexed .tag/.text or len; no stored fragments")
        if binding == ("cssselect", "GenericTranslator"):
            self.error(node, "cssselect requires immediate GenericTranslator().css_to_xpath(str); no stored translator")
        if binding == ("markupsafe", "escape"):
            if len(node.args)!=1 or node.keywords or isinstance(node.args[0],ast.Starred):
                self.error(node,"markupsafe.escape requires one positional str or Markup, without options")
            arg=node.args[0]
            if isinstance(arg,ast.Constant) and type(arg.value) is str:
                s=arg.value
                if len(s)>4096 or any(0xd800<=ord(c)<=0xdfff for c in s) or len(s.encode("utf-8"))>4096:
                    self.error(arg,"markupsafe.escape literal requires Unicode scalar str <=4096 UTF-8 bytes")
            val=self.expr(arg,scope)
            if val.kind == Type.MARKUP:
                return val
            source=self.require(val,Type.STR,arg)
            self.needs_markupsafe=True
            return Value(Type.MARKUP,f"py_markupsafe::escape({source}, {self.location(node)})")
        if binding == ("html2text","html2text"):
            invalid="html2text outside bounded paragraph grammar"
            if (len(node.args)!=1 or not isinstance(src:=node.args[0],ast.Constant) or type(src.value) is not str):
                self.error(node,"html2text requires one positional literal Unicode str")
            width=78
            if node.keywords:
                if (len(node.keywords)!=1 or node.keywords[0].arg!="bodywidth" or not isinstance(opt:=node.keywords[0].value,ast.Constant)
                        or type(opt.value) is not int or opt.value!=0):
                    self.error(node,"html2text supports only exact keyword bodywidth=0")
                width=0
            source=src.value
            try:size=len(source.encode('utf-8'))
            except UnicodeError:self.error(src,invalid)
            if size>4096 or not source.startswith('<p>') or not source.endswith('</p>'):self.error(src,invalid)
            label=source[3:-4]
            if label.startswith('<a href="#'):
                ident,sep,rest=label[len('<a href="#'):].partition('\">')
                if not sep or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}",ident) or not rest.endswith('</a>'):
                    self.error(src,invalid)
                label=rest[:-4]
            if (len(label)>(64 if width==78 else 256) or any(not (32<=ord(c)<=126 or 0xa0<=ord(c)<=0xff or 0x400<=ord(c)<=0x4ff)
                    or c in "<>&/\\:@[]`|" for c in label)):
                self.error(src,invalid)
            self.needs_html2text=True
            return Value(Type.STR,f"py_html2text::paragraph({rust_string(source)}, {width}i128, {self.location(node)})")
        if binding == ("bsdiff4","diff"):
            self.error(node,"bsdiff4.diff is supported only inside immediate patch(old,diff(old,new))")
        if binding == ("bsdiff4","patch"):
            invalid="bsdiff4 requires immediate patch(old_literal,diff(same_old_literal,new_literal)) with bytes 0..256"
            if len(node.args)!=2 or node.keywords:
                self.error(node,invalid)
            old,inner=node.args
            if (not isinstance(inner,ast.Call) or self.module_member(inner.func)!=("bsdiff4","diff")
                    or len(inner.args)!=2 or inner.keywords):
                self.error(node,invalid)
            a,b=inner.args
            if any(not isinstance(v,ast.Constant) or type(v.value) is not bytes or len(v.value)>256 for v in (old,a,b)):
                self.error(node,invalid)
            if old.value!=a.value:
                self.error(node,invalid)
            x=self.expr(old,scope);y=self.expr(b,scope)
            self.needs_bsdiff4=True
            self.used_byte_codecs.add("bz2")
            return Value(Type.BYTES,f"py_bsdiff4::roundtrip({x.text}, {y.text}, {self.location(node)})")
        if binding==("opt_einsum","contract"):
            self.error(node,"opt_einsum requires immediate float(contract(...)) or contract(...).item()")
        if binding==("einops","rearrange"):
            if (len(node.args)!=2 or node.keywords or not isinstance(pattern:=node.args[1],ast.Constant)
                    or type(pattern.value) is not str or pattern.value!="h w -> w h"):
                self.error(node,"einops rearrange requires literal int64 matrix and exact 'h w -> w h' pattern")
            values,h,w=self.einops_input(node.args[0])
            self.needs_einops=True
            return Value(Type.EINOPS_MATRIX,f"py_einops::transpose(&[{', '.join(values)}], {h}_usize, {w}_usize, {self.location(node)})")
        if binding==("xarray","DataArray"):
            self.error(node,"xarray requires immediate DataArray(...).mean(dim=...).item()")
        if binding==("treelib","Tree"):
            if node not in self.treelib_constructors or scope.signature is not None or node.args or node.keywords:
                self.error(node,"treelib Tree() requires direct top-level assignment and no arguments")
            self.needs_treelib=True
            return Value(Type.TREELIB_TREE,"py_treelib::Tree::new()")
        if binding==("anytree","Node"):
            invalid="anytree requires direct top-level Node(literal name[, parent=existing named Node or None])"
            if node not in self.anytree_constructors or scope.signature is not None or len(node.args)!=1 or len(node.keywords)>1:
                self.error(node,invalid)
            name=node.args[0]
            if not isinstance(name,ast.Constant) or type(name.value) is not str or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}",name.value) is None:
                self.error(name,invalid)
            parent="None"
            if node.keywords:
                kw=node.keywords[0]
                if kw.arg!="parent":self.error(kw,invalid)
                p=kw.value
                if not (isinstance(p,ast.Constant) and p.value is None):
                    if not isinstance(p,ast.Name) or p.id not in scope.variables or scope.variables[p.id].kind!=Type.ANYTREE_NODE:
                        self.error(p,invalid)
                    parent=f"Some({self.require(self.expr(p,scope),Type.ANYTREE_NODE,p)})"
            self.needs_anytree=True
            return Value(Type.ANYTREE_NODE,f"py_anytree::Node::new({rust_string(name.value)}, {parent}, {self.location(node)})")
        if binding==("rustworkx","PyGraph"):
            if node not in self.rustworkx_constructors or scope.signature is not None or node.args or node.keywords:
                self.error(node,"rustworkx PyGraph() requires direct top-level assignment and no arguments")
            self.needs_rustworkx=True
            return Value(Type.RUSTWORKX_GRAPH,"py_rustworkx::Graph::new()")
        if binding==("igraph","Graph"):
            self.error(node,"igraph requires immediate Graph.Ring(literal int).degree()")
        if binding==("networkx","Graph"):
            if node not in self.networkx_constructors or scope.signature is not None or node.args or node.keywords:
                self.error(node,"networkx Graph() requires one direct top-level assignment and no arguments")
            self.needs_networkx=True
            return Value(Type.NETWORKX_GRAPH,"py_networkx::Graph::new()")
        if binding==("cv2","COLOR_BGR2RGB"):
            self.error(node,"cv2 COLOR_BGR2RGB is supported only as direct cvtColor argument")
        if binding==("cv2","cvtColor"):
            if len(node.args)!=2 or node.keywords or self.module_member(node.args[1])!=("cv2","COLOR_BGR2RGB"):
                self.error(node,"cv2 cvtColor requires literal BGR array and imported COLOR_BGR2RGB")
            values,h,w=self.cv2_input(node.args[0])
            self.needs_cv2=True
            return Value(Type.CV2_RGB,f"py_cv2::cvt_color(&[{', '.join(values)}], {h}_usize, {w}_usize, {self.location(node)})")
        if binding==("skimage","rgb2gray"):
            if len(node.args)!=1 or node.keywords:
                self.error(node,"skimage rgb2gray requires one literal RGB array with default channel axis")
            values,h,w=self.skimage_input(node.args[0])
            self.needs_skimage=True
            return Value(Type.SKIMAGE_GRAY,f"py_skimage::rgb2gray(&[{', '.join(values)}], {h}_usize, {w}_usize, {self.location(node)})")
        if binding==("statsmodels","DescrStatsW"):
            if len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="weights":
                self.error(node,"statsmodels DescrStatsW requires one literal data argument and exact weights keyword")
            data=self.statsmodels_input(node.args[0],False)
            weights=self.statsmodels_input(node.keywords[0].value,True)
            if len(data)!=len(weights):self.error(node,"statsmodels data and weights lengths must match")
            self.needs_statsmodels=True
            return Value(Type.STATSMODELS_STATS,f"py_statsmodels::new(&[{', '.join(data)}], &[{', '.join(weights)}], {self.location(node)})")
        if binding==("sklearn","StandardScaler"):
            self.error(node,"sklearn StandardScaler requires immediate default fit/transform chain")
        if binding==("mpmath","mpf"):
            if (self.mpmath_dps is None or scope.signature is not None
                    or len(node.args)!=1 or node.keywords
                    or not isinstance(n:=node.args[0],ast.Constant) or type(n.value) is not int
                    or not 1<=n.value<=1000000):
                self.error(node,"mpmath.mpf requires explicit first mp.dps=10..17 and one positive integer literal1..1000000")
            self.needs_mpmath=True
            return Value(Type.MPMATH_INTEGER,f"py_mpmath::mpf({n.value}_u32, {self.mpmath_dps}_u8, {self.location(node)})")
        if binding==("mpmath","sqrt"):
            if self.mpmath_dps is None or scope.signature is not None or len(node.args)!=1 or node.keywords:
                self.error(node,"mpmath.sqrt requires explicit mp.dps and one bounded integer mpf")
            v=self.require(self.expr(node.args[0],scope),Type.MPMATH_INTEGER,node.args[0])
            self.needs_mpmath=True
            return Value(Type.MPMATH_ROOT,f"({v}).sqrt({self.location(node)})")
        if binding==("sympy","Symbol"):
            invalid="sympy requires one top-level assigned Symbol(literal bounded public ASCII name)"
            if (node is not self.sympy_symbol_call or scope.signature is not None
                    or len(node.args)!=1 or node.keywords
                    or not isinstance(src:=node.args[0],ast.Constant) or type(src.value) is not str
                    or re.fullmatch(r"[a-z][a-z0-9_]{0,15}",src.value) is None
                    or src.value in ('abs', 'aiter', 'all', 'and', 'anext', 'any', 'as', 'ascii', 'assert', 'async', 'await', 'bin', 'bool', 'break', 'breakpoint', 'bytearray', 'bytes', 'callable', 'chr', 'class', 'classmethod', 'compile', 'complex', 'continue', 'copyright', 'credits', 'def', 'del', 'delattr', 'dict', 'dir', 'divmod', 'elif', 'else', 'enumerate', 'eval', 'except', 'exec', 'exit', 'filter', 'finally', 'float', 'for', 'format', 'from', 'frozenset', 'getattr', 'global', 'globals', 'hasattr', 'hash', 'help', 'hex', 'id', 'if', 'import', 'in', 'input', 'int', 'is', 'isinstance', 'issubclass', 'iter', 'lambda', 'len', 'license', 'list', 'locals', 'map', 'max', 'memoryview', 'min', 'next', 'nonlocal', 'not', 'object', 'oct', 'open', 'or', 'ord', 'pass', 'pow', 'print', 'property', 'quit', 'raise', 'range', 'repr', 'return', 'reversed', 'round', 'set', 'setattr', 'slice', 'sorted', 'staticmethod', 'str', 'sum', 'super', 'try', 'tuple', 'type', 'vars', 'while', 'with', 'yield', 'zip')):
                self.error(node,invalid)
            self.needs_sympy=True
            return Value(Type.SYMPY_SYMBOL,f"py_sympy::symbol({rust_string(src.value)}, {self.location(node)})")
        if binding==("sympy","Add"):
            invalid="sympy.Add requires 1..32 bounded positive literal monomials using one stored Symbol"
            if self.sympy_symbol_call is None or scope.signature is not None or not 1<=len(node.args)<=32 or node.keywords:
                self.error(node,invalid)
            terms=[];sym_name=None;sym_code=None
            def integer(n,limit):
                if not isinstance(n,ast.Constant) or type(n.value) is not int or not 0<=n.value<=limit:
                    self.error(n,invalid)
                return n.value
            for item in node.args:
                coeff=1;degree=1;var=item
                if isinstance(item,ast.Constant):
                    coeff=integer(item,1000000);degree=0
                    terms.append(f"({degree}_u8, {coeff}_u64)");continue
                if isinstance(item,ast.BinOp) and isinstance(item.op,ast.Mult):
                    coeff=integer(item.left,1000000);var=item.right
                if isinstance(var,ast.BinOp) and isinstance(var.op,ast.Pow):
                    degree=integer(var.right,8);var=var.left
                if not isinstance(var,ast.Name):self.error(item,invalid)
                if sym_name is not None and var.id!=sym_name:self.error(var,invalid)
                if sym_name is None:
                    sym_name=var.id;sym_code=self.require(self.expr(var,scope),Type.SYMPY_SYMBOL,var)
                terms.append(f"({degree}_u8, {coeff}_u64)")
            self.needs_sympy=True
            sym="None" if sym_code is None else f"Some({sym_code})"
            return Value(Type.SYMPY_POLY,f"py_sympy::add({sym}, &[{', '.join(terms)}], {self.location(node)})")
        if binding==("sympy","diff"):
            if (self.sympy_symbol_call is None or scope.signature is not None or len(node.args)!=2 or node.keywords
                    or not isinstance(node.args[1],ast.Name)):
                self.error(node,"sympy.diff requires a bounded polynomial and stored Symbol")
            poly=self.require(self.expr(node.args[0],scope),Type.SYMPY_POLY,node.args[0])
            variable=self.require(self.expr(node.args[1],scope),Type.SYMPY_SYMBOL,node.args[1])
            return Value(Type.SYMPY_POLY,f"({poly}).diff(&({variable}), {self.location(node)})")
        if binding==("llvmlite","IntType"):
            invalid="llvmlite.ir.IntType requires one literal int width from 1 to 1024"
            if len(node.args)!=1 or node.keywords:self.error(node,invalid)
            literal=node.args[0]
            if isinstance(literal,ast.UnaryOp) and isinstance(literal.op,ast.UAdd):literal=literal.operand
            if (not isinstance(literal,ast.Constant) or type(literal.value) is not int
                    or not 1<=literal.value<=1024):
                self.error(node,invalid)
            self.needs_llvmlite=True
            return Value(Type.LLVM_INT_TYPE,f"py_llvmlite::int_type({literal.value}_i128, {self.location(node)})")
        if binding==("numba","njit"):
            self.error(node,"numba.njit is supported only as one bare static decorator")
        if binding==("bottleneck","nanmean"):
            invalid="bottleneck requires immediate nanmean(numpy.array(literal finite f64/np.nan list,dtype=numpy.float64))"
            if (len(node.args)!=1 or node.keywords or not isinstance(ctor:=node.args[0],ast.Call)
                    or self.module_member(ctor.func)!=("numpy","array")
                    or len(ctor.args)!=1 or len(ctor.keywords)!=1 or ctor.keywords[0].arg!="dtype"
                    or not isinstance(ctor.keywords[0].value,ast.Attribute)
                    or self.module_member(ctor.keywords[0].value)!=("numpy","float64")
                    or not isinstance(src:=ctor.args[0],ast.List) or len(src.elts)>256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                if isinstance(item,ast.Attribute) and self.module_member(item)==("numpy","nan"):
                    values.append("f64::from_bits(0x7ff8000000000000_u64)");continue
                literal=item;negative=False
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    negative=isinstance(item.op,ast.USub);literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                    self.error(item,invalid)
                n=-literal.value if negative else literal.value
                values.append(f"{n!r}_f64")
            self.needs_bottleneck=True
            return Value(Type.FLOAT,f"py_bottleneck::nanmean(&[{', '.join(values)}], {self.location(node)})")
        if binding==("numexpr","evaluate"):
            self.error(node,"numexpr requires immediate len, shape[0/-1], or float(result[index]) projection")
        if binding==("duckdb","connect"):
            self.error(node,"duckdb requires immediate connect/execute/fetchall literal parameter projection")
        if binding==("pyarrow","int64"):
            self.error(node,"pyarrow.int64() is supported only as explicit array type marker")
        if binding==("pyarrow","array"):
            invalid="pyarrow.array requires a flat literal signed64 int/None list (0..256) with explicit type=pyarrow.int64()"
            if (len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="type"
                    or not isinstance(dtype:=node.keywords[0].value,ast.Call)
                    or self.module_member(dtype.func)!=("pyarrow","int64") or dtype.args or dtype.keywords
                    or not isinstance(src:=node.args[0],ast.List) or len(src.elts)>256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                if isinstance(item,ast.Constant) and item.value is None:
                    values.append("None");continue
                factor=1;literal=item
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    factor=-1 if isinstance(item.op,ast.USub) else 1;literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not int:
                    self.error(item,invalid)
                n=factor*literal.value
                if not -(1<<63)<=n<(1<<63):self.error(item,invalid)
                values.append(f"Some({n}_i128)")
            self.needs_pyarrow=True
            return Value(Type.PYARROW_ARRAY,f"py_pyarrow::array(&[{', '.join(values)}], {self.location(node)})")
        if (isinstance(node.func,ast.Attribute)
                and ((isinstance(receiver_node:=node.func.value,ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind==Type.PYARROW_ARRAY)
                     or (isinstance(receiver_node,ast.Call)
                         and self.module_member(receiver_node.func)==("pyarrow","array")))):
            if node.func.attr!="to_pylist" or node.args or node.keywords:
                self.error(node,"pyarrow Array supports only zero-argument to_pylist()")
            array=self.require(self.expr(receiver_node,scope),Type.PYARROW_ARRAY,receiver_node)
            return Value(Type.PYARROW_LIST,f"({array}).to_pylist()")
        if binding==("polars","Int64"):
            self.error(node,"polars.Int64 is supported only as explicit dtype marker")
        if binding==("polars","Series"):
            invalid="polars.Series requires a flat literal signed64 int/None list (0..256) with explicit dtype=polars.Int64"
            if (len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="dtype"
                    or self.module_member(node.keywords[0].value)!=("polars","Int64")
                    or not isinstance(src:=node.args[0],ast.List) or len(src.elts)>256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                if isinstance(item,ast.Constant) and item.value is None:
                    values.append("None");continue
                factor=1;literal=item
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    factor=-1 if isinstance(item.op,ast.USub) else 1;literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not int:
                    self.error(item,invalid)
                n=factor*literal.value
                if not -(1<<63)<=n<(1<<63):self.error(item,invalid)
                values.append(f"Some({n}_i128)")
            self.needs_polars=True
            return Value(Type.POLARS_SERIES,f"py_polars::series(&[{', '.join(values)}], {self.location(node)})")
        if (isinstance(node.func,ast.Attribute)
                and ((isinstance(receiver_node:=node.func.value,ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind==Type.POLARS_SERIES)
                     or (isinstance(receiver_node,ast.Call)
                         and self.module_member(receiver_node.func)==("polars","Series")))):
            if node.func.attr not in ("sum","to_list") or node.args or node.keywords:
                self.error(node,"polars Series supports only zero-argument sum() and to_list()")
            series=self.require(self.expr(receiver_node,scope),Type.POLARS_SERIES,receiver_node)
            kind=Type.INT if node.func.attr=="sum" else Type.POLARS_LIST
            return Value(kind,f"({series}).{node.func.attr}()")
        if binding == ("pandas","Series"):
            invalid="pandas.Series requires a flat literal signed64 int/None list (0..256) with explicit dtype='Int64'"
            if (len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="dtype"
                    or not isinstance(dtype:=node.keywords[0].value,ast.Constant)
                    or type(dtype.value) is not str or dtype.value!="Int64"
                    or not isinstance(src:=node.args[0],ast.List) or len(src.elts)>256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                if isinstance(item,ast.Constant) and item.value is None:
                    values.append("None");continue
                factor=1;literal=item
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    factor=-1 if isinstance(item.op,ast.USub) else 1;literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not int:
                    self.error(item,invalid)
                n=factor*literal.value
                if not -(1<<63)<=n<(1<<63):self.error(item,invalid)
                values.append(f"Some({n}_i128)")
            self.needs_pandas=True
            return Value(Type.PANDAS_SERIES,f"py_pandas::series(&[{', '.join(values)}], {self.location(node)})")
        if (isinstance(node.func,ast.Attribute)
                and ((isinstance(receiver_node:=node.func.value,ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind==Type.PANDAS_SERIES)
                     or (isinstance(receiver_node,ast.Call)
                         and self.module_member(receiver_node.func)==("pandas","Series")))):
            invalid="pandas Series supports only sum(skipna=True) with explicit literal True"
            if (node.func.attr!="sum" or node.args or len(node.keywords)!=1 or node.keywords[0].arg!="skipna"
                    or not isinstance(flag:=node.keywords[0].value,ast.Constant) or flag.value is not True):
                self.error(node,invalid)
            series=self.require(self.expr(receiver_node,scope),Type.PANDAS_SERIES,receiver_node)
            return Value(Type.PANDAS_SCALAR,f"({series}).sum()")
        if binding == ("scipy","expit"):
            self.error(node,"scipy expit requires immediate len, shape[0/-1], or float(result[index]) projection")
        if binding == ("numpy","int64"):
            self.error(node,"numpy.int64 is supported only as explicit dtype marker")
        if binding == ("numpy","array"):
            invalid="numpy.array requires literal flat signed64 integers (0..256) and explicit dtype=numpy.int64"
            if (len(node.args)!=1 or len(node.keywords)!=1 or node.keywords[0].arg!="dtype"
                    or self.module_member(node.keywords[0].value)!=("numpy","int64")
                    or not isinstance(src:=node.args[0],ast.List) or len(src.elts)>256):
                self.error(node,invalid)
            values=[]
            for item in src.elts:
                factor=1;literal=item
                if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                    factor=-1 if isinstance(item.op,ast.USub) else 1;literal=item.operand
                if not isinstance(literal,ast.Constant) or type(literal.value) is not int:
                    self.error(item,invalid)
                n=factor*literal.value
                if not -(1<<63)<=n<(1<<63):self.error(item,invalid)
                values.append(f"{n}_i128")
            self.needs_numpy=True
            return Value(Type.NUMPY_ARRAY,f"py_numpy::array(&[{', '.join(values)}], {self.location(node)})")
        if (binding==("numpy","sum") or (isinstance(node.func,ast.Attribute)
                and ((isinstance(receiver_node:=node.func.value,ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind==Type.NUMPY_ARRAY)
                     or (isinstance(receiver_node,ast.Call)
                         and self.module_member(receiver_node.func)==("numpy","array"))))):
            invalid="numpy supports only sum with explicit dtype=numpy.int64"
            top=binding==("numpy","sum")
            if (len(node.args)!=(1 if top else 0) or not top and node.func.attr!="sum"
                    or len(node.keywords)!=1 or node.keywords[0].arg!="dtype"
                    or self.module_member(node.keywords[0].value)!=("numpy","int64")):
                self.error(node,invalid)
            recv=node.args[0] if top else receiver_node
            array=self.require(self.expr(recv,scope),Type.NUMPY_ARRAY,recv)
            return Value(Type.NUMPY_SCALAR,f"({array}).sum()")
        if binding == ("dotenv","dotenv_values"):
            invalid="dotenv requires dotenv_values(stream=io.StringIO(literal assignments), interpolate=False)"
            if node.args or len(node.keywords)!=2 or {kw.arg for kw in node.keywords}!={"stream","interpolate"}:
                self.error(node,invalid)
            options={kw.arg:kw.value for kw in node.keywords}
            stream,flag=options["stream"],options["interpolate"]
            if (not isinstance(flag,ast.Constant) or flag.value is not False
                    or not isinstance(stream,ast.Call) or not isinstance(stream.func,ast.Attribute)
                    or self.module_member(stream.func)!=("io","StringIO")
                    or len(stream.args)!=1 or stream.keywords
                    or not isinstance(src:=stream.args[0],ast.Constant) or type(src.value) is not str):
                self.error(node,invalid)
            s=src.value
            if not s.isascii() or len(s)>4096:self.error(src,invalid)
            if s:
                lines=s.split("\n")
                if lines[-1]=="":lines.pop()
                if not 1<=len(lines)<=32:self.error(src,invalid)
                for i,line in enumerate(lines):
                    if line.endswith("\r") and (i+1<len(lines) or s.endswith("\n")):line=line[:-1]
                    if re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}=[A-Za-z0-9_.:/@+\-]{0,64}",line) is None:
                        self.error(src,invalid)
            self.needs_dotenv=True
            return Value(Type.DOTENV_MAP,f"py_dotenv::values({rust_string(s)}, {self.location(node)})")
        if binding == ("sqlglot","parse_one"):
            self.error(node,"sqlglot requires immediate parse_one(literal simple SELECT column FROM table).sql()")
        if binding == ("sqlparse","split"):
            invalid="sqlparse.split requires one literal bounded simple SELECT statement sequence"
            if (len(node.args)!=1 or node.keywords or not isinstance(src:=node.args[0],ast.Constant) or type(src.value) is not str):
                self.error(node,invalid)
            s=src.value
            if not s.isascii() or not 1<=len(s)<=4096:self.error(src,invalid)
            ws=" \t\r\n";cursor=0;count=0
            token=re.compile(r"SELECT[ \t\r\n]+(?:[0-9]{1,16}|'(?:''|[ -&(-\[\]-~]){0,128}')[ \t\r\n]*",re.ASCII|re.IGNORECASE)
            while cursor<len(s):
                while cursor<len(s) and s[cursor] in ws:cursor+=1
                if cursor==len(s):break
                m=token.match(s,cursor)
                count+=1
                if m is None or count>16:self.error(src,invalid)
                cursor=m.end()
                if cursor<len(s):
                    if s[cursor]!=";":self.error(src,invalid)
                    cursor+=1
            if not count:self.error(src,invalid)
            self.needs_sqlparse=True
            return Value(Type.SQLPARSE_NAMES,f"py_sqlparse::split({rust_string(s)}, {self.location(node)})")
        if binding == ("pycparser","CParser"):
            self.error(node,"pycparser requires immediate CParser().parse(literal int declaration).ext[0].name")
        if binding == ("parsy","string"):
            self.error(node,"parsy requires immediate string(literal).parse(literal)")
        if binding == ("parsimonious","Grammar"):
            self.error(node,"parsimonious requires immediate Grammar(...).parse(...).text/start/end")
        if binding == ("pyparsing","Word"):
            self.error(node,"pyparsing requires immediate Word(nums).parse_string(...)[index] or len projection")
        if binding == ("lark","Lark"):
            self.error(node,"lark.Lark requires immediate fixed parse(literal).pretty()")
        if binding == ("markdownify","markdownify"):
            invalid="markdownify outside bounded single emphasis tag grammar"
            if (len(node.args)!=1 or node.keywords or not isinstance(src:=node.args[0],ast.Constant) or type(src.value) is not str):
                self.error(node,"markdownify requires one positional literal Unicode str")
            source=src.value
            try:size=len(source.encode("utf-8"))
            except UnicodeError:self.error(src,invalid)
            if size>4096:self.error(src,invalid)
            body=None
            for tag in ("strong","b","em","i"):
                start="<"+tag+">";end="</"+tag+">"
                if source.startswith(start) and source.endswith(end):
                    body=source[len(start):-len(end)];break
            if body is None:self.error(src,invalid)
            ix=count=0
            while ix<len(body):
                c=body[ix];count+=1
                if count>256:self.error(src,invalid)
                if c=="&":
                    entity=next((e for e in ("&amp;","&quot;","&#39;") if body.startswith(e,ix)),None)
                    if entity is None:self.error(src,invalid)
                    ix+=len(entity)
                else:
                    n=ord(c)
                    if not (32<=n<=126 or 0xa1<=n<=0xff or 0x400<=n<=0x4ff) or c in "<>&/\\:@[]`":
                        self.error(src,invalid)
                    ix+=1
            self.needs_markdownify=True
            return Value(Type.STR,f"py_markdownify::markdownify({rust_string(source)}, {self.location(node)})")
        if binding == ("markdown", "markdown"):
            return self.markdown_render(node)
        if binding == ("chess", "Board"):
            if scope.signature is not None or node.args or node.keywords:
                self.error(node,"chess requires main-scope Board() without arguments")
            self.needs_chess=True
            return Value(Type.CHESS_BOARD,"py_chess::Board::new()")
        if (isinstance(node.func,ast.Attribute)
                and ((isinstance(receiver_node:=node.func.value,ast.Name)
                      and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind == Type.CHESS_BOARD)
                     or (isinstance(receiver_node,ast.Call)
                         and self.module_member(receiver_node.func)==("chess","Board")))):
            if (scope.signature is not None or node.func.attr!="fen" or node.args or node.keywords):
                self.error(node,"chess Board supports zero-argument fen() and standalone named push_uci(literal)")
            receiver=self.require(self.expr(receiver_node,scope),Type.CHESS_BOARD,receiver_node)
            return Value(Type.STR,f"({receiver}).fen()")
        if binding == ("striprtf", "rtf_to_text"):
            if len(node.args)!=1 or node.keywords or not isinstance(arg:=node.args[0],ast.Constant) or type(arg.value) is not str:
                self.error(node,"striprtf requires one positional literal printable ASCII RTF str")
            source=arg.value
            if not 1<=len(source)<=4096 or any(not 32<=ord(c)<=126 for c in source):
                self.error(arg,"striprtf RTF literal must be printable ASCII 1..4096 bytes")
            self.needs_striprtf=True
            return Value(Type.STR,f"py_striprtf::rtf_to_text({rust_string(source)}, {self.location(node)})")
        if binding == ("lxml", "fromstring"):
            self.error(node, "lxml fromstring requires immediate .tag or .text projection")
        if binding == ("xml", "fromstring"):
            return self.xml_fromstring(node)
        if binding == ("email", "format_datetime"):
            return self.email_format_datetime(node)
        if binding and binding[0] == "ntpath" and binding[1] in ("splitdrive", "basename"):
            return self.ntpath_call(node, scope, binding[1])
        if binding and binding[0] == "posixpath" and binding[1] in ("join", "basename"):
            return self.posixpath_call(node, scope, binding[1])
        if binding == ("urllib", "quote"):
            return self.urllib_quote(node, scope)
        if binding == ("time", "gmtime"):
            return self.time_gmtime(node)
        if binding == ("http", "HTTPStatus"):
            self.error(node, "use http.HTTPStatus(integer literal).phrase immediately")
        if binding == ("pathlib", "PurePosixPath"):
            self.error(node, "use pathlib.PurePosixPath(...).name, .suffix or .parts immediately")
        if binding == ("ipaddress", "IPv4Address"):
            self.error(node, "use ipaddress.IPv4Address(ASCII string literal).compressed immediately")
        if binding == ("uuid", "UUID"):
            self.error(node, "use uuid.UUID(ASCII string literal).hex immediately")
        if binding == ("pytz_deprecation_shim", "timezone"):
            self.error(node, "use pytz_deprecation_shim.timezone('UTC').utcoffset(...) immediately")
        if binding == ("zoneinfo", "ZoneInfo"):
            self.error(node, "use zoneinfo.ZoneInfo('UTC').utcoffset(...) immediately")
        if isinstance(node.func, ast.Attribute):
            receiver = node.func.value
            if isinstance(receiver, ast.Call) and self.module_member(receiver.func) == ("pytz_deprecation_shim", "timezone"):
                return self.shim_utcoffset(node, receiver)
            if isinstance(receiver, ast.Call) and self.module_member(receiver.func) == ("zoneinfo", "ZoneInfo"):
                return self.zoneinfo_utcoffset(node, receiver)
            if node.func.attr == "total_seconds":
                if node.args or node.keywords:
                    self.error(node, "UTC timedelta total_seconds takes no arguments")
                value = self.require(self.expr(receiver, scope), Type.ZONE_OFFSET, receiver)
                return Value(Type.FLOAT, f"({value}).total_seconds()")
            if (isinstance(receiver, ast.BinOp) and isinstance(receiver.left, ast.Call)
                    and isinstance(receiver.left.func, ast.Attribute) and receiver.left.func.attr == "fromisoformat"
                    and self.module_member(receiver.left.func.value) == ("datetime", "date")
                    and isinstance(receiver.right, ast.Call)
                    and self.module_member(receiver.right.func) == ("dateutil", "relativedelta")):
                return self.dateutil_isoformat(node, receiver)
            if (isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Attribute)
                    and receiver.func.attr == "fromisoformat"
                    and self.module_member(receiver.func.value) == ("datetime", "date")):
                return self.date_isoformat(node, receiver)
            if self.module_member(receiver) == ("datetime", "date"):
                self.error(node, "use datetime.date.fromisoformat(literal).isoformat() immediately")
        if binding == ("decorator", "decorator"):
            self.error(node, "decorator() is supported only in a top-level @decorator(caller) declaration")
        if binding == ("tqdm", "tqdm"):
            self.error(node, "use tqdm directly in a for loop with literal disable=True")
        if binding == ("toolz", "partition_all"):
            self.error(node, "use toolz.partition_all directly in a for loop")
        if binding == ("six", "iteritems"):
            self.error(node, "use six.iteritems directly in a two-name for loop")
        if binding == ("boltons", "chunked"):
            self.error(node, "use boltons.iterutils.chunked directly in a for loop")
        if binding == ("more_itertools", "chunked"):
            self.error(node, "use more_itertools.chunked directly in a for loop")
        if binding == ("dateutil", "relativedelta"):
            self.error(node, "use (date.fromisoformat(literal) + relativedelta(months=1)).isoformat() immediately")
        if binding and binding[0] == "datetime":
            if binding[1] == "date":
                self.error(node, "use datetime.date.fromisoformat(literal).isoformat() immediately")
            self.error(node, "datetime is supported only inside email.utils.format_datetime")
        if isinstance(node.func, ast.Attribute) and node.func.attr == "findtext":
            return self.xml_findtext(node, scope)
        if binding == ("html", "escape"):
            if not 1 <= len(node.args) <= 2 or any(isinstance(a, ast.Starred) for a in node.args):
                self.error(node, "html.escape requires a positional str and optional literal bool quote")
            if node.keywords and (len(node.args) != 1 or len(node.keywords) != 1 or node.keywords[0].arg != "quote"):
                self.error(node, "html.escape accepts only the unique optional quote argument")
            flag = (node.args[1] if len(node.args) == 2 else
                    node.keywords[0].value if node.keywords else None)
            if flag is not None and not (isinstance(flag, ast.Constant) and type(flag.value) is bool):
                self.error(flag, "html.escape quote must be a literal bool")
            quoted = "true" if flag is None or flag.value else "false"
            source = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_html = True
            return Value(Type.STR, f"py_html::escape(&({source}), {quoted})")
        if binding == ("toml", "loads"):
            return self.legacy_toml_loads(node)
        if binding == ("tomli", "loads"):
            return self.legacy_toml_loads(node, "tomli")
        if binding == ("tomli_w", "dumps"):
            return self.tomli_w_dumps(node, scope)
        if binding == ("tomlkit", "dumps"):
            return self.tomlkit_roundtrip(node)
        if binding == ("tomlkit", "parse"):
            self.error(node, "use tomlkit.parse(literal) immediately within tomlkit.dumps")
        if binding == ("tomllib", "loads"):
            return self.toml_loads(node)
        if binding == ("configparser", "ConfigParser"):
            if not (not node.args and len(node.keywords) == 1
                    and node.keywords[0].arg == "interpolation"
                    and isinstance(node.keywords[0].value, ast.Constant)
                    and node.keywords[0].value.value is None):
                self.error(node, "use ConfigParser(interpolation=None), without other arguments")
            self.needs_config = True
            return Value(Type.CONFIG, "py_config::Parser::new()")
        if binding == ("shlex", "split"):
            if not 1 <= len(node.args) <= 3 or any(isinstance(a, ast.Starred) for a in node.args):
                self.error(node, "shlex.split requires a positional str and optional literal default flags")
            defaults = {"comments": False, "posix": True}
            options = list(zip(defaults, node.args[1:]))
            options.extend((kw.arg, kw.value) for kw in node.keywords)
            seen = set()
            for key, arg in options:
                if key not in defaults or key in seen:
                    self.error(node, "shlex.split accepts only the unique optional comments and posix flags")
                seen.add(key)
                if not (isinstance(arg, ast.Constant) and arg.value is defaults[key]):
                    self.error(arg, f"shlex.split requires the literal {key}={defaults[key]}")
            source = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_shlex = True
            return Value(Type.TOKENS, f"py_shlex::split(&({source}), {self.location(node)})")
        if binding == ("fnmatch", "fnmatchcase"):
            return self.fnmatchcase(node, scope)
        if binding == ("re", "fullmatch"):
            self.error(node, "re.fullmatch is supported only in direct truth tests or an identity test with None")
        if binding == ("codecs", "decode"):
            if len(node.args) != 3 or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                self.error(node, "codecs.decode requires three positional arguments: bytes, 'utf-8', 'strict'")
            source, encoding, errors = node.args
            for option, required in ((encoding, "utf-8"), (errors, "strict")):
                if not (isinstance(option, ast.Constant) and type(option.value) is str and option.value == required):
                    self.error(option, f"codecs.decode requires the literal {required!r} in this subset")
            # Preserve the input evaluation and its source location exactly once.
            # The other two arguments are literals, so have no side effects.
            value = self.require(self.expr(source, scope), Type.BYTES, source)
            self.needs_codecs = self.needs_bytes = True
            return Value(Type.STR, f"py_codecs::decode({value}, {self.location(node)})")
        if binding == ("shutil", "copyfile"):
            if len(node.args) != 2 or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                self.error(node, "shutil.copyfile requires two positional str expressions")
            src = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            dst = self.require(self.expr(node.args[1], scope), Type.STR, node.args[1])
            self.needs_shutil = True
            return Value(Type.STR, f"py_shutil::copyfile({src}, {dst}, {self.location(node)})")
        if binding == ("os", "getcwd"):
            if node.args or node.keywords:
                self.error(node, "os.getcwd requires no arguments")
            self.needs_os = True
            return Value(Type.STR, f"py_os::getcwd({self.location(node)})")
        if binding == ("os", "getenv"):
            if len(node.args) not in (1, 2) or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                self.error(node, "os.getenv requires one or two positional arguments: str and optional str or literal None")
            key = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
            self.needs_os = True
            if len(node.args) == 1 or (isinstance(node.args[1], ast.Constant) and node.args[1].value is None):
                return Value(Type.ENV_TEXT, f"py_os::getenv(&({key}), {self.location(node)})")
            default = self.require(self.expr(node.args[1], scope), Type.STR, node.args[1])
            return Value(Type.STR, f"py_os::getenv_default(&({key}), {default}, {self.location(node)})")
        if binding == ("logging", "getLogger"):
            if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                    or type(node.args[0].value) is not str
                    or node.args[0].value == "root"
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", node.args[0].value)):
                self.error(node, "logging.getLogger requires one positional literal ASCII name (1..64, non-root, no dots)")
            self.needs_logging = True
            return Value(Type.LOGGING_LOGGER, f"py_logging::Logger::get({rust_string(node.args[0].value)}, {self.location(node)})")
        if binding == ("logging", "StreamHandler"):
            if node.args or node.keywords:
                self.error(node, "logging.StreamHandler requires no arguments (default stderr only)")
            self.needs_logging = True
            return Value(Type.LOGGING_HANDLER, "py_logging::Handler::new()")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"addHandler", "warning"}
                and any(mod == "logging" for mod, _ in self.imports.values())):
            self.error(node, "logging.addHandler and warning are supported only as stand-alone statements")
        if binding == ("argparse", "ArgumentParser"):
            if node.args or len(node.keywords) > 1:
                self.error(node, "argparse.ArgumentParser accepts only optional literal prog=")
            prog = "None"
            if node.keywords:
                arg = node.keywords[0]
                if (arg.arg != "prog" or not isinstance(arg.value, ast.Constant)
                        or type(arg.value.value) is not str
                        or not re.fullmatch(r"[A-Za-z0-9._-]{1,24}", arg.value.value)):
                    self.error(arg, "argparse prog must be a 1..24 ASCII program name")
                prog = f"Some({rust_string(arg.value.value)})"
            self.needs_argparse = self.needs_sys = True
            return Value(Type.ARGPARSE_PARSER, f"py_argparse::Parser::new({prog})")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"add_argument", "parse_args"}
                and any(mod == "argparse" for mod, _ in self.imports.values())):
            receiver = self.require(self.expr(node.func.value, scope), Type.ARGPARSE_PARSER, node.func.value)
            if node.func.attr != "parse_args":
                self.error(node, "argparse.add_argument is supported only as a stand-alone statement")
            if node.args or node.keywords:
                self.error(node, "argparse.parse_args() takes no arguments in this subset")
            return Value(Type.ARGPARSE_NAMESPACE, f"({receiver}).parse_args({self.location(node)})")
        if binding == ("sqlite3", "connect"):
            if (len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Constant)
                    or type(node.args[0].value) is not str or node.args[0].value != ":memory:"):
                self.error(node, "sqlite3.connect requires the single positional literal ':memory:'")
            self.needs_sqlite3 = True
            return Value(Type.SQL_CONNECTION, "py_sqlite3::Connection::new()")
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "fetchone"
                and any(mod == "sqlite3" for mod, _ in self.imports.values())):
            execute = node.func.value
            if (node.args or node.keywords or not isinstance(execute, ast.Call)
                    or not isinstance(execute.func, ast.Attribute) or execute.func.attr != "execute"
                    or execute.keywords or len(execute.args) != 2):
                self.error(node, "sqlite3 requires immediate execute(literal SELECT, inline parameters).fetchone()")
            receiver_ast = execute.func.value
            receiver = self.require(self.expr(receiver_ast, scope), Type.SQL_CONNECTION, receiver_ast)
            query, params = execute.args
            if (not isinstance(query, ast.Constant) or type(query.value) is not str
                    or len(query.value) > 1024 or not query.value.isascii()
                    or re.fullmatch(r"[ \t\r\n]*SELECT[ \t\r\n]+\?(?:[ \t\r\n]*,[ \t\r\n]*\?){0,15}[ \t\r\n]*;?[ \t\r\n]*",
                                    query.value, flags=re.ASCII | re.IGNORECASE) is None):
                self.error(query, "sqlite3 subset requires literal SELECT with 1..16 anonymous ? projections (<=1024 ASCII bytes)")
            if not isinstance(params, (ast.List, ast.Tuple)) or len(params.elts) != query.value.count("?"):
                self.error(params, "sqlite3 requires an inline list or tuple of exactly one parameter per ?")
            arguments = []
            for item in params.elts:
                value = self.expr(item, scope)
                if value.kind == Type.BOOL:
                    arguments.append(f"if {value.text} {{ 1_i128 }} else {{ 0_i128 }}")
                else:
                    arguments.append(self.require(value, Type.INT, item))
            return Value(Type.SQL_ROW, f"({receiver}).select(vec![{', '.join(arguments)}], {self.location(execute)})")
        if binding == ("tarfile", "open"):
            if node.args or len(node.keywords) != 2 or {kw.arg for kw in node.keywords} != {"fileobj", "mode"}:
                self.error(node, "tarfile.open requires fileobj=inline BytesIO(bytes) and mode='r:'")
            options = {kw.arg: kw.value for kw in node.keywords}
            mode = options["mode"]
            source = options["fileobj"]
            if not isinstance(mode, ast.Constant) or mode.value != "r:":
                self.error(mode, "tarfile.open requires literal mode='r:'")
            if (not isinstance(source, ast.Call) or self.module_member(source.func) != ("io", "BytesIO")
                    or len(source.args) != 1 or source.keywords or isinstance(source.args[0], ast.Starred)):
                self.error(source, "tarfile.open requires inline BytesIO(one positional bytes expression)")
            data = self.require(self.expr(source.args[0], scope), Type.BYTES, source.args[0])
            self.needs_tarfile = self.needs_bytes = True
            return Value(Type.TAR_ARCHIVE, f"py_tarfile::Archive::new({data}, {self.location(node)})")
        if binding == ("zipfile", "ZipFile"):
            if len(node.args) != 1 or node.keywords or not isinstance(node.args[0], ast.Call):
                self.error(node, "ZipFile requires a single inline io.BytesIO(bytes) source")
            source = node.args[0]
            if (self.module_member(source.func) != ("io", "BytesIO") or len(source.args) != 1
                    or source.keywords or isinstance(source.args[0], ast.Starred)):
                self.error(source, "ZipFile requires inline BytesIO(one positional bytes expression)")
            data = self.require(self.expr(source.args[0], scope), Type.BYTES, source.args[0])
            self.needs_zipfile = self.needs_bytes = True
            return Value(Type.ZIP_ARCHIVE, f"py_zipfile::Archive::new({data}, {self.location(node)})")
        if binding == ("io", "BytesIO"):
            if len(node.args) > 1 or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                self.error(node, "io.BytesIO requires zero or one positional bytes expression")
            data = (self.require(self.expr(node.args[0], scope), Type.BYTES, node.args[0])
                    if node.args else "py_bytes::Bytes::from_slice(&[])")
            self.needs_io = self.needs_bytes = True
            return Value(Type.IO_BUFFER, f"py_io::Buffer::new({data}, {self.location(node)})")
        if binding == ("array", "array"):
            if not (len(node.args) == 1 and not node.keywords and isinstance(node.args[0], ast.Constant)
                    and type(node.args[0].value) is str and node.args[0].value == "B"):
                self.error(node, "array.array accepts only the literal 'B', with no initializer")
            self.needs_array = self.needs_bytes = True
            return Value(Type.BYTE_ARRAY, "py_array::UnsignedBytes::new()")
        if binding in (("struct", "pack"), ("struct", "unpack")):
            return self.struct_call(binding[1], node, scope)
        if binding in BYTE_CODEC_CALLS:
            return self.byte_codec_call(node, scope)
        if binding == ("contextlib", "nullcontext"):
            self.error(node, "contextlib.nullcontext is supported only in a direct single-item with statement")
        if binding == ("tempfile", "TemporaryDirectory"):
            self.error(node, "tempfile.TemporaryDirectory is supported only in a direct with/as statement")
        if binding == ("glob", "iglob"):
            self.error(node, "glob.iglob is supported only in a direct for loop header")
        if binding == ("csv", "reader"):
            self.error(node, "csv.reader is supported only in a direct for loop header")
        if binding in (("msgpack", "packb"), ("msgpack", "unpackb")):
            return self.msgpack_call(binding[1], node, scope)
        if binding == ("simplejson", "loads"):
            return self.simplejson_loads(node)
        if binding == ("simplejson", "dumps"):
            return self.json_call(node, scope, "simplejson")
        if binding in (("msgspec", "encode"), ("msgspec", "decode")):
            return self.msgspec_call(binding[1], node, scope)
        if binding in (("orjson", "loads"), ("orjson", "dumps")):
            return self.orjson_call(binding[1], node, scope)
        if binding == ("jsonpatch", "apply_patch"):
            if self.jsonpatch_object_call(node):
                self.error(node, "jsonpatch object result requires direct known key/len/bool projection")
            return self.jsonpatch_array(node, scope)
        if binding == ("jsonpickle", "encode"):
            return self.jsonpickle_encode(node, scope)
        if binding == ("fastjsonschema", "compile"):
            self.error(node, "fastjsonschema compile must be called immediately with a literal instance")
        if binding in (("referencing", "Registry"), ("referencing", "Resource")):
            self.error(node, "referencing requires direct Registry().with_resource(...).contents(...) projection")
        if binding == ("jsonpointer", "resolve_pointer"):
            return self.jsonpointer_result(node)
        if binding == ("jsonschema", "Draft202012Validator"):
            self.error(node, "jsonschema validator must be used directly with .is_valid(literal instance)")
        if binding == ("tinycss2", "parse_declaration_list"):
            self.error(node, "tinycss2 requires immediate len/bool or indexed metadata projection")
        if binding == ("webencodings", "lookup"):
            self.error(node, "webencodings.lookup requires immediate .name projection")
        if binding == ("bs4", "BeautifulSoup"):
            self.error(node, "bs4.BeautifulSoup requires immediate find('title').get_text()")
        if binding == ("xmltodict", "parse"):
            self.error(node, "xmltodict.parse requires immediate known literal root/field projection")
        if binding == ("jmespath", "search"):
            return self.jmespath_search(node)
        if binding == ("cbor2", "dumps"):
            return self.cbor2_dump(node, scope)
        if binding == ("cbor2", "loads"):
            return self.cbor2_load(node)
        if binding == ("json5", "loads"):
            self.error(node, "use json5.loads(literal)[known literal str key], len(...) or bool(...) immediately")
        if binding == ("ujson", "dumps"):
            return self.ujson_dump(node)
        if binding == ("ujson", "loads"):
            self.error(node, "use ujson.loads(literal)[known literal str key], len(...) or bool(...) immediately")
        if binding == ("json", "dumps"):
            return self.json_call(node, scope)
        if binding == ("pprint", "pformat"):
            return self.pprint_call(node, scope)
        if binding == ("difflib", "SequenceMatcher"):
            self.error(node, "difflib.SequenceMatcher must be used with an immediate .ratio() call")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("difflib", "SequenceMatcher")):
            return self.sequence_ratio(node.func.value, node.func, node, scope)
        if binding == ("types", "SimpleNamespace"):
            return self.namespace_call(node, scope)
        if name in self.pydantic_models:
            model = self.pydantic_models[name]
            schema = dict(model.fields)
            if node.args or len(node.keywords) != len(schema) or {k.arg for k in node.keywords} != set(schema):
                self.error(node, "BaseModel requires exactly the named required fields as keyword arguments")
            pairs = []
            positions = {key: i for i, (key, _) in enumerate(model.fields)}
            for kw in node.keywords:
                kind = schema[kw.arg]
                arg = self.require(self.expr(kw.value, scope), kind, kw.value)
                variant = "Int" if kind == Type.INT else "Str"
                pairs.append(f"({positions[kw.arg]}_usize, ({rust_string(kw.arg)}, py_pydantic::Field::{variant}({arg})))")
            self.needs_pydantic = True
            return Value(model, f"py_pydantic::Model::new(vec![{', '.join(pairs)}])")
        if (binding is None and isinstance(node.func, ast.Attribute)
                and node.func.attr == "model_dump" and self.pydantic_models):
            model = self.expr(node.func.value, scope)
            if not isinstance(model.kind, PydanticModelType) or node.args or node.keywords:
                self.error(node, "only supported BaseModel.model_dump() with zero arguments")
            self.needs_pydantic = True
            return Value(PydanticMapType(frozenset(model.kind.fields)), f"({model.text}).model_dump()")
        if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            self.error(node, "only positional arguments are supported for this call")
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("collections", "Counter")):
            return self.counter_call(node.func.value, node.func.attr, node, scope)
        if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call)
                and self.module_member(node.func.value.func) == ("decimal", "Decimal")):
            constructor = node.func.value
            if node.func.attr != "as_tuple":
                self.error(node.func, "decimal.Decimal supports only .as_tuple() in this subset")
            if node.args:
                self.error(node, "as_tuple() takes no arguments")
            if (len(constructor.args) != 1 or constructor.keywords
                    or isinstance(constructor.args[0], ast.Starred)):
                self.error(constructor, "decimal.Decimal expects one positional str argument")
            arg = constructor.args[0]
            text = self.require(self.expr(arg, scope), Type.STR, arg)
            return Value(Type.DECIMAL_TUPLE,
                         f"py_rt::decimal_tuple(&({text}), {self.location(constructor)})")
        if binding is not None:
            return self.adapter_call(*binding, node, scope)
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "getvalue"
                and any(mod in {"click", "loguru"} for mod, _ in self.imports.values())):
            receiver = self.require(self.expr(node.func.value, scope), Type.CLICK_STREAM, node.func.value)
            if node.args or node.keywords:
                self.error(node, "click StringIO.getvalue() takes no arguments")
            return Value(Type.STR, f"({receiver}).getvalue()")
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "getnames"
                and any(mod == "tarfile" for mod, _ in self.imports.values())):
            receiver = self.expr(node.func.value, scope)
            if receiver.kind != Type.TAR_ARCHIVE or node.args:
                self.error(node, "expected TarFile.getnames() with no arguments")
            return Value(Type.TAR_NAMES, f"({receiver.text}).getnames()")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"read", "namelist"}
                and any(mod == "zipfile" for mod, _ in self.imports.values())):
            receiver = self.expr(node.func.value, scope)
            if receiver.kind == Type.ZIP_ARCHIVE:
                if node.func.attr == "namelist" and not node.args:
                    return Value(Type.ZIP_NAMES, f"({receiver.text}).namelist()")
                if node.func.attr == "read" and len(node.args) == 1:
                    name = self.require(self.expr(node.args[0], scope), Type.STR, node.args[0])
                    return Value(Type.BYTES, f"({receiver.text}).read({name}, {self.location(node)})")
                self.error(node, "expected ZipFile.namelist() or read(one positional str)")
            if node.func.attr == "namelist":
                self.error(node, "this receiver is not a ZipFile archive")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"read", "seek", "tell"}
                and any(mod == "io" for mod, _ in self.imports.values())):
            receiver = self.expr(node.func.value, scope)
            if receiver.kind != Type.IO_BUFFER:
                self.error(node, "this receiver is not an io.BytesIO")
            method = node.func.attr
            target = receiver.text
            if method == "tell" and not node.args:
                return Value(Type.INT, f"({target}).tell()")
            if method == "read" and len(node.args) <= 1:
                arg = node.args[0] if node.args else None
                n = ("-1_i128" if arg is None or isinstance(arg, ast.Constant) and arg.value is None else
                     self.require(self.expr(arg, scope), Type.INT, arg))
                return Value(Type.BYTES, f"({target}).read({n}, {self.location(node)})")
            if method == "seek" and len(node.args) in (1, 2):
                offset = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
                whence = (self.require(self.expr(node.args[1], scope), Type.INT, node.args[1])
                          if len(node.args) == 2 else "0_i128")
                return Value(Type.INT, f"({target}).seek({offset}, {whence}, {self.location(node)})")
            self.error(node, "expected BytesIO.read([int or None]), seek(int[, int]) or tell()")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"read_string", "get"}
                and any(mod == "configparser" for mod, _ in self.imports.values())):
            receiver = self.expr(node.func.value, scope)
            if receiver.kind != Type.CONFIG:
                self.error(node, "this receiver is not a ConfigParser")
            if node.func.attr == "read_string" and len(node.args) == 1:
                doc = self.config_literal(node.args[0], document=True)
                return Value(Type.NONE, f"({receiver.text}).read_string({doc}, {self.location(node)})")
            if node.func.attr == "get" and len(node.args) == 2:
                sect, key = (self.config_literal(arg, document=False) for arg in node.args)
                return Value(Type.STR, f"({receiver.text}).get({sect}, {key}, {self.location(node)})")
            self.error(node, "expected read_string(literal) or get(literal section, literal option)")
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"append", "tobytes"}
                and any(mod == "array" for mod, _ in self.imports.values())):
            receiver = self.expr(node.func.value, scope)
            if receiver.kind != Type.BYTE_ARRAY:
                self.error(node, "unsupported function call: this receiver is not an array('B')")
            target = receiver.text
            if node.func.attr == "tobytes":
                if node.args:
                    self.error(node, "array.tobytes() takes no arguments")
                return Value(Type.BYTES, f"({target}).tobytes()")
            if len(node.args) != 1:
                self.error(node, "array.append() requires one positional int")
            n = self.require(self.expr(node.args[0], scope), Type.INT, node.args[0])
            return Value(Type.NONE, f"({target}).append({n}, {self.location(node)})")
        if name in self.records:
            record = self.records[name]
            if len(node.args) != len(record.fields):
                self.error(node, f"{name!r} expects {len(record.fields)} positional int fields")
            values = [self.require(self.expr(arg, scope), Type.INT, arg) for arg in node.args]
            return Value(record, f"py_rt::IntRecord::new(&{record.symbol}, [{', '.join(values)}])")
        if name in self.enums:
            self.error(node, "IntEnum lookup by value is not supported; use Class.MEMBER.name or .value")
        if name in self.functions:
            fn = self.functions[name]
            if name in self.numba_functions:
                invalid="numba specialized calls require two positional finite float literals at module scope"
                if scope.signature is not None or len(node.args)!=2 or node.keywords:
                    self.error(node,invalid)
                values=[]
                for item in node.args:
                    literal=item;negative=False
                    if isinstance(item,ast.UnaryOp) and isinstance(item.op,(ast.UAdd,ast.USub)):
                        negative=isinstance(item.op,ast.USub);literal=item.operand
                    if not isinstance(literal,ast.Constant) or type(literal.value) is not float or not math.isfinite(literal.value):
                        self.error(item,invalid)
                    n=-literal.value if negative else literal.value
                    values.append(f"{n!r}_f64")
                return Value(Type.FLOAT,f"{fn.rust_name}({', '.join(values)})")
            if len(node.args) != len(fn.arguments):
                self.error(node, f"{name!r} expects {len(fn.arguments)} positional arguments")
            values = [
                self.require(self.expr(arg, scope), kind, arg)
                for arg, (_, kind) in zip(node.args, fn.arguments)
            ]
            return Value(fn.result, f"{fn.rust_name}({', '.join(values)})")
        if name == "range":
            self.error(node, "range() is supported only in the for loop header")
        if name == "isinstance":
            # A user function or an imported adapter function with this name
            # has already been resolved above. Never treat a rebound name as
            # the builtin, including function locals bound only on a later line.
            if (self.shadowed_builtin(name, scope) or self.declared("__builtins__")
                    or (scope.signature and "__builtins__" in self.main_builtin_stores)):
                self.error(node, "a shadowed isinstance is not the supported builtin")
            if len(node.args) == 2 and self.module_member(node.args[1]) == ("six", "string_types"):
                return self.six_string_test(node, scope)
            return self.integral_test(node, scope)
        if name == "complex":
            # Named user functions / explicitly imported functions won above.
            # Do not silently call the builtin if a module, variable or argument
            # shadows it. Calls from functions with a dynamically rebound module
            # global are deliberately outside the statically resolved subset.
            if self.shadowed_builtin(name, scope):
                self.error(node, "a shadowed complex constructor is not callable in this subset")
            if len(node.args) > 2:
                self.error(node, "complex() accepts at most two positional arguments")
            values = [self.expr(arg, scope) for arg in node.args]
            if len(values) == 1:
                return self.as_complex(values[0], node.args[0])
            parts = [self.real_component(value, arg) for value, arg in zip(values, node.args)]
            real, imag = parts if parts else ("0.0_f64", "0.0_f64")
            return Value(Type.COMPLEX, f"py_rt::complex({real}, {imag}, {self.location(node)})")
        if name in INTRINSICS:
            if len(node.args) != 1:
                self.error(node, f"{name!r} expects exactly one positional argument")
            if name == "bool" and self.is_fullmatch(node.args[0]):
                if self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
                    self.error(node, "bool(re.fullmatch(...)) requires an unshadowed bool builtin")
                return Value(Type.BOOL, self.re_test(node.args[0], scope))
            return self.single_builtin(name, node, self.expr(node.args[0], scope))
        self.error(node, "unsupported function call")
        raise AssertionError("unreachable")

    def assignment(self, node: ast.Assign, scope: Scope) -> list[str]:
        if (len(node.targets) == 1 and isinstance(target := node.targets[0], ast.Subscript)
                and any(mod == "cachetools" for mod, _ in self.imports.values())):
            rhs = self.require(self.expr(node.value, scope), Type.INT, node.value)
            receiver = self.require(self.expr(target.value, scope), Type.LRU_CACHE, target.value)
            key = self.require(self.expr(target.slice, scope), Type.STR, target.slice)
            temp = self.ident("cache_value")
            return [f"let {temp} = {rhs};", f"({receiver}).put({key}, {temp}, {self.location(target)});"]
        if (len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List))
                and len(node.targets[0].elts) == 1 and isinstance(node.targets[0].elts[0], ast.Name)):
            # An unpack result has exactly one field. Do not silently flatten
            # any other source value or accept nested/multiple assignment targets.
            target = node.targets[0].elts[0]
            rhs = self.require(self.expr(node.value, scope), Type.STRUCT_ONE, node.value)
            variable = scope.bind(target, Type.INT)
            return [f"{variable.rust_name} = Some(({rhs}).0);"]
        if (len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List))
                and len(node.targets[0].elts) == 2 and all(isinstance(e, ast.Name) for e in node.targets[0].elts)):
            targets = node.targets[0].elts
            if targets[0].id == targets[1].id:
                self.error(node, "calendar.monthrange unpacking requires two distinct names")
            rhs = self.require(self.expr(node.value, scope), Type.MONTH_RANGE, node.value)
            first = scope.bind(targets[0], Type.CALENDAR_DAY)
            second = scope.bind(targets[1], Type.INT)
            tmp = self.ident("month_range")
            return [f"let {tmp} = {rhs};", f"{first.rust_name} = Some({tmp}.0);",
                    f"{second.rust_name} = Some({tmp}.1);"]
        if (any(mod == "colorsys" for mod, _ in self.imports.values())
                and len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List))
                and len(node.targets[0].elts) == 3 and all(isinstance(e, ast.Name) for e in node.targets[0].elts)):
            targets = node.targets[0].elts
            if len({t.id for t in targets}) != 3:
                self.error(node, "colorsys.rgb_to_hsv unpacking requires three distinct names")
            rhs = self.require(self.expr(node.value, scope), Type.HSV, node.value)
            variables = [scope.bind(target, Type.FLOAT) for target in targets]
            tmp = self.ident("hsv")
            return [f"let {tmp} = {rhs};", *[f"{v.rust_name} = Some({tmp}.{i});" for i, v in enumerate(variables)]]
        if not all(isinstance(target, ast.Name) for target in node.targets):
            self.error(node, "assignment targets must be simple variable names")
        value = self.expr(node.value, scope)
        variables = [scope.bind(target, value.kind) for target in node.targets]
        if len(variables) == 1:
            return [f"{variables[0].rust_name} = Some({value.text});"]
        tmp = self.ident("assign")
        lines = [f"let {tmp} = {value.text};"]
        for i, variable in enumerate(variables):
            initializer = f"{tmp}.clone()" if i + 1 < len(variables) else tmp
            lines.append(f"{variable.rust_name} = Some({initializer});")
        return lines

    def annotated_assignment(self, node: ast.AnnAssign, scope: Scope) -> list[str]:
        if not isinstance(node.target, ast.Name) or not node.simple:
            self.error(node.target, "annotated assignment needs a simple variable name")
        if (scope.signature is None and (self.declared("__annotations__")
                or "__annotations__" in self.main_builtin_stores)):
            # A module annotation writes to the annotation mapping at runtime;
            # it is not safe to erase it if e.g. a decoded integer replaced the map.
            if isinstance(node.annotation, ast.Name) and node.annotation.id == "bytes":
                self.error(node, "a module-level bytes annotation requires an unshadowed __annotations__")
            if any(mod == "frozenlist" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with frozenlist require an unshadowed __annotations__")
            if any(mod == "wrapt" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with wrapt require an unshadowed __annotations__")
            if any(mod == "pyrsistent" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with pyrsistent require an unshadowed __annotations__")
            if any(mod == "six" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with six require an unshadowed __annotations__")
            if any(mod == "structlog" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with structlog require an unshadowed __annotations__")
            if any(mod == "tqdm" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tqdm require an unshadowed __annotations__")
            if any(mod == "loguru" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with loguru require an unshadowed __annotations__")
            if any(mod == "colorlog" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with colorlog require an unshadowed __annotations__")
            if any(mod == "typer" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with typer require an unshadowed __annotations__")
            if any(mod == "click" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with click require an unshadowed __annotations__")
            if any(mod == "rich" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with rich require an unshadowed __annotations__")
            if any(mod == "termcolor" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with termcolor require an unshadowed __annotations__")
            if any(mod == "colorama" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with colorama require an unshadowed __annotations__")
            if any(mod == "tabulate" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tabulate require an unshadowed __annotations__")
            if any(mod == "babel" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with babel require an unshadowed __annotations__")
            if any(mod == "humanize" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with humanize require an unshadowed __annotations__")
            if any(mod == "inflection" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with inflection require an unshadowed __annotations__")
            if any(mod == "inflect" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with inflect require an unshadowed __annotations__")
            if any(mod == "warnings" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with warnings require an unshadowed __annotations__")
            if any(mod == "traceback" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with traceback require an unshadowed __annotations__")
            if any(mod == "dis" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with dis require an unshadowed __annotations__")
            if any(mod == "keyword" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with keyword require an unshadowed __annotations__")
            if any(mod == "tokenize" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tokenize require an unshadowed __annotations__")
            if any(mod == "ast" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with ast require an unshadowed __annotations__")
            if any(mod == "inspect" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with inspect require an unshadowed __annotations__")
            if any(mod == "contextlib" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with contextlib require an unshadowed __annotations__")
            if any(mod == "logging" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with logging require an unshadowed __annotations__")
            if any(mod == "struct" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with struct require an unshadowed __annotations__")
            if any(mod == "toml" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with toml require an unshadowed __annotations__")
            if any(mod == "tomli" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tomli require an unshadowed __annotations__")
            if any(mod == "tomli_w" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tomli_w require an unshadowed __annotations__")
            if any(mod == "tomlkit" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tomlkit require an unshadowed __annotations__")
            if any(mod == "simplejson" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with simplejson require an unshadowed __annotations__")
            if any(mod == "orjson" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with orjson require an unshadowed __annotations__")
            if any(mod == "jsonpatch" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with jsonpatch require an unshadowed __annotations__")
            if any(mod == "jsonpickle" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with jsonpickle require an unshadowed __annotations__")
            if any(mod == "fastjsonschema" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with fastjsonschema require an unshadowed __annotations__")
            if any(mod == "referencing" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with referencing require an unshadowed __annotations__")
            if any(mod == "rpds" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with rpds require an unshadowed __annotations__")
            if any(mod == "jsonpointer" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with jsonpointer require an unshadowed __annotations__")
            if any(mod == "soupsieve" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with soupsieve require an unshadowed __annotations__")
            if any(mod == "tinycss2" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tinycss2 require an unshadowed __annotations__")
            if any(mod == "webencodings" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with webencodings require an unshadowed __annotations__")
            if any(mod == "bs4" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with bs4 require an unshadowed __annotations__")
            if any(mod == "xmltodict" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with xmltodict require an unshadowed __annotations__")
            if any(mod == "defusedxml" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with defusedxml require an unshadowed __annotations__")
            if any(mod == "cssselect" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with cssselect require an unshadowed __annotations__")
            if any(mod == "markupsafe" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with markupsafe require an unshadowed __annotations__")
            if any(mod == "markdown" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with markdown require an unshadowed __annotations__")
            if any(mod == "mistune" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with mistune require an unshadowed __annotations__")
            if any(mod == "mako" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with mako require an unshadowed __annotations__")
            if any(mod == "pygments" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with pygments require an unshadowed __annotations__")
            if any(mod == "PIL" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with PIL require an unshadowed __annotations__")
            if any(mod == "icalendar" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with icalendar require an unshadowed __annotations__")
            if any(mod == "feedparser" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with feedparser require an unshadowed __annotations__")
            if any(mod == "opt_einsum" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with opt_einsum require unshadowed __annotations__")
            if any(mod == "einops" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with einops require an unshadowed __annotations__")
            if any(mod == "xarray" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with xarray require unshadowed __annotations__")
            if any(mod == "treelib" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with treelib require unshadowed __annotations__")
            if any(mod == "anytree" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with anytree require unshadowed __annotations__")
            if any(mod == "rustworkx" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with rustworkx require unshadowed __annotations__")
            if any(mod == "igraph" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with igraph require an unshadowed __annotations__")
            if any(mod == "networkx" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with networkx require an unshadowed __annotations__")
            if any(mod == "cv2" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with cv2 require an unshadowed __annotations__")
            if any(mod == "skimage" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with skimage require an unshadowed __annotations__")
            if any(mod == "statsmodels" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with statsmodels require an unshadowed __annotations__")
            if any(mod == "sklearn" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with sklearn require an unshadowed __annotations__")
            if any(mod == "mpmath" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with mpmath require an unshadowed __annotations__")
            if any(mod == "sympy" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with sympy require an unshadowed __annotations__")
            if any(mod == "llvmlite" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with llvmlite require an unshadowed __annotations__")
            if any(mod == "numba" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with numba require an unshadowed __annotations__")
            if any(mod == "bottleneck" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with bottleneck require an unshadowed __annotations__")
            if any(mod == "numexpr" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with numexpr require an unshadowed __annotations__")
            if any(mod == "duckdb" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with duckdb require an unshadowed __annotations__")
            if any(mod == "pyarrow" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with pyarrow require an unshadowed __annotations__")
            if any(mod == "polars" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with polars require an unshadowed __annotations__")
            if any(mod == "pandas" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with pandas require an unshadowed __annotations__")
            if any(mod == "scipy" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with scipy require an unshadowed __annotations__")
            if any(mod == "numpy" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with numpy require an unshadowed __annotations__")
            if any(mod == "dotenv" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with dotenv require an unshadowed __annotations__")
            if any(mod == "sqlglot" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with sqlglot require an unshadowed __annotations__")
            if any(mod == "sqlparse" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with sqlparse require an unshadowed __annotations__")
            if any(mod == "pycparser" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with pycparser require an unshadowed __annotations__")
            if any(mod == "parsy" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with parsy require an unshadowed __annotations__")
            if any(mod == "parsimonious" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with parsimonious require an unshadowed __annotations__")
            if any(mod == "pyparsing" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with pyparsing require an unshadowed __annotations__")
            if any(mod == "frontmatter" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with frontmatter require an unshadowed __annotations__")
            if any(mod == "pdfplumber" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with pdfplumber require an unshadowed __annotations__")
            if any(mod == "pdfminer" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with pdfminer require an unshadowed __annotations__")
            if any(mod == "pypdf" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with pypdf require an unshadowed __annotations__")
            if any(mod == "xlrd" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with xlrd require an unshadowed __annotations__")
            if any(mod == "drawsvg" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with drawsvg require an unshadowed __annotations__")
            if any(mod == "cairosvg" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with cairosvg require an unshadowed __annotations__")
            if any(mod == "tifffile" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with tifffile require an unshadowed __annotations__")
            if any(mod == "barcode" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with barcode require an unshadowed __annotations__")
            if any(mod == "qrcode" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with qrcode require an unshadowed __annotations__")
            if any(mod == "svgwrite" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with svgwrite require an unshadowed __annotations__")
            if any(mod == "imageio_ffmpeg" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with imageio_ffmpeg require an unshadowed __annotations__")
            if any(mod == "imageio" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with imageio require an unshadowed __annotations__")
            if any(mod == "segno" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with segno require an unshadowed __annotations__")
            if any(mod == "svgpathtools" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with svgpathtools require an unshadowed __annotations__")
            if any(mod == "fontTools" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with fontTools require an unshadowed __annotations__")
            if any(mod == "png" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with png require an unshadowed __annotations__")
            if any(mod == "docutils" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with docutils require an unshadowed __annotations__")
            if any(mod == "jinja2" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with jinja2 require an unshadowed __annotations__")
            if any(mod == "markdown_it" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with markdown_it require an unshadowed __annotations__")
            if any(mod == "cssselect2" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with cssselect2 require an unshadowed __annotations__")
            if any(mod == "html5lib" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with html5lib require an unshadowed __annotations__")
            if any(mod == "chess" for mod, _ in self.imports.values()):
                self.error(node,"module annotations with chess require an unshadowed __annotations__")
            if any(mod == "striprtf" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with striprtf require an unshadowed __annotations__")
            if any(mod == "lxml" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with lxml require an unshadowed __annotations__")
            if any(mod == "jmespath" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with jmespath require an unshadowed __annotations__")
            if any(mod == "jsonschema" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with jsonschema require an unshadowed __annotations__")
            if any(mod == "cbor2" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with cbor2 require an unshadowed __annotations__")
            if any(mod == "json5" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with json5 require an unshadowed __annotations__")
            if any(mod == "ujson" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with ujson require an unshadowed __annotations__")
            if any(mod == "msgpack" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with msgpack require an unshadowed __annotations__")
            if any(mod == "msgspec" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with msgspec require an unshadowed __annotations__")
            if any(mod == "tomllib" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tomllib require an unshadowed __annotations__")
            if any(mod == "html" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with html require an unshadowed __annotations__")
            if any(mod == "xml" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with XML require an unshadowed __annotations__")
            if any(mod == "configparser" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with configparser require an unshadowed __annotations__")
            if any(mod == "pathlib" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with pathlib require an unshadowed __annotations__")
            if any(mod == "colorsys" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with colorsys require an unshadowed __annotations__")
            if any(mod == "graphlib" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with graphlib require an unshadowed __annotations__")
            if any(mod == "ntpath" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with ntpath require an unshadowed __annotations__")
            if any(mod == "posixpath" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with posixpath require an unshadowed __annotations__")
            if any(mod == "shlex" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with shlex require an unshadowed __annotations__")
            if any(mod == "fnmatch" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with fnmatch require an unshadowed __annotations__")
            if any(mod == "re" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with re require an unshadowed __annotations__")
            if any(mod == "codecs" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with codecs require an unshadowed __annotations__")
            if any(mod == "io" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with io require an unshadowed __annotations__")
            if any(mod == "os" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with os require an unshadowed __annotations__")
            if any(mod == "tempfile" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with tempfile require an unshadowed __annotations__")
            if any(mod == "glob" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with glob require an unshadowed __annotations__")
            if any(mod == "sys" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with sys require an unshadowed __annotations__")
            if any(mod == "array" for mod, _ in self.imports.values()):
                self.error(node, "module annotations with array require an unshadowed __annotations__")
        kind = self.hint(node.annotation, node)
        if node.value is None:
            scope.bind(node.target, kind)
            return []
        text = self.require(self.expr(node.value, scope), kind, node.value)
        variable = scope.bind(node.target, kind)
        return [f"{variable.rust_name} = Some({text});"]

    def itertools_source(self, node: ast.expr, scope: Scope) -> str:
        if isinstance(node, (ast.List, ast.Tuple)):
            # Displays evaluate all elements once, including elements past stop.
            # The newly created sequence has no external references.
            items = [self.require(self.expr(e, scope), Type.INT, e) for e in node.elts]
            return f"py_rt::IntStream::from_display(vec![{', '.join(items)}])"
        if isinstance(node, ast.Name):
            ref = self.require(self.expr(node, scope), Type.INT_LIST, node)
            return f"({ref}).iter_live()"
        self.error(node, "islice source must be a named list[int], an int list/tuple display, "
                         "or another supported itertools call")
        raise AssertionError("unreachable")

    def itertools_iterator(self, call: ast.Call, member: str, scope: Scope) -> str:
        slices = []
        while True:
            if member not in MODULES["itertools"].functions:
                self.error(call.func, f"unsupported itertools call {member!r}")
            if (len(call.args) != 2 or call.keywords
                    or any(isinstance(arg, ast.Starred) for arg in call.args)):
                self.error(call, f"itertools.{member} expects 2 positional arguments in this subset")
            first, bound = call.args
            if member == "repeat":
                value = self.require(self.expr(first, scope), Type.INT, first)
                count = self.require(self.expr(bound, scope), Type.INT, bound)
                source = f"py_rt::repeat_int({value}, {count}, {self.location(call)})"
                break
            slices.append((bound, self.location(call)))
            binding = self.module_member(first.func) if isinstance(first, ast.Call) else None
            if binding and binding[0] == "itertools":
                call, member = first, binding[1]
                continue
            source = self.itertools_source(first, scope)
            break
        if not slices:
            return source
        # Lower the source and each stop in CPython evaluation order, without
        # recursively nesting the generated Rust expressions or their types.
        stream = self.ident("stream")
        statements = [f"let mut {stream} = {source};"]
        for bound, location in reversed(slices):
            limit = self.require(self.expr(bound, scope), Type.INT, bound)
            statements.append(f"{stream} = py_rt::islice_int({stream}, {limit}, {location});")
        return "{ " + " ".join(statements) + f" {stream} }}"

    def csv_iterator(self, call: ast.Call, scope: Scope) -> str:
        if (len(call.args) != 1 or call.keywords or not isinstance(call.args[0], (ast.List, ast.Tuple))):
            self.error(call, "csv.reader requires one positional inline list/tuple of str, using the default excel dialect")
        lines = [self.require(self.expr(item, scope), Type.STR, item) for item in call.args[0].elts]
        self.needs_csv = True
        return f"py_csv::Reader::new(vec![{', '.join(lines)}], {self.location(call)})"

    @staticmethod
    def validate_doctest_literal(source: str) -> bool:
        # Keep the lexical grammar and resource bounds identical to the native
        # parser. Neither validation nor generated Rust executes example text.
        if (len(source) > 65536 or any(ord(c) not in range(32, 127) and c != "\n" for c in source)
                or "doctest:" in source or "Traceback (" in source):
            return False
        lines = source.split("\n")
        if len(lines) > 4096:
            return False
        def deindent(line: str) -> tuple[int, str]:
            tail = line.lstrip(" ")
            return len(line) - len(tail), tail
        i = starts = 0
        while i < len(lines):
            n, tail = deindent(lines[i])
            if not tail.startswith(">>>"):
                i += 1
                continue
            starts += 1
            if starts > 256 or len(tail) > 3 and tail[3] != " ":
                return False
            i += 1
            while i < len(lines):
                m, tail = deindent(lines[i])
                if not tail.startswith("..."):
                    break
                if m != n or len(tail) > 3 and tail[3] != " ":
                    return False
                i += 1
            while i < len(lines):
                m, tail = deindent(lines[i])
                if not tail or tail.startswith(">>>"):
                    break
                if m < n:
                    return False
                i += 1
        return True

    def six_items_loop(self, node: ast.For, call: ast.Call, scope: Scope) -> list[str]:
        if (not isinstance(node.target, (ast.List, ast.Tuple)) or len(node.target.elts) != 2
                or any(not isinstance(t, ast.Name) for t in node.target.elts)
                or node.target.elts[0].id == node.target.elts[1].id):
            self.error(node.target, "six.iteritems requires exactly two distinct simple name targets")
        if len(call.args) != 1 or call.keywords or isinstance(call.args[0], ast.Starred):
            self.error(call, "six.iteritems requires exactly one positional inline dict display")
        source = call.args[0]
        if (not isinstance(source, ast.Dict) or len(source.keys) > 4096
                or any(key is None for key in source.keys)):
            self.error(source, "six.iteritems requires an inline str-to-int dict display of 0..4096 explicit pairs")
        pairs = []
        all_literal = all(isinstance(k, ast.Constant) and type(k.value) is str for k in source.keys) and all(
            (isinstance(v, ast.Constant) and type(v.value) is int)
            or (isinstance(v, ast.UnaryOp) and isinstance(v.op, (ast.UAdd, ast.USub))
                and isinstance(v.operand, ast.Constant) and type(v.operand.value) is int)
            for v in source.values)
        for key, value in zip(source.keys, source.values):
            k = self.require(self.expr(key, scope), Type.STR, key)
            v = self.require(self.expr(value, scope), Type.INT, value)
            if all_literal:
                # Large literal displays become static data; the checked
                # expressions above still validate scalar and i128 bounds.
                num = value.value if isinstance(value, ast.Constant) else (
                    -value.operand.value if isinstance(value.op, ast.USub) else value.operand.value)
                pairs.append(f"({rust_string(key.value)}, {num}_i128)")
            else:
                pairs.append(f"({k}, {v})")
        self.needs_six = True
        iterator = (f"py_six::items_literals(&[{', '.join(pairs)}], {self.location(call)})" if all_literal
                    else f"py_six::items(vec![{', '.join(pairs)}], {self.location(call)})")
        k_var = scope.bind(node.target.elts[0], Type.STR)
        v_var = scope.bind(node.target.elts[1], Type.INT)
        k_item, v_item = self.ident("key"), self.ident("value")
        scope.loop_depth += 1
        body = self.block(node.body, scope)
        scope.loop_depth -= 1
        return [f"for ({k_item}, {v_item}) in {iterator} {{",
                *self.indent([f"{k_var.rust_name} = Some({k_item});",
                              f"{v_var.rust_name} = Some({v_item});", *body]), "}"]

    def for_loop(self, node: ast.For, scope: Scope) -> list[str]:
        if node.orelse:
            self.error(node, "for/else is not supported")
        if isinstance(node.iter, ast.Call) and self.module_member(node.iter.func) == ("six", "iteritems"):
            return self.six_items_loop(node, node.iter, scope)
        if not isinstance(node.target, ast.Name):
            self.error(node.target, "loop target must be a simple variable name")
        call = node.iter
        binding = self.module_member(call.func) if isinstance(call, ast.Call) else None
        kind = Type.INT
        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                and call.func.attr == "get_examples"
                and isinstance(constructor := call.func.value, ast.Call)
                and self.module_member(constructor.func) == ("doctest", "DocTestParser")):
            if constructor.args or constructor.keywords or len(call.args) != 1 or call.keywords:
                self.error(call, "doctest requires zero-argument DocTestParser and one positional literal")
            literal = call.args[0]
            if (not isinstance(literal, ast.Constant) or type(literal.value) is not str
                    or not self.validate_doctest_literal(literal.value)):
                self.error(literal, "doctest literal exceeds bounds or uses unsupported grammar")
            self.needs_doctest = True
            iterator = f"py_doctest::examples({rust_string(literal.value)}).expect(\"validated doctest source\")"
            kind = Type.DOCTEST_EXAMPLE
        elif binding == ("tokenize", "generate_tokens"):
            if len(call.args) != 1 or call.keywords:
                self.error(call, "tokenize.generate_tokens requires exactly one positional inline StringIO(literal).readline")
            reader = call.args[0]
            if (not isinstance(reader, ast.Attribute) or reader.attr != "readline"
                    or not isinstance(reader.value, ast.Call)
                    or self.module_member(reader.value.func) != ("io", "StringIO")
                    or len(reader.value.args) != 1 or reader.value.keywords):
                self.error(reader, "tokenize requires inline io.StringIO(literal).readline")
            literal = reader.value.args[0]
            if (not isinstance(literal, ast.Constant) or type(literal.value) is not str
                    or not literal.value.isascii() or not 1 <= len(literal.value) <= 4096
                    or _TOKENIZE_ASSIGN.fullmatch(literal.value) is None):
                self.error(literal, "tokenize supports a bounded ASCII unindented NAME = unsigned integer token with optional spaces/tabs and LF/CRLF")
            self.needs_tokenize = True
            iterator = f"py_tokenize::generate({rust_string(literal.value)}).expect(\"validated tokenize source\")"
            kind = Type.TOKEN_INFO
        elif binding == ("ast", "walk"):
            if len(call.args) != 1 or call.keywords:
                self.error(call, "ast.walk requires one positional AST node")
            tree = self.require(self.expr(call.args[0], scope), Type.AST_NODE, call.args[0])
            self.needs_ast = True
            iterator = f"({tree}).walk()"
            kind = Type.AST_NODE
        elif binding == ("glob", "iglob"):
            if (len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Constant)
                    or type(call.args[0].value) is not str or call.args[0].value != "*"):
                self.error(call, "glob.iglob requires exactly one positional literal '*'")
            self.needs_glob = True
            iterator = f"py_glob::iglob({self.location(call)})"
            kind = Type.STR
        elif binding == ("csv", "reader"):
            iterator = self.csv_iterator(call, scope)
            kind = Type.CSV_ROW
        elif (self.module_member(call) == ("sys", "argv") or (isinstance(call, ast.Name)
              and call.id in scope.variables and scope.variables[call.id].kind == Type.SYS_ARGV)):
            iterator = f"({self.expr(call, scope).text}).cells()"
            kind = Type.STR
        elif (any(mod == "sqlite3" for mod, _ in self.imports.values()) and (
              (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "fetchone")
              or (isinstance(call, ast.Name) and call.id in scope.variables and scope.variables[call.id].kind == Type.SQL_ROW))):
            row = self.require(self.expr(call, scope), Type.SQL_ROW, call)
            iterator = f"({row}).cells()"
        elif (any(mod == "tarfile" for mod, _ in self.imports.values()) and (
              (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "getnames")
              or (isinstance(call, ast.Name) and call.id in scope.variables and scope.variables[call.id].kind == Type.TAR_NAMES))):
            names = self.require(self.expr(call, scope), Type.TAR_NAMES, call)
            iterator = f"({names}).cells()"
            kind = Type.STR
        elif (any(mod == "zipfile" for mod, _ in self.imports.values()) and (
              (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "namelist")
              or (isinstance(call, ast.Name) and call.id in scope.variables and scope.variables[call.id].kind == Type.ZIP_NAMES))):
            names = self.require(self.expr(call, scope), Type.ZIP_NAMES, call)
            iterator = f"({names}).cells()"
            kind = Type.STR
        elif (binding == ("traceback", "format_exception_only") or (isinstance(call, ast.Name) and call.id in scope.variables
              and scope.variables[call.id].kind == Type.TRACEBACK_LINES)):
            iterator = f"({self.expr(call, scope).text}).cells()"
            kind = Type.STR
        elif ((isinstance(call,ast.Name) and call.id in scope.variables
               and scope.variables[call.id].kind in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW))
              or self.duckdb_chain(call)
              or (isinstance(call,ast.Subscript) and self.duckdb_chain(call.value))):
            values=self.expr(call,scope)
            if values.kind not in (Type.DUCKDB_ROWS,Type.DUCKDB_ROW):
                self.error(call,"duckdb direct for requires result list or row tuple")
            iterator=f"({values.text}).cells()"
            kind=Type.DUCKDB_ROW if values.kind==Type.DUCKDB_ROWS else Type.INT
        elif ((isinstance(call,ast.Name) and call.id in scope.variables
               and scope.variables[call.id].kind==Type.PYARROW_LIST)
              or (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                  and call.func.attr=="to_pylist"
                  and ((isinstance(recv:=call.func.value,ast.Name) and recv.id in scope.variables
                        and scope.variables[recv.id].kind==Type.PYARROW_ARRAY)
                       or (isinstance(recv,ast.Call) and self.module_member(recv.func)==("pyarrow","array"))))):
            values=self.require(self.expr(call,scope),Type.PYARROW_LIST,call)
            iterator=f"({values}).cells()"
            kind=Type.PYARROW_CELL
        elif ((isinstance(call,ast.Name) and call.id in scope.variables
               and scope.variables[call.id].kind==Type.POLARS_LIST)
              or (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                  and call.func.attr=="to_list"
                  and ((isinstance(recv:=call.func.value,ast.Name) and recv.id in scope.variables
                        and scope.variables[recv.id].kind==Type.POLARS_SERIES)
                       or (isinstance(recv,ast.Call) and self.module_member(recv.func)==("polars","Series"))))):
            values=self.require(self.expr(call,scope),Type.POLARS_LIST,call)
            iterator=f"({values}).cells()"
            kind=Type.POLARS_CELL
        elif (binding == ("dotenv","dotenv_values") or (isinstance(call,ast.Name) and call.id in scope.variables
              and scope.variables[call.id].kind == Type.DOTENV_MAP)):
            iterator=f"({self.expr(call,scope).text}).keys()"
            kind=Type.STR
        elif (binding == ("sqlparse","split") or (isinstance(call,ast.Name) and call.id in scope.variables
              and scope.variables[call.id].kind == Type.SQLPARSE_NAMES)):
            iterator=f"({self.expr(call,scope).text}).cells()"
            kind=Type.STR
        elif (binding == ("shlex", "split") or (isinstance(call, ast.Name) and call.id in scope.variables
              and scope.variables[call.id].kind == Type.TOKENS)):
            iterator = f"({self.expr(call, scope).text}).cells()"
            kind = Type.STR
        elif (isinstance(call, ast.Name) and call.id in scope.variables
              and scope.variables[call.id].kind == Type.CSV_ROW):
            iterator = f"({self.read_variable(call, scope).text}).cells()"
            kind = Type.STR
        elif (binding == ("struct", "unpack") or
              (isinstance(call, ast.Name) and call.id in scope.variables
               and scope.variables[call.id].kind == Type.STRUCT_ONE)):
            iterator = f"std::iter::once(({self.expr(call, scope).text}).0)"
        elif binding == ("tqdm", "tqdm"):
            if (len(call.args) != 1 or isinstance(call.args[0], ast.Starred)
                    or len(call.keywords) != 1 or call.keywords[0].arg != "disable"
                    or not isinstance(call.keywords[0].value, ast.Constant)
                    or call.keywords[0].value.value is not True):
                self.error(call, "tqdm requires one positional iterable and literal disable=True only")
            source = call.args[0]
            if isinstance(source, (ast.List, ast.Tuple)):
                if len(source.elts) > 4096 or any(isinstance(e, ast.Starred) for e in source.elts):
                    self.error(source, "tqdm requires an inline int list/tuple with 0..4096 elements")
                items = [self.require(self.expr(e, scope), Type.INT, e) for e in source.elts]
                iterator = f"py_tqdm::display(vec![{', '.join(items)}], {self.location(call)})"
            elif (isinstance(source, ast.Call) and isinstance(source.func, ast.Name)
                    and source.func.id == "range"):
                if (self.shadowed_builtin("range", scope) or self.declared("range")
                        or self.declared("__builtins__") or "__builtins__" in scope.builtin_stores
                        or "__builtins__" in self.main_builtin_stores):
                    self.error(source, "tqdm requires an unshadowed builtin range")
                if (not 1 <= len(source.args) <= 3 or source.keywords
                        or any(isinstance(e, ast.Starred) for e in source.args)):
                    self.error(source, "tqdm range requires one to three positional int arguments")
                args = [self.require(self.expr(e, scope), Type.INT, e) for e in source.args]
                if len(args) == 1:
                    args.insert(0, "0_i128")
                if len(args) == 2:
                    args.append("1_i128")
                iterator = f"py_tqdm::range({', '.join(args)}, {self.location(source)}, {self.location(call)})"
            else:
                self.error(source, "tqdm requires an inline int list/tuple or builtin range, not a stored source")
            self.needs_tqdm = True
        elif binding == ("toolz", "partition_all"):
            if (len(call.args) != 2 or call.keywords
                    or any(isinstance(arg, ast.Starred) for arg in call.args)):
                self.error(call, "toolz.partition_all requires two positional arguments")
            bound, source = call.args
            count = self.require(self.expr(bound, scope), Type.INT, bound)
            if (not isinstance(source, (ast.List, ast.Tuple)) or len(source.elts) > 4096
                    or any(isinstance(e, ast.Starred) for e in source.elts)):
                self.error(source, "partition_all requires an inline int list/tuple display of 0..4096 elements")
            items = [self.require(self.expr(e, scope), Type.INT, e) for e in source.elts]
            self.needs_toolz = True
            iterator = f"py_toolz::partition_all({count}, vec![{', '.join(items)}], {self.location(call)})"
            kind = Type.TOOLZ_GROUP
        elif isinstance(call, ast.Name) and call.id in scope.variables and scope.variables[call.id].kind == Type.TOOLZ_GROUP:
            iterator = f"({self.read_variable(call, scope).text}).cells()"
        elif binding == ("boltons", "chunked"):
            if (len(call.args) != 2 or call.keywords
                    or any(isinstance(arg, ast.Starred) for arg in call.args)):
                self.error(call, "boltons.chunked requires two positional arguments")
            source, bound = call.args
            if isinstance(source, (ast.List, ast.Tuple)):
                if len(source.elts) > 4096 or any(isinstance(e, ast.Starred) for e in source.elts):
                    self.error(source, "boltons.chunked source display supports 0..4096 int items")
                items = [self.require(self.expr(e, scope), Type.INT, e) for e in source.elts]
                stream = f"py_rt::IntList::new(vec![{', '.join(items)}])"
            elif isinstance(source, ast.Name) and source.id in scope.variables and scope.variables[source.id].kind == Type.INT_LIST:
                stream = self.require(self.expr(source, scope), Type.INT_LIST, source)
            else:
                self.error(source, "boltons.chunked requires inline int list/tuple or named list[int]")
            count = self.require(self.expr(bound, scope), Type.INT, bound)
            self.needs_boltons = True
            iterator = f"py_boltons::chunked({stream}, {count}, {self.location(call)})"
            kind = Type.INT_LIST
        elif binding == ("more_itertools", "chunked"):
            if (len(call.args) != 2 or call.keywords
                    or any(isinstance(arg, ast.Starred) for arg in call.args)):
                self.error(call, "more_itertools.chunked requires two positional arguments")
            source, bound = call.args
            if (not isinstance(source, (ast.List, ast.Tuple)) or len(source.elts) > 4096
                    or any(isinstance(e, ast.Starred) for e in source.elts)):
                self.error(source, "chunked requires an inline int list/tuple display of 0..4096 elements")
            items = [self.require(self.expr(e, scope), Type.INT, e) for e in source.elts]
            count = self.require(self.expr(bound, scope), Type.INT, bound)
            self.needs_more_itertools = True
            iterator = f"py_more_itertools::chunked(vec![{', '.join(items)}], {count}, {self.location(call)})"
            kind = Type.INT_LIST
        elif binding and binding[0] == "itertools":
            iterator = self.itertools_iterator(call, binding[1], scope)
        elif (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
              and call.func.id == "range" and not call.keywords and 1 <= len(call.args) <= 3):
            args = [self.require(self.expr(arg, scope), Type.INT, arg) for arg in call.args]
            if len(args) == 1:
                args.insert(0, "0_i128")
            if len(args) == 2:
                args.append("1_i128")
            iterator = f"py_rt::range({', '.join(args)}, {self.location(call)})"
        else:
            self.error(call, "for loops require range() with one to three positional integers "
                             "or a supported itertools.repeat/islice call, csv.reader call or named CSV row")
        variable = scope.bind(node.target, kind)
        item = self.ident("item")
        scope.loop_depth += 1
        body = self.block(node.body, scope)
        scope.loop_depth -= 1
        return [
            f"for {item} in {iterator} {{",
            *self.indent([f"{variable.rust_name} = Some({item});", *body]),
            "}",
        ]

    def matplotlib_axis(self, node: ast.expr, scope: Scope) -> str:
        if isinstance(node, (ast.List, ast.Tuple)):
            if not 2 <= len(node.elts) <= 127 or any(isinstance(arg, ast.Starred) for arg in node.elts):
                self.error(node, "pyplot.plot requires a display of 2..127 positional numeric elements")
            items = [self.to_float(self.expr(element, scope), element) for element in node.elts]
            return f"py_matplotlib::Input::Numbers(vec![{', '.join(items)}])"
        if not isinstance(node, ast.Name):
            self.error(node, "pyplot.plot requires a numeric list/tuple display or a named list[int]")
        ref = self.require(self.expr(node, scope), Type.INT_LIST, node)
        return f"py_matplotlib::Input::Ints({ref})"

    def stmt(self, node: ast.stmt, scope: Scope) -> list[str]:
        if isinstance(node, ast.With):
            if any(isinstance(i.context_expr, ast.Call)
                   and self.module_member(i.context_expr.func) == ("contextlib", "nullcontext")
                   for i in node.items):
                if len(node.items) != 1:
                    self.error(node, "contextlib.nullcontext requires a single with item")
                item = node.items[0]
                call = item.context_expr
                if len(call.args) > 1 or call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args):
                    self.error(call, "contextlib.nullcontext accepts zero or one positional value")
                if item.optional_vars is not None and (not isinstance(item.optional_vars, ast.Name)
                        or item.optional_vars.id.startswith("__") and item.optional_vars.id.endswith("__")):
                    self.error(item.optional_vars, "contextlib.nullcontext requires an ordinary name after as")
                value = self.expr(call.args[0], scope) if call.args else Value(Type.NONE, "()")
                if value.kind not in (Type.INT, Type.FLOAT, Type.COMPLEX, Type.BOOL,
                                      Type.STR, Type.BYTES, Type.INT_LIST, Type.NONE):
                    self.error(call, "unsupported nullcontext value type")
                expression = f"py_contextlib::enter({value.text})"
                if item.optional_vars is not None:
                    if value.kind == Type.NONE:
                        self.error(item.optional_vars, "nullcontext None cannot be bound in this subset")
                    variable = scope.bind(item.optional_vars, value.kind)
                    entry = f"{variable.rust_name} = Some({expression});"
                else:
                    entry = f"let _ = {expression};"
                self.needs_contextlib = True
                body = self.block(node.body, scope)
                return ["{", *self.indent([entry, *body]), "}"]
            if len(node.items) != 1:
                self.error(node, "tempfile requires a single with/as context")
            item = node.items[0]
            call = item.context_expr
            if (not isinstance(call, ast.Call) or
                    self.module_member(call.func) != ("tempfile", "TemporaryDirectory") or
                    call.args or call.keywords or not isinstance(item.optional_vars, ast.Name)):
                self.error(node, "use with tempfile.TemporaryDirectory() as simple_name")
            self.needs_tempfile = True
            if item.optional_vars.id.startswith("__") and item.optional_vars.id.endswith("__"):
                self.error(item.optional_vars, "tempfile requires an ordinary name")
            variable = scope.bind(item.optional_vars, Type.STR)
            resource = self.ident("temporary")
            body = self.block(node.body, scope)
            return ["{", *self.indent([
                f"let {resource} = py_tempfile::Guard::new({self.location(call)});",
                f"{variable.rust_name} = Some({resource}.path());", *body]), "}"]
        if (isinstance(node, ast.Delete) and len(node.targets) == 1
                and isinstance(target := node.targets[0], ast.Subscript)
                and any(mod == "cachetools" for mod, _ in self.imports.values())):
            receiver = self.require(self.expr(target.value, scope), Type.LRU_CACHE, target.value)
            key = self.require(self.expr(target.slice, scope), Type.STR, target.slice)
            return [f"({receiver}).delete({key}, {self.location(target)});"]
        if isinstance(node, ast.Delete) and any(mod == "weakref" for mod, _ in self.imports.values()):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                self.error(node, "weakref del requires exactly one existing simple name")
            target = node.targets[0]
            variable = scope.variables.get(target.id)
            if variable is None or variable.kind not in (Type.BYTE_ARRAY, Type.WEAK_ARRAY_REF, Type.WEAK_ARRAY_RESULT):
                self.error(target, "weakref del is limited to array, reference or result variables")
            message = (f"UnboundLocalError: cannot access local variable {target.id!r} where it is not associated with a value"
                       if scope.signature else f"NameError: name {target.id!r} is not defined")
            return [f"if {variable.rust_name}.take().is_none() {{ py_rt::fail({self.location(target)}, {rust_string(message)}); }}"]
        if isinstance(node, ast.Assign):
            return self.assignment(node, scope)
        if isinstance(node, ast.AnnAssign):
            return self.annotated_assignment(node, scope)
        if isinstance(node, ast.AugAssign):
            if not isinstance(node.target, ast.Name):
                self.error(node.target, "augmented assignment needs a simple variable name")
            before = self.read_variable(node.target, scope)
            out = self.binary(node.op, before, self.expr(node.value, scope), node)
            variable = scope.bind(node.target, out.kind)
            return [f"{variable.rust_name} = Some({out.text});"]
        if isinstance(node, ast.Expr):
            call = node.value
            binding = self.module_member(call.func) if isinstance(call, ast.Call) else None
            if (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=="push_uci"
                    and isinstance(receiver_node:=call.func.value,ast.Name)
                    and receiver_node.id in scope.variables and scope.variables[receiver_node.id].kind==Type.CHESS_BOARD):
                if (scope.signature is not None or len(call.args)!=1 or call.keywords or not isinstance(arg:=call.args[0],ast.Constant)
                        or type(arg.value) is not str or re.fullmatch(r"[a-h][1-8][a-h][1-8]",arg.value) is None):
                    self.error(call,"chess push_uci requires standalone named Board and one literal four-character UCI square pair")
                receiver=self.require(self.expr(receiver_node,scope),Type.CHESS_BOARD,receiver_node)
                return [f"({receiver}).push_uci({rust_string(arg.value)}, {self.location(call)});"]
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and self.module_member(call.func.value) == ("loguru", "logger")):
                method = call.func.attr
                if any(isinstance(arg, ast.Starred) for arg in call.args):
                    self.error(call, "loguru does not support starred arguments")
                self.needs_loguru = True
                self.needs_click = True
                pos = self.location(call)
                if method == "remove":
                    if call.args or call.keywords:
                        self.error(call, "loguru.logger.remove() takes no arguments in this subset")
                    return [f"py_loguru::remove({pos});"]
                if method == "add":
                    kw = {item.arg: item.value for item in call.keywords}
                    if (len(call.args) != 1 or len(kw) != len(call.keywords) or "format" not in kw
                            or not set(kw) <= {"format", "colorize", "level", "catch"}):
                        self.error(call, "loguru.logger.add requires one StringIO, fixed literal format and only supported literal options")
                    layouts = {"{message}": "Message", "{level}:{message}": "Compact", "{level}: {message}": "Space", "{level} | {message}": "Pipe", "{level} - {message}": "Dash"}
                    fmt = kw["format"]
                    if not isinstance(fmt, ast.Constant) or type(fmt.value) is not str or fmt.value not in layouts:
                        self.error(fmt, "loguru requires one of five fixed literal sink formats")
                    for key in ("colorize", "catch"):
                        if key in kw and (not isinstance(kw[key], ast.Constant) or kw[key].value is not False):
                            self.error(kw[key], f"loguru {key} must be literal False")
                    if "level" in kw and (not isinstance(kw["level"], ast.Constant) or kw["level"].value != "INFO"):
                        self.error(kw["level"], "loguru level must be literal 'INFO'")
                    stream = self.require(self.expr(call.args[0], scope), Type.CLICK_STREAM, call.args[0])
                    return [f"py_loguru::add({stream}, py_loguru::Layout::{layouts[fmt.value]}, {pos});"]
                if method == "info":
                    if call.keywords or len(call.args) not in (1, 2):
                        self.error(call, "loguru.logger.info requires one str or one literal {} placeholder and a str")
                    if len(call.args) == 1:
                        message = self.require(self.expr(call.args[0], scope), Type.STR, call.args[0])
                        return [f"py_loguru::info({message}, {pos});"]
                    pattern = call.args[0]
                    if (not isinstance(pattern, ast.Constant) or type(pattern.value) is not str
                            or pattern.value.count("{}") != 1 or "{" in pattern.value.replace("{}", "")
                            or "}" in pattern.value.replace("{}", "")
                            or any(0xD800 <= ord(c) <= 0xDFFF for c in pattern.value)):
                        self.error(pattern, "loguru interpolation requires a literal format with exactly one {} and no other braces")
                    prefix, suffix = pattern.value.split("{}")
                    if len(prefix.encode("utf-8")) + len(suffix.encode("utf-8")) > 4096:
                        self.error(pattern, "loguru interpolation literal prefix/suffix exceeds 4096 UTF-8 bytes")
                    message = self.require(self.expr(call.args[1], scope), Type.STR, call.args[1])
                    return [f"py_loguru::info_interpolated({rust_string(prefix)}, {message}, {rust_string(suffix)}, {pos});"]
                self.error(call, "loguru.logger supports only standalone remove, add and info")
            if binding == ("click", "echo"):
                if len(call.args) != 1 or isinstance(call.args[0], ast.Starred) or len(call.keywords) != 2:
                    self.error(call, "click.echo requires one positional str, file=StringIO buffer and literal nl=True")
                kw = {item.arg: item.value for item in call.keywords}
                if set(kw) != {"file", "nl"} or not isinstance(kw["nl"], ast.Constant) or kw["nl"].value is not True:
                    self.error(call, "click.echo requires explicit file=StringIO buffer and literal nl=True only")
                message = self.require(self.expr(call.args[0], scope), Type.STR, call.args[0])
                stream = self.require(self.expr(kw["file"], scope), Type.CLICK_STREAM, kw["file"])
                self.needs_click = True
                return [f"py_click::echo({message}, {stream}, {self.location(call)});"]
            if binding and binding[0] == "matplotlib":
                if call is self.matplotlib_plot:
                    if (len(call.args) != 2 or call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args)):
                        self.error(call, "pyplot.plot requires exactly two positional axes")
                    x, y = [self.matplotlib_axis(arg, scope) for arg in call.args]
                    self.needs_matplotlib = True
                    return [f"let py_matplotlib_plot = py_matplotlib::plot({x}, {y}, {self.location(call)});"]
                if call is self.matplotlib_save:
                    if (len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Constant)
                            or type(call.args[0].value) is not str or call.args[0].value != "out.svg"):
                        self.error(call, "pyplot.savefig requires the single literal filename 'out.svg'")
                    return [f"py_matplotlib_plot.savefig({self.location(call)});"]
                self.error(call, "matplotlib supports only one direct top-level plot, followed by one direct top-level savefig")
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "assertEqual"
                    and isinstance(constructor := call.func.value, ast.Call)
                    and self.module_member(constructor.func) == ("unittest", "TestCase")):
                if constructor.args or constructor.keywords:
                    self.error(constructor, "unittest.TestCase requires zero arguments")
                if len(call.args) != 2 or call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args):
                    self.error(call, "unittest.assertEqual requires exactly two positional values")
                left, right = (self.expr(arg, scope) for arg in call.args)
                methods = {Type.INT: "assert_int", Type.STR: "assert_str", Type.INT_LIST: "assert_list"}
                if left.kind not in methods or right.kind != left.kind:
                    self.error(call, "unittest.assertEqual requires same-type int, str or list[int] values")
                self.needs_unittest = True
                # Rust evaluates arguments left-to-right; the IntList handle
                # remains an alias until both Python argument expressions finish.
                return [f"py_unittest::{methods[left.kind]}({left.text}, {right.text}, {self.location(call)});"]
            if isinstance(call, ast.Call) and self.module_member(call.func) in {
                    ("warnings", "simplefilter"), ("warnings", "warn")}:
                binding = self.module_member(call.func)
                if call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args):
                    self.error(call, "warnings supports positional arguments only")
                self.needs_warnings = True
                if binding == ("warnings", "simplefilter"):
                    if (len(call.args) != 1 or not isinstance(call.args[0], ast.Constant)
                            or type(call.args[0].value) is not str
                            or call.args[0].value not in {"default", "ignore", "always"}):
                        self.error(call, "warnings.simplefilter requires literal default, ignore or always")
                    return [f"py_warnings::simplefilter(py_warnings::Action::{call.args[0].value.capitalize()});"]
                if len(call.args) not in (1, 2):
                    self.error(call, "warnings.warn needs one str expression and optional builtin UserWarning")
                if len(call.args) == 2:
                    category = call.args[1]
                    if (not isinstance(category, ast.Name) or category.id != "UserWarning"
                            or self.shadowed_builtin("UserWarning", scope) or self.declared("UserWarning")
                            or "UserWarning" in self.main_builtin_stores
                            or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores
                            or "__builtins__" in scope.builtin_stores):
                        self.error(category, "warnings requires the unshadowed builtin UserWarning category")
                message = self.require(self.expr(call.args[0], scope), Type.STR, call.args[0])
                return [f"py_warnings::warn(&({message}), {self.location(call)});"]
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr in {"addHandler", "warning"}
                    and any(mod == "logging" for mod, _ in self.imports.values())):
                receiver = self.require(self.expr(call.func.value, scope), Type.LOGGING_LOGGER, call.func.value)
                if len(call.args) != 1 or call.keywords or isinstance(call.args[0], ast.Starred):
                    self.error(call, "logging logger method requires one positional argument")
                arg = self.expr(call.args[0], scope)
                if call.func.attr == "addHandler":
                    handler = self.require(arg, Type.LOGGING_HANDLER, call.args[0])
                    return [f"({receiver}).add_handler({handler}, {self.location(call)});"]
                message = self.require(arg, Type.STR, call.args[0])
                return [f"({receiver}).warning(&({message}), {self.location(call)});"]
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "add_argument"
                    and any(mod == "argparse" for mod, _ in self.imports.values())):
                receiver = self.require(self.expr(call.func.value, scope), Type.ARGPARSE_PARSER, call.func.value)
                if (len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Constant)
                        or type(call.args[0].value) is not str
                        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,23}", call.args[0].value)):
                    self.error(call, "argparse.add_argument requires one public ASCII identifier literal (1..24)")
                return [f"({receiver}).add_argument({rust_string(call.args[0].value)}, {self.location(call)});"]
            value = self.expr(node.value, scope)
            return [f"let _ = {value.text};"]
        if isinstance(node, ast.If):
            cond = self.condition(node.test, scope)
            yes = self.block(node.body, scope)
            lines = [f"if {cond} {{", *self.indent(yes)]
            if node.orelse:
                lines.extend(["} else {", *self.indent(self.block(node.orelse, scope))])
            return [*lines, "}"]
        if isinstance(node, ast.While):
            if node.orelse:
                self.error(node, "while/else is not supported")
            cond = self.condition(node.test, scope)
            scope.loop_depth += 1
            body = self.block(node.body, scope)
            scope.loop_depth -= 1
            return [f"while {cond} {{", *self.indent(body), "}"]
        if isinstance(node, ast.For):
            return self.for_loop(node, scope)
        if isinstance(node, (ast.Break, ast.Continue)):
            word = "break" if isinstance(node, ast.Break) else "continue"
            if not scope.loop_depth:
                self.error(node, f"{word} is outside a loop")
            return [f"{word};"]
        if isinstance(node, ast.Pass):
            return ["// pass"]
        if isinstance(node, ast.Return):
            if scope.signature is None:
                self.error(node, "return is outside a function")
            value = self.expr(node.value, scope) if node.value is not None else Value(Type.NONE, "()")
            return [f"return {self.require(value, scope.signature.result, node)};"]
        self.error(node, f"unsupported statement {type(node).__name__}")
        raise AssertionError("unreachable")

    def block(self, body: list[ast.stmt], scope: Scope) -> list[str]:
        out: list[str] = []
        for statement in body:
            out.extend(self.stmt(statement, scope))
        return out

    @staticmethod
    def indent(lines: list[str]) -> list[str]:
        return ["    " + line if line else "" for line in lines]

    @staticmethod
    def strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
        if (
            body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and type(body[0].value.value) is str
        ):
            return body[1:]
        return body

    @classmethod
    def returns(cls, statements: list[ast.stmt]) -> bool:
        for node in statements:
            if isinstance(node, ast.Return):
                return True
            if isinstance(node, ast.With) and cls.returns(node.body):
                return True
            if isinstance(node, ast.If) and cls.returns(node.body) and cls.returns(node.orelse):
                return True
        return False

    def compile_function(self, fn: Function) -> list[str]:
        arguments = [*fn.node.args.posonlyargs, *fn.node.args.args]
        for arg in arguments:
            self.check_bindable(arg, arg.arg)
        if fn.node.name in self.numba_functions:
            if "__builtins__" in self.main_builtin_stores or self.declared("__builtins__") or self.declared("float"):
                self.error(fn.node,"numba annotations require unshadowed builtin float")
            return [f"fn {fn.rust_name}(arg_0:f64,arg_1:f64)->f64 {{",
                    f"    py_numba::add(arg_0,arg_1, {self.location(fn.node.body[0])})", "}", ""]
        scope = Scope(self, fn)
        python_body = self.strip_docstring(fn.node.body)
        body = self.block(python_body, scope)
        if fn.result != Type.NONE and not self.returns(python_body):
            self.error(fn.node, "a function returning a value must return on every path")
        params = ", ".join(f"arg_{i}: {kind.rs}" for i, (_, kind) in enumerate(fn.arguments))
        result = "" if fn.result == Type.NONE else f" -> {fn.result.rs}"
        return [
            f"{'async ' if isinstance(fn.node, ast.AsyncFunctionDef) else ''}fn {fn.rust_name}({params}){result} {{",
            *self.indent([*scope.declarations(), *body]),
            "}",
            "",
        ]

    def prepare_decorator(self, entries: list[ast.stmt]) -> list[ast.stmt]:
        """Statically specialize a single ordinary decorator(caller) wrapper."""
        for entry in entries:
            if not isinstance(entry, (ast.Import, ast.ImportFrom)):
                break
            self.register_import(entry, after_code=False)
        binding = ("decorator", "decorator")
        matched = []
        for i, node in enumerate(entries):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if any(self.module_member(d.func if isinstance(d, ast.Call) else d) == binding
                       for d in node.decorator_list):
                    matched.append((i, node))
        if not matched:
            return entries
        if len(matched) != 1:
            self.error(matched[1][1], "decorator supports exactly one statically decorated function")
        i, wrapper = matched[0]
        if (not isinstance(wrapper, ast.FunctionDef) or len(wrapper.decorator_list) != 1
                or i == 0 or not isinstance(caller := entries[i - 1], ast.FunctionDef)):
            self.error(wrapper, "decorator requires a plain caller immediately before one @decorator(caller) function")
        d = wrapper.decorator_list[0]
        if (not isinstance(d, ast.Call) or self.module_member(d.func) != binding
                or len(d.args) != 1 or d.keywords or not isinstance(ref := d.args[0], ast.Name)
                or ref.id != caller.name):
            self.error(wrapper, "decorator needs exactly @decorator(caller) with the preceding caller's name")
        if caller.decorator_list:
            self.error(caller, "decorator caller must be an ordinary undecorated function")
        for fn in (caller, wrapper):
            args = fn.args
            if (args.posonlyargs or args.kwonlyargs or args.defaults or args.kw_defaults or
                    args.vararg or args.kwarg or getattr(fn, "type_params", []) or
                    not isinstance(fn.returns, ast.Name) or fn.returns.id != "int"):
                self.error(fn, "decorator requires ordinary required positional parameters and an int return annotation")
        if not 0 <= len(wrapper.args.args) <= 4 or len(caller.args.args) != len(wrapper.args.args) + 1:
            self.error(wrapper, "decorator requires a caller with one extra unannotated callback and 0..4 target parameters")
        callback, *cargs = caller.args.args
        wargs = wrapper.args.args
        if callback.annotation is not None or callback.type_comment is not None:
            self.error(callback, "decorator callback parameter must be unannotated")
        for a, b in zip(cargs, wargs):
            if (a.arg != b.arg or any(not isinstance(p.annotation, ast.Name) or p.annotation.id != "int"
                                      or p.type_comment is not None for p in (a, b))):
                self.error(b, "decorator caller and target parameters must have matching names and int annotations")
        names = [caller.name, wrapper.name, callback.arg, *(a.arg for a in wargs)]
        if (len(set(names)) != len(names) or any(
                not self.public_record_name(n) or len(n) > 64 or n in vars(builtins)
                or n in INTRINSICS or n in self.imports for n in names)):
            self.error(wrapper, "decorator caller, target, callback and parameter names must be distinct public ASCII non-builtins of 1..64 bytes")
        if caller.type_comment is not None or wrapper.type_comment is not None:
            self.error(wrapper, "decorator does not accept function type comments")
        # Inspect the original untrusted AST without executing any of it. The
        # callback is not a value: only direct call sites are specialized.
        # Avoid shadowed annotations, special module state and hidden bindings.
        all_nodes = [n for entry in entries for n in ast.walk(entry)]
        reserved = {"int", "__builtins__", "__annotations__"}
        for n in all_nodes:
            if ((isinstance(n, ast.Name) and n.id in reserved and not isinstance(n.ctx, ast.Load))
                    or (isinstance(n, ast.arg) and n.arg in reserved)
                    or (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in reserved)
                    or (isinstance(n, ast.alias) and (n.asname or n.name.split(".")[0]) in reserved)):
                self.error(n, "decorator requires unshadowed int annotation and ordinary module state")
            if ((isinstance(n, ast.Name) and n.id == caller.name and n is not ref)
                    or (isinstance(n, ast.arg) and n.arg == caller.name)
                    or (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                        and n.name == caller.name and n is not caller)):
                self.error(n, "decorator caller may only be referenced by @decorator(caller)")
        parent = {child: n for stmt in caller.body for n in ast.walk(stmt)
                  for child in ast.iter_child_nodes(n)}
        cbody = [n for stmt in caller.body for n in ast.walk(stmt)]
        wbody = [n for stmt in wrapper.body for n in ast.walk(stmt)]
        for n in cbody + wbody:
            if isinstance(n, ast.Name) and n.id == wrapper.name:
                self.error(n, "decorator target may not be recursively referenced in caller or target bodies")
        for n in cbody:
            if isinstance(n, ast.Name) and n.id == callback.arg:
                p = parent.get(n)
                if (not isinstance(n.ctx, ast.Load) or not isinstance(p, ast.Call)
                        or p.func is not n or p.keywords or len(p.args) != len(wargs)
                        or any(isinstance(arg, ast.Starred) for arg in p.args)):
                    self.error(n, "decorator callback supports only direct positional calls with the declared arguments")
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                self.error(n, "decorator caller cannot define nested functions, classes or lambdas")
        used_names = {n.id for n in all_nodes if isinstance(n, ast.Name)}
        used_names.update(n.arg for n in all_nodes if isinstance(n, ast.arg))
        used_names.update(n.name for n in all_nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
        used_names.update(self.imports)
        hidden = "_aor_decorated_original"
        while hidden in used_names:
            hidden += "_"
        # Create two ordinary typed static Rust functions. Retain the original
        # target signature on the public wrapper; no Python function is loaded.
        fields = {k: getattr(wrapper, k) for k in wrapper._fields}
        fields["decorator_list"] = []
        original = ast.copy_location(ast.FunctionDef(**{**fields, "name": hidden}), wrapper)
        class Specialize(ast.NodeTransformer):
            def visit_Name(self, node):
                if node.id == callback.arg:
                    return ast.copy_location(ast.Name(id=hidden, ctx=ast.Load()), node)
                return node
        body = [Specialize().visit(stmt) for stmt in caller.body]
        specialized = ast.copy_location(ast.FunctionDef(**{**fields, "body": body}), wrapper)
        return [*entries[:i - 1], original, specialized, *entries[i + 1:]]

    def prepare_typer(self, entries: list[ast.stmt]) -> list[ast.stmt]:
        # Only the new Typer import enables this stricter, statically validated
        # shape. Ordinary programs keep the original compiler path unchanged.
        prefix = []
        for entry in entries:
            if not isinstance(entry, (ast.Import, ast.ImportFrom)):
                break
            prefix.append(entry)
        for entry in prefix:
            self.register_import(entry, after_code=False)
        tail = entries[len(prefix):]
        if not tail or not any(mod == "typer" for mod, _ in self.imports.values()):
            return entries
        first = tail[0]
        if (not isinstance(first, ast.Assign) or not isinstance(first.value, ast.Call)
                or self.module_member(first.value.func) != ("typer", "Typer")):
            return entries
        constructor = first.value
        if (len(first.targets) != 1 or not isinstance(first.targets[0], ast.Name)
                or constructor.args or len(constructor.keywords) > 1
                or (constructor.keywords and (constructor.keywords[0].arg != "add_completion"
                  or not isinstance(constructor.keywords[0].value, ast.Constant)
                  or constructor.keywords[0].value.value is not False))):
            self.error(first, "Typer app requires one direct name and Typer() or Typer(add_completion=False)")
        app = first.targets[0].id
        self.check_bindable(first, app)
        if not self.public_ascii_name(app) or len(app) > 64 or app in vars(builtins):
            self.error(first, "Typer application name must be a public ASCII non-builtin of 1..64 bytes")
        if len(tail) != 3 or not isinstance(tail[1], ast.FunctionDef):
            self.error(first, "Typer requires exactly one app declaration, decorated command and final invocation")
        fn = tail[1]
        d = fn.decorator_list[0] if len(fn.decorator_list) == 1 else None
        if (not isinstance(d, ast.Call) or not isinstance(d.func, ast.Attribute)
                or not isinstance(d.func.value, ast.Name) or d.func.value.id != app
                or d.func.attr != "command" or d.args or d.keywords):
            self.error(fn, "Typer requires exactly @app.command() without options or other decorators")
        args = fn.args
        if (len(args.args) != 1 or args.posonlyargs or args.kwonlyargs or args.vararg
                or args.kwarg or args.defaults or args.kw_defaults or getattr(fn,"type_params",[])):
            self.error(fn, "Typer command requires one required ordinary positional str argument")
        arg = args.args[0]
        if (not isinstance(arg.annotation, ast.Name) or arg.annotation.id != "str"
                or (fn.returns is not None and not (isinstance(fn.returns, ast.Constant) and fn.returns.value is None))
                or self.declared("str") or self.declared("__builtins__") or self.declared("__name__")):
            self.error(fn, "Typer supports only unshadowed builtin str annotation and None/omitted return annotation")
        for name in (fn.name, arg.arg):
            if (not self.public_ascii_name(name) or len(name) > 64 or name in vars(builtins)
                    or name == app):
                self.error(fn, "Typer command and parameter need public ASCII non-builtin names of 1..64 bytes")
        if any(isinstance(n, ast.Name) and n.id == app for stmt in fn.body for n in ast.walk(stmt)):
            self.error(fn, "Typer app objects are not values, and commands cannot access or mutate the app")
        invoke = tail[2]
        if isinstance(invoke, ast.If):
            test = invoke.test
            if (len(invoke.body) != 1 or invoke.orelse or not isinstance(test, ast.Compare)
                    or not isinstance(test.left, ast.Name) or test.left.id != "__name__"
                    or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq)
                    or len(test.comparators) != 1 or not isinstance(test.comparators[0], ast.Constant)
                    or test.comparators[0].value != "__main__"):
                self.error(invoke, "Typer invocation guard must be exactly if __name__ == '__main__': app()")
            invoke = invoke.body[0]
        if (not isinstance(invoke, ast.Expr) or not isinstance(invoke.value, ast.Call)
                or not isinstance(invoke.value.func, ast.Name) or invoke.value.func.id != app
                or invoke.value.args or invoke.value.keywords):
            self.error(invoke, "Typer command must end in one direct zero-argument app() invocation")
        fields = {field:getattr(fn,field) for field in fn._fields}
        fields["decorator_list"] = []
        if fn.returns is None:
            fields["returns"] = ast.copy_location(ast.Constant(value=None), fn)
        lowered = ast.copy_location(ast.FunctionDef(**fields), fn)
        self.typer_app, self.typer_callback, self.typer_invocation = app, fn.name, invoke.value
        self.needs_typer = self.needs_sys = True
        return [*prefix, lowered]

    def reportlab_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("reportlab","Canvas")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("reportlab","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"reportlab requires only top-level Canvas output sequences and their three imports")
        if not 6<=len(main_nodes)<=96 or len(main_nodes)%6:
            self.error(calls[0],"reportlab requires 1..16 complete six-statement Canvas output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"reportlab requires unshadowed print")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1 or not isinstance(name:=node.targets[0],ast.Name)
                    or not self.public_record_name(name.id) or name.id in vars(builtins) or self.declared(name.id)
                    or not isinstance(node.value,ast.Call)):
                self.error(node,"reportlab requires a simple public nonbuiltin assignment to the expected constructor")
            return name.id,node.value
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"reportlab requires the exact standalone call sequence")
            return node.value
        def method(node,name,member,n):
            v=call(node)
            if (not isinstance(v.func,ast.Attribute) or v.func.attr!=member
                    or not isinstance(v.func.value,ast.Name) or v.func.value.id!=name
                    or len(v.args)!=n or v.keywords):
                self.error(node,f"reportlab requires {name}.{member} with exact positional arguments")
            return v.args
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        out=[]
        for start in range(0,len(main_nodes),6):
            b,cv,font,draw,save,printnode=main_nodes[start:start+6]
            buf,ctor=assignment(b)
            if self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(b,"reportlab requires empty io.BytesIO()")
            canvas,ctor=assignment(cv)
            if (buf==canvas or self.module_member(ctor.func)!=("reportlab","Canvas")
                    or len(ctor.args)!=1 or not isinstance(ctor.args[0],ast.Name) or ctor.args[0].id!=buf
                    or len(ctor.keywords)!=3 or {k.arg for k in ctor.keywords}!={"pagesize","invariant","pageCompression"}):
                self.error(cv,"reportlab Canvas requires the new buffer and exact literal kwargs")
            opts={k.arg:k.value for k in ctor.keywords}
            size=opts["pagesize"]
            if (not isinstance(size,ast.Tuple) or len(size.elts)!=2
                    or not literal(size.elts[0],612) or not literal(size.elts[1],792)
                    or not literal(opts["invariant"],1) or not literal(opts["pageCompression"],0)):
                self.error(cv,"reportlab requires pagesize=(612,792), invariant=1, pageCompression=0")
            args=method(font,canvas,"setFont",2)
            if not literal(args[0],"Helvetica") or not literal(args[1],12):
                self.error(font,"reportlab requires setFont('Helvetica',12)")
            args=method(draw,canvas,"drawString",3)
            text=args[2]
            if (not literal(args[0],72) or not literal(args[1],720) or not isinstance(text,ast.Constant)
                    or type(text.value) is not str or not 1<=len(text.value)<=256
                    or any(ord(ch)<32 or ord(ch)>126 or ch in "()\\" for ch in text.value)):
                self.error(draw,"reportlab drawString requires (72,720,literal restricted ASCII text)")
            method(save,canvas,"save",0)
            pr=call(printnode)
            if not isinstance(pr.func,ast.Name) or pr.func.id!="print" or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"reportlab requires direct Base64 PDF print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isinstance(get.func.value,ast.Name) or get.func.value.id!=buf or get.args or get.keywords):
                self.error(printnode,"reportlab requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let t=py_reportlab::render({rust_string(text.value)}, {self.location(draw)}); py_rt::print(&[t]," ","\n"); }}')
        self.needs_reportlab=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def fpdf_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("fpdf","FPDF")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("fpdf","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"fpdf requires only top-level FPDF output sequences and their two imports")
        if not 5<=len(main_nodes)<=80 or len(main_nodes)%5:
            self.error(calls[0],"fpdf requires 1..16 complete five-statement FPDF output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"fpdf requires unshadowed print")
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        def kwargs(node,keys):
            if len(node.keywords)!=len(keys) or {k.arg for k in node.keywords}!=set(keys):
                self.error(node,"fpdf requires exact literal keyword arguments")
            return {k.arg:k.value for k in node.keywords}
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"fpdf requires the exact standalone call sequence")
            return node.value
        def method(node,name,member,n,keys):
            v=call(node)
            if (not isinstance(v.func,ast.Attribute) or v.func.attr!=member
                    or not isinstance(v.func.value,ast.Name) or v.func.value.id!=name or len(v.args)!=n):
                self.error(node,f"fpdf requires {name}.{member} with exact arguments")
            return v.args,kwargs(v,keys)
        out=[]
        for start in range(0,len(main_nodes),5):
            initial,page,font,cell,printnode=main_nodes[start:start+5]
            if (not isinstance(initial,ast.Assign) or len(initial.targets)!=1
                    or not isinstance(target:=initial.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=initial.value,ast.Call)
                    or self.module_member(ctor.func)!=("fpdf","FPDF") or ctor.args):
                self.error(initial,"fpdf requires simple public nonbuiltin assignment to FPDF")
            name=target.id
            opts=kwargs(ctor,("unit","format"))
            if not literal(opts["unit"],"pt") or not literal(opts["format"],"Letter"):
                self.error(initial,"fpdf requires FPDF(unit='pt',format='Letter')")
            method(page,name,"add_page",0,())
            args,opts=method(font,name,"set_font",1,("size",))
            if not literal(args[0],"Helvetica") or not literal(opts["size"],12):
                self.error(font,"fpdf requires set_font('Helvetica',size=12)")
            _,opts=method(cell,name,"cell",0,("w","h","text"))
            text=opts["text"]
            if (not literal(opts["w"],0) or not literal(opts["h"],12) or not isinstance(text,ast.Constant)
                    or type(text.value) is not str or not 1<=len(text.value)<=256
                    or any(not (32<=ord(ch)<=126 or 160<=ord(ch)<=255) for ch in text.value)):
                self.error(cell,"fpdf cell requires w=0,h=12,text=literal bounded Latin-1")
            pr=call(printnode)
            if not isinstance(pr.func,ast.Name) or pr.func.id!="print" or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"fpdf requires direct Base64 PDF print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="output"
                    or not isinstance(get.func.value,ast.Name) or get.func.value.id!=name or get.args or get.keywords):
                self.error(printnode,"fpdf requires print(base64.b64encode(pdf.output()).decode('ascii'))")
            out.append(f'{{ let t=py_fpdf::render({rust_string(text.value)}, {self.location(cell)}); py_rt::print(&[t]," ","\n"); }}')
        self.needs_fpdf=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def openpyxl_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("openpyxl","Workbook")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("openpyxl","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"openpyxl requires only top-level Workbook output sequences and their three imports")
        if not 5<=len(main_nodes)<=80 or len(main_nodes)%5:
            self.error(calls[0],"openpyxl requires 1..16 complete five-statement Workbook output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"openpyxl requires unshadowed print")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1
                    or not isinstance(target:=node.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=node.value,ast.Call)):
                self.error(node,"openpyxl requires simple public nonbuiltin assignment to constructor")
            return target.id,ctor
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"openpyxl requires the exact standalone call sequence")
            return node.value
        def isname(node,name):return isinstance(node,ast.Name) and node.id==name
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        out=[]
        for start in range(0,len(main_nodes),5):
            initial,cell,buffer,save,printnode=main_nodes[start:start+5]
            name,ctor=assignment(initial)
            if self.module_member(ctor.func)!=("openpyxl","Workbook") or ctor.args or ctor.keywords:
                self.error(initial,"openpyxl requires Workbook()")
            if (not isinstance(cell,ast.Assign) or len(cell.targets)!=1
                    or not isinstance(sub:=cell.targets[0],ast.Subscript) or not literal(sub.slice,"A1")
                    or not isinstance(sheet:=sub.value,ast.Attribute) or sheet.attr!="active" or not isname(sheet.value,name)):
                self.error(cell,"openpyxl requires workbook.active['A1']=literal")
            value=cell.value
            if isinstance(value,ast.Constant) and type(value.value) is str:
                text=value.value
                if (not 1<=len(text)<=256 or text.startswith("=") or text in ("#NULL!","#DIV/0!","#VALUE!","#REF!","#NAME?","#NUM!","#N/A")
                        or any(not (32<=ord(ch)<=126 or 160<=ord(ch)<=255 or 0x400<=ord(ch)<=0x4ff) for ch in text)):
                    self.error(cell,"openpyxl requires bounded printable nonformula cell text")
                native=f"py_openpyxl::render_text({rust_string(text)}, {self.location(cell)})"
            else:
                sign=1
                if isinstance(value,ast.UnaryOp) and isinstance(value.op,(ast.UAdd,ast.USub)):
                    sign=-1 if isinstance(value.op,ast.USub) else 1
                    value=value.operand
                if (not isinstance(value,ast.Constant) or type(value.value) is not int
                        or not 0<=value.value<=999999999999999):
                    self.error(cell,"openpyxl requires ordinary integer literal of magnitude <=999999999999999")
                native=f"py_openpyxl::render_int({sign*value.value}i128, {self.location(cell)})"
            buf,ctor=assignment(buffer)
            if buf==name or self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(buffer,"openpyxl requires a distinct new empty io.BytesIO()")
            saved=call(save)
            if (not isinstance(saved.func,ast.Attribute) or saved.func.attr!="save"
                    or not isname(saved.func.value,name) or len(saved.args)!=1 or not isname(saved.args[0],buf)
                    or saved.keywords):
                self.error(save,"openpyxl requires workbook.save(new_buffer)")
            pr=call(printnode)
            if not isname(pr.func,"print") or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"openpyxl requires direct Base64 XLSX print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isname(get.func.value,buf) or get.args or get.keywords):
                self.error(printnode,"openpyxl requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let t={native}; py_rt::print(&[t]," ","\n"); }}')
        self.needs_openpyxl=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def xlsxwriter_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("xlsxwriter","Workbook")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("xlsxwriter","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"xlsxwriter requires only top-level Workbook output sequences and their three imports")
        if not 6<=len(main_nodes)<=96 or len(main_nodes)%6:
            self.error(calls[0],"xlsxwriter requires 1..16 complete six-statement Workbook output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"xlsxwriter requires unshadowed print")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1
                    or not isinstance(target:=node.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=node.value,ast.Call)):
                self.error(node,"xlsxwriter requires simple public nonbuiltin assignment to constructor")
            return target.id,ctor
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"xlsxwriter requires the exact standalone call sequence")
            return node.value
        def isname(node,name):return isinstance(node,ast.Name) and node.id==name
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        out=[]
        for start in range(0,len(main_nodes),6):
            buffer,initial,worksheet,write,close,printnode=main_nodes[start:start+6]
            buf,ctor=assignment(buffer)
            if self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(buffer,"xlsxwriter requires new empty io.BytesIO()")
            name,ctor=assignment(initial)
            if (name==buf or self.module_member(ctor.func)!=("xlsxwriter","Workbook") or len(ctor.args)!=2
                    or ctor.keywords or not isname(ctor.args[0],buf) or not isinstance(opts:=ctor.args[1],ast.Dict)
                    or len(opts.keys)!=1 or not literal(opts.keys[0],"in_memory") or not literal(opts.values[0],True)):
                self.error(initial,"xlsxwriter requires Workbook(buffer,{'in_memory':True})")
            sheet,ctor=assignment(worksheet)
            if (sheet in (buf,name) or not isinstance(ctor.func,ast.Attribute) or ctor.func.attr!="add_worksheet"
                    or not isname(ctor.func.value,name) or ctor.args or ctor.keywords):
                self.error(worksheet,"xlsxwriter requires distinct sheet=workbook.add_worksheet()")
            written=call(write)
            if (not isinstance(written.func,ast.Attribute) or written.func.attr!="write_string"
                    or not isname(written.func.value,sheet) or len(written.args)!=3 or written.keywords
                    or not literal(written.args[0],0) or not literal(written.args[1],0)
                    or not isinstance(value:=written.args[2],ast.Constant) or type(value.value) is not str):
                self.error(write,"xlsxwriter requires worksheet.write_string(0,0,literal str)")
            text=value.value
            if (not 1<=len(text)<=256 or any(not (32<=ord(ch)<=126 or 160<=ord(ch)<=255 or 0x400<=ord(ch)<=0x4ff) for ch in text)
                    or re.search(r"_[xX][0-9A-Fa-f]{4}_|[xX]005[fF]_",text)):
                self.error(write,"xlsxwriter requires bounded printable cell text excluding XML escape-like sequences")
            native=f"py_xlsxwriter::render_text({rust_string(text)}, {self.location(write)})"
            closed=call(close)
            if (not isinstance(closed.func,ast.Attribute) or closed.func.attr!="close"
                    or not isname(closed.func.value,name) or closed.args or closed.keywords):
                self.error(close,"xlsxwriter requires workbook.close()")
            pr=call(printnode)
            if not isname(pr.func,"print") or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"xlsxwriter requires direct Base64 XLSX print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isname(get.func.value,buf) or get.args or get.keywords):
                self.error(printnode,"xlsxwriter requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let t={native}; py_rt::print(&[t]," ","\n"); }}')
        self.needs_xlsxwriter=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def xlwt_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("xlwt","Workbook")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("xlwt","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"xlwt requires only top-level Workbook output sequences and their three imports")
        if not 6<=len(main_nodes)<=96 or len(main_nodes)%6:
            self.error(calls[0],"xlwt requires 1..16 complete six-statement Workbook output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"xlwt requires unshadowed print")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1
                    or not isinstance(target:=node.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=node.value,ast.Call)):
                self.error(node,"xlwt requires simple public nonbuiltin assignment to constructor")
            return target.id,ctor
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"xlwt requires the exact standalone call sequence")
            return node.value
        def isname(node,name):return isinstance(node,ast.Name) and node.id==name
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        def named_method(node,name,member,n):
            return (isinstance(node.func,ast.Attribute) and node.func.attr==member and
                    isname(node.func.value,name) and len(node.args)==n and not node.keywords)
        out=[]
        for start in range(0,len(main_nodes),6):
            initial,new_sheet,put,buffer,save,printnode=main_nodes[start:start+6]
            name,ctor=assignment(initial)
            if self.module_member(ctor.func)!=("xlwt","Workbook") or ctor.args or ctor.keywords:
                self.error(initial,"xlwt requires Workbook()")
            sheet,ctor=assignment(new_sheet)
            if sheet==name or not named_method(ctor,name,"add_sheet",1) or not literal(ctor.args[0],"Sheet1"):
                self.error(new_sheet,"xlwt requires distinct sheet=workbook.add_sheet('Sheet1')")
            w=call(put)
            if not named_method(w,sheet,"write",3) or not literal(w.args[0],0) or not literal(w.args[1],0):
                self.error(put,"xlwt requires sheet.write(0,0,literal int)")
            value=w.args[2];sign=1
            if isinstance(value,ast.UnaryOp) and isinstance(value.op,(ast.UAdd,ast.USub)):
                sign=-1 if isinstance(value.op,ast.USub) else 1
                value=value.operand
            if (not isinstance(value,ast.Constant) or type(value.value) is not int
                    or not 0<=value.value<=999999999999999):
                self.error(put,"xlwt requires ordinary integer literal of magnitude <=999999999999999")
            buf,ctor=assignment(buffer)
            if buf in (name,sheet) or self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(buffer,"xlwt requires distinct new empty io.BytesIO()")
            saved=call(save)
            if not named_method(saved,name,"save",1) or not isname(saved.args[0],buf):
                self.error(save,"xlwt requires workbook.save(new_buffer)")
            pr=call(printnode)
            if not isname(pr.func,"print") or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"xlwt requires direct Base64 XLS print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isname(get.func.value,buf) or get.args or get.keywords):
                self.error(printnode,"xlwt requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let t=py_xlwt::render({sign*value.value}i128,{self.location(put)}); py_rt::print(&[t]," ","\n"); }}')
        self.needs_xlwt=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def docx_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("docx","Document")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("docx","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"docx requires only top-level Document output sequences and their three imports")
        if not 6<=len(main_nodes)<=96 or len(main_nodes)%6:
            self.error(calls[0],"docx requires 1..16 complete six-statement Document output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"docx requires unshadowed print")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1
                    or not isinstance(target:=node.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=node.value,ast.Call)):
                self.error(node,"docx requires simple public nonbuiltin assignment to constructor")
            return target.id,ctor
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"docx requires the exact standalone call sequence")
            return node.value
        def isname(node,name):return isinstance(node,ast.Name) and node.id==name
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        def named_method(node,name,member,n):
            return (isinstance(node.func,ast.Attribute) and node.func.attr==member and
                    isname(node.func.value,name) and len(node.args)==n and not node.keywords)
        out=[]
        for start in range(0,len(main_nodes),6):
            initial,new_para,show,buffer,save,printnode=main_nodes[start:start+6]
            name,ctor=assignment(initial)
            if self.module_member(ctor.func)!=("docx","Document") or ctor.args or ctor.keywords:
                self.error(initial,"docx requires Document()")
            para,ctor=assignment(new_para)
            if para==name or not named_method(ctor,name,"add_paragraph",1):
                self.error(new_para,"docx requires distinct paragraph=doc.add_paragraph(literal str)")
            value=ctor.args[0]
            if (not isinstance(value,ast.Constant) or type(value.value) is not str or len(value.value)>256 or
                    any(not (32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff) for c in value.value)):
                self.error(new_para,"docx requires bounded XML-compatible literal paragraph text")
            shown=call(show)
            if (not isname(shown.func,"print") or len(shown.args)!=1 or shown.keywords
                    or not isinstance(attr:=shown.args[0],ast.Attribute) or attr.attr!="text" or not isname(attr.value,para)):
                self.error(show,"docx requires direct print(paragraph.text)")
            buf,ctor=assignment(buffer)
            if buf in (name,para) or self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(buffer,"docx requires distinct new empty io.BytesIO()")
            saved=call(save)
            if not named_method(saved,name,"save",1) or not isname(saved.args[0],buf):
                self.error(save,"docx requires doc.save(new_buffer)")
            pr=call(printnode)
            if not isname(pr.func,"print") or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"docx requires direct Base64 DOCX print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isname(get.func.value,buf) or get.args or get.keywords):
                self.error(printnode,"docx requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let (t,b)=py_docx::workflow({rust_string(value.value)},{self.location(new_para)}); py_rt::print(&[t]," ","\n"); py_rt::print(&[b]," ","\n"); }}')
        self.needs_docx=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def pptx_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("pptx","Presentation")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("pptx","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"pptx requires only top-level Presentation output sequences and their three imports")
        if not 8<=len(main_nodes)<=128 or len(main_nodes)%8:
            self.error(calls[0],"pptx requires 1..16 complete eight-statement output sequences")
        for builtin in ("print","len"):
            if self.declared(builtin) or self.shadowed_builtin(builtin,scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
                self.error(calls[0],"pptx requires unshadowed print and len")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1
                    or not isinstance(target:=node.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=node.value,ast.Call)):
                self.error(node,"pptx requires simple public nonbuiltin assignment to constructor")
            return target.id,ctor
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"pptx requires the exact standalone call sequence")
            return node.value
        def isname(node,name):return isinstance(node,ast.Name) and node.id==name
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        def attribute(node,name,member):
            return isinstance(node,ast.Attribute) and node.attr==member and isname(node.value,name)
        def named_method(node,name,member,n):
            return attribute(node.func,name,member) and len(node.args)==n and not node.keywords
        def nested_method(node,name,collection,member,n):
            return (isinstance(node.func,ast.Attribute) and node.func.attr==member
                    and attribute(node.func.value,name,collection) and len(node.args)==n and not node.keywords)
        def length(node,name,member):
            return isinstance(node,ast.Call) and isname(node.func,"len") and len(node.args)==1 and not node.keywords and attribute(node.args[0],name,member)
        out=[]
        for start in range(0,len(main_nodes),8):
            initial,new_slide,new_box,write,show,buffer,save,printnode=main_nodes[start:start+8]
            name,ctor=assignment(initial)
            if self.module_member(ctor.func)!=("pptx","Presentation") or ctor.args or ctor.keywords:
                self.error(initial,"pptx requires Presentation()")
            slide,ctor=assignment(new_slide)
            if (slide==name or not nested_method(ctor,name,"slides","add_slide",1)
                    or not isinstance(layout:=ctor.args[0],ast.Subscript) or not attribute(layout.value,name,"slide_layouts") or not literal(layout.slice,6)):
                self.error(new_slide,"pptx requires slide=presentation.slides.add_slide(presentation.slide_layouts[6])")
            box,ctor=assignment(new_box)
            if box in (name,slide) or not nested_method(ctor,slide,"shapes","add_textbox",4):
                self.error(new_box,"pptx requires distinct textbox=slide.shapes.add_textbox(x,y,w,h)")
            if any(not isinstance(a,ast.Constant) or type(a.value) is not int for a in ctor.args):
                self.error(new_box,"pptx EMU geometry requires four ordinary unsigned integer literals")
            x,y,w,h=(a.value for a in ctor.args)
            if not (0<=x<=9144000 and 0<=y<=6858000 and 1<=w<=9144000 and 1<=h<=6858000 and x+w<=9144000 and y+h<=6858000):
                self.error(new_box,"pptx textbox outside bounded slide EMU geometry")
            if (not isinstance(write,ast.Assign) or len(write.targets)!=1 or not attribute(write.targets[0],box,"text")
                    or not isinstance(value:=write.value,ast.Constant) or type(value.value) is not str):
                self.error(write,"pptx requires textbox.text=literal str")
            text=value.value
            if (len(text)>256 or any(not (32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff) for c in text)
                    or re.search(r"_[xX][0-9A-Fa-f]{4}_",text)):
                self.error(write,"pptx requires bounded XML-compatible literal text excluding escape-like sequences")
            shown=call(show)
            if (not isname(shown.func,"print") or len(shown.args)!=7 or shown.keywords
                    or not length(shown.args[0],name,"slides") or not length(shown.args[1],slide,"shapes")
                    or not all(attribute(a,box,f) for a,f in zip(shown.args[2:],("left","top","width","height","text")))):
                self.error(show,"pptx requires exact direct print of slide count, shape count, left/top/width/height/text")
            buf,ctor=assignment(buffer)
            if buf in (name,slide,box) or self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(buffer,"pptx requires distinct new empty io.BytesIO()")
            saved=call(save)
            if not named_method(saved,name,"save",1) or not isname(saved.args[0],buf):
                self.error(save,"pptx requires presentation.save(new_buffer)")
            pr=call(printnode)
            if not isname(pr.func,"print") or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"pptx requires direct Base64 PPTX print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isname(get.func.value,buf) or get.args or get.keywords):
                self.error(printnode,"pptx requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let (t,b)=py_pptx::workflow({x}i128,{y}i128,{w}i128,{h}i128,{rust_string(text)},{self.location(new_box)}); py_rt::print(&[t]," ","\n"); py_rt::print(&[b]," ","\n"); }}')
        self.needs_pptx=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def odf_main(self,tree:ast.Module,main_nodes:list[ast.stmt],scope:Scope)->list[str]|None:
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and self.module_member(n.func)==("odf","OpenDocumentText")]
        if not calls:return None
        if (self.functions or self.async_functions or self.records or self.enums or self.pydantic_models
                or any(mod not in ("odf","io","base64") for mod,_ in self.imports.values())):
            self.error(calls[0],"odf requires only top-level ODT output sequences and their imports")
        if not 5<=len(main_nodes)<=80 or len(main_nodes)%5:
            self.error(calls[0],"odf requires 1..16 complete five-statement output sequences")
        if self.declared("print") or self.shadowed_builtin("print",scope) or self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores:
            self.error(calls[0],"odf requires unshadowed print")
        def assignment(node):
            if (not isinstance(node,ast.Assign) or len(node.targets)!=1
                    or not isinstance(target:=node.targets[0],ast.Name)
                    or not self.public_record_name(target.id) or target.id in vars(builtins)
                    or self.declared(target.id) or not isinstance(ctor:=node.value,ast.Call)):
                self.error(node,"odf requires simple public nonbuiltin assignment to constructor")
            return target.id,ctor
        def call(node):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):
                self.error(node,"odf requires exact standalone call sequence")
            return node.value
        def isname(node,name):return isinstance(node,ast.Name) and node.id==name
        def literal(node,expected):
            return isinstance(node,ast.Constant) and type(node.value) is type(expected) and node.value==expected
        def attribute(node,name,member):
            return isinstance(node,ast.Attribute) and node.attr==member and isname(node.value,name)
        def named_method(node,name,member,n):
            return attribute(node.func,name,member) and len(node.args)==n and not node.keywords
        out=[]
        for start in range(0,len(main_nodes),5):
            initial,write,buffer,save,printnode=main_nodes[start:start+5]
            name,ctor=assignment(initial)
            if self.module_member(ctor.func)!=("odf","OpenDocumentText") or ctor.args or ctor.keywords:
                self.error(initial,"odf requires explicit OpenDocumentText()")
            added=call(write)
            if (not isinstance(added.func,ast.Attribute) or added.func.attr!="addElement"
                    or not attribute(added.func.value,name,"text") or len(added.args)!=1 or added.keywords
                    or not isinstance(para:=added.args[0],ast.Call) or self.module_member(para.func)!=("odf","P")
                    or para.args or len(para.keywords)!=1 or para.keywords[0].arg!="text"
                    or not isinstance(value:=para.keywords[0].value,ast.Constant) or type(value.value) is not str):
                self.error(write,"odf requires document.text.addElement(P(text=literal str))")
            text=value.value
            if len(text)>256 or any((ord(c)&0xffff)>=0xfffe or not (c in "\t\n\r" or 32<=ord(c)<=126 or 0xa0<=ord(c)<=0xd7ff or 0xe000<=ord(c)<=0xfffd or 0x10000<=ord(c)<=0x10ffff) for c in text):
                self.error(write,"odf requires bounded XML-compatible literal text")
            buf,ctor=assignment(buffer)
            if buf==name or self.module_member(ctor.func)!=("io","BytesIO") or ctor.args or ctor.keywords:
                self.error(buffer,"odf requires distinct new empty io.BytesIO()")
            saved=call(save)
            if not named_method(saved,name,"save",1) or not isname(saved.args[0],buf):
                self.error(save,"odf requires document.save(new_buffer)")
            pr=call(printnode)
            if not isname(pr.func,"print") or len(pr.args)!=1 or pr.keywords:
                self.error(printnode,"odf requires direct Base64 ODT print output")
            outer=pr.args[0]
            if (not isinstance(outer,ast.Call) or not isinstance(outer.func,ast.Attribute) or outer.func.attr!="decode"
                    or len(outer.args)!=1 or outer.keywords or not literal(outer.args[0],"ascii")
                    or not isinstance(enc:=outer.func.value,ast.Call) or self.module_member(enc.func)!=("base64","b64encode")
                    or len(enc.args)!=1 or enc.keywords or not isinstance(get:=enc.args[0],ast.Call)
                    or not isinstance(get.func,ast.Attribute) or get.func.attr!="getvalue"
                    or not isname(get.func.value,buf) or get.args or get.keywords):
                self.error(printnode,"odf requires print(base64.b64encode(buffer.getvalue()).decode('ascii'))")
            out.append(f'{{ let b=py_odf::workflow({rust_string(text)},{self.location(write)}); py_rt::print(&[b]," ","\n"); }}')
        self.needs_odf=self.needs_bytes=True
        self.used_byte_codecs.add("base64")
        return out

    def compile(self, tree: ast.Module, runtime: str) -> str:
        main_nodes: list[ast.stmt] = []
        entries = self.strip_docstring(tree.body)
        if any((isinstance(n, ast.Import) and any(a.name == "typer" for a in n.names))
               or (isinstance(n, ast.ImportFrom) and not n.level and n.module == "typer") for n in entries):
            entries = self.prepare_typer(entries)
        if any((isinstance(n, ast.Import) and any(a.name == "decorator" for a in n.names))
               or (isinstance(n, ast.ImportFrom) and not n.level and n.module == "decorator") for n in entries):
            entries = self.prepare_decorator(entries)
        for node in entries:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self.register_import(node, after_code=bool(main_nodes))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if main_nodes:
                    self.error(node, "place typed function definitions before executable statements")
                self.register_function(node)
            elif isinstance(node, ast.ClassDef):
                if main_nodes:
                    self.error(node, "place class declarations before executable statements")
                decorators = node.decorator_list
                is_dataclass = ("dataclasses", "dataclass")
                if len(decorators) == 1 and self.module_member(decorators[0]) == is_dataclass:
                    self.register_dataclass(node)
                elif any(self.module_member(d.func if isinstance(d, ast.Call) else d) == is_dataclass
                         for d in decorators):
                    self.error(node, "use @dataclass alone, with no parentheses or decorator options")
                elif any(self.module_member(d.func if isinstance(d, ast.Call) else d) == ("attrs", "define")
                         for d in decorators):
                    if len(decorators) != 1:
                        self.error(node, "use attrs.define alone, with no other decorators")
                    decorator = decorators[0]
                    if isinstance(decorator, ast.Call) and (decorator.args or decorator.keywords):
                        self.error(node, "attrs.define decorator takes no options in this subset")
                    self.register_attrs(node)
                elif any(self.module_member(b) == ("pydantic", "BaseModel") for b in node.bases):
                    self.register_pydantic(node)
                else:
                    self.register_enum(node)
            else:
                main_nodes.append(node)
        if not any(mod in {"tokenize", "click", "loguru"} for mod, _ in self.imports.values()):
            for node in tree.body:
                if isinstance(node, ast.ImportFrom) and node.module == "io":
                    for alias in node.names:
                        if alias.name == "StringIO":
                            self.error(alias, "unsupported io member 'StringIO'")
        self.main_builtin_stores = self.builtin_stores(main_nodes)
        if any(mod=="xarray" for mod,_ in self.imports.values()):
            arrays=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and self.module_member(n.func)==("xarray","DataArray")]
            if arrays and (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores):
                self.error(arrays[0],"xarray requires unshadowed module builtins")
        if any(mod=="treelib" for mod,_ in self.imports.values()):
            constructors=[];mutators=[]
            for n in main_nodes:
                assigned=(isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
                          and self.public_record_name(n.targets[0].id) and n.targets[0].id not in vars(builtins))
                if not (assigned or isinstance(n,ast.Expr)) or not isinstance(c:=n.value,ast.Call):continue
                if assigned and self.module_member(c.func)==("treelib","Tree"):constructors.append(c)
                if isinstance(c.func,ast.Attribute) and c.func.attr=="create_node":mutators.append(c)
            if constructors and (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores):
                self.error(constructors[0],"treelib requires unshadowed module builtins")
            if len(constructors)>16:self.error(constructors[16],"treelib allows at most 16 Tree constructors")
            self.treelib_constructors=set(constructors);self.treelib_mutators=set(mutators)
        if any(mod=="anytree" for mod,_ in self.imports.values()):
            constructors=[n.value for n in main_nodes if isinstance(n,ast.Assign) and len(n.targets)==1
                          and isinstance(n.targets[0],ast.Name) and self.public_record_name(n.targets[0].id)
                          and n.targets[0].id not in vars(builtins) and isinstance(n.value,ast.Call)
                          and self.module_member(n.value.func)==("anytree","Node")]
            if constructors and (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores):
                self.error(constructors[0],"anytree requires unshadowed module builtins")
            if len(constructors)>64:self.error(constructors[64],"anytree allows at most 64 Node constructors")
            self.anytree_constructors=set(constructors)
        if any(mod=="rustworkx" for mod,_ in self.imports.values()):
            constructors=[];mutators=[]
            for n in main_nodes:
                assigned=(isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
                          and self.public_record_name(n.targets[0].id) and n.targets[0].id not in vars(builtins))
                if not (assigned or isinstance(n,ast.Expr)) or not isinstance(c:=n.value,ast.Call):continue
                if assigned and self.module_member(c.func)==("rustworkx","PyGraph"):constructors.append(c)
                if isinstance(c.func,ast.Attribute) and c.func.attr in ("add_node","add_edge"):mutators.append(c)
            if constructors and (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores):
                self.error(constructors[0],"rustworkx requires unshadowed module builtins")
            if len(constructors)>16:self.error(constructors[16],"rustworkx allows at most 16 graph constructors")
            self.rustworkx_constructors=set(constructors);self.rustworkx_mutators=set(mutators)
        if any(mod=="igraph" for mod,_ in self.imports.values()):
            rings=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                   and n.func.attr=="Ring" and self.module_member(n.func.value)==("igraph","Graph")]
            if rings and (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores):
                self.error(rings[0],"igraph requires unshadowed module builtins")
        if any(mod=="networkx" for mod,_ in self.imports.values()):
            constructors=[n.value for n in main_nodes if isinstance(n,ast.Assign) and len(n.targets)==1
                          and isinstance(n.targets[0],ast.Name) and self.public_record_name(n.targets[0].id)
                          and n.targets[0].id not in vars(builtins) and isinstance(n.value,ast.Call)
                          and self.module_member(n.value.func)==("networkx","Graph")]
            edges=[n.value for n in main_nodes if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
                   and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=="add_edge"]
            if constructors and (self.declared("__builtins__") or "__builtins__" in self.main_builtin_stores):
                self.error(constructors[0],"networkx requires unshadowed module builtins")
            if len(constructors)>16:self.error(constructors[16],"networkx allows at most 16 graph constructors")
            self.networkx_constructors=set(constructors);self.networkx_edges=set(edges)
        if any(mod == "warnings" for mod, _ in self.imports.values()):
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in {
                        "__warningregistry__", "__name__", "__builtins__"}:
                    self.error(node, "cannot replace special module warning state")
        # No implicit pyplot global state: validate the entire top-level pair
        # before compiling, and allow these exact statement nodes only.
        matplotlib_calls = [n.value for n in main_nodes
                            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                            and self.module_member(n.value.func) in {("matplotlib", "plot"), ("matplotlib", "savefig")}]
        if matplotlib_calls:
            if len(matplotlib_calls) != 2 or [self.module_member(c.func)[1] for c in matplotlib_calls] != ["plot", "savefig"]:
                self.error(matplotlib_calls[0], "matplotlib requires exactly one direct top-level plot followed by savefig")
            self.matplotlib_plot, self.matplotlib_save = matplotlib_calls
        if any(mod=="sympy" for mod,_ in self.imports.values()):
            calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and self.module_member(n.func)==("sympy","Symbol")]
            if calls:
                if len(calls)!=1:self.error(calls[1],"sympy supports exactly one Symbol constructor in a program")
                self.sympy_symbol_call=calls[0]
                if not any(isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
                           and self.public_record_name(n.targets[0].id) and n.targets[0].id not in vars(builtins)
                           and n.value is self.sympy_symbol_call for n in main_nodes):
                    self.error(calls[0],"sympy Symbol must be directly assigned to a top-level public name")
        if any(mod=="mpmath" for mod,_ in self.imports.values()) and main_nodes:
            first=main_nodes[0]
            if (isinstance(first,ast.Assign) and len(first.targets)==1
                    and isinstance(t:=first.targets[0],ast.Attribute) and t.attr=="dps"
                    and self.module_member(t.value) in (("mpmath","<mp>"),("mpmath","mp"))):
                if not isinstance(v:=first.value,ast.Constant) or type(v.value) is not int or not 10<=v.value<=17:
                    self.error(first,"mpmath mp.dps must be one ordinary literal integer10..17")
                self.mpmath_dps=v.value
                main_nodes=main_nodes[1:]
        funcs = [self.compile_function(fn) for fn in (*self.functions.values(), *self.async_functions.values())]
        scope = Scope(self)
        reportlab_body = self.reportlab_main(tree,main_nodes,scope)
        fpdf_body = self.fpdf_main(tree,main_nodes,scope)
        openpyxl_body = self.openpyxl_main(tree,main_nodes,scope)
        xlsxwriter_body = self.xlsxwriter_main(tree,main_nodes,scope)
        xlwt_body = self.xlwt_main(tree,main_nodes,scope)
        docx_body = self.docx_main(tree,main_nodes,scope)
        pptx_body = self.pptx_main(tree,main_nodes,scope)
        odf_body = self.odf_main(tree,main_nodes,scope)
        main_body = self.block(main_nodes, scope) if reportlab_body is None and fpdf_body is None and openpyxl_body is None and xlsxwriter_body is None and xlwt_body is None and docx_body is None and pptx_body is None and odf_body is None else next(body for body in (reportlab_body,fpdf_body,openpyxl_body,xlsxwriter_body,xlwt_body,docx_body,pptx_body,odf_body) if body is not None)
        if self.typer_invocation is not None:
            fn = self.functions[self.typer_callback]
            main_body.append(f"{fn.rust_name}(py_typer::argument({self.location(self.typer_invocation)}));")
        # Keep file paths private and the result reproducible across directories.
        source_literal = rust_string(self.source_path.name.encode("utf-8", "backslashreplace").decode())
        a1_runtime: list[str] = []
        if self.needs_a1:
            native = Path(__file__).with_name("native")
            a1_runtime = ["mod py_stringprep {", (native / "stringprep_a1.rs").read_text(encoding="utf-8").rstrip(),
                          "mod data {", (native / "stringprep_a1_data.rs").read_text(encoding="utf-8").rstrip(),
                          "}", "}"]
        if self.needs_tempfile:
            needle = "        std::process::exit(1)"
            assert runtime.count(needle) == 1
            runtime = runtime.replace(needle, "        super::py_tempfile::cleanup_all();\n" + needle)
        if self.needs_jsonpatch:
            # Append a child module inside py_rt only for active jsonpatch.
            # Earlier generated sources retain their byte-identical runtime.
            assert runtime.rstrip().endswith("}")
            body = Path(__file__).with_name("native").joinpath("jsonpatch.rs").read_text(encoding="utf-8").rstrip()
            runtime = runtime.rstrip()[:-1] + body + "\n}\n"
        bytes_runtime: list[str] = []
        for needed, module, filename in ((self.needs_bytes, "py_bytes", "bytes.rs"),
                                         (self.needs_array, "py_array", "array.rs"),
                                         (self.needs_io, "py_io", "io_bytesio.rs"),
                                         (self.needs_asyncio, "py_asyncio", "asyncio.rs"),
                                         (self.needs_matplotlib, "py_matplotlib", "matplotlib.rs"),
                                         (self.needs_cattrs, "py_cattrs", "cattrs.rs"),
                                         (self.needs_annotated, "py_annotated", "annotated_types.rs"),
                                         (self.needs_typingext, "py_typingext", "typing_extensions.rs"),
                                         (self.needs_platformdirs, "py_platformdirs", "platformdirs.rs"),
                                         (self.needs_packaging, "py_packaging", "packaging.rs"),
                                         (self.needs_random, "py_random", "random.rs"),
                                         (self.needs_locale, "py_locale", "locale.rs"),
                                         (self.needs_gettext, "py_gettext", "gettext.rs"),
                                         (self.needs_platform, "py_platform", "platform.rs"),
                                         (self.needs_socket, "py_socket", "socket.rs"),
                                         (self.needs_concurrent, "py_concurrent", "concurrent.rs"),
                                         (self.needs_threading, "py_threading", "threading.rs"),
                                         (self.needs_queue, "py_queue", "queue.rs"),
                                         (self.needs_os, "py_os", "os.rs"),
                                         (self.needs_shutil, "py_shutil", "shutil.rs"),
                                         (self.needs_tempfile, "py_tempfile", "tempfile.rs"),
                                         (self.needs_glob, "py_glob", "glob.rs"),
                                         (self.needs_toml, "py_toml", "tomllib.rs"),
                                         (self.needs_tomlkit, "py_tomlkit", "tomlkit.rs"),
                                         (self.needs_ujson, "py_ujson", "ujson.rs"),
                                         (self.needs_json5, "py_json5", "json5.rs"),
                                         (self.needs_cbor2, "py_cbor2", "cbor2.rs"),
                                         (self.needs_jsonschema, "py_jsonschema", "jsonschema.rs"),
                                         (self.needs_jmespath, "py_jmespath", "jmespath.rs"),
                                         (self.needs_xmltodict, "py_xmltodict", "xmltodict.rs"),
                                         (self.needs_bs4, "py_bs4", "bs4.rs"),
                                         (self.needs_webencodings, "py_webencodings", "webencodings.rs"),
                                         (self.needs_tinycss2, "py_tinycss2", "tinycss2.rs"),
                                         (self.needs_jsonpointer, "py_jsonpointer", "jsonpointer.rs"),
                                         (self.needs_referencing, "py_referencing", "referencing.rs"),
                                         (self.needs_fastjsonschema, "py_fastjsonschema", "fastjsonschema.rs"),
                                         (self.needs_jsonpickle, "py_jsonpickle", "jsonpickle.rs"),
                                         (self.needs_msgpack, "py_msgpack", "msgpack.rs"),
                                         (self.needs_simplejson_loads, "py_simplejson", "simplejson.rs"),
                                         (self.needs_tomli_w, "py_tomli_w", "tomli_w.rs"),
                                         (self.needs_orjson, "py_orjson", "orjson.rs"),
                                         (self.needs_msgspec, "py_msgspec", "msgspec.rs"),
                                         (self.needs_html, "py_html", "html.rs"),
                                         (self.needs_docutils, "py_docutils", "docutils.rs"),
                                         (self.needs_imageio or self.needs_pypng, "py_png_decode", "png_decode.rs"),
                                         (self.needs_svgpathtools, "py_svgpathtools", "svgpathtools.rs"),
                                         (self.needs_fonttools, "py_fonttools", "fonttools.rs"),
                                         (self.needs_pypng, "py_pypng", "pypng.rs"),
                                         (self.needs_imageio, "py_imageio", "imageio.rs"),
                                         (self.needs_imageio_ffmpeg, "py_imageio_ffmpeg", "imageio_ffmpeg.rs"),
                                         (self.needs_svgwrite, "py_svgwrite", "svgwrite.rs"),
                                         (self.needs_qrcode or self.needs_segno, "py_qr_v1", "qr_v1.rs"),
                                         (self.needs_segno, "py_segno", "segno.rs"),
                                         (self.needs_qrcode, "py_qrcode", "qrcode.rs"),
                                         (self.needs_barcode, "py_barcode", "barcode.rs"),
                                         (self.needs_tifffile, "py_tifffile", "tifffile.rs"),
                                         (self.needs_cairosvg, "py_cairosvg", "cairosvg.rs"),
                                         (self.needs_drawsvg, "py_drawsvg", "drawsvg.rs"),
                                         (self.needs_pypdf, "py_pypdf", "pypdf.rs"),
                                         (self.needs_reportlab, "py_reportlab", "reportlab.rs"),
                                         (self.needs_fpdf, "py_fpdf", "fpdf.rs"),
                                         (self.needs_openpyxl, "py_openpyxl", "openpyxl.rs"),
                                         (self.needs_xlwt, "py_xlwt", "xlwt.rs"),
                                         (self.needs_docx, "py_docx", "docx.rs"),
                                         (self.needs_pptx, "py_pptx", "pptx.rs"),
                                         (self.needs_odf, "py_odf", "odf.rs"),
                                         (self.needs_xlsxwriter, "py_xlsxwriter", "xlsxwriter.rs"),
                                         (self.needs_xlrd, "py_xlrd", "xlrd.rs"),
                                         (self.needs_pdfminer, "py_pdfminer", "pdfminer.rs"),
                                         (self.needs_pdfplumber, "py_pdfplumber", "pdfplumber.rs"),
                                         (self.needs_frontmatter, "py_frontmatter", "frontmatter.rs"),
                                         (self.needs_feedparser, "py_feedparser", "feedparser.rs"),
                                         (self.needs_icalendar, "py_icalendar", "icalendar.rs"),
                                         (self.needs_vobject, "py_vobject", "vobject.rs"),
                                         (self.needs_pillow, "py_pillow", "pillow.rs"),
                                         (self.needs_jinja2, "py_jinja2", "jinja2.rs"),
                                         (self.needs_pygments, "py_pygments", "pygments.rs"),
                                         (self.needs_mako, "py_mako", "mako.rs"),
                                         (self.needs_markdown_it, "py_markdown_it", "markdown_it.rs"),
                                         (self.needs_mistune, "py_mistune", "mistune.rs"),
                                         (self.needs_cssselect2, "py_cssselect2", "cssselect2.rs"),
                                         (self.needs_markdown, "py_markdown", "markdown.rs"),
                                         (self.needs_markdownify, "py_markdownify", "markdownify.rs"),
                                         (self.needs_lark, "py_lark", "lark.rs"),
                                         (self.needs_pyparsing, "py_pyparsing", "pyparsing.rs"),
                                         (self.needs_parsimonious, "py_parsimonious", "parsimonious.rs"),
                                         (self.needs_parsy, "py_parsy", "parsy.rs"),
                                         (self.needs_pycparser, "py_pycparser", "pycparser.rs"),
                                         (self.needs_sqlparse, "py_sqlparse", "sqlparse.rs"),
                                         (self.needs_sqlglot, "py_sqlglot", "sqlglot.rs"),
                                         (self.needs_dotenv, "py_dotenv", "dotenv.rs"),
                                         (self.needs_numpy, "py_numpy", "numpy.rs"),
                                         (self.needs_scipy, "py_scipy", "scipy.rs"),
                                         (self.needs_pandas, "py_pandas", "pandas.rs"),
                                         (self.needs_polars, "py_polars", "polars.rs"),
                                         (self.needs_pyarrow, "py_pyarrow", "pyarrow.rs"),
                                         (self.needs_duckdb, "py_duckdb", "duckdb.rs"),
                                         (self.needs_numexpr, "py_numexpr", "numexpr.rs"),
                                         (self.needs_bottleneck, "py_bottleneck", "bottleneck.rs"),
                                         (self.needs_numba, "py_numba", "numba.rs"),
                                         (self.needs_llvmlite, "py_llvmlite", "llvmlite.rs"),
                                         (self.needs_sympy, "py_sympy", "sympy.rs"),
                                         (self.needs_mpmath, "py_mpmath", "mpmath.rs"),
                                         (self.needs_sklearn, "py_sklearn", "sklearn.rs"),
                                         (self.needs_statsmodels, "py_statsmodels", "statsmodels.rs"),
                                         (self.needs_skimage, "py_skimage", "skimage.rs"),
                                         (self.needs_cv2, "py_cv2", "cv2.rs"),
                                         (self.needs_networkx, "py_networkx", "networkx.rs"),
                                         (self.needs_igraph, "py_igraph", "igraph.rs"),
                                         (self.needs_rustworkx, "py_rustworkx", "rustworkx.rs"),
                                         (self.needs_anytree, "py_anytree", "anytree.rs"),
                                         (self.needs_treelib, "py_treelib", "treelib.rs"),
                                         (self.needs_xarray, "py_xarray", "xarray.rs"),
                                         (self.needs_einops, "py_einops", "einops.rs"),
                                         (self.needs_opt_einsum, "py_opt_einsum", "opt_einsum.rs"),
                                         (self.needs_bsdiff4, "py_bsdiff4", "bsdiff4.rs"),
                                         (self.needs_html2text, "py_html2text", "html2text.rs"),
                                         (self.needs_markupsafe, "py_markupsafe", "markupsafe.rs"),
                                         (self.needs_html5lib, "py_html5lib", "html5lib.rs"),
                                         (self.needs_cssselect, "py_cssselect", "cssselect.rs"),
                                         (self.needs_lxml, "py_lxml", "lxml.rs"),
                                         (self.needs_striprtf, "py_striprtf", "striprtf.rs"),
                                         (self.needs_chess, "py_chess", "chess.rs"),
                                         (self.needs_soupsieve, "py_soupsieve", "soupsieve.rs"),
                                         (self.needs_xml, "py_xml", "xml.rs"),
                                         (self.needs_defusedxml, "py_defusedxml", "defusedxml.rs"),
                                         (self.needs_email, "py_email", "email_datetime.rs"),
                                         (self.needs_urllib, "py_urllib", "urllib_quote.rs"),
                                         (self.needs_http, "py_http", "http_status.rs"),
                                         (self.needs_date, "py_date", "date.rs"),
                                         (self.needs_munch, "py_munch", "munch.rs"),
                                         (self.needs_addict, "py_addict", "addict.rs"),
                                         (self.needs_pendulum, "py_pendulum", "pendulum.rs"),
                                         (self.needs_dateparser, "py_dateparser", "dateparser.rs"),
                                         (self.needs_yaml_scalar, "py_yaml_scalar", "yaml_scalar.rs"),
                                         (self.needs_ruamel, "py_ruamel", "ruamel_yaml.rs"),
                                         (self.needs_parsedatetime, "py_parsedatetime", "parsedatetime.rs"),
                                         (self.needs_isodate, "py_isodate", "isodate.rs"),
                                         (self.needs_iso8601, "py_iso8601", "iso8601.rs"),
                                         (self.needs_pytz, "py_pytz", "pytz_utc.rs"),
                                         (self.needs_holidays, "py_holidays", "holidays_us_2024.rs"),
                                         (self.needs_tzdata, "py_tzdata", "tzdata_utc.rs"),
                                         (self.needs_arrow, "py_arrow", "arrow.rs"),
                                         (self.needs_six, "py_six", "six.rs"),
                                         (self.needs_boltons, "py_boltons", "boltons.rs"),
                                         (self.needs_more_itertools, "py_more_itertools", "more_itertools.rs"),
                                         (self.needs_toolz, "py_toolz", "toolz.rs"),
                                         (self.needs_cachetools, "py_cachetools", "cachetools.rs"),
                                         (self.needs_colorlog, "py_colorlog", "colorlog.rs"),
                                         (self.needs_typer, "py_typer", "typer.rs"),
                                         (self.needs_click, "py_click", "click.rs"),
                                         (self.needs_wrapt, "py_wrapt", "wrapt.rs"),
                                         (self.needs_structlog, "py_structlog", "structlog.rs"),
                                         (self.needs_tqdm, "py_tqdm", "tqdm.rs"),
                                         (self.needs_loguru, "py_loguru", "loguru.rs"),
                                         (self.needs_rich, "py_rich", "rich.rs"),
                                         (self.needs_termcolor, "py_termcolor", "termcolor.rs"),
                                         (self.needs_tabulate, "py_tabulate", "tabulate.rs"),
                                         (self.needs_babel, "py_babel", "babel.rs"),
                                         (self.needs_humanize, "py_humanize", "humanize.rs"),
                                         (self.needs_inflection, "py_inflection", "inflection.rs"),
                                         (self.needs_inflect, "py_inflect", "inflect.rs"),
                                         (self.needs_slugify, "py_slugify", "slugify.rs"),
                                         (self.needs_text_unidecode, "py_text_unidecode", "text_unidecode.rs"),
                                         (self.needs_unidecode, "py_unidecode", "unidecode.rs"),
                                         (self.needs_wcwidth, "py_wcwidth", "wcwidth.rs"),
                                         (self.needs_emoji, "py_emoji", "emoji.rs"),
                                         (self.needs_chardet, "py_chardet", "chardet.rs"),
                                         (self.needs_charset_normalizer, "py_charset_normalizer", "charset_normalizer.rs"),
                                         (self.needs_idna, "py_idna", "idna.rs"),
                                         (self.needs_yarl, "py_yarl", "yarl.rs"),
                                         (self.needs_multidict, "py_multidict", "multidict.rs"),
                                         (self.needs_frozendict, "py_frozendict", "frozendict.rs"),
                                         (self.needs_immutables, "py_immutables", "immutables.rs"),
                                         (self.needs_rpds, "py_rpds", "rpds.rs"),
                                         (self.needs_bidict, "py_bidict", "bidict.rs"),
                                         (self.needs_pyrsistent, "py_pyrsistent", "pyrsistent.rs"),
                                         (self.needs_frozenlist, "py_frozenlist", "frozenlist.rs"),
                                         (self.needs_sorted, "py_sorted", "sortedcontainers.rs"),
                                         (self.needs_dateutil, "py_dateutil", "dateutil.rs"),
                                         (self.needs_calendar, "py_calendar", "calendar.rs"),
                                         (self.needs_time, "py_time", "time_gmtime.rs"),
                                         (self.needs_zoneinfo, "py_zoneinfo", "zoneinfo_utc.rs"),
                                         (self.needs_uuid, "py_uuid", "uuid_hex.rs"),
                                         (self.needs_ipaddress, "py_ipaddress", "ipaddress_v4.rs"),
                                         (self.needs_posixpath, "py_posixpath", "posixpath.rs"),
                                         (self.needs_ntpath, "py_ntpath", "ntpath.rs"),
                                         (self.needs_graphlib, "py_graphlib", "graphlib.rs"),
                                         (self.needs_config, "py_config", "configparser.rs"),
                                         (self.needs_codecs, "py_codecs", "codecs.rs"),
                                         (self.needs_re, "py_re", "re.rs"),
                                         (self.needs_fnmatch, "py_fnmatch", "fnmatch.rs"),
                                         ("base64" in self.used_byte_codecs, "py_base64", "base64.rs"),
                                         ("binascii" in self.used_byte_codecs, "py_binascii", "binascii.rs"),
                                         (self.needs_zipfile or bool({"gzip", "zlib"} & self.used_byte_codecs), "py_gzip", "gzip.rs"),
                                         (self.needs_zipfile, "py_zipfile", "zipfile.rs"),
                                         (self.needs_tarfile, "py_tarfile", "tarfile.rs"),
                                         (self.needs_sqlite3, "py_sqlite3", "sqlite3.rs"),
                                         (self.needs_argparse, "py_argparse", "argparse.rs"),
                                         (self.needs_unittest, "py_unittest", "unittest.rs"),
                                         (self.needs_warnings, "py_warnings", "warnings.rs"),
                                         (self.needs_logging, "py_logging", "logging.rs"),
                                         (self.needs_contextlib, "py_contextlib", "contextlib.rs"),
                                         (self.needs_ast, "py_ast", "ast.rs"),
                                         (self.needs_doctest, "py_doctest", "doctest.rs"),
                                         (self.needs_tokenize, "py_tokenize", "tokenize.rs"),
                                         (self.needs_dis, "py_dis", "dis.rs"),
                                         (self.needs_keyword, "py_keyword", "keyword.rs"),
                                         (self.needs_inspect, "py_inspect", "inspect.rs"),
                                         ("zlib" in self.used_byte_codecs, "py_zlib", "zlib.rs"),
                                         ("bz2" in self.used_byte_codecs, "py_bz2", "bz2.rs"),
                                         ("lzma" in self.used_byte_codecs, "py_lzma", "lzma.rs"),
                                         (self.needs_struct, "py_struct", "struct.rs")):
            if needed:
                src = Path(__file__).with_name("native") / filename
                body = src.read_text(encoding="utf-8").rstrip()
                # Reuse the previously verified raw DEFLATE decoder without
                # changing any generated source for programs that do not use zlib.
                if module == "py_gzip" and "zlib" in self.used_byte_codecs:
                    body += "\npub(super) fn inflate_zlib(payload: &[u8]) -> Result<Vec<u8>> { inflate(payload) }"
                if module == "py_gzip" and self.needs_zipfile:
                    body += "\npub(super) fn inflate_zip(payload: &[u8]) -> Result<Vec<u8>> { inflate(payload) }"
                    body += "\npub(super) fn crc32_zip(payload: &[u8]) -> u32 { crc32(payload) }"
                if module == "py_click" and self.needs_loguru:
                    body += "\n" + src.with_name("loguru_stream.rs").read_text(encoding="utf-8").rstrip()
                if module == "py_array" and self.needs_weakref:
                    extra = src.with_name("weakref.rs").read_text(encoding="utf-8").rstrip()
                    body += "\npub mod weakref {\n" + extra + "\n}"
                bytes_runtime.extend([f"mod {module} {{", body, "}"])
        if self.needs_colorsys:
            native = Path(__file__).with_name("native")
            bytes_runtime += ["mod py_colorsys {", (native / "colorsys.rs").read_text(encoding="utf-8").rstrip(), r"""
use super::py_rt::{fail, fstr, Pos};
impl Hsv {
    pub fn len(&self) -> i128 { 3 }
    pub fn at(&self, n: i128, pos: Pos) -> f64 {
        if isize::try_from(n).is_err() {
            fail(pos, "IndexError: cannot fit 'int' into an index-sized integer");
        }
        match n {
            0 | -3 => self.0,
            1 | -2 => self.1,
            2 | -1 => self.2,
            _ => fail(pos, "IndexError: tuple index out of range"),
        }
    }
}
impl std::fmt::Display for Hsv {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "({}, {}, {})", fstr(self.0), fstr(self.1), fstr(self.2))
    }
}
pub fn checked_rgb_to_hsv(r: f64, g: f64, b: f64, pos: Pos) -> Hsv {
    rgb_to_hsv(r, g, b).unwrap_or_else(|| fail(pos, "colorsys.rgb_to_hsv requires finite float inputs in [0, 1]"))
}
""".strip(), "}"]
        if self.needs_pydantic:
            native = Path(__file__).with_name("native")
            bytes_runtime += ["mod py_pydantic {", (native / "pydantic.rs").read_text(encoding="utf-8").rstrip(),
                              "mod data {", (native / "shlex_printable.rs").read_text(encoding="utf-8").rstrip(), "}", "}"]
        if self.needs_sys:
            native = Path(__file__).with_name("native")
            bytes_runtime += ["mod py_sys {", (native / "sys_argv.rs").read_text(encoding="utf-8").rstrip(),
                              "mod data {", (native / "shlex_printable.rs").read_text(encoding="utf-8").rstrip(), "}", "}"]
            if self.needs_argparse:
                bytes_runtime.insert(len(bytes_runtime) - 1, r"""
pub(super) fn repr_arg(text: &str) -> String {
    let repr = Arguments(vec![text.to_owned()].into()).text();
    repr[1..repr.len()-1].to_owned()
}""".strip())
        if self.needs_traceback:
            native = Path(__file__).with_name("native")
            bytes_runtime += ["mod py_traceback {", (native / "traceback.rs").read_text(encoding="utf-8").rstrip(),
                              "mod data {", (native / "shlex_printable.rs").read_text(encoding="utf-8").rstrip(), "}", "}"]
        if self.needs_shlex:
            native = Path(__file__).with_name("native")
            bytes_runtime += ["mod py_shlex {", (native / "shlex.rs").read_text(encoding="utf-8").rstrip(),
                              "mod data {", (native / "shlex_printable.rs").read_text(encoding="utf-8").rstrip(), "}", "}"]
        if self.needs_pathlib or self.needs_ntpath_pair or self.needs_graphlib:
            native = Path(__file__).with_name("native")
            bytes_runtime += ["mod py_pathlib {", (native / "pathlib_posix.rs").read_text(encoding="utf-8").rstrip(),
                              "mod data {", (native / "shlex_printable.rs").read_text(encoding="utf-8").rstrip(), "}", "}"]
            if self.needs_ntpath_pair:
                # The shared string-tuple type keeps its existing repr, indexing,
                # and comparison semantics. Inject only when splitdrive is used,
                # preserving prior generated Rust byte-for-byte.
                bytes_runtime.insert(len(bytes_runtime) - 1,
                                     "pub fn from_pair(pair: (String, String)) -> Parts { Parts(vec![pair.0, pair.1].into()) }")
            if self.needs_graphlib:
                bytes_runtime.insert(len(bytes_runtime) - 1, r"""
pub fn graph_order(graph: &[(&str, &[&str])], pos: Pos) -> Parts {
    match super::py_graphlib::static_order(graph) {
        Ok(nodes) => Parts(nodes.into()),
        Err(cycle) => {
            let repr = Parts(cycle.into()).to_string();
            let list = &repr[1..repr.len()-1];
            fail(pos, &format!("CycleError: ('nodes are in a cycle', [{}])", list))
        }
    }
}
""".strip())
        csv_runtime: list[str] = []
        if self.needs_csv:
            src = Path(__file__).with_name("native") / "csv_reader.rs"
            csv_runtime = ["mod py_csv {", src.read_text(encoding="utf-8").rstrip(), "}"]
        json_runtime: list[str] = []
        if self.needs_json:
            src = Path(__file__).with_name("native") / "json.rs"
            json_runtime = ["mod py_json {", src.read_text(encoding="utf-8").rstrip(), "}"]
        pprint_runtime: list[str] = []
        if self.needs_pprint:
            src = Path(__file__).with_name("native") / "pprint.rs"
            pprint_runtime = ["mod py_pretty {", src.read_text(encoding="utf-8").rstrip(), "}"]
        matcher_runtime: list[str] = []
        if self.needs_matcher:
            src = Path(__file__).with_name("native") / "sequence_matcher.rs"
            matcher_runtime = ["mod py_matcher {", src.read_text(encoding="utf-8").rstrip(), "}"]
        nfc_runtime: list[str] = []
        if self.needs_nfc:
            # Inline fixed, checked-in Rust sources, never the host's Unicode
            # implementation or an include! path into the translator install.
            native = Path(__file__).with_name("native")
            nfc_runtime = ["mod py_nfc {", (native / "nfc.rs").read_text(encoding="utf-8").rstrip(),
                           "mod data {", (native / "nfc_data.rs").read_text(encoding="utf-8").rstrip(),
                           "}", "}"]
        return "\n".join(
            [
                f"// Generated by py2rust {VERSION}. No Python runtime is needed.",
                "#![allow(dead_code, unused_mut, unused_assignments, unused_variables, unused_parens, unreachable_code)]",
                "",
                f"const PY_SOURCE: &str = {source_literal};",
                *self.enum_constants,
                *(self.record_schema(r) for r in self.records.values()),
                "",
                "fn main() {",
                *self.indent([*scope.declarations(), *main_body]),
                "}",
                "",
                *(line for function in funcs for line in function),
                runtime.rstrip(),
                *nfc_runtime,
                *matcher_runtime,
                *pprint_runtime,
                *csv_runtime,
                *bytes_runtime,
                *json_runtime,
                *a1_runtime,
                "",
            ]
        )


def translate(input_path: Path) -> str:
    try:
        with tokenize.open(input_path) as source_file:
            source = source_file.read()
        tree = ast.parse(source, filename=str(input_path), mode="exec")
        runtime = Path(__file__).with_name("runtime.rs").read_text(encoding="utf-8")
        return Compiler(source, input_path).compile(tree, runtime)
    except SyntaxError as exc:
        raise TranslationError(str(input_path), exc.lineno or 1, exc.offset or 1, exc.msg) from None
    except UnicodeError as exc:
        raise TranslationError(str(input_path), 1, 1, f"invalid source encoding: {exc}") from None
    except RecursionError:
        raise TranslationError(str(input_path), 1, 1, "source nesting is too deep") from None


def write_output(path: Path, content: str) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            file.write(content)
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"py2rust {VERSION}")
    parser.add_argument("--list-modules", action="store_true", help="show supported module members as JSON")
    parser.add_argument("input", nargs="?", type=Path, help="Python source file")
    parser.add_argument("-o", "--output", type=Path, help="Rust file; stdout if omitted")
    options = parser.parse_args(argv)
    if options.list_modules:
        if options.input is not None or options.output is not None:
            parser.error("--list-modules cannot be combined with an input or output file")
        print(json.dumps(capabilities(), indent=2))
        return 0
    if options.input is None:
        parser.error("a Python source file is required")
    try:
        if options.output is not None and options.input.resolve() == options.output.resolve():
            parser.error("input and output refer to the same file")
        generated = translate(options.input)
        if options.output is None:
            sys.stdout.buffer.write(generated.encode("utf-8"))
        else:
            write_output(options.output, generated)
    except (OSError, TranslationError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

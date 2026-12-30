# 297 примеров библиотек Py2Rust

**296 нативных примеров + 1 отдельный пример telebot.** Каждый `.py` содержит русские пояснения и демонстрирует только конкретную проверенную часть API. Это не полная реализация 297 библиотек и не обещание, что произвольный Python-код автоматически перепишется. Снимок движка: rank 297, [текущий исходник](https://github.com/ruslanck/all-on-rust/tree/main/python/py2rust). Все 296 нативных файлов реально преобразованы, собраны rustc 1.96 и запущены на Linux x86-64 с проверкой ожидаемого результата. Для telebot отдельно подтверждена генерация Cargo-проекта, побайтово совпадающего с существующим примером; новую сборку Cargo здесь не выполняли.

## Как запустить

В текущем исходнике Py2Rust, из папки `python/py2rust`, выберите пример. Большинству не нужно устанавливать Python-библиотеку: преобразователь разбирает код, а Rust-программа выполняет ограниченный API сама. Для запуска исходного Python обычным интерпретатором соответствующая библиотека потребуется.

```bash
python3 -I py2rust.py examples/libraries/001_math.py -o demo.rs
rustc --edition=2021 demo.rs -o demo
./demo
```

Windows (PowerShell, с установленными Python и Rust):

```powershell
py -3 -I py2rust.py examples/libraries/001_math.py -o demo.rs
rustc --edition=2021 demo.rs -o demo.exe
.\demo.exe
```

Ожидаемый вывод: `9.0` и `9` на разных строках. [Все ожидаемые результаты](EXPECTED_RESULTS.md); [машиночитаемый manifest](manifest.json).

**Windows one-click v0.1.0:** установщик выпущен на более раннем снимке rank 114, где 113 нативных подмножеств. В таблице отмечено, какие библиотеки были в его списке; для остальных 183 нужен текущий исходник/новая сборка. Сами новые примеры и GUI старого установщика на Windows не проверялись. Старый GUI не передаёт аргументы и не сохраняет выходные файлы после завершения. Нужен свежий исходник для примеров после rank 114. Для файлов с аргументами и артефактами используйте CLI в отдельной папке.

### Особые примеры

Запускайте только доверенный учебный код. Для 053 os переменная `PY2RUST_EXAMPLE_LABEL` отсутствует или равна `demo`; 054 sys передайте исходное имя `054_sys.py` и аргумент `demo`; 055 glob нужен отдельный каталог, содержащий только [demo.txt](fixtures/glob/demo.txt) (бинарник вне него); 056 tempfile нужен Linux и приватный TMPDIR 0700 своего пользователя; 057 shutil создаёт новый copy.txt рядом с [source.txt](fixtures/shutil/source.txt) в приватном каталоге Linux (не перезаписывает существующий файл). 065 argparse передайте сначала имя исходника `065_argparse.py`, затем `Ada`. 085 locale использует C-локаль. 088 matplotlib создаёт `out.svg` в пустой папке. 095 platformdirs проверен на Linux c `HOME=/synthetic/home` и `XDG_CACHE_HOME=/synthetic/cache`; 122 typer передайте `122_typer.py` и `Привет 😀`; 189 imageio-ffmpeg нужен [синтетический clip.avi](fixtures/imageio_ffmpeg/clip.avi) в приватном каталоге (файл 0600 на Linux). Подробности и ожидаемые результаты в manifest. Для 087 telebot см. [TELEGRAM.md](../../TELEGRAM.md): используйте отдельный `telebot_to_rust.py`, без реального токена и сети в режиме dry-run. Не запускайте исходный бот напрямую для демонстрации.

Для форматов PNG/PDF/XLSX/XLS/DOCX/PPTX/ODT в примерах выводится Base64, а не произвольный файл на ПК. В каталоге [expected](expected/) лежат проверенные сконструированные результаты. В частности, [PPTX с одним текстовым полем](expected/208_expected.pptx) и [SVG график](expected/088_expected.svg). Это синтетические учебные артефакты.

## Список

| № | Импорт | Пример | Проверяемый API | Наличие в старом установщике |
|---:|---|---|---|---|
| 001 | math | [001_math.py](001_math.py) | sqrt, isqrt, floor, ceil, trunc, fabs, pi, e, tau | есть в списке v0.1.0 |
| 002 | operator | [002_operator.py](002_operator.py) | add, sub, mul | есть в списке v0.1.0 |
| 003 | string | [003_string.py](003_string.py) | ascii_letters, digits, hexdigits | есть в списке v0.1.0 |
| 004 | cmath | [004_cmath.py](004_cmath.py) | phase(z) | есть в списке v0.1.0 |
| 005 | statistics | [005_statistics.py](005_statistics.py) | median(seq) | есть в списке v0.1.0 |
| 006 | fractions | [006_fractions.py](006_fractions.py) | Fraction(n, d).numerator/denominator | есть в списке v0.1.0 |
| 007 | decimal | [007_decimal.py](007_decimal.py) | Decimal(str).as_tuple() для конечных десятичных чисел | есть в списке v0.1.0 |
| 008 | bisect | [008_bisect.py](008_bisect.py) | bisect_left(a, x), bisect_right(a, x) | есть в списке v0.1.0 |
| 009 | heapq | [009_heapq.py](009_heapq.py) | heappush(h, item), heappop(h) | есть в списке v0.1.0 |
| 010 | itertools | [010_itertools.py](010_itertools.py) | repeat(value, n), islice(iterable, stop) | есть в списке v0.1.0 |
| 011 | functools | [011_functools.py](011_functools.py) | reduce(fn, items, initial) | есть в списке v0.1.0 |
| 012 | collections | [012_collections.py](012_collections.py) | Counter(iterable).most_common(n) | есть в списке v0.1.0 |
| 013 | enum | [013_enum.py](013_enum.py) | IntEnum: Class.MEMBER.name и Class.MEMBER.value | есть в списке v0.1.0 |
| 014 | dataclasses | [014_dataclasses.py](014_dataclasses.py) | @dataclass: обязательные поля int, позиционный конструктор и чтение | есть в списке v0.1.0 |
| 015 | typing | [015_typing.py](015_typing.py) | cast(type, value) | есть в списке v0.1.0 |
| 016 | types | [016_types.py](016_types.py) | SimpleNamespace() и явные именованные поля со значениями int | есть в списке v0.1.0 |
| 017 | numbers | [017_numbers.py](017_numbers.py) | isinstance(x, Integral) для int/bool/float/str | есть в списке v0.1.0 |
| 018 | copy | [018_copy.py](018_copy.py) | copy.copy(xs) для изменяемого списка целых i128 | есть в списке v0.1.0 |
| 019 | textwrap | [019_textwrap.py](019_textwrap.py) | dedent(text) для одной строки str | есть в списке v0.1.0 |
| 020 | unicodedata | [020_unicodedata.py](020_unicodedata.py) | normalize('NFC', s) для строки str | есть в списке v0.1.0 |
| 021 | difflib | [021_difflib.py](021_difflib.py) | SequenceMatcher(None, a, b, autojunk=False).ratio() для двух строк str | есть в списке v0.1.0 |
| 022 | pprint | [022_pprint.py](022_pprint.py) | pformat(плоский список целых i128, необязательный width=целое) | есть в списке v0.1.0 |
| 023 | stringprep | [023_stringprep.py](023_stringprep.py) | in_table_a1(s) для одного скалярного значения Unicode | есть в списке v0.1.0 |
| 024 | json | [024_json.py](024_json.py) | dumps(x) для None, bool, i128, строки Unicode или плоского списка i128 | есть в списке v0.1.0 |
| 025 | csv | [025_csv.py](025_csv.py) | for row in reader(литерал списка/кортежа строк): диалект excel по умолчанию | есть в списке v0.1.0 |
| 026 | base64 | [026_base64.py](026_base64.py) | b64encode(bytes) и b64decode(bytes, validate=True), стандартный алфавит | есть в списке v0.1.0 |
| 027 | binascii | [027_binascii.py](027_binascii.py) | hexlify(bytes) и unhexlify(bytes) | есть в списке v0.1.0 |
| 028 | struct | [028_struct.py](028_struct.py) | pack(формат, int) и unpack(формат, bytes) для <I, >I, <h | есть в списке v0.1.0 |
| 029 | array | [029_array.py](029_array.py) | array('B'), append(int), tobytes() | есть в списке v0.1.0 |
| 030 | codecs | [030_codecs.py](030_codecs.py) | decode(bytes, 'utf-8', 'strict') | есть в списке v0.1.0 |
| 031 | re | [031_re.py](031_re.py) | fullmatch(литеральный ASCII-шаблон, str), проверка совпадения | есть в списке v0.1.0 |
| 032 | fnmatch | [032_fnmatch.py](032_fnmatch.py) | fnmatchcase(str, буквальный шаблон) → bool | есть в списке v0.1.0 |
| 033 | shlex | [033_shlex.py](033_shlex.py) | split(str, comments=False, posix=True) | есть в списке v0.1.0 |
| 034 | configparser | [034_configparser.py](034_configparser.py) | ConfigParser(interpolation=None); read_string(literal), get(literal, literal) | есть в списке v0.1.0 |
| 035 | tomllib | [035_tomllib.py](035_tomllib.py) | loads(строковый литерал) → таблица; чтение буквальных ключей | есть в списке v0.1.0 |
| 036 | html | [036_html.py](036_html.py) | escape(positional str, optional literal bool quote default True) | есть в списке v0.1.0 |
| 037 | xml | [037_xml.py](037_xml.py) | ElementTree.fromstring(positional XML literal); Element.findtext(positional literal direct-child name, optional literal str/None default) | есть в списке v0.1.0 |
| 038 | email | [038_email.py](038_email.py) | email.utils.format_datetime(inline datetime with explicit UTC tzinfo, optional literal bool usegmt) | есть в списке v0.1.0 |
| 039 | urllib | [039_urllib.py](039_urllib.py) | urllib.parse.quote(str, literal str safe='/') | есть в списке v0.1.0 |
| 040 | http | [040_http.py](040_http.py) | HTTPStatus(one positional signed i128 integer literal).phrase | есть в списке v0.1.0 |
| 041 | datetime | [041_datetime.py](041_datetime.py) | date.fromisoformat(one positional literal ASCII YYYY-MM-DD).isoformat() | есть в списке v0.1.0 |
| 042 | calendar | [042_calendar.py](042_calendar.py) | isleap(positional int), monthrange(two positional int values) | есть в списке v0.1.0 |
| 043 | time | [043_time.py](043_time.py) | gmtime(one positional signed integer literal) | есть в списке v0.1.0 |
| 044 | zoneinfo | [044_zoneinfo.py](044_zoneinfo.py) | ZoneInfo('UTC').utcoffset(one positional None or inline literal datetime) | есть в списке v0.1.0 |
| 045 | uuid | [045_uuid.py](045_uuid.py) | UUID(one ASCII string literal <=65536 bytes, positional or hex=).hex | есть в списке v0.1.0 |
| 046 | ipaddress | [046_ipaddress.py](046_ipaddress.py) | IPv4Address(one ASCII string literal <=65536 bytes, positional or address=).compressed | есть в списке v0.1.0 |
| 047 | pathlib | [047_pathlib.py](047_pathlib.py) | PurePosixPath(0..8 Unicode string literals, total <=65536 UTF-8 bytes).name/suffix/parts | есть в списке v0.1.0 |
| 048 | posixpath | [048_posixpath.py](048_posixpath.py) | join(1..8 str expressions or sole a=), basename(one str expression or p=) | есть в списке v0.1.0 |
| 049 | ntpath | [049_ntpath.py](049_ntpath.py) | splitdrive(one str expression or p=), basename(one str expression or p=) | есть в списке v0.1.0 |
| 050 | graphlib | [050_graphlib.py](050_graphlib.py) | tuple(TopologicalSorter(literal str graph).static_order()) | есть в списке v0.1.0 |
| 051 | colorsys | [051_colorsys.py](051_colorsys.py) | rgb_to_hsv(3 positional finite float expressions in [0,1]) | есть в списке v0.1.0 |
| 052 | io | [052_io.py](052_io.py) | BytesIO([bytes]).read([int or None]), seek(int[, int]), tell() | есть в списке v0.1.0 |
| 053 | os | [053_os.py](053_os.py) | getcwd(), getenv(positional str[, str or literal None]) | есть в списке v0.1.0 |
| 054 | sys | [054_sys.py](054_sys.py) | argv (read-only list[str], explicit original script argv[0]) | есть в списке v0.1.0 |
| 055 | glob | [055_glob.py](055_glob.py) | iglob(one positional literal '*') in direct simple for loop | есть в списке v0.1.0 |
| 056 | tempfile | [056_tempfile.py](056_tempfile.py) | TemporaryDirectory() in direct single with/as simple name | есть в списке v0.1.0 |
| 057 | shutil | [057_shutil.py](057_shutil.py) | copyfile(two positional str expressions) | есть в списке v0.1.0 |
| 058 | gzip | [058_gzip.py](058_gzip.py) | decompress(one positional bytes expression) | есть в списке v0.1.0 |
| 059 | zlib | [059_zlib.py](059_zlib.py) | compress/decompress(one positional bytes expression) | есть в списке v0.1.0 |
| 060 | bz2 | [060_bz2.py](060_bz2.py) | decompress(one positional bytes expression) | есть в списке v0.1.0 |
| 061 | lzma | [061_lzma.py](061_lzma.py) | decompress(one positional bytes expression) | есть в списке v0.1.0 |
| 062 | zipfile | [062_zipfile.py](062_zipfile.py) | ZipFile(inline BytesIO(bytes)).namelist()/read(str) | есть в списке v0.1.0 |
| 063 | tarfile | [063_tarfile.py](063_tarfile.py) | open(fileobj=inline BytesIO(bytes), mode='r:').getnames() | есть в списке v0.1.0 |
| 064 | sqlite3 | [064_sqlite3.py](064_sqlite3.py) | connect(':memory:').execute('SELECT ?, ...', inline int/bool list/tuple).fetchone() | есть в списке v0.1.0 |
| 065 | argparse | [065_argparse.py](065_argparse.py) | ArgumentParser([prog=literal]); add_argument(literal_name); parse_args().name | есть в списке v0.1.0 |
| 066 | logging | [066_logging.py](066_logging.py) | getLogger(literal_name); StreamHandler(); addHandler(handler); warning(str) | есть в списке v0.1.0 |
| 067 | contextlib | [067_contextlib.py](067_contextlib.py) | with nullcontext([value]) [as name] | есть в списке v0.1.0 |
| 068 | inspect | [068_inspect.py](068_inspect.py) | str(signature(f)) | есть в списке v0.1.0 |
| 069 | ast | [069_ast.py](069_ast.py) | parse(literal, mode='eval'); dump(node[, include_attributes=bool]); for node in walk(tree) | есть в списке v0.1.0 |
| 070 | tokenize | [070_tokenize.py](070_tokenize.py) | generate_tokens(io.StringIO(literal).readline) в непосредственном for | есть в списке v0.1.0 |
| 071 | keyword | [071_keyword.py](071_keyword.py) | iskeyword(str), issoftkeyword(str) | есть в списке v0.1.0 |
| 072 | dis | [072_dis.py](072_dis.py) | opname[int] | есть в списке v0.1.0 |
| 073 | traceback | [073_traceback.py](073_traceback.py) | format_exception_only(ValueError([str])) | есть в списке v0.1.0 |
| 074 | warnings | [074_warnings.py](074_warnings.py) | simplefilter(default/ignore/always), warn(str[, UserWarning]) | есть в списке v0.1.0 |
| 075 | unittest | [075_unittest.py](075_unittest.py) | TestCase().assertEqual(a, b): int/str/list[int] | есть в списке v0.1.0 |
| 076 | doctest | [076_doctest.py](076_doctest.py) | DocTestParser().get_examples(ASCII-литерал) в direct for | есть в списке v0.1.0 |
| 077 | weakref | [077_weakref.py](077_weakref.py) | ref(array('B')); dereference, identity, truth, alias/del | есть в списке v0.1.0 |
| 078 | queue | [078_queue.py](078_queue.py) | SimpleQueue(); put(int), get_nowait(), empty() | есть в списке v0.1.0 |
| 079 | threading | [079_threading.py](079_threading.py) | Event(); set(), clear(), is_set() | есть в списке v0.1.0 |
| 080 | asyncio | [080_asyncio.py](080_asyncio.py) | run(coro(args)); await sleep(0) | есть в списке v0.1.0 |
| 081 | concurrent | [081_concurrent.py](081_concurrent.py) | concurrent.futures.Future(); set_result(int), result() | есть в списке v0.1.0 |
| 082 | socket | [082_socket.py](082_socket.py) | inet_aton(str), inet_ntoa(bytes) | есть в списке v0.1.0 |
| 083 | platform | [083_platform.py](083_platform.py) | system() -> str | есть в списке v0.1.0 |
| 084 | gettext | [084_gettext.py](084_gettext.py) | NullTranslations().gettext(str), .ngettext(str, str, int) | есть в списке v0.1.0 |
| 085 | locale | [085_locale.py](085_locale.py) | localeconv()[литеральный ключ] (18 полей C-локали) | есть в списке v0.1.0 |
| 086 | random | [086_random.py](086_random.py) | Random(seed_int).random() | есть в списке v0.1.0 |
| 087 | telebot | [087_telebot.py](087_telebot.py) | TeleBot.message_handler(commands=[...]), reply_to, send_message, infinity_polling | отдельный конвертер |
| 088 | matplotlib | [088_matplotlib.py](088_matplotlib.py) | pyplot.plot(xs, ys), savefig('out.svg') | есть в списке v0.1.0 |
| 089 | attrs | [089_attrs.py](089_attrs.py) | define/define(), field() для обязательных int полей | есть в списке v0.1.0 |
| 090 | cattrs | [090_cattrs.py](090_cattrs.py) | unstructure одной поддержанной attrs.define записи | есть в списке v0.1.0 |
| 091 | pydantic | [091_pydantic.py](091_pydantic.py) | BaseModel.model_dump() для int и str | есть в списке v0.1.0 |
| 092 | annotated_types | [092_annotated_types.py](092_annotated_types.py) | Gt(gt), MinLen(min_length) и чтение полей | есть в списке v0.1.0 |
| 093 | typing_extensions | [093_typing_extensions.py](093_typing_extensions.py) | get_origin/get_args для литерального list[int] | есть в списке v0.1.0 |
| 094 | packaging | [094_packaging.py](094_packaging.py) | version.Version (ASCII PEP 440) | есть в списке v0.1.0 |
| 095 | platformdirs | [095_platformdirs.py](095_platformdirs.py) | user_cache_dir(appname) для Linux/XDG | есть в списке v0.1.0 |
| 096 | dateutil | [096_dateutil.py](096_dateutil.py) | (date.fromisoformat(literal) + relativedelta(months=1)).isoformat() | есть в списке v0.1.0 |
| 097 | more_itertools | [097_more_itertools.py](097_more_itertools.py) | for group in chunked(inline list/tuple, n) | есть в списке v0.1.0 |
| 098 | toolz | [098_toolz.py](098_toolz.py) | for group in partition_all(n, inline list/tuple) | есть в списке v0.1.0 |
| 099 | cachetools | [099_cachetools.py](099_cachetools.py) | LRUCache(maxsize) для str → int | есть в списке v0.1.0 |
| 100 | sortedcontainers | [100_sortedcontainers.py](100_sortedcontainers.py) | SortedList.add и bisect_left для int | есть в списке v0.1.0 |
| 101 | bidict | [101_bidict.py](101_bidict.py) | bidict(mapping).inverse для уникальных str | есть в списке v0.1.0 |
| 102 | immutables | [102_immutables.py](102_immutables.py) | Map(mapping).set для str → int | есть в списке v0.1.0 |
| 103 | frozendict | [103_frozendict.py](103_frozendict.py) | frozendict(mapping).get для строковых ключей с обязательным int default | есть в списке v0.1.0 |
| 104 | multidict | [104_multidict.py](104_multidict.py) | MultiDict(...).getall(key) для строковых ключей | есть в списке v0.1.0 |
| 105 | yarl | [105_yarl.py](105_yarl.py) | URL(str).path и .query для ограниченного ASCII HTTP(S) URL | есть в списке v0.1.0 |
| 106 | idna | [106_idna.py](106_idna.py) | encode/decode ограниченных IDNA2008 имён при uts46=False | есть в списке v0.1.0 |
| 107 | charset_normalizer | [107_charset_normalizer.py](107_charset_normalizer.py) | Немедленное from_bytes(bytes).best().encoding для ограниченного ASCII/UTF-8 | есть в списке v0.1.0 |
| 108 | chardet | [108_chardet.py](108_chardet.py) | Немедленное detect(bytes)[encoding/confidence/mime_type] для ограниченного ASCII | есть в списке v0.1.0 |
| 109 | emoji | [109_emoji.py](109_emoji.py) | demojize(str, language="en") для 86 явно перечисленных последовательностей | есть в списке v0.1.0 |
| 110 | wcwidth | [110_wcwidth.py](110_wcwidth.py) | wcwidth(str), wcswidth(str) для фиксированной Unicode 18.0.0 | есть в списке v0.1.0 |
| 111 | unidecode | [111_unidecode.py](111_unidecode.py) | unidecode(str) для ASCII и 54 выбранных кириллических букв | есть в списке v0.1.0 |
| 112 | text_unidecode | [112_text_unidecode.py](112_text_unidecode.py) | text_unidecode.unidecode(str) для ASCII и 54 выбранных кириллических букв | есть в списке v0.1.0 |
| 113 | slugify | [113_slugify.py](113_slugify.py) | slugify(str) для ограниченных ASCII-имён, стандартный разделитель - | есть в списке v0.1.0 |
| 114 | inflect | [114_inflect.py](114_inflect.py) | engine().plural(one positional str) | есть в списке v0.1.0 |
| 115 | inflection | [115_inflection.py](115_inflection.py) | underscore(one positional str); camelize(one positional str) | требует текущего исходника |
| 116 | humanize | [116_humanize.py](116_humanize.py) | intcomma(one positional int expression) | требует текущего исходника |
| 117 | tabulate | [117_tabulate.py](117_tabulate.py) | tabulate(literal table, tablefmt='plain') | требует текущего исходника |
| 118 | colorama | [118_colorama.py](118_colorama.py) | Fore/Back/Style.NAME (38 explicit SGR constants) | требует текущего исходника |
| 119 | termcolor | [119_termcolor.py](119_termcolor.py) | colored(str, literal 'red' positional or color=, force_color=True) | требует текущего исходника |
| 120 | rich | [120_rich.py](120_rich.py) | immediate rich.text.Text(one positional str).plain | требует текущего исходника |
| 121 | click | [121_click.py](121_click.py) | standalone echo(one positional str, file=explicit empty-constructed StringIO buffer, nl=True) | требует текущего исходника |
| 122 | typer | [122_typer.py](122_typer.py) | static Typer() or Typer(add_completion=False); @app.command() on one def(name: str); final app() | требует текущего исходника |
| 123 | colorlog | [123_colorlog.py](123_colorlog.py) | immediate ColoredFormatter(fixed fmt[, force_color=bool]).format(INFO LogRecord) | требует текущего исходника |
| 124 | loguru | [124_loguru.py](124_loguru.py) | standalone logger.remove(), add(explicit StringIO, fixed format), info(str or one literal {} interpolation) | требует текущего исходника |
| 125 | structlog | [125_structlog.py](125_structlog.py) | immediate ReturnLogger().info(one positional str) | требует текущего исходника |
| 126 | tqdm | [126_tqdm.py](126_tqdm.py) | immediate for over tqdm(inline int list/tuple or builtin range, disable=True literal) | требует текущего исходника |
| 127 | boltons | [127_boltons.py](127_boltons.py) | iterutils.chunked(inline int list/tuple or named list[int], int size) in direct for | требует текущего исходника |
| 128 | wrapt | [128_wrapt.py](128_wrapt.py) | immediate ObjectProxy(int, bool, str, or list[int] one positional expression).__wrapped__ | требует текущего исходника |
| 129 | decorator | [129_decorator.py](129_decorator.py) | one static @decorator(caller) on ordinary int-returning function | требует текущего исходника |
| 130 | six | [130_six.py](130_six.py) | iteritems(inline str->int dict) in direct two-name for; isinstance(value, string_types) | требует текущего исходника |
| 131 | pyrsistent | [131_pyrsistent.py](131_pyrsistent.py) | pvector([1,2]).append(3), persistent int vector | требует текущего исходника |
| 132 | frozenlist | [132_frozenlist.py](132_frozenlist.py) | FrozenList(items).freeze(); append(int), frozen/len/truth/index/display | требует текущего исходника |
| 133 | addict | [133_addict.py](133_addict.py) | Dict(inline literal public ASCII str->int dict).existing_field | требует текущего исходника |
| 134 | munch | [134_munch.py](134_munch.py) | Munch(inline literal public ASCII str->int dict).field | требует текущего исходника |
| 135 | babel | [135_babel.py](135_babel.py) | numbers.format_decimal(int, locale='en_US') | требует текущего исходника |
| 136 | arrow | [136_arrow.py](136_arrow.py) | get(str).isoformat() immediate explicit ISO UTC | требует текущего исходника |
| 137 | pendulum | [137_pendulum.py](137_pendulum.py) | date(year,month,day).add(days=n).isoformat() immediate | требует текущего исходника |
| 138 | isodate | [138_isodate.py](138_isodate.py) | parse_date(str).isoformat() immediate complete date | требует текущего исходника |
| 139 | iso8601 | [139_iso8601.py](139_iso8601.py) | parse_date(str).isoformat() immediate explicit ISO UTC | требует текущего исходника |
| 140 | pytz | [140_pytz.py](140_pytz.py) | timezone('UTC').localize(inline datetime(...)).isoformat() | требует текущего исходника |
| 141 | pytz_deprecation_shim | [141_pytz_deprecation_shim.py](141_pytz_deprecation_shim.py) | timezone('UTC').utcoffset(None or inline datetime) | требует текущего исходника |
| 142 | tzdata | [142_tzdata.py](142_tzdata.py) | importlib.resources.files(imported tzdata module).joinpath('zoneinfo/UTC').read_bytes() | требует текущего исходника |
| 143 | holidays | [143_holidays.py](143_holidays.py) | literal 2024-MM-DD in/not in country_holidays('US', years=[2024]); len() | требует текущего исходника |
| 144 | dateparser | [144_dateparser.py](144_dateparser.py) | parse(str, languages=['en']).isoformat() immediate valid Gregorian date | требует текущего исходника |
| 145 | parsedatetime | [145_parsedatetime.py](145_parsedatetime.py) | Calendar().parse(str, sourceTime=inline datetime(...))[1] or [0][literal 0..8] | требует текущего исходника |
| 146 | yaml | [146_yaml.py](146_yaml.py) | safe_load(literal ASCII int or YAML 1.1 bool); safe_dump(int or bool expression) | требует текущего исходника |
| 147 | ruamel.yaml | [147_ruamel_yaml.py](147_ruamel_yaml.py) | YAML(typ='safe').load(one positional literal ASCII scalar) | требует текущего исходника |
| 148 | toml | [148_toml.py](148_toml.py) | loads(one literal ASCII TOML); known key/table projections, len/truth | требует текущего исходника |
| 149 | tomli | [149_tomli.py](149_tomli.py) | loads(one literal ASCII TOML); known key/table projections, len/truth | требует текущего исходника |
| 150 | tomli_w | [150_tomli_w.py](150_tomli_w.py) | dumps(one inline dict with literal str keys and str/int/bool expressions) | требует текущего исходника |
| 151 | tomlkit | [151_tomlkit.py](151_tomlkit.py) | immediate dumps(parse(one literal ASCII TOML)); unchanged text | требует текущего исходника |
| 152 | simplejson | [152_simplejson.py](152_simplejson.py) | dumps(None/bool/i128/str/list[int], optional literal ensure_ascii); loads(one valid literal JSON) | требует текущего исходника |
| 153 | orjson | [153_orjson.py](153_orjson.py) | dumps(typed scalar or inline flat str-key scalar dict) -> bytes; loads(valid literal JSON scalar) | требует текущего исходника |
| 154 | ujson | [154_ujson.py](154_ujson.py) | dumps(inline literal scalar dict); loads(literal flat object)[known key] / immediate len/bool | требует текущего исходника |
| 155 | msgpack | [155_msgpack.py](155_msgpack.py) | packb(str/bytes/int, literal use_bin_type); unpackb(one literal bytes, literal raw) | требует текущего исходника |
| 156 | msgspec | [156_msgspec.py](156_msgspec.py) | json.encode(typed scalar or flat list[int]) -> bytes; json.decode(valid literal JSON scalar/flat int-list, optional exact type=) | требует текущего исходника |
| 157 | cbor2 | [157_cbor2.py](157_cbor2.py) | dumps(str/bytes/int/bool/None[, canonical=literal bool]); loads(one literal shortest primitive bytes) | требует текущего исходника |
| 158 | json5 | [158_json5.py](158_json5.py) | loads(one literal flat JSON5 object)[known key] / immediate len/bool | требует текущего исходника |
| 159 | jsonpickle | [159_jsonpickle.py](159_jsonpickle.py) | encode(one positional flat list[int], unpicklable=False literal) | требует текущего исходника |
| 160 | jsonschema | [160_jsonschema.py](160_jsonschema.py) | immediate Draft202012Validator(literal schema).is_valid(literal instance) | требует текущего исходника |
| 161 | fastjsonschema | [161_fastjsonschema.py](161_fastjsonschema.py) | immediate compile(literal schema)(literal scalar/flat list/flat object); type/required validation | требует текущего исходника |
| 162 | referencing | [162_referencing.py](162_referencing.py) | immediate Registry().with_resource(literal urn, Resource.from_contents/opaque(flat literal dict)).contents(literal urn)[known key] / len / bool | требует текущего исходника |
| 163 | rpds | [163_rpds.py](163_rpds.py) | HashTrieMap() or inline str/int dict; immutable insert(str,int); str index,len,truth | требует текущего исходника |
| 164 | jsonpointer | [164_jsonpointer.py](164_jsonpointer.py) | resolve_pointer(inline literal JSON tree, literal path); direct scalar or immediate container known key/index/len/bool | требует текущего исходника |
| 165 | jsonpatch | [165_jsonpatch.py](165_jsonpatch.py) | apply_patch(list[int] or inline flat object, literal add/remove/replace patch, optional in_place literal bool) | требует текущего исходника |
| 166 | jmespath | [166_jmespath.py](166_jmespath.py) | search(literal ASCII bare field/index path, literal JSON-like tree) -> scalar or null | требует текущего исходника |
| 167 | xmltodict | [167_xmltodict.py](167_xmltodict.py) | parse(literal single-element XML)[known root][known @attribute or #text]; direct root scalar str/None | требует текущего исходника |
| 168 | defusedxml | [168_defusedxml.py](168_defusedxml.py) | immediate ElementTree.fromstring(valid literal XML[, forbid_dtd=True]).tag/.text/get(literal simple name) | требует текущего исходника |
| 169 | lxml | [169_lxml.py](169_lxml.py) | immediate etree.fromstring(literal XML str or strict UTF-8 bytes).tag/.text | требует текущего исходника |
| 170 | bs4 | [170_bs4.py](170_bs4.py) | BeautifulSoup(literal bounded HTML,'html.parser').find('title').get_text() | требует текущего исходника |
| 171 | soupsieve | [171_soupsieve.py](171_soupsieve.py) | immediate len(select(literal tag.class, inline BeautifulSoup(literal HTML,'html.parser'))) or [known literal index].get_text() | требует текущего исходника |
| 172 | html5lib | [172_html5lib.py](172_html5lib.py) | immediate parseFragment(literal HTML str, optional namespaceHTMLElements=literal bool)[literal index].tag/.text or len | требует текущего исходника |
| 173 | webencodings | [173_webencodings.py](173_webencodings.py) | lookup(one positional typed str).name | требует текущего исходника |
| 174 | cssselect | [174_cssselect.py](174_cssselect.py) | immediate GenericTranslator().css_to_xpath(typed str) | требует текущего исходника |
| 175 | cssselect2 | [175_cssselect2.py](175_cssselect2.py) | immediate compile_selector_list(literal ASCII selector list)[literal index].specificity or len | требует текущего исходника |
| 176 | tinycss2 | [176_tinycss2.py](176_tinycss2.py) | parse_declaration_list(literal ASCII CSS, skip_whitespace=True, skip_comments=True) immediate len/bool or indexed metadata | требует текущего исходника |
| 177 | markdown | [177_markdown.py](177_markdown.py) | markdown(one positional literal bounded plain text/ATX headings) | требует текущего исходника |
| 178 | markdown_it | [178_markdown_it.py](178_markdown_it.py) | immediate MarkdownIt('commonmark').render(one literal str) | требует текущего исходника |
| 179 | mistune | [179_mistune.py](179_mistune.py) | create_markdown()(literal ordinary paragraph text) | требует текущего исходника |
| 180 | markupsafe | [180_markupsafe.py](180_markupsafe.py) | escape(one positional typed ordinary str or Markup) | требует текущего исходника |
| 181 | jinja2 | [181_jinja2.py](181_jinja2.py) | immediate Environment(autoescape=True).from_string(literal str).render(name=ordinary str) | требует текущего исходника |
| 182 | mako | [182_mako.py](182_mako.py) | Template(literal plain text and exact ${name}).render(name=typed ordinary str) | требует текущего исходника |
| 183 | pygments | [183_pygments.py](183_pygments.py) | lex(literal, PythonLexer()) immediate len(list(...)) or known indexed token type/text | требует текущего исходника |
| 184 | docutils | [184_docutils.py](184_docutils.py) | immediate core.publish_parts(literal str source, writer_name='html5', exact six safe settings)[literal title/html_title] | требует текущего исходника |
| 185 | PIL | [185_PIL.py](185_PIL.py) | Image.new('RGB', literal size, literal color).getpixel(literal coords) | требует текущего исходника |
| 186 | imageio | [186_imageio.py](186_imageio.py) | v3.imread(literal PNG bytes, extension='.png', plugin='pillow') immediate shape/dtype/int(pixel) projections | требует текущего исходника |
| 187 | png | [187_png.py](187_png.py) | immediate Reader(bytes=literal PNG).read() dimensions/known metadata and list(list(rows)[literal row index]) | требует текущего исходника |
| 188 | tifffile | [188_tifffile.py](188_tifffile.py) | imread(inline io.BytesIO(literal canonical TIFF bytes)) immediate shape/dtype/int(pixel) | требует текущего исходника |
| 189 | imageio_ffmpeg | [189_imageio_ffmpeg.py](189_imageio_ffmpeg.py) | count_frames_and_secs(literal 'clip.avi')[0/-2 or 1/-1] | требует текущего исходника |
| 190 | fontTools | [190_fontTools.py](190_fontTools.py) | immediate TTFont(io.BytesIO(literal bytes),checkChecksums=2).getBestCmap()[literal scalar codepoint] or len | требует текущего исходника |
| 191 | cairosvg | [191_cairosvg.py](191_cairosvg.py) | print(base64.b64encode(svg2png(bytestring=canonical literal SVG)).decode('ascii')) | требует текущего исходника |
| 192 | svgwrite | [192_svgwrite.py](192_svgwrite.py) | Drawing().rect(literal insert,size,fill).tostring() immediate rectangle fragment | требует текущего исходника |
| 193 | svgpathtools | [193_svgpathtools.py](193_svgpathtools.py) | immediate parse_path(literal ASCII 'M x y L x y').length() | требует текущего исходника |
| 194 | drawsvg | [194_drawsvg.py](194_drawsvg.py) | Drawing(literal width,height), append(inline literal Rectangle), as_svg() | требует текущего исходника |
| 195 | qrcode | [195_qrcode.py](195_qrcode.py) | QRCode fixed v1-L mask0; forced QRData literal ASCII bytes; make(fit=False); get_matrix() | требует текущего исходника |
| 196 | segno | [196_segno.py](196_segno.py) | immediate make_qr(literal ASCII str/bytes, explicit version1 L byte mask0 boost_error=False encoding iso-8859-1).matrix cell, row list or len | требует текущего исходника |
| 197 | barcode | [197_barcode.py](197_barcode.py) | get_barcode_class('ean13')(literal 12/13 ASCII digits).get_fullcode() | требует текущего исходника |
| 198 | pypdf | [198_pypdf.py](198_pypdf.py) | PdfReader(inline io.BytesIO(literal canonical PDF)).pages[0/-1].extract_text() or len(...pages) | требует текущего исходника |
| 199 | pdfminer | [199_pdfminer.py](199_pdfminer.py) | immediate pdfminer.high_level.extract_text(inline io.BytesIO(literal canonical PDF bytes)) | требует текущего исходника |
| 200 | pdfplumber | [200_pdfplumber.py](200_pdfplumber.py) | immediate pdfplumber.open(inline io.BytesIO(literal canonical PDF)).pages[0/-1].chars len or known glyph text/vertical fields | требует текущего исходника |
| 201 | reportlab | [201_reportlab.py](201_reportlab.py) | Strict top-level Canvas(BytesIO(), literal options).setFont/drawString/save + printed Base64 PDF | требует текущего исходника |
| 202 | fpdf | [202_fpdf.py](202_fpdf.py) | Strict top-level FPDF literal Letter/pt add_page/set_font/cell + printed Base64 PDF | требует текущего исходника |
| 203 | openpyxl | [203_openpyxl.py](203_openpyxl.py) | Strict top-level Workbook().active['A1']=literal str/int, save to empty BytesIO + printed Base64 XLSX | требует текущего исходника |
| 204 | xlsxwriter | [204_xlsxwriter.py](204_xlsxwriter.py) | Strict top-level Workbook(in_memory=True), add_worksheet(), write_string(0,0,literal), close(), printed Base64 XLSX | требует текущего исходника |
| 205 | xlrd | [205_xlrd.py](205_xlrd.py) | open_workbook(file_contents=literal raw BIFF2).sheet_by_index(0).cell_value(0,0) | требует текущего исходника |
| 206 | xlwt | [206_xlwt.py](206_xlwt.py) | Strict top-level Workbook().add_sheet('Sheet1').write(0,0,literal int), save empty BytesIO + printed Base64 XLS | требует текущего исходника |
| 207 | docx | [207_docx.py](207_docx.py) | Strict top-level Document().add_paragraph(literal str), print paragraph.text, save empty BytesIO + printed Base64 DOCX | требует текущего исходника |
| 208 | pptx | [208_pptx.py](208_pptx.py) | Strict top-level Presentation(), slides.add_slide(blank), add_textbox(valid EMU), text=literal, geometry/text projection + Base64 PPTX | требует текущего исходника |
| 209 | odf | [209_odf.py](209_odf.py) | Strict top-level OpenDocumentText(), addElement(P(text=literal str)), empty BytesIO save and Base64 ODT | требует текущего исходника |
| 210 | striprtf | [210_striprtf.py](210_striprtf.py) | rtf_to_text(one literal printable ASCII strict bounded RTF source) | требует текущего исходника |
| 211 | chess | [211_chess.py](211_chess.py) | Board() / Board.fen() / standalone one legal initial White push_uci(literal) | требует текущего исходника |
| 212 | frontmatter | [212_frontmatter.py](212_frontmatter.py) | Immediate loads(literal canonical front matter).content, len(metadata), literal known key projections | требует текущего исходника |
| 213 | icalendar | [213_icalendar.py](213_icalendar.py) | Strict native immediate Calendar.from_ical(literal).walk('VEVENT')[0]['SUMMARY'] via str | требует текущего исходника |
| 214 | vobject | [214_vobject.py](214_vobject.py) | readOne(one literal canonical synthetic vCard3.0).name/.fn.name/.fn.value | требует текущего исходника |
| 215 | markdownify | [215_markdownify.py](215_markdownify.py) | markdownify(one literal exact strong/b/em/i HTML tag with bounded text/entities) | требует текущего исходника |
| 216 | html2text | [216_html2text.py](216_html2text.py) | html2text(literal single <p>label</p> or exact local fragment anchor paragraph, optional bodywidth=0) | требует текущего исходника |
| 217 | feedparser | [217_feedparser.py](217_feedparser.py) | Strict native immediate parse(literal UTF8 RSS bytes).feed.title, len(.entries), .entries[0].title | требует текущего исходника |
| 218 | bsdiff4 | [218_bsdiff4.py](218_bsdiff4.py) | patch(old bytes literal, diff(same old bytes literal,new bytes literal)) | требует текущего исходника |
| 219 | lark | [219_lark.py](219_lark.py) | Lark(exact fixed arithmetic grammar literal,parser='lalr').parse(literal ASCII expr).pretty() | требует текущего исходника |
| 220 | pyparsing | [220_pyparsing.py](220_pyparsing.py) | Immediate Word(nums).parse_string(literal ASCII source[,parse_all=True/False])[0/-1] or len | требует текущего исходника |
| 221 | parsimonious | [221_parsimonious.py](221_parsimonious.py) | Strict native immediate Grammar(one literal ordered choice).parse(literal str).text/start/end | требует текущего исходника |
| 222 | parsy | [222_parsy.py](222_parsy.py) | Strict native immediate string(literal).parse(literal) | требует текущего исходника |
| 223 | pycparser | [223_pycparser.py](223_pycparser.py) | Strict native immediate CParser().parse(literal int declaration).ext[0].name | требует текущего исходника |
| 224 | sqlparse | [224_sqlparse.py](224_sqlparse.py) | Strict native sqlparse.split(literal bounded SELECT sequence) | требует текущего исходника |
| 225 | sqlglot | [225_sqlglot.py](225_sqlglot.py) | Strict native immediate sqlglot.parse_one(literal simple SELECT column FROM table).sql() | требует текущего исходника |
| 226 | dotenv | [226_dotenv.py](226_dotenv.py) | Strict native dotenv_values(stream=io.StringIO(literal assignments), interpolate=False) | требует текущего исходника |
| 227 | numpy | [227_numpy.py](227_numpy.py) | Strict native flat literal int64 array, shape and explicit int64 sum | требует текущего исходника |
| 228 | scipy | [228_scipy.py](228_scipy.py) | Strict native immediate scipy.special.expit(numpy.array(literal finite f64 list,dtype=numpy.float64)) projections | требует текущего исходника |
| 229 | pandas | [229_pandas.py](229_pandas.py) | Strict native literal nullable Int64 Series and sum(skipna=True) | требует текущего исходника |
| 230 | polars | [230_polars.py](230_polars.py) | Strict native literal nullable Int64 Series sum and read-only to_list | требует текущего исходника |
| 231 | pyarrow | [231_pyarrow.py](231_pyarrow.py) | Strict native literal nullable int64 array validity bitmap and read-only to_pylist | требует текущего исходника |
| 232 | duckdb | [232_duckdb.py](232_duckdb.py) | Strict native immediate duckdb.connect(':memory:').execute('SELECT ?', [literal signed64 int]).fetchall() | требует текущего исходника |
| 233 | numexpr | [233_numexpr.py](233_numexpr.py) | Strict native immediate evaluate('a + b', explicit literal finite f64 local_dict) projections | требует текущего исходника |
| 234 | bottleneck | [234_bottleneck.py](234_bottleneck.py) | Strict native immediate nanmean(numpy.array(literal finite f64/np.nan list,dtype=numpy.float64)) | требует текущего исходника |
| 235 | numba | [235_numba.py](235_numba.py) | Strict static imported bare @njit on typed two-f64 addition function | требует текущего исходника |
| 236 | llvmlite | [236_llvmlite.py](236_llvmlite.py) | Strict native literal llvmlite.ir.IntType(width1..1024), text and width | требует текущего исходника |
| 237 | sympy | [237_sympy.py](237_sympy.py) | Strict native single Symbol, literal nonnegative polynomial Add, diff | требует текущего исходника |
| 238 | mpmath | [238_mpmath.py](238_mpmath.py) | Strict native positive integer mpf and bounded precision sqrt | требует текущего исходника |
| 239 | sklearn | [239_sklearn.py](239_sklearn.py) | Strict native default StandardScaler fit/transform bounded matrices | требует текущего исходника |
| 240 | statsmodels | [240_statsmodels.py](240_statsmodels.py) | Strict native literal positive-weight float64 DescrStatsW.mean | требует текущего исходника |
| 241 | skimage | [241_skimage.py](241_skimage.py) | Strict native literal H×W×3 RGB float64 rgb2gray | требует текущего исходника |
| 242 | cv2 | [242_cv2.py](242_cv2.py) | Strict native literal H×W×3 uint8 cvtColor COLOR_BGR2RGB | требует текущего исходника |
| 243 | networkx | [243_networkx.py](243_networkx.py) | Strict native Graph/add_edge/list(neighbors) | требует текущего исходника |
| 244 | igraph | [244_igraph.py](244_igraph.py) | Strict native immediate Graph.Ring(literal n).degree() | требует текущего исходника |
| 245 | rustworkx | [245_rustworkx.py](245_rustworkx.py) | Strict native bounded PyGraph/add_node/add_edge/num_edges | требует текущего исходника |
| 246 | anytree | [246_anytree.py](246_anytree.py) | Strict native literal Node/name/path/identity | требует текущего исходника |
| 247 | treelib | [247_treelib.py](247_treelib.py) | Strict native literal Tree/create_node/children | требует текущего исходника |
| 248 | xarray | [248_xarray.py](248_xarray.py) | Strict native immediate DataArray(literal float64 list,dims=[literal]).mean(dim=same).item() | требует текущего исходника |
| 249 | einops | [249_einops.py](249_einops.py) | Strict native literal rectangular int64 rearrange 'h w -> w h' | требует текущего исходника |
| 250 | opt_einsum | [250_opt_einsum.py](250_opt_einsum.py) | Strict native immediate contract('i,i->',literal float64 arrays) scalar conversion | требует текущего исходника |
| 251 | sparse | [251_sparse.py](251_sparse.py) | Strict native literal rectangular int64 COO.from_numpy().todense() | требует текущего исходника |
| 252 | dask | [252_dask.py](252_dask.py) | Strict native delayed(plain typed integer add)(literal).compute(scheduler='synchronous') | требует текущего исходника |
| 253 | joblib | [253_joblib.py](253_joblib.py) | Strict native immediate Parallel(n_jobs=1)(delayed(typed integer add)(x) for x in literal list) | требует текущего исходника |
| 254 | seaborn | [254_seaborn.py](254_seaborn.py) | Strict native color_palette('deep', n_colors=3), readonly normalized RGB scalar projections | требует текущего исходника |
| 255 | plotly | [255_plotly.py](255_plotly.py) | Strict native Scatter(x=literal int list,y=literal int list).to_plotly_json()[x/y/type] | требует текущего исходника |
| 256 | bokeh | [256_bokeh.py](256_bokeh.py) | Strict native immediate ColumnDataSource(literal int columns).column_names/.data[literal key] | требует текущего исходника |
| 257 | altair | [257_altair.py](257_altair.py) | Strict native Chart(named inline x/y rows).mark_point().to_dict() scalar spec projections | требует текущего исходника |
| 258 | contourpy | [258_contourpy.py](258_contourpy.py) | Strict native contour_generator(z=literal midpoint 2x2 grid).lines(literal level), scalar projections | требует текущего исходника |
| 259 | cycler | [259_cycler.py](259_cycler.py) | Strict native single-key literal str cycler and readonly row iteration | требует текущего исходника |
| 260 | kiwisolver | [260_kiwisolver.py](260_kiwisolver.py) | Strict native Variable/Solver/addConstraint/updateVariables/value for a single required literal equality | требует текущего исходника |
| 261 | palettable | [261_palettable.py](261_palettable.py) | Read-only colorbrewer.qualitative.Set1_3.colors integer RGB rows | требует текущего исходника |
| 262 | mizani | [262_mizani.py](262_mizani.py) | Explicit bounded mizani.bounds.rescale to/_from, length and float index | требует текущего исходника |
| 263 | plotnine | [263_plotnine.py](263_plotnine.py) | Explicit bounded plotnine.aes(x=literal,y=literal) readonly mapping projections | требует текущего исходника |
| 264 | patsy | [264_patsy.py](264_patsy.py) | Explicit bounded patsy.dmatrix('1 + x', literal x column), len/shape/float scalar index | требует текущего исходника |
| 265 | h5py | [265_h5py.py](265_h5py.py) | Bounded canonical HDF5 v0 in-memory File.create_dataset and reopen int32 readback | требует текущего исходника |
| 266 | h5netcdf | [266_h5netcdf.py](266_h5netcdf.py) | Bounded canonical NetCDF4/HDF5 v0 in-memory File dimension and create_variable x int32 reopen | требует текущего исходника |
| 267 | netCDF4 | [267_netcdf4.py](267_netcdf4.py) | Bounded in-memory NETCDF4 Dataset/createDimension/createVariable int32 coordinate x, explicit no-mask roundtrip | требует текущего исходника |
| 268 | zarr | [268_zarr.py](268_zarr.py) | Bounded canonical Zarr v3 MemoryStore zeros/full-slice write/read/open_array | требует текущего исходника |
| 269 | numcodecs | [269_numcodecs.py](269_numcodecs.py) | Zlib(level=1).encode(bytes) и decode(bytes) | требует текущего исходника |
| 270 | fsspec | [270_fsspec.py](270_fsspec.py) | Bounded default memory filesystem root-file pipe overwrite and cat/len | требует текущего исходника |
| 271 | pyproj | [271_pyproj.py](271_pyproj.py) | Explicit fixed CRS Transformer.from_crs and scalar transform with immediate unpack | требует текущего исходника |
| 272 | shapely | [272_shapely.py](272_shapely.py) | Strict native planar Point(x,y).distance(other) | требует текущего исходника |
| 273 | affine | [273_affine.py](273_affine.py) | Explicit Affine.translation and bounded literal planar pair multiplication with immediate unpack | требует текущего исходника |
| 274 | geographiclib | [274_geographiclib.py](274_geographiclib.py) | Bounded Geodesic.WGS84.Inverse(...)[s12] for meridian/equator | требует текущего исходника |
| 275 | geopy | [275_geopy.py](275_geopy.py) | Bounded great_circle(two literal pairs).km/.meters | требует текущего исходника |
| 276 | geojson | [276_geojson.py](276_geojson.py) | Bounded Point Feature dumps/loads canonical scalar projection | требует текущего исходника |
| 277 | shapefile | [277_shapefile.py](277_shapefile.py) | Bounded canonical POINT Reader(...).shapes() | требует текущего исходника |
| 278 | rasterio | [278_rasterio.py](278_rasterio.py) | Explicit transform.from_origin with six coefficients and literal planar pair | требует текущего исходника |
| 279 | requests | [279_requests.py](279_requests.py) | Immediate pure Request GET literal URL params prepare().url | требует текущего исходника |
| 280 | urllib3 | [280_urllib3.py](280_urllib3.py) | Strict native immediate urllib3.util.parse_url(literal HTTPS URI).field/[literal index] | требует текущего исходника |
| 281 | httpx | [281_httpx.py](281_httpx.py) | Immediate native str(Request GET literal HTTPS URL params .url) | требует текущего исходника |
| 282 | httpcore | [282_httpcore.py](282_httpcore.py) | Strict native immediate URL and GET Request scalar projections | требует текущего исходника |
| 283 | h11 | [283_h11.py](283_h11.py) | Strict native fresh Connection(CLIENT).send(GET Request literal fields) | требует текущего исходника |
| 284 | aiohttp | [284_aiohttp.py](284_aiohttp.py) | Immediate native Response literal text with status/text projections | требует текущего исходника |
| 285 | aiosignal | [285_aiosignal.py](285_aiosignal.py) | Bounded native Signal with one frozen async integer receiver | требует текущего исходника |
| 286 | anyio | [286_anyio.py](286_anyio.py) | Bounded native anyio.run(function, immediate positional ints), await sleep(0) | требует текущего исходника |
| 287 | sniffio | [287_sniffio.py](287_sniffio.py) | Bounded native current_async_library in asyncio Future and outside guard | требует текущего исходника |
| 288 | trio | [288_trio.py](288_trio.py) | Bounded native trio.run(function, immediate positional ints), await sleep(0) | требует текущего исходника |
| 289 | outcome | [289_outcome.py](289_outcome.py) | Bounded native owned Value/Error, one-use unwrap and ValueError identity | требует текущего исходника |
| 290 | aiodns | [290_aiodns.py](290_aiodns.py) | Local fake DNSResolver.query A/IN; typed native ready result | требует текущего исходника |
| 291 | dns | [291_dns.py](291_dns.py) | Bounded native absolute DNS name from_text(...).to_text() | требует текущего исходника |
| 292 | starlette | [292_starlette.py](292_starlette.py) | Bounded native PlainTextResponse local HTTP ASGI send events | требует текущего исходника |
| 293 | fastapi | [293_fastapi.py](293_fastapi.py) | Bounded native local GET /hello literal dictionary and ASGI JSON events | требует текущего исходника |
| 294 | flask | [294_flask.py](294_flask.py) | Bounded native static Flask GET route and test_client response projections | требует текущего исходника |
| 295 | werkzeug | [295_werkzeug.py](295_werkzeug.py) | Bounded native immediate MultiDict(literal str/int pairs).getlist(literal str) | требует текущего исходника |
| 296 | django | [296_django.py](296_django.py) | Bounded native ASCII django.utils.text.slugify(literal str, allow_unicode=False) | требует текущего исходника |
| 297 | asgiref | [297_asgiref.py](297_asgiref.py) | Bounded native synchronous Local read/write and aliases | требует текущего исходника |

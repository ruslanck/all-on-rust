# Py2Rust

**Транспилятор Python → Rust.** Читает Python-файл, разбирает его с помощью стандартного модуля AST и генерирует настоящий исходник Rust. Его можно открыть, изменить и скомпилировать обычным rustc. В получившейся программе нет Python-интерпретатора, вызовов Python или сторонних библиотек Rust.

Это отдельный инструмент; интерпретатор RustPython из каталога [python](../) не используется. Версия 0.4 поддерживает описанное ниже подмножество Python, а не любой скрипт или библиотеку.

**Для Telegram-ботов:** отдельный [переводчик простых обработчиков telebot](TELEGRAM.md) создаёт настоящий Cargo-проект. В примере есть /start и /help, а проверку можно запустить без токена и сети.

Список из 362 целей и границы поддержки: [очередь библиотек](roadmap/). Список функций, констант, базовых классов и декораторов можно посмотреть через `--list-modules`.

## Запуск

Нужны **CPython 3.10+** (только для преобразования исходника) и **Rust** (для сборки). Устанавливать Python-пакеты не нужно. Запускай команды из каталога py2rust.

~~~bash
python3 py2rust.py examples/report.py -o report.rs
rustc --edition=2021 report.rs -o report
./report
~~~

В Windows PowerShell:

~~~powershell
py -3 py2rust.py examples/report.py -o report.rs
rustc --edition=2021 report.rs -o report.exe
.\report.exe
~~~

Ожидаемый результат:

~~~text
Сумма квадратов от 1 до 5: 55
Корень из 144: 12
-7 // 3 = -3 ; -7 % 3 = 2
~~~

Если не указывать -o, Rust-код выводится в stdout. Ключ --version показывает версию. Компилятор не запускает исходник и сам не запускает rustc.

## Что поддерживается

| Возможность | Поддержка |
| --- | --- |
| Типы | int → проверяемый i128, float → f64, complex → пара конечных f64, bool, Unicode-строки и неизменяемые байты (bytes). None как значение выражения и возвращаемый тип, не как тип переменной. |
| Переменные | Простые и цепочные присваивания, аннотации переменных, += и другие расширенные присваивания в пределах допустимых операций. Тип переменной не меняется. |
| Выражения | +, -, *, /, целочисленные //, %, ** с неотрицательной степенью; сравнения одинаковых типов, в том числе цепочки; not, and и or, условные выражения. and/or возвращают операнд, но все операнды должны быть одного типа. |
| Управление | if/elif/else, while, for x in range(...) с 1–3 целыми аргументами, for по ограниченным repeat/islice, записям CSV и их полям, break, continue, pass. Циклы с else не поддерживаются. |
| Строки и вывод | + для строк, len для длины в символах, простые f-строки без спецификаторов формата, print с позиционными аргументами и необязательными sep/end. |
| Функции | def верхнего уровня с аннотациями всех параметров и результата, позиционные аргументы и return. Для результата не None возврат нужен на каждом пути. Тело видит параметры, свои переменные, функции и разрешённые импорты, но не глобальные переменные скрипта. |
| Встроенные функции | abs, len, bool, str, преобразования int/float для чисел и bool (не для разбора строк), числовой конструктор complex и проверка isinstance(значение, numbers.Integral) (границы ниже). |
| Импорты | Частичные адаптеры math, cmath, operator, string, statistics, fractions, decimal, bisect, heapq, itertools, functools, collections, enum, dataclasses, typing, types, numbers, copy, textwrap, unicodedata, difflib, pprint, stringprep, json, csv, base64, binascii, struct, array, codecs, re, fnmatch, shlex, configparser, tomllib, html, xml, email, urllib и http. Полный список по именам приведён ниже. |

Ставь импорты и объявления функций, перечислений и классов данных перед исполняемыми строками. Аргументы и возвращаемые значения должны совпадать с аннотацией. Произвольные контейнеры и классы (кроме описанных ниже `IntEnum`, `@dataclass` и `@attrs.define`), обработка исключений, асинхронный код, динамические импорты, пользовательские модули и произвольные вызовы методов пока не поддерживаются. Для `statistics.median`, `bisect.bisect_left`, `bisect.bisect_right`, `functools.reduce` и `collections.Counter` можно записать список или кортеж прямо в вызове. У `decimal` можно сохранить результат `as_tuple()` и его кортеж цифр. Для `heapq` и `copy.copy` поддержаны изменяемые списки целых по правилам ниже.

### Адаптеры стандартной библиотеки

Адаптер переводит в Rust только перечисленные ниже операции или объявления. Он **не** импортирует и не выполняет настоящий модуль из входного файла. Поддерживаются `import operator as op`, `from string import digits as numbers` и такой же синтаксис для других адаптеров. Повтор того же импорта допустим, а переиспользование его имени для другой переменной или импорта отклоняется. Импорты должны идти перед исполняемыми строками; относительные и звёздочные импорты не поддерживаются.

| Модуль | Что переносится |
| --- | --- |
| [math](https://docs.python.org/3/library/math.html) | `sqrt`, `isqrt`, `floor`, `ceil`, `trunc`, `fabs`, `pi`, `e`, `tau`. |
| [cmath](https://docs.python.org/3.12/library/cmath.html#cmath.phase) | Только `phase(z)`: угол в радианах от −π до +π, для конечного действительного или комплексного значения. |
| [operator](https://docs.python.org/3/library/operator.html) | `add`, `sub`, `mul`, `truediv`, `floordiv`, `mod`, `pow`, `neg`, `pos`, `abs`; `eq`, `ne`, `lt`, `le`, `gt`, `ge`; `not_`, `truth`, `index`, `concat`, `contains`. |
| [string](https://docs.python.org/3/library/string.html) | Только 9 констант: `ascii_letters`, `ascii_lowercase`, `ascii_uppercase`, `digits`, `hexdigits`, `octdigits`, `punctuation`, `printable`, `whitespace`. |
| [statistics](https://docs.python.org/3.12/library/statistics.html#statistics.median) | Только `median([…])` и `median((…, …))` для непустых наборов `int` или конечных `float`. |
| [fractions](https://docs.python.org/3.12/library/fractions.html#fractions.Fraction) | Только `Fraction(n, d).numerator` и `Fraction(n, d).denominator` для двух позиционных `int`. Обе формы возвращают целое. |
| [decimal](https://docs.python.org/3.12/library/decimal.html#decimal.Decimal.as_tuple) | Только `Decimal(s).as_tuple()` для конечного десятичного числа в строке. Возвращает запись с полями `sign`, `digits`, `exponent`, а не строку или `float`. |
| [bisect](https://docs.python.org/3.12/library/bisect.html) | `bisect_left(a, x)` и `bisect_right(a, x)`: поиск по всему списку или кортежу `int`, записанному прямо в вызове. Результат — индекс типа `int`. |
| [heapq](https://docs.python.org/3.12/library/heapq.html) | `heappush(h, item)` и `heappop(h)` для именованного изменяемого списка целых. Пополнение и удаление меняют тот же объект. |
| [itertools](https://docs.python.org/3.12/library/itertools.html) | В заголовке `for`: конечный `repeat(value, n)` и `islice(source, stop)` для целых. Элементы выдаются по одному. |
| [functools](https://docs.python.org/3.12/library/functools.html#functools.reduce) | `reduce(fn, items, initial)`: свёртка списка или кортежа от первого элемента к последнему. Функция, элементы и начальное значение описаны ниже. |
| [collections](https://docs.python.org/3.12/library/collections.html#collections.Counter.most_common) | `Counter(items).most_common(n)`: список пар (значение, число повторений) для целых, с сохранением порядка первого появления при равенстве. |
| [enum](https://docs.python.org/3.12/library/enum.html#enum.IntEnum) | Только верхнеуровневый `IntEnum` с целыми литералами: `Status.PAID.name` и `Status.PAID.value`. |
| [dataclasses](https://docs.python.org/3.12/library/dataclasses.html#dataclasses.dataclass) | Только `@dataclass` с обязательными полями `int`: создание по позиционным аргументам, чтение полей, вывод и проверка равенства записей. |
| [types](https://docs.python.org/3.12/library/types.html#types.SimpleNamespace) | Только `SimpleNamespace()` и явные поля с целыми значениями: чтение, вывод, сравнение двух объектов по содержимому. |
| [numbers](https://docs.python.org/3.12/library/numbers.html#numbers.Integral) | Только встроенный `isinstance(x, Integral)`: для `int` и `bool` ответ `True`, для `float` и `str` ответ `False`. |
| [copy](https://docs.python.org/3.12/library/copy.html#copy.copy) | Только `copy.copy(xs)` для изменяемого списка целых `i128`. Получается отдельный список с теми же значениями в том же порядке. |
| [textwrap](https://docs.python.org/3.12/library/textwrap.html#textwrap.dedent) | Только `dedent(строка)`: убирает общий отступ у строк многострочного текста. Пробел и табуляция считаются разными символами. |
| [unicodedata](https://docs.python.org/3.12/library/unicodedata.html#unicodedata.normalize) | Только `normalize("NFC", строка)`: каноническая нормализация Unicode по базе 15.0.0. |
| [difflib](https://docs.python.org/3.12/library/difflib.html#difflib.SequenceMatcher.ratio) | Только `SequenceMatcher(None, a, b, autojunk=False).ratio()` для двух строк. Результат: `float` от 0 до 1. |
| [pprint](https://docs.python.org/3.12/library/pprint.html#pprint.pformat) | `pformat(список)` или `pformat(список, width=ширина)`: строка с плоским списком целых i128. |
| [stringprep](https://docs.python.org/3.12/library/stringprep.html#stringprep.in_table_a1) | `in_table_a1(символ)`: входит ли одна кодовая точка в таблицу A.1 версии Unicode 3.2.0. |
| [base64](https://docs.python.org/3.12/library/base64.html) | Стандартный алфавит: кодирование `b64encode(байты)` и строгое декодирование `b64decode(байты, validate=True)`. |
| [binascii](https://docs.python.org/3.12/library/binascii.html) | Только `hexlify(байты)` и `unhexlify(байты)`: шестнадцатеричные цифры без разделителей. |
| [struct](https://docs.python.org/3.12/library/struct.html) | Одно целое в форматах `<I`, `>I`, `<h`: упаковка в байты и распаковка в одноэлементный кортеж. |
| [array](https://docs.python.org/3.12/library/array.html) | Пустой `array('B')`, добавление байтов по одному и независимый снимок `bytes`. |
| [codecs](https://docs.python.org/3.12/library/codecs.html#codecs.decode) | Строгое декодирование байтов UTF-8 в строку с указанием позиции ошибки. |
| [re](https://docs.python.org/3.12/library/re.html#re.fullmatch) | Проверка, совпадает ли вся строка с ограниченным ASCII-шаблоном. |
| [fnmatch](https://docs.python.org/3.12/library/fnmatch.html#fnmatch.fnmatchcase) | Проверка строки по маске без учёта правил файловой системы; регистр букв важен. |
| [shlex](https://docs.python.org/3.12/library/shlex.html#shlex.split) | Разбиение текста на слова с учётом кавычек и экранирования, без выполнения команд. |
| [configparser](https://docs.python.org/3.12/library/configparser.html#configparser.ConfigParser) | Чтение простого INI из строкового литерала, секции с наследованием DEFAULT и поиск значений. |
| [tomllib](https://docs.python.org/3.12/library/tomllib.html#tomllib.loads) | Чтение ограниченного TOML из строкового литерала, доступ к скалярным полям и таблицам по известным ключам. |
| [html](https://docs.python.org/3.12/library/html.html#html.escape) | `escape(s, quote=True)` для строк; необязательный флаг как литерал `True` или `False`. |
| [xml](https://docs.python.org/3.12/library/xml.etree.elementtree.html) | `ElementTree.fromstring` для небольшого литерала XML и `.findtext` по имени непосредственного ребёнка. |
| [email](https://docs.python.org/3.12/library/email.utils.html#email.utils.format_datetime) | Только `email.utils.format_datetime` для прямо записанного конструктора из целочисленных литералов с явным UTC. |
| [urllib](https://docs.python.org/3.12/library/urllib.parse.html#urllib.parse.quote) | Только `urllib.parse.quote` для текста UTF-8 и необязательного литерала `safe`, без сетевого ввода/вывода. |
| [http](https://docs.python.org/3.12/library/http.html#http.HTTPStatus) | Только `HTTPStatus(целочисленный литерал).phrase`, 62 кода CPython 3.12.16; без HTTP-ввода/вывода. |
| [calendar](https://docs.python.org/3.12/library/calendar.html) | `isleap(year)` и `monthrange(year, month)` для позиционных `int`; понедельник — 0. |
| [time](https://docs.python.org/3.12/library/time.html#time.gmtime) | `gmtime(целочисленный литерал)` для UTC 0001–9999; фиксированное время, без системных часов. |
| [zoneinfo](https://docs.python.org/3.12/library/zoneinfo.html) | `ZoneInfo("UTC").utcoffset(None или литеральный datetime(...))`; нулевое смещение UTC. |
| [uuid](https://docs.python.org/3.12/library/uuid.html) | `UUID(ASCII-литерал).hex` с нормализацией в 32 строчных hex-цифры. |
| [ipaddress](https://docs.python.org/3.12/library/ipaddress.html) | `IPv4Address(ASCII-литерал).compressed`, строгая проверка четырёх десятичных октетов. |
| [pathlib](https://docs.python.org/3.12/library/pathlib.html) | `PurePosixPath(...).name`, `.suffix`, `.parts` для позиционных строковых литералов, без файлов. |
| [posixpath](https://docs.python.org/3.12/library/os.path.html) | `join` (1–8 строк), `basename` (одна строка); лексические POSIX-правила, без файлов. |
| [ntpath](https://docs.python.org/3.12/library/os.path.html) | `splitdrive` и `basename` одной строки; лексические Windows-правила, без файлов. |
| [graphlib](https://docs.python.org/3.12/library/graphlib.html) | `tuple(TopologicalSorter(литеральный граф).static_order())`, порядок и CycleError; только строковые вершины. |
| [colorsys](https://docs.python.org/3.12/library/colorsys.html) | `rgb_to_hsv` для трёх конечных float в [0,1]; неизменяемый кортеж из трёх float. |
| [io](https://docs.python.org/3.12/library/io.html#io.BytesIO) | `BytesIO` в памяти, чтение, переход и позиция; `StringIO` только для tokenize и ограниченного потока click.echo. |
| [os](https://docs.python.org/3.12/library/os.html) | Только `getcwd()` и `getenv(str[, str/None])`, чтение процесса. |
| [sys](https://docs.python.org/3.12/library/sys.html#sys.argv) | Только чтение `argv` с явным исходным именем скрипта. |
| [argparse](https://docs.python.org/3.12/library/argparse.html) | `ArgumentParser()`, один обязательный позиционный str, `parse_args()`, чтение поля. |
| [matplotlib](https://matplotlib.org/3.10.8/api/_as_gen/matplotlib.pyplot.plot.html) | Одна линия pyplot.plot(xs, ys) и savefig("out.svg") в новый SVG-файл; нативная геометрия, не полная Matplotlib. |
| [attrs](https://www.attrs.org/en/26.1.0/api.html) | `define` и `field()` в статической записи с обязательными полями `int`; нативное создание, чтение, вывод и равенство. |
| [cattrs](https://pypi.org/project/cattrs/26.2.1/) | `unstructure` поддержанной записи `attrs.define`: упорядоченная отображаемая форма обязательных `int` полей, только чтение. |
| [pydantic](https://pypi.org/project/pydantic/2.13.4/) | `BaseModel.model_dump()` для обязательных int/str полей, точные именованные аргументы и неизменяемое отображение |
| [annotated-types](https://pypi.org/project/annotated-types/0.8.0/) | `Gt(gt)`, `MinLen(min_length)` для int: неизменяемые метаданные, чтение поля, отображение, равенство; без проверки ограничений. |
| [typing-extensions](https://pypi.org/project/typing-extensions/4.16.0/) | `get_origin(list[int])`, `get_args(list[int])`: статические дескрипторы встроенных типов и одноэлементный tuple-поднабор. |
| [packaging](https://pypi.org/project/packaging/26.4/) | `version.Version(str)`: ограниченный нативный парсер и порядок PEP 440, нормализация и некоторые поля. |
| [platformdirs](https://pypi.org/project/platformdirs/4.16.0/) | `user_cache_dir(appname)`: ограниченная политика Linux/XDG, строка без создания каталога. |
| [python-dateutil](https://pypi.org/project/python-dateutil/4.0.0/) | `relativedelta(months=1)` в непосредственном прибавлении к литеральной ISO-дате и `.isoformat()`: календарный месяц с ограничением конечного дня. |
| [more-itertools](https://pypi.org/project/more-itertools/11.2.1/) | `chunked(items, n)` непосредственно в `for`: ограниченный ленивый итератор свежих списков `int`, последняя неполная группа. |
| [toolz](https://pypi.org/project/toolz/1.2.0/) | `partition_all(n, seq)` непосредственно в `for`: ограниченный ленивый итератор неизменяемых кортежей `int`, последняя неполная группа. |
| [cachetools](https://pypi.org/project/cachetools/8.0.5/) | `LRUCache(maxsize)` для str → int: чтение с обновлением LRU, membership без обновления, замена/вытеснение/удаление. |
| [frozenlist](https://pypi.org/project/frozenlist/1.8.0/) | `FrozenList`, `freeze()`, `append(int)`: общий флаг, ошибки записи после заморозки, ограниченные len/truth/index/display. |
| [sortedcontainers](https://pypi.org/project/sortedcontainers/2.4.0/) | `SortedList.add(int)`, `bisect_left(int)`: сортировка int, дубликаты, алиасы. |
| [bidict](https://pypi.org/project/bidict/0.24.1/) | `bidict({str: str}).inverse`: двустороннее чтение, уникальные значения. |
| [immutables](https://pypi.org/project/immutables/0.21/) | `Map({str: int}).set(str, int)`: неизменяемое отображение, сохраняет старые значения. |
| [frozendict](https://pypi.org/project/frozendict/2.5.1/) | `frozendict({str: int}).get(str, int)`: неизменяемый словарь, обязательное целое значение по умолчанию. |
| [multidict](https://pypi.org/project/multidict/7.3.0/) | `MultiDict([(str, int), ...]).getall(str)`: все значения в порядке вставки, новый список целых. |
| [yarl](https://pypi.org/project/yarl/1.25.1/) | `URL(str).path` и `.query`: ограниченный локальный разбор ASCII HTTP(S), упорядоченные повторные параметры. |
| [idna](https://pypi.org/project/idna/3.22/) | encode/decode ограниченных IDNA2008 имён, Punycode для Latin-1/Russian lowercase, без сети. |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | Немедленное from_bytes(bytes).best().encoding для строго ограниченного ASCII/UTF-8; не общий детектор. |
| [chardet](https://pypi.org/project/chardet/7.7.0/) | detect(bytes)["encoding" / "confidence" / "mime_type"] для ограниченного непустого ASCII. |
| [emoji](https://pypi.org/project/emoji/2.16.0/) | demojize(str, language="en") для 86 явно перечисленных последовательностей и ограниченного текста. |
| [wcwidth](https://pypi.org/project/wcwidth/0.9.6/) | wcwidth(str), wcswidth(str), Unicode 18.0.0, стандартная узкая ширина неоднозначных символов. |
| [Unidecode](https://pypi.org/project/Unidecode/1.4.0/) | unidecode(str) для ASCII и 54 явно выбранных кириллических букв. |
| [text-unidecode](https://pypi.org/project/text-unidecode/1.3/) | text_unidecode.unidecode(str) для ASCII и 54 явно выбранных кириллических букв. |
| [click](https://pypi.org/project/click/8.5.1/) | `echo(str, file=StringIO, nl=True)` в явный ограниченный поток в памяти; удаление CSI и LF. |
| [rich](https://pypi.org/project/rich/15.0.0/) | Непосредственное Text(str).plain: строка с удалением пяти управляющих символов. |
| [termcolor](https://pypi.org/project/termcolor/3.4.0/) | colored(str, 'red', force_color=True): точные ANSI SGR строки, только красный цвет. |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 38 явных строковых ANSI SGR-констант Fore/Back/Style; без настройки терминала. |
| [tabulate](https://pypi.org/project/tabulate/0.10.0/) | `tabulate(литеральная таблица, tablefmt='plain')` для ограниченных печатных ASCII-текстовых ячеек. |
| [humanize](https://pypi.org/project/humanize/4.17.0/) | `intcomma(int)` для неотрицательных i128, стандартные английские группы разрядов. |
| [inflection](https://pypi.org/project/inflection/0.6.1/) | `underscore(str)` и `camelize(str)` для ограниченных ASCII-идентификаторов, стандартные параметры. |
| [inflect](https://pypi.org/project/inflect/7.6.0/) | Только `engine().plural(str)` для списка из 139 английских существительных в нижнем регистре. |
| [python-slugify](https://pypi.org/project/python-slugify/9.2.1/) | slugify(str) для ограниченных ASCII-имён, стандартный разделитель `-`. |
| [random](https://docs.python.org/3.12/library/random.html) | Только непосредственный Random(неотрицательный int/i128).random() с первым результатом MT19937, без состояния генератора или иных API. |
| [locale](https://docs.python.org/3.12/library/locale.html) | Только непосредственный localeconv()[литеральный ключ] в фиксированной C-локали; 18 полей, без словаря и системной локали. |
| [gettext](https://docs.python.org/3.12/library/gettext.html) | Только непосредственный NullTranslations().gettext(str) и .ngettext(str, str, int), без каталогов, fallback и локали. |
| [platform](https://docs.python.org/3.12/library/platform.html) | Только system() без аргументов: имя целевой ОС Rust (Linux/Windows/Darwin); Linux проверен, остальные отображения не проверены на соответствующих ОС. |
| [socket](https://docs.python.org/3.12/library/socket.html) | Только inet_aton(str) и inet_ntoa(bytes): строгий IPv4 dotted-quad и 4 байта, без сети. |
| [concurrent.futures](https://docs.python.org/3.12/library/concurrent.futures.html) | Future() с однократным set_result(int/i128), result() после завершения, общая идентичность; без ожидания и executor. |
| [asyncio](https://docs.python.org/3.12/library/asyncio.html) | Типизированная одиночная корутина, asyncio.run и await sleep(0), Rust Future, без параллельных задач и таймеров. |
| [threading](https://docs.python.org/3.12/library/threading.html) | Event(), set/clear/is_set, общий флаг и сравнение идентичности; только один поток, без ожидания. |
| [queue](https://docs.python.org/3.12/library/queue.html) | SimpleQueue с FIFO до 4096 ожидающих int/i128; put/get_nowait/empty, общие алиасы, без блокировок и потоков. |
| [weakref](https://docs.python.org/3.12/library/weakref.html) | Слабые ссылки только на поддерживаемый array('B'); Rc/Weak, вызов ссылки, None/identity, булевы проверки и удаление переменных. |
| [doctest](https://docs.python.org/3.12/library/doctest.html) | Только непосредственный for по DocTestParser().get_examples(ASCII-литерал); поля source, want, lineno, indent, без выполнения. |
| [unittest](https://docs.python.org/3.12/library/unittest.html) | Только отдельный `TestCase().assertEqual(a, b)` для однотипных i128, str и list[int]; нативное сравнение, ограниченный AssertionError, без test runner. |
| [warnings](https://docs.python.org/3.12/library/warnings.html) | Отдельные вызовы `simplefilter('default'/'ignore'/'always')` и `warn(str[, UserWarning])`; ограниченная дедупликация по сообщению и строке, stderr без текста исходника. |
| [traceback](https://docs.python.org/3.12/library/traceback.html) | `format_exception_only` для встроенного ValueError; нативный неизменяемый одноэлементный список строк, без стека. |
| [dis](https://docs.python.org/3.12/library/dis.html) | Только `opname[int]`: неизменяемая таблица CPython 3.12.16, 267 названий, отрицательные индексы и ошибки границ; без дизассемблирования. |
| [keyword](https://docs.python.org/3.12/library/keyword.html) | `iskeyword(str)`, `issoftkeyword(str)`: точные таблицы CPython 3.12.16; регистр важен, без нормализации или иных API. |
| [tokenize](https://docs.python.org/3.12/library/tokenize.html) | `generate_tokens(io.StringIO(ASCII-литерал).readline)` в непосредственном for: NAME = целочисленный токен, TokenInfo, координаты, имена типов. |
| [ast](https://docs.python.org/3.12/library/ast.html) | `parse(ASCII-литерал, mode='eval')`, неизменяемые узлы выражения, `dump` с координатами, `walk` в for; без вычисления выражения. |
| [inspect](https://docs.python.org/3.12/library/inspect.html) | `str(inspect.signature(f))` для статически объявленной типизированной функции; строковое представление параметров, без динамической рефлексии. |
| [contextlib](https://docs.python.org/3.12/library/contextlib.html) | Одиночный `with nullcontext([value]) [as name]`, без `closing` и пользовательского контекстного протокола. |
| [logging](https://docs.python.org/3.12/library/logging.html) | `getLogger(name)`, `StreamHandler()`, отдельные `addHandler(handler)` и `warning(str)`; stderr. |
| [sqlite3](https://docs.python.org/3.12/library/sqlite3.html) | `connect(':memory:').execute('SELECT ?, ...', (int, ...)).fetchone()` для проекций INTEGER без таблиц. |
| [tarfile](https://docs.python.org/3.12/library/tarfile.html) | `open(fileobj=BytesIO(bytes), mode='r:').getnames()` для простого несжатого USTAR в памяти. |
| [zipfile](https://docs.python.org/3.12/library/zipfile.html) | `ZipFile(BytesIO(bytes)).namelist()/read(str)` для простого ZIP32 в памяти, stored/deflate. |
| [lzma](https://docs.python.org/3.12/library/lzma.html) | `decompress(bytes)` одного потока XZ с LZMA2, CRC32/CRC64; чистый Rust. |
| [bz2](https://docs.python.org/3.12/library/bz2.html) | `decompress(bytes)` одного потока BZh1–9, обычные блоки, CRC; чистый Rust. |
| [zlib](https://docs.python.org/3.12/library/zlib.html) | `compress(bytes)` и `decompress(bytes)`, RFC1950, один поток, Adler32; чистый Rust. Кодировщик хранит несжатые блоки. |
| [gzip](https://docs.python.org/3.12/library/gzip.html#gzip.decompress) | Только `decompress(bytes)`: один gzip-участок, чистый Rust, строгая проверка и ограниченный выход. |
| [shutil](https://docs.python.org/3.12/library/shutil.html#shutil.copyfile) | Только `copyfile(src, dst)`: простые имена, приватный cwd, новый файл до 16 МиБ, Linux x86_64. |
| [tempfile](https://docs.python.org/3.12/library/tempfile.html#tempfile.TemporaryDirectory) | Только `with TemporaryDirectory() as name` в явно заданном приватном TMPDIR Linux x86_64. |
| [glob](https://docs.python.org/3.12/library/glob.html#glob.iglob) | Только перебор видимых имён текущего каталога через `for name in iglob('*')`. |
| [datetime](https://docs.python.org/3.12/library/datetime.html#datetime.date.fromisoformat) | Только `date.fromisoformat(строковый литерал YYYY-MM-DD).isoformat()`, с проверкой григорианской даты. |
| [csv](https://docs.python.org/3.12/library/csv.html#csv.reader) | Цикл по `reader([...])` с диалектом `excel` по умолчанию; поля записи можно читать по индексу или в цикле. |
| [json](https://docs.python.org/3.12/library/json.html#json.dumps) | `dumps` для `None`, `bool`, целых i128, строк и плоских списков целых. Только запись в строку, без чтения. |
| [typing](https://docs.python.org/3.12/library/typing.html#typing.cast) | Только `cast(тип, значение)` с подсказкой `int`, `float`, `bool` или `str`. Возвращает само значение, **не преобразует его тип**. |

Пример: `from cmath import phase`, затем `angle = phase(3 + 4j)`. Готовая программа вычисляет угол через Rust `imag.atan2(real)`. Знак нулевой компоненты важен: `phase(complex(-1, 0.0))` даёт +π, а `phase(complex(-1, -0.0))` даёт −π. Если ненулевой угол настолько мал, что округляется до нуля, программа явно сообщает об ошибке диапазона (как CPython 3.12 на Linux/glibc); точный нулевой угол разрешён.

`complex()` принимает 0, 1 или 2 позиционных аргумента. Компоненты: `int` в диапазоне i128, `float` или `bool`; один готовый `complex` можно скопировать. Поддержаны литералы с `j`, переменные и функции с аннотацией `complex`, унарные и бинарные `+`/`-`, проверка истинности, форматирование и `==`/`!=` для двух комплексных значений. Другие операции (включая умножение, деление, `abs(z)`, `z.real`, сравнение по порядку, строковый конструктор и именованные аргументы) не переводятся. Компоненты NaN/∞ не поддерживаются; если они возникнут во время вычисления, программа выдаст диагностику вместо неверного угла.

Пример: `from statistics import median`, затем `mid = median([7, 1, 4])` даёт целое `4`, а `median((7, 4))` даёт `5.5` типа `float`. Элементы могут быть поддержанными выражениями и переменными одного типа. Сортировка не меняет порядок равных `-0.0` и `0.0`. Для чётного набора `int` два средних числа суммируются точно, даже если их сумма не помещается в i128; результат округляется один раз. Для `float` применяется формула CPython `(a + b) / 2`: сумма двух конечных значений может переполниться до бесконечности. Пустые и смешанные наборы, `bool`, другие типы, распаковка и передача произвольных коллекций отклоняются при переводе; NaN/∞ на входе не поддерживаются и диагностируются.

Например, после `from fractions import Fraction as F` выражение `F(16, -10).numerator` даёт `-8`, а `F(16, -10).denominator` даёт `5`. Аргументы вычисляются по одному разу слева направо. Дробь сокращается до взаимно простых чисел с положительным знаменателем; ноль сокращается до `0/1`.

Оба компонента **после сокращения** должны помещаться в знаковый i128, даже если читается лишь один. Нулевой знаменатель или выход за эти границы даёт ошибку при запуске. Сам объект дроби нельзя сохранить, вернуть или использовать в арифметике. Вызов с одним аргументом, типы `bool`, `str`, `float`, именованные аргументы и другие возможности модуля не поддерживаются.

Десятичное число разбирается по цифрам: знак нуля сохраняется, начальные нули коэффициента отбрасываются, а конечные остаются. Коэффициент не конвертируется ни в `float`, ни в `i128`. Например:

```python
from decimal import Decimal
t = Decimal("-001.2300").as_tuple()
print(t.sign, t.digits, t.exponent)  # 1 (1, 2, 3, 0, 0) -4
print(t.digits[-1])                   # 0
```

Для `s` нужен один позиционный аргумент типа `str` (включая переменную или выражение). Допускаются цифры ASCII, необязательный знак, десятичная точка и показатель с `e`/`E`. По правилам 64-битного CPython 3.12 сохранённый показатель должен быть не меньше −1 999 999 999 999 999 997, а показатель старшей цифры не больше 999 999 999 999 999 999. Пробелы, разделители `_`, цифры Unicode и специальные значения (`NaN`, `Infinity`) не входят в адаптер, хотя Python их допускает. Неверный синтаксис в строке и выход за диапазон обнаруживаются при запуске.

Запись и её кортеж цифр неизменяемы: их можно сохранить, напечатать, сравнить с другим значением такого же типа и передать в `len`, `str` или `bool`. Для записи поддержаны поля и индексы-литералы от −3 до 2; для цифр — целый индекс, в том числе вычисленный и отрицательный. Срезы, распаковка, сравнение с произвольным кортежем и аннотации этих двух типов не поддержаны. Объект `Decimal` вне непосредственного вызова `.as_tuple()`, арифметика, контексты и другие методы модуля не реализованы.

Пример: после `from bisect import bisect_left, bisect_right` для набора `[1, 3, 3, 5]` и числа `3` функция `bisect_left([1, 3, 3, 5], 3)` вернёт `1`, а `bisect_right([1, 3, 3, 5], 3)` вернёт `3`. Это позиции до и после всех равных элементов, а не флаги «найдено». На пустом наборе обе функции возвращают `0`.

Первый аргумент записывают как `[…]` или `(…, …)`; его элементы и искомое значение могут быть любыми поддерживаемыми выражениями типа `int` в диапазоне i128. Элементы вычисляются слева направо, затем вычисляется искомое значение. Порядок элементов не изменяется и не проверяется: позиция для вставки с сохранением сортировки имеет смысл, только если вход уже упорядочен. Ровно два позиционных аргумента. Списки в переменных, `bool`, `float`, параметры `lo`, `hi`, `key`, сокращённое имя `bisect.bisect` и все формы `insort` пока не поддерживаются.

Пример очереди с приоритетами:

~~~python
from heapq import heappush, heappop
h = []
same = h
heappush(h, 7)
heappush(same, 2)
print(h[0])       # 2: посмотреть минимум
print(heappop(h)) # 2: удалить минимум
print(same)       # [7]: изменение видно через оба имени
~~~

`heappush` возвращает `None`, `heappop` — удалённый `int`. При удалении из пустой кучи программа завершится с диагностикой `IndexError`. Кучу обычно начинают с `[]` и заполняют через `heappush`. Можно задать уже готовую кучу списком. Произвольный список **не** превращается в кучу автоматически: например, `h = [9, 1, 2]`, затем `heappop(h)` вернёт `9`, а не `1`. При корректной исходной куче обе операции занимают O(log n) без учёта периодического расширения буфера.

Первый аргумент обеих функций — имя переменной со списком. Элементы списка и добавляемое значение — только поддержанные выражения типа `int` в диапазоне i128: без преобразования `bool` или `float`. Присваивание списка другой переменной даёт второе имя того же объекта, не копию. Поддержаны создание через `[…]`, чтение по целому индексу (в том числе отрицательному), `len`, проверка истинности, вывод и сравнение двух таких списков по значениям. Не поддержаны срезы, запись по индексу, методы списка, аннотации параметров вида `list[int]`, `heapify`, `heapreplace`, `heappushpop` и другие функции модуля; именованные аргументы и распаковка не допускаются.

Пример: обработать только первые три повтора, не создавая миллиард копий в памяти.

~~~python
from itertools import repeat, islice
for x in islice(repeat(42, 1_000_000_000), 3):
    print(x)  # 42 три раза
~~~

`repeat(value, n)` принимает два целых. Значение вычисляется один раз; если `n <= 0` в допустимом диапазоне, цикл пуст. `islice(source, stop)` выдаёт не больше `stop` элементов и заканчивает раньше, если источник исчерпан. Источник можно записать списком или кортежем прямо в вызове, передать имя списка целых либо вложить поддержанный `repeat` или `islice`. Элементы записанного в коде списка или кортежа вычисляются до входа в цикл, даже при `stop=0`. У именованного списка изменения через другое имя видны на следующих шагах; присваивание переменной нового списка не подменяет исходный.

Значения элементов: точные `int` в диапазоне i128, без `bool`. Счётчик повторений должен помещаться в знаковое 64-битное целое (иначе `OverflowError`); граница `islice` от 0 до 2⁶³−1 включительно (иначе `ValueError`). Обе функции доступны только в заголовке `for`, с двумя позиционными аргументами. Хранение итераторов в переменных, `next`, бесконечный `repeat(value)`, `islice` со стартом, шагом или `None`, а также строки, `range` и генераторы как источник пока не поддерживаются.

Пример: собрать число из цифр с помощью `functools.reduce`.

~~~python
from functools import reduce

def digit(acc: int, n: int) -> int:
    return acc * 10 + n

print(reduce(digit, [3, 5], 2))  # 235: сначала digit(2, 3), потом digit(23, 5)
print(reduce(digit, (), 2))      # 2: функция не вызывается
~~~

Поддержаны ровно три позиционных аргумента: прямое имя объявленной в программе функции с двумя обязательными позиционными параметрами `int` и результатом `int`, список или кортеж прямо в вызове и начальное значение `int`. Элементы и начальное значение могут быть выражениями. Все элементы вычисляются слева направо один раз, затем вычисляется начальное значение, и лишь потом начинается свёртка. Целые ограничены диапазоном i128, в том числе промежуточные результаты. `bool`, именованные списки, генераторы, лямбды, встроенные функции, импортированные функции вместо `fn`, вызов без начального значения и именованные аргументы в это подмножество не входят. Псевдонимы самого `functools` и `reduce` при импорте работают.

Пример: найти два самых частых значения. При одинаковой частоте первым идёт то, которое первым встретилось во входных данных.

~~~python
from collections import Counter

hits = Counter([7, 3, 5, 3, 7]).most_common(2)
print(hits)           # [(7, 2), (3, 2)]
print(hits[-1][0])    # 3
~~~

Пока поддержана только эта цепочка: список или кортеж задаётся прямо в `Counter`, а в `most_common` передаётся ровно один позиционный аргумент `n`. И элементы, и `n` должны быть выражениями типа `int` в диапазоне i128, без `bool`. Входные элементы вычисляются слева направо один раз; `n` вычисляется после построения счётчика, даже для пустого входа. При `n <= 0` результат пуст, при `n` больше числа разных значений возвращаются все пары. Числа могут быть положительными, нулевыми или отрицательными.

Результат можно сохранить и читать, но не изменять. Список и отдельные пары поддерживают `print`, `str`, `len`, проверку истинности, целые индексы с обоих концов и сравнение двух значений одного типа. Индекс вне границ вызывает `IndexError`. Нет срезов, итерации по результату, распаковки, `is`, изменения пар или списка. Сам `Counter` нельзя сохранить: именованные коллекции на входе, строки, отображения, `.most_common()` без аргумента, `None`, именованные аргументы и прочие API `collections` пока не переводятся.

Пример: получить имя и значение кода заказа. Если два члена перечисления имеют равное значение, их `.name` возвращает имя первого.

~~~python
from enum import IntEnum

class Status(IntEnum):
    PAID = 20
    DONE = 20

print(Status.DONE.name, Status.DONE.value)  # PAID 20
~~~

Поддержаны только объявления на уровне модуля до исполняемого кода. Единственная база — явно импортированный `IntEnum`; можно дать псевдоним ему или модулю. После необязательной строки документации в классе нужны простые присваивания: одно имя и один целочисленный литерал i128 (допустим один знак `+` или `-`). Имена класса и членов — публичные ASCII-идентификаторы с буквой в начале; для членов исключены `mro`, `name`, `value`, для класса и псевдонимов импорта — имена встроенных объектов. Каждое имя члена объявляется один раз. В Rust для каждого различного значения создаётся константа: `.name` выдаёт строку, `.value` — целое. Эти значения можно использовать в выражениях и типизированных функциях. Сам член нельзя сохранить или использовать вместо целого. Поиск `Status(20)` и `Status["DONE"]`, перебор, `auto()`, вычисляемые значения, методы, декораторы и произвольные классы не поддерживаются.

Пример: запись с двумя целыми полями. Порядок при создании и выводе совпадает с порядком объявления полей.

~~~python
from dataclasses import dataclass

@dataclass
class Point:
    x: int
    y: int

p = Point(3, -4)
print(p, p.y, p == Point(3, -4))  # Point(x=3, y=-4) -4 True
~~~

Декоратор нужно явно импортировать, можно с псевдонимом (`import dataclasses as dc` и `@dc.dataclass`). Он должен быть единственным, без скобок и параметров. В классе верхнего уровня достаточно одной или нескольких строк `имя: int`; разрешена начальная строка документации. После нормализации имён самим Python допускаются имена класса и полей из ASCII-букв, цифр и подчёркиваний: начинать нужно с буквы, а ключевые слова запрещены. Имя класса и псевдоним импорта не могут перекрывать встроенные имена; поле `mro` и повторы имён не поддерживаются.

В конструкторе каждому полю соответствует один позиционный аргумент типа `int` в диапазоне i128: аргументы вычисляются по одному разу слева направо. Сам Python не проверяет тип аргумента по аннотации, а этот переводчик отвергнет, например, `Point(True, 1)`. Поля можно читать прямо после создания или через переменную. `print`, `str` и простая f-строка печатают имя класса и значения полей. Для двух записей `==` и `!=` учитывают и класс, и значения; экземпляры разных классов не равны, даже если их поля совпадают. Другие типы не сравниваются с записью. Проверка истинности записи всегда даёт `True`, но не пропускает вычисление аргументов.

Запись переводится в Rust со статической схемой и значениями i128. **Изменение полей не реализовано**, хотя обычный класс с `@dataclass` в Python изменяем. Также не поддерживаются значения по умолчанию, `field`/`default_factory`, наследование, методы, именованные аргументы конструктора, проверка `is`, сортировка, отдельный вызов `repr()`, функции модуля вроде `asdict` и использование класса как аннотации параметра или результата.

У `operator` те же ограничения, что у соответствующих операций Py2Rust: арифметика для `int` и `float`, также `add`/`sub` и `neg`/`pos` для описанного выше комплексного подмножества, `add` также соединяет две строки. `floordiv`, `mod` и `pow` только для целых, степень неотрицательная. Сравнения обычно требуют одинакового типа; `eq` и `ne` также работают между двумя записями `@dataclass` или между двумя объектами `SimpleNamespace` с разными наборами полей. Для `None` допустимы только `eq` и `ne` между двумя `None`. `abs` и `index` принимают `bool` как 0 или 1, `index` не принимает `float`. `concat` и `contains` работают с двумя строками, причём `contains(строка, фрагмент)` ищет второй аргумент в первом. Для описанных выше списков целых доступны сравнения и проверка истинности, но не конкатенация и поиск элемента. Произвольные классы и объекты, функции-значения, имена вроде `operator.__add__` и `string.Template` не поддерживаются.

Пример: после `from typing import cast` выражение `cast(int, "7") + "0"` даёт строку `"70"`, а не число: `cast` служит подсказкой для статической проверки в Python. Py2Rust оставляет исходное значение с его фактическим типом. Если значение вычисляется вызовом функции, функция вызывается один раз; если это именованный список целых, изменения через другое имя видны в исходном списке.

У `cast` должны быть ровно два позиционных аргумента. Слева разрешены только имена встроенных типов `int`, `float`, `bool` и `str`: компилятор запрещает их переопределять. Строки, переменные, `Any`, пользовательские классы и составные подсказки вроде `list[int]` не поддерживаются. Вычисляемую подсказку (например, вызов функции) компилятор **отклоняет**, а не выбрасывает вместе с её побочными эффектами. Справа можно использовать любое уже поддерживаемое выражение-значение; ограничения для списков, записей и других типов остаются прежними. Обычные псевдонимы импорта разрешены, но не встроенные или специальные имена модуля вроде `__annotations__`. Другие операции модуля `typing` не реализованы.

Пример: запись с именованными полями

```python
from types import SimpleNamespace as NS

point = NS(y=2, x=1)
print(point, point.x)           # namespace(y=2, x=1) 1
print(point == NS(x=1, y=2))    # True
print(bool(NS()))               # True
```

Выражения в аргументах считаются по одному разу слева направо. При выводе (`print`, `str`, простая f-строка) порядок полей остаётся исходным. Для `==` и `!=` порядок не важен: сравниваются имена и значения. Для обычного импорта доступна форма `types.SimpleNamespace(...)`, поддерживаются и псевдонимы. Можно вызвать конструктор без аргументов или передать поля явно, в виде `имя=значение`. Значение должно иметь тип `int` в диапазоне i128 (не `bool`). После нормализации Python имя поля должно начинаться с буквы ASCII и содержать только буквы ASCII, цифры и подчёркивания; повторы и ключевые слова запрещены.

В отличие от обычного Python, объект здесь доступен только для чтения. Переменной можно присвоить новый `SimpleNamespace` с **тем же набором полей** (порядок может измениться). Чтение отсутствующего поля отклоняется уже при переводе, а не вызывает `AttributeError` во время работы программы. Изменение или удаление полей, `**словарь`, позиционные аргументы, динамический доступ, отдельный вызов `repr()`, проверка `is`, сортировка, сравнение с другими типами и прочие API модуля `types` не поддерживаются.

Пример: относится ли значение к целым числам?

```python
from numbers import Integral as I

print(isinstance(7, I))     # True
print(isinstance(False, I)) # True: bool в Python является подклассом int
print(isinstance(7.0, I))   # False: проверяется тип, а не отсутствие дробной части
print(isinstance("7", I))   # False
```

У `isinstance` здесь ровно два позиционных аргумента. Сначала программа вычисляет проверяемое выражение **один раз**, даже если его тип известен до запуска. Поэтому, например, `isinstance(1 // 0, I)` завершится ошибкой деления, а не вернёт `True`. Справа требуется имя из `from numbers import Integral` либо атрибут `numbers.Integral` после `import numbers`; в обоих случаях работают псевдонимы импорта. Если имя встроенной функции или импорт перекрыто, компилятор не подменяет его проверкой. В частности, сочетание такой проверки внутри функции с переназначением глобального `isinstance` или `__builtins__` отклоняется.

Пока поддерживаются только четыре типа значений выше (`int` в диапазоне i128). Списки, `None`, комплексные числа и объекты других классов отклоняются при переводе, а не дают `False`. Нельзя передать сам член `IntEnum`, но можно проверить его целое `.value`. Сам `Integral` нельзя сохранять как значение, использовать как базовый класс или заменить другим классом. Нет кортежей типов, регистрации через `Integral.register`, `issubclass` и поддержки остальной иерархии `numbers`.

**Копирование списка.** `alias = original` даёт второе имя тому же списку. Чтобы независимо менять оба списка, создай копию:

~~~python
from copy import copy
from heapq import heappush

original = [2, 5]
alias = original
snapshot = copy(original)
heappush(alias, 1)
print(original, snapshot)  # [1, 5, 2] [2, 5]
heappush(snapshot, 0)
print(original, snapshot)  # [1, 5, 2] [0, 5, 2]
~~~

Принимается один позиционный аргумент: имя списка, запись `copy([3, 1, 3])`, `copy([])` или выражение, которое уже переводится как список целых. Аргумент вычисляется один раз; копирование не сортирует элементы. `bool` внутри списка, другие типы элементов, вложенные списки, кортежи, пользовательские объекты и `deepcopy` не поддерживаются. `copy(dict)` останется за границей адаптера, пока компилятор не поддержит словари.

Пример: убрать одинаковый отступ у нескольких строк.

~~~python
from textwrap import dedent as убрать_отступ

текст = "  привет\n    мир\n \t\n"
print(убрать_отступ(текст), end="")  # "привет\n  мир\n\n"
~~~

Адаптер принимает один позиционный аргумент типа `str`, в том числе результат выражения; исходная строка не меняется. Начало строки определяется по `\n`. Убирается общий **посимвольный** префикс из пробелов ASCII и табуляций, без пересчёта табуляции в пробелы. Строка только из этих двух символов очищается, а её перевод строки, если он был, сохраняется. По [правилам CPython 3.12.16](https://github.com/python/cpython/blob/v3.12.16/Lib/textwrap.py#L416-L467) символ `\r` (включая CRLF), неразрывный пробел и другие символы Unicode не считаются отступом. Пустая строка даёт пустую строку. Именованные аргументы и другие операции модуля, включая `wrap`, `fill` и `indent`, не входят в адаптер.

Пример: строка может содержать одну букву или сочетание буквы и отдельного знака. NFC приводит эти записи к одной канонической форме:

~~~python
from unicodedata import normalize

имя = "Семе" + "\u0308" + "н"
print(имя == "Семён")                    # False
print(normalize("NFC", имя) == "Семён")  # True
~~~

Поддержаны два позиционных аргумента: строковый литерал `"NFC"` и любая поддерживаемая строка `str`, в том числе результат функции. Первый аргумент не может быть переменной; формы NFD, NFKC, NFKD и другие операции модуля не поддерживаются. Результат тоже `str`. В отличие от NFKC, NFC не заменяет, например, полноширинную `Ａ` на `A`. Суррогаты не представимы в Rust-строке и отклоняются при трансляции.

По [UAX № 15](https://www.unicode.org/reports/tr15/tr15-53.html) Rust-код выполняет каноническое разложение, устойчиво упорядочивает комбинируемые знаки и собирает допустимые пары, включая слоги хангыля. [Таблицы](native/nfc_data.rs) зафиксированы для UCD 15.0.0, как в CPython 3.12.16, и встраиваются в результат только при использовании адаптера. Версия Unicode у пользователя не меняет правила NFC в исполняемом файле. Таблицы содержат данные Unicode под [лицензией Unicode](native/UNICODE-LICENSE.txt); это уведомление включается и в сгенерированный Rust-код.

Пример: замена местами двух строк может изменить оценку сходства.

~~~python
from difflib import SequenceMatcher as M

def score(a: str, b: str) -> float:
    return M(None, a, b, autojunk=False).ratio()

print(score("tide", "diet"))  # 0.25
print(score("diet", "tide"))  # 0.5
~~~

Как в [CPython 3.12.16](https://github.com/python/cpython/blob/v3.12.16/Lib/difflib.py), алгоритм находит самый длинный общий непрерывный фрагмент, затем так же сравнивает части слева и справа. При равной длине берётся самый ранний фрагмент в первой строке, затем во второй. Ответ равен `2 × число совпавших символов / (len(a) + len(b))`. Две пустые строки дают `1.0`, одна пустая и одна непустая — `0.0`. Считаются кодовые точки Unicode, а не байты или графемы: строки не нормализуются и регистр не меняется.

Аргументы-строки могут быть переменными или вычисляться: сначала вычисляется `a`, затем `b`, каждый ровно раз. Нужны именно литерал `None`, явно написанное `autojunk=False` и немедленный вызов `.ratio()` без аргументов. Нельзя сохранить сам объект, передать функцию вместо `None`, включить автоматическое отбрасывание частых символов, сравнить списки/байты или использовать другие методы. При больших строках с множеством повторений работа может быть медленной; таблица всех пар символов не строится.

### Форматирование списка целых

~~~python
from pprint import pformat

xs = [12, -3, 5]
print(pformat(xs, width=11))  # [12, -3, 5]
print(pformat(xs, width=10))
# [12,
#  -3,
#  5]
~~~

`pformat` возвращает строку, а не печатает её. Если весь список, включая обе скобки и разделители, помещается в `width`, он остаётся на одной строке. Иначе после каждой запятой идут перевод строки и один пробел. Число не разрезается, закрывающая скобка остаётся после последнего числа. При пропуске `width` используется 80. Отрицательная ширина допустима: список из двух и более элементов разбивается по строкам. Для нулевой ширины программа выдаёт `ValueError: width must be != 0`, даже если список пуст.

Первый аргумент позиционный: пустой или непустой плоский `list[int]` с элементами i128. Ширину можно передать только по имени `width=`, как целое i128 (не `bool`). Сначала вычисляется аргумент-список, затем ширина; сам форматтер список не меняет. Кортежи, словари, смешанные и вложенные списки, `PrettyPrinter`, `pprint.pprint` и прочие параметры не поддерживаются, даже если явно передать `compact=False` или `indent=1`. Эталон: [CPython 3.12.16](https://github.com/python/cpython/blob/v3.12.16/Lib/pprint.py).

### Символы в таблице A.1

~~~python
from stringprep import in_table_a1

print(in_table_a1("A"))  # False: буква была назначена в Unicode 3.2
print(in_table_a1("😀"))  # True: этот эмодзи появился позже
~~~

`in_table_a1(s)` принимает один позиционный аргумент типа `str` и возвращает `bool`. Строка должна содержать ровно одну кодовую точку Unicode, а не один видимый знак: например, `"e\u0301"` состоит из двух точек и даёт `TypeError`, как и пустая строка. Отдельные суррогаты не представимы в Rust и отклоняются при переводе. Таблица исключает зарезервированные «несимволы» (U+FDD0…U+FDEF и последние две точки каждой плоскости) и не меняется вместе с Unicode текущей ОС. Остальные функции и таблицы модуля не реализованы.

Диапазоны выделены из [Unicode Character Database 3.2.0](https://www.unicode.org/Public/3.2-Update/UnicodeData-3.2.0.txt) через `unicodedata.ucd_3_2_0` в CPython 3.12.16; [условия использования данных](https://www.unicode.org/Public/3.2-Update/UnicodeCharacterDatabase-3.2.0.html) и источник указаны также в генерируемом Rust. База Unicode и Python не требуются при запуске полученной программы.

### Запись JSON в строку

~~~python
from json import dumps

print(dumps([10, -3]))                    # [10, -3]
print(dumps("Я😀"))                       # "\u042f\ud83d\ude00"
print(dumps("Я😀", ensure_ascii=False))   # "Я😀"
print(dumps(False), dumps(None))          # false null
~~~

`dumps(x)` возвращает обычную строку. Передай одно позиционное значение: `None`, `bool`, целое i128, строку Unicode или плоский список целых i128. Переводятся и выражения этих типов: например, если вызов печатает сообщение и возвращает `None`, сообщение появится ровно один раз, а JSON будет `null`. Изменяемый список читается в текущем порядке; между числами ставятся запятая и пробел.

По умолчанию результат состоит из ASCII: например, DEL записывается как `\u007f`, а символы за пределами U+FFFF как две escape-последовательности UTF-16. При `ensure_ascii=False` символы Unicode и DEL сохраняются, но кавычки, обратная косая черта и управляющие U+0000…001F по-прежнему экранируются. Обычная косая черта `/` не меняется. Строки с суррогатными кодовыми точками не поддерживаются.

Единственный необязательный аргумент — именованный `ensure_ascii` с литералом `True` или `False`. Словари, кортежи, вложенные и смешанные списки, списки строк и `bool`, `float`, `loads`/`load`/`dump`, `indent`, `separators` и другие параметры не реализованы. Это не полный модуль `json`. Эталон: [json.dumps в CPython 3.12](https://docs.python.org/3.12/library/json.html#json.dumps), побайтовые тесты зафиксированы на CPython 3.12.16.

### Чтение CSV по строкам

```python
from csv import reader

for row in reader(['имя,город', 'Тома,"Пекин, Китай"', '']):
    if row:
        print(row[0], row[-1], sep=': ')
    else:
        print('Пустая строка')
```

Ответ: `имя: город`, `Тома: Пекин, Китай`, `Пустая строка` на отдельных строках. В аргументе нужен список или кортеж, записанный прямо в вызове; его элементы могут быть любыми переводимыми выражениями типа `str`. Как в Python, все элементы вычисляются до входа в цикл, но записи CSV разбираются по одной. Если выйти через `break`, ошибка в следующей записи не возникает.

Работает диалект `excel` по умолчанию: запятая разделяет поля, двойная кавычка открывает поле только в начале, две кавычки внутри дают одну. Текст в кавычках может продолжаться в следующем элементе списка. Граница элементов сама по себе **не добавляет** перенос строки; настоящие CR/LF внутри кавычек сохраняются. Пустая физическая строка даёт запись без полей, а `a,` даёт два поля. Сохранены нестрогие правила CPython и исходный лимит 131 072 символа на **одно поле**, не на запись.

Для полученной записи доступны `len(row)`, проверка истинности, чтение поля по целому индексу (включая отрицательный), `==` и `!=` с другой записью, а также `for field in row:`. Можно запомнить запись в переменной, но нельзя менять её или печатать целиком: печатай отдельные поля. Сам `reader` нельзя сохранять; он поддержан только в заголовке `for`. Файлы, произвольные итераторы, параметры диалекта, `writer`, `DictReader`, настройка лимита и другие API здесь не реализованы. [Документация csv.reader](https://docs.python.org/3.12/library/csv.html#csv.reader); эталон поведения: [CPython 3.12.16](https://github.com/python/cpython/blob/v3.12.16/Modules/_csv.c).

### Base64: байты в текстовом формате

```python
from base64 import b64encode, b64decode

def unpack(packet: bytes) -> bytes:
    return b64decode(packet, validate=True)

packet = b64encode(b'\x00\xffA')
print(packet)                  # b'AP9B'
print(unpack(packet)[-1])      # 65
print(unpack(packet) == b'\x00\xffA')  # True
```

Обе функции принимают один позиционный аргумент типа `bytes` и возвращают **байты**, не строку. Кодирование использует стандартный алфавит с `+` и `/`, добавляет `=` при необходимости и не вставляет переносы строк. Для декодирования нужно явно написать `validate=True`: неверные символы, лишние или пропущенные знаки `=` дают ошибку `binascii.Error` во время выполнения. Как в CPython 3.12.16, проверка не требует нулевых неиспользуемых битов в последнем символе: `b'Zg=='` и `b'Zh=='` декодируются в одно и то же значение `b'f'`.

Можно записывать байтовые литералы (`b'abc'`, `b'\x00\xff'`), хранить байты в переменной, передавать в функцию с аннотацией `bytes`, проверять `len`, истинность и равенство с другими байтами. Индекс (включая отрицательный) даёт **целое число 0–255**. При `print` и `str` получается представление с префиксом `b`, кавычками и escape-последовательностями. Конструктор `bytes(...)`, `bytearray`, срезы, изменение, сложение, итерация по байтам и сравнение по порядку не реализованы. Нет входа `str`, `altchars`, нестрогого режима, URL-safe и остальных кодеков модуля. В этом подмножестве нельзя заменять служебный атрибут модуля `__annotations__` байтами или писать аннотацию `bytes` на уровне модуля, если этот атрибут переопределён. Это частичный перенос, а не поддержка всех API.

Эталон: [описание модуля base64](https://docs.python.org/3.12/library/base64.html) и [декодер CPython 3.12.16](https://github.com/python/cpython/blob/v3.12.16/Modules/binascii.c). Кодек реализован на Rust; готовому бинарнику не нужны Python и внешние библиотеки.

### Binascii: байты в шестнадцатеричной записи

```python
from binascii import hexlify, unhexlify

color = b'\x00\x7f\xff'
print(hexlify(color))         # b'007fff'
print(unhexlify(b'007fFF') == color)  # True
```

Аргумент и результат каждой функции имеют тип `bytes`. Каждый байт превращается ровно в две строчные ASCII-цифры/буквы, поэтому начальные нули сохраняются. При чтении подходят оба регистра. Пустые байты в обоих направлениях дают пустые байты. Нечётная длина даёт `binascii.Error: Odd-length string` даже при неверной первой цифре. При чётной длине пробел, перевод строки, префикс `0x` или другой посторонний символ дают `binascii.Error: Non-hexadecimal digit found`.

Принимается ровно один позиционный аргумент. Текст `str`, `bytearray`, разделители, группировка, остальные имена модуля (включая `a2b_hex` и `b2a_hex`) не поддержаны и отклоняются при переводе. Ошибки в **содержимом байтов** возникают только при выполнении вызова. Можно импортировать функцию с псевдонимом: `from binascii import hexlify as encode`. Готовой программе Python не нужен. [Документация binascii](https://docs.python.org/3.12/library/binascii.html#binascii.hexlify).

### Struct: целое в бинарном файле

~~~python
from struct import pack, unpack

data = pack(">I", 0x01020304)   # четыре байта: 01 02 03 04
value, = unpack(">I", data)     # число 16909060
print(unpack("<I", data))       # (67305985,): те же байты, обратный порядок
print(unpack("<h", pack("<h", -12))[0])  # -12
~~~

Формат должен быть записан **строковым литералом в вызове**. Поддержаны три формата без выравнивания:

| Формат | Байты | Диапазон |
|---|---|---|
| `<I` | 4, младший байт первым | 0…4 294 967 295 |
| `>I` | 4, старший байт первым | 0…4 294 967 295 |
| `<h` | 2, младший байт первым | −32 768…32 767 |

`pack` принимает один `int` после формата и возвращает `bytes`. Если число не помещается, скомпилированная программа останавливается с `struct.error`, а не отбрасывает лишние биты. `unpack` принимает ровно 2 или 4 байта в зависимости от формата: лишние байты тоже считаются ошибкой. Результат является **кортежем из одного целого**, а не числом. Его можно сохранить в переменную, вывести, сравнить с другим результатом, проверить через `len`/`bool`, пройти в цикле, распаковать в одно имя или прочитать с индексом `0` либо `-1`.

Только позиционные аргументы. Синтаксис произвольных кортежей и аннотации кортежей не добавлены. Вне этого адаптера: динамические форматы, несколько полей, платформенный порядок байтов, `bool`/объекты с `__index__` вместо `int`, буферы кроме `bytes`, `Struct`, `calcsize`, `pack_into` и `unpack_from`. Неподдержанные вызовы отклоняются при переводе. Готовому бинарнику не нужны Python, `_struct` и внешние библиотеки. [Описание struct в CPython 3.12](https://docs.python.org/3.12/library/struct.html).

### Array: накопить байты и сохранить снимок

~~~python
from array import array

pixels = array('B')
pixels.append(12)
saved = pixels.tobytes()
other_name = pixels
other_name.append(255)
print(saved, pixels.tobytes(), len(pixels))  # b'\x0c' b'\x0c\xff' 2
~~~

Каждый вызов `array('B')` создаёт новый пустой массив. Присваивание второму имени не копирует массив, поэтому `append` виден через оба имени. `tobytes()` делает отдельный неизменяемый снимок; ранее полученные байты не меняются. `append` возвращает `None`. Работают `len` и проверка массива на непустоту, а также псевдонимы импорта.

Тип `'B'` задаётся строковым литералом. `append` принимает одно позиционное целое i128 (без `bool`): если число не входит в платформенный `C long` или выходит за `0…255`, программа завершается с соответствующим `OverflowError`, а не обрезает значение. Начальные данные в конструкторе, другие типы элементов, индексация массива, прямое сравнение или вывод массива и остальные методы не поддержаны. Для вывода и сравнения можно использовать `tobytes()`. Это не общий порт `array` или протокола буфера.

### Прочитать текст UTF-8 из байтов

~~~python
from codecs import decode

data = b'\xf0\x9f\x8c\x8d!'
text = decode(data, 'utf-8', 'strict')
print(text, len(text))  # 🌍! 2
~~~

`codecs.decode` принимает **три позиционных аргумента**: значение типа `bytes` и строковые литералы `'utf-8'`, `'strict'`. Преобразование выполняется в Rust. Оно сохраняет все символы, включая нулевой байт и начальную метку U+FEFF, ничего не нормализует и не заменяет. При неверной последовательности программа останавливается в месте вызова и сообщает `UnicodeDecodeError`, причину и позицию первого неправильного фрагмента **в байтах**, начиная с нуля. Например, после двухбайтовой `é` следующий байт имеет позицию 2.

Кодировки и режимы с другими именами (включая `'utf8'`, `'utf-8-sig'` и `'replace'`), аргументы по умолчанию или по имени, `bytearray`, `bytes.decode()`, обработка исключений и остальные функции модуля не входят в это подмножество. [Справка CPython](https://docs.python.org/3.12/library/codecs.html#codecs.decode).

### Проверить строку целиком по шаблону

~~~python
import re

def valid_label(label: str) -> bool:
    return re.fullmatch('[A-Z]+[0-9]?', label) is not None

print(valid_label('AB7'), valid_label('AB77'))  # True False
~~~

Первый аргумент `fullmatch` должен быть строковым ASCII-литералом не длиннее 1024 символов, второй — строкой. Оба аргумента позиционные. Весь текст должен совпасть, с учётом регистра. Допустимы обычные ASCII-символы, положительные классы (например, `[ab]`, `[a-zA-Z0-9_ ]`) и один квантификатор `?`, `*` или `+` после каждого элемента. В классах можно перечислять латинские буквы, цифры, `_`, пробел и задавать ими границы возрастающего диапазона. Пустой шаблон совпадает только с пустой строкой. Текст с символом вне ASCII не совпадает.

Поддерживаются только непосредственные условия `if`, `while`, условного выражения, `bool(...)`, `not` и одиночные проверки `is None` или `is not None` в любом порядке. Не сохраняй результат как объект: `Match`, `.group()`, флаги, экранирование, точка, якоря, группы, альтернативы, отрицательные классы, повторы в фигурных скобках и остальные функции `re` не поддерживаются и отклоняются при переводе. Маски для символов строятся во время перевода. Rust проверяет строку без рекурсии и перебора вариантов: для P элементов и N байтов время O((P+1)(N+1)), дополнительная память O(P+1).

### Проверить имя по маске

~~~python
from fnmatch import fnmatchcase

def is_photo(name: str) -> bool:
    return fnmatchcase(name, 'фото-[0-9]?.jpg')

print(is_photo('фото-7а.jpg'), is_photo('фото-7а.JPG'))  # True False
~~~

`fnmatchcase(строка, шаблон)` возвращает обычный `bool` и проверяет **всю** строку. Оба аргумента позиционные. Имя может быть результатом вычисления; шаблон должен быть строковым литералом длиной не более 1024 скалярных значений Unicode. `*` заменяет любое число символов (даже ноль), `?` — ровно один. Один эмодзи может состоять из нескольких таких символов. Сравнение точное: без изменения регистра и без нормализации Unicode. Точка, разделители пути и перевод строки ничем не отличаются от других символов. Обратная косая черта — обычный символ, а не экранирование маски.

В положительном классе `[abc]` разрешены латинские буквы ASCII, цифры, пробел и `_`. Из них можно задавать включительные диапазоны, например `[a-zA-Z0-9_]`; правая граница должна быть не меньше левой. Вне класса обычные литералы могут быть любыми скалярными значениями Unicode. Незакрытый `[`, отрицания (`[!a]`), пустые и неподдержанные классы, вычисляемый шаблон, байты и остальные API модуля отклоняются при переводе. Матчер сравнивает имя как текст: он не читает файлы и не перечисляет каталоги. Маска превращается в токены во время перевода. Rust проходит их без рекурсии и перебора вариантов: для N символов имени и P токенов маски время O((N+1)(P+1)), память матчера O(P+1).

Выполни `python3 py2rust.py --list-modules`, чтобы получить JSON с поддерживаемыми функциями, константами, базовыми классами, декораторами и допустимым типом для `isinstance`. Каждый модуль отмечен `partial`: присутствие имени в списке не означает полную совместимость. Пример с псевдонимами: [examples/adapters.py](examples/adapters.py).

### Разобрать строку с кавычками

~~~python
from shlex import split

line = 'цвет "морская волна" синий'
words = split(line)
print(words)      # ['цвет', 'морская волна', 'синий']
print(words[1])   # морская волна
~~~

`split(s)` принимает одну позиционную строку. Флаги можно опустить либо указать позиционно или по имени, но только как литералы `comments=False` и `posix=True`. Вне кавычек слова разделяют пробел, табуляция, CR и LF; `#` остаётся обычным символом. Соседние части без пробела соединяются, а пустая пара кавычек образует пустую строку. В одинарных кавычках обратная косая черта сохраняется; в двойных она снимает экранирование только перед двойной кавычкой и перед другой обратной косой чертой. Незакрытая кавычка и оборванное экранирование дают разные ошибки `ValueError`.

Готовый список можно напечатать, преобразовать в строку, обойти в `for`, проверить на пустоту, сравнить с другим результатом через `==` или `!=`, взять длину и элемент по целому индексу. Добавление и замена элементов, срезы, другие режимы, а также `shlex.quote`, `join` и потоковый лексер не поддерживаются. Оболочка не запускается: результат — только строки. Вывод согласован с таблицей печатаемых символов CPython 3.12.16 (Unicode 15.0.0). Один проход по входу, без рекурсии.

### Прочитать настройки из строки

~~~python
from configparser import ConfigParser

settings = ConfigParser(interpolation=None)
settings.read_string("[DEFAULT]\nunit=см\n[Room]\nLabel: окно")
print(settings.get("Room", "UNIT"))    # см
print(settings.get("Room", "label"))   # окно
~~~

Поддерживается только явный `interpolation=None`. Метод `read_string` принимает один строковый литерал до 65 536 байт UTF-8, не путь к файлу. В тексте допустимы пустые строки, строки-комментарии с `#` или `;`, заголовки `[раздел]` и параметры `ключ=значение` или `ключ:значение`. Заголовки и параметры начинаются без отступа; в именах допустимы латинские буквы, цифры, точка, дефис и подчёркивание. Значения однострочные, из печатаемых символов и табуляции; пробелы и табуляция вокруг значения отбрасываются. Внутри значения `#`, `;`, кавычки и `%` остаются текстом. Переводы строк: LF или CRLF. Литерал попадает в программу без шифрования: пример рассчитан на обычные настройки, не на хранение секретов.

Метод `get` принимает два позиционных литерала: имя раздела с учётом регистра и имя параметра без учёта регистра ASCII. Настройка раздела имеет приоритет над `DEFAULT`, даже если её значение пусто. Повторный `read_string` обновляет те же данные, в том числе через другую переменную, указывающую на этот объект. Дубли внутри одного документа и отсутствие раздела или параметра приводят к ошибке во время работы; неподдерживаемый синтаксис отвергается при переводе. `len(settings)` учитывает раздел `DEFAULT`, даже если он пуст. Нет чтения файлов, интерполяции, многострочных значений, именованных аргументов у методов, `fallback`, динамических имён, доступа по индексу, вывода или сравнения самого объекта.

### Прочитать TOML из строки

~~~python
from tomllib import loads

settings = loads("""
title = "Студия"
[room]
capacity = 12
enabled = true
""")
room = settings["room"]
print(settings["title"], room["capacity"], room["enabled"])  # Студия 12 True
~~~

`loads` принимает один позиционный строковый литерал до 65 536 байт UTF-8. Парсер на Rust работает во время запуска программы, сверяясь с [TOML 1.0](https://toml.io/en/v1.0.0) в пределах описанного подмножества. Не помещай секреты в литерал: текст конфигурации включается в программу без шифрования.

Ключи и имена таблиц чувствительны к регистру и состоят из ASCII-букв, цифр, дефисов и подчёркиваний. Поддерживаются параметры верхнего уровня и заголовки `[table]` с одним уровнем вложенности. Значения: `true` и `false`, десятичные целые в диапазоне `i128` со знаком и допустимым разделителем `_`, однострочные строки в одинарных или двойных кавычках. Двойные кавычки поддерживают стандартные экранирования TOML 1.0, одинарные сохраняют обратную косую черту. Допустимы LF/CRLF, пробелы, табуляция и комментарии `#` после значения или на отдельной строке; `#` в кавычках остаётся частью строки.

Таблицу можно присвоить переменной, проверить длину или пустоту и прочитать известный буквальный ключ, например `settings["room"]["enabled"]`. Переприсваивание возможно с той же схемой ключей и типов, при любом порядке полей. Неизвестный либо вычисляемый ключ и синтаксис за рамками подмножества отклоняются при переводе. Дубликат ключа или таблицы и попытка объявить таблицу под именем скалярного значения приводят к нативной ошибке с сообщением CPython 3.12.16 на исполненной ветке. Здесь нет `load`, `parse_float`, массивов, дат, чисел с плавающей точкой и иных систем счисления, вложенных/встроенных таблиц, ключей с точками или кавычками, многострочных строк, вывода, изменения, сравнения или обхода таблиц.

### Экранировать текст

~~~python
from html import escape

caption = '"Чай & кофе" <меню>'
print(escape(caption))               # &quot;Чай &amp; кофе&quot; &lt;меню&gt;
print(escape(caption, quote=False))  # "Чай &amp; кофе" &lt;меню&gt;
~~~

`escape` принимает один позиционный аргумент типа `str`. Флаг `quote` по умолчанию равен `True`; допускается позиционный или именованный литерал `True` или `False`. За один проход Rust заменяет `&`, `<` и `>`, а при `quote=True` также двойные кавычки на `&quot;` и одинарные на `&#x27;`. Остальной Unicode, пробелы и управляющие символы сохраняются. Существующее `&amp;` не распознаётся как сущность: результат для него `&amp;amp;`, как в CPython 3.12.16.

Функция возвращает обычную строку. Нет вычисляемого флага, именованного `s`, произвольных объектов с `replace`, `unescape`, разбора HTML, очистки произвольной разметки или контекстных преобразований для URL/JavaScript.

### Получить текст простого XML-элемента

~~~python
from xml.etree import ElementTree as ET

catalog = ET.fromstring('<catalog><title id="1">Чай</title><blank/></catalog>')
print(catalog.findtext("title"))                    # Чай
print(catalog.findtext("missing", default="—"))     # —
print(catalog.findtext("blank") == "")               # True
print(catalog.findtext("missing") is None)           # True
~~~

`fromstring` принимает один позиционный литерал `str` до 65 536 байт UTF-8. Данные не читаются из файлов и не запрашиваются через сеть: этот литерал разбирает встроенный Rust-парсер при запуске программы. Распознаются один корневой элемент, простые вложенные и самозакрывающиеся элементы, уникальные атрибуты в кавычках (они проверяются, но не доступны для чтения) и обычный текст XML 1.0. Имена состоят из ASCII-букв, цифр, `_` и `-`, начинаются с буквы или `_`, не длиннее 128 байт. Ограничения: 32 уровня вместе с корнем, 4 096 элементов всего и 32 атрибута на элемент.

`findtext` ищет **первого непосредственного ребёнка** по позиционному имени-литералу. Возвращает его текст до первого вложенного элемента, сохраняет пробелы, нормализует CR и CRLF в LF. Найденный элемент без текста даёт пустую строку. Если ребёнка нет, результат — `None` или переданный позиционно либо как `default=` строковый литерал. Результат с `None` по умолчанию можно вывести, преобразовать через `str`, проверить на истинность, сравнить с `str`/ `None` или проверить через `is None`/ `is not None`. С явным строковым значением по умолчанию результат всегда `str`.

Поддерживаются импорты `import xml.etree.ElementTree`, `import xml.etree.ElementTree as ET`, `from xml.etree import ElementTree` и `from xml.etree.ElementTree import fromstring`. Поддержка не распространяется на чтение атрибутов, обход целого дерева, XPath, пространства имён, DTD, XML-декларации, инструкции обработки, комментарии, CDATA и **любые ссылки на сущности или символы**, включая стандартные. Такие данные и некорректная структура дают нативную ошибку XML с байтовой позицией; её формулировка не обязана совпадать с ошибкой Python. Эталон поддержанных результатов: [ElementTree в CPython 3.12.16](https://docs.python.org/3.12/library/xml.etree.elementtree.html).

### Форматировать дату UTC для заголовка

~~~python
from datetime import datetime, timezone
from email.utils import format_datetime

print(format_datetime(datetime(2000, 2, 29, 9, 8, 7, tzinfo=timezone.utc)))
# Tue, 29 Feb 2000 09:08:07 +0000
print(format_datetime(datetime(2026, 12, 22, tzinfo=timezone.utc), usegmt=True))
# Tue, 22 Dec 2026 00:00:00 GMT
~~~

`format_datetime` принимает прямо записанный конструктор `datetime(..., tzinfo=timezone.utc)` либо `datetime(..., tzinfo=UTC)`, где маркер UTC берётся из стандартного модуля `datetime`. Год, месяц, день обязательны; час, минута, секунда и микросекунда по умолчанию нулевые. Эти семь полей могут быть позиционными или именованными целочисленными литералами в диапазоне i32, а `tzinfo` передаётся только по имени. Ошибочные даты и время отклоняются при запуске бинарника. Валидные микросекунды проверяются, но в строку не попадают.

Имена дней и месяцев всегда английские. Без флага или при `usegmt=False` суффикс — `+0000`, при `usegmt=True` — `GMT`; флаг можно передать позиционно или по имени, только литералом. `dt` тоже можно передать по имени. Поддерживаются `import email.utils`, `import email.utils as u`, `from email import utils`, `from email.utils import format_datetime` и псевдонимы. Конструктор и маркеры можно импортировать напрямую или через модуль `datetime`. Отдельных значений `datetime`, наивных дат, других зон, `fold`, текущего времени, разбора дат или отправки почты нет. [Эталон: CPython 3.12.16](https://docs.python.org/3.12/library/email.utils.html#email.utils.format_datetime).

### Процентное кодирование строки UTF-8

~~~python
from urllib.parse import quote

print(quote("чай / какао"))
# %D1%87%D0%B0%D0%B9%20/%20%D0%BA%D0%B0%D0%BA%D0%B0%D0%BE
print(quote("a/b + café", safe=""))
# a%2Fb%20%2B%20caf%C3%A9
~~~

`quote` принимает выражение типа `str` позиционно или как `string=`. Необязательный `safe` (позиционно или по имени) должен быть строковым литералом; по умолчанию остаётся `/`. Буквы ASCII, цифры и `-._~` остаются всегда. Учитываются только символы ASCII из `safe`; остальные байты UTF-8 записываются как `%XX` с заглавными шестнадцатеричными цифрами. Например, пробел кодируется как `%20`, если его не включили в `safe`.

Поддерживаются `import urllib.parse`, `import urllib.parse as p`, `from urllib import parse` и `from urllib.parse import quote`, включая псевдонимы. Нет поддержки `bytes`, `encoding` и `errors`, динамического `safe`, других операций из `urllib.parse` или сетевых запросов. Изолированные суррогаты во входном тексте не представимы в Rust-строке и отклоняются при переводе. [Эталон: CPython 3.12.16](https://docs.python.org/3.12/library/urllib.parse.html#urllib.parse.quote).

### Получить стандартную фразу HTTP по коду

```python
from http import HTTPStatus

print(HTTPStatus(404).phrase)
print(HTTPStatus(418).phrase)
```

Результат: `Not Found` и `I'm a Teapot`. Переводчик использует таблицу из 62 кодов CPython 3.12.16; формулировки справочников HTTP других версий могут отличаться. Поддерживаются `import http` и `from http import HTTPStatus`, в том числе с псевдонимами. Конструктор принимает только один позиционный целочисленный литерал в диапазоне i128 со знаком или без него, а `.phrase` необходимо прочитать сразу. Результат — обычная строка. Неизвестный код вызывает `ValueError` во время выполнения Rust-бинарника. Переменные и вычисления в аргументе, хранение объекта статуса, именованные члены, другие атрибуты, клиент, сервер и сетевые запросы не поддерживаются.

### Границы и ошибки

- Целые ограничены диапазоном −2¹²⁷ … 2¹²⁷ − 1. Слишком большая константа отклоняется при преобразовании. Переполнение при вычислении выдаёт ошибку из готовой программы, а не неверный результат. Для // и % знак учитывается по правилам Python.
- Для целочисленного / отношение округляется в f64. Расчёты и преобразования float используют IEEE 754; некоторые пограничные случаи отображения float могут отличаться от CPython.
- При неподдерживаемом синтаксисе или неверном типе выводится диагностика вида файл:строка:столбец. Команда завершается с ненулевым кодом, не выдаёт частичный Rust-код и не перезаписывает готовый выходной файл. Ошибки, зависящие от значений (например, деление на ноль), выдаются во время запуска собранной программы.
- Преобразование не является песочницей для запуска программ. Например, входной код может содержать бесконечный цикл, который проявится в исполняемом файле.

### Дата в формате ISO

~~~python
from datetime import date

print(date.fromisoformat("2024-02-29").isoformat())
print(date.fromisoformat("0001-01-01").isoformat())
~~~

Поддерживается только один позиционный строковый литерал из ASCII-цифр и дефисов в формате `YYYY-MM-DD` с немедленным вызовом `.isoformat()` без аргументов. Можно импортировать `date` напрямую или через `datetime`, в том числе с псевдонимами. Результат — обычная строка. Нативный код проверяет год (1–9999), месяц и день по григорианскому календарю, включая високосные годы. Для числа вне диапазона генерируется `ValueError` при запуске бинарника, как в CPython 3.12.16. Динамические строки, сокращённые ISO-формы, ISO-недели, годы со знаком, хранение объекта даты, другие методы, арифметика дат и текущее время не поддерживаются. Для UTC-форматирования через `email.utils.format_datetime` сохраняется прежний синтаксис.

### Високосные годы и границы месяца

~~~python
from calendar import isleap, monthrange

first_weekday, day_count = monthrange(2024, 2)
print(isleap(2024), first_weekday, day_count)  # True 3 29; понедельник — 0
print(monthrange(0, 2)[1])                    # 29
~~~

`calendar.isleap(year)` проверяет високосность. `calendar.monthrange(year, month)` возвращает пару из дня недели первого числа и количества дней. Аргументы — только позиционные выражения типа `int` в диапазоне i128: год может быть нулём или отрицательным, месяц должен быть от 1 до 12. При неверном месяце бинарник выдаёт `calendar.IllegalMonthError`.

Пару можно распаковать в два разных имени, читать по целочисленному литералу (также `-1` и `-2`), напечатать, преобразовать в строку, проверить через `bool` и `len` или сравнить с другой такой парой. Полное отображение зафиксировано по CPython **3.12.16**: например, `(calendar.THURSDAY, 29)`. Отдельный день недели печатается как число, допускает `int`, `float`, `bool`, `str` и сравнение с `int` или другим таким днём. Для арифметики или хранения в списке сначала преобразуй день через `int`. Нет произвольных кортежей, динамических индексов, срезов, обхода пары, атрибутов перечисления, именованных аргументов или других API календаря.

### Фиксированная метка времени в UTC

~~~python
from time import gmtime

stamp = gmtime(-1)
print(stamp.tm_year, stamp.tm_yday, stamp.tm_zone)  # 1969 365 GMT
print(stamp[3], stamp[-1], len(stamp))            # 23 0 9
print(stamp)
~~~

`time.gmtime` принимает ровно один позиционный целочисленный литерал (в том числе со знаком) от `-62135596800` до `253402300799` включительно: это UTC от 0001-01-01 00:00:00 до 9999-12-31 23:59:59. Литерал вне этого диапазона отклоняется при переводе, даже если его принимает системная версия CPython. Преобразование выполняет Rust без системных часов, `libc`, сетевого вызова или базы часовых поясов. Секунды считаются по POSIX, без високосных секунд.

Результат даёт девять целых полей от `tm_year` до `tm_isdst`, `tm_zone` со значением `"GMT"` и `tm_gmtoff` со значением 0. Поддержаны целые индексы (в том числе отрицательные), `len`, `bool`, сравнения двух таких результатов, вывод и `str` в формате CPython 3.12.16 на Linux. Не поддержаны вызов без аргумента, дроби, `bool` в качестве метки времени, переменные или вычисления вместо литерала, распаковка, срезы, обход результата, другие зоны и другие функции модуля `time`.

### Нулевое смещение зоны UTC

~~~python
from zoneinfo import ZoneInfo
from datetime import datetime, UTC

offset = ZoneInfo("UTC").utcoffset(datetime(2024, 2, 29, 12, 0, tzinfo=UTC))
print(offset, offset.total_seconds(), bool(offset))  # 0:00:00 0.0 False
print(ZoneInfo("UTC").utcoffset(None).seconds)         # 0
~~~

Поддерживается именно непосредственный вызов `ZoneInfo("UTC").utcoffset(dt)` с одним позиционным литералом `None` или вложенным вызовом `datetime(...)`. Имя зоны — один позиционный строковый литерал `"UTC"`; другие зоны, вычисленные ключи, хранение объекта ZoneInfo и прочие методы не поддержаны. Поля datetime — литералы знаковых i32: год, месяц и день обязательны; час, минута, секунда и микросекунда необязательны, позиционно или по имени. `tzinfo` — только по имени: `None` (включая отсутствие), `datetime.UTC` или `datetime.timezone.utc` с импортированными именами/псевдонимами. `fold` может быть указан как именованный целочисленный литерал 0 или 1. Некорректные поля календаря или времени приводят к нативной ошибке `ValueError` как в CPython 3.12.16; неподдержанные формы отвергаются до генерации.

Результат — неизменяемое нулевое смещение типа timedelta в данном подмножестве: вывод и `str`, f-строки без форматов, `bool`, сравнение с таким же типом, чтение `days`, `seconds`, `microseconds` и `total_seconds()` без аргументов. Динамические/отдельные datetime, прочие timedelta и их арифметика, полная база часовых поясов, системные часы и ввод-вывод отсутствуют. Все проверки календаря выполняются в Rust; исходный Python, tzdata или Python runtime при исполнении результата не нужны.

### Разбор UUID в строку hex

~~~python
import uuid
from uuid import UUID as U

print(uuid.UUID("urn:uuid:{00112233-4455-6677-8899-AABBCCDDEEFF}").hex)
# 00112233445566778899aabbccddeeff
value = U(hex="FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF").hex
print(value, len(value))  # ffffffffffffffffffffffffffffffff 32
~~~

Поддерживается только непосредственное свойство `.hex` от конструктора `UUID(...)`. Один ASCII-литерал длиной до 65 536 байт, позиционно или `hex=`; импорты и псевдонимы, как в примере. Результат — обычная строка из 32 строчных hex-цифр. Алгоритм Rust повторяет CPython 3.12.16: два последовательных регистрозависимых удаления всех вхождений `urn:` и `uuid:`, удаление скобок `{}` с обоих краёв, удаление дефисов, проверка длины 32 и разбор по правилам `int(str, 16)` для ASCII. В частности, принимаются допустимые для этого разбора пробелы, знак «+», префикс 0x/0X и подчёркивания, если длина после нормализации ровно 32. Некорректная длина или синтаксис приводят при выполнении Rust к точной диагностике `ValueError` CPython.

Не поддерживаются не-ASCII строки, динамические аргументы, хранение объекта UUID, другие конструкторы и свойства, version, случайная генерация UUID, обращение к системе или сети. Трансляция неполных форм отклоняется явно. При выполнении результата Python не нужен.

### Разбор IPv4 в строку

~~~python
import ipaddress
from ipaddress import IPv4Address as V4

print(ipaddress.IPv4Address("192.0.2.1").compressed)
address = V4(address="255.255.255.255").compressed
print(address, len(address))  # 255.255.255.255 15
~~~

Поддерживается только непосредственное свойство `.compressed` от `IPv4Address(...)` с одним ASCII-литералом длиной до 65 536 байт, позиционно или `address=`. Результат — обычная строка из четырёх десятичных октетов в диапазоне от 0 до 255. Нативный разбор Rust воспроизводит CPython 3.12.16: сначала проверяет отсутствие символа «/», пустой адрес и количество октетов, затем слева направо — пустой октет, недопустимые символы, длину, ведущие нули и диапазон. При неверном входе выполняется точная диагностика `ipaddress.AddressValueError`, включая ASCII-экранирование.

Динамические и не-ASCII строки, объект IPv4Address, целочисленный или байтовый конструктор, другие свойства и методы, IPv6, сети, маршруты и любые сетевые операции не поддерживаются. Такие формы отклоняются при трансляции. Python при запуске результата не нужен.

### Лексические POSIX-пути

~~~python
import pathlib
from pathlib import PurePosixPath as P

print(pathlib.PurePosixPath("//home", "./user", "report.tar.gz").name)
print(P("/home/user/report.tar.gz").suffix)
parts = P("a/./b", "../file", "").parts
print(parts, parts[-1], len(parts))  # ('a', 'b', '..', 'file') file 4
~~~

Поддерживаются только непосредственные свойства `.name`, `.suffix`, `.parts` от `PurePosixPath(...)` с 0–8 позиционными строковыми литералами; суммарно до 65 536 байт UTF-8. Допустимы скалярные символы Unicode (включая управляющие символы как лексические данные), но не одиночные суррогаты. Абсолютный аргумент начинает путь заново; повторные разделители и компонент `.` устраняются, а `..` сохраняется. Ровно два ведущих слеша сохраняются, как в CPython 3.12.16; три и более дают один. Последний суффикс — от последней точки, если она не первая и не последняя в имени.

`.name` и `.suffix` возвращают обычную строку, `.parts` — неизменяемый кортеж строк с точным представлением CPython 3.12.16, `len`, логической проверкой, индексированием целыми i128 (включая отрицательные индексы и ошибки IndexError) и сравнением с другим таким кортежем. Кортеж можно сохранить и читать по имени; нет срезов, произвольных литералов кортежа, распаковки, итерации и изменения. Не поддерживаются динамические аргументы конструктора, ключевые аргументы, хранение объекта пути, другие методы/свойства, Windows-пути и файловый ввод-вывод. Символические ссылки не разрешаются; алгоритм не обращается к файловой системе.

### Соединение строк POSIX и последний компонент

~~~python
import posixpath as p
from posixpath import join as j, basename

folder = "/home"
path = j(folder, "user", "report.txt")
print(path, basename(path))  # /home/user/report.txt report.txt
print(p.join("old", "//new", ""))  # //new/
print(p.basename("/home/user/") == "")  # True
~~~

`posixpath.join` поддерживает 1–8 позиционных выражений типа `str` или единственный аргумент `a=`. `posixpath.basename` принимает одно выражение типа `str`, позиционно или `p=`. Можно использовать переменные, допустимые строковые выражения и результаты других поддерживаемых функций, в том числе вложенные вызовы. Строки состоят из скалярных символов Unicode, включая управляющие символы как лексические данные; одиночные суррогаты не представимы в Rust. Результат — обычная строка. Нативный Rust воспроизводит CPython 3.12.16: абсолютный аргумент (начинающийся с «/») заменяет весь предыдущий путь, в остальных случаях разделитель добавляется только при необходимости. Суффикс пустого аргумента может дать завершающий слеш. В отличие от `PurePosixPath.name`, `basename` возвращает пустую строку для пути с завершающим слешем. Компоненты `.` и `..`, повторные слеши, регистр, обратные слеши и Unicode не нормализуются.

Другие ключевые аргументы, распаковка аргументов, более восьми аргументов `join`, байты, объекты пути и прочие API модуля явно отклоняются при трансляции. Нет обращения к файловой системе, сетям, символическим ссылкам или ОС; лексический результат не зависит от ОС хоста. Python при запуске результата не нужен.

### Диск и последний компонент Windows-пути

~~~python
import ntpath as np
from ntpath import splitdrive as sd, basename

path = "C:/Users/Катя/file.txt"
drive_and_tail = sd(path)
print(drive_and_tail)  # ('C:', '/Users/Катя/file.txt')
print(drive_and_tail[0], drive_and_tail[-1], len(drive_and_tail))
print(np.splitdrive("//server/share/a"))  # ('//server/share', '/a')
print(basename(p=path))  # file.txt
print(np.basename("C:/folder/") == "")  # True
~~~

`ntpath.splitdrive` и `ntpath.basename` принимают ровно одно поддерживаемое выражение типа `str`, позиционно или `p=`. Нативная реализация воспроизводит лексическое поведение CPython 3.12.16 независимо от ОС хоста: оба разделителя, диски с двоеточием после первого символа Unicode, UNC-пути (в том числе расширенный префикс `//?/UNC/` без учёта регистра), пути устройств, пустые и незавершённые UNC, ведущие и завершающие разделители. В `splitdrive` сохраняется исходное написание, первая часть плюс вторая всегда дают исходную строку. `basename` исключает диск/UNC и возвращает последний компонент, в том числе пустой при завершающем разделителе.

`splitdrive` возвращает неизменяемый кортеж из двух строк: его можно сохранить, вывести с точным представлением Python, читать по индексам целых i128 (отрицательные индексы и ошибки IndexError), использовать `len`, `bool` и сравнивать с таким же типом строкового кортежа (включая `PurePosixPath.parts`). `basename` возвращает обычную строку. Допустимы скалярные символы Unicode, включая управляющие символы как лексические данные; одиночные суррогаты не представимы в Rust. Нет распаковки кортежа, срезов, произвольных литералов кортежа, итерации и изменения, распаковки аргументов, других API, байтов и объектов пути. Нет файлового ввода-вывода или обращения к ОС, без проверки существования и разрешения ссылок. Проверки выполнены на Linux, нативный запуск на Windows не проверялся. Python при запуске результата не нужен.

### Топологическая сортировка графа

~~~python
from graphlib import TopologicalSorter as T

order = tuple(T({"report": ["collect", "format"], "format": ("collect",)}).static_order())
print(order)  # ('collect', 'format', 'report')
print(order[0], order[-1], len(order), bool(order))
~~~

`tuple(TopologicalSorter(graph).static_order())` принимает один буквальный словарь
(позиционно или `graph=`): ключи и элементы списков либо кортежей предшественников
должны быть строковыми литералами из скалярных символов Unicode. Максимум 256
пар словаря и 256 различных вершин, 4096 вхождений предшественников и 65536
байт UTF-8 всех исходных строк, включая перезаписанные ключи. Ключ с повтором
сохраняет позицию первого вхождения и последнее значение. Повторные ребра
учитываются, отсутствующие в ключах предшественники добавляются в граф.
Порядок соответствует CPython 3.12.16, включая очередность готовых групп.
При цикле нативное выполнение завершается CycleError с точным списком
пути цикла до выдачи результата. Результат — неизменяемый кортеж строк с
выводом, сравнением, len, bool и целочисленной индексацией, без срезов и распаковки.
Иные типы, вычисляемые графы, множества, итераторы, list-потребление,
изменение состояния TopologicalSorter и прочие API graphlib не поддерживаются.

### Перевод RGB в HSV

~~~python
from colorsys import rgb_to_hsv

rgb = 0.9
hsv = rgb_to_hsv(rgb, 0.3, 0.5)
print(hsv, hsv[0], hsv[-1], len(hsv), bool(hsv))
h, s, v = hsv
print(h, s, v)
~~~

`rgb_to_hsv` принимает ровно три позиционных выражения типа float в диапазоне
[0,1], включая отрицательный ноль и субнормальные значения. Аргументы
вычисляются один раз по порядку, без преобразования int или bool. Значения за
пределами диапазона, NaN и бесконечности сигнализируют при исполнении о выходе
за поддерживаемое подмножество (CPython не устанавливает такой запрет).
Сохраняются выбор первого при равенстве, порядок операций и знаки нуля
CPython 3.12.16; нативные тесты сравнивают биты IEEE 754. Результат —
неизменяемый кортеж из трёх float; вывод, len, bool, целочисленная индексация,
сравнение с таким же кортежем и распаковка в три различных имени.
Вывод float использует существующий форматтер: число округляется обратно к
тому же binary64, но редкие десятичные записи на границе округления могут
отличаться от CPython последними цифрами. Не поддерживаются срезы,
итерация, другие форматы/типы/функции colorsys, ключевые аргументы и
распаковка параметров.

## io.BytesIO: чтение из буфера в памяти

~~~python
from io import BytesIO

source = BytesIO(b"abcdef")
other = source
print(source.read(2), other.tell())   # b'ab' 2
print(other.seek(-2, 2), source.read(None))  # 4 b'ef'
print(source.seek(10), other.read(), other.tell())  # 10 b'' 10
~~~

Конструктор принимает ноль или одно позиционное поддерживаемое выражение типа
`bytes` длиной не более 65536 байт. Ограничение размера проверяется при
исполнении. Каждый вызов создаёт отдельную позицию; присваивание, в том числе
цепочкой, сохраняет общий объект и позицию. Результаты чтения — неизменяемые
байты, не меняющиеся при последующем чтении. `bool(source)` всегда истинно.

Поддерживаются только `read()`, `read(int)`, `read(None)` (литерал), `tell()`
и `seek(int[, int])`. Второй аргумент seek (whence) по умолчанию равен 0:
позиция от начала, от текущего места (1) или от конца (2).
Отрицательный абсолютный переход вызывает ValueError; отрицательная
относительная позиция ограничена нулём. Переход за конец не расширяет данные,
чтение возвращает пустые байты и сохраняет эту позицию. Отрицательный размер
чтения означает весь остаток. Размер и смещение проверяются по платформенному
ssize_t, whence — по C int (32 бита); ошибки сверены с CPython 3.12.16 на
Linux x86_64. Целочисленные выражения имеют тип i128 без bool.
Именованные аргументы, `None` в конструкторе, запись, закрытие, передача
самого буфера как типизированного аргумента, контекстные менеджеры, сравнение,
форматирование буфера, len(buffer), другие методы и настоящий файловый ввод
не входят в это подмножество. Python не нужен готовому Rust-бинарнику.


## os: безопасные запросы текущего процесса

~~~python
from os import getcwd, getenv

print(getcwd())
print(getenv("DEMO_MODE", "local"))
value = getenv("DEMO_MODE")
print(value is None, bool(value), value)
~~~

`getcwd()` без аргументов возвращает текущий рабочий каталог **запущенного
Rust-бинарника**, не транслятора. `getenv(key[, default])` принимает один
позиционный аргумент типа str и необязательный позиционный str или буквальный
None. Ключ вычисляется один раз; значение по умолчанию вычисляется даже
при существующей переменной. При отсутствии имени возвращается default
(по умолчанию None). Пустое найденное значение не считается отсутствующим.
Пустой ключ отклоняется явной диагностикой границы подмножества; ключ с NUL
или знаком равенства считается отсутствующим. Окружение должно иметь обычные
непустые уникальные имена без NUL/равенства; не поддерживаются искусственно
внедрённые имена и изменения окружения, сделанные самим рантаймом Python.
Сравнения и значения проверены с CPython 3.12.16 в режиме UTF-8 на Linux x86_64;
Windows не проверялась.

При строковом default результат — обычный str; без default или с буквальным
None — ограниченный необязательный текст: вывод, str, интерполяция, проверка
истинности, == и != со str, None или другим результатом getenv без строкового
default, is None, is not None. Нет неявного преобразования необязательного
текста в обычный str и других операций над этим типом. Доступ к данным происходит
только при исполнении явного запроса, нет чтения окружения при трансляции,
перечисления переменных, записи, запуска команд, чтения файлов или сети.
Используйте только разрешённые переменные своего процесса и не выводите секреты.
Поддерживаются пути и значения из скалярных символов Unicode. Непредставимые
в Unicode имена каталогов/значения диагностируются без потери данных;
удалённый рабочий каталог и типичные errno Linux отображаются в исключения
CPython, остальные ошибки дают явную диагностику границы подмножества.
Именованные аргументы, os.environ, getcwdb/getenvb, chdir, putenv, system,
остальные os API и внешние эффекты не поддерживаются.

## sys.argv: аргументы запуска

~~~python
import sys
from sys import argv as args

print(sys.argv[0], len(args))
for value in args:
    print(value)
~~~

У нативного исполняемого файла своё имя; оно не является именем Python-скрипта.
Поэтому при запуске переведённого бинарника **первым аргументом после имени
бинарника передайте исходное имя скрипта**, в том же написании, что у CPython.
Остальные аргументы передаются без изменения.

~~~sh
python3 py2rust.py demo.py -o demo.rs
rustc --edition=2021 demo.rs -o demo
python3 demo.py "one two" ""
./demo demo.py "one two" ""
~~~

В обоих запусках `argv[0]` равно `demo.py`, далее `one two` и пустая строка.
Путь транслятора, имя скрипта и аргументы при трансляции не считываются для argv.
Снимок аргументов загружается на первом фактическом обращении к argv и далее
не меняется; неиспользованный импорт не добавляет нативный модуль. Если argv
так и не был прочитан, аргументы не проверяются.
При чтении требуется непустое явно переданное argv[0]; поддерживается от 1 до
4096 аргументов, включая argv[0], суммарно до 1048576 байт UTF-8. Все аргументы
должны состоять из скалярных символов Unicode. Непредставимые значения и выход
за границы дают явные ошибки подмножества; данные аргументов при этом не выводятся.
Проверено с CPython 3.12.16 в UTF-8 на Linux x86_64; Windows не проверялась.

Поддерживаются `import sys`, псевдонимы, `from sys import argv`, присваивание
алиасов неизменяемого списка, печать/str, len, bool, целочисленная индексация
(в том числе отрицательная), ==/!= между снимками argv и простые циклы for.
Срезы, изменение списка или элементов, другие типы списков в сравнении,
`sys.orig_argv`, `sys.path`, stdin/stdout, exit и прочие API sys не поддерживаются.
Аргументы — только строки; не интерпретируются как команды или файлы.

## glob.iglob: имена записей текущего каталога

~~~python
from glob import iglob

for name in iglob("*"):
    print(name)
~~~

Поддерживается только один позиционный строковый литерал `"*"` непосредственно
в заголовке обычного цикла for; также допустимы import glob, их псевдонимы.
При исполнении цикл снимает список имён непосредственно текущего рабочего
каталога, исключая имена, начинающиеся с точки. В список входят файлы, каталоги
и символические ссылки (включая висячие); содержимое и метаданные записей
не читаются, ссылки не разрешаются, подкаталоги не обходятся. Сортировка не
производится, порядок зависит от файловой системы и не гарантируется.
Открытие или перечисление каталога при ошибке ОС даёт пустой или частичный
результат, как CPython. Ошибка чтения завершает снимок без повторных попыток.

Разрешены только видимые имена из скалярных символов Unicode, не более 4096
записей и 1048576 байт UTF-8 суммарно. При выходе за эти границы выполнение
завершается с явной диагностикой без печати имён из диагностического сообщения.
Скрытые имена исключаются до проверки Unicode. Перечисление происходит
только при фактическом исполнении цикла, а не при трансляции или импорте.
Проверено с CPython 3.12.16 на Linux x86_64 в UTF-8; Windows не проверялась.
Выполняйте программу только в каталоге, имена записей которого разрешено читать.
Пути, вычисляемый шаблон, любые другие маски, именованные аргументы,
рекурсия, glob.glob, сохранение итератора и дополнительные glob API не поддержаны.

## tempfile.TemporaryDirectory: приватный временный каталог

~~~python
from tempfile import TemporaryDirectory
with TemporaryDirectory() as name:
    print(name)
print(name)
~~~

Поддерживается только один вызов конструктора без аргументов непосредственно в
`with ... as имя`; импорты и псевдонимы допустимы. Имя остаётся обычной Unicode
строкой после выхода, но сам каталог удаляется. Допустимы вложенные блоки,
return, break и continue; при контролируемой ошибке выполнения Py2Rust также
очищает зарегистрированные каталоги. Для Linux x86_64 требуется заранее созданный
владельцем приватный каталог TMPDIR: абсолютный канонический путь без
символических ссылок, права ровно 0700, владелец — текущий эффективный UID;
`umask` должен разрешать владельцу rwx. TMPDIR обязателен, системный каталог
по умолчанию не используется. Пример создания **новой синтетической** папки
для эксперимента: `mkdir -m 700 "$(pwd)/synthetic-private"`, затем запуск
нативной программы с `TMPDIR="$(pwd)/synthetic-private" ./program`.

Нативный Rust использует Linux getrandom, mkdirat и unlinkat с дескриптором
исходного родителя; случайные имена отличаются от Python. Сопоставляются
идентификаторы устройства и inode родителя и созданного дочернего каталога,
проверяются тип, владелец и права. Удаляется только созданный пустой каталог,
никогда не рекурсивно. При обнаружении замены или непустого каталога очистка
отклоняется; каталог сохраняется, программа сообщает об ошибке. Внешнее
одновременное изменение приватного каталога процессами того же владельца,
включая узкое окно между проверкой и удалением, вне контракта; не используйте
общие каталоги. Если после создания невозможно подтвердить принадлежность
каталога, он консервативно остаётся на месте, без попытки удалить чужой путь.
Аварийное завершение ОС/kill также не гарантирует очистку.
Нет файловой записи, иных аргументов/способов создания или API tempfile.
Проверено Linux x86_64 с CPython 3.12.16; Windows не поддерживается.

## attrs: обязательные целые поля статической записи

```python
import attrs as a
from attrs import field as required

@a.define
class Point:
    x: int = required()
    y: int

p = Point(4, -2)
print(p, p.x, p == Point(4, -2))
```

Допустим единственный явно импортированный `@define` или `@define()` без
аргументов в объявлении класса на верхнем уровне; псевдонимы модуля и
имён разрешены. От 1 до 64 обязательных полей `name: int`, в том числе
`name: int = field()` с пустым явно импортированным маркером. Порядок
объявления сохраняется. Имена публичные ASCII (буква, затем буквы, цифры
и `_`), без ключевых слов, конфликтов с импортами, метаклассом, полей
`self` (генерация методов attrs 26.1.0 ошибочна) или `int`; повторов нет.
Классы и псевдонимы также не перекрывают встроенные имена. Поля `field()`
означают именно отсутствие значения по умолчанию, а не неявный `None`.

В Rust используется статическая схема и значения signed i128 без bool;
конструктор принимает только позиционные целые, вычисленные по одному
слева направо. Поддержаны чтение полей, присваивание экземпляра переменной
и алиасы, вывод/`str`/обычная интерполяция без спецификаторов, проверка
истинности и `==`/`!=` с другими поддержанными записями. Равенство
требует ту же схему класса, печать сохраняет порядок. Отдельный `repr()`
не реализован. **Это неизменяемое подмножество, не полные Python-объекты:**
`attrs.define` в Python по умолчанию создаёт изменяемый класс со slots,
а запись полей, рефлексия slots/типов, метаданные и идентичность не
поддержаны. Нет наследования, методов, валидаторов, converters, hooks,
defaults, factories, именованных аргументов, options, сортировки или
legacy `attr`. Неподдержанный синтаксис явно отклоняется без выполнения.
Для эталонной проверки используется установленный attrs 26.1.0 и CPython
3.12.16; Rust без Python runtime и внешних зависимостей. Проверено Linux
x86_64; Windows не проверялся. `python3 tests/attrs_conformance.py`.

## decorator: статическая обёртка обычной функции

~~~python
from decorator import decorator
from inspect import signature

def caller(fn, x: int, y: int) -> int:
    print("before", x, y)
    return fn(x + 1, y) + fn(y, x)

@decorator(caller)
def difference(x: int, y: int) -> int:
    return x - y

print(difference(4, 2))  # before 4 2, затем 1
print(str(signature(difference)))  # (x: int, y: int) -> int
~~~

Поддерживается один верхнеуровневый `@decorator(caller)` с
непосредственно предыдущим обычным `def caller`. Импорт
`import decorator` или `from decorator import decorator`, возможны
псевдонимы. Целевая функция: 0–4 обязательных обычных позиционных
параметра `int` и результат `int`, значения signed i128 без bool.
У caller первым идёт один неаннотированный callback, затем точно те
же имена/типы и результат int. Все имена этих объявлений и параметров
различны, кроме соответствующих параметров, ASCII 1–64 байта,
не builtin; аннотация int и специальные привязки модуля не меняются.
Вызовы callback только прямые позиционные с нужным количеством
типизированных аргументов; тело может вызвать callback несколько раз
или не вызвать вовсе, использовать поддержанные операции и
управляющие конструкции. Аргументы публичной функции вычисляются один
раз слева направо. Rust содержит исходную целевую функцию под отдельным
внутренним именем и специализированную функцию-обёртку с её исходной
сигнатурой. `str(inspect.signature(f))` сохраняет имена и типы.

Прямые вызовы wrapper из обычных типизированных помощников/главной
программы допустимы; ссылки на caller вне декоратора, callback как
значение или присваивание, рекурсивные ссылки на цель из caller/цели,
вложенные объявления caller, другие декораторы, поздние привязки,
default/keyword-only/pos-only/variadic, динамические вызовы/сигнатуры,
объекты-декораторы и прочие API вне подмножества. Нет запуска Python
при переводе, нет вызовов Python в Rust. Арифметика — в пределах
проверяемого signed i128 существующего компилятора.

Официальное чистое колесо decorator 5.3.2 используется только как
фиксированный эталон CPython 3.12.16; SHA-256
`d3fb2a434ac31e231d14175ecbda823d83f26b7e45270cd7cd4d0350264b79e2`.
Нативная специализация написана независимо, код библиотеки не
копируется. Linux x86_64 проверен; Windows не проверялся.


## tqdm: отключённая непосредственная итерация

~~~python
from tqdm import tqdm

for i in tqdm(range(5), disable=True):
    print(i)

for value in tqdm((10, 20, -3), disable=True):
    print(value)
~~~

Только непосредственный `for` с простым именем цели и `tqdm` из
верхнеуровневого `import tqdm` / `from tqdm import tqdm` (псевдонимы
допустимы). Ровно один позиционный источник: inline список/кортеж
из 0–4096 выражений int/i128 без bool либо встроенный непереопределённый
`range` с 1–3 позиционными int/i128 выражениями и ненулевым шагом,
длина не более 4096. Включая убывающий и пустой диапазон, крайние
значения i128. Только литерал `disable=True` как единственный
именованный аргумент. Вычисление всех аргументов один раз слева
направо, затем ленивый обход int; break/continue выполняются обычным
нативным циклом. Вывода прогресса на stdout/stderr нет.

Для `range` длина проверяется до тела цикла; превышение 4096 и нулевой
шаг отклоняются явной диагностикой. Не поддерживается любая
переменная окружения с префиксом `TQDM_` (явное отклонение при вызове,
без чтения значений для настройки). Нет именованных iterable,
сохранённого объекта tqdm, произвольных итераторов, `for/else`,
других аргументов/типов, enabled, форматирования прогресса, I/O,
часов, обновления, методов, `trange` или иных API. Нативный код
не использует Python runtime и не копирует код библиотеки. Эталон —
официальное чистое колесо tqdm 4.70.2 (SHA-256 в тесте), только
синтетические CPython 3.12.16 проверки, без установки; Linux x86_64,
Windows не проверялся.

## wrapt: непосредственное раскрытие ObjectProxy

~~~python
from wrapt import ObjectProxy as P
from heapq import heappush
items=[1, 3, 5]
alias=P(items).__wrapped__
heappush(alias, 0)
print(items, alias)
~~~

Поддерживается только непосредственное
`ObjectProxy(value).__wrapped__` с одним позиционным аргументом
без kwargs и распаковки. Аргумент — выражение int/i128, bool,
str до 65536 UTF-8 байт или list[int] до 4096 элементов.
Вычисляется один раз и возвращается исходное поддерживаемое значение.
Прокси не сохраняется: нативный Rust возвращает значение обычного
типа, список остаётся ссылкой на ту же изменяемую память IntList,
так что псевдонимы, мутации и перепривязки работают как для обычного
списка. Сохраняются Unicode и управляющие символы строки; пределы
явно проверяются при выполнении. Другие типы, хранение прокси,
перенаправление атрибутов и методов, мутации самого прокси и его
`__wrapped__`, дескрипторы, рефлексия и прочий API не поддержаны.
Обычные правила поддерживаемых Rust-типов не расширяются.

Верхнеуровневые `import wrapt` и `from wrapt import ObjectProxy`
допустимы с публичными ASCII-псевдонимами, не совпадающими
с builtin или ключевыми словами. Независимая реализация без
кода пакета и Python runtime. Официальное чистое колесо wrapt 2.5.2
(SHA-256 в conformance-тесте) используется только как эталон
CPython 3.12.16; Linux x86_64 проверен, Windows нет.

## structlog: ReturnLogger().info одной строки

~~~python
from structlog import ReturnLogger as R
import structlog as S
message = R().info("Привет")
print(S.ReturnLogger().info(message))
~~~

Разрешены только непосредственное `ReturnLogger().info(выражение str)`
при импорте из верхнеуровневого `structlog` либо `import structlog`,
в том числе с псевдонимами. Конструктор без аргументов, ровно одна
позиционная строка, без kwargs. В настоящем ReturnLogger эта форма
возвращает исходный аргумент, а не пишет лог. Нативный Rust возвращает
неизменённое содержимое строки, вычисляя аргумент один раз. Предел
0–65536 UTF-8 байт; превышение явно отклоняется. Сохраняются Unicode,
NUL, ESC, CR/LF, фигурные скобки и любые другие допустимые скалярные
значения; никакого форматирования, интерполяции, чтения среды или I/O.
Результат — обычный str, не runtime-объект логгера. Сохранение самого
ReturnLogger, иные уровни/методы, типы аргумента, параметры, testing
подмодуль, фабрики и цепочки процессоров не поддержаны.

Независимая реализация без Python runtime и кода/данных structlog.
Официальное чистое колесо structlog 26.1.0, SHA-256
`e081a26d6c373e6d201eca24eede26d8ffab07f88f477822e679183428d3d91e`,
использовано только в эталонных синтетических тестах CPython 3.12.16.
Linux x86_64 проверен; Windows не проверялся.

## loguru: один явный StringIO sink и INFO

~~~python
from io import StringIO
from loguru import logger

out = StringIO()
alias = out
logger.remove()  # обязательно убрать default stderr handler
logger.add(out, format="{level}: {message}", colorize=False)
logger.info("Привет {}", "мир")
print(alias.getvalue())
logger.remove()
~~~

Разрешены только отдельные вызовы `logger.remove()` без аргументов,
`logger.add(поток, format=литерал)` и `logger.info(выражение str)`;
импорт модуля или его singleton logger допускает псевдонимы. Перед
первым add/info необходимо явно вызвать remove() (реальный Loguru при
импорте имеет default stderr handler); после remove() info без sink
не пишет. Одновременно только один активный sink; remove сбрасывает
его, после чего можно снова add. Результат add (ID) не сохраняется.
Поток создан `io.StringIO()` без аргументов; он может содержать ранее записанный текст. Общий буфер при присваивании и
псевдонимах, getvalue() выдаёт новый снимок обычной строки, truth=True.
Вызовы add/info и аргумент вычисляются один раз.

Допустимые литеральные форматы sink: `{message}`, `{level}:{message}`,
`{level}: {message}`, `{level} | {message}`, `{level} - {message}`.
Дополнительные именованные литералы независимы: `colorize=False`,
`level="INFO"`, `catch=False`; порядок разрешённых ключевых аргументов
произвольный. INFO и текст, затем ровно один LF; исходные Unicode,
NUL, CR, LF, ESC, SGR и markup внутри сообщения сохраняются как есть.
Один позиционный str без format-аргументов сохраняет фигурные скобки;
также `logger.info(литеральный формат с ровно одним {} и без других
скобок, один str)` (префикс+суффикс до 4096 UTF-8 байт). Это ограниченная
подстановка только одной строки, не полная Python .format().

Сообщение, готовая строка с LF и суммарный буфер — до 65536 UTF-8 байт;
превышение явно отклоняется без частичного добавления. Состояние
однопоточное, нет реального log I/O, файлов, сети, stdout/stderr sinks,
фоновой очереди, дополнительных handlers, других уровней, форматов,
контекста, исключений, методов StringIO и runtime-значения logger.
Linux, при фактическом вызове адаптера любое LOGURU_ переопределение
окружения явно отклоняется, без имитации конфигурации Loguru.
Неиспользуемый импорт не генерирует native runtime. Существующий
Click StringIO остаётся тем же shared handle; его echo по-прежнему
удаляет CSI, а loguru пишет исходный текст без удаления.

Независимая реализация без Python runtime и кода/данных Loguru.
Официальное чистое колесо loguru 0.8.0, SHA-256
`e0fba09d6f76ba2d2f4bd1757122942f5a670c702e988b5efaeab99dacba0069`,
использовано только в эталонных синтетических тестах CPython 3.12.16.
Linux x86_64 проверен; Windows не проверялся.

## colorlog: фиксированное форматирование INFO LogRecord

~~~python
from colorlog import ColoredFormatter
from logging import INFO, LogRecord
print(ColoredFormatter(force_color=True).format(LogRecord("service", INFO,
      "app.py", 1, "Готово", (), None)))
~~~

Только непосредственный `ColoredFormatter(...).format(LogRecord(...))`.
В конструкторе форматтера допустимы отсутствие fmt, один позиционный
литерал формата либо один `fmt=`; `force_color=` необязательный литерал
bool (по умолчанию False). Четыре точных %-шаблона:

- `%(log_color)s%(levelname)s:%(name)s:%(message)s` (по умолчанию);
- `%(log_color)s%(levelname)s: %(message)s`;
- `%(log_color)s%(levelname)s:%(message)s`;
- `%(log_color)s%(message)s`.

Любой из этих шаблонов допускает один суффикс `%(reset)s`. Вызов
`logging.LogRecord` имеет ровно семь позиционных аргументов: имя
ASCII `[A-Za-z0-9_-]{1,64}`, литерал 20 либо `logging.INFO`
(включая псевдонимы, обычная константа int со значением 20), литерал
pathname из 0–4096 печатных ASCII-байт, целочисленный литерал lineno
0–2147483647, вычисляемое один раз выражение str, `()`, `None`.
Сообщение 0–65536 байт UTF-8; вне предела явная ошибка при выполнении.
Сохраняются проценты, Unicode, NUL, ESC и прочие символы сообщения.

На INFO используется зелёный SGR ESC[32m, в конце ESC[0m добавляется
только если цвет включён и строка ещё не оканчивается им; явный
`%(reset)s` при включённом цвете добавляется независимо от суффикса сообщения; при выключенном цвете он пуст. Цвет включён
при `force_color=True` либо наличии переменной FORCE_COLOR (даже пустой),
иначе выключен при наличии NO_COLOR (даже пустой), иначе включён.
Никаких TTY-проверок, записи журнала или перехода к Python runtime;
результат — обычный str. Не допускаются сохранение объектов форматтера
или записи, другие уровни, общие форматы/поля, reset/no_color/log_colors,
другие опции, форматирование аргументов, исключения либо иные API.
Прежняя семантика logging.getLogger/StreamHandler/warning не меняется.
Официальное чистое колесо colorlog 6.12.0 используется только как
эталон CPython 3.12.16; SHA-256 в conformance-тесте. Linux x86_64
проверен; Windows-отображение (colorama) не проверено.

## typer: статическая команда с одним обязательным str

~~~python
import typer
app = typer.Typer(add_completion=False)

@app.command()
def greet(name: str) -> None:
    print("Hello", name)

if __name__ == "__main__":
    app()
~~~

Разрешена только указанная верхнеуровневая структура: импорты, прямое
присваивание `app = typer.Typer()` или `Typer(add_completion=False)`
(допускаются импорт с псевдонимом и `from typer import Typer`), одна
обычная функция с единственным обязательным позиционным параметром
`str` и `@app.command()` без параметров; возвращаемый тип `None`
или отсутствие аннотации возврата. Тело функции ограничено обычным
подмножеством py2rust, типизированные выражения и `print` работают
как обычно. Последнее выражение `app()` непосредственно или под
точной проверкой `if __name__ == "__main__":`. У объекта app нет
runtime-значения; другая регистрация, callbacks, группы, type/default-
опции, несколько команд, иные декораторы и API отклоняются.

Linux: после компиляции запуск `./program greet.py "Привет"`; первый
аргумент соответствует оригинальному Python argv[0], как в адаптере
`sys.argv`. Поддерживается ASCII basename длиной 1–128 байт из `[A-Za-z0-9._-]`
и ровно один str длиной 0–4096 байт UTF-8 (включая пустой, Unicode,
пробелы), не начинающийся с `-` или одиночный `-`; для строк с
дефисом — `./program greet.py -- '-value'`. Аргумент передаётся
функции один раз, без преобразования, только после проверки.
Нет help/flags/completion; при пропуске, лишних аргументах, длинной
строке, переменной shell completion или другом платформенном
режиме — явная диагностика подмножества и ненулевой exit, не
эмуляция форматирования ошибок/код-статуса Rich/Click.

Нативный Rust использует существующий read-only argv; ограниченный
разбор этой команды реализован независимо, а не через полноценный
динамический CLI Click. Никакого Python runtime, выполнения shell,
установки completion или переноса кода PyPI. Эталон — Typer 0.29.5
и закреплённые версии зависимостей только в приватном CPython-
тесте (официальные колёса, проверка SHA-256, без установки;
нативное колесо pydantic-core распаковывается только для эталона).
Проверен Linux x86_64; Windows и другие платформы не заявлены.

## click: echo в явный поток StringIO в памяти

~~~python
from click import echo
from io import StringIO
output = StringIO()
alias = output
echo("Привет", file=output, nl=True)
echo("\x1b[31mred\x1b[0m", nl=True, file=alias)
print(output.getvalue())
~~~

Только отдельный вызов `echo(выражение str, file=поток, nl=True)`
(порядок двух ключевых аргументов произвольный). Поток явно передаётся
параметром file, не подменяется stdout/stderr и не создаёт файл на диске.
Для этого при импорте click (или loguru для его явного sink) поддерживается конструктор `io.StringIO()`
без аргументов, общий буфер при присваивании/псевдонимах и `getvalue()`
без аргументов; `bool(output)` всегда истинно. `getvalue()` создаёт снимок str; следующий вывод изменяет
только буфер. Буфер допускает только добавление текста через echo.
Сохраняется прежний inline StringIO для tokenize, без каких-либо
изменений в tokenizer/BytesIO.

Вызов вычисляет текст и выражение потока однократно в исходном порядке.
В настоящем open StringIO нет TTY и контекста Click. Удаляются ровно
полные 7-битные ANSI CSI последовательности ESC[, ноль или более байт
параметров 0x30–0x3F, ноль или более промежуточных байт 0x20–0x2F,
байт завершения 0x40–0x7E. Сохраняются неполные CSI, OSC, C1, NUL,
Unicode, CR/LF и остальной текст. Добавляется ровно один LF; flush
в открытом StringIO ничего не меняет. Исходная строка 0–65536 байт
UTF-8; результирующий буфер не более 65536 байт UTF-8, включая перевод
строки. Превышение даёт явную диагностическую ошибку подмножества с
координатой вызова, без частичной записи. Другие формы вызова, типы,
цвет, err, nl=False, неявный поток, бинарный поток, закрытие, seek,
write/read, форматирование самого StringIO, CLI, декораторы и контекст
Click не реализованы и отвергаются.

Независимый Rust, без Python runtime и кода/данных Click. Официальное
чистое колесо Click 8.5.1 (SHA-256 в conformance-тесте) только эталон
CPython 3.12.16; Linux x86_64 проверен. Windows не проверялся.

## rich: непосредственная строка Text.plain

~~~python
import rich.text
import rich.text as R
from rich.text import Text
from rich import text as T
print(Text("Привет").plain)
print(rich.text.Text("hello\r\nworld").plain)
print(R.Text("a\x07b").plain)
print(T.Text("[bold]literal[/bold]").plain)
~~~

Поддерживается только непосредственное свойство `Text(выражение str).plain`:
один позиционный аргумент, без именованных аргументов. Длина исходной
строки 0–4096 байт UTF-8; при превышении — диагностика ValueError
подмножества с координатой вызова. Аргумент вычисляется один раз.
На Rust удаляются ровно U+0007 (BEL), U+0008 (BS), U+000B (VT),
U+000C (FF) и U+000D (CR); остальные скалярные значения Unicode
сохраняются, включая NUL, ESC, LF, TAB, DEL и C1. Маркеры markup
и ANSI остаются обычным текстом, не интерпретируются. Импорты
`from rich.text import Text`, `import rich.text`, `import rich.text as R`,
`from rich import text` допускают псевдонимы. Bare `import rich`,
хранение Text или конструктора, изменение .plain, стили, spans, markup,
рендеринг, другие опции, свойства и API не поддержаны и отвергаются.
Нативный Rust возвращает новый обычный str, не объект Text.

Независимая реализация без Python runtime и кода/данных Rich в Rust.
Эталонные синтетические проверки используют официальные чистые колёса
Rich 15.0.0, markdown-it-py 4.0.0, Pygments 2.19.2, mdurl 0.1.2
(хеши SHA-256 в conformance-тесте) только в CPython 3.12.16.
Проверено Linux x86_64; Windows не проверялся.

## termcolor: принудительная красная ANSI SGR-обёртка

~~~python
import termcolor
from termcolor import colored as red
print(red("Привет", "red", force_color=True))
print(termcolor.colored("Текст", color="red", force_color=True))
~~~

Поддерживается только `colored(выражение str, "red", force_color=True)`
или `colored(выражение str, color="red", force_color=True)` (порядок
двух ключевых аргументов произвольный). Первый аргумент вычисляется
один раз; цвет и флаг должны быть указанными литералами. Длина
текста 0–4096 байт UTF-8. Строка Rust сохраняет все байты текста,
включая пустую строку, Unicode, NUL и ESC, а точные коды SGR
`ESC[31m` и `ESC[0m` добавляются слева и справа. Другие цвета,
типы, позиционные/ключевые формы и опции (в том числе no_color,
on_color, attrs), cprint, fg/bg, настройки терминала и другие API
отвергаются. При большем размере — явная диагностика ValueError
подмножества с координатой вызова. Принудительный цвет не зависит
от NO_COLOR, FORCE_COLOR, ANSI_COLORS_DISABLED, TERM и TTY;
формируются только байты, отображение цветов зависит от терминала.
Отображение в консоли Windows не проверено.

Реализация независимая, без Python runtime и кода/данных пакета
termcolor в Rust. Официальное чистое колесо termcolor 3.4.0
проверяется по SHA-256 и используется только как эталон CPython
3.12.16 в синтетических тестах.

## colorama: строковые ANSI SGR-константы

~~~python
import colorama
from colorama import Fore as F, Back, Style
print(F.RED + "Text" + Style.RESET_ALL)
print(colorama.Fore.LIGHTCYAN_EX + Back.BLACK + "Example" + Style.RESET_ALL)
~~~

Реализованы только непосредственные строковые константы
`Fore.NAME`, `Back.NAME`, `Style.NAME`, включая импорт модуля и
отдельных пространств имён с псевдонимами. Всего 38 констант:

- Fore: BLACK, RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN, WHITE,
  RESET; LIGHTBLACK_EX, LIGHTRED_EX, LIGHTGREEN_EX, LIGHTYELLOW_EX,
  LIGHTBLUE_EX, LIGHTMAGENTA_EX, LIGHTCYAN_EX, LIGHTWHITE_EX.
  Обычные коды SGR 30–37, яркие 90–97, сброс 39.
- Back: те же названия, обычные коды 40–47, яркие 100–107, сброс 49.
- Style: BRIGHT (1), DIM (2), NORMAL (22), RESET_ALL (0).

Значения — обычные строки Rust с точными ASCII-байтами ESC, '[',
десятичный код, 'm'. Конвертер независимо рассчитывает стандартные
коды SGR, а не включает Python или извлечённые данные Colorama в Rust.
Строки можно хранить, складывать, сравнивать и выводить обычными
поддержанными строковыми операциями. Байты отправляются как есть,
а отображение цветов зависит от терминала. `Fore`, `Back`, `Style`
как самостоятельные значения, их хранение, вызовы, изменение полей,
рефлексия и неизвестные имена отвергаются. Нет init/deinit/reinit,
just_fix_windows_console, AnsiToWin32, настройки консоли, скрытия/разбора
ANSI, автоматического сброса и других API. Windows-отображение
не проверено.

Все 38 значений и фактический вывод сверены с colorama 0.4.6 на CPython
3.12.16 без вызова init. Официальное чистое Python-колесо проверяется
по SHA-256, не устанавливается и используется только как локальный
синтетический эталон.

## tabulate: простая текстовая таблица

~~~python
from tabulate import tabulate
print(tabulate([["Alice", "A"], ["Bob", "Long name"]], tablefmt="plain"))
~~~

Один позиционный внешний литеральный список или кортеж строк-рядов;
обязательный именованный литерал `tablefmt="plain"`. Импорт модуля и
функции с псевдонимами поддержан. Внешний список/кортеж должен содержать
1–64 ряда, каждый ряд — литеральный список/кортеж из 1–16 одинакового
числа ячеек. Ячейки — только строковые литералы длиной 1–128 ASCII-байт:
первый символ — буква A–Z/a–z, остальные печатные ASCII U+0020…U+007E,
последний символ не пробел. Регистронезависимые слова nan, inf, infinity
отвергаются, чтобы не имитировать числовой разбор. Внутренние пробелы
и знаки пунктуации сохраняются.

В Rust измеряется ширина каждой текстовой колонки, текст выравнивается
слева; после каждой колонки кроме последней добавляются пробелы до её
максимальной ширины плюс два разделителя. Последняя колонка не
дополняется, строки соединяются LF без завершающего перевода строки.
Максимальный результат 133055 байт при 64×16 ячейках по 128 байт.

Компилятор атомарно отвергает динамические массивы и ячейки, пустые или
непрямоугольные таблицы, пустые ячейки, числовые и начинающиеся не с буквы
строки, крайние пробелы, управляющие символы, ANSI, переносы, Unicode,
иные значения, заголовки, любые дополнительные параметры (включая
disable_numparse), прочие форматы и API. Это независимо написанное
выравнивание простых текстовых колонок, не полный tabulate. Общее
числовое распознавание, широкие символы и многострочные таблицы
не поддерживаются.

Сверено с tabulate 0.10.0 на CPython 3.12.16; официальное чистое
Python-колесо проверяется по SHA-256 и используется только как локальный
синтетический эталон, без установки или переноса кода/данных в Rust.
Windows не проверена.

## Babel: фиксированное форматирование целых en_US

~~~python
from babel.numbers import format_decimal
print(format_decimal(-1234567, locale='en_US'))  # -1,234,567
~~~

Поддерживается `format_decimal` из `babel.numbers`: ровно
одно позиционное целочисленное выражение (signed i128, не bool)
и единственный аргумент с буквальным `locale='en_US'`.
Модуль импортируется как `import babel.numbers` (включая as),
`from babel import numbers` или `from babel.numbers import format_decimal`
с безопасными публичными ASCII-именами.
Нативный Rust вычисляет значение один раз, выводит ASCII-цифры с
запятыми между группами по три и минусом для отрицательных значений.
Область значений: |n| ≤ 10**25−1. Это гарантирует точность
для стандартного Decimal context CPython с precision=28 и
тремя знаками после запятой стандартного шаблона Babel. Большие
значения отклоняются при выполнении; не моделируются округление или
ошибки для общего диапазона Decimal. Иные локали, типы, параметры,
форматы, изменённый Decimal context и другие API не поддержаны.
Нет загрузки CLDR или системной локали в нативном коде.

Проверено эталонным чистым колесом Babel 2.19.0 (SHA-256
`6d49734aed1d595b2c065d012174df8c83964692f26fc461702281634dd7555b`)
в CPython 3.12.16; эталон распаковывается только для синтетических
тестов, не устанавливается и не копируется в Rust. Linux x86_64,
debug/optimized проверены; Windows не проверен.

## humanize: разделение разрядов целого числа

~~~python
import humanize
from humanize import intcomma
print(intcomma(1234567))  # 1,234,567
print(humanize.intcomma(0))  # 0
~~~

Только `intcomma(одно позиционное целочисленное выражение)`, включая
явные import/from и псевдонимы. Аргумент вычисляется один раз.
Разрешены неотрицательные целые в диапазоне 0…2¹²⁷−1 (включая 0);
возвращается обычная строка. Десятичные цифры группируются по три справа
налево, разделитель — ASCII-запятая стандартной английской локали,
без ведущих нулей. Для i128::MAX результат имеет 51 символ.
Отрицательный int отвергается при выполнении Rust с ValueError;
за пределами диапазона действует общий контроль i128.
bool, float, str, bytes и остальные типы, дополнительные позиционные
и именованные параметры (в том числе `ndigits`), другие функции,
смена локали и произвольная локализация не поддерживаются.
Это независимо написанная группировка, а не реализация всего humanize.

Сверено с humanize 4.17.0 на CPython 3.12.16 в стандартной локали.
Официальное чистое Python-колесо проверяется по SHA-256, не устанавливается,
не используется для генерации или копирования Rust-кода и служит
только локальным синтетическим эталоном. Windows не проверена.

## inflection: преобразование ASCII-идентификаторов

~~~python
import inflection
from inflection import underscore, camelize
print(underscore("myHTTP2Server"))  # my_http2_server
print(inflection.underscore("Foo-Bar"))  # foo_bar
print(camelize("api_v2_client"))  # ApiV2Client
print(camelize("a_2d"))  # A2d
~~~

Один позиционный str, стандартные параметры, обычное выражение
вычисляется один раз. Импорт модуля и отдельных функций с псевдонимами
поддержан. Разрешены строки от 1 до 4096 ASCII-байт:

- `underscore`: `[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*`.
  Дефис преобразуется в подчёркивание, буквы становятся строчными,
  перед прописной буквой после строчной или цифры добавляется граница;
  в аббревиатуре перед последней прописной с последующей строчной также
  добавляется граница. Существующие разделители сохраняются как один '_'.
- `camelize`: `[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*`.
  Начальная буква каждого сегмента становится прописной, остальные
  символы сохраняются, подчёркивания убираются. Цифры в сегментах
  сохраняются. Регистр остальных букв не нормализуется, поэтому
  `camelize("HTTP_server")` даёт `HTTPServer`.

Отвергаются пустая строка, начальная цифра, крайние и повторные разделители,
пробелы, Unicode, namespace `::`, slash, прочие знаки и превышение лимита;
дефис также отвергается в camelize. Другие аргументы (в том числе
`uppercase_first_letter=True/False`), методы и API не поддержаны.
За пределами этих грамматик Rust выдаёт ValueError, а не угадывает результат.
Независимо написанные правила сверены с inflection 0.6.1 на CPython 3.12.16;
официальное чистое Python-колесо проверяется по SHA-256 и используется
только в локальных синтетических тестах, без установки или переноса
исходного кода/данных в Rust. Windows не проверена.

## inflect: ограниченное множественное число

~~~python
import inflect
from inflect import engine as E
print(inflect.engine().plural("cat"))
print(E().plural("child"))
print(E().plural("sheep"))
~~~

Только непосредственный вызов `engine().plural(одна позиционная строка)`
с пустым конструктором и без параметров. Явные import/from и псевдонимы
допустимы; обычное строковое выражение вычисляется один раз.
Явно разрешены следующие 139 входных слов (ASCII, нижний регистр,
не более 16 байт):

cat dog book pen pencil apple banana orange car train plane boat chair table
door window house room wall floor cup bottle spoon fork plate bowl tree
flower bird horse cow goat pig duck rabbit elephant lion tiger bear panda
turtle snake frog bee ant shoe sock hat coat shirt jacket bag computer phone
keyboard screen picture photo piano radio video robot student teacher doctor
nurse farmer worker friend parent sister brother river mountain lake road
park garden school shop letter card clock ball toy key day boy monkey box
fox bus church bench watch brush dish glass class wish match dress potato
tomato hero baby city country story party family lady puppy cherry library
butterfly child person man woman mouse tooth foot goose ox leaf knife wife
wolf life loaf quiz deer fish sheep moose series species aircraft

Русский/иной Unicode, прописные/смешанные буквы, слова вне списка,
фразы, пробелы, числа, формы множественного числа вне списка и пустая
строка отвергаются в Rust с ValueError. Это независимые правила
для списка: +s, +es, y→ies, знакомые исключения и совпадающие формы,
а не полный алгоритм английского склонения. Не поддерживаются count,
другие методы, сохранение или настройка engine, изменения правил,
произвольная грамматика или Python runtime.

Сверка с inflect 7.6.0 на CPython 3.12.16; отдельно зафиксированы
эталонные pure-Python колёса jaraco.functools 4.1.0, more-itertools
10.6.0, typeguard 4.4.2 и typing-extensions 4.12.2. Они не входят
в Rust, не устанавливаются и используются только для локальных
синтетических проверок с проверкой SHA-256. Windows не проверена.

## python-slugify: ограниченное преобразование ASCII-имён

```python
from slugify import slugify
print(slugify("Hello / World!"))
# hello-world
```

Явный import slugify или from slugify import slugify (алиасы допустимы).
Один позиционный str без опций, результат str; аргумент вычисляется один раз.
Вход 0…4096 байт ASCII. Допустимы A–Z, a–z, 0–9, пробел, TAB, CR, LF и
символы `- _ . / ! ? : ;`. Буквы переводятся в нижний регистр; серии
разделителей заменяются на один дефис `-`; по краям дефисы удаляются.
Пустой вход или строка только из разделителей дают пустой результат.
Все остальные символы, включая Unicode, `&`, кавычки, запятые, угловые
скобки, а также превышение лимита диагностируются ValueError с координатой
исходника. Опции (даже явный separator="-"), HTML entities, Unicode-правила,
остальные режимы и другие API не поддерживаются.
Независимо написанные правила сверены с python-slugify 9.2.1 и его
эталонной зависимостью text-unidecode 1.3, без копирования исходного кода или
данных пакетов и без Python runtime. Проверены CPython 3.12.16 и Rust 1.96 на
Linux x86_64; Windows не проверялся.

## text-unidecode: ограниченная транслитерация русских букв

```python
from text_unidecode import unidecode
print(unidecode("Привет, мир!"), unidecode("Щука"))
# Privet, mir! Shchuka
```

Явный import text_unidecode или from text_unidecode import unidecode (алиасы допустимы).
Один позиционный str без опций, результат str; аргумент вычисляется один раз.
Вход 0…4096 байт UTF-8. Все ASCII U+0000…007F передаются без изменений;
поддерживаются ровно 54 выбранные кириллические буквы (нижний и верхний регистр):
абвгдежзиклмнопрстуфхцчшщыэ. Остальные символы, включая ё, й, ъ, ь, ю, я,
комбинируемые знаки и прочие письменности, вне подмножества; для них и
превышения лимита диагностируется ValueError с координатой исходника.
Опции и другие API не поддерживаются.
Независимо написанные общеупотребительные правила ранга 111 отдельно сверены
с text-unidecode 1.3 на всём выбранном наборе. Эталонный пакет используется
только для проверки поведения, его код и данные не включены. Совпадение на
этом подмножестве не означает эквивалентности text-unidecode и Unidecode в целом.
Без Python runtime. Проверены CPython 3.12.16 и Rust 1.96 на Linux x86_64;
Windows не проверялся.

## Unidecode: ограниченная транслитерация русских букв

```python
from unidecode import unidecode
print(unidecode("Привет, мир!"), unidecode("Щука"))
# Privet, mir! Shchuka
```

Явный import unidecode или from unidecode import unidecode (алиасы допустимы).
Один позиционный str без опций, результат str; аргумент вычисляется один раз.
Вход 0…4096 байт UTF-8. Все ASCII U+0000…007F передаются без изменений;
поддерживаются ровно 54 выбранные кириллические буквы (нижний и верхний регистр):
абвгдежзиклмнопрстуфхцчшщыэ. Остальные символы, включая ё, й, ъ, ь, ю, я,
комбинируемые знаки и прочие письменности, вне подмножества; для них и
превышения лимита диагностируется ValueError с координатой исходника.
Опции errors, replace_str и другие API не поддерживаются.
Независимо написанные общеупотребительные правила транслитерации сверены
с Unidecode 1.4.0; его GPL-пакет использован исключительно как эталон тестов,
код и таблицы из него не поставляются и не включаются в результат.
Без Python runtime. Проверены CPython 3.12.16 и Rust 1.96 на Linux x86_64;
Windows не проверялся.

## wcwidth: ограниченное вычисление ширины текста

```python
from wcwidth import wcwidth, wcswidth
print(wcwidth("宽"), wcswidth("a\u0301"), wcswidth("👩‍💻"))
# 2 1 2
```

Явный import wcwidth или from wcwidth import wcwidth, wcswidth (алиасы допустимы).
Один позиционный str без опций, результат int; аргумент вычисляется один раз.
`wcwidth` принимает пустую строку (0) или одну Unicode scalar value; для большего
числа скаляров диагностируется ValueError с координатой исходника. `wcswidth`
принимает 0…4096 байт UTF-8. Используется фиксированная Unicode 18.0.0 и
стандартная ширина 1 для East Asian Ambiguous. Ширина отдельных скаляров
-1/0/1/2, включая C0/C1, комбинируемые и широкие символы; текст измеряется
с переходами состояния по wcwidth 0.9.6 (ZWJ, VS15/VS16, regional indicator,
Fitzpatrick, virama/invisible stacker и категория Mc), а не простой суммой.
Превышение лимита диагностируется ValueError с координатой исходника.
Суррогаты не являются Unicode scalar value и не входят в Rust str. Опции
n, unicode_version, ambiguous_width, wcstwidth, terminal overrides и прочие API
не поддерживаются; без Python runtime. MIT/Kuhn и Unicode уведомления сохранены
в native/wcwidth.rs. Проверены CPython 3.12.16 и Rust 1.96 на Linux x86_64;
Windows не проверялся.

## emoji: ограниченное преобразование эмодзи в английские имена

```python
from emoji import demojize
print(demojize("Привет 😀❤️👍🏽", language="en"))
# Привет :grinning_face::red_heart::thumbs_up_medium_skin_tone:
```

Явный import emoji или from emoji import demojize (алиасы допустимы).
Один позиционный str, необязательный литерал `language="en"` (также по умолчанию).
Результат str, аргумент вычисляется один раз. До 4096 байт UTF-8 во входе,
пустая строка допустима. Разрешены ASCII U+0000…007F, русские буквы
U+0410…044F и U+0401/U+0451, а также следующие 86 эмодзи-последовательностей:

😀 😃 😄 😁 😆 😅 😂 🤣 😊 🙂 🙃 😉 😍 🥰 😘 😎 🤔 😢 😭 😡 😴 👍 👎 🙏 👋 👏 💪 🔥 🎉 ✅ ❌ ⚠ ⚠️ ❤️ ❤ ♥ ♥️ ⭐ 🚀 🐍 🐶 🐱 🍎 🍕 ☕ 💡 💻 👩 👨 🧑 👩‍💻 👨‍💻 🧑‍💻 👍🏻 👍🏼 👍🏽 👍🏾 👍🏿 🇷🇺 🇺🇸 🇨🇳 🇩🇪 1️⃣ 1⃣ #️⃣ #⃣ *️⃣ *⃣ 0️⃣ 0⃣ 2️⃣ 2⃣ 3️⃣ 3⃣ 4️⃣ 4⃣ 5️⃣ 5⃣ 6️⃣ 6⃣ 7️⃣ 7⃣ 8️⃣ 8⃣ 9️⃣ 9⃣

Точный выбор самого длинного токена при совпадении. Разрешённый обычный текст
не изменяется. Неперечисленные символы и эмодзи, другие флаги, неполные
последовательности, отдельные ZWJ/вариационные селекторы/модификаторы тона
не поддерживаются: ValueError с координатой исходника. Это не полный словарь
Unicode или универсальный детектор. Без других языков, delimiters, version,
handle_version, emojize и иных API; без Python runtime. Английские имена
проверены по emoji 2.16.0, лицензия BSD сохранена в native/emoji.rs, лицензия
исходных Unicode-данных в native/UNICODE-LICENSE.txt. Проверены CPython
3.12.16 и Rust 1.96 на Linux x86_64; Windows не проверялся.

## chardet: ограниченные проекции детектора ASCII

```python
from chardet import detect
print(detect(b"Hello, world!")["encoding"])  # ascii
print(detect(b"Hello, world!")["confidence"])  # 1.0
print(detect(b"Hello, world!")["mime_type"])  # text/plain
```

Явный import chardet или from chardet import detect (алиасы допустимы).
Поддерживаются только непосредственные проекции `detect(bytes)["encoding"]`,
`detect(bytes)["confidence"]`, `detect(bytes)["mime_type"]`, один позиционный
bytes, без опций. Ключ должен быть литералом; результаты соответственно
str, float, str. Аргумент вычисляется один раз на каждую проекцию.
Объект dict, его сохранение, другие API и определение `language` не
поддерживаются (язык в chardet 7.7.0 зависит от текста даже для ASCII).
Вход 1…4096 байт: печатные ASCII 0x20…0x7E, TAB, LF, CR, без знаков
`+`, `~`, `<`, `#` (escape/markup). Исключены начальные ASCII
сигнатуры `GIF87a`, `GIF89a`, `8BPS`, `qoif`, `BM`, `ID3`, `MThd`,
`OggS`, `fLaC`, `BZh`, `%PDF-`, `ARROW1`, `PAR1`, `dex`+LF, `MZ`,
`wOFF`, `wOF2`, `OTTO`, `RIFF`, `FORM`, и `ustar ` на смещении 257.
Для всех допустимых данных результаты `ascii`, `1.0`, `text/plain`
соответствуют детерминированной ASCII-ветви chardet 7.7.0.
Это не общий детектор: непустой ASCII вне указанной грамматики,
не-ASCII, пустой вход, BOM, escape, markup и двоичные данные не поддерживаются.
Нарушение условий приводит к ValueError с координатой исходника,
а не точной диагностикой CPython. Нет Python runtime.
Проверены CPython 3.12.16 и Rust 1.96 на Linux x86_64 с официальным
chardet 7.7.0 wheel только для эталонной проверки; Windows не проверялся.

## charset-normalizer: ограниченное распознавание ASCII и UTF-8

```python
from charset_normalizer import from_bytes
print(from_bytes(b"Hello, world!").best().encoding)  # ascii
print(from_bytes(b"\xef\xbb\xbfhello").best().encoding)  # utf_8
print(from_bytes(b"\xd0\xbc\xd0\xb8\xd1\x80").best().encoding)  # utf_8
```

Явный import charset_normalizer или from charset_normalizer import from_bytes
(алиасы допустимы). Только непосредственное выражение
`from_bytes(bytes).best().encoding`, один позиционный аргумент bytes,
без параметров и других API. Результат str, не объект CharsetMatches.
Максимум 2560 входных байт, строго UTF-8, разрешён ровно один начальный
UTF-8 BOM EF BB BF. Пустой ввод или один BOM даёт `utf_8`.
Далее содержимое либо ASCII буквы/цифры, либо русские строчные буквы
U+0430…044F и U+0451 (без смешивания письменностей и цифр в кириллическом
варианте). В обоих вариантах разрешены пробел, TAB, CR, LF и ASCII
знаки `,:;-.!?`. Русские токены между пробельными символами не длиннее
23 Unicode символов; ASCII регистронезависимые подстроки `coding` и
`charset` отклоняются. Количество `. ! ?` строго меньше 30% числа
печатных символов (TAB/CR/LF не учитываются; если печатных нет, этот
порог не применяется). Непустой ASCII без BOM → `ascii`; остальные
допустимые входы → `utf_8`. Это ограниченная ветвь приоритетного
распознавания текста без хаоса в charset-normalizer 3.5.3, а не
реализация детектора произвольных кодировок; корректный UTF-8 вне
грамматики также отклоняется. Неподдерживаемые входы явно дают
ValueError с координатой исходника (не точная диагностика CPython).
Без Python runtime. Проверены CPython 3.12.16 и Rust 1.96 на Linux x86_64,
установленный charset-normalizer 3.5.3; Windows не проверялся.

## idna: ограниченное кодирование доменных имён IDNA2008

```python
import idna
print(idna.encode("bücher.de"))  # b'xn--bcher-kva.de'
print(idna.decode(b"XN--BCHER-KVA.DE"))  # bücher.de
print(idna.encode("москва.рф", uts46=False))
```

Явный import idna или from idna import encode/decode (алиасы допустимы).
encode принимает str и возвращает bytes; decode принимает str или ASCII
bytes и возвращает str. Ровно один позиционный аргумент, необязательный
литеральный keyword uts46=False, без других параметров. Вход не более
4096 UTF-8 байт; разделитель только ASCII точка, одна конечная точка
допустима. Метка 1…63 кодированных байт, имя до 253 кодированных байт
(254 при конечной точке). ASCII LDH сохраняет регистр при encode,
decode приводит ASCII метки к нижнему регистру. Для Unicode меток
допустимы ASCII lowercase/цифры/дефис и заранее ограниченные PVALID
буквы U+00DF…00F6, U+00F8…00FF, U+0430…044F, U+0451; не все IDNA2008.
Без начального/конечного дефиса и пары дефисов на позициях 3–4,
кроме корректных A-label xn--. Нативный RFC3492 Punycode, A-label
проверяется декодированием и каноническим повторным кодированием;
encode сохраняет регистр уже готового допустимого A-label, decode
возвращает Unicode. Нет Unicode uppercase, иных письменностей,
combining/context/bidi, нормализации, UTS46, альтернативных точек,
других API или сети. Неподдерживаемые и ошибочные входы явно дают
IDNAError с координатой исходника (без точного класса/текста CPython).
Без Python runtime. Linux x86_64 CPython 3.12.16 и Rust 1.96 проверены;
Windows не проверялся. Эталон официальный pure wheel idna 3.22,
SHA256 31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4,
без установки; тесту нужен проверенный wheel через --reference.

## yarl: ограниченный локальный разбор ASCII HTTP(S) URL

```python
from yarl import URL
u = URL("https://example.test/a%20b?x=one&x=two+words")
print(u.path, u.query["x"], u.query.getall("x"))
# /a b one ['one', 'two words']
```

Явный import yarl или from yarl import URL (алиасы допустимы).
Один позиционный str, без kwargs. Только URL из 1…4096 печатных ASCII
байт, без сырых пробелов, lowercase http:// или https:// и простое
DNS-имя хоста из 1…253 байт: метки 1…63 букв/цифр/дефисов,
без начального/конечного дефиса, с хотя бы одной ASCII буквой в имени.
Без порта, IP-адреса, userinfo, trailing dot или фрагмента.
Путь и query: unreserved/subdelims/:@/, также ? только в query;
валидные %HH декодируются только в печатный ASCII 0x20…0x7e.
Dot-сегменты (включая после декодирования) запрещены, без нормализации;
нет malformed escapes или Unicode/контрольных символов. Пустой путь
возвращает '/', плюс в пути остаётся плюсом. Query делится по &, пустые
поля пропускаются, первое = отделяет ключ/значение, отсутствующее
значение — пустая строка; + становится пробелом, %HH декодируется
один раз. Повторные ключи и порядок сохранены, регистр учитывается.
Поддерживаются URL.path (str), URL.query (readonly Query), именованные
объекты и алиасы, bool(URL) true; Query len/truth (число пар), строковая
индексация первого значения и ровно один позиционный getall(str),
новый read-only список str с форматированием, len/truth, индексами
(включая отрицательные), сравнением ==/!= с таким же типом.
Ключ поиска не длиннее 4096 UTF-8 байт, отсутствующий ключ — KeyError
с координатой исходника без точного Python repr. Неподдерживаемые URL
дают runtime subset diagnostic. Нет default, мутации, итерации,
slicing, identity/membership, сравнения/форматирования всего URL/query
или других API. Не универсальный URL-парсер, без сети и Python runtime.
Эталон: установленный yarl 1.25.1, CPython 3.12.16; Rust 1.96 на Linux
x86_64, Windows не проверялся.
`python3 tests/yarl_conformance.py` проверяет установленную версию и
сравнивает искусственные данные, не устанавливая пакеты.

## multidict: ограниченное чтение повторяющихся ключей str → int

```python
from multidict import MultiDict
m = MultiDict([("color", 7), ("Color", 9), ("color", 8)])
print(m.getall("color"), len(m))  # [7, 8] 3
```

Явный import multidict или from multidict import MultiDict, допустимые
псевдонимы. Пустой конструктор или один позиционный inline list/tuple
из 0…4096 inline list/tuple пар ровно из двух элементов str → int,
без распаковки. Элементы и пары вычисляются слева направо, повторные
ключи и порядок сохраняются, как и регистр. Значения — exact nonbool
int, signed i128. Каждый ключ (включая поиск) не более 4096 байт UTF-8;
Unicode-скаляры и NUL допустимы. Нативный Rc<Vec<(String,i128)>>
хранит пары, getall(key) требует ровно один позиционный str и находит
все совпадающие ключи; создаётся новый list[int] при каждом вызове.
Возвращённые списки допускают уже поддерживаемые операции list[int].
При отсутствии ключа — KeyError с координатой исходника без точного
Python repr. Поддерживаются именованный объект или непосредственный
конструктор, алиасы/перепривязка, len (число пар, не уникальных ключей)
и bool/truth. Не поддерживаются default в getall, изменение объекта,
индексация MultiDict, итерация объекта, kwargs, dict-конструктор,
форматирование/сравнение/identity/membership или другие API.
Нет Python runtime. Эталон: официальный pure Python multidict 7.3.0
wheel SHA256 `d1d864bdcc5bc0e1cbd1d0c2a4ade7ce7e5474955440a60fb1fd6d0196657fdb`, CPython 3.12.16; Rust 1.96 на Linux x86_64,
Windows не проверялся.
`python3 tests/multidict_conformance.py --reference-wheel /path/to/multidict-7.3.0-py3-none-any.whl`
проверяет хеш и использует wheel через PYTHONPATH только для эталона,
без установки.

## frozendict: ограниченное чтение неизменяемого словаря str → int

```python
from frozendict import frozendict
m = frozendict({"north": 1})
print(m.get("north", 0), m.get("south", -1), len(m))  # 1 -1 1
```

Явный import frozendict или from frozendict import frozendict, допустимые
псевдонимы. Создание пустого словаря без аргументов или один
позиционный inline dict из 0…4096 вычисляемых пар str → int.
Ключи и значения вычисляются слева направо, повторный ключ
перезаписывается. Значения — exact nonbool int, signed i128. Каждый
ключ (включая перезаписанные пары и поиск) не более 4096 байт UTF-8.
Unicode-скаляры и NUL допустимы. Метод `get(key, default)` требует ровно
два позиционных аргумента str/int; значение по умолчанию вычисляется
даже при наличии ключа. Отсутствие ключа возвращает заданный int.
Вызов get без явного default отклоняется при преобразовании: результат
None в этом этапе не типизирован. Поддерживаются именованный словарь
или непосредственный конструктор, неизменяемые алиасы (Rc<HashMap>),
str-индексация, len и bool/truth. Отсутствие ключа при индексации —
KeyError с координатой исходника без точного Python repr. Нет общей
поддержки dict, kwargs, распаковки, итерации и порядка, object
formatting/repr, сравнения, membership, identity, изменения,
хеширования или других API. Нет Python runtime.
Эталон: официальный frozendict 2.5.1 pure Python wheel SHA256
`b6e602e286b912beca1e12615f50eda6c74646b440c8cfde34221adee6c98c5e`, CPython 3.12.16; Rust 1.96 на Linux x86_64,
Windows не проверялся.
`python3 tests/multidict_conformance.py --reference-wheel /path/to/multidict-7.3.0-py3-none-any.whl
python3 tests/frozendict_conformance.py --reference-wheel /path/to/frozendict-2.5.1-py3-none-any.whl`
проверяет хеш и использует wheel через PYTHONPATH только для эталона,
без установки.

## rpds: ограниченное неизменяемое HashTrieMap str → int (rpds-py 2026.9.1)

~~~python
from rpds import HashTrieMap
m = HashTrieMap({"north": 1})
n = m.insert("north", 2).insert("south", 3)
print(m["north"], n["north"], len(n))  # 1 2 2
~~~

Явный import rpds или from rpds import HashTrieMap, допустимые псевдонимы.
Создание без аргументов или один позиционный inline dict из 0…4096
вычисляемых пар str → exact nonbool signed i128. Ключ и значение каждой
пары вычисляются один раз слева направо, повторный ключ перезаписывается.
Каждый ключ (в том числе перезаписанный и искомый) не более 4096 байт
UTF-8; допустимы Unicode-скаляры и NUL. Метод `insert(key, value)`
принимает два позиционных аргумента str/int и возвращает неизменяемый
снимок; старые объекты и алиасы сохраняются. Допустимы именованные
переменные и цепочки непосредственного конструктора и insert.
Подложка Rc<HashMap> с копированием при обновлении, а не реализация HAMT;
структурная эффективность оригинала не заявляется. Замена существующего
ключа допустима при 4096 записях, добавление 4097-го уникального ключа
отклоняется во время выполнения (ограничение подмножества).

Индексация str, len, bool/truth; отсутствующий ключ вызывает диагностику
KeyError с координатой исходника, точный Python repr исключения не
заявляется. Нет kwargs, динамического отображения в конструкторе,
распаковок, итерации и порядка, object repr/formatting, сравнения,
membership, identity, изменений самого объекта, get/remove/update,
хеширования и иных API. Нет Python runtime или сторонних crate.

Эталон: официальный Linux x86_64 CPython 3.12
[rpds-py 2026.9.1](https://pypi.org/project/rpds-py/2026.9.1/),
`rpds_py-2026.9.1-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`,
SHA-256 `addeda51556dac7c1a2f14cda62db8b621cd12afba3091d03a96c72932387eab`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен.

## immutables: ограниченное неизменяемое отображение str → int

```python
from immutables import Map
m = Map({"north": 1})
n = m.set("north", 2).set("south", 3)
print(m["north"], n["north"], len(n))  # 1 2 2
```

Явный import immutables или from immutables import Map, допустимые
псевдонимы. Создание пустого отображения без аргументов или один
позиционный inline dict из 0…4096 вычисляемых пар str → int. Ключи и
значения вычисляются слева направо, повторный ключ перезаписывается.
Значения — exact nonbool int, signed i128. Каждый ключ (включая
перезаписанные пары и поиск) не более 4096 байт UTF-8. Unicode-скаляры
и NUL допустимы. `set(key, value)` — два позиционных аргумента str/int.
Поддерживаются именованный объект или цепочка непосредственного
конструктора и set; метод возвращает новое неизменяемое отображение,
сохраняя прежний объект и его алиасы. Подложка — Rc<HashMap>,
обновление копирует словарь (не HAMT). Замена существующего ключа
допустима при полной ёмкости; вставка 4097-го уникального ключа
отклоняется во время выполнения (ограничение подмножества). Индексация
str, len и bool/truth; отсутствие ключа — KeyError с координатой
исходника, без точного Python repr. Нет общей поддержки dict, kwargs,
распаковки, итерации и порядка, object formatting/repr, сравнения,
membership, identity, изменения, хеширования и иных API. Нет Python runtime.
Эталон: официальный Linux x86_64 CPython 3.12 wheel immutables 0.21
SHA256
`dad7c0c74b285cc0e555ec0e97acbdc6f1862fcd16b99abd612df3243732e741`,
CPython 3.12.16; Rust 1.96 на Linux x86_64, Windows не проверялся.
`python3 tests/multidict_conformance.py --reference-wheel /path/to/multidict-7.3.0-py3-none-any.whl
python3 tests/frozendict_conformance.py --reference-wheel /path/to/frozendict-2.5.1-py3-none-any.whl
python3 tests/immutables_conformance.py --reference-wheel /path/to/immutables-0.21-cp312-cp312-manylinux_2_5_x86_64.manylinux1_x86_64.manylinux_2_17_x86_64.manylinux2014_x86_64.whl`
проверяет хеш, распаковывает wheel во временный каталог только эталона
(без установки; C extension проверяется только у CPython).

## bidict: ограниченное двустороннее отображение str → str

```python
from bidict import bidict
m = bidict({"north": "N", "south": "S"})
inv = m.inverse
print(inv["N"], inv.inverse["south"], len(inv))  # north S 2
```

Явный import bidict или from bidict import bidict с допустимыми
псевдонимами. Создание пустого отображения без аргументов или один
позиционный inline dict из 0…4096 пар вычисляемых str. Ключ и значение
каждой пары вычисляются слева направо, повторный ключ заменяет его
значение до проверки уникальности значений. Два согласованных HashMap
хранятся совместно через Rc; .inverse меняет направление чтения,
повторная .inverse возвращает исходное направление. Порядок обхода не
предоставляется. Алиасы разделяют неизменяемые данные, поддерживаются
индекс str в обоих направлениях, len и bool/truth. Максимум 4096 байт
UTF-8 для каждого входного ключа, значения и индекса, включая
перезаписанные пары; Unicode-скаляры и NUL допустимы. Ограничение
размера inline dict проверяется при переводе, строк — при выполнении.
Повторные значения после перезаписи ключей дают ValueDuplicationError,
отсутствующий ключ — KeyError; диагностируется координата исходника,
без точного Python repr. Нет общей поддержки dict, kwargs/распаковки,
итерации, сравнения, membership, identity, вывода объекта, изменения
или иных API. Нет Python runtime.
Эталон: официальный wheel bidict 0.24.1 SHA256
`fd3eaa737917d8a14f4baa391670c433c4e3f6f5fd2cd99d4bf436437f432364`,
CPython 3.12.16; Rust 1.96 на Linux x86_64, Windows не проверялся.
`python3 tests/bidict_conformance.py --reference-wheel /path/to/bidict-0.24.1-py3-none-any.whl`
использует проверенный wheel в PYTHONPATH только эталона (без установки).

## frozenlist: ограниченный FrozenList[int]

~~~python
from frozenlist import FrozenList
values = [1, 2]
items = FrozenList(values)
items.append(3)
alias = items
alias.freeze()
print(items.frozen, len(items), items[-1])  # True 3 3
# items.append(4)  # RuntimeError: Cannot modify frozen list.
~~~

`FrozenList()` или один позиционный аргумент/`items=`: inline list/tuple
из выражений точного int (signed i128, не bool) или именованный `list[int]`.
В конструкторе 0–4096 элементов, каждый вычисляется один раз слева направо.
При чтении исходного именованного списка создаётся независимая копия;
присваивание уже созданного FrozenList разделяет объект и флаг заморозки.

Для именованного объекта или непосредственного вызова конструктора
поддержаны `freeze()` без аргументов (идемпотентен) и `append(int)` с одним
позиционным аргументом. Оба возвращают None. Аргумент append вычисляется
до проверки флага; замороженный объект отклоняет запись с
`RuntimeError: Cannot modify frozen list.`. Максимальная длина — 4096,
превышение явно диагностируется (приоритет ошибки заморозки). Есть свойство
`.frozen`, len/truth, индекс целого i128 (отрицательный индекс учитывает
длину; вне диапазона индексного размера Linux x86_64 — отдельная ошибка
как у CPython), точная строка `<FrozenList(frozen=True, [1, 2])>` / False,
str и обычная интерполяция. Псевдонимы импортов — публичные ASCII-имена,
без переопределения встроенных или специальных имён. Иные методы,
запись/удаление элементов и атрибутов, сравнение/identity/membership,
итерация, срезы, хеширование, произвольные типы и аргументы, вызов метода
на произвольном выражении и другие API не поддержаны.

Эталон: официальный pure-Python wheel frozenlist 1.8.0, SHA-256
`0c18a16eab41e82c295618a77502e17b195883241c563b00f0aa5106fc4eaa0d`.
Независимый Rust, эталон только для синтетической проверки CPython 3.12.16;
Linux x86_64 проверен, Windows и скомпилированный C-extension не проверены.

## sortedcontainers: ограниченный SortedList[int]

```python
from sortedcontainers import SortedList
s = SortedList([5, 1, 1])
alias = s
alias.add(3)
print(s, s.bisect_left(3), s[-1])  # SortedList([1, 1, 3, 5]) 2 5
```

Явный import sortedcontainers или from sortedcontainers import SortedList,
с допустимыми псевдонимами. Создание пустого списка без аргументов,
либо один inline list/tuple из 0…4096 вычисляемых целых signed i128 (без
bool) позиционно или iterable=. Элементы вычисляются слева направо и
сортируются в Rust Vec; Rc/RefCell сохраняет общий объект у алиасов.
У именованного объекта или непосредственного конструктора поддержаны
add(value) и bisect_left(value) с одним целым int (позиционно или value=).
add вставляет после равных значений и возвращает None; bisect_left
вычисляет количество строго меньших элементов, то есть левую границу
дубликатов, не изменяя список. Длина не превышает 4096 элементов:
слишком большой inline-конструктор отклоняется при переводе, попытка
вставить 4097-й элемент — при выполнении с координатой исходника
(ограничение подмножества, не ошибка оригинальной библиотеки).
Поддержаны len, bool/truth, индекс int (включая отрицательный),
print/str/обычная интерполяция с представлением SortedList([...]).
Выход за границы индекса — IndexError: list index out of range.
Двоичный поиск в отсортированном массиве выполняется через partition_point,
вставка перемещает элементы массива; это не порт блочной структуры Python.
Нет ключа сортировки, непустого общего итератора/именованной коллекции
конструктора, срезов, итерации над объектом, membership, сравнения/identity,
изменения по индексу, удаления, других методов или иных API. Нет Python
runtime. Эталон: официальный wheel sortedcontainers 2.4.0 SHA256
`a163dcaede0f1c021485e957a39245190e74249897e2ae4b2aa38595db237ee0`,
CPython 3.12.16; Rust 1.96 на Linux x86_64, Windows не проверялся.
`python3 tests/sortedcontainers_conformance.py --reference-wheel /path/to/sortedcontainers-2.4.0-py2.py3-none-any.whl`
использует проверенный wheel в PYTHONPATH только эталона (без установки).

## cachetools: ограниченный LRUCache[str, int]

```python
from cachetools import LRUCache
c = LRUCache(maxsize=2)
c["a"] = 1
c["b"] = 2
print(c["a"])
c["c"] = 3
print("b" in c, len(c), c.currsize)  # False 2 2
```

Явный import cachetools или from cachetools import LRUCache, с допустимыми
псевдонимами. Конструктор принимает ровно один вычисляемый int/i128 (не
bool) позиционно или maxsize=. Допустимая ёмкость 0…4096 элементов;
прочие размеры диагностируются при выполнении (граница подмножества).
Ключ — вычисляемая Unicode str до 4096 байт UTF-8 (включая пустую строку
и NUL), значение — signed i128 int, не bool. Хранение в общей для алиасов
мутабельной Rust-структуре с HashMap и отдельным порядком недавности.
Поддержаны отдельное присваивание c[key] = value, чтение c[key], одиночное
del c[key], str in/not in c (без цепочек сравнений), len, bool/truth,
maxsize/currsize и clear() на именованном кэше. При присваивании сначала
вычисляется значение, потом получатель и ключ. Чтение существующего
ключа и запись обновляют его недавность; проверка membership, длины и
свойств — нет. Новый ключ при полной ёмкости вытесняет наименее недавно
использованный. Ноль допускает создание, но вставка даёт ValueError:
value too large. Отсутствующий ключ при чтении или удалении — KeyError
с координатой исходника (без точного Python repr ключа). Ссылки-алиасы
видят одни изменения; повторный конструктор создаёт независимый кэш.
Нет общего словаря, итерации над кэшем, repr/str, сравнения/identity,
срезов, дополнительных методов (get, pop, update и т. п.), getsizeof,
изменения свойств, чужих типов, цепочечных/расширенных присваиваний
элементам или иных API cachetools. Нет Python runtime.
Эталон: официальный wheel cachetools 8.0.5 SHA256
`bfde872a3964b249d4d8ff61a426010e44b2fa95c1984685831f84ceb678dca6`,
CPython 3.12.16; Rust 1.96 на Linux x86_64, Windows не проверялся.
`python3 tests/cachetools_conformance.py --reference-wheel /path/to/cachetools-8.0.5-py3-none-any.whl`
использует проверенный wheel в PYTHONPATH только эталона (без установки).

## toolz: разбиение на кортежи целых чисел

```python
from toolz import partition_all
for group in partition_all(2, [1, 2, 3, 4, 5]):
    print(group, group[-1])
# (1, 2) 2
# (3, 4) 4
# (5,) 5
```

Только непосредственный `for name in partition_all(n, seq)` с простым
именем, `import toolz` и `from toolz import partition_all`, в том числе
разрешённые псевдонимы. Два позиционных аргумента: первый — вычисляемый
int/i128 (не bool), второй — непосредственно записанный list/tuple из
0…4096 вычисляемых целых элементов (signed i128, не bool). Размер
вычисляется первым, затем элементы по порядку, даже если размер нулевой,
отрицательный или превысит предел. Размер в диапазоне платформенного
знакового индекса (`isize`) не больше 0 даёт пустой результат; за границей
индексного диапазона — OverflowError; размер больше 4096 явно отклоняется
(граница подмножества). Последняя группа может быть короче n.
Ленивый Rust-итератор владеет исходным вектором. Группы представлены
отдельным неизменяемым типом кортежей `int`, не списком: поддерживаются
print, str, простая f-строка, len, truth, чтение по вычисляемому целому
индексу (включая отрицательный; IndexError на неверном), ==/!= между
группами, присваивания и непосредственный for по сохранённой группе.
Каждая группа независима; приняты прежние правила привязки имён,
`break`, `continue` и вложенных циклов. Нет общих tuple, изменений,
срезов/распаковки, порядка/identity кортежей, именованного источника,
произвольных итераторов, сохранённого объекта итератора, kwargs,
`for/else` или других API toolz. Никакого Python runtime.
Эталон: официальный wheel toolz 1.2.0, SHA256
`890f820b1cb8152785aaf9386d8707770110809035800985ca65cb24ce1120ef`,
CPython 3.12.16; Rust 1.96 на Linux x86_64, Windows не проверялся.
`python3 tests/toolz_conformance.py --reference-wheel /path/to/toolz-1.2.0-py3-none-any.whl`
загружает проверенный wheel только через PYTHONPATH эталона (без установки).

## pyrsistent: неизменяемые векторы целых

~~~python
from pyrsistent import pvector
old = pvector([1, 2])
new = old.append(3)
print(old, new)  # pvector([1, 2]) pvector([1, 2, 3])
print(new[-1], len(new), bool(new))
~~~

`pvector()` или один позиционный inline-список/кортеж из 0–4096
выражений точного типа int/i128 (без bool). Только позиционный
`append(int)`: возвращает новый неизменяемый вектор, исходное значение
и его алиасы сохраняются. Порядок элементов и вычисление аргументов
слева направо один раз; поддержаны переменные, повторный append и цепочки.
Реализация хранит Rc<Vec<i128>>, а append копирует ограниченный вектор;
это семантика значения, а не утверждение о структуре или асимптотике
оригинального persistent radix tree. Допустимы len, truth, индексы
целых (включая отрицательные), вывод/str/простая интерполяция.
Неверный индекс — IndexError (нормализованный индекс как в pure Python
эталоне); рост свыше 4096 элементов отклоняется явно. Именованные
исходные списки, распаковка, другие типы, kwargs, срезы, сравнение,
membership, итерация, мутация, прочие методы/типы и API не поддержаны.

Эталон: официальное чистое колесо pyrsistent 0.20.0
`pyrsistent-0.20.0-py3-none-any.whl`, SHA-256
`c55acc4733aad6560a7f5f818466631f07efc001fd023f34a6c203f8b6df0f0b`,
только синтетические проверки CPython 3.12.16; C-расширение отдельно
не проверялось. Нативный Rust реализован независимо, Python при запуске
бинарника не требуется. Linux x86_64 проверен; Windows нет.

## munch: непосредственный доступ к полю Munch

~~~python
from munch import Munch
print(Munch({"first": 1, "second": 2, "first": 3}).first)  # 3
~~~

Разрешён только непосредственный `Munch({...}).field`: один
позиционный inline словарь из 0–4096 явно перечисленных пар.
Все ключи — строковые литералы, публичные ASCII-имена длиной
1–64 байта (`[A-Za-z][A-Za-z0-9_]{0,63}`), не ключевые слова и не
имена методов dict или Munch (clear, copy, fromDict, fromJSON,
fromkeys, get, items, keys, pop, popitem, setdefault, toDict,
toJSON, update, values; также исключены необязательные fromYAML
и toYAML). Значения — выражения non-bool int в пределах signed i128.
Все значения вычисляются один раз слева направо, включая невыбранные
и перезаписанные; последняя пара с выбранным ключом определяет
результат. При отсутствующем допустимом поле Rust после вычисления
всех значений завершает программу с диагностикой AttributeError:
имя поля. Компилятор статически разрешает поле, Rust выполняет
нативную проекцию вычисленных значений без объекта Python.
Поддерживаются обычные импорты и публичные ASCII-псевдонимы.
Динамические ключи, коллизии с методами, приватные/недопустимые
имена, распаковка **, kwargs, хранение/изменение Munch, вложенные
словари и другие API отклоняются явно; это не реализация общего
класса munch.Munch. Не поддерживается перехват исключений.

Официальное чистое колесо munch 4.0.0, SHA-256
`71033c45db9fb677a0b7eb517a4ce70ae09258490e419b0e7f00d1e386ecb1b4`,
использовано только в синтетических эталонных проверках CPython
3.12.16; независимый Rust, без кода/данных пакета и Python runtime.
Linux x86_64 проверен; Windows нет.

## addict: непосредственный доступ к существующему полю Dict

~~~python
from addict import Dict
print(Dict({"first": 1, "second": 2, "first": 3}).first)  # 3
~~~

Разрешён только непосредственный `Dict({...}).field`: один
позиционный inline словарь из 1–4096 явно перечисленных пар.
Все ключи — строковые литералы, публичные ASCII-имена длиной
1–64 байта (`[A-Za-z][A-Za-z0-9_]{0,63}`), не ключевые слова и не
имена методов dict или Dict (clear, copy, deepcopy, freeze, fromkeys,
get, items, keys, pop, popitem, setdefault, to_dict, unfreeze, update,
values). Значения — выражения non-bool int в пределах signed i128.
Поле должно присутствовать в буквальном отображении. Все значения
вычисляются один раз слева направо, включая невыбранные и
перезаписанные; последняя пара с выбранным ключом определяет
результат. Компилятор статически разрешает поле, Rust выполняет
нативную проекцию вычисленных значений без объекта Python.
Поддерживаются обычные импорты и публичные ASCII-псевдонимы.
Динамические и отсутствующие ключи, autovivification, коллизии
с методами, приватные/недопустимые имена, распаковка **,
kwargs, хранение/изменение Dict, вложенные словари и другие API
отклоняются явно; это не реализация общего класса addict.Dict.

Официальное чистое колесо addict 2.4.0, SHA-256
`249bb56bbfd3cdc2a004ea0ff4c2b6ddc84d53bc2194761636eb314d5cfa5dfc`,
использовано только в синтетических эталонных проверках CPython
3.12.16; независимый Rust, без кода/данных пакета и Python runtime.
Linux x86_64 проверен; Windows нет.

## pendulum: непосредственное сложение календарной даты с днями

~~~python
from pendulum import date
print(date(2024, 2, 28).add(days=2).isoformat())  # 2024-03-01
print(date(2000, 3, 1).add(days=-1).isoformat())  # 2000-02-29
~~~

Поддерживается строго непосредственная цепочка `date(year, month, day).add(days=n).isoformat()`:
три позиционных выражения int, ровно один именованный аргумент days,
свободная от аргументов isoformat(). Все четыре выражения имеют тип int
(не bool) и находятся в диапазоне signed i128. Три исходных аргумента
вычисляются один раз слева направо, конструктор проверяется до вычисления
days. Дата по григорианскому календарю (годы 0001–9999); результат —
строка YYYY-MM-DD. Нулевое, положительное и отрицательное число дней,
переходы между месяцами/годами/високосными датами и ошибки переполнения
реализованы в Rust. Диагностика соответствует CPython 3.12.16 Linux x86_64
(32-битный C int и 64-битный C long) в указанном подмножестве.
Хранение Date, другие варианты конструктора, аргументы/методы, типы,
форматы, часовые зоны и DST не поддерживаются. Для выполнения
сгенерированного Rust Python и tzdata не нужны.

Эталонные синтетические проверки используют официальные чистые колёса
pendulum 3.3.0 SHA-256 `3a89816a1aaa6f068fe17f30ddd6c5d9a4a8dad62f8612da28c29a8810773fd4`,
python-dateutil 2.9.0.post0 `a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427`,
six 1.17.0 `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`,
tzdata 2026.2 `bbe9af844f658da81a5f95019480da3a89415801f6cc966806612cc7169bffe7`.
Linux x86_64 проверен; Windows нет.

## dateparser: непосредственное форматирование абсолютной даты

~~~python
from dateparser import parse
print(parse("2024-01-02", languages=["en"]).isoformat())  # 2024-01-02T00:00:00
print(parse("2000-02-29", languages=["en"]).isoformat())  # 2000-02-29T00:00:00
~~~

Поддерживается только `parse(str, languages=['en']).isoformat()`:
одна позиционная строка и один именованный параметр languages
со строго литеральным списком из одной строки en, без аргументов
у isoformat(). Валидная календарная дата точной ASCII-грамматики
YYYY-MM-DD, годы 0001–9999, григорианская проверка високосных лет
и дней месяца; результат — строка ISO без часового пояса,
с временем 00:00:00. Строковое выражение вычисляется один раз.
Невалидная дата или другая грамматика явно отклоняется в Rust;
например, эвристическое распознавание 2024-13-01 из dateparser
не входит в подмножество. Не поддерживаются None, другие языки,
иные настройки, относительные даты, хранение datetime и иные API.
Ни системные часы, ни локаль, ни Python runtime или внешние данные
в сгенерированном Rust не используются.

Эталонные синтетические проверки: CPython 3.12.16 Linux x86_64,
dateparser 1.5.1, python-dateutil 2.9.0.post0, six 1.17.0, pytz 2026.6,
tzdata 2026.6, regex 2026.1.15 (CPython 3.12 manylinux x86_64)
и tzlocal 5.3.1, SHA-256 всех семи официальных колёс закреплены
в tests/dateparser_conformance.py. Только эталонная сторона
использует эти колёса без установки; Windows не проверен.

## isodate: непосредственное форматирование полной даты

~~~python
from isodate import parse_date
print(parse_date("2024-02-29").isoformat())  # 2024-02-29
print(parse_date("2024-00-31").isoformat())  # 2024-01-31
~~~

Поддерживается только непосредственное `parse_date(str).isoformat()`:
одна позиционная строка, без других аргументов у обоих вызовов.
Точная ASCII-грамматика YYYY-MM-DD, григорианская дата 0001–9999,
с проверкой високосного года и границ дней месяца.
В соответствии с isodate 0.7.2 числовой месяц 00 использует месяц
по умолчанию (январь); остальные допустимые месяцы 01–12.
Строка вычисляется один раз; проверка и форматирование выполняются
в Rust, включая диагностические ошибки календаря. Иные форматы
(сокращённые, базовые, порядковые и недельные даты, знаки,
пробелы), параметры yeardigits/expanded/defaultmonth/defaultday,
хранимые date-объекты и другие API не поддерживаются.
Для иных строк явная ошибка ограничения подмножества.
Ни Python runtime, ни внешние данные в сгенерированном Rust не нужны.

Проверки использовали CPython 3.12.16 и официальное чистое колесо
isodate 0.7.2 SHA-256 `28009937d8031054830160fce6d409ed342816b543597cece116d966c6d99e15`.
Колесо используется только в эталонных синтетических тестах;
Linux x86_64 проверен, Windows нет.

## arrow: непосредственное форматирование UTC timestamp

~~~python
from arrow import get
print(get("2024-02-29T24:00:00Z").isoformat())  # 2024-03-01T00:00:00+00:00
print(get("2024-02-29T12:23:34.1+00:00").isoformat())  # 2024-02-29T12:23:34.100000+00:00
~~~

Поддерживается только непосредственное `get(str).isoformat()`:
один позиционный str, без других аргументов у обоих вызовов.
Точная ASCII-грамматика: YYYY-MM-DDTHH:MM:SS, необязательная точка
и 1–6 цифр дробной части секунд, затем строго `Z` или `+00:00`.
Григорианская дата 0001–9999, полные часы/минуты/секунды;
24:00:00 с нулевой дробной частью переносится на следующий день,
с проверкой переполнения года. Остальные часы 00–23,
минуты и секунды 00–59. Вывод всегда с суффиксом +00:00,
дробная часть отсутствует при нуле, иначе ровно шесть цифр.
Строка вычисляется один раз; проверка и форматирование выполняются
в Rust, включая диагностические ошибки календаря и времени.
Остальные форматы (включая пробел вместо T, отсутствующий UTC-маркер,
ненулевые смещения, больше шести дробных цифр), часовые зоны,
обращения к часам ОС, хранимые Arrow-объекты, иные параметры и API
не поддерживаются. Для иных строк явная ошибка ограничения подмножества.
Ни Python runtime, ни данные tzdata в сгенерированном Rust не нужны.

Проверки использовали CPython 3.12.16 и официальные чистые колёса
Arrow 1.4.0 SHA-256 `749f0769958ebdc79c173ff0b0670d59051a535fa26e8eba02953dc19eb43205`,
python-dateutil 2.9.0.post0 `a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427`,
six 1.17.0 `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`,
tzdata 2026.2 `bbe9af844f658da81a5f95019480da3a89415801f6cc966806612cc7169bffe7`.
Они используются только в эталонных синтетических тестах; Linux x86_64
проверен, Windows нет.

## iso8601: непосредственная проекция UTC timestamp

~~~python
from iso8601 import parse_date
print(parse_date("2024-02-29T12:23:34.1Z").isoformat())  # 2024-02-29T12:23:34.100000+00:00
print(parse_date("0001-01-01T00:00:00+00:00").isoformat())  # 0001-01-01T00:00:00+00:00
~~~

Только непосредственное `parse_date(str).isoformat()`, один позиционный
строковый аргумент, без других аргументов у обоих вызовов.
Точная ASCII-грамматика YYYY-MM-DDTHH:MM:SS, необязательная точка
и 1–6 цифр дробной части секунд, затем строго `Z` или `+00:00`.
Григорианская дата 0001–9999, часы 00–23, минуты и секунды 00–59.
В отличие от arrow, 24:00:00 отклоняется. Результат с суффиксом
+00:00 и ровно шестью цифрами ненулевой дробной части; при нулевой
дробной части точка и цифры отсутствуют. Строка вычисляется один раз;
нативная проверка числовых полей даёт точные сообщения ParseError
эталонной библиотеки. Предполагается стандартный контекст Decimal
CPython (изменение контекста не поддерживается).

Иные форматы, включая отсутствующий UTC-маркер, пробел вместо T,
запятую, другие смещения и больше шести дробных цифр, хранимые datetime,
иные параметры и API не поддерживаются. Для иных строк явная ошибка
ограничения подмножества. Нет доступа к системному времени, зонам,
данным tzdata и Python runtime в сгенерированном Rust.

Эталонные синтетические проверки используют CPython 3.12.16 и чистое
официальное колесо iso8601 2.1.0 SHA-256
`aac4145c4dcb66ad8b648a02830f5e2ff6c24af20f4f482689be402db2429242`.
Linux x86_64 проверен, Windows нет.

## pytz: локализация наивной даты и времени UTC

~~~python
from pytz import timezone
from datetime import datetime
print(timezone('UTC').localize(datetime(2024,2,29,1,2,3,4)).isoformat())  # 2024-02-29T01:02:03.000004+00:00
~~~

Только непосредственное `timezone('UTC').localize(datetime(...)).isoformat()`.
Передаются 3–7 позиционных целых литералов signed i32 (без bool), порядок
год, месяц, день, часы, минуты, секунды, микросекунды; недостающие поля
равны нулю. Проверка григорианской даты 0001–9999 и диапазонов времени
в порядке CPython 3.12.16; точные ValueError для недопустимых значений.
Результат с +00:00 и ровно шестью цифрами ненулевой дробной части.
Именованные аргументы, динамические числа, tzinfo/fold, is_dst, другие
зоны, сохранённые объекты, DST и прочие API не поддерживаются.
Нет системного времени, базы часовых поясов или Python runtime.
Эталон: официальный pure wheel pytz 2026.6 SHA-256
`7fed3fee8fd6bd4a2b7b75a8d56021d0624127bf69bd5691f115db929ac570b3`.
Linux x86_64 проверен; Windows нет.

## pytz_deprecation_shim: нулевое смещение UTC

~~~python
from pytz_deprecation_shim import timezone
from datetime import datetime
offset = timezone("UTC").utcoffset(datetime(2024, 2, 29))
print(offset, offset.total_seconds())  # 0:00:00 0.0
~~~

Только непосредственный вызов `timezone('UTC').utcoffset(dt)`:
литеральная строка UTC как единственный позиционный аргумент,
dt — позиционный None или прямой inline datetime.datetime(...) с полями
signed i32 literals без bool. Принимаются поля year/month/day и необязательные
hour/minute/second/microsecond, tzinfo (отсутствие, None, datetime.UTC
или datetime.timezone.utc) и fold=0/1. Позиционных числовых полей до семи,
именованные поля разрешены без дублирования. Григорианская календарная
валидация с ошибками CPython 3.12.16 и нативный неизменяемый нулевой timedelta
с отображением, str, truth, сравнением с такими же результатами, days,
seconds, microseconds и total_seconds() используют уже проверенный
Rust-адаптер UTC из zoneinfo; часовая зона не сохраняется.
Для этого вызова эталонная библиотека не выдаёт предупреждений.
Ошибочный datetime проверяется до получения смещения.
Другие зоны, DST, localize, normalize, объекты часовых зон, динамические
поля, иные параметры и API не поддерживаются. Нет базы данных зон,
системного времени и Python runtime в результате.

Эталонные синтетические проверки используют CPython 3.12.16 и чистые
официальные колёса pytz-deprecation-shim 0.1.0.post0 SHA-256
`8314c9692a636c8eb3bda879b9f119e350e93223ae83e70e80c31675a0fdc1a6`,
tzdata 2026.6 SHA-256
`0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec`.
Linux x86_64 проверен; Windows нет.

## tzdata: один встроенный ресурс UTC

~~~python
import tzdata
import importlib.resources
data = importlib.resources.files(tzdata).joinpath('zoneinfo/UTC').read_bytes()
print(len(data))  # 111
~~~

Поддерживается только эта непосредственная цепочка: один позиционный
аргумент files — явно импортированный модуль tzdata, единственный
позиционный литерал 'zoneinfo/UTC' для joinpath, затем read_bytes()
без аргументов. Допустимы обычные алиасы import tzdata, import
importlib.resources, from importlib import resources и from
importlib.resources import files. Возвращаются 111 неизменяемых
байт ресурса в обычном поддерживаемом bytes; можно хранить и
использовать этот результат.

Используется точная копия TZif из официального колеса tzdata 2026.6,
не вычисляемое вручную смещение. Нет файлового доступа, сети, загрузки
пакетов, динамического пути, хранимых объектов Traversable, иных
ресурсов или остальных API importlib.resources и tzdata.
Входной Python не выполняется; итоговый Rust не зависит от Python
или установленной tzdata.

Колесо tzdata-2026.6-py2.py3-none-any.whl SHA-256
`0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec`,
ресурс tzdata/zoneinfo/UTC SHA-256
`fddce1e648a1732ac29afd9a16151b2973cdf082e7ec0c690f7e42be6b598b93`.
[Источник](https://pypi.org/project/tzdata/2026.6/). Полные уведомления
об авторских правах и Apache 2.0 из колеса включены в
native/tzdata_utc.rs и переносятся в сгенерированный исходник.
При распространении скомпилированного бинарного файла сохраняйте
эти уведомления и полный текст лицензии рядом с ним (комментарии
могут отсутствовать в бинарном файле). Синтетическая проверка
с CPython 3.12.16 и этим колесом, Linux x86_64; Windows не проверен.

## holidays: федеральный календарь США на 2024 год

~~~python
from holidays import country_holidays
print('2024-01-01' in country_holidays('US', years=[2024]))  # True
print('2024-02-29' not in country_holidays('US', years=[2024]))  # True
print(len(country_holidays('US', years=[2024])))  # 11
~~~

Только непосредственное одиночное сравнение in/not in с корректным
григорианским литералом ASCII 2024-MM-DD слева либо непосредственный
len; справа — точный вызов country_holidays('US', years=[2024]).
Поддерживаются обычные импорты модуля и функции и их алиасы.
Нативная таблица 11 федеральных дат США проверена по официальному
колесу holidays 0.111 для всех 366 дней 2024 года. Другие годы,
страны, параметры (в том числе категории, переносы, регион и язык),
цепочки сравнений, динамические даты, имена праздников, хранимый
словарь, методы словаря и остальные API не поддерживаются.
Нет обращения к сети, календарю ОС или файловой системе в итоговом
Rust. Входной Python не выполняется; установленная holidays не нужна.

[Источник](https://pypi.org/project/holidays/0.111/): колесо
holidays-0.111-py3-none-any.whl SHA-256
`5c3efd8f343c786df333e65b38d98661d584207349ebaaa75426131067ebb504`.
Полный текст MIT и список CONTRIBUTORS из колеса включены в
native/holidays_us_2024.rs и сгенерированный исходник; при распространении
скомпилированного бинарного файла сохраняйте их рядом с ним.
Синтетическая проверка с CPython 3.12.16 и закреплёнными чистыми
колёсами holidays, python-dateutil 2.9.0.post0 и six 1.17.0, Linux
x86_64; Windows не проверен. Не является актуальным правовым календарём.

## parsedatetime: ограниченная абсолютная дата

~~~python
from parsedatetime import Calendar
from datetime import datetime
print(Calendar().parse('2024-01-02', sourceTime=datetime(2020,2,29,12,34,56))[1])  # 1
print(Calendar().parse('2024-01-02', sourceTime=datetime(2020,2,29,12,34,56))[0][0])  # 2024
print(Calendar().parse('2024-01-02', sourceTime=datetime(2020,2,29,12,34,56))[0][6])  # 5
~~~

Поддерживается только немедленное числовое извлечение
`Calendar().parse(str, sourceTime=datetime(...))[1]` (статус успешного
разбора только даты = 1) и `...[0][i]` с неизменяемым буквальным индексом
0..8: year, month, day, hour, minute, second, wday, yday, isdst.
Calendar() не принимает аргументов; sourceTime — явный непосредственный
конструктор наивного datetime: 3..6 позиционных целочисленных signed i32
литералов, без bool, keyword, tzinfo, fold и прочих параметров. Годы исходной
даты 0001..9999; поля проверяются как в CPython datetime.
Строка передаётся один раз; принимается только корректная григорианская
дата точного формата ASCII YYYY-MM-DD, год 1000..9999. Остальные строки,
включая недопустимые даты, останавливают нативную программу с явной
диагностикой границы подмножества, а не воспроизводят обращение parsedatetime
к текущему времени при ошибке.

В проверенном parsedatetime 2.6 при таком разборе year/month/day относятся к
целевой дате; hour/minute/second, wday и yday сохраняются из sourceTime;
isdst=-1. Поэтому даже для другой целевой даты wday/yday не вычисляются
от неё. Имеется нативное вычисление этих полей по исходной дате,
без Python, системных часов, базы часовых поясов, относительных дат,
другой грамматики, сохранённых объектов Calendar, tuple/struct_time,
отрицательных/динамических индексов, иных API или настроек/режимов
предупреждений пакета. Сравнение при стандартном режиме предупреждений
и английской локали в изолированном окружении без PyICU, CPython 3.12.16
Linux x86_64; Windows не проверен.
Независимая реализация сверена с официальным
[parsedatetime 2.6](https://pypi.org/project/parsedatetime/2.6/),
колесо `parsedatetime-2.6-py3-none-any.whl`, SHA-256
`cb96edd7016872f58479e35879294258c71437195760746faffedb692aef000b`.

## PyYAML: ограниченные безопасные скаляры YAML 1.1

```python
from yaml import safe_load, safe_dump
print(safe_load('-42'))
print(safe_load('YES'))
print(safe_dump(42))  # строка '42\n...\n'
print(safe_dump(False))
```

Поддерживается только `safe_load(one positional explicit str literal)` для
канонического десятичного целого ASCII: `0` или `-?[1-9][0-9]*`, в диапазоне
signed i128, либо точных булевых слов YAML 1.1 true/false/yes/no/on/off
в нижнем регистре, с первой заглавной буквой или целиком в верхнем регистре.
Разрешён необязательный точный суффикс LF или LF + `...` + LF.
Тип результата определяется по проверенному литералу при трансляции,
значение разбирается нативно. Остальные строки отклоняются до генерации Rust,
в том числе пробелы, комментарии, теги, якоря/ссылки, коллекции, другие
числовые форматы и документы. Это не универсальный загрузчик YAML.

`safe_dump(one positional int or bool expression)` возвращает канонический
скаляр как строку с точным окончанием LF + `...` + LF. Выражение вычисляется
однократно. Нет пользовательских параметров, потоков, файлов, сети,
представителей, небезопасных загрузчиков, объектов или иных API.
Сравнение с официальным [PyYAML 6.0.5](https://pypi.org/project/PyYAML/6.0.5/),
колесо CPython 3.12 manylinux x86_64 SHA-256
`16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426`.
В готовой программе нет Python, PyYAML или общего YAML-десериализатора.
Linux x86_64 проверен; Windows не проверен.

## ruamel.yaml: безопасное подмножество скаляров YAML 1.2

~~~python
from ruamel.yaml import YAML
print(YAML(typ='safe').load('0012'))  # 12 (десятичное число)
print(YAML(typ='safe').load('yes'))   # строка yes, не bool
print(YAML(typ='safe').load('True'))  # True
print(YAML(typ='safe').load('null'))  # None
~~~

Только непосредственный `YAML(typ='safe').load(литерал str)` без других
параметров и сохранённого YAML-объекта. Поддержаны прямой и алиасный импорт
`ruamel.yaml`, `from ruamel.yaml import YAML` (включая алиас) и
`from ruamel import yaml` (включая алиас). Литерал 1..4096 ASCII байтов:
десятичные `[+-]?[0-9]+` в знаковом i128 (ведущие нули остаются десятичными);
`true`, `True`, `TRUE`, `false`, `False`, `FALSE`; `null`, `Null`, `NULL`, `~`;
или слова из ASCII букв, разделённые одним или несколькими пробелами,
без внешних пробелов. Остальные регистры булевых/null слов остаются
строками; `yes`, `no`, `on`, `off` также строки согласно YAML 1.2.
Проверка статического типа литерала в трансляторе; фактическое числовое
преобразование и возвращение скаляра в скомпилированном Rust. Скаляры
используются в пределах существующего типизированного подмножества
(int, bool, str, None как выражение, не в переменной).
Нет динамических строк, кавычек внутри YAML, других числовых форм, float,
коллекций, комментариев/переводов строк, тегов, якорей/алиасов YAML,
директив, файлов/потоков, иных режимов загрузки и API. За пределами
подмножества транслятор явно отвергает исходник, не загружает его никаким
Python YAML-парсером и не выполняет данные. Нативный Rust без Python runtime,
внешних зависимостей или I/O. Независимая сверка с официальным
[ruamel.yaml 0.19.1](https://pypi.org/project/ruamel.yaml/0.19.1/),
`ruamel_yaml-0.19.1-py3-none-any.whl`, SHA-256
`27592957fedf6e0b62f281e96effd28043345e0e66001f97683aa9a40c667c93`,
CPython 3.12.16 Linux x86_64 без опциональных C-расширений.
Windows и другие версии не проверены.

## toml: подмножество toml 0.10.2

~~~python
from toml import loads

data = loads('title="Desk"\n[room]\ncapacity=12\nenabled=true')
print(data["title"], data["room"]["capacity"], data["room"]["enabled"])  # Desk 12 True
~~~

Поддерживается только `loads` с одним позиционным строковым литералом
ASCII до 4096 байт. Пустые строки, пробелы, LF/CRLF и ASCII-комментарии
`#` допустимы; табуляция, отдельный CR и остальные управляющие символы
не допускаются. Имена ключей и одноуровневых таблиц — 1..64 букв ASCII,
цифр, дефисов или подчёркиваний, с учётом регистра. Ключи верхнего уровня
перед первым заголовком таблицы; после заголовка параметры принадлежат
этой таблице. Ключи в каждой таблице и имена таблиц/ключей верхнего уровня
должны быть уникальны; коллизии и дубликаты отвергаются при переводе.
Допустимые значения: `true`, `false`, десятичные целые signed i128
с необязательным знаком, без ведущих нулей и разделителей, а также
однострочные строки в одинарных/двойных кавычках без экранирования.
Содержимое строк (в том числе пустое) ограничено ASCII-буквами, цифрами,
пробелом и символами `_.,:/@+!?=#%&*(){}<>;-`.

Для этого проверенного пересечения грамматик используется ранее
реализованный нативный парсер `tomllib.rs` (выполняется в Rust во время
запуска). Таблицы неизменяемы: известные буквальные ключи, длина,
проверка пустоты, алиасы и переприсваивание той же схемы. Нельзя
выводить, изменять, сравнивать или обходить таблицу целиком, читать
файлы, использовать динамические ключи/строки, другие аргументы,
вложенные таблицы, массивы, числа с плавающей точкой, даты, Unicode,
экранирования, `load`, `dump`, `dumps` и другие API.
Не утверждается совместимость с ошибками TOMLDecodeError или полной
грамматикой TOML: всё вне подмножества отвергается при переводе.
Не помещайте секреты в литерал: текст конфигурации включается в
сгенерированный Rust. Проверено на CPython 3.12.16 Linux x86_64 с
официальным [toml 0.10.2](https://pypi.org/project/toml/0.10.2/),
колесо `toml-0.10.2-py2.py3-none-any.whl`, SHA-256
`806143ae5bfb6a3c6e736a764057db0e6a0e05e338b5630894a5f779cabb4f9b`.
Windows не проверен; нет Python или сторонних библиотек Rust в
скомпилированной программе.

## tomli: подмножество tomli 2.5.0

~~~python
from tomli import loads

data = loads('title="Desk"\n[room]\ncapacity=12\nenabled=true')
print(data["title"], data["room"]["capacity"], data["room"]["enabled"])  # Desk 12 True
~~~

Поддерживается только `loads` с одним позиционным строковым литералом
ASCII до 4096 байт. Пустые строки, пробелы, LF/CRLF и ASCII-комментарии
`#` допустимы; табуляция, отдельный CR и остальные управляющие символы
не допускаются. Имена ключей и одноуровневых таблиц — 1..64 букв ASCII,
цифр, дефисов или подчёркиваний, с учётом регистра. Ключи верхнего уровня
перед первым заголовком таблицы; после заголовка параметры принадлежат
этой таблице. Ключи в каждой таблице и имена таблиц/ключей верхнего уровня
должны быть уникальны; коллизии и дубликаты отвергаются при переводе.
Допустимые значения: `true`, `false`, десятичные целые signed i128
с необязательным знаком, без ведущих нулей и разделителей, а также
однострочные строки в одинарных/двойных кавычках без экранирования.
Содержимое строк (в том числе пустое) ограничено ASCII-буквами, цифрами,
пробелом и символами `_.,:/@+!?=#%&*(){}<>;-`.

Для этого проверенного пересечения грамматик используется ранее
реализованный нативный парсер `tomllib.rs` (выполняется в Rust во время
запуска). Таблицы неизменяемы: известные буквальные ключи, длина,
проверка пустоты, алиасы и переприсваивание той же схемы. Нельзя
выводить, изменять, сравнивать или обходить таблицу целиком, читать
файлы, использовать динамические ключи/строки, другие аргументы (включая parse_float),
вложенные таблицы, массивы, числа с плавающей точкой, даты, Unicode,
экранирования, `load`, `dump`, `dumps` и другие API.
Не утверждается совместимость с ошибками TOMLDecodeError или полной
грамматикой TOML: всё вне подмножества отвергается при переводе.
Не помещайте секреты в литерал: текст конфигурации включается в
сгенерированный Rust. Проверено на CPython 3.12.16 Linux x86_64 с
официальным [tomli 2.5.0](https://pypi.org/project/tomli/2.5.0/),
колесо `tomli-2.5.0-py3-none-any.whl`, SHA-256
`32a7b79ac57a2e83670ce329ccf675798bc5a2094783a63676866b70503f2e2b`.
Windows не проверен; нет Python или сторонних библиотек Rust в
скомпилированной программе.

## tomli-w: подмножество tomli-w 1.2.0

~~~python
from tomli_w import dumps
print(dumps({"name": "desk", "count": 12, "enabled": True}))
# name = "desk"
# count = 12
# enabled = true
~~~

Только `dumps` с одним позиционным inline-словарём, от 0 до 64
уникальных литеральных Unicode-строковых ключей (каждый до 256
байт UTF-8, разрешены пустые строки). Значения — выражения типов
`str`, signed i128 `int` или `bool`. Все вычисляются один раз
слева направо до сериализации. Строковые значения ограничены 4096
байтами UTF-8; слишком длинные литералы отвергаются при переводе,
динамические строки — при выполнении с диагностикой Py2Rust.
Дубликаты ключей и lone surrogates не поддерживаются.
Результат — строка; сохраняется исходный порядок, стандартное
представление bare ASCII ключей, кавычек, экранирований, табуляций
и Unicode; пустой словарь даёт пустую строку. Числа сериализуются
десятичными, bool в нижнем регистре. Нативный Rust не использует
Python или сторонние crates. Нет поддержки произвольных словарей,
вычисляемых ключей, распаковки, вложений, float/date/bytes/None,
опций, файлов, dump или других API. Не заявляется общая совместимость
с ошибками или полным API библиотеки.

Проверено на CPython 3.12.16 Linux x86_64 с официальным
[tomli-w 1.2.0](https://pypi.org/project/tomli-w/1.2.0/),
колесо `tomli_w-1.2.0-py3-none-any.whl`, SHA-256
`188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90`.
Windows не проверен.

## tomlkit: подмножество tomlkit 0.15.3

~~~python
from tomlkit import parse, dumps

print(dumps(parse('# desk\n[room]\ncapacity = +12 # people')))
~~~

Поддерживается только непосредственное `dumps(parse(...))` с одним
позиционным строковым литералом ASCII до 4096 байт. Допустимы
пробелы, пустые строки, LF/CRLF (включая смешанные), ASCII-комментарии
`#`, уникальные bare-имена ключей и одноуровневых таблиц из 1..64
букв ASCII, цифр, дефисов или подчёркиваний, целые signed i128
со знаком или без него, без ведущих нулей/разделителей, `true`, `false`,
однострочные строки в одинарных/двойных кавычках без экранирования.
Содержимое строк (включая пустые) ограничено ASCII-буквами, цифрами,
пробелом и символами `_.,:/@+!?=#%&*(){}<>;-`.
Ключи верхнего уровня перед первым заголовком таблицы; имена таблиц
уникальны и не совпадают с ключами верхнего уровня. Дубликаты
ключей в рамках одной таблицы запрещены.

В Rust вызывается ранее реализованный нативный парсер `tomllib.rs`;
для неизменённого документа сериализация сохраняет исходные лексемы,
порядок, пробелы, кавычки, комментарии и окончания строк побайтно.
Это строго ограниченное проверенное пересечение форматов,
не полная совместимость с парсером или ошибками tomlkit.
Не поддерживаются хранение объекта документа, редактирование,
доступ к его полям, иные аргументы/API, файлы, динамический ввод,
Unicode, управляющие символы (кроме LF/CRLF), массивы, вложенные
таблицы, числа с плавающей точкой и другие типы/синтаксис. Всё вне
подмножества отвергается при переводе. Не помещайте секреты
в литерал: он включается в сгенерированный Rust.
Эталон: официальный [tomlkit 0.15.3](https://pypi.org/project/tomlkit/0.15.3/)
на CPython 3.12.16 Linux x86_64, колесо
`tomlkit-0.15.3-py3-none-any.whl`, SHA-256
`a83ce6de3b648e68dd9b50aabadad749ba823eb58b1d026f3c0a283c4767a9c1`.
Windows не проверен; нет Python или сторонних библиотек Rust
в скомпилированной программе.

## simplejson: подмножество simplejson 4.3.0

~~~python
from simplejson import loads, dumps

x = loads('[1, -2, 3]')
print(dumps(x), loads('"Привет"'))  # [1, -2, 3] Привет
~~~

`dumps` принимает один позиционный типизированный аргумент `None`,
`bool`, signed i128, строку из Unicode-скаляров или плоский список
целых i128. Единственный необязательный аргумент — буквальный
`ensure_ascii=True/False`. Используется существующая нативная JSON
сериализация; её выход сверяется с отдельным эталоном simplejson.
Экранирование, порядок и пробелы по умолчанию соответствуют
проверенному подмножеству; выражение вычисляется один раз.

`loads` принимает ровно один позиционный строковый литерал корректного
JSON до 4096 байт UTF-8. Допустимы `null`, `true`/`false`,
целые signed i128, строки без непарных суррогатов (обычные JSON
экранирования и допустимые пары суррогатов) и плоские массивы целых
i128. Разрешены только пробельные символы JSON вне строк. Длина
литерала ограничивает также размер массива. Результат имеет
соответствующий нативный тип; для списка создаётся новое хранилище.
Транслятор валидирует литерал и определяет тип, скомпилированный
бинарник заново разбирает исходные данные в Rust.

Не поддерживаются динамический JSON-вход, словари, числа с плавающей
точкой/NaN/Infinity, вложенные и смешанные массивы, байтовый ввод,
другие параметры/API, чтение/запись файлов, пользовательские
обработчики, непарные суррогаты или совпадение диагностики
JSONDecodeError для неверных документов. Всё вне подмножества
отвергается при переводе. Не помещайте секреты в литералы
(сохраняются в сгенерированном Rust).

Проверенный эталон: CPython 3.12.16 Linux x86_64,
официальный [simplejson 4.3.0](https://pypi.org/project/simplejson/4.3.0/),
`simplejson-4.3.0-py3-none-any.whl`, SHA-256
`48d5d79d723300b49f18bbd88d786c0410cc58b869c121024a132e2e49f9cf35`.
Пакет используется только для эталонных тестов, без установки;
нативная программа не требует Python и сторонних Rust-библиотек.
Windows не проверен.

## orjson: подмножество orjson 3.13.0

~~~python
from orjson import dumps, loads
print(dumps({"name": "desk", "count": 12, "enabled": True}))
print(loads(b'  -12  '))
print(loads('"a"'))
~~~

`dumps` возвращает неизменяемые bytes, компактный JSON без
пробелов между элементами. Допустимо одно позиционное выражение
str, signed i128 int, bool или None либо inline отображение из
0..64 различных литеральных Unicode строковых ключей (до 256 байт
UTF-8 каждый, в том числе пустые) и таких скалярных значений.
Вычисление выражений один раз слева направо перед сериализацией,
порядок ключей сохраняется. Строки до 4096 байт UTF-8; Unicode
без экранирования, кроме управляющих ASCII, кавычек, обратной
косой черты; стандартный компактный JSON. Целые только
[-2^63, 2^64-1], вне этого диапазона при выполнении точный
текст TypeError: Integer exceeds 64-bit range с координатой Py2Rust.
Динамические слишком длинные строки отвергаются при выполнении.

`loads` только с одним литеральным str или bytes в строгом UTF-8
до 4096 байт: корректный JSON-скаляр (строка с обычным JSON
экранированием, включая валидную пару UTF-16 surrogate escapes,
булево, null или целое в том же диапазоне). Стандартные пробел,
TAB, LF, CR вокруг значения допустимы. Во время перевода
проверяется допустимость и определяется тип, во время выполнения
исходный JSON разбирается нативной функцией Rust. Некорректный
или неподдерживаемый JSON отвергается при переводе, без заявления
совместимости с JSONDecodeError. Не поддерживаются float, массивы,
объекты в loads, динамический JSON, вложенные значения, дубликаты
ключей, вычисляемые ключи, опции, произвольные словари, файлы,
lone surrogates или другие API.

Проверено на CPython 3.12.16 Linux x86_64 с официальным
[orjson 3.13.0](https://pypi.org/project/orjson/3.13.0/),
колесо `orjson-3.13.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`,
SHA-256 `bceadfd314bd238f584fc229a4bbaf0e573597e7a026dec5429fbf29fd66c641`.
Колесо только для независимой проверки; скомпилированный Rust
не использует Python, orjson или сторонние crates. Windows не проверен.

## ujson: подмножество UltraJSON 6.1.0

~~~python
from ujson import dumps, loads

print(dumps({"путь": "/a", "n": -12}, ensure_ascii=False))
print(loads('{"n":-12,"ready":true}')["n"])
print(len(loads('{}')), bool(loads('{"ready":true}')))
~~~

Поддерживается `dumps` с одним позиционным литералом словаря
(0..64 пары): уникальные строковые ключи из скалярных значений Unicode,
значения — строковые литералы Unicode, signed i128 int (допустим
один знак), bool или None. Суммарная длина ключей и строковых
значений — не более 4096 байт UTF-8. Используется порядок записи,
компактный формат без пробелов у разделителей. Опциональные именованные
`ensure_ascii` и `escape_forward_slashes` — только уникальные
литеральные bool, оба по умолчанию True. Как в проверенном эталоне,
U+007F (DEL) остаётся необработанным, символы U+0080 и выше при
ensure_ascii=True экранируются, косая черта экранируется отдельно.

`loads` принимает один позиционный литерал корректного JSON-объекта
до 4096 байт UTF-8, не более 64 уникальных ключей после декодирования,
те же типы значений (JSON null/bool/целое signed i128/str).
Поддерживается только непосредственный доступ по известному
литеральному ключу или прямые `len(loads(...))` / `bool(loads(...))`;
значения полей читаются нативным парсером Rust, включая стандартные
экранирования и парные UTF-16 surrogate escapes, а результат — нативный
строковый/числовой/логический/None. В трансляторе проверяется только
ограниченный литерал, без исполнения Python-кода. Не поддерживаются
дубликаты, невалидные JSON-формы, одиночные суррогаты, вложенные
объекты, массивы, float, NaN, динамические ключи/данные, сохранение
объекта/изменения, произвольные параметры, другие API/файлы.
Неподдерживаемые возможности отклоняются при переводе;
совместимость с более permissive декодером и ошибками UltraJSON
за пределами подмножества не заявляется. Не помещайте секреты
в литералы: они включаются в сгенерированный Rust.

Эталон: официальный [ujson 6.1.0](https://pypi.org/project/ujson/6.1.0/)
на CPython 3.12.16 Linux x86_64, колесо
`ujson-6.1.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`,
SHA-256 `bc8678ee265df15562b382d6a446bc0e5712f41b08e5ff59fd4ae9e28c7ed4e0`.
Эталон отдельно извлекается в тестовый каталог, не требуется для
трансляции/запуска. Windows не проверен. Скомпилированный код не
содержит Python или сторонних библиотек Rust.

## msgpack: подмножество msgpack 1.2.4

~~~python
from msgpack import packb, unpackb

print(packb("Я"), packb(b"abc"), unpackb(b"\xcc\x80"))
print(unpackb(b"\xa3abc", raw=True), unpackb(b"\xc4\x03abc"))
~~~

`packb` принимает один позиционный типизированный `str`, `bytes` или
`int` (не bool), и необязательный буквальный `use_bin_type=True/False`
(по умолчанию True). Строка из Unicode-скаляров кодируется UTF-8;
строковое/байтовое содержимое ограничено 4096 байт, целые — диапазоном
[-2^63, 2^64-1]. Выражение вычисляется один раз. Возвращаются bytes:
минимальный заголовок целого по знаку/размеру, fixstr/str8/str16 для
строк и bin8/bin16 для bytes; при use_bin_type=False обе категории
используют старый raw-формат (fixstr/raw16, без str8). Превышение
ограничений явно отклоняется, в том числе при выполнении для
динамических значений.

`unpackb` принимает один буквальный bytes длиной 1..4101 байт,
содержащий ровно один корректный скаляр str/raw/bin/int, в том числе
неминимальную ширину целого или str32/bin32 при длине содержимого
<=4096 байт. Допустим лишь буквальный `raw=True/False` (по умолчанию
False): str/raw становится Unicode-строкой при False (строгий UTF-8),
bytes при True; bin возвращает bytes в обоих режимах. Целое остаётся
int. Транслятор проверяет границы и тип, а сгенерированный Rust
декодирует исходные байты заново.

Остальная грамматика (включая nil/bool/float, ext/timestamp, массивы,
словари), динамическая распаковка, последовательности из нескольких
скаляров, недостающие/лишние байты, недопустимый UTF-8 при raw=False,
другие параметры/API, хуки и файлы не поддерживаются. Для
недопустимых данных не заявляется точное совпадение исключений.
Не помещайте приватные данные в литералы: они сохраняются в
сгенерированном Rust.

Проверено на CPython 3.12.16 Linux x86_64 с официальным
[msgpack 1.2.4](https://pypi.org/project/msgpack/1.2.4/),
колесо `msgpack-1.2.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`,
SHA-256 `c4d5bbdbea8f5669b3a734d6c226772804fb120848f99cbe63a0ddee63b049c9`.
Развёртывание эталонного колеса используется только в тестах:
скомпилированный Rust не требует Python или сторонних crate.
Windows не проверен.

## msgspec: JSON-подмножество msgspec 0.23.0

~~~python
import msgspec
from msgspec.json import encode, decode
print(encode([1, -2, 3]))  # b'[1,-2,3]'
data = msgspec.json.decode(b'[1, -2, 3]', type=list[int])
print(data, decode('"desk"'))
~~~

`msgspec.json.encode` принимает одно позиционное типизированное
выражение: str (до 4096 байт UTF-8), signed i128 int, bool, None
или плоский list[int] (до 4096 элементов). Результат — immutable
bytes с компактным UTF-8 JSON, сохраняется порядок списка,
стандартное экранирование управляющих символов ASCII,
кавычек и обратной косой черты, остальной Unicode без экранирования.
Значение вычисляется один раз; слишком длинные литеральные
строки/списки отвергаются при переводе, динамические — при выполнении.
Для скаляров используется проверенный общий модуль json.rs;
компактная сериализация списка выполняется в Rust.

`msgspec.json.decode` принимает только один литеральный str или
bytes в строгом UTF-8 до 4096 байт: корректный JSON-скаляр
null/bool/signed i128/Unicode scalar str либо плоский массив i128.
Допускается один именованный параметр `type=` только в форме
непереопределённого встроенного `int`, `bool`, `str`, `list[int]`,
с точным совпадением типа JSON без преобразований; mismatch
отвергается при переводе. Результаты массивов — свежие обычные
нативные IntList с поддерживаемыми операциями и алиасами.
Поддерживаются обычные JSON-экранирования, валидные surrogate
pairs, пробелы SP/TAB/LF/CR. В переводчике определяется только
тип и допустимость; разбор исходной строки выполняет ранее
проверенный нативный parser simplejson.rs. Некорректный и
неподдерживаемый JSON отвергается при переводе, без утверждения
совместимости с DecodeError/ValidationError.
Нет float, bytes при encode, смешанных/вложенных массивов,
объектов, динамического JSON, schemas/Struct, coercion,
Encoder/Decoder, опций или иных API.

Проверено на CPython 3.12.16 Linux x86_64 с официальным
[msgspec 0.23.0](https://pypi.org/project/msgspec/0.23.0/),
колесо `msgspec-0.23.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`,
SHA-256 `c08f294663135183bd633efd843645687285a445054a876c37506d4e9de7d80b`.
Колесо только для независимой проверки; скомпилированный Rust
не использует Python, msgspec или сторонние crates. Windows не проверен.

## cbor2: подмножество cbor2 6.3.0

~~~python
from cbor2 import dumps, loads

print(dumps("Привет", canonical=True))
print(dumps(-24), loads(b'\x37'))
print(loads(b'\x42\x00\xff'))
~~~

Поддерживается `dumps` с одним позиционным выражением типа
str, bytes, int, bool или None. Целое ограничено диапазоном
[-2^64, 2^64−1], где эталон использует основные типы CBOR 0/1
без тегов больших чисел. Строка должна содержать скалярные значения
Unicode; UTF-8 или двоичная полезная нагрузка до 4096 байт.
Выражение вычисляется один раз (включая возвращающие None).
Известные выходящие за диапазон литералы отвергаются при переводе,
динамические значения проверяются в Rust; диагностика за пределами
подмножества не обязана совпадать с эталоном.
Необязательный именованный параметр `canonical` — только
литеральный bool, по умолчанию False. Для перечисленных примитивов
в проверенных default и canonical-режимах байты совпадают:
наименьшее допустимое кодирование длины/числа, определённая длина.

`loads` принимает один позиционный литерал bytes 1..4105 байт:
ровно один полный примитив CBOR с минимальным кодированием.
Типы 0/1 (uint64-аргумент положительного/отрицательного числа),
2/3 (bytes/текст UTF-8, длина ≤4096) и точные байты f4/f5/f6
(bool/null). Транслятор проверяет грамматику литерала, затем
действительный разбор и результат выполняются нативно в Rust.
Не допускаются неканонические удлинённые заголовки, лишние байты,
неопределённая длина, некорректный UTF-8, float, массивы, словари,
теги, undefined, hooks, пользовательские классы, произвольное
динамическое декодирование, файлы и иные параметры/API.
Не заявляется совпадение ошибок при неподдерживаемом вводе
или полная поддержка canonical CBOR. Не помещайте секреты
в литералы: они включаются в сгенерированный Rust.

Эталон: официальный [cbor2 6.3.0](https://pypi.org/project/cbor2/6.3.0/)
на CPython 3.12.16 Linux x86_64, колесо
`cbor2-6.3.0-cp312-cp312-manylinux_2_28_x86_64.whl`, SHA-256
`4f160b662059cc30ced4436fca332f4c27d0259698a5bde8373c9c6f829aabdf`.
Эталон извлекается только для сверки; для трансляции и запуска
не требуется. Windows не проверен. Скомпилированный код не
содержит Python или сторонних библиотек Rust.

## json5: подмножество json5 0.17.3

~~~python
from json5 import loads

print(loads("{/* причина */ total: +12, name: 'Чай',}")["total"])
print(loads("// начало\n{ready: true, 'текст': 'Привет',}")["текст"])
print(len(loads("{a: 1,}")), bool(loads("{}")))
~~~

`loads` принимает один позиционный литерал str ≤4096 UTF-8 байт:
ровно один корректный плоский JSON5-объект, 0..64 пары с уникальными
ключами после декодирования. Ключ — bare ASCII identifier
`[A-Za-z_$][A-Za-z0-9_$]*` или строка в одинарных/двойных кавычках.
Значения — такие строки, десятичные целые signed i128 (без ведущих
нулей, с необязательным знаком + или -), точные true/false/null.
Допустимы SP/TAB/CR/LF и U+2028/U+2029 между токенами, строковые
комментарии // до CR/LF/U+2028/U+2029/конца и комментарии /* ... */
до ближайшего закрытия. Одна замыкающая запятая после непустого
списка пар разрешена. Строки содержат скалярные Unicode-символы,
кроме необработанных C0; стандартные JSON escapes, экранирование
обоих видов кавычек, \uXXXX в BMP вне диапазона суррогатов.
Суррогатные escapes, даже попарные, исключены (эталон сохраняет
суррогаты отдельно, они не являются Unicode-скалярами Rust).

Разрешены только непосредственное чтение поля по известному
литеральному str-ключу, прямые len(loads(...)) / bool(loads(...))
с исходными встроенными функциями. Транслятор проверяет
ограниченную статическую грамматику; независимый Rust-парсер
заново читает исходный документ и возвращает нативное значение.
Не допускаются не-ASCII bare keys, identifier escapes, иные
пробельные символы вне строк/комментариев, \x/\v/\0 и
неуказанные escapes, необработанные CR/LF и escape line continuation,
вложенность, массивы, hex, float, Infinity/NaN, дубликаты,
ошибочный или динамический ввод, хранение/изменение самого
объекта, kwargs, файлы и другие API. Совместимость с более
широкой грамматикой и исключениями эталона не заявляется.
Не помещайте приватные данные в литералы: они сохраняются
в сгенерированном Rust.

Эталон: официальный [json5 0.17.3](https://pypi.org/project/json5/0.17.3/),
колесо `json5-0.17.3-py3-none-any.whl`, SHA-256
`2c8b22a893c35cd6a3c5ccbf1dd1c7d02c25dc1b5897fea658f9bf08c2e05f9a`.
Проверено CPython 3.12.16 Linux x86_64. Колесо используется
только при сверке, скомпилированный Rust не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## jsonpickle: подмножество jsonpickle 4.1.4

~~~python
from jsonpickle import encode
print(encode([1, -2, 3], unpicklable=False))
~~~

Нативная поддержка только `encode` с одним позиционным
типизированным плоским списком `list[int]` из 0..4096 элементов
и обязательным буквальным параметром `unpicklable=False`.
Целые числа — signed i128, без bool. Результат — обычная
строка JSON с десятичными числами, разделитель — запятая и пробел,
в порядке исходного списка. Аргумент вычисляется один раз;
сериализация отражает текущее состояние списка, предыдущая строка
остаётся неизменной. Лимит проверяется в Rust, известный слишком
большой inline-список отклоняется при трансляции.

Эталон: официальный [jsonpickle 4.1.4](https://pypi.org/project/jsonpickle/4.1.4/)
на CPython 3.12.16 Linux x86_64, колесо
`jsonpickle-4.1.4-py3-none-any.whl`, SHA-256
`c46024ba4acd8adb9a8b8485d074e141cbfacafe334c2aa982e5b32efabc2f0e`.
Сверка с чистым стандартным JSON backend без дополнительных
библиотек; предупреждение DeprecationWarning об изменении defaults
в будущей версии не воспроизводится. Не поддерживаются иные
backend, параметры (включая отсутствие unpicklable=False), декодирование,
объекты, вложения, хуки, файлы и другие API. Скомпилированный Rust
не импортирует jsonpickle, Python или сторонние crate. Не заявляется
совпадение диагностик вне проверенного подмножества. Windows не проверен.

## jsonschema: подмножество Draft 2020-12 (jsonschema 4.26.0)

~~~python
from jsonschema import Draft202012Validator

print(Draft202012Validator({"type": "object", "required": ["имя"]}).is_valid({"имя": "Иван"}))
print(Draft202012Validator({"type": "integer"}).is_valid(2.0))  # True
print(Draft202012Validator({"type": "integer"}).is_valid(True))  # False
~~~

Только непосредственный вызов `Draft202012Validator(литеральный словарь).is_valid(литеральное значение)`,
по одному позиционному аргументу, без дополнительных параметров.
Схема может быть пустой либо содержать только уникальные ключи
`type` (один литеральный str: null, boolean, integer, number, string, array, object)
и/или `required` (литеральный список до 64 уникальных ключей Unicode).
Ключи не более 256 байт UTF-8, суммарно до 4096 байт.
Проверяются оба условия; `required` применимо только к объектам,
для других типов само по себе не ограничивает значение.
Boolean не является integer/number; целочисленный конечный float
проходит проверку integer, включая -0.0.

Значение — литеральный None/bool/signed i128/конечный f64/Unicode scalar str,
либо плоский литеральный список до 64 скаляров или словарь
до 64 уникальных строковых ключей не более 256 байт UTF-8 со скалярными
значениями. Суммарная полезная нагрузка ключей и строковых значений
до 4096 байт UTF-8. Поддерживаются литеральные знаки +/− у чисел.
Вложенные объекты, динамическое значение или схема, распаковки,
переопределения типов, дополнительные ключевые слова/параметры, сохранение
объекта валидатора, внешние ссылки, доступ к сети, другие draft и API
не поддерживаются. Для неподдерживаемого ввода точное совпадение
исключений не заявляется. Не помещайте секреты в литералы: они
включаются в сгенерированный Rust.

Эталон: официальный [jsonschema 4.26.0](https://pypi.org/project/jsonschema/4.26.0/)
и зафиксированные зависимости attrs 26.1.0, jsonschema-specifications 2025.9.1,
referencing 0.37.0, rpds-py 2026.9.1, typing-extensions 4.16.0.
SHA-256 всех шести колёс указан в `tests/jsonschema_conformance.py`.
Они используются только для сверки на CPython 3.12.16 Linux x86_64.
Сгенерированный Rust проверяет тип и наличие обязательных ключей без
Python, сторонних crate или внешнего доступа. Windows не проверен.

## fastjsonschema: подмножество 2.22.3

~~~python
import fastjsonschema as f
from fastjsonschema import compile as make_validator

print(f.compile({"type": "integer"})(2.0))  # 2.0
print(make_validator({"type": "object", "required": ["имя"]})({"имя": "Иван"})["имя"])
print(len(f.compile({"type": "array"})([1, 2, 3])))
~~~

Только непосредственный вызов `compile(литеральный словарь)(литеральное значение)`,
по одному позиционному аргументу, без дополнительных параметров.
Пустая схема или уникальные ключи `type` (один из null, boolean,
integer, number, string, array, object) и/или `required`
(список до 64 уникальных Unicode-строк ≤256 UTF-8 байт каждая,
суммарно до 4096 байт). Проверка типа первой, `required` применимо
только к объектам. Bool не является integer/number, конечный
целочисленный float проходит integer без преобразования в int.

Значение — литеральный None/bool/signed i128/конечный f64/Unicode scalar str
или плоский список до 64 скаляров или словарь до 64 уникальных
строковых ключей ≤256 UTF-8 байт и скалярных значений.
Суммарная полезная нагрузка ключей и строковых значений ≤4096 байт,
поддерживаются литеральные знаки +/− у чисел. Нативная функция
валидирует исходное литеральное значение и возвращает его без изменений.
Скаляр возвращается исходным типом; для контейнеров только непосредственное
чтение известного литерального str-ключа, литерального индекса списка
в границах (включая отрицательный), либо прямые len/bool с
непереопределёнными встроенными функциями. Нельзя сохранить контейнер
или скомпилированный callable. Для импорта compile используйте псевдоним,
так как имя compile зарезервировано.

Нативная проверка не выполняет произвольный код схемы и не обращается
к сети. Для не прошедшего проверку допустимого литерала программа
завершается с кодом 1 и диагностикой `JsonSchemaValueException: data must ...`
с проверенным текстом эталона (отсутствующие required-ключи сортируются
по Unicode, repr каждого литерального ключа подготовлен при переводе).
Не заявляется совпадение traceback или объектной идентичности/алиасов.
Неподдерживаемые схемы, динамические данные, вложенность, распаковки,
переопределения типов, дополнительные ключевые слова/параметры,
внешние ссылки, произвольная загрузка, другие API отклоняются при переводе.
Не помещайте приватные данные в литералы: они сохраняются
в сгенерированном Rust.

Эталон: официальный [fastjsonschema 2.22.3](https://pypi.org/project/fastjsonschema/2.22.3/),
колесо `fastjsonschema-2.22.3-py3-none-any.whl`, SHA-256
`f670b443830b75aca3f00b75949efa20f4b2a80302ec7a21505c28dd54cffd43`.
Сверка на CPython 3.12.16 Linux x86_64 с синтетическими фиксированными
литералами. Эталон используется только в тестах; Rust не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## referencing: подмножество referencing 0.37.0

~~~python
from referencing import Registry, Resource
print(Registry().with_resource(
    "urn:local:example",
    Resource.from_contents({"$schema": "https://json-schema.org/draft/2020-12/schema",
                            "type": "integer"})
).contents("urn:local:example#")["type"])
~~~

Нативная поддержка только непосредственной цепочки
`Registry().with_resource(uri, resource).contents(uri)` с 1..16
вызовами with_resource, включая повторную регистрацию. Все URI —
литеральные локальные ASCII-идентификаторы формы
`urn:[A-Za-z0-9][A-Za-z0-9_.:-]*#*`, не более 256 байт каждый.
Это ограниченная грамматика идентификаторов, а не общий валидатор URI.
Конечные символы # удаляются перед сравнением; последняя регистрация
того же ключа заменяет прежнюю. В Rust выполняется поиск по всем
зарегистрированным данным, без вычисления ответа в трансляторе.

Ресурс задаётся непосредственно `Resource.opaque({...})` либо
`Resource.from_contents({...})`; второй вариант требует точного
литерального поля `$schema` со значением
`https://json-schema.org/draft/2020-12/schema` (включая допустимые
конечные #). Только плоский словарь из 0..64 уникальных Unicode-scalar
str-ключей до 256 UTF-8 байт и литеральных значений signed i128,
bool, None, Unicode-scalar str. Суммарная длина ключей и строковых
значений каждого ресурса — не более 4096 UTF-8 байт. Результат
используется непосредственно через известный литеральный str-ключ
либо незатенённый встроенный len/bool. Неизвестные URI и ключи
отклоняются при трансляции. Вложенные объекты, массивы, сохранение
объектов Registry/Resource/contents, динамический ввод, другие
диалекты, дополнительные параметры и иные API не поддерживаются.
Строковые метаданные остаются данными: нет разрешения ссылок,
индексации якорей, crawl, retrieve, I/O, сети или хуков.

Эталон: официальный [referencing 0.37.0](https://pypi.org/project/referencing/0.37.0/)
и его фиксированные зависимости только для сравнения на CPython 3.12.16 Linux x86_64.
Колёса: `referencing-0.37.0-py3-none-any.whl` SHA-256
`381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231`,
`attrs-26.1.0-py3-none-any.whl` SHA-256
`c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309`,
`rpds_py-2026.9.1-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`
SHA-256 `addeda51556dac7c1a2f14cda62db8b621cd12afba3091d03a96c72932387eab`,
`typing_extensions-4.16.0-py3-none-any.whl` SHA-256
`481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`.
Для трансляции и готового Rust не требуются эти пакеты, Python runtime
или сторонние crate. Не заявляется эквивалентность диагностик за
пределами подмножества. Windows не проверен.

## jsonpointer: подмножество 3.12

~~~python
from jsonpointer import resolve_pointer

print(resolve_pointer({"a/b": {"~": [1, "два"]}}, "/a~1b/~0/1"))
print(resolve_pointer({"~1": True}, "/~01"))  # True
print(len(resolve_pointer({"a": [1, 2]}, "/a")))
~~~

Два позиционных аргумента `resolve_pointer(литеральное дерево JSON, литеральный путь str)`.
Дерево: глубина ≤8 от корня (глубина корня 0), всего ≤256 узлов
(значения и контейнеры, ключи отдельно не считаются), в каждом
списке/словаре ≤64 элементов. Строковые Unicode-ключи уникальны,
каждый ≤256 UTF-8 байт, общая полезная нагрузка ключей и строковых
значений ≤4096 байт. Значения — None/bool/signed i128/конечный f64/
Unicode scalar str и вложенные списки/словари. Путь ≤4096 UTF-8 байт,
не более 64 частей, строка из скалярных значений Unicode.
Нативный Rust заново разбирает путь и обходит исходное дерево.
Пустой путь — корень, ~0 означает тильду, ~1 косую черту;
проценты остаются литеральными. Порядок декодирования эквивалентен
замене ~1 затем ~0. Индексы массива — 0 или ASCII десятичное
число без ведущих нулей/знака; отрицательные, переполненные
или недействительные индексы отклоняются. Ключ "-" словаря допустим,
но специальный результат EndOfList при индексе "-" массива не входит
в подмножество.

Скаляр возвращается исходным типом. Для контейнеров только
непосредственное чтение известного литерального str-ключа или
литерального индекса списка в границах (включая отрицательный
индекс уже полученного списка), если это скаляр, либо прямые
len/bool. Проверяются исходные встроенные len/bool. Для непосредственного
вызова с недействительным путём нативная программа завершается
кодом 1 с текстом `JsonPointerException: ...`, соответствующим
проверенному эталону: ошибка escape до начала обхода, отсутствие
начального /, неизвестный ключ (verbose repr литерального словаря),
неправильный/вне границ индекс или попытка шага по скаляру.
Дополнительная проекция результата ошибочного пути не поддерживается.
Нет обещания идентичности Python-объектов и traceback.
Не допускаются динамический путь/дерево, default, хранение и
изменение контейнера, дубликаты ключей, распаковки, произвольные
объекты, другие API/kwargs. Не помещайте секреты в литералы:
они включаются в сгенерированный Rust, в том числе repr для диагностики.

Эталон: официальный [jsonpointer 3.12](https://pypi.org/project/jsonpointer/3.12/),
колесо `jsonpointer-3.12-py3-none-any.whl`, SHA-256
`89f391335ee2719ae72149e1bf30a4d4c7c5d92f15a3f53faa8d20cc7c6c7f19`.
Сверка на CPython 3.12.16 Linux x86_64 с фиксированными синтетическими
литералами. Эталон используется только в тестах; Rust не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## jsonpatch: подмножество jsonpatch 1.49

~~~python
from jsonpatch import apply_patch
a = [1, 2, 3]
alias = a
b = apply_patch(a, [{"op": "add", "path": "/-", "value": 4}])
print(a, b)
apply_patch(a, [{"op": "replace", "path": "/0", "value": 9}], in_place=True)
print(alias)
print(apply_patch({"a/b": 1}, [{"op": "replace", "path": "/a~1b", "value": 2}])["a/b"])
~~~

`apply_patch` принимает ровно два позиционных аргумента — документ
и литеральный список из 0..64 inline-операций с уникальными
ключами op/path/value (add/replace), либо только op/path (remove).
Необязательный именованный параметр `in_place` — буквальный bool,
по умолчанию False. Патч не вычисляется динамически.
Типизированный плоский list[int] из 0..4096 элементов, каждый —
signed i128 без bool; патч принимает только литеральные целые.
Пути — канонические /0 … /4096 либо /- только для add.
Add вставляет в позицию, включая конец; remove удаляет, replace
заменяет. Итоговый и промежуточный размер ограничен 4096.
Операции последовательно выполняются в Rust: при in_place=True
список и его алиасы разделяют изменения, возвращается тот же список;
False — отделённая копия, исходный список остаётся неизменным.
Проверенные ошибки выхода за границы — JsonPatchConflict для add,
JsonPatchPathNotFound для remove/replace с эталонным сообщением
и координатами исходного кода; как и другие ошибки нативной
программы, они завершают исполнение (перехват, traceback и rollback
не поддерживаются; параметр atomic вне подмножества).
Диагностика пределов подмножества отдельная.

Для inline-словаря ресурс не имеет алиасов. Только непосредственная
проекция результата известным литеральным str-ключом или
незатенёнными len/bool. 0..64 уникальных Unicode-scalar str-ключей
до 256 UTF-8 байт и литеральных скаляров signed i128, bool, None,
str. Путь состоит из одного RFC6901 токена: ведущая косая черта,
~0 для тильды, ~1 для косой черты; / — пустой ключ, /- — обычный
ключ объекта. Add добавляет или заменяет поле, remove/replace
требуют известного существующего поля. Суммарная длина исходных
ключей, строковых значений и исходных путей/строковых значений патча
не более 4096 UTF-8 байт, не более 64 полей на каждом шаге,
декодированный ключ <=256 байт. Патч и поиск ключа выполняются
в Rust; статическая проверка определяет допустимость и тип
проекции. Для свежего inline-словаря оба значения in_place
дают одинаковый наблюдаемый результат. Сохранять словарь нельзя.
Не поддерживаются корневые/вложенные пути, прочие операции,
динамические патчи, custom pointer, опции, хуки, файлы и другие API.
Для недопустимых статических случаев не заявляется точная
эквивалентность исключений.

Эталоны: официальные [jsonpatch 1.49](https://pypi.org/project/jsonpatch/1.49/)
и [jsonpointer 3.12](https://pypi.org/project/jsonpointer/3.12/)
на CPython 3.12.16 Linux x86_64.
`jsonpatch-1.49-py3-none-any.whl` SHA-256
`2d8558b2e1cb9a5a21b8cfadb295e22d447633673773e9e74b087bd156aa76b1`;
`jsonpointer-3.12-py3-none-any.whl` SHA-256
`89f391335ee2719ae72149e1bf30a4d4c7c5d92f15a3f53faa8d20cc7c6c7f19`.
Эти пакеты извлекаются только для сравнения; готовый Rust не
требует Python runtime или сторонних crate. Windows не проверен.

## jmespath: ограниченные пути по полям и индексам (1.1.0)

~~~python
from jmespath import search
print(search("people[-1].name", {"people": [{"name": "Анна"}, {"name": "Лев"}]}))  # Лев
print(search("people[5].name", {"people": []}))  # None
print(search("[0].active", [{"active": True}]))  # True
~~~

Два позиционных аргумента, литеральный ASCII-путь 1..256 байт, не более
16 шагов, и литеральное JSON-подобное дерево. Начальный шаг — поле или
индекс. Поля — только bare ASCII идентификаторы
`[A-Za-z_][A-Za-z0-9_]*`, после первого шага поля отделяются точкой.
Индексы в квадратных скобках — signed i32 в минимальной десятичной записи
(включая отрицательные индексы и -0; ведущие нули кроме 0 не допускаются).
Нет пробелов, quoted fields, wildcard, slice, filter, flatten, projection,
функций, вычислений или других парсерных возможностей.

Данные — литеральные Unicode scalar str, signed i128 (без bool), bool,
None, список или словарь с уникальными строковыми ключами.
Максимальная глубина 8 (корневой узел depth=0), до 256 узлов включая
контейнеры, максимум 64 элемента на контейнер; ключ ≤256 байт UTF-8,
суммарно все ключи и строковые значения ≤4096 байт UTF-8.
Поддерживаются только скалярные результаты, включая None при неверном
типе контейнера, отсутствующем поле, индексе за границей или null.
Отсутствующее поле не вызывает исключения. Выбранный список/словарь
отклоняется, как и float, динамический вход, дубликаты ключей, распаковки,
хранение промежуточного AST, другие параметры/API.
Транслятор определяет статический тип результата по проверенному
литералу; сгенерированный Rust заново разбирает путь и ищет в исходных
данных без Python, сторонних crate или выполнения сторонних выражений.
Для неподдерживаемого ввода точное совпадение исключений не заявляется.
Не помещайте секреты в литералы: они включаются в сгенерированный Rust.

Эталон: официальный [jmespath 1.1.0](https://pypi.org/project/jmespath/1.1.0/),
`jmespath-1.1.0-py3-none-any.whl`, SHA-256
`a5663118de4908c91729bea0acadca56526eb2698e83de10cd116ae0f4e97c64`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен.

## xmltodict: атрибуты и текст простого элемента (1.1.1)

~~~python
from xmltodict import parse
print(parse('<note id="17"> Привет &amp; мир </note>')['note']['@id'])  # 17
print(parse('<note id="17"> Привет &amp; мир </note>')['note']['#text'])
print(parse('<note>текст</note>')['note'])
print(parse('<empty/>')['empty'])  # None
~~~

Один позиционный литеральный str (не более 4096 байт UTF-8).
Один элемент — <name .../> либо <name ...>text</name>, допустимы
пробелы XML вокруг корня. Имена ASCII по шаблону
`[A-Za-z_][A-Za-z0-9_.-]*`, до 128 байт, кроме `xmlns`.
До 32 уникальных атрибутов в кавычках. Текст/атрибуты содержат
допустимые символы XML 1.0 (включая Unicode) и ровно пять заранее
заданных ссылок `&amp; &lt; &gt; &apos; &quot;`; декодирование
однопроходное, без рекурсии. CRLF/CR нормализуются в LF, литеральные
TAB/LF в атрибутах — в пробел; пробелы атрибута не обрезаются.
Текст обрезается по Python str.strip(), пустой текст отсутствует.

Обязательная немедленная проекция по известному литеральному имени
корня. У элемента без атрибутов получается str либо None; при
атрибутах требуется вторая немедленная проекция по известному
`@attribute` либо присутствующему `#text`. Словари и промежуточные
объекты не сохраняются; порядок атрибутов соблюдается внутренним
вектором, но итерация/вывод словаря вне подмножества.
Нативный Rust заново разбирает исходный XML, а не встраивает результат
проверки структуры. Не допускаются вложенные элементы, пространства
имён/XInclude, DTD, объявления, PI, комментарии, CDATA, числовые
или неизвестные ссылки на сущности, внешние ресурсы, динамический
ввод, файлы, опции/хуки, иные API. Вне этого подмножества код
отклоняется при трансляции; полной эквивалентности XML-парсера или
его диагностики/политики безопасности не заявляется. Секреты
в литеральном XML попадут в исходный Rust.

Эталон: официальный [xmltodict 1.1.1](https://pypi.org/project/xmltodict/1.1.1/),
`xmltodict-1.1.1-py3-none-any.whl`, SHA-256
`6bf5d7f787c3faa3d6925421162bc403bc8bc8294a915cbf710b23f3b7beed96`.
Сверка на CPython 3.12.16 Linux x86_64 и Rust 1.96; эталон только
для тестов, готовый Rust не требует Python или сторонних crate.
Windows не проверен.

## defusedxml: ограниченное ElementTree.fromstring (0.7.1)

~~~python
from defusedxml.ElementTree import fromstring
print(fromstring("<book id='7'>Русский текст<child/>tail</book>", forbid_dtd=True).tag)
print(fromstring("<book id='7'>Русский текст<child/>tail</book>").text)
print(fromstring("<book id='7'/>").get("id"))
print(fromstring("<book/>").text is None)
~~~

Один позиционный литерал str с Unicode scalar values, не более 65536
байт UTF-8, и необязательный точный литеральный `forbid_dtd=True`.
Принимается обычное корректное XML-дерево с одним корнем; пробелы,
табуляции и переводы строк до/после корня допустимы. Глубина от 1
до 32, максимум 4096 элементов, до 32 уникальных атрибутов на
элемент. Имена строго ASCII `[A-Za-z_][A-Za-z0-9_-]{0,127}`;
значения атрибутов заключены в одинарные или двойные кавычки.
Переводы строк CRLF и CR нормализуются в LF, пробелы в атрибутах
нормализуются согласно XML 1.0 (LF/TAB становятся SP). Допустимы
прямые Unicode scalar values XML 1.0. Вложенные элементы проверяются
полностью. Только непосредственные проекции корня `.tag` (str),
`.text` (первая порция текста до первого дочернего элемента или
None при отсутствии) и `.get(литеральное простое ASCII имя)`
(str или None при отсутствии). Текст хвостов и потомков не
включается в `.text`. Не поддерживаются хранение XML-объекта,
динамические данные, прочие параметры/методы, namespace, чтение
файлов или сетевые операции.

Транслятор проверяет грамматику без XML-бэкенда; Rust повторно
разбирает исходный литерал с теми же пределами. Все DTD (даже
пустые), ссылки на сущности и символы (включая встроенные
amp/lt/gt/apos/quot), XML-декларации, PI, комментарии, CDATA,
namespace, XInclude, неподдерживаемые символы и некорректный XML
отклоняются до вывода Rust и независимо в нативном парсере.
Ни один механизм разрешения ссылок не реализован. У эталонной
библиотеки forbid_dtd по умолчанию False, здесь DTD всегда
запрещены. Это более узкая грамматика, а не эквивалентность
всего defusedxml, всех исключений или его политики безопасности.
Не помещайте секреты в литералы.

Эталон: официальный [defusedxml 0.7.1](https://pypi.org/project/defusedxml/0.7.1/),
`defusedxml-0.7.1-py2.py3-none-any.whl`, SHA-256
`a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен.

## lxml: ограниченные etree.fromstring, .tag и .text (6.1.1)

~~~python
from lxml import etree
print(etree.fromstring('<root id="1">Привет<child/>tail</root>').tag)  # root
print(etree.fromstring('<root>Привет<child/>tail</root>').text)  # Привет
print(etree.fromstring(b'<root/>').text)  # None
~~~

Только непосредственная проекция .tag или .text результата
`etree.fromstring(литеральный str или строгие UTF-8 bytes)`, один
позиционный аргумент без опций. Импорты `import lxml.etree [as E]`,
`from lxml import etree [as E]`, `from lxml.etree import fromstring [as f]`.
Один корень, допускается окружающий XML-пробел; исходный документ
не длиннее 65536 UTF-8 байт. Имена элементов и атрибутов — ASCII
`[A-Za-z_][A-Za-z0-9_.-]{0,127}`; глубина ≤32 (корень уровень 1),
не более 4096 элементов, до 32 уникальных атрибутов в кавычках на элемент.
Разрешён только сырой текст из допустимых XML 1.0 скалярных символов;
CRLF и CR преобразуются в LF. Корневой .tag возвращает имя,
.text — первый непустой текст перед дочерним элементом, иначе None.
Текст потомков и tails не включаются. Вся структура должна быть корректна,
в том числе вложенные элементы, даже если проецируется только имя.

Нет ссылки на сущность или символ даже для стандартных &amp;/&#x41;,
DTD, XML-деклараций, BOM в начале, комментариев, PI, CDATA, пространств
имён (xmlns и имена с ':' запрещены), XInclude, парсера из внешнего
файла/сети, XPath/XSLT, пользовательских резолверов, хранения элементов,
динамического ввода, мутаций или иных API. Опасная специальная разметка
и ссылки отклоняются до структурного разбора; Rust проверяет весь документ
самостоятельно. Неверная структура, неподдерживаемые имена или превышение
структурных лимитов завершают нативное выполнение диагностикой Py2Rust;
точная эквивалентность XMLSyntaxError или всей политики libxml2
не заявляется. Нет общих гарантий для произвольного XML.

Эталон: официальный [lxml 6.1.1](https://pypi.org/project/lxml/6.1.1/),
`lxml-6.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`,
SHA-256 `54a7f95e4de5fb94e2f9f4b9055c6ba33bf3d628fd77a1d647c5923caa2cdcdc`.
Извлекается только для сравнения на CPython 3.12.16 Linux x86_64;
скомпилированный Rust не использует Python, libxml2 или сторонние crate.
Windows не проверен.

## Beautiful Soup: непосредственное чтение title (4.15.0)

~~~python
from bs4 import BeautifulSoup
print(BeautifulSoup('<html><head><title>Привет &amp; мир</title></head><body></body></html>', 'html.parser').find('title').get_text())
print(BeautifulSoup('<TITLE>Текст</TITLE>', 'html.parser').find('title').get_text())
~~~

Ровно два позиционных литеральных аргумента: HTML str до 4096
байт UTF-8 и `'html.parser'`. Непосредственная цепочка
`.find('title').get_text()` без иных аргументов. Допустим
один парный `<title>text</title>` фрагмент или строгая структура
`<html><head><title>text</title></head>[<body>text</body>]</html>`.
ASCII имена этих тегов без учёта регистра; пробелы HTML
(SP/HT/LF/CR/FF) между оболочками, вокруг фрагмента и перед >,
без пробела между < или </ и именем. Нет атрибутов,
самозакрывающихся тегов или вложенной разметки в title/body.

Текст — Unicode scalar str, исключая ASCII управляющие символы
кроме HT/LF/CR/FF и исключая DEL; литеральный > допустим,
< только как начало соответствующего закрывающего тега.
Ровно шесть фиксированных именованных ссылок:
`&amp; &lt; &gt; &quot; &apos; &nbsp;`, однопроходное декодирование.
Пустой title возвращает пустую строку. Если всё содержимое —
HTML ASCII whitespace, результат LF при наличии LF, иначе один
пробел; смешанный текст сохраняет исходные пробелы, CR/LF и
Unicode (включая NBSP). Нативный Rust заново разбирает исходный
литерал; обработка ошибок недопустимой разметки — отказ при
трансляции. Нет деклараций/DOCTYPE, PI, комментариев, произвольных
сущностей, работы с файлами/сетью, исполнения HTML, динамического
ввода, сохранения soup/DOM, других методов/опций. Полной
эквивалентности HTML-парсера или его политики безопасности
не заявляется. Не помещайте секреты в литералы.

Эталон: официальный [beautifulsoup4 4.15.0](https://pypi.org/project/beautifulsoup4/4.15.0/),
`beautifulsoup4-4.15.0-py3-none-any.whl`, SHA-256
`d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9`;
для эталона также [soupsieve 4.1.6](https://pypi.org/project/soupsieve/4.1.6/)
`soupsieve-4.1.6-py3-none-any.whl` SHA-256
`85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808`
и [typing-extensions 4.16.0](https://pypi.org/project/typing-extensions/4.16.0/)
`typing_extensions-4.16.0-py3-none-any.whl` SHA-256
`481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`.
Проверено на CPython 3.12.16 и Rust 1.96 Linux x86_64.
Колёса только для тестов; готовая программа не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## soupsieve: ограниченный CSS tag.class (4.1.6)

~~~python
from bs4 import BeautifulSoup
from soupsieve import select
print(len(select("div.note", BeautifulSoup("<div class='note'>Первый</div><div class='note'>Второй</div>", "html.parser"))))
print(select("div.note", BeautifulSoup("<div class='note'>Привет <b>мир</b>!</div>", "html.parser"))[0].get_text())
~~~

Вызов select принимает ровно два позиционных аргумента, литеральный
селектор и непосредственный BeautifulSoup(литеральный str,
'html.parser'). Селектор состоит из одного тега из списка div, span,
section, article, main, p, b, i, em, strong, ul, ol, li, h1…h6, a,
точки и имени класса `[A-Za-z_][A-Za-z0-9_-]{0,63}`.
Имя класса регистрозависимо и сравнивается с целым токеном;
значение HTML-атрибута class разбивается по Unicode whitespace
как в Python str.split() в пределах допустимых символов.

Источник HTML: литерал Unicode scalar str до 65536 байт UTF-8,
сбалансированные парные теги только из этого lowercase списка, от
нуля до 4096 тегов, максимальная глубина 32. Допускаются несколько
верхнеуровневых элементов и обычный текст вне элементов. До 32
уникальных атрибутов на тег, имена `[a-z][a-z0-9_-]{0,63}` кроме
xmlns; значения строго в одинарных/двойных кавычках, без '<'.
Символы ASCII control (включая DEL) отклоняются, кроме TAB, LF,
CR и FF. Весь амперсанд запрещён, включая entity и numeric reference.
Нет самозакрывающихся/void/raw-text тегов, комментариев, деклараций,
DTD, namespace, PI, иных конструкций и некорректного HTML.

Только непосредственный незатенённый len результата или индекс
с литеральным signed i128 int, включая отрицательные, в известном
допустимом диапазоне, и .get_text() без параметров. Совпадения в
порядке открывающих тегов (порядок документа), текст выбранного
элемента включает потомков; фрагмент, содержащий только ASCII
whitespace (SP/TAB/LF/CR/FF), заменяется LF при наличии LF, иначе SP,
как в bs4 html.parser. Прочие текстовые фрагменты сохраняются.
Тип результата проверяет транслятор без HTML-парсера сторонней
библиотеки; Rust заново разбирает исходный литерал и выполняет
сопоставление тегов/классов. Отсутствуют хранение DOM/списка/Tag,
динамические селекторы и данные, полный CSS parser, иные параметры,
доступ к сети/файлам, выполнение текста и генерация HTML/JS.
Не заявляется совпадение предупреждений, traceback или прочих API.
Не помещайте секреты в литералы.

Эталон: официальные wheels для [soupsieve 4.1.6](https://pypi.org/project/soupsieve/4.1.6/),
[beautifulsoup4 4.15.0](https://pypi.org/project/beautifulsoup4/4.15.0/) и
typing_extensions 4.16.0:
- soupsieve-4.1.6-py3-none-any.whl SHA-256 `85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808`
- beautifulsoup4-4.15.0-py3-none-any.whl SHA-256 `d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9`
- typing_extensions-4.16.0-py3-none-any.whl SHA-256 `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`

Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## html5lib: ограниченные плоские HTML-фрагменты (1.1)

~~~python
from html5lib import parseFragment
print(len(parseFragment('до <p>Текст</p> после <span></span>')))  # 2
print(parseFragment('<P>Привет</p>')[0].tag)  # {http://www.w3.org/1999/xhtml}p
print(parseFragment('<b></b><I>Hi</i>', namespaceHTMLElements=False)[-1].tag)  # i
print(parseFragment('<span></span>')[0].text)  # None
~~~

`parseFragment`: один позиционный литерал Unicode str длиной не
более 65536 UTF-8 байт, необязательный литеральный bool параметр
namespaceHTMLElements (по умолчанию True). Только непосредственные
`len(parseFragment(...))` (встроенный len без затенения)
или `parseFragment(...)[индекс].tag/.text`: литеральный целый
индекс без bool от -4096 до 4096, включая отрицательные индексы.
Хранение фрагмента/элемента и другие обращения не поддерживаются.

До 4096 плоских соседних элементов с явными парными открывающими и
закрывающими тегами из div/span/p/b/i/em/strong/u; ASCII регистр тегов
неважен. Разрешены SP/TAB/LF/CR перед >, без атрибутов или вложенных
элементов. Только сырой текст из XML 1.0-совместимых Unicode scalar
символов, CRLF/CR преобразуются в LF. Внешний и межэлементный текст
не влияет на количество детей и их .tag/.text. .tag — имя в нижнем
регистре с префиксом пространства имён XHTML по умолчанию;
namespaceHTMLElements=False возвращает только имя. .text — текст
между парными тегами, либо None для пустого. Порядок детей сохраняется.

Нет ссылок на символы/сущности, комментариев, DTD, PI/CDATA, атрибутов,
самозакрывающихся/void элементов, вложения, произвольных тегов,
исправления malformed HTML, bytes, вычисляемого входа, кастомного
container/treebuilder, других параметров, скриптов и I/O. Особая
разметка и ссылки отклоняются до структурного разбора. Rust заново
разбирает весь документ ограниченным конечным разбором; неподдерживаемая
структура завершается собственной диагностикой, неверный индекс —
IndexError с проверенным текстом child index out of range. Это не полный
HTML5-парсер, не эквивалентность произвольных входов или traceback.

Эталон: официальные [html5lib 1.1](https://pypi.org/project/html5lib/1.1/),
[six 1.17.0](https://pypi.org/project/six/1.17.0/) и
[webencodings 0.6.1](https://pypi.org/project/webencodings/0.6.1/).
Колёса соответственно:
`html5lib-1.1-py2.py3-none-any.whl`, SHA-256
`0d78f8fde1c230e99fe37986a60526d7049ed4bf8a9fadbad5f00e22e58e041d`;
`six-1.17.0-py2.py3-none-any.whl`, SHA-256
`4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`;
`webencodings-0.6.1-py3-none-any.whl`, SHA-256
`7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b`.
Используются только как эталон через изолированный PYTHONPATH на
CPython 3.12.16 Linux x86_64; нативная программа не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## webencodings: канонические имена (0.6.1)

~~~python
from webencodings import lookup
label = " \tLATIN1 "
print(lookup(label).name)             # windows-1252
print(lookup("utf-16").name)          # utf-16le
print(lookup("ISO-2022-CN-EXT").name) # replacement
~~~

Непосредственная цепочка `lookup(one positional typed str).name`;
строка (включая переменную или результат поддерживаемой функции)
вычисляется ровно один раз, размер 0..4096 байт UTF-8.
Нативная таблица версии 0.6.1 содержит все 228 псевдонимов и 40
канонических имён из зафиксированного колеса. Нормализация удаляет
только краевые ASCII SP/HT/LF/FF/CR и приводит ASCII A-Z к a-z;
остальные Unicode-символы не преобразуются. Например, ASCII и
latin1 — windows-1252, старые имена ISO-2022-KR — replacement.
Никакой загрузки/вызова кодека, декодирования байтов или кодирования
не происходит. Для неизвестной метки в пределах размера эталонная
цепочка обращается к None.name; нативная программа завершает работу
кодом 1 с сообщением
`AttributeError: 'NoneType' object has no attribute 'name'`
и исходной позицией, без обещания полной трассировки или перехвата.
Превышение ограничения — отдельная нативная диагностика.
Самостоятельный lookup, сохранение Encoding, codec_info, иные
методы/API/аргументы, bytes и lone surrogates не поддерживаются.

Эталон: официальный [webencodings 0.6.1](https://pypi.org/project/webencodings/0.6.1/),
`webencodings-0.6.1-py3-none-any.whl`, SHA-256
`7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b`.
Фактические пары меток и имён извлечены из `webencodings/labels.py`
(SHA-256 `910e9cca23c84d58824c6dea4fba3a27947fa077adfa3841cdc9293168d27277`).
Нативный код поиска написан отдельно, уведомление BSD-3-Clause
сохранено в нативном файле и в сгенерированном Rust. При распространении
скомпилированных программ нужно сохранить приведённое ниже уведомление
в документации/сопроводительных материалах. Эталон только для тестов;
Rust не требует Python или сторонних crate. Сверка на CPython 3.12.16,
Rust 1.96 Linux x86_64; Windows не проверен.

### Лицензия таблицы webencodings

~~~text
BSD 3-Clause License

Copyright (c) 2012, Simon Sapin
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
~~~

## cssselect: ограниченный CSS → XPath (1.6.0)

~~~python
from cssselect import GenericTranslator
print(GenericTranslator().css_to_xpath("div.note"))
selector = "a.link#item"
print(GenericTranslator().css_to_xpath(selector))
~~~

Непосредственный вызов GenericTranslator().css_to_xpath(str), ровно
один позиционный аргумент с типом str; конструктор без параметров.
Префикс только стандартный `descendant-or-self::`, передавать
prefix нельзя. Один составной селектор ASCII 1..1024 байт:
необязательное имя тега или универсальный '*', затем от 0 до 16
квалификаторов .class или #id; хотя бы тег или квалификатор.
Все идентификаторы `[A-Za-z_][A-Za-z0-9_-]{0,63}`.
Регистр сохраняется, в том числе в тегах. Квалификаторы могут
повторяться; условия объединяются в исходном порядке,
левоассоциативно, с точными скобками, пробелами и кавычками
GenericTranslator 1.6.0. Литеральные селекторы проверяются в
трансляторе; динамическое выражение вычисляется один раз и
нативный Rust независимо проверяет и разбирает его. Неподдерживаемый
динамический селектор завершает программу с диагностикой границы
подмножества и координатой исходника. Точное совпадение исключений
вне подмножества и traceback не заявляется.

Без пробелов, комбинаторов, групп, namespace, escape-последовательностей,
селекторов атрибутов, псевдоклассов/псевдоэлементов, внешних
источников, сохранённых объектов транслятора, kwargs, иных API.
Результат — только строка XPath. Нет XPath evaluator/DOM,
исполнения селектора, доступа к файлам или сети.

Эталон: официальный [cssselect 1.6.0](https://pypi.org/project/cssselect/1.6.0/),
`cssselect-1.6.0-py3-none-any.whl`, SHA-256
`6df6eab9b264c0f2092a6e386b33610e1684a25e27925ecebe25e3d97cbf3525`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## cssselect2: ограниченный список селекторов и specificity (0.10.1)

~~~python
from cssselect2 import compile_selector_list
print(len(compile_selector_list('div.note, #important, *')))  # 3
s = compile_selector_list('div.note#main.note')[0].specificity
print(s, s[-2], len(s))  # (1, 2, 1) 2 3
print(compile_selector_list('p, *')[-1].specificity)  # (0, 0, 0)
~~~

`compile_selector_list` принимает один позиционный литерал ASCII str
от 1 до 4096 байт. Только непосредственный индекс списка с проекцией
`.specificity` или незатенённый встроенный len(...).
1..64 простых составных селектора, разделённых запятыми. В начале
необязательный идентификатор типа или *, после него от 0 до 64
суффиксов #id/.class; если нет типа или *, обязателен хотя бы один
суффикс. Все идентификаторы — `[A-Za-z_][A-Za-z0-9_-]{0,127}`.
CSS whitespace (SP, TAB, LF, CR, FF) только снаружи составного
селектора и вокруг запятых. Порядок списка сохраняется, повторные
#id/.class учитываются отдельно. Специфичность — точный кортеж из
трёх целых (число id, число class, число type), * даёт ноль.

Индекс списка — литеральный non-bool int от -64 до 64, включая
отрицательный. Полученный неизменяемый кортеж можно сохранить,
печатать, преобразовать в str, вызвать len/bool и прочитать
по литеральному non-bool signed i128 индексу. Присваивание ссылки
на кортеж сохраняет исходные значения. Некорректный индекс завершает
выполнение с текстом IndexError из эталона (для индекса кортежа
за диапазоном целого размерности указателя — отдельный текст
cannot fit 'int' into an index-sized integer); проверен Linux x86_64.
Сравнения кортежей целиком, unpacking, срезы и мутации не поддерживаются.

Нет произвольного matching или DOM, combinators, псевдоклассов,
псевдоэлементов, атрибутов, namespaces, CSS escapes/comments,
Unicode-идентификаторов, динамического ввода, хранения
скомпилированных селекторов, параметров и иных API. Rust заново
разбирает ограниченный список, а не вызывает CSS-компилятор.
Некорректный или неподдерживаемый синтаксис завершается собственной
диагностикой; точная эквивалентность SelectorError/traceback и полного
парсера не заявляется.

Эталон: официальные [cssselect2 0.10.1](https://pypi.org/project/cssselect2/0.10.1/),
[tinycss2 1.5.1](https://pypi.org/project/tinycss2/1.5.1/) и
[webencodings 0.6.1](https://pypi.org/project/webencodings/0.6.1/).
Колёса соответственно:
`cssselect2-0.10.1-py3-none-any.whl`, SHA-256
`25cc4494d55985d6a6da359be48da6ce98c28dcbafa2314c383ace3fc32ec868`;
`tinycss2-1.5.1-py3-none-any.whl`, SHA-256
`3415ba0f5839c062696996998176c4a3751d18b7edaaeeb658c9ce21ec150661`;
`webencodings-0.6.1-py3-none-any.whl`, SHA-256
`7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b`.
Используются только как эталон через изолированный PYTHONPATH на
CPython 3.12.16 Linux x86_64; нативная программа не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## tinycss2: метаданные простых деклараций (1.5.1)

~~~python
from tinycss2 import parse_declaration_list as parse
print(len(parse("color:red; Width:12px !IMPORTANT", skip_whitespace=True, skip_comments=True)))  # 2
print(parse("color:red; Width:12px !IMPORTANT", skip_whitespace=True, skip_comments=True)[-1].lower_name)
print(parse("color:red; Width:12px !IMPORTANT", skip_whitespace=True, skip_comments=True)[-1].important)
print(parse("a:b;\r\n width:1px", skip_whitespace=True, skip_comments=True)[1].source_line)
~~~

Ровно один позиционный литеральный str (0..4096 байт ASCII)
и оба явных литеральных True параметра `skip_whitespace=True`,
`skip_comments=True` в любом порядке. Ввод — печатные ASCII и
SP/HT/LF/CR/FF; перед разбором CRLF/CR/FF нормализуются в LF.
От 0 до 64 деклараций вида `name:value [!important]`,
разделённых точкой с запятой (допустимы пустые разделители и
последняя точка с запятой). Пробелы SP/HT/LF вокруг имени, двоеточия,
значения, ! и important опциональны; important без учёта ASCII регистра.

Имя — один ASCII CSS идентификатор:
`[A-Za-z_][A-Za-z0-9_-]*`, `-[A-Za-z_][A-Za-z0-9_-]*`
или `--[A-Za-z0-9_-]*`, длина до 128 байт.
Значение — ровно один такой идентификатор, либо десятичное число
с необязательным знаком (целые цифры, цифры.цифры или .цифры) с
необязательным суффиксом идентификатора или %, либо # с 3, 4, 6, 8
шестнадцатеричными цифрами. Значение до 128 байт. Это синтаксическое
подмножество; вычисление чисел, семантика свойства, применение
CSS и полноценная токенизация не выполняются.

Непосредственные `len/bool` (встроенные, не переопределённые)
или литеральный signed индекс в границах (включая отрицательный)
и одно из полей `.name/.lower_name/.important/.source_line/.source_column`.
Оригинальный регистр имени сохраняется; lower_name ASCII-lower;
позиции строки/столбца начинаются с 1 и соответствуют
началу имени после нормализации, табуляция считается одним столбцом.
Нативный Rust заново разбирает исходный литерал, статическая
проверка отклоняет недопустимую грамматику/индекс.
Комментарии, даже при skip_comments=True, escape-последовательности,
не-ASCII CSS, строки, несколько токенов значения, функции/URL,
блоки, вложенные правила, ресурсы, динамический ввод, сохранение
объектов/списка и прочие API внутри подмножества не поддерживаются.
Полной эквивалентности CSS-токенизатора, ParseError или его
диагностики не заявляется. Секреты в литерале попадут в Rust.

Эталон: официальный [tinycss2 1.5.1](https://pypi.org/project/tinycss2/1.5.1/),
`tinycss2-1.5.1-py3-none-any.whl`, SHA-256
`3415ba0f5839c062696996998176c4a3751d18b7edaaeeb658c9ce21ec150661`;
эталонная зависимость [webencodings 0.6.1](https://pypi.org/project/webencodings/0.6.1/)
`webencodings-0.6.1-py3-none-any.whl` SHA-256
`7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b`.
Сверка на CPython 3.12.16 и Rust 1.96 Linux x86_64.
Колёса только для тестов; готовая программа не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## Markdown: ограниченные ATX-заголовки и абзацы (3.11.4)

~~~python
from markdown import markdown
print(markdown("# Заголовок\n\nОбычный текст & ещё текст."))
print(markdown("## Пример ##\nA < B > C"))
~~~

Один позиционный литерал Unicode scalar str до 4096 байт UTF-8,
не более 64 нормализованных строк (включая конечную пустую строку).
CRLF и CR переводятся в LF; пустая строка может содержать 0..3
ASCII-пробела. Допускаются ATX-заголовки в начале строки:
1..6 символов '#' + один или несколько ASCII-пробелов + непустой
обычный текст; пробелы по краям тела заголовка удаляются.
Необязательные 1..6 закрывающих '#' после пробела (пробелов) должны
располагаться строго в конце исходной строки, без последующих пробелов.
В обычных строках нет начального отступа, допускается максимум один
конечный ASCII-пробел; подряд идущие обычные строки объединяются в
абзац, разделяемый пустой строкой или заголовком. Soft LF между
строками абзаца сохраняется. Запрещены начало обычной строки с
одного из - + > =, или десятичные ASCII-цифры сразу перед '. '.

Обычный текст (после удаления пробелов у заголовка): запрещены
`# * _ [ ] ~`, обратная косая черта, backtick; '<' допускается
только перед ASCII-пробелом, '&' только перед ASCII-пробелом или
в конце. Запрещены URL-like подстроки ://, www., mailto:, file:,
http:, https:, ftp: без учёта регистра. Контрольные ASCII-символы
(включая DEL) запрещены кроме CR/LF, равно как не-ASCII whitespace.
Текст экранируется в HTML (&, <, >); остальные допустимые символы
сохраняются. Результат — строка с фиксированными тегами p/h1…h6,
блоки через LF, без конечного LF. Не заявляется поддержка иных правил
Python-Markdown/CommonMark: нет raw HTML, ссылок, сущностей, списков,
таблиц, кавычек-цитат, отступов кода, inline-форматирования,
динамических данных, расширений, kwargs, иных API. Никаких внешних
ресурсов, рендеринга, выполнения кода или I/O.

Транслятор проверяет грамматику без стороннего parser, Rust независимо
разбирает исходный литерал и экранирует вывод. Не помещайте секреты
в литералы. Эталон: официальный [Markdown 3.11.4](https://pypi.org/project/Markdown/3.11.4/),
`markdown-3.11.4-py3-none-any.whl`, SHA-256
`2e30b19cead1968f391206e184ca67dfe6805c2eb8f383fb07b4dc90f8288075`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## markdown-it-py: CommonMark, ограниченные заголовки и списки (4.4.0)

~~~python
from markdown_it import MarkdownIt
print(MarkdownIt('commonmark').render('# Заголовок\n- Первый\n- Второй'), end='')
print(MarkdownIt('commonmark').render('2. Два\n\n3. Три'), end='')
~~~

Только непосредственный `MarkdownIt('commonmark').render(литеральный str)`,
один позиционный аргумент конструктора и один позиционный аргумент render,
без опций, env, плагинов и сохранённого парсера. 1..65536 UTF-8 байт,
CRLF и CR преобразуются в LF, до 512 строк (последний LF не создаёт
дополнительной строки); как минимум один заголовок или пункт списка.

Поддерживаются только плоские ATX-заголовки (1..6 знаков # и один пробел,
без закрывающих #) и простые списки без отступов:
`- `, `+ ` или `* `, либо каноническое десятичное число 0..999999999
(без ведущих нулей, кроме 0) и разделитель `. ` или `) `.
После маркера ровно один ASCII-пробел и непустой текст длиной ≤4096 UTF-8 байт.
Пустые строки содержат только ASCII-пробелы или ничего.
Пункты одного стиля/разделителя объединяются; пропуск пустой строки между
ними делает список loose (каждый пункт в p внутри li).
Смена стиля списка требует пустой строки или заголовка.
Первое число определяет start у ol, последующие числа не влияют;
start опускается при 1. Закрывающие теги и конечный LF соответствуют
проверенному CommonMark, а не Python-Markdown.

Тело начинается ASCII-буквой/цифрой или допустимым непробельным
Unicode scalar ≥ U+00A0 (диапазоны XML 1.0); ASCII-буквы, цифры,
пробелы и пунктуация `, . ! ? : ; ' " - + = ( ) >` внутри,
`&` только если непосредственно окружён ASCII-пробелами.
Нет непечатных C0/C1/DEL, табуляций, иных пробельных Unicode-символов,
пробела в конце текста. В теле пункта не допускается начальный
вложенный числовой маркер (1..9 цифр, затем точка или закрывающая
скобка и пробел или конец тела). &/greater-than/double-quote в
тексте экранируются, апостроф сохраняется. Нет остальных inline
правил, ссылок, URL-синтаксиса (например www., /, @), raw HTML, сущностей,
экранирования, кода, вложений, обычных абзацев, Setext, blockquotes,
импорта ресурсов, выполнения ввода, произвольных расширений или API.

Rust проверяет весь документ и заново формирует ограниченный HTML,
не вызывает Python. Неверный или неподдерживаемый синтаксис
завершается собственной диагностикой; общего CommonMark AST,
полной эквивалентности markdown-it-py или диагностики traceback нет.

Эталон: официальный [markdown-it-py 4.4.0](https://pypi.org/project/markdown-it-py/4.4.0/)
и [mdurl 0.1.2](https://pypi.org/project/mdurl/0.1.2/).
Колёса соответственно `markdown_it_py-4.4.0-py3-none-any.whl`, SHA-256
`54aabf22be5c222fb6267aa11bed4c616658c7cee1ba0dc9bd87a1e3258395ad`;
`mdurl-0.1.2-py3-none-any.whl`, SHA-256
`84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8`.
Эталонная сверка через изолированный PYTHONPATH на CPython 3.12.16
Linux x86_64; нативная программа не требует Python или сторонних crate.
Windows не проверен.

## mistune: обычные абзацы (3.4.0)

~~~python
from mistune import create_markdown
print(create_markdown()('Привет & мир\nВторая строка\n\nЕщё абзац'))
print(create_markdown()('x < y и "кавычки"'))
~~~

Ровно `create_markdown()(one positional literal str)`:
фабрика без аргументов или параметров, непосредственный вызов.
Литерал 0..4096 байт UTF-8 и до 64 строк (разбиение по LF
после CRLF/CR→LF, включая пустую строку в конце). Пустые строки
(0..3 пробела ASCII) отделяют абзацы. Непустая строка начинается
ASCII-буквой/цифрой или непробельным Unicode из диапазонов
U+00A0..D7FF, E000..FFFD, U+10000..10FFFF. В тексте печатные
ASCII, эти Unicode-скаляры без Unicode-пробельных символов и CR/LF.
Нет начального ASCII-пробела на непустой строке. Один конечный
ASCII-пробел удаляется; два и более отклоняются (нет hard break).

Отклоняются символы #, *, _, обратная кавычка, квадратные скобки,
обратная косая черта, ~, /, @, а также начальный цифровой маркер
с точкой или правой круглой скобкой перед пробелом/концом строки.
Отклоняются URL-подобные подстроки www., mailto:, file:, http:,
https:, ftp: без учёта ASCII-регистра. Символы < и & допустимы
только перед ASCII-пробелом или в конце строки. Нет заголовков,
списков, блока кода, inline markup, HTML, ссылок, сущностей,
расширений, опций, сохранённого парсера или динамического ввода.

Нативный Rust заново проверяет исходный литерал и соединяет
непустые строки абзаца LF, оборачивая в <p>...</p> с конечным LF.
Пустой документ даёт пустую строку. Экранируются &, <, >, двойная
кавычка как &amp;, &lt;, &gt;, &quot;; апостроф не меняется.
Пробелы внутри строк сохраняются. Полная эквивалентность Markdown
и его диагностики/безопасности вне этого подмножества не заявляется.
Секреты в литерале попадут в Rust.

Эталон: официальный [mistune 3.4.0](https://pypi.org/project/mistune/3.4.0/),
`mistune-3.4.0-py3-none-any.whl`, SHA-256
`d03cec4c8620f21517a996d82d14f3b59c30d79bda2cc6c56bd32b839f18ce6b`.
На CPython 3.12 зависимостей пакета не требуется; сверка
на CPython 3.12.16 и Rust 1.96 Linux x86_64.
Колесо только для тестов; готовая программа не требует Python
или сторонних Rust-библиотек. Windows не проверен.

## MarkupSafe: ограниченный escape и неизменяемый Markup (3.0.4)

~~~python
from markupsafe import escape
value = escape("<a> & пример")
print(value, len(value), bool(value))
print(escape(value))        # повторное экранирование не меняет текст
print(escape(str(value)))   # обычная строка экранируется заново
~~~

Один позиционный типизированный Unicode scalar str до 4096 байт UTF-8;
точная таблица замен: & → &amp;, < → &lt;, > → &gt;, апостроф → &#39;,
кавычка → &#34;. Остальные Unicode scalar, включая NUL и управляющие
символы, сохраняются как в эталоне. Результат — отдельный неизменяемый
тип Markup до 20480 байт, не обычный str: разрешены вывод, str, plain
f-string интерполяция без спецификации формата, len (число Unicode
scalar), bool/условие, псевдонимы и переназначение того же типа.
escape(Markup) сохраняет экранированный текст без повторной обработки
даже если результат длиннее 4096 байт. str(Markup) выдаёт обычную
строку и следующий escape заново применяет лимит и замены.
Вычисление аргумента ровно один раз; слишком большой литерал отклоняется
при трансляции, динамическая строка проверяется нативно.

Не поддерживаются конструктор Markup, произвольная маркировка строки
без экранирования, объекты/__html__, kwargs, опции, хуки, методы,
сравнения/identity, конкатенация, индексы/итерация, шаблоны, rendering,
I/O. Это узкая операция экранирования текста, не общий HTML sanitizer,
не безопасность во всех контекстах HTML/JS/URL, не полная библиотека.
Только проверенные нативные операции без Python.

Эталон: официальный [MarkupSafe 3.0.4](https://pypi.org/project/MarkupSafe/3.0.4/),
wheel `markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`,
SHA-256 `8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581`.
Распакован только для эталонной сверки C _speedups на CPython 3.12.16 и
Rust 1.96 Linux x86_64, без установки; Windows не проверен.
Никаких Python-зависимостей у результата.

## Jinja2: ограниченный шаблон с autoescape (3.1.6)

~~~python
from jinja2 import Environment
name = '<Руслан & друзья>'
print(Environment(autoescape=True).from_string('Привет, {{ name }}!').render(name=name))
~~~

Только непосредственная цепочка `Environment(autoescape=True).from_string(литеральный str).render(name=обычный str)`.
У конструктора единственный обязательный keyword autoescape=True (буквальное bool),
from_string принимает единственный позиционный литерал str, render — один keyword
name с выражением поддержанного обычного типа str, вычисляемым один раз.
Хранение объектов Environment/Template, Markup и подстановка нестроковых объектов
не поддерживаются.

Оба входа до 65536 UTF-8 байт (пустые допустимы). Шаблон содержит только литеральный
Unicode-текст и не более 256 точных вхождений `{{ name }}`; фигурные скобки в других
местах, угловые скобки, C0/C1/DEL, кроме TAB/CR/LF, запрещены. CRLF/CR в шаблоне
нормализуются в LF, удаляется ровно один завершающий LF. В имени все Unicode
scalar допустимы; управляющие символы, EOL и пробелы не изменяются.
Подстановка экранирует & < > ' " по MarkupSafe: &amp; &lt; &gt; &#39; &#34;.
Литеральный текст шаблона сохраняется, имя не интерпретируется как новый шаблон.
Готовая строка ограничена 1048576 UTF-8 байтами.

Rust не исполняет введённый шаблон, не использует Jinja2/CPython во время работы,
не имеет загрузчиков, атрибутов, вызовов, фильтров, циклов, блоков, комментариев,
рефлексии, произвольных шаблонов/ресурсов или сторонних расширений.
Неподдерживаемые конструкции завершаются отдельной диагностикой;
это не универсальный шаблонизатор и не HTML-санитайзер.

Эталон: официальный [Jinja2 3.1.6](https://pypi.org/project/Jinja2/3.1.6/)
и [MarkupSafe 3.0.4](https://pypi.org/project/MarkupSafe/3.0.4/).
Колёса `jinja2-3.1.6-py3-none-any.whl`, SHA-256
`85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67`;
`markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`,
SHA-256 `8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581`.
Эталон проверен через изолированный PYTHONPATH на CPython 3.12.16 Linux x86_64,
нативный Rust без сторонних crate или Python. Windows не проверен.

## Mako: безопасное ограниченное подставление имени (1.4.3)

~~~python
from mako.template import Template
name = "мир"
print(Template("Привет, ${name}!\r\n").render(name=name))
~~~

Непосредственная цепочка `Template(one positional literal str).render(name=typed ordinary str)`.
Поддерживаются импорты `from mako.template import Template [as T]`,
`import mako.template [as t]`, `from mako import template [as t]`.
Самостоятельный объект Template, bare import mako и другие импорты/API
не поддерживаются. Ровно один позиционный литерал конструктора,
один именованный аргумент name при render, без прочих параметров.

Шаблон и значение name — каждый не более 65536 байт UTF-8,
результат не более 1048576 байт UTF-8. До 256 вхождений
точного токена `${name}` (включая соседние токены), допускается
0 токенов. Обычная строка значения вычисляется ровно один раз,
даже если в шаблоне нет подстановки. Нативный Rust заново
проверяет исходный литерал и подставляет значение как текст,
без повторной интерпретации. Сохраняются CRLF/CR/LF, TAB и
BOM, без нормализации или добавления финального LF.
Вне точных токенов в литерале запрещены угловые скобки, #, %,
обратная косая черта, $, фигурные скобки, C0/C1/DEL кроме
TAB/LF/CR; одиночные surrogate не допускаются.
Все выражения, атрибуты, вызовы, фильтры, любые директивы
шаблонизатора, Python-код, импорты из шаблона, loaders, внешние
ресурсы и динамические шаблоны отвергаются до генерации Rust.
Лимит значения и результата проверяется во время исполнения
с отдельной явной диагностикой.

**Экранирование не производится:** как и стандартный Mako,
подстановка передаётся совершенно без изменения, включая
угловые скобки, Unicode и управляющие символы.
Не вставляйте результат в HTML с недоверенным значением name
без отдельного корректного контекстного экранирования.
Не помещайте секреты в литерал: они будут в исходном Rust.
Полной эквивалентности Mako или его модели безопасности
не заявляется.

Эталон: официальный [Mako 1.4.3](https://pypi.org/project/Mako/1.4.3/),
`mako-1.4.3-py3-none-any.whl`, SHA-256
`723296007c870bfd6b3f0c3230dba7198096e5269297ebf5e4eff9e7ffa39d4f`;
для эталона [MarkupSafe 3.0.4](https://pypi.org/project/MarkupSafe/3.0.4/)
`markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`
SHA-256 `8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581`.
Запуск эталона производится только с синтетическими
проверенными литералами данной безопасной грамматики;
неизвестные/отклоняемые шаблоны эталоном не исполняются.
Сверка на CPython 3.12.16 и Rust 1.96 Linux x86_64.
Готовая программа не требует Python или сторонних Rust-библиотек.
Windows не проверен.

## Pygments: ограниченная лексика простых присваиваний (2.21.0)

~~~python
from pygments import lex
from pygments.lexers import PythonLexer
print(len(list(lex("x = -42", PythonLexer()))))
print(str(list(lex("x = -42", PythonLexer()))[0][0]))
print(list(lex("x = -42", PythonLexer()))[-2][1])
~~~

Один позиционный ASCII-литерал 1..4096 байт, 1..16 непустых
строк-присваиваний. CRLF и CR переводятся в LF, необязательный один
конечный LF. Каждая строка имеет вид: ASCII SP/TAB*, имя
[a-z][a-z0-9_]{0,63}, SP/TAB*, '=', SP/TAB*, необязательный знак +/-
без следующего пробела, каноничное десятичное целое (0 или 1..64 цифры
с первой цифрой 1..9), SP/TAB*. Не разбирает значение числа,
а сохраняет его как текст токена. Имена исключают следующие специальные
слова и ключевые слова:
abs, aiter, all, and, any, as, assert, async, await, bin, bool, break, breakpoint, bytearray, bytes, callable, chr, class, classmethod, cls, compile, complex, continue, def, del, delattr, dict, dir, divmod, elif, else, enumerate, eval, except, filter, finally, float, for, format, from, frozendict, frozenset, getattr, global, globals, hasattr, hash, hex, id, if, import, in, input, int, is, isinstance, issubclass, iter, lambda, len, list, locals, map, max, memoryview, min, next, nonlocal, not, object, oct, open, or, ord, pass, pow, print, property, raise, range, repr, return, reversed, round, self, sentinel, set, setattr, slice, sorted, staticmethod, str, sum, super, try, tuple, type, vars, while, with, yield, zip.
Известные match и case допустимы только в таком присваивании.
Нативно выдаются Token.Name, Token.Operator, Token.Literal.Number.Integer,
Token.Text (группа горизонтальных пробелов/табуляций) и Token.Text.Whitespace
(один LF в конце каждой строки), в точном порядке эталона.

Поддерживаются только непосредственные проекции: len(list(lex(...))),
list(lex(...))[известный целочисленный литерал индекса][1] (текст),
str(list(lex(...))[известный целочисленный литерал индекса][0])
(строковое имя типа токена). Отрицательный индекс списка допустим,
если он в пределах, bool и динамические индексы отклоняются.
Требуются незатенённые встроенные list/len/str и непосредственный
PythonLexer() без аргументов, импортированный именно из pygments.lexers.
Импорт lex из pygments или обычный import pygments (и их псевдонимы).
Нет хранимых генераторов/лексеров/списков/кортежей/TokenType,
другого синтаксиса Python, динамического исходника, опций, расширений,
подсветки/форматирования, выполнения кода, файлов, I/O и иных API.
Транслятор проверяет грамматику и индекс, Rust независимо лексирует.

Эталон: официальный [Pygments 2.21.0](https://pypi.org/project/Pygments/2.21.0/),
wheel `pygments-2.21.0-py3-none-any.whl`, SHA-256
`2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## Docutils: ограниченные заголовки reStructuredText (0.23.2)

~~~python
from docutils.core import publish_parts
print(publish_parts('Привет мир\n==========', writer_name='html5',
    settings_overrides={'file_insertion_enabled': False, 'raw_enabled': False,
                        'stylesheet_path': '', 'embed_stylesheet': False,
                        'halt_level': 2, '_disable_config': True})['html_title'])
~~~

Только непосредственная проекция `publish_parts(...)[литеральный 'title' или 'html_title']`
с одним позиционным литералом source str или keyword source, обязательным keyword
writer_name='html5' и точным литеральным словарём шести уникальных параметров
settings_overrides, показанным выше (любой порядок ключей; строго указанные типы/значения).
Параметры отключают raw, файловые включения, чтение конфигурации пользователя и
загрузку/встраивание stylesheet; эталонный HTML writer использует только свой
встроенный шаблон из официального колеса. Прямой вызов с сохранением parts,
другие ключи, parser/writer, настройки, загрузчики или динамический ввод не поддерживаются.

Source до 4096 UTF-8 байт; CRLF/CR нормализуются в LF, ровно две строки
(заголовок и подчёркивание) с необязательным конечным LF. Заголовок 1..512
символов, начинается и заканчивается ASCII-буквой/цифрой или русской буквой
А-Я/а-я/Ё/ё; внутри те же символы, ASCII-пробел и знаки
`, . ! ? ' " ( ) + - = &`. Не допускается www. (в любом ASCII-регистре),
остальные символы, пустые строки, абзацы, директивы, пути, URL, ссылки,
подстановки, inline/raw markup, Unicode прочих диапазонов или отступы.
Подчёркивание состоит только из знаков = либо только из знаков -
от числа символов заголовка до 512 включительно. `title` — экранированный
текст (& и двойная кавычка → &amp; и &quot;, апостроф сохраняется);
`html_title` — тот же текст внутри фиксированного h1 class="title" и LF.

Нативный Rust проверяет весь литерал и формирует строку без CPython,
сторонних crate, DOM, чтения файлов, сети или выполнения содержания.
Неподдерживаемые конструкции завершаются отдельной диагностикой;
это не универсальный рендерер reStructuredText и не эквивалент безопасности Docutils.

Эталон: официальный [Docutils 0.23.2](https://pypi.org/project/docutils/0.23.2/),
колесо `docutils-0.23.2-py3-none-any.whl`, SHA-256
`6a1fd7a2f948c0f79c004e7667a1e33a7bd201c3eacdcdede797bf5d5ac23d57`.
Изолированный PYTHONPATH, извлечён только пакет docutils из проверенного колеса
для чтения встроенного шаблона, CPython 3.12.16 Linux x86_64.
Windows не проверен.

## Pillow: ограниченный RGB-пиксель (13.0.0)

~~~python
from PIL import Image
pixel = Image.new("RGB", (4, 3), (15, 128, 255)).getpixel((3, 2))
print(pixel)  # (15, 128, 255)
~~~

Только непосредственная цепочка `Image.new('RGB', (width,height), (r,g,b)).getpixel((x,y))`.
Поддерживаются `from PIL import Image [as I]` и `import PIL.Image [as I]`.
Все параметры — позиционные константы, кортежи точной длины, обычные
целые литералы (без bool/унарных операций). Ширина/высота 1..256, каналы
0..255, координаты неотрицательные внутри изображения. Все неподдержанные
формы отвергаются до генерации Rust. Нативное Rust-представление
одноцветного изображения хранит размеры и цвет, не выделяет массив,
поскольку все пиксели одинаковы. Проверка границ повторяется во время
исполнения. Возвращаемый кортеж поддерживает присваивание, алиасы,
print/str/len/bool и знаковый литеральный индекс (включая отрицательный).
Сравнения целого кортежа и прочие операции с ним не поддерживаются.

Нет сохранения PNG, декодирования, файлового ввода/вывода, других режимов,
динамических аргументов, хранимого объекта Image, мутации, ImageDraw или
произвольного API Pillow. Это не полная реализация Pillow.

Эталон: официальный [Pillow 13.0.0](https://pypi.org/project/Pillow/13.0.0/),
`pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`.
Сверка с CPython 3.12.16 и Rust 1.96 Linux x86_64 на синтетических
изображениях, точные пиксели в debug и optimized сборках. Готовый Rust
не импортирует Pillow, не требует Python и сторонних библиотек.
Windows не проверен.

## ImageIO: ограниченное чтение RGB8 PNG из байтов (2.38.2)

~~~python
from imageio.v3 import imread
print(imread(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xe0\x12\x91\x03\x00\x00h\x00=T\x08\xa3\xf7\x00\x00\x00\x00IEND\xaeB`\x82', extension='.png', plugin='pillow').shape[0])
~~~

Один позиционный литерал bytes PNG до 1048576 байт, два обязательных
литеральных kwargs extension='.png' и plugin='pillow' в любом порядке.
Прямые проекции: .shape[литеральная ось -3..2] (height,width,3),
str(... .dtype) (uint8), int(...[литеральные row,column,channel])
с известными допустимыми знаковыми индексами; отрицательные индексы
от конца, bool/выражения/срезы запрещены. Результаты проекций — обычный
int/str, не ndarray/NumPy scalar/dtype. Поддерживаются import imageio,
import imageio.v3 (и псевдонимы), from imageio import v3,
from imageio.v3 import imread. Незатенённые int/str.

Строгий PNG RGB8 (color type 2), 1..256 пикселей по каждой оси,
битовая глубина 8, compression/filter/interlace method 0; сигнатура,
ровно IHDR из 13 байт, 1..1022 последовательных IDAT (суммарно непустой
поток), пустой IEND строго в конце; максимум 1024 chunks, CRC32 всех.
Без дополнительных chunks/метаданных, палитры/alpha, анимации, interlace,
других форматов, путей/файлов/сети, плагинов/настроек, динамических
данных, хранимых ndarray/dtype/scalar или прочих API.
Транслятор проверяет структуру/CRC/IHDR/индексы, нативный Rust заново
проверяет framing и CRC, использует ранее проверенный ограниченный zlib/
DEFLATE decoder: стандартное 32 KiB окно, без словаря, Adler32, точное
завершение потока и общий лимит распаковки 4 MiB. Размер распакованных
scanlines обязан быть height*(1+3*width). Фильтры 0..4, modulo 256,
row-major порядок RGB. Неверный поток/фильтр завершает нативную
программу собственной диагностикой; общего PNG decoder или полной
семантики Pillow/ImageIO/NumPy не заявляется.

Эталон: официальные [ImageIO 2.38.2](https://pypi.org/project/imageio/2.38.2/),
[Pillow 13.0.0](https://pypi.org/project/Pillow/13.0.0/),
[NumPy 2.5.5](https://pypi.org/project/numpy/2.5.5/).
Wheel SHA-256:
* imageio-2.38.2-py3-none-any.whl:
  d71174e7af8369a4f73525c5b1c0d2621eb2827ed3cfd7327560be02ac1b4084
* pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl:
  42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca
* numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl:
  704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507

Эталонные колёса только локально распакованы для сверки на CPython 3.12.16
и Rust 1.96 Linux x86_64, без установки; Windows не проверен.
Никаких Python-зависимостей у сгенерированной программы.

## PyPNG: ограниченное чтение grayscale8 PNG (0.20220715.0)

`from png import Reader`, `import png` или соответствующие алиасы.
Только непосредственные проекции `Reader(bytes=литерал bytes).read()`, без
других аргументов и настроек: размеры [0]/[1] или [-4]/[-3],
метаданные [3]/[-1] по литеральным ключам greyscale=True, alpha=False,
planes=1, bitdepth=8, interlace=0; вложенные проекции ['size'][0/1/-2/-1]
возвращают ширину/высоту. Сам словарь, tuple размера, reader или генератор
не сохраняются. Одна строка пикселей получается только через
`list(list(Reader(bytes=литеральный PNG).read()[2])[индекс])`
(или [-2] для генератора), при незатенённом list и знаковом литеральном
индексе -256..255. Результат — свежий обычный изменяемый list[int], поддержка
его дальнейших операций такая же, как у существующего list[int].
Индекс строки вне высоты приводит к IndexError.

Литерал PNG ≤1048576 байт, размеры 1..256 по каждой оси, 8-битный
grayscale color type 0, без interlace, compression/filter method 0.
Строгая сигнатура, один IHDR, от 1 до 1022 последовательных IDAT с непустым
суммарным потоком, замыкающий пустой IEND, всего ≤1024 chunks.
Все CRC, zlib header с 32KiB окном и без dictionary, DEFLATE framing,
Adler32, точная длина распакованных строк, фильтры 0..4, modulo-256
восстановление пикселей. Общий ограниченный inflater ≤4MiB.
Нет дополнительных chunks, trailing bytes, palette, transparency,
дополнительных форматов/цветовых пространств, динамического ввода,
файлов/сетей/ресурсов или стороннего исполнения. Проверяется весь
PNG для каждой проекции, в отличие от ленивого read() в Python;
у неверных/неподдерживаемых данных собственная диагностика subset.
Это не общий PNG-декодер и не гарантия совпадения ошибок PyPNG.

Эталон: официальный [PyPNG 0.20220715.0](https://pypi.org/project/pypng/0.20220715.0/),
колесо `pypng-0.20220715.0-py3-none-any.whl`, SHA-256
`4a43e969b8f5aaafb2a415536c1a8ec7e341cd6a3f957fd5b5f32a4cfeed902c`.
CPython 3.12.16 Linux x86_64 через изолированный PYTHONPATH; сверка
валидных синтетических PNG с действительным выводом нативного Rust в
debug/opt. Общий декодер ImageIO/PyPNG и существующий zlib/inflate
переиспользуются без CPython, crate или сторонних файлов на исполнении.
Windows не проверен.

## tifffile: ограниченный grayscale8 TIFF (2026.12.12)

~~~python
import tifffile
from io import BytesIO
print(int(tifffile.imread(BytesIO(b'II*\x00\x08\x00\x00\x00\n\x00\x00\x01\x04\x00\x01\x00\x00\x00\x02\x00\x00\x00\x01\x01\x04\x00\x01\x00\x00\x00\x01\x00\x00\x00\x02\x01\x03\x00\x01\x00\x00\x00\x08\x00\x00\x00\x03\x01\x03\x00\x01\x00\x00\x00\x01\x00\x00\x00\x06\x01\x03\x00\x01\x00\x00\x00\x01\x00\x00\x00\x11\x01\x04\x00\x01\x00\x00\x00\x86\x00\x00\x00\x15\x01\x03\x00\x01\x00\x00\x00\x01\x00\x00\x00\x16\x01\x04\x00\x01\x00\x00\x00\x01\x00\x00\x00\x17\x01\x04\x00\x01\x00\x00\x00\x02\x00\x00\x00\x1c\x01\x03\x00\x01\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x00\xff'))[0, 1]))  # 255
~~~

Непосредственный вызов `tifffile.imread(io.BytesIO(literal bytes))`,
ровно один позиционный аргумент в каждом вызове. Поддерживаются
`import tifffile [as t]`, `from tifffile import imread [as R]`,
`import io [as i]`, `from io import BytesIO [as B]`.
Проекции: `.shape[axis]` (высота, ширина, знаковый литерал -2..1),
`str(... .dtype)` -> `uint8`, `int(...[row,col])` с двумя
известными знаковыми целыми литералами в границах, включая отрицательные
индексы Python. bool, переменные и другие выражения индексов не допускаются.
Пиксель — обычный int. Объект ndarray, dtype и NumPy-скаляр не сохраняются.

Строгая каноническая структура, не общий TIFF: Classic TIFF II/MM,
magic42, смещение IFD8. Ровно десять тегов в возрастающем порядке,
count1: LONG 256,257,273,278,279; SHORT 258,259,262,277,284 с нулевым
дополнением. Размеры 1..256; BitsPerSample8, Compression1,
PhotometricInterpretation1 (MinIsBlack), SamplesPerPixel1,
PlanarConfiguration1. Единственная полоса сразу после IFD (смещение134),
RowsPerStrip=height, StripByteCounts=width*height, next IFD0.
Длина ровно 134+width*height, без дополнительных байтов. Порядок
пикселей по строкам. Структурные проверки в компиляторе и в Rust при
каждой проекции; не исполняется Python-парсер входного файла.
Нет произвольных файлов, сетевых/внешних ресурсов, динамического ввода,
хранимых источников, иных тегов/форматов/сжатия, нескольких страниц,
плагинов, метаданных или мутации. Полная совместимость или универсальная
безопасность TIFF-декодера не заявляется.

Эталон: официальные [tifffile 2026.12.12](https://pypi.org/project/tifffile/2026.12.12/)
и [NumPy 2.4.4](https://pypi.org/project/numpy/2.4.4/), совместимые
с CPython 3.12.16 Linux x86_64:
`tifffile-2026.12.12-py3-none-any.whl`, SHA-256 `3330e1fcafb4ac7f00f0519195fde10943bd2f35615b6ef3985a79e6ddbb5fb2`;
`numpy-2.4.4-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `81f4a14bee47aec54f883e0cad2d73986640c1590eb9bfaaba7ad17394481e6e`.
Используются только синтетические известные изображения ограниченной
грамматики; malformed-входы не исполняются эталоном. Сравнение точных
пикселей, размеров, dtype в Rust 1.96 debug/optimized; готовый Rust
не требует Python/NumPy и сторонних библиотек. Windows не проверен.

## ImageIO-FFmpeg: ограниченный нативный счётчик кадров AVI (0.8.2)

~~~python
from imageio_ffmpeg import count_frames_and_secs
print(count_frames_and_secs('clip.avi')[0])
print(count_frames_and_secs('clip.avi')[1])
~~~

Один позиционный литерал строго 'clip.avi', непосредственная проекция
[0]/[-2] числа кадров (обычный int) или [1]/[-1] длительности
(обычный float); signed literal + также допустим, bool/выражения/срезы
и хранимый кортеж не поддерживаются. Для исполнения требуется Linux
x86_64 и локальный синтетический клип в текущем каталоге владельца
строго с mode 0700. Файл принадлежит текущему euid, regular,
без symlink/hardlink (nlink=1), не более 4194304 байт; O_PATH/NOFOLLOW
проверяет entry без открытия FIFO/device. Проверенный inode повторно
открывается для чтения через локальный procfs /proc/self/fd,
проверяются идентичность, размер и времена изменений до/после чтения.
Без записи, сети, произвольных путей или подпроцессов; не допускается
изменение файла/каталога одновременно тем же UID. Трансляция не
открывает clip.avi. Другие платформы диагностируются нативно.

Только точный синтетический RIFF AVI form: LIST hdrl с avih (56 байт),
LIST strl со strh (56) и strf (40), далее LIST movi с ровно n chunks
00db и без остального (нет idx1, аудио, metadata/JUNK, trailing data).
Width/height 1..64, n 1..256, fps один из 1,2,4,5,10,20,25,50,100.
24-bit BGR bottom-up DIB (видс/handler 'DIB '), строка выровнена до
4 байт, точный размер frame = stride*height. Native Rust проверяет
все поля заголовков, declared RIFF/chunk lengths, размеры кадров и
фактическое число кадров. avih: microseconds=1000000/fps,
maxbytes=frame_size*fps, streams=1, suggested_buffer=frame_size,
totalframes=n, размеры w,h, прочие поля 0. strh: vids/DIB, scale=1,
rate=fps,length=n,suggested_buffer=frame_size,quality=0xffffffff,
rcFrame=(0,0,w,h), прочие поля 0. strf: BITMAPINFOHEADER size40,
positive w,h, planes1, bitcount24, compression0,
sizeImage=frame_size, прочее0. Длительность n/fps, для этих fps
точность сотых секунды соответствует эталону. Это не универсальный
AVI parser или видеодекодер, не поддержка FFmpeg runtime, кодеков,
metadata, произвольных файлов, конвертации, воспроизведения или API.

Эталон: официальный [imageio-ffmpeg 0.8.2](https://pypi.org/project/imageio-ffmpeg/0.8.2/),
wheel `imageio_ffmpeg-0.8.2-py3-none-manylinux_2_28_x86_64.whl`, SHA-256
`4749aa8d7c46c0c194373e97d0dba0b8cee66cd1c4fcea84a91ac37d46f79dc1`.
Включённый эталонный FFmpeg `ffmpeg-linux-x86_64-v9.0.2`, SHA-256
`0d709a0bed1a43f24cd2c420878c63afea4580671b6949ad19ed124572f3bc3d`,
запускался только для сравнения самостоятельно созданных синтетических
клипов CPython 3.12.16; Rust 1.96 Linux x86_64. Сгенерированная
программа не требует FFmpeg, Python или сторонних crate.

## FontTools: ограниченная cmap синтетической SFNT-фикстуры (4.69.1)

Только непосредственный `TTFont(io.BytesIO(литерал bytes), checkChecksums=2).getBestCmap()[литеральный int]`
(код Unicode scalar, nonbool), или `len(TTFont(...).getBestCmap())`
с незатенённым len. `import fontTools.ttLib`, `from fontTools import ttLib`,
`from fontTools.ttLib import TTFont` и алиасы, io.BytesIO/импорт BytesIO.
Конструктор TTFont принимает только один позиционный inline BytesIO, который
получает один позиционный литерал bytes, и обязательный keyword checkChecksums=2.
Нет хранения объекта TTFont, BytesIO или cmap, других методов/опций/словарей.
Отсутствующий допустимый код вызывает KeyError с десятичным номером.

Поддерживаются только самостоятельно сгенерированные минимальные TrueType
SFNT-фикстуры без контуров (генератор в tests/fonttools_conformance.py),
не произвольные шрифты. Wire ≤16384 байт, SFNT1.0, ровно шесть таблиц
cmap/glyf/head/loca/maxp/post в алфавитном порядке, канонические смещения
непересекающихся последовательных таблиц по границе четырёх байт,
нулевое заполнение, проверка всех checksum и общей суммы SFNT 0xb1b0afba
(head checksumAdjustment исключён из checksum самой таблицы).
Никаких дополнительных таблиц или trailing bytes.
head фиксированной структуры (version/revision1.0, magic0x5F0F3CF5,
unitsPerEm1000, Mac timestamps0xD0000000, bbox/macStyle/flags0,
lowestRecPPEM8, fontDirectionHint2, indexToLocFormat/glyphDataFormat0).
maxp v1.0: 1..64 глифов, остальные поля нулевые. Short loca содержит
numGlyphs+1 нулевых offsets, glyf полностью пустой. post format2.0
(остальные header fields нулевые), gid0 с name index0 (.notdef),
остальные — последовательные custom name indices начиная с258 и unique
ASCII glyph names по шаблону [A-Za-z][A-Za-z0-9_]{0,31}.
cmap: единственная Windows platform3 encoding10 subtable format12,
language0, 0..64 отсортированных singleton groups (start=end scalar
Unicode 0..0x10ffff без surrogates) с ненулевыми допустимыми glyph IDs.
Имя берётся из post. Строгие ограничения намеренно исключают обычные
шрифты, произвольные table formats, инструкции, контуры, shaping, GUI,
внешние assets, файлы, сеть или выполнение содержимого.
Неподдерживаемые структуры завершаются отдельной диагностикой subset.

Эталон: официальное чисто Python-колесо [FontTools 4.69.1](https://pypi.org/project/fonttools/4.69.1/)
`fonttools-4.69.1-py3-none-any.whl`, SHA-256
`20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835`.
Без необязательных зависимостей; эталонная сверка оригинальных синтетических
фикстур на CPython3.12.16 Linux x86_64 через изолированный PYTHONPATH.
Нативный Rust не требует CPython или сторонних crate. Windows не проверен.

## CairoSVG: вывод PNG одного прямоугольника (2.9.1)

~~~python
import base64
import cairosvg
print(base64.b64encode(cairosvg.svg2png(bytestring=b'<svg xmlns="http://www.w3.org/2000/svg" width="3" height="2"><rect x="1" y="0" width="2" height="2" fill="#12ABCF"/></svg>')).decode('ascii'))
~~~

Только точная непосредственная цепочка `print(base64.b64encode(cairosvg.svg2png(bytestring=literal bytes)).decode('ascii'))`
с одним позиционным аргументом print и стандартным завершающим LF.
Доступны модульные импорты и `from cairosvg import svg2png`,
`from base64 import b64encode` с алиасами, не затеняющими встроенные
имена. PNG и текст Base64 не хранятся и не допускают произвольной
интроспекции, сравнения байтов, размера/сжатия, альтернативных параметров
или иных операций. Вывод — строка Base64 для последующего внешнего
декодирования PNG. Обычные ранее поддержанные base64 API не изменены.

Литерал не более 256 байт, точный канонический ASCII SVG:
`<svg xmlns="http://www.w3.org/2000/svg" width="W" height="H"><rect x="X" y="Y" width="RW" height="RH" fill="#RRGGBB"/></svg>`.
Не меняются пробелы, кавычки, порядок атрибутов, теги. Целые размеры
W,H,RW,RH от 1 до 256, X,Y от 0 до 255; канонические десятичные
числа без знаков/ведущих нулей. Прямоугольник целиком внутри холста;
одноцветная непрозрачная заливка шестью шестнадцатеричными цифрами,
любой регистр. При полном покрытии RGB8, иначе RGBA8 и прозрачный
чёрный фон (внутри alpha255, снаружи alpha0). Нативная растеризация
целочисленных пикселей, PNG signature/IHDR/IDAT/IEND с CRC32,
filter0, zlib stored DEFLATE и Adler32, потом Base64. Все проверки
в компиляторе и в Rust; не запускаются XML-парсеры или Cairo в готовой
программе.

**Только семантика декодированного изображения:** размеры, режим и
точные пиксели совпадают с эталоном. PNG сжатие и метаданные могут
отличаться, поэтому байты/строка Base64 не обещаны одинаковыми.
Не поддерживаются другие SVG/XML, стили CSS, трансформации, ссылки,
сущности, DTD, сеть, файлы, внешние ресурсы, шрифты, динамические
литералы, произвольные параметры, другие поверхности и общий CairoSVG.
Это не утверждение общей совместимости или безопасности SVG-движка.

Эталон: официальный [CairoSVG 2.9.1](https://pypi.org/project/CairoSVG/2.9.1/)
с зафиксированными колёсами зависимостей:
- `cairocffi-1.7.1-py3-none-any.whl`, SHA-256 `9803a0e11f6c962f3b0ae2ec8ba6ae45e957a146a004697a1ac1bbf16b073b3f`
- `cairosvg-2.9.1-py3-none-any.whl`, SHA-256 `f91c5628e834be024a0ed4544d76261cd84016a4c73bcdf26c386495825c05a1`
- `cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, SHA-256 `c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf`
- `cssselect2-0.10.1-py3-none-any.whl`, SHA-256 `25cc4494d55985d6a6da359be48da6ce98c28dcbafa2314c383ace3fc32ec868`
- `defusedxml-0.7.1-py2.py3-none-any.whl`, SHA-256 `a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61`
- `pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`
- `pycparser-3.0-py3-none-any.whl`, SHA-256 `b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992`
- `tinycss2-1.5.1-py3-none-any.whl`, SHA-256 `3415ba0f5839c062696996998176c4a3751d18b7edaaeeb658c9ce21ec150661`
- `webencodings-0.6.1-py3-none-any.whl`, SHA-256 `7fab6269c8bf237c657876b52058ccb182e861518d1c695c1a9aaa8c1c105d5b`

Нативная библиотека Cairo 1.18.4 на Linux x86_64,
`libcairo.so.2.11804.4`, SHA-256 `55e6961d9c35923426aca75b85e10d69977428ffb6569719be13a87eb4fcab66`.
Эталонные колёса только для проверок, CPython 3.12.16; запускаются только
синтетические канонические SVG. Недопустимые источники не исполняются
эталоном. Rust 1.96 debug/optimized проверяет декодированные PNG
через строгий независимый PNG parser и закреплённый Pillow.
Готовая программа не требует Python, Cairo либо сторонних Rust-библиотек.
Windows не проверен.

## svgwrite: ограниченная сериализация одного rect (1.4.3)

~~~python
from svgwrite import Drawing
print(Drawing().rect(insert=(-1,2),size=(30,40),fill='#aBc123').tostring())
print(Drawing().rect((0,0),(1,2),fill='#AABBCC').tostring())
~~~

Непосредственный вызов Drawing() без аргументов, затем rect с ровно
тремя именованными insert=(x,y), size=(w,h), fill='#RRGGBB' в любом
порядке, или двумя позиционными кортежами insert,size и одним
fill keyword; затем tostring() без аргументов. Кортежи — литералы
ровно из двух обычных nonbool целых (включая явный унарный + или -),
координаты x/y от -1000000 до 1000000, размеры w/h от 0 до 1000000.
Цвет — литерал ровно '#' и шесть ASCII шестнадцатеричных цифр;
регистр сохраняется. Например, точный строковый результат:

~~~xml
<rect fill="#aBc123" height="40" width="30" x="-1" y="2" />
~~~

Порядок атрибутов fill/height/width/x/y, двойные кавычки, канонические
десятичные значения, пробел перед '/>', без namespace/конечного LF.
Это фрагмент XML одного элемента, не SVG document или общее DOM.
Нельзя сохранять Drawing/Rect, добавлять другие элементы/атрибуты,
передавать динамические данные, произвольный XML/CSS/ссылки/ресурсы,
дополнительные опции, рендерить, обращаться к файлам/сети или
выполнять иные API. Транслятор проверяет грамматику; нативная Rust
функция независимо проверяет ограничения и сериализует.

Эталон: официальный [svgwrite 1.4.3](https://pypi.org/project/svgwrite/1.4.3/),
wheel `svgwrite-1.4.3-py3-none-any.whl`, SHA-256
`bb6b2b5450f1edbfa597d924f9ac2dd099e625562e492021d7dd614f65f8a22d`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## svgpathtools: длина одного прямого отрезка M/L (1.8.0)

~~~python
from svgpathtools import parse_path
print(parse_path('M 0 0 L 3 4').length())  # 5.0
~~~

Только непосредственный `parse_path(один позиционный литерал ASCII str).length()`
без других аргументов и настроек. 1..128 ASCII байт, ровно шесть токенов
M x y L x y, явно указанные абсолютные команды M и L. Токены разделены
одним или несколькими ASCII SP/TAB/LF/CR, возможны такие же внешние пробелы.
Координаты — канонические десятичные целые, 1..4 цифры, необязательный
знак +/-, включая +0/-0; без ведущих нулей, кроме 0, модуль ≤1024.
Один отрезок, включая совпадающие точки (0.0). Нативный результат f64
евклидовой длины через hypot. На проверенной платформе Linux x86_64
точные f64 биты совпали с CPython abs(complex delta) для всех 4198401
пар абсолютных разностей координат 0..2048; также проверены реальные
вызовы официального svgpathtools и stdout скомпилированного Rust.

Нет дробей, экспонент, запятых, слитных команд, неявных/множественных/относительных
отрезков, кривых, дуг, Z, динамических данных или сохранённого Path, DOM, SVG
рендеринга, файлов, сети или произвольного выполнения. Неподдерживаемые
конструкции завершаются отдельной диагностикой subset.

Эталон: официальный [svgpathtools 1.8.0](https://pypi.org/project/svgpathtools/1.8.0/),
`svgpathtools-1.8.0-py2.py3-none-any.whl`, SHA-256
`783f6d32b37e1d6090fb31d56e6925909682b24ed50c361119a732d1a2c646f2`;
[NumPy 2.5.5](https://pypi.org/project/numpy/2.5.5/),
`numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256
`704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507`;
[SciPy 1.18.1](https://pypi.org/project/scipy/1.18.1/),
`scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256
`f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218`;
[svgwrite 1.4.3](https://pypi.org/project/svgwrite/1.4.3/),
`svgwrite-1.4.3-py3-none-any.whl`, SHA-256
`bb6b2b5450f1edbfa597d924f9ac2dd099e625562e492021d7dd614f65f8a22d`.
Проверка изолированным PYTHONPATH на CPython3.12.16 Linux x86_64, нативный
Rust не требует CPython или сторонних crate. Windows/другие libm не проверены.

## drawsvg: Drawing с одним прямоугольником (2.5.1)

~~~python
import drawsvg as draw
d = draw.Drawing(4, 3)
alias = d
alias.append(draw.Rectangle(1, 0, 3, 2, fill="#12aBcF"))
print(d.as_svg())
~~~

Поддерживаются `import drawsvg [as draw]` и
`from drawsvg import Drawing/Rectangle [as alias]`. Конструктор
`Drawing(width,height)` — два позиционных литерала int 1..256.
Именованная переменная Drawing, присваивание/алиасы и повторное
присваивание нового Drawing того же типа. Нативное общее состояние
объекта хранится в `Rc<RefCell<...>>` с неизменными размерами;
алиас видит добавленный элемент. Только один непосредственный
`d.append(Rectangle(x,y,width,height,fill="#RRGGBB"))` (возвращает
None); Rectangle не хранится отдельно. Ровно четыре позиционных
целых литерала, x,y0..255, размеры1..256, один ключ fill (шесть
ASCII шестнадцатеричных цифр любого регистра, регистр сохраняется).
bool и унарные знаки не допускаются, произвольные вычисления
аргументов не допускаются. Прямоугольник целиком внутри Drawing.

`d.as_svg()` без аргументов после одного append, можно повторять;
возвращает обычную строку-снимок. Точная сериализация XML declaration,
xmlns/xlink, viewBox, defs, rect, пробелы, LF, кавычки и отсутствие
конечного LF (print добавляет LF). Статические ограничения
конструкторов проверяются до генерации Rust; границы относительно
конкретного Drawing, пустой Drawing при as_svg и второй append
проверяются нативно с явной ошибкой. Эти ошибки ограниченного
подмножества не заявлены как ошибки Python/drawsvg: библиотека
в общем случае допускает соответствующие операции.

Нет других фигур, атрибутов, произвольной разметки/CSS, файлов,
сетевых ресурсов, ссылок, сохранения/растеризации, общего DOM,
хранимых Rectangle, других методов, сравнения/булевой проверки
или форматирования Drawing без as_svg. Полной совместимости или
универсальной безопасности SVG не заявляется.

Эталон: официальный [drawsvg 2.5.1](https://pypi.org/project/drawsvg/2.5.1/),
`drawsvg-2.5.1-py3-none-any.whl`, SHA-256 `0792ffe1946e6f0d5aba1c2c90ac51cbc1a4a352a9a46b3fc56751197e6fc4e9`. Базовая библиотека не требует
сторонних пакетов; опциональные raster/color extra не используются.
Эталон исполняет только безопасные синтетические прямоугольники.
CPython 3.12.16 и Rust 1.96 Linux x86_64, точное сравнение stdout
debug/optimized, алиасы, перепривязки и повторная сериализация.
Готовая программа не требует Python и сторонних Rust-библиотек.
Windows не проверен.

## qrcode: настоящий ограниченный QR Code v1-L mask 0 (8.3.1)

~~~python
from qrcode import QRCode, ERROR_CORRECT_L
from qrcode.util import QRData, MODE_8BIT_BYTE
q = QRCode(version=1, error_correction=ERROR_CORRECT_L, box_size=1, border=0, mask_pattern=0)
q.add_data(QRData(b'HELLO', mode=MODE_8BIT_BYTE), optimize=0)
q.make(fit=False)
print(q.get_matrix())
print(len(q.get_matrix()), q.get_matrix()[0][0])
~~~

Ровно пять именованных параметров QRCode с указанными литеральными
значениями, error_correction — импортированный ERROR_CORRECT_L
(доступен через qrcode или qrcode.constants, включая псевдонимы).
Один QRCode в именованной переменной, псевдонимы разделяют состояние.
Один вызов add_data с непосредственным QRData(литерал bytes из 1..17
ASCII байт 0..127, mode=импортированный MODE_8BIT_BYTE), optimize=0.
Явно принудительный byte mode, включая numeric/alphanumeric-looking
байты, без автоматического выбора режима. Затем ровно один make(fit=False),
только после него get_matrix() без аргументов. Native guard отклоняет
неверный порядок, повторные add_data/make. Нет пустых данных,
байтов >127, Unicode, ECI, dynamic/options/других версий/ECC/масок.

Алгоритм нативного Rust: 4-bit byte-mode, 8-bit count, payload MSB-first,
terminator, byte padding, чередующиеся EC/11 до 19 data codewords;
GF(256) с полиномом 0x11d, генератор Reed-Solomon 7 roots alpha^0..6,
7 ECC codewords. Построение finder/separators/timing, тёмного модуля,
BCH формата L-mask0 и zigzag-размещение 208 бит с mask (x+y)%2==0.
Не используется готовая матрица/предварительно вычисленное содержимое.
Результат — отдельная неизменяемая нативная матрица 21x21 bool и
строка из 21 bool (read-only snapshots). Разрешено хранение/aliases,
print/str/plain f-string, len/truth, известный signed literal индекс
-21..20 (nonbool) для строки/ячейки. Вывод точно как Python bool lists.
Нет изменения/итерации/сравнения/identity, общего ndarray/list API,
QRData storage, экспорта/изображений/файлов/сети или иных API.

Эталон: официальный [qrcode 8.3.1](https://pypi.org/project/qrcode/8.3.1/),
wheel `qrcode-8.3.1-py3-none-any.whl`, SHA-256
`2676ce398e63997f1b56398940dd7371188de4953c6443f42f4d039f17a0f905`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## Segno: ограниченная матрица QR Model 2 (1.6.6)

~~~python
from segno import make_qr
print(list(make_qr('Hello', version=1, error='L', mode='byte',
                   mask=0, boost_error=False, encoding='iso-8859-1').matrix[0]))
~~~

Только непосредственные проекции make_qr с одним позиционным литералом
ASCII str или bytes (1..17 октетов 0..127, включая управляющие символы),
и ровно шестью указанными выше keyword с литеральными значениями и
точными типами (любой порядок). Непосредственные обращения matrix[row][col]
дают обычный int 0/1; list(matrix[row]) — свежий обычный list[int];
len(matrix) и len(matrix[row]) — int21; list/len незатенённые.
Индексы — знаковые литеральные nonbool int -21..20 (негативные как в Python).
Сам объект QR, matrix tuple или bytearray row не сохраняется.
Обычный list[int] поддерживает уже реализованные операции этого типа.

Настоящий общий алгоритмический генератор QR1-L byte mask0:
19 data codewords, 7 Reed-Solomon ECC words над GF256, finder/separators,
timing, format BCH, dark module, zigzag placement, mask0, размер21x21
без quiet border. Переиспользуется общий Rust encoder qrcode/Segno,
но учитывается конкретное поведение эталонной Segno 1.6.6: после
выравнивания terminator к границе data codeword записывается один нулевой
pad codeword, если остаётся место, затем чередующиеся EC/11; при 17
байтах payload место уже исчерпано. qrcode использует собственную
политику (без этого дополнительного нулевого codeword), поэтому матрицы
для одинакового неполного payload могут различаться. Обе сверяются
отдельно; никаких предвычисленных матриц.

Нет пустых/nonASCII данных, Unicode ECI, динамических данных,
MicroQR, выбора mode/маски/версии/ECC boost, других опций, сохранённого
QR, matrix/bytearray, генерации изображений, файлов/сетей/внешних
ресурсов или других API. Это ограниченный QR, не полный Segno.

Эталон: официальный [Segno 1.6.6](https://pypi.org/project/segno/1.6.6/),
`segno-1.6.6-py3-none-any.whl`, SHA-256
`28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7`.
CPython3.12.16 Linux x86_64 через изолированный PYTHONPATH, точное
сравнение всех 441 модулей на синтетических payload, включая 16/17
байт, контрольные октеты и все ASCII одно-/двухбайтовые комбинации.
Нативный Rust не требует CPython или сторонних crate. Windows не проверен.

## python-barcode: ограниченный EAN-13, get_fullcode (0.16.1)

~~~python
from barcode import get_barcode_class
print(get_barcode_class('ean13')('400638133393').get_fullcode())
print(get_barcode_class('ean13')('4006381333939').get_fullcode())
~~~

Оба примера возвращают строку `4006381333931`. Только непосредственный
вызов get_barcode_class('ean13') с точным литералом в нижнем регистре,
затем один позиционный литерал str из ровно 12 или 13 ASCII цифр
[0-9], затем get_fullcode() без аргументов. Первые 12 цифр и ведущие
нули сохраняются; сумма цифр с чередующимися весами 1,3 слева,
контрольная цифра (10-sum%10)%10. Если передана 13-я цифра, она
игнорируется и пересчитывается как в эталоне, даже если неверна.
Это вычисление полной строки, а не проверка supplied checksum.

Другие длины, Unicode-цифры, динамические данные, хранимые классы/
barcode/writer, другие символогии, options, изображения/SVG,
генерация/запись файлов, пути/сеть и иные API не поддерживаются.
Транслятор проверяет грамматику; нативная Rust функция независимо
проверяет ограничения и вычисляет checksum.

Эталон: официальный [python-barcode 0.16.1](https://pypi.org/project/python-barcode/0.16.1/),
wheel `python_barcode-0.16.1-py3-none-any.whl`, SHA-256
`5776567478c9a0dae473374bb86631ba0b5ea99aaf302763b364e367ac51f367`.
Только для эталонной сверки на CPython 3.12.16 и Rust 1.96 Linux x86_64,
без установки; Windows не проверен. Никаких Python-зависимостей у результата.

## pypdf: канонический PDF одной страницы с текстом (7.4.2)

Непосредственные вызовы `PdfReader(io.BytesIO(literal bytes)).pages[0].extract_text()`
или `len(PdfReader(io.BytesIO(literal bytes)).pages)`.

~~~python
from pypdf import PdfReader
from io import BytesIO
print(PdfReader(BytesIO(b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n5 0 obj\n<< /Length 45 >>\nstream\nBT\n/F1 12 Tf\n72 720 Td\n(Hello, world!) Tj\nET\nendstream\nendobj\nxref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000241 00000 n \n0000000338 00000 n \ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n432\n%%EOF\n')).pages[0].extract_text())
~~~

Поддерживаются `import pypdf [as p]`, `from pypdf import PdfReader [as R]`,
`import io [as i]`, `from io import BytesIO [as B]`. Ровно по одному
позиционному аргументу PdfReader и BytesIO, без иных параметров.
Знаковый целочисленный литерал индекса 0 или -1, без bool/выражений.
extract_text() без аргументов возвращает обычную строку, len(...pages)
на незатенённом встроенном len — целое 1. Нет сохраняемого Reader,
Pages, Page или BytesIO источника, динамических байтов, путей или файлов.

Не универсальный PDF-парсер: только каноническая синтетическая структура
PDF 1.4 (LF, <=1024 байт), пять последовательных точных объектов:
Catalog1 -> Pages2 (Count1/Kids[3 0 R]), Page3 (MediaBox[0 0 612 792],
Font F1 -> 4, Contents5), Type1 Helvetica4 с WinAnsiEncoding, один
несжатый Content stream5. Точный BT, /F1 12 Tf, 72 720 Td и одна
строка (text) Tj, ET; text 1..256 печатных ASCII32..126 кроме скобок
и обратной косой черты, сохраняются все пробелы, без добавленного LF.
Точная каноническая десятичная длина потока, таблица xref0..5,
фиксированная free entry, десятизначные фактические смещения объектов,
трейлер /Size6 /Root1, фактическое startxref, %%EOF и конечный LF.
Отклоняется любое изменение структуры, лишние/пропущенные байты.
Компилятор проверяет всю структуру до генерации Rust, а Rust
повторно проверяет её при каждой проекции и возвращает текст.
Нет произвольного парсинга документов, шифрования/действий/JavaScript,
аннотаций/ссылок/вложений/метаданных, иных шрифтов/кодировок,
сжатия, внешних ресурсов, сети или файлов.
Не заявляется общая совместимость или универсальная безопасность PDF.

Эталон: официальный [pypdf 7.4.2](https://pypi.org/project/pypdf/7.4.2/),
`pypdf-7.4.2-py3-none-any.whl`, SHA-256 `50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7`. На CPython 3.12.16
основной пакет не требует сторонних пакетов; дополнительные
extras не используются. Эталон исполняет только синтетические
документы указанной грамматики. Неизвестные/повреждённые PDF
декодеру pypdf не передаются. Rust 1.96 Linux x86_64,
точная сверка stdout в debug/optimized, статические атомарные
отклонения. Готовая программа не требует Python или сторонних
Rust-библиотек. Windows не проверен.

## PDFMiner.six: текст синтетической PDF-фикстуры (20260107)

Только непосредственный `pdfminer.high_level.extract_text(io.BytesIO(литерал bytes))`
(один позиционный аргумент, без kwargs), import pdfminer.high_level,
from pdfminer import high_level, from pdfminer.high_level import extract_text
и алиасы, io.BytesIO или импорт BytesIO. Не сохраняются поток/парсер.
Поддержана точно та же каноническая структура, что у ограниченного pypdf:
PDF1.4 LF, wire ≤1024 байт, одна страница, пять фиксированных объектов
Catalog/Pages/Page/Type1 Helvetica WinAnsiEncoding/один несжатый текстовый
stream с фиксированными MediaBox, F1, BT, Td, Tj, ET. Текст 1..256 ASCII
символов 32..126 без круглых скобок и обратной косой черты.
Весь wire, порядок объектов, длина stream, xref offsets/free entry,
trailer/startxref/EOF проверяются существующим pypdf валидатором при
трансляции и повторно при нативном исполнении (общий модуль без изменения
его предыдущих байтов).

Сохраняются все исходные символы, включая ведущие/внутренние/конечные
пробелы. Если текст целиком из ASCII-пробелов — добавляются LF и form feed
(U+000C); иначе — два LF и form feed, в точности по проверенному поведению
PDFMiner на этой синтетической структуре. В отличие от pypdf, который
возвращает только исходный текст, PDFMiner включает завершающий layout.
Нет произвольных PDF, нескольких страниц/потоков, иных layout/font/filter,
шифрования, действий, ссылок, JavaScript, вложений, metadata, файлов,
сетей или других параметров и API. Это не общий PDF-парсер.

Эталон: официальный [pdfminer.six 20260107](https://pypi.org/project/pdfminer.six/20260107/),
`pdfminer_six-20260107-py3-none-any.whl`, SHA-256
`366585ba97e80dffa8f00cebe303d2f381884d8637af4ce422f1df3ef38111a9`;
`charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl`, SHA-256
`e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6`;
`cryptography-51.0.1-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, SHA-256
`aed7bd2c5880af4e8dca50e56433c2f796a024fd6320f6eec904e228fccecae9`;
`cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, SHA-256
`c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf`;
`pycparser-3.0-py3-none-any.whl`, SHA-256
`b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992`.
CPython3.12.16 Linux x86_64 через изолированный PYTHONPATH, только безопасные
синтетические canonical PDFs передаются эталону. Нативный Rust не требует
CPython, этих зависимостей или сторонних crate. Windows не проверен.

## pdfplumber: глифы синтетической PDF-фикстуры (0.11.11)

Только непосредственная проекция `pdfplumber.open(io.BytesIO(литерал bytes)).pages[0].chars`: `len(...)` с незатенённым builtin или `[индекс]['text']` для одного глифа. Допустимы import pdfplumber, import pdfplumber as P, from pdfplumber import open as O, io.BytesIO или импорт BytesIO. Имя open без алиаса затеняет builtin и не допускается. Индекс страницы 0/-1, индекс глифа — известный допустимый знаковый целочисленный литерал (включая отрицательную индексацию). Не сохраняются поток/парсер/страницы/список глифов/словарь.

Поддержана точно та же каноническая структура, что у ограниченного pypdf: PDF1.4 LF, wire ≤1024 байт, одна страница, пять фиксированных объектов Catalog/Pages/Page/Type1 Helvetica WinAnsiEncoding/один несжатый текстовый stream с фиксированными MediaBox, F1, BT, Td, Tj, ET. Текст 1..256 ASCII символов 32..126 без круглых скобок и обратной косой черты; сохраняются пробелы, один глиф на символ, в исходном порядке. Весь wire, порядок объектов, длина stream, xref offsets/free entry, trailer/startxref/EOF проверяются существующим pypdf валидатором при трансляции и повторно при нативном исполнении (общий модуль без изменения его предыдущих байтов).

Кроме text доступны только семь литеральных float полей `y0`, `y1`, `top`, `bottom`, `doctop`, `height`, `size`. Для фиксированной канонической геометрии вычисляются из Helvetica descent -207/1000, baseline 720, размера шрифта 12 и высоты страницы 792. Глифы имеют y0=717.516, y1=729.516, высоту 12.0, top/doctop=62.48400000000004, bottom=74.48400000000004 (точная арифметика float). Горизонтальные координаты и ширина, произвольные шрифты или layout, таблицы, другие поля, сохранённый DOM/объекты, динамический источник, произвольные PDF, шифрование, действия, ссылки, JavaScript, вложения, metadata, фильтры, файлы, сети и остальные параметры/API не поддерживаются. Это не общий PDF/glyph/layout/table extractor.

Эталон: официальный [pdfplumber 0.11.11](https://pypi.org/project/pdfplumber/0.11.11/) и официальные зависимости, следующие SHA-256:

- `pdfplumber-0.11.11-py3-none-any.whl`: `81fd7c493ac69a0645a68da49320e4e2cace05d99824439accc7b5b3d955f3bc`
- `pypdfium2-5.15.2-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`: `dc31aea5b0fb9fefc9b537a65f4113980b2c40798445736a7e6565bc85161e37`
- `pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`: `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`
- `cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`: `c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf`
- `charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl`: `e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6`
- `cryptography-51.0.1-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`: `aed7bd2c5880af4e8dca50e56433c2f796a024fd6320f6eec904e228fccecae9`
- `pdfminer_six-20260107-py3-none-any.whl`: `366585ba97e80dffa8f00cebe303d2f381884d8637af4ce422f1df3ef38111a9`
- `pycparser-3.0-py3-none-any.whl`: `b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992`

CPython3.12.16 Linux x86_64 через изолированный PYTHONPATH; только безопасные синтетические canonical PDFs передаются эталону. Нативный Rust не требует CPython, зависимостей или сторонних crate. Windows не проверен.

## ReportLab: один текстовый PDF (4.4.10)

~~~python
import io
import base64
from reportlab.pdfgen.canvas import Canvas
buf = io.BytesIO()
c = Canvas(buf, pagesize=(612, 792), invariant=1, pageCompression=0)
c.setFont("Helvetica", 12)
c.drawString(72, 720, "Hello PDF!")
c.save()
print(base64.b64encode(buf.getvalue()).decode("ascii"))
~~~

Только 1..16 **полных последовательных групп из шести операторов верхнего уровня**,
как в примере, кроме импортов/начальной строки документации никаких
других исполняемых операторов. `buf` и `c` — два разных обычных
публичных ASCII имени, не затеняющих импорты/встроенные имена;
можно повторно использовать имена в следующей полной группе, которая
создаёт новый буфер и Canvas. Импорты: `from reportlab.pdfgen.canvas import Canvas [as C]`,
`from reportlab.pdfgen import canvas [as cv]`,
`import reportlab.pdfgen.canvas [as cv]`, io и base64 с обычными
алиасами/эквивалентными from-import. Другие импорты в программе
с Canvas не поддерживаются. Порядок трёх keyword параметров Canvas
свободный, сами параметры точно как в примере: pagesize tuple(612,792),
invariant=1, pageCompression=0, обычные int-литералы без bool/унарных
знаков. Аналогично setFont Helvetica12, drawString (72,720,text),
save() без аргументов. text — 1..256 печатных ASCII32..126,
кроме круглых скобок и обратной косой черты; сохраняются все пробелы.
Нет переноса строк или дополнительных текстовых операций.

Нативное Rust Canvas создаёт одну текстовую запись, сохраняет
реальные PDF-байты в память и выводит только строку Base64 со
стандартным LF через точный print-выражение. Не существует общего
хранимого объекта BytesIO/Canvas, доступного программе между этими
операторами; вся последовательность проверяется до трансляции.
Нет альтернативного вывода, произвольных getvalue/read/seek,
сохранения в переменную, доступа к байтам, сравнения/измерения
сырого PDF и прочих наблюдений внутреннего состояния.
Прежний read-only io.BytesIO и base64 API не изменены.

PDF1.4 один лист MediaBox[0 0 612 792], стандартный Type1 Helvetica
WinAnsiEncoding (не встраивается файл шрифта), размер12, координаты
72,720, CM identity и непрозрачный чёрный текст, один синтетический
несжатый поток BT/F1 Tf/Td/Tj/ET. Проверяются точные структуры и
xref-смещения/длина потока/trailer. Без вложений/ссылок/действий,
других форматов/шрифтов/графики/разметки/объектов, динамических
аргументов/ресурсов, файлов или сети.

**Семантика PDF, не идентичность байтов:** PDF-метаданные, структура
потоков, номер объектов, заголовок/сжатие и Base64 строка могут
отличаться от ReportLab; сравниваются число/размер страницы,
точный текст, матрица координат текста/преобразования, имя и размер
шрифта через pypdf. Не заявлена полная реализация ReportLab.

Эталон: официальный [reportlab 4.4.10](https://pypi.org/project/reportlab/4.4.10/)
и закреплённые официальные колёса зависимостей/проверочного pypdf:
- `reportlab-4.4.10-py3-none-any.whl`, SHA-256 `5abc815746ae2bc44e7ff25db96814f921349ca814c992c7eac3c26029bf7c24`
- `charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl`, SHA-256 `e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6`
- `pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`
- `pypdf-7.4.2-py3-none-any.whl`, SHA-256 `50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7`

Исполнение эталона только с синтетическими проверенными шестью
операторами. Native PDF сначала сверяется с точной независимо
собранной канонической структурой, только после этого передаётся
проверочному pypdf. CPython 3.12.16 и Rust 1.96 Linux x86_64,
debug/optimized. Готовая программа не требует Python, ReportLab,
pypdf, Cairo или сторонних Rust-библиотек. Windows не проверен.

## fpdf2: один печатный Latin-1 cell в PDF (2.9.0)

~~~python
import base64
from fpdf import FPDF
p = FPDF(unit="pt", format="Letter")
p.add_page()
p.set_font("Helvetica", size=12)
p.cell(w=0, h=12, text="Bonjour (PDF) ! Café")
print(base64.b64encode(p.output()).decode("ascii"))
~~~

Только 1..16 **полных последовательных групп из пяти операторов верхнего
уровня** как в примере. Допускаются импорты fpdf/base64 и начальная
строка документации; других исполняемых операторов нет. Имя
p — публичное ASCII имя, не затеняющее импорт или встроенное имя;
можно повторно использовать его после завершения предыдущей группы.
`from fpdf import FPDF [as F]`, `import fpdf [as f]` и base64 с
алиасами/эквивалентным from-import. Порядок keyword аргументов
произвольный, но только FPDF(unit='pt',format='Letter'), add_page()
без аргументов, set_font('Helvetica',size=12), cell(w=0,h=12,text=...).
Числа — точные обычные int-литералы без bool/унарных знаков. Текст
только литерал str из 1..256 символов U+0020..007E либо U+00A0..00FF;
скобки, обратная косая черта, пробелы, NBSP, soft hyphen сохраняются.
Нет C0, DEL, C1, прочего Unicode либо переноса строк.

Вывод — только строка Base64 через точный
print(base64.b64encode(p.output()).decode('ascii')). Нативный Rust
создаёт реальные PDF-байты в памяти и выводит текст, не предоставляет
хранимый объект FPDF, внутренний буфер или bytearray.
Произвольные параметры, другие методы, чтение состояния/сохранение
результата или произвольная обработка байтов не поддерживаются.
Нет файлов, сети, шрифтовых ресурсов, изображений, ссылок, действий,
разметки, вложений, JavaScript или исполняемого содержимого.
Прежние адаптеры и их семантика не меняются.

Один лист PDF1.4 MediaBox[0 0 612 792] (Letter в pt), Type1 Helvetica
WinAnsiEncoding без встраивания файла шрифта, размер 12, координаты
текстового baseline 31.18,754.05, identity CM, чёрный непрозрачный
текст. Один синтетический несжатый поток BT/F1 Tf/Td/Tj/ET, точные
xref-смещения, длина потока и trailer. Скобки и обратная косая
экранируются, старшие Latin-1 байты кодируются трёхзначным
восьмеричным PDF-экранированием. PDF не превышает 2048 байт.

**Семантическое совпадение, не идентичность байтов:** метаданные,
сжатие, номер объектов, структура и Base64 строка могут отличаться
от fpdf2. Сравниваются число/размер страницы, точный извлечённый
текст, сырые Latin-1 байты оператора Tj, матрица текста/преобразования,
имя/кодировка и размер шрифта. Это не общая реализация fpdf2.

Эталон: официальный [fpdf2 2.9.0](https://pypi.org/project/fpdf2/2.9.0/)
и закреплённые колёса зависимостей/проверочного pypdf:
- `fpdf2-2.9.0-py3-none-any.whl`, SHA-256 `e57f9eb183a61bbfc1a16ccb3eb68654f9ef3de0d9a78e37015a0df2eb29ab89`
- `fonttools-4.69.1-py3-none-any.whl`, SHA-256 `20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835`
- `pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`
- `pypdf-7.4.2-py3-none-any.whl`, SHA-256 `50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7`

Эталон выполняет только синтетический проверенный пятиоператорный
сценарий. Нативный результат до передачи проверочному pypdf
побайтно сверяется с независимо построенной канонической структурой.
CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Готовая программа не требует Python, fpdf2, pypdf или сторонних
Rust-библиотек. Windows не проверен.

## openpyxl: одна ячейка в настоящем XLSX (3.1.5)

~~~python
import io
import base64
from openpyxl import Workbook
w = Workbook()
w.active["A1"] = "Привет & Café"
b = io.BytesIO()
w.save(b)
print(base64.b64encode(b.getvalue()).decode("ascii"))
~~~

Только 1..16 **полных последовательных групп из пяти операторов
верхнего уровня**, как в примере; импорты openpyxl/io/base64
и начальная строка документации разрешены, другие исполняемые
операторы нет. `w`, `b` — два разных публичных ASCII имени, не
затеняющих импорты/встроенные имена; повторное использование имён
после предыдущей группы допустимо. `from openpyxl import Workbook [as W]`,
`import openpyxl [as x]`, io/base64 с алиасами и соответствующим
from-import. Конструкторы без аргументов; только присваивание
`w.active["A1"] = literal`, сохранение `w.save(b)` и точный вывод
Base64 с print из примера.

Литерал обычного str — 1..256 Unicode scalar values U+0020–007E,
U+00A0–00FF и U+0400–04FF (ASCII, Latin-1, кириллица; пробелы и
NBSP сохраняются). Начальный знак = и семь точных error tokens
(#NULL!, #DIV/0!, #VALUE!, #REF!, #NAME?, #NUM!, #N/A) отклоняются.
Не допускаются формулы, управляющие символы, пустая строка и
прочий Unicode. Литерал обычного int с модулем не больше
999999999999999 (15 десятичных цифр), один унарный + или - допустим,
не bool, float, None или вычисляемое выражение.

Нативный Rust строит действительный XLSX в памяти: строго 5 записей
ZIP32 без сжатия, extras, comment или descriptors, CRC32, размеры,
local/central offsets, EOCD, deterministic DOS date. OOXML
[Content_Types].xml, _rels/.rels, xl/workbook.xml,
xl/_rels/workbook.xml.rels, xl/worksheets/sheet1.xml. Один лист Sheet,
размер A1:A1, один typed cell A1 с inlineStr/числом; XML
экранирование &amp;, &lt;, &gt; и xml:space preserve. Архив
небольше 4096 байт. Никаких внешних файлов, сети, макросов,
ссылок, объектов, стилей, других листов/ячеек, формул, произвольных
load_workbook/ZIP/XML, отражения состояния, чтения/записи байтов или
сохранения в переменную. Прежние адаптеры не изменены.

**Семантическое совпадение, не идентичность байтов:** Base64,
структура ZIP/OOXML, метаданные, styles и сжатие могут отличаться
от openpyxl. Проверяются точные имя листа Sheet, размер A1:A1,
значение и тип A1 через настоящий pinned openpyxl load_workbook.
Нативный архив до чтения побайтно сверяется с независимой
сборкой канонической ZIP/OOXML структуры. Не заявляется общая
реализация openpyxl или поддержка произвольного чтения XLSX.

Эталон: официальный [openpyxl 3.1.5](https://pypi.org/project/openpyxl/3.1.5/)
и закреплённые колёса:
- `openpyxl-3.1.5-py2.py3-none-any.whl`, SHA-256 `5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2`
- `et_xmlfile-2.0.0-py3-none-any.whl`, SHA-256 `7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa`

CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Готовая программа не требует Python, openpyxl, et_xmlfile или
сторонних Rust-библиотек. Windows не проверен.

## XlsxWriter: одна явная строка в настоящем XLSX (3.3.5)

~~~python
import io
import base64
import xlsxwriter
b = io.BytesIO()
w = xlsxwriter.Workbook(b, {"in_memory": True})
s = w.add_worksheet()
s.write_string(0, 0, "=literal & Привет")
w.close()
print(base64.b64encode(b.getvalue()).decode("ascii"))
~~~

Только 1..16 полных последовательных групп из шести операторов верхнего уровня как выше. Импорты xlsxwriter/io/base64 и начальная docstring разрешены, другие исполняемые операторы нет. `b`, `w`, `s` — три разных публичных ASCII имени, не затеняющих импорты/builtins; повторное использование имён между полными группами разрешено. import xlsxwriter [as X], from xlsxwriter import Workbook [as W], io/base64 и соответствующие from-import/алиасы. Пустой BytesIO(), Workbook(buffer,{'in_memory':True}) с точным единственным литеральным ключом и обычным bool True, позиционные аргументы, add_worksheet() без аргументов, write_string(0,0,literal str) с двумя обычными AST целыми литералами 0 (не bool, не унарный/вычисляемый индекс), close() без аргументов, точный непосредственный Base64 print.

Текст 1..256 Unicode scalar values U+0020–007E, U+00A0–00FF и U+0400–04FF, сохраняются пробелы, NBSP, ведущий =, строка вида ошибки или URL; они ВСЕГДА явные strings, не формула/error/hyperlink. Пустая строка, управляющие символы, другой Unicode, XML escape-lookalikes `_xHHHH_` (четыре hex) и последовательность `x005f_` где угодно (оба ASCII case-insensitive) исключены, потому что pinned shared-string reader может менять такие строки. Нет write(), write_formula(), write_url(), других ячеек/листов/параметров/стилей/дат/числового преобразования.

Нативный Rust строит действительный XLSX в памяти: строго 6 записей ZIP32 без сжатия, extras, comment или descriptors, CRC32, размеры, local/central offsets, EOCD, deterministic DOS date. OOXML [Content_Types].xml, _rels/.rels, xl/workbook.xml, xl/_rels/workbook.xml.rels, xl/worksheets/sheet1.xml, xl/sharedStrings.xml; один лист Sheet1, один A1:A1 typed shared-string cell A1, XML escaping &amp; &lt; &gt; и xml:space preserve. Архив ≤8192 байт, без внешнего файла/временного файла/макроса/формулы/активной ссылки/ресурса. Прежние адаптеры не изменены; локальный bounded ZIP builder с фиксированными шестью частями, поскольку предыдущий encoder private.

**Семантическое совпадение, не идентичность байтов/метаданных:** Base64, ZIP/OOXML, метаданные и сжатие могут отличаться от XlsxWriter. Точное имя листа Sheet1, размер A1:A1, значение, тип s, default style_ID 0, отсутствие hyperlink проверяются actual pinned XlsxWriter и openpyxl loader. Native ZIP заранее полностью сравнивается с независимой канонической сборкой. Нет общей реализации, произвольных XLSX/load/ZIP/XML, скрытого состояния, introspection bytes, ресурсов/файлов/сетей.

Эталон: официальный [XlsxWriter 3.3.5](https://pypi.org/project/XlsxWriter/3.3.5/) и pinned reader:
- `xlsxwriter-3.3.5-py3-none-any.whl`, SHA-256 `655bd84020f3edbff5b5b6bd188d0b9865064c999aafccdae63e44d3f9dadf7e`
- `openpyxl-3.1.5-py2.py3-none-any.whl`, SHA-256 `5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2`
- `et_xmlfile-2.0.0-py3-none-any.whl`, SHA-256 `7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa`

CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; нативный результат не требует CPython, зависимостей или сторонних crate. Windows не проверен.

## xlrd: ограниченная ячейка A1 в raw BIFF2 (2.0.1)

~~~python
import xlrd
print(xlrd.open_workbook(file_contents=b'\t\x00\x04\x00\x02\x00\x10\x00B\x00\x02\x00\xe4\x04\x04\x00\r\x00\x00\x00\x00\x00\x00\x00\x00\x05Hello\n\x00\x00\x00').sheet_by_index(0).cell_value(0, 0))
print(xlrd.open_workbook(file_contents=b'\t\x00\x04\x00\x02\x00\x10\x00B\x00\x02\x00\xe4\x04\x02\x00\t\x00\x00\x00\x00\x00\x00\x00\x00\xff\xff\n\x00\x00\x00').sheet_by_index(0).cell_value(0, 0))
~~~

Непосредственная цепочка `open_workbook(file_contents=literal bytes).sheet_by_index(0).cell_value(0,0)`.
Допускаются `import xlrd [as x]` и `from xlrd import open_workbook [as W]`.
Единственный ключ file_contents, один позиционный литерал sheet index0,
два позиционных литерала row/col0 без bool, унарных знаков или
вычислений. Нет сохраняемых Workbook/Sheet, динамических байтов и иных API.

Только точный синтетический raw BIFF2 worksheet wire 30..285 байт.
Начало BOF id0x0009 len4, little-endian version2, worksheet0x0010,
CODEPAGE id0x0042 len2 со значением1252 (cp1252). Одна запись A1:
row0/col0 (LE u16) и три нулевых атрибута. LABEL id0x0004,
длина тела8+N, один байт N0..255, ровно N байт текста из печатного
ASCII 0x20..0x7E либо диапазона 0xA0..0xFF (в CP1252 совпадает с
соответствующими Unicode кодовыми точками). Возвращается `str`, включая
пустую строку, пробелы, небуквенные символы и Latin-1. Текст не
интерпретируется как формула. INTEGER id0x0002, тело ровно9 байт,
после нулевых атрибутов LE unsigned16, результат `float` (0.0..65535.0
точно, как xlrd). Финальный EOF id0x000A len0, без других записей или
лишних/пропущенных байтов. В компиляторе проверяются все поля, длины и
тип возвращаемой ячейки; нативный Rust заново проверяет всю структуру.
Это не общий XLS/CFB/OLE parser, не XLSX. Нет иных версий BIFF,
записей NUMBER/FORMULA, формул/макросов, ссылок, шифрования,
других таблиц/ячеек, файлов, сети или внешних ресурсов. Не заявляется
полная совместимость или универсальная безопасность XLS.

Эталон: официальный [xlrd 2.0.1](https://pypi.org/project/xlrd/2.0.1/),
`xlrd-2.0.1-py2.py3-none-any.whl`, SHA-256 `6a33ee89877bd9abc1158129f6e94be74e2679636b8a205b43b85206c3f0bbdd`, базовых
зависимостей нет. Используются только синтетические известные raw BIFF2
worksheet указанной грамматики, неизвестные/повреждённые файлы
эталоном не открываются. CPython 3.12.16 и Rust 1.96 Linux x86_64,
exact stdout debug/optimized с числовыми операциями и строками.
Готовая программа не требует Python, xlrd и сторонних Rust-библиотек.
Windows не проверен.

## xlwt: один числовой A1 в настоящем XLS (1.3.0)

~~~python
import io
import base64
from xlwt import Workbook
w = Workbook()
sh = w.add_sheet("Sheet1")
sh.write(0, 0, -123456789)
b = io.BytesIO()
w.save(b)
print(base64.b64encode(b.getvalue()).decode("ascii"))
~~~

Только 1..16 **полных последовательных групп из шести операторов
верхнего уровня**, как в примере; импорты xlwt/io/base64 и начальная
строка документации разрешены, другие исполняемые операторы нет.
`w`, `sh`, `b` — три разных публичных ASCII имени, не затеняющих
импорты/встроенные имена; повторное использование имён после
предыдущей группы допускается. `from xlwt import Workbook [as W]`,
`import xlwt [as x]`, io/base64 с алиасами и соответствующим
from-import. Конструкторы без аргументов; add_sheet только с точным
литералом 'Sheet1', write с обычными int-литералами 0,0 и значением
обычного int с модулем не больше 999999999999999 (15 десятичных цифр);
один унарный + или - для значения допустим, не bool, float, None,
строка, формула или вычисляемое выражение. Только один save в новый
пустой BytesIO и точный вывод Base64 с print из примера.

Нативный Rust строит действительный XLS в памяти без копирования
готового референсного файла. Канонический CFB v3 5632 байта,
512-байтовый header, один directory sector SID0 с Root Entry и
Workbook, 4096-байтовый обычный поток Workbook SIDs1..8,
один FAT SID9 (exact chain, directory, DIFAT entries, sector offsets,
no MiniFAT/extra streams). BIFF8 Workbook globals с BOF, CODEPAGE,
фиксированными metadata, шрифтом Arial, 16 XF, STYLE и BOUNDSHEET
с вычисленным абсолютным смещением sheet BOF. Worksheet с BOF,
фиксированными параметрами, DIMENSIONS (одна строка/колонка),
ROW, NUMBER (A1, XF15, точный IEEE-754 double) и оконечным EOF;
нулевое заполнение Workbook. Записи/поля сериализуются алгоритмически
на основе формата CFB/BIFF8. Не заявляется полная реализация
всех обязательных/опциональных записей любых версий Excel.

**Семантическое совпадение, не идентичность байтов:** Base64,
структура CFB, metadata, оформление, способ записи числа могут
отличаться от xlwt. Проверяются точный biff_version80, имя Sheet1,
один лист, размер 1x1, тип XL_CELL_NUMBER (2), точное значение
double через закреплённый xlrd 2.0.1 в двух режимах formatting_info.
Нативный артефакт перед чтением побайтно сверяется с независимо
собранной канонической CFB/BIFF8 структурой; проверки не исполняют
содержимое и не читают произвольные файлы. Нативный xlrd предыдущего
ранга не расширен (он по-прежнему только raw BIFF2 subset).
Нет других листов/ячеек, состояния, формул, macros, links,
вложений, произвольных XLS/CFB inputs, файлов, сети или ресурсов.

Эталон: официальный [xlwt 1.3.0](https://pypi.org/project/xlwt/1.3.0/)
и проверочный xlrd; закреплённые колёса:
- `xlwt-1.3.0-py2.py3-none-any.whl`, SHA-256 `a082260524678ba48a297d922cc385f58278b8aa68741596a87de01a9c628b2e`
- `xlrd-2.0.1-py2.py3-none-any.whl`, SHA-256 `6a33ee89877bd9abc1158129f6e94be74e2679636b8a205b43b85206c3f0bbdd`

Форматы: [MS-XLS BIFF record structure](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-xls/f67ac5ed-b0a7-4b2c-9b7a-28933eeaac7e)
и [MS-CFB](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-cfb/).
CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Готовая программа не требует Python, xlwt, xlrd или сторонних
Rust-библиотек. Windows не проверен.

## python-docx: один абзац и настоящий DOCX (1.2.0)

~~~python
import io
import base64
from docx import Document
d = Document()
p = d.add_paragraph("Привет & Café 😀")
print(p.text)
b = io.BytesIO()
d.save(b)
print(base64.b64encode(b.getvalue()).decode("ascii"))
~~~

Только 1..16 **полных последовательных групп из шести операторов
верхнего уровня**, как в примере; импорты docx/io/base64 и начальная
строка документации разрешены, другие исполняемые операторы нет.
`d`, `p`, `b` — три разных публичных ASCII имени, не затеняющих
импорты/встроенные имена; повторное использование имён допускается
после завершения предыдущей группы. `from docx import Document [as D]`,
`import docx [as x]`, io/base64 с алиасами и соответствующим
from-import. Конструкторы без аргументов; add_paragraph с одним
точным литералом str, прямой print(p.text), сохранение d.save(b)
в новый пустой BytesIO и точный вывод Base64 с print из примера.

Текст 0..256 Unicode scalar values U+0020..007E, U+00A0..D7FF,
U+E000..FFFD, U+10000..10FFFF; исключены ASCII controls (включая
TAB/CR/LF), DEL/C1, суррогаты, U+FFFE/FFFF. Сохраняются разрешённые
Unicode-пробелы, специальные XML-символы и все допускаемые символы
дополнительных плоскостей. Пустая строка порождает один пустой
абзац без runs; непустая — ровно один текстовый run. Нативный
Paragraph хранит run, читается его .text и сохраняется этот же абзац.
Нет динамических строк, добавления других абзацев/runs, изменения
объекта, параметров стиля, форматирования или других способов вывода.

Нативный Rust строит действительный DOCX в памяти, 3 OPC части
[Content_Types].xml, _rels/.rels и word/document.xml; ZIP32 stored
с точными CRC32, размерами, central/local offsets, EOCD, fixed DOS date,
без extras или descriptors. WordprocessingML (одно w:p, один w:r/w:t
или пустой w:p), экранирование &amp;, &lt;, &gt; и xml:space preserve;
одна фиксированная sectPr с исходным размером Letter, полями документа
по умолчанию и сеткой. Архив не больше4096 байт. Без макросов, ссылок,
картинок, внешних ресурсов, произвольной разметки, других форматов,
загрузки произвольного DOCX, чтения состояния/байтов или файлов,
сети. Прежние адаптеры не изменены.

**Семантическое совпадение, не идентичность байтов:** Base64,
структура ZIP/OPC частей, метаданные, styles и сжатие могут
отличаться от python-docx. Сравниваются точные UTF-8 вывод
paragraph.text, число абзацев/таблиц, извлечённый текст/run.text,
число runs и секций, размеры страницы/поля через pinned python-docx.
Native DOCX до чтения побайтно сверяется с независимо построенной
канонической структурой; произвольные документы не читаются.
Не заявлена общая реализация python-docx либо Microsoft Word.

Эталон: официальный [python-docx 1.2.0](https://pypi.org/project/python-docx/1.2.0/)
и закреплённые колёса зависимостей:
- `python_docx-1.2.0-py3-none-any.whl`, SHA-256 `3fd478f3250fbbbfd3b94fe1e985955737c145627498896a8a6bf81f4baf66c7`
- `lxml-6.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, SHA-256 `54a7f95e4de5fb94e2f9f4b9055c6ba33bf3d628fd77a1d647c5923caa2cdcdc`
- `typing_extensions-4.16.0-py3-none-any.whl`, SHA-256 `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`

CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Готовая программа не требует Python, python-docx, lxml, typing_extensions
или сторонних Rust-библиотек. Windows не проверен.

## python-pptx: один пустой слайд и текстовое поле (1.0.2)

~~~python
from pptx import Presentation
import io
import base64
p = Presentation()
s = p.slides.add_slide(p.slide_layouts[6])
t = s.shapes.add_textbox(100, 200, 3000000, 1000000)
t.text = "Привет & 😀"
print(len(p.slides), len(s.shapes), t.left, t.top, t.width, t.height, t.text)
b = io.BytesIO()
p.save(b)
print(base64.b64encode(b.getvalue()).decode("ascii"))
~~~

Только 1..16 полных групп из восьми последовательных операторов верхнего уровня как выше. Импорты pptx/io/base64 и начальная docstring разрешены, другие исполняемые операторы нет. `p`, `s`, `t`, `b` — разные публичные ASCII имена, не затеняющие импорты/builtins; повторное использование имён между полными группами допустимо. `from pptx import Presentation [as P]`, `import pptx [as X]`, соответствующие io/base64 from-import/алиасы. Конструктор Presentation() без аргументов, точный add_slide(p.slide_layouts[6]), add_textbox(x,y,w,h) с четырьмя обычными целыми AST литералами: x,y≥0, w,h≥1, x+w≤9144000 и y+h≤6858000 EMU, не bool, не унарный/вычисляемый аргумент. Только присваивание t.text=literal str, точная проекция print с двумя len/четырьмя координатами/text, новый пустой BytesIO(), save(buffer), непосредственный Base64 print. Нет произвольного сохранённого объекта, динамического state или других проекций.

Текст 0..256 XML-compatible Unicode scalars U+0020–007E, U+00A0–D7FF, U+E000–FFFD, U+10000–10FFFF; пробелы, NBSP, Unicode, supplementary scalars сохраняются, пустой текст даёт один paragraph с нулём runs, иначе один run. Исключаются ASCII controls/DEL/C1, суррогаты, FFFE/FFFF и escape-lookalikes `_xHHHH_` (четыре hex, ASCII case-insensitive). XML escaping &amp; &lt; &gt;. Никаких внешних ссылок, embedded media, macro/action/script, внешних ресурсов, других layout/shapes/formatting, файлов, сети или произвольного PPTX load.

Нативный Rust строит настоящий PPTX в памяти, строго 11 ZIP32 stored entries, CRC32, размеры, local/central offsets, EOCD, deterministic DOS date; без extras/comments/descriptors. OPC content types/root relationship, presentation + relations, slide + relations, master + relations, layout + relations и небольшой оригинальный neutral theme. Все relationships внутренние, пустой master/layout с group tree и безопасный blank layout, ровно один слайд и один TextBox 1 (shape_id 2, TEXT_BOX=17, nonplaceholder), default размер 9144000×6858000, точная geometry/text в исходных EMU, без внешнего template/artifact. Архив ≤32768 bytes. Прежние адаптеры не изменены.

**Семантическое совпадение, не byte/style/template/metadata identity:** проверяются точная проекция stdout и повторное открытие actual pinned python-pptx: размеры, один слайд/shape, layout Blank, тип/id/name/nonplaceholder, geometry, paragraph/run/text, отсутствие hyperlink. Native ZIP сначала проверен независимо с CRC/local/central/EOCD, 11 fixed OPC parts, relationships и XML shape structure. Это не общий PowerPoint/PPTX editor, не реализация остальных API и не утверждение pixel parity.

Эталон: официальный [python-pptx 1.0.2](https://pypi.org/project/python-pptx/1.0.2/) и pinned wheels:
- `python_pptx-1.0.2-py3-none-any.whl`, SHA-256 `160838e0b8565a8b1f67947675886e9fea18aa5e795db7ae531606d68e785cba`
- `lxml-6.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, SHA-256 `54a7f95e4de5fb94e2f9f4b9055c6ba33bf3d628fd77a1d647c5923caa2cdcdc`
- `pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`
- `typing_extensions-4.16.0-py3-none-any.whl`, SHA-256 `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`
- `xlsxwriter-3.3.5-py3-none-any.whl`, SHA-256 `655bd84020f3edbff5b5b6bd188d0b9865064c999aafccdae63e44d3f9dadf7e`

CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; нативная программа не требует Python, reference packages или сторонних crate. Windows не проверен.

## odfpy: один текстовый абзац ODT (1.4.1)

~~~python
from odf.opendocument import OpenDocumentText
from odf.text import P
import io
import base64

d = OpenDocumentText()
d.text.addElement(P(text="Привет & 😀"))
b = io.BytesIO()
d.save(b)
print(base64.b64encode(b.getvalue()).decode("ascii"))
~~~

Только 1..16 полных групп из пяти последовательных операторов верхнего уровня как выше (начальная docstring разрешена). Только явные from-import OpenDocumentText из odf.opendocument и P из odf.text, с необязательными алиасами, и обычные импорты/алиасы io/base64. Имена d,b — разные публичные ASCII имена, не затеняющие импорты/builtins; допустимо повторное связывание между полными группами. Конструктор без аргументов, только document.text.addElement(P(text=literal str)), новый пустой BytesIO(), save(buffer), непосредственный Base64 print. Не поддерживаются другие операторы, произвольные объекты/хранение состояния, проекции байтов, динамический текст или XML/ODT вход.

Текст 0..256 Unicode scalars: HT/LF/CR, U+0020–007E, U+00A0–D7FF, U+E000–FFFD, U+10000–10FFFF, кроме всех plane-terminal noncharacters с младшими 16 битами FFFE/FFFF. Исключаются остальные C0, DEL, C1 и суррогаты; это ограничение исключает замену символов в эталоне. Пробелы, Unicode, tab/LF/CR сохраняются в XML; при повторном открытии CRLF и CR нормализуются в LF по XML. Экранирование &amp; &lt; &gt;, пустой абзац допустим. Отсутствуют макросы/ссылки/markup, внешние ресурсы, другие форматы/стили, произвольное чтение/сохранение файлов или сеть.

Нативный Rust строит оригинальный настоящий ODF 1.2 ZIP32 stored архив ≤8192 байт, строго пять частей: mimetype первым (без extras), content.xml, styles.xml, meta.xml, META-INF/manifest.xml; фиксированный MIME application/vnd.oasis.opendocument.text, корректные namespace/version, один office:body/office:text/text:p, минимальные пустые styles/meta, manifest внутренних частей, CRC32, local/central offsets, EOCD. Без копирования reference artifact, Python, сторонних crate или библиотек в нативном исполнении.

**Семантическое совпадение, не byte/style/metadata identity:** проверяются повторное открытие actual pinned odfpy, тип документа, один текстовый абзац и точный extractText включая пробелы, нормализацию CRLF/CR; независимо проверены ZIP и XML. Не утверждается визуальная/полная API эквивалентность. Эталон — официальный [odfpy 1.4.1](https://pypi.org/project/odfpy/1.4.1/) sdist (без wheel), SHA-256 `db766a6e59c5103212f3cc92ec8dd50a0f3a02790233ed0b52148b70d3c438ec`; dependency pinned defusedxml-0.7.1-py2.py3-none-any.whl, SHA-256 `a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61`. CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; Windows не проверен.

## striprtf: ограниченный ASCII RTF в обычный текст (0.0.35)

~~~python
from striprtf.striprtf import rtf_to_text
text = rtf_to_text(r"{\rtf1\ansi Hello {\b world}\par Next\tab item \{literal\}}")
print(text)
~~~

Поддерживается только один позиционный литерал обычного str,
печатный ASCII32..126 длиной1..4096 байт. Импорты
`from striprtf.striprtf import rtf_to_text [as f]`,
`import striprtf.striprtf [as r]`, `from striprtf import striprtf [as r]`.
Результат обычный нативный str; можно использовать его в существующих
операциях строк. Нет kwargs, динамического input, байтов/файлов/сети.

Точный префикс `{\rtf1\ansi ` с одним ASCII delimiter space, закрытая
внешняя группа без trailing data; вложенные обычные группы допустимы
до глубины16 (включая внешнюю), пустая группа/тело разрешены.
Скобки образуют группы, `\\`, `\{`, `\}` — буквальные
символы. Обычный printable ASCII сохраняется побайтно. Точные
lowercase control words: `\par`, `\line` → LF, `\tab` → TAB;
`\b`, `\b0`, `\b1`, `\i`, `\i0`, `\i1`,
`\ul`, `\ulnone`, `\plain` не выводят текста.
Разбираются maximal ASCII letters, следующие maximal decimal
digits; допустимы только перечисленные точные лексемы.
Один необязательный ASCII space после control word поглощается.
Параметры с минусом перед цифрами отклоняются; одиночный знак
или punctuation за допустимым словом — обычный текст (например,
`\par-` → LF и '-'; `\b+1` → '+1').

**Граница обработки:** raw case-insensitive подстроки `\pict`,
`\bin`, `\fonttbl`, `\field` отклоняются даже при
экранированном backslash, поскольку закреплённый эталон имеет
предварительную обработку таких сигнатур до лексера. Никаких
объектов, бинарных данных, fields, hyperlinks, destinations,
встроенных ресурсов, кодировок, Unicode control words, hex escapes
или произвольного RTF. Unknown, malformed, лишняя закрывающая
скобка/данные, overdepth — нативный ValueError без результата;
вне статической литеральной/ASCII/длиновой грамматики — отказ
трансляции без частичного Rust. Ни эталон, ни нативный код не
исполняют содержимое или не загружают внешние объекты.

Семантика сверяется по точному stdout безопасных синтетических
документов с закреплённым официальным [striprtf 0.0.35](https://pypi.org/project/striprtf/0.0.35/),
wheel `striprtf-0.0.35-py3-none-any.whl`, SHA-256
`2c8e207f47c9de355374d604167b17c99a06eb4d238e07cfba772f8669db60e4`.
Отдельно проверяются атомарные статические отказы и нативные ошибки
debug/optimized, CPython 3.12.16 и Rust 1.96 Linux x86_64.
Готовая программа не требует Python, striprtf или сторонних
Rust-библиотек. Windows не проверен.

## chess: начальная доска, один легальный ход и FEN (2.0.0)

~~~python
import chess
print(chess.Board().fen())
b = chess.Board()
c = b
c.push_uci("e2e4")
print(b.fen())
b = chess.Board()
print(b.fen())
print(c.fen())
~~~

`import chess [as c]`, `from chess import Board [as B]`.
Конструктор `Board()` без аргументов только в main scope; обычное
публичное ASCII имя переменной, не затеняющее импорт или builtin.
Присваивание Board переменной, общий alias и повторное связывание
Board того же типа. Native shared state: c=b видит изменения b;
новый b=Board() независим от прежнего c. `Board().fen()` либо
`b.fen()` без аргументов возвращает обычный str для поддерживаемых
операций. `b.push_uci("e2e4")` только самостоятельный оператор для
именованного Board в main scope; точный один позиционный литерал
обычного str из четырёх символов `[a-h][1-8][a-h][1-8]`, без kwargs.
Возвращаемый upstream объект Move недоступен: не сохраняется,
не печатается, не используется как выражение.

Нативная начальная стандартная доска 8x8, алгоритмическая расстановка
фигур. Допустим ровно один легальный первый ход белых на каждый
Board: 16 пешечных ходов (по одной/две свободные клетки вперёд)
и 4 коневых хода из b1/g1 на свободную клетку. Сериализация FEN
через сжатие пустых клеток, w до хода и b после, права рокировки
KQkq неизменны, en passant по умолчанию legal '-' (после первого
хода нет возможности взятия на проходе), halfmove0 для пешки и1
для коня, fullmove1. Незаконный первый ход или второй push
отклоняется нативным ValueError ограниченного subset. Null move
(0000, включая допускаемый эталоном a1a1) намеренно вне subset.
Никаких произвольных FEN, других вариантов, последующих ходов,
других полей/состояния/мутации, identity/equality/truth/len/display
доски, локальных Board в функциях или общих шахматных правил,
engine/поиска ходов, ресурсов, файлов или сети.

Эталон: официальный [chess 2.0.0](https://pypi.org/project/chess/2.0.0/),
wheel `chess-2.0.0-py3-none-any.whl`, SHA-256
`9380ec671a1a3234cbbded1605381f5e7ff3a975fdf276b28bff1faa73c65033`.
Эталон выполняется только в тестах; GPL-код/данные его реализации
не копируются/не встраиваются в Rust. Правила начального положения,
ходов пешек/коней и FEN реализованы независимо. Проверяются все
20 легальных первых ходов, alias/rebind, повторные чтения FEN,
статические атомарные отказы и нативные ошибки debug/optimized.
CPython 3.12.16 и Rust 1.96 Linux x86_64. Готовая программа
не требует Python, chess или сторонних Rust-библиотек.
Windows не проверен.

## python-frontmatter: метаданные и тело Markdown (1.3.0)

~~~python
from frontmatter import loads
print(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n').content)
print(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n')['title'])
print(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n').metadata['draft'])
print(len(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n').metadata))
~~~

Только `frontmatter.loads(один позиционный str-литерал)` и непосредственная проекция `.content`, `len(... .metadata)` с незатенённым builtin, `...['known_key']` или `.metadata['known_key']`. `import frontmatter [as M]` или `from frontmatter import loads [as L]`. Не сохраняется объект Post или словарь metadata; неизвестный/вычисляемый ключ, опции/kwargs, обработчики, другие API не поддержаны.

Точная каноническая структура документа — открытие `---` и LF, 0..32 строк `key: scalar` и LF, закрытие `---` и LF, далее тело. Весь literal ≤8192 UTF8 bytes, тело ≤4096 UTF8 bytes. LF обязателен, CR, начальные/конечные пробелы в delimiter/header structure, комментарии, пустые строки header, вложения, flow values, aliases/anchors/merge keys, YAML tags/directives/общий YAML запрещены. Ключи уникальные ASCII `[a-z][a-z0-9_]{0,31}`, исключены YAML 1.1 special keys true,false,null,yes,no,on,off. `.metadata` key обязательно известен статически.

Строго четыре scalar type: явные двойные кавычки и текст 0..256 XML-compatible Unicode scalars U+0020–007E/U+00A0–D7FF/U+E000–FFFD/U+10000–10FFFF без двойных кавычек, обратной косой черты, U+2028/U+2029 (YAML quoted scalar folding), без controls/DEL/C1, суррогатов, FFFE/FFFF; ровно `0` или `-?[1-9][0-9]{0,17}` для int без +/leading zero/-0; ровно lowercase true/false для bool, null для None. Safe YAML-looking strings внутри допустимых кавычек сохраняются буквально.

Тело — обычные XML-compatible Unicode scalars из тех же диапазонов плюс LF/tab (кавычки/backslash/U+2028/U+2029 разрешены), внутреннее содержимое не меняется. Нормализация внешних пробельных символов соответствует Python `str.strip()`; LF/tab/Unicode spaces с краёв удаляются, пустое тело допустимо. Никакого анализа Markdown, выполнения YAML, импорта произвольного пакета, внешних ресурсов, файлов/сетей. Native Rust повторно валидирует весь документ и тип проекции; не копируется CPython PyYAML parser, это независимый bounded grammar.

Эталон: официальный [python-frontmatter 1.3.0](https://pypi.org/project/python-frontmatter/1.3.0/) и PyYAML 6.0.5 CSafeLoader, pinned wheels:
- `python_frontmatter-1.3.0-py3-none-any.whl`, SHA-256 `9f7dd9260bec99044219159a329f64f039087f9d1a2124c9442556f2fe6f82ec`
- `pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426`

CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; нативная программа не требует Python, reference packages или сторонних crate. Windows не проверен.

## icalendar: SUMMARY одного календарного события (7.3.3)

~~~python
from icalendar import Calendar
print(str(Calendar.from_ical(
    "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Test//EN\nBEGIN:VEVENT\n"
    "SUMMARY:Привет\\, мир\nEND:VEVENT\nEND:VCALENDAR\n"
).walk("VEVENT")[0]["SUMMARY"]))
~~~

Только непосредственная проекция `str(Calendar.from_ical(literal).walk('VEVENT')[0]['SUMMARY'])`, обычный literal int 0 (не bool/унарный/вычисляемый), точные str ключи и незатенённый builtin str. Вход — обычный литерал str или bytes строгого UTF-8 ≤2048 байт, не динамическое значение, без kwargs. `import icalendar [as X]` и `from icalendar import Calendar [as C]` поддерживаются. Результат обычная нативная строка, не объект Calendar, Event, свойство vText или список.

Строгий ограниченный порядок content-lines: BEGIN:VCALENDAR, VERSION:2.0, PRODID:1..128 ASCII символов [A-Za-z0-9 ._/-] (без начального/конечного SP), BEGIN:VEVENT, SUMMARY:<TEXT>, END:VEVENT, END:VCALENDAR. Единый LF или CRLF во всём документе, обязательный последний EOL. Только SUMMARY допускает 0..16 непустых folded continuation lines с первым SP/HT, причём после первого маркера нужен минимум один символ. Удаляется ровно первый маркер, затем однопроходное декодирование TEXT: `\\`, `\n`, `\N`, `\,`, `\;`; другие/dangling escapes и необработанные запятая/точка с запятой исключены. Результат 0..256 Unicode scalars, HT и обычные U+0020–007E/U+00A0–D7FF/U+E000–FFFD/U+10000–10FFFF; LF только через escape или EOL, остальные C0, DEL, C1, суррогаты исключены. Сохраняются пробелы, Unicode, escaped punctuation и переносы строк. Нет параметров свойств, остальных полей, других компонентов/алармов, разборов дат/часов/timezones, URI/attachments, arbitrary iCal parser, файлов, сети или внешних ресурсов. Это узкий синтетический формат, не универсальная проверка RFC validity; не заявляется реализация остальных API.

Структура content-lines и Unicode проверяются при трансляции и повторно в чистом Rust при выполнении; нативная функция складывает continuation, декодирует escapes и возвращает точную строку, без Python/сторонних crate. Синтетические fixture actual reference: официальный [icalendar 7.3.3](https://pypi.org/project/icalendar/7.3.3/) и pinned wheels:

- `icalendar-7.3.3-py3-none-any.whl`, SHA-256 `8bc797aab033668a20228951b8106f01cdc5f4ceb44f48df9f3a303c5ad4a278`
- `python_dateutil-2.9.0.post0-py2.py3-none-any.whl`, SHA-256 `a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427`
- `six-1.17.0-py2.py3-none-any.whl`, SHA-256 `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`
- `typing_extensions-4.16.0-py3-none-any.whl`, SHA-256 `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`
- `tzdata-2026.6-py2.py3-none-any.whl`, SHA-256 `0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec`

CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; Windows не проверен.

## vobject: синтетическая vCard 3.0, только FN (0.9.12)

~~~python
from vobject import readOne
print(readOne("BEGIN:VCARD\r\nVERSION:3.0\r\nN:;;;;\r\nFN:Synthetic Example\r\nEND:VCARD\r\n").fn.value)
~~~

`import vobject [as v]`, `from vobject import readOne [as R]`.
Только непосредственные `readOne(литерал str).name` (VCARD),
`.fn.name` (FN) или `.fn.value` (обычный нативный str).
Все три проекции проверяют весь документ. Нет хранимой модели
компонента/свойства, динамического input, bytes, kwargs или
других атрибутов.

Точные строки uppercase BEGIN:VCARD, VERSION:3.0, N:;;;; (фиксированное
пустое N), FN:<TEXT>, END:VCARD. Обязательное одинаковое LF или CRLF
включая конец документа, UTF8 до2048 байт. Только FN допускает
0..16 folded continuation lines SP/HT с непустым остатком;
ровно один начальный marker удаляется. После unfolding однопроходное
декодирование `\\`, `\n`/`\N` (LF), `\,`, `\;`; escape может
быть разделён между физическими строками. Декодированный текст
0..256 Unicode scalars, raw HT и U+0020..007E/U+00A0..D7FF/
U+E000..FFFD/U+10000..10FFFF, сохраняются пробелы, исключены
C0/C1/DEL, суррогаты, U+FFFE/FFFF, literal unescaped comma/semicolon,
colon/slash/@ в FN (консервативная граница без URI/email-подобного
содержимого), неизвестные/dangling escape, malformed EOL и лишние строки.
Unfolded ASCII-case-insensitive substring quoted-printable отклоняется
даже без параметра: эталон имеет предварительную обработку legacy QP
до разбора свойств, и такая строка может изменить folding.

Нет других полей (EMAIL/TEL/PHOTO), parameters, URI, реальных
контактов/контактного хранилища, encoded resources, файлов, сети
или общего разбора vCard. Нативный Rust реализует собственную
ограниченную проверку и parser. Статическая проверка всех
документов перед трансляцией, нативная проверка bounds/структуры
повторно. Malformed/dynamic исходный код отклоняется атомарно;
отдельные тесты нативного parser guard вызывают ValueError на
отклоняемых синтетических литералах.

Эталон: официальный [vobject 0.9.12](https://pypi.org/project/vobject/0.9.12/)
и закреплённые колёса:

- `vobject-0.9.12-py2.py3-none-any.whl`, SHA-256 `47c043daae3bf7a11170ab8c2e5a5f96379fd44fa6dc9a3ecf36e69fb853592e`
- `python_dateutil-2.9.0.post0-py2.py3-none-any.whl`, SHA-256 `a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427`
- `six-1.17.0-py2.py3-none-any.whl`, SHA-256 `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`
- `pytz-2026.6-py2.py3-none-any.whl`, SHA-256 `7fed3fee8fd6bd4a2b7b75a8d56021d0624127bf69bd5691f115db929ac570b3`
- `tzdata-2026.6-py2.py3-none-any.whl`, SHA-256 `0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec`

Все input эталона синтетические и заранее ограниченные; нет
реальных контактных данных или arbitrary parsing. Проверяются точные
выходные строки всех трёх проекций в debug/optimized, CPython 3.12.16
и Rust 1.96 Linux x86_64. Готовая программа не требует Python,
vobject, dateutil, six, pytz, tzdata или сторонних Rust-библиотек.
Windows не проверен.

## markdownify: один HTML emphasis tag в Markdown (1.2.4)

~~~python
from markdownify import markdownify
print(markdownify("<strong>Привет &amp; Café</strong>"))
print(markdownify("<em>a*b_c</em>"))
~~~

`import markdownify [as m]`, `from markdownify import markdownify [as M]`.
Только один позиционный литерал обычного Unicode str, до4096 UTF8 байт.
Точно одна от начала до конца пара строчных тегов strong/b/em/i,
без attributes, nesting, дополнительного текста снаружи, других HTML
tags или синтаксиса. Результат обычный нативный str.

Допускаются 0..256 декодированных Unicode scalars: raw ASCII32..126
кроме angle brackets, ampersand, slash/backslash, colon/@, square
brackets/backtick; U+00A1..00FF (NBSP исключён), U+0400..04FF
(кириллица). Raw controls, newlines, другое Unicode и whitespace
отклоняются. Ampersand только в точных entities `&amp;`, `&quot;`,
`&#39;`; однократное нерекурсивное декодирование. Нет других
entities/сырого &, произвольной HTML-разметки, URL/links, ресурсов,
файлов, сети, HTML execution, DOM или kwargs.

ASCII space runs сжимаются до одного пробела; пустое тело или
тело из одних пробелов дают пустую строку. Непустой текст
сохраняет ровно один начальный/конечный ASCII space если он был;
core обёрнут `**` (strong/b) либо `*` (em/i), каждый literal
`*` и `_` в core экранируется обратным слешем. Остальной
допустимый текст сохраняется. Например `<em>a*b_c</em>` даёт
`*a\*b\_c*`. Не заявлена общая реализация HTML-to-Markdown
или поддержка всех опций markdownify.

Точная статическая проверка всего литерала перед трансляцией и
независимо реализованный нативный parser guard. Неизвестный тег,
атрибуты, malformed/unknown entity, недопустимые символы, overcap
или динамический источник отклоняются атомарно; реальные нативные
guard tests проверяют ValueError на отклоняемых синтетических
литералах. Эталон выполняет только допустимые безопасные
синтетические фрагменты, без внешнего HTML/ресурсов.

Эталон: официальный [markdownify 1.2.4](https://pypi.org/project/markdownify/1.2.4/)
и закреплённые колёса:

- `markdownify-1.2.4-py3-none-any.whl`, SHA-256 `e0375484fdd2bb007e86779fe34c59673d0011b14f8299953aaf0bf092269220`
- `beautifulsoup4-4.15.0-py3-none-any.whl`, SHA-256 `d6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9`
- `soupsieve-4.1.6-py3-none-any.whl`, SHA-256 `85558f511c7d71e6695637939f3ff5997d54100abeca44df0d02903fe9368808`
- `typing_extensions-4.16.0-py3-none-any.whl`, SHA-256 `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8`

CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Выходной код не требует Python, markdownify, BeautifulSoup,
soupsieve, typing_extensions или сторонних Rust-библиотек.
Windows не проверен.

## html2text: один простой абзац или label локального якоря (2025.4.15)

~~~python
from html2text import html2text
print(html2text('<p>Привет  world</p>'), end='')
print(html2text('<p><a href="#section">Local fragment</a></p>', bodywidth=0), end='')
~~~

Только одна позиционная обычная строка-литерал, `import html2text [as M]` или `from html2text import html2text [as H]`. Точная форма `<p>label</p>` или `<p><a href="#id">label</a></p>` с локальным ASCII id `[a-z][a-z0-9_-]{0,31}` и двойными кавычками, без других атрибутов/вложений/внешнего текста. Pinned html2text по умолчанию пропускает внутренние ссылки, поэтому в этой форме выводится только label, не URL или Markdown link. Никаких внешних/относительных URL, URI, ресурсов, файлов/сетей; никакой произвольной HTML-разметки/объектов/динамического входа/исполнения.

Вход ≤4096 UTF8 bytes, label 0..64 Unicode scalars при default width78 (вывод до65 символов перед суффиксом, перенос не нужен), или 0..256 при единственном точном keyword `bodywidth=0` (без переносов). Raw ASCII32..126 кроме angle brackets, ampersand, slash/backslash, colon/@, square brackets/backtick/pipe; U+00A0..00FF и U+0400..04FF. Не поддерживаются entities, TAB/LF, CR, другие Unicode, дополнительные kwargs. Весь literal сначала проверяется статически, затем повторно native parser.

ASCII spaces и raw NBSP схлопываются в один SP, ведущий SP удаляется. Escape начального + перед SP, - перед SP или -, ASCII digits plus dot перед SP (например `12. item` → `12\. item`). При default финальный SP удаляется, кроме неэкранированного ведущего `-` или `*` (но не `**`), где reference skipwrap сохраняет SP. Default заканчивается LF LF, `bodywidth=0` сохраняет один trailing SP в непустом label и заканчивается LF. Пустой/только пробельный label даёт только соответствующий суффикс. Точное совпадение вывода для данной ограниченной грамматики, не реализация произвольного HTML→Markdown/переносов.

Эталон: официальный [html2text 2025.4.15](https://pypi.org/project/html2text/2025.4.15/), `html2text-2025.4.15-py3-none-any.whl`, SHA-256 `00569167ffdab3d7767a4cdf589b7f57e777a5ed28d12907d8c58769ec734acc`. CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; нативная программа не требует Python, reference packages или сторонних crate. Windows не проверен.

## feedparser: ограниченные RSS title и количество item (6.0.14)

~~~python
from feedparser import parse
print(parse(b'<rss version="2.0"><channel><title>News &amp; notes</title></channel></rss>').feed.title)
print(len(parse(b'<rss version="2.0"><channel><title>News</title><item><title>One</title></item></channel></rss>').entries))
print(parse(b'<rss version="2.0"><channel><title>News</title><item><title>One</title></item></channel></rss>').entries[0].title)
~~~

Только непосредственные проекции `parse(literal bytes).feed.title`, `len(parse(literal bytes).entries)` с незатенённым builtin len, либо `parse(literal bytes).entries[0].title` (обычный неbool literal int 0, не унарный/вычисляемый; требуется минимум один item). Результат обычная нативная str/int, не FeedParserDict, feed/entry object или список. `import feedparser [as F]`, `from feedparser import parse [as P]` поддерживаются. Вход — один positional bytes-литерал строгого UTF-8 ≤16384 байт, без kwargs/динамического входа/строки URL или имени файла.

Ограниченный точный формат байтов: `<rss version="2.0"><channel><title>T</title>`, 0..16 подряд `<item><title>T</title></item>`, затем `</channel></rss>`; никаких промежуточных пробелов, иных элементов/атрибутов/объявлений. Title 0..256 decoded Unicode scalars **до** CRLF/CR нормализации и strip, HT/LF/CR, U+0020–007E/U+00A0–D7FF/U+E000–FFFD/U+10000–10FFFF, кроме сырых < > &. Только пять predefined XML сущностей &amp; &lt; &gt; &apos; &quot; декодируются ровно один раз; escaped markup остаётся обычным текстом. XML CRLF/CR нормализуются в LF, затем Python str.strip; сохраняется внутреннее whitespace/Unicode. Исключаются остальные C0, DEL, C1, суррогаты, сырой markup, произвольные/числовые references, DTD, PI, comments, CDATA, namespaces, XInclude. Нет link/URI/attachments, прочих полей RSS/Atom, произвольного XML, внешних ресурсов, файлов или сети. Поддержка только этой синтетической формы; не обещается полная RSS/RFC-валидность или реализация всего API.

Структура и UTF-8 проверяются статически и повторно при выполнении; нативная Rust функция разбирает ограниченный envelope, titles, сущности/пробелы и возвращает точные проекции. Нет Python/сторонних crate в нативном исполнении. Эталон — официальный [feedparser 6.0.14](https://pypi.org/project/feedparser/6.0.14/) wheel SHA-256 `e35e3f760151b0c3b22cac9684155cae186a233e16c49bcbc6c49e91e3131137` и pinned feedparser_sgmllib-2.2.0-py3-none-any.whl SHA-256 `291234ce8ef9c212f25736a006b38c2cda22efa06ac1b1965290c96cde32b19e`. CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; Windows не проверен.

## bsdiff4: ограниченное бинарное различие BSDIFF40 (1.4.4)

~~~python
import bsdiff4 as b
print(b.patch(b'abc', b.diff(b'abc', b'ABCextra')))
~~~

Поддерживается только непосредственное вложенное
`patch(old_literal,diff(same_old_literal,new_literal))`,
через import bsdiff4 [as b] или from bsdiff4 import diff,patch
(алиасы допустимы). Ровно позиционные литералы обычного bytes
0..256 байт, два old должны совпадать по значению. Результат
обычный bytes, используется существующий нативный тип.

Нативно строится реальный переносимый BSDIFF40 wire:
32-byte header, два signed-magnitude little-endian размера
сжатых секций и длина нового содержимого; одна control triple
(перекрытие min(old,new), длина хвоста, seek=0), diff как
побайтовая разность modulo256, extra как оставшийся хвост.
Каждый поток является стандартным BZip2, независимый bounded
Rust encoder RLE1 → BWT → MTF → RLE2 → canonical fixed Huffman
с CRC. Перед восстановлением нативный apply проверяет magic,
ограничения/заголовок/границы, использует существующий
проверяемый BZip2 decoder (CRC, framing, максимум 4MiB даже
при ошибочном внутреннем вызове), проверяет длины, точное
каноническое повторное кодирование и control triple, затем
применяет сложение старых байтов и delta modulo256,
дополняет хвостом. Общий wire максимум2048 байт, каждый
сжатый поток максимум1024; декодированный control ровно24,
diff и extra максимум256. Не identity shortcut.

Равенство с Python проверяется для восстановленных bytes,
**не** для оптимизированного upstream diff wire (алгоритм
поиска совпадений upstream не реализован). Отдельно каждый
нативный patch проверяется стандартным CPython bz2.decompress
и реальным pinned bsdiff4.patch на синтетических входах.
Отдельный diff, хранение/загрузка patch, произвольный wire,
динамические значения, файлы, опции, сетевые/другие API
не поддержаны; ошибочные формы отклоняются атомарно.
Внутренний parser проверяется лишь на синтетическом
каноническом формате и безопасных мутациях, внешнее
произвольное содержимое не принимается.

Эталон: официальный [bsdiff4 1.4.4](https://pypi.org/project/bsdiff4/1.4.4/),
закреплённое колесо:

- `bsdiff4-1.4.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl`, SHA-256 `61ef68db8fb42c084850aeedb8331b247dba60eccf3dfdc26295d6d622b2296d`

CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Выходной код не требует Python, BZip2 или сторонних
Rust-библиотек. Windows не проверен.

## lark: фиксированная арифметическая грамматика LALR (1.3.1)

~~~python
from lark import Lark
print(Lark('start: sum\n?sum: sum "+" product -> add\n    | sum "-" product -> sub\n    | product\n?product: product "*" atom -> mul\n        | product "/" atom -> div\n        | atom\n?atom: NUMBER -> number\n     | "(" sum ")"\nNUMBER: /[0-9]+/\n%ignore /[ \\t]+/\n', parser='lalr').parse('01 + 2 * (3 - 4) / 0').pretty())
~~~

Поддерживается только непосредственная форма
`Lark(exact_grammar_literal, parser='lalr').parse(expression_literal).pretty()`
через `import lark [as l]`, `from lark import Lark [as L]`.
Точная строка grammar (с завершающим LF; regex содержит буквальный
обратный слеш перед t):

~~~text
start: sum
?sum: sum "+" product -> add
    | sum "-" product -> sub
    | product
?product: product "*" atom -> mul
        | product "/" atom -> div
        | atom
?atom: NUMBER -> number
     | "(" sum ")"
NUMBER: /[0-9]+/
%ignore /[ \t]+/
~~~

Нативно строится дерево fixed grammar: `start` и бинарные
`add/sub/mul/div` с левой ассоциативностью и обычным
приоритетом, скобки меняют группировку но не добавляют node;
`number` сохраняет точный текст ASCII-числа включая
ведущие нули. Реальная рекурсивно-нисходящая обработка
фиксированных продукций и построение дерева, не
вычисление выражения (0/0 допустимо). Exact `.pretty()`
отступы по два пробела, number + TAB + lexeme, LF на каждой
строке. Результат обычный нативный str.

Один literal ASCII expression до1024 байт; число 1..16
цифр, всего 1..64 чисел, не более256 meaningful tokens
(числа, бинарные операторы, скобки), вложенность скобок
до16; пробелы и TAB игнорируются. Максимум32768 байт
выхода. Никаких десятичных дробей, unary operators,
exponent, Unicode digits, newline, других символов/
продукций, callback/transformer, evaluation, dynamic grammar,
parser/lexer options (кроме точного parser='lalr'),
хранения parser/tree, произвольных данных, файлов, сети.
Статическая полная проверка формы/литерала и независимый
нативный guard отклоняют ошибочные/overcap формы.

Эталон: официальный [lark 1.3.1](https://pypi.org/project/lark/1.3.1/),
закреплённое колесо:

- `lark-1.3.1-py3-none-any.whl`, SHA-256 `c629b661023a014c37da873b4ff58a817398d12635d3bbb2c5a03be7fe5d1e12`

CPython 3.12.16 и Rust 1.96 Linux x86_64, debug/optimized.
Выходной код не требует Python, Lark или сторонних
Rust-библиотек. Windows не проверен. Не заявлена
поддержка произвольного LALR/других грамматик.

## pyparsing: строгий Word(nums) для ASCII-числа (3.3.4)

~~~python
from pyparsing import Word, nums
print(Word(nums).parse_string('  0012abc')[0])
print(Word(nums).parse_string('  0012 \t\n', parse_all=True)[-1])
print(len(Word(nums).parse_string('42')))
~~~

Только непосредственная форма `Word(nums).parse_string(один str-литерал)[0/-1]` или незатенённый `len(...)`. `import pyparsing [as P]`, `from pyparsing import Word [as W], nums [as N]`; Word принимает один прямой импортированный nums, не произвольный str/variable/grammar. Обычная строковая константа nums='0123456789' доступна и отдельно. Optional exact keyword `parse_all=True` или `parse_all=False` (обычный bool, default False); не positional bool, другие kwargs или aliases. Индекс известный знаковый целочисленный литерал 0/-1, включая +0/-0 (не bool, не вычисление), один token в ParseResults; не сохраняется parser/ParseResults, другие проекции не поддерживаются.

Вход 1..1024 bytes ASCII printable 32..126 или default whitespace SP/TAB/LF/CR. Пропускаются ведущие SP/TAB/LF/CR, затем строго 1..64 последовательные цифры ASCII [0-9], сохраняется исходная строка токена, включая начальные нули. Parse_all=False допускает остальной suffix из этих разрешённых ASCII bytes (не анализируется и не выполняется); True допускает только SP/TAB/LF/CR после токена. Нет знака, decimal point или знакового числа как целого токена, динамики, Unicode, VT/FF/других controls, произвольных грамматик/комбинаторов/callbacks/parse actions/options, ресурсов, файлов или сети. Полная статическая и повторная нативная проверка, ошибка/неподдержанное вне грамматики отклоняется атомарно; не воспроизводятся произвольные ParseException сообщения или позиции.

Эталон: официальный [pyparsing 3.3.4](https://pypi.org/project/pyparsing/3.3.4/), `pyparsing-3.3.4-py3-none-any.whl`, SHA-256 `908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac`. CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; нативная программа не требует Python, reference packages или сторонних crate. Windows не проверен.

## parsimonious: одна литеральная ordered-choice PEG альтернатива (0.11.0)

~~~python
from parsimonious.grammar import Grammar
print(Grammar('start = "ab" / "a"').parse("ab").text)
print(Grammar('start = "Привет" / "😀"').parse("😀").end)
print(Grammar('start = "ab" / "a"').parse("a").start)
~~~

Только непосредственная проекция `Grammar(literal str).parse(literal str).text`, `.start` или `.end` (обычные str/int результаты). Один позиционный литерал для каждого вызова, без kwargs/опций. Импорты: `from parsimonious.grammar import Grammar [as G]`, `from parsimonious import Grammar [as G]`, `import parsimonious [as P]` с P.Grammar. Не поддерживается сохранённый grammar/node или произвольный DSL.

Точный формат одного правила `start = "A" / "B"` с фиксированными ASCII пробелами и двойными кавычками, без иной грамматики/переносов. A и B — 1..64 Unicode scalars, вход — 1..256 Unicode scalars, все обычные U+0020–007E/U+00A0–D7FF/U+E000–FFFD/U+10000–10FFFF кроме двойной кавычки/обратной косой черты; C0/DEL/C1/суррогаты исключены. Грамматика ≤527 UTF-8 bytes, вход ≤1024 UTF-8 bytes.

Настоящий упорядоченный PEG выбор проверяет первый успешный префикс A прежде B. `parse()` затем требует полного потребления входа: например, правило `start = "a" / "ab"` на входе `"ab"` отвергается как incomplete, даже если B целиком подошла бы. Никакого выбора длиннейшего совпадения или повторной попытки после успешного префикса. `.text` — точный вход, `.start`=0, `.end` — число Unicode scalars, не UTF-8 bytes. No-match и incomplete в этом ограниченном статическом интерфейсе отвергаются до генерации Rust, а нативная функция повторно проверяет всю грамматику, выбор и границы.

Нет произвольных правил, регулярных выражений, quantifier, callbacks, dynamic grammar/input, execution, файлов или сети. Не обещается общая совместимость библиотеки/PEG. Эталон — официальный [parsimonious 0.11.0](https://pypi.org/project/parsimonious/0.11.0/) wheel SHA-256 `32e3818abf9f05b3b9f3b6d87d128645e30177e91f614d2277d88a0aea98fae2` и pinned regex-2026.1.15-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl SHA-256 `c32bef3e7aeee75746748643667668ef941d28b003bfc89994ecf09a10f7a1b5`. CPython 3.12.16 и Rust 1.96 Linux x86_64 debug/optimized; Windows не проверен. Нативное исполнение без Python/сторонних crate.

## kiwisolver: одно точное равенство (1.4.9)

~~~python
from kiwisolver import Variable, Solver
# Публичное значение переменной изначально равно 0.0.
x = Variable("position")
solver = Solver()
print(x.value())  # 0.0
# Решатель запоминает единственное обязательное равенство.
solver.addConstraint(x == -7)
print(x.value())  # 0.0, значение ещё не обновлено
solver.updateVariables()
print(x.value())  # -7.0
~~~

На уровне модуля 1–16 независимых полных последовательностей только с
импортами kiwisolver: именованные Variable с одним литеральным ASCII
идентификатором 1–64 байта (первый символ — буква) и Solver без аргументов;
необязательный print(v.value()) перед addConstraint и перед updateVariables;
одно обязательное равенство вида v == целый либо целочисленный конечный float
литерал от -1000000 до 1000000 (не bool, допустим один знак + или -);
standalone updateVariables и обязательный финальный print(v.value()).
Имена объектов различны в каждой последовательности и не встроенные;
в следующей последовательности допускается повторное использование имён.
Решатель хранит ограничение, переменная получает точное решение только при
updateVariables; начальный +0.0 и знак литерала -0.0 сохраняются.
Не общий симплекс или Cassowary: несколько ограничений, неравенства,
переопределения, динамические/constants expressions, strength, edit/suggest,
псевдонимы объектов и прочие API вне подмножества. Нет Python runtime.
Эталон: официальный Linux CPython 3.12.16 wheel kiwisolver-1.4.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl, SHA-256
f6008a4919fdbc0b0097089f67a1eb55d950ed7e90ce2cc3e640abadd2757a04. Windows не проверен.

## palettable: чтение RGB палитры Set1_3 (3.3.3)

~~~python
from palettable.colorbrewer.qualitative import Set1_3

colors = Set1_3.colors
print(colors)
print(len(colors), len(colors[-1]))
print(colors[0][0], colors[-1][-1])
~~~

Ожидается:
~~~
[[228, 26, 28], [55, 126, 184], [77, 175, 74]]
3 3
228 74
~~~

Ограниченный нативный адаптер: только непосредственное свойство
`colorbrewer.qualitative.Set1_3.colors` на уровне модуля; разрешён прямой
импорт Set1_3 (включая псевдоним), полный импорт модуля
`palettable.colorbrewer.qualitative` с псевдонимом или без, или
`from palettable.colorbrewer import qualitative`. Rust хранит девять
версионных RGB u8-значений, целые проекции и отдельные неизменяемые
типы списка и строки. Доступны print/str/len/bool, сохранение
результатов и псевдонимов, обычные целочисленные литеральные индексы
-16..15 (одиночный знак +/-); индексы -3..2 допустимы,
остальные в заявленном диапазоне дают точную ошибку списка Python.
Нет изменяемых списков, сравнения/идентичности, динамических индексов,
срезов, итерации, иных палитр/атрибутов, рендеринга или внешнего runtime.
В эталоне Python палитра и строки — общие изменяемые объекты; в этом
подмножестве изменение и идентичность намеренно не поддерживаются.

Эталон: официальный [palettable 3.3.3](https://pypi.org/project/palettable/3.3.3/)
wheel `palettable-3.3.3-py2.py3-none-any.whl`, SHA-256
`74e9e7d7fe5a9be065e02397558ed1777b2df0b793a6f4ce1a5ee74f74fb0caa`,
CPython 3.12.16 Linux. Тест сравнивает фактический вывод
эталона с собранными Rust-программами, без установки библиотеки,
проверяет весь набор допустимых знаковых индексов, ошибки и отказы.
В исполняемый Rust не встраиваются файлы пакета или код Python.

This product includes color specifications and designs developed by Cynthia Brewer (http://colorbrewer.org/).
Уведомление и условия лицензии ColorBrewer сохранены в комментарии
`native/palettable.rs` по точному файлу лицензии из эталонного wheel
(SHA-256 `5234708d1b321285ceb71a1fa2475a8ea515226fa626cd3cd71cbee48e0db8d6`).

## mizani: явное линейное масштабирование (0.14.6)

```python
from mizani.bounds import rescale

result = rescale([-5.0, 0.0, 5.0, 10.0, 15.0], to=(0.0, 2.0), _from=(0.0, 10.0))
print(len(result), float(result[0]), float(result[2]), float(result[-1]))
# 5 0.0 1.0 2.0

step = rescale([-1.0, 0.0, 1.0], to=(-2.0, 3.0), _from=(0.0, 0.0))
print(float(step[0]), float(step[1]), float(step[2]))
# -2.0 3.0 3.0
```

Ограниченный нативный адаптер принимает строго один позиционный плоский список
из 0..256 литералов `int`/`float` или непосредственный `np.array` с таким списком
и явным `dtype=np.float64`. Все числа — конечные целочисленные значения от
−1 000 000 до +1 000 000, `bool` исключён, знак `-0.0` сохраняется. Оба
именованных диапазона `to=(c,d)` и `_from=(a,b)` обязательны; это двухэлементные
литеральные кортежи с теми же ограничениями. `a <= b`; выходной диапазон может
быть возрастающим, убывающим или постоянным. Обрабатываются левое/правое
ограничение, точные границы, и случай `a == b` (слева — `c`, на границе и справа
— `d`, не середина). Результат — независимый неизменяемый массив Rust `Vec<f64>`.
В исходном коде поддерживаются сохранённые результаты, псевдонимы, `len(result)`
и явное `float(result[i])` с литеральным целым индексом i64 (в том числе
отрицательным). Поддерживаются явные импорты `mizani.bounds` с псевдонимом или
без, `from mizani import bounds` и `from mizani.bounds import rescale`.
Вызовы работают на уровне модуля; без изменения результата, формата NumPy,
срезов, произвольных массивов, иных функций, неявных диапазонов, NaN/Inf,
нецелых входных значений или динамического Python. Сгенерированный Rust не
загружает mizani, NumPy или Python runtime. Эталон Linux x86_64: CPython
3.12.16, официальный mizani 0.14.6 wheel SHA-256
`a3d3ec364018efaa0e259d530303576156bac7741faa66167c9b50aaf19c3d73`, NumPy
2.5.5 SHA-256 `704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507`,
pandas 3.1.2 и его зависимости (точные хеши в `tests/mizani_conformance.py`).


## patsy: числовая дизайн-матрица с константой (1.0.3)

```python
from patsy import dmatrix
matrix = dmatrix('1 + x', {'x': [-2.5, 0.0, 3]})
print(len(matrix), matrix.shape[0], matrix.shape[1])
print(float(matrix[0, 0]), float(matrix[0, 1]))
print(float(matrix[-1, -2]), float(matrix[-1, -1]))
```

Результат:

```text
3 3 2
1.0 -2.5
1.0 3.0
```

Проверено ограниченное подмножество `patsy.dmatrix` с точной литеральной
формулой `1 + x` и единственным ключом `x` в непосредственном словаре,
второй аргумент позиционный или `data=`. Плоский литеральный список до 256
элементов (включая пустой); обычные целые и конечные float64 в пределах
±1000000, включая дробные значения, субнормальные и знаковый ноль. Нативно
строятся строки `[1.0, x]` в исходном порядке без Python/NumPy runtime;
пустому списку соответствует форма (0, 2). Доступ только к `len(matrix)`,
`matrix.shape[литеральная знаковая ось i64]` и
`float(matrix[литеральная строка i64, литеральный столбец i64])` на уровне
модуля. Отрицательная индексация и ошибки границ сверены с NumPy; алиасы
допустимы только для чтения. Бинарные значения должны совпадать точно,
универсальная идентичность десятичного форматирования не заявляется.

Другие формулы и выражения, вычисляемые данные, bool/NaN/Inf, категории,
пропуски, матрицы NumPy/Pandas на входе, другие параметры, design_info,
форматирование/сравнение/изменение всей матрицы, срезы и другие API не
поддерживаются. Формула не исполняется и не передаётся Python eval.
Эталон: официальный [Patsy 1.0.3](https://pypi.org/project/patsy/1.0.3/),
NumPy 2.5.5, Packaging 26.2, CPython 3.12.16 Linux x86_64; Windows отдельно
не проверен.


## h5py: один непрерывный int32-набор в HDF5

Первый ограниченный фрагмент `h5py==3.16.0` создаёт настоящий HDF5 v0 в памяти, без сторонних библиотек в готовой Rust-программе. Поддерживаются только полные последовательности из девяти верхнеуровневых выражений/присваиваний (до 16 независимых последовательностей, без других инструкций):

~~~python
from io import BytesIO
from h5py import File
buffer = BytesIO()
f = File(buffer, 'w', libver='earliest')
dataset = f.create_dataset('data', data=[-2147483648, 0, 2147483647], dtype='<i4', track_times=False)
print(dataset[:].tolist())
f.close()
print(len(buffer.getvalue()))
f = File(buffer, 'r', libver='earliest')
print(f['data'][:].tolist())
f.close()
~~~

Вывод: `[-2147483648, 0, 2147483647]`, `1412`, `[-2147483648, 0, 2147483647]` (на отдельных строках). Для выгрузки самих байтов вместо `print(len(buffer.getvalue()))` можно использовать `print(base64.b64encode(buffer.getvalue()).decode('ascii'))` (добавить `import base64`). Файл формируется в Rust во время выполнения из 0..256 литералов signed int32 (одинарный знак, без bool/float), с явно указанным little-endian dtype `<i4`, именем `data`, `track_times=False` и `libver='earliest'`. Настоящие метаданные HDF5 (superblock v0, group B-tree, heap, symbol node, object header, dataspace, datatype/fill/contiguous layout) записываются непосредственно по [официальной спецификации HDF5](https://support.hdfgroup.org/documentation/hdf5/latest/_f_m_t4.html), а данные из сериализованных байтов читаются строгим ограниченным декодером. Размер 1400+4*n байт; пустой набор имеет неопределённый адрес raw data и размер данных 0. Не используются заранее скопированные файлы, Python, HDF5 FFI, диск или сеть. Разрешены прямые импорты и псевдонимы File, BytesIO, b64encode; имена buffer/f/d — различные обычные ASCII-идентификаторы, не затеняющие импорты/встроенные функции. Остальные режимы, динамические данные, произвольные HDF5, доступ к файлам, сжатие, chunking, другие типы/имена/метаданные/операции не поддержаны.

Сверка с официальным [h5py 3.16.0](https://pypi.org/project/h5py/3.16.0/) wheel Linux x86_64 CPython 3.12 SHA256 `dfc21898ff025f1e8e67e194965a95a8d4754f452f83454538f98f8a3fcb207e`, HDF5 2.0.0 и NumPy 2.5.5 wheel SHA256 `704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507`: `python3 tests/h5py_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc`. Сравниваются все байты канонического файла, реальные значения после открытия эталонной библиотекой, результаты строгого декодера, debug/optimized Rust и атомарные отказы. Windows не проверен.

## numcodecs: ограниченный Zlib

Нативные вызовы `Zlib(level=1).encode(bytes)` и `Zlib(level=1).decode(bytes)` с непосредственным конструктором, явным целым литералом 1 и одним позиционным аргументом типа bytes. Прямой импорт `from numcodecs import Zlib` или `import numcodecs` (включая псевдонимы). Возвращаются неизменяемые bytes; можно передавать их между вызовами и хранить в переменной:

```python
from numcodecs import Zlib
payload = b'hello hello'
wire = Zlib(level=1).encode(payload)
print(Zlib(level=1).decode(wire) == payload)
```

Вывод: `True`. Rust формирует настоящий поток RFC1950 со stored-блоками DEFLATE и Adler32 через проверенный нативный zlib-кодек, без FFI и Python. **Не** обещаются идентичность сжатых байтов, размер, коэффициент сжатия, реальное уменьшение размера или скорость уровня 1: stored-блоки только совместимы с декодером. Сравнение восстановленных bytes, а не сжатого представления. Входные raw ≤65536 байт, wire ≤131072 байт, восстановленные bytes ≤65536; декодируется только полный одиночный поток без словаря и с окном 32 КиБ, строгий контроль структуры и Adler32. Другие уровни, кодеки, параметры, buffer-protocol/ndarray, `out` и хранение экземпляра кодека не поддерживаются. Эталон numcodecs 0.17.1, wheel SHA256 `8e3c08f6f4074eb92b3312efbf293afbbae5697d6b9d009435671a3a18e22ba5`. `python3 tests/numcodecs_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc` проверяет interoperability, roundtrip, реальные debug/optimized Rust и атомарные отказы. Windows не проверен.

## fsspec: ограниченная файловая система в памяти

Поддерживается `filesystem('memory')` с импортом модуля или прямого имени, в том числе с псевдонимом. Несколько созданных обычных экземпляров используют одну карту файлов в памяти, как в fsspec. Разрешены отдельные `fs.pipe('file', b'bytes')` (0..4096 байт, перезапись), `print(fs.cat('/file'))` и `print(len(fs.cat('memory://file')))`. Имя одного файла в корне: 1..128 ASCII букв/цифр/символов _. -, первый символ буква или цифра, необязательный префикс memory:// и граничные косые черты; регистр существен. До 16 файлов, 16 конструкторов, 256 операций. При чтении отсутствующего файла возвращается точная ошибка FileNotFoundError с нормализованным именем. Нет доступа к диску/сети, каталогов, шаблонов, других бэкендов, параметров и API.

Нативная карта хранит настоящие неизменяемые байты и поддерживает совместное чтение/перезапись разными экземплярами. Не является полным портом fsspec. Эталон: официальный fsspec 2026.9.0, wheel SHA256 `8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f`. Проверка: `python3 tests/fsspec_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc`. Windows отдельно не проверен.

## pyshp (shapefile): ограниченное чтение POINT SHP/SHX/DBF в памяти

Поддерживается узкий профиль pyshp 3.2.0: `Reader(shp=BytesIO(...), shx=BytesIO(...), dbf=BytesIO(...), encoding='utf-8', strict=True).shapes()` с непосредственным присваиванием снимка публичному имени на верхнем уровне. Три обязательных буфера — обычные bytes-литералы либо ранее отдельно присвоенные неизменяемые bytes-литералы. Допустимы прямые импорты и модульные псевдонимы `shapefile/io`. Проверены настоящие файлы эталонного Writer, открываемые Reader.

Нативный Rust читает заголовки SHP/SHX, точные длины, код версии 1000, тип POINT=1, согласованные границы и номера/смещения записей; 0..64 точек с конечными координатами ±1e6, бинарные f64 включая знаковые нули. DBF строго dBASE III, один ASCII столбец id N(4,0), корректная дата, count, заголовок 65 байт, запись 5 байт (активный статус и выровненные неотрицательные десятичные числа 0..9999), терминаторы; атрибуты не выдаются, структура сверяется с геометрией. Лишние поля, удалённые записи, Z/M, другие формы, некорректные данные и хвост отвергаются. Это ограниченный канонический профиль, не эквивалентность произвольным повреждённым файлам PyShp.

До 48 присвоений bytes, до 16 снимков и 256 отдельных `print`; только `print(len(shapes))`, `print(shapes[i].shapeType)` или `print(shapes[i].points[0][j])`; целочисленные литералы i -64..63, индекс одной точки 0/-1, j -2..1, неизменяемые снимки. Числовые координаты точны побитно; текст нестандартных f64 не обещает всю форматную эквивалентность CPython. Нет загрузки путей, ZIP/URL/сети, произвольных DBF полей, динамических buffers, stored Reader, мутации, других методов/опций или Python runtime. Ограничения/ошибки — диагностика подмножества.

## Shapely: ограниченное расстояние между двумя плоскими точками

```python
from shapely.geometry import Point
a = Point(0, 0)
b = Point(3, 4)
print(a.distance(b))  # 5.0
```

Нативный неизменяемый `Point(x, y)` принимает только два позиционных конечных обычных литерала `int/float` (включая знаки), координаты ±1 000 000. Можно сохранять именованные точки и псевдонимы, либо сразу вызвать `.distance(one Point)` на конструкторе. Расстояние вычисляется в исходных единицах плоскости как `sqrt(dx*dx + dy*dy)` в binary64; это не геодезическое расстояние. Для ненулевого результата заявлен относительный допуск 1e-12, абсолютный допуск 0.0; нулевой результат должен быть точно +0.0, включая underflow квадратов малых величин как в GEOS 3.14.1. Иные геометрии, координаты Z, массивы, динамические координаты, другие атрибуты/методы, буферы и операции над геометрией не поддержаны. Не используется Python/GEOS runtime, FFI, файлы или сеть. Только модульный уровень. Официальное колесо Shapely 2.2.0 cp312 manylinux SHA256 `650a5f4d8a8e3c96982079d8c99b6ddbe6602bbd1e34c75c2b95dbc0d28ac997`, NumPy 2.5.5. Windows не проверен.


## geopy: ограниченное сферическое расстояние

```python
from geopy.distance import great_circle
print(great_circle((0, 0), (0, 1)).meters)
```

Перевод допускает только прямой импорт `great_circle` из `geopy.distance` (включая псевдоним), две литеральные пары (tuple/list) конечных обычных int/float в градусах (широта ±90°, долгота ±180°) и немедленное чтение `.km`, `.kilometers`, `.m` или `.meters`. Нативный Rust вычисляет сферический угол устойчивой формулой atan2 с радиусом 6371.009 км, без сетевых запросов, Python runtime и внешних геодезических библиотек. Численный допуск `abs_tol=1e-6 m / 1e-9 km, rel_tol=1e-12`; ненулевая погрешность вблизи совпадающих полюсов или ±180° возможна как у эталона. Совпадающие обычные координаты дают +0.0. Битовое/текстовое совпадение ненулевых значений не заявлено. Динамические координаты, bool, бесконечности/NaN, высота, нормализация долготы вне диапазона, другие поля, kwargs (в том числе radius), произвольное число точек, сохранённый объект Distance, геодезические методы, геокодирование и сеть не поддерживаются. Проверка: официальный wheel geopy 2.5.0, SHA256 `8ad8cc226b505ca4d272ae9a2eeba08b8a2c565fc9a04eaefc33ad49c32b51aa`, плюс закреплённый geographiclib 2.1; Linux/CPython 3.12. Windows не проверен.


## geojson: ограниченный Feature с точкой

```python
from geojson import Feature, Point, dumps, loads
text = dumps(Feature(geometry=Point((12, 45)), properties={"name": "Park"}))
print(loads(text)["properties"]["name"])
```

Поддерживается только `Point` с двумя целыми литералами координат (долгота ±180, широта ±90) внутри немедленного `Feature(geometry=..., properties={"name": "..."})`, оба именованных аргумента, затем `dumps` без опций. Имя длиной до 64 печатных ASCII символов без кавычек и обратной косой черты; нативный Rust формирует канонический JSON с пробелами и порядком полей эталона. `loads` принимает именно такой канонический JSON (строковый литерал, имя строки или непосредственный dumps) и немедленно читает `["type"]`, `["geometry"]["type"]`, `["geometry"]["coordinates"][0/1]`, `["properties"]["name"]`. Реальный ограниченный парсер Rust проверяет формат и диапазон; другие свойства/геометрии, произвольный JSON, другие ключи, опции, числа float, сохранённый объект, Python runtime и сеть отсутствуют. Неканонический/некорректный JSON отвергается при выполнении. Проверка: официальный wheel geojson 3.3.0 SHA256 `a2d885187eeaa8b357600b3fcc9d963cb4300d1694196636dbd7eddc82fd0825`, Linux/CPython 3.12; Windows не проверен.


## geographiclib: ограниченное расстояние WGS84

```python
from geographiclib.geodesic import Geodesic
print(Geodesic.WGS84.Inverse(0, 0, 0, 1)["s12"])
```

Перевод допускает только прямой импорт `Geodesic` из `geographiclib.geodesic` (включая псевдоним), четыре конечных обычных литерала int/float в градусах и немедленное чтение поля `"s12"`, расстояние в метрах. На одном меридиане (две одинаковые долготы ±180°, широты ±80°) нативный Rust вычисляет длину меридиональной дуги эллипсоида WGS84 интегрированием радиуса кривизны (формула Симпсона 1024 интервала, компенсированное суммирование). На экваторе с разностью долгот не более 170° вычисляет длину экваториальной дуги через большую полуось. Совпадающие координаты дают +0.0. Численный допуск `abs_tol=1e-6 m, rel_tol=1e-12`; округление текста/битовое совпадение ненулевых значений не заявлено. Динамические координаты, bool, бесконечности/NaN, другие геодезические пары, полюса, переход через антимеридиан с изменением долготы, антиподы, другие поля, kwargs/outmask, сохранённый словарь, классы/методы, Python runtime и внешние геодезические библиотеки не поддерживаются. Это не реализация общего алгоритма обратной геодезической задачи. Проверка: официальный wheel geographiclib 2.1, SHA256 `e2a873b9b9e7fc38721ad73d5f4e6c9ed140d428a339970f505c07056997d40b`; Linux/CPython 3.12. Windows не проверен.


## pyproj: ограниченное проецирование EPSG:4326 → EPSG:3857

```python
from pyproj import Transformer
t = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
x, y = t.transform(0, 0)
print(x, y)
```

Перевод использует нативную формулу EPSG 1024: сферический радиус 6378137 м, x = R λ, y = R asinh(tan φ), углы в радианах. Допустимы только фиксированные CRS (точные числа либо строки EPSG), always_xy=True, конечные обычные литералы int/float долготы ±180° и широты ±85.0511287798066°, включая границы. Нулевые координаты нормализуются в +0.0, как в эталонном PROJ 9.8.1. Преобразователь можно сохранить и повторно использовать/присвоить псевдониму; результат одной пары немедленно распаковать в два различных имени. Нельзя запрашивать другие CRS, обратное преобразование, динамические параметры, массивы, третью координату, переполнение диапазона, другие методы, хранить кортеж результата, использовать PROJ runtime, datum grids, сетевые/файловые операции. Численный допуск `abs_tol=1e-8 m, rel_tol=1e-12`; требование побитового совпадения ненулевых значений не заявлено. Проверка: pyproj 3.8.0 (официальный cp312 manylinux wheel SHA256 `6b34cec6bdd66b721980c003cc2a0fce0cab7949444ad037fc2a7ecb6f3b996c`), certifi 2026.11.20, PROJ 9.8.1, сеть отключена. Windows не проверен.


## affine: ограниченный перенос двумерной точки

```python
from affine import Affine
shift = Affine.translation(3, -2)
x, y = shift * (1, 5)
print(x, y)
x, y = shift @ (-3, 2)
print(x, y)
```

Перевод использует нативное неизменяемое двумерное смещение, с вычислением матричных компонентов в исходном порядке binary64, включая произведения на нуль, чтобы сохранить знак нуля. Допустимы только два позиционных конечных обычных литерала int/float в диапазоне ±1e6 для смещения и вектора соответственно. Перенос можно сохранить и повторно использовать/присвоить псевдониму; результат оператора * или @ с литеральной парой (кортеж/список) немедленно распаковать в два различных простых имени. В эталонной affine 3.0.1 оператор * выдаёт PendingDeprecationWarning при явно включённом фильтре; здесь предполагается обычный фильтр по умолчанию, нестандартные фильтры предупреждений не поддерживаются. Не поддерживаются общая матрица/другие конструкторы, композиция переносов, обратный перенос, динамические параметры, массивы, третья координата, другие операции/атрибуты, хранение результата-кортежа и Python runtime. Проверка: affine 3.0.1 (официальный wheel SHA256 `cda3b303325e7bf2bf34817e68753a0d1c4cacbdd451fe67c4878dc2ecbaa540`), attrs 26.1.0, точные двоичные результаты. Windows не проверен.


## rasterio: ограниченная геопривязка через from_origin

from rasterio.transform import from_origin (также import rasterio, import rasterio.transform, import rasterio.transform as tr, from rasterio import transform; публичные псевдонимы) поддерживает только четыре позиционных обычных знаковых литерала int/float в пределах ±1 000 000, конечные значения. Нативный неизменяемый объект представляет шесть коэффициентов Affine, полученных тем же порядком операций binary64, что и Affine.translation(west,north) * Affine.scale(xsize,-ysize). Поддерживаются чтение .a, .b, .c, .d, .e, .f (например размер пикселя по X и знак направления оси Y), псевдонимы и переназначение простых публичных имён. Произведение transform * (x,y) или transform @ (x,y) с литеральной парой int/float (список или кортеж, ±1e6) немедленно распаковывается в два различных простых имени. Сохраняется порядок операций, включая знак нуля. Для * предполагается стандартный фильтр PendingDeprecationWarning. Не поддерживаются общие матрицы, инверсия, произвольные методы/атрибуты, динамические параметры, массивы, третья координата, аргументы-ключевые слова, форматирование/сравнение объекта, хранение результата-кортежа, другой API Rasterio, GDAL, чтение/запись файлов, сеть или Python runtime. Эталон Rasterio 1.5.2, Affine 3.0.1 и зафиксированные зависимости; Linux x86_64 CPython 3.12.16; Windows не проверен.


## requests: ограниченное формирование URL без HTTP

Поддерживается немедленное `Request("GET", "https://...", params=литералы).prepare().url` (включая `import requests`, псевдоним модуля и `from requests import Request as R`). Rust возвращает обычную строку: например, `Request("GET", "https://example.invalid/search", params={"q":"a b"}).prepare().url` даёт `https://example.invalid/search?q=a+b`. **Запрос не отправляется.**

Только обычный ASCII HTTPS URL до 2048 байт, точечное DNS-имя ASCII LDH без IDNA/IP/учётных данных, явный допустимый порт; путь без сырых сегментов `.`/`..`, ограниченная RFC3986 грамматика с корректными percent escapes. Нормализация схемы и хоста, порт и percent escapes, пустые разделители и порядок параметров проверены по Requests 2.34.2 и urllib3 2.8.1. Параметры — литеральный dict с уникальными строковыми ключами или список пар с повторными ключами, до 64 записей, значения str до 256 UTF-8 байт, signed64 int, bool, None либо один список/кортеж до 16 скаляров; до 256 результирующих пар и 131072 UTF-8 байт до кодирования. None пропускается, кодирование данных `quote_plus`, порядок и дубликаты списка сохраняются. Никаких динамических параметров, сохранённых Request/PreparedRequest, других методов/опций, Session, transport, DNS, HTTP, файлов, секретов, Python runtime. Вне этого ограниченного контракта компилятор отклоняет код, а не воспроизводит произвольную семантику библиотеки. Эталонные колёса закреплены в `tests/requests_conformance.py`, проверка только синтетических локальных данных без сетевых обращений.


## urllib3: ограниченный разбор HTTPS URI без HTTP

Поддерживается немедленное `from urllib3.util import parse_url; print(parse_url("HTTPS://EXAMPLE.INVALID:00443/a/../b%7e?x=%2f#End").url)` (результат `https://example.invalid:443/b%7E?x=%2F#End`). Также поддерживаются `import urllib3`, `import urllib3.util`, `import urllib3.util as util`, `from urllib3 import util` и публичные псевдонимы. Только один позиционный литерал обычного ASCII HTTPS URI до 2048 байт, точечное DNS-имя ASCII LDH (без IDNA/IP/учётных данных), необязательный порт 0–65535 (до 8 цифр с ведущими нулями), ограниченные RFC3986 компоненты с корректными %HH. Строгое подмножество; недопустимые или не поддерживаемые формы отклоняются.

Rust действительно выполняет разбор, нормализацию схемы/хоста/порта, удаление сырых сегментов . и .. и перевод hex-цифр percent escapes в верхний регистр **без декодирования**. В отличие от Requests, пустые ? и # сохраняются, отсутствующий путь у голого хоста — None, а порт 0 сохраняется. Например, после нормализации /../ без запроса и фрагмента получается отсутствующий путь. Поля `.scheme/.auth/.host/.port/.path/.query/.fragment` или литеральные индексы -7…6 непосредственно от parse_url возвращают str, int или None; auth всегда None (учётные данные не поддерживаются). Также доступны `.url/.request_uri/.hostname/.netloc/.authority`. Например, `parse_url("https://example.invalid?").request_uri` даёт `/?`. Строки и целые можно сохранять обычными переменными; None можно выводить непосредственно (хранение None не поддерживается существующим компилятором). Цельный объект Url, произвольные кортежные операции, динамические URI/индексы, другие опции и API, HTTP/транспорт, DNS, сеть, файловый ввод-вывод, Python runtime не поддерживаются. Эталон urllib3 2.8.1 (официальное колесо, SHA256 12e17a1ecf5a4b92c85b50e43c624b039033bf0ffadb98f77cd8e53fa57b0435; 42 файла); синтетические локальные проверки без сетевых обращений: `python3 tests/urllib3_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc`. Windows не проверен.

## httpx: ограниченное формирование URL без HTTP

Поддерживается немедленное `str(Request("GET", "https://...", params=литералы).url)` с импортом `httpx`/псевдонимом или `from httpx import Request`. Явное преобразование важно: `Request.url` в HTTPX является объектом URL, а не строкой. Rust возвращает обычную строку, например `https://example.invalid/search?q=a+b`. **Запрос не отправляется.**

Только обычный ASCII HTTPS URL до 2048 байт, точечное DNS-имя ASCII LDH без IDNA/IP/учётных данных, optional decimal port 0–65535 (1–8 цифр), ограниченные компоненты RFC3986 с корректными percent escapes. Нативно нормализуются схема/хост/порт (в HTTPX 0.28.1 порт 443 удаляется для исходной схемы `https` в нижнем регистре), сырые dot-сегменты пути; регистр существующих percent escapes сохраняется, пустой путь не превращается в «/». Исходный query заменяется: пустой params удаляет query, непустое отображение только с пустыми списками оставляет «?». Порядок первых ключей и значений сохраняется, повторные ключи списка группируются. Dict с уникальными строковыми ключами (не более 64 записей) допускает str до 256 UTF-8 байт, signed64 int, bool, None и один список/кортеж до 16 скаляров; список пар допускает только скаляры. Ключи до 256 UTF-8 байт, до 256 результирующих пар и 20000 UTF-8 байт до кодирования; bool -> true/false, None -> пустое значение, quote_plus. Без lone surrogates, динамических аргументов, сохранённых Request/URL, других полей/методов/опций, Session/Client, транспортов, DNS, HTTP, файлов, секретов и Python runtime. Эталон HTTPX 0.28.1 закреплён в tests/httpx_conformance.py; тесты только синтетические и локальные.


## httpcore: ограниченные локальные URL и модель GET без HTTP

Поддерживаются немедленные `URL("https://example.invalid/a?x=%2f#End").target` (bytes `b'/a?x=%2f'`) и `Request("GET", "https://example.invalid").method` (bytes `b'GET'`), прямой вложенный `URL(...)` в Request, `URL(url=...)` и `Request(method=..., url=...)` либо ровно позиционные аргументы. Импорт `httpcore` или `from httpcore import Request, URL` и публичные псевдонимы. Только литералы ASCII str/bytes URL 1–2048 байт, точечное обычное имя DNS ASCII LDH (без IDNA/IP/учётных данных), необязательный порт 0–65535 (до 8 цифр с ведущими нулями), ограниченные RFC3986 компоненты с корректными %HH. Метод — только литерал GET str/bytes.

Нативный Rust действительно разбирает адрес: схема и хост в нижнем регистре, сохраняются регистр percent escapes и сырые dot-сегменты; удаляются фрагмент и параметры `;` только последнего сегмента пути; пустой путь становится /, непустой query сохраняется, пустой ? исчезает. `URL(...).scheme/.host/.target/.origin.scheme/.origin.host` — bytes, `.port` — int или None, `.origin.port` — int (443 при отсутствующем порте или порте 0), `bytes(URL(...))` — сериализованные bytes с явно указанным портом, включая 0/443. У Request эти поля доступны через немедленное `.url`, а метод через `.method`. Поддерживается сохранение обычных скаляров bytes/int; None — непосредственный вывод. Нет хранения объектов URL/Request/Origin, иных конструкторов, аргументов (headers/body/extensions), авторизации, отправки HTTP, DNS, соединений, сети, файлового ввода-вывода или Python runtime. Эталон httpcore 1.0.9 (официальное колесо SHA256 2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55), h11 0.16.0, certifi 2026.10.19; 65 проверенных файлов. Синтетическая локальная сверка без отправки запросов: `python3 tests/httpcore_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc`. Windows не проверен.


## anyio: ограниченная локальная корутина на backend asyncio

```python
import anyio
async def work(n: int) -> int:
    await anyio.sleep(0)
    await anyio.sleep(0)
    return n + 2
print(anyio.run(work, 3, backend="asyncio"))  # 5
```

Переводчик статически проверяет обычную именованную типизированную корутину верхнего уровня (0–4 обязательных позиционных int-параметра, имена до 64 ASCII-символов, не более 16 таких определений), 1–16 последовательных `await anyio.sleep(0)` и терминальный `return`: литерал int в пределах ±1000000, имя параметра или параметр ± ограниченный литерал; для результата None допустим явный или неявный возврат. Прочие инструкции внутри корутины не поддерживаются. `run` принимает именно имя функции (не объект корутины), точное число позиционных литералов int ±1000000; backend по умолчанию или явно `"asyncio"`, без других параметров. Поддерживаются публичные импорты и псевдонимы, последовательные вызовы и обычные int / None результаты (без присваивания None). Нативный Rust Future действительно переводится из Pending в Ready за один self-wake на checkpoint, не более 17 poll за запуск. Без зависимостей Rust, таймеров, параллельных задач, вложенного запуска, отмены, доступа к event loop, других backend/методов, сети, файлов или Python runtime. Эталон AnyIO 4.14.2 + CPython 3.12.16; только синтетические локальные тесты.

## sniffio: локальный контекст asyncio

```python
import asyncio
from sniffio import current_async_library

async def probe() -> str:
    await asyncio.sleep(0)
    return current_async_library()

print(asyncio.run(probe()))  # asyncio
```

Поддерживается строго ограниченный модуль: только предшествующие импорты sniffio и asyncio, с публичными псевдонимами; одна необязательная корутина без параметров с возвратом str из current_async_library(), до 16 await asyncio.sleep(0). До 16 прямых вызовов asyncio.run(probe()) или current_async_library() верхнего уровня, в том числе внутри print с одним аргументом. Нативный потоковый guard активен во время действительного исполнения Future, между запусками состояние очищается. Вне async-контекста выполнение завершается с AsyncLibraryNotFoundError и точным текстом сообщения. Нет поддержки прочих backend, изменяемых contextvars/thread_local, перехвата исключений, конкурентных задач, произвольных функций, ввода-вывода или Python runtime. Эталон sniffio 1.3.1 и CPython 3.12.16.

## trio: ограниченная локальная корутина

```python
import trio
async def work(n: int) -> int:
    await trio.sleep(0)
    await trio.sleep(0)
    return n + 2
print(trio.run(work, 3))  # 5
```

Переводчик статически проверяет обычную именованную типизированную корутину верхнего уровня (0–4 обязательных позиционных int-параметра, имена до 64 ASCII-символов, не более 16 таких определений), 1–16 последовательных `await trio.sleep(0)` и терминальный `return`: литерал int в пределах ±1000000, имя параметра или параметр ± ограниченный литерал; для результата None допустим явный или неявный возврат. Прочие инструкции внутри корутины не поддерживаются. `run` принимает именно имя функции (не объект корутины), точное число позиционных литералов int ±1000000; без дополнительных параметров. Поддерживаются публичные импорты и псевдонимы, последовательные вызовы и обычные int / None результаты (без присваивания None). Нативный Rust Future действительно переводится из Pending в Ready за один self-wake на checkpoint, не более 17 poll за запуск. Без зависимостей Rust, таймеров, параллельных задач, вложенного запуска, отмены, доступа к event loop, других методов, сети, файлов или Python runtime. Эталон Trio 0.35.0 + CPython 3.12.16; только синтетические локальные тесты.

## aiodns: только локальный тестовый канал для A-записей

Точный профиль `aiodns==4.0.4`, `pycares==5.0.0`: этот намеренно ограниченный пример устанавливает подменный канал **до** создания DNSResolver. Никаких запросов к DNS, сокетов, произвольных Mock или стороннего исполняемого Python. Не поддерживает фактическое разрешение имён. Имя `.invalid`, 1–64 записей A/IN с каноническими IPv4 и TTL от 0 до 4294967295. Поддерживаются только точная структура ниже, литералы и порядок вывода; `query` устарел, поэтому предупреждение явно отключено в этом тестовом сценарии.

```python
import asyncio
import aiodns
import pycares
import warnings
from unittest.mock import Mock, patch

async def demo():
    channel = Mock()
    channel.query.side_effect = lambda name, qtype, callback: callback(pycares.DNSResult([pycares.DNSRecord(name, pycares.QUERY_TYPE_A, pycares.QUERY_CLASS_IN, 60, pycares.ARecordData('192.0.2.1')), pycares.DNSRecord(name, pycares.QUERY_TYPE_A, pycares.QUERY_CLASS_IN, 4294967295, pycares.ARecordData('198.51.100.2'))], [], []), None)
    with patch.object(aiodns.DNSResolver, "_make_channel", return_value=(False, channel)):
        resolver = aiodns.DNSResolver()
        result = await resolver.query('demo.invalid', "A")
        print(len(result))
        for record in result:
            print(record.host, record.ttl)
        await resolver.close()
    channel.query.assert_called_once()
    channel.cancel.assert_called_once()
    channel.close.assert_called_once()

warnings.simplefilter("ignore", DeprecationWarning)
asyncio.run(demo())
```

Вывод: `2`, затем `192.0.2.1 60` и `198.51.100.2 4294967295`. Эталонный тест запрещает реальное создание `pycares.Channel` и исполняет настоящий `DNSResolver.query` через callback и Future. Rust хранит результат нативно, однократно возвращает готовый Future и закрывает локальный канал. Любая иная структура отклоняется до генерации. Конвертация не исполняет пользовательский Python.

## outcome: одноразовое извлечение результата

```python
from outcome import Value, Error, AlreadyUsedError

good = Value(7)
print(good.unwrap())  # 7
try:
    good.unwrap()
except AlreadyUsedError as reused:
    print("already used")

original = ValueError("demo")
bad = Error(original)
try:
    bad.unwrap()
except ValueError as caught:
    print(str(caught))           # demo
    print(caught is original)    # True
```

Переводчик допускает полный ограниченный сценарий верхнего уровня: до 16 контейнеров с уникальными именами либо немедленным извлечением, `Value` с целым литералом ±1000000, печатной строкой ASCII до 128 байт, bool/None, `Error` с ранее именованным или непосредственно созданным `ValueError` с печатным ASCII-сообщением до 128 байт. До 32 вызовов `unwrap()`, отдельно или внутри `print`; простой `try` только с одной такой операцией и одним обработчиком `except ValueError as имя` либо `except AlreadyUsedError as имя`, где 1–4 команды вывода: литерал, `str(имя)`, сравнение `имя is исходное_исключение`. Нативный Rust хранит `Option<Result>`, извлекает его один раз, сохраняет идентичность исключения через `Rc`, при повторе выдаёт `AlreadyUsedError` с пустым сообщением. Неперехваченное исключение завершает программу с диагностикой класса/сообщения и позиции исходника (не полная трассировка CPython). Проверено против outcome 1.3.0.post0 и attrs 26.1.0; нет общего механизма исключений, динамических значений, алиасов контейнеров, send/asend, capture/acapture, внешнего ввода или Python runtime.

## starlette: локальные события текстового ASGI-ответа

```python
import asyncio
from starlette.responses import PlainTextResponse

async def receive():
    raise RuntimeError("receive must not run")

async def send(message):
    print(message)

response = PlainTextResponse("ok")
asyncio.run(response({"type": "http"}, receive, send))
```

Ограниченный сценарий верхнего уровня: до 16 именованных или немедленных `PlainTextResponse` с одним строковым UTF-8 литералом до 65536 **байт** и необязательным `status_code` (целый литерал 100–599); до 32 локальных вызовов `asyncio.run(response({"type":"http"}, receive, send))`. `receive` — простой локальный async callback без параметров с `pass` либо с `raise RuntimeError("receive must not run")`; его обычный HTTP-ответ не вызывает. `send` — локальный async callback с одним неаннотированным параметром и ровно `print(message)`, с 0–2 непосредственными `await asyncio.sleep(0)` до/после вывода. Нативный Rust хранит байты UTF-8 и упорядоченные заголовки, фактически создаёт два типизированных ASGI-события и последовательно вызывает и ожидает `send`. `content-length` соответствует количеству UTF-8 байт и отсутствует при кодах ниже 200, 204 и 304; `content-type` — `text/plain; charset=utf-8`. Вывод словаря и байтов совпадает с CPython. Нет настоящего сервера, сетевых запросов, файлов, пользовательских заголовков/cookies, фоновых задач, других ASGI scope, произвольных callback или Python runtime. Проверены Starlette 1.6.0 и pin AnyIO 4.14.2, typing-extensions 4.16.0, idna 3.22.

## FastAPI: bounded local GET /hello JSON response

Only the explicit whole-module profile below is supported; no server or socket is opened. A zero-argument `FastAPI()` and exactly one decorated zero-argument `async def` route return an inline flat literal dictionary. At most 32 distinct string keys (each <=256 UTF-8 bytes), string values <=4096 UTF-8 bytes, aggregate key/value text <=8192 bytes, signed 64-bit integers, booleans and None; no nested values, duplicate keys, dynamic data or response options. The native app dispatches the fixed synthetic HTTP GET /hello to its async Rust handler and sends actual ordered ASGI events to a local callback. JSON is UTF-8, compact, insertion ordered; matching FastAPI's default sqlalchemy_safe encoder, case-sensitive keys starting with `_sa` are omitted. There is no dependency injection, OpenAPI, network, real ASGI server or Python runtime. Callbacks support exactly one print(message) and zero to two await asyncio.sleep(0); receive pass or raise RuntimeError("receive must not run"). Up to 32 identical local dispatches supported. No HTTP requests outside the synthetic scope.

```python
import asyncio
from fastapi import FastAPI
app = FastAPI()
@app.get('/hello')
async def hello():
    return {"hello": "мир"}
async def receive():
    raise RuntimeError("receive must not run")
async def send(message):
    print(message)
asyncio.run(app({'type':'http','method':'GET','path':'/hello','headers':[],'query_string':b''}, receive, send))
```

Pinned reference: FastAPI 0.141.1, Starlette 1.6.0, Pydantic 2.14.4, Pydantic Core 2.50.5, AnyIO 4.14.2, typing-extensions 4.16.0, typing-inspection 0.4.5, annotated-types 0.9.0, annotated-doc 0.0.7, idna 3.22 (321 wheel files, SHA-256 pins in `tests/fastapi_conformance.py`). Genuine reference invoked locally and compared to compiled Rust.


## Flask: ограниченный локальный GET-обработчик и тестовый клиент

```python
from flask import Flask
app = Flask(__name__)

@app.get('/hello')
def hello():
    return 'Привет, Rust!'

client = app.test_client()
response = client.get('/hello')
print(response.status_code)
print(response.headers['Content-Type'])
print(response.headers['Content-Length'])
print(response.get_data(as_text=True))
```

Результат:

```text
200
text/html; charset=utf-8
19
Привет, Rust!
```

Проверенный профиль Flask 3.1.3: один `import flask` или `from flask import Flask` (публичный алиас разрешён), создание одного `Flask(__name__)`, от 1 до 8 разных простых статических GET-маршрутов. Допустим путь `/` или `/` с 1–63 ASCII буквами/цифрами/`_`/`-` (первый символ буква/цифра, `/static` исключён). Каждый обработчик — непараметризованная функция с одним `@app.get('...')` и одним возвратом литеральной Unicode-строки размером до 65536 байт UTF-8. После `app.test_client()` разрешены 1–16 GET к зарегистрированным маршрутам и 1–64 печатных проекций ранее полученных ответов: `status_code`, `status`, заголовки `Content-Type` и `Content-Length` (регистр ASCII не важен), `get_data(as_text=True)`. Каждый маршрут должен быть вызван, каждый ответ использован. Имена уникальны, без подмены встроенных имён; обработчик не может называться `static` (Flask уже использует этот endpoint). Нативная модель регистрирует таблицу маршрутов и вызывает отдельный скомпилированный Rust-обработчик для локального GET; строковый ответ даёт статус 200, тип HTML/UTF-8 и длину в байтах.

Не поддерживаются другие методы/пути, обработка отсутствующих маршрутов, динамический ввод, параметры, сложные функции, конфигурация/шаблоны, произвольные объекты Response, HTTP-сервер, реальные запросы, сеть, файловый ввод-вывод или запуск Python. Эталонные синтетические тесты сравниваются с настоящим `flask.test_client()` из закреплённого колеса, без подключения сети.

## asgiref: Local в одном синхронном контексте

```python
from asgiref.local import Local
context = Local()
context.user = 'Пример'
context.count = 1
alias = context
alias.count = 2
other = Local(thread_critical=True)
other.count = 100
print(context.user, context.count, alias.count, other.count)
```

Результат: `Пример 2 2 100`.

Проверенный профиль asgiref 3.14.0: один явный `from asgiref.local import Local` с необязательным публичным алиасом. До восьми созданий `Local()` с необязательным литеральным `True`/`False` как позиционным или `thread_critical` аргументом. До 32 уникальных публичных ASCII имён переменных; копирование имени создаёт алиас, повторное присваивание заменяет ссылку. В пределах единственного синхронного контекста контейнеры независимы, алиасы делят поля одного объекта (`Rc<RefCell>`). Присваивание публичному ASCII полю (1–64 байта, до 32 полей на экземпляр) принимает литеральный знаковый целый i128, bool, None или валидную UTF-8 строку до 4096 байт. До 128 операторов и 64 `print` с 1–8 ранее записанными полями; печать соответствует Python.

Неприсвоенное поле отклоняется при преобразовании, потому что ошибка Python по умолчанию содержит непредсказуемый адрес объекта. Удаление полей, динамические имена/выражения, произвольные объекты, многопоточность и перенос между async задачами, `sync_to_async`, `async_to_sync`, файловый/сетевой ввод-вывод и запуск Python не поддерживаются. `thread_critical` не даёт обещания о многопоточной семантике: оба флага проверены только в одном синхронном контексте.

## h11: ограниченные байты начального GET HTTP/1.1 без сети

Поддерживается немедленное `Connection(CLIENT).send(Request(method="GET", target="/demo?x=1", headers=[("X-Demo-Tag","one"),("Host","example.invalid")]))` с импортом `from h11 import Connection, CLIENT, Request`, импортом модуля и публичными псевдонимами. Только верхний уровень, новый Connection, позиционный селектор CLIENT, один позиционный Request в send, точные именованные параметры method/target/headers и необязательный http_version="1.1". Метод GET; ASCII литералы str/bytes можно смешивать. Ограниченный origin-form target 1–2048 байт, первый символ / (не //), символы RFC3986 и корректные %HH сохраняются как есть, без декодирования, фрагментов, пробелов или сырых управляющих байтов.

Список 1–64 литеральных пар (list/tuple), имена 1–64 байт: только Host, Accept, Accept-Language, Accept-Encoding, User-Agent и X-Demo-[a-z0-9][a-z0-9-]{0,56} без учёта регистра. Значения 0–4096 печатных ASCII байт с внутренними SP/HTAB, без крайнего пробела/табуляции, CR/LF или управляющих байтов. Один Host с обычным точечным DNS ASCII LDH именем (без IDNA/IP/учётных данных), порт при наличии 1–65535 (1–5 цифр). Rust самостоятельно формирует байты до 65536 с начальной строкой GET, перемещает Host первым, сохраняет его регистр и значение, оставляет остальные имена/значения/порядок/повторы без изменений, использует CRLF и заключительную пустую строку. Никаких запросов в сеть. Результат обычные bytes, можно сохранять и выводить как другие bytes.

Объекты Connection/Request/CLIENT не сохраняются, состояние протокола не моделируется за пределами одного свежего вызова. Нет других методов, динамического ввода, заголовков авторизации/cookies, тел/фрейминга, Content-Length/Transfer-Encoding, протокольных переключений, отправки/приёма HTTP, транспорта, DNS, сети, файлового ввода-вывода или Python runtime. Эталон h11 0.16.0 (официальное колесо SHA256 63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86; 17 проверенных файлов); синтетические локальные проверки: `python3 tests/h11_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc`. Windows не проверен.

## aiohttp: ограниченный локальный ответ без сети

Поддерживается немедленное `web.Response(text="Привет", status=201).status` или `.text`, с `from aiohttp import web`, `import aiohttp.web` (с публичным ASCII псевдонимом или без), `from aiohttp.web import Response`. Только верхний уровень, обязательный именованный литерал str (0–65536 байт UTF-8, без одиночных суррогатов), необязательный литерал int 100–599 (не bool, по умолчанию 200), произвольный порядок этих двух параметров. Rust кодирует UTF-8 тело в локальном Response и извлекает status или заново декодирует UTF-8 тело. Результат обычный str/int и может сохраняться. Нет хранения Response, динамических или позиционных аргументов, других полей, методов, заголовков, cookies, event loop, сокетов, транспорта, сети, файлового ввода-вывода или Python runtime. Эталон CPython 3.12.16 Linux x86_64, 201 проверенных членов 10 официальных колёс: aiohttp 3.14.5 (aiohttp-3.14.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl, SHA256 20f085697d7e911f1f73c43ed03fafbed1e7121797e2eb5428efa80398060584); aiohappyeyeballs 2.7.1 (aiohappyeyeballs-2.7.1-py3-none-any.whl, SHA256 9243213661e29250eb41368e5daa826fc017156c3b8a11440826b2e3ed376472); aiosignal 1.4.0 (aiosignal-1.4.0-py3-none-any.whl, SHA256 053243f8b92b990551949e63930a839ff0cf0b0ebbe0597b0f3fb19e1a0fe82e); attrs 26.1.0 (attrs-26.1.0-py3-none-any.whl, SHA256 c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309); frozenlist 1.8.0 (frozenlist-1.8.0-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl, SHA256 494a5952b1c597ba44e0e78113a7266e656b9794eec897b19ead706bd7074383); multidict 7.2.1 (multidict-7.2.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl, SHA256 1fb8c1a3480c130c3a6422d5f16f3cad6552bf08c2089dd288ba7134649183b5); propcache 0.5.4 (propcache-0.5.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl, SHA256 2814ecd8e818f487bee4b0f921bc4d1c176cc5fc71ac0f072d0fa67eda4ac14b); typing_extensions 4.16.0 (typing_extensions-4.16.0-py3-none-any.whl, SHA256 481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8); yarl 1.25.1 (yarl-1.25.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl, SHA256 c6f117789d22dce188e5754e8bc65b7e6ebf8cb73963b9fa761f672a5883769d); idna 3.18 (idna-3.18-py3-none-any.whl, SHA256 7f952cbe720b688055e3f87de14f5c3e5fdaa8bc3928985c4077ca689de849a2). Синтетическая локальная сверка `python3 tests/aiohttp_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc`. Windows не проверен.

## zarr: настоящий ограниченный хранилищем памяти Zarr v3

Поддерживается точная последовательность для одномерного массива int32 и фиксированных размеров: `MemoryStore()`, `zeros(shape=(N,), dtype='int32', chunks=(C,), store=s, zarr_format=3, codecs=[BytesCodec(endian='little')])` (N от 0 до 256, C от 1 до 256), чтение через `print(a[:].tolist())`, присваивание полному срезу `a[:] = [литералы int32]`, повторное чтение, вывод `a.nbytes_stored()` и `a.nchunks_initialized`, затем `open_array(s, mode='r', zarr_format=3)` и чтение вновь открытого массива. Допустимо ещё одно полное присваивание исходному массиву и чтение, число байт и число записанных чанков через общий повторно открытый массив. До 16 полных независимых последовательностей. Поддерживаются прямые импорты `from zarr.storage import MemoryStore`, `from zarr.codecs import BytesCodec`, `from zarr import zeros, open_array` и `import zarr`, в том числе с псевдонимами; только указанные вызовы. Никаких произвольных срезов, сжатия, внешних хранилищ, записи на диск, динамических значений или других типов/форматов.

Rust действительно сериализует канонический `zarr.json` и отдельные байты чанков `c/N` в ограниченную карту в памяти. Чанки с одними нулями не записываются или удаляются; крайний чанк дополняется нулями. Строгий ограниченный декодер проверяет JSON, ключи, длину и дополнение чанков. Чтение вновь открытого массива получает значения из общих сохранённых байтов, а не из кешированного списка. Это не универсальный порт Zarr. Профиль [Zarr v3](https://zarr-specs.readthedocs.io/en/latest/v3/core/index.html), проверенный с официальным `zarr 3.4.2` (wheel SHA256 `a21530a931ac3123b4a4aa17146d11eb9ace227733650d5efbebbbfe38053428`), `numpy 2.5.5` и зафиксированными зависимостями. `python3 tests/zarr_conformance.py --wheel-dir /path/to/verified/wheels --rustc /path/to/rustc` проверяет нативные полные байты, чтение настоящим Zarr, debug/optimized Rust и атомарные отказы. Windows не проверен.

## netCDF4: ограниченный настоящий NetCDF4 в памяти

Поддерживается строго фиксированный профиль `Dataset('data.nc', 'w', format='NETCDF4', memory=0)` с одной размерностью `x` от 1 до 256, одной координатной переменной `x` типа int32 (`'i4'`), полным присваиванием списка соответствующей длины, явным `set_auto_mask(False)` перед обоими чтениями, затем закрытием с получением буфера и повторным открытием того же буфера в режиме `r`. Пример:

```python
from netCDF4 import Dataset
f = Dataset('data.nc', 'w', format='NETCDF4', memory=0)
f.createDimension('x', 3)
v = f.createVariable('x', 'i4', ('x',))
v[:] = [-2147483648, -2147483647, 2147483647]
v.set_auto_mask(False)
print(v[:].tolist())
blob = f.close()
f = Dataset('data.nc', 'r', memory=blob)
v = f['x']
v.set_auto_mask(False)
print(v[:].tolist())
f.close()
```

Ожидается список `[-2147483648, -2147483647, 2147483647]` дважды. Явное выключение маски необходимо: стандартное заполняющее значение `-2147483647` иначе превращается в `None`. Нативный Rust строит **настоящий** канонический NetCDF4/HDF5 v0 через ранее независимо проверенный структурный кодек h5netcdf, с правдивой меткой `_NCProperties` Py2Rust; строгий декодер повторно читает байты. Файлы, созданные нативным кодом, действительно открываются в netCDF4 1.7.6 (libnetcdf 4.10.1, HDF5 2.2.0), h5netcdf 1.9.0 и h5py 3.16.0. Это семантическая эквивалентность поддерживаемых выводов, **не побитовое совпадение** физического файла/размера, создаваемого оригинальной libnetcdf. Длина, Base64 и произвольная проекция буфера не поддерживаются, имя `data.nc` — только параметр in-memory API, на диск ничего не пишется. Не поддерживаются нулевая/unlimited размерность, прочие имена, типы, переменные, атрибуты, сжатие, маскирование, произвольные NetCDF/HDF5 файлы, внешние пути, другие API или динамические аргументы. Python/netCDF4/FFI не требуются при выполнении Rust. См. [официальный API](https://unidata.github.io/netcdf4-python/) и [формат NetCDF4](https://docs.unidata.ucar.edu/netcdf-c/current/file_format_specifications.html).


## h5netcdf: ограниченный настоящий NetCDF4

Нативный Rust поддерживает один строго фиксированный профиль: один размер `x` от 1 до 256, одна одноимённая координатная переменная `x` с явно заданными целыми int32, little-endian `dtype='<i4'`, без компрессии, в `io.BytesIO`. `File(..., 'w', libver='earliest', track_order=False)`, `dimensions['x']=n`, затем `create_variable('x', ('x',), data=[...], dtype='<i4', track_times=False)`, чтение полного среза `.tolist()`, `close()`, длина bytes или Base64 и повторное открытие того же буфера в режиме `r` с теми же параметрами. Пример:

```python
from io import BytesIO
from h5netcdf import File
b = BytesIO()
f = File(b, 'w', libver='earliest', track_order=False)
f.dimensions['x'] = 3
v = f.create_variable('x', ('x',), data=[-1, 0, 7], dtype='<i4', track_times=False)
print(v[:].tolist())
f.close()
print(len(b.getvalue()))
f = File(b, 'r', libver='earliest', track_order=False)
print(f['x'][:].tolist())
f.close()
```

Вывод: `[-1, 0, 7]`, `1668`, `[-1, 0, 7]` (на отдельных строках). Двоичный файл строится нативными структурными полями HDF5 v0, с метаданными dimension scale (`CLASS`, `NAME`, `_Netcdf4Coordinates`, `_Netcdf4Dimid`), континуированными заголовками и `_NCProperties` зафиксированного профиля; это **не логическая имитация файла**. Тестируется побитовое совпадение с h5netcdf 1.9.0, h5py 3.16.0, HDF5 2.0.0, NumPy 2.5.5, packaging 26.2; настоящая h5netcdf повторно открывает сформированные Rust-байты. Парсер принимает только канонические метаданные профиля и никогда не следует по недоверенным смещениям. Не поддерживаются пути, произвольные NetCDF/HDF5 входы, нулевой или unlimited dimension, иные имена, переменные, атрибуты, типы, chunking, сжатие, обычная запись/чтение через файлы или иные API; Python/h5py/FFI/runtime не требуются при выполнении Rust. Спецификации: [HDF5 format](https://support.hdfgroup.org/documentation/hdf5/latest/_f_m_t4.html), [NetCDF4 format](https://docs.unidata.ucar.edu/netcdf-c/current/file_format_specifications.html).


## plotnine: ограниченное чтение aesthetic mapping (0.15.9)

```python
from plotnine import aes

mapping = aes(x="time", y="value")
print(mapping)  # {'x': 'time', 'y': 'value'}
print(mapping['x'], mapping['y'], len(mapping))  # time value 2
```

Поддерживается именно `aes(x=..., y=...)` на уровне модуля; ровно два обязательных
именованных аргумента, в любом порядке, каждый — буквальная ASCII-строка длиной
1..64, форма `[A-Za-z_][A-Za-z0-9_]{0,63}`. Результат — нативный неизменяемый
Rust `Mapping` с двумя собственными строками, фиксированным порядком x, y.
Разрешены сохранение результата, псевдонимы, `len`, `bool`, `print`, `str`,
чтение `mapping['x']` и `mapping['y']`. Вызов может быть непосредственным.
Поддерживаются `import plotnine` или `from plotnine import aes`, также с
псевдонимами. Динамические имена, выражения, позиционные аргументы, дополнительные
эстетики, изменение словаря, другие ключи, перебор, сравнение/identity,
построение графиков и другие API не входят в это подмножество. Генерируемый Rust
не загружает Python или Plotnine. Проверено против официального wheel
`plotnine-0.15.9-py3-none-any.whl` SHA-256
`36f4526235b3ddd9ea379dd677093ea2ee1b58ab98adec1bde891930283448cd`,
CPython 3.12.16 Linux x86_64; точные версии и хеши всех 17 reference wheels
в `tests/plotnine_conformance.py`.


## cycler: конечный перебор одного свойства (0.12.1)

~~~python
from cycler import cycler
# Перебираем исходные цвета один раз, повторы сохраняются.
colors = cycler("color", ["r", "g", "r"])
for item in colors:
    print(item["color"])  # r, затем g, затем r
# Новый цикл начинается сначала.
for item in colors:
    print(item)
~~~

На уровне модуля: ровно два позиционных аргумента, литеральный ключ
печатного ASCII 0–128 байт и inline список 0–4096 литеральных строк
печатного ASCII 0–128 байт каждая. Нативный неизменяемый снимок
значений, порядок и дубликаты сохраняются. Допустим непосредственный
cycler(...) или сохранённый результат и псевдонимы, каждый прямой for
с одним именем получает новый конечный итератор и независимые
неизменяемые снимки одноключевых строковых словарей. Поддерживаются
print/str, len/bool цикла и строки-снимка, row[литеральный ключ]
(строка или KeyError). Снимки не моделируют изменяемые словари Python.
Индексирование самого цикла/срезы, изменение ключа/значений/снимка,
динамические данные, tuple, копирование Cycler, kwargs, сложение/
умножение циклов, сравнение/identity, iter/next/list и остальные API
явно отклоняются как границы подмножества.
Пустой список допустим, len=0, bool=False; строка-снимок всегда
имеет один элемент, включая пустой ключ или значение.

Эталон: официальный cycler 0.12.1 pure wheel, SHA-256
85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30,
CPython 3.12.16 Linux x86_64; без дополнительных зависимостей.
Независимый нативный Rust, Python при запуске бинарника не нужен.
Windows не проверен.

## contourpy: симметричная изолиния одной ячейки (1.3.3)

~~~python
from contourpy import contour_generator
# Изолиния уровня 0.5 между столбцами сетки: x = 0.5.
lines = contour_generator(z=[[0, 1], [0, 1]]).lines(0.5)
print(len(lines), len(lines[0]))                       # 1 2
print(float(lines[0][0, 0]), float(lines[0][0, 1]))     # 0.5 1.0
print(float(lines[0][1, 0]), float(lines[0][1, 1]))     # 0.5 0.0
~~~

Только непосредственная цепочка contour_generator(z=буквальный список 2×2 целых).lines(один позиционный числовой литерал) на уровне модуля; координаты x/y по умолчанию (0,1), serial/Separate по умолчанию. Все z — обычные signed int от -1000000 до 1000000, уровень — обычный int/float в тех же пределах с шагом 0.5, допускается один унарный +/-, без bool. Все четыре abs(2*z-2*level) должны быть равны и строго положительны. Диагональные седловые конфигурации и равенство уровню исключены. Нативный обход границ ячейки против часовой стрелки, ровно середины пересекаемых рёбер, начало high→low, конец low→high, высокие значения слева; пустой результат или один контур (2,2) с точно представимыми координатами binary64 0/0.5/1.

Read-only результат и его псевдонимы, либо непосредственная цепочка: len(lines), len(lines[индекс]) и float(lines[индекс линии][индекс точки, индекс координаты]); обычные знаковые целочисленные литералы от -16 до 15 и диагностика границ списка/NumPy-осей. Встроенные len/float не затенены. Без всего объекта/массива/строки, сравнения, truth/identity, изменения результата, сохранения генератора, динамических данных/уровней/индексов, масок, других x/y/параметров, заполненных контуров, графики/рендеринга/файлов/сети. Это ограниченное подмножество, не универсальный алгоритм построения изолиний.

Эталон: официальный [contourpy 1.3.3](https://pypi.org/project/contourpy/1.3.3/) и NumPy 2.5.5; CPython 3.12.16 Linux x86_64:

- contourpy-1.3.3-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 4d00e655fcef08aba35ec9610536bfe90267d7ab5ba944f7032549c55a146da1
- numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507
Эталонные колёса извлекаются после сверки SHA. Нативное независимое исполнение без Python, contourpy, NumPy или сторонних crate. Windows не проверен.

## Altair: ограниченная спецификация mark_point с именованными inline data (6.4.0)

~~~python
import altair as alt
spec = alt.Chart({"name": "source", "values": [{"x": 1, "y": 2}]}).mark_point().to_dict()
print(spec["mark"]["type"], spec["$schema"])
print(len(spec["data"]["values"]), spec["data"]["values"][0]["y"])
~~~

Только Chart с одним позиционным литеральным словарём с точными distinct ключами name, values, затем mark_point() и to_dict() без аргументов на уровне модуля. Имя данных — ASCII идентификатор 1..32 символов [A-Za-z_][A-Za-z0-9_]*. values — список от 0 до 64 литеральных словарей с точными distinct ключами x,y в любом порядке; обычные знаковые целочисленные литералы от -1000000 до 1000000, без bool/выражений. Именованные inline данные сохраняются непосредственно, не выполняется default consolidation неназванных данных и хеширование dataset. Нативная спецификация с версионированными default полями Vega-Lite6.4.1; readonly сохранение и псевдонимы или непосредственный результат. Только скалярные пути ["$schema"], ["mark"]["type"], ["config"]["view"]["continuousWidth"/"continuousHeight"], ["data"]["name"], ["data"]["values"][индекс]["x"/"y"] (обычный signed literal -64..63, Python-границы и negative indices), len(spec), len(spec["data"]["values"]), unshadowed len. Без общей repr/форматирования spec/словарей/строк данных, truth/сравнений/идентичности, динамических данных/ключей, других методов/marks/encoding/options, unnamed data, общего schema/сериализации/render/browser/Altair runtime/файлов/сети.

Эталон: официальный [Altair 6.4.0](https://pypi.org/project/altair/6.4.0/) wheel; CPython 3.12.16 Linux x86_64, фиксированные wheels и зависимости:

- altair-6.4.0-py3-none-any.whl SHA-256 4a20a683b40e6c4ff4b23642552773bf453cb8229e21468853d906749e5e19f2
- attrs-26.1.0-py3-none-any.whl SHA-256 c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309
- jinja2-3.1.6-py3-none-any.whl SHA-256 85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67
- jsonschema-4.26.0-py3-none-any.whl SHA-256 d489f15263b8d200f8387e64b4c3a75f06629559fb73deb8fdfb525f2dab50ce
- jsonschema_specifications-2025.9.1-py3-none-any.whl SHA-256 98802fee3a11ee76ecaca44429fda8a41bff98b00a0f2838151b113f210cc6fe
- markupsafe-3.0.3-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl SHA-256 d6dd0be5b5b189d31db7cda48b91d7e0a9795f31430b7f271219ab30f1d3ac9d
- referencing-0.37.0-py3-none-any.whl SHA-256 381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231
- rpds_py-2026.6.3-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl SHA-256 ecabd69db66de867690f9797f2f8fa27ba501bbc24540cbdbdc649cd15888ba6
- typing_extensions-4.15.0-py3-none-any.whl SHA-256 f0fa19c6845758ab08074a0cfa8b7aecb71c999ca73d62883bc25cc018c4e548
- narwhals-2.31.0-py3-none-any.whl SHA-256 0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6
- packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e

Нативное исполнение без Python или сторонних crate. Windows не проверен.

## bokeh: снимки колонок ColumnDataSource (3.10.2)

~~~python
from bokeh.models import ColumnDataSource
# Получаем названия по порядку вставки, без создания графика.
print(ColumnDataSource({"z": [1, 2], "a": [3, 4]}).column_names)  # ['z', 'a']
# Читаем выбранную колонку как отдельный список.
print(ColumnDataSource({"z": [1, 2], "a": [3, 4]}).data["a"])  # [3, 4]
~~~

Только непосредственные ColumnDataSource(один позиционный inline литерал
словаря).column_names или .data[существующий литеральный ключ] на уровне модуля:
0–64 различных печатных ASCII-ключа 0–128 байт, все плоские inline списки
одинаковой длины, всего <=4096 элементов. Допустимы обычные целочисленные
литералы signed i128, необязательный один унарный +/-, bool исключён.
Имена сохраняют исходный порядок; неизменяемый нативный снимок имён
поддерживает print/str/len/bool и скалярный индекс, без сравнения/изменения.
Выбранная колонка — самостоятельный обычный список int (не живой Bokeh-объект).
Дубликаты, динамические входы, отсутствующий ключ, неодинаковые длины явно
отклоняются как границы подмножества (сам Bokeh принимает несовпадающие длины
с BokehUserWarning, а не выбрасывает ошибку конструктора). Без сохранения
источника или словаря .data, изменения исходного объекта, динамических
ключей, кортежей, иных аргументов/свойств, рендеринга, сериализации, сети.

Эталон: официальный Bokeh 3.10.2 wheel, SHA-256
511f0c3ecbd396012b65b677826c92ccfa4e951a25484da068fed46b1183b154,
в изолированном reference-каталоге CPython 3.12.16 Linux x86_64.
Jinja2 3.1.6 pure wheel, SHA-256
85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67;
MarkupSafe 3.0.3 pure fallback из sdist, SHA-256
722695808f4b6457b320fdc131280796bdceb04ab50fe1795cd540799ebe1698;
Narwhals 2.31.0 pure wheel, SHA-256
0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6;
NumPy 2.3.5, pandas 2.2.3, Packaging 26.4, Pillow 13.0.0, PyYAML 6.0.3
из проверенного локального окружения. Независимый нативный Rust; пакеты
нужны только для эталонной проверки. Windows не проверен.

## plotly: проекции координат Scatter (7.3.0)

~~~python
import plotly.graph_objects as go
# Читаем координаты и тип точек из JSON-описания, без открытия графика.
print(go.Scatter(x=[1, 2], y=[3, 5]).to_plotly_json()['x'])  # [1, 2]
print(go.Scatter(x=[1, 2], y=[3, 5]).to_plotly_json()['type'])  # scatter
~~~

Только непосредственное Scatter(x=inline список целых, y=inline список целых).to_plotly_json()[литерал "x"/"y"/"type"] на уровне модуля; ровно два указанных именованных аргумента в любом порядке, оба обязательны в подмножестве. Каждая ось независимо 0–4096 элементов, обычные целочисленные литералы signed i128 с необязательным одним унарным +/-, без bool/float/строк/вложений/выражений. Пустые и неравные длины разрешены. x/y возвращают новый обычный нативный list[int], type — str "scatter"; доступно ранее поддержанное использование этих типов. Импортируйте graph_objects явно, в том числе from plotly import graph_objects или from plotly.graph_objects import Scatter; псевдонимы разрешены. Динамические входы/ключи, кортежи, пропущенные оси, целый объект Scatter/словарь, другие поля, методы, графики, отображение, сериализация JSON/файлы/сеть/браузер вне подмножества. Это ограничение адаптера, а не утверждение о возможностях полного Plotly.

Эталон: официальный [Plotly 7.3.0](https://pypi.org/project/plotly/7.3.0/) wheel, CPython 3.12.16 Linux x86_64; фиксированные wheels и зависимости:

- plotly-7.3.0-py3-none-any.whl SHA-256 b8f1723ead232c788fd26f1d49d2635d99f0040fc3b4a2544c4d90c490af6e95
- narwhals-2.31.0-py3-none-any.whl SHA-256 0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6
- packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e
Эталонное колесо Plotly извлекается после сверки SHA (validator JSON требует реальный файл). Нативное независимое исполнение без Python, JS, Plotly или сторонних crate. Windows не проверен.

## seaborn: ограниченная палитра DEEP (0.13.2)

~~~python
import seaborn as sns
colors = sns.color_palette("deep", n_colors=3)
print(len(colors))
print(colors[0][0], colors[0][1], colors[0][2])
~~~

Только точные литералы "deep" и n_colors=3 на уровне модуля; позиционное имя палитры и ровно один указанный keyword. Нативное независимое представление трёх версионированных цветов: целые 8-битные каналы (4C72B0, DD8452, 55A868) нормируются делением на 255 в binary64. Доступны readonly сохранение палитры/псевдонимы, len(palette), len(palette[индекс]) и palette[индекс цвета][индекс канала] с обычными знаковыми целочисленными литералами от -16 до 15 и нативными Python-границами; отрицательные индексы учитываются. Доступны обычные int/float результаты. Встроенный len не затенён. Без целой repr палитры/кортежа, truth/comparison/identity, dynamic inputs/index/slices/mutation, других палитр/числа цветов/аргументов/графиков, Seaborn/Matplotlib runtime или файлов/сети.

Эталон: официальный [seaborn 0.13.2](https://pypi.org/project/seaborn/0.13.2/) wheel, CPython 3.12.16 Linux x86_64; фиксированные wheels и зависимости:

- contourpy-1.3.3-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 4d00e655fcef08aba35ec9610536bfe90267d7ab5ba944f7032549c55a146da1
- cycler-0.12.1-py3-none-any.whl SHA-256 85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30
- fonttools-4.61.1-cp312-cp312-manylinux1_x86_64.manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_5_x86_64.whl SHA-256 10d88e55330e092940584774ee5e8a6971b01fc2f4d3466a1d6c158230880796
- kiwisolver-1.4.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl SHA-256 f6008a4919fdbc0b0097089f67a1eb55d950ed7e90ce2cc3e640abadd2757a04
- matplotlib-3.10.8-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl SHA-256 3ab4aabc72de4ff77b3ec33a6d78a68227bf1123465887f9905ba79184a1cc04
- pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca
- seaborn-0.13.2-py3-none-any.whl SHA-256 636f8336facf092165e27924f223d3c62ca560b1f2bb5dff7ab7fad265361987
- numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507
- pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl SHA-256 fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045
- packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e
- python_dateutil-2.9.0.post0-py2.py3-none-any.whl SHA-256 a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427
- six-1.17.0-py2.py3-none-any.whl SHA-256 4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274
- pyparsing-3.3.4-py3-none-any.whl SHA-256 908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac

Нативное исполнение без Python или сторонних crate. Windows не проверен.

## joblib: ограниченный последовательный массив задач (1.5.3)

~~~python
from joblib import Parallel, delayed
def inc(x: int) -> int:
    return x + 1
values = Parallel(n_jobs=1)(delayed(inc)(x) for x in [1,2,3])
print(values)
~~~

Только непосредственная форма Parallel(n_jobs=1)(delayed(непосредственно именованная обычная верхнеуровневая типизированная функция)(target) for target in литеральный плоский список длины 0..256) на уровне модуля; ровно один генератор без фильтров/async, публичный target не затеняет импортированные/объявленные имена или встроенные функции. Функция имеет один обязательный обычный публичный параметр с точной аннотацией int и возврат int, единственный return параметр + знаковый целочисленный литерал от -1000000 до 1000000. Значения входа — такие же обычные целочисленные литералы с одним необязательным унарным +/−. Без декораторов/defaults/posonly/kwonly/varargs/generics/async, других операций/инструкций, bool/выражений/динамических аргументов/псевдонимов callable и иных kwargs. Нативный ограниченный массив задач и последовательное вычисление в порядке входа, свежий обычный нативный list[int] и уже реализованные операции со списками (print/str/len/bool/индексы/псевдонимы). Без сохранения Parallel/delayed, произвольных callbacks, динамического исполнения Python, joblib runtime/процессов/scheduler, сериализации/файлов/сети.

Эталон: официальный [joblib 1.5.3](https://pypi.org/project/joblib/1.5.3/) wheel, CPython 3.12.16 Linux x86_64: joblib-1.5.3-py3-none-any.whl SHA-256 5fc3c5039fc5ca8c0276333a188bbd59d6b7ab37fe6632daa76bc7f9ec18e713. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## Dask: ограниченная отложенная операция сложения (2026.11.0)

~~~python
from dask import delayed
def inc(x: int) -> int:
    return x + 1
t = delayed(inc)(4)
print(t.compute(scheduler="synchronous"))
~~~

Только delayed(непосредственно именованная обычная верхнеуровневая типизированная функция)(один позиционный целочисленный литерал от -1000000 до 1000000) на уровне модуля; один обязательный обычный публичный параметр с точной аннотацией int и возврат int, единственный return параметр + знаковый целочисленный литерал от -1000000 до 1000000. Без декораторов/defaults/posonly/kwonly/varargs/generics/async, других операций/инструкций, bool/выражений/динамических аргументов/псевдонимов callable и kwargs. Нативная неизменяемая отложенная структура сохраняет вход и операцию, вычисляет только при явном .compute(scheduler="synchronous") без других аргументов; сохранение/псевдонимы задачи, непосредственная форма и повторные вычисления, обычный int результата. Без вывода/правды/сравнений задачи, произвольных callbacks, динамического исполнения Python, Dask runtime/планировщика/других scheduler, сериализации/файлов/сети.

Эталон: официальный [Dask 2026.11.0](https://pypi.org/project/dask/2026.11.0/) wheel и проверенные версии зависимостей этой части API, CPython 3.12.16 Linux x86_64: dask-2026.11.0-py3-none-any.whl SHA-256 3d826d9448c6834ccd1e0a9c932caa249e5a138aee254db791a0153c0a357f6d, click-8.5.1-py3-none-any.whl SHA-256 8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37, cloudpickle-3.1.3-py3-none-any.whl SHA-256 1654f4f18e416447210a63c5c25a135d65a292156aa5fa519dfa4baf7726dddb, fsspec-2026.9.0-py3-none-any.whl SHA-256 8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f, packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e, partd-1.4.2-py3-none-any.whl SHA-256 978e4ac767ec4ba5b86c6eaa52e5a2a3bc748a2ca839e8cc798f1cc6ce6efb0f, pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl SHA-256 16aa9de7f6e3f71936a4bd131b00fe968a35c5964ae7a2af6395c69686860426, toolz-1.2.0-py3-none-any.whl SHA-256 890f820b1cb8152785aaf9386d8707770110809035800985ca65cb24ce1120ef, locket-1.0.0-py2.py3-none-any.whl SHA-256 b6c819a722f7b6bd955b80781788e4a66a55628b858d347536b7e81325a3a5e3. Условная зависимость importlib_metadata (Python <3.12) и её zipp не используются в данном эталонном запуске. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## sparse: ограниченное координатное восстановление матрицы (0.19.3)

~~~python
import numpy as np
from sparse import COO
d = COO.from_numpy(np.array([[0,2,0],[4,0,-6]], dtype=np.int64)).todense()
print(d.shape[0], d.shape[1], int(d[1,2]))
~~~

Только непосредственная форма COO.from_numpy(один прямой numpy.array из прямоугольного литерального списка H×W с обязательным dtype=импортированный модуль numpy.int64).todense() без аргументов/kwargs. Высота/ширина 1..16, обычные знаковые целочисленные литералы signed64 с одним необязательным унарным +/−, без bool/float, динамических или сохранённых исходных ndarray и других форматов/параметров. Только fill value=0 по умолчанию: нативное создание списка ненулевых координат строк/столбцов и значений, затем отдельное восстановление новой плотной матрицы из нулевого заполнения и координат. Read-only результат и псевдонимы, len, shape[0/1/-1/-2] и int(d[row,col]), два знаковых целочисленных литеральных индекса -16..15; отрицательная индексация и диагностика выхода за границы. Без сохранения COO, других форматов/операций/опций fill_value/idx_dtype, общего NumPy, печати/мутаций матрицы, Numba/LLVM/Python runtime, файлов/сети.

Эталон: официальный [sparse 0.19.3](https://pypi.org/project/sparse/0.19.3/) wheel и проверенные версии зависимостей этой части API (Numba backend), CPython 3.12.16 Linux x86_64: sparse-0.19.3-py2.py3-none-any.whl SHA-256 0159d6c8c6c99a63ea6ce441044d472b3f1215f89af0e4ed4c6428d5fb17bebb, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507, numba-0.68.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 8b33fee239194b9b6cb9b176f3c2563b94e5882fd846748ad0cf960daeee5406, llvmlite-0.50.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 d501e5103076b9a14be885d2574dc2f6793171aa54a853d1244e011d476f1399. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## opt-einsum: ограниченное скалярное произведение (3.4.0)

~~~python
import numpy as np
from opt_einsum import contract
a = float(contract("i,i->", np.array([1.,2.,3.], dtype=np.float64), np.array([4.,5.,6.], dtype=np.float64)))
print(a)
~~~

Только непосредственная форма float(contract("i,i->", два прямых numpy.array из плоских литеральных списков с точным dtype=импортированный модуль numpy.float64)) или contract(...).item() без аргументов. Незатенённый float, импортированный opt_einsum/прямой contract и псевдонимы, ровно три позиционных аргумента contract без kwargs. Оба списка равной длины 0..256, конечные целочисленные значения в обычных литералах float64 от -1000000 до 1000000 с одним необязательным унарным +/−, включая знаковый ноль. Без int/bool, дробных, NaN/Inf, динамических или сохранённых массивов, других шаблонов/параметров. Нативное точное целое произведение и суммирование с преобразованием в binary64 для нескольких/пустых элементов; один элемент — непосредственное IEEE произведение, сохраняющее знак нуля. Нулевая сумма нескольких/пустых элементов даёт +0 по эталону; побитовое численное совпадение, строковое представление гарантируется только для стабильного golden. Обычный float результата, без общего ndarray/планировщика einsum, других операций, внешнего runtime, файлов/сети.

Эталон: официальный [opt-einsum 3.4.0](https://pypi.org/project/opt-einsum/3.4.0/) wheel и проверенная зависимость NumPy 2.5.5, CPython 3.12.16 Linux x86_64: opt_einsum-3.4.0-py3-none-any.whl SHA-256 69bb92469f86a1565195ece4ac0323943e83477171b91d24c35afe028a90d7cd, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## einops: ограниченное транспонирование матрицы (0.8.2)

~~~python
import numpy as np
from einops import rearrange
t = rearrange(np.array([[1,2,3],[4,5,6]], dtype=np.int64), "h w -> w h")
print(t.shape[0], t.shape[1], int(t[0,1]))
~~~

Только rearrange с двумя позиционными аргументами: прямой numpy.array из прямоугольного литерального списка H×W с обязательным dtype=импортированный модуль numpy.int64 и точный литеральный шаблон "h w -> w h". Высота/ширина 1..16, обычные знаковые целочисленные литералы signed64 с одним необязательным унарным +/−, без bool/float, динамических или сохранённых исходных ndarray, других шаблонов/параметров. Нативное точное транспонирование перестановкой строк и столбцов. Read-only результат и псевдонимы, len, shape[0/1/-1/-2] и int(t[row,col]), два знаковых целочисленных литеральных индекса -16..15; отрицательная индексация и диагностика выхода за границы. Без общего NumPy, других преобразований/методов/приведений/печати матрицы, мутаций, внешнего runtime, файлов/сети.

Эталон: официальный [einops 0.8.2](https://pypi.org/project/einops/0.8.2/) wheel и проверенная зависимость NumPy 2.5.5, CPython 3.12.16 Linux x86_64: einops-0.8.2-py3-none-any.whl SHA-256 54058201ac7087911181bfec4af6091bb59380360f069276601256a76af08193, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## xarray: ограниченное среднее по именованной оси (2026.12.0)

~~~python
import xarray as xr
m = xr.DataArray([1., 2., 3.], dims=["X"]).mean(dim="X").item()
print(m)
~~~

Только непосредственная форма DataArray(один позиционный плоский литеральный список, dims=[одно литеральное ASCII имя [A-Za-z][A-Za-z0-9_]{0,31}]).mean(dim=то же литеральное имя).item(), импортированный модуль xarray или напрямую импортированный DataArray/псевдонимы. 1..256 конечных целочисленных значений в литералах float64 от -1000000 до 1000000 с одним необязательным унарным +/−; допускается ноль со знаком. Без int/bool, дробных, NaN/Inf, пустых/динамических списков, иных позиционных аргументов/параметров и нескольких осей. Нативное точное целое суммирование и деление binary64, нулевая сумма даёт +0 даже для отрицательного нуля; побитовое численное совпадение, строковое представление гарантируется только для стабильного golden. Обычный float результата, без сохранения объекта DataArray или скаляра xarray, координат, dtype/skipna/других методов/опций, внешнего runtime, файлов/сети.

Эталон: официальный [xarray 2026.12.0](https://pypi.org/project/xarray/2026.12.0/) wheel и проверенные версии зависимостей этой части API, CPython 3.12.16 Linux x86_64: xarray-2026.12.0-py3-none-any.whl SHA-256 3fd23e27b7eb5d61d49db8fd6aa533338b97432984969ca39df2c2af9f18e78d, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507, pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl SHA-256 fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045, packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e, python_dateutil-2.9.0.post0-py2.py3-none-any.whl SHA-256 a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427, six-1.17.0-py2.py3-none-any.whl SHA-256 4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## treelib: ограниченные упорядоченные дети дерева (1.8.0)

~~~python
from treelib import Tree
t = Tree()
r = t.create_node("Root", "R")
c = t.create_node("Child", "C", parent="R")
p = t.children("R")
print(len(t), len(p), p[0].tag, p[0].identifier, p[0] is c)
~~~

Только Tree() без аргументов (до 16 простых прямых верхнеуровневых присваиваний публичным не-builtin именам); псевдонимы разделяют дерево. До 256 отдельных прямых верхнеуровневых вызовов create_node (самостоятельно или простое присваивание) с двумя позиционными ASCII литералами tag/identifier [A-Za-z][A-Za-z0-9_]{0,31} и необязательным точным parent= (литерал существующего ID или None), максимум 64 узла на дерево, один корень. Повторный ID, второй корень и отсутствующий родитель дают проверенные исключения в эталонном порядке. Нативная смежность с порядком вставки и неизменяемые общие идентичности узлов. Только children(литеральный ID) у именованного дерева, независимый снимок непосредственных детей, неизвестный ID — NodeIDAbsentError; len(дерево) и len(дети), знаковый целочисленный литеральный индекс -64..63 возвращает Node, .tag/.identifier обычные str, is/is not/eq/ne только между Node. Без вывода/правды объектов, сравнения/итерации/срезов/мутации списка детей, перемещения узлов, других методов/атрибутов/опций/данных/callbacks, внешнего runtime, файлов/сети.

Эталон: официальный [treelib 1.8.0](https://pypi.org/project/treelib/1.8.0/) wheel, metadata distribution 1.8.0; зависимость six 1.17.0, CPython 3.12.16 Linux x86_64: treelib-1.8.0-py3-none-any.whl SHA-256 5235d1ebf988c5026f26ce6e5e0cd470007f16d4978185f5c9b3eee8a25aef81, six-1.17.0-py2.py3-none-any.whl SHA-256 4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## anytree: ограниченная неизменяемая цепочка предков (wheel 2.13.0)

~~~python
from anytree import Node
root = Node("Root")
child = Node("Child", parent=root)
p = child.path
print(len(p), p[0].name, p[-1] is child)
~~~

Только Node с одним позиционным литеральным ASCII именем [A-Za-z][A-Za-z0-9_]{0,31} и необязательным точным parent= (литерал None или существующий именованный Node); до 64 простых прямых верхнеуровневых присваиваний публичным не-builtin именам. Неизменяемые нативные узлы с сильными ссылками на предков, псевдонимы и переприсваивание не меняют старое родство, одинаковые имена не означают одинаковый объект. Node.name обычный str, Node.path снимок кортежа от корня до узла (сохранённый или непосредственно), len(path) и знаковый целочисленный литеральный индекс -64..63 возвращает Node; is/is not/eq/ne только между Node с идентичностью объектов. Без вывода/правды узлов и кортежей, сравнений/итерации/срезов пути, изменений имени/родителя, других атрибутов/методов/опций/callbacks, внешнего runtime, файлов/сети.

Эталон: официальный [anytree 2.13.0](https://pypi.org/project/anytree/2.13.0/) wheel и metadata distribution 2.13.0; в самом проверенном модуле значение anytree.__version__ равно 2.12.1. CPython 3.12.16 Linux x86_64: anytree-2.13.0-py3-none-any.whl SHA-256 4cbcf10df36b1f1cba131b7e487ff3edafc9d6e932a3c70071b5b768bab901ff. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## rustworkx: ограниченный мультиграф со стабильными индексами (0.18.1)

~~~python
import rustworkx as rx
g = rx.PyGraph()
a = g.add_node("A")
b = g.add_node(None)
edge = g.add_edge(a, b, None)
print(edge, g.num_edges())
~~~

Только PyGraph() без опций, до 16 простых прямых верхнеуровневых присваиваний публичным не-builtin именам; псевдонимы разделяют один граф. До 512 отдельных прямых верхнеуровневых вызовов мутаций (самостоятельно или простое присваивание): add_node с одним позиционным литералом None или ASCII строкой [A-Za-z][A-Za-z0-9_]{0,31}; add_edge с двумя знаковыми i128 литералами (необязательный один унарный +/−) или обычными именованными int значениями и третьим позиционным литералом None. Возвращаемые индексы обычные int; максимум 64 узла и 256 рёбер на граф. Неориентированный мультиграф по умолчанию: добавление сохраняет стабильные индексы, повторные/обратные рёбра и петли считаются отдельно. Отрицательные, слишком большие и отсутствующие индексы дают проверенные исключения x64; проверяются ограничения размера. Только num_edges() без аргументов у именованного графа. Без чтения значений узлов, других методов/опций/конструкторов, сравнений/правды/печати графов, произвольных выражений/callbacks, внешнего runtime, файлов/сети.

Эталон: официальный [rustworkx 0.18.1](https://pypi.org/project/rustworkx/0.18.1/) CPython 3.12.16 Linux x86_64 и зависимость NumPy 2.5.5: rustworkx-0.18.1-cp310-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl SHA-256 1ebd2441a51c68a784df8c62dc2e6f1a9f58c0eb1c2e21fd59776e08f55c0c0b, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## igraph: ограниченные степени вершин кольца (1.0.0)

~~~python
import igraph as ig
degrees = ig.Graph.Ring(6).degree()
print(degrees, len(degrees), degrees[-1])
~~~

Только непосредственная форма Graph.Ring(n).degree() с импортированным модулем igraph или напрямую импортированным Graph и псевдонимами; n — обычный целочисленный литерал 3..256 без знака, bool/float/переменных, ровно один позиционный аргумент Ring и ноль аргументов degree, без kwargs. Только неориентированный замкнутый цикл по умолчанию. Нативное перечисление рёбер (i,(i+1)%n) с подсчётом обоих концов, свежий обычный нативный list[int] и уже реализованные операции со списками (print/str/len/bool/индексы/псевдонимы). Без сохранения графа, других конструкторов/методов/параметров, направленных/незамкнутых колец, внешнего runtime, файлов/сети.

Эталон: официальный [igraph 1.0.0](https://pypi.org/project/igraph/1.0.0/) CPython 3.12.16 Linux x86_64 и зависимость texttable 1.7.6: igraph-1.0.0-cp39-abi3-manylinux_2_28_x86_64.whl SHA-256 2d04c2c76f686fb1f554ee35dfd3085f5e73b7965ba6b4cf06d53e66b1955522, texttable-1.7.6-py2.py3-none-any.whl SHA-256 34ffb8aa73dc6b1f4a2fc277b3352a82c5f73b7e37e1e3b88d484c01afbd52ea. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## NetworkX: ограниченная упорядоченная смежность (3.7)

~~~python
import networkx as nx
g = nx.Graph()
g.add_edge("A", "B")
g.add_edge("A", "A")
print(list(g.neighbors("A")), len(g))
~~~

Только Graph() без аргументов (до 16 простых прямых верхнеуровневых присваиваний публичным не-builtin именам); псевдонимы разделяют один граф. До 256 отдельных прямых верхнеуровневых вызовов add_edge с двумя позиционными литеральными именами [A-Za-z][A-Za-z0-9_]{0,31}, максимум 64 различных узла на граф. Неориентированные рёбра, порядок первого добавления соседей, повторные/обратные рёбра не меняют порядок, петля один сосед. Только list(именованный_граф.neighbors(литеральный_узел)) с незатенённым list; независимый снимок соседей, неизвестный узел — NetworkXError. len(граф) число узлов; print/str/len снимка и знаковые целые литеральные индексы -64..63. Без сырых итераторов, произвольных узлов, атрибутов/других методов/опций/направленных/мультиграфов, сравнений/правды/печати графа, мутаций снимка, файлов/сети или внешнего runtime.

Эталон: официальный [NetworkX 3.7](https://pypi.org/project/networkx/3.7/) CPython 3.12.16 Linux x86_64: networkx-3.7-py3-none-any.whl SHA-256 e3fd2c13a7814cee3746340d8d7f8598a67f16a58bf47fb7f8793fab6efca1b0. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## OpenCV: ограниченное преобразование BGR в RGB (opencv-python 5.1.0.95)

~~~python
import numpy as np
import cv2
rgb = cv2.cvtColor(np.array([[[1,2,3],[255,0,20]]], dtype=np.uint8), cv2.COLOR_BGR2RGB)
print(rgb.shape[2], int(rgb[0,0,0]))
~~~

Только cvtColor с двумя позиционными аргументами: прямой numpy.array из прямоугольного литерального списка H×W×3 с обязательным dtype=импортированный модуль numpy.uint8 и напрямую импортированный символ cv2.COLOR_BGR2RGB. Высота/ширина 1..16, ровно три канала. Обычные целочисленные литералы 0..255 без унарных знаков, bool/float, динамических или сохранённых исходных ndarray. Числовой код 4 вместо символа и другие коды/опции отклоняются. Нативная точная перестановка байтов BGR→RGB. Read-only результат и псевдонимы, len, shape[0/1/2/-1/-2/-3] и int(rgb[row,col,channel]), три знаковых целых литеральных индекса -16..15; отрицательная индексация и диагностика выхода за границы. Без общего NumPy, других преобразований/методов/приведений/печати матрицы, мутаций, внешнего OpenCV/NumPy, файлов/сети/камер.

Эталон: официальный [opencv-python 5.1.0.95](https://pypi.org/project/opencv-python/5.1.0.95/) (cv2 5.1.0), CPython 3.12.16 Linux x86_64 wheel и NumPy 2.5.5: opencv_python-5.1.0.95-cp37-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl SHA-256 63ad2b9e34c8ee4acde30fd93a162bc91f53480273f595667fedb5bb65ce6069, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## scikit-image: ограниченное преобразование RGB в оттенки серого (0.26.0)

~~~python
import numpy as np
from skimage.color import rgb2gray
gray = rgb2gray(np.array([[[1.,0.,0.],[0.,1.,0.]]], dtype=np.float64))
print(gray.shape[1], float(gray[0,0]))
~~~

Только rgb2gray с одним позиционным прямым numpy.array из прямоугольного литерального списка H×W×3 с обязательным dtype=импортированный модуль numpy.float64, высота/ширина 1..16, ровно три канала. Обычные конечные литеральные float64 с одним необязательным унарным +/-, ноль со знаком или положительное нормальное число от 2.2250738585072014e-308 до 1 включительно. Субнормальные входные каналы, отрицательные ненулевые, int/bool, динамические/сохранённые исходные ndarray и опции отклоняются. Нативное линейное преобразование с коэффициентами .2125/.7154/.0721; точно +0 для нулевых пикселей, численное совпадение ненулевых результатов с относительным допуском 1e-12 и абсолютным 1e-323. Read-only результирующая матрица и её псевдонимы, len, shape[0/1/-1/-2] и float(gray[row,col]), два знаковых целых литеральных индекса -16..15; отрицательная индексация и диагностика выхода за границы. Без общего NumPy, других осей/методов/опций/приведений/печати матрицы, мутаций, внешнего skimage/NumPy, файлов/сети.

Эталон: официальный [scikit-image 0.26.0](https://pypi.org/project/scikit-image/0.26.0/) CPython 3.12.16 Linux x86_64 wheel и проверенные версии зависимостей этой части API: scikit_image-0.26.0-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl SHA-256 7df650e79031634ac90b11e64a9eedaf5a5e06fcd09bcd03a34be01745744466, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507, scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218, networkx-3.7-py3-none-any.whl SHA-256 e3fd2c13a7814cee3746340d8d7f8598a67f16a58bf47fb7f8793fab6efca1b0, lazy_loader-0.4-py3-none-any.whl SHA-256 342aa8e14d543a154047afb4ba8ef17f5563baad3fc610d7b15b213b0f119efc, packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e. Pillow/imageio/tifffile не используются при эталонном импорте и расчёте RGB. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## statsmodels: ограниченное взвешенное среднее (0.15.0)

~~~python
from statsmodels.stats.weightstats import DescrStatsW
x = DescrStatsW([1.,2.,3.], weights=[1.,2.,3.])
print(x.mean)
~~~

Ровно один позиционный литеральный плоский список data или прямой numpy.array из такого списка, с единственным обязательным dtype=импортированный модуль numpy.float64, и единственный обязательный именованный аргумент weights того же вида. Одинаковая длина 1..256, обычные конечные float64 литералы с целым значением data -1000000..1000000 и weights 1..1000000, один необязательный унарный +/-, допускается знаковый ноль в data. Без int/bool/динамики/хранения исходного ndarray, других опций, нулевых/отрицательных весов. Нативно вычисляются точно представимые ограниченные целочисленные взвешенная сумма и сумма весов, двоичное деление, для одной ячейки сохраняется знак нуля, для нескольких ячеек точный нулевой результат +0 как в закреплённом эталоне. Read-only объект Stats и псевдонимы, либо непосредственная проекция .mean в обычный float; побитовая численная проверка, строковое совпадение не заявляется за пределами стабильного примера. Нет других полей/статистических методов/инференции/мутаций/параметров, общего NumPy, внешнего statsmodels/Python и I/O.

Эталон: официальный [statsmodels 0.15.0](https://pypi.org/project/statsmodels/0.15.0/) CPython 3.12.16 Linux x86_64 wheel и проверенные версии зависимостей этой API-части: statsmodels-0.15.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 c6f2bd48915cc9b3b95c3c7f6ac363b6f8aaa38172962ba5f7f6885f0dfe57f2, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507, scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218, pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl SHA-256 fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045, patsy-1.0.2-py2.py3-none-any.whl SHA-256 37bfddbc58fcf0362febb5f54f10743f8b21dd2aa73dec7e7ef59d1b02ae668a, packaging-26.2-py3-none-any.whl SHA-256 5fc45236b9446107ff2415ce77c807cee2862cb6fac22b8a73826d0693b0980e, python_dateutil-2.9.0.post0-py2.py3-none-any.whl SHA-256 a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427, six-1.17.0-py2.py3-none-any.whl SHA-256 4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274. Formulaic не используется при эталонном импорте DescrStatsW. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## scikit-learn: ограниченный StandardScaler (1.10.0)

~~~python
import numpy as np
from sklearn.preprocessing import StandardScaler
x = StandardScaler().fit(np.array([[1.,2.],[3.,2.]], dtype=np.float64)).transform(np.array([[2.,2.],[4.,3.]], dtype=np.float64))
print(len(x), x.shape[1], float(x[1,0]))
~~~

Только точная вложенная цепочка StandardScaler().fit(литеральная матрица).transform(литеральная матрица), нулевой конструктор и один позиционный аргумент для каждого метода, без опций. Обе матрицы — прямой numpy.array из прямоугольного литерального списка списков, обязательный dtype=импортированный модуль numpy.float64, 1..16 строк и 1..8 столбцов, одинаковое число столбцов, только конечные литеральные float64 с целым значением от -1000000 до 1000000, один необязательный унарный +/-, без int/bool, динамики/хранения исходного ndarray. Нативно вычисляются среднее, популяционная дисперсия через точные ограниченные целочисленные суммы и суммы квадратов и стандартное отклонение, единичный масштаб при нулевой дисперсии; преобразование вычитает среднее и делит на масштаб. Read-only результирующая матрица и её псевдонимы, len, shape[0/1/-1/-2] и float(matrix[row,col]), два знаковых целых литеральных индекса -16..15; отрицательная индексация и диагностика выхода за границы. Численная проверка ненулевых значений с относительным и абсолютным допуском 1e-12 и точным знаком/значением нуля. Без общего NumPy, других методов/опций/приведений/печати матрицы, хранения скейлера, мутаций, внешнего sklearn/NumPy, файлов/сети.

Эталон: официальный [scikit-learn 1.10.0](https://pypi.org/project/scikit-learn/1.10.0/) CPython 3.12.16 Linux x86_64 wheel и проверенные версии зависимостей: scikit_learn-1.10.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 56f4186829649828fcad7860ffcb311ec33d3d015943af5ec1909233fd374098, numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507, scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl SHA-256 f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218, joblib-1.5.3-py3-none-any.whl SHA-256 5fc3c5039fc5ca8c0276333a188bbd59d6b7ab37fe6632daa76bc7f9ec18e713, threadpoolctl-3.6.0-py3-none-any.whl SHA-256 43a0b8fd5a2928500110039e43a5eed8480b918967083ea48dc3ab9f13c4a7fb, narwhals-2.31.0-py3-none-any.whl SHA-256 0c24d825592f8dee23e9fc869d7a129456481f6e7708def3091d04f68efafde6. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## mpmath: ограниченный mpf и квадратный корень (1.4.1)

~~~python
from mpmath import mp, mpf, sqrt
mp.dps = 17
x = mpf(2)
print(sqrt(x))
~~~

Первый исполняемый оператор модуля после импортов — ровно одно присваивание mp.dps обычной целочисленной литеральной константе 10..17, через прямой импорт mp или mpmath.mp. Дальнейшие изменения и другие чтения/операции контекста не поддерживаются. mpf с одним обычным положительным целым литералом 1..1000000, sqrt с одним объектом этого ограниченного mpf (непосредственный вызов или read-only сохранённое значение/псевдоним), только на уровне модуля, без опций, булевых/унарных/динамических/нецелых/отрицательных/нулевых аргументов. Нативный целочисленный расчёт корня через масштабирование и округление двоичной мантиссы с точностью 37..60 бит и точное округление десятичной строки до заданных значащих цифр, удаление конечных нулей дробной части с сохранением .0 для целых. Только print/str для обоих типов, без арифметики/сравнений/приведений/мутаций/иных методов, корня из результата или общей многоточной арифметики, внешнего mpmath, файлов/сети.

Эталон: официальный [mpmath 1.4.1](https://pypi.org/project/mpmath/1.4.1/) wheel SHA-256 dc4f0ea2304480d4a9a48a94c1020571558ade522b44a6912efac63a586e140f, CPython 3.12.16. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## SymPy: ограниченный однопеременный полином и производная (1.14.0)

~~~python
from sympy import Symbol, Add, diff
x = Symbol("x")
p = Add(2*x**2, 3*x, 4)
print(p)
print(diff(p, x))
~~~

Ровно один непосредственно присвоенный Symbol верхнего уровня: литеральное имя [a-z][a-z0-9_]{0,15}, исключены явные ключевые слова и имена builtin Python, без опций. Read-only Symbol и псевдонимы. Add из 1..32 позиционных литеральных одночленов на уровне модуля: неотрицательная целая константа 0..1000000, имя сохранённого Symbol, Symbol**литеральная степень 0..8, либо неотрицательная целая константа слева * Symbol/степень. Один и тот же прямой идентификатор Symbol во всех переменных членах одного Add; без отрицательных/булевых/динамических значений, опций или иных выражений. Нативный массив коэффициентов объединяет подобные слагаемые и убирает нулевые. Канонический вывод по убыванию степени, плюс между положительными членами, коэффициент 1 при переменной опускается, обычная десятичная константа, нулевой полином = 0. diff(ограниченный полином Add или сохранённый Poly, прямое имя того же Symbol) на уровне модуля, повторная производная разрешена, нативное дифференцирование коэффициентов. Только печать/str для Symbol/Poly, без арифметики вне указанной формы Add, иных атрибутов/операций/сравнений/истинности, мутаций, общей CAS, разбора/исполнения выражений, внешнего SymPy или доступа к файлам/сети.

Эталон: официальный [SymPy 1.14.0](https://pypi.org/project/sympy/1.14.0/) wheel SHA-256 e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5, mpmath 1.3.0 a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c, CPython 3.12.16. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## llvmlite: ограниченный целый тип IntType (0.50.0)

~~~python
from llvmlite import ir
t = ir.IntType(32)
print(t, str(t), t.width)
~~~

Только явный импорт llvmlite.ir (включая псевдонимы, from llvmlite import ir и from llvmlite.ir import IntType), один позиционный литерал обычного int ширины 1..1024; допускается один унарный +, без bool/нуля/отрицательных/динамических значений или опций. Нативное read-only представление целого типа с хранением ширины; разрешены хранение и псевдонимы, точный строковый вывод i<width> через print/str и обычный int .width. Никаких проверок истинности/сравнений/идентичности, других атрибутов/методов, общего построения/разбора LLVM IR, binding/JIT, внешнего llvmlite/LLVM или доступа к файлам/сети/исполнению.

Эталон: официальный [llvmlite 0.50.0](https://pypi.org/project/llvmlite/0.50.0/) CPython 3.12.16 Linux x86_64 manylinux wheel SHA-256 d501e5103076b9a14be885d2574dc2f6793171aa54a853d1244e011d476f1399. Используется только ir.IntType, без LLVM binding или JIT. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## Numba: статическая специализация @njit двух float64 (0.68.1)

~~~python
from numba import njit

@njit
def add(a: float,b: float) -> float:
    return a + b

print(add(1.0,2.0))
~~~

От 1 до 16 статических специализированных функций верхнего уровня перед исполняемыми операторами, ровно один прямой импортированный декоратор @njit (или @numba.njit), без скобок/опций. Имя функции и два разных имени обязательных обычных позиционных параметров — публичные ASCII идентификаторы без затенения builtin; обе аннотации ровно float и возвращаемая ровно float. Тело — единственный return first_arg + second_arg, без иных операторов/декораторов, async, generics, defaults, posonly/kwonly/varargs. Только прямой вызов по имени на уровне модуля с двумя конечными float-литералами (одно необязательное унарное +/-), без kwargs/динамики/алиасов вызываемого объекта/рефлексии.

Генерируется специализированная статическая Rust функция с IEEE binary64 сложением, знаковым нулём, субнормальными результатами и переполнением +/-бесконечность; обычный Python float результат, численная проверка по точному двоичному представлению. Никакого runtime JIT, общего исполнения Python, иных сигнатур/операций/опций/атрибутов, внешнего Numba/LLVM, файлов/сети. Эталон JIT-компилирует только собственную фиксированную синтетическую функцию сложения.

Эталон: официальный [Numba 0.68.1](https://pypi.org/project/numba/0.68.1/) CPython 3.12.16 Linux x86_64 manylinux wheel SHA-256 8b33fee239194b9b6cb9b176f3c2563b94e5882fd846748ad0cf960daeee5406, llvmlite 0.50.0 d501e5103076b9a14be885d2574dc2f6793171aa54a853d1244e011d476f1399, NumPy 2.5.5 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## Bottleneck: ограниченное последовательное nanmean f64 (1.6.1)

~~~python
import numpy as np
from bottleneck import nanmean
print(nanmean(np.array([1.0, np.nan, 3.0], dtype=np.float64)))
~~~

Только непосредственный nanmean(numpy.array(один плоский литеральный список 0..256 конечных float64 или прямой импортированный модуль numpy.nan, dtype=модуль numpy.float64)); один позиционный аргумент nanmean без опций, обычные конечные float-константы с одним необязательным унарным +/-, либо прямой маркер канонического положительного quiet NaN. Без int/bool, бесконечности на входе, динамики, других способов конструирования NaN, осей, сохранённого массива или общей поддержки ndarray. Нативное последовательное сложение binary64 слева направо от +0.0, пропуск NaN и подсчёт непустых элементов, однократное деление на количество; пустой/весь NaN массив возвращает канонический положительный quiet NaN. Сохраняются фактические знаковые нули, субнормальные результаты, переполнение в +/-бесконечность; обычный Python float результат. Проверяются точные двоичные результаты конечных значений и бесконечностей, текст NaN и отдельно канонические биты нативной функции. Нет других редукций, методов или опций, внешнего исполнения или доступа к файлам/сети.

Эталон: официальный [Bottleneck 1.6.1](https://pypi.org/project/bottleneck/1.6.1/) CPython 3.12.16 Linux x86_64 manylinux wheel SHA-256 80efa32021fe3d7978b7e37f8ae99fa26e95309736b4ad7c5c983598c3534c9a, NumPy 2.5.5 wheel SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## NumExpr: ограниченное поэлементное сложение f64 (2.14.2)

~~~python
import numpy as np
import numexpr as ne
print(float(ne.evaluate("a + b", local_dict={"a":np.array([1.0], dtype=np.float64), "b":np.array([2.0], dtype=np.float64)})[0]))
~~~

Только точный литерал "a + b" и один явный keyword local_dict с двумя различными литеральными ключами a/b в любом порядке; каждое значение — непосредственный numpy.array(один плоский литеральный список 0..256 конечных float64, dtype=прямой импортированный модуль numpy.float64). Длины равны, числовые float-константы с одним необязательным унарным +/-, без int/bool, распаковки, динамики, иных опций. Нативное поэлементное сложение IEEE binary64 сохраняет знаковый ноль, субнормальные числа и переполнение в +/-бесконечность; вывод проверяется по точному двоичному представлению, совпадение десятичного текста не обещается за исключением устойчивых golden-примеров. Только непосредственные len(result), result.shape[0/-1], float(result[знаковый целочисленный литерал]) с обычным Python float/int. Нет сохранённого массива/результата, интерпретации произвольных выражений, неявных locals/globals, broadcasting, мутации, других dtype/опций/методов, внешнего исполнения или доступа к файлам/сети.

Эталон: официальный [NumExpr 2.14.2](https://pypi.org/project/numexpr/2.14.2/) CPython 3.12.16 Linux x86_64 manylinux wheel SHA-256 d6a5d8fc7016bf6f6e1808b011510aa7c3bd75ec1407f7650874ec591db59f5e, NumPy 2.5.5 wheel SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## DuckDB: ограниченная проекция единственного параметра (2.0.1)

~~~python
import duckdb
rows = duckdb.connect(":memory:").execute("SELECT ?", [42]).fetchall()
print(rows, rows[0], rows[0][0])
~~~

Только непосредственная цепочка connect(":memory:").execute("SELECT ?", [один литерал signed64 int]).fetchall(), точные литералы ":memory:" и "SELECT ?" с сохранением регистра и пробелов, без иных аргументов/опций. Ровно одна целочисленная константа с одним необязательным унарным +/-, без bool/None, кортежей или динамических данных. Нативная проверка и проекция единственного параметра без разбора или исполнения SQL; результат — список только для чтения из одного кортежа и одного обычного int. Допустимы хранение и псевдонимы результата/строки, печать/str/len/bool, целочисленная индексация (включая отрицательную) и непосредственный for по списку и кортежу. Нет мутаций, сравнений, общей поддержки списков/кортежей, сохранённого соединения/курсора, других SQL, базы, файлов/сети/расширений или внешнего исполнения DuckDB.

Эталон: официальный [DuckDB 2.0.1](https://pypi.org/project/duckdb/2.0.1/) CPython 3.12.16 Linux x86_64 ABI3 manylinux wheel SHA-256 39ffeb136abed770a496e5592a464f18a07b1543e7ddb1ff6453215e179f1647. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## PyArrow: nullable int64 Array и to_pylist (26.0.1)

~~~python
import pyarrow as pa
a = pa.array([1, None, 2], type=pa.int64())
items = a.to_pylist()
print(items, len(a))
print(items[1] is None)
~~~

Только array с одним позиционным литералом плоского списка 0..256 значений signed64 или None и явным type=прямой импортированный pyarrow.int64() без аргументов. Числовые литералы с одним необязательным унарным +/-, без bool, динамических данных, кортежей, дополнительных type/опций/mask/size. Read-only int64 буфер с bitmap валидности (младший бит первого байта соответствует первому значению), разрешены хранение и псевдонимы, len и только to_pylist() без аргументов. Нативный снимок списка сохраняет порядок и None: печать/str/len/bool, целочисленная индексация, прямой for. Элемент int или None: печать/str/bool/int (int(None) выдаёт TypeError), проверка is None/is not None. Нет мутаций, других операций/сравнений списка, форматирования/истинности/индексации/свойств Array, других методов/типов, форматов Arrow IPC/offset/доступа к буферам, внешнего исполнения, файлов/сети.

Эталон: официальный [PyArrow 26.0.1](https://pypi.org/project/pyarrow/26.0.1/) CPython3.12.16 Linux x86_64 manylinux wheel SHA-256 c718bf97a92a6dea97fd1062c3b9f9e2e83cb9cc926e752289fa4ffff41738f9, NumPy 2.5.5 wheel SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## Polars: nullable Int64 Series, sum и to_list (2.2.0)

~~~python
import polars as pl
a = pl.Series([1, None, 2], dtype=pl.Int64)
print(a.sum())
items = a.to_list()
print(items, len(items))
print(items[1] is None)
~~~

Только Series с одним позиционным литералом плоского списка 0..256 значений signed64 или None и явным dtype=прямой импортированный polars.Int64. Числовые литералы с одним необязательным унарным +/-, без bool, динамических данных, кортежей, дополнительных dtype/опций/имени. Read-only nullable буфер, разрешены хранение и псевдонимы, len, только sum() и to_list() без аргументов. Сумма пропускает None и циклически переполняется по модулю 2^64 с обычным целым результатом; пустая серия и серия из одних None дают ноль. to_list сохраняет порядок и None, ограниченный список только для чтения: печать/str/len/bool, целочисленная индексация, прямой for. Элемент int или None: печать/str/bool/int (int(None) выдаёт TypeError), проверка is None/is not None. Нет мутаций, других операций/сравнений списка, форматирования/истинности/индексации/свойств серии, других методов или dtype, полного движка Polars, внешнего исполнения, файлов/сети.

Эталон: официальный [Polars 2.2.0](https://pypi.org/project/polars/2.2.0/) wheel SHA-256 892770de126ceb0233e7dee9084c69bd49dd3c8939f90c4a53eb7b5dc735d60f, runtime32 CPython ABI3 Linux x86_64 4e5aea725db862ebbaf7f54511d0b2a89b40c8e8fcf6b4ba8cd61331579c9ba9, CPython 3.12.16. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## pandas: nullable Int64 Series и sum(skipna=True) (3.1.2)

~~~python
import pandas as pd
a = pd.Series([1, None, 2], dtype="Int64")
print(len(a))
print(a.sum(skipna=True))
~~~

Только Series с одним позиционным литералом плоского списка 0..256 значений signed64 или None и явным dtype="Int64" (точный регистр). Числовые литералы с одним необязательным унарным +/-, без bool, динамических данных, кортежей, дополнительных dtype/опций/индексов. Read-only nullable буфер, разрешены хранение и псевдонимы, len и только .sum(skipna=True) с одним явным литеральным аргументом True. Сумма пропускает None и циклически переполняется по модулю 2^64 с результатом signed64. Пустая серия и серия из одних None дают ноль. Скаляр результата int64 поддерживает печать/str/int/bool без других операций. Нет форматирования/истинности/индексации/мутации серии, её свойств, сравнений и арифметики скаляров, других методов, общей поддержки pandas/NumPy, файлов/сети или внешнего исполнения.

Эталон: официальный [pandas 3.1.2](https://pypi.org/project/pandas/3.1.2/) CPython3.12.16 Linux x86_64 manylinux wheel SHA-256 fd9db4e343bdea7949c1daa8c532839ebf3ab00176b435b51cd8528af1e3d045, NumPy 2.5.5 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507, python-dateutil 2.9.0.post0 a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427, six 1.17.0 4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## SciPy: ограниченная логистическая функция expit (1.18.1)

~~~python
import numpy as np
from scipy.special import expit
print(float(expit(np.array([-710.0, 0.0, 1.0], dtype=np.float64))[1]))
print(len(expit(np.array([1.0], dtype=np.float64))))
~~~

Только непосредственное scipy.special.expit(numpy.array(..., dtype=np.float64)) с одним литеральным списком 0..256 конечных float64 (обычная float-константа, допускается одно унарное +/-, не int/bool). Ровно один явный dtype от импортированного модуля numpy; без опций expit. Импорты scipy.special, scipy или special допускают псевдонимы, либо from scipy.special import expit; NumPy float64 только через модуль, array через модуль или ранее поддержанный прямой импорт. Проекции len(result), result.shape[0/-1] и float(result[знаковый целочисленный литерал]) с обычным Python float; нет сохранённого массива или результата, общей поддержки ndarray, дополнительных методов/dtype/опций, динамики, мутации, внешнего исполнения или доступа к файлам/сети.

Нативная формула 1/(1+exp(-x)) сохраняет поведение закреплённой SciPy при переполнении exp: например, expit(-710.0) равен +0.0. Численная проверка: не более 4 ULP для ненулевых конечных результатов, точное совпадение нуля, размеры точны; идентичность десятичного текстового представления не обещается за исключением устойчивых golden-примеров. Эталон: официальный [SciPy 1.18.1](https://pypi.org/project/scipy/1.18.1/) CPython3.12.16 Linux x86_64 manylinux wheel SHA-256 f55fa87b6c612ecd6b058f167c53231b1d14e412efe361d3d6e38b3631c73218, NumPy 2.5.5 wheel SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## NumPy: одномерный буфер int64, shape и sum (2.5.5)

~~~python
import numpy as np
a = np.array([1, 2, -3], dtype=np.int64)
print(a.shape)
print(a.sum(dtype=np.int64))
print(int(np.sum(a, dtype=np.int64)))
~~~

Только array(один позиционный литерал списка из 0..256 целых чисел signed64, dtype=прямой импортированный numpy.int64). Целые константы с одним необязательным унарным +/-, без bool, динамических значений, кортежей, вложенных списков или иных опций. Read-only одномерный буфер, разрешены хранение и псевдонимы, len, .shape (кортеж из одного числа; печать/str, len, bool, целочисленная индексация), .sum(dtype=np.int64) или np.sum(array,dtype=np.int64). Суммирование строго signed64 с циклическим переполнением по модулю 2^64, пустой массив даёт ноль. Скаляр int64 поддерживает печать/str/int/bool без других операций. Нет форматирования массива, истинности/индексации/мутации массивов, сравнений, арифметики скаляров, других dtype, размерностей, broadcasting или внешнего NumPy во время выполнения. No BLAS/C ABI dependencies. Импорты numpy и array/int64, sum с псевдонимом, не затеняющим builtin.

Эталон: официальный [NumPy 2.5.5](https://pypi.org/project/numpy/2.5.5/), CPython3.12.16 Linux x86_64 manylinux wheel SHA-256 704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## python-dotenv: синтетические строки переменных (1.2.5)

~~~python
import io
from dotenv import dotenv_values
print(dotenv_values(stream=io.StringIO("A=one\nB=two\nA=three"), interpolate=False))
~~~

Только два явных ключевых аргумента stream=io.StringIO(один позиционный литерал) и interpolate=False (порядок произвольный); импорт модуля io, в том числе с псевдонимом. Нет сохранённого потока или его самостоятельного использования. 0..4096 байт ASCII, 0..32 строки KEY=value с LF или CRLF, последний перевод строки необязателен. Ключ [A-Z][A-Z0-9_]{0,31}; значение 0..64 латинских букв, цифр, подчёркиваний, точек, двоеточий, косых черт, @, +, -. Нет пробелов, пустых строк кроме полностью пустого ввода, комментариев/кавычек/подстановок. Дубликат сохраняет первое место ключа и последнее значение. Read-only OrderedDict: печать в формате эталонной CPython 3.12.16, len/bool, доступ по литеральному ключу и порядок обхода ключей. Нет мутаций, get/сравнений, динамического ввода, файлов, сети, чтения или изменения окружения, внешнего исполнения. Только синтетические строки.

Эталон: официальный [python-dotenv 1.2.5](https://pypi.org/project/python-dotenv/1.2.5/), wheel SHA-256 073c49d7fb901a4825ab4a42bb8c4b18e1a13b7b920344888a6f40dc1f9ae300. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## sqlglot: канонизация простого SELECT (30.41.0)

~~~python
import sqlglot
print(sqlglot.parse_one(" select a from t; ").sql())
~~~

Только непосредственный вызов parse_one с одним позиционным литералом ASCII 1..512 байт, затем .sql() без аргументов (диалект по умолчанию). Ровно SELECT column FROM table, ключевые слова без учёта регистра, пробельные символы SP/TAB/LF/CR, между словами хотя бы один, необязательная единственная завершающая точка с запятой и внешние пробелы. Допустимое имя колонки: одна латинская буква, col_ + 1..28 латинских букв/цифр/подчёркиваний либо id/name/age/price; таблицы: одна латинская буква, tbl_ + 1..28 латинских букв/цифр/подчёркиваний либо users/customers/orders/items. Правила без учёта регистра, вывод сохраняет регистр идентификаторов. Каноническая строка SELECT column FROM table с одним пробелом между токенами, без точки с запятой. Нет сохранённого AST, псевдонимов, дополнительных SQL конструкций, динамики, опций/других диалектов, базы, файлов или сети; SQL не исполняется.

Эталон: официальный [sqlglot 30.41.0](https://pypi.org/project/sqlglot/30.41.0/), wheel SHA-256 fe974bf4560d68a748c2defe14eba2873af6308a16fb43aa482d7539d86ae502. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## sqlparse: разделение простых строк SELECT (0.6.1)

~~~python
import sqlparse
print(sqlparse.split("SELECT 1; SELECT 'a;b'"))
~~~

Один позиционный литерал ASCII 1..4096 байт, от 1 до 16 простых SELECT (регистр не важен), после SELECT обязателен пробел, TAB, LF или CR. Ровно один операнд: 1..16 десятичных цифр либо одинарные кавычки с 0..128 логическими символами из печатного ASCII, кроме обратной косой черты и одинарной кавычки (две одинарные кавычки подряд считаются одним символом). Точка с запятой обязательна между SELECT, в конце необязательна; лексический сканер не считает её разделителем внутри кавычек. Сохраняются регистр и внутренние пробельные символы, внешние отбрасываются. Результат — список строк только для чтения: печать, len, целочисленная индексация, for, равенство с таким же типом. Никаких комментариев вне кавычек, дополнительных SQL конструкций, динамического ввода, опций, изменения списка, базы, файлов или сети; SQL не исполняется и не проверяется как полный SQL.

Эталон: официальный [sqlparse 0.6.1](https://pypi.org/project/sqlparse/0.6.1/), wheel SHA-256 3be5a72d04c873d690d7c6dedd33d6fae2ef82759881ceec02fc2efd0cba564f. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## pycparser: имя единственного объявления int (3.12)

~~~python
from pycparser import c_parser
print(c_parser.CParser().parse("int x;").ext[0].name)
~~~

Только непосредственный вызов CParser без аргументов с одним позиционным литералом ASCII 1..256 байт: ровно одно объявление int, пробельные символы SP/TAB/LF (после int обязателен хотя бы один), затем имя из строчной латинской буквы и до 63 строчных букв, цифр или подчёркиваний, затем точка с запятой. Консервативный список ключевых слов C исключён. Только проекция ext[0].name, возвращающая строку. Поддерживаются c_parser из pycparser, CParser из pycparser.c_parser или pycparser, и import pycparser с CParser или c_parser.CParser. Нет сохранённого парсера/AST, других проекций, комментариев/препроцессора, указателей, массивов, функций, инициализаторов, других аргументов, динамики, файлов или сети. C не компилируется и не исполняется.

Эталон: официальный [pycparser 3.12](https://pypi.org/project/pycparser/3.12/), wheel SHA-256 a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## parsy: точное полное совпадение литералов (2.2)

~~~python
from parsy import string
print(string("Привет😀").parse("Привет😀"))
~~~

Только непосредственный `string(literal str).parse(literal str)`: ровно по одному позиционному литералу, оба 0..256 UTF-8 bytes без Unicode surrogate. Пустая строка допустима; точное полное совпадение без нормализации, нативная проверка и точный результат str. Модульный или прямой импорт с публичным ASCII alias. Неполное/другое совпадение и выход за границы отвергаются до генерации, Rust повторно проверяет. Нет `parse_partial`, сохранённых parser, kwargs, динамики, иных combinators, callbacks, файлов или сети; не заявляется полная библиотека.

Эталон: официальный [parsy 2.2](https://pypi.org/project/parsy/2.2/), wheel SHA-256 `5e981613d9d2d8b68012d1dd0afe928967bea2e4eefdb76c2f545af0dd02a9e7`. Нативное исполнение без Python или сторонних crate. Windows не проверен.

## six: Python 3, ограниченные iteritems и string_types

~~~python
import six
from six import iteritems, string_types
for key, value in iteritems({"first": 1, "second": 2, "first": 3}):
    print(key, value)
print(isinstance("текст", six.string_types))  # True
print(isinstance(123, string_types))        # False
~~~

Разрешён только прямой `for key, value in six.iteritems({...})` (включая
`for [key, value] ...`); цели — два различных простых имени. Единственный
позиционный аргумент — inline отображение из 0–4096 явно перечисленных
пар str→int/i128 (не bool). Ключи до 4096 байт UTF-8 каждый, любые
допустимые Unicode-скаляры, включая пустую строку и NUL. Вычисление
всех пар слева направо один раз до входа в цикл; после вычисления
дубликат ключа заменяет только значение, не его первую позицию. Порядок
вставки, пустой источник, break/continue и последняя присвоенная пара
сохраняются. Превышение лимита строки явно отклоняется после вычисления
пар, до тела цикла. Нет общего типа dict, именованного словаря,
распаковки **, сохранённой пары/итератора, произвольных iterable,
других типов ключа/значения, мутаций словаря или kwargs.

`isinstance(value, six.string_types)` разрешён только с непереопределённой
встроенной функцией и непосредственно импортированным селектором
string_types. Для поддерживаемых строк возвращает True, для
int/bool/float/complex/bytes/None — False. Значение вычисляется один раз,
включая побочные эффекты и ошибки; ленивые ветки остаются ленивыми.
Однородные вложенные проверки string_types поддерживаются; нет общего
кортежа типов, classinfo-сочетаний или объектов типов. Псевдонимы
`import six as S`, `from six import iteritems as I, string_types as T`
поддержаны для публичных ASCII-имён без shadowing встроенных и специальных
имён. Другие API явно отклоняются.

Официальное чистое колесо six 1.17.0, SHA-256
`4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`,
использовано только в синтетических эталонных проверках CPython 3.12.16.
Независимый Rust, без кода/данных пакета и Python runtime. Linux x86_64
проверен; Windows нет.

## boltons.iterutils: группы целых с остатком

~~~python
from boltons.iterutils import chunked
for group in chunked([1, 2, 3, 4, 5], 2):
    print(group)
~~~

Разрешён только прямой заголовок `for group in chunked(source, size)`
с двумя позиционными аргументами. Источник — явно записанный список
или кортеж из 0–4096 выражений int/i128 (не bool) либо имя существующего
`list[int]` до 4096 элементов. Размер — вычисляемый int/i128 (не bool),
1–4096; ноль и отрицательные размеры отвергаются при выполнении даже
на пустом источнике (`ValueError: expected a positive integer chunk size`).
Размер больше 4096 или именованный источник больше 4096 элементов
явно отклоняется как выход за пределы подмножества.

Сначала вычисляется источник, затем размер, оба однократно; для
именованного списка снимок берётся после вычисления размера. Все группы
строятся сразу до начала цикла, что соответствует eager-списку boltons;
последняя группа может быть короче. Каждая группа — новый изменяемый
поддерживаемый `list[int]`, обычные псевдонимы и мутации сохраняются;
изменение исходного списка в теле цикла не влияет на уже построенные
группы. Поддержаны прямой `import boltons.iterutils`, его псевдоним,
`from boltons import iterutils` и `from boltons.iterutils import chunked`
с публичными ASCII-псевдонимами `[A-Za-z][A-Za-z0-9_]*`, не совпадающими
с builtin или ключевым словом. Другие типы последовательностей, сохранённый внешний список групп,
`range`, параметры count/fill,
другие ключевые аргументы и API явно отклоняются. Не поддерживается
сохранение результата `chunked` вне прямого заголовка цикла.

Официальное чистое колесо boltons 26.2.0 используется только как эталон
CPython 3.12.16; SHA-256 в conformance-тесте. Нативный Rust не включает
код пакета или Python runtime. Linux x86_64 проверен; Windows нет.

## more-itertools: группы целых чисел

```python
from more_itertools import chunked
for group in chunked([1, 2, 3, 4, 5], 2):
    print(group)
# [1, 2]
# [3, 4]
# [5]
```

Только непосредственный `for name in chunked(items, n)` с простым именем;
`import more_itertools` и `from more_itertools import chunked`, в том числе
разрешённые псевдонимы. Два позиционных аргумента: первый — непосредственно
записанный list/tuple из 0…4096 вычисляемых целых элементов (signed i128,
не bool), второй — вычисляемый int/i128 (не bool). Элементы и размер
вычисляются один раз слева направо, даже при размере 0 или ошибке размера.
Размер 0 даёт пустой итератор, отрицательный размер — ValueError;
размер больше 4096 явно отклоняется при выполнении (граница подмножества).
Ленивый Rust-итератор владеет исходным вектором и создаёт свежий list[int]
для каждой непустой группы. Последняя может быть короче n. Списки групп
поддерживают уже реализованные операции list[int], включая чтение,
вывод, сравнение, shallow copy и операции heapq; присваивание списка
сохраняет алиасы, следующая группа независима. Работают обычные `break`,
`continue`, вложенные циклы и прежние правила привязки имён.

Нет именованного источника, произвольных итераторов, сохранённого объекта
итератора, именованных аргументов (включая `strict`), распаковки, иных типов
элементов, `for/else` или других API more-itertools. Никакого Python runtime.
Эталон: установленный more-itertools 11.2.1, CPython 3.12.16; Rust 1.96 на
Linux x86_64, Windows не проверялся. `python3 tests/more_itertools_conformance.py`.

## python-dateutil: один календарный месяц

```python
from datetime import date
from dateutil.relativedelta import relativedelta
print((date.fromisoformat("2024-01-31") + relativedelta(months=1)).isoformat())
# 2024-02-29
```

Только непосредственное выражение `(date.fromisoformat("YYYY-MM-DD") + relativedelta(months=1)).isoformat()`;
результат — обычный `str`. Поддерживаются `import datetime` и `from datetime import date`,
`import dateutil.relativedelta`, `from dateutil import relativedelta`
(имя модуля), `from dateutil.relativedelta import relativedelta`, разрешённые псевдонимы.
Имя даты — один позиционный литерал ASCII `YYYY-MM-DD` как в адаптере datetime;
у relativedelta — ровно одно именованное `months=1` с целым литералом 1 (не bool,
не унарное выражение и не переменная); `.isoformat()` без аргументов.

Пролептический григорианский календарь, годы 1…9999; при переходе из декабря
возрастает год, день ограничивается длиной следующего месяца с учётом високосного
года. Неверная дата или переход за год 9999 при выполнении выдаёт диагностику
ValueError с координатой исходного выражения. Дата проверяется до прибавления.
Нет отдельных объектов date/relativedelta, обратного порядка операндов,
вычитания, иных параметров или методов, произвольных месяцев, часов,
часовых поясов, доступа к файлам, системному времени или Python runtime.
Эталон: установленный python-dateutil 4.0.0, CPython 3.12.16; Rust 1.96 на Linux x86_64,
Windows не проверялся. `python3 tests/dateutil_conformance.py`.

## platformdirs: каталог кэша Linux/XDG

```python
from platformdirs import user_cache_dir
print(user_cache_dir(appname="Project"))
# При HOME=/tmp/user и unset/пустом XDG_CACHE_HOME: /tmp/user/.cache/Project
# При XDG_CACHE_HOME=/tmp/cache: /tmp/cache/Project
```

Явный импорт `platformdirs` или `from platformdirs import user_cache_dir`,
в том числе разрешённые публичные ASCII псевдонимы. Единственный
позиционный аргумент `str` или `appname=str`; разрешено вычисляемое
строковое выражение. Имя — непустой одиночный компонент 1…255 байт
UTF-8, не `.` или `..`, без `/`, `\` и управляющих ASCII (0…31, 127).
Результат — обычная строка.

Поддержан исключительно Linux target. Бинарник читает `HOME` и
`XDG_CACHE_HOME` при вызове, не во время трансляции. Для воспроизводимости
обязателен явно заданный абсолютный Unicode `HOME`, даже если задан
`XDG_CACHE_HOME`; последний может отсутствовать, быть пустым или быть
абсолютным. Каждый путь не длиннее 4096 байт UTF-8, без управляющих
ASCII. Не-UTF-8 окружение, относительные пути и отсутствующий/пустой
`HOME` отклоняются с координатой вызова. Это намеренное подмножество:
platformdirs 4.16.0 может игнорировать относительный XDG и использовать
passwd fallback при отсутствующем/относительном HOME, но адаптер не
запрашивает учётные записи и не угадывает расположение.

При пустом/отсутствующем XDG берётся `HOME` с удалёнными конечными `/`
и добавляется `/.cache`; абсолютный XDG используется без изменения.
Лексическое POSIX соединение сохраняет внутренние и конечные разделители,
включая несколько `/` в XDG, и не разрешает `.`/`..` в базовом пути.
Файловая система не проверяется и не изменяется. Нет `appauthor`,
`version`, `opinion`, `ensure_exists`, `use_site_for_root`, других
API, иных ОС или Android. Никакого Python runtime в бинарнике.

Эталон: официальный wheel platformdirs 4.16.0, CPython 3.12.16; Linux
x86_64 и Rust 1.96 проверены. Windows не проверялся и не поддержан здесь.
`python3 tests/platformdirs_conformance.py --reference-wheel /path/to/platformdirs-4.16.0-py3-none-any.whl`
проверяет SHA-256 этого wheel, использует его только для доверенных
синтетических примеров CPython (не устанавливает и не требует его для
трансляции). Можно опустить параметр при уже установленном эталоне 4.16.0.

## packaging: ограниченные версии PEP 440

```python
from packaging.version import Version
x = Version(" V2!01.00_RC-2+LOCAL_001 ")
print(x, x.public, x.base_version)
# 2!1.0rc2+local.1 2!1.0rc2 2!1.0
print(Version("1.dev1") < Version("1a1") < Version("1") < Version("1.post1"))
# True
```

Явный импорт `packaging.version`, в том числе `import packaging.version
as P`, `from packaging import version` или `from packaging.version
import Version`, с разрешёнными ASCII псевдонимами. Один аргумент — строка
(литеральная или динамическая), позиционно или `version=`. Обычный
`import packaging` сам по себе не импортирует подмодуль и не поддерживается.

Нативный парсер PEP 440 с ASCII ограничением на вход (не более 1024 байт)
и числами от 0 до 18446744073709551615 (u64). Поддержаны ASCII
внешние пробельные символы Python, необязательный v/V, epoch (`n!`),
одна или больше десятичных частей release через точки, необязательные
pre-release метки a/alpha, b/beta, rc/c/pre/preview, post-release
(`-n`, post/rev/r), dev-release (dev) и local (`+foo.1`).
Для pre/post/dev меток допускаются разделители точка, дефис или
подчёркивание до/после метки и опущенный номер (0), в указанном порядке.
Local — непустые ASCII alnum сегменты через одну точку, дефис или
подчёркивание. Нормализация регистра, чисел и алиасов соответствует
packaging 26.4. Сравнение учитывает epoch, release без хвостовых
нулей, pre/post/dev и local (текстовые сегменты перед числовыми,
лексикографический или числовой порядок); это PEP 440, не SemVer.

Неизменяемый Version, присваивания и алиасы, `print`, `str`, простая
интерполяция, логическая истинность (true), сравнения == != < <= > >=
между Version. Поля epoch/major/minor/micro — целочисленные, public и
base_version — строки, is_prerelease/is_postrelease/is_devrelease —
логические. Ошибочная ASCII версия завершается явным InvalidVersion
с координатой исходника. Не-ASCII, превышение 1024 байт или диапазона
чисел завершаются диагностикой границы подмножества. Нет доступа к
release/pre/post/dev/local как объектам, repr(), хешированию, identity,
изменению полей, динамической рефлексии, SpecifierSet и остальному API.

Нативный Rust без Python runtime; проверено с установленными packaging
26.4, CPython 3.12.16 и Rust 1.96 на Linux x86_64. Windows не проверялся.
`python3 tests/packaging_conformance.py` использует этот установленный
эталон и ничего не устанавливает.

## typing-extensions: статические get_origin и get_args

```python
from typing_extensions import get_origin, get_args

origin = get_origin(list[int])
args = get_args(tp=list[int])
print(origin, args, args[0], origin is list, args == (int,))
# <class 'list'> (<class 'int'>,) <class 'int'> True True
```

Только один аргумент: точное синтаксическое выражение `list[int]` из
непереопределённых встроенных имён, позиционно или `tp=list[int]`.
Явные импорты модуля и этих функций, включая псевдонимы.
Не допускается подмена list/int параметрами, локальными/глобальными
переменными, объявленными функциями, классами или импортами; консервативная
проверка отклоняет подмену даже в более позднем присваивании. Подмена
`__builtins__` также исключена. Никакого выполнения выражения Python
при переводе: создаются только два конечных дескриптора List/Int Rust.

`get_origin` даёт дескриптор класса list; `get_args` — неизменяемое
представление одноэлементного кортежа с дескриптором int. Разрешены
присваивания/алиасы и повторное присваивание того же вида значения,
`print`, `str`, простая интерполяция, логическая истинность (true).
У кортежа — `len` (1) и индекс signed i128 int без bool: 0 и -1 дают
дескриптор int, прочие индексы явно завершаются ошибкой с координатой
исходника; учитывается диапазон index-sized integer целевой платформы.
Дескрипторы сравниваются друг с другом посредством ==/!= и is/is not,
кортежи — только ==/!=. При явном импорте typing_extensions
непереопределённые bare `list` и `int` также доступны как эти же
дескрипторы, а точный литерал `(int,)` — как одноэлементный кортеж
для таких сравнений. Это не готовые объекты Python type и не общие tuple.

Иные generics и типы, псевдонимы выражений list[int], вложенные параметры,
typing.Annotated, динамическое создание типов, вызовы дескрипторов,
рефлексивные атрибуты, хеширование, repr(), изменение/итерация/срезы
кортежей, проверка типов во время выполнения, прочий API исключены.
Нативный Rust без Python runtime; проверено с установленными
typing-extensions 4.16.0, CPython 3.12.16 и Rust 1.96 на Linux x86_64.
Windows не проверялся. `python3 tests/typing_extensions_conformance.py`
требует уже доступный точно такой эталон, ничего не устанавливает.

## annotated-types: простые записи Gt и MinLen

```python
from annotated_types import Gt, MinLen

bound = Gt(gt=-2)
length = MinLen(3)
print(bound, length, bound.gt, length.min_length)
# Gt(gt=-2) MinLen(min_length=3) -2 3
```

Поддержаны только `Gt(gt)` и `MinLen(min_length)` с одним позиционным
или соответствующим именованным аргументом. Явный импорт модуля или
импорт этих двух имён, включая псевдонимы. Аргумент — signed i128 int
(не bool), вычисляемый один раз. Не выполняется преобразование типов;
ошибочный тип или набор аргументов отклоняются при переводе.
Обе записи неизменяемы: чтение только поля `gt` или `min_length`
соответственно, присваивание/алиасы и смена записи того же вида.
`print`, `str`, простая интерполяция, логическая истинность (всегда
истинно даже для значения 0), `==` и `!=` между этими записями
соответствуют эталону; разные классы неравны независимо от значений.

Важно: `MinLen` по смыслу описывает неотрицательную длину, но конструктор
эталонной версии 0.8.0 не валидирует её, включая отрицательные int.
Нативная запись хранит такое значение, а не осуществляет проверку длины.
Это не валидатор и не реализация `typing.Annotated` или связи с Pydantic.
Нет Gt для произвольных сравнимых объектов, других типов метаданных,
мутации, методов, наследования, хеширования, идентичности, рефлексии,
сложного форматирования, `repr()`, порядка или сравнений с другими
типами. Проверено по установленным annotated-types 0.8.0 и CPython
3.12.16 на Linux x86_64 (Windows не проверялся), без Python runtime
в итоговом Rust. `python3 tests/annotated_types_conformance.py` требует
уже установленный точно такой эталонный пакет, ничего не устанавливает.

## pydantic: BaseModel и model_dump для int и str

```python
from pydantic import BaseModel

class User(BaseModel):
    id: int
    name: str

user = User(name="Кузя", id=42)
result = user.model_dump()
print(result, result["name"], user.id)
# {'id': 42, 'name': 'Кузя'} Кузя 42
```

Разрешён единственный импортированный базовый класс BaseModel без параметров,
декораторов и иных баз. 1…64 обязательных простых публичных ASCII имени полей,
без конфликтов с BaseModel, метаклассом, model_*, типами, self, импортами.
Аннотации только int и str без значений по умолчанию. Конструктор принимает
ровно эти именованные поля в произвольном порядке; выражения вычисляются один
раз в порядке аргументов. Проверка типов статическая и точная: signed i128 int
(не bool) и Unicode-строки без суррогатов. Неверный тип, пропуск, повтор,
лишнее поле, позиционный аргумент отклоняются при переводе, а не превращаются
в Pydantic ValidationError; преобразования типов и опции strict не реализованы.
Ошибки вычисления поддержанных выражений остаются диагностикой Py2Rust.

Поддерживаются чтение полей и истинность неизменяемой модели, алиасы и
переназначение того же класса. `model_dump()` без аргументов даёт новый
упорядоченный снимок по порядку объявления, с сохранением int и str.
Его можно присвоить переменной, читать известным литеральным строковым ключом,
выводить, использовать str и простую интерполяцию, len/истинность, сравнивать
==/!= с таким же видом результата независимо от порядка ключей. Повторное
присваивание отображения требует одинакового набора имён и типов.
Представление строк в словаре использует уже проверенную таблицу UCD 15.0.0.

Не поддерживаются произвольные dict, неизвестные или динамические ключи,
мутация, итерация, методы dict, сравнения модели и отображений с другими
типами, форматирование целой модели, идентичность, рефлексия, валидация
произвольных входов, вложенные модели, BaseModel.model_validate, defaults,
Field, model_config, validators, хуки и прочий API. Это ограниченный нативный
Rust, не Python runtime и не полная реализация Pydantic.
Проверено по установленным Pydantic 2.13.4 / pydantic-core 2.46.4
(CPython 3.12.16, Linux x86_64), а не по версии 2.14.4 из очереди;
Windows не проверялся. `python3 tests/pydantic_conformance.py` требует
уже установленный точно такой эталон; ничего не устанавливает.

## cattrs: преобразование обязательных полей attrs в отображение

```python
import attrs
from cattrs import unstructure as convert

@attrs.define
class Point:
    y: int = attrs.field()
    x: int

p = Point(-4, 9)
d = convert(p)
print(d, d["x"], len(d))
# {'y': -4, 'x': 9} 9 2
```

`cattrs.unstructure(value)` с одним позиционным выражением поддержанной
выше записи `attrs.define` (1…64 обязательных int/i128 полей без bool),
включая непосредственный конструктор, переменную и совместимые выражения.
Разрешены явные `import cattrs` или `from cattrs import unstructure` и
псевдонимы. Аргумент вычисляется один раз; результат — новый снимок пар
«имя, значение» в порядке объявления полей. Допустимы присваивание и
алиасы; тип переменной фиксирует набор ключей, но порядок — свойство
самого значения. Вывод, `str`, простая интерполяция, `len`/истинность,
чтение по известному литеральному строковому ключу и `==`/`!=` между
двумя такими результатами соответствуют dict; равенство игнорирует порядок
и класс происхождения, чтение выполняется по имени. Неизвестный литеральный
или нелитеральный ключ отклоняется при переводе.

Это ограниченное **неизменяемое** отображение, не полноценный Python dict.
Нет произвольных dict-литералов, записи/удаления, методов и итерации,
сравнений с другими типами, идентичности/рефлексии, dataclasses и иных
объектов, `unstructure_as`, именованных аргументов, converter, hooks,
динамических преобразований или прочих API. Нативный Rust включает
небольшой модуль только при использовании; без Python runtime и внешних
зависимостей. Проверено по cattrs 26.2.1, attrs 26.1.0 и CPython 3.12.16
на Linux x86_64; Windows не проверялся. `python3 tests/cattrs_conformance.py`
использует уже доступный эталонный пакет (например, заранее проверенный
wheel cattrs 26.2.1 через PYTHONPATH), ничего не устанавливает.

## matplotlib: одна линия в новом SVG-файле

```python
import matplotlib.pyplot as plt
xs = [0, 1, 2, 3]
ys = [2, 4, 1, 5]
plt.plot(xs, ys)
plt.savefig("out.svg")
```

Допустимы `import matplotlib.pyplot` (включая as), `from matplotlib import pyplot`
и `from matplotlib.pyplot import plot, savefig` с псевдонимами. Только одна пара
непосредственных выражений верхнего уровня: `plot(xs, ys)`, затем
`savefig("out.svg")`. Перед ними и между ними допустимы другие операции
подмножества. Для каждой оси — список либо кортеж непосредственно в вызове
из выражений int/i128 или float/f64 (не bool), либо именованный list[int].
После вычисления обоих аргументов слева направо создаются снимки данных.
Требуются равные длины 2…127, конечные координаты с |v| ≤ 1 000 000;
непостоянная ось должна иметь размах не менее `1e-6 * max(1, maxabs)`.
Допускаются постоянные оси, обратный порядок X и повторяющиеся точки.

В Rust строится одна линейная ломаная с координатами default figure/axes
Matplotlib 3.10.8 (viewBox 460.8 × 345.6, поля осей и 5% запас,
расширение постоянных осей). Нативные рамка, подписи делений и шрифт
**не являются точной копией Matplotlib**; не обещается совпадение XML,
локатора делений или пикселей. SVG создаётся только при savefig, строго
`out.svg` в текущем рабочем каталоге, эксклюзивно: существующее имя,
ссылка или каталог отклоняются. Ошибка записи после создания может
оставить неполный новый файл; прежние файлы никогда не перезаписываются.
Никаких произвольных путей, форматов, объектов figure/axes/Line2D,
дополнительных линий, параметров стилей, GUI, matplotlibrc, внешних
шрифтов/ресурсов в Rust или прочих API. Незнакомый синтаксис отклоняется
при переводе, динамические ограничения и I/O — с координатами при запуске.
Проверено по действительной установленной Matplotlib 3.10.8 и CPython
3.12.16 (default rcParams, Agg/SVG, геометрия полилинии с допуском 0.0001
SVG pt, Linux x86_64). Windows не проверен. Не требуется Matplotlib при
переводе или исполнении Rust. Для отдельной сверки нужен установленный
эталон Matplotlib 3.10.8: `python3 tests/matplotlib_conformance.py`.

## random: первый результат детерминированного генератора

```python
import random as R
from random import Random as New

seed: int = 42
print(R.Random(seed).random())
print(New(4294967296).random())
```

Только непосредственный вызов `Random(seed).random()` с ровно одним
позиционным вычисляемым целым `seed` в диапазоне 0…i128::MAX (не bool) и
нулём аргументов метода. Каждый вызов создаёт новое начальное состояние
MT19937: 32-битные слова целого в порядке от младшего к старшему, точная
инициализация и первые два выходных слова, 53-битный результат f64 в
[0, 1). Аргумент вычисляется ровно один раз; отрицательное значение
даёт диагностическую ошибку подмножества с координатами (не поведение
полного CPython, где отрицательный целый seed разрешён). Литералы вне
i128 и остальные типы, аргументы и API отклоняются при переводе.
Нет хранения генератора/метода, глобального random.random(), повторных
выборок из состояния, seed()/getstate(), SystemRandom, чтения энтропии,
времени или файлов. Не использовать для криптографии и иных задач
безопасности. Сверено с CPython 3.12.16 и Rust на Linux x86_64; Windows
не проверен. Алгоритм сопоставлен с исходником [CPython 3.12.16](https://github.com/python/cpython/blob/v3.12.16/Modules/_randommodule.c);
уведомление авторов MT19937 и условия BSD-3-Clause находятся в
[native/random.rs](native/random.rs) и включаются в генерируемый Rust;
при распространении бинарников необходимо приложить это уведомление.

Проверка: `python3 tests/random_conformance.py` (debug/-O).

## locale: поля фиксированной C-локали

```python
import locale as L
from locale import localeconv as conv

print(L.localeconv()["decimal_point"])
print(conv()["frac_digits"])
print(conv()["grouping"])
```

Только непосредственная индексация нулевого вызова `localeconv()` строго
литеральным строковым ключом. Все 18 полей фиксированной C-локали:
`decimal_point` = "."; `thousands_sep`, `int_curr_symbol`,
`currency_symbol`, `mon_decimal_point`, `mon_thousands_sep`,
`positive_sign`, `negative_sign` = ""; `int_frac_digits`,
`frac_digits`, `p_cs_precedes`, `p_sep_by_space`, `n_cs_precedes`,
`n_sep_by_space`, `p_sign_posn`, `n_sign_posn` = 127 (знаковый i128,
CHAR_MAX в проверенном Linux x86_64); `grouping` и `mon_grouping`
возвращают каждый раз новый пустой list[int]. Отдельные извлечённые
значения можно сохранять и использовать в рамках поддерживаемых типов.
Сам словарь, его хранение, методы, динамические/неизвестные ключи,
аргументы, setlocale, чтение реальной системной локали/среды, файлы и
прочие API не поддерживаются; отказ на этапе перевода. Значения не
меняются под действием переменных окружения Rust-процесса.
Сверено с CPython 3.12.16 при LC_ALL=C и CHAR_MAX=127, Linux x86_64;
Windows и другие локали не проверены и не предполагаются.
Проверка: `python3 tests/locale_conformance.py` (debug/-O).

## gettext: NullTranslations без каталогов

```python
import gettext as gt
from gettext import NullTranslations as N

print(gt.NullTranslations().gettext("Привет"))
print(N().ngettext("one file", "many files", 1))
print(N().ngettext("one file", "many files", 0))
```

Поддерживается только непосредственный вызов двух методов временного
`NullTranslations()` без аргументов. `gettext(str)` возвращает сообщение,
`ngettext(str, str, int)` выбирает первую форму при n == 1, иначе вторую.
Все аргументы позиционные, строки обычные UTF-8, число — знаковый i128
(не bool и не float); выражения вычисляются один раз слева направо,
включая невыбранную форму. Нет хранения экземпляра/метода, аргументов
конструктора, fallback, .mo-каталогов, чтения файлов/переменных среды,
локалей, установки глобальных переводов и других API gettext.
Проверено Linux x86_64 с CPython 3.12.16 и Rust 1.96; Windows не проверен.
Проверка: `python3 tests/gettext_conformance.py` (debug/-O).

## platform: имя целевой ОС

```python
import platform as p
from platform import system

print(p.system())  # Linux на проверенной Linux-сборке
name: str = system()
print("OS: " + name)
```

Только `system()` без аргументов; возвращается обычная строка.
Имя выбирается в скомпилированной Rust-программе из константы
`std::env::consts::OS` целевой платформы, а не из ОС Python-переводчика.
Сопоставление linux → Linux, windows → Windows, macos → Darwin.
На иных целевых ОС вызов явно завершается диагностикой с координатой;
Android, BSD и другие платформы не включены. Контракт предполагает
обычную среду исполнения, соответствующую целевой платформе, не эмуляцию
чужой ОС или подмену системных сведений. Не вызываются uname, внешние программы
или системные функции, не читаются переменные среды/имя компьютера/файлы.
Нет иных API platform, модификации модуля или хранения функций.

Linux x86_64 проверен с CPython 3.12.16 и Rust 1.96; отображения Windows/macOS
проверены только как значения чистой функции в Linux, а не запусками на этих ОС.
Проверка: `python3 tests/platform_conformance.py` (debug/-O).

## socket: преобразование IPv4

```python
import socket
from socket import inet_ntoa

x = socket.inet_aton("192.0.2.255")
print(x, len(x), x[0])  # b'\xc0\x00\x02\xff' 4 192
print(inet_ntoa(x))     # 192.0.2.255
```

Один позиционный аргумент: строка для inet_aton, bytes для inet_ntoa.
Нативное преобразование строгого десятичного IPv4 (ровно четыре ASCII-октета
0..255 без ведущих нулей, кроме 0) в четыре байта сетевого порядка и обратно.
Ошибочная форма строки или число байтов не равное четырём завершают исполнение
с диагностикой OSError и координатой вызова. Встроенный NUL выявляется как
ValueError. Допустимые в некоторых системных inet_aton исторические короткие,
восьмеричные, шестнадцатеричные записи и пробельные хвосты намеренно исключены.
Ни сетевых соединений, ни DNS, ни системных функций сокетов, ни других API.

Проверка: `python3 tests/socket_conformance.py` (CPython 3.12.16 и Rust debug/-O).

## concurrent.futures: завершённый Future

```python
import concurrent.futures as F
from concurrent.futures import Future

f = F.Future()
alias = f
print(f.set_result(42))  # None
print(alias.result())   # 42
print(alias is f)       # True
f = Future()
f.set_result(-3)
print(alias.result(), f.result())  # 42 -3
```

Нативная однопоточная ячейка `Rc<Cell<Option<i128>>>`, без Python runtime.
Конструктор без аргументов, `set_result` принимает один позиционный int/i128
(не bool) и возвращает None без сохранения None, `result()` читает завершённый
результат. Алиасы разделяют состояние, поддерживаются bool объекта и
is/is not/==/!= только между Future. Повторный set_result завершает программу с
диагностикой `concurrent.futures.InvalidStateError: FINISHED` и координатами
в исходнике (без зависимого от адреса repr). На незавершённом Future result()
явно отклоняется во время исполнения вместо блокирующего ожидания.
Допустимы `import concurrent.futures`, импорт с псевдонимом,
`from concurrent import futures` и `from concurrent.futures import Future`.
Нет ожидания, потоков, процессов, executor, отмены, timeout, форматирования,
порядковых сравнений и других методов. Это не реализация многозадачности.

Проверка: `python3 tests/concurrent_conformance.py` (CPython 3.12.16, Rust debug и -O).

## asyncio: запуск одной корутины

```python
import asyncio as A
from asyncio import sleep as pause

async def work(n: int) -> int:
    print("start", n)
    await pause(0)
    return n + 1

print(A.run(work(7)))  # start 7, затем 8
```

Объявления `async def` размещаются на верхнем уровне после явного импорта asyncio,
до исполняемого кода. Обычные существующие типы аргументов и возврата (скаляры,
bytes, None только для возврата), обязательные позиционные параметры и
поддерживаемые синхронные инструкции. `run(имя_корутины(аргументы))` допустим
только в выражениях верхнего уровня; аргументы вычисляются один раз по порядку
до запуска. Последовательные независимые запуски допустимы. Внутри корутины
`await sleep(0)` принимает только позиционный целочисленный литерал 0 и
возвращает None (как и в остальном компиляторе, None нельзя хранить в переменной).
Используется реальный Rust Future с однократным Pending и пробуждением,
без Python runtime. Только одна задача; сохранённые корутины, произвольный await,
вложенный run, задачи, отмена, реальное ожидание, таймеры, многозадачность,
доступ к циклу, async for/with и прочие API не поддерживаются.
Проверка: `python3 tests/asyncio_conformance.py` (CPython 3.12.16; Rust debug и -O).

## threading: флаг Event в одном потоке

~~~python
from threading import Event
flag = Event()
alias = flag
print(flag.is_set())      # False
alias.set()
print(flag.is_set())      # True
print(flag is alias)      # True
flag.clear()
print(alias.is_set())     # False
~~~

Нативный Rust `Rc<Cell<bool>>`, только однопоточное состояние, без Python runtime.
Конструктор `Event()` и методы `set()`, `clear()`, `is_set()` не принимают аргументы.
Начальное состояние False; set/clear возвращают None (можно вывести, нельзя сохранить
в переменной); is_set возвращает bool. Алиасы разделяют флаг, новые объекты
независимы. Сам объект всегда истинен. `is`, `is not`, `==`, `!=` между
двумя Event сравнивают идентичность, а не значения флага. Сохраняется порядок
вычисления, получатель метода вычисляется один раз. Форматирование объекта,
сравнение с другими типами, порядок, произвольные атрибуты, ссылки на методы,
wait/timeout, потоки, блокировки, синхронизация, GIL, перехват исключений и
прочие API threading не поддерживаются. Это не реализация многопоточности.

Проверка CPython 3.12.16 и скомпилированного Rust debug/-O:
`python3 tests/threading_conformance.py`.

## queue: ограниченная очередь FIFO

~~~python
from queue import SimpleQueue
q = SimpleQueue()
alias = q
print(q.empty())            # True
q.put(42)
alias.put(-7)
print(q.get_nowait())       # 42
print(alias.get_nowait())   # -7
print(q.empty())            # True
~~~

Нативный Rust `Rc<RefCell<VecDeque<i128>>>`, без Python runtime. Ровно
`SimpleQueue()` без аргументов, `put(int)` с одним позиционным
аргументом (возвращает None; можно вывести через print, но нельзя
сохранить в переменную), `get_nowait()` (извлекает int) и `empty()`
(bool). Допускаются алиасы модуля и класса; алиасы объекта разделяют один FIFO,
новые объекты независимы, присваивание другого объекта не меняет старый.
Размер не более 4096 одновременно ожидающих элементов; освобождённые позиции
можно заполнять снова. Только знаковые i128 (без bool/float/str/контейнеров).
Порядок вычисления выражений сохраняется. Сам объект истинен даже при пустом
FIFO, но его форматирование и сравнения не поддерживаются.
Пустой get_nowait завершает программу с диагностикой `queue.Empty` и
координатами вызова; превышение 4096 даёт явную ошибку границы подмножества.
Вызовы put с block/timeout, get, put_nowait, qsize, другие классы, перехват
исключений или любые прочие API не реализованы. Нет потоков, ожидания,
синхронизации, pickle и претензий на полную совместимость CPython.

Проверка CPython 3.12.16 и скомпилированного Rust, включая алиасы, переиспользование
ёмкости, граничные i128, порядок эффектов и диагностику:
`python3 tests/queue_conformance.py`.

## weakref: слабые ссылки на массив байтов

~~~python
from array import array
from weakref import ref

a = array('B')
a.append(42)
alias = a
r = ref(a)
hold = r()
del a
del alias
print(r() is hold, bool(r()))  # True True
del hold
print(r() is None, bool(r()), bool(r))  # True False True
~~~

Поддерживается только один позиционный аргумент ref: уже поддерживаемый
array('B'), включая временный массив. Ссылка сама не владеет массивом:
Rust Rc/Weak разделяют тот же объект с обычными массивами. Вызов
сохранённой ссылки без аргументов (или непосредственный ref(массив)())
возвращает сильный опциональный дескриптор; он хранится и копируется
по алиасам, поэтому живой результат продлевает срок жизни массива.
Поддерживаются проверка bool/условия (сама ссылка всегда истинна,
результат истинен только для непустого живого массива), одиночные is /
is not между результатом и массивом, None или другим результатом.
Обычное присваивание одного статического типа сохраняет или заменяет
дескриптор; при импорте weakref доступен del одной ранее объявленной
переменной массива, ссылки или результата. После последней сильной ссылки
результат вызова равен None; не обещается поведение циклического GC.
Не поддерживаются другие типы ссылочных объектов, callback, proxy,
хеширование, сравнение самих weakref, цепочки сравнений результата,
форматирование, методы/len опционального массива, смена статического
типа или другие API. Синтетические проверки сравнивают CPython 3.12.16
с Rust; Python runtime не используется.

## doctest: чтение примеров без выполнения

~~~python
from doctest import DocTestParser as Parser
for ex in Parser().get_examples("Example:\n  >>> 1 + 2\n  3\n"):
    print(ex.source, ex.want, ex.lineno, ex.indent)
~~~

Только непосредственный цикл по списку из пустого конструктора и одного
позиционного литерала: печатные ASCII-символы и LF, не более 65536 байт,
4096 строк после split и 256 приглашений >>>. Допускаются проза, пустые
строки, >>> и непосредственно следующие ... с одинаковым отступом
(пробел после приглашения или пустой остаток), затем непустой вывод с
отступом не меньше исходного. Комментарии/пустые исходники пропускаются,
строки source/want нормализуются по CPython 3.12.16; lineno от нуля,
indent включает общий отступ. Запрещены табуляция/CR, подстроки
doctest: и Traceback (, директивы, ожидаемые исключения, неправильный
отступ, нелитеральный ввод, хранение парсера/списка, изменение или
форматирование всего Example, другие поля/API и запуск примеров.
Парсер Rust обрабатывает текст без выполнения кода; нарушение границ
или грамматики отклоняется при трансляции.

## unittest: проверка равенства

~~~python
import unittest as U
from unittest import TestCase as T

x = 2 + 3
U.TestCase().assertEqual(x, 5)
T().assertEqual("ёж", "ёж")
T().assertEqual([1, 2], [1, 2])
print("ok")
~~~

Только отдельный вызов `TestCase().assertEqual(a, b)`: пустой конструктор,
два позиционных выражения одного типа (int/i128, str или плоский list[int]).
Аргументы вычисляются по одному разу слева направо, списки сохраняют семантику
ссылок при вычислении второго аргумента. Сравнение точное; максимум 65536
байт UTF-8 на каждую строку, 4096 элементов на каждый список. Успех ничего
не выводит. При неравенстве программа завершается с кодом 1 и диагностикой
AssertionError с координатой вызова. Для int сообщение совпадает с CPython;
для str и list[int] выводится ограниченное описание первого отличия (индекс
Unicode-символа или элемента и длины; для отличающихся элементов списка
также их значения), не полное сравнение difflib. Нет исходного traceback,
msg/именованных аргументов, произвольных типов, сохранения TestCase,
наследования, других методов, запуска набора тестов или Python runtime.

## warnings: фильтры UserWarning
~~~python
import warnings as W
from warnings import warn
def send(message: str) -> None:
    warn(message, UserWarning)
send("проверка")
send("проверка")  # подавляется при default
W.simplefilter("always")
send("проверка")
send("проверка")
~~~

Поддержаны только отдельные вызовы `simplefilter` с одним позиционным
литералом `default`, `ignore` или `always`, и `warn(str[, UserWarning])`
с динамическим строковым выражением, необязательной неподменённой встроенной
категорией UserWarning. Модуль стартует с default; повтор одного сообщения
на той же строке вызова подавляется, каждый вызов simplefilter сбрасывает
реестр, включая повтор того же фильтра. Максимум 65536 байт UTF-8 на сообщение
и 4096 записей реестра default; при превышении явная ошибка подмножества.
Нативная программа пишет в stderr имя исходного файла без пути, номер строки,
UserWarning, сообщение без изменения и LF. В отличие от CPython нет показа
текста исходной строки: самостоятельный бинарник не читает исходник.
Нет PYTHONWARNINGS/-W, других категорий или действий, stacklevel, append,
произвольных фильтров, перехвата предупреждений, сторонних hooks или Python runtime.

## traceback: форматирование простого ValueError

~~~python
import traceback
message = "ошибка"
lines = traceback.format_exception_only(ValueError(message))
print(lines, lines[0])
~~~

Поддержаны только `format_exception_only(ValueError([str]))` и прежняя форма
`format_exception_only(ValueError, ValueError([str]))`: встроенный ValueError
без аргументов либо с одним позиционным строковым выражением, без подмены имени.
Нативный неизменяемый одноэлементный список поддерживает алиасы, `print`,
`str`, `len`, `bool`, целочисленный индекс i128 (без bool), цикл по строке,
сравнение == и != с результатом того же типа. Формат строки и repr списка
соответствуют CPython 3.12.16 для Unicode scalar values. Нет мутации, срезов,
сортировки, объектов исключений, заметок, raise, обработчиков, кадров,
исходников, стеков, остальных API или Python runtime.

## dis: названия инструкций CPython

~~~python
import dis as D
from dis import opname as names
for index in range(0, 10):
    print(D.opname[index])
print(names[-1])
~~~

Поддержано только непосредственное индексирование `dis.opname[i]` либо
`names[i]` при импорте `from dis import opname as names`: одно целочисленное
выражение i128 (без bool). Нативная неизменяемая таблица CPython 3.12.16
содержит 267 строк, в том числе 127 заполнителей вида `<номер>`.
Отрицательные индексы от −267 до −1 соответствуют CPython; вне диапазона
возникает IndexError с координатой исходника. Для индекса за границей
машинного isize используется отдельная диагностика CPython.
Нельзя сохранять таблицу целиком, брать срезы, менять её или использовать
остальные API. Это только справочник названий CPython; Rust не исполняет
и не читает байткод CPython. Нет Python runtime или файлового ввода/вывода.

## keyword: ключевые и контекстные слова

~~~python
import keyword
from keyword import issoftkeyword as soft
word = "ma" + "tch"
print(keyword.iskeyword(word), soft(word))  # False True
print(keyword.iskeyword("if"), soft("if"))  # True False
~~~

Обе функции принимают ровно одно позиционное строковое выражение
(не обязательно литерал) и возвращают bool. Нативный Rust сравнивает
точное содержимое с полными таблицами CPython 3.12.16: 35 обычных
ключевых слов и 4 контекстных (`_`, `case`, `match`, `type`).
Регистр важен, пробелы не удаляются, нормализация Unicode отсутствует.
Пустые, длинные и любые представимые строки Unicode проверяются без
интерпретации как код. Импорт модулей и функций с псевдонимами допустим.
Другие типы, аргументы, `kwlist`, `softkwlist`, изменение модуля и иные
API не входят в этот адаптер. При выполнении Python не нужен.

## tokenize: токены одного присваивания

~~~python
import tokenize
from io import StringIO
for tok in tokenize.generate_tokens(StringIO("x = 0xff\r\n").readline):
    print(tok)
    print(tokenize.tok_name[tok.type], tok.string, tok.start, tok.end)
~~~

Вызов разрешён только непосредственно в заголовке `for` с простым именем
и одним позиционным аргументом `io.StringIO(литерал).readline`; импорт
модулей и функций с псевдонимами допустим. ASCII 1–4096 байт:
неотступившая строка `NAME = integer`, где NAME — ASCII-идентификатор
(лексически допустимы даже ключевые слова). Неотрицательный десятичный
токен с цифрами (включая начальные нули) или двоичный, восьмеричный,
шестнадцатеричный с префиксом; допустим одинарный подчёркиватель между
цифрами и непосредственно после префикса. До и после знака равенства и
в конце строки — пробелы или табуляция. Перевод строки: отсутствует,
LF либо CRLF. Лексический текст не вычисляется и не интерпретируется
как присваивание. При трансляции проверяется форма литерала; настоящий
Rust-лексер повторно проверяет вход и формирует пять TokenInfo:
NAME, OP, NUMBER, NEWLINE, ENDMARKER. Не вычисляет численное значение.
Координаты, строки и представление соответствуют CPython 3.12.16,
в том числе пустой текст неявного NEWLINE и точный тип EQUAL.

Поля `type`, `exact_type`, `string`, `line`, `start`, `end`
доступны для чтения. Координата выводится как пара целых и допускает
индексы-литералы 0, 1, -2, -1. `print(tok)`, `str(tok)`,
`tok_name[tok.type]`, `tok_name[tok.exact_type]` поддерживаются,
включая псевдоним импорта tok_name. Токен можно сохранить под другим
именем или после цикла. Целые токены и пары нельзя сравнивать, менять
или индексировать как гетерогенный кортеж. Другие формы, литералы,
выражения, Unicode, комментарии, отступы, многострочный текст, дробные
числа, знаки числа, произвольные читатели и хранение генератора или
StringIO не поддержаны. Без файлов, I/O и Python runtime.

## ast: неизменяемое дерево выражения

~~~python
import ast
from ast import dump, walk
tree = ast.parse("x + 1", mode="eval")
print(dump(tree))
for node in walk(tree):
    print(dump(node, include_attributes=True))
~~~

Поддерживается один позиционный ASCII-литерал длиной до 4096 байт и
обязательное именованное `mode="eval"`. Только имена, неотрицательные целые
0…2¹²⁷−1, унарные +/− и бинарные +, −, *, /, //, %, **; разрешены скобки и
обычные пробелы, комментарии и переводы строк по синтаксису CPython. До 256
узлов (включая Expression, оператор и контекст каждого употребления),
до 32 уровней дерева (корень — уровень 1). Разбор литерала выполняет
стандартный AST-парсер при трансляции, а не при запуске бинарника. Он не
вычисляет выражение: например, `ast.parse("1/0", mode="eval")` допустим.
Сгенерированный Rust строит реальные неизменяемые узлы с полями и
координатами в байтах. `dump(tree)` и необязательный литеральный
`include_attributes=True/False` формируют строку в Rust. `walk(tree)` —
только непосредственный цикл for; Rust обходит дерево в ширину, в
порядке CPython 3.12.16. Узлы можно связывать с именами, сохранять после
цикла и использовать с dump; их логическое значение истинно. Поддержаны
импорт модуля и функций с псевдонимами.

Нет динамического текста, выполнения выражений, других режимов parse,
дополнительных опций dump, непосредственного доступа к полям, изменения
дерева, сравнений узлов, прямого вывода объектов, сохранения итератора
или других API. Синтаксические ошибки и неподдержанные формы отвергаются
при трансляции до записи выходного файла. Проверено Linux x86_64 с
CPython 3.12.16 и Rust 1.96; Windows не проверена.

## inspect: строка статической сигнатуры

~~~python
import inspect
from inspect import signature
def guarded(amount: int, /, label: str) -> bool:
    return amount > 0
text = str(inspect.signature(guarded))
print(text)  # (amount: int, /, label: str) -> bool
print(str(signature(guarded)) == text)
~~~

Поддерживается только непосредственное `str(inspect.signature(f))` с
одним именем статически объявленной верхнеуровневой типизированной
функции и обычным встроенным str. Импорт модуля или функции с псевдонимом
разрешён. До 64 обязательных позиционных параметров (включая позиционные
только, обозначаемые /), имена ASCII 1–64 байт, не ключевые слова.
Аннотации — незатенённые встроенные int, float, complex, bool, str, bytes;
None допустим для возвращаемого типа. Компилятор получает метаданные из AST
без выполнения Python, Rust форматирует имя, двоеточие, разделители,
позиционный маркер и тип результата. Возвращаемая обычная строка
может храниться, объединяться с другими строками и выводиться.
Не поддерживаются объект Signature, его поля и bind, динамическая
рефлексия, псевдоним функции как объекта, декораторы, значения по
умолчанию, *args, **kwargs, именованные только параметры и прочие API.
Проверено Linux x86_64 с CPython 3.12.16 и Rust 1.96; Windows не проверена.

## contextlib: контекст без управления ресурсами

~~~python
from contextlib import nullcontext
total = 0
with nullcontext(42) as value:
    total += value
print(total, value)
with nullcontext():
    print("без ресурса")
~~~

Прямой одиночный оператор `with nullcontext([value]) [as name]` допускает
ровно один позиционный аргумент или отсутствие аргумента, с импортом
модуля либо функции и псевдонимом импорта. Аргумент вычисляется один раз,
перед входом в тело; поддерживаются значения int (i128), float, complex,
bool, str, bytes и существующий изменяемый list[int]. При наличии `as`
имя остаётся доступным в текущей области видимости после выхода, а список
сохраняет общую идентичность. Без `as` допустимы также None и ноль
аргументов. Тело выполняется один раз, с обычными ветвлениями, вложенными
контекстами, break/continue/return. Выход ничего не закрывает, не подавляет
ошибки и не меняет значение: нативный Rust реализует тождественный вход
и управление потоком. Границы исходных типов сохраняются.
Не поддерживаются `closing`, произвольный контекстный протокол,
сохранение/сравнение объекта контекста, несколько контекстов в одной
строке with, распаковка, ключевые аргументы и привязка None к имени.
Проверено на Linux x86_64 с CPython 3.12.16, Rust 1.96; Windows не проверена.

## logging: предупреждения с обработчиком stderr

Дополнительно `INFO` — обычный int 20, `LogRecord` доступен только в непосредственном вызове форматтера colorlog (см. выше).

~~~python
import logging
from logging import StreamHandler

logger = logging.getLogger('scan')
handler = StreamHandler()
logger.addHandler(handler)
logger.warning('Готово')
~~~

Только `getLogger` с одним позиционным строковым ASCII-литералом
`[A-Za-z0-9_-]{1,64}` (не `root`), и `StreamHandler()` без аргументов.
Отдельные операторы `logger.addHandler(handler)` и
`logger.warning(str_expression)` принимают ровно один позиционный аргумент.
Оба объекта можно сохранять и присваивать псевдонимам; повторный
`getLogger` того же имени разделяет реестр и список обработчиков. Повторно
добавленный тот же обработчик не дублирует запись, разные обработчики
выводят её каждый один раз. Без обработчика действует стандартный
WARNING lastResort: одна строка в stderr. Текст сообщения не форматируется
и сохраняется как есть (включая проценты, Unicode и переводы строк);
после каждой записи добавляется один перевод строки.

Ограничения: до 256 разных имён логгеров, до 256 разных добавленных
обработчиков на логгер и до 65 536 байт UTF-8 на сообщение. Границы
проверяются при выполнении; неподдерживаемые вызовы отклоняются при
переводе. Булевы проверки объектов допустимы, сравнение и форматирование
объектов не поддерживаются. Семантика свежего процесса CPython 3.12.16,
UTF-8, нормально работающий stderr; Linux x86_64 проверен, Windows нет.
Нет иерархии имён, настройки root, уровней, форматтеров, аргументов
форматирования, потоков кроме stderr, файлов, сетевых обработчиков,
изменения глобальной конфигурации процесса, Python runtime или
других API logging.

## argparse: обязательный позиционный строковый аргумент

~~~python
import argparse
parser = argparse.ArgumentParser(prog='hello')
parser.add_argument('name')
args = parser.parse_args()
print(args.name)
~~~

После перевода и сборки передайте исходное имя Python-скрипта первым
аргументом, как и для `sys.argv`: `./hello hello.py Анна`.
Поддержаны `ArgumentParser()` (имя программы — POSIX basename исходного
argv[0]) или `ArgumentParser(prog='hello')`, одна выполненная отдельным
оператором регистрация `add_argument('name')` на каждый парсер, без
параметров и пользовательских действий, затем `parse_args()` без аргументов.
Имя программы — 1–24 ASCII символа `[A-Za-z0-9._-]`; имя поля — 1–24
ASCII символа `[A-Za-z][A-Za-z0-9_]*`. Псевдонимы парсера разделяют схему;
результат Namespace неизменяем, поддержаны чтение поля, печать, str, bool,
== и != для таких результатов. Отсутствие схемы, повторная регистрация
или отсутствующее поле отвергаются явной диагностикой при выполнении.

Обрабатываются Unicode-строки и пустые значения, одинарный дефис,
отрицательные десятичные числа (включая Unicode Nd), разделитель `--`,
встроенные `-h`/`--help` (включая краткие формы), лишние/пропущенные
аргументы, стандартные диагностические сообщения и коды выхода 0/2.
Формат английской справки/ошибок соответствует CPython 3.12.16 в
UTF-8 C locale при 80 колонках; иной язык/ширина не поддержаны.
Стартовый argv ограничен общей политикой sys.argv (1–4096 аргументов,
не более 1 МиБ UTF-8). Проверено Linux x86_64; Windows не проверялась.
Другие конструкторы, именованные флаги, несколько аргументов, чтение из
файлов, подкоманды, динамические типы, пользовательские действия,
parse_known_args, явный список parse_args и остальной API не поддержаны.
Никакой Python runtime, внешних библиотек или исполнения команд.

## sqlite3.connect: постоянная параметризованная проекция INTEGER

~~~python
import sqlite3
db = sqlite3.connect(':memory:')
row = db.execute('SELECT ?, ?, ?', (42, True, -9)).fetchone()
print(row)       # (42, 1, -9)
print(row[-1])   # -9
~~~

Это намеренно **не движок SQLite**. Переводчик распознаёт только литерал SQL с
`SELECT` без учёта регистра, 1–16 последовательными безымянными параметрами
`?` через запятые, пробелами/табуляцией/CR/LF до и после токенов, обязательным
пробельным разделителем после ключевого слова и необязательной завершающей
точкой с запятой; весь ASCII-запрос не более 1024 байт. Второй позиционный
аргумент — записанный непосредственно в вызове список/кортеж с соответствующим
числом выражений `int` или `bool`. Все выражения вычисляются слева направо,
`bool` становится 0/1; выход за диапазон signed i64 обнаруживается при запуске.
Непосредственный `.fetchone()` получает единственную строку без отдельного
сохранённого курсора. Соединение можно присвоить имени или псевдониму; строка
неизменяема, её можно выводить, индексировать целым (включая отрицательный
индекс), обходить, проверять длину/истинность и сравнивать с другой такой строкой.

Другие запросы, типы параметров, переменные вместо SQL или контейнера параметров,
именованные аргументы/параметры, курсоры, таблицы, операции с данными, транзакции,
другие способы открытия, файлы и SQLite runtime/FFI не поддерживаются. Адаптер не
запускает Python, ничего не открывает и не сохраняет; сгенерированный Rust-код
вычисляет те же ограниченные целочисленные проекции.

## tarfile.open: список имён USTAR из памяти

Поддержано только `open(fileobj=BytesIO(data), mode='r:')`, ровно два
именованных аргумента (в любом порядке), один позиционный bytes-аргумент
у непосредственно вложенного вызова импортированного `io.BytesIO`.
Допустимы импорт модуля и алиас функции `open` (без связывания имени
встроенной функции), связывание архива и его алиасы. Поддержано только
`getnames()`: список имён в исходном порядке, в том числе повторных имён;
печать, len/bool, индексация (включая отрицательную), сравнение с таким
же списком по ==/!= и перебор for. Изменять список нельзя.
Отдельный объект BytesIO, позиционные аргументы, другие режимы,
context manager, close, другие методы и запись не поддерживаются.

Несжатый POSIX USTAR (magic `ustar\0` и версия `00`), вход до 65536 байт
и 126 заголовков, блоки по 512 байт. Обычные файлы (typeflag 0/NUL)
и каталоги (typeflag 5, либо NUL с завершающим слешем), каталог имеет
нулевой размер. Для каталога хвостовые слеши снимаются до объединения с
префиксом и после объединения. Имя 0..100 байт, префикс 0..155 байт, печатный ASCII
с нулевым заполнением; пустое итоговое имя отклоняется. Печатный ASCII
для полей владельца, нулевые linkname и reserved, октальные числа
с допустимым пробельным/нулевым заполнением; devmajor/devminor — нули.
Контрольная сумма заголовка (байты checksum считаются пробелами), размеры,
паддинг содержимого и два нулевых завершающих блока с только нулевым
продолжением строго проверяются. Весь архив проверяется при open, а не
лениво; проверки могут быть строже CPython 3.12.16. Без GNU/PAX, ссылок,
специальных файлов, двоичных чисел, сжатия, обрезанных записей и
конкатенации. Имена — только строки, извлечение и доступ к путям даже
при имени, похожем на путь, не выполняются. Нет FFI, сети и Python runtime.

## zipfile.ZipFile: чтение ZIP32 из памяти

Прямой конструктор `ZipFile(BytesIO(data))` требует ровно один позиционный
вызов импортированного `io.BytesIO` с одним позиционным bytes-выражением.
Архив можно сохранить в переменную и делать алиасы; поддержаны
`namelist()` и `read(name)` с одним позиционным строковым выражением.
Список имён можно печатать, индексировать (включая отрицательный индекс),
проверять через len/bool, сравнивать с другим таким списком по ==/!= и
перебирать в for; менять его нельзя. Результат read — неизменяемые bytes.
Внешний изменяемый/общий объект BytesIO, режимы, context manager, close,
другие методы, запись и распаковка на диск не входят в подмножество.

Один ZIP32 без префикса, хвоста, пропусков или перекрытия локальных
записей; один диск, до 65536 байт входа, до 256 записей с уникальными
печатными ASCII-именами длиной 1..1024 байт (в том числе с UTF-8-флагом,
если имя всё равно ASCII). Только методы stored/deflate, версия
извлечения не выше 20; допускаются флаг UTF-8 и флаги опций deflate.
ZIP64, дополнительные поля, комментарии, дескрипторы данных, шифрование,
другие методы и не-ASCII имена отклоняются. Центральный каталог и
локальные заголовки согласуются; namelist сохраняет порядок центрального
каталога. read проверяет размер и CRC32 содержимого, не более 4194304
байт на одну запись; deflate проверяет точный конец потока. namelist не
распаковывает содержимое. Не поддерживается извлечение даже тогда,
когда имя выглядит как путь. Проверки подмножества могут быть строже
CPython 3.12.16. Ошибки отсутствующего имени и повреждения диагностируются
без записи файлов, сети или Python runtime.

## lzma.decompress: один поток XZ в памяти

Поддержано `lzma.decompress(data)` (один позиционный аргумент bytes), включая
`import lzma as L` и `from lzma import decompress as D`. Результат — неизменяемые
bytes. Реализация на Rust без Python, зависимостей, FFI или доступа к файлам.
Ровно один поток XZ с единственным фильтром LZMA2; до 4096 блоков и 65536
LZMA2-чанков. Вход не больше 4300000 байт, выход не больше 4194304 байт;
размер заявленного словаря не используется для выделения памяти.

Проверяются заголовки и их CRC32, канонические VLI, размеры блоков,
нулевое дополнение, индекс, CRC32 индекса, флаги и обратный размер footer.
Поддержаны сжатые (range decoder, литералы, совпадения/повторы, сбросы
словаря/модели/свойств) и несжатые чанки LZMA2, свойства lc+lp <= 4.
Проверяются CRC32/CRC64 блоков, если задан соответствующий Check; Check NONE
не проверяет содержимое, но заголовки/индекс/footer по-прежнему проверяются.

Не поддержаны Check SHA256, цепочки фильтров (Delta/BCJ), форматы RAW/ALONE,
конкатенация потоков, даже нулевой хвост, дополнительные аргументы, другие
API lzma (включая compress, LZMAFile, LZMADecompressor) и файловый ввод/вывод.
Диагностики подмножества. Спецификация [XZ 1.2.1](https://tukaani.org/xz/xz-file-format.txt).
Проверено на CPython 3.12.16 и Rust 1.96 на Linux; Windows не проверялась.

## bz2.decompress: один поток в памяти

Поддержано `bz2.decompress(data)` (один позиционный аргумент bytes), включая
`import bz2 as B` и `from bz2 import decompress as D`. Результат — неизменяемые
bytes. Реализация на Rust без Python, зависимостей, FFI или доступа к файлам.
Принимается ровно один поток BZh1–9 (блоки 100000–900000 байт), до 4096
непустых обычных блоков; допустим пустой поток без блоков. Вход не больше
4300000 байт, выход не больше 4194304 байт; ограничения проверяются до
расширения буферов.

Проверяются заголовок, маркеры, алфавит, селекторы и длины кодов Хаффмана;
декодируются MTF, RLE, обратное преобразование Барроуза — Уилера и CRC
каждого блока и всего потока. Отклоняются повреждения, обрезанные данные,
неиспользованные селекторы, переполненные деревья Хаффмана (даже неиспользованные),
исторические рандомизированные блоки, ненулевые биты дополнения и любые дополнительные байты после потока. В отличие от
CPython, конкатенация потоков и пустой вход не поддержаны. Другие API bz2
(включая compress, BZ2Decompressor, BZ2File), файлы и дополнительные
аргументы не поддержаны. Диагностики подмножества.
Проверено на CPython 3.12.16 и Rust 1.96 на Linux; Windows не проверялась.

## zlib.compress / zlib.decompress: один поток в памяти

Поддержаны `zlib.compress(data)` и `zlib.decompress(data)` с **одним
позиционным аргументом bytes**, также алиасы import и from-import. Результат —
неизменяемые bytes. Нативный Rust без Python, зависимостей, FFI или доступа к
файлам. Формат RFC 1950 (zlib) поверх RFC 1951 (DEFLATE), не gzip и не raw DEFLATE.

Кодировщик формирует детерминированные корректные **несжатые DEFLATE-блоки**
размером до 65535 байт, заголовок 32 КиБ (0x78, 0x01) и Adler32.
`zlib.decompress` в CPython читает этот результат; побайтовое совпадение
с результатом компрессора CPython и уменьшение размера не обещаются.
Максимум 4194304 байт исходных данных; даже максимум кодируется в пределах
лимита декодировщика. Пустая последовательность кодируется корректным потоком.

Декодировщик принимает ровно один поток, проверяет CM=8, CINFO=7 (окно 32 КиБ,
как при настройках по умолчанию), FCHECK, отсутствие FDICT и Adler32. Общий
проверенный DEFLATE-декодировщик поддерживает stored/fixed/dynamic-блоки,
проверяет деревья, длины и обратные ссылки, ограничивает распаковку до каждого
расширения буфера. Вход не больше 4198400 байт, выход не больше 4194304 байт.
Пустой вход, обрезанные/повреждённые данные и лишние байты, словари,
заголовки с меньшим окном и другие параметры отклоняются. В отличие от
CPython, хвост потока не игнорируется. Другие API zlib, значения уровня
сжатия, wbits, bufsize, именованные аргументы и потоки файлов не поддержаны.
Диагностики подмножества, не точное воспроизведение всех исключений CPython.
Проверено на CPython 3.12.16 и Rust 1.96 на Linux; Windows не проверялась.

## gzip.decompress: один участок в памяти

Поддержано `gzip.decompress(data)` (один позиционный аргумент типа bytes), включая
`import gzip as G` и `from gzip import decompress as D`. Результат — неизменяемые
bytes. Реализация на Rust без Python, зависимостей, FFI и файлов; используется
RFC 1951 (DEFLATE) и RFC 1952 (gzip). Поддержаны несжатые блоки и блоки с
фиксированными и динамическими деревьями Хаффмана, перекрывающиеся обратные ссылки.
Сжатый ввод не больше 1048576 байт, распакованный выход не больше 4194304 байт;
лимит проверяется до каждого расширения выходного буфера.

Принимается ровно один gzip-участок с методом DEFLATE, в том числе пустой
распакованный результат. Заголовок проверяется: зарезервированные флаги
запрещены, FEXTRA пропускается по объявленной длине, FNAME и FCOMMENT должны
завершаться NUL, FHCRC (если есть) сверяется с младшими 16 бит CRC32
заголовка. Проверяются CRC32 данных и ISIZE, длина несжатых блоков,
деревья Хаффмана, границы ссылок и окончание потока. Допускаются неиспользованные
биты последнего байта DEFLATE, но не дополнительные байты после участка,
включая нулевое дополнение или следующий gzip-участок.

Это строгая ограниченная часть API, а не все допустимые для CPython случаи:
пустой **вход**, конкатенация участков, хвостовые байты и повреждённые заголовки
отклоняются; диагностические сообщения не воспроизводят все исключения CPython
дословно. Другие операции gzip, открытие файлов, запись и именованные аргументы
не поддержаны. Не происходит распаковки в момент трансляции; вызовы выполняются
только в сгенерированной программе. Проверка с CPython 3.12.16, Rust 1.96 на Linux;
Windows не проверялась.

## shutil.copyfile: новый локальный файл

~~~python
from shutil import copyfile
print(copyfile("source.bin", "new-copy.bin"))
~~~

Только два позиционных выражения типа str; результат — исходная строка dst.
Оба имени должны быть непустыми Unicode-скалярами, не более 255 байт UTF-8,
без NUL, '/', '.' или '..' как имени. Рабочий каталог при запуске нативной
программы — заранее выделенный владельцем приватный каталог с правами ровно
0700 и текущим эффективным UID. Запускайте только в таком каталоге с явно
разрешёнными для чтения и записи файлами. Источник — обычный файл без
символических ссылок, максимум 16777216 байт включительно; его содержимое
считывается в ограниченный буфер до создания назначения. Существующее
назначение никогда не перезаписывается: то же имя или жёсткая ссылка на
источник отклоняются с SameFileError, прочие существующие записи —
FileExistsError. Символические ссылки, FIFO, устройства, каталоги как
источник, вложенные пути, режимы follow_symlinks, именованные аргументы,
другие API shutil и метаданные исходника (права, даты) не поддержаны.

Linux x86_64: операции привязаны к дескриптору приватного рабочего каталога,
источник проверяется без открытия для ввода-вывода и затем открывается через
его дескриптор в /proc/self/fd (требуется обычный procfs). Новый файл
создаётся исключительно O_EXCL с правами 0600, umask должен разрешать
владельцу чтение и запись. Проверяются inode, устройство, права и размер.
При ошибке после создания новый неполный файл может остаться; ничего не
удаляется автоматически. Одновременное изменение каталога/файлов процессами
того же владельца и аварийное завершение вне контракта; не используйте
общие каталоги. Ошибки границ и запрещённых операций — явные диагностики
подмножества, не точное воспроизведение всех исключений CPython. Импорт и
трансляция не выполняют копирование. Побайтовая сверка с CPython 3.12.16,
Linux x86_64; другие платформы не поддерживаются.

## Проверка

~~~bash
python3 tests/smoke.py --extended --probes
python3 tests/smoke_adapters.py
python3 roadmap/check_inventory.py
python3 tests/difflib_conformance.py  # независимый эталон: CPython 3.12.16
python3 tests/pprint_conformance.py   # построчная и побайтовая сверка с CPython 3.12.16
python3 tools/generate_stringprep_a1.py --check  # проверка зафиксированных диапазонов
python3 tests/stringprep_a1_conformance.py       # все 1 112 064 скалярных значения, debug и -O
python3 tests/base64_conformance.py              # байты, результат и точные ошибки: CPython 3.12.16
python3 tests/binascii_conformance.py            # hex: результат и точные ошибки, debug и -O
python3 tests/struct_conformance.py              # форматы целых: оба порядка байтов, границы и диагностика
python3 tests/array_conformance.py               # пары байтов, снимки, общие ссылки и границы C long
python3 tests/codecs_conformance.py              # все Unicode-скаляры и ошибки UTF-8, debug и -O
python3 tests/re_conformance.py                  # совпадение целой строки, debug и -O
python3 tests/tomllib_conformance.py             # литералы, скаляры, таблицы и конфликты; debug и -O
python3 tests/html_conformance.py                # точное экранирование строк; debug и -O
python3 tests/xml_conformance.py                 # простой XML, первый прямой ребёнок и границы; debug и -O
python3 tests/email_datetime_conformance.py      # формат даты UTC, календарь и ошибки; debug и -O
python3 tests/urllib_quote_conformance.py        # ASCII, Unicode и safe; debug и -O
python3 tests/http_status_conformance.py         # 62 кода/фразы и неверные коды; debug и -O
python3 tests/date_conformance.py                # границы дат, 400-летний цикл и ошибки; debug и -O
python3 tests/calendar_conformance.py            # високосность, monthrange, 400-летние циклы и ошибки; debug и -O
python3 tests/time_gmtime_conformance.py          # метки UTC, точный struct_time и границы; debug и -O
python3 tests/zoneinfo_utc_conformance.py         # нулевое смещение UTC и валидация datetime; debug и -O
python3 tests/uuid_hex_conformance.py            # разбор ASCII UUID, точный hex и диагностика; debug и -O
python3 tests/ipaddress_v4_conformance.py        # ASCII IPv4, точная строка и диагностика; debug и -O
python3 tests/pathlib_posix_conformance.py       # лексические POSIX-пути, точный кортеж и ошибки; debug и -O
python3 tests/posixpath_conformance.py           # соединение и basename, Unicode, пустые строки и слеши; debug и -O
python3 tests/ntpath_conformance.py             # Windows splitdrive, basename, UNC, Unicode; debug и -O
python3 tests/graphlib_conformance.py           # граф, порядок, CycleError; debug и -O
python3 tests/colorsys_conformance.py           # RGB->HSV, IEEE 754, границы; debug и -O
python3 tests/io_bytesio_conformance.py         # буфер, курсор, границы и диагностика; debug и -O
python3 tests/os_conformance.py                  # изолированные cwd/env, значения и диагностика; debug и -O
python3 tests/sys_argv_conformance.py             # аргументы, границы и диагностика; debug и -O
python3 tests/decorator_conformance.py --reference /path/to/decorator-5.3.2-py3-none-any.whl
python3 tests/tqdm_conformance.py --reference /path/to/tqdm-4.70.2-py3-none-any.whl
python3 tests/wrapt_conformance.py --reference /path/to/wrapt-2.5.2-py3-none-any.whl
python3 tests/structlog_conformance.py --reference /path/to/structlog-26.1.0-py3-none-any.whl
python3 tests/loguru_conformance.py --reference /path/to/loguru-0.8.0-py3-none-any.whl
python3 tests/colorlog_conformance.py --reference /path/to/colorlog-6.12.0-py3-none-any.whl
python3 tests/typer_conformance.py --reference-dir /path/to/pinned/official/wheels
python3 tests/click_conformance.py --reference /path/to/click-8.5.1-py3-none-any.whl
python3 tests/rich_conformance.py --reference-dir /path/to/pinned-wheels
python3 tests/termcolor_conformance.py --reference /path/to/termcolor-3.4.0-py3-none-any.whl
python3 tests/colorama_conformance.py --reference /path/to/colorama-0.4.6-py2.py3-none-any.whl
python3 tests/tabulate_conformance.py --reference /path/to/tabulate-0.10.0-py3-none-any.whl
python3 tests/babel_conformance.py --reference /path/to/babel-2.19.0-py3-none-any.whl
python3 tests/humanize_conformance.py --reference /path/to/humanize-4.17.0-py3-none-any.whl
python3 tests/inflection_conformance.py --reference /path/to/inflection-0.6.1-py3-none-any.whl
python3 tests/inflect_conformance.py --reference-dir /path/to/verified-wheels
python3 tests/slugify_conformance.py --reference /path/to/python_slugify-9.2.1-py3-none-any.whl --dependency /path/to/text_unidecode-1.3-py2.py3-none-any.whl
python3 tests/text_unidecode_conformance.py --reference /path/to/text_unidecode-1.3-py2.py3-none-any.whl
python3 tests/unidecode_conformance.py --reference /path/to/Unidecode-1.4.0-py3-none-any.whl
python3 tests/wcwidth_conformance.py --reference /path/to/wcwidth-0.9.6-py3-none-any.whl
python3 tests/emoji_conformance.py --reference /path/to/emoji-2.16.0-py3-none-any.whl
python3 tests/chardet_conformance.py --reference /path/to/chardet-7.7.0-py3-none-any.whl
python3 tests/charset_normalizer_conformance.py
python3 tests/idna_conformance.py --reference /path/to/idna-3.22-py3-none-any.whl
python3 tests/yarl_conformance.py
python3 tests/multidict_conformance.py --reference-wheel /path/to/multidict-7.3.0-py3-none-any.whl
python3 tests/frozendict_conformance.py --reference-wheel /path/to/frozendict-2.5.1-py3-none-any.whl
python3 tests/immutables_conformance.py --reference-wheel /path/to/immutables-0.21-cp312-cp312-manylinux_2_5_x86_64.manylinux1_x86_64.manylinux_2_17_x86_64.manylinux2014_x86_64.whl
python3 tests/bidict_conformance.py --reference-wheel /path/to/bidict-0.24.1-py3-none-any.whl
python3 tests/frozenlist_conformance.py --reference-wheel /path/to/frozenlist-1.8.0-py3-none-any.whl
python3 tests/sortedcontainers_conformance.py --reference-wheel /path/to/sortedcontainers-2.4.0-py2.py3-none-any.whl
python3 tests/cachetools_conformance.py --reference-wheel /path/to/cachetools-8.0.5-py3-none-any.whl
python3 tests/toolz_conformance.py --reference-wheel /path/to/toolz-1.2.0-py3-none-any.whl
python3 tests/pyrsistent_conformance.py --reference /path/to/pyrsistent-0.20.0-py3-none-any.whl
python3 tests/munch_conformance.py --reference /path/to/munch-4.0.0-py2.py3-none-any.whl
python3 tests/addict_conformance.py --reference /path/to/addict-2.4.0-py3-none-any.whl
python3 tests/pendulum_conformance.py --reference-dir /path/to/four-pinned-wheels
python3 tests/dateparser_conformance.py --reference-dir /path/to/seven-pinned-wheels
python3 tests/isodate_conformance.py --reference /path/to/isodate-0.7.2-py3-none-any.whl
python3 tests/shim_conformance.py --reference-dir /path/to/two-pinned-wheels
python3 tests/holidays_conformance.py --reference-dir /path/to/pinned-wheels
python3 tests/tzdata_conformance.py --reference /path/to/tzdata-2026.6-py2.py3-none-any.whl
python3 tests/yaml_conformance.py --reference /path/to/pyyaml-6.0.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl
python3 tests/ruamel_yaml_conformance.py --reference /path/to/ruamel_yaml-0.19.1-py3-none-any.whl
python3 tests/orjson_conformance.py --reference /path/to/orjson-3.13.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
python3 tests/msgspec_conformance.py --reference /path/to/msgspec-0.23.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl
python3 tests/tomli_w_conformance.py --reference /path/to/tomli_w-1.2.0-py3-none-any.whl
python3 tests/toml_conformance.py --reference /path/to/toml-0.10.2-py2.py3-none-any.whl
python3 tests/tomli_conformance.py --reference /path/to/tomli-2.5.0-py3-none-any.whl
python3 tests/simplejson_conformance.py --reference /path/to/simplejson-4.3.0-py3-none-any.whl
python3 tests/jsonpointer_conformance.py --reference /path/to/jsonpointer-3.12-py3-none-any.whl
python3 tests/fastjsonschema_conformance.py --reference /path/to/fastjsonschema-2.22.3-py3-none-any.whl
python3 tests/json5_conformance.py --reference /path/to/json5-0.17.3-py3-none-any.whl
python3 tests/msgpack_conformance.py --reference /path/to/msgpack-1.2.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl
python3 tests/tomlkit_conformance.py --reference /path/to/tomlkit-0.15.3-py3-none-any.whl
python3 tests/ujson_conformance.py --reference /path/to/ujson-6.1.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
python3 tests/cbor2_conformance.py --reference /path/to/cbor2-6.3.0-cp312-cp312-manylinux_2_28_x86_64.whl
python3 tests/jsonpickle_conformance.py --reference /path/to/jsonpickle-4.1.4-py3-none-any.whl
python3 tests/jsonschema_conformance.py --reference /path/to/directory-of-six-pinned-wheels
python3 tests/referencing_conformance.py --reference-dir /path/to/pinned-wheels
python3 tests/rpds_conformance.py --reference-wheel /path/to/rpds_py-2026.9.1-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
python3 tests/jsonpatch_conformance.py --reference-dir /path/to/pinned-wheels
python3 tests/mako_conformance.py --reference /path/to/pinned-mako-wheels-directory
python3 tests/mistune_conformance.py --reference /path/to/mistune-3.4.0-py3-none-any.whl
python3 tests/tinycss2_conformance.py --reference /path/to/pinned-tinycss2-wheels-directory
python3 tests/webencodings_conformance.py --reference /path/to/webencodings-0.6.1-py3-none-any.whl
python3 tests/bs4_conformance.py --reference /path/to/pinned-beautifulsoup-wheels-directory
python3 tests/xmltodict_conformance.py --reference /path/to/xmltodict-1.1.1-py3-none-any.whl
python3 tests/jmespath_conformance.py --reference /path/to/jmespath-1.1.0-py3-none-any.whl
python3 tests/defusedxml_conformance.py --reference /path/to/defusedxml-0.7.1-py2.py3-none-any.whl
python3 tests/chess_conformance.py --reference /path/to/chess-2.0.0-py3-none-any.whl
python3 tests/striprtf_conformance.py --reference /path/to/striprtf-0.0.35-py3-none-any.whl
python3 tests/lxml_conformance.py --reference /path/to/lxml-6.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
python3 tests/soupsieve_conformance.py --reference /path/to/soupsieve-4.1.6-py3-none-any.whl  # рядом exact bs4/typing_extensions wheels
python3 tests/html5lib_conformance.py --reference /path/to/html5lib-1.1-py2.py3-none-any.whl --six /path/to/six-1.17.0-py2.py3-none-any.whl --webencodings /path/to/webencodings-0.6.1-py3-none-any.whl
python3 tests/cssselect_conformance.py --reference /path/to/cssselect-1.6.0-py3-none-any.whl
python3 tests/cssselect2_conformance.py --reference /path/to/cssselect2-0.10.1-py3-none-any.whl --tinycss2 /path/to/tinycss2-1.5.1-py3-none-any.whl --webencodings /path/to/webencodings-0.6.1-py3-none-any.whl
python3 tests/lark_conformance.py --reference /path/to/pinned-lark-wheel-directory
python3 tests/bsdiff4_conformance.py --reference /path/to/pinned-bsdiff4-wheel-directory
python3 tests/markdownify_conformance.py --reference /path/to/pinned-markdownify-wheels-directory
python3 tests/markdown_conformance.py --reference /path/to/markdown-3.11.4-py3-none-any.whl
python3 tests/markdown_it_conformance.py --reference /path/to/markdown_it_py-4.4.0-py3-none-any.whl --mdurl /path/to/mdurl-0.1.2-py3-none-any.whl
python3 tests/markupsafe_conformance.py --reference /path/to/markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl
python3 tests/jinja2_conformance.py --reference /path/to/jinja2-3.1.6-py3-none-any.whl --markupsafe /path/to/markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl
python3 tests/pygments_conformance.py --reference /path/to/pygments-2.21.0-py3-none-any.whl
python3 tests/pillow_conformance.py --reference /path/to/pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
python3 tests/docutils_conformance.py --reference /path/to/docutils-0.23.2-py3-none-any.whl
python3 tests/imageio_conformance.py --reference /path/to/imageio-2.38.2-py3-none-any.whl --pillow /path/to/pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
python3 tests/tifffile_conformance.py --reference /path/to/pinned-tifffile-numpy-wheels-directory
python3 tests/pypng_conformance.py --reference /path/to/pypng-0.20220715.0-py3-none-any.whl
python3 tests/imageio_ffmpeg_conformance.py --reference /path/to/imageio_ffmpeg-0.8.2-py3-none-manylinux_2_28_x86_64.whl
python3 tests/cairosvg_conformance.py --reference /path/to/pinned-cairosvg-wheels-directory
python3 tests/fonttools_conformance.py --reference /path/to/fonttools-4.69.1-py3-none-any.whl
python3 tests/svgwrite_conformance.py --reference /path/to/svgwrite-1.4.3-py3-none-any.whl
python3 tests/docx_conformance.py --reference /path/to/pinned-docx-wheels-directory
python3 tests/xlwt_conformance.py --reference /path/to/pinned-xlwt-wheels-directory
python3 tests/openpyxl_conformance.py --reference /path/to/pinned-openpyxl-wheels-directory
python3 tests/xlrd_conformance.py --reference /path/to/xlrd-2.0.1-py2.py3-none-any.whl
python3 tests/xlsxwriter_conformance.py --reference /path/to/pinned-xlsxwriter-wheels-directory
python3 tests/odf_conformance.py --reference /path/to/pinned-odfpy-sdist-and-defusedxml-wheel-directory
python3 tests/pptx_conformance.py --reference /path/to/pinned-pptx-wheels-directory
python3 tests/vobject_conformance.py --reference /path/to/pinned-vobject-wheels-directory
python3 tests/icalendar_conformance.py --reference /path/to/pinned-icalendar-wheels-directory
python3 tests/frontmatter_conformance.py --reference /path/to/pinned-frontmatter-wheels-directory
python3 tests/feedparser_conformance.py --reference /path/to/pinned-feedparser-wheels-directory
python3 tests/html2text_conformance.py --reference /path/to/html2text-2025.4.15-py3-none-any.whl
python3 tests/parsimonious_conformance.py --reference /path/to/pinned-parsimonious-wheels-directory
python3 tests/parsy_conformance.py --reference /path/to/parsy-2.2-py3-none-any.whl
python3 tests/pycparser_conformance.py --reference /path/to/pycparser-3.12-py3-none-any.whl
python3 tests/sqlparse_conformance.py --reference /path/to/sqlparse-0.6.1-py3-none-any.whl
python3 tests/sqlglot_conformance.py --reference /path/to/sqlglot-30.41.0-py3-none-any.whl
python3 tests/dotenv_conformance.py --reference /path/to/python_dotenv-1.2.5-py3-none-any.whl
python3 tests/numpy_conformance.py --reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/numpy-wheel
python3 tests/scipy_conformance.py --reference /path/to/scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/scipy-wheel --numpy-reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy-reference-dir /path/to/verified/extracted/numpy-wheel
python3 tests/pandas_conformance.py --reference /path/to/pandas-3.1.2-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/pandas-wheel --numpy-reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy-reference-dir /path/to/verified/extracted/numpy-wheel --dateutil-reference /path/to/python_dateutil-2.9.0.post0-py2.py3-none-any.whl --dateutil-reference-dir /path/to/verified/extracted/dateutil-wheel --six-reference /path/to/six-1.17.0-py2.py3-none-any.whl --six-reference-dir /path/to/verified/extracted/six-wheel
python3 tests/polars_conformance.py --reference /path/to/polars-2.2.0-py3-none-any.whl --reference-dir /path/to/verified/extracted/polars-wheel --runtime-reference /path/to/polars_runtime_32-2.2.0-cp311-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl --runtime-reference-dir /path/to/verified/extracted/runtime-wheel
python3 tests/pyarrow_conformance.py --reference /path/to/pyarrow-26.0.1-cp312-cp312-manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/pyarrow-wheel --numpy-reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy-reference-dir /path/to/verified/extracted/numpy-wheel
python3 tests/duckdb_conformance.py --reference /path/to/duckdb-2.0.1-cp312-abi3-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/duckdb-wheel
python3 tests/numexpr_conformance.py --reference /path/to/numexpr-2.14.2-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/numexpr-wheel --numpy-reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy-reference-dir /path/to/verified/extracted/numpy-wheel
python3 tests/bottleneck_conformance.py --reference /path/to/bottleneck-1.6.1-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl --reference-dir /path/to/verified/extracted/bottleneck-wheel --numpy-reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy-reference-dir /path/to/verified/extracted/numpy-wheel
python3 tests/numba_conformance.py --reference /path/to/numba-0.68.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/numba-wheel --llvmlite-reference /path/to/llvmlite-0.50.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --llvmlite-reference-dir /path/to/verified/extracted/llvmlite-wheel --numpy-reference /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --numpy-reference-dir /path/to/verified/extracted/numpy-wheel
python3 tests/llvmlite_conformance.py --reference /path/to/llvmlite-0.50.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --reference-dir /path/to/verified/extracted/llvmlite-wheel
python3 tests/sympy_conformance.py --reference /path/to/sympy-1.14.0-py3-none-any.whl --reference-dir /path/to/verified/extracted/sympy-wheel --mpmath-reference /path/to/mpmath-1.3.0-py3-none-any.whl --mpmath-reference-dir /path/to/verified/extracted/mpmath-wheel
python3 tests/mpmath_conformance.py --reference /path/to/mpmath-1.4.1-py3-none-any.whl --reference-dir /path/to/verified/extracted/mpmath-wheel
python3 tests/sklearn_conformance.py --wheel-dir /path/to/verified/wheels --sklearn-reference-dir /path/to/verified/sklearn --numpy-reference-dir /path/to/verified/numpy --scipy-reference-dir /path/to/verified/scipy --joblib-reference-dir /path/to/verified/joblib --threadpoolctl-reference-dir /path/to/verified/threadpoolctl --narwhals-reference-dir /path/to/verified/narwhals
python3 tests/statsmodels_conformance.py --wheel-dir /path/to/verified/wheels --statsmodels-reference-dir /path/to/verified/statsmodels --numpy-reference-dir /path/to/verified/numpy --scipy-reference-dir /path/to/verified/scipy --pandas-reference-dir /path/to/verified/pandas --patsy-reference-dir /path/to/verified/patsy --packaging-reference-dir /path/to/verified/packaging --dateutil-reference-dir /path/to/verified/dateutil --six-reference-dir /path/to/verified/six
python3 tests/skimage_conformance.py --wheel-dir /path/to/verified/wheels --skimage-reference-dir /path/to/verified/skimage --numpy-reference-dir /path/to/verified/numpy --scipy-reference-dir /path/to/verified/scipy --networkx-reference-dir /path/to/verified/networkx --lazy-loader-reference-dir /path/to/verified/lazy_loader --packaging-reference-dir /path/to/verified/packaging
python3 tests/cv2_conformance.py --wheel-dir /path/to/verified/wheels --opencv-reference-dir /path/to/verified/opencv --numpy-reference-dir /path/to/verified/numpy
python3 tests/networkx_conformance.py --wheel-dir /path/to/verified/wheels --networkx-reference-dir /path/to/verified/networkx
python3 tests/igraph_conformance.py --wheel-dir /path/to/verified/wheels --igraph-reference-dir /path/to/verified/igraph --texttable-reference-dir /path/to/verified/texttable
python3 tests/rustworkx_conformance.py --wheel-dir /path/to/verified/wheels --rustworkx-reference-dir /path/to/verified/rustworkx --numpy-reference-dir /path/to/verified/numpy
python3 tests/anytree_conformance.py --wheel-dir /path/to/verified/wheels --anytree-reference-dir /path/to/verified/anytree
python3 tests/treelib_conformance.py --wheel-dir /path/to/verified/wheels --treelib-reference-dir /path/to/verified/treelib --six-reference-dir /path/to/verified/six
python3 tests/xarray_conformance.py --wheel-dir /path/to/verified/wheels --xarray-reference-dir /path/to/verified/xarray --numpy-reference-dir /path/to/verified/numpy --pandas-reference-dir /path/to/verified/pandas --packaging-reference-dir /path/to/verified/packaging --dateutil-reference-dir /path/to/verified/dateutil --six-reference-dir /path/to/verified/six
python3 tests/einops_conformance.py --wheel-dir /path/to/verified/wheels --einops-reference-dir /path/to/verified/einops --numpy-reference-dir /path/to/verified/numpy
python3 tests/opt_einsum_conformance.py --wheel-dir /path/to/verified/wheels --opt-einsum-reference-dir /path/to/verified/opt_einsum --numpy-reference-dir /path/to/verified/numpy
python3 tests/sparse_conformance.py --wheel-dir /path/to/verified/wheels --sparse-reference-dir /path/to/verified/sparse --numpy-reference-dir /path/to/verified/numpy --numba-reference-dir /path/to/verified/numba --llvmlite-reference-dir /path/to/verified/llvmlite
python3 tests/dask_conformance.py --wheel-dir /path/to/verified/wheels --dask-reference-dir /path/to/verified/dask --click-reference-dir /path/to/verified/click --cloudpickle-reference-dir /path/to/verified/cloudpickle --fsspec-reference-dir /path/to/verified/fsspec --packaging-reference-dir /path/to/verified/packaging --partd-reference-dir /path/to/verified/partd --pyyaml-reference-dir /path/to/verified/pyyaml --toolz-reference-dir /path/to/verified/toolz --locket-reference-dir /path/to/verified/locket
python3 tests/joblib_conformance.py --wheel-dir /path/to/verified/wheels --joblib-reference-dir /path/to/verified/joblib
python3 tests/seaborn_conformance.py --wheel-dir /path/to/verified/wheels --seaborn-reference-dir /path/to/verified/merged-reference
python3 tests/plotly_conformance.py --wheel-dir /path/to/verified/wheels
python3 tests/bokeh_conformance.py --reference-dir /path/to/verified/reference --narwhals-wheel /path/to/narwhals-2.31.0-py3-none-any.whl
python3 tests/altair_conformance.py --wheel-dir /path/to/verified/wheels --altair-reference-dir /path/to/verified/merged-reference
python3 tests/contourpy_conformance.py --wheel-dir /path/to/verified/wheels
python3 tests/kiwisolver_conformance.py --reference /path/to/kiwisolver-1.4.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl --extracted /path/to/extracted-wheel
python3 tests/palettable_conformance.py --reference /path/to/palettable-3.3.3-py2.py3-none-any.whl
python3 tests/mizani_conformance.py --reference /directory/with/5/pinned/mizani/wheels
python3 tests/plotnine_conformance.py --reference /directory/with/17/pinned/plotnine/wheels --rustc /path/to/rustc
python3 tests/patsy_conformance.py --reference /directory/with/3/pinned/patsy/wheels --rustc /path/to/rustc
python3 tests/cycler_conformance.py --reference /path/to/cycler-0.12.1-py3-none-any.whl
python3 tests/pyparsing_conformance.py --reference /path/to/pyparsing-3.3.4-py3-none-any.whl
python3 tests/fpdf_conformance.py --reference /path/to/pinned-fpdf-wheels-directory
python3 tests/reportlab_conformance.py --reference /path/to/pinned-reportlab-wheels-directory
python3 tests/pypdf_conformance.py --reference /path/to/pypdf-7.4.2-py3-none-any.whl
python3 tests/drawsvg_conformance.py --reference /path/to/drawsvg-2.5.1-py3-none-any.whl
python3 tests/svgpathtools_conformance.py --reference /path/to/svgpathtools-1.8.0-py2.py3-none-any.whl --numpy /path/to/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --scipy /path/to/scipy-1.18.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --svgwrite /path/to/svgwrite-1.4.3-py3-none-any.whl
python3 tests/qrcode_conformance.py --reference /path/to/qrcode-8.3.1-py3-none-any.whl
python3 tests/segno_conformance.py --reference /path/to/segno-1.6.6-py3-none-any.whl
python3 tests/barcode_conformance.py --reference /path/to/python_barcode-0.16.1-py3-none-any.whl
python3 tests/pdfminer_conformance.py --reference /path/to/pdfminer_six-20260107-py3-none-any.whl --charset-normalizer /path/to/charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl --cryptography /path/to/cryptography-51.0.1-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl --cffi /path/to/cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl --pycparser /path/to/pycparser-3.0-py3-none-any.whl
python3 tests/pdfplumber_conformance.py --reference /path/to/pdfplumber-0.11.11-py3-none-any.whl --pypdfium2 /path/to/pypdfium2-5.15.2-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl --pillow /path/to/pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl --pdfminer-six /path/to/pdfminer_six-20260107-py3-none-any.whl --charset-normalizer /path/to/charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl --cryptography /path/to/cryptography-51.0.1-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl --cffi /path/to/cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl --pycparser /path/to/pycparser-3.0-py3-none-any.whl
python3 tests/parsedatetime_conformance.py --reference /path/to/parsedatetime-2.6-py3-none-any.whl
python3 tests/iso8601_conformance.py --reference /path/to/iso8601-2.1.0-py3-none-any.whl
python3 tests/pytz_conformance.py --reference /path/to/pytz-2026.6-py2.py3-none-any.whl
python3 tests/arrow_conformance.py --reference-dir /path/to/four-pinned-wheels
python3 tests/six_conformance.py --reference /path/to/six-1.17.0-py2.py3-none-any.whl
python3 tests/boltons_conformance.py --reference /path/to/boltons-26.2.0-py3-none-any.whl
python3 tests/more_itertools_conformance.py  # эталон more-itertools 11.2.1
python3 tests/dateutil_conformance.py         # эталон python-dateutil 4.0.0
python3 tests/platformdirs_conformance.py     # эталон platformdirs 4.16.0 (см. --reference-wheel)
python3 tests/packaging_conformance.py         # эталон packaging 26.4
python3 tests/typing_extensions_conformance.py # эталон typing-extensions 4.16.0
python3 tests/annotated_types_conformance.py    # эталон annotated-types 0.8.0
python3 tests/pydantic_conformance.py           # эталон pydantic 2.13.4, pydantic-core 2.46.4
python3 tests/cattrs_conformance.py             # эталон cattrs 26.2.1 через установленный пакет или проверенный wheel
python3 tests/attrs_conformance.py              # реальный attrs 26.1.0 нужен только для эталона
python3 tests/matplotlib_conformance.py         # реальная Matplotlib 3.10.8 нужна только для эталона
python3 tests/random_conformance.py             # первый MT19937 random(), debug и -O
python3 tests/locale_conformance.py             # фиксированные поля C-локали, debug и -O
python3 tests/gettext_conformance.py            # NullTranslations, debug и -O
python3 tests/platform_conformance.py           # имя целевой ОС, debug и -O
python3 tests/socket_conformance.py             # строгий IPv4, network byte order, debug и -O
python3 tests/concurrent_conformance.py         # Future: завершение, ошибки, debug и -O
python3 tests/asyncio_conformance.py            # одиночная корутина, run, sleep(0), debug и -O
python3 tests/threading_conformance.py          # Event, общий однопоточный флаг, debug и -O
python3 tests/queue_conformance.py              # FIFO SimpleQueue, кап 4096, debug и -O
python3 tests/weakref_conformance.py            # lifecycle Rc/Weak, alias, None, CPython 3.12.16
python3 tests/doctest_conformance.py            # лексический парсер, поля и границы, без исполнения
python3 tests/unittest_conformance.py            # сравнение int/str/list[int], границы и диагностика
python3 tests/warnings_conformance.py             # UserWarning, три фильтра, реестр
python3 tests/traceback_conformance.py            # простое исключение ValueError
python3 tests/dis_conformance.py                  # все 267 названий и индексы
python3 tests/keyword_conformance.py              # точные hard/soft таблицы и строки
python3 tests/tokenize_conformance.py             # лексер TokenInfo, имена, координаты и границы
python3 tests/ast_conformance.py                  # дерево выражения: dump, обход, координаты и границы
python3 tests/inspect_conformance.py              # статические сигнатуры: формат, границы и CPython parity
python3 tests/contextlib_conformance.py           # nullcontext: типизированный вход, область видимости, CPython parity
python3 tests/logging_conformance.py              # stderr, реестр, идентичность обработчиков, CPython parity
python3 tests/argparse_conformance.py             # CLI, помощь и ошибки, CPython parity
python3 tests/sqlite3_conformance.py              # ограниченные INTEGER-проекции, CPython parity
python3 tests/tarfile_conformance.py             # USTAR getnames, заголовки и checksum
python3 tests/zipfile_conformance.py             # ZIP32 stored/deflate, каталог, CRC
python3 tests/lzma_conformance.py                # XZ, LZMA2, CRC, границы
python3 tests/bz2_conformance.py                 # bzip2, обычные блоки, CRC, границы
python3 tests/zlib_conformance.py                # zlib roundtrip, Adler32, границы, debug и -O
python3 tests/gzip_conformance.py                # gzip в памяти: ограничения, CRC32, ISIZE, debug и -O
python3 tests/shutil_conformance.py              # синтетические файлы, без перезаписи
python3 tests/tempfile_conformance.py            # только синтетический TMPDIR, жизненный цикл и границы
python3 tests/glob_conformance.py                # синтетические каталоги, границы и диагностика; debug и -O
python3 tests/configparser_conformance.py        # данные, наследование, ошибки; debug и -O
python3 tests/shlex_conformance.py               # строки, кавычки, ошибки и вывод списка, debug и -O
python3 tests/fnmatch_conformance.py             # маски имён: результат CLI сверяется с CPython в debug и -O
python3 tests/csv_conformance.py                 # эталон CPython 3.12.16: запись, поля и ошибки чтения
python3 tests/json_conformance.py                # все скалярные символы и строки в обоих режимах ensure_ascii
~~~

Тесты сравнивают вывод CPython с выводом независимых Rust-программ, проверяют диагностику и то, что неудачное преобразование не затирает выход.


Для проверки Unicode: [официальный NormalizationTest.txt версии 15.0.0](https://www.unicode.org/Public/15.0.0/ucd/NormalizationTest.txt) передай как локальный файл. Тест собирает Rust-код и сверяет 95 370 результатов NFC без сети. Сами таблицы проверяются отдельно в CPython **3.12.16**; для обычного перевода этот шаг не нужен.

~~~bash
python3 tests/nfc_conformance.py /path/to/NormalizationTest.txt
python3 tools/generate_nfc_tables.py --check
~~~

## aiosignal: один замороженный асинхронный обработчик

Только отдельный верхнеуровневый сценарий с импортами aiosignal/asyncio. Пример:

~~~python
# Один асинхронный обработчик сигнала с локальной заморозкой и отправкой.
import asyncio
from aiosignal import Signal

async def receiver(value: int) -> None:
    print(value)
    await asyncio.sleep(0)
    print(value + 1)

signal = Signal("demo")
signal.append(receiver)
print(len(signal), signal.frozen)
signal.freeze()
print(signal.frozen)
print(asyncio.run(signal.send(7)))
~~~

Strict whole module with only aiosignal/asyncio public nonbuiltin imports, exactly one top-level plain async def receiver(one required public int argument)->None, 1..8 operations limited to print(parameter or parameter +/- bounded signed integer literal) and await asyncio.sleep(literal integer 0), at least one print; no other callback body, decorators or dynamic code. One simple public named Signal(one positional literal printable ASCII owner 0..128 bytes), exactly one append(named receiver) before freeze/send, 0..16 zero-arg freezes and 1..16 direct asyncio.run(signal.send(one bounded nonbool signed literal integer -1000000..1000000)), optional print(run(...)) reports None; print one/two projections len(signal), signal.frozen. Native actual single stored callback, frozen flag, sequential awaited Rust Future; non-frozen send raises RuntimeError, repeat freeze idempotent. No aliases, additional receivers, arbitrary callback, arbitrary send values, dynamic dispatch, list mutation, executor concurrency, network/transport/files or Python runtime.

Эталон: aiosignal 1.4.0, frozenlist 1.8.0, typing-extensions 4.16.0; точные закреплённые колёса проверяет тест tests/aiosignal_conformance.py. Windows не проверен.

## dnspython: абсолютное DNS-имя в текстовом виде

~~~python
# Только локальный разбор имени: никакие DNS-запросы не отправляются.
import dns.name
print(dns.name.from_text("Mixed.Example.").to_text())
print(dns.name.from_text(r"a\046b.\065.").to_text())
print(dns.name.from_text(".").to_text())
~~~

Strict module-scope immediate dns.name.from_text(one positional literal printable ASCII str 1..1024 bytes with explicit final unescaped dot).to_text() zero args; only explicit import dns.name (module or alias), from dns import name or from dns.name import from_text (aliases allowed). Root dot supported, no middle empty labels, decoded label 1..63 octets and total wire length including length octets and root <=255. Backslash quotes one nondigit byte or exactly three decimal digits 000..255; case preserved, default canonical escaping of special characters and nonprintable octets, ordinary str output. Native local parse/format, malformed absolute name rejected with class/message and source location. No relative/origin/IDNA/raw bytes/dynamic arguments, other methods/options/stored Name, DNS packets/queries/network/I/O or Python runtime

Эталон: dnspython 2.9.2, точное закреплённое колесо (SHA-256 af15f7d385a6ae2fb35a796fde2138004c8c42c7389090e2addc83e3b3340fd8) проверяет `tests/dns_conformance.py`. Windows не проверен.

## Werkzeug: локальный MultiDict.getlist

~~~python
from werkzeug.datastructures import MultiDict
print(MultiDict([("item", 1), ("other", 9), ("item", 3)]).getlist("item"))
print(MultiDict([("item", 7)]).getlist("missing"))
~~~

Результат: `[1, 3]` и `[]`. Нативная функция Rust выбирает все значения совпадающего ключа по порядку исходных пар и возвращает новый обычный `list[int]`.

Поддерживаются только немедленные вызовы верхнего уровня: 0..4096 литеральных пар (list/tuple), ключи Unicode UTF-8 до 256 байт (включая пустую строку), обычные signed i128 целые (не bool), один позиционный литеральный ключ getlist. Импорты: `from werkzeug.datastructures import MultiDict`, `import werkzeug.datastructures`, `import werkzeug.datastructures as D`, `from werkzeug import datastructures as D` с публичными псевдонимами. Нет сохранённого объекта MultiDict, type-конвертации, динамического ввода, мутации словаря, других методов, HTTP, файлов, сети или Python runtime. Результат — независимый свежий список, допускающий уже реализованные операции обычного списка целых.

Эталон: официальный Werkzeug 3.1.9 wheel SHA-256 `6392e50c78460ba618e5b21f08a71f59c99ce99cdc6cf6e3dd7e6ccca8754fab`; MarkupSafe 3.0.3 CPython 3.12 x86-64 wheel SHA-256 `d6dd0be5b5b189d31db7cda48b91d7e0a9795f31430b7f271219ab30f1d3ac9d`, 74 проверенных файла. Полные проверки ограниченного сценария: `tests/werkzeug_conformance.py`.

## Django: локальная ASCII-утилита slugify

~~~python
from django.utils.text import slugify
print(slugify("  Hello, World -- 2026!  ", allow_unicode=False))
print(slugify("__A_B__"))
~~~

Результат: `hello-world-2026` и `a_b`. Нативная функция Rust удаляет ASCII-символы, не относящиеся к буквам, цифрам, подчёркиванию, пробельным символам или дефису, переводит ASCII-буквы в нижний регистр, объединяет пробелы/дефисы и удаляет крайние дефисы и подчёркивания. Точно учитываются ASCII-разделители Python `\s` (включая 0x1c..0x1f).

Поддерживаются только литеральные ASCII-строки размером 0..65536 байт, без параметра allow_unicode либо с буквальным False (позиционно или keyword), верхний уровень. Поддержаны явные импорты `django.utils.text` (с публичным ASCII псевдонимом или без), `from django.utils import text`, `from django.utils.text import slugify`. Результат — обычный `str`. Нет Unicode-нормализации/транслитерации, allow_unicode=True, произвольных объектов, динамических аргументов, других API Django, ORM, HTTP-сервера, Python runtime, файлов или сети.

Эталон: официальный Django 5.2.20 wheel (ветвь документации 5.2) и зафиксированные зависимости CPython 3.12.16; SHA-256 и сравнение эталона с собранным Rust: `tests/django_conformance.py`.

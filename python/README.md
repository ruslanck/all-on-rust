# aor-python

В этой папке два инструмента: интерпретатор `aor-python` (ниже) и [переводчик Python → Rust](py2rust/), в том числе [пример переноса Telegram-бота](py2rust/TELEGRAM.md).

Интерпретатор Python для `all-on-rust`: отдельная программа на Rust, которая запускает `.py`-файлы, команды `-c`, модули `-m` и интерактивную консоль. Внутри работает VM [RustPython 0.6.0](https://github.com/RustPython/RustPython/releases/tag/0.6.0), а не установленный в системе CPython.

## Сборка и быстрый старт

Нужны Rust **1.96 или новее** и стандартный C/C++ toolchain для своей платформы. В Debian/Ubuntu также нужен пакет `libffi-dev` (сборщик должен найти `-lffi`); стандартные `gcc` и `make` входят в `build-essential`. На Windows используй MSVC и Visual Studio Build Tools с пакетом «Разработка классических приложений на C++». Для первой сборки нужен интернет: Cargo скачает зависимости. Выполняй команды из папки `python`:

```console
cargo build --release --locked
cargo run --release --locked -- -c "print(2 ** 10)"
cargo run --release --locked -- examples/hello.py
cargo run --release --locked -- -m examples.hello
cargo run --release --locked
```

Первая команда запуска через `-c` выводит `1024`, обе команды с примером выводят `{"distances": [5.0, 13.0]}`. Последняя открывает REPL; для выхода введи `exit()`.

Готовый бинарник можно запускать без Cargo: Windows `target\release\aor-python.exe`, Linux/macOS `./target/release/aor-python`. Чтобы узнать, какая VM сейчас работает:

```console
cargo run --release --locked -- -c "import sys; print(sys.implementation.name)"
```

## Что входит

`src/main.rs` подключает нативные модули и встраивает Python-часть стандартной библиотеки в бинарник (`freeze-stdlib`). Разбор Python, компиляцию в байткод, исполнение, импорт, обработку аргументов и коды возврата предоставляет RustPython. Это интеграция готового движка, не новая реализация Python с нуля. Стандартная библиотека RustPython не полностью совпадает с CPython. Нативные расширения и пакеты PyPI, рассчитанные на CPython, не гарантируются.

Поддержка TLS и SQLite выключена в базовой сборке. При необходимости эти компоненты RustPython можно запросить отдельно: `cargo build --release --locked --features tls,sqlite`; для них могут понадобиться дополнительные системные инструменты. Запускай только доверенные `.py`-файлы: интерпретатор работает с правами текущего пользователя, это не песочница.

## Проверка

Внешние проверки из `tests/smoke.py` запускаются **системным Python 3**; сами тестовые программы исполняет переданный `aor-python`. На Linux/macOS из папки `python`:

```console
python3 tests/smoke.py --expect-implementation rustpython -- ./target/release/aor-python
```

На Windows замени `python3` на `py -3`, а путь к бинарнику — на `.\target\release\aor-python.exe`.

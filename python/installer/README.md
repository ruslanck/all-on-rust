# Установщик aor-python для Windows

Бери .exe и контрольную сумму из [GitHub Releases](https://github.com/ruslanck/all-on-rust/releases). Название установщика: `aor-python-setup-<версия>-windows-x64.exe`.

- Windows 10/11 **x64**. Отдельно устанавливать Python, Rust или Cargo для запуска не нужно.
- Путь по умолчанию: `%LOCALAPPDATA%\Programs\aor-python`. Установка только для текущего пользователя, без прав администратора, изменений PATH и привязки .py.
- В меню «Пуск» будет `aor-python` для интерактивной консоли. Удалить программу можно через «Параметры → Приложения».
- Сборка не подписана Authenticode. Windows может предупредить о неизвестном издателе. Файл `SHA256SUMS.txt` помогает проверить скачивание, но не заменяет цифровую подпись.
- Это [интерпретатор RustPython](../README.md), а не Py2Rust. Совместимость с CPython ограничена.

Пример запуска скрипта в PowerShell:

~~~powershell
& "$env:LOCALAPPDATA\Programs\aor-python\aor-python.exe" .\hello.py
~~~

Проверка контрольной суммы, например для версии 0.1.0:

~~~powershell
Get-FileHash .\aor-python-setup-0.1.0-windows-x64.exe -Algorithm SHA256
~~~

Сравни поле `Hash` со строкой из `SHA256SUMS.txt` для данного .exe (регистр букв не важен).

## Локальная сборка

В Windows x64 нужны PowerShell 7, Rustup, Visual Studio Build Tools с C++/MSVC x64 и Windows SDK, [Inno Setup 6](https://jrsoftware.org/isdl.php) и CPython 3 для запуска тестового стенда. Из корня репозитория:

~~~powershell
pwsh -File .\python\installer\build.ps1 -OutDir .\dist-windows
~~~

Сценарий использует Rust 1.96.0 и неизменённый `python/Cargo.lock`. Встраивает базовую стандартную библиотеку и статически линкует MSVC runtime. Проверяет, что у PE нет импортов DLL CPython, libffi или Visual C++ runtime, затем запускает тесты. Лицензии RustPython, стандартной библиотеки Python, Rust и используемых библиотек входят в установщик. Локальная команда не устанавливает приложение и не публикует его.

## Выпуск

[Windows workflow](../../.github/workflows/python-windows-release.yml) собирает на Windows, устанавливает .exe во временную папку, повторно запускает тесты уже на установленном интерпретаторе без Python в PATH и проверяет удаление. Только после этого установщик и `SHA256SUMS.txt` могут попасть в Releases.

- Ручной запуск через **Actions → aor-python Windows installer → Run workflow** на ветке `main` создаёт тестовый артефакт без публикации.
- Для первого выпуска изменение файла workflow в `main` может создать только `python-v0.1.0`, если версия совпала и релиза ещё нет.
- Для очередного выпуска обнови версию `aor-python` в Cargo.toml и его запись в Cargo.lock. Поставь на проверенный коммит тег `python-vX.Y.Z` без других суффиксов. GitHub не переписывает старые теги и артефакты этой командой.

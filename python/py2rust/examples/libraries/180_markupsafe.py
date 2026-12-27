# markupsafe: пример поддерживаемого API Py2Rust.
# Только скалярный текст и immutable Markup, не полная гарантия HTML-безопасности.
from markupsafe import escape
# Экранируем текст, чтобы угловые скобки и & отображались как текст HTML.
print(escape('<>&'))

# Ожидаемый вывод:
# &lt;&gt;&amp;

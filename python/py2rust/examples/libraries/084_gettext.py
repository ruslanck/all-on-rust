# Py2Rust: пример 084 — gettext
# Поддерживается только показанное ограниченное подмножество API.

import gettext
# NullTranslations не использует внешние каталоги переводов.
print(gettext.NullTranslations().gettext('Hello'))
print(gettext.NullTranslations().ngettext('item', 'items', 2))

# Ожидаемый вывод:
# Hello
# items

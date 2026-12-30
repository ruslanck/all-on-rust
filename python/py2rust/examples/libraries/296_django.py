# slugify превращает ASCII-текст в удобный идентификатор.
# Нативная часть Py2Rust реализует только ASCII и allow_unicode=False.
from django.utils.text import slugify

print(slugify("  Hello, World -- 2026!  ", allow_unicode=False))
print(slugify("__A_B__"))
# Результат:
# hello-world-2026
# a_b

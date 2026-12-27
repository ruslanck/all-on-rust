# cssselect2: пример поддерживаемого API Py2Rust.
# Поддержана специфичность простых составных селекторов.
from cssselect2 import compile_selector_list
# Специфичность CSS: (число ID, классов, тегов).
print(compile_selector_list('div.note')[0].specificity)

# Ожидаемый вывод:
# (0, 1, 1)

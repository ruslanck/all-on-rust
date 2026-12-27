# Py2Rust: пример 076 — doctest
# Поддерживается только показанное ограниченное подмножество API.

from doctest import DocTestParser
# Читаем ожидаемый результат примера документации, не выполняя его.
for example in DocTestParser().get_examples('>>> 2 + 3\n5\n'):
    print(example.want)

# Ожидаемый вывод:
# 5
# 

# Py2Rust: пример 073 — traceback
# Поддерживается только показанное ограниченное подмножество API.

import traceback
# Формируем текст ValueError, не выбрасывая исключение.
print(traceback.format_exception_only(ValueError('demo')))

# Ожидаемый вывод:
# ['ValueError: demo\n']

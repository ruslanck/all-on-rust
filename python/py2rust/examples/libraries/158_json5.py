# json5: пример поддерживаемого API Py2Rust.
# Плоские литеральные JSON5-объекты.
import json5
# JSON5 позволяет комментарии, ключи без кавычек и конечную запятую.
print(json5.loads('// note\n{size:7, enabled:true,}')['size'])
print(json5.loads('{enabled:true,}')['enabled'])

# Ожидаемый вывод:
# 7
# True

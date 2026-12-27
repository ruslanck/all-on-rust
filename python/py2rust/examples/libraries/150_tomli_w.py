# tomli_w: пример поддерживаемого API Py2Rust.
# Только плоские словари поддержанных скалярных типов.
import tomli_w
# Сериализуем плоский словарь из строки, целого числа и bool в TOML.
print(tomli_w.dumps({'name':'desk','size':7,'flag':True}), end='')

# Ожидаемый вывод:
# name = "desk"
# size = 7
# flag = true

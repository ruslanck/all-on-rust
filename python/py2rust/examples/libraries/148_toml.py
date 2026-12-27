# toml: пример поддерживаемого API Py2Rust.
# Ограниченные литеральные TOML-таблицы.
import toml
# Разбираем встроенную TOML-конфигурацию.
config = toml.loads('label="desk # 1"\n[Room]\nflag=true\nsize=-12\n[empty]')
# Получаем строку, флаг и число по известным ключам.
print(config['label'], config['Room']['flag'], config['Room']['size'])

# Ожидаемый вывод:
# desk # 1 True -12

# tomli: пример поддерживаемого API Py2Rust.
# Ограниченный поднабор TOML.
import tomli
# Загружаем TOML из строки, не обращаясь к файлам.
config = tomli.loads('label="new"\n[Room]\nsize=+0\nflag=false')
# Читаем значения внутри таблицы Room.
print(config['label'], config['Room']['size'], config['Room']['flag'])

# Ожидаемый вывод:
# new 0 False

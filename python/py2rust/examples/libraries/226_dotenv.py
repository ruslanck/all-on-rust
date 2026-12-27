# dotenv: чтение переменных из синтетического .env
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: "OrderedDict({'A': 'three', 'B': 'two'})\n"

# StringIO хранит строки в памяти.
import io
# dotenv_values читает пары ключ=значение.
from dotenv import dotenv_values
# Передаём выдуманные A и B; interpolate=False отключает подстановку. Последнее A заменяет первое.
print(dotenv_values(stream=io.StringIO("A=one\nB=two\nA=three"), interpolate=False))

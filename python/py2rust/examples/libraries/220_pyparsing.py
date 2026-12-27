# pyparsing: разбор числа в текстовой строке
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '0012\n0012\n1\n'

# Word(nums) описывает последовательность цифр.
from pyparsing import Word, nums
# Читаем цифры с начала строки, игнорируя начальные пробелы.
print(Word(nums).parse_string('  0012abc')[0])
# parse_all требует разобрать весь текст; [-1] берёт последний найденный токен.
print(Word(nums).parse_string('  0012 \t\n', parse_all=True)[-1])
# Подсчитываем найденные токены.
print(len(Word(nums).parse_string('42')))

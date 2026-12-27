# click — вывод в буфер с Click
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# True

from click import echo
from io import StringIO
# StringIO — пустой текстовый буфер вместо файла или терминала.
b = StringIO()
echo('next', file=b, nl=True)
# getvalue включает перевод строки, который добавил echo.
print(b.getvalue() == 'next\n')

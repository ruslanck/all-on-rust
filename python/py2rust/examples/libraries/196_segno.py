# segno: первая строка QR-матрицы
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '[1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 1, 0, 1, 1, 1, 1, 1, 1, 1]\n'

# make_qr создаёт QR-код.
from segno import make_qr
# Фиксируем версию 1, байтовый режим и маску 0; выводим первую строку.
print(list(make_qr('Hello', version=1, error='L', mode='byte',
                   mask=0, boost_error=False, encoding='iso-8859-1').matrix[0]))

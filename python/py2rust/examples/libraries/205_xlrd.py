# xlrd: чтение A1 из встроенного BIFF2
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'Hello\n'

# xlrd читает ограниченную табличную структуру.
import xlrd
# Файл BIFF2 встроен как bytes: выбираем первый лист и ячейку (0,0).
print(xlrd.open_workbook(file_contents=b'\t\x00\x04\x00\x02\x00\x10\x00B\x00\x02\x00\xe4\x04\x04\x00\r\x00\x00\x00\x00\x00\x00\x00\x00\x05Hello\n\x00\x00\x00').sheet_by_index(0).cell_value(0, 0))

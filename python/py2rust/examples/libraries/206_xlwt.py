# xlwt: создание XLS со значением A1
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64: XLS с листом Sheet1 и числом -123456789 в A1; байты контейнера могут отличаться.

# BytesIO вместо записи на диск.
import io
# Base64 для текстового вывода файла.
import base64
# Workbook — книга XLS.
from xlwt import Workbook
# Создаём пустую книгу.
w = Workbook()
# Добавляем лист Sheet1.
sh = w.add_sheet("Sheet1")
# Записываем целое число в ячейку A1.
sh.write(0, 0, -123456789)
# Создаём буфер.
b = io.BytesIO()
# Сохраняем книгу в память.
w.save(b)
# Выводим Base64.
print(base64.b64encode(b.getvalue()).decode("ascii"))

# openpyxl: запись ячейки A1 в XLSX
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64: XLSX с листом Sheet, A1 = Привет & Café. ZIP-сжатие и метаданные могут различаться.

# BytesIO — буфер в памяти.
import io
# Кодируем файл в текст для stdout.
import base64
# Workbook создаёт книгу Excel.
from openpyxl import Workbook
# Создаём книгу.
w = Workbook()
# Записываем строку в ячейку A1 активного листа.
w.active["A1"] = "Привет & Café"
# Готовим пустой буфер.
b = io.BytesIO()
# Сохраняем XLSX в этот буфер, без файлов.
w.save(b)
# Печатаем Base64-закодированное содержимое.
print(base64.b64encode(b.getvalue()).decode("ascii"))

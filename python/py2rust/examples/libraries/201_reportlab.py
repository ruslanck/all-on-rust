# reportlab: создание PDF с надписью
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64 для одностраничного PDF Letter с надписью Hello PDF! (Helvetica 12, 72×720 точек); совпадение содержимого, не байтов.

# BytesIO — буфер файла в памяти.
import io
# Base64 нужен для вывода двоичного документа текстом.
import base64
# Canvas — инструмент рисования PDF.
from reportlab.pdfgen.canvas import Canvas
# Создаём пустой буфер.
buf = io.BytesIO()
# Страница Letter 612×792 точки, без сжатия, invariant фиксирует режим данных.
c = Canvas(buf, pagesize=(612, 792), invariant=1, pageCompression=0)
# Устанавливаем Helvetica размером 12.
c.setFont("Helvetica", 12)
# Рисуем надпись в позиции (72, 720).
c.drawString(72, 720, "Hello PDF!")
# Завершаем PDF.
c.save()
# Печатаем его в виде Base64.
print(base64.b64encode(buf.getvalue()).decode("ascii"))

# docx: создание Word-документа
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Первая строка: Привет & Café 😀. Вторая строка: Base64 для DOCX с одним абзацем того же содержания; ZIP-байты могут отличаться.

# Буфер для документа.
import io
# Base64 для вывода двоичного файла.
import base64
# Document создаёт DOCX.
from docx import Document
# Создаём документ.
d = Document()
# Добавляем один текстовый абзац.
p = d.add_paragraph("Привет & Café 😀")
# Выводим текст абзаца.
print(p.text)
# Готовим пустой буфер.
b = io.BytesIO()
# Сохраняем DOCX в память.
d.save(b)
# Печатаем его Base64.
print(base64.b64encode(b.getvalue()).decode("ascii"))

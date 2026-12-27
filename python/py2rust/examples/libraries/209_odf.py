# odf: создание ODT с одним абзацем
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64 для ODT, в котором один текстовый абзац Привет & 😀. Байты ZIP могут отличаться.

# OpenDocumentText создаёт текстовый документ ODF.
from odf.opendocument import OpenDocumentText
# P — текстовый абзац.
from odf.text import P
# BytesIO хранит результат в памяти.
import io
# Base64 для вывода файла.
import base64

# Создаём документ.
d = OpenDocumentText()
# Добавляем один абзац.
d.text.addElement(P(text="Привет & 😀"))
# Создаём буфер.
b = io.BytesIO()
# Записываем файл в буфер.
d.save(b)
# Выводим его Base64.
print(base64.b64encode(b.getvalue()).decode("ascii"))

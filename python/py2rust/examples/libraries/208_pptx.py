# pptx: создание PowerPoint с одним слайдом
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Первая строка: 1 1 100 200 3000000 1000000 Привет & 😀. Вторая строка: Base64 для PPTX с одним пустым слайдом и одним указанным полем.

# Presentation — документ PowerPoint.
from pptx import Presentation
# Готовим инструменты работы с буфером.
import io
# Base64 для двоичного файла.
import base64
# Создаём презентацию.
p = Presentation()
# Добавляем пустой слайд (макет 6).
s = p.slides.add_slide(p.slide_layouts[6])
# Создаём текстовое поле; координаты и размеры в EMU.
t = s.shapes.add_textbox(100, 200, 3000000, 1000000)
# Заполняем поле текстом.
t.text = "Привет & 😀"
# Выводим число слайдов, фигур, координаты, размеры и текст.
print(len(p.slides), len(s.shapes), t.left, t.top, t.width, t.height, t.text)
# Создаём пустой буфер.
b = io.BytesIO()
# Сохраняем PPTX в буфер.
p.save(b)
# Выводим его Base64.
print(base64.b64encode(b.getvalue()).decode("ascii"))

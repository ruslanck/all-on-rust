# drawsvg: SVG-холст с прямоугольником
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"\n     width="1" height="1" viewBox="0 0 1 1">\n<defs>\n</defs>\n<rect x="0" y="0" width="1" height="1" fill="#000000" />\n</svg>\n'

import drawsvg as draw
# Холст 1×1 без обращения к файлам.
d = draw.Drawing(1, 1)
# Чёрный прямоугольник полностью заполняет холст.
d.append(draw.Rectangle(0, 0, 1, 1, fill="#000000"))
# Получаем XML-текст SVG целиком.
print(d.as_svg())

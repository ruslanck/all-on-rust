# cairosvg: растеризация SVG в PNG
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64 для PNG 3×2 (RGBA): прозрачный левый столбец, остальные пиксели #12ABCF. Сжатие и байты могут отличаться от CPython.

# Base64 кодирует двоичный PNG в текст для вывода в терминал.
import base64
# CairoSVG преобразует изображение.
import cairosvg
# Без файлов: холст 3×2 пикселя, справа прямоугольник цвета #12ABCF; слева прозрачный фон.
print(base64.b64encode(cairosvg.svg2png(bytestring=b'<svg xmlns="http://www.w3.org/2000/svg" width="3" height="2"><rect x="1" y="0" width="2" height="2" fill="#12ABCF"/></svg>')).decode('ascii'))

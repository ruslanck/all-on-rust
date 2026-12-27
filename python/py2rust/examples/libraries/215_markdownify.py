# markdownify: преобразование жирного и курсивного текста в Markdown
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '**Привет & Café**\n*a\\*b\\_c*\n'

# markdownify превращает ограниченные HTML-теги в Markdown.
from markdownify import markdownify
# strong станет **жирным**, а &amp; превратится в &.
print(markdownify("<strong>Привет &amp; Café</strong>"))
# em даст курсив; специальные знаки будут экранированы.
print(markdownify("<em>a*b_c</em>"))

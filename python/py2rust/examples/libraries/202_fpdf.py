# fpdf: PDF с текстовой ячейкой
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64 для одностраничного PDF Letter с текстом Bonjour (PDF) ! Café; байты могут различаться.

# Base64 позволяет вывести PDF текстом.
import base64
# FPDF создаёт документ.
from fpdf import FPDF
# Выбираем точки и формат Letter.
p = FPDF(unit="pt", format="Letter")
# Добавляем одну страницу.
p.add_page()
# Выбираем Helvetica размером 12.
p.set_font("Helvetica", size=12)
# Добавляем строку текста в поддерживаемую ячейку.
p.cell(w=0, h=12, text="Bonjour (PDF) ! Café")
# Выводим документ как Base64.
print(base64.b64encode(p.output()).decode("ascii"))

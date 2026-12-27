# pypdf: извлечение текста из PDF
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'Hello, world!\n'

from pypdf import PdfReader
from io import BytesIO
# PDF хранится в памяти; это одна синтетическая страница с текстом Hello, world!
# Встроенный литерал содержит стандартные объекты и таблицу смещений xref.
print(PdfReader(BytesIO(
    b'%PDF-1.4\n'
    b'1 0 obj\n'
    b'<< /Type /Catalog /Pages 2 0 R >>\n'
    b'endobj\n'
    b'2 0 obj\n'
    b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>\n'
    b'endobj\n'
    b'3 0 obj\n'
    b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\n'
    b'endobj\n'
    b'4 0 obj\n'
    b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\n'
    b'endobj\n'
    b'5 0 obj\n'
    b'<< /Length 45 >>\n'
    b'stream\n'
    b'BT\n'
    b'/F1 12 Tf\n'
    b'72 720 Td\n'
    b'(Hello, world!) Tj\n'
    b'ET\n'
    b'endstream\n'
    b'endobj\n'
    b'xref\n'
    b'0 6\n'
    b'0000000000 65535 f \n'
    b'0000000009 00000 n \n'
    b'0000000058 00000 n \n'
    b'0000000115 00000 n \n'
    b'0000000241 00000 n \n'
    b'0000000338 00000 n \n'
    b'trailer\n'
    b'<< /Size 6 /Root 1 0 R >>\n'
    b'startxref\n'
    b'432\n'
    b'%%EOF\n'
)).pages[0].extract_text())

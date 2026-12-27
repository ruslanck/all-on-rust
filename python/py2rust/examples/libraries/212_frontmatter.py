# frontmatter: извлечение метаданных Markdown
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '# Глава\nПривет\nFalse\n2\n'

# loads читает текст с метаданными между --- и --- .
from frontmatter import loads
# content возвращает тело документа без метаданных.
print(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n').content)
# Извлекаем заданный заголовок.
print(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n')['title'])
# Проверяем значение флага draft.
print(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n').metadata['draft'])
# Получаем число ключей метаданных.
print(len(loads('---\ntitle: "Привет"\ndraft: false\n---\n# Глава\n').metadata))

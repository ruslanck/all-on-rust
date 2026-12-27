# lxml: пример поддерживаемого API Py2Rust.
# Без XPath, DTD, namespaces и парсерных опций.
from lxml.etree import fromstring
# Читаем имя корневого элемента и его текст из литерального XML.
print(fromstring('<item>desk</item>').tag)
print(fromstring('<item>desk</item>').text)

# Ожидаемый вывод:
# item
# desk

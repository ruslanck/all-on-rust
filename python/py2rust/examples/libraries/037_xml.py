# Py2Rust: пример 037 — xml
# Поддерживается только показанное ограниченное подмножество API.

from xml.etree import ElementTree
# Читаем текст непосредственного дочернего элемента простого XML.
root = ElementTree.fromstring('<item><name>Demo</name></item>')
print(root.findtext('name'))

# Ожидаемый вывод:
# Demo

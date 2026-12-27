# anytree: путь от корня к потомку
# Пример только ограниченного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '2 Root True\n'

# Node — узел дерева.
from anytree import Node
# Создаём корневой узел Root.
root = Node("Root")
# Child получает ссылку на родителя root.
child = Node("Child", parent=root)
# path возвращает неизменяемый путь предков от корня до Child включительно.
p = child.path
# Проверяем длину пути, имя корня и совпадение последнего узла с child.
print(len(p), p[0].name, p[-1] is child)

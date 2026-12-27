# jmespath: пример поддерживаемого API Py2Rust.
# Простые пути по полям и индексам.
from jmespath import search
# Путь a[0].b получает скаляр из первого элемента вложенного списка.
print(search('a[0].b', {'a':[{'b':'desk'},{'b':2}]}))
# Несуществующий индекс даёт None.
print(search('a[4].b', {'a':[]}))

# Ожидаемый вывод:
# desk
# None

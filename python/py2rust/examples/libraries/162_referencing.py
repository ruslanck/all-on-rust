# referencing: пример поддерживаемого API Py2Rust.
# До 16 локальных ресурсов; без разрешения внешних ссылок.
from referencing import Registry, Resource
# Регистрируем локальный ресурс под условным URN; сеть не используется.
print(Registry().with_resource('urn:demo', Resource.opaque({'name':'desk'})).contents('urn:demo')['name'])

# Ожидаемый вывод:
# desk

# platformdirs — путь к кэшу приложения
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# /synthetic/cache/Project

# Только Linux. Для воспроизводимого вывода задайте XDG_CACHE_HOME=/synthetic/cache и HOME=/synthetic/home; путь не создаётся.

from platformdirs import user_cache_dir
# На Linux путь вычисляется из HOME или XDG_CACHE_HOME.
# Функция только возвращает строку и не создаёт папок.
print(user_cache_dir(appname='Project'))

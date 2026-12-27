# colorlog — цветная строка INFO для журнала
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# \x1b[32mINFO: Привет 😀\x1b[0m

# Без системного журнала и файлов: форматирование единственной записи.

from colorlog import ColoredFormatter
from logging import INFO, LogRecord
# Создаём запись INFO с пустыми аргументами и без исключения.
# Formatter вызывается сразу: добавляет зелёный ANSI-код и подписывает уровень.
print(ColoredFormatter('%(log_color)s%(levelname)s: %(message)s', force_color=True).format(LogRecord('a', INFO, '', 1, 'Привет 😀', (), None)))

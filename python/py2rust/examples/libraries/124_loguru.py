# loguru — логирование в память
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# True

from loguru import logger
from io import StringIO
# Убираем стандартный обработчик, затем добавляем буфер с фиксированным форматом.
b = StringIO()
logger.remove()
logger.add(b, format='{level}: {message}', colorize=False)
logger.info('hello')
# Проверяем точное содержимое буфера без лишнего переноса строки.
print(b.getvalue() == 'INFO: hello\n')

# Py2Rust: пример 066 — logging
# Поддерживается только показанное ограниченное подмножество API.

import logging
# Именованный логгер и обработчик stderr.
logger = logging.getLogger('demo')
handler = logging.StreamHandler()
logger.addHandler(handler)
logger.warning('Demo warning')

# Ожидаемый вывод:
# (stdout пуст)
# stderr: Demo warning

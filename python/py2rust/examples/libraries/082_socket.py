# Py2Rust: пример 082 — socket
# Поддерживается только показанное ограниченное подмножество API.

import socket
# Преобразуем IPv4 в байты и обратно, без сетевого подключения.
packed = socket.inet_aton('192.0.2.10')
print(socket.inet_ntoa(packed))

# Ожидаемый вывод:
# 192.0.2.10

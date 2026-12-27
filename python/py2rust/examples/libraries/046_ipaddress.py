# Py2Rust: пример 046 — ipaddress
# Поддерживается только показанное ограниченное подмножество API.

from ipaddress import IPv4Address
# Проверяем текст IPv4, ничего не подключая к сети.
print(IPv4Address('192.0.2.10').compressed)

# Ожидаемый вывод:
# 192.0.2.10

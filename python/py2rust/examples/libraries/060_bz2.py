# Py2Rust: пример 060 — bz2
# Поддерживается только показанное ограниченное подмножество API.

import bz2
# Готовый bzip2-поток содержит hello.
packed = b'BZh91AY&SY\x191e=\x00\x00\x00\x81\x00\x02D\xa0\x00!\x9ah3M\x073\x8b\xb9"\x9c(H\x0c\x98\xb2\x9e\x80'
print(bz2.decompress(packed))

# Ожидаемый вывод:
# b'hello'

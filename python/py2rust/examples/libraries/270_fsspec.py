from fsspec import filesystem

# Файловая система существует только в оперативной памяти.
fs = filesystem("memory")
fs.pipe("memory:///hello.txt", b"Hello, Rust!")
print(fs.cat("/hello.txt"))
# Новый стандартный экземпляр видит то же хранилище.
other = filesystem("memory")
other.pipe("hello.txt", b"updated")
print(fs.cat("hello.txt"))
print(len(other.cat("hello.txt")))

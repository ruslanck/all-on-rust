# Одноразовый результат: значение извлекается только один раз.
from outcome import Value, Error, AlreadyUsedError

good = Value(7)
print(good.unwrap())
try:
    good.unwrap()
except AlreadyUsedError as reused:
    print("already used")

# Error сохраняет именно переданный объект исключения, а не копию.
original = ValueError("demo")
bad = Error(original)
try:
    bad.unwrap()
except ValueError as caught:
    print(str(caught))
    print(caught is original)
try:
    bad.unwrap()
except AlreadyUsedError as again:
    print("already used")

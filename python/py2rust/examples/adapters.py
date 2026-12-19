"""Small offline example of statically translated library calls."""
import operator as op
import string as symbols
from operator import floordiv as floor_division
from string import digits as decimal_digits

print("Частное и остаток:", floor_division(-7, 3), op.mod(-7, 3))
print("Цифры:", op.concat(decimal_digits, ""))
print("Буква A встречается:", op.contains(symbols.ascii_letters, "A"))
print("Знаков пунктуации:", len(symbols.punctuation))

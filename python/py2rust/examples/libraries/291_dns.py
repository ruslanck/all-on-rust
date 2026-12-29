# dnspython: локальный разбор абсолютного DNS-имени.
# Никаких сетевых запросов: имя лишь разбирается и форматируется.
import dns.name

# Регистр букв сохраняется, конечная точка обозначает корень.
print(dns.name.from_text("Mixed.Example.").to_text())
# Десятичные escape-последовательности: 046 = точка, 065 = A.
print(dns.name.from_text(r"a\046b.\065.").to_text())
# Корневое DNS-имя.
print(dns.name.from_text(".").to_text())
# Ожидается: Mixed.Example. / a\.b.A. / . (три отдельные строки).

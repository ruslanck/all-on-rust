# Ограниченный нативный plotnine.aes: сопоставляем столбцы осям.
# Это только чтение двух имён, а не построение графика.
from plotnine import aes

mapping = aes(x="time", y="value")
print(mapping)  # {'x': 'time', 'y': 'value'}
print(mapping['x'], mapping['y'], len(mapping))  # time value 2

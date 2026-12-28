# Palettable 3.3.3: читаем три RGB-цвета палитры Set1_3.
# Py2Rust: только чтение этой палитры; без изменения списков и других схем.
from palettable.colorbrewer.qualitative import Set1_3

colors = Set1_3.colors
print(colors)
print(len(colors), len(colors[-1]))
print(colors[0][0], colors[-1][-1])
# Ожидается:
# [[228, 26, 28], [55, 126, 184], [77, 175, 74]]
# 3 3
# 228 74

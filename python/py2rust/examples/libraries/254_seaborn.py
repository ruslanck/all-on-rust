# Пример: получить три цвета стандартной палитры DEEP.
# Нативная поддержка только точной формы color_palette('deep', n_colors=3).
import seaborn as sns

colors = sns.color_palette('deep', n_colors=3)
print(len(colors))
# Нормированные красный, зелёный, синий каналы первого цвета:
print(colors[0][0], colors[0][1], colors[0][2])
# Ожидаемый вывод:
# 3
# 0.2980392156862745 0.4470588235294118 0.6901960784313725

# Изолиния уровня 0.5 между столбцами сетки 2×2.
# Нативная поддержка только симметричных относительно уровня значений,
# без седловых неоднозначностей и совпадений уровня с вершинами.
from contourpy import contour_generator

lines = contour_generator(z=[[0, 1], [0, 1]]).lines(0.5)
print(len(lines), len(lines[0]))  # 1 2
print(float(lines[0][0, 0]), float(lines[0][0, 1]))  # 0.5 1.0
print(float(lines[0][1, 0]), float(lines[0][1, 1]))  # 0.5 0.0

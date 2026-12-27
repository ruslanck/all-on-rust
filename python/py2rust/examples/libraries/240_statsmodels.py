# statsmodels: среднее с весами
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '2.3333333333333335\n'

# DescrStatsW вычисляет взвешенную статистику.
from statsmodels.stats.weightstats import DescrStatsW
# Наблюдения 1, 2, 3 имеют веса 1, 2, 3 соответственно.
x = DescrStatsW([1.,2.,3.], weights=[1.,2.,3.])
# mean = (1×1 + 2×2 + 3×3)/(1+2+3).
print(x.mean)

from kiwisolver import Variable, Solver

# Публичное значение переменной изначально равно нулю.
x = Variable("position")
solver = Solver()
print(x.value())  # 0.0

# Одно обязательное равенство; addConstraint пока не обновляет значение.
solver.addConstraint(x == -7)
print(x.value())  # 0.0
solver.updateVariables()
print(x.value())  # -7.0

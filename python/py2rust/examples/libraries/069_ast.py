# Py2Rust: пример 069 — ast
# Поддерживается только показанное ограниченное подмножество API.

import ast
# Строим дерево выражения, не исполняя его.
tree = ast.parse('2 + 3', mode='eval')
print(ast.dump(tree))

# Ожидаемый вывод:
# Expression(body=BinOp(left=Constant(value=2), op=Add(), right=Constant(value=3)))

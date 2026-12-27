# chess: начальная шахматная доска и ход
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1\nrnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1\n'

import chess
# Создаём обычную стартовую позицию.
b = chess.Board()
# FEN — строка, описывающая состояние доски.
print(b.fen())
# Первый ход белых: пешка с e2 на e4.
b.push_uci("e2e4")
# Теперь ход чёрных, а белая пешка стоит на e4.
print(b.fen())

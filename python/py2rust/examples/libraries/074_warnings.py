# Py2Rust: пример 074 — warnings
# Поддерживается только показанное ограниченное подмножество API.

import warnings
# ignore отключает вывод предупреждения в этом учебном примере.
warnings.simplefilter('ignore')
warnings.warn('Demo warning', UserWarning)
print('done')

# Ожидаемый вывод:
# done

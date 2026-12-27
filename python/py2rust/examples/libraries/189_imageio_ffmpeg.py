# imageio_ffmpeg: пример поддерживаемого API Py2Rust.
# Для примера требуется маленький локальный синтетический AVI, поставляемый отдельно. Запускать в изолированном каталоге.
from imageio_ffmpeg import count_frames_and_secs
# Читаем число кадров и длительность локального тестового AVI.
print(count_frames_and_secs('clip.avi')[0], count_frames_and_secs('clip.avi')[1])

# Ожидаемый вывод:
# 1 1.0

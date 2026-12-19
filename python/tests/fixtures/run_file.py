import sys

from probe_local import triple
from probe_package import label

assert __name__ == "__main__"
assert sys.argv[1:] == ["two words", "Привет"]
assert triple(7) == 21
assert label() == "relative import works"
print("file-ok")

import sys

from .helper import label

assert __name__ == "__main__"
assert __package__ == "probe_package"
assert sys.argv[1:] == ["two words", "Привет"]
assert label() == "relative import works"
print("module-ok")

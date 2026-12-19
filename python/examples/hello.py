"""Tiny public example: functions, comprehensions, imports and JSON, no dependencies."""
import json
from math import hypot


def distances(points):
    return [hypot(x, y) for x, y in points]


if __name__ == "__main__":
    print(json.dumps({"distances": distances([(3, 4), (5, 12)])}))

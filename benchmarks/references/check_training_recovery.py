"""Audit the fixed TezzNative training fixture using only scalar Python arithmetic."""

import hashlib
import math
from pathlib import Path
import re
import struct


FIXTURE = Path(__file__).resolve().parents[2] / "TEZZ/tests/regression/sdk_ai/nn_training_recovery.tn"
LEGACY_SHA = "12a1a0e9cd1b23c529d14f102d44e63dbd71a3c023431cec559d6adcf555a28a"


def reference():
    x = [[1, 2], [-2, 1]]
    target = [[0, 1], [-1, 0]]
    state = [0.5, -0.25, 0.125, 0.75, 0.125, -0.25]
    first = [0.] * 6
    second = [0.] * 6
    for step in (1, 2):
        output = [sum(row[i] * state[2*i+j] for i in range(2)) + state[4+j]
                  for row in x for j in range(2)]
        error = [[(output[2*i+j] - target[i][j]) / 2 for j in range(2)] for i in range(2)]
        grad = [sum(x[i][k] * error[i][j] for i in range(2)) for k in range(2) for j in range(2)]
        grad += [sum(row[j] for row in error) for j in range(2)]
        first = [(a + b) / 2 for a, b in zip(first, grad)]
        second = [.75*a + .25*b*b for a, b in zip(second, grad)]
        state = [p * (1 - .125 * .01) - .125 * m / (1 - .5**step) / (math.sqrt(v / (1 - .75**step)) + 1e-5)
                 for p, m, v in zip(state, first, second)]
        yield dict(expected=output, grad=grad, value=state, first=first, second=second)


def check(label, actual, expected):
    if len(actual) != len(expected) or any(not math.isclose(a, b, abs_tol=3e-7, rel_tol=0)
                                           for a, b in zip(actual, expected)):
        raise ValueError(f"{label}: {actual} differs from scalar reference {expected}")


def main():
    source = FIXTURE.read_text(encoding="utf-8")
    payload = bytes.fromhex(re.search(r'let hex = "([0-9a-f]+)"', source)[1])
    if hashlib.sha256(payload).hexdigest() != LEGACY_SHA:
        raise ValueError("the archived checkpoint changed")
    for index, expected in enumerate(reference()):
        for key, numbers in expected.items():
            if index and key in ("expected", "grad"):
                continue
            rows = re.findall(rf"\b{key}(?::\[f32;\d+\])? = \[([^\]]+)\]", source)
            check(f"{key} step {index+1}", list(map(float, rows[index].split(","))), numbers)
        if not index:
            # v1 layout for the fixed 2x2 weight, 2 bias and two Adam moments.
            for key, matrix, bias in (("value", 254, 322), ("first", 370, 466), ("second", 410, 498)):
                actual = struct.unpack_from("<4f", payload, matrix) + struct.unpack_from("<2f", payload, bias)
                check("legacy " + key, actual, expected[key])
    print("PASS 46 scalar reference values and 18 frozen checkpoint values")


if __name__ == "__main__":
    main()

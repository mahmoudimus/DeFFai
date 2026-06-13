"""ANSI-colored console output. Port of src/util/pp.ml.

Note the OCaml quirk: Black/Red append a trailing newline (`@.`) while the other
colors do not. Reproduced here.
"""
from __future__ import annotations

import enum
import sys


class Color(enum.Enum):
    Black = 30
    Red = 31
    Green = 32
    Yellow = 33
    Blue = 34
    Magenta = 35
    Cyan = 36


_NEWLINE = {Color.Black, Color.Red}


def printf(msg: str, color: Color = Color.Black, file=None) -> None:
    if file is None:
        file = sys.stdout
    nl = "\n" if color in _NEWLINE else ""
    file.write(f"\033[{color.value}m{msg}\033[0m{nl}")

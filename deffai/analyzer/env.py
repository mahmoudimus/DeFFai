"""Variable-name environment (alias -> canonical name). Port of
src/analyzer/env.ml. `env` is a module-level mutable global (the OCaml ref).
"""
from __future__ import annotations

from typing import Callable


def empty() -> dict:
    return {}


# module-level mutable global
env: dict = {}


def reset() -> None:
    global env
    env = {}


def find(x: str, e: dict) -> str:
    return e.get(x, "")


def add(k: str, v: str, e: dict) -> dict:
    e2 = dict(e)
    e2[k] = v
    return e2


def iter(f: Callable[[str, str], None], e: dict) -> None:
    for k in e:
        f(k, e[k])


def mem(x: str, e: dict) -> bool:
    return x in e


def pp(e: dict) -> str:
    out = ""
    for k in sorted(e):
        out += f" {k} -> {e[k]}\n"
    return out

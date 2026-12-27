"""Small integer predicates. Parse once, then interpret and compile separately.

No expression source is passed to Python eval, SQLite, or Lean. The two numeric
engines share the grammar and domain, so their agreement cannot validate either.
"""
from __future__ import annotations

import ast
from contextlib import closing
import math
import operator
import re
import sqlite3


COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
           ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
SQL_COMPARE = {ast.Eq: "=", ast.NotEq: "<>", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
MAX_INT = 10**18 - 1
MAX_PRIME = 1_000_000


def parse(raw: str):
    """Accept one comparison or prime(expr), with decimal integer literals."""
    if type(raw) is not str or not 1 <= len(raw) <= 240:
        raise ValueError("Enter a predicate of 1–240 characters.")
    text = raw.strip().replace("×", "*").replace("≤", "<=").replace("≥", ">=").replace("≠", "!=")
    text = re.sub(r"(?<![!<>=])=(?!=)", "==", text.replace("^", "**"))
    if not re.fullmatch(r"[0-9nprime()+*%!=<> \t-]+", text):
        raise ValueError("Use integers, n, parentheses, arithmetic and one comparison or prime(...).")
    try:
        root = ast.parse(text, mode="eval").body
    except (SyntaxError, ValueError, RecursionError):
        raise ValueError("Invalid predicate syntax.") from None
    if sum(1 for _ in ast.walk(root)) > 96:
        raise ValueError("Predicate is too complex.")

    def validate(t):
        if isinstance(t, ast.Name) and t.id == "n":
            return
        if isinstance(t, ast.Constant) and type(t.value) is int and 0 <= t.value <= MAX_INT:
            return
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.USub):
            validate(t.operand)
            return
        if not isinstance(t, ast.BinOp) or type(t.op) not in (ast.Add, ast.Sub, ast.Mult, ast.Mod, ast.Pow):
            raise ValueError("Use n and integers with +, -, *, %, or **.")
        validate(t.left)
        validate(t.right)
        if isinstance(t.op, ast.Mod) and not (isinstance(t.right, ast.Constant) and t.right.value > 0):
            raise ValueError("Use a positive literal modulus.")
        if isinstance(t.op, ast.Pow) and not (isinstance(t.left, (ast.Name, ast.Constant)) and
                                             isinstance(t.right, ast.Constant) and t.right.value <= 32):
            raise ValueError("Use n or an integer raised to a literal power from 0 to 32.")

    if isinstance(root, ast.Compare) and len(root.ops) == 1 and type(root.ops[0]) in COMPARE:
        validate(root.left)
        validate(root.comparators[0])
    elif (isinstance(root, ast.Call) and isinstance(root.func, ast.Name) and root.func.id == "prime"
          and len(root.args) == 1 and not root.keywords):
        validate(root.args[0])
    else:
        raise ValueError("Enter one comparison or prime(expression).")
    return root


def _integer(t, n):
    if isinstance(t, ast.Name):
        return n
    if isinstance(t, ast.Constant):
        return t.value
    if isinstance(t, ast.UnaryOp):
        return -_integer(t.operand, n)
    x, y = _integer(t.left, n), _integer(t.right, n)
    op = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Mod: operator.mod, ast.Pow: operator.pow}[type(t.op)]
    result = op(x, y)
    if abs(result) > MAX_INT:
        raise ValueError("Intermediate value exceeds the 18-digit limit.")
    return result


def python_cases(root, domain):
    """Exact integer arithmetic with trial division for primality."""
    for n in domain:
        if isinstance(root, ast.Call):
            x = _integer(root.args[0], n)
            if x > MAX_PRIME:
                raise ValueError("Primality input exceeds 1,000,000.")
            prime = x >= 2 and all(x % d for d in range(2, math.isqrt(x) + 1))
            yield (x, None, prime)
        else:
            x, y = _integer(root.left, n), _integer(root.comparators[0], n)
            yield (x, y, COMPARE[type(root.ops[0])](x, y))


def _sql(t):
    if isinstance(t, ast.Constant):
        return str(t.value)
    if isinstance(t, ast.Name):
        return "n"
    if isinstance(t, ast.UnaryOp):
        return f"(- {_sql(t.operand)})"
    a, b = _sql(t.left), _sql(t.right)
    if isinstance(t.op, ast.Pow):
        return "(" + " * ".join([a] * t.right.value or ["1"]) + ")"
    if isinstance(t.op, ast.Mod):
        # SQLite's remainder follows the dividend. Adjust to a nonnegative residue.
        return f"((({a} % {b}) + {b}) % {b})"
    op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}[type(t.op)]
    return f"({a} {op} {b})"


def _sieve(limit):
    flags = bytearray([1]) * (limit + 1)
    flags[:2] = b"\0\0"
    for p in range(2, math.isqrt(limit) + 1):
        if flags[p]:
            flags[p*p::p] = bytes((limit - p*p) // p + 1)
    return flags


def sqlite_cases(root, domain):
    """Generate the range in SQLite and use a prime sieve independently of trial division."""
    values = "WITH RECURSIVE inputs(n) AS (VALUES(?) UNION ALL SELECT n+1 FROM inputs WHERE n<?) "
    if isinstance(root, ast.Compare):
        a, b = _sql(root.left), _sql(root.comparators[0])
        op = SQL_COMPARE[type(root.ops[0])]
        query = f"SELECT n, x, y, x {op} y FROM (SELECT n, {a} AS x, {b} AS y FROM inputs) ORDER BY n"
    else:
        query = f"SELECT n, {_sql(root.args[0])}, NULL, NULL FROM inputs ORDER BY n"
    with closing(sqlite3.connect(":memory:")) as db:
        rows = db.execute(values + query, (domain[0], domain[-1])).fetchall()
    if len(rows) != len(domain) or any(n != expected for expected, (n, *_) in zip(domain, rows)):
        raise ValueError("SQLite did not enumerate the complete interval.")
    if isinstance(root, ast.Call):
        limit = max(1, max(x for _, x, _, _ in rows))
        if type(limit) is not int or limit > MAX_PRIME:
            raise ValueError("Primality input exceeds 1,000,000.")
        flags = _sieve(limit)
    for _, x, y, ok in rows:
        if type(x) is not int or (y is not None and type(y) is not int):
            raise ValueError("SQLite exceeded integer precision.")
        yield (x, y, bool(ok) if y is not None else x >= 2 and bool(flags[x]))

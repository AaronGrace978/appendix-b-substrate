"""Small typed, bounded math operations. Never evaluate user expressions in third-party engines."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def compute(engine, data):
    import math
    def integers(a):
        return isinstance(a, list) and 1 <= len(a) <= 64 and all(type(x) is int and abs(x) <= 100000 for x in a)

    if engine == "sympy":
        if not integers(data) or len(data) > 20:
            raise ValueError("Enter up to 20 integer coefficients, highest degree first.")
        import sympy as sp
        x = sp.Symbol("x")
        poly = sp.Poly.from_list(data, x).as_expr()
        result = sp.factor(poly)
        if sp.expand(result - poly) != 0:
            raise ValueError("Expansion disagrees")
        return f"{poly} = {result}"
    if engine == "z3":
        if not integers(data) or len(data) != 3:
            raise ValueError("Enter [a,b,c] for a·x + b·y = c over the integers.")
        import z3
        a, b, c = data
        x, y = z3.Ints("x y")
        solver = z3.Solver()
        solver.set(timeout=3000)
        solver.add(a*x + b*y == c)
        answer = solver.check()
        if answer == z3.unsat and (c % math.gcd(a, b) if a or b else c):
            return "No integer solution. Confirmed by divisibility."
        if answer != z3.sat:
            raise ValueError("Inconclusive")
        model = solver.model()
        u, v = (model.eval(t, model_completion=True).as_long() for t in (x, y))
        if a*u + b*v != c:
            raise ValueError("Substitution failed")
        return f"x = {u}, y = {v}. Checked by substitution."
    if not isinstance(data, list) or not 1 <= len(data) <= 64 or not all(integers(row) for row in data):
        raise ValueError("Enter a bounded integer matrix.")
    if engine == "networkx":
        if any(len(edge) != 2 for edge in data):
            raise ValueError("Enter an edge list, e.g. [[0,1],[1,2]].")
        import networkx as nx
        graph = nx.Graph(data)
        return (f"{len(graph)} vertices · {graph.number_of_edges()} edges · "
                f"{nx.number_connected_components(graph)} components · "
                f"bipartite: {nx.is_bipartite(graph)} · "
                f"diameter: {nx.diameter(graph) if nx.is_connected(graph) else 'disconnected'}")
    if engine == "spectrum":
        import numpy as np
        from scipy.linalg import eigh
        a = np.array(data, dtype=float)
        if a.shape[0] != a.shape[1] or not np.array_equal(a.T, a):
            raise ValueError("A symmetric matrix is required.")
        values, vectors = eigh(a)
        residual = np.linalg.norm(a @ vectors - vectors * values)
        return f"Approximate eigenvalues: {values.tolist()}\nResidual norm: {residual:.3g}"
    raise ValueError("Unknown engine")


def isolated(command, data):
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "WINDIR", "TEMP", "TMP", "LEAN_PATH")}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with tempfile.TemporaryDirectory() as d:
        result = subprocess.run(command, input=data, encoding="utf8", errors="replace",
                                capture_output=True, cwd=d, env=env, timeout=18)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or "Engine failed")[-900:])
    return result.stdout.strip()


def check(engine, raw):
    from chat_checks import extract_checks
    from research import ledger
    from runtime_v2 import claim_id
    if not isinstance(raw, str) or not 0 < len(raw) <= 10000:
        raise ValueError("Enter 1–10,000 characters.")
    if engine == "python":
        checks = extract_checks(raw)
        rows = ledger(raw, raw, [], checks, False)
        return dict(model="Python", checks=checks, ledger=rows, text=f"{len(checks)} independent checks.")
    if engine == "lean":
        match = re.fullmatch(r"\s*(\d{1,9})\s*([+*])\s*(\d{1,9})\s*=\s*(\d{1,18})\s*", raw)
        if not match:
            raise ValueError("Supported Lean propositions are natural-number sums and products, e.g. 6 * 7 = 42")
        a, op, b, c = match.groups()
        lean = os.getenv("APPENDIX_B_LEAN") or shutil.which("lean")
        if not lean:
            raise ValueError("Install Lean 4 and set APPENDIX_B_LEAN to its executable.")
        source = f"theorem checked : ({int(a)} : Nat) {op} {int(b)} = {int(c)} := by decide\n#print axioms checked\n"
        result = isolated([lean, "--stdin"], source)
        if "does not depend on any axioms" not in result:
            raise ValueError("Could not certify this proposition.")
        text, status = source + result, "formally proven"
    elif engine in ("sympy", "networkx", "spectrum", "z3"):
        python = os.getenv("APPENDIX_B_MATH_PYTHON") or sys.executable
        text = isolated([python, "-I", "-X", "utf8", str(Path(__file__).resolve()), engine], raw)
        status = "executed"
    else:
        raise ValueError("Unknown math engine.")
    row = dict(id=claim_id(engine, raw), claim=raw, status=status, detail=text, source=engine)
    return dict(model=engine, text=text, ledger=[row])


if __name__ == "__main__":
    print(compute(sys.argv[1], json.load(sys.stdin)))

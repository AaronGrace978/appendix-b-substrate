"""Generate closed decisions or elementary universal Nat proofs in trusted Lean 4."""
import ast
import os
import re
import shutil
import subprocess
import tempfile

from .predicates import parse


def source_for(predicate):
    root = parse(predicate)
    if not isinstance(root, ast.Compare) or any(isinstance(t, (ast.USub, ast.Sub)) for t in ast.walk(root)):
        raise ValueError("Lean supports natural-number comparisons without subtraction or prime().")
    universal = any(isinstance(t, ast.Name) for t in ast.walk(root))

    def term(t):
        if isinstance(t, ast.Constant):
            return f"({t.value} : Nat)"
        if isinstance(t, ast.Name):
            return "n"
        op = {ast.Add: "+", ast.Mult: "*", ast.Mod: "%", ast.Pow: "^"}[type(t.op)]
        return f"({term(t.left)} {op} {term(t.right)})"

    op = {ast.Eq: "=", ast.NotEq: "≠", ast.Lt: "<", ast.LtE: "≤",
          ast.Gt: ">", ast.GtE: "≥"}[type(root.ops[0])]
    prop = f"{term(root.left)} {op} {term(root.comparators[0])}"
    proof = "by decide"
    if universal:
        prop = "∀ n : Nat, " + prop
        proof = """by
  intro n
  first
  | rfl
  | exact Nat.add_comm _ _
  | exact Nat.mul_comm _ _
  | exact Nat.lt_succ_self _
  | exact Nat.le_add_right _ _
  | exact Nat.le_add_left _ _
  | repeat first
    | rw [Nat.two_mul]
    | rw [Nat.mul_two]
    | rw [Nat.mul_add]
    | rw [Nat.add_mul]
    | rw [Nat.one_mul]
    | rw [Nat.mul_one]
    | rw [Nat.zero_add]
    | rw [Nat.add_zero]
    | rw [Nat.zero_mul]
    | rw [Nat.mul_zero]
    | rw [Nat.pow_succ]
    | rw [Nat.pow_zero]"""
    return f"theorem checked : {prop} := {proof}\n#print axioms checked\n"


def certify(predicate):
    source = source_for(predicate)
    lean = os.getenv("APPENDIX_B_LEAN") or shutil.which("lean")
    if not lean:
        raise ValueError("Install Lean 4 and set APPENDIX_B_LEAN to its executable.")
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ("SYSTEMROOT", "PATH", "WINDIR", "TEMP", "TMP", "LEAN_PATH", "ELAN_HOME", "HOME", "USERPROFILE")}
    with tempfile.TemporaryDirectory() as d:
        def run(*args, data=""):
            proc = subprocess.run([lean, *args], cwd=d, input=data, env=env, timeout=18,
                                  capture_output=True, encoding="utf8", errors="replace")
            if proc.returncode:
                raise ValueError("Lean could not prove this statement with the supported tactics.")
            return proc.stdout.strip()
        version = run("--version")
        if not re.match(r"Lean \(version 4\.", version):
            raise ValueError("Expected a Lean 4 executable.")
        output = run("--stdin", data=source)
    if output != "'checked' does not depend on any axioms":
        raise ValueError("Lean did not confirm an axiom-free theorem.")
    return dict(version=version, source=source, output=output)

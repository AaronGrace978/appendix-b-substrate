"""Restricted Python runner for model-written verification code.

Zero dependencies. Each run is a fresh `python -I` child process in a new
temporary working directory with:
  - a wall-clock timeout (default 15 s) and capped stdout/stderr
  - network blocked (socket creation and DNS raise PermissionError)
  - process spawning blocked (subprocess, os.system/exec*/spawn*, ctypes)
  - file reads, writes, listings, deletes and renames allowed only inside
    the temp directory (so code cannot read your files and send them back
    to a cloud model)
  - on POSIX, CPU and memory limits via `resource`

This is a guard-rail for honest mistakes, NOT a security sandbox: determined
code can still escape it. Only run models you trust on a machine you own.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

TIMEOUT = 15.0
DEEP_DEFAULT = 90
OUTPUT_CAP = 20000
MAX_CODE = 50000


def deep_timeout(value=None):
    if value is None:
        value = os.getenv("DEEP_VERIFY_TIMEOUT", str(DEEP_DEFAULT))
    if isinstance(value, str) and re.fullmatch("[0-9]{2,3}", value):
        value = int(value)
    if type(value) is not int or not 60 <= value <= 120:
        raise ValueError("Deep Verify requires an integer timeout from 60 to 120 seconds.")
    return value


def wants_deep(code):
    """A script opts into two passes by reading the host-supplied DEEP_VERIFY flag."""
    if not isinstance(code, str) or len(code) > MAX_CODE or "DEEP_VERIFY" not in code:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return False
    return any(isinstance(t, ast.Name) and isinstance(t.ctx, ast.Load) and t.id == "DEEP_VERIFY"
               for t in ast.walk(tree))


MONITOR = r'''
import ast, builtins, json, sys
# Record only assertions actually evaluated, including failures caught by the
# snippet. Never infer a successful probe from a printout or a dead assert.
checks = []
input_names = []
reported = False
class Monitor(ast.NodeTransformer):
    def visit_Assert(self, node):
        index = len(checks)
        checks.append(dict(line=node.lineno, column=node.col_offset, passed=0, failed=0))
        names = [n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)
                 and isinstance(n.ctx, ast.Load) and n.id.isascii() and len(n.id) <= 32]
        input_names.append(list(dict.fromkeys(names))[:12])
        node.test = ast.copy_location(ast.Call(func=ast.Name(id="__ab_test__", ctx=ast.Load()),
                                      args=[ast.Constant(index), node.test], keywords=[]), node.test)
        return node

def test(index, value):
    global reported
    ok = bool(value)
    row = checks[index]
    row["passed" if ok else "failed"] += 1
    if not ok and not reported:
        reported = True
        # Never re-evaluate an expression or invoke a user object's repr.
        # Only show small integer inputs referenced in the failing test.
        try:
            local = sys._getframe(1).f_locals
            inputs = []
            for name in input_names[index]:
                v = local.get(name)
                if any(tag in name.lower() for tag in ("secret","password","token","key","pin","auth")):
                    continue
                if (type(v) is int and v.bit_length() <= 64 or
                    type(v) in (list, tuple) and len(v) <= 6 and
                    all(type(x) is int and x.bit_length() <= 64 for x in v)):
                    inputs.append(name + "=" + str(v))
            print("Assertion at line %d failed after %d passes." % (row["line"], row["passed"]),
                  " ".join(inputs)[:512], file=sys.stderr)
        except Exception:
            pass
    return ok

def execute(__code, deep):
    tree = Monitor().visit(ast.parse(__code, "snippet.py"))
    exec(compile(ast.fix_missing_locations(tree), "snippet.py", "exec"),
         {"__name__": "__main__", "__builtins__": builtins, "DEEP_VERIFY": deep, "__ab_test__": test})
'''

GUARD = r'''
import builtins, io, os, sys
_ROOT = os.path.realpath(os.getcwd())
def _deny(*a, **k):
    raise PermissionError("blocked by the Appendix B code runner")
try:
    import resource
    cpu = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
except Exception:
    pass
import socket
for _n in ("socket", "create_connection", "getaddrinfo", "gethostbyname", "socketpair", "fromfd"):
    if hasattr(socket, _n):
        setattr(socket, _n, _deny)
import subprocess
for _n in ("Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"):
    setattr(subprocess, _n, _deny)
for _n in ("system", "popen", "execv", "execve", "execl", "execle", "execlp", "execlpe", "execvp", "execvpe",
           "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe",
           "startfile", "fork", "forkpty", "kill", "killpg", "posix_spawn", "posix_spawnp",
           "chmod", "chown", "link", "symlink", "truncate"):
    if hasattr(os, _n):
        setattr(os, _n, _deny)
def _inside(p):
    if isinstance(p, int):
        return True  # file descriptors only come from guarded opens
    try:
        r = os.path.realpath(os.fspath(p))
    except TypeError:
        return False
    return r == _ROOT or r.startswith(_ROOT + os.sep)
def _guard_paths(fn):
    def g(*args, **k):
        for p in list(args[:2]) + [k.get("src"), k.get("dst")]:
            if isinstance(p, (str, bytes, os.PathLike)) and not _inside(p):
                _deny()
        return fn(*args, **k)
    return g
for _n in ("remove", "unlink", "rmdir", "removedirs", "rename", "renames", "replace", "mkdir", "makedirs", "open"):
    if hasattr(os, _n):
        setattr(os, _n, _guard_paths(getattr(os, _n)))
import shutil
for _n in ("rmtree", "move", "copy", "copy2", "copyfile", "copytree"):
    setattr(shutil, _n, _guard_paths(getattr(shutil, _n)))
_open = builtins.open
def _safe_open(file, mode="r", *a, **k):
    if not _inside(file):
        _deny()
    return _open(file, mode, *a, **k)
for _n in ("listdir", "scandir", "walk"):
    if hasattr(os, _n):
        _orig = getattr(os, _n)
        def _wrap(path=".", *a, _f=_orig, **k):
            if not _inside(path):
                _deny()
            return _f(path, *a, **k)
        setattr(os, _n, _wrap)
builtins.open = _safe_open
io.open = _safe_open
for _m in ("ctypes", "_ctypes", "multiprocessing", "_posixsubprocess", "_winapi", "winreg", "pty"):
    sys.modules[_m] = None
del _n, _m
__code = _open(os.path.join(_ROOT, "snippet.py"), encoding="utf-8").read()
deep = sys.argv[2] == "deep_verify"
sys.argv = ["snippet.py"]
sys.stdout.reconfigure(encoding="utf-8", newline="\n")
''' + MONITOR + r'''
try:
    execute(__code, deep)
finally:
    with _open(os.path.join(_ROOT, "assertions.json"), "w", encoding="utf-8") as file:
        json.dump([c for c in checks if c["passed"] or c["failed"]], file)
'''

RUN_BLOCK = re.compile(r"```[ \t]*(?:python|py)[ \t]+run[ \t]*\n(.*?)```", re.S | re.I)


def find_runs(text: str) -> list[str]:
    """Return code from ```python run blocks, in order."""
    return [m.group(1) for m in RUN_BLOCK.finditer(text or "") if m.group(1).strip()]


def _cap(s: str) -> str:
    return s if len(s) <= OUTPUT_CAP else s[:OUTPUT_CAP] + "\n… [truncated]"


def clean_traceback(text: str) -> str:
    """Drop the runner's own guard.py frame (and its source/caret lines) from tracebacks.

    Windows writes CRLF line endings, so normalise them first.
    """
    text = text.replace("\r\n", "\n")
    return re.sub(r'  File "[^"\n]*guard\.py", line \d+, in (?:<module>|execute)\n(?:    .*\n)*', "", text)


def _capture(proc, timeout):
    """Drain both pipes without retaining minutes of output in the parent."""
    stdout, stderr, checksum = bytearray(), bytearray(), hashlib.sha256()

    def drain(pipe, data, hasher=None):
        # Allow four bytes per Unicode scalar plus one to detect truncation.
        capacity = 4 * OUTPUT_CAP + 1
        for chunk in iter(lambda: pipe.read(65536), b""):
            if hasher is not None:
                hasher.update(chunk)
            data.extend(chunk[:capacity - len(data)])

    threads = [threading.Thread(target=drain, args=(proc.stdout, stdout, checksum)),
               threading.Thread(target=drain, args=(proc.stderr, stderr))]
    for thread in threads:
        thread.start()
    try:
        status = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        status = None
    for thread in threads:
        thread.join()
    return stdout, stderr, checksum.hexdigest(), status


def run_code(code: str, timeout: float = TIMEOUT, python: str | None = None, *,
             tier: str = "fast_probe") -> dict:
    """Run code in a restricted child process and return its outcome."""
    if not isinstance(code, str) or not code.strip():
        raise ValueError("code required")
    if len(code) > MAX_CODE:
        raise ValueError("code too long")
    if tier == "deep_verify":
        timeout = deep_timeout(timeout)
    elif tier != "fast_probe" or not 0 < timeout <= TIMEOUT:
        raise ValueError("Fast Probe is limited to 15 seconds.")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="appendixb-run-") as work:
        Path(work, "snippet.py").write_text(code, encoding="utf-8")
        Path(work, "guard.py").write_text(GUARD, encoding="utf-8")
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "WINDIR")}
        env.update({"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "*"})
        cpu = 20 if tier == "fast_probe" else timeout + 5
        command = [python or sys.executable, "-I", "-S", "-u", "guard.py", str(cpu), tier]
        with subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, creationflags=flags) as proc:
            out, err, stdout_sha256, code_ = _capture(proc, timeout)
        timed_out = code_ is None
        assertions = []
        if not timed_out:
            try:
                with Path(work, "assertions.json").open(encoding="utf-8") as f:
                    assertions = json.loads(f.read(OUTPUT_CAP * 10))
            except (ValueError, OSError):
                if code_ == 0:
                    code_, err = 1, err + b"\nMissing assertion record."
    failed = any(a["failed"] for a in assertions)
    if failed and code_ == 0:
        err += b"\nAssertion failed inside the script."
    output = out.decode("utf-8", "replace").replace("\r\n", "\n")
    stdout = _cap(output)
    stderr = _cap(clean_traceback(err.decode("utf-8", "replace")))
    return {"code": code, "stdout": stdout, "stderr": stderr, "exit": code_, "timed_out": timed_out,
            "ok": code_ == 0 and not timed_out and not failed, "seconds": round(time.monotonic() - start, 3),
            "tier": tier, "timeout": timeout, "assertions": assertions,
            "stdout_sha256": stdout_sha256, "stdout_truncated": stdout != output}


def result_message(results: list[dict]) -> str:
    """Format run results as the next user turn for the model."""
    parts = []
    for i, r in enumerate(results, 1):
        status = "timed out, partial output only" if r["timed_out"] else ("ok" if r["ok"] else f"failed, exit code {r['exit']}")
        if r.get("verification_error"):
            status = f"{'exit 0' if r['ok'] else status}, {r['verification_error']}"
        body = f"[code run {i}: {status}, {r['seconds']} s, {r.get('tier', 'Python')}]\nstdout:\n```\n{r['stdout'] or '(empty)'}\n```"
        if r["stderr"].strip():
            body += f"\nstderr:\n```\n{r['stderr']}\n```"
        parts.append(body)
    return ("Results from running your code (computed by the app, not written by the user):\n\n"
            + "\n\n".join(parts)
            + "\n\nUse only completed checks as evidence. A timeout leaves later steps unverified.")

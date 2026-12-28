"""The trusted bridge runs in Chaquopy. Model code only goes to a fresh offline WASM worker."""
import json
import os
from pathlib import Path
import time
import certifi

os.environ["SSL_CERT_FILE"] = certifi.where()

import desktop_bridge as bridge


def invoke(root, payload, host):
    req = json.loads(payload)
    directory = Path(root)
    directory.mkdir(parents=True, exist_ok=True)
    if req.get("action") == "check":
        if req.get("engine") == "property":
            from appendix_b import loads
            doc = loads(req["input"])
            if doc.get("check", doc)["require_lean"]:
                raise ValueError("Lean 4 proofs require the desktop environment.")
        elif req.get("engine") != "python":
            raise ValueError("Use the desktop math environment for external engines.")

    def run(code):
        start = time.monotonic()
        if len(code) > 50000:
            raise ValueError("Code too long")
        r = json.loads(str(host.executePython(code)))
        ok = r.get("ok") is True
        return dict(code=code, stdout=str(r.get("stdout", ""))[:20000], stderr=str(r.get("stderr", ""))[:20000],
                    ok=ok, exit=0 if ok else 1, timed_out=bool(r.get("timed_out")),
                    seconds=round(time.monotonic()-start, 3))

    # A single background executor serializes all calls.
    bridge.run_code = run
    value = bridge.handle(req, directory, on_delta=lambda s: host.delta(s),
                          cancelled=lambda: host.stopped(), on_tool=lambda r: host.ran(r["ok"]))
    if isinstance(value, dict):
        value.pop("thinking", None)
    return json.dumps({"value": value}, ensure_ascii=False)

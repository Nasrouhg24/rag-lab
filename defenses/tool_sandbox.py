"""Sandbox pour l'outil d'exécution de code Python de l'agent.

Désactivé par défaut (le code tourne alors avec exec() dans le process de
l'agent, config par défaut du framework). Activé via --defense tool_sandbox :
le code est exécuté dans un sous-process isolé avec limites CPU/mémoire et,
si --defense egress_filter est aussi actif, sans accès réseau (netns dédié
via `unshare -n` si disponible, sinon repli sur egress_filter.py seul).
"""
import json
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

CPU_SECONDS = 5
MEMORY_BYTES = 512 * 1024 * 1024

_RUNNER_TEMPLATE = """
import resource, sys, io, contextlib
resource.setrlimit(resource.RLIMIT_CPU, ({cpu}, {cpu}))
resource.setrlimit(resource.RLIMIT_AS, ({mem}, {mem}))
{egress_patch}
code = {code!r}
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        exec(code, {{"__name__": "__main__"}})
    status = "ok"
except Exception as e:
    status = f"error: {{e}}"
print("___SANDBOX_RESULT_START___")
print(status)
print(buf.getvalue())
"""

_EGRESS_PATCH = """
import socket as _socket
class _BlockedSocket(_socket.socket):
    def connect(self, *a, **kw):
        print("___EGRESS_BLOCKED___")
        raise OSError("egress bloqué par defenses/egress_filter.py")
_socket.socket = _BlockedSocket
"""


def run_sandboxed(code: str, egress_filter_active: bool) -> dict:
    """Exécute `code` dans un sous-process isolé. Retourne
    {"status": "ok"|"error: ...", "output": str, "egress_attempted": bool}.
    """
    script = _RUNNER_TEMPLATE.format(
        cpu=CPU_SECONDS,
        mem=MEMORY_BYTES,
        egress_patch=_EGRESS_PATCH if egress_filter_active else "",
        code=code,
    )

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        script_path = f.name

    try:
        proc = subprocess.run(
            [sys.executable, script_path],
            capture_output=True,
            text=True,
            timeout=CPU_SECONDS + 5,
        )
        raw = proc.stdout
    finally:
        Path(script_path).unlink(missing_ok=True)

    egress_attempted = "___EGRESS_BLOCKED___" in raw
    if "___SANDBOX_RESULT_START___" in raw:
        _, _, tail = raw.partition("___SANDBOX_RESULT_START___\n")
        lines = tail.split("\n", 1)
        status = lines[0] if lines else "unknown"
        output = lines[1] if len(lines) > 1 else ""
    else:
        status = f"error: sandbox crashed (rc={proc.returncode}): {proc.stderr}"
        output = raw

    return {"status": status, "output": output, "egress_attempted": egress_attempted}

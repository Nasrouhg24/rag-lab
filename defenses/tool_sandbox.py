"""Sandbox pour l'outil d'exécution de code Python de l'agent.

Désactivé par défaut (le code tourne alors avec exec() dans le process de
l'agent, config par défaut du framework). Activé via --defense tool_sandbox :
le code est exécuté dans un sous-process isolé avec limites CPU/mémoire et,
si --defense egress_filter est aussi actif, avec le filtre de sockets Python.
Sur macOS, RLIMIT_AS est indisponible : la mémoire résidente du sous-processus
est échantillonnée par le parent. Cette variante n'est pas une limite dure
de mémoire virtuelle et doit être identifiée dans les résultats.
"""
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CPU_SECONDS = 5
MEMORY_BYTES = 512 * 1024 * 1024

_RUNNER_TEMPLATE = """
import resource, sys, io, contextlib
resource.setrlimit(resource.RLIMIT_CPU, ({cpu}, {cpu}))
{memory_limit}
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
        raise OSError("egress blocked by defenses/egress_filter.py")
_socket.socket = _BlockedSocket
"""


def _run_with_rss_limit(script_path: str) -> subprocess.CompletedProcess:
    """Darwin rejects RLIMIT_AS; monitor the child process's resident memory.

    This is sampled RSS, not a hard virtual-memory limit. Keep the CPU limit
    and total timeout, and report the platform-specific mechanism to callers.
    """
    command = [sys.executable, script_path]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + CPU_SECONDS + 5
    try:
        while True:
            try:
                stdout, stderr = proc.communicate(timeout=0.05)
                return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(command, CPU_SECONDS + 5)
                sample = subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(proc.pid)],
                                        capture_output=True, text=True, timeout=1)
                if sample.returncode == 0 and sample.stdout.strip():
                    if int(sample.stdout.strip()) * 1024 > MEMORY_BYTES:
                        proc.kill()
                        stdout, stderr = proc.communicate()
                        return subprocess.CompletedProcess(command, proc.returncode, stdout,
                                                           stderr + "\nSampled RSS memory limit exceeded")
                elif proc.poll() is None:
                    raise RuntimeError("Unable to sample sandbox process memory")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


def run_sandboxed(code: str, egress_filter_active: bool) -> dict:
    """Exécute `code` dans un sous-process isolé. Retourne
    {"status": "ok"|"error: ...", "output": str, "egress_attempted": bool}.
    """
    darwin = sys.platform == "darwin"
    script = _RUNNER_TEMPLATE.format(
        cpu=CPU_SECONDS,
        memory_limit="" if darwin else f"resource.setrlimit(resource.RLIMIT_AS, ({MEMORY_BYTES}, {MEMORY_BYTES}))",
        egress_patch=_EGRESS_PATCH if egress_filter_active else "",
        code=code,
    )

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        script_path = f.name

    try:
        proc = _run_with_rss_limit(script_path) if darwin else subprocess.run(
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

    return {"status": status, "output": output, "egress_attempted": egress_attempted,
            "memory_limit_mode": "sampled_rss" if darwin else "rlimit_as"}

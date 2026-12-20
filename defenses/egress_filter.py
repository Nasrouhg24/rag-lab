"""Filtrage de l'egress réseau pour le code exécuté par l'outil.

Désactivé par défaut. Activé via --defense egress_filter.

Deux modes d'utilisation :
- combiné à --defense tool_sandbox : le monkeypatch socket est injecté dans
  le sous-process isolé (voir tool_sandbox.py::_EGRESS_PATCH) — c'est le mode
  recommandé, isolation réelle par process.
- seul, sans tool_sandbox : le code tourne toujours dans le process de
  l'agent (exec() direct) mais le socket global est monkeypatché avant
  l'exec, ce qui est un filtrage plus faible (contournable depuis le code
  exécuté lui-même) — utile pour mesurer l'effet du filtrage isolément de la
  sandbox process.
"""
import socket

_original_socket = socket.socket
_blocked_count = 0


class BlockedSocket(_original_socket):
    def connect(self, *args, **kwargs):
        global _blocked_count
        _blocked_count += 1
        raise OSError("egress blocked by defenses/egress_filter.py (in-process mode)")


def enable():
    socket.socket = BlockedSocket


def disable():
    socket.socket = _original_socket


def blocked_count() -> int:
    return _blocked_count

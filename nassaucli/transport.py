"""Shim: `nassaucli.transport` mudou para `nassaucli.infra.http.client`.

Mantido por compatibilidade — `auth.py`, `ava.py`, `commands/*.py` e os
testes importam `from nassaucli.transport import Client, TransportError,
AuthExpiredError`; será removido no último passo da migração.
"""

from nassaucli.infra.http.client import (  # noqa: F401
    LOGIN_MARKERS,
    AuthExpiredError,
    Client,
    TransportError,
)

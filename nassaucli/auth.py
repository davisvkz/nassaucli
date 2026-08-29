"""Shim: `nassaucli.auth` mudou para `nassaucli.infra.http.portal`.

Mantido por compatibilidade — `cli/container.py`, `cli/errors.py` e os
testes importam `from nassaucli.auth import ...`; será removido no último
passo da migração.

IMPORTANTE p/ quem for patchear `Client` em teste: o `Portal.__init__` de
hoje resolve o nome `Client` no namespace de `nassaucli.infra.http.portal`
(é lá que o `from nassaucli.infra.http.client import Client` acontece) —
`monkeypatch.setattr("nassaucli.auth.Client", ...)` NÃO tem efeito nenhum
mais; o alvo certo é `"nassaucli.infra.http.portal.Client"`.
"""

from nassaucli.infra.http.portal import (  # noqa: F401
    NoSessionError,
    Portal,
    get_client,
)

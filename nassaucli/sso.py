"""Shim: `nassaucli.sso` mudou para `nassaucli.infra.http.sso`.

Mantido por compatibilidade — `ava.py`, `infra/http/client.py` e os testes
importam `from nassaucli import sso`; será removido no último passo da
migração.
"""

from nassaucli.infra.http.sso import (  # noqa: F401
    LOGIN_URL,
    CredentialFormError,
    SSOError,
    establish,
)

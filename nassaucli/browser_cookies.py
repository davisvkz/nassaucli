"""Shim: `nassaucli.browser_cookies` mudou para `nassaucli.infra.cookies.browser`.

Mantido por compatibilidade — `commands/auth_cmds.py`, `cli/errors.py` e os
testes importam daqui; será removido no último passo da migração.
"""

from nassaucli.infra.cookies.browser import (  # noqa: F401
    CookieExtractionError,
    extract,
)

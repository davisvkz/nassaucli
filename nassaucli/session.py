"""Shim: `nassaucli.session` mudou para `nassaucli.infra.storage.session_store`.

Mantido por compatibilidade — `auth.py`, `ava.py`, `commands/*.py` e os
testes importam `from nassaucli import session`; será removido quando os
últimos shims da migração forem apagados (último passo do plano). Reexporta
também os privados (`_session_path` etc.) e o módulo `time`, ainda usados
diretamente por `tests/test_session_store.py`.
"""

import time  # noqa: F401 — reexportado p/ tests/test_session_store.py monkeypatchar

from nassaucli.infra.storage.session_store import (  # noqa: F401
    ACCOUNTS_FILE,
    _accounts_path,
    _load_accounts,
    _save_accounts,
    _session_path,
    active_account,
    delete_session,
    list_accounts,
    load_session,
    parse_cookie_header,
    save_session,
    set_active,
    update_cookies,
)

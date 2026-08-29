"""Escrita de JSON com permissão restrita — bloco repetido 3x em
`session_store.py` antes desta extração (índice de contas, sessão nova,
cookies renovados)."""

import json
import os


def write_json_0600(path: str, data) -> None:
    """Escreve `data` como JSON em `path` e tenta restringir a permissão a
    0600. Best-effort: falha de `chmod` é ignorada — o contrato é "tenta
    0600", não "garante" (mesma política já em uso em todo este módulo)."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass

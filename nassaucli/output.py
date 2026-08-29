"""Shim: `emit`/`error` agora delegam para `nassaucli.render`.

Mantido por compatibilidade — `nassaucli/commands/*.py` e `nassaucli/cli/
app.py` importam `from nassaucli.output import emit, error`; será removido
quando os handlers passarem a receber o Renderer/ErrorSink injetado pelo
composition root, num passo posterior da migração.
"""

from typing import Any

from nassaucli.render import JsonErrorSink, renderer_for


def emit(data: Any, table: bool = False) -> None:
    renderer_for(table).emit(data)


def error(message: str, code: int = 1) -> int:
    JsonErrorSink().fail(message)
    return code

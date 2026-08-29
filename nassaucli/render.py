"""Renderizadores de saída: JSON por padrão, tabela com --table.

Extraído de `nassaucli/output.py` (que agora é um shim fino sobre este
módulo) como parte da migração para a arquitetura em camadas — as classes
aqui implementam os protocolos `Renderer`/`ErrorSink` que o composition root
(Container, a introduzir num passo posterior) vai injetar nos handlers.

Fica no nível superior do pacote, e não em `nassaucli/cli/`, de propósito:
`nassaucli/commands/*.py` importa `nassaucli.output` diretamente (sem passar
por `nassaucli.cli`), e `nassaucli.output` precisa importar este módulo. Se
ele morasse em `nassaucli.cli.render`, importar `nassaucli.output` de forma
isolada disparia a inicialização do pacote `nassaucli.cli` (que importa
`commands/*`, que importa `nassaucli.output` de volta, ainda incompleto) —
um import circular. Isto se resolve quando `output.py` for aposentado.
"""

import json
import sys
from typing import Any


class JsonRenderer:
    """Renderer.emit: `json.dump(..., indent=2, ensure_ascii=False,
    default=str)` — idêntico ao `emit()` de hoje, inclusive o `default=str`
    silencioso para tipos não serializáveis (datas, etc.)."""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdout

    def emit(self, data: Any) -> None:
        json.dump(data, self._stream, ensure_ascii=False, indent=2, default=str)
        self._stream.write("\n")


class TableRenderer:
    """Renderer.emit: tabela de texto; cai para JSON (silenciosamente) quando
    os dados não são tabeláveis — mesma heurística de `_as_rows` de hoje."""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdout
        self._json = JsonRenderer(stream=self._stream)

    def emit(self, data: Any) -> None:
        rows = self._as_rows(data)
        if rows is None:
            self._json.emit(data)
            return
        if not rows:
            self._stream.write("(vazio)\n")
            return

        cols = []
        for row in rows:
            for k in row:
                if k not in cols:
                    cols.append(k)
        widths = {c: len(str(c)) for c in cols}
        for row in rows:
            for c in cols:
                widths[c] = max(widths[c], len(self._cell(row.get(c))))

        header = "  ".join(str(c).ljust(widths[c]) for c in cols)
        self._stream.write(header + "\n")
        self._stream.write("  ".join("-" * widths[c] for c in cols) + "\n")
        for row in rows:
            self._stream.write(
                "  ".join(self._cell(row.get(c)).ljust(widths[c]) for c in cols) + "\n"
            )

    @staticmethod
    def _cell(v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, (dict, list)):
            return json.dumps(v, ensure_ascii=False, default=str)
        return str(v)

    @staticmethod
    def _as_rows(data: Any):
        if isinstance(data, list) and all(isinstance(x, dict) for x in data):
            return data
        if isinstance(data, dict):
            for v in data.values():
                if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                    return v
            return [data]
        return None


class JsonErrorSink:
    """ErrorSink.fail: `{"error": message}` em JSON para STDOUT — o contrato
    congelado (erros não vão para stderr). Sem `default=str`, de propósito:
    uma mensagem não-string deve levantar, não virar silenciosamente um
    repr — contrato diferente de `JsonRenderer.emit`."""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdout

    def fail(self, message: str) -> None:
        json.dump({"error": message}, self._stream, ensure_ascii=False, indent=2)
        self._stream.write("\n")


def renderer_for(table: bool):
    """Fábrica usada pelo shim `output.emit()`: escolhe o Renderer certo
    conforme a flag `--table`."""
    return TableRenderer() if table else JsonRenderer()

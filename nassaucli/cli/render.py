"""Renderizadores de saída: JSON por padrão, tabela com --table.

Implementam `ports.Renderer`/`ports.ErrorSink` — o composition root
(`cli.container.Container`) os injeta nos handlers via `.renderer`/
`.error_sink`, e `NassauCommand.invoke` (`cli/runtime.py`) é quem chama.

Morava em `nassaucli/render.py` (nível superior do pacote) enquanto
`nassaucli/output.py` existia: `nassaucli/commands/*.py` importava
`nassaucli.output` diretamente sem passar por `nassaucli.cli`, e se este
módulo morasse aqui, aquele import isolado dispararia a inicialização do
pacote `nassaucli.cli` (que importa `commands/*` de volta, ainda
incompleto) — um import circular. Com `output.py` aposentado, o módulo
mudou para onde sempre devia estar.
"""

import json
import shutil
import sys
from typing import Any

from rich import box as rich_box
from rich.console import Console
from rich.table import Table


class JsonRenderer:
    """Renderer.emit: `json.dump(..., indent=2, ensure_ascii=False,
    default=str)` — o `default=str` é silencioso de propósito, para tipos
    não serializáveis (datas, etc.)."""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdout

    def emit(self, data: Any) -> None:
        json.dump(data, self._stream, ensure_ascii=False, indent=2, default=str)
        self._stream.write("\n")


class TableRenderer:
    """Renderer.emit: tabela via `rich.table.Table`; cai para JSON
    (silenciosamente) quando os dados não são tabeláveis — mesma heurística
    de `_as_rows` de hoje.

    Truncagem (`overflow="ellipsis"`) e medição de largura em células de
    terminal (não em codepoints) vêm de graça do rich. A largura do
    `Console` é decidida explicitamente (`_largura`): fora de um terminal
    (pipe, `capsys` de teste) NADA pode encolher — o rich assume 80 colunas
    por padrão sem tty, o que truncaria/derrubaria colunas mesmo em saída
    redirecionada."""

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

        table = Table(box=rich_box.SIMPLE_HEAD, pad_edge=False, show_edge=False)
        for c in cols:
            table.add_column(str(c), overflow="ellipsis", no_wrap=True)
        for row in rows:
            table.add_row(*(self._cell(row.get(c)) for c in cols))

        Console(file=self._stream, width=self._largura()).print(table)

    def _largura(self) -> int:
        if not self._stream.isatty():
            # fora de tty (pipe, arquivo, capsys de teste): nunca trunca.
            return 10_000
        return max(shutil.get_terminal_size(fallback=(120, 24)).columns, 120)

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
    """Fábrica usada por `Container.renderer`: escolhe o Renderer certo
    conforme a flag `--table`."""
    return TableRenderer() if table else JsonRenderer()

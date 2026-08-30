"""O miolo do antigo `app.py::main()`, agora por comando: `NassauCommand`
monta o `Container` a partir de `--account`/`--table` já parseados, chama o
handler, e traduz exceção/retorno em exit code — exatamente a mesma lógica
que vivia solta em `main()` antes desta migração.

`OrderedGroup` existe só porque o click ordena subcomandos alfabeticamente
por padrão; a ordem de declaração é observável em `--help` (e no golden de
`tests/test_cli_surface.py`), então cada grupo/app usa esta classe.

Note sobre exceções do click: a partir do typer 0.24 (Python ≥3.10), o click
usado por baixo é um FORK VENDORIZADO (`typer._click`), não o pacote `click`
standalone — em Python <3.10 o typer ainda depende do `click` de verdade.
As duas famílias de exceção são estruturalmente idênticas (mesmo código,
fork literal), mas são classes DIFERENTES — por isso `cli/app.py` nunca
importa `click` diretamente; distingue "erro de uso do click" por duck
typing (`hasattr(exc, "show") and hasattr(exc, "exit_code")`), que funciona
nas duas variantes.
"""

from dataclasses import dataclass
from typing import Any, Tuple

import typer.core

from nassaucli.cli.container import Container
from nassaucli.cli.errors import GENERIC, CliError, ErrorPolicy


@dataclass(frozen=True)
class Result:
    """O que um handler "novo estilo" pode devolver em vez de um `int`.

    `emit=False` existe para o caso de `ava baixar --todas-disciplinas`:
    hoje emite o payload de sucesso e AINDA ASSIM devolve o código 4 quando
    alguma disciplina falha isoladamente — dois sinais independentes que um
    `int` sozinho não carrega.
    """

    payload: Any = None
    code: int = 0
    emit: bool = True

    @classmethod
    def of(cls, value: Any) -> "Result":
        return value if isinstance(value, cls) else cls(value)


def traduzir_excecao(exc: Exception, pol: ErrorPolicy) -> Tuple[str, int]:
    """(mensagem, exit code) para `exc` segundo `pol` — a ladder que
    `NassauCommand.invoke` usa depois de `BrokenPipeError`/`KeyboardInterrupt`,
    extraída para ser reusada por `accounts_default` (callback de GRUPO, que
    não passa por `NassauCommand.invoke`, então tinha essa mesma lógica
    reimplementada à mão em `auth_cmds.py`)."""
    if isinstance(exc, CliError):
        return str(exc), exc.code
    hit = pol.match(exc)
    if hit is None:
        return f"{type(exc).__name__}: {exc}", 1
    return hit.message(exc), hit.code


def policy(p):
    """Decorator: prende a `ErrorPolicy` do comando na própria função, para
    `NassauCommand.invoke` achar (via `self.callback`) sem precisar de um
    `_spec` fora de banda como o registry tinha."""

    def _wrap(func):
        func.__nassau_policy__ = p
        return func

    return _wrap


class OrderedGroup(typer.core.TyperGroup):
    """Preserva a ordem de REGISTRO dos subcomandos (o click ordena
    alfabeticamente por padrão)."""

    def list_commands(self, ctx):
        return list(self.commands)


class NassauCommand(typer.core.TyperCommand):
    """Um comando-folha: monta o Container a partir de `--account`/`--table`
    já parseados, chama o handler e mapeia exceção/retorno pra exit code."""

    def invoke(self, ctx):
        account = ctx.params.get("account")
        table = bool(ctx.params.get("table", False))
        ctx.obj = Container(account=account, table=table)
        pol = getattr(self.callback, "__nassau_policy__", GENERIC)
        try:
            outcome = super().invoke(ctx)
        except BrokenPipeError:
            return 0
        except KeyboardInterrupt:
            return 130
        except Exception as exc:  # CliError e rede/parse inesperados
            mensagem, code = traduzir_excecao(exc, pol)
            ctx.obj.error_sink.fail(mensagem)
            return code

        result = Result.of(outcome)
        if result.emit:
            ctx.obj.renderer.emit(result.payload)
        return result.code

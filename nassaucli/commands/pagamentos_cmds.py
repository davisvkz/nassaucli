"""`nassau pagamentos` — financeiro além da leitura simples de `nassau financeiro`."""

import typer

from nassaucli import pagamentos as pagamentos_mod
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy
from nassaucli.constants import HOST_ALUNO
from nassaucli.endpoints import get as get_screen
from nassaucli.errors import CliError


def _html_atual(portal):
    path = get_screen("financeiro")["path"]
    return portal.get(path, host=HOST_ALUNO).text


def register(app: typer.Typer) -> None:
    pagamentos = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help='Financeiro além da leitura ("nassau financeiro" já traz A pagar + Pagos).',
    )
    app.add_typer(pagamentos, name="pagamentos")

    @pagamentos.command(
        "listar", cls=NassauCommand,
        help='Cobranças da aba "A pagar", numeradas (índice p/ `pagamentos pix`).',
    )
    @policy(policies.PORTAL)
    def listar(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        html = _html_atual(portal)
        return {"cobrancas": pagamentos_mod.cobrancas(html)}

    @pagamentos.command(
        "pix", cls=NassauCommand,
        help="Código PIX copia-e-cola de uma cobrança (MUTANTE: gera uma cobrança real).",
    )
    @policy(policies.PAGAMENTOS_PIX)
    def pix(
        ctx: typer.Context,
        # STRING de propósito (não `int`): o valor mal-formado precisa virar
        # `CliError` (JSON no stdout, código 2), não um erro de uso do click
        # (stderr) — ver docstring do módulo original / plano da migração.
        indice: str = typer.Argument(
            help='Índice da cobrança em "nassau financeiro --table" '
                 "(1-based, aba A pagar).",
        ),
        confirmar: bool = typer.Option(
            False, "--confirmar",
            help="Exigido: dispara a geração de uma cobrança PIX real no financeiro.",
        ),
        account: Account = None,
        table: Table = False,
    ):
        try:
            idx = int(indice)
        except ValueError as exc:
            raise CliError(f"indice deve ser um número (1-based); recebi {indice!r}.", 2) from exc
        portal = ctx.obj.portal()
        html = _html_atual(portal)
        return pagamentos_mod.pix(portal, html, idx, confirmar=confirmar)

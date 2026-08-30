"""`nassau estagios` — portal de estágios (`/Estagios/`)."""

import typer

from nassaucli import estagios as estagios_mod
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy


def register(app: typer.Typer) -> None:
    estagios = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help="Portal de estágios (processos e materiais de apoio).",
    )
    app.add_typer(estagios, name="estagios")

    @estagios.command(
        "listar", cls=NassauCommand,
        help="Lista de processos de estágio (vazia é resultado normal).",
    )
    @policy(policies.ESTAGIOS)
    def listar(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        return {"processos": estagios_mod.processos(portal)}

    @estagios.command(
        "materiais", cls=NassauCommand,
        help="Materiais de apoio disponíveis (guia, modelos de documentos, FAQ).",
    )
    @policy(policies.ESTAGIOS)
    def materiais(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        return {"materiais": estagios_mod.materiais(portal)}

    @estagios.command(
        "guia", cls=NassauCommand, help='Baixa "Baixe o guia de estágio!" em PDF.',
    )
    @policy(policies.ESTAGIOS)
    def guia(
        ctx: typer.Context,
        saida: str = typer.Option(
            "./estagios", "--saida", help="Pasta de saída (padrão: ./estagios).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        portal = ctx.obj.portal()
        return estagios_mod.baixar_guia(portal, saida)

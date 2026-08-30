"""`nassau notificacoes` — ver docstring de `nassaucli/notificacoes.py`."""

import typer

from nassaucli import notificacoes as notif_mod
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy


def register(app: typer.Typer) -> None:
    notificacoes = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help="Notificações do portal (sino da home + tela dedicada).",
    )
    app.add_typer(notificacoes, name="notificacoes")

    @notificacoes.command(
        "listar", cls=NassauCommand,
        help="Notificações da tela dedicada (vazia é resultado normal).",
    )
    @policy(policies.NOTIFICACOES)
    def listar(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        return notif_mod.listar(portal)

    @notificacoes.command(
        "sino", cls=NassauCommand, help="Abre o popup do sino da home (transporte OsAjax).",
    )
    @policy(policies.NOTIFICACOES)
    def sino(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        return {"painel": notif_mod.sino(portal)}

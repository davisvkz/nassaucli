"""`nassau materiais` — contadores de recado/material/Sway/Forms por turma
(host `serapi.azurewebsites.net`, achado numa varredura de rede — ver
docstring de `nassaucli/serapi.py`)."""

import typer

from nassaucli import serapi
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, policy


def register(app: typer.Typer) -> None:
    @app.command(
        "materiais", cls=NassauCommand,
        help="Contadores de recado/material/Sway/Forms por turma (serapi.azurewebsites.net).",
    )
    @policy(policies.SERAPI)
    def materiais(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        return serapi.contadores(portal)

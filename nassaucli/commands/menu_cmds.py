"""`nassau menu` — itens do menu do portal só acessíveis por postback."""

import typer

from nassaucli import menu as menu_mod
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy


def register(app: typer.Typer) -> None:
    menu = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help="Itens do menu do portal (documentos, chamados, etc).",
    )
    app.add_typer(menu, name="menu")

    @menu.command("listar", cls=NassauCommand, help="Lista os itens do menu disponíveis agora.")
    @policy(policies.MENU_LISTAR)
    def listar(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        out = menu_mod.itens(portal)
        return {"itens": out}

    @menu.command(
        "abrir", cls=NassauCommand,
        help='Abre um item do menu pelo rótulo (ex.: "Meus documentos").',
    )
    @policy(policies.MENU_ABRIR)
    def abrir(
        ctx: typer.Context,
        rotulo: str = typer.Argument(
            help="Rótulo do item, como aparece em `nassau menu listar`.",
        ),
        saida: str = typer.Option(
            "./menu", "--saida", help="Pasta de saída se vier um arquivo.",
        ),
        confirmar: bool = typer.Option(
            False, "--confirmar",
            help="Exigido para itens que mudam algo de verdade no portal.",
        ),
        account: Account = None,
        table: Table = False,
    ):
        portal = ctx.obj.portal()
        return menu_mod.abrir(portal, rotulo, saida=saida, confirmar=confirmar)

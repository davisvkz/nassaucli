"""`nassau documentos` — declarações e histórico acadêmico em PDF."""

from typing import Optional

import typer

from nassaucli import documentos as doc_mod
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy
from nassaucli.errors import CliError


def register(app: typer.Typer) -> None:
    docs = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help="Declarações e histórico acadêmico (em PDF).",
    )
    app.add_typer(docs, name="documentos")

    @docs.command("listar", cls=NassauCommand, help="Lista os documentos disponíveis agora.")
    @policy(policies.DOC_LIST)
    def listar(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        itens = doc_mod.listar(portal)
        return {"documentos": itens}

    @docs.command("baixar", cls=NassauCommand, help="Baixa um documento (ou --tudo).")
    @policy(policies.DOC_GET)
    def baixar(
        ctx: typer.Context,
        chave: Optional[str] = typer.Argument(
            None, help="Slug do catálogo ou o texto do link.",
        ),
        tudo: bool = typer.Option(
            False, "--tudo", help="Baixa todos os documentos do catálogo.",
        ),
        saida: str = typer.Option(
            "./documentos", "--saida", help="Pasta de saída (padrão: ./documentos).",
        ),
        pausa: float = typer.Option(
            0.8, "--pausa", help="Segundos entre downloads com --tudo (padrão: 0.8).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        portal = ctx.obj.portal()
        if tudo:
            itens = doc_mod.baixar_tudo(portal, saida, pausa=pausa)
            return {"itens": itens}
        if not chave:
            raise CliError('Informe <slug|"texto do link"> ou --tudo.', 2)
        return doc_mod.baixar(portal, chave, saida)

    @docs.command(
        "comprovante-periodos", cls=NassauCommand,
        help="Períodos letivos com comprovante de renovação disponível.",
    )
    @policy(policies.DOC_LIST)
    def comprovante_periodos(ctx: typer.Context, account: Account = None, table: Table = False):
        portal = ctx.obj.portal()
        return {"periodos": doc_mod.periodos_comprovante(portal)}

    @docs.command(
        "comprovante", cls=NassauCommand,
        help="Baixa o comprovante de renovação de um período (padrão: o mais recente).",
    )
    @policy(policies.DOC_GET)
    def comprovante(
        ctx: typer.Context,
        periodo: Optional[str] = typer.Option(
            None, "--periodo", help="Período letivo (ex.: 20262); padrão: o mais recente.",
        ),
        saida: str = typer.Option(
            "./documentos", "--saida", help="Pasta de saída (padrão: ./documentos).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        portal = ctx.obj.portal()
        return doc_mod.baixar_comprovante(portal, periodo, saida)

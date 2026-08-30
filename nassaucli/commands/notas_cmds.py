"""`nassau notas` — notas por disciplina, extraídas dos cards da home."""

from typing import Optional

import typer

from nassaucli import disciplinas as disc_mod
from nassaucli import notas as notas_mod
from nassaucli import textmatch
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, policy


def register(app: typer.Typer) -> None:
    @app.command(
        "notas", cls=NassauCommand,
        help="Notas por disciplina (avaliações e média da turma).",
    )
    @policy(policies.NOTAS)
    def notas(
        ctx: typer.Context,
        disciplina: Optional[str] = typer.Option(
            None, "--disciplina",
            help="Filtra por nome (ou trecho), tolerante a acento/caixa.",
        ),
        periodo: Optional[str] = typer.Option(
            None, "--periodo",
            help='Período letivo (ex.: "2026.2"), da timeline da home; padrão: o atual.',
        ),
        periodos: bool = typer.Option(
            False, "--periodos",
            help="Só lista os períodos disponíveis na timeline (ignora as demais flags).",
        ),
        paginas: int = typer.Option(
            8, "--paginas", help="Máximo de páginas da lista de disciplinas (padrão: 8).",
        ),
        pausa: float = typer.Option(
            0.8, "--pausa", help="Segundos entre requests ao portal (padrão: 0.8).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        portal = ctx.obj.portal()
        if periodos:
            return {"periodos": disc_mod.periodos(portal)}
        itens = notas_mod.coletar(portal, max_paginas=paginas, pausa=pausa, periodo=periodo)
        if disciplina:
            itens = [i for i in itens if textmatch.combina(i["disciplina"], disciplina)]
        return {"disciplinas": itens}

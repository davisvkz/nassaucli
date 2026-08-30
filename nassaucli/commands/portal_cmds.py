"""Comandos de área do portal: buscam um screen real e extraem os dados p/ JSON.

Cada comando é dirigido pelo mapa em `endpoints.py`. `--html` devolve o HTML
cru; `--text` força extração de texto visível. Nunca inventa dados: se o screen
redireciona/erra, reporta o status.

`register(app)` reconstitui, num único laço sobre `endpoints.SCREENS` (na
mesma ordem do dict — observável em `--help`), exatamente o que
`cli/registry.py::_screen_nodes()` fazia antes desta migração: telas sem
`group` viram comando na raiz; telas com `group` entram num sub-app criado na
posição da PRIMEIRA ocorrência daquele grupo (hoje só `"legado"`, e suas 6
entradas já são contíguas no dict — um único laço basta, sem o passo de
"fechar a lista de filhos" que o registry precisava).
"""

from typing import Optional
from urllib.parse import urlsplit

import typer

from nassaucli import endpoints, extract, screenparams
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy
from nassaucli.errors import CliError

DYNAMIC = {"valores", "segunda-chamada"}


def run_screen(name, overrides, ctx, *, html, text):
    try:
        spec = endpoints.get(name)
    except KeyError as exc:
        raise CliError(str(exc), 5) from exc

    host = spec.get("host", endpoints.DEFAULT_HOST)
    path = spec["path"]

    portal = ctx.obj.portal(host=host)

    if spec.get("resolver"):
        params = screenparams.resolver(spec["resolver"])(
            portal, {k: v for k, v in overrides.items() if v}, cache=ctx.obj.screen_param_cache
        )
        path = path.format(**params)

    resp = portal.get(path, host=host)

    raw_html = resp.text
    cmd = spec.get("cmd", name)

    quer_bruto = html or text
    if spec.get("externo") and not quer_bruto:
        final_host = urlsplit(str(resp.url)).netloc
        if final_host and final_host != host:
            return {
                "screen": cmd,
                "url": str(resp.url),
                "status": resp.status_code,
                "host_externo": final_host,
                "nota": "Tela redireciona para fora do portal; use --html/--text para o conteúdo.",
            }

    if html:
        return {"screen": cmd, "url": str(resp.url), "status": resp.status_code, "html": raw_html}

    strategy = "text" if text else spec.get("strategy", "auto")
    data = extract.extract(raw_html, strategy=strategy)
    data["screen"] = cmd
    data["url"] = str(resp.url)
    return data


def _register_static(parent, key, spec):
    cmd_name = spec.get("cmd", key)
    help_text = spec.get("help", cmd_name)

    def _cmd(
        ctx: typer.Context,
        html: bool = typer.Option(False, "--html", help="Retorna o HTML cru do screen."),
        text: bool = typer.Option(False, "--text", help="Força extração de texto visível."),
        account: Account = None,
        table: Table = False,
    ):
        return run_screen(key, {}, ctx, html=html, text=text)

    _cmd.__name__ = f"screen_{cmd_name.replace('-', '_')}"
    parent.command(cmd_name, cls=NassauCommand, help=help_text)(policy(policies.SCREEN)(_cmd))


def _register_valores(parent, spec):
    def valores(
        ctx: typer.Context,
        html: bool = typer.Option(False, "--html", help="Retorna o HTML cru do screen."),
        text: bool = typer.Option(False, "--text", help="Força extração de texto visível."),
        curso_edicao: Optional[str] = typer.Option(
            None, "--curso-edicao", help="Sobrescreve curso-edicao (padrão: descoberto na home).",
        ),
        periodo: Optional[str] = typer.Option(
            None, "--periodo", help="Sobrescreve periodo (padrão: descoberto na home).",
        ),
        coligada: Optional[str] = typer.Option(
            None, "--coligada", help="Sobrescreve coligada (padrão: descoberto na home).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        overrides = {"curso_edicao": curso_edicao, "periodo": periodo, "coligada": coligada}
        return run_screen("valores", overrides, ctx, html=html, text=text)

    parent.command("valores", cls=NassauCommand, help=spec.get("help", "valores"))(
        policy(policies.SCREEN)(valores)
    )


def _register_segunda_chamada(parent, spec):
    def segunda_chamada(
        ctx: typer.Context,
        html: bool = typer.Option(False, "--html", help="Retorna o HTML cru do screen."),
        text: bool = typer.Option(False, "--text", help="Força extração de texto visível."),
        coligada: Optional[str] = typer.Option(
            None, "--coligada", help="Sobrescreve coligada (padrão: descoberto na home).",
        ),
        idhabilitacaofilial: Optional[str] = typer.Option(
            None, "--idhabilitacaofilial",
            help="Sobrescreve idhabilitacaofilial (padrão: descoberto na home).",
        ),
        idperlet: Optional[str] = typer.Option(
            None, "--idperlet", help="Sobrescreve idperlet (padrão: descoberto na home).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        overrides = {
            "coligada": coligada, "idhabilitacaofilial": idhabilitacaofilial, "idperlet": idperlet,
        }
        return run_screen("segunda-chamada", overrides, ctx, html=html, text=text)

    parent.command("segunda-chamada", cls=NassauCommand, help=spec.get("help", "segunda-chamada"))(
        policy(policies.SCREEN)(segunda_chamada)
    )


def register(app: typer.Typer) -> None:
    legado_app = None
    for key, spec in endpoints.SCREENS.items():
        group = spec.get("group")
        parent = app
        if group:
            if legado_app is None:
                legado_app = typer.Typer(
                    cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
                    help=endpoints.GRUPOS.get(group, group),
                )
                app.add_typer(legado_app, name=group)
            parent = legado_app

        if key == "valores":
            _register_valores(parent, spec)
        elif key == "segunda-chamada":
            _register_segunda_chamada(parent, spec)
        else:
            _register_static(parent, key, spec)

"""Monta um `argparse.ArgumentParser` a partir da árvore declarativa
(`cli/registry.py::ROOT`) — mecanicamente, preservando a ordem de registro
das ações (`--help` e o golden de `tests/test_cli_surface.py` dependem
disso) e a assimetria de hoje: `_add_common` é a ÚLTIMA chamada em cada
parser que a usa, e só é usada onde `common=True`.
"""

import argparse

from nassaucli import __version__
from nassaucli.cli.spec import CommandSpec, GroupSpec


def _add_common(p) -> None:
    p.add_argument("--account", help="Conta a usar (padrão: ativa).")
    p.add_argument("--table", action="store_true", help="Saída em tabela em vez de JSON.")


def _set_defaults(p, spec) -> None:
    # `_spec` vai em TODO nó (mesmo sem handler próprio, ex.: `accounts
    # list`/`use`) — é como main() acha a ErrorPolicy do comando que de fato
    # rodou. Não aparece em `_actions` (é `set_defaults`, não `add_argument`),
    # então não afeta o golden da superfície da CLI.
    defaults = dict(spec.defaults)
    defaults["_spec"] = spec
    if spec.handler is not None:
        defaults["func"] = spec.handler
    p.set_defaults(**defaults)


def _add_command(sub, spec: CommandSpec):
    p = sub.add_parser(spec.name, help=spec.help)
    for arg in spec.args:
        arg.add_to(p)
    if spec.common:
        _add_common(p)
    _set_defaults(p, spec)
    return p


def _add_group(sub, spec: GroupSpec):
    p = sub.add_parser(spec.name, help=spec.help)
    gsub = p.add_subparsers(dest=spec.dest, required=spec.required)
    for cmd in spec.commands:
        _add_command(gsub, cmd)
    if spec.common:
        _add_common(p)
    _set_defaults(p, spec)
    return p


def build_parser(root) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nassau",
        description="CLI do Portal do Aluno UNINASSAU (reusa cookies do navegador).",
    )
    parser.add_argument("--version", action="version", version=f"nassau {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    for spec in root:
        if isinstance(spec, GroupSpec):
            _add_group(sub, spec)
        else:
            _add_command(sub, spec)
    return parser

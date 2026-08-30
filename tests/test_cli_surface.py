"""Congela a superfície inteira da CLI (comandos, flags, tipos, defaults,
help, ordem) contra um golden. Ver tests/tools/dump_surface.py para
regenerar — nunca automaticamente a partir do pytest.

Reescrito na migração pra `typer`: `build_parser()` agora devolve um
`click.Command` (via `typer.main.get_command`), não mais um
`argparse.ArgumentParser` — os testes abaixo refletem sobre `cmd.commands`
(um dict) em vez de `argparse._SubParsersAction`."""

import json
import os

from nassaucli import endpoints
from nassaucli.cli import build_parser
from tests._surface import describe_parser

GOLDEN = os.path.join(os.path.dirname(__file__), "golden", "cli_surface.json")


def test_cli_surface_matches_golden():
    got = describe_parser(build_parser())
    with open(GOLDEN, encoding="utf-8") as fh:
        want = json.load(fh)
    assert got == want


def test_screen_commands_cover_every_endpoints_entry():
    raiz = [n for n, spec in endpoints.SCREENS.items() if not spec.get("group")]
    legado = [n for n, spec in endpoints.SCREENS.items() if spec.get("group") == "legado"]
    assert len(raiz) == 19
    assert len(legado) == 6
    assert len(raiz) + len(legado) == 25


def _iter_leaf_paths(cmd, prefix=()):
    """Percorre a árvore, gerando (caminho, cmd) para cada folha."""
    commands = getattr(cmd, "commands", None)
    if not commands:
        yield prefix, cmd
        return
    yield prefix, cmd  # grupos "bare" também são caminhos válidos (ex.: `accounts`)
    for name, child in commands.items():
        yield from _iter_leaf_paths(child, prefix + (name,))


def test_every_command_path_is_parseable_and_has_account_and_table():
    root = build_parser()
    pairs = list(_iter_leaf_paths(root))
    # só folhas de verdade (sem subcomandos próprios) precisam ter --account/--table
    leaves = [(p, cmd) for p, cmd in pairs if not getattr(cmd, "commands", None)]
    assert len(leaves) >= 47
    checked = 0
    for path, cmd in leaves:
        param_names = {p.name for p in cmd.params}
        assert "account" in param_names, f"{path}: falta --account"
        assert "table" in param_names, f"{path}: falta --table"
        checked += 1
    assert checked == len(leaves)


def test_every_leaf_path_dispatches_to_a_callable():
    """Deliberadamente fraco: não nomeia handlers, só garante que existe um
    callback chamável em toda folha."""
    root = build_parser()
    pairs = list(_iter_leaf_paths(root))
    leaves = [(p, cmd) for p, cmd in pairs if not getattr(cmd, "commands", None)]
    for path, cmd in leaves:
        assert callable(getattr(cmd, "callback", None)), f"{path}: sem callback chamável"

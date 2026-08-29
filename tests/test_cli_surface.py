"""Congela a superfície inteira da CLI (comandos, flags, tipos, defaults,
help, ordem) contra um golden. Ver tests/tools/dump_surface.py para
regenerar — nunca automaticamente a partir do pytest."""

import argparse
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


def _iter_leaf_paths(parser, prefix=()):
    """Percorre a árvore, gerando (caminho, parser) para cada folha."""
    sub_action = next(
        (a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None
    )
    if sub_action is None:
        yield prefix, parser
        return
    yield prefix, parser  # grupos "bare" também são caminhos válidos (ex.: `accounts`)
    for name, child in sub_action.choices.items():
        yield from _iter_leaf_paths(child, prefix + (name,))


def _minimal_argv(path_parser_pairs):
    """Monta um argv mínimo (positionals dummy) para cada caminho folha."""
    for path, parser in path_parser_pairs:
        argv = list(path)
        for action in parser._actions:
            if (
                not action.option_strings
                and action.dest not in ("==SUPPRESS==",)
                and not isinstance(action, argparse._SubParsersAction)
                and not isinstance(action, argparse._HelpAction)
                and action.nargs not in ("?", "*", argparse.REMAINDER)
            ):
                argv.append("x")
        yield path, argv


def test_every_command_path_is_parseable_and_has_account_and_table():
    root = build_parser()
    pairs = list(_iter_leaf_paths(root))
    # só folhas de verdade (sem subparsers próprios) precisam parsear sozinhas
    leaves = [
        (p, parser)
        for p, parser in pairs
        if not any(isinstance(a, argparse._SubParsersAction) for a in parser._actions)
    ]
    assert len(leaves) >= 47
    checked = 0
    for path, argv in _minimal_argv(leaves):
        ns = build_parser().parse_args(argv)
        assert hasattr(ns, "account"), f"{path}: falta --account"
        assert hasattr(ns, "table"), f"{path}: falta --table"
        checked += 1
    assert checked == len(leaves)


def test_every_leaf_path_dispatches_to_a_callable():
    """Deliberadamente fraco: não nomeia handlers (o registry vai renomear
    todos), só garante que existe um `func` chamável."""
    root = build_parser()
    pairs = list(_iter_leaf_paths(root))
    leaves = [
        (p, parser)
        for p, parser in pairs
        if not any(isinstance(a, argparse._SubParsersAction) for a in parser._actions)
    ]
    for path, argv in _minimal_argv(leaves):
        ns = build_parser().parse_args(argv)
        assert callable(getattr(ns, "func", None)), f"{path}: sem handler chamável"

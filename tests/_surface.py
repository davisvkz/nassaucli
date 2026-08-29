"""Descrição estável e diffável de uma árvore argparse.

Usado para congelar a superfície inteira da CLI (nomes de comando, flags,
tipos, defaults, obrigatoriedade, help) num golden JSON, de forma que uma
mudança acidental durante a refatoração para o registry declarativo falhe
alto e claro.
"""

import argparse
from typing import Any, Dict, List, Optional


def _jsonable(value: Any) -> Any:
    if value is argparse.SUPPRESS:
        return "==SUPPRESS=="
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    # Nunca repr(): esconderia mudança de tipo (ex.: int 8 -> "8").
    raise TypeError(f"valor não serializável na superfície: {value!r}")


def _describe_action(action: argparse.Action) -> Optional[Dict[str, Any]]:
    if isinstance(action, argparse._HelpAction):
        return None
    if isinstance(action, argparse._VersionAction):
        return {"kind": "version", "option_strings": list(action.option_strings)}
    if isinstance(action, argparse._SubParsersAction):
        return None  # tratado separadamente por describe_parser
    return {
        "kind": type(action).__name__,
        "option_strings": list(action.option_strings),
        "dest": action.dest,
        "nargs": action.nargs,
        "const": _jsonable(action.const),
        "default": _jsonable(action.default),
        "type": None if action.type is None else getattr(action.type, "__name__", str(action.type)),
        "choices": None if action.choices is None else [_jsonable(c) for c in action.choices],
        "required": action.required,
        "metavar": action.metavar,
        "help": action.help,
    }


def describe_parser(parser: argparse.ArgumentParser) -> Dict[str, Any]:
    """Descreve um `ArgumentParser`, recursando em seus subparsers."""

    actions: List[Dict[str, Any]] = []
    subparsers_action = None
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            subparsers_action = action
            continue
        desc = _describe_action(action)
        if desc is not None:
            actions.append(desc)

    out: Dict[str, Any] = {"actions": actions, "subparsers": None}
    if subparsers_action is not None:
        seen_ids = {}
        children = []
        for name, child_parser in subparsers_action.choices.items():
            child_id = id(child_parser)
            if child_id in seen_ids:
                children.append({"name": name, "alias_of": seen_ids[child_id]})
                continue
            seen_ids[child_id] = name
            children.append({"name": name, "parser": describe_parser(child_parser)})
        out["subparsers"] = {
            "dest": subparsers_action.dest,
            "required": subparsers_action.required,
            "children": children,
        }
    return out

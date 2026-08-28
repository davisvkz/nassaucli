"""Renderização de saída: JSON por padrão, --table para leitura humana."""

import json
import sys
from typing import Any


def emit(data: Any, table: bool = False) -> None:
    if table:
        _emit_table(data)
    else:
        json.dump(data, sys.stdout, ensure_ascii=False, indent=2, default=str)
        sys.stdout.write("\n")


def error(message: str, code: int = 1) -> int:
    json.dump({"error": message}, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return code


def _emit_table(data: Any) -> None:
    rows = _as_rows(data)
    if rows is None:
        # Não tabelável: cai para JSON.
        json.dump(data, sys.stdout, ensure_ascii=False, indent=2, default=str)
        sys.stdout.write("\n")
        return
    if not rows:
        sys.stdout.write("(vazio)\n")
        return

    cols = []
    for row in rows:
        for k in row:
            if k not in cols:
                cols.append(k)
    widths = {c: len(str(c)) for c in cols}
    for row in rows:
        for c in cols:
            widths[c] = max(widths[c], len(_cell(row.get(c))))

    header = "  ".join(str(c).ljust(widths[c]) for c in cols)
    sys.stdout.write(header + "\n")
    sys.stdout.write("  ".join("-" * widths[c] for c in cols) + "\n")
    for row in rows:
        sys.stdout.write("  ".join(_cell(row.get(c)).ljust(widths[c]) for c in cols) + "\n")


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return str(v)


def _as_rows(data: Any):
    if isinstance(data, list) and all(isinstance(x, dict) for x in data):
        return data
    if isinstance(data, dict):
        # dict com uma lista de dicts dentro? usa ela.
        for v in data.values():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                return v
        return [data]
    return None

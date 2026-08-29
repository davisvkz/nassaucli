"""Regenera tests/golden/cli_surface.json a partir do parser atual.

Rodar manualmente:

    uv run --with-editable . python -m tests.tools.dump_surface > tests/golden/cli_surface.json

NÃO existe flag de pytest para regenerar isto automaticamente — de propósito:
uma rede de caracterização que se auto-atualiza deixa de proteger nada.
"""

import json
import sys

from nassaucli.cli import build_parser

sys.path.insert(0, ".")
from tests._surface import describe_parser  # noqa: E402


def main():
    parser = build_parser()
    data = describe_parser(parser)
    json.dump(data, sys.stdout, indent=2, ensure_ascii=False, sort_keys=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()

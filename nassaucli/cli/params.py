"""Os dois flags comuns a toda folha da árvore, como aliases reusáveis —
para não repetir o texto de help (byte-idêntico ao de hoje) em cada
assinatura de comando.

`--account`/`--table` continuam sendo os ÚLTIMOS dois parâmetros de cada
função de comando (mesma posição que `_add_common` garantia no argparse:
depois de tudo o mais, na mesma ordem observável em `--help`)."""

from typing import Annotated, Optional

import typer

Account = Annotated[
    Optional[str], typer.Option("--account", help="Conta a usar (padrão: ativa).")
]
Table = Annotated[
    bool, typer.Option("--table", help="Saída em tabela em vez de JSON.")
]

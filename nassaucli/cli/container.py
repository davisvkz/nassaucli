"""Composition root: constrói e memoiza os colaboradores que os handlers
precisam, para que `get_client(account)` não precise ser chamado (e
`table=...` não precise ser passado) em cada handler manualmente.

Recebe `account`/`table` diretos (não mais um `argparse.Namespace`) — desde
a migração para `typer`, é `NassauCommand.invoke` (em `cli/runtime.py`) quem
lê os dois flags já parseados e constrói isto uma vez por comando.

Escopo deste passo: só o que os handlers de hoje realmente usam —
`.portal()` (substitui `auth.get_client`) e `.build_client()` (substitui a
construção direta de `transport.Client` em `auth_cmds._probe`). Um
`SessionFactory`/`Portal` protocol formal, `.ava()`, `.scorm_mirror()` etc.
ficam para quando os colaboradores que eles injetariam existirem de fato
(as fases de `domain`/`infra` mais à frente no plano) — inventá-los agora
seria abstração especulativa sem consumidor.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from nassaucli.constants import DEFAULT_HOST
from nassaucli.infra.http.portal import Portal
from nassaucli.render import renderer_for


@dataclass
class Container:
    account: Optional[str] = None
    table: bool = False
    _portals: Dict[Tuple[Optional[str], str], Portal] = field(default_factory=dict)
    _screen_param_cache: Dict[Optional[str], Dict[str, str]] = field(default_factory=dict)

    @property
    def renderer(self):
        return renderer_for(bool(self.table))

    def portal(self, host: str = DEFAULT_HOST) -> Portal:
        """Substitui `auth.get_client(account, host=host)`. Memoizado
        por (account, host): duas chamadas do mesmo handler para o mesmo
        host reusam a mesma sessão em vez de reconstruir o Client."""
        key = (self.account, host)
        if key not in self._portals:
            self._portals[key] = Portal(account=self.account, host=host)
        return self._portals[key]

    def build_client(self, cookies=None, host: str = DEFAULT_HOST):
        """Substitui a construção direta de `transport.Client` em
        `auth_cmds._probe` — usada para validar cookies ainda não salvos
        (login/whoami), por isso não passa por `.portal()` (que exige
        uma sessão já persistida)."""
        from nassaucli.infra.http.client import Client

        return Client(cookies=cookies, host=host)

    @property
    def screen_param_cache(self) -> Dict[Optional[str], Dict[str, str]]:
        """Substitui `screenparams._cache` (global de módulo, nunca
        invalidado, compartilhado entre contas). Escopado ao Container —
        uma execução do CLI, um cache — mesma vida útil que o global tinha
        na prática, agora explícita."""
        return self._screen_param_cache

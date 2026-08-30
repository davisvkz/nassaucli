"""Comandos do AVA (sala de aula virtual — Ser Connect).

A orquestração de download (baixar uma disciplina inteira: vídeos,
arquivos, SCORM) mora em `nassaucli/ava_download.py` — este módulo só
traduz args de CLI pra chamadas nela e trata os casos de erro/validação
específicos de cada subcomando.
"""

import enum
import sys
import time
from datetime import date, timedelta
from typing import List, Optional

import typer

from nassaucli import ava as ava_mod
from nassaucli import ava_download
from nassaucli import disciplinas as disc_mod
from nassaucli.cli import errors as policies
from nassaucli.cli.params import Account, Table
from nassaucli.cli.runtime import NassauCommand, OrderedGroup, policy
from nassaucli.errors import CliError
from nassaucli.infra.storage import session_store
from nassaucli.output import emit


def _ava(ctx):
    account = ctx.obj.account or session_store.active_account()
    portal = ctx.obj.portal()
    return ava_mod.AVA(portal, account=account)


class Tipo(str, enum.Enum):
    video = "video"
    arquivo = "arquivo"
    scorm = "scorm"
    todos = "todos"


def _mes_corrente():
    """(início, fim) do mês corrente, como fallback quando --de/--ate faltam."""
    hoje = date.today()
    inicio = hoje.replace(day=1)
    fim = date(hoje.year + (hoje.month == 12), (hoje.month % 12) + 1, 1) - timedelta(days=1)
    return inicio.isoformat(), fim.isoformat()


def register(app: typer.Typer) -> None:
    ava_app = typer.Typer(
        cls=OrderedGroup, add_completion=False, pretty_exceptions_enable=False,
        help="Sala de aula virtual (AVA / Ser Connect).",
    )
    app.add_typer(ava_app, name="ava")

    @ava_app.command(
        "login", cls=NassauCommand, help="Autentica no AVA e mostra a disciplina atual.",
    )
    @policy(policies.AVA)
    def login(ctx: typer.Context, account: Account = None, table: Table = False):
        ava = _ava(ctx)
        ava.prime()
        if not ava.has_ava_cookie():
            raise CliError(
                "Não foi possível autenticar no AVA (cookie ubiqua ausente). "
                "Faça login no navegador e rode `nassau login`.",
                3,
            )
        disc = ava.discipline(light=True)
        return {"ok": True, "ava": "serconnect", "disciplina_atual": {
            "uuid": disc.get("uuid"), "name": disc.get("name"), "code": disc.get("code"),
        }}

    @ava_app.command(
        "whoami", cls=NassauCommand,
        help="Identidade autenticada no Ser Connect (alias, matrícula, e-mail).",
    )
    @policy(policies.AVA)
    def whoami(ctx: typer.Context, account: Account = None, table: Table = False):
        """Identidade autenticada no Ser Connect (`AVA.me()`), achada numa
        varredura de rede — não deve ser confundida com `nassau whoami` (que
        valida a sessão do portal `aluno.uninassau.edu.br`, um sistema diferente)."""
        return _ava(ctx).me()

    @ava_app.command("disciplina", cls=NassauCommand, help="Disciplina atual (árvore de conteúdo).")
    @policy(policies.AVA)
    def disciplina(
        ctx: typer.Context,
        light: bool = typer.Option(False, "--light", help="Versão enxuta (sem a árvore)."),
        account: Account = None,
        table: Table = False,
    ):
        return _ava(ctx).discipline(light=light)

    @ava_app.command("unidades", cls=NassauCommand, help="Lista as unidades da disciplina atual.")
    @policy(policies.AVA)
    def unidades(ctx: typer.Context, account: Account = None, table: Table = False):
        disc = _ava(ctx).discipline()
        return ava_mod.iter_units(disc)

    @ava_app.command(
        "conteudo", cls=NassauCommand,
        help="Lista conteúdos (vídeos/arquivos); --unidade p/ detalhe.",
    )
    @policy(policies.AVA)
    def conteudo(
        ctx: typer.Context,
        unidade: Optional[str] = typer.Option(
            None, "--unidade", help="UUID da unidade para listar vídeos/SCORM.",
        ),
        account: Account = None,
        table: Table = False,
    ):
        ava = _ava(ctx)
        if unidade:
            unit = ava.unit(unidade)
            return {"unidade": unit.get("name"), "videos": unit.get("videos", []),
                    "scorm": unit.get("scorm")}
        disc = ava.discipline()
        return ava_mod.iter_leaves(disc)

    @ava_app.command("progresso", cls=NassauCommand, help="Progresso na disciplina.")
    @policy(policies.AVA)
    def progresso(ctx: typer.Context, account: Account = None, table: Table = False):
        return _ava(ctx).progress()

    @ava_app.command("professores", cls=NassauCommand, help="Professores/mediadores da disciplina.")
    @policy(policies.AVA)
    def professores(ctx: typer.Context, account: Account = None, table: Table = False):
        return _ava(ctx).teachers()

    @ava_app.command(
        "desempenho", cls=NassauCommand,
        help="Notas por atividade avaliativa (AV1/AV2/AOL...) e pendências, via AVA.",
    )
    @policy(policies.AVA)
    def desempenho(ctx: typer.Context, account: Account = None, table: Table = False):
        return _ava(ctx).my_performance()

    @ava_app.command(
        "progresso-geral", cls=NassauCommand,
        help="Progresso + professor principal de cada disciplina com conteúdo no AVA "
             "(sem precisar trocar de disciplina).",
    )
    @policy(policies.AVA)
    def progresso_geral(ctx: typer.Context, account: Account = None, table: Table = False):
        return _ava(ctx).disciplines_owned()

    @ava_app.command(
        "calendario", cls=NassauCommand,
        help="Marcadores do calendário por dia (--de/--ate; padrão: mês corrente).",
    )
    @policy(policies.AVA)
    def calendario(
        ctx: typer.Context,
        de: Optional[str] = typer.Option(
            None, "--de", help="start_date (YYYY-MM-DD); padrão: início do mês corrente.",
        ),
        ate: Optional[str] = typer.Option(
            None, "--ate", help="end_date (YYYY-MM-DD); padrão: fim do mês corrente.",
        ),
        account: Account = None,
        table: Table = False,
    ):
        if not de or not ate:
            de_default, ate_default = _mes_corrente()
            de, ate = de or de_default, ate or ate_default
        return _ava(ctx).calendar(de, ate)

    @ava_app.command(
        "avaliacoes", cls=NassauCommand,
        help="Avaliações/provas (/calendar/assessments; --de/--ate, padrão: mês corrente).",
    )
    @policy(policies.AVA)
    def avaliacoes(
        ctx: typer.Context,
        de: Optional[str] = typer.Option(
            None, "--de", help="start_date (YYYY-MM-DD); padrão: início do mês corrente.",
        ),
        ate: Optional[str] = typer.Option(
            None, "--ate", help="end_date (YYYY-MM-DD); padrão: fim do mês corrente.",
        ),
        account: Account = None,
        table: Table = False,
    ):
        """`/calendar/assessments` — avaliações/provas da disciplina (ver docstring
        de `ava.calendar_events`: `/calendar/summary` só traz marcadores, não isto)."""
        if not de or not ate:
            de_default, ate_default = _mes_corrente()
            de, ate = de or de_default, ate or ate_default
        return _ava(ctx).calendar_events("assessments", de, ate)

    @ava_app.command(
        "sofia", cls=NassauCommand, help="Link de acesso ao plano de estudos Sofia (LTI).",
    )
    @policy(policies.AVA)
    def sofia(ctx: typer.Context, account: Account = None, table: Table = False):
        return _ava(ctx).sofia()

    @ava_app.command(
        "mural", cls=NassauCommand,
        help="Avisos/recados do professor na disciplina atual (não é o fórum).",
    )
    @policy(policies.AVA)
    def mural(ctx: typer.Context, account: Account = None, table: Table = False):
        """Mural de avisos da disciplina atual (`AVA.notices()`) — não confundir
        com `nassau ava forum`, que é o fórum de discussão dos alunos."""
        return _ava(ctx).notices()

    @ava_app.command(
        "forum", cls=NassauCommand,
        help="Sem uuid: lista tópicos do fórum. Com uuid: tópico + respostas.",
    )
    @policy(policies.AVA)
    def forum(
        ctx: typer.Context,
        uuid: Optional[str] = typer.Argument(
            None, help="UUID do tópico a ver (de `ava forum`); omitido, lista os tópicos.",
        ),
        unidade: Optional[str] = typer.Option(
            None, "--unidade", help="UUID da unidade (padrão: fórum geral da disciplina).",
        ),
        busca: Optional[str] = typer.Option(
            None, "--busca", help="Filtro de texto no título/descrição.",
        ),
        pagina: int = typer.Option(1, "--pagina", help="Página (padrão: 1)."),
        limite: int = typer.Option(10, "--limite", help="Itens por página (padrão: 10)."),
        account: Account = None,
        table: Table = False,
    ):
        ava = _ava(ctx)
        if uuid:
            topico = ava.thread(uuid)
            respostas = ava.thread_replies(uuid)
            return {"topico": topico, "respostas": respostas}
        return ava.threads(
            unit_uuid=unidade or "general", search=busca or "", page=pagina, limit=limite,
        )

    @ava_app.command("tutoriais", cls=NassauCommand, help="Tutoriais.")
    @policy(policies.AVA)
    def tutoriais(ctx: typer.Context, account: Account = None, table: Table = False):
        return _ava(ctx).tutorials()

    @ava_app.command(
        "weblinks", cls=NassauCommand,
        help="Resolve um link externo (uuid de folha WEBLINK/LTI, de `ava conteudo`).",
    )
    @policy(policies.AVA)
    def weblinks(
        ctx: typer.Context,
        uuid: str = typer.Argument(help="UUID da folha WEBLINK/LTI."),
        account: Account = None,
        table: Table = False,
    ):
        """Resolve uma folha WEBLINK/LTI (uuid de `ava conteudo`) — não lista
        todas: `AVA.weblinks()` sem uuid sempre foi `NOT_FOUND`, achado corrigindo
        o path pra `/weblinks/{uuid}` (ver docstring do método)."""
        return _ava(ctx).weblinks(uuid)

    @ava_app.command("raw", cls=NassauCommand, help="GET cru em um path da API de conteúdo do AVA.")
    @policy(policies.AVA)
    def raw(
        ctx: typer.Context,
        path: str = typer.Argument(help="ex.: /discipline  ou  /units/<uuid>"),
        account: Account = None,
        table: Table = False,
    ):
        return _ava(ctx).raw(path)

    @ava_app.command(
        "disciplinas", cls=NassauCommand,
        help="Lista as disciplinas matriculadas no semestre (via portal).",
    )
    @policy(policies.AVA)
    def disciplinas(
        ctx: typer.Context,
        paginas: int = typer.Option(
            8, "--paginas", help="Máximo de páginas da lista a percorrer (padrão: 8).",
        ),
        pausa: float = typer.Option(
            0.8, "--pausa", help="Segundos entre requests ao portal (padrão: 0.8).",
        ),
        account: Account = None,
        table: Table = False,
    ):
        """Lista as disciplinas matriculadas no semestre (via MeuCursoHome.aspx)."""
        ava = _ava(ctx)
        linhas = disc_mod.listar(ava.portal, max_paginas=paginas, pausa=pausa)
        if not linhas:
            raise CliError("Nenhuma disciplina encontrada em MeuCursoHome.aspx.", 4)
        atual = {}
        try:
            atual = ava.discipline(light=True) or {}
        except ava_mod.AVAError:
            pass
        for l in linhas:
            l["atual"] = disc_mod.combina(l["nome"], atual.get("name") or "")
            l["iniciada"] = None  # só sabemos de fato ao tentar trocar
        return linhas

    @ava_app.command("trocar", cls=NassauCommand, help="Troca a disciplina atual do AVA pelo nome.")
    @policy(policies.AVA)
    def trocar(
        ctx: typer.Context,
        nome: str = typer.Argument(help="Nome (ou trecho) da disciplina, como aparece no portal."),
        pausa: float = typer.Option(0.8, "--pausa", help="Segundos entre requests."),
        account: Account = None,
        table: Table = False,
    ):
        """Troca a disciplina atual do AVA pelo nome informado."""
        ava = _ava(ctx)
        r = ava.trocar_disciplina(nome, pausa=pausa)
        return {"ok": True,
                "de": {"uuid": r["anterior"].get("uuid"), "name": r["anterior"].get("name")},
                "para": {"uuid": r["atual"].get("uuid"), "name": r["atual"].get("name")}}

    @ava_app.command(
        "baixar", cls=NassauCommand,
        help="Baixa vídeos (MP4) e arquivos (PDF/ebook) para uma pasta.",
    )
    @policy(policies.AVA_DOWNLOAD)
    def baixar(
        ctx: typer.Context,
        unidade: Optional[str] = typer.Option(None, "--unidade", help="UUID da unidade a baixar."),
        tudo: bool = typer.Option(
            False, "--tudo", help="Baixa todas as unidades da disciplina.",
        ),
        todas_disciplinas: bool = typer.Option(
            False, "--todas-disciplinas",
            help="Baixa TODAS as disciplinas matriculadas (troca a atual no portal).",
        ),
        disciplina: Optional[List[str]] = typer.Option(
            None, "--disciplina", metavar="NOME",
            help="Com --todas-disciplinas: só as que casam com NOME (repetível).",
        ),
        paginas: int = typer.Option(
            8, "--paginas", help="Máximo de páginas da lista de disciplinas (padrão: 8).",
        ),
        pausa: float = typer.Option(
            0.8, "--pausa", help="Segundos entre trocas de disciplina (padrão: 0.8).",
        ),
        tipo: Tipo = typer.Option(Tipo.todos, "--tipo", help="O que baixar (padrão: todos)."),
        saida: str = typer.Option("./aulas", "--saida", help="Pasta de saída (padrão: ./aulas)."),
        quality: str = typer.Option(
            "max", "--quality", help="Resolução do vídeo: max|1080p|720p|480p.",
        ),
        account: Account = None,
        table: Table = False,
    ):
        if todas_disciplinas:
            if unidade:
                raise CliError("--unidade não faz sentido com --todas-disciplinas.", 2)
            return _baixar_todas(
                ctx, disciplina=disciplina, paginas=paginas, pausa=pausa, tipo=tipo,
                saida=saida, quality=quality, table=table,
            )

        ava = _ava(ctx)
        if not unidade and not tudo:
            raise CliError("Informe --unidade <uuid>, --tudo ou --todas-disciplinas.", 2)
        disc = ava.discipline()
        return ava_download.baixar_disciplina(
            ava, disc, unidade=unidade, tipo=tipo.value, saida=saida, quality=quality,
        )


def _baixar_todas(ctx, *, disciplina, paginas, pausa, tipo, saida, quality, table) -> int:
    ava = _ava(ctx)
    linhas = disc_mod.listar(ava.portal, max_paginas=paginas, pausa=pausa)
    if not linhas:
        raise CliError("Nenhuma disciplina encontrada em MeuCursoHome.aspx.", 4)

    nomes = [l["nome"] for l in linhas]
    if disciplina:
        nomes = [n for n in nomes if any(disc_mod.combina(n, p) for p in disciplina)]
        if not nomes:
            raise CliError("Nenhuma disciplina casou com --disciplina.", 2)

    resumo, falhas, uuids_vistos = [], 0, {}
    for i, nome in enumerate(nomes, 1):
        sys.stderr.write(f"\n=== [{i}/{len(nomes)}] {nome}\n")
        try:
            troca = ava.trocar_disciplina(nome, pausa=pausa)
            atual = troca["atual"] or {}
            uuid_ = atual.get("uuid")
            if uuid_ and uuid_ in uuids_vistos:
                raise ava_mod.AVAError(
                    f"O AVA devolveu a mesma disciplina de '{uuids_vistos[uuid_]}' "
                    f"(uuid {uuid_}); a troca para '{nome}' não pegou."
                )
            uuids_vistos[uuid_] = nome
            # `troca["atual"]` é a versão "light" (só p/ conferir a troca);
            # iter_units/iter_leaves precisam da árvore completa.
            disc_completa = ava.discipline()
            item = ava_download.baixar_disciplina(
                ava, disc_completa, tipo=tipo.value, saida=saida, quality=quality,
            )
            item["status"] = "ok"
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # isolamento: uma disciplina não derruba as outras
            falhas += 1
            item = {"disciplina": nome, "status": "erro", "erro": f"{type(exc).__name__}: {exc}"}
            sys.stderr.write(f"[falhou] {nome}: {exc}\n")
        resumo.append(item)
        time.sleep(pausa)

    emit({"disciplinas": len(nomes), "falhas": falhas, "saida": saida, "resultado": resumo},
         table=table)
    return 0 if falhas == 0 else 4

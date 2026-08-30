"""Comandos do AVA (sala de aula virtual — Ser Connect).

A orquestração de download (baixar uma disciplina inteira: vídeos,
arquivos, SCORM) mora em `nassaucli/ava_download.py` — este módulo só
traduz args de CLI pra chamadas nela e trata os casos de erro/validação
específicos de cada subcomando.
"""

import sys
import time
from datetime import date, timedelta

from nassaucli import ava as ava_mod
from nassaucli import ava_download
from nassaucli import disciplinas as disc_mod
from nassaucli.errors import CliError
from nassaucli.infra.storage import session_store
from nassaucli.output import emit


def _ava(ctx):
    args = ctx.args
    account = args.account or session_store.active_account()
    portal = ctx.c.portal()
    return ava_mod.AVA(portal, account=account)


def _run(ctx, fn):
    return fn(_ava(ctx))


# --- comandos simples ---

def cmd_login(ctx):
    def go(ava):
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
    return _run(ctx, go)


def cmd_whoami(ctx):
    """Identidade autenticada no Ser Connect (`AVA.me()`), achada numa
    varredura de rede — não deve ser confundida com `nassau whoami` (que
    valida a sessão do portal `aluno.uninassau.edu.br`, um sistema diferente)."""
    return _run(ctx, lambda a: a.me())


def cmd_disciplina(ctx):
    return _run(ctx, lambda a: a.discipline(light=ctx.args.light))


def cmd_unidades(ctx):
    def go(ava):
        disc = ava.discipline()
        return ava_mod.iter_units(disc)
    return _run(ctx, go)


def cmd_conteudo(ctx):
    args = ctx.args

    def go(ava):
        if args.unidade:
            unit = ava.unit(args.unidade)
            return {"unidade": unit.get("name"), "videos": unit.get("videos", []),
                    "scorm": unit.get("scorm")}
        disc = ava.discipline()
        return ava_mod.iter_leaves(disc)
    return _run(ctx, go)


def cmd_progresso(ctx):
    return _run(ctx, lambda a: a.progress())


def cmd_professores(ctx):
    return _run(ctx, lambda a: a.teachers())


def cmd_desempenho(ctx):
    return _run(ctx, lambda a: a.my_performance())


def cmd_progresso_geral(ctx):
    return _run(ctx, lambda a: a.disciplines_owned())


def _mes_corrente():
    """(início, fim) do mês corrente, como fallback quando --de/--ate faltam."""
    hoje = date.today()
    inicio = hoje.replace(day=1)
    fim = date(hoje.year + (hoje.month == 12), (hoje.month % 12) + 1, 1) - timedelta(days=1)
    return inicio.isoformat(), fim.isoformat()


def cmd_calendario(ctx):
    args = ctx.args
    de, ate = args.de, args.ate
    if not de or not ate:
        de_default, ate_default = _mes_corrente()
        de, ate = de or de_default, ate or ate_default
    return _run(ctx, lambda a: a.calendar(de, ate))


def cmd_avaliacoes(ctx):
    """`/calendar/assessments` — avaliações/provas da disciplina (ver docstring
    de `ava.calendar_events`: `/calendar/summary` só traz marcadores, não isto)."""
    args = ctx.args
    de, ate = args.de, args.ate
    if not de or not ate:
        de_default, ate_default = _mes_corrente()
        de, ate = de or de_default, ate or ate_default
    return _run(ctx, lambda a: a.calendar_events("assessments", de, ate))


def cmd_sofia(ctx):
    return _run(ctx, lambda a: a.sofia())


def cmd_forum(ctx):
    """Sem `uuid`: lista os tópicos. Com `uuid`: mostra o tópico + respostas."""
    args = ctx.args
    if args.uuid:
        def go(ava):
            topico = ava.thread(args.uuid)
            respostas = ava.thread_replies(args.uuid)
            return {"topico": topico, "respostas": respostas}
        return _run(ctx, go)
    return _run(ctx, lambda a: a.threads(
        unit_uuid=args.unidade or "general", search=args.busca or "",
        page=args.pagina, limit=args.limite,
    ))


def cmd_mural(ctx):
    """Mural de avisos da disciplina atual (`AVA.notices()`) — não confundir
    com `nassau ava forum`, que é o fórum de discussão dos alunos."""
    return _run(ctx, lambda a: a.notices())


def cmd_tutoriais(ctx):
    return _run(ctx, lambda a: a.tutorials())


def cmd_weblinks(ctx):
    """Resolve uma folha WEBLINK/LTI (uuid de `ava conteudo`) — não lista
    todas: `AVA.weblinks()` sem uuid sempre foi `NOT_FOUND`, achado corrigindo
    o path pra `/weblinks/{uuid}` (ver docstring do método)."""
    return _run(ctx, lambda a: a.weblinks(ctx.args.uuid))


def cmd_raw(ctx):
    return _run(ctx, lambda a: a.raw(ctx.args.path))


def cmd_disciplinas(ctx):
    """Lista as disciplinas matriculadas no semestre (via MeuCursoHome.aspx)."""
    args = ctx.args

    def go(ava):
        linhas = disc_mod.listar(ava.portal, max_paginas=args.paginas, pausa=args.pausa)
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
    return _run(ctx, go)


def cmd_trocar(ctx):
    """Troca a disciplina atual do AVA pelo nome informado."""
    args = ctx.args

    def go(ava):
        r = ava.trocar_disciplina(args.nome, pausa=args.pausa)
        return {"ok": True,
                "de": {"uuid": r["anterior"].get("uuid"), "name": r["anterior"].get("name")},
                "para": {"uuid": r["atual"].get("uuid"), "name": r["atual"].get("name")}}
    return _run(ctx, go)


# --- download ---

def cmd_baixar(ctx):
    args = ctx.args
    if getattr(args, "todas_disciplinas", False):
        if args.unidade:
            raise CliError("--unidade não faz sentido com --todas-disciplinas.", 2)
        return _baixar_todas(ctx)

    def go(ava):
        if not args.unidade and not args.tudo:
            raise CliError("Informe --unidade <uuid>, --tudo ou --todas-disciplinas.", 2)
        disc = ava.discipline()
        return ava_download.baixar_disciplina(ava, disc, unidade=args.unidade, tipo=args.tipo,
                                              saida=args.saida, quality=args.quality)
    return _run(ctx, go)


def _baixar_todas(ctx):
    args = ctx.args

    def go(ava):
        linhas = disc_mod.listar(ava.portal, max_paginas=args.paginas, pausa=args.pausa)
        if not linhas:
            raise CliError("Nenhuma disciplina encontrada em MeuCursoHome.aspx.", 4)

        nomes = [l["nome"] for l in linhas]
        if args.disciplina:
            nomes = [n for n in nomes
                     if any(disc_mod.combina(n, p) for p in args.disciplina)]
            if not nomes:
                raise CliError("Nenhuma disciplina casou com --disciplina.", 2)

        resumo, falhas, uuids_vistos = [], 0, {}
        for i, nome in enumerate(nomes, 1):
            sys.stderr.write(f"\n=== [{i}/{len(nomes)}] {nome}\n")
            try:
                troca = ava.trocar_disciplina(nome, pausa=args.pausa)
                atual = troca["atual"] or {}
                uuid = atual.get("uuid")
                if uuid and uuid in uuids_vistos:
                    raise ava_mod.AVAError(
                        f"O AVA devolveu a mesma disciplina de '{uuids_vistos[uuid]}' "
                        f"(uuid {uuid}); a troca para '{nome}' não pegou."
                    )
                uuids_vistos[uuid] = nome
                # `troca["atual"]` é a versão "light" (só p/ conferir a troca);
                # iter_units/iter_leaves precisam da árvore completa.
                disc_completa = ava.discipline()
                item = ava_download.baixar_disciplina(ava, disc_completa, tipo=args.tipo,
                                                       saida=args.saida, quality=args.quality)
                item["status"] = "ok"
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # isolamento: uma disciplina não derruba as outras
                falhas += 1
                item = {"disciplina": nome, "status": "erro",
                        "erro": f"{type(exc).__name__}: {exc}"}
                sys.stderr.write(f"[falhou] {nome}: {exc}\n")
            resumo.append(item)
            time.sleep(args.pausa)

        emit({"disciplinas": len(nomes), "falhas": falhas, "saida": args.saida,
              "resultado": resumo}, table=args.table)
        return 0 if falhas == 0 else 4
    return _run(ctx, go)

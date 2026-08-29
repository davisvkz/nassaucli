"""Comandos do AVA (sala de aula virtual — Ser Connect)."""

import os
import re
import sys
import time
from urllib.parse import urlparse

from nassaucli import ava as ava_mod
from nassaucli import disciplinas as disc_mod
from nassaucli import media
from nassaucli import session as session_store
from nassaucli.auth import NoSessionError, get_client
from nassaucli.output import emit, error
from nassaucli.transport import AuthExpiredError, TransportError


def _ava(args):
    account = args.account or session_store.active_account()
    portal = get_client(account)
    return ava_mod.AVA(portal, account=account)


def _run(args, fn):
    try:
        ava = _ava(args)
    except NoSessionError as exc:
        return error(str(exc), 3)
    try:
        return fn(ava)
    except AuthExpiredError as exc:
        return error(str(exc), 3)
    except (ava_mod.AVAError, disc_mod.DisciplinaError, TransportError) as exc:
        return error(str(exc), 4)


# --- comandos simples ---

def cmd_login(args):
    def go(ava):
        ava.prime()
        if not ava.has_ava_cookie():
            return error("Não foi possível autenticar no AVA (cookie ubiqua ausente). "
                         "Faça login no navegador e rode `nassau login-cookie`.", 3)
        disc = ava.discipline(light=True)
        emit({"ok": True, "ava": "serconnect", "disciplina_atual": {
            "uuid": disc.get("uuid"), "name": disc.get("name"), "code": disc.get("code"),
        }}, table=args.table)
        return 0
    return _run(args, go)


def cmd_disciplina(args):
    return _run(args, lambda a: (emit(a.discipline(light=args.light), table=args.table), 0)[1])


def cmd_unidades(args):
    def go(ava):
        disc = ava.discipline()
        emit(ava_mod.iter_units(disc), table=args.table)
        return 0
    return _run(args, go)


def cmd_conteudo(args):
    def go(ava):
        if args.unidade:
            unit = ava.unit(args.unidade)
            leaves = []
            for v in unit.get("videos", []):
                leaves.append({"type": "VIDEO", "uuid": v.get("uuid"),
                               "name": v.get("name"), "url": v.get("url"),
                               "unit_uuid": args.unidade, "unit_name": unit.get("name")})
            emit({"unidade": unit.get("name"), "videos": unit.get("videos", []),
                  "scorm": unit.get("scorm")}, table=args.table)
            return 0
        disc = ava.discipline()
        emit(ava_mod.iter_leaves(disc), table=args.table)
        return 0
    return _run(args, go)


def cmd_progresso(args):
    return _run(args, lambda a: (emit(a.progress(), table=args.table), 0)[1])


def cmd_professores(args):
    return _run(args, lambda a: (emit(a.teachers(), table=args.table), 0)[1])


def cmd_calendario(args):
    return _run(args, lambda a: (emit(a.calendar(args.data or ""), table=args.table), 0)[1])


def cmd_tutoriais(args):
    return _run(args, lambda a: (emit(a.tutorials(), table=args.table), 0)[1])


def cmd_weblinks(args):
    return _run(args, lambda a: (emit(a.weblinks(), table=args.table), 0)[1])


def cmd_raw(args):
    return _run(args, lambda a: (emit(a.raw(args.path), table=args.table), 0)[1])


def cmd_disciplinas(args):
    """Lista as disciplinas matriculadas no semestre (via MeuCursoHome.aspx)."""
    def go(ava):
        linhas = disc_mod.listar(ava.portal, max_paginas=args.paginas, pausa=args.pausa)
        if not linhas:
            return error("Nenhuma disciplina encontrada em MeuCursoHome.aspx.", 4)
        atual = {}
        try:
            atual = ava.discipline(light=True) or {}
        except ava_mod.AVAError:
            pass
        for l in linhas:
            l["atual"] = disc_mod.combina(l["nome"], atual.get("name") or "")
            l["iniciada"] = None  # só sabemos de fato ao tentar trocar
        emit(linhas, table=args.table)
        return 0
    return _run(args, go)


def cmd_trocar(args):
    """Troca a disciplina atual do AVA pelo nome informado."""
    def go(ava):
        r = ava.trocar_disciplina(args.nome, pausa=args.pausa)
        emit({"ok": True,
              "de": {"uuid": r["anterior"].get("uuid"), "name": r["anterior"].get("name")},
              "para": {"uuid": r["atual"].get("uuid"), "name": r["atual"].get("name")}},
             table=args.table)
        return 0
    return _run(args, go)


# --- download ---

class _UnidadeNaoEncontrada(ava_mod.AVAError):
    """Erro específico p/ preservar o exit code 5 do comportamento atual."""


def _baixar_disciplina(ava, disc, *, unidade=None, tipo="todos", saida="./aulas",
                       quality="max"):
    """Baixa uma disciplina inteira (ou só uma unidade); devolve o resumo."""
    disc_name = media.safe_name(disc.get("name"), "disciplina")
    out_root = os.path.join(saida, disc_name)

    all_units = ava_mod.iter_units(disc)
    if unidade:
        units = [u for u in all_units if u["uuid"] == unidade]
        if not units:
            raise _UnidadeNaoEncontrada(f"Unidade não encontrada: {unidade}")
    else:
        units = all_units

    want_video = tipo in ("video", "todos")
    want_file = tipo in ("arquivo", "todos")
    want_scorm = tipo in ("scorm", "todos")
    leaves = ava_mod.iter_leaves(disc)
    results = []
    esperado_uuid, marca = disc.get("uuid"), ava.primes

    for u in units:
        unit = ava.unit(u["uuid"])
        unit_dir = os.path.join(out_root, media.safe_name(
            f"{u.get('tag') or ''} {unit.get('name')}".strip(), "unidade"))

        if want_video:
            for v in unit.get("videos", []):
                marca = _guard_disciplina(ava, esperado_uuid, marca)
                results.append(_dl_video(ava, v, unit_dir, quality))

        if want_file:
            for leaf in leaves:
                if leaf["type"] == "FILES" and leaf.get("unit_uuid") == u["uuid"]:
                    marca = _guard_disciplina(ava, esperado_uuid, marca)
                    results.append(_dl_file(ava, leaf["uuid"], unit_dir))

        if want_video:
            for leaf in leaves:
                if leaf["type"] == "PAGES" and leaf.get("unit_uuid") == u["uuid"]:
                    marca = _guard_disciplina(ava, esperado_uuid, marca)
                    results.append(_dl_page(ava, leaf["uuid"], leaf.get("name"), unit_dir, quality))

        if want_scorm and unit.get("scorm"):
            marca = _guard_disciplina(ava, esperado_uuid, marca)
            results.append(_dl_scorm(ava, unit["scorm"], unit_dir))

    # Arquivos de nível de disciplina (fora de qualquer unidade).
    if want_file:
        mat_dir = os.path.join(out_root, "_material")
        for leaf in leaves:
            if leaf["type"] == "FILES" and not leaf.get("unit_uuid"):
                marca = _guard_disciplina(ava, esperado_uuid, marca)
                results.append(_dl_file(ava, leaf["uuid"], mat_dir))

    # Webaulas (PAGES) de nível de disciplina — gravações fora de qualquer unidade.
    if want_video:
        webaula_dir = os.path.join(out_root, "_webaulas")
        for leaf in leaves:
            if leaf["type"] == "PAGES" and not leaf.get("unit_uuid"):
                marca = _guard_disciplina(ava, esperado_uuid, marca)
                results.append(_dl_page(ava, leaf["uuid"], leaf.get("name"), webaula_dir, quality))

    return {"disciplina": disc.get("name"), "uuid": disc.get("uuid"),
            "saida": out_root, "totais": _totais(results), "itens": results}


def _guard_disciplina(ava, esperado_uuid, marca):
    """Aborta se a sessão re-primou (drift) e a disciplina mudou no meio do
    download. `api_get` re-prima sozinho quando um request falha
    (`ava.py: api_get`), e um re-prime desfaz uma troca manual de disciplina —
    detectamos pelo contador `ava.primes` (custo zero no caminho feliz)."""
    if ava.primes == marca:
        return marca
    atual = (ava.discipline(light=True) or {}).get("uuid")
    if esperado_uuid and atual and atual != esperado_uuid:
        raise ava_mod.AVAError(
            "A sessão do AVA trocou de disciplina no meio do download "
            f"(esperado {esperado_uuid}, atual {atual}). Rode de novo — o "
            "que já foi baixado é reaproveitado."
        )
    return ava.primes


def _totais(itens):
    ok = sum(1 for i in itens if str(i.get("status", "")).startswith("ok"))
    return {"itens": len(itens), "ok": ok,
            "pulados": sum(1 for i in itens if i.get("skipped")),
            "erros": len(itens) - ok}


def cmd_baixar(args):
    if getattr(args, "todas_disciplinas", False):
        if args.unidade:
            return error("--unidade não faz sentido com --todas-disciplinas.", 2)
        return _baixar_todas(args)

    def go(ava):
        if not args.unidade and not args.tudo:
            return error("Informe --unidade <uuid>, --tudo ou --todas-disciplinas.", 2)
        disc = ava.discipline()
        try:
            res = _baixar_disciplina(ava, disc, unidade=args.unidade, tipo=args.tipo,
                                     saida=args.saida, quality=args.quality)
        except _UnidadeNaoEncontrada as exc:
            return error(str(exc), 5)
        emit(res, table=args.table)
        return 0
    return _run(args, go)


def _baixar_todas(args):
    def go(ava):
        linhas = disc_mod.listar(ava.portal, max_paginas=args.paginas, pausa=args.pausa)
        if not linhas:
            return error("Nenhuma disciplina encontrada em MeuCursoHome.aspx.", 4)

        nomes = [l["nome"] for l in linhas]
        if args.disciplina:
            nomes = [n for n in nomes
                     if any(disc_mod.combina(n, p) for p in args.disciplina)]
            if not nomes:
                return error("Nenhuma disciplina casou com --disciplina.", 2)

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
                item = _baixar_disciplina(ava, disc_completa, tipo=args.tipo,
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
    return _run(args, go)


def _dl_video(ava, video, unit_dir, quality):
    name = media.safe_name(video.get("name"), "videoaula")
    embed = video.get("url")
    if not embed:
        return {"tipo": "video", "name": name, "status": "sem url"}
    try:
        info = media.resolve_video(embed, quality=quality)
    except Exception as exc:  # resolução best-effort
        return {"tipo": "video", "name": name, "status": f"erro ao resolver: {exc}"}
    if info.get("mp4"):
        dest = os.path.join(unit_dir, name + ".mp4")
        try:
            sys.stderr.write(f"[video {info.get('bitrate')}p] {name}\n")
            r = media.download_with_fallback(info["options"], dest)
            return {"tipo": "video", "name": name, "status": "ok",
                    "bitrate": info.get("bitrate"),
                    "path": r["path"], "skipped": r.get("skipped", False)}
        except Exception as exc:
            return {"tipo": "video", "name": name, "status": f"erro no download: {exc}"}
    if info.get("m3u8"):
        dest = os.path.join(unit_dir, name + ".mp4")
        try:
            sys.stderr.write(f"[video/hls] {name}\n")
            media.download_hls(info["m3u8"], dest)
            return {"tipo": "video", "name": name, "status": "ok (hls)", "path": dest}
        except Exception as exc:
            return {"tipo": "video", "name": name, "status": f"hls indisponível: {exc}"}
    motivo = info.get("error") or "motivo desconhecido"
    return {"tipo": "video", "name": name, "status": f"sem mídia baixável ({motivo})"}


_PAGE_LINK_RE = re.compile(r'href="([^"]+)"')
_VIDEO_HOSTS = ("spalla", "liquidplatform.com")


def _dl_page(ava, uuid, name_hint, dest_dir, quality):
    """Uma "webaula" (`content_type == "PAGES"`): página com um link no corpo,
    geralmente pra gravação de aula ao vivo no Spalla — mas às vezes é só o
    convite pra reunião (Teams/Zoom), sem gravação baixável."""
    name = media.safe_name(name_hint, "webaula")
    try:
        page = ava.page(uuid)
    except Exception as exc:
        return {"tipo": "webaula", "name": name, "status": f"erro: {exc}"}
    m = _PAGE_LINK_RE.search(page.get("body") or "")
    if not m:
        return {"tipo": "webaula", "name": name, "status": "sem link no corpo da página"}
    href = m.group(1)
    host = urlparse(href).netloc.lower()
    if any(h in host for h in _VIDEO_HOSTS):
        video = {"name": page.get("name") or name_hint, "url": href}
        return _dl_video(ava, video, dest_dir, quality)
    return {"tipo": "webaula", "name": name,
            "status": f"link externo, baixe manualmente: {href}"}


def _dl_file(ava, uuid, unit_dir):
    try:
        meta = ava.file(uuid)
    except Exception as exc:
        return {"tipo": "arquivo", "uuid": uuid, "status": f"erro: {exc}"}
    url = meta.get("full_url") or meta.get("url")
    fname = media.safe_name(meta.get("original_name") or meta.get("name"), "arquivo")
    if not url:
        return {"tipo": "arquivo", "name": fname, "status": "sem url"}
    dest = os.path.join(unit_dir, fname)
    try:
        sys.stderr.write(f"[arquivo] {fname}\n")
        r = media.download(url, dest)
        return {"tipo": "arquivo", "name": fname, "status": "ok",
                "path": r["path"], "skipped": r.get("skipped", False)}
    except Exception as exc:
        return {"tipo": "arquivo", "name": fname, "status": f"erro: {exc}"}


def _dl_scorm(ava, scorm, unit_dir):
    """Espelha um pacote SCORM (aula interativa) inteiro para uma subpasta.

    Grava também um `abrir.html` que já aponta pro mirror local — dá pra
    abrir offline sem servidor, direto no navegador.
    """
    name = media.safe_name(scorm.get("name"), "scorm")
    uuid = scorm.get("uuid")
    dest_dir = os.path.join(unit_dir, name)
    try:
        launcher_html = ava.scorm_launcher_html(uuid)
        package_base = media.extract_scorm_package_base(launcher_html)
    except Exception as exc:
        return {"tipo": "scorm", "name": name, "status": f"erro ao localizar pacote: {exc}"}
    try:
        sys.stderr.write(f"[scorm] {name}\n")
        itens = media.mirror_scorm(ava.portal.client._session, package_base, dest_dir)
        media.write_scorm_launcher(launcher_html, package_base, dest_dir)
        novos = sum(1 for i in itens if not i["skipped"])
        return {"tipo": "scorm", "name": name, "status": "ok", "skipped": novos == 0,
                "arquivos": len(itens), "novos": novos,
                "path": os.path.join(dest_dir, "abrir.html")}
    except Exception as exc:
        return {"tipo": "scorm", "name": name, "status": f"erro no mirror: {exc}"}

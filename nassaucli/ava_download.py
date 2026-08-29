"""Orquestração de download de uma disciplina do AVA (vídeos, arquivos,
SCORM) — extraído de `commands/ava_cmds.py`, onde vivia misturado com o
dispatch de CLI. Este módulo não sabe nada de argparse/Context; recebe um
`ava.AVA` já pronto e devolve dicts serializáveis, iguaizinhos aos que
`ava_cmds.py` já devolvia.
"""

import os
import re
import sys
from urllib.parse import urlparse

from nassaucli import ava as ava_mod
from nassaucli import media
from nassaucli.errors import UnidadeNaoEncontrada

_PAGE_LINK_RE = re.compile(r'href="([^"]+)"')
_VIDEO_HOSTS = ("spalla", "liquidplatform.com")


def baixar_disciplina(ava, disc, *, unidade=None, tipo="todos", saida="./aulas",
                      quality="max"):
    """Baixa uma disciplina inteira (ou só uma unidade); devolve o resumo."""
    disc_name = media.safe_name(disc.get("name"), "disciplina")
    out_root = os.path.join(saida, disc_name)

    all_units = ava_mod.iter_units(disc)
    if unidade:
        units = [u for u in all_units if u["uuid"] == unidade]
        if not units:
            raise UnidadeNaoEncontrada(f"Unidade não encontrada: {unidade}")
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
                results.append(_dl_video(v, unit_dir, quality))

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


def _dl_video(video, unit_dir, quality):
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
        return _dl_video(video, dest_dir, quality)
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
        itens = media.mirror_scorm(ava.portal.client.raw_session, package_base, dest_dir)
        media.write_scorm_launcher(launcher_html, package_base, dest_dir)
        novos = sum(1 for i in itens if not i["skipped"])
        return {"tipo": "scorm", "name": name, "status": "ok", "skipped": novos == 0,
                "arquivos": len(itens), "novos": novos,
                "path": os.path.join(dest_dir, "abrir.html")}
    except Exception as exc:
        return {"tipo": "scorm", "name": name, "status": f"erro no mirror: {exc}"}

"""Comandos do AVA (sala de aula virtual — Ser Connect)."""

import os
import sys

from nassaucli import ava as ava_mod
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
    except (ava_mod.AVAError, TransportError) as exc:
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


# --- download ---

def cmd_baixar(args):
    def go(ava):
        disc = ava.discipline()
        disc_name = media.safe_name(disc.get("name"), "disciplina")
        out_root = os.path.join(args.saida, disc_name)

        # Seleciona as unidades alvo.
        all_units = ava_mod.iter_units(disc)
        if args.unidade:
            units = [u for u in all_units if u["uuid"] == args.unidade]
            if not units:
                return error(f"Unidade não encontrada: {args.unidade}", 5)
        elif args.tudo:
            units = all_units
        else:
            return error("Informe --unidade <uuid> ou --tudo.", 2)

        want_video = args.tipo in ("video", "todos")
        want_file = args.tipo in ("arquivo", "todos")
        # Arquivos (FILES) achatados da disciplina, com a unidade pai.
        leaves = ava_mod.iter_leaves(disc)
        results = []

        for u in units:
            unit = ava.unit(u["uuid"])
            unit_dir = os.path.join(out_root, media.safe_name(
                f"{u.get('tag') or ''} {unit.get('name')}".strip(), "unidade"))

            if want_video:
                for v in unit.get("videos", []):
                    results.append(_dl_video(ava, v, unit_dir, args.quality))

            if want_file:
                for leaf in leaves:
                    if leaf["type"] == "FILES" and leaf.get("unit_uuid") == u["uuid"]:
                        results.append(_dl_file(ava, leaf["uuid"], unit_dir))

        # Arquivos de nível de disciplina (fora de qualquer unidade).
        if want_file:
            mat_dir = os.path.join(out_root, "_material")
            for leaf in leaves:
                if leaf["type"] == "FILES" and not leaf.get("unit_uuid"):
                    results.append(_dl_file(ava, leaf["uuid"], mat_dir))

        emit({"disciplina": disc.get("name"), "saida": out_root,
              "itens": results}, table=args.table)
        return 0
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
    return {"tipo": "video", "name": name, "status": "sem mídia baixável"}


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

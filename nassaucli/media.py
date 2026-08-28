"""Resolução e download de mídia do AVA.

Vídeos: `videos[].url` é um embed do player Sambatech/Spalla
(`fast.player.liquidplatform.com/pApiv2/embed/{ph}/{id}`). A página de embed
expõe as URLs MP4 diretas em `cloudflare.cdn.spalla.io/vod/...` (várias
resoluções). Arquivos: `full_url` já é uma URL S3 assinada, baixada direto.
"""

import os
import re
import shutil
import subprocess
import sys

from curl_cffi import requests as _cffi

SPALLA_CONFIG = "https://beyond.spalla.io/cache/config/{vid}"
_LADDER = [240, 360, 480, 720, 1080]


def _video_id(embed_url):
    """Extrai o videoId (último segmento) de um embed do player Sambatech/Spalla."""
    return embed_url.rstrip("/").split("/")[-1].split("?")[0]


def resolve_video(embed_url, client=None, quality="max"):
    """Resolve um embed de vídeo em uma URL MP4 baixável (com token sjwt).

    Passos: videoId -> GET beyond.spalla.io/cache/config/{videoId} -> monta
    `{cdn}/{uuid}/{uuid}-{bitrate}p.mp4?sjwt={lm_live_jwt_token}`.
    quality: 'max' (maior bitrate) ou '1080p'/'720p'/'480p'/'360p'/'240p'.
    """
    vid = _video_id(embed_url)
    s = _cffi.Session(impersonate="chrome")
    s.headers.update({
        "Referer": f"https://beyond.spalla.io/player/?video={vid}",
        "Origin": "https://beyond.spalla.io",
        "Accept": "application/json",
    })
    r = s.get(SPALLA_CONFIG.format(vid=vid), timeout=45)
    if r.status_code != 200 or not r.text.strip().startswith("{"):
        return {"mp4": None, "m3u8": None, "options": [], "error": f"config HTTP {r.status_code}"}
    cfg = r.json()

    uuid = cfg.get("lm_video_id")
    jwt = cfg.get("lm_live_jwt_token")
    maior = int(cfg.get("sp_maior_bitrate") or 1080)
    menor = int(cfg.get("sp_menor_bitrate") or 240)
    cdns = cfg.get("lm_live_cdns") or []
    if not uuid or not cdns:
        return {"mp4": None, "m3u8": None, "options": [], "error": "config sem uuid/cdn"}

    avail = [b for b in _LADDER if menor <= b <= maior] or [maior]
    if quality and quality != "max":
        want = int(quality.rstrip("p"))
        bitrate = want if want in avail else min(avail, key=lambda b: abs(b - want))
    else:
        bitrate = max(avail)

    # Ordena CDNs por peso (maior primeiro) para preferir os mais rápidos.
    cdns = sorted(cdns, key=lambda c: c.get("Peso", 0), reverse=True)
    tok = f"?sjwt={jwt}" if jwt else ""
    options = [f"{c['URL']}{uuid}/{uuid}-{bitrate}p.mp4{tok}" for c in cdns]

    return {
        "mp4": options[0] if options else None,
        "m3u8": None,
        "options": options,
        "bitrate": bitrate,
        "available": avail,
        "name": cfg.get("lm_live_nome"),
    }


def download_with_fallback(urls, dest_path, client=None):
    """Tenta baixar a partir de uma lista de URLs (CDNs), na ordem, até uma dar certo."""
    last = None
    for u in urls:
        try:
            return download(u, dest_path, client=client)
        except Exception as exc:  # tenta o próximo CDN
            last = exc
    raise last or RuntimeError("nenhuma URL de download disponível")


def download(url, dest_path, client=None):
    """Baixa `url` para `dest_path` (streaming). Pula se já existir e não-vazio."""
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
        return {"skipped": True, "path": dest_path, "size": os.path.getsize(dest_path)}

    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    tmp = dest_path + ".part"

    # Usa o transporte Chrome-TLS do próprio cliente quando disponível (mesma
    # sessão/cookies); senão, uma sessão curl_cffi anônima (CDN público).
    if client is not None:
        s = client._session
    else:
        from curl_cffi import requests as cffi_requests
        s = cffi_requests.Session(impersonate="chrome")

    total = 0
    r = s.get(url, stream=True, timeout=600)
    try:
        if r.status_code >= 400:
            raise RuntimeError(f"download falhou: HTTP {r.status_code} {url[:80]}")
        length = int(r.headers.get("content-length") or 0)
        last = [-1]
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(65536):
                if not chunk:
                    continue
                fh.write(chunk)
                total += len(chunk)
                _progress(total, length, last)
    finally:
        r.close()
    if sys.stderr.isatty():
        sys.stderr.write("\n")
    os.replace(tmp, dest_path)
    return {"skipped": False, "path": dest_path, "size": total}


def download_hls(m3u8_url, dest_path):
    """Fallback via ffmpeg para HLS (quando não há MP4 direto)."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError(
            "Vídeo só disponível em HLS e o ffmpeg não está instalado. "
            "Instale o ffmpeg para baixar este vídeo."
        )
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
        return {"skipped": True, "path": dest_path}
    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", m3u8_url,
           "-c", "copy", "-bsf:a", "aac_adtstoasc", dest_path]
    subprocess.run(cmd, check=True)
    return {"skipped": False, "path": dest_path}


def _progress(done, total, last):
    # Só atualiza quando muda o passo (1% se há tamanho; a cada 4 MB senão) e
    # apenas em terminais interativos, para não poluir logs/pipes.
    if not sys.stderr.isatty():
        return
    if total:
        step = done * 100 // total
    else:
        step = done // (4 * 1024 * 1024)
    if step == last[0]:
        return
    last[0] = step
    if total:
        bar = "#" * (step // 4)
        sys.stderr.write(f"\r  {step:3d}% [{bar:<25}] {done // 1024 // 1024} MB")
    else:
        sys.stderr.write(f"\r  {done // 1024 // 1024} MB")
    sys.stderr.flush()


def safe_name(name, fallback="arquivo"):
    name = (name or fallback).strip()
    name = re.sub(r"[^\w\s.\-áéíóúâêôãõàçÁÉÍÓÚÂÊÔÃÕÀÇ]", "_", name, flags=re.UNICODE)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:150] or fallback

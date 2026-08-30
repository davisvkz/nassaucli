"""Resolução de vídeo do AVA (player Sambatech/Spalla).

`videos[].url` é um embed em uma de duas formas observadas:
  - `fast.player.liquidplatform.com/pApiv2/embed/{ph}/{id}` (id no path)
  - `beyond.spalla.io/player/?video={id}` (id na querystring)
A página de embed expõe as URLs MP4 diretas em `cloudflare.cdn.spalla.io/vod/...`
(várias resoluções).
"""

import os
import shutil
import subprocess
from urllib.parse import parse_qs, urlparse

from nassaucli.infra.http import curl_session

SPALLA_CONFIG = "https://beyond.spalla.io/cache/config/{vid}"
_LADDER = [240, 360, 480, 720, 1080]

# Hosts de player de vídeo conhecidos (substring do netloc) — usado por
# `ava_download._dl_page` pra distinguir uma webaula que É uma gravação de
# vídeo de uma que só convida pra uma reunião externa (Teams/Zoom).
_VIDEO_HOSTS = ("spalla", "liquidplatform.com")


def e_host_de_video(url):
    host = urlparse(url).netloc.lower()
    return any(h in host for h in _VIDEO_HOSTS)


def _video_id(embed_url):
    """Extrai o videoId de um embed do player Sambatech/Spalla.

    Duas formas observadas (ex.: disciplinas "de curso" vs. "Ensino Digital"):
    o id no último segmento do path (`.../embed/{ph}/{id}`) ou no parâmetro de
    query `video` (`beyond.spalla.io/player/?video={id}`). Pegar sempre o
    último segmento do path (ignorando a query) quebra silenciosamente no
    segundo formato — por isso checa a query primeiro.
    """
    parsed = urlparse(embed_url)
    qs = parse_qs(parsed.query)
    if qs.get("video"):
        return qs["video"][0]
    return parsed.path.rstrip("/").split("/")[-1]


def resolve_video(embed_url, client=None, quality="max"):
    """Resolve um embed de vídeo em uma URL MP4 baixável (com token sjwt).

    Passos: videoId -> GET beyond.spalla.io/cache/config/{videoId} -> monta
    `{cdn}/{uuid}/{uuid}-{bitrate}p.mp4?sjwt={lm_live_jwt_token}`.
    quality: 'max' (maior bitrate) ou '1080p'/'720p'/'480p'/'360p'/'240p'.
    """
    vid = _video_id(embed_url)
    s = curl_session.create()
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


def download_hls(m3u8_url, dest_path):
    """Fallback via ffmpeg para HLS (quando não há MP4 direto). Vivia em
    `media/files.py` — mudou pra cá porque é conhecimento de vídeo (m3u8,
    `-bsf:a aac_adtstoasc`), não de download genérico; `files.py` trata
    bytes como opacos em todo o resto do módulo."""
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

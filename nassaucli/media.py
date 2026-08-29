"""Resolução e download de mídia do AVA.

Vídeos: `videos[].url` é um embed do player Sambatech/Spalla, em uma de duas
formas observadas:
  - `fast.player.liquidplatform.com/pApiv2/embed/{ph}/{id}` (id no path)
  - `beyond.spalla.io/player/?video={id}` (id na querystring)
A página de embed expõe as URLs MP4 diretas em `cloudflare.cdn.spalla.io/vod/...`
(várias resoluções). Arquivos: `full_url` já é uma URL S3 assinada, baixada direto.

SCORM (`unit["scorm"]`): a "página de lançamento"
(`AVA.scorm_launcher_html`, em `/api/resources/scorms/play/{uuid}`) é um HTML
com o shim `window.API` (SCORM 1.2/2004, no-op) cujo `<iframe>` aponta para o
pacote real, servido como arquivos estáticos em
`/api/scorms/{package_uuid}/play/{caminho relativo}` — normalmente um
`scormdriver/` (o player Rustici) + `scormcontent/` (o curso em si, gerado por
alguma ferramenta de autoria tipo iSpring/Articulate). Não há um
`imsmanifest.xml` acessível para listar os arquivos do pacote (retorna
"File not found"), então o espelhamento é um crawl: baixa os pontos de entrada
conhecidos e segue toda referência relativa (`src=`, `href=`, `url(...)`, e
strings citadas terminando em extensões conhecidas — cobre JS minificado que
referencia assets por string) até esgotar.
"""

import os
import re
import shutil
import subprocess
import sys
from urllib.parse import parse_qs, urljoin, urlparse

from curl_cffi import requests as _cffi

SPALLA_CONFIG = "https://beyond.spalla.io/cache/config/{vid}"
_LADDER = [240, 360, 480, 720, 1080]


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


def _gravar(dest_path, escrever):
    """Grava em `dest_path` via arquivo `.part` + `os.replace` (evita deixar
    arquivo truncado se a escrita for interrompida). Pula se já existir e
    não-vazio. `escrever(fh) -> total_bytes` faz a escrita de fato."""
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
        return {"skipped": True, "path": dest_path, "size": os.path.getsize(dest_path)}
    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    tmp = dest_path + ".part"
    with open(tmp, "wb") as fh:
        total = escrever(fh)
    os.replace(tmp, dest_path)
    return {"skipped": False, "path": dest_path, "size": total}


def download(url, dest_path, client=None):
    """Baixa `url` para `dest_path` (streaming). Pula se já existir e não-vazio."""
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
        return {"skipped": True, "path": dest_path, "size": os.path.getsize(dest_path)}

    # Usa o transporte Chrome-TLS do próprio cliente quando disponível (mesma
    # sessão/cookies); senão, uma sessão curl_cffi anônima (CDN público).
    if client is not None:
        s = client._session
    else:
        from curl_cffi import requests as cffi_requests
        s = cffi_requests.Session(impersonate="chrome")

    r = s.get(url, stream=True, timeout=600)

    def _escrever(fh):
        total = 0
        try:
            if r.status_code >= 400:
                raise RuntimeError(f"download falhou: HTTP {r.status_code} {url[:80]}")
            length = int(r.headers.get("content-length") or 0)
            last = [-1]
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
        return total

    return _gravar(dest_path, _escrever)


def is_download(resp):
    """True quando a resposta é um arquivo, não uma página de navegação."""
    ct = (resp.headers.get("content-type") or "").lower()
    if "text/html" not in ct and ct:
        return True
    cd = (resp.headers.get("content-disposition") or "").lower()
    if "attachment" in cd:
        return True
    return resp.content[:5] == b"%PDF-"


_FILENAME_STAR = re.compile(r"filename\*\s*=\s*[^']*''([^;]+)", re.I)
_FILENAME = re.compile(r'filename\s*=\s*"?([^";]+)"?', re.I)
_CT_EXT = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


def nome_do_response(resp, fallback="documento"):
    """Nome de arquivo a partir de Content-Disposition (RFC 5987), com
    fallback pro Content-Type e por fim pro `fallback` dado."""
    from urllib.parse import unquote

    cd = resp.headers.get("content-disposition") or ""
    m = _FILENAME_STAR.search(cd)
    if m:
        return safe_name(unquote(m.group(1)))
    m = _FILENAME.search(cd)
    if m:
        return safe_name(m.group(1))
    ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
    ext = _CT_EXT.get(ct, "")
    return safe_name(fallback) + ext


def save_response_as(resp, dest_path):
    """Grava o corpo já em memória de `resp` (ex.: resultado de um POST) num
    caminho exato — para quando o chamador quer um nome estável (ex.: por
    slug de catálogo), em vez do nome que o servidor sugerir a cada geração."""
    def _escrever(fh):
        fh.write(resp.content)
        return len(resp.content)

    return _gravar(dest_path, _escrever)


def save_response(resp, dest_dir, fallback="documento"):
    """Grava o corpo já em memória de `resp` (ex.: resultado de um POST) sob
    o nome sugerido pelo Content-Disposition/Content-Type da resposta."""
    nome = nome_do_response(resp, fallback=fallback)
    out = save_response_as(resp, os.path.join(dest_dir, nome))
    out["nome"] = nome
    return out


_JS_REDIRECT = (
    re.compile(r"window\.open\(\s*['\"]([^'\"]+)['\"]"),
    re.compile(r"location\.href\s*=\s*['\"]([^'\"]+)['\"]"),
    re.compile(
        r'<meta\b[^>]*http-equiv=["\']refresh["\'][^>]*content=["\'][^;]*;\s*url=([^"\']+)',
        re.I,
    ),
)


def url_de_redirect_js(html):
    """URL de um redirect client-side (window.open/location.href/meta refresh),
    para quando um postback devolve HTML que só aponta para o arquivo real."""
    for pat in _JS_REDIRECT:
        m = pat.search(html)
        if m:
            return m.group(1)
    return None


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


_SCORM_HOST = "serconnect.sereducacional.com"
_SCORM_IFRAME_RE = re.compile(r'src=["\'](/api/scorms/[^"\']+/play/)([^"\']*)["\']')
_SCORM_ASSET_EXT = (
    "html", "htm", "css", "js", "json", "xml", "txt",
    "png", "jpg", "jpeg", "gif", "svg", "webp", "ico",
    "woff", "woff2", "ttf", "eot", "otf",
    "mp3", "mp4", "ogg", "wav", "m4a",
)
_SCORM_ATTR_RE = re.compile(r'''(?:src|href)\s*=\s*["']([^"'#?]+)["']''', re.I)
_SCORM_CSS_URL_RE = re.compile(r'''url\(\s*["']?([^"')#?]+)["']?\s*\)''', re.I)
_SCORM_QUOTED_RE = re.compile(
    r'''["']([A-Za-z0-9_.\-/]+\.(?:%s))["']''' % "|".join(_SCORM_ASSET_EXT), re.I
)
# Nome de arquivo válido: exige terminar em extensão conhecida. `src=`/`href=`/
# `url(...)` acertam texto livre (não só strings citadas), e minificadores
# geram MUITO ruído com esses tokens (ex.: `n.href=this._sourceMapURL`,
# `t.url(e)` como chamada de função) — sem essa validação, o crawl grava
# fragmentos de código como se fossem nomes de arquivo.
_VALID_ASSET_NAME_RE = re.compile(r'^[^/]+\.(?:%s)$' % "|".join(_SCORM_ASSET_EXT), re.I)


def extract_scorm_package_base(launcher_html):
    """Da página de lançamento, extrai a URL base do pacote SCORM real
    (`/api/scorms/{package_uuid}/play/`) a partir do `<iframe src=...>`."""
    m = _SCORM_IFRAME_RE.search(launcher_html)
    if not m:
        raise RuntimeError("launcher SCORM sem <iframe> de conteúdo reconhecível")
    return m.group(1)


def write_scorm_launcher(launcher_html, package_base, dest_dir, filename="abrir.html"):
    """Salva o HTML de lançamento com o `<iframe>` reapontado para o mirror
    local (caminho relativo em vez da URL absoluta da API)."""
    local_html = launcher_html.replace(f'"{package_base}', '"')
    dest_path = os.path.join(dest_dir, filename)
    os.makedirs(dest_dir, exist_ok=True)
    with open(dest_path, "w", encoding="utf-8") as fh:
        fh.write(local_html)
    return dest_path


def _scorm_refs(text):
    """Todas as referências relativas plausíveis num arquivo de texto do
    pacote (HTML/CSS/JS): atributos `src`/`href`, `url(...)` do CSS, e
    strings citadas terminando em extensão conhecida (cobre JS minificado
    que referencia assets por string em vez de import estático)."""
    refs = set()
    for rx in (_SCORM_ATTR_RE, _SCORM_CSS_URL_RE, _SCORM_QUOTED_RE):
        for m in rx.finditer(text):
            ref = m.group(1).strip()
            if not ref or ref.startswith(("http://", "https://", "//", "data:", "javascript:")):
                continue
            if _VALID_ASSET_NAME_RE.match(ref.rsplit("/", 1)[-1]):
                refs.add(ref)
    return refs


def mirror_scorm(session, package_base, dest_dir,
                  entry_points=("scormdriver/indexAPI.html", "scormcontent/index.html"),
                  max_files=800, timeout=45):
    """Espelha estaticamente um pacote SCORM inteiro para `dest_dir`.

    Não existe um manifesto (`imsmanifest.xml`) acessível para listar os
    arquivos do pacote — por isso isto é um crawl: baixa os pontos de entrada
    conhecidos e segue toda referência relativa encontrada, recursivamente,
    resolvendo cada uma em relação à pasta do arquivo que a contém (não à
    raiz do pacote). Pula (mas ainda lê, para extrair as referências) o que já
    existe em disco — retomável como o resto do projeto.
    """
    base_url = f"https://{_SCORM_HOST}{package_base}"
    visited = set()
    queue = list(entry_points)
    itens = []
    while queue and len(visited) < max_files:
        rel = queue.pop(0).split("?", 1)[0].split("#", 1)[0].lstrip("/")
        if not rel or rel in visited:
            continue
        # Referência degenerada (ex.: "./", "..", uma pasta usada como prefixo
        # dinâmico em vez de um arquivo) — todo asset de verdade tem extensão
        # conhecida (defesa redundante com o filtro de `_scorm_refs`).
        if not _VALID_ASSET_NAME_RE.match(rel.rsplit("/", 1)[-1]):
            continue
        visited.add(rel)
        url = urljoin(base_url, rel)
        if not url.startswith(base_url):
            continue  # nunca sair da pasta do pacote
        dest_path = os.path.join(dest_dir, *rel.split("/"))

        try:
            if os.path.isdir(dest_path):
                continue  # colisão com pasta já criada por outro arquivo; pula
            if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
                skipped = True
                with open(dest_path, "rb") as fh:
                    content = fh.read()
            else:
                r = session.get(url, timeout=timeout)
                if r.status_code != 200:
                    continue
                content = r.content
                # A API responde 200 com um corpo JSON de erro pra referência
                # sem arquivo real por trás (comum: pacotes de autoria vêm com
                # assets de template que a instância publicada nunca usou),
                # em vez de um 404 de verdade — não salvar isso como se fosse
                # o arquivo.
                if content[:1] == b"{" and b'"status":"ERROR"' in content[:200]:
                    continue
                os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
                tmp = dest_path + ".part"
                with open(tmp, "wb") as fh:
                    fh.write(content)
                os.replace(tmp, dest_path)
                skipped = False
        except OSError:
            continue  # um arquivo problemático não deve derrubar o mirror inteiro

        itens.append({"path": rel, "skipped": skipped, "size": len(content)})

        if rel.lower().endswith(_SCORM_ASSET_EXT[:6]):  # html/htm/css/js/json/xml
            try:
                text = content.decode("utf-8", errors="ignore")
            except Exception:
                text = ""
            folder = os.path.dirname(rel)
            for ref in _scorm_refs(text):
                new_rel = os.path.normpath(os.path.join(folder, ref)).replace(os.sep, "/")
                if new_rel not in visited:
                    queue.append(new_rel)
    return itens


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

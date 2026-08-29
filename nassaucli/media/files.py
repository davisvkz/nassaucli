"""Download genérico de arquivos: streaming com progresso em terminal,
escrita atômica (`.part` + `os.replace`), pula o que já existe."""

import os
import shutil
import subprocess
import sys

from nassaucli.infra.http import curl_session
from nassaucli.media.responses import nome_do_response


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
        s = curl_session.create()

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

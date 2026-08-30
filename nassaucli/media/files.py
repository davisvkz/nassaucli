"""Download genérico de arquivos: streaming com progresso em terminal,
escrita atômica (`.part` + `os.replace`), pula o que já existe."""

import os
import shutil
import subprocess

from rich.console import Console
from rich.progress import BarColumn, DownloadColumn, Progress, TextColumn, TimeRemainingColumn

from nassaucli.infra.http import curl_session
from nassaucli.media.responses import is_download, nome_do_response, url_de_redirect_js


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
        s = client.raw_session
    else:
        s = curl_session.create()

    r = s.get(url, stream=True, timeout=600)

    def _escrever(fh):
        if r.status_code >= 400:
            r.close()
            raise RuntimeError(f"download falhou: HTTP {r.status_code} {url[:80]}")
        length = int(r.headers.get("content-length") or 0)
        total = 0
        try:
            with _Progresso(length) as barra:
                for chunk in r.iter_content(65536):
                    if not chunk:
                        continue
                    fh.write(chunk)
                    total += len(chunk)
                    barra.avancar(len(chunk))
        finally:
            r.close()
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


def salvar_ou_seguir_redirect(
    resp, dest_path, *, portal, erro,
    mensagem="O postback não devolveu um arquivo nem um link para um.",
):
    """A resposta de um postback é o arquivo (`is_download`) ou HTML que só
    aponta pra ele via redirect client-side (`url_de_redirect_js`) — o padrão
    repetido em `documentos.baixar`/`baixar_comprovante`/`estagios.baixar_guia`.
    Se nenhum dos dois, levanta `erro(mensagem)` (a exceção de domínio de
    quem chamou; este módulo não conhece `DocumentoError`/`EstagioError`).

    Recebe `portal`, não algo já resolvido: só o ramo de redirect precisa de
    `.raw_session` (via `download`), e alguns testes passam um `FakeClient`
    cru — que TEM `.raw_session` (herdado de `Client`) mas não `.client` —
    exatamente para o ramo de download direto; resolver `portal.client` cedo
    quebraria isso mesmo sem usá-lo. `download(client=portal)` funciona nos
    dois casos: `Portal.raw_session` delega pro `Client` interno, e um
    `Client`/`FakeClient` passado direto como `portal` já tem `.raw_session`
    de si mesmo."""
    if is_download(resp):
        return save_response_as(resp, dest_path)
    url = url_de_redirect_js(resp.text)
    if not url:
        raise erro(mensagem)
    return download(url, dest_path, client=portal)


def save_response(resp, dest_dir, fallback="documento"):
    """Grava o corpo já em memória de `resp` (ex.: resultado de um POST) sob
    o nome sugerido pelo Content-Disposition/Content-Type da resposta."""
    nome = nome_do_response(resp, fallback=fallback)
    out = save_response_as(resp, os.path.join(dest_dir, nome))
    out["nome"] = nome
    return out


class _Progresso:
    """Barra de progresso de download via `rich.progress`. No-op fora de
    terminais interativos (pipe/log), como a barra ASCII que substitui —
    `Console(stderr=True).is_terminal` é o mesmo gate que antes era
    `sys.stderr.isatty()`."""

    def __init__(self, total):
        console = Console(stderr=True)
        self._ativo = console.is_terminal
        self._rich = None
        self._task = None
        if self._ativo:
            self._rich = Progress(
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                DownloadColumn(),
                TimeRemainingColumn(),
                console=console,
            )
            self._rich.__enter__()
            self._task = self._rich.add_task("baixando", total=total or None)

    def avancar(self, n):
        if self._rich is not None:
            self._rich.update(self._task, advance=n)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        if self._rich is not None:
            self._rich.__exit__(*exc_info)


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

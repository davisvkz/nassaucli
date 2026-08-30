"""Espelhamento de pacotes SCORM (aulas interativas).

A "página de lançamento" (`AVA.scorm_launcher_html`, em
`/api/resources/scorms/play/{uuid}`) é um HTML com o shim `window.API`
(SCORM 1.2/2004, no-op) cujo `<iframe>` aponta para o pacote real, servido
como arquivos estáticos em `/api/scorms/{package_uuid}/play/{caminho
relativo}` — normalmente um `scormdriver/` (o player Rustici) +
`scormcontent/` (o curso em si, gerado por alguma ferramenta de autoria
tipo iSpring/Articulate). Não há um `imsmanifest.xml` acessível para listar
os arquivos do pacote (retorna "File not found"), então o espelhamento é um
crawl: baixa os pontos de entrada conhecidos e segue toda referência
relativa (`src=`, `href=`, `url(...)`, e strings citadas terminando em
extensões conhecidas — cobre JS minificado que referencia assets por
string) até esgotar.
"""

import os
import re
from urllib.parse import urljoin

from nassaucli import dom
from nassaucli.constants import HOST_AVA as _SCORM_HOST

_SCORM_ASSET_EXT = (
    "html", "htm", "css", "js", "json", "xml", "txt",
    "png", "jpg", "jpeg", "gif", "svg", "webp", "ico",
    "woff", "woff2", "ttf", "eot", "otf",
    "mp3", "mp4", "ogg", "wav", "m4a",
)
# Regex de CSS/JS — rodam sobre o CONTEÚDO de <style>/<script> (via
# `_refs_html`) ou sobre arquivos .css/.js de verdade (via `_refs_texto`);
# nenhuma das duas é HTML.
_SCORM_CSS_URL_RE = re.compile(r'''url\(\s*["']?([^"')#?]+)["']?\s*\)''', re.I)
_SCORM_QUOTED_RE = re.compile(
    r'''["']([A-Za-z0-9_.\-/]+\.(?:%s))["']''' % "|".join(_SCORM_ASSET_EXT), re.I
)
# Nome de arquivo válido: exige terminar em extensão conhecida. Minificadores
# geram MUITO ruído em atributos/strings soltas (ex.: `n.href=this._sourceMapURL`,
# `t.url(e)` como chamada de função) — sem essa validação, o crawl grava
# fragmentos de código como se fossem nomes de arquivo.
_VALID_ASSET_NAME_RE = re.compile(r'^[^/]+\.(?:%s)$' % "|".join(_SCORM_ASSET_EXT), re.I)


def extract_scorm_package_base(launcher_html):
    """Da página de lançamento, extrai a URL base do pacote SCORM real
    (`/api/scorms/{package_uuid}/play/`) a partir do `<iframe src=...>`."""
    no = dom.um(launcher_html, "iframe[src]")
    if no is None:
        raise RuntimeError("launcher SCORM sem <iframe> de conteúdo reconhecível")
    src = dom.attr(no, "src")
    base, _sep, _resto = src.partition("/play/")
    return base + "/play/"


def write_scorm_launcher(launcher_html, package_base, dest_dir, filename="abrir.html"):
    """Salva o HTML de lançamento com o `<iframe>` reapontado para o mirror
    local (caminho relativo em vez da URL absoluta da API).

    Deliberadamente `str.replace`, não DOM: reescrever o `src` via
    `no.attrs[...]` e reserializar a árvore inteira normalizaria um HTML
    alheio (o launcher SCORM, cheio de shim `window.API`) por um ganho nulo
    — o `str.replace` já é exato o bastante (o alvo é a URL literal do
    `<iframe>`, sempre entre aspas duplas)."""
    local_html = launcher_html.replace(f'"{package_base}', '"')
    dest_path = os.path.join(dest_dir, filename)
    os.makedirs(dest_dir, exist_ok=True)
    with open(dest_path, "w", encoding="utf-8") as fh:
        fh.write(local_html)
    return dest_path


def _ref_valida(ref):
    ref = ref.strip()
    if not ref or ref.startswith(("http://", "https://", "//", "data:", "javascript:")):
        return None
    return ref if _VALID_ASSET_NAME_RE.match(ref.rsplit("/", 1)[-1]) else None


def _refs_texto(text):
    """Referências relativas em conteúdo NÃO-HTML (arquivo .css/.js de
    verdade, ou o corpo de um <style>/<script> inline): `url(...)` do CSS e
    strings citadas terminando em extensão conhecida (cobre JS minificado
    que referencia assets por string em vez de import estático)."""
    refs = set()
    for rx in (_SCORM_CSS_URL_RE, _SCORM_QUOTED_RE):
        for m in rx.finditer(text):
            ref = _ref_valida(m.group(1))
            if ref:
                refs.add(ref)
    return refs


def _refs_html(html):
    """Referências relativas num documento HTML: atributos `[src]`/`[href]`
    via DOM, mais `_refs_texto` aplicado só ao conteúdo de `<style>`/
    `<script>` inline (CSS/JS embutido não é DOM)."""
    tree = dom.parse(html, scripts=True)
    refs = set()
    for no in dom.todos(tree, "[src], [href]"):
        ref = _ref_valida(dom.attr(no, "src") or dom.attr(no, "href"))
        if ref:
            refs.add(ref)
    for no in dom.todos(tree, "style, script"):
        refs |= _refs_texto(no.text(deep=True))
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
        # conhecida (defesa redundante com o filtro de `_ref_valida`).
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

        ext = rel.lower().rsplit(".", 1)[-1] if "." in rel else ""
        if ext in _SCORM_ASSET_EXT[:6]:  # html/htm/css/js/json/xml
            try:
                text = content.decode("utf-8", errors="ignore")
            except Exception:
                text = ""
            # html/htm têm marcação de verdade (DOM); css/js/json/xml são
            # texto puro para efeito de referência (regex de CSS/JS).
            refs = _refs_html(text) if ext in ("html", "htm") else _refs_texto(text)
            folder = os.path.dirname(rel)
            for ref in refs:
                new_rel = os.path.normpath(os.path.join(folder, ref)).replace(os.sep, "/")
                if new_rel not in visited:
                    queue.append(new_rel)
    return itens

"""Resolução e download de mídia do AVA.

Pacote dividido por responsabilidade (SRP: era um único `media.py` de ~400
linhas misturando vídeo/download genérico/resposta HTTP/SCORM):

- `media.responses` — helpers de resposta HTTP (is_download, nome de
  arquivo, redirect client-side, sanitização de nome).
- `media.files`     — download genérico (streaming, escrita atômica).
- `media.video`     — resolução de embed Sambatech/Spalla, e `download_hls`
  (fallback via ffmpeg — é conhecimento de vídeo, não de download genérico).
- `media.scorm`     — espelhamento de pacotes SCORM.

Este `__init__.py` reexporta a API pública (e alguns privados ainda
referenciados por comentário/teste) para que `from nassaucli import media`
continue funcionando exatamente como antes da divisão.
"""

from nassaucli.media.files import (  # noqa: F401
    _gravar,
    download,
    download_with_fallback,
    salvar_ou_seguir_redirect,
    save_response,
    save_response_as,
)
from nassaucli.media.responses import (  # noqa: F401
    is_download,
    nome_do_response,
    safe_name,
    url_de_redirect_js,
)
from nassaucli.media.scorm import (  # noqa: F401
    extract_scorm_package_base,
    mirror_scorm,
    write_scorm_launcher,
)
from nassaucli.media.video import download_hls, e_host_de_video, resolve_video  # noqa: F401

"""`nassaucli.media`: a metade "pura" (helpers de resposta HTTP, SCORM,
`safe_name`) mais `download`/`mirror_scorm`/`resolve_video` contra sessões
falsas — sem tocar rede, ffmpeg ou filesystem real (usa `tmp_path`)."""

import pytest

from nassaucli import media


class _Resp:
    def __init__(self, headers=None, content=b"", status_code=200):
        self.headers = headers or {}
        self.content = content
        self.status_code = status_code


# --- is_download / nome_do_response: matriz de resposta HTTP ---


@pytest.mark.parametrize(
    "headers,content,esperado",
    [
        ({"content-type": "application/pdf"}, b"", True),
        ({"content-type": "text/html; charset=utf-8"}, b"", False),
        ({"content-type": ""}, b"%PDF-1.4", True),
        ({}, b"%PDF-1.4", True),
        ({}, b"<html>", False),
        ({"content-type": "text/html"}, b"", False),
        (
            {"content-type": "text/html", "content-disposition": "attachment; filename=x.pdf"},
            b"",
            True,
        ),
        ({"content-type": "application/octet-stream"}, b"", True),
    ],
)
def test_is_download_matrix(headers, content, esperado):
    assert media.is_download(_Resp(headers=headers, content=content)) is esperado


def test_nome_do_response_filename_star_wins_over_filename():
    resp = _Resp(
        headers={
            "content-disposition": (
                "attachment; filename=\"antigo.pdf\"; "
                "filename*=UTF-8''Nome%20Novo.pdf"
            )
        }
    )
    assert media.nome_do_response(resp) == "Nome Novo.pdf"


def test_nome_do_response_falls_back_to_content_type_extension():
    resp = _Resp(headers={"content-type": "application/pdf"})
    assert media.nome_do_response(resp, fallback="doc") == "doc.pdf"


def test_nome_do_response_unknown_content_type_no_extension():
    resp = _Resp(headers={"content-type": "application/octet-stream"})
    assert media.nome_do_response(resp, fallback="doc") == "doc"


def test_nome_do_response_sanitizes_traversal_in_filename():
    resp = _Resp(headers={"content-disposition": 'attachment; filename="../../etc/x.pdf"'})
    nome = media.nome_do_response(resp)
    assert "/" not in nome


def test_url_de_redirect_js_window_open():
    assert media.url_de_redirect_js('window.open("https://x/y.pdf")') == "https://x/y.pdf"


def test_url_de_redirect_js_location_href():
    assert media.url_de_redirect_js("location.href='https://x/y.pdf'") == "https://x/y.pdf"


def test_url_de_redirect_js_meta_refresh():
    html = '<meta http-equiv="refresh" content="0; url=https://x/y.pdf">'
    assert media.url_de_redirect_js(html) == "https://x/y.pdf"


def test_url_de_redirect_js_none_when_absent():
    assert media.url_de_redirect_js("<html>nada aqui</html>") is None


# --- safe_name ---


def test_safe_name_keeps_accented_letters():
    assert media.safe_name("Programação Orientada a Objetos") == "Programação Orientada a Objetos"


def test_safe_name_replaces_forbidden_chars():
    assert media.safe_name("a/b:c*d") == "a_b_c_d"


def test_safe_name_empty_falls_back():
    assert media.safe_name("   ", fallback="x") == "x"
    assert media.safe_name(None, fallback="x") == "x"


def test_safe_name_truncates_at_150():
    assert len(media.safe_name("x" * 300)) == 150


# --- download / _gravar: skip-if-exists e escrita atômica ---


def test_download_skips_when_file_already_exists_nonempty(tmp_path):
    dest = tmp_path / "a.pdf"
    dest.write_bytes(b"conteudo")
    r = media.download("https://x/a.pdf", str(dest))
    assert r == {"skipped": True, "path": str(dest), "size": len(b"conteudo")}


def test_save_response_as_writes_atomically_via_part_file(tmp_path):
    dest = tmp_path / "sub" / "a.pdf"
    resp = _Resp(content=b"conteudo do pdf")
    r = media.save_response_as(resp, str(dest))
    assert r == {"skipped": False, "path": str(dest), "size": len(b"conteudo do pdf")}
    assert dest.read_bytes() == b"conteudo do pdf"
    assert not (tmp_path / "sub" / "a.pdf.part").exists()


def test_save_response_as_skips_when_already_exists(tmp_path):
    dest = tmp_path / "a.pdf"
    dest.write_bytes(b"ja existe")
    resp = _Resp(content=b"novo conteudo")
    r = media.save_response_as(resp, str(dest))
    assert r["skipped"] is True
    assert dest.read_bytes() == b"ja existe"  # não sobrescreveu


def test_save_response_uses_content_disposition_name(tmp_path):
    resp = _Resp(
        headers={"content-disposition": 'attachment; filename="relatorio.pdf"'},
        content=b"x",
    )
    out = media.save_response(resp, str(tmp_path))
    assert out["nome"] == "relatorio.pdf"
    assert (tmp_path / "relatorio.pdf").exists()


# --- SCORM: extração do launcher e reescrita local ---


def test_extract_scorm_package_base_from_iframe():
    html = '<iframe src="/api/scorms/abc-123/play/scormdriver/indexAPI.html"></iframe>'
    assert media.extract_scorm_package_base(html) == "/api/scorms/abc-123/play/"


def test_extract_scorm_package_base_raises_without_iframe():
    with pytest.raises(RuntimeError):
        media.extract_scorm_package_base("<html>sem iframe</html>")


def test_write_scorm_launcher_repoints_iframe_to_local(tmp_path):
    base = "/api/scorms/abc-123/play/"
    html = f'<iframe src="{base}scormdriver/indexAPI.html"></iframe>'
    path = media.write_scorm_launcher(html, base, str(tmp_path))
    conteudo = open(path, encoding="utf-8").read()
    assert base not in conteudo
    assert 'src="scormdriver/indexAPI.html"' in conteudo


class _FakeScormSession:
    """`session.get(url, timeout=...)` roteirizado por PATH relativo (não
    URL completa) — só o suficiente para `mirror_scorm`."""

    def __init__(self, arquivos):
        self.arquivos = arquivos  # {path: bytes ou _Resp}
        self.calls = []

    def get(self, url, timeout=45):
        self.calls.append(url)
        from urllib.parse import urlparse

        path = urlparse(url).path
        rel = path.split("/play/", 1)[1]
        body = self.arquivos.get(rel)
        if body is None:
            return _Resp(status_code=404)
        return _Resp(content=body)


def test_mirror_scorm_downloads_entry_points_and_follows_relative_refs(tmp_path):
    entry = (
        b'<html><head><link rel="stylesheet" href="estilo.css"></head>'
        b'<body><script src="app.js"></script></body></html>'
    )
    arquivos = {
        "scormdriver/indexAPI.html": entry,
        "scormcontent/index.html": b"<html>curso</html>",
        "scormdriver/estilo.css": b"body{color:red}",
        "scormdriver/app.js": b'var x="logo.png";',
        "scormdriver/logo.png": b"\x89PNG...",
    }
    session = _FakeScormSession(arquivos)
    itens = media.mirror_scorm(session, "/api/scorms/abc/play/", str(tmp_path))

    caminhos = {i["path"] for i in itens}
    assert "scormdriver/indexAPI.html" in caminhos
    assert "scormcontent/index.html" in caminhos
    assert "scormdriver/estilo.css" in caminhos
    assert "scormdriver/app.js" in caminhos
    assert "scormdriver/logo.png" in caminhos
    assert (tmp_path / "scormdriver" / "logo.png").read_bytes() == b"\x89PNG..."


def test_mirror_scorm_skips_but_still_reads_existing_files(tmp_path):
    (tmp_path / "scormdriver").mkdir()
    (tmp_path / "scormdriver" / "indexAPI.html").write_bytes(b"<html></html>")
    (tmp_path / "scormcontent").mkdir()
    (tmp_path / "scormcontent" / "index.html").write_bytes(b"<html></html>")
    session = _FakeScormSession({})  # nada de rede: tudo já existe em disco
    itens = media.mirror_scorm(session, "/api/scorms/abc/play/", str(tmp_path))
    assert all(i["skipped"] for i in itens)
    assert session.calls == []  # skip-if-exists: nenhuma request de rede


def test_mirror_scorm_ignores_200_ok_error_body_trap(tmp_path):
    """A API responde 200 com um JSON `{"status":"ERROR"}` para referências
    sem arquivo real — não deve salvar isso como se fosse o conteúdo."""
    arquivos = {
        "scormdriver/indexAPI.html": b'{"status":"ERROR","message":"not found"}',
        "scormcontent/index.html": b"<html></html>",
    }
    session = _FakeScormSession(arquivos)
    itens = media.mirror_scorm(session, "/api/scorms/abc/play/", str(tmp_path))
    assert not any(i["path"] == "scormdriver/indexAPI.html" for i in itens)
    assert not (tmp_path / "scormdriver" / "indexAPI.html").exists()


# --- resolve_video: com o construtor de sessão curl_cffi substituído ---


class _FakeCffiSession:
    def __init__(self, resp):
        self.resp = resp
        self.headers = {}

    def get(self, url, timeout=45):
        return self.resp


def test_resolve_video_returns_error_dict_on_non_200(monkeypatch):
    monkeypatch.setattr(media._cffi, "Session", lambda impersonate=None: _FakeCffiSession(
        _Resp(status_code=500, content=b"")
    ))
    out = media.resolve_video("https://beyond.spalla.io/player/?video=abc")
    assert out["mp4"] is None
    assert "error" in out


def test_resolve_video_returns_error_dict_when_config_lacks_uuid_or_cdns(monkeypatch):
    class _JsonResp:
        status_code = 200
        text = '{"sp_maior_bitrate": 1080}'

        def json(self):
            return {"sp_maior_bitrate": 1080}

    monkeypatch.setattr(
        media._cffi, "Session", lambda impersonate=None: _FakeCffiSession(_JsonResp())
    )
    out = media.resolve_video("https://beyond.spalla.io/player/?video=abc")
    assert out["error"] == "config sem uuid/cdn"


def test_resolve_video_picks_max_bitrate_and_builds_mp4_url(monkeypatch):
    class _JsonResp:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "lm_video_id": "uuid1",
                "lm_live_jwt_token": "tok",
                "sp_maior_bitrate": 1080,
                "sp_menor_bitrate": 240,
                "lm_live_cdns": [{"URL": "https://cdn1/", "Peso": 1},
                                 {"URL": "https://cdn2/", "Peso": 5}],
                "lm_live_nome": "Aula 1",
            }

    monkeypatch.setattr(
        media._cffi, "Session", lambda impersonate=None: _FakeCffiSession(_JsonResp())
    )
    out = media.resolve_video("https://beyond.spalla.io/player/?video=abc")
    assert out["bitrate"] == 1080
    assert out["mp4"] == "https://cdn2/uuid1/uuid1-1080p.mp4?sjwt=tok"  # maior peso primeiro


def test_resolve_video_maior_menor_que_menor_usa_fallback_maior(monkeypatch):
    class _JsonResp:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "lm_video_id": "uuid1",
                "sp_maior_bitrate": 200,
                "sp_menor_bitrate": 900,  # invertido de propósito
                "lm_live_cdns": [{"URL": "https://cdn1/", "Peso": 1}],
            }

    monkeypatch.setattr(
        media._cffi, "Session", lambda impersonate=None: _FakeCffiSession(_JsonResp())
    )
    out = media.resolve_video("https://beyond.spalla.io/player/?video=abc")
    assert out["available"] == [200]
    assert out["bitrate"] == 200

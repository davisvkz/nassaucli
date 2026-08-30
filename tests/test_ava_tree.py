"""`ava.iter_units`/`iter_leaves`: travessia pura da árvore `organization` de
uma disciplina do AVA. Sintético — a API real não tem fixture capturável
offline; a árvore aqui exercita as três chaves de filho (`content`,
`organization`, `children`), a propagação de `folder` por `FOLDER`, e as
folhas dentro/fora de unidade."""

from nassaucli import ava

ARVORE = {
    "content_type": "DISCIPLINE",
    "organization": [
        {
            "content_type": "FOLDER",
            "name": "Módulo 1",
            "children": [
                {
                    "content_type": "UNITS",
                    "uuid": "u1",
                    "name": "Unidade 1",
                    "tag": "U1",
                    "content": [
                        {"content_type": "FILES", "uuid": "f1", "name": "Slides.pdf"},
                        {"content_type": "PAGES", "uuid": "p1", "name": "Webaula 1"},
                        # achados cavando calendario/weblinks: content_type que
                        # o walk original ignorava (dispatcher de clique do SPA
                        # trata os dois igual a FILES/PAGES/UNITS).
                        {"content_type": "WEBLINK", "uuid": "wl1", "name": "Site externo"},
                        {"content_type": "LTI", "uuid": "lti1", "name": "Ferramenta LTI"},
                        # achado cavando tutoriais/raw: TUTORIAL é distinto da
                        # lista solta de /tutorials, mas o mesmo tipo também
                        # aparece embutido na árvore, com a url já pronta.
                        {"content_type": "TUTORIAL", "uuid": "tut1", "name": "Como usar o AVA",
                         "url": "https://exemplo.com/tutorial.pdf"},
                    ],
                },
            ],
        },
        {
            "content_type": "UNITS",
            "uuid": "u2",
            "name": "Unidade 2",
            "tag": "U2",
            "organization": [
                {"content_type": "WEBLESSONS", "uuid": "w1", "name": "Live 1"},
            ],
            # achado cavando a árvore além de progress/teachers: aulas ao
            # vivo/gravadas ficam num array IRMÃO de `content`/`organization`,
            # não dentro dele — o walk original nunca descia aqui.
            "weblessonsContent": [
                {"content_type": "WEBLESSONS", "uuid": "live1", "name": "Aula Virtual 01/09",
                 "url": "https://teams.microsoft.com/l/meetup-join/xyz",
                 "start_date": "2026-09-01", "status": "SCHEDULED", "recording": 0},
            ],
        },
        # material de nível de disciplina, fora de qualquer unidade:
        {"content_type": "FILES", "uuid": "f2", "name": "Ementa.pdf"},
    ],
}


def test_iter_units_finds_both_units_with_folder_propagated_from_folder_node():
    units = ava.iter_units(ARVORE)
    assert units == [
        {"uuid": "u1", "name": "Unidade 1", "tag": "U1", "folder": "Módulo 1"},
        {"uuid": "u2", "name": "Unidade 2", "tag": "U2", "folder": ""},
    ]


def test_iter_leaves_tags_leaves_inside_a_unit_with_its_uuid_and_name():
    leaves = ava.iter_leaves(ARVORE)
    dentro_u1 = [l for l in leaves if l["unit_uuid"] == "u1"]
    assert {l["type"] for l in dentro_u1} == {"FILES", "PAGES", "WEBLINK", "LTI", "TUTORIAL"}
    assert all(l["unit_name"] == "Unidade 1" for l in dentro_u1)


def test_iter_leaves_includes_weblink_and_lti():
    """`WEBLINK`/`LTI` — mesma família de FILES/PAGES no dispatcher de
    clique do SPA; achado cavando calendario/weblinks."""
    leaves = ava.iter_leaves(ARVORE)
    wl = next(l for l in leaves if l["uuid"] == "wl1")
    assert wl["type"] == "WEBLINK"
    lti = next(l for l in leaves if l["uuid"] == "lti1")
    assert lti["type"] == "LTI"


def test_iter_leaves_includes_tutorial_with_url():
    """`TUTORIAL` embutido na árvore (distinto da lista solta de
    `/tutorials`), já com a `url` pronta — achado cavando tutoriais/raw."""
    leaves = ava.iter_leaves(ARVORE)
    tut = next(l for l in leaves if l["uuid"] == "tut1")
    assert tut["type"] == "TUTORIAL"
    assert tut["url"] == "https://exemplo.com/tutorial.pdf"


def test_iter_leaves_finds_weblessons_inside_unit_2():
    leaves = ava.iter_leaves(ARVORE)
    w = next(l for l in leaves if l["uuid"] == "w1")
    assert w["type"] == "WEBLESSONS"
    assert w["unit_uuid"] == "u2"


def test_iter_leaves_discipline_level_file_has_no_unit():
    leaves = ava.iter_leaves(ARVORE)
    top = next(l for l in leaves if l["uuid"] == "f2")
    assert top["unit_uuid"] is None
    assert top["unit_name"] is None


def test_iter_leaves_finds_weblessons_content_sibling_array():
    """`weblessonsContent` é um array IRMÃO de `content`/`organization`, não
    um filho — o walk original não descia nele (ficava invisível pra
    `ava conteudo`). Só essa fonte carrega url/start_date/status/recording."""
    leaves = ava.iter_leaves(ARVORE)
    live = next(l for l in leaves if l["uuid"] == "live1")
    assert live["type"] == "WEBLESSONS"
    assert live["unit_uuid"] == "u2"  # está sob a UNITS que a contém, como content/organization
    assert live["url"] == "https://teams.microsoft.com/l/meetup-join/xyz"
    assert live["status"] == "SCHEDULED"
    assert live["recording"] == 0
    # WEBLESSONS de dentro de `content`/`organization` (sem essas chaves no
    # nó de origem) continuam com os campos extras em None, não quebram:
    w1 = next(l for l in leaves if l["uuid"] == "w1")
    assert w1["url"] is None


def test_iter_units_and_iter_leaves_tolerate_bare_list_root():
    """`walk()` também aceita a árvore como uma lista solta na raiz (o ramo
    `isinstance(node, list)` de ambas as funções)."""
    raiz_lista = ARVORE["organization"]
    assert ava.iter_units(raiz_lista) == ava.iter_units(ARVORE)
    assert ava.iter_leaves(raiz_lista) == ava.iter_leaves(ARVORE)


def test_iter_units_empty_discipline_returns_empty():
    assert ava.iter_units({}) == []
    assert ava.iter_leaves({}) == []

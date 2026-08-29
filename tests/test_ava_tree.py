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
    assert {l["type"] for l in dentro_u1} == {"FILES", "PAGES"}
    assert all(l["unit_name"] == "Unidade 1" for l in dentro_u1)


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


def test_iter_units_and_iter_leaves_tolerate_bare_list_root():
    """`walk()` também aceita a árvore como uma lista solta na raiz (o ramo
    `isinstance(node, list)` de ambas as funções)."""
    raiz_lista = ARVORE["organization"]
    assert ava.iter_units(raiz_lista) == ava.iter_units(ARVORE)
    assert ava.iter_leaves(raiz_lista) == ava.iter_leaves(ARVORE)


def test_iter_units_empty_discipline_returns_empty():
    assert ava.iter_units({}) == []
    assert ava.iter_leaves({}) == []

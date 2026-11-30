import pytest

from monaco_dash_editor import (
    build_python_completion_data,
    build_python_definition_hover_data,
    build_python_hover_data,
    build_python_import_completion_data,
    build_python_import_hover_data,
    build_python_semantic_hover_data,
)


def test_identifier_occurrences_skip_strings_comments_and_substrings():
    source = '''"""RangeParameter in a docstring"""
RangeParameter(1)
# RangeParameter
text = "RangeParameter"
other = RangeParameterExtra()
obj.RangeParameter(RangeParameter)
f"RangeParameter {RangeParameter()}"
'''
    data = build_python_hover_data(source, {"RangeParameter": "**Description**"})
    assert data["source"] == source
    assert data["items"] == [
        {
            "range": {
                "startLineNumber": line,
                "startColumn": start,
                "endLineNumber": line,
                "endColumn": end,
            },
            "markdown": "**Description**",
        }
        for line, start, end in [(2, 1, 15), (6, 5, 19), (6, 20, 34)]
    ]


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_utf16_columns_and_line_endings(newline):
    source = f'# comment{newline}text = "😀"; RangeParameter()'
    data = build_python_hover_data(source, {"RangeParameter": "description"})
    assert data["source"] == source
    assert data["items"][0]["range"] == {
        "startLineNumber": 2,
        "startColumn": 14,
        "endLineNumber": 2,
        "endColumn": 28,
    }


@pytest.mark.parametrize("source", [
    "RangeParameter()\n'''unfinished",
    "RangeParameter(\n",
    "RangeParameter()\n'unfinished",
])
def test_malformed_tokens_raise_without_partial_results(source):
    with pytest.raises(ValueError, match="Cannot tokenize Python"):
        build_python_hover_data(source, {"RangeParameter": "description"})


@pytest.mark.parametrize("descriptions,error", [
    ({"not a name": "description"}, ValueError),
    ({"class": "description"}, ValueError),
    ({"RangeParameter": None}, TypeError),
    ([], TypeError),
])
def test_invalid_catalog_is_explicit(descriptions, error):
    with pytest.raises(error):
        build_python_hover_data("RangeParameter", descriptions)


def test_empty_and_overlapping_names_are_independent():
    assert build_python_hover_data("", {}) == {"source": "", "items": []}
    data = build_python_hover_data(
        "Range RangeParameter Range", {"Range": "short", "RangeParameter": "long"}
    )
    assert [item["markdown"] for item in data["items"]] == ["short", "long", "short"]


def test_python_completion_catalog_reuses_descriptions_and_kind():
    catalog = {"RangeParameter": "Ranged parameters", "Mode": "A mode enum"}
    assert build_python_completion_data(catalog) == {
        "items": [
            {
                "label": "RangeParameter",
                "insertText": "RangeParameter",
                "kind": "Class",
                "detail": "Application class",
                "documentation": "Ranged parameters",
            },
            {
                "label": "Mode",
                "insertText": "Mode",
                "kind": "Class",
                "detail": "Application class",
                "documentation": "A mode enum",
            },
        ]
    }
    assert build_python_completion_data(catalog, kind="Enum")["items"][1]["kind"] == "Enum"
    with pytest.raises(ValueError, match="kind"):
        build_python_completion_data(catalog, kind="")
    with pytest.raises(ValueError, match="Unknown"):
        build_python_completion_data(catalog, kind="Unknown")
    with pytest.raises(TypeError, match="kind"):
        build_python_completion_data(catalog, kind=[])


def test_import_completion_data_uses_aliases_and_scope_shadowing():
    source = """from package import RangeParameter as RP
def imported():
    return RP()
def parameter_shadow(RP):
    return RP()
def local_shadow():
    RP = object()
    return RP()
class ClassShadow:
    RP = object()
    def method(self):
        return RP()
"""
    data = build_python_import_completion_data(
        source, {"RangeParameter": "Ranged parameters"}
    )
    assert data["items"] == [{
        "label": "RP",
        "insertText": "RP",
        "kind": "Class",
        "detail": "Imported class",
        "documentation": "Ranged parameters",
        "scopeRanges": [
            {"startLineNumber": 3, "endLineNumber": 3, "available": True},
            {"startLineNumber": 5, "endLineNumber": 5, "available": False},
            {"startLineNumber": 7, "endLineNumber": 8, "available": False},
            {"startLineNumber": 10, "endLineNumber": 12, "available": False},
            {"startLineNumber": 12, "endLineNumber": 12, "available": True},
        ],
    }]


def test_import_completion_data_omits_unimported_ambiguous_and_rebound_names():
    catalog = {"RangeParameter": "Ranged parameters", "Mode": "Enum mode"}
    assert build_python_import_completion_data(
        "value = 1", catalog
    ) == {"items": []}
    ambiguous = """from first import RangeParameter as RP
from second import RangeParameter as RP
"""
    assert build_python_import_completion_data(ambiguous, catalog) == {"items": []}
    rebound = "from package import RangeParameter\nRangeParameter = object()\n"
    assert build_python_import_completion_data(rebound, catalog) == {"items": []}


def test_import_completion_data_rejects_invalid_python_and_kind():
    with pytest.raises(ValueError, match="Cannot parse Python"):
        build_python_import_completion_data(
            "from package import (", {"RangeParameter": "description"}
        )
    with pytest.raises(ValueError, match="Unknown Monaco completion kind"):
        build_python_import_completion_data(
            "from package import RangeParameter",
            {"RangeParameter": "description"},
            kind="Unknown",
        )
    with pytest.raises(ValueError, match="module path"):
        build_python_import_completion_data(
            "import package", {}, module_catalog={"not a path": {}}
        )


def test_import_completion_data_can_offer_module_qualified_members():
    source = """import package.parameters as params
def shadow(params):
    return params.RangeParameter()
def imported():
    return params.RangeParameter()
"""
    data = build_python_import_completion_data(
        source,
        {},
        module_catalog={
            "package.parameters": {"RangeParameter": "A ranged parameter"}
        },
    )
    assert data["items"] == [{
        "label": "RangeParameter",
        "insertText": "RangeParameter",
        "kind": "Class",
        "detail": "Imported from package.parameters",
        "documentation": "A ranged parameter",
        "qualifier": "params",
        "scopeRanges": [
            {"startLineNumber": 3, "endLineNumber": 3, "available": False},
            {"startLineNumber": 5, "endLineNumber": 5, "available": True},
        ],
    }]


def test_import_hover_resolves_aliases_and_respects_scope_shadowing():
    source = '''from package import RangeParameter as RP
value = "😀"; RP(1)  # RP
def imported():
    return RP(2)
def parameter_shadow(RP):
    return RP(3)
def local_shadow():
    RP = object()
    return RP()
class ClassShadow:
    RP = object()
    value = RP()
    def method(self):
        return RP(4)
def fstring():
    return f"{RP(5)}"
'''
    data = build_python_import_hover_data(
        source, {"RangeParameter": "Ranged parameters"}
    )
    ranges = [item["range"] for item in data["items"]]
    assert [item["startLineNumber"] for item in ranges] == [2, 4, 14, 16]
    for item in data["items"]:
        location = item["range"]
        line = source.splitlines()[location["startLineNumber"] - 1]
        start = next(
            index for index in range(len(line) + 1)
            if len(line[:index].encode("utf-16-le")) // 2 == location["startColumn"] - 1
        )
        end = next(
            index for index in range(len(line) + 1)
            if len(line[:index].encode("utf-16-le")) // 2 == location["endColumn"] - 1
        )
        assert line[start:end] == "RP"
        assert item["markdown"] == "Ranged parameters"
    assert ranges[0]["startColumn"] == 15


def test_import_hover_skips_ambiguous_bindings_and_requires_complete_python():
    source = """from first import RangeParameter as RP
from second import OtherParameter as RP
RP()
"""
    data = build_python_import_hover_data(
        source,
        {"RangeParameter": "first", "OtherParameter": "second"},
    )
    assert data == {"source": source, "items": []}
    with pytest.raises(ValueError, match="Cannot parse Python"):
        build_python_import_hover_data("from package import (", {"RangeParameter": "desc"})


def test_import_hover_supports_unaliased_names_but_skips_rebound_module_names():
    source = """from package import RangeParameter
RangeParameter()
"""
    data = build_python_import_hover_data(source, {"RangeParameter": "description"})
    assert len(data["items"]) == 1
    assert data["items"][0]["range"]["startLineNumber"] == 2

    rebound_source = source + "RangeParameter = object()\nRangeParameter()\n"
    rebound = build_python_import_hover_data(
        rebound_source, {"RangeParameter": "description"}
    )
    assert rebound["items"] == []


@pytest.mark.parametrize(
    "import_statement,reference",
    [
        ("import package", "package.RangeParameter"),
        ("import package.module", "package.module.RangeParameter"),
        ("import package.module as pm", "pm.RangeParameter"),
    ],
)
def test_import_hover_resolves_qualified_module_references(import_statement, reference):
    source = f"{import_statement}\nvalue = '😀'; {reference}()"
    data = build_python_import_hover_data(source, {"RangeParameter": "description"})
    prefix = f"value = '😀'; {reference[:-len('RangeParameter')]}"
    end = f"value = '😀'; {reference}"
    assert data["items"] == [{
        "range": {
            "startLineNumber": 2,
            "startColumn": len(prefix.encode("utf-16-le")) // 2 + 1,
            "endLineNumber": 2,
            "endColumn": len(end.encode("utf-16-le")) // 2 + 1,
        },
        "markdown": "description",
    }]


def test_qualified_import_hover_skips_local_module_alias_shadowing():
    source = """import package.module as pm
def parameter_shadow(pm):
    return pm.RangeParameter()
def local_shadow():
    pm = object()
    return pm.RangeParameter()
def imported():
    return pm.RangeParameter()
"""
    data = build_python_import_hover_data(source, {"RangeParameter": "description"})
    assert [item["range"]["startLineNumber"] for item in data["items"]] == [8]


def test_definition_hover_resolves_top_level_classes_and_functions_by_scope():
    source = '''class RangeParameter:
    pass
def make_parameter():
    return RangeParameter()
def parameter_shadow(RangeParameter):
    return RangeParameter()
def local_shadow():
    RangeParameter = object()
    return RangeParameter()
text = "RangeParameter"; RangeParameter()
# RangeParameter
'''
    data = build_python_definition_hover_data(
        source, {"RangeParameter": "Application class"}
    )
    assert [item["range"]["startLineNumber"] for item in data["items"]] == [1, 4, 10]
    assert data["items"][0]["range"] == {
        "startLineNumber": 1,
        "startColumn": 7,
        "endLineNumber": 1,
        "endColumn": 21,
    }
    for item in data["items"]:
        assert item["markdown"] == "Application class"


def test_definition_hover_ignores_ambiguous_or_rebound_definitions():
    duplicated = "class RangeParameter: pass\nclass RangeParameter: pass\nRangeParameter()\n"
    assert build_python_definition_hover_data(
        duplicated, {"RangeParameter": "description"}
    )["items"] == []
    rebound = "class RangeParameter: pass\nRangeParameter = object()\nRangeParameter()\n"
    assert build_python_definition_hover_data(
        rebound, {"RangeParameter": "description"}
    )["items"] == []


def test_semantic_hover_combines_import_and_definition_references():
    source = """from package import ExternalParameter as EP
class LocalParameter:
    pass
EP()
LocalParameter()
"""
    data = build_python_semantic_hover_data(source, {
        "ExternalParameter": "Imported parameter",
        "LocalParameter": "Defined parameter",
    })
    assert [item["markdown"] for item in data["items"]] == [
        "Defined parameter", "Imported parameter", "Defined parameter",
    ]

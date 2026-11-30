import pytest

from monaco_dash_editor import build_python_completion_data, build_python_hover_data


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

"""Helpers for building snapshot-bound Monaco hover descriptions."""

import io
import keyword
import token
import tokenize
from collections.abc import Mapping


def build_python_hover_data(source: str, descriptions: Mapping[str, str]) -> dict:
    """Find exact Python names outside comments and strings.

    This is lexical matching, not import, alias or scope resolution. All string
    contents (including f-string expressions) are excluded on every supported
    Python version. Ranges use Monaco's 1-based UTF-16 columns and exclusive ends.

    Raises TypeError or ValueError for invalid arguments, and ValueError when
    tokenization fails. No partial mapping is returned for malformed tokens.
    """
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    if not isinstance(descriptions, Mapping):
        raise TypeError("descriptions must map Python identifiers to Markdown strings")
    for name, description in descriptions.items():
        if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name):
            raise ValueError(f"Not a Python identifier: {name!r}")
        if not isinstance(description, str):
            raise TypeError(f"Description for {name!r} must be a string")

    # Normalize line endings for tokenize without changing Monaco line/column positions.
    lexical_source = source.replace("\r\n", "\n").replace("\r", "\n")
    lines = lexical_source.split("\n")
    items = []
    string_depth = 0
    try:
        for item in tokenize.generate_tokens(io.StringIO(lexical_source).readline):
            kind = token.tok_name[item.type]
            # Python >=3.12 tokenizes f-string expressions separately; >=3.14
            # does the same for template strings. Older versions emit STRING.
            if kind in ("FSTRING_START", "TSTRING_START"):
                string_depth += 1
            elif kind in ("FSTRING_END", "TSTRING_END"):
                string_depth -= 1
            elif item.type == token.ERRORTOKEN:
                raise ValueError(
                    f"Cannot tokenize Python at line {item.start[0]}, "
                    f"column {item.start[1] + 1}: {item.string!r}"
                )
            elif (
                not string_depth
                and item.type == token.NAME
                and item.string in descriptions
            ):
                line_number, start = item.start
                _, end = item.end
                line = lines[line_number - 1]
                items.append({
                    "range": {
                        "startLineNumber": line_number,
                        "startColumn": len(line[:start].encode("utf-16-le")) // 2 + 1,
                        "endLineNumber": line_number,
                        "endColumn": len(line[:end].encode("utf-16-le")) // 2 + 1,
                    },
                    "markdown": descriptions[item.string],
                })
    except (tokenize.TokenError, IndentationError, SyntaxError) as error:
        raise ValueError(f"Cannot tokenize Python: {error}") from error

    return {"source": source, "items": items}


def build_python_completion_data(
    descriptions: Mapping[str, str], *, kind: str = "Class"
) -> dict:
    """Build Monaco completion items from the same Python symbol catalog as hovers.

    Suggestions insert exact catalog names. This is a lexical catalog, not
    import, scope, comment, string, or semantic-context resolution.
    """
    if not isinstance(descriptions, Mapping):
        raise TypeError("descriptions must map Python identifiers to Markdown strings")
    completion_kinds = {
        "Text", "Method", "Function", "Constructor", "Field", "Variable", "Class",
        "Struct", "Interface", "Module", "Property", "Event", "Operator", "Unit",
        "Value", "Constant", "Enum", "EnumMember", "Keyword", "Snippet", "Color",
        "File", "Reference", "Folder", "TypeParameter", "User", "Issue",
    }
    if not isinstance(kind, str):
        raise TypeError("kind must be a Monaco completion kind string")
    if kind not in completion_kinds:
        raise ValueError(f"Unknown Monaco completion kind: {kind!r}")
    items = []
    for name, description in descriptions.items():
        if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name):
            raise ValueError(f"Not a Python identifier: {name!r}")
        if not isinstance(description, str):
            raise TypeError(f"Description for {name!r} must be a string")
        items.append({
            "label": name,
            "insertText": name,
            "kind": kind,
            "detail": f"Application {kind.lower()}",
            "documentation": description,
        })
    return {"items": items}

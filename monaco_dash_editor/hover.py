"""Helpers for building snapshot-bound Monaco hover descriptions."""

import ast
import io
import keyword
import symtable
import token
import tokenize
from collections.abc import Mapping
from typing import Optional


def _validate_source_and_descriptions(source, descriptions):
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    if not isinstance(descriptions, Mapping):
        raise TypeError("descriptions must map Python identifiers to Markdown strings")
    for name, description in descriptions.items():
        if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name):
            raise ValueError(f"Not a Python identifier: {name!r}")
        if not isinstance(description, str):
            raise TypeError(f"Description for {name!r} must be a string")
    return source.replace("\r\n", "\n").replace("\r", "\n")


def _python_range(lines, node):
    start_line = lines[node.lineno - 1]
    end_line = lines[node.end_lineno - 1]
    start_prefix = start_line.encode("utf-8")[:node.col_offset].decode("utf-8")
    end_prefix = end_line.encode("utf-8")[:node.end_col_offset].decode("utf-8")
    return {
        "startLineNumber": node.lineno,
        "startColumn": len(start_prefix.encode("utf-16-le")) // 2 + 1,
        "endLineNumber": node.end_lineno,
        "endColumn": len(end_prefix.encode("utf-16-le")) // 2 + 1,
    }


def _attribute_parts(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None, ()
    return node.id, tuple(reversed(parts))


def build_python_hover_data(source: str, descriptions: Mapping[str, str]) -> dict:
    """Find exact Python names outside comments and strings.

    This is lexical matching, not import, alias or scope resolution. All string
    contents (including f-string expressions) are excluded on every supported
    Python version. Ranges use Monaco's 1-based UTF-16 columns and exclusive ends.

    Raises TypeError or ValueError for invalid arguments, and ValueError when
    tokenization fails. No partial mapping is returned for malformed tokens.
    """
    lexical_source = _validate_source_and_descriptions(source, descriptions)

    # Normalize line endings for tokenize without changing Monaco line/column positions.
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


def build_python_import_hover_data(source: str, descriptions: Mapping[str, str]) -> dict:
    """Resolve top-level ``from ... import Name [as Alias]`` references.

    Catalog keys refer to the imported name, while hover ranges point to its
    local name at load references. Module-level imports are resolved in module,
    function and class scopes unless that scope shadows the name. This is a
    limited static lookup: it does not follow re-exports, dynamic imports,
    ``import package`` attributes, or control-flow-dependent rebinding.
    """
    lexical_source = _validate_source_and_descriptions(source, descriptions)
    try:
        tree = ast.parse(lexical_source)
        module_symbols = symtable.symtable(lexical_source, "<string>", "exec")
    except (SyntaxError, ValueError) as error:
        raise ValueError(f"Cannot parse Python for import resolution: {error}") from error

    bindings = {}
    module_bindings = {}
    ambiguous = set()

    def bind(local_name, binding, target):
        existing = bindings.get(local_name)
        if existing is None:
            existing = module_bindings.get(local_name)
        current = (binding, target)
        if existing is not None and existing != current:
            ambiguous.add(local_name)
        elif binding == "symbol":
            bindings[local_name] = current
        else:
            module_bindings[local_name] = current

    for statement in tree.body:
        if isinstance(statement, ast.ImportFrom):
            for alias in statement.names:
                local_name = alias.asname or alias.name
                bind(local_name, "symbol", alias.name)
        elif isinstance(statement, ast.Import):
            for alias in statement.names:
                local_name = alias.asname or alias.name.split(".", 1)[0]
                visible_module = alias.asname or alias.name
                bind(local_name, "module", (visible_module, alias.name))
    for name in ambiguous:
        bindings.pop(name, None)
        module_bindings.pop(name, None)

    lines = lexical_source.split("\n")
    items = []

    class ReferenceVisitor(ast.NodeVisitor):
        def __init__(self):
            self.scope = module_symbols

        def visit_FunctionDef(self, node):
            parent = self.scope
            for expression in (*node.decorator_list, *node.args.defaults,
                               *(value for value in node.args.kw_defaults if value is not None),
                               *(arg.annotation for arg in (
                                   *node.args.posonlyargs, *node.args.args,
                                   *node.args.kwonlyargs,
                               ) if arg.annotation), node.returns):
                if expression is not None:
                    self.visit(expression)
            child = next((
                candidate for candidate in parent.get_children()
                if candidate.get_name() == node.name
                and candidate.get_lineno() == node.lineno
                and candidate.get_type() == "function"
            ), None)
            if child is not None:
                self.scope = child
                for statement in node.body:
                    self.visit(statement)
                self.scope = parent

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_ClassDef(self, node):
            parent = self.scope
            for expression in (*node.decorator_list, *node.bases,
                               *(keyword.value for keyword in node.keywords)):
                self.visit(expression)
            child = next((
                candidate for candidate in parent.get_children()
                if candidate.get_name() == node.name
                and candidate.get_lineno() == node.lineno
                and candidate.get_type() == "class"
            ), None)
            if child is not None:
                self.scope = child
                for statement in node.body:
                    self.visit(statement)
                self.scope = parent

        def visit_Lambda(self, node):
            for default in (*node.args.defaults,
                            *(value for value in node.args.kw_defaults if value is not None)):
                self.visit(default)

        def visit_ListComp(self, node):
            return

        visit_SetComp = visit_ListComp
        visit_DictComp = visit_ListComp
        visit_GeneratorExp = visit_ListComp

        def visit_Name(self, node):
            if not isinstance(node.ctx, ast.Load) or node.id not in bindings:
                return
            try:
                symbol = self.scope.lookup(node.id)
            except KeyError:
                return
            if self.scope is module_symbols:
                is_import_binding = symbol.is_imported() and not symbol.is_assigned()
            else:
                is_import_binding = symbol.is_global()
            if not is_import_binding or bindings[node.id][0] != "symbol":
                return
            imported_name = bindings[node.id][1]
            if imported_name not in descriptions:
                return
            items.append({
                "range": _python_range(lines, node),
                "markdown": descriptions[imported_name],
            })

        def visit_Attribute(self, node):
            if not isinstance(node.ctx, ast.Load):
                self.generic_visit(node)
                return
            root, attributes = _attribute_parts(node)
            binding = module_bindings.get(root)
            if binding and node.attr in descriptions:
                try:
                    symbol = self.scope.lookup(root)
                except KeyError:
                    symbol = None
                if self.scope is module_symbols:
                    is_import_binding = (
                        symbol is not None and symbol.is_imported() and not symbol.is_assigned()
                    )
                else:
                    is_import_binding = symbol is not None and symbol.is_global()
                visible_module, _imported_module = binding[1]
                if (
                    is_import_binding
                    and ".".join((root, *attributes[:-1])) == visible_module
                ):
                    end_line = lines[node.end_lineno - 1]
                    end_prefix = end_line.encode("utf-8")[:node.end_col_offset].decode("utf-8")
                    token_start = (
                        end_line.encode("utf-8")[:node.end_col_offset - len(node.attr.encode("utf-8"))]
                        .decode("utf-8")
                    )
                    items.append({
                        "range": {
                            "startLineNumber": node.end_lineno,
                            "startColumn": len(token_start.encode("utf-16-le")) // 2 + 1,
                            "endLineNumber": node.end_lineno,
                            "endColumn": len(end_prefix.encode("utf-16-le")) // 2 + 1,
                        },
                        "markdown": descriptions[node.attr],
                    })
            self.visit(node.value)

    ReferenceVisitor().visit(tree)
    items.sort(key=lambda item: (
        item["range"]["startLineNumber"], item["range"]["startColumn"]
    ))
    return {"source": source, "items": items}


def build_python_definition_hover_data(source: str, descriptions: Mapping[str, str]) -> dict:
    """Resolve references to unambiguous top-level class/function definitions.

    Definition names must be present in ``descriptions``. References in nested
    functions and classes are included unless their scope shadows the name.
    This does not resolve nested definitions, assignments, or attribute names.
    """
    lexical_source = _validate_source_and_descriptions(source, descriptions)
    try:
        tree = ast.parse(lexical_source)
        module_symbols = symtable.symtable(lexical_source, "<string>", "exec")
    except (SyntaxError, ValueError) as error:
        raise ValueError(f"Cannot parse Python for definition lookup: {error}") from error

    definitions = {}
    for statement in tree.body:
        if isinstance(statement, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if statement.name in descriptions:
                definitions.setdefault(statement.name, []).append(statement)

    class ModuleWrites(ast.NodeVisitor):
        def __init__(self):
            self.names = set()

        def visit_FunctionDef(self, node):
            return

        visit_AsyncFunctionDef = visit_FunctionDef
        visit_ClassDef = visit_FunctionDef

        def visit_Name(self, node):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                self.names.add(node.id)

    writes = ModuleWrites()
    for statement in tree.body:
        writes.visit(statement)

    resolved = set()
    definition_nodes = {}
    for name, nodes in definitions.items():
        if len(nodes) != 1 or name in writes.names:
            continue
        try:
            symbol = module_symbols.lookup(name)
        except KeyError:
            continue
        if symbol.is_local() and symbol.is_assigned() and not symbol.is_imported():
            resolved.add(name)
            definition_nodes[name] = nodes[0]

    lines = lexical_source.split("\n")
    items = []
    for name, node in definition_nodes.items():
        line = lines[node.lineno - 1]
        stripped = line.lstrip()
        prefix = (
            "async def " if isinstance(node, ast.AsyncFunctionDef)
            else "def " if isinstance(node, ast.FunctionDef)
            else "class "
        )
        start = len(line) - len(stripped) + len(prefix)
        before = line[:start]
        through_name = line[:start + len(name)]
        items.append({
            "range": {
                "startLineNumber": node.lineno,
                "startColumn": len(before.encode("utf-16-le")) // 2 + 1,
                "endLineNumber": node.lineno,
                "endColumn": len(through_name.encode("utf-16-le")) // 2 + 1,
            },
            "markdown": descriptions[name],
        })

    class ReferenceVisitor(ast.NodeVisitor):
        def __init__(self):
            self.scope = module_symbols

        def visit_FunctionDef(self, node):
            parent = self.scope
            for expression in (
                *node.decorator_list,
                *node.args.defaults,
                *(value for value in node.args.kw_defaults if value is not None),
                *(arg.annotation for arg in (
                    *node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs,
                ) if arg.annotation),
                node.returns,
            ):
                if expression is not None:
                    self.visit(expression)
            child = next((
                candidate for candidate in parent.get_children()
                if candidate.get_name() == node.name
                and candidate.get_lineno() == node.lineno
                and candidate.get_type() == "function"
            ), None)
            if child is None:
                return
            self.scope = child
            for statement in node.body:
                self.visit(statement)
            self.scope = parent

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_ClassDef(self, node):
            parent = self.scope
            for expression in (*node.decorator_list, *node.bases,
                               *(keyword.value for keyword in node.keywords)):
                self.visit(expression)
            child = next((
                candidate for candidate in parent.get_children()
                if candidate.get_name() == node.name
                and candidate.get_lineno() == node.lineno
                and candidate.get_type() == "class"
            ), None)
            if child is None:
                return
            self.scope = child
            for statement in node.body:
                self.visit(statement)
            self.scope = parent

        def visit_ListComp(self, node):
            return

        visit_SetComp = visit_ListComp
        visit_DictComp = visit_ListComp
        visit_GeneratorExp = visit_ListComp

        def visit_Name(self, node):
            if node.id not in resolved or not isinstance(node.ctx, ast.Load):
                return
            try:
                symbol = self.scope.lookup(node.id)
            except KeyError:
                return
            if self.scope is module_symbols:
                matches_definition = symbol.is_local() and symbol.is_assigned()
            else:
                matches_definition = symbol.is_global()
            if not matches_definition:
                return
            items.append({
                "range": _python_range(lines, node),
                "markdown": descriptions[node.id],
            })

    ReferenceVisitor().visit(tree)
    items.sort(key=lambda item: (
        item["range"]["startLineNumber"], item["range"]["startColumn"]
    ))
    return {"source": source, "items": items}


def build_python_semantic_hover_data(source: str, descriptions: Mapping[str, str]) -> dict:
    """Build hovers for imported symbols and top-level definitions in source."""
    imported = build_python_import_hover_data(source, descriptions)
    defined = build_python_definition_hover_data(source, descriptions)
    items = imported["items"] + defined["items"]
    items.sort(key=lambda item: (
        item["range"]["startLineNumber"], item["range"]["startColumn"]
    ))
    return {"source": source, "items": items}


_COMPLETION_KINDS = {
    "Text", "Method", "Function", "Constructor", "Field", "Variable", "Class",
    "Struct", "Interface", "Module", "Property", "Event", "Operator", "Unit",
    "Value", "Constant", "Enum", "EnumMember", "Keyword", "Snippet", "Color",
    "File", "Reference", "Folder", "TypeParameter", "User", "Issue",
}


def _validate_completion_kind(kind):
    if not isinstance(kind, str):
        raise TypeError("kind must be a Monaco completion kind string")
    if kind not in _COMPLETION_KINDS:
        raise ValueError(f"Unknown Monaco completion kind: {kind!r}")


def build_python_completion_data(
    descriptions: Mapping[str, str], *, kind: str = "Class"
) -> dict:
    """Build Monaco completion items from the same Python symbol catalog as hovers.

    Suggestions insert exact catalog names. This is a lexical catalog, not
    import, scope, comment, string, or semantic-context resolution.
    """
    if not isinstance(descriptions, Mapping):
        raise TypeError("descriptions must map Python identifiers to Markdown strings")
    _validate_completion_kind(kind)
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


def build_python_import_completion_data(
    source: str,
    descriptions: Mapping[str, str],
    *,
    module_catalog: Optional[Mapping[str, Mapping[str, str]]] = None,
    kind: str = "Class",
) -> dict:
    """Build completions for catalog symbols imported by Python source.

    Top-level ``from ... import Name [as Alias]`` bindings become suggestions
    under their local names. Names shadowed by module assignments are omitted;
    function and class scopes annotate whether each suggestion is in scope.
    Optional module catalogs add qualified suggestions for direct ``import``
    statements. Nothing in the source is imported or executed.
    """
    lexical_source = _validate_source_and_descriptions(source, descriptions)
    _validate_completion_kind(kind)
    if module_catalog is None:
        module_catalog = {}
    elif not isinstance(module_catalog, Mapping):
        raise TypeError("module_catalog must map module paths to symbol descriptions")
    for module_name, members in module_catalog.items():
        if (
            not isinstance(module_name, str) or
            any(not part.isidentifier() or keyword.iskeyword(part)
                for part in module_name.split("."))
        ):
            raise ValueError(f"Not a Python module path: {module_name!r}")
        if not isinstance(members, Mapping):
            raise TypeError(f"Catalog for {module_name!r} must map names to descriptions")
        for name, description in members.items():
            if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name):
                raise ValueError(f"Not a Python identifier: {name!r}")
            if not isinstance(description, str):
                raise TypeError(f"Description for {module_name}.{name} must be a string")
    try:
        tree = ast.parse(lexical_source)
        module_symbols = symtable.symtable(lexical_source, "<string>", "exec")
    except (SyntaxError, ValueError) as error:
        raise ValueError(f"Cannot parse Python for completion data: {error}") from error

    imports = {}
    ambiguous = set()
    for statement in tree.body:
        if not isinstance(statement, ast.ImportFrom):
            continue
        for alias in statement.names:
            if alias.name not in descriptions:
                continue
            local_name = alias.asname or alias.name
            binding = (statement.level, statement.module, alias.name)
            if local_name in imports and imports[local_name] != binding:
                ambiguous.add(local_name)
            else:
                imports[local_name] = binding
    for name in ambiguous:
        imports.pop(name, None)

    module_imports = {}
    ambiguous_modules = set()
    for statement in tree.body:
        if not isinstance(statement, ast.Import):
            continue
        for alias in statement.names:
            if alias.name not in module_catalog:
                continue
            local_name = alias.asname or alias.name.split(".", 1)[0]
            binding = (alias.name, alias.asname or alias.name)
            if local_name in module_imports and module_imports[local_name] != binding:
                ambiguous_modules.add(local_name)
            else:
                module_imports[local_name] = binding
    for name in ambiguous_modules:
        module_imports.pop(name, None)

    module_scope = {}
    for local_name, imported_name in imports.items():
        try:
            symbol = module_symbols.lookup(local_name)
        except KeyError:
            continue
        if symbol.is_imported() and not symbol.is_assigned():
            module_scope[local_name] = imported_name[2]

    visible_modules = {}
    for local_name, binding in module_imports.items():
        try:
            symbol = module_symbols.lookup(local_name)
        except KeyError:
            continue
        if symbol.is_imported() and not symbol.is_assigned():
            visible_modules[local_name] = binding

    scope_names = set(module_scope) | set(visible_modules)
    scope_ranges = {name: [] for name in scope_names}

    def collect_shadowed_scopes(node, parent_symbols):
        for child_node in ast.iter_child_nodes(node):
            if not isinstance(child_node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                collect_shadowed_scopes(child_node, parent_symbols)
                continue
            child_type = "class" if isinstance(child_node, ast.ClassDef) else "function"
            child_symbols = next((
                candidate for candidate in parent_symbols.get_children()
                if candidate.get_name() == child_node.name
                and candidate.get_lineno() == child_node.lineno
                and candidate.get_type() == child_type
            ), None)
            if child_symbols is None:
                continue
            scope_start = child_node.body[0].lineno if child_node.body else child_node.end_lineno
            for name in scope_names:
                try:
                    symbol = child_symbols.lookup(name)
                except KeyError:
                    available = True
                else:
                    available = not (
                        (symbol.is_local() or symbol.is_free()) and
                        not symbol.is_global()
                    )
                scope_ranges[name].append({
                    "startLineNumber": scope_start,
                    "endLineNumber": child_node.end_lineno,
                    "available": available,
                })
            collect_shadowed_scopes(child_node, child_symbols)

    collect_shadowed_scopes(tree, module_symbols)
    items = []
    for local_name, imported_name in module_scope.items():
        item = {
            "label": local_name,
            "insertText": local_name,
            "kind": kind,
            "detail": f"Imported {kind.lower()}",
            "documentation": descriptions[imported_name],
        }
        ranges = scope_ranges[local_name]
        if ranges:
            item["scopeRanges"] = ranges
        items.append(item)
    seen = set()
    for local_name, (module_name, qualifier) in visible_modules.items():
        for name, description in module_catalog[module_name].items():
            identity = (qualifier, name)
            if identity in seen:
                continue
            seen.add(identity)
            item = {
                "label": name,
                "insertText": name,
                "kind": kind,
                "detail": f"Imported from {module_name}",
                "documentation": description,
                "qualifier": qualifier,
            }
            ranges = scope_ranges[local_name]
            if ranges:
                item["scopeRanges"] = ranges
            items.append(item)
    return {"items": items}

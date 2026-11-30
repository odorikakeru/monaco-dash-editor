# Local Monaco runtime and custom hovers (0.1)

## Compatibility

Version 0.1 targets **Dash >=4.5,<5** and Python >=3.9. Dash supplies React;
the component does not bundle a second copy. React 18.3.1 is the baseline.
React 19.2.4 is also supported for applications using libraries such as
dash-mantine-components 3.0:

```sh
REACT_VERSION=19.2.4 python app.py
```

Dash 4.5 treats React 19 as experimental. This library never changes the
application's React version.

Existing props remain available: `id` (including Dash dictionary IDs), `value`,
`language`, `theme`, `readOnly`, `height`, `options`, `className`, and `style`.
User edits update `value`; callbacks can also replace it. As before,
`options.readOnly` takes precedence over the top-level `readOnly` prop.

## Offline deployment and sizing

Monaco is bundled from ESM with its language assets, workers and fonts.
There is **no public CDN dependency or fallback**. Install the complete wheel
or sdist, not just the entry JavaScript file. Dash serves runtime files through
`_dash-component-suites`, including when the app has a pathname prefix.
Workers and lazy language chunks resolve relative to the served entry bundle,
not the current page URL.

The host app must also serve its own dependencies locally for the *whole
application* to work offline (Dash defaults to this). Allow same-origin scripts,
fonts and workers in the deployment's content security policy. Monaco CSS uses
injected style elements; a policy forbidding inline styles needs separate
deployment configuration and is not supported out of the box. Do not copy
component scripts to a different origin.

Bundled syntax languages include Python, YAML, SQL, JavaScript, TypeScript,
JSON, HTML and CSS. Local workers supply Monaco's built-in JSON,
JavaScript/TypeScript, CSS/SCSS/Less and HTML/Handlebars/Razor services,
plus the editor worker. **Python syntax highlighting is not a Python language
server**: Python imports, types and project symbols are not resolved.

The editor defaults to `automaticLayout=True`, which handles container
resizing and panels initially hidden with `display: none`. The container
must have a nonzero height when shown; percentage heights need a sized parent.
Setting `options={"automaticLayout": False}` opts out. Editors own distinct
models and dispose them, event listeners and custom hover providers on unmount.
Monaco's language services/workers are shared and may remain alive while idle.
Monaco themes are global: independently themed editors on the same page
are not supported.

## Loading and errors

The component reports these output props through Dash callbacks:

| Prop | Meaning |
|---|---|
| `status` | `"loading"`, `"ready"` or `"error"` |
| `error` | `None`, or `{"code": "...", "message": "..."}` |

```python
from dash import Input, Output, html

# Add html.Div(id="editor-message", role="status") to your layout.
@app.callback(Output("editor-message", "children"),
              Input("editor", "status"), Input("editor", "error"))
def report_editor_status(status, error):
    return error["message"] if error else ("Loading editor..." if status != "ready" else "")
```

These props describe editor initialization, not pending Dash callbacks;
do not write them from callbacks. A loading message and error banner are also
shown inside the component.

`ready` means the editor exists, not that every lazy language service has
started. Later asset or worker failures change the status to `error`.
Codes include `initialization_failed`, `asset_load_failed`, `worker_failed`
`invalid_hover_data`, `invalid_completion_data` and `invalid_navigation`.
Shared runtime failures are reported to all mounted
editors because language workers and chunks are shared. Fix missing assets
and reload the page to retry. An invalid hover mapping can be corrected
without reloading. A missing *entry bundle* cannot report component props,
because the component's code never runs.

## Custom hover descriptions

Supply precomputed descriptions for source positions without a language server:

```python
from monaco_dash_editor import MonacoDashEditor

script = "parameter = RangeParameter(1, 10)"
hover_data = {
    "source": script,
    "items": [{
        "range": {
            "startLineNumber": 1,
            "startColumn": 13,
            "endLineNumber": 1,
            "endColumn": 27,
        },
        "markdown": "**RangeParameter**\n\nHandles ranged parameters with a min and max.",
    }],
}

editor = MonacoDashEditor(
    id="script", language="python", value=script, hoverData=hover_data,
)
```

Ranges use Monaco's **1-based line numbers and UTF-16 columns**, with an
exclusive end. An emoji outside the Basic Multilingual Plane occupies two
columns. Multiple matching descriptions are combined, and custom hovers
coexist with built-in language hovers. Markdown is untrusted: raw HTML and
trusted command execution are disabled. Normal Markdown links are still links;
only supply descriptions your application intends users to see.

`source` must exactly match the current editor contents, including line endings.
After an edit, custom hovers are suppressed until a matching snapshot arrives;
undoing back to the snapshot makes them valid again. Invalid mappings report
`invalid_hover_data`; supplying a valid mapping or `None` clears that error.
Hovers are isolated to the owning model even when multiple editors share a
language. No server request is made when the pointer moves.

## Catalog-backed completions

The same descriptions can also populate Monaco's local suggestion list:

```python
from monaco_dash_editor import build_python_completion_data, build_python_hover_data

descriptions = {
    "RangeParameter": "Handles ranged parameters with a min and max.",
}
completion_data = build_python_completion_data(
    descriptions,
    kind="Class",  # Monaco kind; use "Enum" for enum names, for example.
)

editor = MonacoDashEditor(
    id="script",
    language="python",
    value=script,
    hoverData=build_python_hover_data(script, descriptions),
    completionData=completion_data,
)
```

Each completion item can instead be supplied directly:
`{"label": "RangeParameter", "insertText": "RangeParameter", "kind": "Class",
"detail": "ADAMS class", "documentation": "Description"}`. Only `label` is
required. `kind` must be a Monaco completion kind. The browser replaces the
current Monaco word and merges custom results with the language's built-in
suggestions. Catalog data is sent to the browser with the layout; keep it
reasonably small.

These are **catalog suggestions, not semantic IntelliSense**. The generic
catalog helper does not resolve imported aliases, local shadowing, comments,
strings, or Python syntax. Results are filtered by the current word prefix.
For imported symbols and basic scope filtering, use the import-aware helper
below. The component itself makes no request when showing suggestions; a Dash
callback that recomputes completion data does run when its inputs change.

### Import-aware Python completions

Build suggestions from the names imported by the current source:

```python
from monaco_dash_editor import build_python_import_completion_data

completion_data = build_python_import_completion_data(script, descriptions)
editor = MonacoDashEditor(
    id="script",
    language="python",
    value=script,
    completionData=completion_data,
)
```

Only catalog entries brought in by unambiguous top-level imports are suggested.
For `from ... import Name [as Alias]`, suggestions use the local names. To also
offer qualified members for module imports, pass a module catalog keyed by its
exact module path:

```python
module_catalog = {
    "adams.parameters": {
        "RangeParameter": "Handles ranged parameters with a min and max.",
    },
}
completion_data = build_python_import_completion_data(
    script, {}, module_catalog=module_catalog,
)
```

For `import adams.parameters as params`, these members are suggested after
`params.`. Names rebound at module scope are omitted. Function/class scopes
that locally shadow an imported name suppress that suggestion in the
shadowing scope. Update `completionData` when the source changes, for example
from a Dash callback. Invalid or incomplete Python raises `ValueError`; catch
it in the application and return `None` while the source is being edited.

This is still a bounded static feature: it does not follow conditional imports,
re-exports, dynamic imports, or control-flow-dependent rebinding. Suggestions
may still appear in comments and strings, and are not filtered by expression
type or expected argument type. Catalog completion data is sent to the browser
with the layout; keep it reasonably small.

## Jump to and highlight a range

Send a new command by updating the `navigation` prop. Every command has a unique
`id`, the exact current source snapshot, and a 1-based UTF-16 range with an
exclusive end:

```python
@app.callback(
    Output("script", "navigation"),
    Input("validation-message", "n_clicks"),
    State("script", "value"),
    prevent_initial_call=True,
)
def jump_to_message(_clicks, source):
    line = 8
    column = 5
    return {
        "id": _clicks,
        "source": source,
        "range": {
            "startLineNumber": line,
            "startColumn": column,
            "endLineNumber": line,
            "endColumn": column + len("RangeParameter"),
        },
        "reveal": "center",
        "highlight": True,
        "focus": True,
    }
```

`reveal` accepts `"center"` (default), `"top"` or `"nearest"`. The selected
range gets an editor decoration that remains until the next navigation command;
set `highlight=False` to clear it. Focus is enabled by default and can
be disabled. A stale snapshot or invalid range reports `invalid_navigation`
instead of navigating to the wrong text. Increment `id` for each command;
reusing an id intentionally does not repeat it.

## Find Python identifier occurrences

Use the optional standard-library helper to generate ranges from a symbol catalog:

```python
from monaco_dash_editor import build_python_hover_data

descriptions = {
    "RangeParameter": "**RangeParameter**\n\nHandles ranged parameters with a min and max.",
}
hover_data = build_python_hover_data(script, descriptions)
```

The helper finds complete identifier tokens, excluding comments and all string
contents, including docstrings. For consistent behavior across Python versions,
**f-string expressions are also excluded** in this first implementation.
It handles CRLF/LF/CR line endings and converts positions to UTF-16 columns.

This is **lexical matching**, not IntelliSense symbol resolution: assignments,
definitions and attribute names with the same spelling also match; aliases,
imports and local shadowing are not resolved. Tokenization follows the Python
interpreter running the helper, not an independently chosen grammar.

### Resolve direct and qualified imports

For code that imports catalog symbols, use the AST-based helper to resolve
top-level `from ... import ...` bindings, local aliases and qualified module
references:

```python
from monaco_dash_editor import build_python_import_hover_data

source = """from adams.parameters import RangeParameter as RP
parameter = RP(1, 10)
"""
hover_data = build_python_import_hover_data(source, descriptions)

qualified_source = """import adams.parameters as params
parameter = params.RangeParameter(1, 10)
"""
qualified_hover_data = build_python_import_hover_data(qualified_source, descriptions)
```

Hover ranges are generated for references that resolve to the imported symbol,
including uses in functions and class methods. Function parameters and local
assignments that shadow the import are excluded. F-string expressions are
treated as Python expressions. As with the lexical helper, this is a local,
static analysis feature; it does not import or execute the user's code.

This first semantic step only recognizes unambiguous, top-level imports. Imported
symbol names must be present in the description catalog; qualified references
must use the directly imported module path (or its explicit alias). It does not
follow re-exports, dynamic or conditional imports, or control-flow-dependent
rebinding; comprehensions are skipped. Invalid or incomplete Python raises
`ValueError`. Use `build_python_hover_data` when lexical name matching is
preferred, or provide explicit ranges when the application has richer semantic
information.

To combine imported symbols with catalogued top-level classes and functions
defined in the same source, use `build_python_semantic_hover_data`:

```python
from monaco_dash_editor import build_python_semantic_hover_data

hover_data = build_python_semantic_hover_data(script, descriptions)
```

It includes declaration sites and references in module, function and class
scopes, while excluding names shadowed by parameters or local assignments.
Nested definitions, arbitrary assignments, and Python attribute/type inference
are not resolved.

To refresh after edits:

```python
@app.callback(Output("script", "hoverData"), Input("script", "value"))
def update_hover_data(source):
    return build_python_hover_data(source, descriptions)
```

For large files, debounce/throttle this callback in the application. Malformed
tokens (such as an unfinished triple-quoted string or open parenthesis) raise
`ValueError` rather than returning a partial mapping. Applications should catch
that exception, report it in their own validation UI and return `None` to clear
hovers while the document is incomplete. Tokenization is not full syntax
validation and does not execute the script.

Python language-server integration and full-project semantic analysis are not
included.

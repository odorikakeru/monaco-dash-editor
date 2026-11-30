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
and `invalid_hover_data`. Shared runtime failures are reported to all mounted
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

### Find Python identifier occurrences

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
imports and local shadowing are not resolved. Use explicit `hoverData` ranges
when the application has better semantic information. Tokenization follows the
Python interpreter running the helper, not an independently chosen grammar.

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

Jump-to/highlight commands, Python language-server integration and semantic
symbol lookup are not included.

import json
import os

from dash import Dash, Input, Output, State, html

from monaco_dash_editor import MonacoDashEditor, build_python_hover_data

SOURCE = 'text = "😀"; RangeParameter(1)\n# RangeParameter'
CATALOG = {"RangeParameter": "**RangeParameter** — Handles ranged parameters with a min and max"}
SECOND_ID = {"type": "script", "index": 1}


def create_app():
    app = Dash(__name__, url_base_pathname="/editor/")

    def dynamic_editor():
        return MonacoDashEditor(
            id="dynamic-editor",
            language="python",
            value=SOURCE,
            hoverData=build_python_hover_data(SOURCE, CATALOG),
            height="140px",
        )

    children = [
        html.Button("Show/hide panel", id="toggle-panel"),
        html.Button("Mount/unmount", id="toggle-mount"),
        html.Button("Refresh hover", id="refresh-hover"),
        html.Button("Switch language", id="switch-language"),
        html.Button("Server edit", id="server-edit"),
        html.Button("Bad mapping", id="bad-mapping"),
        html.Div(id="panel", style={"display": "none"}, children=html.Div(
            id="dynamic", children=dynamic_editor(),
        )),
        MonacoDashEditor(
            id="python-editor", language="python", value=SOURCE,
            height="160px", hoverData=build_python_hover_data(SOURCE, CATALOG),
            options={"minimap": {"enabled": False}, "hover": {"delay": 0}},
        ),
        MonacoDashEditor(
            id=SECOND_ID, language="python", value=SOURCE, height="130px",
            hoverData=build_python_hover_data(SOURCE, {"RangeParameter": "SECOND EDITOR ONLY"}),
        ),
        MonacoDashEditor(
            id="json-editor", language="json", value='{"bad": }', height="130px",
        ),
        MonacoDashEditor(
            id="js-editor", language="javascript", value="const = ;", height="130px",
        ),
        html.Pre(id="status-output"),
        html.Pre(id="value-output"),
        html.Pre(id="dict-value-output"),
    ]

    if os.environ.get("MDE_DMC") == "1":
        import dash_mantine_components as dmc

        children.append(dmc.Accordion([
            dmc.AccordionItem([
                dmc.AccordionControl("Accordion editor"),
                dmc.AccordionPanel(MonacoDashEditor(
                    id="accordion-editor", value=SOURCE, language="python", height="160px",
                )),
            ], value="editor"),
        ], id="accordion", keepMounted=True))
        app.layout = dmc.MantineProvider(children)
    else:
        app.layout = html.Div(children)

    @app.callback(Output("status-output", "children"),
                  Input("python-editor", "status"), Input("python-editor", "error"),
                  Input("json-editor", "status"), Input("json-editor", "error"))
    def status(python_status, python_error, json_status, json_error):
        return json.dumps({
            "python": {"status": python_status, "error": python_error},
            "json": {"status": json_status, "error": json_error},
        })

    app.callback(Output("value-output", "children"), Input("python-editor", "value"))(lambda value: value)
    app.callback(Output("dict-value-output", "children"), Input(SECOND_ID, "value"))(lambda value: value)

    @app.callback(Output("panel", "style"), Input("toggle-panel", "n_clicks"))
    def panel(clicks):
        return {"display": "block" if (clicks or 0) % 2 else "none"}

    @app.callback(Output("dynamic", "children"), Input("toggle-mount", "n_clicks"),
                  prevent_initial_call=True)
    def mount(clicks):
        return None if clicks % 2 else dynamic_editor()

    @app.callback(Output("python-editor", "hoverData"),
                  Input("refresh-hover", "n_clicks"), Input("bad-mapping", "n_clicks"),
                  State("python-editor", "value"), prevent_initial_call=True)
    def refresh(_refresh, _bad, source):
        from dash import ctx
        if ctx.triggered_id == "bad-mapping":
            return {"source": source, "items": [{"range": {}, "markdown": "invalid"}]}
        return build_python_hover_data(source, CATALOG)

    @app.callback(Output("python-editor", "language"), Input("switch-language", "n_clicks"),
                  prevent_initial_call=True)
    def language(clicks):
        return "plaintext" if clicks % 2 else "python"

    @app.callback(Output("python-editor", "value"), Input("server-edit", "n_clicks"),
                  prevent_initial_call=True)
    def server_edit(_clicks):
        return "RangeParameter(42)"

    return app

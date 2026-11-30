import json
import os
from pathlib import Path

from dash import Dash, html
import pytest

import monaco_dash_editor
from monaco_dash_editor import MonacoDashEditor


@pytest.mark.parametrize("serve_locally", [True, False])
def test_all_runtime_assets_are_packaged_registered_and_locally_served(serve_locally):
    base = Path(monaco_dash_editor.__file__).parent
    if os.environ.get("MDE_EXPECT_INSTALLED") == "1":
        assert not base.resolve().is_relative_to(Path(__file__).resolve().parents[1])
    assets = json.loads((base / "runtime-assets.json").read_text())
    generated_component = (base / "MonacoDashEditor.py").read_text()
    assert "completionData" in generated_component
    assert "navigation" in generated_component
    assert assets
    assert {item["relative_package_path"] for item in monaco_dash_editor._js_dist} == set(assets)
    assert all("external_url" not in item for item in monaco_dash_editor._js_dist)
    for name in assets:
        assert (base / name).is_file(), name
    for worker in ("editor", "json", "css", "html", "typescript"):
        assert any(name.startswith(f"monaco-{worker}-worker.") and name.endswith(".js") for name in assets)
    assert any(name.endswith(".ttf") for name in assets)

    app = Dash(__name__, url_base_pathname="/prefix/", serve_locally=serve_locally)
    app.layout = html.Div(MonacoDashEditor(id="editor"))
    client = app.server.test_client()
    index = client.get("/prefix/").get_data(as_text=True)
    assert "/prefix/_dash-component-suites/monaco_dash_editor/" in index
    for name in assets:
        response = client.get("/prefix/_dash-component-suites/monaco_dash_editor/" + name)
        assert response.status_code == 200, name
        assert response.data == (base / name).read_bytes(), name

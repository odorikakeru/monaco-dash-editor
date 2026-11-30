import json
from pathlib import Path

from ._imports_ import *
from ._imports_ import __all__
from .hover import (
    build_python_completion_data,
    build_python_definition_hover_data,
    build_python_hover_data,
    build_python_import_completion_data,
    build_python_import_hover_data,
    build_python_semantic_hover_data,
)

_basepath = Path(__file__).parent
with (_basepath / "package-info.json").open() as _file:
    __version__ = json.load(_file)["version"]

with (_basepath / "runtime-assets.json").open() as _file:
    _runtime_assets = json.load(_file)

# Dynamic resources are served by Dash but not inserted as script tags.
_js_dist = [
    {
        "relative_package_path": _asset,
        "namespace": "monaco_dash_editor",
        **({} if _asset == "monaco_dash_editor.min.js" else {"dynamic": True}),
    }
    for _asset in _runtime_assets
]
_css_dist = []

for _component in __all__:
    setattr(globals()[_component], "_js_dist", _js_dist)
    setattr(globals()[_component], "_css_dist", _css_dist)

__all__ = [
    *__all__,
    "build_python_completion_data",
    "build_python_definition_hover_data",
    "build_python_hover_data",
    "build_python_import_completion_data",
    "build_python_import_hover_data",
    "build_python_semantic_hover_data",
]

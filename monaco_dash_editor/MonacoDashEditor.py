# AUTO GENERATED FILE - DO NOT EDIT

import typing  # noqa: F401
from typing_extensions import TypedDict, NotRequired, Literal # noqa: F401
from dash.development.base_component import Component, _explicitize_args
try:
    from dash.types import NumberType  # noqa: F401
except ImportError:
    # Backwards compatibility for dash<=4.1.0
    if typing.TYPE_CHECKING:
        raise
    NumberType = typing.Union[  # noqa: F401
        typing.SupportsFloat, typing.SupportsInt, typing.SupportsComplex
    ]

ComponentSingleType = typing.Union[str, int, float, Component, None]
ComponentType = typing.Union[
    ComponentSingleType,
    typing.Sequence[ComponentSingleType],
]


class MonacoDashEditor(Component):
    """A MonacoDashEditor component.
A locally bundled Monaco editor with snapshot-bound custom hover descriptions.

Keyword arguments:

- id (string | dict; optional):
    The ID used to identify this component in Dash callbacks. Can be a
    string or a dictionary with additional data attributes.

- className (string; default ''):
    Additional CSS class for the container Allows custom styling of
    the editor container Defaults to an empty string.

- error (dict; optional):
    Output: the latest failure, or None. Runtime failures remain until
    remount; invalid_hover_data clears when a valid mapping is
    supplied.

    `error` is a dict with keys:

    - code (string; required)

    - message (string; required)

- height (string; default '300px'):
    Height of the editor Defaults to '300px'.

- hoverData (dict; optional):
    Snapshot-bound custom hover descriptions. Positions are 1-based
    UTF-16 columns with exclusive ends. Hovers are suppressed unless
    source exactly matches the current model. Markdown is untrusted;
    raw HTML is disabled.

    `hoverData` is a dict with keys:

    - source (string; required)

    - items (list of dicts; required)

        `items` is a list of dicts with keys:

        - range (dict; required)

            `range` is a dict with keys:

            - startLineNumber (number; required)

            - startColumn (number; required)

            - endLineNumber (number; required)

            - endColumn (number; required)

        - markdown (string; required)

- language (string; default 'javascript'):
    The programming language for syntax highlighting Supports various
    languages like 'javascript', 'python', 'json', etc. Defaults to
    'javascript'.

- options (dict; optional):
    Additional Monaco Editor configuration options Allows fine-tuning
    of editor behavior and appearance Defaults to an empty object.

- readOnly (boolean; default False):
    Make editor read-only Prevents user from modifying the content
    Defaults to False.

- status (a value equal to: 'loading', 'ready', 'error'; optional):
    Output: editor initialization status. Worker or asset failures
    also set this to error; ready means the editor exists, not that
    every lazy service has already started. Do not set this property
    in callbacks.

- theme (string; default 'vs-light'):
    Editor theme Supports 'vs-light', 'vs-dark', 'hc-black' Defaults
    to 'vs-light'.

- value (string; default ''):
    Current content/value of the editor Defaults to an empty string."""
    _children_props: typing.List[str] = []
    _base_nodes = ['children']
    _namespace = 'monaco_dash_editor'
    _type = 'MonacoDashEditor'
    HoverDataItemsRange = TypedDict(
        "HoverDataItemsRange",
            {
            "startLineNumber": NumberType,
            "startColumn": NumberType,
            "endLineNumber": NumberType,
            "endColumn": NumberType
        }
    )

    HoverDataItems = TypedDict(
        "HoverDataItems",
            {
            "range": "HoverDataItemsRange",
            "markdown": str
        }
    )

    HoverData = TypedDict(
        "HoverData",
            {
            "source": str,
            "items": typing.Sequence["HoverDataItems"]
        }
    )

    Error = TypedDict(
        "Error",
            {
            "code": str,
            "message": str
        }
    )


    def __init__(
        self,
        id: typing.Optional[typing.Union[str, dict]] = None,
        height: typing.Optional[str] = None,
        language: typing.Optional[str] = None,
        value: typing.Optional[str] = None,
        theme: typing.Optional[str] = None,
        readOnly: typing.Optional[bool] = None,
        options: typing.Optional[dict] = None,
        className: typing.Optional[str] = None,
        style: typing.Optional[typing.Any] = None,
        hoverData: typing.Optional["HoverData"] = None,
        status: typing.Optional[Literal["loading", "ready", "error"]] = None,
        error: typing.Optional["Error"] = None,
        **kwargs
    ):
        self._prop_names = ['id', 'className', 'error', 'height', 'hoverData', 'language', 'options', 'readOnly', 'status', 'style', 'theme', 'value']
        self._valid_wildcard_attributes =            []
        self.available_properties = ['id', 'className', 'error', 'height', 'hoverData', 'language', 'options', 'readOnly', 'status', 'style', 'theme', 'value']
        self.available_wildcard_properties =            []
        _explicit_args = kwargs.pop('_explicit_args')
        _locals = locals()
        _locals.update(kwargs)  # For wildcard attrs and excess named props
        args = {k: _locals[k] for k in _explicit_args}

        super(MonacoDashEditor, self).__init__(**args)

setattr(MonacoDashEditor, "__init__", _explicitize_args(MonacoDashEditor.__init__))

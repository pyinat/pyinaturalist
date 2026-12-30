"""Custom type annotation formatting for sphinx-autodoc-typehints.

Multiple-choice params use aliases like ``MultiCCLicense = CCLicense | Iterable[CCLicense]``, which
by default render the full ``Literal[...]`` choice list twice. :py:func:`format_literal_alias`
renders the ``Iterable[...]`` part by alias name instead, while leaving the bare ``Literal`` expanded
so the available choices are still shown.

Note: This module intentionally doesn't import sphinx, since it's only an optional docs dependency.
"""

from collections.abc import Iterable
from typing import Any, Literal, get_args, get_origin

from pyinaturalist import constants

# Literal type aliases defined in constants, keyed by alias name
LITERAL_ALIASES: dict[str, Any] = {
    name: value for name, value in vars(constants).items() if get_origin(value) is Literal
}


def format_literal_alias(annotation: Any, config: Any = None) -> str | None:
    """Format ``Iterable[<Literal alias>]`` as ``Iterable[<alias name>]``.

    Used as the ``typehints_formatter`` setting for sphinx-autodoc-typehints. Returning ``None``
    falls back to default formatting.
    """
    if get_origin(annotation) is not Iterable:
        return None

    args = get_args(annotation)
    if len(args) != 1:
        return None
    for name, alias in LITERAL_ALIASES.items():
        if args[0] == alias:
            return f':py:class:`~collections.abc.Iterable`\\ \\[``{name}``]'
    return None

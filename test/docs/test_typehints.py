from collections.abc import Iterable
from typing import Any, Literal, get_args, get_origin

import pytest

from pyinaturalist import constants
from pyinaturalist.constants import CCLicense, IconicTaxon, MultiCCLicense, QualityGrade
from pyinaturalist.docs.typehints import LITERAL_ALIASES, format_literal_alias


@pytest.mark.parametrize(
    'alias, name',
    [
        (CCLicense, 'CCLicense'),
        (QualityGrade, 'QualityGrade'),
        (IconicTaxon, 'IconicTaxon'),
    ],
)
def test_format_literal_alias__iterable(alias: Any, name: str):
    formatted = format_literal_alias(Iterable[alias], None)
    assert formatted == f':py:class:`~collections.abc.Iterable`\\ \\[``{name}``]'
    # Should also work with a single argument (as called by sphinx-autodoc-typehints when processing signatures)
    assert format_literal_alias(Iterable[alias]) == formatted


@pytest.mark.parametrize(
    'annotation',
    [
        CCLicense,
        MultiCCLicense,
        Iterable[str],
        Iterable[int],
        Iterable,
        Literal['other'],
        None,
        str,
    ],
)
def test_format_literal_alias__default(annotation: Any):
    """Anything other than Iterable[<Literal alias>] should fall back to default formatting"""
    assert format_literal_alias(annotation, None) is None


def test_literal_aliases__includes_all_multi_aliases():
    multi_aliases = {k: v for k, v in vars(constants).items() if k.startswith('Multi')}
    literals = [
        arg
        for alias in multi_aliases.values()
        for arg in get_args(alias)
        if get_origin(arg) is Literal
    ]
    assert len(literals) >= 11
    assert all(literal in LITERAL_ALIASES.values() for literal in literals)

from collections.abc import Callable
from functools import update_wrapper
from inspect import signature
from typing import Any, Generic, TypeVar, overload

from attr import Attribute, Factory

from pyinaturalist.constants import JsonResponse, ListResponse
from pyinaturalist.models import BaseModel
from pyinaturalist.models.base import _is_factory

LT = TypeVar('LT')


class _NullModel:
    """Sentinel returned when a LazyProperty has no data, so attribute access returns None
    instead of raising AttributeError. Allows checking nested attributes, like ``obj.user.id``,
    without needing to check ``if obj.user`` first.

    Evaluates as falsy, so ``if obj.user:`` and ``if not obj.user:`` work as expected; but not
    ``obj.user is None``.
    """

    def __getattr__(self, name: str):
        return None

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return 'None'


_NULL_MODEL = _NullModel()

FIELD_DEFAULTS = {
    'default': None,
    'validator': None,
    'repr': True,
    'cmp': None,
    'hash': None,
    'init': False,
    'inherited': False,
}


class LazyProperty(property, Generic[LT]):
    """A lazy-initialized/cached descriptor for ``attrs`` classes. Its purpose is similar to
    ``@functools.cached_property``, but it works for slotted classes by not relying on ``__dict__``.

    Currently this is used to lazy-load nested model objects for better performance.

    How it's used:

    1. Define an ``attrs`` class with ``auto_attribs=False``
    2. Use ``add_lazy_attrs`` as a field_transformer for the class, which adds a temporary attributes
    3. Define a ``LazyProperty`` class attribute with a converter, annotated as
       ``LazyProperty[<converter return type>]``

    How it works:

    1. During attrs init, the temporary attribute is set containing a raw dict
    2. When ``foo`` is first accessed, it runs the converter on the temp attribute
    3. When ``foo`` is accessed again, the previously converted temp attribute will be returned

    For type checking, the property's type is the return type of its converter. The annotation is
    needed for type checkers to include the property as an ``__init__`` param, since the temporary
    attributes are only added at runtime. It's ignored by attrs, as long as ``auto_attribs=False``.

    Example::

        # Just pretend these are expensive conversion functions
        def converter_func(value) -> str:
            return str(value)

        def list_converter_func(value) -> list[str]:
            return [value]

        @attrs.define(auto_attribs=False, field_transformer=add_lazy_attrs)
        class MyModel(BaseModel):
            str_field: LazyProperty[str] = LazyProperty(converter_func)
            list_field: LazyProperty[list[str]] = LazyProperty(list_converter_func)

            # Auto-generated temp attributes will look like:
            # _str_field = field(default=None)
            # _list_field = field(factory=list)

    """

    def __init__(
        self,
        converter: Callable[..., LT],
        name: str | None = None,
        doc: str | None = None,
        type: type = BaseModel,
        **converter_kwargs,
    ):
        # Copies attributes like __doc__ from the converter; the wrapper does not need to be callable
        update_wrapper(self, converter)  # ty: ignore[invalid-argument-type]
        self.converter = converter
        self.converter_kwargs = converter_kwargs
        self.default: Any = None
        self.type = type
        self.__doc__ = doc
        self.__set_name__(None, name)

        # Use either a list factory or default value, depending on the converter's return type
        if _returns_list(converter):
            self.default = Factory(list)

    @overload
    def __get__(self, obj: None, cls: Any = None) -> 'LazyProperty[LT]': ...

    @overload
    def __get__(self, obj: object, cls: Any = None) -> LT: ...

    def __get__(self, obj, cls=None):
        """When accessing the value, convert it if it hasn't already been, and cache the converted
        value for subsequent calls.
        """
        if obj is None:
            return self

        value = getattr(obj, self.temp_attr)
        missing = value is None or (isinstance(value, dict) and not value)
        if missing and not _is_factory(self.default):
            return _NULL_MODEL
        if value and not _is_model_object_or_list(value):
            value = self.converter(value, **self.converter_kwargs)
            setattr(obj, self.temp_attr, value)

        return value

    def __set__(self, obj: object, raw_value: LT | JsonResponse | ListResponse | None) -> None:
        """When initially setting the value, store raw data in the temp attribute. A value that has
        already been converted may also be set.
        """
        setattr(obj, self.temp_attr, raw_value)

    def __set_name__(self, owner, name):
        """Set the name of both the LazyProperty attribute and its temp attribute"""
        self.__name__ = name
        self.temp_attr = f'_{name}'

    def get_lazy_attr(self) -> Attribute:
        """Get a temp attribute to be used by this LazyProperty instance"""
        return make_attribute(self.temp_attr, init=True, repr=False, default=self.default)


def add_lazy_attrs(cls, fields):
    """A field transformer to do some post-processing on a model class while it's being created.
    For each :py:class:`.LazyProperty` on a model class, this adds a corresponding ``attr.field``
    in which to temporarily store a raw dict value that will later be converted into a model object.
    """
    lazy_properties = [p for p in cls.__dict__.values() if isinstance(p, LazyProperty)]
    return list(fields) + [p.get_lazy_attr() for p in lazy_properties]


def get_lazy_properties(cls: type[BaseModel]) -> dict[str, LazyProperty]:
    return {k: v for k, v in cls.__dict__.items() if isinstance(v, LazyProperty)}


def make_attribute(name, **kwargs):
    kwargs = {**FIELD_DEFAULTS, **kwargs}
    return Attribute(name=name, **kwargs)  # ty: ignore[unknown-argument]  # Not in attrs stubs


# TODO: Make this more generic by looking for converter function return type instead of BaseModel?
def _is_model_object_or_list(value):
    try:
        return isinstance(value, BaseModel) or isinstance(value[0], BaseModel)
    except (AttributeError, KeyError, TypeError):
        return False


def _returns_list(func: Callable) -> bool:
    """Determine if a function is annotated with a List return type"""
    return_type = signature(func).return_annotation
    return getattr(return_type, '__origin__', None) in (list, list)

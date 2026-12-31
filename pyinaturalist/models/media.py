from datetime import datetime
from io import BytesIO
from typing import BinaryIO

import requests

from pyinaturalist.constants import (
    ALL_LICENSES,
    CC_LICENSES,
    ICON_SIZES,
    ICONIC_TAXA_BASE_URL,
    PHOTO_BASE_URL,
    PHOTO_CC_BASE_URL,
    PHOTO_INFO_BASE_URL,
    PHOTO_SIZES,
    JsonResponse,
    TableRow,
)
from pyinaturalist.converters import format_dimensions, format_license
from pyinaturalist.models import BaseModel, datetime_field, define_model, field


@define_model
class BaseMedia(BaseModel):
    attribution: str | None = field(default=None, doc='Full license attribution')
    attribution_name: str | None = field(default=None, doc='Name to use in attribution')
    hidden: bool | None = field(default=None, doc='Indicates if the file is hidden')
    license_code: str | None = field(
        default=None,
        converter=format_license,
        options=ALL_LICENSES,
        doc='Creative Commons license code',
    )
    original_filename: str | None = field(
        default=None, doc='Original filename uploaded to iNaturalist'
    )
    created_at: datetime | None = datetime_field(doc='Date the file was added to iNaturalist')
    updated_at: datetime | None = datetime_field(
        doc='Date the file was last updated on iNaturalist'
    )

    @property
    def ext(self) -> str | None:
        """File extension from URL"""
        url = getattr(self, 'url', None)  # Defined by subclasses
        return url.lower().split('.')[-1].split('?')[0] if url else None

    @property
    def has_cc_license(self) -> bool:
        """Determine if this photo has a Creative Commons license"""
        return self.license_code in CC_LICENSES

    @property
    def _str_attrs(self) -> list[str]:
        return ['id', 'license_code', 'url']


@define_model
class Photo(BaseMedia):
    """:fa:`camera` An observation photo, based on the schema of photos from:

    * `GET /observations <https://api.inaturalist.org/v1/docs/#!/Observations/get_observations>`_
    * `GET /taxa <https://api.inaturalist.org/v1/docs/#!/Taxa/get_taxa>`
    """

    observation_id: int | None = field(default=None, doc='Associated observation ID')
    original_dimensions: tuple[int, int] = field(
        converter=format_dimensions, default=(0, 0), doc='Dimensions of original image'
    )
    url: str | None = field(
        default=None, doc='Image URL; see properties for URLs of specific image sizes'
    )
    user_id: int | None = field(default=None, doc='Associated user ID')
    type: str | None = field(default=None, doc='Photo type')
    _url_format: str | None = field(init=False, repr=False, default=None)

    # Unused attributes
    # flags: List = field(factory=list)
    # native_page_url: str = field(default=None)
    # native_photo_id: str = field(default=None)

    def __attrs_post_init__(self) -> None:
        if not self.url and self.id is None:
            return

        # If there's no URL, make a guess based on ID and license:
        self.url = self.url or (
            f'{PHOTO_CC_BASE_URL}/{self.id}/original.jpg'
            if self.has_cc_license
            else f'{PHOTO_BASE_URL}/{self.id}?size=original'
        )

        # Get a URL format string to get different photo sizes. Note: default URL may be any size.
        for size in PHOTO_SIZES:
            if f'{size}.' in self.url:
                self._url_format = self.url.replace(size, '{size}')

    @classmethod
    def from_json(cls, value: JsonResponse, **kwargs) -> 'Photo':
        """Flatten out potentially nested photo field before initializing"""
        if 'photo' in value:
            value.update(value.pop('photo'))
        return super().from_json(value, **kwargs)

    @property
    def dimensions_str(self) -> str:
        """Dimensions as a string, formatted as ``{width}x{height}``"""
        return f'{self.original_dimensions[0]}x{self.original_dimensions[1]}'

    @property
    def info_url(self) -> str:
        """Photo info URL on iNaturalist.org"""
        return f'{PHOTO_INFO_BASE_URL}/{self.id}'

    @property
    def large_url(self) -> str | None:
        """Image URL (large size)"""
        return self.url_size('large')

    @property
    def medium_url(self) -> str | None:
        """Image URL (medium size)"""
        return self.url_size('medium')

    @property
    def mimetype(self) -> str | None:
        """MIME type of the image"""
        ext = self.ext
        return f'image/{ext.replace("jpg", "jpeg")}' if ext else None

    @property
    def original_url(self) -> str | None:
        """Image URL (original size)"""
        return self.url_size('original')

    @property
    def small_url(self) -> str | None:
        """Image URL (small size)"""
        return self.url_size('small')

    @property
    def square_url(self) -> str | None:
        """Image URL (thumbnail size)"""
        return self.url_size('square')

    @property
    def thumbnail_url(self) -> str | None:
        """Image URL (thumbnail size)"""
        return self.url_size('square')

    def url_size(self, size: str) -> str | None:
        size = size.replace('thumbnail', 'square').replace('thumb', 'square')
        if not self._url_format or size not in PHOTO_SIZES:
            return None
        return self._url_format.format(size=size)

    def open(self, size: str = 'large') -> BinaryIO:
        """Download the image and return as a file-like object"""
        url = self.url_size(size) or self.url
        if not url:
            raise ValueError('Photo has no URL')
        return BytesIO(requests.get(url, stream=True).raw.read())

    def show(self, size: str = 'large'):
        """Display the image inline in Jupyter notebooks, or with the system's default image viewer.

        Requires ``ipython`` in Jupyter environments, or ``pillow`` elsewhere.
        """
        try:
            from IPython.display import Image, display

            display(Image(data=self.open(size=size).read(), format=self.ext))
            return
        except ImportError:
            pass

        from PIL import Image

        Image.open(self.open(size=size)).show()

    @property
    def _row(self) -> TableRow:
        return {
            'ID': self.id,
            'License': self.license_code,
            'Dimensions': self.dimensions_str,
            'URL': self.original_url,
        }


@define_model
class IconPhoto(Photo):
    """:fa:`camera` Class used for displaying an iconic taxon in place of a taxon photo"""

    iconic_taxon_name: str | None = field(default=None, doc='Iconic taxon name')

    def __attrs_post_init__(self):
        if self.url:
            self._url_format = self.url.replace('.png', '-{size}px.png')
        self.url = self.medium_url

    @classmethod
    def from_iconic_taxon(cls, iconic_taxon_name: str):
        url = f'{ICONIC_TAXA_BASE_URL}/{iconic_taxon_name.lower()}.png'
        return cls(url=url)

    @property
    def icon_url(self) -> str | None:
        """Image URL (32px icon size)"""
        return self.url_size('icon')

    def url_size(self, size: str) -> str | None:
        if not self._url_format:
            return None
        size = size.replace('thumbnail', 'square').replace('thumb', 'square')
        return self._url_format.format(size=ICON_SIZES.get(size, 'square'))

    @property
    def _str_attrs(self) -> list[str]:
        return ['iconic_taxon_name', 'url']


@define_model
class Sound(BaseMedia):
    """:fa:`media-playback` An observation sound, based on the schema of sounds from:

    * `GET /observations <https://api.inaturalist.org/v1/docs/#!/Observations/get_observations>`_
    * `GET /taxa <https://api.inaturalist.org/v1/docs/#!/Taxa/get_taxa>`
    """

    file_content_type: str | None = field(default=None)
    file_url: str | None = field(default=None)
    native_sound_id: str | None = field(default=None)
    secret_token: str | None = field(default=None)
    subtype: str | None = field(default=None)

    # Unused attributes
    # flags: List = field(factory=list)
    # play_local: bool = field(default=None)

    @classmethod
    def from_json(cls, value: JsonResponse, **kwargs) -> 'Sound':
        """Flatten out potentially nested sound field before initializing"""
        if 'sound' in value:
            value.update(value.pop('sound'))
        return super().from_json(value, **kwargs)

    # Aliases
    @property
    def mimetype(self) -> str | None:
        return self.file_content_type

    @property
    def url(self) -> str | None:
        return self.file_url

    @property
    def _row(self) -> TableRow:
        return {
            'ID': self.id,
            'License': self.license_code,
            'URL': self.url,
        }

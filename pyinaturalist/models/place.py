from pyinaturalist.constants import (
    INAT_BASE_URL,
    PLACE_CATEGORIES,
    GeoJson,
    JsonResponse,
    ResponseOrResults,
    TableRow,
)
from pyinaturalist.converters import convert_lat_long
from pyinaturalist.models import BaseModel, LazyProperty, define_model, field, is_in
from pyinaturalist.models.base import ensure_list
from pyinaturalist.models.user import User


def convert_optional_lat_long(obj: dict | list | None | str) -> tuple[float, float]:
    return convert_lat_long(obj) or (0, 0)


@define_model
class Place(BaseModel):
    """:fa:`location-dot` A curated or community-contributed place. Handles data from the following endpoints:

    * `GET /places/{id} <https://api.inaturalist.org/v1/docs/#!/Places/get_places_id>`_
    * `GET /places/nearby <https://api.inaturalist.org/v1/docs/#!/Places/get_places_nearby>`_
    * `GET /taxa <https://api.inaturalist.org/v1/docs/#!/Taxa/get_taxa>`_  (``establishment_means.place``)
    """

    admin_level: int | None = field(default=None, doc='Administrative level, if any')
    ancestor_place_ids: list[str] = field(
        factory=list, doc='IDs of places that this place is contained within'
    )
    bbox_area: float | None = field(default=None, doc='Bounding box area')
    bounding_box_geojson: GeoJson = field(
        factory=dict, doc='Bounding box polygon that fully encloses the place'
    )
    category: str | None = field(
        default=None,
        validator=is_in(PLACE_CATEGORIES),
        doc='Place category (only applies to /places/nearby)',
    )
    display_name: str | None = field(default=None, doc='Place name as displayed on place info page')
    geometry_geojson: GeoJson = field(factory=dict, doc='Polygon representing place boundary')
    location: tuple[float, float] | None = field(
        default=None,
        converter=convert_optional_lat_long,
        doc='Location in ``(latitude, longitude)`` decimal degrees',
    )
    matched_term: str | None = field(
        default=None, doc='Matched search term, from autocomplete results'
    )
    name: str | None = field(default=None, doc='Place name')
    observations_count: int | None = field(default=None, doc='Number of observations in this place')
    place_type: int | None = field(default=None, doc='Place type ID')
    place_type_name: str | None = field(default=None, doc='Place type name')
    slug: str | None = field(default=None, doc='Place URL slug')
    without_check_list: bool | None = field(
        default=None, doc='Indicates if the place has no check list'
    )
    woeid: int | None = field(default=None, doc='Where On Earth ID')

    user: LazyProperty[User] = LazyProperty(
        User.from_json, type=User, doc='User that created the place'
    )

    # Unused attributes
    # display_name_autocomplete: str = field(default=None)
    # TODO (if needed): add as property, converted from location
    # point_geojson: GeoJson = field(factory=dict, doc='GeoJSON point for place location')
    # universal_search_rank: int = field(default=None)

    @classmethod
    def from_json(cls, value: JsonResponse, category: str | None = None, **kwargs) -> 'Place':
        value.setdefault('category', category)
        place = super().from_json(value)
        if ancestry := value.get('ancestry'):
            place.ancestry = ancestry
        return place

    @classmethod
    def from_json_list(cls, value: ResponseOrResults, **kwargs) -> list['Place']:
        """Optionally use results from /places/nearby to set Place.category"""
        values = ensure_list(value)
        if not values:
            return []
        json_value = dict(values[0])
        if 'results' in json_value:
            json_value = json_value['results']

        if 'standard' in json_value and 'community' in json_value:
            places = [cls.from_json(item, category='standard') for item in json_value['standard']]
            places += [
                cls.from_json(item, category='community') for item in json_value['community']
            ]
            return places
        else:
            return super().from_json_list(value)

    @property
    def ancestry(self) -> str:
        """Handle slash-delimited 'ancestry' string from ``establishment_means.place``"""
        return '/'.join(self.ancestor_place_ids)

    @ancestry.setter
    def ancestry(self, value: str):
        self.ancestor_place_ids = value.split('/')

    @property
    def url(self) -> str:
        """Place info URL on iNaturalist.org"""
        return f'{INAT_BASE_URL}/places/{self.id}'

    @property
    def _row(self) -> TableRow:
        return {
            'ID': self.id,
            'Latitude': f'{self.location[0]:9.4f}' if self.location else None,
            'Longitude': f'{self.location[1]:9.4f}' if self.location else None,
            'Name': self.name,
            'Category': self.category,
            'URL': self.url,
        }

    @property
    def _str_attrs(self) -> list[str]:
        return ['id', 'location', 'name']

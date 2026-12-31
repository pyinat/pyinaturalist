from typing import TypeAlias

from pyinaturalist.constants import TableRow
from pyinaturalist.models import BaseModel, Place, Project, Taxon, User, define_model, field

SEARCH_RESULT_TYPES = {cls.__name__: cls for cls in [Place, Project, Taxon, User]}
SEARCH_RESULT_TITLES = {'Place': 'name', 'Project': 'title', 'Taxon': 'full_name', 'User': 'login'}
SearchResultRecord: TypeAlias = Place | Project | Taxon | User


@define_model
class SearchResult(BaseModel):
    """:fa:`search` A search result of any type, based on the schema of
    `GET /search <https://api.inaturalist.org/v1/docs/#!/Search/get_search>`_.
    """

    score: float = field(default=0, doc='Search result rank')
    type: str | None = field(default=None, options=SEARCH_RESULT_TYPES, doc='Search result type')
    matches: list[str] = field(factory=list, doc='Search terms matched')
    record: SearchResultRecord | None = field(default=None, doc='Search result object')

    # Convert value by datatype
    def __attrs_post_init__(self):
        if self.type in SEARCH_RESULT_TYPES and self.record is not None:
            result_cls = SEARCH_RESULT_TYPES[self.type]
            # Initially contains raw JSON, which is converted here
            self.record = result_cls.from_json(self.record)  # ty: ignore[invalid-argument-type]

    @property
    def record_name(self) -> str | None:
        """Alias for type-specific name/title field"""
        name_attr = SEARCH_RESULT_TITLES.get(self.type or '')
        return getattr(self.record, name_attr, None) if name_attr else None

    @property
    def _row(self) -> TableRow:
        return {
            'ID': self.record.id if self.record else None,
            'Type': self.type,
            'Score': f'{self.score:.2f}',
            'Name': self.record_name,
        }

    @property
    def _str_attrs(self) -> list[str]:
        return ['id', 'type', 'score', 'record_name']

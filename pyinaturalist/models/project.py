from datetime import datetime

from pyinaturalist.constants import (
    INAT_BASE_URL,
    PROJECT_TYPES,
    JsonResponse,
    TableRow,
)
from pyinaturalist.models import (
    BaseModel,
    LazyProperty,
    ObservationField,
    User,
    coordinate_pair,
    datetime_field,
    datetime_now_field,
    define_model,
    field,
)


@define_model
class ProjectObservationField(ObservationField):
    """:fa:`tag` An :py:class:`.ObservationField` with additional project-specific information"""

    project_observation_field_id: int | None = field(default=None)
    position: int | None = field(default=None)
    required: bool | None = field(default=None)

    @classmethod
    def from_json(cls, value: JsonResponse, **kwargs) -> 'ProjectObservationField':
        """Flatten out nested values"""
        obs_field = value['observation_field']
        obs_field['project_observation_field_id'] = value['id']
        obs_field['position'] = value['position']
        obs_field['required'] = value['required']
        return super().from_json(obs_field, **kwargs)

    @property
    def _str_attrs(self) -> list[str]:
        return ['project_observation_field_id', 'required']


@define_model
class ProjectUser(User):
    """:fa:`user` A :py:class:`.User` with additional project-specific information"""

    project_id: int | None = field(default=None)
    project_user_id: int | None = field(default=None)
    role: str | None = field(default=None)
    taxa_count: int = field(
        default=0, doc='Number of unique taxa the user has observed in the project'
    )
    prefers_curator_coordinate_access_for: str | None = field(default=None)

    @classmethod
    def from_json(cls, value: JsonResponse, **kwargs) -> 'ProjectUser':
        """Merge outer project membership fields with inner user fields"""
        value = {**value, 'project_user_id': value['id']}
        value.update(value.pop('user', {}))
        return super().from_json(value, **kwargs)

    @property
    def _str_attrs(self) -> list[str]:
        return ['project_id', 'project_user_id', 'role']


@define_model
class Project(BaseModel):
    """:fa:`users` An iNaturalist project, based on the schema of
    `GET /projects <https://api.inaturalist.org/v1/docs/#!/Projects/get_projects>`_.
    """

    banner_color: str | None = field(default=None)
    created_at: datetime = datetime_now_field(doc='Date and time the project was created')
    description: str | None = field(default=None, doc='Project description')
    header_image_url: str | None = field(default=None)
    hide_title: bool | None = field(default=None)
    icon: str | None = field(default=None, doc='URL for project icon')
    is_umbrella: bool | None = field(
        default=None,
        doc='Indicates if this is an umbrella project (containing observations from other projects)',
    )
    delegated_project_id: int | None = field(default=None)
    is_delegated_umbrella: bool | None = field(default=None)
    last_post_at: datetime | None = datetime_field(
        doc='Date and time of the last project journal post'
    )
    location: tuple[float, float] | None = coordinate_pair()
    observation_requirements_updated_at: datetime | None = datetime_field(
        doc='Date and time of last update for observation requirements'
    )
    place_id: int | None = field(default=None, doc='Project place ID')
    prefers_user_trust: bool | None = field(
        default=None,
        doc='Indicates if the project wants users to share hidden coordinates with the project admins',
    )
    project_observation_rules: list[dict] = field(factory=list, doc='Project observation rules')
    project_type: str | None = field(
        default=None, options=PROJECT_TYPES, doc='Project type'
    )  # Enum
    rule_preferences: list[dict] = field(factory=list)
    search_parameters: list[dict] = field(factory=list, doc='Filters for observations to include')
    site_features: list[dict] = field(
        factory=list, doc='Details about if/when the project was featured on inaturalist.org'
    )
    slug: str | None = field(default=None, doc='URL slug')
    terms: str | None = field(default=None, doc='Project terms')
    title: str | None = field(default=None, doc='Project title')
    updated_at: datetime | None = datetime_field(doc='Date and time the project was last updated')
    user_ids: list[int] = field(factory=list)

    # Lazy-loaded model objects
    admins: LazyProperty[list[ProjectUser]] = LazyProperty(
        ProjectUser.from_json_list, type=list[ProjectUser], doc='Project admin users'
    )
    project_observation_fields: LazyProperty[list[ProjectObservationField]] = LazyProperty(
        ProjectObservationField.from_json_list,
        type=list[ProjectObservationField],
        doc='Observation fields used by the project',
    )
    user: LazyProperty[User] = LazyProperty(
        User.from_json, type=User, doc='User that created the project'
    )
    _populate_id_attrs = ['user_id']

    # Unused attributes
    # flags: List = field(factory=list)
    # header_image_contain: bool = field(default=None)
    # header_image_file_name: str = field(default=None)
    # icon_file_name: str = field(default=None)
    # latitude: float = field(default=None)
    # longitude: float = field(default=None)
    # user_id: int = field(default=None)

    # Aliases
    @property
    def obs_fields(self):
        return self.project_observation_fields

    @property
    def obs_rules(self):
        return self.project_observation_rules

    @property
    def url(self) -> str:
        """Info URL on iNaturalist.org"""
        return f'{INAT_BASE_URL}/projects/{self.id}'

    @property
    def _row(self) -> TableRow:
        return {
            'ID': self.id,
            'Title': self.title,
            'Type': self.project_type,
            'URL': self.url,
        }

    @property
    def _str_attrs(self) -> list[str]:
        return ['id', 'title']


@define_model
class ProjectObservation(BaseModel):
    """:fa:`binoculars` Metadata about an observation that has been added to a project"""

    current_user_is_member: bool | None = field(default=None)
    preferences: dict = field(factory=dict)  # Example: {'allows_curator_coordinate_access': True}
    project: LazyProperty[Project] = LazyProperty(
        Project.from_json, type=Project, doc='Project that the observation was added to'
    )
    user: LazyProperty[User] = LazyProperty(
        User.from_json, type=User, doc='User that added the observation to the project'
    )

    _populate_id_attrs = ['project_id', 'user_id']

    # Unused attributes
    # project_id: int = field(default=None, doc='Project ID')
    # user_id: int = field(default=None)

    @property
    def _str_attrs(self) -> list[str]:
        return ['project', 'user']

# ruff: noqa: F401
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, BinaryIO, Literal, TypeAlias, get_args

from dateutil.relativedelta import relativedelta
from platformdirs import user_data_dir

# iNaturalist URLs
API_V0 = 'https://www.inaturalist.org'
API_V1 = 'https://api.inaturalist.org/v1'
API_V2 = 'https://api.inaturalist.org/v2'
EXPORT_URL = 'https://www.inaturalist.org/observations/export'
OAUTH_AUTHORIZE_URL = f'{API_V0}/oauth/authorize'
GBIF_TAXON_BASE_URL = 'https://www.gbif.org/species'
INAT_BASE_URL = API_V0
INAT_REPO = 'https://raw.githubusercontent.com/inaturalist/inaturalist/main'
ICONIC_TAXA_BASE_URL = f'{INAT_REPO}/app/assets/images/iconic_taxa'
PHOTO_BASE_URL = 'https://static.inaturalist.org/photos'
PHOTO_CC_BASE_URL = 'https://inaturalist-open-data.s3.amazonaws.com/photos'
PHOTO_INFO_BASE_URL = 'https://www.inaturalist.org/photos'

# Prefix used for keyring entries
KEYRING_KEY = '/inaturalist'

# Pagination settings
PER_PAGE_RESULTS = 200  # Default number of records per page for paginated queries
LARGE_REQUEST_WARNING = 5000  # Show a warning for queries that will return over this many results

# Maximum number of IDs that can be included in a single observation or taxon request
MAX_IDS_PER_REQUEST = 30

# Rate-limiting and retry settings
CONNECT_TIMEOUT = 5
MAX_FILESIZE = 20000000  # 20MB maximum file size for uploads
REQUEST_BURST_RATE = 5
REQUESTS_PER_SECOND = 1
REQUESTS_PER_MINUTE = 60
REQUESTS_PER_DAY = 10000
REQUEST_TIMEOUT = 20
REQUEST_RETRIES = 5  # Maximum number of retries for a failed request
RETRY_BACKOFF = 0.5  # Exponential backoff factor for retries
RETRY_STATUSES = (500, 502, 503, 504)
RETRYABLE_CONNECTION_ERRORS = (
    'write operation timed out',
    'remote end closed connection without response',
)
WRITE_TIMEOUT = 60

# HTTP methods that apply to write-only dry-run mode
WRITE_HTTP_METHODS = ['PATCH', 'POST', 'PUT', 'DELETE']

# Project directories
PROJECT_DIR = Path(__file__).parent.parent
DATA_DIR = Path(user_data_dir()) / 'pyinaturalist'
DOCS_DIR = PROJECT_DIR / 'docs'
DOWNLOAD_DIR = PROJECT_DIR / 'downloads'
EXAMPLES_DIR = PROJECT_DIR / 'examples'
SAMPLE_DATA_DIR = PROJECT_DIR / 'test' / 'sample_data'

# Cache settings
CACHE_EXPIRATION = {
    'api.inaturalist.org/*autocomplete': timedelta(days=30),
    'api.inaturalist.org/v*/controlled_terms*': timedelta(days=7),
    'api.inaturalist.org/v*/places*': timedelta(days=7),
    'api.inaturalist.org/v*/taxa*': timedelta(days=7),
    'www.inaturalist.org/users/api_token': timedelta(days=1),
    f'{PHOTO_CC_BASE_URL}/*': -1,
    f'{PHOTO_BASE_URL}/*': -1,
    f'{ICONIC_TAXA_BASE_URL}/*': -1,
    '*': timedelta(minutes=30),
}
CACHE_FILE = DATA_DIR / 'api_requests.db'
IGNORED_PARAMETERS = ['Authorization', 'access_token', 'password', 'client_secret']
RATELIMIT_FILE = DATA_DIR / 'api_ratelimit.db'

# Response formats supported by v0 GET /observations endpoint
OBSERVATION_FORMATS = ['atom', 'csv', 'dwc', 'json', 'kml', 'widget']

# Taxon ID and name of main taxa 'categories' that can be filtered on
ICONIC_TAXA = {
    0: 'unknown',
    1: 'Animalia',
    3: 'Aves',
    20978: 'Amphibia',
    26036: 'Reptilia',
    40151: 'Mammalia',
    47178: 'Actinopterygii',
    47115: 'Mollusca',
    47119: 'Arachnida',
    47158: 'Insecta',
    47126: 'Plantae',
    47170: 'Fungi',
    48222: 'Chromista',
    47686: 'Protozoa',
}
ICONIC_EMOJI = {
    0: '❓',
    1: '🐾',
    3: '🐦',
    20978: '🐸',
    26036: '🦎',
    40151: '😺',
    47178: '🐠',
    47115: '🐌',
    47119: '🕷️',
    47158: '🦋',
    47126: '🌿',
    47170: '🍄',
    48222: '🟢',
    47686: '🦠',
}
ROOT_TAXON_ID = 48460

# Taxonomic ranks that can be filtered on, and numeric values for comparison
# Source: https://github.com/inaturalist/inaturalist/blob/main/app/models/taxon.rb
UNRANKED = 90  # Used for comparing unranked taxa
RANK_LEVELS = {
    'infrahybrid': 5,
    'form': 5,
    'variety': 5,
    'subspecies': 5,
    'hybrid': 10,
    'species': 10,
    'complex': 11,
    'subsection': 12,
    'section': 13,
    'subgenus': 15,
    'genushybrid': 20,
    'genus': 20,
    'subtribe': 24,
    'tribe': 25,
    'supertribe': 26,
    'subfamily': 27,
    'family': 30,
    'epifamily': 32,
    'superfamily': 33,
    'zoosubsection': 33.5,
    'zoosection': 34,
    'parvorder': 34.5,
    'infraorder': 35,
    'suborder': 37,
    'order': 40,
    'superorder': 43,
    'subterclass': 44,
    'infraclass': 45,
    'subclass': 47,
    'class': 50,
    'superclass': 53,
    'subphylum': 57,
    'phylum': 60,
    'kingdom': 70,
    'unranked': UNRANKED,
    'stateofmatter': 100,
}
RANKS = list(RANK_LEVELS.keys())[:-2]

# When there are multiple ranks for a given level, this maps to the most representative/common one
RANK_LEVEL_REPRESENTATIVE_RANKS = {
    5: 'subspecies',
    10: 'species',
    20: 'genus',
}

# The main 7 taxonomic ranks, used for condensed display
COMMON_RANKS = [
    'species',
    'genus',
    'family',
    'order',
    'class',
    'phylum',
    'kingdom',
]

# Additional equivalents that iNat accepts; see request_params.normalize_rank() for more variations
RANK_EQUIVALENTS = {
    'division': 'phylum',
    'gen': 'genus',
    'sp': 'species',
    'spp': 'species',
    'infraspecies': 'subspecies',
    'ssp': 'subspecies',
    'subsp': 'subspecies',
    'trinomial': 'subspecies',
    'var': 'variety',
}

# Type aliases
# Multiple-choice parameter type aliases
Inbox = Literal['inbox', 'sent', 'any']
CommunityIDStatus = Literal['most_agree', 'most_disagree', 'some_agree']
ConservationStatus = Literal['LC', 'NT', 'VU', 'EN', 'CR', 'EW', 'EX']
GeoprivacyLevel = Literal['obscured', 'obscured_private', 'open', 'private']
HistogramDateField = Literal['created', 'observed']
HistogramInterval = Literal['year', 'month', 'week', 'day', 'hour', 'month_of_year', 'week_of_year']
IDCategory = Literal['improving', 'supporting', 'leading', 'maverick']
IconicTaxon = Literal[
    'unknown',
    'Animalia',
    'Aves',
    'Amphibia',
    'Reptilia',
    'Mammalia',
    'Actinopterygii',
    'Mollusca',
    'Arachnida',
    'Insecta',
    'Plantae',
    'Fungi',
    'Chromista',
    'Protozoa',
]
OrderDirection = Literal['asc', 'desc']
ProjectType = Literal['assessment', 'bioblitz', 'collection', 'umbrella']
QualityGrade = Literal['casual', 'needs_id', 'research']
SearchProperty = Literal['names', 'tags', 'description', 'place']
Source = Literal['places', 'projects', 'taxa', 'users']
CCLicense = Literal[
    'CC-BY', 'CC-BY-NC', 'CC-BY-ND', 'CC-BY-SA', 'CC-BY-NC-ND', 'CC-BY-NC-SA', 'CC0'
]


def _literal_values(annotation: object) -> list[str]:
    """Extract choices from a Literal alias once, and reuse for runtime validation constants."""
    return [str(value) for value in get_args(annotation)]


# Options for multiple choice parameters (non-endpoint-specific)
CC_LICENSES = _literal_values(CCLicense)
ALL_LICENSES = CC_LICENSES + ['ALL RIGHTS RESERVED']
COMMUNITY_ID_STATUSES = _literal_values(CommunityIDStatus)
CONSERVATION_STATUSES = _literal_values(ConservationStatus)
ESTABLISTMENT_MEANS = ['introduced', 'native', 'endemic']
EXTRA_PROPERTIES = ['fields', 'identifications', 'projects']
GEOPRIVACY_LEVELS = _literal_values(GeoprivacyLevel)
HAS_PROPERTIES = ['photo', 'geo']
HISTOGRAM_DATE_FIELDS = _literal_values(HistogramDateField)
HISTOGRAM_INTERVALS = _literal_values(HistogramInterval)
ICON_SIZES = {'icon': 32, 'square': 75, 'small': 75, 'medium': 200, 'large': 200, 'original': 200}
ICONIC_TAXON_CHOICES = _literal_values(IconicTaxon)
ID_CATEGORIES = _literal_values(IDCategory)
INBOXES = _literal_values(Inbox)
ORDER_DIRECTIONS = _literal_values(OrderDirection)
PHOTO_SIZES = ['square', 'small', 'medium', 'large', 'original']
PLACE_CATEGORIES = ['standard', 'community']
PROJECT_TYPES = _literal_values(ProjectType)
QUALITY_GRADES = _literal_values(QualityGrade)
SEARCH_PROPERTIES = _literal_values(SearchProperty)
SOURCES = _literal_values(Source)

# Endpoint-specific options for multiple choice parameters
V0_OBS_ORDER_BY_PROPERTIES = ['date_added', 'observed_on']
V1_OBS_ORDER_BY_PROPERTIES = ['created_at', 'id', 'observed_on', 'species_guess', 'votes']
V2_OBS_ORDER_BY_PROPERTIES = [
    'created_at',
    'geo_score',
    'id',
    'observed_on',
    'species_guess',
    'updated_at',
    'votes',
    'random',
]
PROJECT_ORDER_BY_PROPERTIES = ['created', 'distance', 'featured', 'recent_posts', 'updated']

# Multiple-choice request parameters, with keys mapped to their possible choices (non-endpoint-specific)
MULTIPLE_CHOICE_PARAMS = {
    'box': INBOXES,
    'category': ID_CATEGORIES,
    'csi': CONSERVATION_STATUSES,
    'date_field': HISTOGRAM_DATE_FIELDS,
    'extra': EXTRA_PROPERTIES,
    'geoprivacy': GEOPRIVACY_LEVELS,
    'has': HAS_PROPERTIES,
    'hrank': RANKS,
    'iconic_taxa': ICONIC_TAXON_CHOICES,
    'identifications': COMMUNITY_ID_STATUSES,
    'interval': HISTOGRAM_INTERVALS,
    'license': CC_LICENSES,
    'lrank': RANKS,
    'max_rank': RANKS,
    'min_rank': RANKS,
    'observation_hrank': RANKS,
    'observation_lrank': RANKS,
    'observation_rank': RANKS,
    'order': ORDER_DIRECTIONS,
    'photo_license': CC_LICENSES,
    'quality_grade': QUALITY_GRADES,
    'rank': RANKS,
    'search_on': SEARCH_PROPERTIES,
    'sound_license': CC_LICENSES,
    'sources': SOURCES,
    'taxon_geoprivacy': GEOPRIVACY_LEVELS,
    'type': PROJECT_TYPES,
}

# Request parameters from all API versions that accept date or datetime strings
DATETIME_PARAMS = [
    'created_after',
    'created_d1',
    'created_d2',
    'created_on',
    'd1',
    'd2',
    'newer_than',
    'observation_created_d1',
    'observation_created_d2',
    'observed_d1',
    'observed_d2',
    'observed_on',
    'observed_on_string',
    'older_than',
    'on',
    'prefers_rule_d1',
    'prefers_rule_d2',
    'since',
    'updated_since',
]
DATETIME_SHORT_FORMAT = '%b %d, %Y'

# Multi-value multiple-choice aliases
MultiCCLicense: TypeAlias = CCLicense | Iterable[CCLicense]
MultiConservationStatus: TypeAlias = ConservationStatus | Iterable[ConservationStatus]
MultiGeoprivacyLevel: TypeAlias = GeoprivacyLevel | Iterable[GeoprivacyLevel]
MultiHistogramDateField: TypeAlias = HistogramDateField | Iterable[HistogramDateField]
MultiHistogramInterval: TypeAlias = HistogramInterval | Iterable[HistogramInterval]
MultiIDCategory: TypeAlias = IDCategory | Iterable[IDCategory]
MultiIconicTaxon: TypeAlias = IconicTaxon | Iterable[IconicTaxon]
MultiProjectType: TypeAlias = ProjectType | Iterable[ProjectType]
MultiQualityGrade: TypeAlias = QualityGrade | Iterable[QualityGrade]
MultiSearchProperty: TypeAlias = SearchProperty | Iterable[SearchProperty]
MultiSource: TypeAlias = Source | Iterable[Source]

AnyDate: TypeAlias = date | datetime | str
AnyDateTime: TypeAlias = datetime | str
AnyFile: TypeAlias = IO | Path | str
DateOrInt: TypeAlias = date | datetime | int
DateOrStr: TypeAlias = date | datetime | str
DateOrDatetime: TypeAlias = date | datetime
DateRange: TypeAlias = tuple[DateOrDatetime, DateOrDatetime]
Dimensions: TypeAlias = tuple[int, int]
FileOrPath: TypeAlias = BinaryIO | Path | str
GeoJson: TypeAlias = dict[str, Any]
HistogramResponse: TypeAlias = dict[DateOrInt, int]
IntOrStr: TypeAlias = int | str
JsonResponse: TypeAlias = dict[str, Any]
ListResponse: TypeAlias = list[dict[str, Any]]
ObsFieldValues: TypeAlias = dict | list[dict]
PathOrStr: TypeAlias = Path | str
RequestParams: TypeAlias = dict[str, Any]
ResponseResult: TypeAlias = dict[str, Any]
ResponseOrResults: TypeAlias = JsonResponse | Iterable[ResponseResult]
ResponseOrFile: TypeAlias = AnyFile | JsonResponse
MultiFile: TypeAlias = FileOrPath | Iterable[FileOrPath]
MultiInt: TypeAlias = int | Iterable[int]
MultiStr: TypeAlias = str | Iterable[str]
MultiIntOrStr: TypeAlias = MultiInt | MultiStr
TableRow: TypeAlias = dict[str, Any]
TemplateFunction: TypeAlias = (
    Any  # Cannot use Callable/Protocol, as these will not allow a mix of signatures
)
TimeInterval: TypeAlias = str | timedelta | relativedelta

# For type checking purposes, some nullable attrs need to be marked as Optional.
# For documentation purposes, this is redundant since all keyword args are optional.
if TYPE_CHECKING:
    Coordinates: TypeAlias = tuple[float, float] | None
    DateTime: TypeAlias = datetime | None
else:
    Coordinates: TypeAlias = tuple[float, float]
    DateTime: TypeAlias = datetime

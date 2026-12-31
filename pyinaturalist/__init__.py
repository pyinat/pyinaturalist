# ruff: noqa: F401, F403
# isort: skip_file
from pyinaturalist.client import *
from pyinaturalist.constants import *
from pyinaturalist.formatters import enable_logging, format_table, pprint, pprint_tree
from pyinaturalist.models import *
from pyinaturalist.request_params import get_interval_ranges

# v0, v1, and v2 have some functions with the same names; the v1 versions take precedence. v1 is
# imported first so type checkers use its types, and imported again last so it takes precedence at
# runtime.
from pyinaturalist.v1 import *
from pyinaturalist.v0 import *  # type: ignore[assignment]
from pyinaturalist.v2 import *  # type: ignore[assignment]
from pyinaturalist.v1 import *

# For disambiguation
from pyinaturalist.v0 import create_observation as create_observation_v0
from pyinaturalist.v0 import get_observations as get_observations_v0
from pyinaturalist.v0 import update_observation as update_observation_v0
from pyinaturalist.v0 import delete_observation as delete_observation_v0
from pyinaturalist.v2 import get_observations as get_observations_v2
from pyinaturalist.v2 import create_observation as create_observation_v2
from pyinaturalist.v2 import update_observation as update_observation_v2
from pyinaturalist.v2 import delete_observation as delete_observation_v2
from pyinaturalist.v2 import upload as upload_v2
from pyinaturalist.v2 import get_taxa as get_taxa_v2
from pyinaturalist.v2 import get_taxa_by_id as get_taxa_by_id_v2
from pyinaturalist.v2 import get_taxa_autocomplete as get_taxa_autocomplete_v2
from pyinaturalist.v2 import get_projects as get_projects_v2
from pyinaturalist.v2 import get_projects_by_id as get_projects_by_id_v2
from pyinaturalist.v2 import add_project_observation as add_project_observation_v2
from pyinaturalist.v2 import delete_project_observation as delete_project_observation_v2

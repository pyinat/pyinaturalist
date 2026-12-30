"""Summary of documentation components:

* `forge` is used to define and reuse documentation for API request parameters
* `apidoc` is used to generate rst sources for **modules**
* `autosummary` is used to generate rst sources for **packages and summaries**
* `automodapi` + `pyinaturalist.docs.model_docs` are used to generate model
  documentation based on `attrs` fields + metadata
* `intersphinx` is used to insert links to other projects' docs
* Jinja templates provide some additional customization:
    * Show a class summary for `pyinaturalist.models` package
    * Show a function summary for `pyinaturalist.v*` packages
    * Show a function summary for all modules except `pyinaturalist.models.*`
* Some Sphinx builder hooks copy some content so it can be accessed relative to `docs` dir
* Some CSS and JS adds collapsible drop-down container
* On Readthedocs, CSS and JS is automatically added for a version dropdown
"""

import inspect as _inspect
from importlib.metadata import version as pkg_version
from pathlib import Path
from shutil import copytree, rmtree

import sphinx_autodoc_typehints as _sat
from sphinx.util.inspect import stringify_signature as _orig_stringify_signature

from pyinaturalist.docs.model_docs import document_models
from pyinaturalist.docs.typehints import format_literal_alias

# Handle paths on both local and readthedocs build (package in site-packages, but conf.py in repo root)
DOCS_DIR = Path(__file__).parent.resolve()
PROJECT_DIR = DOCS_DIR.parent
EXAMPLES_DIR = PROJECT_DIR / 'examples'
SAMPLE_DATA_DIR = PROJECT_DIR / 'test' / 'sample_data'

# Relevant doc directories used in extension settings
CSS_DIR = DOCS_DIR / '_static'
MODULE_DOCS_DIR = 'modules'
PACKAGE_DIR = PROJECT_DIR / 'pyinaturalist'
TEMPLATE_DIR = DOCS_DIR / '_templates'

# Symlink paths for static content outside docs directory
DATA_DIR_SYMLINK = DOCS_DIR / 'sample_data'
NOTEBOOK_DIR_COPY = DOCS_DIR / 'examples'

# Truncate long function signatures
MAX_SIGNATURE_PARAMS = 6

# General information about the project.
exclude_patterns = ['_build', f'{MODULE_DOCS_DIR}/pyinaturalist.rst']
master_doc = 'index'
project = 'pyinaturalist'
source_suffix = ['.rst', '.md']
templates_path = ['_templates']
version = release = pkg_version('pyinaturalist')

# Sphinx extensions
extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.autosummary',
    'sphinx.ext.autosectionlabel',
    'sphinx.ext.extlinks',
    'sphinx.ext.intersphinx',
    'sphinx.ext.napoleon',
    'sphinx_autodoc_typehints',
    'sphinx_automodapi.automodapi',
    'sphinx_automodapi.smart_resolver',
    'sphinx_copybutton',
    'sphinx_design',
    'sphinxcontrib.apidoc',
    'sphinxext.opengraph',
    'myst_nb',
]

# MyST extensions
myst_enable_extensions = [
    'colon_fence',
    'html_image',
    'linkify',
    'replacements',
    'smartquotes',
]

nb_execution_mode = 'off'
nb_execution_allow_errors = True

# Prefixes to shorten common links
extlinks = {
    'issue': ('https://github.com/pyinat/pyinaturalist/issues/%s', 'issue #%s'),
    'v0': ('https://www.inaturalist.org/pages/api+reference#%s', '%s'),
    'v1': ('https://api.inaturalist.org/v1/docs/#/%s', '%s'),
    'v2': ('https://api.inaturalist.org/v2/docs/#/%s', '%s'),
}

# Enable automatic links to other projects' Sphinx docs
intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'requests': ('https://requests.readthedocs.io/en/latest/', None),
    'requests_cache': ('https://requests-cache.readthedocs.io/en/stable/', None),
    'requests_ratelimiter': ('https://requests-ratelimiter.readthedocs.io/en/latest/', None),
    'urllib3': ('https://urllib3.readthedocs.io/en/stable/', None),
}

# Generate labels in the format <page>:<section>
autosectionlabel_prefix_document = True
# config.cache: typehints_formatter is a function, so Sphinx can't pickle it (harmless)
suppress_warnings = ['autosectionlabel.automodapi', 'autosectionlabel.history', 'config.cache']

# napoleon settings
napoleon_google_docstring = True
napoleon_include_init_with_doc = True
napoleon_include_private_with_doc = False
napoleon_include_special_with_doc = False
napoleon_use_param = True
napoleon_type_aliases = {
    'DateOrInt': 'pyinaturalist.constants.DateOrInt',
    'IntOrStr': 'pyinaturalist.constants.IntOrStr',
    'MultiInt': 'pyinaturalist.constants.MultiInt',
    'MultiStr': 'pyinaturalist.constants.MultiStr',
}

# copybutton settings: Strip prompt text when copying code blocks
copybutton_prompt_text = r'>>> |\.\.\. |\$ '
copybutton_prompt_is_regexp = True

# Disable autodoc's built-in type hints, and use sphinx_autodoc_typehints extension instead
# The features are similar, but sphinx_autodoc_typehints still produces better output
autodoc_typehints = 'none'
typehints_use_signature_return = True
# Show Iterable[<Literal alias>] by alias name instead of repeating all Literal choices
typehints_formatter = format_literal_alias

# apidoc settings
apidoc_module_dir = str(PACKAGE_DIR)
apidoc_output_dir = MODULE_DOCS_DIR
apidoc_excluded_paths = [
    'controllers/*',
    'docs/*',
    'models/*',
    'constants.py',
    'node_api.py',
    'rest_api.py',
]
apidoc_extra_args = [f'--templatedir={TEMPLATE_DIR}']  # Note: Must be an absolute path
apidoc_module_first = True
apidoc_separate_modules = True
apidoc_toc_file = False

# autosummary + automodapi settings
automodapi_inheritance_diagram = False
automodapi_toctreedirnm = MODULE_DOCS_DIR
automodsumm_inherited_members = True
autosummary_generate = True
autosummary_generate_overwrite = True
autosummary_imported_members = False
numpydoc_show_class_members = False

# OpenGraph settings
ogp_site_url = 'https://pyinaturalist.readthedocs.io'
ogp_image = (
    'https://raw.githubusercontent.com/pyinat/pyinaturalist/main/docs/images/python-logo-green.png'
)

# HTML general settings
html_static_path = ['_static']
html_favicon = '_static/favicon.ico'
html_logo = '_static/pyinaturalist_logo.png'
html_css_files = [
    'colors.css',
    'table.css',
    'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.7.2/css/all.min.css',
]
html_js_files = ['collapse_params.js']
html_show_sphinx = False
pygments_style = 'friendly'
pygments_dark_style = 'material'

# HTML theme settings
html_theme = 'furo'
html_theme_options = {
    'light_css_variables': {
        'color-brand-primary': '#00766c',  # MD light-blue-600; light #64d8cb | med #26a69a
        'color-brand-content': '#006db3',  # MD teal-400;       light #63ccff | med #039be5
    },
    'dark_css_variables': {
        'color-brand-primary': '#64d8cb',
        'color-brand-content': '#63ccff',
    },
    'sidebar_hide_name': True,
}


def setup(app):
    """Run some additional steps after the Sphinx builder is initialized.

    In addition to basic things like adding static resources, this allows us to run any custom
    behavior that would otherwise go in the Makefile, so the readthedocs builder will behave the
    same as building the docs manually.

    Reference:
        * https://www.sphinx-doc.org/en/master/extdev/appapi.html#sphinx-core-events
        * https://docs.readthedocs.io/en/stable/builds.html
        * https://github.com/sphinx-contrib/apidoc
    """
    app.connect('config-inited', patch_sphinx_jinja_extensions)
    app.connect('builder-inited', document_models)
    app.connect('builder-inited', setup_external_files)
    app.connect('builder-inited', patch_automodapi)


def setup_external_files(app):
    """Create symlinks and copies of files outside docs directory so they can be accessed by Sphinx
    directives.
    """
    make_symlink(SAMPLE_DATA_DIR, DATA_DIR_SYMLINK)
    # Unfortunately this can't be symlinked; myst-nb will insert image links relative to this dir
    rmtree(NOTEBOOK_DIR_COPY, ignore_errors=True)
    copytree(EXAMPLES_DIR, NOTEBOOK_DIR_COPY)


def make_symlink(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        dest.symlink_to(src)


# TODO: Surely there's an easier way to do this?
def patch_sphinx_jinja_extensions(*args):
    """Monkey-patch Sphinx to enable Jinja extensions"""
    from jinja2 import Environment
    from sphinx.jinja2glue import SphinxFileSystemLoader

    original_get_source = SphinxFileSystemLoader.get_source

    def get_source(self, environment: Environment, template: str):
        environment.add_extension('jinja2.ext.debug')
        return original_get_source(self, environment, template)

    SphinxFileSystemLoader.get_source = get_source


def patch_automodapi(app):
    """Monkey-patch the automodapi extension to exclude imported members:
    https://github.com/astropy/sphinx-automodapi/blob/main/sphinx_automodapi/automodsumm.py#L151
    """
    from sphinx_automodapi import automodsumm
    from sphinx_automodapi.utils import find_mod_objs

    def find_local_mod_objs(*args, **kwargs):
        kwargs['onlylocals'] = True
        return find_mod_objs(*args, **kwargs)

    automodsumm.find_mod_objs = find_local_mod_objs


def truncate_signature(sig, **kwargs):
    """Patch sphinx_autodoc_typehints so function signatures show only parameter names, without
    defaults (redundant with Parameters section, and noisy for long param lists).
    Also truncates long signatures.
    """
    params = [p.replace(default=_inspect.Parameter.empty) for p in sig.parameters.values()]
    truncated = len(params) > MAX_SIGNATURE_PARAMS
    if truncated:
        params = params[:MAX_SIGNATURE_PARAMS]
    sig = sig.replace(parameters=params)
    result = _orig_stringify_signature(sig, **kwargs)
    if truncated:
        # Insert ', ...' before the closing ')' or ' ->'
        result = result.replace(')', ', ...)', 1)
    return result


# sphinx_autodoc_typehints rebuilds signatures via its own handler, which holds a reference to the
# original stringify_signature function, so monkey-patching has no effect.
# So, we need to modify its globals with our wrapper function.
_sat.process_signature.__globals__['stringify_signature'] = truncate_signature

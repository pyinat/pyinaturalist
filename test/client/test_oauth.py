import json
import os
from datetime import timezone
from unittest.mock import patch

import pytest
import urllib3.util.retry
from keyring.errors import KeyringError
from requests import ConnectionError, HTTPError, Response
from requests.exceptions import RetryError
from requests_cache import BaseCache

from pyinaturalist.client import ClientSession
from pyinaturalist.client.oauth import (
    _decode_jwt_exp,
    get_access_token,
    get_access_token_via_auth_code,
    get_keyring_credentials,
    set_keyring_credentials,
    validate_token,
)
from pyinaturalist.client.oauth_callback import CallbackResult
from pyinaturalist.constants import API_V0, API_V1, KEYRING_KEY
from pyinaturalist.exceptions import AuthenticationError
from test.conftest import (
    MOCK_CREDS_ENV,
    MOCK_CREDS_OAUTH,
    load_sample_data,
    make_jwt,
)
from test.conftest import (
    TestSession as _TestSession,
)

token_accepted_json = load_sample_data('get_access_token.json')
token_rejected_json = load_sample_data('get_access_token_401.json')
jwt_json = load_sample_data('get_jwt.json')


OAUTH_ACCESS_TOKEN = '604e5df329b98eecd22bb0a84f88b68'
JWT_API_TOKEN = 'eyJ1c2VyX2lkIjoyMTE1MDUxLCJvYXV0aF9hcHBsaWNhdGlvbl9pZCI6NjQzLCJx'
JWT_RESPONSE_200 = Response()
JWT_RESPONSE_200.status_code = 200
JWT_RESPONSE_200._content = json.dumps(jwt_json).encode()
JWT_RESPONSE_401 = Response()
JWT_RESPONSE_401.status_code = 401
JWT_RESPONSE_NO_TOKEN = Response()
JWT_RESPONSE_NO_TOKEN.status_code = 200
JWT_RESPONSE_NO_TOKEN._content = b'{}'
NOT_CACHED_RESPONSE = Response()
NOT_CACHED_RESPONSE.status_code = 504


# get_access_token
# --------------------


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@pytest.mark.parametrize(
    'jwt, expected_token', [(False, OAUTH_ACCESS_TOKEN), (True, JWT_API_TOKEN)]
)
def test_get_access_token__token_type(mock_get_jwt, requests_mock, jwt, expected_token):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token(
        'valid_username', 'valid_password', 'valid_app_id', 'valid_app_secret', jwt=jwt
    )
    assert token == expected_token


@patch.dict(os.environ, {}, clear=True)
def test_get_access_token__cached_jwt(requests_mock):
    """The second call returns the cached JWT without re-authenticating."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)
    requests_mock.get(f'{API_V0}/users/api_token', json=jwt_json, status_code=200)

    token_1 = get_access_token(
        'valid_username', 'valid_password', 'valid_app_id', 'valid_app_secret'
    )
    token_2 = get_access_token(
        'valid_username', 'valid_password', 'valid_app_id', 'valid_app_secret'
    )
    assert token_1 == token_2 == JWT_API_TOKEN


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=JWT_RESPONSE_200)
def test_get_access_token__jwt_false_ignores_cached_jwt(mock_get_jwt, requests_mock):
    """jwt=False must not return a cached JWT, even if one is available."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token(
        'valid_username', 'valid_password', 'valid_app_id', 'valid_app_secret', jwt=False
    )
    assert token == OAUTH_ACCESS_TOKEN
    # No cache lookup and no JWT fetch
    mock_get_jwt.assert_not_called()


@patch.dict(os.environ, MOCK_CREDS_ENV)
@patch('pyinaturalist.client.oauth.get_keyring_credentials')
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
def test_get_access_token__envars(mock_get_jwt, mock_keyring_credentials, requests_mock):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token()
    assert token == JWT_API_TOKEN
    mock_keyring_credentials.assert_not_called()


@patch.dict(os.environ, {'INAT_USERNAME': 'valid_username', 'INAT_PASSWORD': 'valid_password'})
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
def test_get_access_token__mixed_args_and_envars(mock_get_jwt, requests_mock):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token(app_id='valid_app_id', app_secret='valid_app_secret')
    assert token == JWT_API_TOKEN


@pytest.mark.enable_client_session
@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth.get_keyring_credentials', return_value=MOCK_CREDS_OAUTH)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch.object(ClientSession, 'post')
def test_get_access_token__keyring(
    mock_post, mock_get_jwt, mock_keyring_credentials, requests_mock
):
    mock_post.return_value = Response()
    mock_post.return_value.status_code = 200
    mock_post.return_value._content = json.dumps(token_accepted_json).encode()

    get_access_token()
    submitted_json = mock_post.call_args[1]['json']
    assert submitted_json == {'grant_type': 'password', **MOCK_CREDS_OAUTH}
    mock_keyring_credentials.assert_called_once()


@patch.dict(os.environ, {}, clear=True)
@patch.object(urllib3.util.retry.time, 'sleep')
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
def test_get_access_token__remote_disconnect_retry(mock_get_jwt, _mock_sleep, requests_mock):
    """A RemoteDisconnected error on /oauth/token is retried transparently."""
    disconnect_error = ConnectionError(
        'Connection aborted.',
        ConnectionResetError('Remote end closed connection without response'),
    )
    requests_mock.post(
        f'{API_V0}/oauth/token',
        [{'exc': disconnect_error}, {'json': token_accepted_json, 'status_code': 200}],
    )

    token = get_access_token('username', 'password', 'app_id', 'app_secret')
    assert token == JWT_API_TOKEN


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth.get_keyring_credentials', return_value={})
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
def test_get_access_token__missing_creds(mock_get_jwt, mock_keyring):
    with pytest.raises(AuthenticationError, match='Not all authentication parameters'):
        get_access_token('username')
    mock_keyring.assert_called_once()


@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
def test_get_access_token__invalid_creds(mock_get_jwt, requests_mock):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_rejected_json, status_code=401)

    with pytest.raises(HTTPError):
        get_access_token('username', 'password', 'app_id', 'app_secret')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=JWT_RESPONSE_200)
def test_get_access_token__refresh(mock_get_jwt, requests_mock):
    """refresh=True bypasses the cache and passes refresh=True to the JWT fetch."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token(
        'valid_username', 'valid_password', 'valid_app_id', 'valid_app_secret', refresh=True
    )
    assert token == JWT_API_TOKEN
    # Skips the cache lookup, and only fetches a new JWT
    mock_get_jwt.assert_called_once()
    assert mock_get_jwt.call_args.kwargs.get('refresh') is True


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_401])
def test_get_access_token__jwt_fetch_failure(mock_get_jwt, requests_mock):
    """A failed JWT fetch after a successful OAuth exchange raises HTTPError."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    with pytest.raises(HTTPError):
        get_access_token('valid_username', 'valid_password', 'valid_app_id', 'valid_app_secret')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@pytest.mark.parametrize(
    'status_code, json_body, expected_exc',
    [
        (401, token_rejected_json, AuthenticationError),
        (400, {'error': 'invalid_grant'}, AuthenticationError),
        (200, {'unexpected': 'response'}, AuthenticationError),
        (403, {'error': 'forbidden'}, AuthenticationError),
        (404, {}, HTTPError),
        (500, {}, HTTPError),
    ],
)
def test_get_access_token__token_exchange_errors(
    mock_get_jwt, requests_mock, status_code, json_body, expected_exc
):
    """A rejected token request or a response with no token raises AuthenticationError;
    other errors (e.g., not found, server errors) raise a plain HTTPError"""
    requests_mock.post(f'{API_V0}/oauth/token', json=json_body, status_code=status_code)

    with pytest.raises(expected_exc) as exc_info:
        get_access_token('username', 'password', 'app_id', 'app_secret', jwt=False)
    if expected_exc is HTTPError:
        assert not isinstance(exc_info.value, AuthenticationError)


@patch.dict(os.environ, {}, clear=True)
@patch(
    'pyinaturalist.client.oauth._get_jwt',
    side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_NO_TOKEN],
)
def test_get_access_token__jwt_response_missing_token(mock_get_jwt, requests_mock):
    """A JWT response without an api_token raises AuthenticationError"""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    with pytest.raises(AuthenticationError, match='api_token'):
        get_access_token('username', 'password', 'app_id', 'app_secret')


@pytest.mark.enable_client_session
@patch.dict(os.environ, {}, clear=True)
@patch(
    'pyinaturalist.client.oauth.get_keyring_credentials',
    return_value={
        'username': 'keyring_username',
        'password': 'keyring_password',
        'client_id': 'keyring_app_id',
        'client_secret': 'keyring_app_secret',
    },
)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch.object(ClientSession, 'post')
def test_get_access_token__keyring_does_not_overwrite_explicit_args(
    mock_post, mock_get_jwt, mock_keyring
):
    """Explicitly provided args are not overwritten when the keyring fills missing fields."""
    mock_post.return_value = Response()
    mock_post.return_value.status_code = 200
    mock_post.return_value._content = json.dumps(token_accepted_json).encode()

    get_access_token(username='explicit_username', app_id='explicit_app_id')
    submitted_json = mock_post.call_args[1]['json']
    assert submitted_json['username'] == 'explicit_username'
    assert submitted_json['client_id'] == 'explicit_app_id'
    assert submitted_json['password'] == 'keyring_password'
    assert submitted_json['client_secret'] == 'keyring_app_secret'


# get_access_token_via_auth_code
# -----------------------------------


def _make_server_result(auth_code=None, auth_error=None):
    """Helper to build a CallbackResult for mocking get_auth_code_via_server."""
    return CallbackResult(auth_code=auth_code, auth_error=auth_error)


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__pkce(mock_server, mock_get_jwt, requests_mock):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(app_id='valid_app_id')
    assert token == JWT_API_TOKEN

    submitted_json = requests_mock.last_request.json()
    assert submitted_json['grant_type'] == 'authorization_code'
    assert submitted_json['client_id'] == 'valid_app_id'
    assert submitted_json['code'] == 'mock_auth_code'
    assert 'code_verifier' in submitted_json
    assert 'client_secret' not in submitted_json


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__no_pkce(mock_server, mock_get_jwt, requests_mock):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(
        app_id='valid_app_id', app_secret='valid_app_secret', use_pkce=False
    )
    assert token == JWT_API_TOKEN

    submitted_json = requests_mock.last_request.json()
    assert submitted_json['client_secret'] == 'valid_app_secret'
    assert 'code_verifier' not in submitted_json


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch('pyinaturalist.client.oauth_callback.webbrowser.open')
@patch('builtins.input', return_value='oob_auth_code')
def test_get_access_token_via_auth_code__oob(mock_input, mock_browser, mock_get_jwt, requests_mock):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(app_id='valid_app_id', use_oob=True)
    assert token == JWT_API_TOKEN
    mock_input.assert_called_once()
    mock_browser.assert_called_once()

    submitted_json = requests_mock.last_request.json()
    assert submitted_json['redirect_uri'] == 'urn:ietf:wg:oauth:2.0:oob'
    assert submitted_json['code'] == 'oob_auth_code'


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__exchange_rejected(
    mock_server, mock_get_jwt, requests_mock
):
    """A rejected authorization code exchange raises AuthenticationError"""
    requests_mock.post(f'{API_V0}/oauth/token', json={'error': 'invalid_grant'}, status_code=400)

    with pytest.raises(AuthenticationError, match='invalid_grant'):
        get_access_token_via_auth_code(app_id='valid_app_id')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__oauth(mock_server, mock_get_jwt, requests_mock):
    """jwt=False returns the raw OAuth access token, not a JWT."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(app_id='valid_app_id', jwt=False)
    assert token == OAUTH_ACCESS_TOKEN
    # No cache lookup and no JWT fetch
    mock_get_jwt.assert_not_called()


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=JWT_RESPONSE_200)
def test_get_access_token_via_auth_code__cached_jwt(mock_get_jwt):
    """If a JWT is already cached, return it without starting the browser flow."""
    token = get_access_token_via_auth_code(app_id='valid_app_id')
    assert token == JWT_API_TOKEN


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=JWT_RESPONSE_200)
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__jwt_false_ignores_cached_jwt(
    mock_server, mock_get_jwt, requests_mock
):
    """jwt=False must not return a cached JWT, even if one is available."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(app_id='valid_app_id', jwt=False)
    assert token == OAUTH_ACCESS_TOKEN
    # No cache lookup and no JWT fetch
    mock_get_jwt.assert_not_called()


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=JWT_RESPONSE_200)
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__refresh(mock_server, mock_get_jwt, requests_mock):
    """refresh=True bypasses the cache and passes refresh=True to the JWT fetch."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(app_id='valid_app_id', refresh=True)
    assert token == JWT_API_TOKEN
    # Skips the cache lookup, and only fetches a new JWT
    mock_get_jwt.assert_called_once()
    assert mock_get_jwt.call_args.kwargs.get('refresh') is True


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result(),
)
def test_get_access_token_via_auth_code__timeout(mock_server, mock_get_jwt):
    with pytest.raises(AuthenticationError, match='No authorization code received'):
        get_access_token_via_auth_code(app_id='valid_app_id')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@pytest.mark.parametrize(
    'kwargs, match',
    [
        ({}, 'app_id is required'),
        ({'app_id': 'valid_app_id', 'use_pkce': False}, 'app_secret is required'),
    ],
)
def test_get_access_token_via_auth_code__missing_creds(mock_get_jwt, kwargs, match):
    with pytest.raises(AuthenticationError, match=match):
        get_access_token_via_auth_code(**kwargs)


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
@patch('pyinaturalist.client.oauth_callback.get_password', return_value='valid_app_secret')
def test_get_access_token_via_auth_code__app_secret_from_keyring(
    mock_get_password, mock_server, mock_get_jwt, requests_mock
):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code(app_id='valid_app_id', use_pkce=False)
    assert token == JWT_API_TOKEN
    submitted_json = requests_mock.last_request.json()
    assert submitted_json['client_secret'] == 'valid_app_secret'
    mock_get_password.assert_called_once_with(KEYRING_KEY, 'app_secret')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
@patch('pyinaturalist.client.oauth_callback.get_password', return_value='valid_app_id')
def test_get_access_token_via_auth_code__app_id_from_keyring(
    mock_get_password, mock_server, mock_get_jwt, requests_mock
):
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    token = get_access_token_via_auth_code()
    assert token == JWT_API_TOKEN
    submitted_json = requests_mock.last_request.json()
    assert submitted_json['client_id'] == 'valid_app_id'
    mock_get_password.assert_called_once_with(KEYRING_KEY, 'app_id')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@pytest.mark.parametrize(
    'auth_error, match',
    [
        ('access_denied', 'access_denied'),
        ('state_mismatch', 'state parameter mismatch'),
    ],
)
def test_get_access_token_via_auth_code__server_error(mock_get_jwt, auth_error, match):
    """Authorization errors from the callback server raise AuthenticationError."""
    with patch(
        'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
        return_value=_make_server_result(auth_error=auth_error),
    ):
        with pytest.raises(AuthenticationError, match=match):
            get_access_token_via_auth_code(app_id='valid_app_id')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', return_value=NOT_CACHED_RESPONSE)
@patch(
    'pyinaturalist.client.oauth_callback.HTTPServer',
    side_effect=OSError(98, 'Address already in use'),
)
def test_get_access_token_via_auth_code__port_in_use(mock_httpserver, mock_get_jwt):
    """An OSError when binding the callback server raises AuthenticationError."""
    with pytest.raises(AuthenticationError, match='port'):
        get_access_token_via_auth_code(app_id='valid_app_id')


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch(
    'pyinaturalist.client.oauth_callback.get_auth_code_via_server',
    return_value=_make_server_result('mock_auth_code'),
)
def test_get_access_token_via_auth_code__custom_open_url(mock_server, mock_get_jwt, requests_mock):
    """A custom open_url callback is forwarded to get_auth_code_via_server."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)

    custom_open_url = lambda url: None  # noqa: E731
    get_access_token_via_auth_code(app_id='valid_app_id', open_url=custom_open_url)

    _, call_kwargs = mock_server.call_args
    assert call_kwargs['open_url'] is custom_open_url


@patch.dict(os.environ, {}, clear=True)
@patch('pyinaturalist.client.oauth._get_jwt', side_effect=[NOT_CACHED_RESPONSE, JWT_RESPONSE_200])
@patch('pyinaturalist.client.oauth_callback.webbrowser.open')
def test_get_access_token_via_auth_code__custom_get_code_oob(
    mock_browser, mock_get_jwt, requests_mock
):
    """A custom get_code callback is used instead of input() in OOB mode."""
    requests_mock.post(f'{API_V0}/oauth/token', json=token_accepted_json, status_code=200)
    received_urls = []

    def my_get_code(url: str) -> str:
        received_urls.append(url)
        return 'custom_oob_code'

    token = get_access_token_via_auth_code(
        app_id='valid_app_id', use_oob=True, get_code=my_get_code
    )
    assert token == JWT_API_TOKEN
    assert len(received_urls) == 1
    assert 'inaturalist.org' in received_urls[0]
    submitted_json = requests_mock.last_request.json()
    assert submitted_json['code'] == 'custom_oob_code'


# validate_token
# --------------


@pytest.mark.parametrize('response_code, expected', [(200, True), (401, False)])
def test_validate_token(response_code, expected):
    with patch.object(ClientSession, 'send', return_value=Response()) as mock_get:
        mock_get.return_value.status_code = response_code
        assert validate_token('token') is expected


@pytest.mark.parametrize('response_code', [403, 502])
def test_validate_token__other_http_error_propagates(response_code):
    """Only a 401 is treated as 'invalid'; other HTTP errors are not swallowed."""
    with patch.object(ClientSession, 'send', return_value=Response()) as mock_get:
        mock_get.return_value.status_code = response_code
        with pytest.raises(HTTPError):
            validate_token('token')


def test_validate_token__bypasses_cache(requests_mock):
    """A cached /users/me response for another token must not make an invalid token look
    valid, and validating a token must not write to the cache"""
    session = _TestSession()
    session.cache = BaseCache()  # Enable in-memory caching
    url = f'{API_V1}/users/me'
    requests_mock.get(
        url,
        [
            {'json': {}, 'status_code': 200},
            {'status_code': 401},
            {'json': {}, 'status_code': 200},
        ],
    )

    # Cache a response from another token
    session.get(url, access_token='other_token')
    assert len(list(session.cache.responses.keys())) == 1

    with patch('pyinaturalist.client.oauth.get_local_session', return_value=session):
        assert validate_token('invalid_token') is False
        session.cache.clear()
        assert validate_token('valid_token') is True
    assert len(list(session.cache.responses.keys())) == 0


def test_validate_token__retry_error_propagates():
    """RetryError (retries exhausted on a 5xx response) is not swallowed, since token
    validity could not actually be determined."""
    with patch.object(ClientSession, 'send', side_effect=RetryError):
        with pytest.raises(RetryError):
            validate_token('token')


# get_keyring_credentials
# -------------------------


@patch('pyinaturalist.client.oauth.get_password', side_effect=list(MOCK_CREDS_OAUTH.values()))
def test_get_keyring_credentials(get_password):
    assert get_keyring_credentials() == MOCK_CREDS_OAUTH


@patch('pyinaturalist.client.oauth.get_password', side_effect=KeyringError)
def test_get_keyring_credentials__no_backend(get_password):
    assert get_keyring_credentials() == {}


# set_keyring_credentials
# -------------------------


@patch('pyinaturalist.client.oauth.set_password')
def test_set_keyring_credentials(set_password):
    set_keyring_credentials('username', 'password', 'app_id', 'app_secret')
    assert set_password.call_count == 4


# _decode_jwt_exp
# ---------------


@pytest.mark.parametrize(
    'payload, expected_exp',
    [
        ({'exp': 1893456000}, 1893456000),  # valid exp claim
        ({}, None),  # no exp claim
        ({'exp': 'not-a-number'}, None),  # non-numeric exp claim (TypeError)
        ({'exp': 99999999999999999}, None),  # out-of-range exp claim (OSError)
    ],
)
def test_decode_jwt_exp(payload, expected_exp):
    token = make_jwt(payload)
    result = _decode_jwt_exp(token)
    if expected_exp is None:
        assert result is None
    else:
        assert result is not None
        assert result.tzinfo == timezone.utc
        assert int(result.timestamp()) == expected_exp


@pytest.mark.parametrize(
    'bad_token',
    [
        'not.a.jwt.with.extra.parts',  # too many parts
        'onlyone',  # not enough parts
        'bad.%%%%.sig',  # invalid base64
    ],
)
def test_decode_jwt_exp__invalid_token_returns_none(bad_token):
    assert _decode_jwt_exp(bad_token) is None

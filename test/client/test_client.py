from datetime import datetime, timezone
from unittest.mock import MagicMock, Mock, patch

import pytest
from requests import HTTPError

from pyinaturalist.client import IDPaginator, iNatClient
from pyinaturalist.docs import document_common_args
from pyinaturalist.exceptions import AuthenticationError
from pyinaturalist.models import User
from test.conftest import make_http_error, make_jwt

mock_session_1 = MagicMock()
mock_session_2 = MagicMock()

SETTINGS_1 = {
    'dry_run': True,
    'session': mock_session_1,
}
SETTINGS_2 = {
    'dry_run': False,
    'session': mock_session_2,
}
PARTIAL_SETTINGS = {'dry_run': True}
PARAMS_1 = {'id': 1, 'name': 'test_1'}
PARAMS_2 = {'id': 2, 'name': 'test_2'}


@document_common_args
def request_function(id=None, name=None, **params):
    params['id'] = id
    params['name'] = name
    return params


@pytest.mark.parametrize(
    'client_settings, request_params, expected_params',
    [
        ({}, {}, {}),
        (SETTINGS_1, {}, SETTINGS_1),
        (PARTIAL_SETTINGS, {}, PARTIAL_SETTINGS),
        (SETTINGS_1, SETTINGS_2, SETTINGS_2),
        ({'default_params': PARAMS_1}, {}, PARAMS_1),
        ({'default_params': PARAMS_1}, PARAMS_2, PARAMS_2),
        ({'default_params': {'invalid_param': 'value'}}, {}, {}),
        (SETTINGS_1, {'dry_run': None, 'description': None}, {**SETTINGS_1, 'description': None}),
    ],
)
def test_client_settings(client_settings, request_params, expected_params):
    """Client settings should be applied as defaults, and not override explicit kw arguments"""
    client = iNatClient(**client_settings)
    final_params = client.request(request_function, **request_params)

    for k, v in expected_params.items():
        assert final_params[k] == v


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_client_auth(get_access_token):
    """An access token should be added to authenticated requests"""
    client = iNatClient()
    final_params_1 = client.request(request_function, auth=True)
    final_params_2 = client.request(request_function)

    assert final_params_1['access_token'] == 'token'
    assert 'access_token' not in final_params_2
    get_access_token.assert_called_once()


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_client_auth__password_flow_strips_auth_flow_key(get_access_token):
    """auth_flow key in creds must not be forwarded to get_access_token (it doesn't accept it)."""
    client = iNatClient(creds={'auth_flow': 'password', 'username': 'u', 'password': 'p'})
    client.request(request_function, auth=True)
    call_kwargs = get_access_token.call_args.kwargs
    assert 'auth_flow' not in call_kwargs


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_client_auth__reuses_cached_token(get_access_token):
    client = iNatClient()
    final_params_1 = client.request(request_function, auth=True)
    final_params_2 = client.request(request_function, auth=True)

    assert final_params_1['access_token'] == 'token'
    assert final_params_2['access_token'] == 'token'
    get_access_token.assert_called_once()


@patch('pyinaturalist.client.client.get_access_token_via_auth_code', return_value='auth_code_token')
def test_client_auth_code_flow(get_access_token_via_auth_code):
    client = iNatClient(creds={'auth_flow': 'authorization_code', 'app_id': 'my_app_id'})
    final_params = client.request(request_function, auth=True)

    assert final_params['access_token'] == 'auth_code_token'
    get_access_token_via_auth_code.assert_called_once_with(app_id='my_app_id')


@patch(
    'pyinaturalist.client.client.get_access_token_via_auth_code',
    return_value='auth_code_token',
)
def test_client_auth_code_flow__reuses_cached_token(
    get_access_token_via_auth_code,
):
    client = iNatClient(creds={'auth_flow': 'authorization_code', 'app_id': 'my_app_id'})
    final_params_1 = client.request(request_function, auth=True)
    final_params_2 = client.request(request_function, auth=True)

    assert final_params_1['access_token'] == 'auth_code_token'
    assert final_params_2['access_token'] == 'auth_code_token'
    get_access_token_via_auth_code.assert_called_once_with(app_id='my_app_id')


@patch('pyinaturalist.client.client.get_access_token_via_auth_code')
def test_client_auth_code_flow__request_access_token_override(get_access_token_via_auth_code):
    client = iNatClient(creds={'auth_flow': 'authorization_code', 'app_id': 'my_app_id'})
    final_params = client.request(request_function, auth=True, access_token='provided_token')

    assert final_params['access_token'] == 'provided_token'
    get_access_token_via_auth_code.assert_not_called()


@patch('pyinaturalist.client.client.get_access_token_via_auth_code', return_value='auth_code_token')
def test_client_auth_code_flow__filters_unrelated_creds(get_access_token_via_auth_code):
    client = iNatClient(
        creds={
            'auth_flow': 'authorization_code',
            'app_id': 'my_app_id',
            'username': 'user',
            'password': 'pass',
            'some_other_key': 'value',
        }
    )
    final_params = client.request(request_function, auth=True)

    assert final_params['access_token'] == 'auth_code_token'
    get_access_token_via_auth_code.assert_called_once_with(app_id='my_app_id')


@patch('pyinaturalist.client.client.get_access_token', side_effect=['expired_token', 'fresh_token'])
def test_client_auth__refreshes_cached_token_on_401(get_access_token):
    mock_request = MagicMock(side_effect=[make_http_error(401), {'ok': True}])
    client = iNatClient()

    result = client.request(mock_request, auth=True)

    assert result == {'ok': True}
    assert get_access_token.call_count == 2
    assert mock_request.call_args_list[0].kwargs['access_token'] == 'expired_token'
    assert mock_request.call_args_list[1].kwargs['access_token'] == 'fresh_token'


@patch(
    'pyinaturalist.client.client.get_access_token_via_auth_code', side_effect=['expired', 'fresh']
)
def test_client_auth_code_flow__refreshes_cached_token_on_401(get_access_token_via_auth_code):
    mock_request = MagicMock(side_effect=[make_http_error(401), {'ok': True}])
    client = iNatClient(creds={'auth_flow': 'authorization_code', 'app_id': 'my_app_id'})

    result = client.request(mock_request, auth=True)

    assert result == {'ok': True}
    assert get_access_token_via_auth_code.call_count == 2
    first_call_kwargs = get_access_token_via_auth_code.call_args_list[0].kwargs
    second_call_kwargs = get_access_token_via_auth_code.call_args_list[1].kwargs
    assert first_call_kwargs == {'app_id': 'my_app_id'}
    assert second_call_kwargs == {'app_id': 'my_app_id', 'refresh': True}


@patch('pyinaturalist.client.client.get_access_token')
def test_client_auth__does_not_refresh_provided_access_token(get_access_token):
    mock_request = MagicMock(side_effect=make_http_error(401))
    client = iNatClient()

    with pytest.raises(HTTPError):
        client.request(mock_request, auth=True, access_token='provided')

    get_access_token.assert_not_called()
    assert mock_request.call_count == 1


@patch('pyinaturalist.client.client.get_access_token', side_effect=['expired_token', 'fresh_token'])
def test_client_auth__empty_access_token_refreshes_on_401(get_access_token):
    """An empty access_token is treated the same as none provided, so the client-managed token
    should be refreshed on a 401"""
    mock_request = MagicMock(side_effect=[make_http_error(401), {'ok': True}])
    client = iNatClient()

    assert client.request(mock_request, auth=True, access_token='') == {'ok': True}
    assert get_access_token.call_count == 2


@pytest.mark.parametrize('paginated', [False, True])
@pytest.mark.parametrize(
    'access_token, expected_token',
    [(None, 'configured'), ('', 'configured'), ('explicit', 'explicit')],
)
@patch('pyinaturalist.client.client.get_access_token', return_value='managed')
def test_client_auth__default_access_token(
    get_access_token: Mock, access_token: str | None, expected_token: str, paginated: bool
) -> None:
    tokens: list[str] = []

    def request_page(access_token: str, **kwargs: object) -> None:
        tokens.append(access_token)
        raise make_http_error(401)

    client = iNatClient(default_params={'access_token': 'configured'})
    with pytest.raises(HTTPError):
        if paginated:
            client.paginate(request_page, User, auth=True, access_token=access_token).all()
        else:
            client.request(request_page, auth=True, access_token=access_token)

    assert tokens == [expected_token]
    get_access_token.assert_not_called()


@pytest.mark.parametrize('bad_flow', ['oauth2', 'client_credentials', '', 'Authorization_Code'])
def test_client_auth__invalid_flow_raises(bad_flow):
    """iNatClient raises AuthenticationError at init for an unrecognized auth_flow."""
    with pytest.raises(AuthenticationError, match='Unsupported auth_flow'):
        iNatClient(creds={'auth_flow': bad_flow})


@pytest.mark.parametrize('good_flow', ['password', 'authorization_code'])
def test_client_auth__valid_flows_accepted(good_flow):
    """iNatClient accepts all supported auth_flow values without raising."""
    client = iNatClient(creds={'auth_flow': good_flow})
    assert client.creds['auth_flow'] == good_flow


@patch('pyinaturalist.client.client.get_access_token', return_value='plain_token')
def test_client_auth__token_info_populated(get_access_token):
    """After an authenticated request, _token_info is populated with correct metadata."""
    before = datetime.now(tz=timezone.utc)
    client = iNatClient()
    client.request(request_function, auth=True)

    info = client._token_info
    assert info is not None
    assert info.token == 'plain_token'
    assert info.flow == 'password'
    assert info.obtained_at >= before
    assert info.obtained_at.tzinfo == timezone.utc


@patch('pyinaturalist.client.client.get_access_token_via_auth_code', return_value='ac_token')
def test_client_auth__token_info_flow_auth_code(get_access_token_via_auth_code):
    """flow is set to 'authorization_code' when using the auth code flow."""
    client = iNatClient(creds={'auth_flow': 'authorization_code', 'app_id': 'my_app'})
    client.request(request_function, auth=True)

    assert client._token_info is not None
    assert client._token_info.flow == 'authorization_code'


@patch('pyinaturalist.client.client.get_access_token')
def test_client_auth__token_info_exp_decoded(get_access_token):
    """expires_at is decoded from a JWT exp claim."""
    exp_ts = 1893456000
    jwt_token = make_jwt({'exp': exp_ts})
    get_access_token.return_value = jwt_token

    client = iNatClient()
    client.request(request_function, auth=True)

    info = client._token_info
    assert info is not None
    assert info.expires_at is not None
    assert info.expires_at.tzinfo == timezone.utc
    assert int(info.expires_at.timestamp()) == exp_ts


@patch('pyinaturalist.client.client.get_access_token', return_value='plain_oauth_token')
def test_client_auth__token_info_no_exp_for_plain_token(get_access_token):
    """expires_at is None for a plain OAuth token that is not a JWT."""
    client = iNatClient()
    client.request(request_function, auth=True)

    assert client._token_info is not None
    assert client._token_info.expires_at is None


@patch('pyinaturalist.client.client.get_access_token', side_effect=['expired_token', 'fresh_token'])
def test_client_auth__token_info_updated_on_401(get_access_token):
    """_token_info is replaced (not stale) after a 401 triggers a refresh."""
    mock_request = MagicMock(side_effect=[make_http_error(401), {'ok': True}])
    client = iNatClient()

    client.request(mock_request, auth=True)

    assert client._token_info is not None
    assert client._token_info.token == 'fresh_token'


class _FakeModel:
    """Minimal fake model for testing `client.paginate()` without pulling in real model classes"""

    @classmethod
    def from_json_list(cls, results):
        return results


@patch('pyinaturalist.client.client.get_access_token', side_effect=['expired_token', 'fresh_token'])
def test_client_paginate_auth__refreshes_and_persists_token_across_pages(get_access_token):
    """A 401 mid-pagination should refresh the token once and reuse it for all later pages,
    rather than re-fetching a new token for every remaining page."""
    mock_request = MagicMock(
        __name__='mock_request',
        side_effect=[
            {'results': [{'id': 1}], 'total_results': 3},
            make_http_error(401),
            {'results': [{'id': 2}], 'total_results': 3},
            {'results': [{'id': 3}], 'total_results': 3},
        ],
    )
    client = iNatClient()

    results = client.paginate(mock_request, _FakeModel, auth=True, per_page=1).all()

    assert results == [{'id': 1}, {'id': 2}, {'id': 3}]
    assert get_access_token.call_count == 2
    assert mock_request.call_count == 4
    assert mock_request.call_args_list[0].kwargs['access_token'] == 'expired_token'
    assert mock_request.call_args_list[2].kwargs['access_token'] == 'fresh_token'
    # Page 3 must use the refreshed token on its first (and only) attempt
    assert mock_request.call_args_list[3].kwargs['access_token'] == 'fresh_token'


@patch('pyinaturalist.client.client.get_access_token', side_effect=['first_token', 'renewed_token'])
def test_client_paginate_auth__renews_expired_token_between_pages(get_access_token):
    """If the client-managed token expires mid-pagination, later pages should get a new token
    up front, without first sending a request that fails with a 401"""
    client = iNatClient()
    pages = iter(
        [{'results': [{'id': 1}], 'total_results': 2}, {'results': [{'id': 2}], 'total_results': 2}]
    )

    def get_page_then_expire_token(**kwargs):
        client._token_info.expires_at = datetime.now(tz=timezone.utc)
        return next(pages)

    mock_request = MagicMock(__name__='mock_request', side_effect=get_page_then_expire_token)

    results = client.paginate(mock_request, _FakeModel, auth=True, per_page=1).all()

    assert results == [{'id': 1}, {'id': 2}]
    assert mock_request.call_count == 2
    assert mock_request.call_args_list[1].kwargs['access_token'] == 'renewed_token'


@patch('pyinaturalist.client.client.get_access_token')
def test_client_paginate_auth__does_not_refresh_provided_access_token(get_access_token):
    mock_request = MagicMock(__name__='mock_request', side_effect=make_http_error(401))
    client = iNatClient()

    with pytest.raises(HTTPError):
        client.paginate(mock_request, _FakeModel, auth=True, access_token='provided').all()

    get_access_token.assert_not_called()
    assert mock_request.call_count == 1


@patch('pyinaturalist.client.client.get_access_token', side_effect=['expired_token', 'fresh_token'])
def test_client_paginate_auth__count_refreshes_on_401(get_access_token):
    mock_request = MagicMock(
        __name__='mock_request',
        side_effect=[make_http_error(401), {'results': [], 'total_results': 5}],
    )
    client = iNatClient()

    assert client.paginate(mock_request, _FakeModel, auth=True).count() == 5
    assert get_access_token.call_count == 2
    assert mock_request.call_args_list[1].kwargs['access_token'] == 'fresh_token'


@patch('pyinaturalist.client.client.get_access_token', side_effect=['expired_token', 'fresh_token'])
def test_client_paginate_auth__id_paginator_refreshes_on_401(get_access_token):
    """IDPaginator passes IDs positionally; the retry should preserve them"""
    mock_request = MagicMock(
        __name__='mock_request',
        side_effect=[make_http_error(401), {'id': 1}, {'id': 2}],
    )
    client = iNatClient()

    paginator = client.paginate(mock_request, _FakeModel, auth=True, cls=IDPaginator, ids=[1, 2])

    assert paginator.all() == [{'id': 1}, {'id': 2}]
    assert get_access_token.call_count == 2
    assert [c.args for c in mock_request.call_args_list] == [(1,), (1,), (2,)]
    assert mock_request.call_args_list[2].kwargs['access_token'] == 'fresh_token'


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_client_paginate_auth__non_401_error_not_retried(get_access_token):
    mock_request = MagicMock(__name__='mock_request', side_effect=make_http_error(500))
    client = iNatClient()

    with pytest.raises(HTTPError):
        client.paginate(mock_request, _FakeModel, auth=True).all()

    assert get_access_token.call_count == 1
    assert mock_request.call_count == 1

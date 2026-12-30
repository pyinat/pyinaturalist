import json
from datetime import datetime
from unittest.mock import patch

import pytest
from dateutil.tz import tzutc

from pyinaturalist.client.session import ClientSession, MockResponse
from pyinaturalist.constants import API_V2
from pyinaturalist.exceptions import ObservationNotFound
from pyinaturalist.v2 import (
    add_project_observation,
    delete_project_observation,
    get_projects,
    get_projects_by_id,
)
from test.sample_data import SAMPLE_DATA

OBS_UUID = '2cd5e678-7383-4793-b325-bd9e29f4cf9c'
PROJECT_OBS_UUID_1 = 'fdb6f20e-9476-4bcd-a12b-79dbe4e4ece3'
PROJECT_OBS_UUID_2 = 'e6e91e54-e61d-4e95-8c90-032789f3481d'
OBS_LOOKUP_RESPONSE = {'total_results': 1, 'results': [{'uuid': OBS_UUID}]}
OBS_WITH_PROJECTS = {
    'total_results': 1,
    'results': [
        {
            'uuid': OBS_UUID,
            'project_observations': [
                {'id': 1, 'uuid': PROJECT_OBS_UUID_1, 'project': {'id': 2420}},
                {'id': 2, 'uuid': PROJECT_OBS_UUID_2, 'project': {'id': 407}},
            ],
        }
    ],
}


def test_get_projects__minimal(requests_mock):
    requests_mock.get(
        f'{API_V2}/projects',
        json=SAMPLE_DATA['get_projects_minimal'],
        status_code=200,
    )

    projects = get_projects(q='invasive')
    assert projects['total_results'] == 1248
    assert projects['results'][0]['id'] == 3218


def test_get_projects__all_fields(requests_mock):
    requests_mock.get(
        f'{API_V2}/projects',
        json=SAMPLE_DATA['get_projects_by_id'],
        status_code=200,
    )

    projects = get_projects(q='invasive', fields='all')
    first_result = projects['results'][0]
    assert first_result['id'] == 8348
    assert first_result['title'] == 'Tucson High Native and Invasive Species Inventory'
    assert first_result['location'] == [32.2264416406, -110.9617278383]
    assert first_result['created_at'] == datetime(2016, 7, 26, 23, 8, 47, tzinfo=tzutc())


def test_get_projects__some_fields(requests_mock):
    requests_mock.post(
        f'{API_V2}/projects',
        json=SAMPLE_DATA['get_projects_by_id'],
        status_code=200,
    )

    projects = get_projects(q='invasive', fields={'title': True, 'slug': True})
    assert projects['results'][0]['id'] == 8348
    assert requests_mock.request_history[0].headers['X-HTTP-Method-Override'] == 'GET'
    assert requests_mock.request_history[0].json()['fields'] == {'title': True, 'slug': True}


@patch('pyinaturalist.client.session.format_response')
@patch('requests.sessions.Session.send')
def test_get_projects__except_fields(mock_send, mock_format):
    get_projects(q='invasive', except_fields=['admins'])
    request_obj = mock_send.call_args[0][0]
    json_body = json.loads(request_obj.body.decode())
    assert 'admins' not in json_body['fields']
    assert 'title' in json_body['fields']


def test_get_projects__invalid_fields():
    with pytest.raises(ValueError):
        get_projects(q='invasive', fields=['title'], except_fields=['admins'])


def test_get_projects__invalid_order_by():
    with pytest.raises(ValueError):
        get_projects(q='invasive', order_by='title')


def test_get_projects__all_pages(requests_mock):
    requests_mock.get(
        f'{API_V2}/projects',
        [
            {'json': SAMPLE_DATA['get_projects_minimal'], 'status_code': 200},
            {'json': {**SAMPLE_DATA['get_projects_minimal'], 'results': []}, 'status_code': 200},
        ],
    )

    projects = get_projects(q='invasive', per_page=2, page='all')
    assert len(projects['results']) == 2


def test_get_projects_by_id__all_fields(requests_mock):
    requests_mock.get(
        f'{API_V2}/projects/8348',
        json=SAMPLE_DATA['get_projects_by_id'],
        status_code=200,
    )

    projects = get_projects_by_id(8348, fields='all')
    first_result = projects['results'][0]
    assert projects['total_results'] == 1
    assert first_result['id'] == 8348
    assert first_result['place_id'] == 96103
    assert first_result['location'] == [32.2264416406, -110.9617278383]
    assert first_result['created_at'] == datetime(2016, 7, 26, 23, 8, 47, tzinfo=tzutc())
    assert first_result['updated_at'] == datetime.fromisoformat('2024-12-07T15:01:08-07:00')


def test_get_projects_by_id__some_fields(requests_mock):
    requests_mock.post(
        f'{API_V2}/projects',
        json=SAMPLE_DATA['get_projects_by_id'],
        status_code=200,
    )

    projects = get_projects_by_id([8348, 6432], fields=['title'])
    assert projects['results'][0]['id'] == 8348
    assert requests_mock.request_history[0].json()['id'] == [8348, 6432]


@pytest.mark.parametrize(
    'n_ids, expected_method',
    [(1, 'GET'), (30, 'GET'), (31, 'POST')],
)
@patch.object(ClientSession, 'send', return_value=MockResponse())
def test_get_projects_by_id__many_ids(mock_send, n_ids, expected_method):
    """If requesting more than MAX_IDS_PER_REQUEST IDs, they should be sent via POST body"""
    get_projects_by_id(list(range(1, n_ids + 1)))
    assert mock_send.call_args[0][0].method == expected_method


def test_get_projects_by_id__post_with_common_params(requests_mock):
    """Common kwargs like access_token should be sent as normal, not left in the POST body"""
    requests_mock.post(
        f'{API_V2}/projects',
        json=SAMPLE_DATA['get_projects_by_id'],
        status_code=200,
    )

    get_projects_by_id([8348, 6432], fields=['title'], access_token='token', per_page=10)
    request = requests_mock.request_history[0]
    assert request.headers['Authorization'] == 'Bearer token'
    assert request.qs['per_page'] == ['10']
    assert request.json() == {'id': [8348, 6432], 'fields': ['title']}


@pytest.mark.parametrize('fields', [None, ['title']], ids=['get', 'post'])
@patch.object(ClientSession, 'send', return_value=MockResponse())
def test_get_projects_by_id__force_refresh(mock_send, fields):
    """force_refresh should bypass the local cache, and on repeated requests, the CDN cache. Cache
    options shouldn't be left in the POST body.
    """
    session = ClientSession()
    get_projects_by_id(8348, fields=fields, force_refresh=True, session=session)
    get_projects_by_id(8348, fields=fields, force_refresh=True, session=session)

    first_request, second_request = [call.args[0] for call in mock_send.call_args_list]
    assert all(call.kwargs['refresh'] is True for call in mock_send.call_args_list)
    assert 'v' not in first_request.params
    assert second_request.params['v'] == '1'
    if fields:
        assert not {'refresh', 'force_refresh', 'v'} & second_request.json.keys()


def test_add_project_observation(requests_mock):
    requests_mock.post(
        f'{API_V2}/project_observations',
        json={'total_results': 1, 'results': [{'id': 54986584, 'uuid': PROJECT_OBS_UUID_1}]},
        status_code=200,
    )

    response = add_project_observation(2420, OBS_UUID, access_token='token')
    assert response['results'][0]['id'] == 54986584
    assert len(requests_mock.request_history) == 1
    assert requests_mock.request_history[0].json() == {
        'project_observation': {'project_id': 2420, 'observation_id': OBS_UUID}
    }


@pytest.mark.parametrize(
    'observation_id', [149358362, '149358362'], ids=['int_id', 'numeric_string_id']
)
def test_add_project_observation__needs_lookup(requests_mock, observation_id):
    """A numeric observation ID, as an int or a string, should be resolved to a UUID via lookup"""
    requests_mock.post(f'{API_V2}/observations', json=OBS_LOOKUP_RESPONSE, status_code=200)
    requests_mock.post(
        f'{API_V2}/project_observations',
        json={'total_results': 1, 'results': [{'id': 54986584}]},
        status_code=200,
    )

    add_project_observation(2420, observation_id, access_token='token')
    lookup_request, add_request = requests_mock.request_history
    assert lookup_request.json()['id'] == observation_id
    assert add_request.json()['project_observation']['observation_id'] == OBS_UUID


def test_add_project_observation__lookup_is_authenticated(requests_mock):
    """The internal observation lookup should carry the caller's access token"""
    requests_mock.post(f'{API_V2}/observations', json=OBS_LOOKUP_RESPONSE, status_code=200)
    requests_mock.post(f'{API_V2}/project_observations', json={'results': [{}]}, status_code=200)

    add_project_observation(2420, 149358362, access_token='token')
    lookup_request = requests_mock.request_history[0]
    assert lookup_request.headers['Authorization'] == 'Bearer token'
    assert 'access_token' not in lookup_request.json()


def test_add_project_observation__ignores_stray_fields_kwarg(requests_mock):
    """A stray `fields` kwarg shouldn't crash the lookup, or override its fixed field selection"""
    requests_mock.post(f'{API_V2}/observations', json=OBS_LOOKUP_RESPONSE, status_code=200)
    requests_mock.post(f'{API_V2}/project_observations', json={'results': [{}]}, status_code=200)

    add_project_observation(2420, 149358362, access_token='token', fields={'id': True})
    lookup_request = requests_mock.request_history[0]
    assert lookup_request.json()['fields'] == {'uuid': True}


@pytest.mark.parametrize(
    'observation_id',
    [OBS_UUID, 149358362, '149358362'],
    ids=['uuid', 'int_id', 'numeric_string_id'],
)
def test_delete_project_observation(requests_mock, observation_id):
    requests_mock.post(f'{API_V2}/observations', json=OBS_WITH_PROJECTS, status_code=200)
    requests_mock.delete(f'{API_V2}/project_observations/{PROJECT_OBS_UUID_2}', status_code=200)

    response = delete_project_observation(407, observation_id, access_token='token')
    assert response is None
    lookup_request, delete_request = requests_mock.request_history
    assert lookup_request.json()['id'] == observation_id
    assert delete_request.method == 'DELETE'
    assert delete_request.url == f'{API_V2}/project_observations/{PROJECT_OBS_UUID_2}'


def test_delete_project_observation__lookup_is_authenticated(requests_mock):
    """The internal observation lookup should carry the caller's access token"""
    requests_mock.post(f'{API_V2}/observations', json=OBS_WITH_PROJECTS, status_code=200)
    requests_mock.delete(f'{API_V2}/project_observations/{PROJECT_OBS_UUID_2}', status_code=200)

    delete_project_observation(407, OBS_UUID, access_token='token')
    lookup_request = requests_mock.request_history[0]
    assert lookup_request.headers['Authorization'] == 'Bearer token'
    assert 'access_token' not in lookup_request.json()


def test_delete_project_observation__ignores_stray_fields_kwarg(requests_mock):
    """A stray `fields` kwarg shouldn't crash the lookup, or override its fixed field selection"""
    requests_mock.post(f'{API_V2}/observations', json=OBS_WITH_PROJECTS, status_code=200)
    requests_mock.delete(f'{API_V2}/project_observations/{PROJECT_OBS_UUID_2}', status_code=200)

    delete_project_observation(407, OBS_UUID, access_token='token', fields={'id': True})
    lookup_request = requests_mock.request_history[0]
    assert lookup_request.json()['fields'] == {
        'project_observations': {'uuid': True, 'project': {'id': True}}
    }


@pytest.mark.parametrize(
    'response_json, project_id, expected_exception',
    [
        (OBS_WITH_PROJECTS, 1234, ValueError),
        ({'total_results': 0, 'results': []}, 407, ObservationNotFound),
    ],
    ids=['not_in_project', 'not_found'],
)
def test_delete_project_observation__errors(
    requests_mock, response_json, project_id, expected_exception
):
    requests_mock.post(f'{API_V2}/observations', json=response_json, status_code=200)

    with pytest.raises(expected_exception):
        delete_project_observation(project_id, OBS_UUID, access_token='token')


@pytest.mark.parametrize('env_var', [None, 'DRY_RUN_ENABLED', 'DRY_RUN_WRITE_ONLY'])
@pytest.mark.parametrize('observation_id', [OBS_UUID, 149358362], ids=['uuid', 'int_id'])
@patch('requests.sessions.Session.send')
def test_project_observation__dry_run(mock_send, monkeypatch, observation_id, env_var):
    """In dry-run mode, the observation lookup should be skipped instead of failing on an empty
    mock response, and no real requests should be sent
    """
    if env_var:
        monkeypatch.setenv(env_var, 'true')
    dry_run = env_var is None

    response = add_project_observation(2420, observation_id, access_token='token', dry_run=dry_run)
    assert response is not None
    delete_project_observation(2420, observation_id, access_token='token', dry_run=dry_run)
    mock_send.assert_not_called()


@pytest.mark.parametrize(
    'rule_details, expected_param',
    [(True, 'true'), (False, None), (None, None)],
)
def test_get_projects_by_id__rule_details(requests_mock, rule_details, expected_param):
    """v2 only accepts rule_details=true, so a false value should not be sent"""
    requests_mock.get(f'{API_V2}/projects/8348', json=SAMPLE_DATA['get_projects_by_id'])
    get_projects_by_id(8348, rule_details=rule_details)
    query = requests_mock.request_history[0].qs
    assert query.get('rule_details') == ([expected_param] if expected_param else None)

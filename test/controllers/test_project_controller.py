# ruff: noqa: F405
from datetime import datetime
from unittest.mock import patch

import pytest
from dateutil.tz import tzutc
from requests import HTTPError

from pyinaturalist.client import iNatClient
from pyinaturalist.constants import API_V2
from pyinaturalist.models import Project, ProjectObservationField, ProjectUser, User
from test.sample_data import SAMPLE_DATA, j_project_3_obs_fields, j_project_4

OBS_UUID = '2cd5e678-7383-4793-b325-bd9e29f4cf9c'
PROJECT_OBS_UUID = 'e6e91e54-e61d-4e95-8c90-032789f3481d'
PROJECT_OBS_ENTRY = {'id': 2, 'uuid': PROJECT_OBS_UUID, 'project': {'id': 1234}}


def _observation_response(uuid: str, project_observations: list[dict] | None = None) -> dict:
    """Build a minimal v2 /observations lookup response for a single observation"""
    return {
        'total_results': 1,
        'results': [{'uuid': uuid, 'project_observations': project_observations or []}],
    }


def test_from_id(requests_mock):
    project_id = 8348
    requests_mock.get(
        f'{API_V2}/projects/{project_id}',
        json={'results': [j_project_4]},
        status_code=200,
    )
    result = iNatClient().projects(project_id)
    assert isinstance(result, Project)
    assert result.id == project_id


def test_from_ids(requests_mock):
    project_id = 8348
    requests_mock.get(
        f'{API_V2}/projects/{project_id}',
        json={'results': [j_project_4], 'total_results': 1},
        status_code=200,
    )
    results = iNatClient().projects.from_ids(project_id).all()
    project = results[0]
    assert len(results) == 1 and isinstance(project, Project)

    # All fields should be requested by default
    assert requests_mock.request_history[0].qs['fields'] == ['all']

    assert project.id == project_id
    assert project.location == (32.2264416406, -110.9617278383)
    assert project.project_observation_rules == project.obs_rules
    assert project.search_parameters[0]['field'] == 'quality_grade'
    assert project.user_ids == [84403, 311743]

    admin = project.admins[0]
    assert isinstance(admin, ProjectUser) and admin.id == 84403 and admin.role == 'manager'
    assert isinstance(project.user, User) and project.user.id == 84403


def test_search(requests_mock):
    requests_mock.get(
        f'{API_V2}/projects',
        json=SAMPLE_DATA['get_projects_by_id'],
        status_code=200,
    )
    results = (
        iNatClient()
        .projects.search(
            q='invasive',
            lat=32.22,
            lng=-110.96,
            radius=400,
            order_by='distance',
        )
        .all()
    )

    # All fields should be requested by default
    assert requests_mock.request_history[0].qs['fields'] == ['all']

    project = results[0]
    assert len(results) == 1 and isinstance(project, Project)
    assert project.id == 8348
    assert project.title == 'Tucson High Native and Invasive Species Inventory'
    assert project.is_umbrella is False
    assert project.created_at == datetime(2016, 7, 26, 23, 8, 47, tzinfo=tzutc())
    assert project.updated_at == datetime.fromisoformat('2024-12-07T15:01:08-07:00')


def test_search__with_obs_fields(requests_mock):
    requests_mock.get(
        f'{API_V2}/projects',
        json={'results': [j_project_3_obs_fields], 'total_results': 1},
        status_code=200,
    )
    results = iNatClient().projects.search(id=1234).all()
    obs_field = results[0].project_observation_fields[0]

    assert isinstance(obs_field, ProjectObservationField)
    assert obs_field.id == 30
    assert obs_field.position == 0
    assert obs_field.required is False


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_add_observations(get_access_token, requests_mock):
    requests_mock.post(
        f'{API_V2}/project_observations',
        json={'total_results': 1, 'results': [{'id': 54986584}]},
        status_code=200,
    )
    observation_uuids = [OBS_UUID, 'ec2e6a5c-3d43-4f5d-9d64-7b2b1b1cdb7f']
    responses = iNatClient().projects.add_observations(1234, observation_uuids)
    get_access_token.assert_called()

    # Each response should be unwrapped into the created project observation record
    assert responses == [{'id': 54986584}, {'id': 54986584}]
    requested_uuids = [
        request.json()['project_observation']['observation_id']
        for request in requests_mock.request_history
    ]
    assert requested_uuids == observation_uuids


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_delete_observations(get_access_token, requests_mock):
    requests_mock.post(
        f'{API_V2}/observations',
        json=_observation_response(OBS_UUID, [PROJECT_OBS_ENTRY]),
        status_code=200,
    )
    requests_mock.delete(f'{API_V2}/project_observations/{PROJECT_OBS_UUID}', status_code=200)

    iNatClient().projects.delete_observations(1234, OBS_UUID)
    get_access_token.assert_called()

    delete_request = requests_mock.request_history[-1]
    assert delete_request.method == 'DELETE'
    assert delete_request.url == f'{API_V2}/project_observations/{PROJECT_OBS_UUID}'


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_delete_observations__continues_after_failure(get_access_token, requests_mock, caplog):
    """If one observation can't be removed, the rest should still be processed"""
    other_obs_uuid = 'ec2e6a5c-3d43-4f5d-9d64-7b2b1b1cdb7f'
    requests_mock.post(
        f'{API_V2}/observations',
        [
            {'json': _observation_response(other_obs_uuid), 'status_code': 200},  # not in project
            {'json': _observation_response(OBS_UUID, [PROJECT_OBS_ENTRY]), 'status_code': 200},
        ],
    )
    requests_mock.delete(f'{API_V2}/project_observations/{PROJECT_OBS_UUID}', status_code=200)

    iNatClient().projects.delete_observations(1234, [other_obs_uuid, OBS_UUID])

    # Both should be looked up, and the second one deleted, despite the first one failing
    lookup_requests = [r for r in requests_mock.request_history if r.method == 'POST']
    delete_requests = [r for r in requests_mock.request_history if r.method == 'DELETE']
    assert len(lookup_requests) == 2
    assert len(delete_requests) == 1
    assert delete_requests[0].url == f'{API_V2}/project_observations/{PROJECT_OBS_UUID}'
    assert 'Failed to remove observation' in caplog.text


@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_delete_observations__continues_after_http_error(get_access_token, requests_mock, caplog):
    """An HTTP error for one observation shouldn't stop the rest from being processed"""
    requests_mock.post(
        f'{API_V2}/observations',
        [
            {'status_code': 404},
            {'json': _observation_response(OBS_UUID, [PROJECT_OBS_ENTRY]), 'status_code': 200},
        ],
    )
    requests_mock.delete(f'{API_V2}/project_observations/{PROJECT_OBS_UUID}', status_code=200)

    iNatClient().projects.delete_observations(1234, [149358362, OBS_UUID])

    delete_requests = [r for r in requests_mock.request_history if r.method == 'DELETE']
    assert len(delete_requests) == 1
    assert 'Failed to remove observation 149358362' in caplog.text


@pytest.mark.parametrize('status_code', [401, 403])
@patch('pyinaturalist.client.client.get_access_token', return_value='token')
def test_delete_observations__raises_auth_error(get_access_token, requests_mock, status_code):
    """An auth error would apply to all remaining observations, so it should be raised instead of
    logged
    """
    requests_mock.post(f'{API_V2}/observations', status_code=status_code)

    with pytest.raises(HTTPError):
        iNatClient().projects.delete_observations(1234, [149358362, OBS_UUID])

    # Processing should stop after the first observation
    lookup_ids = {r.json()['id'] for r in requests_mock.request_history}
    assert lookup_ids == {149358362}


@pytest.mark.parametrize('method_name', ['search', 'from_ids'])
def test_except_fields(requests_mock, method_name):
    """except_fields should be usable instead of the default fields='all'"""
    requests_mock.post(f'{API_V2}/projects', json={'results': [j_project_4]}, status_code=200)

    controller = iNatClient().projects
    if method_name == 'search':
        controller.search(q='invasive', except_fields=['admins']).all()
    else:
        controller.from_ids(8348, except_fields=['admins']).all()

    fields = requests_mock.request_history[0].json()['fields']
    assert 'admins' not in fields
    assert 'title' in fields


# TODO:
# def test_update():
#     results = iNatClient().projects.update()


# def test_add_users():
#     results = iNatClient().project.add_users()


# def test_delete_users():
#     results = iNatClient().project.delete_users()

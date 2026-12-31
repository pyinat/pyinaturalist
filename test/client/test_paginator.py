from asyncio import get_event_loop
from copy import deepcopy
from functools import partial
from unittest.mock import patch

import pytest

from pyinaturalist.client import (
    IDPaginator,
    JsonIDRangePaginator,
    JsonPaginator,
    Paginator,
    WrapperPaginator,
)
from pyinaturalist.constants import API_V1
from pyinaturalist.models import Observation
from pyinaturalist.v1 import get_observations
from test.sample_data import SAMPLE_DATA


def test_iter(requests_mock):
    page_1 = deepcopy(SAMPLE_DATA['get_observations_page1'])
    page_1['total_results'] = 3
    requests_mock.get(
        f'{API_V1}/observations',
        [
            {'json': page_1, 'status_code': 200},
            {'json': page_1, 'status_code': 200},
            {'json': page_1, 'status_code': 200},
            {'json': page_1, 'status_code': 200},
        ],
    )

    # Only 3 pages should be requested
    paginator = Paginator(get_observations, Observation, id=[57754375, 57707611], per_page=1)
    observations = list(paginator)
    assert paginator.page == 3
    assert len(observations) == 3


def test_iter__with_limit(requests_mock):
    requests_mock.get(
        f'{API_V1}/observations',
        [
            {'json': SAMPLE_DATA['get_observations_page1'], 'status_code': 200},
            {'json': SAMPLE_DATA['get_observations_page2'], 'status_code': 200},
        ],
    )

    paginator = Paginator(get_observations, Observation, id=[57754375, 57707611], limit=1)
    observations = list(paginator)
    assert len(observations) == 1
    assert paginator.page == 1


@pytest.mark.asyncio
async def test_async_iter(requests_mock):
    requests_mock.get(
        f'{API_V1}/observations',
        [
            {'json': SAMPLE_DATA['get_observations_page1'], 'status_code': 200},
            {'json': SAMPLE_DATA['get_observations_page2'], 'status_code': 200},
        ],
    )

    paginator = Paginator(
        get_observations,
        Observation,
        id=[57754375, 57707611],
        per_page=1,
        page='all',
    )
    observations = [obs async for obs in paginator]
    assert len(observations) == 2


@pytest.mark.asyncio
@patch('pyinaturalist.client.paginator.get_running_loop')
async def test_async_iter__custom_loop(mock_get_running_loop, requests_mock):
    """If an async event loop is specified, make sure that is used instead of the default loop"""
    requests_mock.get(
        f'{API_V1}/observations',
        [
            {'json': SAMPLE_DATA['get_observations_page1'], 'status_code': 200},
            {'json': SAMPLE_DATA['get_observations_page2'], 'status_code': 200},
        ],
    )

    paginator = Paginator(
        get_observations,
        Observation,
        id=[57754375, 57707611],
        per_page=1,
        page='all',
        loop=get_event_loop(),
    )
    observations = [obs async for obs in paginator]
    assert len(observations) == 2
    mock_get_running_loop.run_in_executor.assert_not_called()


@pytest.mark.asyncio
async def test_async_one(requests_mock):
    requests_mock.get(
        f'{API_V1}/observations',
        [
            {'json': SAMPLE_DATA['get_observations_page1'], 'status_code': 200},
            {'json': SAMPLE_DATA['get_observations_page2'], 'status_code': 200},
        ],
    )

    paginator = Paginator(
        get_observations,
        Observation,
        id=[57754375, 57707611],
        per_page=1,
        page=1,
    )
    observation = await paginator.async_one()
    assert isinstance(observation, Observation)
    assert observation.id == 57754375


@pytest.mark.asyncio
async def test_async_all(requests_mock):
    requests_mock.get(
        f'{API_V1}/observations',
        [
            {'json': SAMPLE_DATA['get_observations_page1'], 'status_code': 200},
            {'json': SAMPLE_DATA['get_observations_page2'], 'status_code': 200},
        ],
    )

    paginator = Paginator(
        get_observations,
        Observation,
        id=[57754375, 57707611],
        per_page=1,
        page='all',
    )
    observations = await paginator.async_all()
    assert len(observations) == 2
    assert observations[0].id == 57754375


def test_count(requests_mock):
    requests_mock.get(
        f'{API_V1}/observations?per_page=0', json={'results': [], 'total_results': 50}
    )

    paginator = Paginator(get_observations, Observation, q='asdf')
    assert paginator.count() == 50

    # Subsequent calls should use the previously saved value
    assert paginator.count() == paginator.total_results == 50


def test_next_page__exhausted():
    paginator = Paginator(get_observations, Observation)
    paginator.exhausted = True
    assert paginator.next_page() == []


def test_str():
    def get_observations(**kwargs):
        return {'total_results': 0}

    paginator = Paginator(get_observations, Observation)
    assert 'get_observations' in str(paginator)
    assert '0/unknown' in str(paginator)

    paginator.total_results = 50
    assert '0/50' in str(paginator)


def test_paginator__partial_hides_access_token(caplog: pytest.LogCaptureFixture) -> None:
    request = partial(get_observations, access_token='private-token')
    with caplog.at_level('DEBUG', logger='pyinaturalist.client.paginator'):
        paginator = Paginator(request, Observation)

    assert 'Prepared paginated request' in caplog.text
    assert 'private-token' not in caplog.text
    assert 'private-token' not in str(paginator)


def test_wrapper_paginator():
    results = [Observation(id=i) for i in range(10)]
    paginator = WrapperPaginator(results)
    paged_results = paginator.all()
    assert len(paged_results) == paginator.count() == 10
    assert paginator.exhausted is True
    assert paginator.all() == []


def _get_json_page(**kwargs):
    return {'results': [{'id': 1}, {'id': 2}], 'total_results': 2}


@pytest.mark.parametrize('paginator_cls', [JsonPaginator, JsonIDRangePaginator])
def test_json_paginator__one(paginator_cls):
    """`.one()` must not crash on a JSON paginator (model is None); it should skip model
    conversion and return the raw dict, same as regular iteration already does."""
    paginator = paginator_cls(_get_json_page)
    assert paginator.one() == {'id': 1}


@pytest.mark.parametrize('paginator_cls', [JsonPaginator, JsonIDRangePaginator])
@pytest.mark.asyncio
async def test_json_paginator__async_all(paginator_cls):
    paginator = paginator_cls(_get_json_page)
    assert await paginator.async_all() == [{'id': 1}, {'id': 2}]


@pytest.mark.parametrize('paginator_cls', [JsonPaginator, JsonIDRangePaginator])
@pytest.mark.asyncio
async def test_json_paginator__async_iter(paginator_cls):
    paginator = paginator_cls(_get_json_page)
    results = [result async for result in paginator]
    assert results == [{'id': 1}, {'id': 2}]


def test_id_paginator__no_ids_does_not_raise():
    """IDPaginator's `ids` parameter is optional; omitting it (or passing None) should behave
    like an empty ID list instead of crashing in `len(ids)`."""
    paginator = IDPaginator(get_observations, Observation)
    assert paginator.total_results == 0
    assert list(paginator) == []


def test_id_paginator__array_like_ids() -> None:
    class ArrayLike(list[int]):
        def __bool__(self) -> bool:
            raise ValueError('The truth value of an array is ambiguous')

    def get_batch(ids: list[int]) -> dict[str, list[dict[str, int]]]:
        return {'results': [{'id': i} for i in ids]}

    ids = ArrayLike([1, 2, 3])
    paginator = IDPaginator(get_batch, Observation, ids=ids, ids_per_request=2)
    assert paginator.count() == 3
    assert [obs.id for obs in paginator.all()] == [1, 2, 3]

import pytest
from requests import HTTPError

from pyinaturalist.constants import API_V1
from pyinaturalist.exceptions import TaxonNotFound
from pyinaturalist.v1 import get_controlled_terms
from test.sample_data import SAMPLE_DATA


def test_get_controlled_terms(requests_mock):
    requests_mock.get(
        f'{API_V1}/controlled_terms',
        json=SAMPLE_DATA['get_controlled_terms'],
        status_code=200,
    )
    response = get_controlled_terms()
    assert len(response['results']) == 7
    first_result = response['results'][0]

    assert first_result['id'] == 17
    assert first_result['multivalued'] is False
    assert first_result['label'] == 'Alive or Dead'
    assert len(first_result['values']) == 3
    assert first_result['values'][0]
    assert first_result['values'][0]['id'] == 18
    assert first_result['values'][0]['label'] == 'Alive'


def test_get_controlled_terms_for_taxon(requests_mock):
    requests_mock.get(
        f'{API_V1}/controlled_terms/for_taxon',
        json=SAMPLE_DATA['get_controlled_terms_for_taxon'],
        status_code=200,
    )
    response = get_controlled_terms(47651)
    assert len(response['results']) == 1
    first_result = response['results'][0]

    assert first_result['id'] == 9
    assert first_result['multivalued'] is False
    assert first_result['label'] == 'Sex'
    assert len(first_result['values']) == 3
    assert first_result['values'][0]['id'] == 10
    assert first_result['values'][0]['label'] == 'Female'


@pytest.mark.parametrize('status_code', [404, 422])
def test_get_controlled_terms_for_taxon__not_found(requests_mock, status_code):
    requests_mock.get(f'{API_V1}/controlled_terms/for_taxon', status_code=status_code)
    with pytest.raises(TaxonNotFound):
        get_controlled_terms(12345)


def test_get_controlled_terms_for_taxon__other_error(requests_mock):
    requests_mock.get(f'{API_V1}/controlled_terms/for_taxon', status_code=500)
    with pytest.raises(HTTPError):
        get_controlled_terms(47651)

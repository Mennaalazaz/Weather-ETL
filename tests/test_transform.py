import os
import copy

import pandas as pd
import pytest

from transform import Read_weather_data, transform, quality_checks


@pytest.fixture
def in_tmp(tmp_path, monkeypatch):
    """quality_checks writes CSVs to data/, so run inside a temp dir."""
    monkeypatch.chdir(tmp_path)
    os.makedirs('data')
    return tmp_path


def test_read_weather_data_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        Read_weather_data(str(tmp_path / 'nope.json'))


def test_transform_builds_expected_columns(sample_raw):
    df = transform(sample_raw)
    assert len(df) == 2
    for col in ['CityID', 'CityName', 'Temperature', 'TemperatureDifference',
                'ObservationDateTime']:
        assert col in df.columns


def test_transform_temperature_difference(sample_raw):
    df = transform(sample_raw)
    row = df[df.CityName == 'Alexandria'].iloc[0]
    assert row.TemperatureDifference == pytest.approx(289.13 - 288.32)


def test_transform_converts_unix_timestamp(sample_raw):
    df = transform(sample_raw)
    assert pd.api.types.is_datetime64_any_dtype(df['ObservationDateTime'])
    assert df.iloc[0].ObservationDateTime == pd.Timestamp(1796654338, unit='s')


def test_transform_drops_duplicate_city_observation(sample_raw):
    sample_raw['AlexandriaAgain'] = copy.deepcopy(sample_raw['Alexandria'])
    df = transform(sample_raw)
    assert len(df) == 2


def test_quality_checks_all_valid(sample_raw, in_tmp):
    valid, rejected = quality_checks(transform(sample_raw))
    assert len(valid) == 2
    assert rejected.empty
    assert os.path.exists('data/transformed_weather_data.csv')
    assert os.path.exists('data/rejected_records.csv')


def test_quality_checks_rejects_bad_humidity(sample_raw, in_tmp):
    sample_raw['Cairo']['main']['humidity'] = 150
    valid, rejected = quality_checks(transform(sample_raw))
    assert len(valid) == 1
    assert len(rejected) == 1
    assert 'Humidity' in rejected.iloc[0].ValidationErrors


def test_quality_checks_rejects_non_egypt(sample_raw, in_tmp):
    sample_raw['Cairo']['sys']['country'] = 'US'
    valid, rejected = quality_checks(transform(sample_raw))
    assert rejected.iloc[0].CityName == 'Cairo'
    assert 'CountryCode' in rejected.iloc[0].ValidationErrors


def test_quality_checks_rejects_negative_wind(sample_raw, in_tmp):
    sample_raw['Alexandria']['wind']['speed'] = -1
    valid, rejected = quality_checks(transform(sample_raw))
    assert 'WindSpeed' in rejected.iloc[0].ValidationErrors


def test_quality_checks_rejects_missing_temperature(sample_raw, in_tmp):
    del sample_raw['Alexandria']['main']['temp']
    valid, rejected = quality_checks(transform(sample_raw))
    assert len(rejected) == 1
    assert 'Temperature' in rejected.iloc[0].ValidationErrors

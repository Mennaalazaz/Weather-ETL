import numpy as np
import pandas as pd
import pytest

import load
from conftest import FakeConnection, FakeCursor


def make_df(n=2):
    rows = []
    for i in range(n):
        rows.append({
            'CityID': np.int64(100 + i), 'CityName': f'City{i}', 'CountryCode': 'EG',
            'Latitude': 30.0, 'Longitude': 31.0, 'Temperature': 289.1,
            'FeelsLike': 288.3, 'MinTemperature': 288.0, 'MaxTemperature': 290.0,
            'TemperatureDifference': 0.8, 'Humidity': 50, 'Pressure': 1021,
            'WindSpeed': 4.6, 'Cloudiness': 40, 'WeatherCondition': 'Clouds',
            'WeatherDescription': 'scattered clouds',
            'ObservationDateTime': pd.Timestamp('2026-12-07 14:00:00'),
        })
    return pd.DataFrame(rows)


def use_fake_db(monkeypatch, cursor):
    conn = FakeConnection(cursor)
    monkeypatch.setattr(load, 'get_db_connection', lambda: conn)
    return conn


# ---- _sql_value -------------------------------------------------------

def test_sql_value_nan_becomes_none():
    assert load._sql_value(float('nan')) is None


def test_sql_value_timestamp_becomes_datetime():
    result = load._sql_value(pd.Timestamp('2026-12-07 10:00:00'))
    assert result.year == 2026 and not isinstance(result, pd.Timestamp)


def test_sql_value_numpy_scalar_becomes_python():
    assert type(load._sql_value(np.int64(5))) is int


# ---- MERGE statement --------------------------------------------------

def test_merge_query_structure():
    sql = load._build_merge_query()
    assert 'MERGE dbo.WeatherData' in sql
    assert 'USING dbo.Stg_WeatherData' in sql
    assert 't.CityID = s.CityID' in sql
    assert 't.ObservationDateTime = s.ObservationDateTime' in sql
    assert 'WHEN MATCHED' in sql and 'WHEN NOT MATCHED BY TARGET' in sql
    assert 'OUTPUT $action' in sql


def test_insert_staging_placeholder_count_matches_columns():
    assert load.INSERT_STAGING.count('?') == len(load.COLUMNS) == 17


# ---- load_weather_data ------------------------------------------------

def test_load_stages_then_merges_and_commits(monkeypatch):
    cursor = FakeCursor(merge_rows=[('INSERT', 2)])
    conn = use_fake_db(monkeypatch, cursor)

    inserted, updated, skipped = load.load_weather_data(make_df(2))

    assert (inserted, updated, skipped) == (2, 0, 0)
    kinds = [c[0] for c in cursor.calls]
    assert kinds == ['execute', 'executemany', 'execute']
    assert 'TRUNCATE TABLE dbo.Stg_WeatherData' in cursor.calls[0][1]
    assert len(cursor.calls[1][2]) == 2                 # 2 staged rows
    assert len(cursor.calls[1][2][0]) == 17             # 17 values per row
    assert 'MERGE' in cursor.calls[2][1]
    assert conn.committed and conn.closed and cursor.closed
    assert not conn.rolled_back


def test_load_second_run_all_skipped(monkeypatch):
    """Idempotency: MERGE reports nothing inserted/updated -> all skipped."""
    use_fake_db(monkeypatch, FakeCursor(merge_rows=[]))
    assert load.load_weather_data(make_df(3)) == (0, 0, 3)


def test_load_mixed_insert_update_skip(monkeypatch):
    use_fake_db(monkeypatch, FakeCursor(merge_rows=[('INSERT', 1), ('UPDATE', 1)]))
    assert load.load_weather_data(make_df(3)) == (1, 1, 1)


def test_load_rolls_back_on_error(monkeypatch):
    cursor = FakeCursor(fail_on='MERGE')
    conn = use_fake_db(monkeypatch, cursor)
    with pytest.raises(RuntimeError):
        load.load_weather_data(make_df(1))
    assert conn.rolled_back and not conn.committed
    assert conn.closed and cursor.closed


def test_load_missing_column_raises_before_connecting(monkeypatch):
    def no_connect():
        raise AssertionError("should not connect")
    monkeypatch.setattr(load, 'get_db_connection', no_connect)
    with pytest.raises(ValueError, match='Missing DataFrame columns'):
        load.load_weather_data(make_df(1).drop(columns=['Humidity']))


def test_load_null_key_raises(monkeypatch):
    df = make_df(1)
    df['ObservationDateTime'] = pd.NaT
    monkeypatch.setattr(load, 'get_db_connection', lambda: None)
    with pytest.raises(ValueError, match='cannot be NULL'):
        load.load_weather_data(df)

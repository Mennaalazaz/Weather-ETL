import os
import sys
import types

import pytest

# Make the project root importable (tests/ lives one level below it)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Allow the tests to run on machines without the ODBC driver / pyodbc installed
try:
    import pyodbc  # noqa: F401
except ImportError:
    fake = types.ModuleType('pyodbc')

    class Error(Exception):
        pass

    fake.Error = Error
    fake.connect = lambda *a, **k: None
    sys.modules['pyodbc'] = fake


@pytest.fixture
def sample_raw():
    """Two cities in the same shape the OpenWeatherMap API returns."""
    def city(cid, name, temp, feels, humidity=50, clouds=40, dt=1796654338):
        return {
            "coord": {"lon": 31.0, "lat": 30.0},
            "weather": [{"id": 802, "main": "Clouds", "description": "scattered clouds"}],
            "main": {
                "temp": temp, "feels_like": feels,
                "temp_min": temp - 1, "temp_max": temp + 1,
                "pressure": 1021, "humidity": humidity,
            },
            "wind": {"speed": 4.63, "deg": 310},
            "clouds": {"all": clouds},
            "dt": dt,
            "sys": {"country": "EG"},
            "id": cid,
            "name": name,
        }

    return {
        "Alexandria": city(361058, "Alexandria", 289.13, 288.32),
        "Cairo": city(360630, "Cairo", 289.57, 288.60),
    }


class FakeCursor:
    """Records every execute/executemany call; returns canned MERGE counts."""

    def __init__(self, merge_rows=None, fail_on=None):
        self.calls = []
        self.merge_rows = merge_rows if merge_rows is not None else []
        self.fail_on = fail_on
        self.closed = False

    def execute(self, sql, params=None):
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("boom")
        self.calls.append(('execute', sql, params))
        return self

    def executemany(self, sql, rows):
        self.calls.append(('executemany', sql, rows))

    def fetchall(self):
        return self.merge_rows

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True

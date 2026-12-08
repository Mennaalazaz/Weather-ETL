import uuid

import audit
from conftest import FakeConnection, FakeCursor


def use_fake_db(monkeypatch, cursor=None):
    cursor = cursor or FakeCursor()
    conn = FakeConnection(cursor)
    monkeypatch.setattr(audit, 'get_db_connection', lambda: conn)
    return conn, cursor


def test_start_run_inserts_running_row(monkeypatch):
    conn, cursor = use_fake_db(monkeypatch)
    run_id = audit.start_run()

    uuid.UUID(run_id)  # valid GUID
    sql, params = cursor.calls[0][1], cursor.calls[0][2]
    assert 'INSERT INTO dbo.AuditData' in sql and "'RUNNING'" in sql
    assert params == (run_id, audit.PIPELINE_NAME)
    assert conn.committed and conn.closed


def test_start_run_returns_none_when_db_down(monkeypatch):
    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(audit, 'get_db_connection', boom)
    assert audit.start_run() is None          # pipeline must keep going


def test_finish_run_success_writes_counts(monkeypatch):
    conn, cursor = use_fake_db(monkeypatch)
    counts = dict(extracted=5, valid=5, rejected=0, inserted=4, updated=0, skipped=1)
    audit.finish_run('abc', 'SUCCESS', counts)

    sql, params = cursor.calls[0][1], cursor.calls[0][2]
    assert 'UPDATE dbo.AuditData' in sql
    assert params == ('SUCCESS', 5, 5, 0, 4, 0, 1, None, None, 'abc')
    assert conn.committed and conn.closed


def test_finish_run_failure_records_stage_and_error(monkeypatch):
    _, cursor = use_fake_db(monkeypatch)
    audit.finish_run('abc', 'FAILED', {'extracted': 5},
                     failed_stage='LOAD', error_message='ProgrammingError: x')
    params = cursor.calls[0][2]
    assert params[0] == 'FAILED'
    assert params[7] == 'LOAD' and params[8] == 'ProgrammingError: x'


def test_finish_run_without_run_id_is_noop(monkeypatch):
    def boom():
        raise AssertionError("should not connect")
    monkeypatch.setattr(audit, 'get_db_connection', boom)
    audit.finish_run(None, 'SUCCESS')


def test_finish_run_swallows_db_errors(monkeypatch):
    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(audit, 'get_db_connection', boom)
    audit.finish_run('abc', 'SUCCESS')        # must not raise

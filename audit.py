import uuid
import logging

from db import get_db_connection

PIPELINE_NAME = 'Weather_ETL'


def start_run(pipeline_name=PIPELINE_NAME):
    """
    Insert a RUNNING row into dbo.AuditData and return its RunID.
    Uses its own connection + commit so the audit row survives
    a rollback of the main load transaction.
    Audit problems never stop the pipeline: on failure returns None.
    """
    run_id = str(uuid.uuid4())
    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO dbo.AuditData (RunID, PipelineName, StartTime, Status)
            VALUES (?, ?, SYSDATETIME(), 'RUNNING')
            """,
            (run_id, pipeline_name)
        )
        connection.commit()
        logging.info(f"Audit run started: RunID={run_id}")
        return run_id

    except Exception:
        logging.exception("Could not write audit start row (continuing without audit)")
        return None

    finally:
        if connection is not None:
            connection.close()


def finish_run(run_id, status, counts=None, failed_stage=None, error_message=None):
    """
    Close the audit row: set EndTime, Status, record counts and error info.
    `counts` is a dict with any of: extracted, valid, rejected,
    inserted, updated, skipped.
    """
    if run_id is None:
        return

    counts = counts or {}
    connection = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE dbo.AuditData
            SET EndTime = SYSDATETIME(),
                Status = ?,
                ExtractedRecords = ?,
                ValidRecords = ?,
                RejectedRecords = ?,
                InsertedRecords = ?,
                UpdatedRecords = ?,
                SkippedRecords = ?,
                FailedStage = ?,
                ErrorMessage = ?
            WHERE RunID = ?
            """,
            (
                status,
                counts.get('extracted'),
                counts.get('valid'),
                counts.get('rejected'),
                counts.get('inserted'),
                counts.get('updated'),
                counts.get('skipped'),
                failed_stage,
                error_message,
                run_id,
            )
        )
        connection.commit()
        logging.info(f"Audit run finished: RunID={run_id} Status={status}")

    except Exception:
        logging.exception("Could not write audit end row")

    finally:
        if connection is not None:
            connection.close()

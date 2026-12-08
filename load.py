import logging
import pandas as pd

from db import get_db_connection

# Columns loaded into staging and target, in this exact order
COLUMNS = [
    'CityID', 'CityName', 'CountryCode',
    'Latitude', 'Longitude', 'Temperature',
    'FeelsLike', 'MinTemperature', 'MaxTemperature', 'TemperatureDifference',
    'Humidity', 'Pressure', 'WindSpeed', 'Cloudiness',
    'WeatherCondition', 'WeatherDescription',
    'ObservationDateTime'
]

# Business key used by the MERGE
KEY_COLUMNS = ['CityID', 'ObservationDateTime']

TRUNCATE_STAGING = "TRUNCATE TABLE dbo.Stg_WeatherData"

INSERT_STAGING = f"""
    INSERT INTO dbo.Stg_WeatherData ({', '.join(COLUMNS)})
    VALUES ({', '.join('?' for _ in COLUMNS)})
"""


def _build_merge_query():
    """
    MERGE staging -> dbo.WeatherData on (CityID, ObservationDateTime).
      - not in target       -> INSERT
      - in target, changed  -> UPDATE
      - in target, same     -> untouched (counted as skipped)
    Running it twice with the same data changes nothing (idempotent).
    """
    non_key = [c for c in COLUMNS if c not in KEY_COLUMNS]
    update_set = ',\n                '.join(f"t.{c} = s.{c}" for c in non_key)
    src_cols = ', '.join(f"s.{c}" for c in non_key)
    tgt_cols = ', '.join(f"t.{c}" for c in non_key)

    return f"""
        SET NOCOUNT ON;
        DECLARE @changes TABLE (MergeAction NVARCHAR(10));

        MERGE dbo.WeatherData AS t
        USING dbo.Stg_WeatherData AS s
            ON t.CityID = s.CityID
           AND t.ObservationDateTime = s.ObservationDateTime
        WHEN MATCHED AND EXISTS (
                SELECT {src_cols}
                EXCEPT
                SELECT {tgt_cols}
            ) THEN
            UPDATE SET
                {update_set}
        WHEN NOT MATCHED BY TARGET THEN
            INSERT ({', '.join(COLUMNS)})
            VALUES ({', '.join('s.' + c for c in COLUMNS)})
        OUTPUT $action INTO @changes;

        SELECT MergeAction, COUNT(*) FROM @changes GROUP BY MergeAction;
    """


def _sql_value(value):
    """
    Handle NaN values, datetime conversions and numpy scalars so the value
    is compatible with SQL Server parameterization.
    """

    if pd.isna(value):
        return None

    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    # numpy int64/float64 -> plain Python int/float
    if hasattr(value, 'item'):
        return value.item()

    return value


def load_weather_data(df):
    """
    Load a validated DataFrame:
      1. TRUNCATE staging table
      2. bulk insert the batch into dbo.Stg_WeatherData
      3. MERGE staging into dbo.WeatherData (single transaction)
    Returns (inserted, updated, skipped).
    """

    connection = None
    cursor = None

    try:
        df = df.copy()

        missing_columns = [col for col in COLUMNS if col not in df.columns]
        if missing_columns:
            raise ValueError(f"Missing DataFrame columns: {missing_columns}")

        if df[KEY_COLUMNS].isna().any().any():
            raise ValueError("CityID or ObservationDateTime cannot be NULL")

        rows = [
            tuple(_sql_value(row[col]) for col in COLUMNS)
            for _, row in df.iterrows()
        ]

        connection = get_db_connection()
        cursor = connection.cursor()

        # 1-2. Reload staging
        cursor.execute(TRUNCATE_STAGING)
        cursor.executemany(INSERT_STAGING, rows)
        logging.info(f"Staged records: {len(rows)}")

        # 3. MERGE into the target
        cursor.execute(_build_merge_query())
        counts = {action: count for action, count in cursor.fetchall()}

        connection.commit()
        logging.info("Transaction committed successfully")

        inserted = counts.get('INSERT', 0)
        updated = counts.get('UPDATE', 0)
        skipped = len(rows) - inserted - updated

        logging.info(f"Input records: {len(df)}")
        logging.info(f"Inserted records: {inserted}")
        logging.info(f"Updated records: {updated}")
        logging.info(f"Skipped duplicates: {skipped}")

        return inserted, updated, skipped

    except Exception:

        if connection is not None:
            connection.rollback()

        logging.exception(
            "Database loading failed. Transaction rolled back."
        )

        raise

    finally:

        if cursor is not None:
            cursor.close()

        if connection is not None:
            connection.close()
            logging.info("Database connection closed")

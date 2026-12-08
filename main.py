import os
import sys
import logging

from logging_config import setup_logging

# Configure logging first so every module writes to etl.log
setup_logging()

from extract import fetch_all_weather_data
from transform import Read_weather_data, transform, quality_checks
from load import load_weather_data
from audit import start_run, finish_run

cities = [
    'Alexandria',
    'Cairo',
    'Giza',
    'Tanta',
    'Mansoura'
]

RAW_FILE = 'data/raw_weather_data.json'


def run_pipeline():
    logging.info("ETL Pipeline Started")
    os.makedirs('data', exist_ok=True)

    # Audit: open a RUNNING row (own connection, survives load rollback)
    run_id = start_run()
    counts = {}
    stage = 'EXTRACT'

    try:
        # 1. Extract: call the API and save the raw JSON
        logging.info("Extract stage started")
        extracted = fetch_all_weather_data(cities)
        counts['extracted'] = extracted
        logging.info(f"Extracted records: {extracted}")
        logging.info("Extract stage completed")

        # 2. Transform: read raw JSON, build the DataFrame, run quality checks
        stage = 'TRANSFORM'
        logging.info("Transform stage started")
        raw_data = Read_weather_data(RAW_FILE)
        df = transform(raw_data)
        valid_df, rejected_df = quality_checks(df)
        counts['valid'] = len(valid_df)
        counts['rejected'] = len(rejected_df)
        logging.info("Transform stage completed")

        if valid_df.empty:
            raise RuntimeError("No valid records to load. Pipeline stopped.")

        # 3. Load: stage the batch, then MERGE into dbo.WeatherData
        stage = 'LOAD'
        logging.info("Load stage started")
        inserted, updated, skipped = load_weather_data(valid_df)
        counts.update(inserted=inserted, updated=updated, skipped=skipped)
        logging.info("Load stage completed")

    except BaseException as error:
        # BaseException so SystemExit / KeyboardInterrupt are audited too
        finish_run(
            run_id, 'FAILED', counts,
            failed_stage=stage,
            error_message=f"{type(error).__name__}: {error}"
        )
        raise

    finish_run(run_id, 'SUCCESS', counts)

    logging.info(
        f"Summary | extracted={extracted} valid={len(valid_df)} "
        f"rejected={len(rejected_df)} inserted={inserted} "
        f"updated={updated} skipped_duplicates={skipped}"
    )
    logging.info("Pipeline completed successfully")


if __name__ == '__main__':
    try:
        run_pipeline()
    except SystemExit as error:
        logging.critical(f"Pipeline failed: {error}")
        sys.exit(1)
    except Exception as error:
        logging.exception(f"Pipeline failed: {type(error).__name__}")
        sys.exit(1)

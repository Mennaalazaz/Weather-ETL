# Weather ETL Pipeline

An ETL pipeline that pulls current weather for five Egyptian cities from the OpenWeatherMap API, validates it, and loads it into SQL Server. Every run is recorded in an audit table, and loading is idempotent, so running the pipeline twice never creates duplicates.

**Cities:** Alexandria, Cairo, Giza, Tanta, Mansoura

---

## How it works

```
OpenWeatherMap API
        |
   1. EXTRACT     extract.py     -> data/raw_weather_data.json
        |
   2. TRANSFORM   transform.py   -> data/transformed_weather_data.csv
        |                           data/rejected_records.csv
   3. LOAD        load.py        -> dbo.Stg_WeatherData --MERGE--> dbo.WeatherData
        |
   AUDIT          audit.py       -> dbo.AuditData (one row per run)
```

### 1. Extract (`extract.py`)
- Calls the API once per city (`<city>,EG`) and saves all responses to one raw JSON file.
- Retries up to 3 times on transient errors (HTTP 429, 500, 502, 503, 504), timeouts and connection errors, waiting 2, 4 and 8 seconds.
- For HTTP 429 it respects the `Retry-After` header, capped at 60 seconds.
- Permanent errors (HTTP 400, 401, 403, 404) stop the whole pipeline immediately.
- If a city fails after all retries, it is skipped and logged. If no city succeeds, the run fails.

### 2. Transform (`transform.py`)
- Flattens the nested JSON into one row per city.
- Strips whitespace from text fields and converts numeric fields to numbers.
- Converts the Unix timestamp `dt` to a datetime (`ObservationDateTime`).
- Adds `TemperatureDifference` = `Temperature` - `FeelsLike`.
- Removes duplicates on `CityID` + `ObservationDateTime`.
- Runs quality checks. A row is rejected, with the reasons written to `rejected_records.csv`, if any of these fail:

| Field | Rule |
|---|---|
| CityID | not null |
| CityName | not null or empty |
| CountryCode | must be `EG` |
| Temperature | numeric, not null |
| Humidity, Cloudiness | between 0 and 100 |
| WindSpeed | 0 or more |
| Latitude | between -90 and 90 |
| Longitude | between -180 and 180 |
| ObservationDateTime | valid datetime |

### 3. Load (`load.py`)
Runs in a single transaction:
1. `TRUNCATE` the staging table `dbo.Stg_WeatherData`.
2. Bulk insert the validated batch into staging.
3. `MERGE` staging into `dbo.WeatherData`, matched on `CityID` + `ObservationDateTime`:
   - not found: **insert**
   - found and any value changed: **update**
   - found and identical: **left untouched** (counted as skipped)

If anything fails, the transaction is rolled back and nothing is written. Because of the MERGE, re-running with the same data changes nothing.

### Audit (`audit.py`)
Each run writes one row to `dbo.AuditData`: start and end time, duration, status (`RUNNING`, `SUCCESS` or `FAILED`), record counts (extracted, valid, rejected, inserted, updated, skipped), and, on failure, the stage (`EXTRACT`, `TRANSFORM` or `LOAD`) and the error message. The audit uses its own database connection, so a FAILED row is still saved when the load rolls back. If the audit write itself fails, the pipeline keeps running.

---

## Project structure

```
Weather_ETL/
├── main.py              # Orchestrates extract -> transform -> load, with audit
├── extract.py           # API calls, retries, raw JSON output
├── transform.py         # Cleaning and data quality checks
├── load.py              # Staging + MERGE loading
├── audit.py             # Run history in dbo.AuditData
├── db.py                # Shared SQL Server connection
├── logging_config.py    # Logging setup, masks API keys and passwords
├── run_once.sh          # Scheduled-run wrapper with a lock to prevent overlap
├── requirements.txt     # Python dependencies
├── pytest.ini           # Test configuration
├── .env                 # Your settings and secrets (never commit this)
├── sql/                 # Database creation script and analysis queries
├── data/                # Raw JSON, transformed CSV, rejected records
├── logs/                # etl.log
└── tests/               # Unit tests (pytest)
```

---

## Setup

### Requirements
- Python 3.10 or newer
- SQL Server with [ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server)
- A free [OpenWeatherMap API key](https://openweathermap.org/api)

### 1. Install dependencies
```
python -m pip install -r requirements.txt
```

### 2. Create the database
Run the script in `sql/create_database.sql` in SQL Server Management Studio. It creates the `WeatherDB` database and these tables:

| Table | Purpose |
|---|---|
| `dbo.WeatherData` | Final weather observations, with constraints on valid ranges |
| `dbo.Stg_WeatherData` | Staging table, emptied at the start of every load |
| `dbo.AuditData` | One row per pipeline run |

If `WeatherData` already exists, run only the `Stg_WeatherData` and `AuditData` parts of the script.

### 3. Configure `.env`
Create a `.env` file in the project root:

```
API_KEY=your_openweathermap_key
BASE_URL=https://api.openweathermap.org/data/2.5/weather

DB_DRIVER=ODBC Driver 18 for SQL Server
DB_SERVER=localhost
DB_NAME=WeatherDB
DB_TRUSTED_CONNECTION=yes
DB_USERNAME=
DB_PASSWORD=
DB_ENCRYPT=yes
DB_TRUST_SERVER_CERTIFICATE=yes
```

- With `DB_TRUSTED_CONNECTION=yes` (Windows authentication), username and password are not needed.
- Set it to `no` and fill in `DB_USERNAME` and `DB_PASSWORD` to use SQL Server login.
- `BASE_URL` is optional and defaults to the URL above.

---

## Running

### Run once
```
python main.py
```

### Run on a schedule
`run_once.sh` runs `main.py` once, logs the result, and uses a lock folder (`.weather_etl.lock`) so a new run is skipped if the previous one is still going. Point Windows Task Scheduler (or cron) at it to run hourly. Run it with Git Bash on Windows.

### Check the results
```sql
-- Run history
SELECT * FROM dbo.AuditData ORDER BY StartTime DESC;

-- Latest observation per city
SELECT * FROM dbo.vw_LatestObservationofCity;
```

On a second run with the same data you should see `Inserted = 0` and `Skipped = 5`. That confirms the load is idempotent.

---

## Analysis queries

`sql/analysis_queries.sql` contains:
- A view, `vw_LatestObservationofCity`, with the latest observation per city
- The city with the highest temperature, based on the latest observations
- Average, minimum and maximum temperature per city
- Total observations per city
- A duplicate check on `CityID` + `ObservationDateTime`

Temperatures are stored in **Kelvin**, as returned by the API.

---

## Testing

```
python -m pip install pytest
python -m pytest -v
```

The tests need no database, API key or internet connection. The database and API are replaced with fakes, so the tests check the pipeline logic:

| File | Covers |
|---|---|
| `test_extract.py` | Retries, `Retry-After`, permanent errors, bad JSON, file output |
| `test_transform.py` | Column mapping, calculations, each quality rule |
| `test_load.py` | Staging then MERGE order, commit and rollback, inserted/updated/skipped counts |
| `test_audit.py` | Audit row start and finish, failure details, audit errors never stopping the pipeline |

The tests do not run the MERGE on a real SQL Server. After setup, do one real run and check `dbo.AuditData` and `dbo.WeatherData`.

---

## Logging and security

- Logs go to `logs/etl.log` and to the console, in the format `timestamp | level | message`.
- API keys and database passwords are masked as `***` in every log line, including error tracebacks.
- The `urllib3` logger is set to WARNING so request URLs (which contain the API key) are not logged.
- Keep `.env` out of version control.

## Troubleshooting

| Problem | Fix |
|---|---|
| `'pytest' is not recognized` | Use `python -m pytest` |
| `FileNotFoundError: logs/etl.log` | The `logs/` folder is missing. Create it, or make `setup_logging` create it with `os.makedirs` |
| `Data source name not found` / driver error | Install ODBC Driver 18, or set `DB_DRIVER` to the driver you have |
| Pipeline stops with `HTTP 401` | The API key is wrong or not yet active |
| Run stays `RUNNING` in `AuditData` | The process was killed before it could finish. Check `logs/etl.log` |

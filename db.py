import os
import logging
import pyodbc
from dotenv import load_dotenv

# Load database configuration
load_dotenv()


def get_db_connection():
    """Open a SQL Server connection (autocommit off). Shared by load.py and audit.py."""

    try:
        driver = os.getenv('DB_DRIVER', 'ODBC Driver 18 for SQL Server')
        server = os.getenv('DB_SERVER')
        database = os.getenv('DB_NAME')
        trusted = os.getenv('DB_TRUSTED_CONNECTION', 'yes').lower()

        connection_string = (
            f"DRIVER={{{driver}}};"
            f"SERVER={server};"
            f"DATABASE={database};"
        )

        if trusted == 'yes':
            connection_string += "Trusted_Connection=yes;"
        else:
            connection_string += (
                f"UID={os.getenv('DB_USERNAME')};"
                f"PWD={os.getenv('DB_PASSWORD')};"
            )

        connection_string += (
            f"Encrypt={os.getenv('DB_ENCRYPT', 'yes')};"
            f"TrustServerCertificate="
            f"{os.getenv('DB_TRUST_SERVER_CERTIFICATE', 'yes')};"
        )

        connection = pyodbc.connect(
            connection_string,
            timeout=10,
            autocommit=False
        )

        logging.info("Successfully connected to WeatherDB")

        return connection

    except pyodbc.Error:
        logging.exception("Database connection failed")
        raise

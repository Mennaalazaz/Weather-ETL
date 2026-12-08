import requests
import time
import logging
import os
import json
from dotenv import load_dotenv

# Load configuration
load_dotenv()

weather_data = {}

MAX_RETRIES = 3
TIMEOUT = 10
MAX_RETRY_AFTER = 60

# HTTP status codes
PERMANENT_ERRORS = [400, 401, 403, 404]
RETRYABLE_ERRORS = [429, 500, 502, 503, 504]


def _fetch_weather_data(city):
    """
    Fetch weather data for a given city from the OpenWeatherMap API.
    Implements retry logic for transient errors and respects the Retry-After header for rate limiting.
    save the data in a global dictionary `weather_data`.
    """
    delays = [2, 4, 8]

    BASE_URL = os.getenv('BASE_URL', 'https://api.openweathermap.org/data/2.5/weather')
    API_KEY = os.getenv('API_KEY')

    for attempt in range(MAX_RETRIES + 1):

        try:
            params = {'q': f'{city},EG', 'appid': API_KEY}

            logging.info(
                f"API request for {city} "
                f"(attempt {attempt + 1}/{MAX_RETRIES + 1})"
            )

            response = requests.get(
                BASE_URL,
                params=params,
                timeout=TIMEOUT
            )

            # Successful request
            if response.status_code == 200:
                try:
                    data = response.json()
                except requests.exceptions.JSONDecodeError:
                    logging.error(
                        f"API request failed for {city}: "
                        f"HTTP 200 but invalid JSON response"
                    )
                    return False

                weather_data[city] = data
                logging.info(
                    f"API request succeeded for {city}: "
                    f"HTTP {response.status_code}"
                )
                return True

            # Permanent errors: stop the pipeline
            if response.status_code in PERMANENT_ERRORS:
                logging.critical(
                    f"API request failed for {city}: "
                    f"HTTP {response.status_code} (permanent error, not retrying)"
                )
                raise SystemExit(
                    f"Pipeline stopped due to HTTP {response.status_code}"
                )

            # Retryable HTTP errors
            if response.status_code in RETRYABLE_ERRORS:

                if attempt == MAX_RETRIES:
                    logging.error(
                        f"API request failed for {city}: "
                        f"HTTP {response.status_code}, "
                        f"retries exhausted after {MAX_RETRIES} retries"
                    )
                    return False

                # Respect Retry-After for HTTP 429
                if response.status_code == 429:
                    retry_after = response.headers.get('Retry-After')

                    if retry_after:
                        try:
                            wait_time = min(
                                max(float(retry_after), 0),
                                MAX_RETRY_AFTER
                            )
                        except ValueError:
                            wait_time = delays[attempt]
                    else:
                        wait_time = delays[attempt]
                else:
                    wait_time = delays[attempt]

                logging.warning(
                    f"API request failed for {city}: "
                    f"HTTP {response.status_code}. "
                    f"Retry {attempt + 1}/{MAX_RETRIES} in {wait_time} seconds"
                )

                time.sleep(wait_time)
                continue

            # Other unexpected status codes
            logging.error(
                f"API request failed for {city}: "
                f"unexpected HTTP {response.status_code}"
            )
            return False

        # Connection errors and timeouts
        except (
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout
        ) as error:

            if attempt == MAX_RETRIES:
                logging.error(
                    f"API request failed for {city}: network retries "
                    f"exhausted after {MAX_RETRIES} retries "
                    f"({type(error).__name__})"
                )
                return False

            wait_time = delays[attempt]

            logging.warning(
                f"API request failed for {city}: "
                f"{type(error).__name__}. "
                f"Retry {attempt + 1}/{MAX_RETRIES} in {wait_time} seconds"
            )

            time.sleep(wait_time)

        # Unexpected request exceptions
        except requests.exceptions.RequestException as error:
            logging.error(
                f"API request failed for {city}: "
                f"unexpected {type(error).__name__}"
            )
            return False


def fetch_all_weather_data(cities):
    """
    Fetch weather data for a list of cities.
    Returns the number of cities successfully extracted.
    """
    failed_cities = []

    for city in cities:
        if not _fetch_weather_data(city):
            failed_cities.append(city)

    if failed_cities:
        logging.warning(f"Failed to extract: {', '.join(failed_cities)}")

    # Save weather data to JSON file
    if weather_data:
        with open('data/raw_weather_data.json', 'w', encoding='utf-8') as json_file:
            json.dump(weather_data, json_file, indent=4, ensure_ascii=False)

        logging.info("Weather data successfully saved to raw_weather_data.json")
    else:
        raise RuntimeError("No weather data available. JSON file was not created.")

    return len(weather_data)
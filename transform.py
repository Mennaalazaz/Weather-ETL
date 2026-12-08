import pandas as pd
import json
import os
import logging

file_path = 'data/raw_weather_data.json'

def Read_weather_data(file_path):
    """
    Read weather data from a JSON file and return it as a dictionary.
    """

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"{file_path} not found!")

    with open(file_path, 'r', encoding='utf-8') as json_file:
        weather_data = json.load(json_file)

    return weather_data

def transform(weather_data):
    """
    Transform the weather data json into a DataFrame with the required structure.
    """
    # Create an empty DataFrame
    df = pd.DataFrame(columns=[
        'CityID', 'CityName', 'CountryCode', 'Latitude', 'Longitude',
        'Temperature', 'FeelsLike', 'MinTemperature', 'MaxTemperature',
        'Humidity', 'Pressure', 'WindSpeed', 'Cloudiness',
        'WeatherCondition', 'WeatherDescription', 'ObservationDateTime'
    ])

    # Extract weather information
    rows = []

    for city, data in weather_data.items():

        row = {
            'CityID': data.get('id'),
            'CityName': data.get('name'),
            'CountryCode': data.get('sys', {}).get('country'),
            'Latitude': data.get('coord', {}).get('lat'),
            'Longitude': data.get('coord', {}).get('lon'),
            'Temperature': data.get('main', {}).get('temp'),
            'FeelsLike': data.get('main', {}).get('feels_like'),
            'MinTemperature': data.get('main', {}).get('temp_min'),
            'MaxTemperature': data.get('main', {}).get('temp_max'),
            'Humidity': data.get('main', {}).get('humidity'),
            'Pressure': data.get('main', {}).get('pressure'),
            'WindSpeed': data.get('wind', {}).get('speed'),
            'Cloudiness': data.get('clouds', {}).get('all'),
            'WeatherCondition': data.get('weather', [{}])[0].get('main'),
            'WeatherDescription': data.get('weather', [{}])[0].get('description'),
            'ObservationDateTime': data.get('dt')
        }

        rows.append(row)

    # Create DataFrame
    df = pd.DataFrame(rows)

    # Cleaning the DataFrame by stripping whitespace, and converting numeric columns to appropriate types
    text_col = ['CityName', 'CountryCode', 'WeatherCondition', 'WeatherDescription']
    for col in text_col:
        df[col] = df[col].astype(str).str.strip()

    numeric_col = ['CityID','Latitude', 'Longitude', 'Temperature', 'FeelsLike', 'MinTemperature', 'MaxTemperature', 'Humidity', 'Pressure', 'WindSpeed', 'Cloudiness']
    for col in numeric_col:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    # Transform the ObservationDateTime column to a human-readable format
    df['ObservationDateTime'] = pd.to_datetime(df['ObservationDateTime'], unit='s', errors='coerce')

    # Add TemperatureDifference = Temperature − FeelsLike.
    df['TemperatureDifference'] = df['Temperature'] - df['FeelsLike']

    # Remove duplicates within the DataFrame using CityID and ObservationDateTime. 
    df.drop_duplicates(subset=['CityID', 'ObservationDateTime'], inplace=True)

    return df

def quality_checks(df):
    """
    Perform quality checks on the DataFrame and return two DataFrames:
    1. transformed_weather_data: Records that passed all quality checks.
    2. rejected_records: Records that failed any quality check, along with the reason for rejection.
    """

    df = df.copy()

    # Store validation results for each record
    errors = [[] for _ in range(len(df))]

    # 1. CityID must be non-null
    for i, value in enumerate(df['CityID']):
        if pd.isna(value):
            errors[i].append("CityID contains null value")

    # 2. CityName must not be null or empty
    for i, value in enumerate(df['CityName']):
        if pd.isna(value) or str(value).strip() == '':
            errors[i].append("CityName contains null or empty value")

    # 3. CountryCode must be EG
    for i, value in enumerate(df['CountryCode']):
        if value != 'EG':
            errors[i].append("CountryCode is not EG")

    # 4. Temperature must be numeric and non-null
    for i, value in enumerate(df['Temperature']):
        if pd.isna(value) or not isinstance(value, (int, float)):
            errors[i].append("Temperature is null or non-numeric")

    # 5. Humidity must be between 0 and 100
    for i, value in enumerate(df['Humidity']):
        if pd.isna(value) or not 0 <= value <= 100:
            errors[i].append("Humidity is outside 0-100 or null")

    # 6. Cloudiness must be between 0 and 100
    for i, value in enumerate(df['Cloudiness']):
        if pd.isna(value) or not 0 <= value <= 100:
            errors[i].append("Cloudiness is outside 0-100 or null")

    # 7. WindSpeed must be >= 0
    for i, value in enumerate(df['WindSpeed']):
        if pd.isna(value) or value < 0:
            errors[i].append("WindSpeed is negative or null")

    # 8. Latitude must be between -90 and 90
    for i, value in enumerate(df['Latitude']):
        if pd.isna(value) or not -90 <= value <= 90:
            errors[i].append("Latitude is outside valid range or null")

    # 9. Longitude must be between -180 and 180
    for i, value in enumerate(df['Longitude']):
        if pd.isna(value) or not -180 <= value <= 180:
            errors[i].append("Longitude is outside valid range or null")

    # 10. ObservationDateTime must be a valid datetime
    df['ObservationDateTime'] = pd.to_datetime(
        df['ObservationDateTime'], errors='coerce'
    )

    for i, value in enumerate(df['ObservationDateTime']):
        if pd.isna(value):
            errors[i].append("ObservationDateTime is invalid or null")

    # Identify rejected and valid records
    df['ValidationErrors'] = [
        "; ".join(row_errors) for row_errors in errors
    ]

    rejected_records = df[df['ValidationErrors'] != ''].copy()
    transformed_weather_data = df[df['ValidationErrors'] == ''].copy()

    # Save both datasets
    rejected_records.to_csv(
        'data/rejected_records.csv', index=False
    )

    transformed_weather_data.drop(
        columns=['ValidationErrors']
    ).to_csv(
        'data/transformed_weather_data.csv', index=False
    )

    for _, bad_row in rejected_records.iterrows():
        logging.warning(
            f"Rejected record CityID={bad_row['CityID']}, "
            f"CityName={bad_row['CityName']}: {bad_row['ValidationErrors']}"
        )

    logging.info(f"Transformed records: {len(df)}")
    logging.info(f"Valid records: {len(transformed_weather_data)}")
    logging.info(f"Rejected records: {len(rejected_records)}")

    return transformed_weather_data, rejected_records
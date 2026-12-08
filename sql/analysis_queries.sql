-- Retrieve the latest weather observation for each city.
CREATE VIEW dbo.vw_LatestObservationofCity
AS
    WITH CTE AS (
    SELECT * , ROW_NUMBER() OVER (PARTITION BY CityID ORDER BY [ObservationDateTime] DESC)  AS RowNumber
    FROM [dbo].[WeatherData]
    )

    SELECT 
	      [WeatherID]
          ,[CityID]
          ,[CityName]
          ,[CountryCode]
          ,[Latitude]
          ,[Longitude]
          ,[Temperature]
          ,[FeelsLike]
          ,[MinTemperature]
          ,[MaxTemperature]
          ,[TemperatureDifference]
          ,[Humidity]
          ,[Pressure]
          ,[WindSpeed]
          ,[Cloudiness]
          ,[WeatherCondition]
          ,[WeatherDescription]
          ,[ObservationDateTime]
          ,[LoadDateTime]
    FROM CTE
    WHERE RowNumber=1;

SELECT *
FROM dbo.vw_LatestObservationofCity
ORDER BY WeatherID;

-- Find the city with the highest temperature based on the latest observation of each city.
SELECT * 
FROM dbo.vw_LatestObservationofCity
WHERE Temperature = (SELECT MAX(Temperature) FROM dbo.vw_LatestObservationofCity);

-- Calculate the average, minimum, and maximum recorded temperature for each city.
SELECT [CityName] ,
        AVG(Temperature) AS AvgTemp,
        MIN(Temperature) AS MinTemp,
        MAX(Temperature) AS MaxTemp
FROM [dbo].[WeatherData]
GROUP BY [CityName];

-- Calculate the total number of weather observations for each city
SELECT [CityName] ,
        COUNT(*) AS TotalNumber
FROM [dbo].[WeatherData]
GROUP BY [CityName];

-- Identify duplicate records based on CityID and ObservationDateTime, if any exist
WITH CTE AS (
    SELECT [CityID],[ObservationDateTime],
            COUNT(*) AS Duplicates
    FROM [dbo].[WeatherData]
    GROUP BY [CityID],[ObservationDateTime]
)
SELECT * 
FROM CTE
WHERE Duplicates>1;
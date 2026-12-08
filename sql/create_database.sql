IF DB_ID('WeatherDB') IS NULL
BEGIN
    CREATE DATABASE WeatherDB;
END;
GO

USE WeatherDB;
GO

CREATE TABLE dbo.WeatherData
(
    WeatherID BIGINT IDENTITY(1,1) NOT NULL,
    CityID INT NOT NULL,
    CityName NVARCHAR(100) NOT NULL,
    CountryCode CHAR(2) NOT NULL,
    Latitude DECIMAL(9,6) NOT NULL,
    Longitude DECIMAL(9,6) NOT NULL,
    Temperature DECIMAL(8,2) NOT NULL,
    FeelsLike DECIMAL(8,2) NULL,
    MinTemperature DECIMAL(8,2) NULL,
    MaxTemperature DECIMAL(8,2) NULL,
    TemperatureDifference DECIMAL(8,2) NULL,
    Humidity INT NOT NULL,
    Pressure INT NULL,
    WindSpeed DECIMAL(8,2) NOT NULL,
    Cloudiness INT NOT NULL,
    WeatherCondition NVARCHAR(100) NULL,
    WeatherDescription NVARCHAR(255) NULL,
    ObservationDateTime DATETIME2 NOT NULL,
    LoadDateTime DATETIME2 NOT NULL CONSTRAINT DF_WeatherData_LoadDateTime DEFAULT SYSDATETIME(),

    -- Primary key
    CONSTRAINT PK_WeatherData PRIMARY KEY (WeatherID),

    -- Unique Constraint
    CONSTRAINT UQ_City_Observation
        UNIQUE (CityID, ObservationDateTime),

    -- Check Constraint
    CONSTRAINT CK_WeatherData_Humidity
        CHECK (Humidity BETWEEN 0 AND 100),

    CONSTRAINT CK_WeatherData_Cloudiness
        CHECK (Cloudiness BETWEEN 0 AND 100),

    CONSTRAINT CK_WeatherData_WindSpeed
        CHECK (WindSpeed >= 0),

    CONSTRAINT CK_WeatherData_CountryCode
        CHECK (CountryCode = 'EG'),

    CONSTRAINT CK_WeatherData_Latitude
        CHECK (Latitude BETWEEN -90 AND 90),

    CONSTRAINT CK_WeatherData_Longitude
        CHECK (Longitude BETWEEN -180 AND 180)
);
GO



-- =====================================================================
-- Staging table: raw batch lands here first, then MERGE moves it into
-- dbo.WeatherData. Truncated at the start of every load.
-- =====================================================================
CREATE TABLE dbo.Stg_WeatherData
(
    CityID INT NOT NULL,
    CityName NVARCHAR(100) NOT NULL,
    CountryCode CHAR(2) NOT NULL,
    Latitude DECIMAL(9,6) NOT NULL,
    Longitude DECIMAL(9,6) NOT NULL,
    Temperature DECIMAL(8,2) NOT NULL,
    FeelsLike DECIMAL(8,2) NULL,
    MinTemperature DECIMAL(8,2) NULL,
    MaxTemperature DECIMAL(8,2) NULL,
    TemperatureDifference DECIMAL(8,2) NULL,
    Humidity INT NOT NULL,
    Pressure INT NULL,
    WindSpeed DECIMAL(8,2) NOT NULL,
    Cloudiness INT NOT NULL,
    WeatherCondition NVARCHAR(100) NULL,
    WeatherDescription NVARCHAR(255) NULL,
    ObservationDateTime DATETIME2 NOT NULL,
    StagedDateTime DATETIME2 NOT NULL CONSTRAINT DF_Stg_WeatherData_StagedDateTime DEFAULT SYSDATETIME(),

    -- MERGE fails if the source has duplicate keys, so enforce uniqueness here
    CONSTRAINT UQ_Stg_City_Observation UNIQUE (CityID, ObservationDateTime)
);
GO

-- =====================================================================
-- Audit table: one row per ETL run (execution history + record counts)
-- =====================================================================
CREATE TABLE dbo.AuditData
(
    AuditID BIGINT IDENTITY(1,1) NOT NULL,
    RunID UNIQUEIDENTIFIER NOT NULL,
    PipelineName NVARCHAR(100) NOT NULL,
    StartTime DATETIME2 NOT NULL,
    EndTime DATETIME2 NULL,
    DurationSeconds AS DATEDIFF(SECOND, StartTime, EndTime),
    Status NVARCHAR(20) NOT NULL,          -- RUNNING / SUCCESS / FAILED
    ExtractedRecords INT NULL,
    ValidRecords INT NULL,
    RejectedRecords INT NULL,
    InsertedRecords INT NULL,
    UpdatedRecords INT NULL,
    SkippedRecords INT NULL,
    FailedStage NVARCHAR(20) NULL,         -- EXTRACT / TRANSFORM / LOAD
    ErrorMessage NVARCHAR(MAX) NULL,

    CONSTRAINT PK_AuditData PRIMARY KEY (AuditID),
    CONSTRAINT UQ_AuditData_RunID UNIQUE (RunID),
    CONSTRAINT CK_AuditData_Status
        CHECK (Status IN ('RUNNING', 'SUCCESS', 'FAILED'))
);
GO
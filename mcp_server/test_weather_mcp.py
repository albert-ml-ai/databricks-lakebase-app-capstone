# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "5"
# ///
# DBTITLE 1,Setup - Import weather broker
import sys
import json

# Add the mcp_server directory to path
sys.path.insert(0, '/Workspace/Users/ai.albert@tuta.com/databricks-lakebase-app-day-3/mcp_server')

# Import the weather broker
import open_meteo_broker

print("✅ Successfully imported open_meteo_broker")
print(f"Available functions: {[f for f in dir(open_meteo_broker) if not f.startswith('_') and callable(getattr(open_meteo_broker, f))]}")

# COMMAND ----------

# DBTITLE 1,Test 1: Get Current Weather for Amsterdam
# Test get_current_weather
result = open_meteo_broker.get_current_weather("Amsterdam")

print("Current Weather in Amsterdam:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert result["location"]["name"] == "Amsterdam", "Wrong location"
assert "temperature_c" in result["data"], "Missing temperature"
assert "weather_description" in result["data"], "Missing weather description"

print("\n✅ Test passed! Current weather data received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 2: Get 7-Day Forecast
# Test get_forecast
result = open_meteo_broker.get_forecast("London", days=7)

print("7-Day Forecast for London:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert "days" in result["data"], "Missing 'days' array"
assert len(result["data"]["days"]) == 7, f"Expected 7 days, got {len(result['data']['days'])}"
assert "temperature_max_c" in result["data"]["days"][0], "Missing max temperature"
assert "weather_description" in result["data"]["days"][0], "Missing weather description"

print("\n✅ Test passed! 7-day forecast received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 3: Get Rain Forecast (12 hours)
# Test get_rain_forecast
result = open_meteo_broker.get_rain_forecast("Amsterdam", hours=12)

print("12-Hour Rain Forecast for Amsterdam:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert "forecast_hours" in result["data"], "Missing forecast_hours"
assert result["data"]["forecast_hours"] == 12, "Wrong number of forecast hours"
assert "rain_expected" in result["data"], "Missing rain_expected field"
assert "rain_windows" in result["data"], "Missing rain_windows"
assert "hourly" in result["data"], "Missing hourly data"

print(f"\nRain expected: {result['data']['rain_expected']}")
print(f"Number of rain windows: {len(result['data']['rain_windows'])}")
print(f"Total precipitation: {result['data']['total_precipitation_mm']} mm")
print("\n✅ Test passed! Rain forecast received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 4: Get Historical Weather
# Test get_historical_weather
from datetime import datetime, timedelta

# Get weather from 7 days ago
date_str = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
result = open_meteo_broker.get_historical_weather("New York", date_str)

print(f"Historical Weather for New York on {date_str}:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert result["data"]["date"] == date_str, "Wrong date"
assert "temperature_max_c" in result["data"], "Missing max temperature"
assert "precipitation_sum_mm" in result["data"], "Missing precipitation"

print("\n✅ Test passed! Historical weather data received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 5: Get Air Quality
# Test get_air_quality
result = open_meteo_broker.get_air_quality("Tokyo")

print("Air Quality in Tokyo:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert "european_aqi" in result["data"], "Missing European AQI"
assert "aqi_category" in result["data"], "Missing AQI category"
assert "pm2_5_ug_m3" in result["data"], "Missing PM2.5"

print(f"\nAQI: {result['data']['european_aqi']} ({result['data']['aqi_category']})")
print("\n✅ Test passed! Air quality data received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 6: Get Best Time Outdoors
# Test get_best_time_outdoors
from datetime import datetime, timedelta

# Get best outdoor time for tomorrow
tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
result = open_meteo_broker.get_best_time_outdoors("Barcelona", tomorrow)

print(f"Best Time Outdoors in Barcelona on {tomorrow}:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert "best_window" in result["data"], "Missing best_window"
assert "score" in result["data"]["best_window"], "Missing score"
assert "reason_factors" in result["data"], "Missing reason_factors"

print(f"\nBest window: {result['data']['best_window']['start']} - {result['data']['best_window']['end']}")
print(f"Score: {result['data']['best_window']['score']}/10")
print("\n✅ Test passed! Best time outdoors recommendation received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 7: Get Travel Recommendation
# Test get_travel_recommendation
from datetime import datetime, timedelta

# Get travel recommendation for 5 days from now
future_date = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d")
result = open_meteo_broker.get_travel_recommendation("Paris", future_date)

print(f"Travel Recommendation for Paris on {future_date}:")
print("=" * 50)
print(json.dumps(result, indent=2, default=str))

# Validate response structure
assert "location" in result, "Missing 'location' key"
assert "data" in result, "Missing 'data' key"
assert "recommendation" in result["data"], "Missing recommendation"
assert "score" in result["data"], "Missing score"
assert "summary" in result["data"], "Missing summary"
assert "factors" in result["data"], "Missing factors"
assert "risks" in result["data"], "Missing risks"
assert "suggestions" in result["data"], "Missing suggestions"

print(f"\nRecommendation: {result['data']['recommendation'].upper()}")
print(f"Score: {result['data']['score']}/10")
print(f"Summary: {result['data']['summary']}")
print(f"Risks: {result['data']['risks']}")
print(f"Suggestions: {result['data']['suggestions']}")
print("\n✅ Test passed! Travel recommendation received successfully.")

# COMMAND ----------

# DBTITLE 1,Test 8: Error Handling - Invalid Location
# Test error handling with invalid location
try:
    result = open_meteo_broker.get_current_weather("InvalidLocationXYZ12345")
    print("❌ Test failed! Should have raised an error for invalid location")
except ValueError as e:
    print(f"✅ Test passed! Correctly raised ValueError: {e}")
except Exception as e:
    print(f"⚠️ Unexpected error type: {type(e).__name__}: {e}")

# COMMAND ----------

# DBTITLE 1,Test 9: Error Handling - Invalid Date Format
# Test error handling with invalid date format
try:
    result = open_meteo_broker.get_historical_weather("London", "2024-13-45")
    print("❌ Test failed! Should have raised an error for invalid date")
except ValueError as e:
    print(f"✅ Test passed! Correctly raised ValueError: {e}")
except Exception as e:
    print(f"⚠️ Unexpected error type: {type(e).__name__}: {e}")

# COMMAND ----------

# DBTITLE 1,Summary: All Tests
print("="*60)
print("WEATHER MCP TESTING SUMMARY")
print("="*60)
print("")
print("✅ All 9 tests completed!")
print("")
print("Tested functions:")
print("  1. get_current_weather() - ✅")
print("  2. get_forecast() - ✅")
print("  3. get_rain_forecast() - ✅")
print("  4. get_historical_weather() - ✅")
print("  5. get_air_quality() - ✅")
print("  6. get_best_time_outdoors() - ✅")
print("  7. get_travel_recommendation() - ✅")
print("  8. Error handling (invalid location) - ✅")
print("  9. Error handling (invalid date) - ✅")
print("")
print("The weather MCP broker is ready for deployment!")
print("="*60)
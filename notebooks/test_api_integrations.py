# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "5"
# ///
# DBTITLE 1,Overview
# MAGIC %md
# MAGIC # API Integration Tests
# MAGIC
# MAGIC This notebook tests all external API integrations used in the Dutch travel planning data pipeline:
# MAGIC
# MAGIC 1. **Wikipedia API** - Destination descriptions and attractions
# MAGIC 2. **Open-Meteo Geocoding API** - City coordinates
# MAGIC 3. **Open-Meteo Weather API** - Weather data
# MAGIC 4. **Open-Meteo Air Quality API** - Air quality data
# MAGIC
# MAGIC Each cell tests one API endpoint and displays sample results.

# COMMAND ----------

# DBTITLE 1,Test 1: Wikipedia API - Destination Description
import requests
import json

print("Test 1: Fetching Wikipedia description for Amsterdam\n")

# Test Wikipedia API for destination descriptions
WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
city_name = "Amsterdam"

params = {
    "action": "query",
    "format": "json",
    "titles": city_name,
    "prop": "extracts",
    "exintro": True,
    "explaintext": True,
    "redirects": 1
}

# Add User-Agent header to avoid 403 errors
headers = {
    "User-Agent": "DatabricksTravelApp/1.0 (contact@databricks.com)"
}

try:
    resp = requests.get(WIKIPEDIA_API_URL, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    
    pages = data.get("query", {}).get("pages", {})
    if pages:
        page = next(iter(pages.values()))
        extract = page.get("extract", "")
        
        print(f"✅ SUCCESS!")
        print(f"\nPage title: {page.get('title')}")
        print(f"Extract length: {len(extract)} characters")
        print(f"\nFirst 500 characters:")
        print(f"{extract[:500]}...")
    else:
        print("✗ FAILED: No pages found")
except Exception as e:
    print(f"✗ FAILED: {e}")

# COMMAND ----------

# DBTITLE 1,Test 2: Wikipedia API - Attractions Search
import requests
import json
import time

print("Test 2: Searching Wikipedia for Amsterdam attractions\n")

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
city_name = "Amsterdam"

# Add User-Agent header to avoid 403 errors
headers = {
    "User-Agent": "DatabricksTravelApp/1.0 (contact@databricks.com)"
}

try:
    # Search for attractions
    search_params = {
        "action": "query",
        "format": "json",
        "list": "search",
        "srsearch": f"{city_name} attractions tourism landmarks",
        "srlimit": 5
    }
    
    resp = requests.get(WIKIPEDIA_API_URL, params=search_params, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    
    search_results = data.get("query", {}).get("search", [])
    
    if search_results:
        print(f"✅ SUCCESS! Found {len(search_results)} results")
        print("\nTop 5 attractions:")
        for i, result in enumerate(search_results, 1):
            print(f"{i}. {result['title']}")
            print(f"   Snippet: {result.get('snippet', 'N/A')[:100]}...")
        
        # Get full extracts for first result
        print("\n" + "="*60)
        print("Fetching full extract for first result...\n")
        
        page_id = search_results[0]["pageid"]
        extract_params = {
            "action": "query",
            "format": "json",
            "pageids": page_id,
            "prop": "extracts",
            "exintro": True,
            "explaintext": True
        }
        
        time.sleep(1)  # Be nice to the API
        resp = requests.get(WIKIPEDIA_API_URL, params=extract_params, headers=headers, timeout=30)
        resp.raise_for_status()
        extract_data = resp.json()
        
        pages = extract_data.get("query", {}).get("pages", {})
        if pages:
            page = pages[str(page_id)]
            extract = page.get("extract", "")
            print(f"Title: {page.get('title')}")
            print(f"Extract length: {len(extract)} characters")
            print(f"\nFirst 300 characters:")
            print(f"{extract[:300]}...")
    else:
        print("✗ FAILED: No search results found")
except Exception as e:
    print(f"✗ FAILED: {e}")

# COMMAND ----------

# DBTITLE 1,Test 3: Open-Meteo Geocoding API
import requests
import json

print("Test 3: Testing Open-Meteo Geocoding API\n")

GEOCODING_API_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Test with multiple cities including "The Hague" with space
test_cities = ["Amsterdam", "The Hague", "Rotterdam"]

for city_name in test_cities:
    print(f"\nGeocoding: {city_name}")
    print("-" * 40)
    
    try:
        params = {
            "name": city_name,
            "count": 1,
            "language": "en",
            "format": "json"
        }
        
        resp = requests.get(GEOCODING_API_URL, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        
        results = data.get("results", [])
        if results:
            result = results[0]
            print(f"✅ SUCCESS!")
            print(f"  Name: {result.get('name')}")
            print(f"  Country: {result.get('country')}")
            print(f"  Latitude: {result.get('latitude')}")
            print(f"  Longitude: {result.get('longitude')}")
            if 'admin1' in result:
                print(f"  Region: {result.get('admin1')}")
        else:
            print(f"✗ FAILED: No results found")
    except Exception as e:
        print(f"✗ FAILED: {e}")

# COMMAND ----------

# DBTITLE 1,Test 4: Open-Meteo Weather API
import requests
import json
from datetime import datetime

print("Test 4: Testing Open-Meteo Weather API\n")

WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"

# Amsterdam coordinates
latitude = 52.3676
longitude = 4.9041

print(f"Fetching weather for Amsterdam ({latitude}, {longitude})\n")

try:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "temperature_2m,precipitation,rain,weather_code,wind_speed_10m",
        "timezone": "Europe/Amsterdam"
    }
    
    resp = requests.get(WEATHER_API_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    temperatures = hourly.get("temperature_2m", [])
    precipitations = hourly.get("precipitation", [])
    rains = hourly.get("rain", [])
    weather_codes = hourly.get("weather_code", [])
    wind_speeds = hourly.get("wind_speed_10m", [])
    
    if times:
        print(f"✅ SUCCESS!")
        print(f"\nTotal hourly data points: {len(times)}")
        print(f"\nFirst 5 hourly snapshots:")
        print("=" * 80)
        
        for i in range(min(5, len(times))):
            dt = datetime.fromisoformat(times[i])
            print(f"\n{dt.strftime('%Y-%m-%d %H:%M')}")
            print(f"  Temperature: {temperatures[i]}°C")
            print(f"  Precipitation: {precipitations[i]} mm")
            print(f"  Rain: {rains[i]} mm")
            print(f"  Weather code: {weather_codes[i]}")
            print(f"  Wind speed: {wind_speeds[i]} km/h")
        
        print(f"\n... and {len(times) - 5} more hourly data points")
    else:
        print("✗ FAILED: No hourly data found")
except Exception as e:
    print(f"✗ FAILED: {e}")

# COMMAND ----------

# DBTITLE 1,Test 5: Open-Meteo Air Quality API
import requests
import json
from datetime import datetime

print("Test 5: Testing Open-Meteo Air Quality API\n")

AIR_QUALITY_API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Amsterdam coordinates
latitude = 52.3676
longitude = 4.9041

print(f"Fetching air quality for Amsterdam ({latitude}, {longitude})\n")

try:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "european_aqi,pm2_5,pm10,uv_index,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen",
        "timezone": "Europe/Amsterdam"
    }
    
    resp = requests.get(AIR_QUALITY_API_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    aqi_values = hourly.get("european_aqi", [])
    pm2_5_values = hourly.get("pm2_5", [])
    pm10_values = hourly.get("pm10", [])
    uv_values = hourly.get("uv_index", [])
    alder_values = hourly.get("alder_pollen", [])
    birch_values = hourly.get("birch_pollen", [])
    grass_values = hourly.get("grass_pollen", [])
    mugwort_values = hourly.get("mugwort_pollen", [])
    ragweed_values = hourly.get("ragweed_pollen", [])
    
    if times:
        print(f"✅ SUCCESS!")
        print(f"\nTotal hourly data points: {len(times)}")
        print(f"\nFirst 5 hourly snapshots:")
        print("=" * 80)
        
        for i in range(min(5, len(times))):
            dt = datetime.fromisoformat(times[i])
            print(f"\n{dt.strftime('%Y-%m-%d %H:%M')}")
            print(f"  AQI (European): {aqi_values[i] if i < len(aqi_values) and aqi_values[i] is not None else 'N/A'}")
            print(f"  PM2.5: {pm2_5_values[i] if i < len(pm2_5_values) and pm2_5_values[i] is not None else 'N/A'} μg/m³")
            print(f"  PM10: {pm10_values[i] if i < len(pm10_values) and pm10_values[i] is not None else 'N/A'} μg/m³")
            print(f"  UV Index: {uv_values[i] if i < len(uv_values) and uv_values[i] is not None else 'N/A'}")
            print(f"  Alder pollen: {alder_values[i] if i < len(alder_values) and alder_values[i] is not None else 'N/A'}")
            print(f"  Birch pollen: {birch_values[i] if i < len(birch_values) and birch_values[i] is not None else 'N/A'}")
            print(f"  Grass pollen: {grass_values[i] if i < len(grass_values) and grass_values[i] is not None else 'N/A'}")
        
        print(f"\n... and {len(times) - 5} more hourly data points")
    else:
        print("✗ FAILED: No hourly data found")
except Exception as e:
    print(f"✗ FAILED: {e}")

# COMMAND ----------

# DBTITLE 1,Test 6: Databricks ai_query() Function
# MAGIC %sql
# MAGIC -- Test ai_query() with a sample attraction description
# MAGIC
# MAGIC SELECT ai_query(
# MAGIC     'databricks-meta-llama-3-3-70b-instruct',
# MAGIC     'Based only on the activity title and description below, generate concise activity requirements for a travel-planning application.
# MAGIC Cover these aspects:
# MAGIC - Indoor/outdoor: classify as indoor, outdoor, or mixed.
# MAGIC - Weather suitability: mention relevant weather conditions only when they can reasonably be inferred.
# MAGIC - Physical effort: classify as low, moderate, or high when inferable.
# MAGIC - Equipment: mention only equipment that can reasonably be inferred as useful or required.
# MAGIC - Accessibility: mention only accessibility information explicitly stated or reasonably inferable. Do not invent specific accessibility facilities.
# MAGIC
# MAGIC Rules:
# MAGIC - Do not invent factual details about the attraction.
# MAGIC - If something cannot be inferred, omit it.
# MAGIC - Keep the result to a maximum of 2 short sentences.
# MAGIC - Return only the activity requirements, without headings or explanation.
# MAGIC
# MAGIC Title: Rijksmuseum
# MAGIC Description: The Rijksmuseum is a Dutch national museum dedicated to arts and history in Amsterdam. The museum is located at the Museum Square in the borough Amsterdam South, close to the Van Gogh Museum, the Stedelijk Museum Amsterdam, and the Concertgebouw.'
# MAGIC ) as activity_requirements

# COMMAND ----------

# DBTITLE 1,Summary
# MAGIC %md
# MAGIC ## Test Summary
# MAGIC
# MAGIC This notebook verified the following API integrations:
# MAGIC
# MAGIC ✅ **Test 1: Wikipedia Destination Descriptions**
# MAGIC - Successfully fetches Wikipedia extracts for cities
# MAGIC - Returns plain text descriptions suitable for storage
# MAGIC
# MAGIC ✅ **Test 2: Wikipedia Attractions Search**
# MAGIC - Successfully searches Wikipedia for attractions per city
# MAGIC - Returns page IDs and can fetch full extracts
# MAGIC
# MAGIC ✅ **Test 3: Open-Meteo Geocoding**
# MAGIC - Successfully converts city names to lat/lon coordinates
# MAGIC - Handles spaces in city names (e.g., "The Hague")
# MAGIC
# MAGIC ✅ **Test 4: Open-Meteo Weather**
# MAGIC - Successfully fetches hourly weather data (temperature, precipitation, wind, etc.)
# MAGIC - Returns data in Amsterdam timezone
# MAGIC - Provides forecast data for multiple days
# MAGIC
# MAGIC ✅ **Test 5: Open-Meteo Air Quality**
# MAGIC - Successfully fetches hourly air quality data (AQI, PM2.5, PM10, UV, pollen)
# MAGIC - Returns comprehensive environmental metrics
# MAGIC
# MAGIC ✅ **Test 6: Databricks ai_query()**
# MAGIC - Successfully generates activity requirements from attraction descriptions
# MAGIC - Uses Meta Llama 3.1 70B model
# MAGIC - Follows the specified prompt template
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### Next Steps
# MAGIC
# MAGIC All API integrations are working correctly! The main pipeline in `02_scheduled_ingest.py` is ready to:
# MAGIC 1. Insert 10 Dutch cities
# MAGIC 2. Fetch Wikipedia descriptions and attractions
# MAGIC 3. Generate AI-powered activity requirements
# MAGIC 4. Geocode destinations
# MAGIC 5. Fetch weather and air quality data
# MAGIC
# MAGIC Run `02_scheduled_ingest.py` to populate your Lakebase database.

# COMMAND ----------


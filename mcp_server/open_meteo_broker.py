"""
Open-Meteo weather API broker for the weather MCP server.

This module provides weather data access functions using the Open-Meteo API
(https://open-meteo.com/). All functions accept human-readable location names
and return JSON-serializable dictionaries.

No API key is required for Open-Meteo.
"""

import json
import urllib.request
import urllib.parse
from datetime import datetime, timedelta
from typing import Optional


# WMO Weather interpretation codes
WMO_WEATHER_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    56: "light freezing drizzle",
    57: "dense freezing drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "heavy freezing rain",
    71: "slight snow fall",
    73: "moderate snow fall",
    75: "heavy snow fall",
    77: "snow grains",
    80: "slight rain showers",
    81: "moderate rain showers",
    82: "violent rain showers",
    85: "slight snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with slight hail",
    99: "thunderstorm with heavy hail",
}


def _get_aqi_category(aqi: float) -> str:
    """Convert European AQI value to category."""
    if aqi <= 20:
        return "good"
    elif aqi <= 40:
        return "fair"
    elif aqi <= 60:
        return "moderate"
    elif aqi <= 80:
        return "poor"
    elif aqi <= 100:
        return "very poor"
    else:
        return "extremely poor"


def _http_get(url: str, timeout: int = 10) -> dict:
    """Make an HTTP GET request and return JSON response."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ValueError(f"HTTP {e.code}: {e.reason}") from e
    except urllib.error.URLError as e:
        raise ValueError(f"Request failed: {e.reason}") from e
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON response: {e}") from e


def geocode_location(location: str) -> dict:
    """
    Geocode a human-readable location name to coordinates using Open-Meteo's
    geocoding API.
    
    Returns a location dict with name, country, latitude, longitude, timezone.
    Raises ValueError if location is not found.
    """
    params = urllib.parse.urlencode({
        "name": location.strip(),
        "count": 1,
        "language": "en",
        "format": "json",
    })
    url = f"https://geocoding-api.open-meteo.com/v1/search?{params}"
    
    data = _http_get(url)
    results = data.get("results", [])
    
    if not results:
        raise ValueError(f"Location not found: {location}")
    
    result = results[0]
    return {
        "name": result.get("name"),
        "country": result.get("country"),
        "latitude": result.get("latitude"),
        "longitude": result.get("longitude"),
        "timezone": result.get("timezone"),
    }


def get_current_weather(location: str) -> dict:
    """
    Get current weather conditions for a location.
    
    Args:
        location: Human-readable location name (e.g., "Amsterdam")
    
    Returns:
        Dict with location info and current weather data
    """
    loc = geocode_location(location)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m",
        "timezone": "auto",
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    
    data = _http_get(url)
    current = data.get("current", {})
    weather_code = current.get("weather_code")
    
    return {
        "location": loc,
        "data": {
            "observed_at": current.get("time"),
            "temperature_c": current.get("temperature_2m"),
            "apparent_temperature_c": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "precipitation_mm": current.get("precipitation"),
            "weather_code": weather_code,
            "weather_description": WMO_WEATHER_CODES.get(weather_code, "unknown"),
            "wind_speed_kmh": current.get("wind_speed_10m"),
            "wind_gusts_kmh": current.get("wind_gusts_10m"),
            "wind_direction_deg": current.get("wind_direction_10m"),
        },
    }


def get_forecast(location: str, days: int = 7) -> dict:
    """
    Get daily weather forecast for a location.
    
    Args:
        location: Human-readable location name
        days: Number of forecast days (1-16, default 7)
    
    Returns:
        Dict with location info and daily forecast data
    """
    if not (1 <= days <= 16):
        raise ValueError("days must be between 1 and 16")
    
    loc = geocode_location(location)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,weather_code,wind_speed_10m_max,sunrise,sunset",
        "timezone": "auto",
        "forecast_days": days,
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    
    data = _http_get(url)
    daily = data.get("daily", {})
    
    forecast_days = []
    time_list = daily.get("time", [])
    for i in range(len(time_list)):
        weather_code = daily.get("weather_code", [])[i] if i < len(daily.get("weather_code", [])) else None
        forecast_days.append({
            "date": time_list[i],
            "temperature_max_c": daily.get("temperature_2m_max", [])[i] if i < len(daily.get("temperature_2m_max", [])) else None,
            "temperature_min_c": daily.get("temperature_2m_min", [])[i] if i < len(daily.get("temperature_2m_min", [])) else None,
            "precipitation_probability_max_pct": daily.get("precipitation_probability_max", [])[i] if i < len(daily.get("precipitation_probability_max", [])) else None,
            "precipitation_sum_mm": daily.get("precipitation_sum", [])[i] if i < len(daily.get("precipitation_sum", [])) else None,
            "weather_code": weather_code,
            "weather_description": WMO_WEATHER_CODES.get(weather_code, "unknown") if weather_code is not None else None,
            "wind_speed_max_kmh": daily.get("wind_speed_10m_max", [])[i] if i < len(daily.get("wind_speed_10m_max", [])) else None,
            "sunrise": daily.get("sunrise", [])[i] if i < len(daily.get("sunrise", [])) else None,
            "sunset": daily.get("sunset", [])[i] if i < len(daily.get("sunset", [])) else None,
        })
    
    return {
        "location": loc,
        "data": {
            "days": forecast_days,
        },
    }


def get_historical_weather(location: str, date: str) -> dict:
    """
    Get historical weather data for a specific date.
    
    Args:
        location: Human-readable location name
        date: Date in YYYY-MM-DD format
    
    Returns:
        Dict with location info and historical weather data
    """
    # Validate date format
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"Invalid date format: {date}. Expected YYYY-MM-DD")
    
    loc = geocode_location(location)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "start_date": date,
        "end_date": date,
        "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum,rain_sum,snowfall_sum,wind_speed_10m_max",
        "timezone": "auto",
    })
    url = f"https://archive-api.open-meteo.com/v1/archive?{params}"
    
    data = _http_get(url)
    daily = data.get("daily", {})
    
    # Get first (and only) day's data
    return {
        "location": loc,
        "data": {
            "date": date,
            "temperature_max_c": daily.get("temperature_2m_max", [None])[0],
            "temperature_min_c": daily.get("temperature_2m_min", [None])[0],
            "mean_temperature_c": daily.get("temperature_2m_mean", [None])[0],
            "precipitation_sum_mm": daily.get("precipitation_sum", [None])[0],
            "rain_sum_mm": daily.get("rain_sum", [None])[0],
            "snowfall_sum_cm": daily.get("snowfall_sum", [None])[0],
            "wind_speed_max_kmh": daily.get("wind_speed_10m_max", [None])[0],
        },
    }


def get_rain_forecast(location: str, hours: int = 12) -> dict:
    """
    Get detailed rain forecast for the next N hours.
    
    Args:
        location: Human-readable location name
        hours: Number of hours to forecast (1-168, default 12)
    
    Returns:
        Dict with location info, rain windows, and hourly precipitation data
    """
    if not (1 <= hours <= 168):
        raise ValueError("hours must be between 1 and 168")
    
    loc = geocode_location(location)
    
    # Calculate forecast_days needed to cover hours
    forecast_days = max(1, (hours + 23) // 24)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "hourly": "precipitation_probability,precipitation,rain,showers",
        "timezone": "auto",
        "forecast_days": forecast_days,
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    
    data = _http_get(url)
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])[:hours]
    
    # Build hourly data
    hourly_data = []
    rain_windows = []
    current_window = None
    max_prob = 0
    total_precip = 0.0
    
    for i in range(len(times)):
        precip_prob = hourly.get("precipitation_probability", [])[i] if i < len(hourly.get("precipitation_probability", [])) else 0
        precip = hourly.get("precipitation", [])[i] if i < len(hourly.get("precipitation", [])) else 0
        
        if precip_prob is None:
            precip_prob = 0
        if precip is None:
            precip = 0
        
        max_prob = max(max_prob, precip_prob)
        total_precip += precip
        
        hourly_data.append({
            "time": times[i],
            "precipitation_probability_pct": precip_prob,
            "precipitation_mm": precip,
        })
        
        # Treat as rainy if precipitation > 0 or probability >= 30%
        is_rainy = precip > 0 or precip_prob >= 30
        
        if is_rainy:
            if current_window is None:
                current_window = {
                    "start": times[i],
                    "end": times[i],
                    "max_probability_pct": precip_prob,
                    "expected_precipitation_mm": precip,
                }
            else:
                current_window["end"] = times[i]
                current_window["max_probability_pct"] = max(current_window["max_probability_pct"], precip_prob)
                current_window["expected_precipitation_mm"] += precip
        else:
            if current_window is not None:
                current_window["expected_precipitation_mm"] = round(current_window["expected_precipitation_mm"], 2)
                rain_windows.append(current_window)
                current_window = None
    
    # Close any open window
    if current_window is not None:
        current_window["expected_precipitation_mm"] = round(current_window["expected_precipitation_mm"], 2)
        rain_windows.append(current_window)
    
    return {
        "location": loc,
        "data": {
            "forecast_hours": hours,
            "rain_expected": len(rain_windows) > 0,
            "max_precipitation_probability_pct": max_prob,
            "total_precipitation_mm": round(total_precip, 2),
            "rain_windows": rain_windows,
            "hourly": hourly_data,
        },
    }


def get_air_quality(location: str) -> dict:
    """
    Get current air quality data for a location.
    
    Args:
        location: Human-readable location name
    
    Returns:
        Dict with location info and air quality data
    """
    loc = geocode_location(location)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "current": "european_aqi,pm2_5,pm10,nitrogen_dioxide,ozone",
        "timezone": "auto",
    })
    url = f"https://air-quality-api.open-meteo.com/v1/air-quality?{params}"
    
    data = _http_get(url)
    current = data.get("current", {})
    
    aqi = current.get("european_aqi")
    
    return {
        "location": loc,
        "data": {
            "observed_at": current.get("time"),
            "european_aqi": aqi,
            "aqi_category": _get_aqi_category(aqi) if aqi is not None else None,
            "pm2_5_ug_m3": current.get("pm2_5"),
            "pm10_ug_m3": current.get("pm10"),
            "nitrogen_dioxide_ug_m3": current.get("nitrogen_dioxide"),
            "ozone_ug_m3": current.get("ozone"),
        },
    }


def get_best_time_outdoors(location: str, date: str) -> dict:
    """
    Find the best time windows for outdoor activities on a specific date.
    
    Args:
        location: Human-readable location name
        date: Date in YYYY-MM-DD format
    
    Returns:
        Dict with best outdoor window, factors, and alternatives
    """
    # Validate date format
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"Invalid date format: {date}. Expected YYYY-MM-DD")
    
    loc = geocode_location(location)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,wind_speed_10m,weather_code",
        "timezone": "auto",
        "start_date": date,
        "end_date": date,
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    
    data = _http_get(url)
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    
    # Score each daytime hour (6 AM to 8 PM)
    scored_hours = []
    for i, time_str in enumerate(times):
        hour = datetime.fromisoformat(time_str.replace("Z", "+00:00")).hour
        if not (6 <= hour <= 20):
            continue
        
        temp = hourly.get("apparent_temperature", [])[i] if i < len(hourly.get("apparent_temperature", [])) else None
        precip_prob = hourly.get("precipitation_probability", [])[i] if i < len(hourly.get("precipitation_probability", [])) else 100
        precip = hourly.get("precipitation", [])[i] if i < len(hourly.get("precipitation", [])) else 10
        wind = hourly.get("wind_speed_10m", [])[i] if i < len(hourly.get("wind_speed_10m", [])) else 100
        weather_code = hourly.get("weather_code", [])[i] if i < len(hourly.get("weather_code", [])) else 95
        
        if temp is None or precip_prob is None:
            continue
        
        # Score 0-10 based on conditions
        score = 10.0
        
        # Temperature: prefer 15-25°C
        if temp < 10:
            score -= 3
        elif temp < 15:
            score -= 1
        elif temp > 30:
            score -= 3
        elif temp > 25:
            score -= 1
        
        # Precipitation
        score -= (precip_prob / 10) * 0.5
        if precip and precip > 0:
            score -= 2
        
        # Wind: prefer < 25 km/h
        if wind and wind > 40:
            score -= 2
        elif wind and wind > 25:
            score -= 1
        
        # Weather code: penalize severe weather
        if weather_code and weather_code >= 95:
            score -= 3
        elif weather_code and weather_code >= 80:
            score -= 1
        
        score = max(0, min(10, score))
        
        scored_hours.append({
            "time": time_str,
            "score": round(score, 1),
            "temp": temp,
            "precip_prob": precip_prob,
            "precip": precip,
            "wind": wind,
            "weather_code": weather_code,
        })
    
    if not scored_hours:
        raise ValueError(f"No daytime hours available for {date}")
    
    # Find contiguous windows of good weather
    scored_hours.sort(key=lambda x: x["time"])
    windows = []
    current_window = None
    
    for hour in scored_hours:
        if hour["score"] >= 6.0:  # Good threshold
            if current_window is None:
                current_window = {
                    "start": hour["time"],
                    "end": hour["time"],
                    "score": hour["score"],
                    "hours": [hour],
                }
            else:
                current_window["end"] = hour["time"]
                current_window["hours"].append(hour)
                current_window["score"] = sum(h["score"] for h in current_window["hours"]) / len(current_window["hours"])
        else:
            if current_window is not None:
                windows.append(current_window)
                current_window = None
    
    if current_window is not None:
        windows.append(current_window)
    
    # Sort by score
    windows.sort(key=lambda w: w["score"], reverse=True)
    
    if not windows:
        # No good windows, find least bad hour
        best_hour = max(scored_hours, key=lambda x: x["score"])
        windows = [{
            "start": best_hour["time"],
            "end": best_hour["time"],
            "score": best_hour["score"],
            "hours": [best_hour],
        }]
    
    best = windows[0]
    mid_hour = best["hours"][len(best["hours"]) // 2]
    
    return {
        "location": loc,
        "data": {
            "date": date,
            "best_window": {
                "start": best["start"],
                "end": best["end"],
                "score": round(best["score"], 1),
            },
            "reason_factors": {
                "temperature_c": mid_hour["temp"],
                "apparent_temperature_c": mid_hour["temp"],
                "precipitation_probability_pct": mid_hour["precip_prob"],
                "wind_speed_kmh": mid_hour["wind"],
                "weather_description": WMO_WEATHER_CODES.get(mid_hour["weather_code"], "unknown"),
            },
            "alternative_windows": [
                {
                    "start": w["start"],
                    "end": w["end"],
                    "score": round(w["score"], 1),
                }
                for w in windows[1:3]
            ],
        },
    }


def get_travel_recommendation(location: str, date: str) -> dict:
    """
    Get travel weather recommendation for a specific date.
    
    Args:
        location: Human-readable location name
        date: Date in YYYY-MM-DD format
    
    Returns:
        Dict with travel recommendation, score, and suggestions
    """
    # Validate date format
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"Invalid date format: {date}. Expected YYYY-MM-DD")
    
    loc = geocode_location(location)
    
    params = urllib.parse.urlencode({
        "latitude": loc["latitude"],
        "longitude": loc["longitude"],
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max,weather_code",
        "timezone": "auto",
        "start_date": date,
        "end_date": date,
    })
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    
    data = _http_get(url)
    daily = data.get("daily", {})
    
    temp_max = daily.get("temperature_2m_max", [None])[0]
    temp_min = daily.get("temperature_2m_min", [None])[0]
    precip_prob = daily.get("precipitation_probability_max", [None])[0]
    precip_sum = daily.get("precipitation_sum", [None])[0]
    wind_max = daily.get("wind_speed_10m_max", [None])[0]
    weather_code = daily.get("weather_code", [None])[0]
    
    # Score 0-10
    score = 10.0
    risks = []
    suggestions = []
    
    # Temperature assessment
    if temp_max and temp_max > 35:
        score -= 2
        risks.append("extreme heat")
        suggestions.append("Avoid midday sun, stay hydrated")
    elif temp_max and temp_max > 30:
        score -= 1
        risks.append("high daytime temperature")
        suggestions.append("Plan outdoor activities in the morning or evening")
        suggestions.append("Bring sun protection")
    
    if temp_min and temp_min < 0:
        score -= 2
        risks.append("freezing temperatures")
        suggestions.append("Pack warm clothing")
    elif temp_min and temp_min < 5:
        score -= 1
        risks.append("cold temperatures")
    
    # Precipitation
    if precip_prob and precip_prob > 70:
        score -= 2
        risks.append("high chance of rain")
        suggestions.append("Bring rain gear")
    elif precip_prob and precip_prob > 40:
        score -= 1
    
    if precip_sum and precip_sum > 10:
        score -= 2
        risks.append("heavy precipitation expected")
    
    # Wind
    if wind_max and wind_max > 50:
        score -= 2
        risks.append("strong winds")
        suggestions.append("Secure loose items")
    elif wind_max and wind_max > 30:
        score -= 1
    
    # Weather code
    if weather_code and weather_code >= 95:
        score -= 2
        risks.append("thunderstorms possible")
        suggestions.append("Monitor weather updates closely")
    
    score = max(0, min(10, score))
    
    # Map score to recommendation
    if score >= 8.5:
        recommendation = "excellent"
        summary = "Ideal weather conditions for travel and outdoor activities."
    elif score >= 7.0:
        recommendation = "good"
        summary = "Generally favorable weather with minor considerations."
    elif score >= 5.0:
        recommendation = "mixed"
        summary = "Variable conditions, plan activities accordingly."
    else:
        recommendation = "poor"
        summary = "Challenging weather conditions, consider alternative dates."
    
    # Add generic suggestions if none specific
    if not suggestions and recommendation in ["excellent", "good"]:
        suggestions.append("Check local forecasts closer to travel date")
    
    return {
        "location": loc,
        "data": {
            "date": date,
            "recommendation": recommendation,
            "score": round(score, 1),
            "summary": summary,
            "factors": {
                "temperature_max_c": temp_max,
                "temperature_min_c": temp_min,
                "precipitation_probability_max_pct": precip_prob,
                "precipitation_sum_mm": precip_sum,
                "wind_speed_max_kmh": wind_max,
                "weather_description": WMO_WEATHER_CODES.get(weather_code, "unknown") if weather_code is not None else None,
            },
            "risks": risks,
            "suggestions": suggestions,
        },
    }

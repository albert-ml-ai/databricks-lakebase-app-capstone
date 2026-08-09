"""
Open-Meteo weather MCP server.

Exposes weather tools over MCP (Model Context Protocol) so a
Databricks Agent Bricks agent can call them like any other tool:
    - get_current_weather(location)
    - get_forecast(location, days)
    - get_historical_weather(location, date)
    - get_rain_forecast(location, hours)
    - get_air_quality(location)
    - get_best_time_outdoors(location, date)
    - get_travel_recommendation(location, date)

These tools are backed by Open-Meteo's free weather API
(see open_meteo_broker.py). No API key is required.

Deploy this as its own Databricks App (same app.yaml + FastMCP entrypoint
pattern documented at
https://docs.databricks.com/aws/en/agents/mcp-tools/custom-mcp), separate
from the dashboard app, so an Agent Bricks agent (or any MCP client) can
register its URL as an external MCP server.

Run locally:
    python weather_mcp_server.py
"""

import logging
import os

from fastmcp import FastMCP

import open_meteo_broker

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("weather-mcp-server")

mcp = FastMCP("weather")


@mcp.tool
def get_current_weather(location: str) -> dict:
    """
    Get current weather conditions for a location.

    Args:
        location: Human-readable location name (e.g., "Amsterdam", "New York", "Tokyo")

    Returns:
        A dict with location info and current weather data including temperature,
        humidity, precipitation, weather description, and wind conditions.
    """
    return open_meteo_broker.get_current_weather(location)


@mcp.tool
def get_forecast(location: str, days: int = 7) -> dict:
    """
    Get daily weather forecast for a location.

    Args:
        location: Human-readable location name (e.g., "Amsterdam")
        days: Number of forecast days (1-16, default 7)

    Returns:
        A dict with location info and daily forecast including min/max temperatures,
        precipitation probability, weather descriptions, wind speeds, sunrise, and sunset.
    """
    return open_meteo_broker.get_forecast(location, days)


@mcp.tool
def get_historical_weather(location: str, date: str) -> dict:
    """
    Get historical weather data for a specific date.

    Args:
        location: Human-readable location name (e.g., "Amsterdam")
        date: Date in YYYY-MM-DD format (e.g., "2025-08-09")

    Returns:
        A dict with location info and historical weather including max/min/mean
        temperatures, precipitation, rain, snowfall, and wind speed.
    """
    return open_meteo_broker.get_historical_weather(location, date)


@mcp.tool
def get_rain_forecast(location: str, hours: int = 12) -> dict:
    """
    Get detailed rain forecast for the next N hours.

    Args:
        location: Human-readable location name (e.g., "Amsterdam")
        hours: Number of hours to forecast (1-168, default 12)

    Returns:
        A dict with location info, rain windows (contiguous periods of rain),
        total precipitation, and hourly precipitation probability and amounts.
    """
    return open_meteo_broker.get_rain_forecast(location, hours)


@mcp.tool
def get_air_quality(location: str) -> dict:
    """
    Get current air quality data for a location.

    Args:
        location: Human-readable location name (e.g., "Amsterdam")

    Returns:
        A dict with location info and air quality data including European AQI,
        AQI category, PM2.5, PM10, nitrogen dioxide, and ozone levels.
    """
    return open_meteo_broker.get_air_quality(location)


@mcp.tool
def get_best_time_outdoors(location: str, date: str) -> dict:
    """
    Find the best time windows for outdoor activities on a specific date.

    Analyzes hourly weather data and scores each daytime hour (6 AM - 8 PM)
    based on temperature, precipitation, wind, and weather conditions to
    recommend the best time windows for outdoor activities.

    Args:
        location: Human-readable location name (e.g., "Amsterdam")
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10")

    Returns:
        A dict with location info, best outdoor window with score (0-10),
        reason factors (temperature, precipitation, wind, weather description),
        and up to two alternative windows.
    """
    return open_meteo_broker.get_best_time_outdoors(location, date)


@mcp.tool
def get_travel_recommendation(location: str, date: str) -> dict:
    """
    Get travel weather recommendation for a specific date.

    Analyzes daily weather forecast and provides a travel recommendation
    (excellent/good/mixed/poor) with a 0-10 score, summary, risk factors,
    and practical suggestions.

    Args:
        location: Human-readable location name (e.g., "Barcelona")
        date: Date in YYYY-MM-DD format (e.g., "2026-08-15")

    Returns:
        A dict with location info, recommendation category, score (0-10),
        summary text, weather factors, identified risks, and suggestions.
    """
    return open_meteo_broker.get_travel_recommendation(location, date)


if __name__ == "__main__":
    # Add middleware to capture request headers for end-user identity
    # This must be done before mcp.run() is called
    # Note that this can be used for tracing as future feature
    if hasattr(mcp, 'app') and mcp.app is not None:
        mcp.app.add_middleware(RequestContextMiddleware)
    
    # Databricks Apps route external HTTP traffic to this port via app.yaml;
    # streamable-http is the transport Databricks' MCP client/gateway expects
    # (see the "Host your own MCP" doc linked in the module docstring above).
    port = int(os.getenv("DATABRICKS_APP_PORT", os.getenv("PORT", 8000)))
    mcp.run(transport="http", host="0.0.0.0", port=port)

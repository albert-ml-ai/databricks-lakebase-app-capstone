"""
Client for the National Weather Service (NWS) API.

No API key or authentication required for NWS public API.
Fetches weather alerts and forecast discussions, normalizes them into
document records suitable for embedding/RAG pipelines.
"""

import hashlib
from datetime import datetime
from typing import Any

import requests

_BASE_URL = "https://api.weather.gov"
_DEFAULT_TIMEOUT = 30


class WeatherClient:
    """Client for fetching weather alerts and forecasts from NWS API."""

    def __init__(self, base_url: str | None = None, timeout: int = _DEFAULT_TIMEOUT):
        self.base_url = (base_url or _BASE_URL).rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        # NWS API requires a User-Agent header
        self._session.headers.update(
            {
                "User-Agent": "(Databricks Weather App, contact@databricks.com)",
                "Accept": "application/geo+json",
            }
        )

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """Make a GET request to the NWS API."""
        resp = self._session.get(f"{self.base_url}{path}", params=params, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def get_grid_point(self, lat: float, lon: float) -> dict:
        """
        Resolve a lat/lon pair to a NWS grid point.
        Returns the grid office and coordinates needed for detailed forecasts.
        
        Example response includes: properties.gridId, properties.gridX, properties.gridY
        """
        data = self.get(f"/points/{lat},{lon}")
        return data

    def get_active_alerts(
        self,
        area: str | None = None,
        point: tuple[float, float] | None = None,
    ) -> list[dict]:
        """
        Fetch active weather alerts from NWS and normalize into document records.
        
        Args:
            area: Two-letter state code (e.g., "CA") or zone ID
            point: (lat, lon) tuple for point-based alerts
            
        Returns list of normalized alert documents with schema:
            - id: NWS alert ID
            - location: properties.areaDesc (city/state description)
            - polygon: geometry coordinates for spatial filtering
            - source_type: properties.messageType
            - event: properties.event
            - headline: properties.headline
            - description: properties.description
            - instruction: properties.instruction
            - sent: properties.sent (timestamp)
            - effective: properties.effective (timestamp)
            - ends: properties.ends (timestamp)
            - category: properties.category
            - severity: properties.severity
            - certainty: properties.certainty
            - urgency: properties.urgency
            - narrative_text: main text body for embedding (description)
            - issued_at: alias for sent
            - effective_at: alias for effective
            - payload: raw JSON for provenance
            - synced_at: timestamp when fetched
        """
        params: dict[str, Any] = {}
        if area:
            params["area"] = area
        if point:
            params["point"] = f"{point[0]},{point[1]}"
            
        data = self.get("/alerts/active", params=params)
        features = data.get("features", [])
        
        synced_at = datetime.utcnow().isoformat() + "Z"
        
        documents = []
        for feature in features:
            props = feature.get("properties", {})
            geometry = feature.get("geometry")
            
            doc = {
                "id": props.get("id"),
                "location": props.get("areaDesc"),
                "polygon": geometry.get("coordinates") if geometry else None,
                "source_type": props.get("messageType"),
                "event": props.get("event"),
                "headline": props.get("headline"),
                "description": props.get("description"),
                "instruction": props.get("instruction"),
                "sent": props.get("sent"),
                "effective": props.get("effective"),
                "ends": props.get("ends"),
                "category": props.get("category"),
                "severity": props.get("severity"),
                "certainty": props.get("certainty"),
                "urgency": props.get("urgency"),
                "narrative_text": props.get("description", ""),
                "issued_at": props.get("sent"),
                "effective_at": props.get("effective"),
                "payload": feature,
                "synced_at": synced_at,
            }
            documents.append(doc)
            
        return documents

    def get_forecast(self, office: str, grid_x: int, grid_y: int) -> dict:
        """
        Fetch detailed forecast for a grid point.
        
        Args:
            office: Grid office ID (e.g., "LOX" for Los Angeles)
            grid_x: Grid X coordinate
            grid_y: Grid Y coordinate
            
        Returns raw forecast response from NWS.
        Use normalize_forecast() to convert to document records.
        """
        data = self.get(f"/gridpoints/{office}/{grid_x},{grid_y}/forecast")
        return data
        
    def normalize_forecast(self, forecast_data: dict, location: str) -> list[dict]:
        """
        Normalize forecast periods into document records matching alert schema.
        
        Args:
            forecast_data: Raw forecast response from get_forecast()
            location: Location string (city/state) for the forecast
            
        Returns list of normalized forecast documents.
        """
        properties = forecast_data.get("properties", {})
        periods = properties.get("periods", [])
        
        synced_at = datetime.utcnow().isoformat() + "Z"
        
        documents = []
        for period in periods:
            # Create stable ID from location + period number + start time
            id_str = f"{location}:{period.get('number')}:{period.get('startTime')}"
            doc_id = hashlib.md5(id_str.encode()).hexdigest()
            
            doc = {
                "id": doc_id,
                "location": location,
                "polygon": None,
                "source_type": "forecast",
                "event": period.get("name", "Forecast"),
                "headline": period.get("name"),
                "description": period.get("detailedForecast"),
                "instruction": None,
                "sent": properties.get("updated"),
                "effective": period.get("startTime"),
                "ends": period.get("endTime"),
                "category": None,
                "severity": None,
                "certainty": None,
                "urgency": None,
                "narrative_text": period.get("detailedForecast", ""),
                "issued_at": properties.get("updated"),
                "effective_at": period.get("startTime"),
                "payload": period,
                "synced_at": synced_at,
            }
            documents.append(doc)
            
        return documents

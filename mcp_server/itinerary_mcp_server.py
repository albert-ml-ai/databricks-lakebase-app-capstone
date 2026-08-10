"""
Travel Itinerary MCP server.

Exposes itinerary management tools over MCP (Model Context Protocol) so a
Databricks Agent Bricks agent can call them like any other tool:
    - search_activities(user_id, trip_id, date, query): Semantic search for activities
    - get_trip_context(user_id, trip_id, date): Get trip details, weather, and existing itinerary
    - add_activity(user_id, trip_id, date, activity_id, time_slot, reasoning): Schedule an activity
    - remove_activity(user_id, trip_id, date, item_id): Remove a scheduled activity
    - move_activity(user_id, trip_id, date, item_id, new_time_slot): Move activity to different time
    - add_packing_item(user_id, trip_id, date, packing_item, reasoning): Add item to packing list
    - remove_packing_item(user_id, trip_id, date, item_id): Remove packing list item
    - replace_packing_item(user_id, trip_id, date, item_id, new_packing_item, reasoning): Replace packing item

These tools interact with the Lakebase Postgres database containing trip data,
activities, weather snapshots, and user preferences (see itinerary_broker.py).

Deploy this as its own Databricks App (same app.yaml + FastMCP entrypoint
pattern documented at
https://docs.databricks.com/aws/en/agents/mcp-tools/custom-mcp), separate
from the main dashboard app, so an Agent Bricks agent (or any MCP client) can
register its URL as an external MCP server.

Run locally:
    python itinerary_mcp_server.py
"""

import logging
import os

from fastmcp import FastMCP

import itinerary_broker

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("itinerary-mcp-server")

mcp = FastMCP("itinerary")


@mcp.tool
def search_activities(user_id: str, trip_id: int, date: str, query: str, limit: int = 10) -> dict:
    """
    Search for activities that match a natural language query using semantic vector search.
    
    This tool performs semantic search over activities at the trip destination, considering
    the user's personal preferences and the specific date requested. It uses vector embeddings
    to find activities that best match the query intent.
    
    Use this when the user asks questions like:
    - "What outdoor activities are available?"
    - "Find vegetarian restaurants"
    - "Show me historical museums"
    - "What can I do in the morning?"

    Args:
        user_id: The user ID string (e.g., "user_001"). Required to load user preferences.
        trip_id: The trip ID integer. Required to determine the destination location.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10"). Provides context for the search.
        query: Natural language search query describing what the user is looking for.
               Examples: "outdoor activities", "Italian restaurants", "art museums", "shopping districts"
        limit: Maximum number of activities to return (default 10, max 50).

    Returns:
        A dictionary containing:
        - user_preferences: Text description of the user's preferences
        - trip_destination: The location name
        - trip_name: The name of the trip
        - query: The search query used
        - date: The date context
        - activities: List of matching activities, each with:
            * activity_id: Unique identifier for the activity
            * name: Activity name
            * activity_type: Category (e.g., "museum", "restaurant", "outdoor")
            * description: Detailed description of the activity
            * requirements: Any special requirements or conditions
            * similarity_score: Relevance score (0.0 to 1.0, higher is more relevant)
    
    Raises:
        ValueError: If user_id or trip_id is not found in the database
        
    Example:
        search_activities(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            query="outdoor museums with gardens",
            limit=5
        )
    """
    return itinerary_broker.search_activities(user_id, trip_id, date, query, limit)


@mcp.tool
def get_trip_context(user_id: str, trip_id: int, date: str) -> dict:
    """
    Get comprehensive context about a trip for a specific date.
    
    This tool retrieves all relevant information needed to plan activities for a given date:
    - Trip details (name, destination, start/end dates)
    - Hourly weather forecasts for the entire day
    - Air quality and pollen information
    - Existing itinerary items already scheduled
    
    Use this tool FIRST before making recommendations to understand:
    - What the weather will be like (temperature, precipitation, wind)
    - Air quality conditions (AQI, PM2.5, PM10, UV index)
    - What activities are already planned
    - Whether the date is within the trip period

    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").

    Returns:
        A dictionary containing:
        - trip: Trip details with keys:
            * trip_id: Integer trip identifier
            * trip_name: Name of the trip
            * location: Destination city/location
            * start_date: Trip start date (YYYY-MM-DD)
            * end_date: Trip end date (YYYY-MM-DD)
        - date: The requested date
        - weather: List of hourly weather snapshots (24 entries), each with:
            * hour: Hour of day (0-23)
            * temperature: Temperature in Celsius
            * conditions: Weather condition description (e.g., "partly cloudy", "rain")
            * precipitation: Precipitation amount in mm
            * wind_speed: Wind speed in km/h
            * aqi: Air Quality Index (European scale)
            * pm2_5: PM2.5 particulate matter level
            * pm10: PM10 particulate matter level
            * uv_index: UV index
            * pollen levels: alder_pollen, birch_pollen, grass_pollen, mugwort_pollen, ragweed_pollen
            * weather_data: Additional JSON data with more details
        - existing_itinerary: List of activities already scheduled for this date, each with:
            * item_id: Unique identifier for this itinerary entry
            * activity_id: ID of the scheduled activity
            * activity_name: Name of the activity
            * activity_type: Type/category of the activity
            * time_slot: When it's scheduled (e.g., "morning", "09:00", "afternoon")
            * reasoning: Why this activity was added
    
    Raises:
        ValueError: If trip_id is not found for the given user_id
        
    Example:
        get_trip_context(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10"
        )
    """
    return itinerary_broker.get_trip_context(user_id, trip_id, date)


@mcp.tool
def add_activity(
    user_id: str,
    trip_id: int,
    date: str,
    activity_id: int,
    time_slot: str,
    reasoning: str = ""
) -> dict:
    """
    Schedule a new activity for a specific date and time in the trip itinerary.
    
    Use this when the user asks to add, schedule, or plan an activity.
    Get the activity_id from search_activities results.
    
    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        activity_id: The activity ID to schedule. Must come from search_activities results.
        time_slot: When to schedule the activity.
                   Can be time-of-day: "morning", "afternoon", "evening"
                   Or specific time: "09:00", "14:30"
        reasoning: Optional brief explanation for why this activity was chosen.
                   Example: "Good weather for outdoor activity"

    Returns:
        Dictionary with:
        - action: "add"
        - success: Boolean (True if successful)
        - message: Description of what happened
        - item: The added itinerary item details (item_id, activity_id, time_slot, etc.)
        
    Example:
        add_activity(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            activity_id=42,
            time_slot="morning",
            reasoning="Sunny weather, user likes outdoor activities"
        )
    """
    return itinerary_broker.manage_itinerary(
        action="add",
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        activity_id=activity_id,
        time_slot=time_slot,
        reasoning=reasoning
    )


@mcp.tool
def remove_activity(
    user_id: str,
    trip_id: int,
    date: str,
    item_id: int
) -> dict:
    """
    Remove an activity from the trip itinerary.
    
    Use this when the user asks to remove, cancel, or delete a scheduled activity.
    Get the item_id from get_trip_context's existing_itinerary list.
    
    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        item_id: The itinerary item ID to remove.
                 Get this from get_trip_context results.

    Returns:
        Dictionary with:
        - action: "remove"
        - success: Boolean (True if found and removed)
        - message: Description of what happened
        - item: The removed item details (if found)
        
    Example:
        remove_activity(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=15
        )
    """
    return itinerary_broker.manage_itinerary(
        action="remove",
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        item_id=item_id
    )


@mcp.tool
def move_activity(
    user_id: str,
    trip_id: int,
    date: str,
    item_id: int,
    new_time_slot: str
) -> dict:
    """
    Move an activity to a different time slot on the same day.
    
    Use this when the user asks to reschedule or move an activity.
    Get the item_id from get_trip_context's existing_itinerary list.
    
    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        item_id: The itinerary item ID to move.
                 Get this from get_trip_context results.
        new_time_slot: The new time slot.
                       Can be time-of-day: "morning", "afternoon", "evening"
                       Or specific time: "09:00", "14:30"

    Returns:
        Dictionary with:
        - action: "move"
        - success: Boolean (True if found and moved)
        - message: Description of what happened
        - item: The updated item details
        
    Example:
        move_activity(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=15,
            new_time_slot="afternoon"
        )
    """
    return itinerary_broker.manage_itinerary(
        action="move",
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        item_id=item_id,
        new_time_slot=new_time_slot
    )


@mcp.tool
def add_packing_item(
    user_id: str,
    trip_id: int,
    date: str,
    packing_item: str,
    reasoning: str = ""
) -> dict:
    """
    Add an item to the packing list for a specific date.
    
    Use this when weather or planned activities suggest packing a specific item.
    Common reasons: rain, high UV, cold weather, outdoor activities.
    
    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        packing_item: The item to pack.
                      Examples: "umbrella", "sunscreen", "light jacket", "hiking boots"
        reasoning: Optional explanation for why this item is recommended.
                   Examples: "Rain expected", "High UV index", "Cold morning temperature"

    Returns:
        Dictionary with:
        - action: "add"
        - success: Boolean (True if successful)
        - message: Description of what happened
        - item: The added packing item details (item_id, packing_item, reasoning, etc.)
        
    Example:
        add_packing_item(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            packing_item="umbrella",
            reasoning="Rain expected in afternoon"
        )
    """
    return itinerary_broker.manage_packing_list(
        action="add",
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        packing_item=packing_item,
        reasoning=reasoning
    )


@mcp.tool
def remove_packing_item(
    user_id: str,
    trip_id: int,
    date: str,
    item_id: int
) -> dict:
    """
    Remove an item from the packing list.
    
    Use this when a packing item is no longer relevant or the user wants it removed.
    
    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        item_id: The packing item ID to remove.

    Returns:
        Dictionary with:
        - action: "remove"
        - success: Boolean (True if found and removed)
        - message: Description of what happened
        - item: The removed item details (if found)
        
    Example:
        remove_packing_item(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=8
        )
    """
    return itinerary_broker.manage_packing_list(
        action="remove",
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        item_id=item_id
    )


@mcp.tool
def replace_packing_item(
    user_id: str,
    trip_id: int,
    date: str,
    item_id: int,
    new_packing_item: str,
    reasoning: str = ""
) -> dict:
    """
    Replace an existing packing item with a different item.
    
    Use this when updating a recommendation with a better alternative.
    Example: replacing "light jacket" with "rain jacket" when forecast changes.
    
    Args:
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        item_id: The packing item ID to replace.
        new_packing_item: The new item to replace the old one with.
                          Examples: "rain jacket", "warm sweater", "sunglasses"
        reasoning: Optional explanation for the replacement.
                   Example: "Heavier rain expected"

    Returns:
        Dictionary with:
        - action: "replace"
        - success: Boolean (True if found and replaced)
        - message: Description of what happened
        - item: The updated item details
        
    Example:
        replace_packing_item(
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=8,
            new_packing_item="rain jacket",
            reasoning="Heavier rain expected"
        )
    """
    return itinerary_broker.manage_packing_list(
        action="replace",
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        item_id=item_id,
        new_packing_item=new_packing_item,
        reasoning=reasoning
    )


if __name__ == "__main__":
    # Databricks Apps route external HTTP traffic to this port via app.yaml;
    # streamable-http is the transport Databricks' MCP client/gateway expects
    # (see the "Host your own MCP" doc linked in the module docstring above).
    port = int(os.getenv("DATABRICKS_APP_PORT", os.getenv("PORT", 8000)))
    logger.info(f"Starting itinerary MCP server on port {port}")
    mcp.run(transport="http", host="0.0.0.0", port=port)

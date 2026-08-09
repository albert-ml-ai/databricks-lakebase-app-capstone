"""
Travel Itinerary MCP server.

Exposes itinerary management tools over MCP (Model Context Protocol) so a
Databricks Agent Bricks agent can call them like any other tool:
    - search_activities(user_id, trip_id, date, query): Semantic search for activities
    - get_trip_context(user_id, trip_id, date): Get trip details, weather, and existing itinerary
    - manage_itinerary(action, user_id, trip_id, date, ...): Add/remove/move itinerary items
    - manage_packing_list(action, user_id, trip_id, date, ...): Add/remove/replace packing items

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
def manage_itinerary(
    action: str,
    user_id: str,
    trip_id: int,
    date: str,
    activity_id: int = None,
    time_slot: str = None,
    reasoning: str = None,
    item_id: int = None,
    new_time_slot: str = None
) -> dict:
    """
    Add, remove, or move activities in a trip's daily itinerary.
    
    This tool manages the itinerary_items table, which stores the scheduled activities
    for each day of a trip. Each itinerary item links an activity to a specific date
    and time slot, with optional reasoning explaining why it was selected.
    
    ACTIONS:
    
    1. "add" - Schedule a new activity for a date
       Required params: activity_id, time_slot
       Optional params: reasoning
       Use when: User wants to add an activity to their schedule
       
    2. "remove" - Delete an activity from the schedule
       Required params: item_id
       Use when: User wants to remove or cancel a scheduled activity
       
    3. "move" - Change the time slot of an existing activity
       Required params: item_id, new_time_slot
       Use when: User wants to reschedule an activity to a different time

    Args:
        action: The action to perform. Must be one of: "add", "remove", or "move"
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        activity_id: (For "add" only) The activity ID to schedule. Get this from search_activities.
        time_slot: (For "add" only) When to schedule the activity. 
                   Can be time-of-day like "morning", "afternoon", "evening",
                   or specific time like "09:00", "14:30".
        reasoning: (For "add" only, optional) Brief explanation for why this activity was chosen.
                   Example: "Matches user preference for outdoor activities and morning schedule"
        item_id: (For "remove" and "move" only) The itinerary item ID to modify.
                 Get this from get_trip_context's existing_itinerary list.
        new_time_slot: (For "move" only) The new time slot to move the activity to.

    Returns:
        A dictionary containing:
        - action: The action that was performed
        - success: Boolean indicating whether the operation succeeded
        - message: Human-readable description of what happened
        - item: (For successful add/move) The itinerary item details:
            * item_id: Unique identifier
            * trip_id: Trip this belongs to
            * user_id: User who owns this
            * date: Date scheduled
            * activity_id: The activity scheduled
            * time_slot: When it's scheduled
            * reasoning: Why it was added
    
    Raises:
        ValueError: If required parameters are missing or action is invalid
        
    Examples:
        # Add an activity
        manage_itinerary(
            action="add",
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            activity_id=42,
            time_slot="morning",
            reasoning="User prefers outdoor activities in the morning"
        )
        
        # Remove an activity
        manage_itinerary(
            action="remove",
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=15
        )
        
        # Move an activity to a different time
        manage_itinerary(
            action="move",
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=15,
            new_time_slot="afternoon"
        )
    """
    return itinerary_broker.manage_itinerary(
        action=action,
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        activity_id=activity_id,
        time_slot=time_slot,
        reasoning=reasoning,
        item_id=item_id,
        new_time_slot=new_time_slot
    )


@mcp.tool
def manage_packing_list(
    action: str,
    user_id: str,
    trip_id: int,
    date: str,
    packing_item: str = None,
    reasoning: str = None,
    item_id: int = None,
    new_packing_item: str = None
) -> dict:
    """
    Add, remove, or replace items in a trip's packing list for a specific date.
    
    This tool manages the packing_items table, which stores suggested items to pack
    for each day of a trip. Packing suggestions can be based on weather conditions,
    planned activities, or user preferences.
    
    ACTIONS:
    
    1. "add" - Add a new item to the packing list
       Required params: packing_item
       Optional params: reasoning
       Use when: Weather or activities suggest a new item is needed
       
    2. "remove" - Delete an item from the packing list
       Required params: item_id
       Use when: Item is no longer relevant or user removes it
       
    3. "replace" - Change an existing packing item to a different item
       Required params: item_id, new_packing_item
       Optional params: reasoning
       Use when: Updating a recommendation with a better alternative

    Args:
        action: The action to perform. Must be one of: "add", "remove", or "replace"
        user_id: The user ID string (e.g., "user_001").
        trip_id: The trip ID integer.
        date: Date in YYYY-MM-DD format (e.g., "2026-08-10").
        packing_item: (For "add" only) The item to pack.
                      Examples: "umbrella", "sunscreen", "light jacket", "hiking boots"
        reasoning: (For "add" and "replace", optional) Why this item is recommended.
                   Examples: "Rain expected in the afternoon", "High UV index", "Outdoor activity planned"
        item_id: (For "remove" and "replace" only) The packing item ID to modify.
        new_packing_item: (For "replace" only) The new item to replace the old one with.

    Returns:
        A dictionary containing:
        - action: The action that was performed
        - success: Boolean indicating whether the operation succeeded
        - message: Human-readable description of what happened
        - item: (For successful add/replace) The packing item details:
            * item_id: Unique identifier
            * trip_id: Trip this belongs to
            * user_id: User who owns this
            * date: Date this is for
            * packing_item: The item to pack
            * reasoning: Why it's recommended
    
    Raises:
        ValueError: If required parameters are missing or action is invalid
        
    Examples:
        # Add a packing item
        manage_packing_list(
            action="add",
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            packing_item="umbrella",
            reasoning="70% chance of rain in the afternoon"
        )
        
        # Remove a packing item
        manage_packing_list(
            action="remove",
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=8
        )
        
        # Replace a packing item
        manage_packing_list(
            action="replace",
            user_id="user_001",
            trip_id=1,
            date="2026-08-10",
            item_id=8,
            new_packing_item="rain jacket",
            reasoning="Updated forecast shows heavier rain expected"
        )
    """
    return itinerary_broker.manage_packing_list(
        action=action,
        user_id=user_id,
        trip_id=trip_id,
        date=date,
        packing_item=packing_item,
        reasoning=reasoning,
        item_id=item_id,
        new_packing_item=new_packing_item
    )


if __name__ == "__main__":
    # Databricks Apps route external HTTP traffic to this port via app.yaml;
    # streamable-http is the transport Databricks' MCP client/gateway expects
    # (see the "Host your own MCP" doc linked in the module docstring above).
    port = int(os.getenv("DATABRICKS_APP_PORT", os.getenv("PORT", 8000)))
    logger.info(f"Starting itinerary MCP server on port {port}")
    mcp.run(transport="http", host="0.0.0.0", port=port)

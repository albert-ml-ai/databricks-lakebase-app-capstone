"""
Itinerary database broker for the itinerary MCP server.

This module provides database access functions for the travel itinerary system.
All functions interact with Lakebase Postgres to query and manipulate trip data,
activities, weather, and user preferences.
"""

import base64
import logging
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
from urllib.parse import urlparse

import psycopg2
import psycopg2.extras
from databricks.sdk import WorkspaceClient
from sentence_transformers import SentenceTransformer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("itinerary-broker")

# Initialize Databricks workspace client to access secrets
w = WorkspaceClient()

# Embedding model configuration
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

# Global model instance (lazy-loaded)
_embedding_model = None


def get_embedding_model() -> SentenceTransformer:
    """
    Get or load the sentence-transformers embedding model.
    The model is loaded once and cached for reuse across calls.
    
    Returns:
        SentenceTransformer model instance
    """
    global _embedding_model
    
    if _embedding_model is None:
        # Set up HuggingFace cache in temp directory
        os.environ["HF_HOME"] = "/tmp/.cache/huggingface"
        os.environ["TRANSFORMERS_CACHE"] = "/tmp/.cache/huggingface"
        os.environ["HF_HUB_CACHE"] = "/tmp/.cache/huggingface"
        
        logger.info(f"Loading embedding model: {EMBEDDING_MODEL_NAME}")
        _embedding_model = SentenceTransformer(
            EMBEDDING_MODEL_NAME, 
            cache_folder="/tmp/.cache/huggingface"
        )
        logger.info(f"✅ Model loaded: {EMBEDDING_DIM}-dimensional embeddings")
    
    return _embedding_model


def generate_query_embedding(query: str) -> List[float]:
    """
    Generate a vector embedding for a search query.
    No chunking needed - queries are typically short.
    
    Args:
        query: The search query text (e.g., "outdoor museums", "vegetarian restaurants")
    
    Returns:
        List of floats representing the embedding vector (384 dimensions)
    """
    if not query or not query.strip():
        raise ValueError("Query text cannot be empty")
    
    model = get_embedding_model()
    
    # Generate embedding for the query (single string, no chunking)
    # model.encode returns numpy array, convert to list
    embedding = model.encode([query.strip()], show_progress_bar=False)[0]
    
    return embedding.tolist()


def get_lakebase_connection():
    """
    Get a connection to the Lakebase Postgres database using credentials from Databricks secrets.
    
    Returns:
        psycopg2 connection object
    
    Raises:
        Exception if connection fails or secret is not found
    """
    try:
        # Retrieve Lakebase URL from Databricks secret
        secret = w.secrets.get_secret(scope="database", key="lakebase-url")
        lakebase_url = base64.b64decode(secret.value).decode("utf-8")
        
        # Parse connection details from URL
        parsed = urlparse(lakebase_url)
        db_host = parsed.hostname
        db_port = parsed.port or 5432
        db_name = parsed.path.lstrip('/')
        db_user = parsed.username
        db_password = parsed.password
        
        # Create and return connection
        conn = psycopg2.connect(
            host=db_host,
            port=db_port,
            dbname=db_name,
            user=db_user,
            password=db_password,
            sslmode='require'
        )
        
        logger.info(f"Connected to Lakebase: {db_host}:{db_port}/{db_name}")
        return conn
        
    except Exception as e:
        logger.error(f"Failed to connect to Lakebase: {e}")
        raise


def search_activities(user_id: str, trip_id: int, date: str, query: str, limit: int = 10) -> dict:
    """
    Search for activities matching a query using semantic vector search over activity embeddings.
    Considers user preferences and trip destination to return relevant activities.
    
    Args:
        user_id: The user ID (e.g., "user_001")
        trip_id: The trip ID integer
        date: Date in YYYY-MM-DD format for context
        query: Natural language search query (e.g., "outdoor museums", "vegetarian restaurants")
        limit: Maximum number of activities to return (default 10)
    
    Returns:
        Dict containing:
            - user_preferences: User's preference text
            - trip_destination: Trip location
            - query: The search query used
            - activities: List of matching activities with similarity scores, each containing:
                - activity_id, name, activity_type, description, requirements, similarity_score
    
    Raises:
        ValueError if trip or user not found
    """
    conn = get_lakebase_connection()
    try:
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        
        # Get user preferences and embedding
        cursor.execute("""
            SELECT preferences, preferences_embedding
            FROM users
            WHERE user_id = %s
        """, (user_id,))
        user_data = cursor.fetchone()
        
        if not user_data:
            raise ValueError(f"User not found: {user_id}")
        
        # Get trip destination
        cursor.execute("""
            SELECT location, trip_name, start_date, end_date
            FROM trips
            WHERE trip_id = %s AND user_id = %s
        """, (trip_id, user_id))
        trip_data = cursor.fetchone()
        
        if not trip_data:
            raise ValueError(f"Trip not found: {trip_id} for user {user_id}")
        
        location = trip_data['location']
        
        # Generate embedding for the search query
        logger.info(f"Generating embedding for query: {query}")
        query_embedding = generate_query_embedding(query)
        
        # Convert embedding list to PostgreSQL vector format
        query_embedding_str = '[' + ','.join(str(float(x)) for x in query_embedding) + ']'
        
        # Semantic search using activity embeddings
        # Use cosine distance (<=> operator) to find similar activities
        cursor.execute("""
            SELECT 
                activity_id,
                name,
                activity_type,
                description,
                requirements,
                1.0 - (activity_embedding <=> %s::vector) as similarity_score
            FROM activities
            WHERE location = %s
            ORDER BY similarity_score DESC
            LIMIT %s
        """, (query_embedding_str, location, limit))
        
        activities = cursor.fetchall()
        
        return {
            "user_preferences": user_data['preferences'],
            "trip_destination": location,
            "trip_name": trip_data['trip_name'],
            "query": query,
            "date": date,
            "activities": [dict(row) for row in activities]
        }
        
    finally:
        cursor.close()
        conn.close()


def get_trip_context(user_id: str, trip_id: int, date: str) -> dict:
    """
    Get comprehensive trip context including trip details, weather conditions, air quality,
    and existing itinerary for a specific date.
    
    Args:
        user_id: The user ID (e.g., "user_001")
        trip_id: The trip ID integer
        date: Date in YYYY-MM-DD format
    
    Returns:
        Dict containing:
            - trip: Trip details (trip_id, trip_name, location, start_date, end_date)
            - date: The requested date
            - weather: Hourly weather snapshots for the date (temperature, conditions, precipitation, wind)
            - air_quality: Air quality data (AQI, PM2.5, PM10, UV index, pollen levels)
            - existing_itinerary: List of activities already scheduled for this date, each containing:
                - item_id, activity_id, activity_name, time_slot, reasoning
    
    Raises:
        ValueError if trip not found
    """
    conn = get_lakebase_connection()
    try:
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        
        # Get trip details
        cursor.execute("""
            SELECT trip_id, trip_name, location, start_date, end_date
            FROM trips
            WHERE trip_id = %s AND user_id = %s
        """, (trip_id, user_id))
        trip_data = cursor.fetchone()
        
        if not trip_data:
            raise ValueError(f"Trip not found: {trip_id} for user {user_id}")
        
        location = trip_data['location']
        
        # Get hourly weather snapshots for the date
        cursor.execute("""
            SELECT 
                hour,
                temperature,
                conditions,
                precipitation,
                wind_speed,
                aqi,
                pm2_5,
                pm10,
                uv_index,
                alder_pollen,
                birch_pollen,
                grass_pollen,
                mugwort_pollen,
                ragweed_pollen,
                weather_data
            FROM weather_snapshots
            WHERE location = %s AND date = %s
            ORDER BY hour ASC
        """, (location, date))
        weather_snapshots = cursor.fetchall()
        
        # Get existing itinerary items for the date
        cursor.execute("""
            SELECT 
                ii.item_id,
                ii.activity_id,
                a.name as activity_name,
                a.activity_type,
                ii.time_slot,
                ii.reasoning
            FROM itinerary_items ii
            JOIN activities a ON ii.activity_id = a.activity_id
            WHERE ii.trip_id = %s 
              AND ii.user_id = %s 
              AND ii.date = %s
            ORDER BY ii.time_slot ASC
        """, (trip_id, user_id, date))
        itinerary_items = cursor.fetchall()
        
        return {
            "trip": dict(trip_data),
            "date": date,
            "weather": [dict(row) for row in weather_snapshots],
            "existing_itinerary": [dict(row) for row in itinerary_items]
        }
        
    finally:
        cursor.close()
        conn.close()


def manage_itinerary(action: str, user_id: str, trip_id: int, date: str, 
                     activity_id: Optional[int] = None, time_slot: Optional[str] = None,
                     reasoning: Optional[str] = None, item_id: Optional[int] = None,
                     new_time_slot: Optional[str] = None) -> dict:
    """
    Manage itinerary items - add, remove, or move activities in a trip's daily schedule.
    
    Args:
        action: One of "add", "remove", or "move"
        user_id: The user ID (e.g., "user_001")
        trip_id: The trip ID integer
        date: Date in YYYY-MM-DD format
        activity_id: Activity ID to add (required for "add" action)
        time_slot: Time slot for the activity (required for "add" action, e.g., "morning", "afternoon", "09:00")
        reasoning: Short explanation for adding this activity (optional for "add")
        item_id: Itinerary item ID to remove or move (required for "remove" and "move" actions)
        new_time_slot: New time slot for move action (required for "move" action)
    
    Returns:
        Dict containing:
            - action: The action performed
            - success: Boolean indicating success
            - message: Descriptive message
            - item: The affected itinerary item details (for add/move actions)
    
    Raises:
        ValueError for invalid actions or missing required parameters
    """
    conn = get_lakebase_connection()
    try:
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        
        if action == "add":
            if not activity_id or not time_slot:
                raise ValueError("activity_id and time_slot are required for 'add' action")
            
            # Insert new itinerary item
            cursor.execute("""
                INSERT INTO itinerary_items (trip_id, user_id, date, activity_id, time_slot, reasoning)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (date, user_id, activity_id) 
                DO UPDATE SET time_slot = EXCLUDED.time_slot, reasoning = EXCLUDED.reasoning
                RETURNING item_id, trip_id, user_id, date, activity_id, time_slot, reasoning
            """, (trip_id, user_id, date, activity_id, time_slot, reasoning))
            
            item = cursor.fetchone()
            conn.commit()
            
            return {
                "action": "add",
                "success": True,
                "message": f"Activity {activity_id} added to itinerary for {date} at {time_slot}",
                "item": dict(item)
            }
        
        elif action == "remove":
            if not item_id:
                raise ValueError("item_id is required for 'remove' action")
            
            # Delete itinerary item
            cursor.execute("""
                DELETE FROM itinerary_items
                WHERE item_id = %s AND user_id = %s AND trip_id = %s
                RETURNING item_id, activity_id
            """, (item_id, user_id, trip_id))
            
            deleted_item = cursor.fetchone()
            conn.commit()
            
            if deleted_item:
                return {
                    "action": "remove",
                    "success": True,
                    "message": f"Item {item_id} removed from itinerary",
                    "item": dict(deleted_item)
                }
            else:
                return {
                    "action": "remove",
                    "success": False,
                    "message": f"Item {item_id} not found or does not belong to this user/trip"
                }
        
        elif action == "move":
            if not item_id or not new_time_slot:
                raise ValueError("item_id and new_time_slot are required for 'move' action")
            
            # Update time slot for existing itinerary item
            cursor.execute("""
                UPDATE itinerary_items
                SET time_slot = %s
                WHERE item_id = %s AND user_id = %s AND trip_id = %s
                RETURNING item_id, trip_id, user_id, date, activity_id, time_slot, reasoning
            """, (new_time_slot, item_id, user_id, trip_id))
            
            updated_item = cursor.fetchone()
            conn.commit()
            
            if updated_item:
                return {
                    "action": "move",
                    "success": True,
                    "message": f"Item {item_id} moved to {new_time_slot}",
                    "item": dict(updated_item)
                }
            else:
                return {
                    "action": "move",
                    "success": False,
                    "message": f"Item {item_id} not found or does not belong to this user/trip"
                }
        
        else:
            raise ValueError(f"Invalid action: {action}. Must be 'add', 'remove', or 'move'")
        
    except Exception as e:
        conn.rollback()
        logger.error(f"Error in manage_itinerary: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


def manage_packing_list(action: str, user_id: str, trip_id: int, date: str,
                        packing_item: Optional[str] = None, reasoning: Optional[str] = None,
                        item_id: Optional[int] = None, new_packing_item: Optional[str] = None) -> dict:
    """
    Manage packing list items - add, remove, or replace items for a specific date.
    
    Args:
        action: One of "add", "remove", or "replace"
        user_id: The user ID (e.g., "user_001")
        trip_id: The trip ID integer
        date: Date in YYYY-MM-DD format
        packing_item: Item to pack (required for "add" action, e.g., "umbrella", "sunscreen")
        reasoning: Explanation for packing this item (optional for "add")
        item_id: Packing item ID to remove or replace (required for "remove" and "replace" actions)
        new_packing_item: New packing item text for replace action (required for "replace" action)
    
    Returns:
        Dict containing:
            - action: The action performed
            - success: Boolean indicating success
            - message: Descriptive message
            - item: The affected packing item details (for add/replace actions)
    
    Raises:
        ValueError for invalid actions or missing required parameters
    """
    conn = get_lakebase_connection()
    try:
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        
        if action == "add":
            if not packing_item:
                raise ValueError("packing_item is required for 'add' action")
            
            # Insert new packing item
            cursor.execute("""
                INSERT INTO packing_items (trip_id, user_id, date, packing_item, reasoning)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (date, user_id, packing_item)
                DO UPDATE SET reasoning = EXCLUDED.reasoning
                RETURNING item_id, trip_id, user_id, date, packing_item, reasoning
            """, (trip_id, user_id, date, packing_item, reasoning))
            
            item = cursor.fetchone()
            conn.commit()
            
            return {
                "action": "add",
                "success": True,
                "message": f"Packing item '{packing_item}' added for {date}",
                "item": dict(item)
            }
        
        elif action == "remove":
            if not item_id:
                raise ValueError("item_id is required for 'remove' action")
            
            # Delete packing item
            cursor.execute("""
                DELETE FROM packing_items
                WHERE item_id = %s AND user_id = %s AND trip_id = %s
                RETURNING item_id, packing_item
            """, (item_id, user_id, trip_id))
            
            deleted_item = cursor.fetchone()
            conn.commit()
            
            if deleted_item:
                return {
                    "action": "remove",
                    "success": True,
                    "message": f"Packing item '{deleted_item['packing_item']}' removed",
                    "item": dict(deleted_item)
                }
            else:
                return {
                    "action": "remove",
                    "success": False,
                    "message": f"Packing item {item_id} not found or does not belong to this user/trip"
                }
        
        elif action == "replace":
            if not item_id or not new_packing_item:
                raise ValueError("item_id and new_packing_item are required for 'replace' action")
            
            # Update packing item
            cursor.execute("""
                UPDATE packing_items
                SET packing_item = %s, reasoning = %s
                WHERE item_id = %s AND user_id = %s AND trip_id = %s
                RETURNING item_id, trip_id, user_id, date, packing_item, reasoning
            """, (new_packing_item, reasoning, item_id, user_id, trip_id))
            
            updated_item = cursor.fetchone()
            conn.commit()
            
            if updated_item:
                return {
                    "action": "replace",
                    "success": True,
                    "message": f"Packing item {item_id} replaced with '{new_packing_item}'",
                    "item": dict(updated_item)
                }
            else:
                return {
                    "action": "replace",
                    "success": False,
                    "message": f"Packing item {item_id} not found or does not belong to this user/trip"
                }
        
        else:
            raise ValueError(f"Invalid action: {action}. Must be 'add', 'remove', or 'replace'")
        
    except Exception as e:
        conn.rollback()
        logger.error(f"Error in manage_packing_list: {e}")
        raise
    finally:
        cursor.close()
        conn.close()

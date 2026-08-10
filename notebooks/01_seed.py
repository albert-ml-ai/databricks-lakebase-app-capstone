#!/usr/bin/env python3
"""
ONE-TIME SEED DATA SCRIPT - DO NOT RUN IN PRODUCTION OR DEPLOYMENT PIPELINE

notebook to create tables in lakebase and populate them with sample data = deterministic bootstrap, run once.
-	Create all 7 Lakebase tables if they don't exist.
    -	users
    -	trips
    -	destinations
    -	activities
    -	itinerary_items
    -	weather_snapshots
    -	packing_items
-	creates in users table in lakebase a single user with notes/preferences (if not exists)
-	creates in trips table in lakebase a single user-trip (if not exists)

DO NOT:
- Include this in app.py startup logic
- Run this automatically during deployment
- Commit this as part of the application runtime

TO USE:
1. Set Lakebase connection parameters below
2. Run this script manually: python 01_seed.py
3. The script is idempotent - it checks for existing tables & data before inserting
"""

import logging
import sys
import os
from datetime import datetime, timedelta

import psycopg2
from psycopg2.extras import execute_values

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

import base64
from urllib.parse import urlparse

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()


def get_lakebase_url() -> str:
    secret = w.secrets.get_secret(scope="database", key="lakebase-url")
    return base64.b64decode(secret.value).decode("utf-8")


lakebase_url = get_lakebase_url()
parsed = urlparse(lakebase_url)

# Extract connection details directly from the secret URL
db_host = parsed.hostname
db_port = parsed.port or 5432
db_name = parsed.path.lstrip('/')
db_user = parsed.username
db_password = parsed.password

print(f"Connection details:")
print(f"  Host: {db_host}:{db_port}")
print(f"  Database: {db_name}")
print(f"  User: {db_user}")
print(f"  Using raw credentials from secret (no OAuth)")


def get_connection():
    """Create and return a psycopg2 connection to Lakebase."""
    return psycopg2.connect(
        host=db_host,
        port=db_port,
        dbname=db_name,
        user=db_user,
        password=db_password,
        sslmode='require'
    )


def create_tables():
    """Create all required Lakebase tables if they don't exist."""
    logger.info("Creating Lakebase tables...")
    
    conn = get_connection()
    try:
        cursor = conn.cursor()
        
        # Check if pgvector extension is available
        logger.info("Checking pgvector extension availability...")
        cursor.execute("SELECT * FROM pg_available_extensions WHERE name = 'vector'")
        vector_available = cursor.fetchone()
        
        if not vector_available:
            raise RuntimeError(
                "pgvector extension is not available on this Lakebase instance. "
                "Please ensure your Lakebase project is running Postgres 17 with pgvector support."
            )
        
        logger.info("✓ pgvector extension is available")
        
        # Enable pgvector extension if not already enabled
        logger.info("Enabling pgvector extension...")
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
        logger.info("✓ pgvector extension enabled")
        
        # 1. users table - stores user info and preferences with embeddings
        logger.info("Creating users table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                name TEXT,
                preferences TEXT,
                preferences_embedding VECTOR(384),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 2. destinations table - stores location descriptions with embeddings
        logger.info("Creating destinations table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS destinations (
                location TEXT PRIMARY KEY,
                description TEXT,
                city_info JSONB,
                description_embedding VECTOR(384),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 3. activities table - stores attraction information with embeddings
        logger.info("Creating activities table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activities (
                activity_id SERIAL PRIMARY KEY,
                location TEXT NOT NULL REFERENCES destinations(location),
                name TEXT NOT NULL,
                activity_type TEXT,
                description TEXT,
                requirements TEXT,
                activity_embedding VECTOR(384),
                requirements_embedding VECTOR(384),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(location, name)
            )
        """)
        
        # 4. trips table - stores user trip information
        logger.info("Creating trips table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trips (
                trip_id SERIAL PRIMARY KEY,
                trip_name TEXT NOT NULL,
                user_id TEXT NOT NULL REFERENCES users(user_id),
                location TEXT NOT NULL REFERENCES destinations(location),
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(trip_name, user_id)
            )
        """)
        
        # 5. weather_snapshots table - stores weather AND air quality data for date/hour/location
        logger.info("Creating weather_snapshots table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS weather_snapshots (
                snapshot_id SERIAL PRIMARY KEY,
                location TEXT NOT NULL REFERENCES destinations(location),
                date DATE NOT NULL,
                hour INTEGER NOT NULL,
                temperature DECIMAL(5,2),
                conditions TEXT,
                precipitation DECIMAL(5,2),
                wind_speed DECIMAL(5,2),
                weather_data JSONB,
                -- Air quality fields (merged from air_quality_snapshots)
                aqi INTEGER,
                pm2_5 DECIMAL(5,2),
                pm10 DECIMAL(5,2),
                uv_index DECIMAL(5,2),
                alder_pollen DECIMAL(5,2),
                birch_pollen DECIMAL(5,2),
                grass_pollen DECIMAL(5,2),
                mugwort_pollen DECIMAL(5,2),
                ragweed_pollen DECIMAL(5,2),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, hour, location)
            )
        """)
        
        # 6. itinerary_items table - stores planned activities per day
        logger.info("Creating itinerary_items table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS itinerary_items (
                item_id SERIAL PRIMARY KEY,
                trip_id INTEGER NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(user_id),
                date DATE NOT NULL,
                activity_id INTEGER NOT NULL REFERENCES activities(activity_id),
                time_slot TEXT,
                reasoning TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, user_id, activity_id)
            )
        """)
        
        # 7. packing_items table - stores packing suggestions per day
        logger.info("Creating packing_items table...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS packing_items (
                item_id SERIAL PRIMARY KEY,
                trip_id INTEGER NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(user_id),
                date DATE NOT NULL,
                packing_item TEXT NOT NULL,
                reasoning TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, user_id, packing_item)
            )
        """)
        
        # Create vector indexes using HNSW for efficient similarity search
        logger.info("Creating vector indexes...")
        
        # HNSW index for user preferences embeddings
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS users_preferences_embedding_idx 
            ON users USING hnsw (preferences_embedding vector_cosine_ops)
        """)
        logger.info("✓ Created index: users_preferences_embedding_idx")
        
        # HNSW index for destination description embeddings
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS destinations_description_embedding_idx 
            ON destinations USING hnsw (description_embedding vector_cosine_ops)
        """)
        logger.info("✓ Created index: destinations_description_embedding_idx")
        
        # HNSW index for activity embeddings
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS activities_activity_embedding_idx 
            ON activities USING hnsw (activity_embedding vector_cosine_ops)
        """)
        logger.info("✓ Created index: activities_activity_embedding_idx")
        
        # HNSW index for activity requirements embeddings
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS activities_requirements_embedding_idx 
            ON activities USING hnsw (requirements_embedding vector_cosine_ops)
        """)
        logger.info("✓ Created index: activities_requirements_embedding_idx")
        
        conn.commit()
        logger.info("✅ All tables and vector indexes created successfully")
        
    except Exception as e:
        conn.rollback()
        logger.error(f"✗ Failed to create tables: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


def seed_sample_data():
    """Insert sample user and trip data."""
    logger.info("Seeding sample data...")
    
    conn = get_connection()
    try:
        cursor = conn.cursor()
        
        # Insert sample user (if not exists)
        sample_user_id = "user_001"
        sample_email = "traveler@example.com"
        sample_preferences = "I enjoy outdoor activities, local cuisine, and historical sites. Prefer morning activities and vegetarian food options."
        
        cursor.execute("""
            INSERT INTO users (user_id, email, name, preferences)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (user_id) DO NOTHING
            RETURNING user_id
        """, (sample_user_id, sample_email, "Sample Traveler", sample_preferences))
        
        user_inserted = cursor.fetchone()
        if user_inserted:
            logger.info(f"✓ Inserted sample user: {sample_user_id}")
        else:
            logger.info(f"ℹ User {sample_user_id} already exists")
        
        # Insert sample destination (Amsterdam)
        sample_location = "Amsterdam"
        sample_description = None
        
        cursor.execute("""
            INSERT INTO destinations (location, description)
            VALUES (%s, %s)
            ON CONFLICT (location) DO NOTHING
            RETURNING location
        """, (sample_location, sample_description))
        
        dest_inserted = cursor.fetchone()
        if dest_inserted:
            logger.info(f"✓ Inserted sample destination: {sample_location}")
        else:
            logger.info(f"ℹ Destination {sample_location} already exists")
        
        # Insert sample trip (if not exists)
        sample_trip_name = "Amsterdam Summer Trip 2026"
        start_date = datetime.now() + timedelta(days=30)
        end_date = start_date + timedelta(days=4)
        
        cursor.execute("""
            INSERT INTO trips (trip_name, user_id, location, start_date, end_date)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (trip_name, user_id) DO NOTHING
            RETURNING trip_id
        """, (sample_trip_name, sample_user_id, sample_location, start_date, end_date))
        
        trip_inserted = cursor.fetchone()
        if trip_inserted:
            logger.info(f"✓ Inserted sample trip: {sample_trip_name}")
        else:
            logger.info(f"ℹ Trip '{sample_trip_name}' for user {sample_user_id} already exists")
        
        conn.commit()
        logger.info("\n✅ Seed data complete!")
        
    except Exception as e:
        conn.rollback()
        logger.error(f"✗ Failed to seed data: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


def verify_setup():
    """Verify tables and data were created successfully."""
    logger.info("\nVerifying setup...")
    
    conn = get_connection()
    try:
        cursor = conn.cursor()
        
        tables = ['users', 'destinations', 'activities', 'trips', 'weather_snapshots', 'itinerary_items', 'packing_items']
        
        for table in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            logger.info(f"  {table}: {count} rows")
        
    except Exception as e:
        logger.error(f"✗ Verification failed: {e}")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    try:
        logger.info("Starting Lakebase setup...\n")
        create_tables()
        seed_sample_data()
        verify_setup()
        logger.info("\n🎉 Setup complete! Your Lakebase database is ready.")
    except KeyboardInterrupt:
        logger.info("\n⚠ Setup interrupted by user.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n❌ Setup failed: {e}")
        sys.exit(1)

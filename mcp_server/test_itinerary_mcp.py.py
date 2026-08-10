# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "5"
# ///
# DBTITLE 1,Test Itinerary MCP - Query Embeddings & Tools
# MAGIC %md
# MAGIC # Test Itinerary MCP Server - Backend Functions
# MAGIC
# MAGIC **What this tests:** This notebook tests the **backend broker functions** (`itinerary_broker.py`), NOT the MCP server tools.
# MAGIC
# MAGIC **Architecture:**
# MAGIC - **Backend**: `manage_itinerary()`, `manage_packing_list()` ← This notebook tests these
# MAGIC - **MCP Server**: `add_activity()`, `remove_activity()`, `move_activity()`, `add_packing_item()`, `remove_packing_item()`, `replace_packing_item()` ← 6 tools exposed to LLM
# MAGIC - **LLM (Llama 3.3)**: Calls the 6 simple single-purpose MCP tools
# MAGIC
# MAGIC The MCP tools are thin wrappers that call the backend functions tested here.
# MAGIC
# MAGIC ## Tests:
# MAGIC 1. Query embedding generation
# MAGIC 2. Activity search with vector similarity
# MAGIC 3. Trip context retrieval
# MAGIC 4. Add activity (via manage_itinerary backend)
# MAGIC 5. Remove activity (via manage_itinerary backend)
# MAGIC 6. Add packing item (via manage_packing_list backend)
# MAGIC 7. Remove packing item (via manage_packing_list backend)

# COMMAND ----------

# DBTITLE 1,Install dependencies
# MAGIC %pip install -q sentence-transformers

# COMMAND ----------

# DBTITLE 1,Test query embedding generation
import sys
sys.path.insert(0, '/Workspace/Users/ai.albert@tuta.com/databricks-lakebase-app-capstone/mcp_server')

# Test import and embedding generation
from itinerary_broker import generate_query_embedding

# Test with a sample query
test_query = "outdoor museums"
print(f"Testing query embedding for: '{test_query}'")
print()

embedding = generate_query_embedding(test_query)

print(f"✅ Successfully generated embedding!")
print(f"   Embedding dimension: {len(embedding)}")
print(f"   First 5 values: {embedding[:5]}")
print(f"   Data type: {type(embedding)}")
print()

# Test with a different query
test_query2 = "vegetarian restaurants near canals"
print(f"Testing another query: '{test_query2}'")
embedding2 = generate_query_embedding(test_query2)
print(f"✅ Successfully generated second embedding!")
print(f"   Embedding dimension: {len(embedding2)}")
print(f"   First 5 values: {embedding2[:5]}")

# COMMAND ----------

# DBTITLE 1,Check database schema
from itinerary_broker import get_lakebase_connection

conn = get_lakebase_connection()
cursor = conn.cursor()

# Get trips table columns
cursor.execute("""
    SELECT column_name, data_type 
    FROM information_schema.columns 
    WHERE table_name = 'trips'
    ORDER BY ordinal_position
""")

print("=== TRIPS table schema ===")
for row in cursor.fetchall():
    print(f"  {row[0]:<25} {row[1]}")

print()

# Get users table columns
cursor.execute("""
    SELECT column_name, data_type 
    FROM information_schema.columns 
    WHERE table_name = 'users'
    ORDER BY ordinal_position
""")

print("=== USERS table schema ===")
for row in cursor.fetchall():
    print(f"  {row[0]:<25} {row[1]}")

cursor.close()
conn.close()

# COMMAND ----------

# DBTITLE 1,Verify test data was created
from itinerary_broker import get_lakebase_connection
import psycopg2.extras

conn = get_lakebase_connection()
cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

# Check user
cursor.execute("SELECT * FROM users WHERE user_id = 'user_001'")
user = cursor.fetchone()
print("User:")
if user:
    print(f"  user_id: {user['user_id']}")
    print(f"  email: {user['email']}")
    print(f"  name: {user['name']}")
else:
    print("  NOT FOUND")

print()

# Check trip
cursor.execute("SELECT * FROM trips WHERE trip_id = 4")
trip = cursor.fetchone()
print("Trip:")
if trip:
    print(f"  trip_id: {trip['trip_id']}")
    print(f"  user_id: {trip['user_id']}")
    print(f"  trip_name: {trip['trip_name']}")
    print(f"  location: {trip['location']}")
else:
    print("  NOT FOUND")

cursor.close()
conn.close()

# COMMAND ----------

# DBTITLE 1,Test search_activities with vector search
from itinerary_broker import search_activities
from datetime import datetime

# Test activity search with semantic similarity
print("=== Testing search_activities ===")
print()

try:
    # Search for outdoor activities
    # Date parameter is required (used for future weather context)
    search_date = datetime.now().strftime("%Y-%m-%d")
    
    results = search_activities(
        user_id="user_001",  # user_id is TEXT in the database
        trip_id=4,
        date=search_date,
        query="outdoor museums",
        limit=5
    )
    
    print(f"✅ Found {len(results['activities'])} activities")
    print(f"   Trip location: {results['trip_destination']}")
    print()
    
    for i, activity in enumerate(results['activities'][:3], 1):
        print(f"{i}. {activity['name']} ({activity['activity_type']})")
        print(f"   Similarity score: {activity['similarity_score']:.3f}")
        print(f"   Description: {activity['description'][:100]}...")
        print()
        
except Exception as e:
    print(f"❌ Error: {e}")

# COMMAND ----------

# DBTITLE 1,Test get_trip_context
from itinerary_broker import get_trip_context

print("=== Testing get_trip_context ===")
print()

try:
    search_date = datetime.now().strftime("%Y-%m-%d")
    context = get_trip_context(user_id="user_001", trip_id=4, date=search_date)
    
    print(f"✅ Retrieved trip context")
    print(f"   Trip: {context['trip']['location']}")
    print(f"   Dates: {context['trip']['start_date']} to {context['trip']['end_date']}")
    print(f"   Itinerary items: {len(context['existing_itinerary'])}")
    print(f"   Packing items: {len(context.get('packing_items', []))}")
    print()
    
    if context['existing_itinerary']:
        print("Upcoming activities:")
        for item in context['existing_itinerary'][:3]:
            print(f"  - {item['activity_name']} at {item['scheduled_time']}")
    
except Exception as e:
    print(f"❌ Error: {e}")

# COMMAND ----------

# DBTITLE 1,Test manage_itinerary (add activity)
from itinerary_broker import manage_itinerary
from datetime import datetime, timedelta

print("=== Testing add_activity ===")
print()

try:
    # Add an activity to the itinerary using the backend function
    scheduled_time = datetime.now() + timedelta(days=2, hours=10)
    
    result = manage_itinerary(
        action="add",
        user_id="user_001",
        trip_id=4,
        date=scheduled_time.date(),
        activity_id=1,  # Assuming this activity exists
        time_slot=scheduled_time.isoformat(),
        reasoning="Testing add_activity from notebook"
    )
    
    print(f"✅ Added activity to itinerary")
    print(f"   Itinerary item ID: {result['item']['item_id']}")
    print(f"   Activity: {result['item']['activity_id']}")
    print(f"   Scheduled: {result['item']['time_slot']}")
    print(f"   Status: {result['success']}")
    print()
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,update item_id
from itinerary_broker import manage_itinerary
from datetime import datetime, timedelta

print("=== Testing remove_activity ===")
print()

try:
    # Remove an activity from the itinerary using the backend function
    scheduled_time = datetime.now() + timedelta(days=2, hours=10)
    
    result = manage_itinerary(
        action="remove",
        user_id="user_001",
        trip_id=4,
        date=scheduled_time.date(),
        item_id=4
    )
    
    if result['success']:
        print(f"✅ Removed activity from itinerary")
    else:
        print(f"❌ Failed to remove activity from itinerary")
        raise Exception("Failed to remove activity from itinerary")
    
    print(f"   Itinerary item ID: {result['item']['item_id']}")
    print(f"   Activity: {result['item']['activity_id']}")
    print(f"   Status: {result['success']}")
    print()
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,Test manage_packing_list
from itinerary_broker import manage_packing_list

print("=== Testing add_packing_item ===")
print()

try:
    # Add items to packing list using the backend function
    packing_item = "sunscreen, toiletries, camera"
    
    search_date = datetime.now().strftime("%Y-%m-%d")
    result = manage_packing_list(
        action="add",
        user_id="1",
        trip_id=1,
        date=search_date,
        packing_item=packing_item,
        reasoning="Testing add_packing_item from notebook"
    )
    
    print(f"✅ Added {packing_item} to packing list")
    print(f"   Packing list item ID: {result['item']['item_id']}")
    print(f"   Packing item: {result['item']['packing_item']}")
    print(f"   Succeeded: {result['success']}")
    print()

except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,update the item_id
from itinerary_broker import manage_packing_list

print("=== Testing remove_packing_item ===")
print()

try:
    # Remove item from packing list using the backend function
    item_id = 3
    
    search_date = datetime.now().strftime("%Y-%m-%d")
    result = manage_packing_list(
        action="remove",
        user_id="1",
        trip_id=1,
        date=search_date,
        item_id=item_id
    )
    
    if result['success']:
        print(f"✅ Removed packing item {packing_item}")
    else:
        print(f"❌ Failed to remove packing item")
        raise Exception("Failed to remove packing item")
    
    print(f"   Packing list item ID: {result['item']['item_id']}")
    print(f"   Packing item: {result['item']['packing_item']}")
    print(f"   Succeeded:: {result['success']}")
    print()

    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "5"
# ///
# MAGIC %pip uninstall -y psycopg2 psycopg2-binary
# MAGIC %pip install -q 'databricks-sdk>=0.118.0' requests pandas

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

# DBTITLE 1,Setup and imports
import requests
import json
import psycopg2
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

print("Testing Wikipedia Geosearch API for attractions")

# COMMAND ----------

# DBTITLE 1,Get database connection from secrets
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

# COMMAND ----------

import psycopg2
DESTINATIONS_TABLE = "destinations"
print(f"Testing connection to {db_host}:{db_port}/{db_name}")
print(f"Using OAuth token authentication as user: {db_user}\n")

# Test psycopg3 connection with OAuth token
try:
    conn = psycopg2.connect(
        host=db_host,
        port=db_port,
        dbname=db_name,
        user=db_user,
        password=db_password,
        sslmode='require',
        connect_timeout=10
    )
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM {DESTINATIONS_TABLE}")
    count = cursor.fetchone()[0]
    print(f"✅ Connection successful! Found {count} rows in {DESTINATIONS_TABLE}")
    
    cursor.execute(f"SELECT * FROM {DESTINATIONS_TABLE} LIMIT 5")
    rows = cursor.fetchall()
    colnames = [desc[0] for desc in cursor.description]
    print(f"\nColumns: {colnames}")
    for row in rows:
        print(row)
    
    cursor.close()
    conn.close()
    print("\n✅ psycopg3 with OAuth authentication working correctly!")
except Exception as e:
    import traceback
    print(f"❌ Connection failed: {e}")
    print(f"\nFull traceback:")
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,Get coordinates for test cities
# Connect and get coordinates for Amsterdam and Utrecht
conn = psycopg2.connect(
    host=db_host,
    port=db_port,
    dbname=db_name,
    user=db_user,
    password=db_password,
    sslmode='require'
)

try:
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT location, 
               (city_info->>'latitude')::decimal as latitude, 
               (city_info->>'longitude')::decimal as longitude 
        FROM destinations 
        WHERE location IN ('Amsterdam', 'Utrecht')
    """)
    
    cities = cursor.fetchall()
    
    print(f"Retrieved coordinates for {len(cities)} cities:\n")
    for city, lat, lon in cities:
        print(f"  {city}: ({lat}, {lon})")
    
    cursor.close()
    conn.close()
    
except Exception as e:
    print(f"✗ Database error: {e}")
    raise

# COMMAND ----------



# COMMAND ----------

# DBTITLE 1,Test geosearch API with different radii
# Test geosearch API with different parameters
WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"

print("\n" + "="*80)
print("Testing Wikipedia Geosearch API")
print("="*80 + "\n")

for city, lat, lon in cities:
    print(f"\n{'='*60}")
    print(f"Testing {city} ({lat}, {lon})")
    print(f"{'='*60}")
    
    # Test different radii
    for radius in [5000, 10000]:
        try:
            params = {
                "action": "query",
                "list": "geosearch",
                "gscoord": f"{lat}|{lon}",
                "gsradius": radius,
                "gslimit": 500,
                "gsnamespace": 0,  # Main namespace only
                "format": "json"
            }
            
            headers = {
                "User-Agent": "DatabricksTravelApp/1.0 (contact@databricks.com)"
            }
            
            resp = requests.get(WIKIPEDIA_API_URL, params=params, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            
            results = data.get("query", {}).get("geosearch", [])
            
            print(f"\n  Radius {radius}m: found {len(results)} pages")
            
            # Show first few results
            if results:
                print(f"  Sample results:")
                for i, result in enumerate(results[:5]):
                    title = result.get("title", "")
                    dist = result.get("dist", 0)
                    print(f"    {i+1}. {title} ({dist:.0f}m away)")
                    
        except Exception as e:
            print(f"  ✗ Error with radius {radius}m: {e}")

# COMMAND ----------

# DBTITLE 1,Get detailed extracts for attractions
# For Amsterdam with 10km radius, get detailed extracts
print("\n" + "="*80)
print("Getting detailed extracts for Amsterdam attractions (10km radius)")
print("="*80 + "\n")

amsterdam_coords = next((lat, lon) for city, lat, lon in cities if city == 'Amsterdam')
lat, lon = amsterdam_coords[0], amsterdam_coords[1]

# Get geosearch results
params = {
    "action": "query",
    "list": "geosearch",
    "gscoord": f"{lat}|{lon}",
    "gsradius": 10000,
    "gslimit": 500,
    "gsnamespace": 0,
    "format": "json"
}

headers = {
    "User-Agent": "DatabricksTravelApp/1.0 (contact@databricks.com)"
}

resp = requests.get(WIKIPEDIA_API_URL, params=params, headers=headers, timeout=30)
data = resp.json()
results = data.get("query", {}).get("geosearch", [])

print(f"Found {len(results)} pages total")

# Get extracts for first 10 results
if results:
    page_ids = [str(r["pageid"]) for r in results[:10]]
    
    extract_params = {
        "action": "query",
        "format": "json",
        "pageids": "|".join(page_ids),
        "prop": "extracts",
        "exintro": True,
        "explaintext": True
    }
    
    resp = requests.get(WIKIPEDIA_API_URL, params=extract_params, headers=headers, timeout=30)
    extract_data = resp.json()
    
    pages = extract_data.get("query", {}).get("pages", {})
    
    print(f"\nSample attractions with extracts:\n")
    for i, (page_id, page) in enumerate(pages.items()):
        title = page.get("title", "")
        extract = page.get("extract", "")
        
        print(f"{i+1}. {title}")
        print(f"   Extract: {extract[:200]}..." if len(extract) > 200 else f"   Extract: {extract}")
        print()

# COMMAND ----------

# DBTITLE 1,Filter attractions by relevance
# Filter to get only tourism-relevant attractions
print("\n" + "="*80)
print("Filtering for tourism-relevant attractions")
print("="*80 + "\n")

# Keywords that suggest a page is tourism-relevant
TOURISM_KEYWORDS = [
    'museum', 'gallery', 'church', 'cathedral', 'palace', 'castle',
    'park', 'garden', 'square', 'monument', 'tower', 'bridge',
    'zoo', 'aquarium', 'theater', 'theatre', 'concert', 'stadium',
    'market', 'shopping', 'restaurant', 'cafe', 'street',
    'historic', 'heritage', 'cultural', 'art', 'architecture',
    'tourist', 'attraction', 'landmark', 'site'
]

# Get all geosearch results for Amsterdam
params = {
    "action": "query",
    "list": "geosearch",
    "gscoord": f"{lat}|{lon}",
    "gsradius": 10000,
    "gslimit": 500,
    "gsnamespace": 0,
    "format": "json"
}

resp = requests.get(WIKIPEDIA_API_URL, params=params, headers=headers, timeout=30)
data = resp.json()
results = data.get("query", {}).get("geosearch", [])

print(f"Total geosearch results: {len(results)}")

# Filter by title keywords
filtered_results = []
for result in results:
    title = result.get("title", "").lower()
    if any(keyword in title for keyword in TOURISM_KEYWORDS):
        filtered_results.append(result)

print(f"After keyword filtering: {len(filtered_results)} attractions")

# Show filtered results
print(f"\nFiltered attractions:")
for i, result in enumerate(filtered_results[:15]):
    title = result.get("title", "")
    dist = result.get("dist", 0)
    print(f"  {i+1}. {title} ({dist:.0f}m away)")

# COMMAND ----------

# Filter to get only tourism-relevant attractions
print("\n" + "="*80)
print("Filtering for tourism-relevant attractions")
print("="*80 + "\n")

# Keywords that suggest a page is tourism-relevant
TOURISM_KEYWORDS = [
    'museum', 'gallery', 'church', 'cathedral', 'palace', 'castle',
    'park', 'garden', 'square', 'monument', 'tower', 'bridge',
    'zoo', 'aquarium', 'theater', 'theatre', 'concert', 'stadium',
    'market', 'shopping', 'restaurant', 'cafe', 'street',
    'historic', 'heritage', 'cultural', 'art', 'architecture',
    'tourist', 'attraction', 'landmark', 'site'
]


utrecht_coords = next((lat, lon) for city, lat, lon in cities if city == 'Utrecht')
lat, lon = utrecht_coords[0], utrecht_coords[1]

# Get all geosearch results for Utrecht
params = {
    "action": "query",
    "list": "geosearch",
    "gscoord": f"{lat}|{lon}",
    "gsradius": 10000,
    "gslimit": 500,
    "gsnamespace": 0,
    "format": "json"
}

resp = requests.get(WIKIPEDIA_API_URL, params=params, headers=headers, timeout=30)
data = resp.json()
results = data.get("query", {}).get("geosearch", [])

print(f"Total geosearch results: {len(results)}")

# Filter by title keywords
filtered_results = []
for result in results:
    title = result.get("title", "").lower()
    if any(keyword in title for keyword in TOURISM_KEYWORDS):
        filtered_results.append(result)

print(f"After keyword filtering: {len(filtered_results)} attractions")

# Show filtered results
print(f"\nFiltered attractions:")
for i, result in enumerate(filtered_results[:15]):
    title = result.get("title", "")
    dist = result.get("dist", 0)
    print(f"  {i+1}. {title} ({dist:.0f}m away)")
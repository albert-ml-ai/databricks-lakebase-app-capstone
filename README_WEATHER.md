# Weather Alert RAG Pipeline

A complete retrieval-augmented generation (RAG) pipeline for NOAA/NWS weather alerts, built on Databricks Lakebase (Postgres) with pgvector for semantic search.

## 1. Data Source Selection

I chose the **National Weather Service (NWS) API** over Climate Prediction Center (CPC) and OpenWeatherMap for the following reasons:

### Why NWS?

* **Embeddings-first focus**: NWS delivers structured JSON with rich natural-language fields (headline, description, instruction), making it ideal for testing embedding quality, pgvector retrieval, and semantic search without complex source-integration overhead.
* **No authentication required**: The NWS API is completely open and requires no API key, simplifying the pipeline and eliminating rate-limit concerns for this demo.
* **Structured, clean data**: Each alert arrives as a GeoJSON feature with consistent properties — no HTML parsing, no GRIB2 decoding, no format normalization needed.

### Trade-offs vs. Alternatives

* **CPC**: Offers diverse climate discussion products (outlooks, hazards, summaries), but each product type has different structure and formats (HTML, plain text, GRIB2). Good for production climate monitoring, but adds integration complexity that distracts from the RAG pipeline itself.
* **OpenWeatherMap**: Rich numeric data (temperature, pressure, wind speed) but requires an API key and paid tier for bulk access. Most fields are quantitative rather than narrative, making it less suitable for testing natural-language embeddings and retrieval.

### Known Limitation

NWS active alerts have a **7-day rolling window** — older alerts are not available via the `/alerts/active` endpoint. This is acceptable for a real-time alerting demo but limits historical analysis. See "Future Improvements" below for mitigation strategies.

---

## 2. Schema Decisions

### Table Architecture

The pipeline uses **three tables** to separate concerns and optimize for different retrieval patterns:

#### `weather_documents` (01_setup_weather_documents_table.sql)

Stores the raw weather alert data fetched from NWS. This is the **source of truth** for all alert metadata.

**Key columns:**
* `id` (TEXT, PRIMARY KEY): NWS alert identifier (e.g., `urn:oid:2.49.0.1.840.0...`)
* `location` (TEXT): Human-readable area description (e.g., "San Francisco Bay Area")
* `headline` (TEXT): Short alert summary (e.g., "Wind Advisory until 10 PM PST")
* `description` (TEXT): Full alert narrative — typically 500-2000 characters
* `instruction` (TEXT): Recommended actions for the public
* `severity`, `urgency`, `certainty` (TEXT): NWS alert classification
* `event`, `category` (TEXT): Event type (e.g., "Wind Advisory", "Severe Thunderstorm Warning")
* `sent`, `effective`, `ends` (TIMESTAMPTZ): Alert lifecycle timestamps
* `polygon` (JSONB): GeoJSON coordinates for the affected area
* `payload` (JSONB): Complete original NWS feature object for auditability
* `synced_at` (TIMESTAMPTZ): When this record was last fetched

**Design rationale:**
* Store the entire NWS payload so the pipeline can be extended with new fields without re-ingestion.
* Use `TIMESTAMPTZ` for all time fields to handle timezone-aware queries.
* `ON CONFLICT (id) DO UPDATE` keeps data fresh when alerts are updated (e.g., severity changes, expiration extended).

#### `weather_documents_embeddings` (02_setup_weather_documents_embeddings_table.sql)

One embedding vector **per alert**, computed from the `headline` field. Optimized for **fast semantic search** across all active alerts.

**Key columns:**
* `id` (TEXT, PRIMARY KEY, FK → `weather_documents.id`): Alert ID
* `headline` (TEXT): Denormalized for result display without JOIN
* `embedding` (VECTOR(384)): Headline embedding (384-dim for `all-MiniLM-L6-v2`)
* `model_name` (TEXT): Embedding model used (for future re-embedding)
* `embedded_at` (TIMESTAMPTZ): When the embedding was computed

**Design rationale:**
* Headlines are short (typically < 100 chars), so one vector per alert is efficient.
* Denormalize `headline` and `location` to avoid JOINs during retrieval.
* Store `model_name` so we can detect when embeddings need recomputation (e.g., after a model upgrade).

#### `weather_documents_chunk_embeddings` (03_setup_weather_documents_chunk_embeddings_table.sql)

One embedding vector **per description chunk**. Handles long-form alert text that exceeds the embedding model's context window.

**Key columns:**
* `id` (TEXT, PRIMARY KEY): Composite key `{document_id}_{chunk_index}` (e.g., `urn:oid:...0`)
* `document_id` (TEXT, FK → `weather_documents.id`): Parent alert ID
* `chunk_index` (INTEGER): Zero-based chunk position within the description
* `chunk_text` (TEXT): The actual text chunk (~800 chars)
* `embedding` (VECTOR(384)): Chunk embedding
* `model_name` (TEXT), `embedded_at` (TIMESTAMPTZ): Same as above

**Design rationale:**
* Many NWS descriptions exceed 512 tokens (the context limit of `all-MiniLM-L6-v2`). Chunking ensures every part of the description is searchable.
* Overlapping chunks (800 char window, 100 char overlap) prevent semantic splits at chunk boundaries.
* Composite PK allows efficient upsert during re-embedding.

### Chunking Parameters

* **Chunk size**: 800 characters
* **Chunk overlap**: 100 characters
* **Rationale**: NWS descriptions average 1000-1500 chars. 800-char chunks with 100-char overlap balance:
  * Keeping related sentences together (semantic coherence)
  * Staying under the 512-token model limit (~640 chars for English)
  * Providing context across chunk boundaries (overlap)

### Embedding Model

* **Model**: `sentence-transformers/all-MiniLM-L6-v2`
* **Dimensions**: 384
* **Rationale**:
  * Excellent quality-to-speed ratio for semantic search
  * Small footprint (80MB) — fast downloads and inference on Databricks Serverless
  * 384 dimensions fit comfortably in pgvector's HNSW index (good for < 1M vectors)
  * Trained on diverse text, performs well on weather narratives without fine-tuning

**Alternative models** are supported via the notebook widget — the schema dynamically adjusts `EMBEDDING_DIM` based on the model name (see cell 6).

---

## 3. How to Run the Pipeline End-to-End

### Prerequisites

1. **Lakebase Postgres database** with connection URL stored in Databricks secret:
   ```bash
   # Store base64-encoded connection string
   databricks secrets put-secret database lakebase-url
   # Format: postgresql://role:password@host:5432/dbname?sslmode=require
   ```

2. **pgvector extension** enabled (automatically included in Lakebase Postgres).

### Step 1: Create Tables

Run the three SQL setup scripts **in order** against your Lakebase database:

```bash
# 1. Create the raw alerts table
psql $LAKEBASE_URL -f sql/01_setup_weather_documents_table.sql

# 2. Create the headline embeddings table
# (Replace {{EMBEDDING_DIM}} with 384 before running)
psql $LAKEBASE_URL -f sql/02_setup_weather_documents_embeddings_table.sql

# 3. Create the chunk embeddings table
# (Replace {{EMBEDDING_DIM}} with 384 before running)
psql $LAKEBASE_URL -f sql/03_setup_weather_documents_chunk_embeddings_table.sql
```

Or run them via any Postgres client (DBeaver, pgAdmin, etc.).

### Step 2: Run the Ingestion Notebook

Open `notebooks/ingest_weather_alert_embeddings` and **run all cells**.

The notebook:
1. Fetches active alerts from NWS for configured states (CA, NY, FL, TX by default)
2. Upserts alerts into `weather_documents` (updates existing alerts with fresh data)
3. Computes headline embeddings **only for new/updated alerts** (incremental)
4. Upserts headline embeddings into `weather_documents_embeddings`
5. Chunks descriptions and computes chunk embeddings **only for new/updated alerts**
6. Upserts chunk embeddings into `weather_documents_chunk_embeddings`

**Performance**: First run processes all alerts (~2-3 minutes for 200-300 alerts). Subsequent runs are incremental and typically complete in 30-45 seconds.

### Step 3: Test Semantic Search

Query the embeddings tables to verify the pipeline:

```sql
-- Check raw alerts
SELECT COUNT(*), MAX(synced_at) FROM weather_documents;

-- Check headline embeddings
SELECT COUNT(*), MAX(embedded_at) FROM weather_documents_embeddings;

-- Check chunk embeddings
SELECT COUNT(*), MAX(embedded_at) FROM weather_documents_chunk_embeddings;

-- Semantic search example (requires embedding a query first)
-- See app.py /weather/search endpoint for full implementation
SELECT 
    id,
    headline,
    location,
    1 - (embedding <=> '[0.1, 0.2, ...]'::vector) AS similarity
FROM weather_documents_embeddings
ORDER BY embedding <=> '[0.1, 0.2, ...]'::vector
LIMIT 10;
```

### Step 4: Integrate with the RAG Application

The Flask app (`app.py`) provides two endpoints:

* **POST /weather/sync**: Triggers the ingestion pipeline (calls NWS API → upserts alerts)
* **POST /weather/search**: Semantic search over headline and chunk embeddings
  ```json
  {
    "query": "high winds in California",
    "limit": 5
  }
  ```

See `app.py` for implementation details.

### Step 5: Schedule Regular Syncs (Optional)

NWS alerts update frequently. To keep embeddings fresh:

**Option A: Databricks Job**
```bash
# Schedule the notebook to run every 30 minutes
databricks jobs create --json '
{
  "name": "Weather Alert Sync",
  "tasks": [{
    "task_key": "sync_weather",
    "notebook_task": {
      "notebook_path": "/Users/<your-email>/databricks-lakebase-app-day-2/notebooks/ingest_weather_alert_embeddings"
    },
    "new_cluster": { ... }
  }],
  "schedule": {
    "quartz_cron_expression": "0 */30 * * * ?",
    "timezone_id": "America/Los_Angeles"
  }
}'
```

**Option B: Cron job calling the API**
```bash
# Add to crontab: sync every 30 minutes
*/30 * * * * curl -X POST https://your-app.com/weather/sync
```

---

## 4. Limitations and Future Improvements

### Current Limitations

1. **7-day rolling window**: NWS `/alerts/active` only returns alerts from the past 7 days. Historical analysis beyond that requires a different approach.

2. **No alert expiration handling**: Expired alerts remain in the database. A cleanup job should periodically remove alerts past their `ends` timestamp.

3. **Geographic coverage**: Currently monitors 4 states (CA, NY, FL, TX). Scaling to all 50 states requires:
   * Respecting NWS rate limits (currently 5 req/min)
   * Potentially switching to bulk endpoints or state grouping

4. **Embedding model is fixed per run**: Changing models requires re-embedding the entire corpus. A migration script would be useful.

5. **No reranking**: Retrieval uses cosine similarity only. A reranker (e.g., cross-encoder) could improve result relevance.

### Future Improvements

#### Historical Alert Archive

Build or integrate a historical alert database:

* **NCEI Storm Events Database**: NOAA's archive of storm data going back decades
  * https://www.ncdc.noaa.gov/stormevents/
  * Download CSV extracts and backfill `weather_documents`
  * Compute embeddings for historical alerts to enable time-series analysis

* **CPC Climate Products**: Supplement NWS alerts with longer-term climate outlooks
  * Weekly/monthly hazard discussions provide context NWS alerts lack
  * Requires custom parsers for HTML/text formats

#### Advanced Retrieval

* **Hybrid search**: Combine vector similarity with keyword/metadata filters:
  ```sql
  WHERE severity IN ('Extreme', 'Severe')
    AND location ILIKE '%California%'
  ORDER BY embedding <=> $query_vector
  ```

* **Reranker**: Pass top-K vector results through a cross-encoder for final ranking.

* **Query expansion**: Use an LLM to generate multiple query phrasings and merge results.

#### Schema Enhancements

* **Geospatial index**: Index the `polygon` column (PostGIS) for location-based retrieval:
  ```sql
  SELECT * FROM weather_documents
  WHERE ST_Contains(ST_GeomFromGeoJSON(polygon), ST_Point(-122.4, 37.8))
  ```

* **Alert changelog**: Track alert updates over time (severity changes, extensions) in a separate table.

#### Operational

* **Monitoring**: Track embedding freshness, sync failures, and query latencies.
* **Alerting**: Notify on pipeline failures or stale data (e.g., `synced_at` > 1 hour old).
* **A/B testing**: Evaluate different embedding models on a held-out relevance set.

---

## Related Files

* **Notebooks**: `notebooks/ingest_weather_alert_embeddings`
* **SQL Setup**: `sql/01_setup_weather_documents_table.sql`, `02_setup_weather_documents_embeddings_table.sql`, `03_setup_weather_documents_chunk_embeddings_table.sql`
* **Application**: `app.py` (Flask endpoints), `weather_client.py` (NWS API client)
* **Configuration**: `databricks.yml` (DAB config)

## References

* [NWS API Documentation](https://www.weather.gov/documentation/services-web-api)
* [pgvector GitHub](https://github.com/pgvector/pgvector)
* [sentence-transformers Documentation](https://www.sbert.net/)
* [NCEI Storm Events Database](https://www.ncdc.noaa.gov/stormevents/)
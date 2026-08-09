# SQL Setup Files for Lakebase

These SQL files must be run manually in your Lakebase Postgres database before running the `ingest_weather_alert_embeddings` notebook.

## Setup Order

### 1. Run `01_setup_weather_documents_table.sql`
Creates the `weather_documents` table for storing raw weather alerts from the National Weather Service (NWS) API.

### 2. Run `02_setup_weather_documents_embeddings_table.sql`
Creates the `weather_documents_embeddings` table for headline embeddings with pgvector support.

**IMPORTANT:** Replace `{{EMBEDDING_DIM}}` with your model's dimension:
* `sentence-transformers/all-MiniLM-L6-v2`: 384
* `sentence-transformers/all-mpnet-base-v2`: 768
* `BAAI/bge-small-en-v1.5`: 384
* `BAAI/bge-base-en-v1.5`: 768
* `BAAI/bge-large-en-v1.5`: 1024

### 3. Run `03_setup_weather_documents_chunk_embeddings_table.sql`
Creates the `weather_documents_chunk_embeddings` table for description content chunks.

**IMPORTANT:** Replace `{{EMBEDDING_DIM}}` with the same dimension as step 2.

## Post-Processing (After Notebook Execution)

### 4. Cast Arrays to Vectors

After the notebook writes embeddings, you need to cast the DOUBLE PRECISION arrays to VECTOR type.

Run these commands in your Lakebase database:

```
UPDATE weather_documents_embeddings SET embedding = embedding::vector WHERE embedding IS NOT NULL;
UPDATE weather_documents_chunk_embeddings SET embedding = embedding::vector WHERE embedding IS NOT NULL;
```

Verify with:
```
SELECT 'weather_documents_embeddings', COUNT(*), COUNT(embedding) FROM weather_documents_embeddings
UNION ALL
SELECT 'weather_documents_chunk_embeddings', COUNT(*), COUNT(embedding) FROM weather_documents_chunk_embeddings;
```

## Why Manual Setup?

The notebook uses **psycopg2** for all database operations. Manual SQL setup is required because:
* pgvector VECTOR type and HNSW indexes must be created in advance
* Extension setup (CREATE EXTENSION vector) requires appropriate permissions
* Pre-creating tables ensures proper schema and constraints

By running setup SQL manually, you get:
* ✅ Proper pgvector VECTOR columns
* ✅ HNSW indexes for fast similarity search  
* ✅ Foreign key constraints for data integrity
* ✅ Idempotent writes (deduplication via ON CONFLICT)
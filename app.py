"""
Databricks Weather App:
- Serves a Flask API for weather alerts and semantic search
- Reads/writes to Lakebase (Databricks-managed Postgres) via lakebase.py
- Syncs weather data from NWS API via weather_client.py
- Provides semantic search over weather embeddings with optional LLM summary

Run locally:
    python app.py
Deploy as a Databricks App using app.yaml.
"""

import logging
import os

from databricks.sdk import WorkspaceClient
from flask import Flask, jsonify, request
from sentence_transformers import SentenceTransformer

import lakebase
from weather_client import WeatherClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("weather-app")

app = Flask(__name__)
_w = WorkspaceClient()

WEATHER_TABLE_NAME = os.environ.get("WEATHER_TABLE_NAME", "weather_documents")
WEATHER_EMBEDDINGS_TABLE = os.environ.get("WEATHER_EMBEDDINGS_TABLE", "weather_documents_embeddings")
WEATHER_CHUNK_EMBEDDINGS_TABLE = os.environ.get("WEATHER_CHUNK_EMBEDDINGS_TABLE", "weather_documents_chunk_embeddings")

# Load embedding model once at module level for efficient reuse
EMBEDDING_MODEL_NAME = os.environ.get("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
logger.info(f"Loading embedding model: {EMBEDDING_MODEL_NAME}")
_embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)


def ensure_weather_table():
    """
    Create the weather documents table in Lakebase if it doesn't exist yet.
    This stores normalized weather alerts and forecasts from NWS API.
    """
    lakebase.run_write(
        f"""
        CREATE TABLE IF NOT EXISTS {WEATHER_TABLE_NAME} (
            id TEXT PRIMARY KEY,
            location TEXT,
            polygon JSONB,
            source_type TEXT,
            event TEXT,
            headline TEXT,
            description TEXT,
            instruction TEXT,
            sent TIMESTAMPTZ,
            effective TIMESTAMPTZ,
            ends TIMESTAMPTZ,
            category TEXT,
            severity TEXT,
            certainty TEXT,
            urgency TEXT,
            narrative_text TEXT,
            issued_at TIMESTAMPTZ,
            effective_at TIMESTAMPTZ,
            payload JSONB NOT NULL,
            synced_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    lakebase.run_write(
        f"CREATE INDEX IF NOT EXISTS idx_{WEATHER_TABLE_NAME}_location "
        f"ON {WEATHER_TABLE_NAME} (location)"
    )
    lakebase.run_write(
        f"CREATE INDEX IF NOT EXISTS idx_{WEATHER_TABLE_NAME}_source_type "
        f"ON {WEATHER_TABLE_NAME} (source_type)"
    )


@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.errorhandler(Exception)
def handle_exception(err):
    """Ensure all unhandled errors return JSON (not an HTML error page),
    so the frontend's resp.json() call never chokes on HTML."""
    logger.exception("Unhandled exception while processing request")
    status_code = getattr(err, "code", 500)
    if not isinstance(status_code, int):
        status_code = 500
    return jsonify({"error": str(err)}), status_code


@app.route("/")
def index():
    """Weather API info."""
    return jsonify({
        "service": "Weather Search API",
        "endpoints": ["/healthz", "/weather/sync", "/weather/search"]
    })


@app.route("/weather/sync", methods=["POST"])
def sync_weather_from_nws():
    ensure_weather_table()
    client = WeatherClient()
    body = request.json if request.is_json else {}
    locations = body.get("locations") or []
    if not locations:
        return jsonify({"error": "No locations provided"}), 400
    total = 0
    processed_states = set()
    for location in locations:
        if not isinstance(location, str):
            continue
        parts = [p.strip() for p in location.split(",")]
        if len(parts) >= 2:
            state_code = parts[-1].upper()
            if len(state_code) == 2 and state_code not in processed_states:
                processed_states.add(state_code)
                alerts = client.get_active_alerts(area=state_code)
                total += _upsert_weather_batch(alerts)
    return jsonify({"synced": total, "locations": locations, "states": list(processed_states)})


@app.route("/weather/search", methods=["POST", "GET"])
def search_weather():
    """
    Semantic search over weather chunk embeddings using cosine similarity.
    Searches the weather_documents_chunk_embeddings table which contains
    embeddings of chunked weather alert descriptions.
    
    POST: Returns top_k matching weather alerts/forecasts.
    GET: Same as POST but also includes an LLM-generated summary (RAG).
    
    Body (POST/GET): {"query": "risk of flooding near rivers", "top_k": 5}
    Query params (GET): ?query=...&top_k=...
    """
    # Extract query and top_k from request
    if request.method == "POST":
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 400
        body = request.json
        query = body.get("query", "")
        top_k = int(body.get("top_k", 5))
    else:  # GET
        query = request.args.get("query", "")
        top_k = int(request.args.get("top_k", 5))
    
    # Validate inputs
    if not query or not isinstance(query, str) or not query.strip():
        return jsonify({"error": "Query parameter is required and must be non-empty"}), 400
    
    # Clamp top_k to reasonable bounds
    top_k = max(1, min(top_k, 20))
    
    # Embed the query
    try:
        query_embedding = _embedding_model.encode(query.strip(), convert_to_tensor=False)
        query_embedding_list = query_embedding.tolist()
    except Exception as e:
        logger.exception("Failed to embed query")
        return jsonify({"error": f"Failed to embed query: {str(e)}"}), 500
    
    # Format embedding as PostgreSQL vector literal
    embedding_str = "[" + ",".join(str(x) for x in query_embedding_list) + "]"
    
    # Query weather_documents_chunk_embeddings with cosine similarity
    try:
        rows = lakebase.run_query(
            f"""
            SELECT d.id, d.location, d.headline, d.narrative_text, e.chunk_text,
                   1 - (e.embedding <=> %s::vector) AS similarity
            FROM {WEATHER_CHUNK_EMBEDDINGS_TABLE} e
            JOIN {WEATHER_TABLE_NAME} d ON d.id = e.document_id
            ORDER BY e.embedding <=> %s::vector
            LIMIT %s
            """,
            (embedding_str, embedding_str, top_k),
        )
    except Exception as e:
        logger.exception("Failed to query weather embeddings")
        # Check if it's an empty table or missing table
        if "does not exist" in str(e).lower():
            return jsonify({
                "error": "Weather chunk embeddings table does not exist. Please run the ingestion notebook first."
            }), 404
        return jsonify({"error": f"Database query failed: {str(e)}"}), 500
    
    if not rows:
        result = {
            "query": query,
            "top_k": top_k,
            "results": [],
            "message": "No weather data found. The chunk embeddings table may be empty."
        }
    else:
        result = {
            "query": query,
            "top_k": top_k,
            "results": [
                {
                    "id": row["id"],
                    "location": row["location"],
                    "headline": row["headline"],
                    "narrative_text": row["narrative_text"],
                    "chunk_text": row["chunk_text"],
                    "similarity": float(row["similarity"])
                }
                for row in rows
            ]
        }
    
    # For GET requests, add LLM summary (RAG)
    if request.method == "GET" and rows:
        try:
            summary = _generate_llm_summary(query, rows)
            result["summary"] = summary
        except Exception as e:
            logger.exception("Failed to generate LLM summary")
            result["summary_error"] = f"Failed to generate summary: {str(e)}"
    
    return jsonify(result)


def _generate_llm_summary(query: str, results: list) -> str:
    """
    Generate a natural-language summary of search results using an LLM.
    
    Uses Databricks Foundation Model API via the SDK.
    """
    # Build context from top results
    context_parts = []
    for i, row in enumerate(results[:5], 1):
        context_parts.append(
            f"{i}. {row['location']} - {row['headline']}\n"
            f"   {row['chunk_text'] or row['narrative_text'] or '(no details)'}"
        )
    context = "\n\n".join(context_parts)
    
    # Build prompt
    prompt = f"""Based on the following weather alerts and forecasts, answer this question:

Question: {query}

Weather Data:
{context}

Provide a concise, helpful summary that directly addresses the question."""
    
    # Call Databricks Foundation Model API
    from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
    
    response = _w.serving_endpoints.query(
        name="databricks-meta-llama-3-1-70b-instruct",
        messages=[
            ChatMessage(role=ChatMessageRole.USER, content=prompt)
        ],
        max_tokens=300
    )
    
    return response.choices[0].message.content


def _upsert_weather_batch(documents: list[dict]) -> int:
    import json as _json
    count = 0
    with lakebase.get_connection() as conn:
        with conn.cursor() as cur:
            for doc in documents:
                cur.execute(
                    f"""
                    INSERT INTO {WEATHER_TABLE_NAME} (
                        id, location, polygon, source_type, event, headline,
                        description, instruction, sent, effective, ends,
                        category, severity, certainty, urgency, narrative_text,
                        issued_at, effective_at, payload, synced_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                    ON CONFLICT (id) DO UPDATE
                        SET location = EXCLUDED.location,
                            polygon = EXCLUDED.polygon,
                            source_type = EXCLUDED.source_type,
                            event = EXCLUDED.event,
                            headline = EXCLUDED.headline,
                            description = EXCLUDED.description,
                            instruction = EXCLUDED.instruction,
                            sent = EXCLUDED.sent,
                            effective = EXCLUDED.effective,
                            ends = EXCLUDED.ends,
                            category = EXCLUDED.category,
                            severity = EXCLUDED.severity,
                            certainty = EXCLUDED.certainty,
                            urgency = EXCLUDED.urgency,
                            narrative_text = EXCLUDED.narrative_text,
                            issued_at = EXCLUDED.issued_at,
                            effective_at = EXCLUDED.effective_at,
                            payload = EXCLUDED.payload,
                            synced_at = EXCLUDED.synced_at
                    """,
                    (
                        doc.get("id"),
                        doc.get("location"),
                        _json.dumps(doc.get("polygon")) if doc.get("polygon") else None,
                        doc.get("source_type"),
                        doc.get("event"),
                        doc.get("headline"),
                        doc.get("description"),
                        doc.get("instruction"),
                        doc.get("sent"),
                        doc.get("effective"),
                        doc.get("ends"),
                        doc.get("category"),
                        doc.get("severity"),
                        doc.get("certainty"),
                        doc.get("urgency"),
                        doc.get("narrative_text"),
                        doc.get("issued_at"),
                        doc.get("effective_at"),
                        _json.dumps(doc.get("payload")),
                    ),
                )
                count += 1
            conn.commit()
    return count


if __name__ == '__main__':
    host = os.getenv('FLASK_RUN_HOST', '0.0.0.0')
    port = int(os.getenv('FLASK_RUN_PORT', 8000))
    app.run(debug=True, host=host, port=port)
    print(f"Flask app running on http://{host}:{port}")
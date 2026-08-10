# Itinerary MCP Server

A Model Context Protocol (MCP) server that provides intelligent travel itinerary planning and recommendations. Built for Databricks Agent Bricks with Lakebase Postgres backend for data persistence.

## Why Lakebase Postgres?

**Lakebase Postgres** was chosen for this implementation because:
- ✅ **Serverless autoscaling** - Scale to zero when idle, instant compute on demand
- ✅ **Native Databricks integration** - Seamless Unity Catalog integration
- ✅ **Postgres compatibility** - Standard SQL interface with ACID guarantees
- ✅ **High availability** - Built-in replication and failover
- ✅ **Cost effective** - Pay only for active compute time
- ✅ **Vector search ready** - Native pgvector support for embeddings

## Architecture

```
Databricks Agent Bricks
         |
         | (MCP tool calls)
         v
itinerary_mcp_server.py (FastMCP)
         |
         | (function calls)
         v
itinerary_broker.py
         |
         | (SQL queries)
         v
Lakebase Postgres Database
         |
         v
  Itinerary Data
    (trips, destinations, activities, weather alerts)
```

### Components

1. **itinerary_mcp_server.py** - FastMCP server that exposes itinerary planning tools over MCP protocol
2. **itinerary_broker.py** - Broker adapter that manages Lakebase Postgres database interactions
3. **notebooks/** - Setup and ingestion notebooks for database initialization
4. **itinerary_agent_prompt.txt** - Recommended agent system prompt for natural conversations

## Available Tools

The server provides itinerary planning and management tools:

### 1. `create_trip(name: str, start_date: str, end_date: str, description: str)`
Create a new trip itinerary.

**Returns:** Trip ID, confirmation, and trip details

### 2. `add_destination(trip_id: int, city: str, country: str, arrival_date: str, departure_date: str)`
Add a destination to an existing trip.

**Returns:** Destination ID and confirmation

### 3. `add_activity(destination_id: int, name: str, category: str, date: str, time: str, notes: str)`
Schedule an activity at a destination.

**Returns:** Activity ID and confirmation

### 4. `get_trip_itinerary(trip_id: int)`
Retrieve complete itinerary with all destinations and activities.

**Returns:** Full trip details, destinations, activities, and weather alerts

### 5. `search_weather_alerts(location: str, start_date: str, end_date: str)`
Find weather alerts relevant to travel plans.

**Returns:** Active alerts, severity levels, and recommendations

### 6. `get_activity_recommendations(destination_id: int, category: str)`
Get AI-powered activity suggestions based on destination and preferences.

**Returns:** Recommended activities with descriptions and timing suggestions

## Setup Steps

### Prerequisites
- Databricks workspace with Agent Bricks enabled
- Databricks Lakebase Postgres enabled
- Python 3.9+
- pip package manager

### 1. Create and Populate Lakebase Databases

**IMPORTANT: Run this first before deploying the MCP server!**

Navigate to `/Workspace/Users/ai.albert@tuta.com/databricks-lakebase-app-capstone/notebooks` and run the notebooks in order:

1. **`setup_lakebase_project.py`** - Creates Lakebase project, branch, and database schema
   - Creates `itinerary_planning` project and `main` branch
   - Initializes tables: `trips`, `destinations`, `activities`, `weather_alerts`
   - Sets up indexes and constraints

2. **`ingest_sample_data.py`** - Populates tables with sample travel data
   - Inserts example trips, destinations, and activities
   - Loads weather alert data
   - Validates data integrity

3. **`ingest_weather_alert_embeddings.py`** (Optional) - Creates vector embeddings for semantic search
   - Generates embeddings for weather alerts using pgvector
   - Enables similarity-based alert matching

These notebooks will create the backend database that the MCP server queries.

### 2. Install Dependencies

```bash
cd mcp_server
pip install -r requirements.txt
```

**Key dependencies:**
- `fastmcp` - MCP server framework
- `psycopg2-binary` - PostgreSQL adapter for Python
- `databricks-sdk` - Databricks SDK for Lakebase access
- `pydantic` - Data validation (required by FastMCP)

### 3. Test Locally (Optional)

```bash
python itinerary_mcp_server.py
```

The server will start on `http://localhost:8000` (or configured port).

Test with MCP Inspector or curl:
```bash
curl http://localhost:8000/mcp/v1/tools
```

### 4. Deploy as Databricks App

1. **Create a Git folder** in Databricks workspace:
   - Connect your repo containing this project
   - Or upload files directly to workspace

2. **Deploy the app**:
   - Navigate to **Compute** > **Apps** > **Create App**
   - Select **Custom** app type
   - Name: `itinerary-mcp-server`
   - Point source to the `mcp_server/` folder
   - Deploy (Databricks will detect `app.yaml` and `requirements.txt`)

3. **Copy the app URL** - You'll need this for step 5

### 5. Register MCP Server in Databricks

1. Go to **AI Gateway** > **MCPs** > **Add MCP**
2. Paste your app URL as the server endpoint
3. Name it (e.g., `itinerary-assistant`)
4. Save - Databricks will introspect and list all available tools

### 6. Create an Agent with the MCP Tools

1. Go to **AI Gateway** > **Agents** > **Create Agent**
2. Select your registered MCP server
3. Use the prompt from `itinerary_agent_prompt.txt` (optional but recommended)
4. Test with example prompts below

## Example Prompts

These prompts demonstrate the natural language capabilities.

### Creating a Trip
```
"Create a trip to Japan from March 15-25, 2024"
```
Uses `create_trip()` to initialize a new itinerary

### Planning Destinations
```
"Add Tokyo as the first stop from March 15-20"
```
Uses `add_destination()` to add cities to the trip

### Scheduling Activities
```
"Schedule a visit to Senso-ji Temple on March 16 at 10am"
```
Uses `add_activity()` to add activities to destinations

### Viewing Itinerary
```
"Show me my complete Japan trip itinerary"
```
Uses `get_trip_itinerary()` to retrieve all trip details

### Weather Planning
```
"Are there any weather alerts for Tokyo in mid-March?"
```
Uses `search_weather_alerts()` to check for travel disruptions

## Testing

Test the MCP server functionality:

- ✅ All tools with real Lakebase database queries
- ✅ Response structure validation
- ✅ Error handling (invalid IDs, missing data)
- ✅ CRUD operations (Create, Read, Update, Delete)
- ✅ Data integrity and foreign key constraints

Use the MCP Inspector or Agent Bricks interface to test tool calls.

## Authentication Method

**Databricks native authentication** 🔒

Lakebase Postgres uses Databricks workspace authentication:
- OAuth token-based access
- Workspace-scoped permissions
- Unity Catalog integration
- No separate database credentials needed

This provides:
- Secure, audited access
- Single sign-on experience
- Role-based access control
- Compliance with organizational policies

## Files

```
mcp_server/
├── itinerary_mcp_server.py      # FastMCP server exposing itinerary tools
├── itinerary_broker.py          # Lakebase Postgres database broker
├── app.yaml                     # Databricks App configuration
├── requirements.txt             # Python dependencies
├── itinerary_agent_prompt.txt   # Recommended agent system prompt
└── README.md                    # This file

notebooks/
├── setup_lakebase_project.py            # Creates Lakebase database and schema
├── ingest_sample_data.py                # Populates tables with sample data
└── ingest_weather_alert_embeddings.py  # Creates vector embeddings (optional)
```

## Future Features

### Planned Enhancements

1. **Improve Agent LLM**
   - Fine-tune for more natural travel planning conversations
   - Better context awareness across multi-turn itinerary building
   - More nuanced interpretation of travel preferences

2. **Add Tracing**
   - MLflow integration for observability
   - Track tool usage patterns
   - Monitor query latency and error rates
   - Debug agent decision-making

3. **Middleware for Security**
   - Rate limiting per user/session
   - Prompt injection detection
   - Input sanitization
   - Audit logging for data access

4. **Smart Recommendations**
   - `suggest_destinations(preferences: dict, budget: float)` - AI-powered destination recommendations
   - `optimize_route(trip_id: int)` - Optimize travel order to minimize transit time
   - Collaborative filtering based on similar traveler preferences
   - Budget-aware activity suggestions

5. **Additional Tools**
   - Flight and accommodation integration
   - Real-time price tracking
   - Local event calendars
   - Restaurant reservations
   - Visa and travel requirement checks
   - Packing list generator based on destination and season

## Troubleshooting

### Common Issues

**Database connection failed:**
- Verify Lakebase project and branch exist
- Check workspace OAuth token is valid
- Ensure Lakebase endpoint is running (not scaled to zero)
- Review connection credentials in `itinerary_broker.py`

**Trip/Destination not found:**
- Verify the ID exists in the database
- Check foreign key relationships (trip_id, destination_id)
- Run the setup notebooks to populate sample data

**Slow query responses:**
- First query may trigger Lakebase cold start (auto-scaling from zero)
- Subsequent queries should be faster (warm compute)
- Check for missing indexes on large tables
- Review query execution plans for optimization

## Contributing

Contributions welcome! Areas for improvement:
- Additional itinerary planning tools
- Better error messages and validation
- Query performance optimizations
- Enhanced vector search capabilities
- Documentation improvements

## License

MIT License - free to use and modify.

## Resources

- [Databricks Lakebase Documentation](https://docs.databricks.com/aws/en/lakebase/)
- [FastMCP Documentation](https://gofastmcp.com/)
- [Databricks MCP Integration Guide](https://docs.databricks.com/aws/en/agents/mcp-tools/)
- [Model Context Protocol Specification](https://modelcontextprotocol.io/)
- [pgvector Documentation](https://github.com/pgvector/pgvector)

---

**Built with ❤️ for Databricks Agent Bricks using Lakebase Postgres**
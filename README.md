# Capstone AI Activity Planner

An intelligent travel planning Databricks App that combines Spark data pipelines, third-party APIs, unstructured data processing, and an AI agent to help users plan trips to Dutch cities with personalized itineraries, weather insights, and packing recommendations.

## Capstone Requirements Mapping

| Capstone Requirement | Component in Our Project | What It Does |
| --- | --- | --- |
| A data pipeline in Spark | Spark ingestion + processing notebook | Calls Open-Meteo and Wikimedia APIs, transforms JSON with Spark, writes data to Lakebase |
| Third-party API | Open-Meteo + Wikimedia | Geocoding, weather, air quality, destination information and attractions |
| Processing unstructured data | Embedding pipeline | Embeds destination descriptions, attraction descriptions, activity requirements and user notes |
| Databricks App with frontend | Trip Planner Databricks App | Users manage trips/preferences and see destinations, weather, itinerary and packing list |
| AI agent with retrieval + actions | Llama agent + MCP server/tools | Searches activities/context and writes changes to itinerary/packing data |

Proof that I fulfilled the requirements can be found under 'assignment_requirements/' where there are a number of screenshots that the Agent is calling the MCP, fetching the third-party API data from lakebase, performing RAG, adding recommendations on packing items and writing (add/delete) itinerary or packing items.

App URLs: (workspace not public with Free Edition)
- https://mcp-server-itinerary-7474660263427660.aws.databricksapps.com
- https://agent-ai-activity-planner-7474660263427660.aws.databricksapps.com

GitHub repo link (public):
- https://github.com/albert-ml-ai/databricks-lakebase-app-capstone.git

## Data Flow

1. **Pre-seeding destinations and attractions**: Destination descriptions and attraction information are pre-loaded for 10 major Dutch cities (if not yet exist) and missing embeddings are computed every 15 minutes. Destinations with descriptions go to `destinations` table; attraction information with activity requirements go to `activities` table.

2. **User creates a trip**:
   * Location (only one of 10 major Dutch cities), dates, and user-specific notes (preferences as free text)
   * User (must be unique) written to `users` together with notes/preferences as free text (embeddings computed and stored as VECTOR column)
   * Trip name + user (together must be unique) written to `trips` with `start_date` and `end_date`
   * Location (must be unique) written to `destinations` if that location does not exist (also fetches descriptions and attraction information, computes embeddings and stores as VECTOR column)
   * Date, hour, location (together must be unique, without user ID) written to `weather_snapshots` (if not yet exist) together with fetched weather data (JSON → struct fields) for that date & location

3. **Agent plans itineraries**: The agent plans itineraries and packing items for a single day (minimum 1 and maximum 3 itineraries per day):
   * Writes the activity to `itinerary_items` (unique on date, user, activity) with reasoning why
   * Writes packing items to `packing_items` (unique on date, user, packing_item) with very short reasoning why

4. **User views itinerary**: The UI frontend shows the itinerary for a day with packing items.

5. **User manages itinerary**: User can remove itineraries with a button or ask the agent to reschedule the itinerary. The agent must be able to remove itineraries upon user's request.

## Files

* generic agent files from the agent app export
* `lakebase.py` - Lakebase connection helper (single `LAKEBASE_URL`, psycopg2 + SQLAlchemy)
* `setup_secrets.py` - One-time script to create the secret scope and store the Lakebase URL (**Note**: No API key required)
* `01_seed.py` - Creates Lakebase tables and populates sample data (deterministic bootstrap, run once)
* `02_scheduled_ingest.py` - Main Spark data pipeline for ingesting destinations, attractions, and weather
* `03_compute_embeddings.py` - Reusable embedding pipeline for generating vectors from text
* `mcp_server/` - MCP server implementation (see `mcp_server/README.md` for details)
* `databricks.yml` + `resources/ingest_weather_alert_embeddings_job.yml` - Declarative Automation Bundle config that schedules the ingestion notebook as a Workflow
* `.env.example` - Local dev env var template (copy to `.env`, do not commit real values)

## Notebooks

### `01_seed.py`
Deterministic bootstrap script (run once):
* Creates all 7 Lakebase tables if they don't exist:
  * `users`
  * `trips`
  * `destinations`
  * `activities`
  * `itinerary_items`
  * `weather_snapshots`
  * `packing_items`
* Creates a single user with notes/preferences in `users` table (if not exists)
* Creates a single user-trip in `trips` table (if not exists)

### `02_scheduled_ingest.py`
Main Spark data pipeline:
* Ensures the predefined 10 Dutch destinations exist, otherwise inserts them (without description):
  ```python
  cities = [
      "Amsterdam",
      "Rotterdam",
      "The Hague",
      "Utrecht",
      "Maastricht",
      "Delft",
      "Haarlem",
      "Leiden",
      "Groningen",
      "Eindhoven",
  ]
  ```
* Fetches/updates destination descriptions from Wikimedia for any destinations without description
* Fetches/updates attractions for those destinations if not exists
* Uses `ai_query()` to generate activity requirements text with this prompt:
  ```
  Based only on the activity title and description below, generate concise activity requirements for a travel-planning application.
  Cover these aspects:
  - Indoor/outdoor: classify as indoor, outdoor, or mixed.
  - Weather suitability: mention relevant weather conditions only when they can reasonably be inferred.
  - Physical effort: classify as low, moderate, or high when inferable.
  - Equipment: mention only equipment that can reasonably be inferred as useful or required.
  - Accessibility: mention only accessibility information explicitly stated or reasonably inferable. Do not invent specific accessibility facilities.

  Rules:
  - Do not invent factual details about the attraction.
  - If something cannot be inferred, omit it.
  - Keep the result to a maximum of 2 short sentences.
  - Return only the activity requirements, without headings or explanation.

  Title: {title}
  Description: {extract}
  ```
* Upserts attractions into `activities` table
* Fetches/updates weather + air-quality snapshots:
  * First geo-codes from city to lat/lon with `https://geocoding-api.open-meteo.com/v1/search?name=Amsterdam&count=1&language=en&format=json` (replace Amsterdam with city name, space in "The Hague" with %20)
* Calls the embedding logic for newly inserted/changed text by invoking `03_compute_embeddings.py`

### `03_compute_embeddings.py`
Reusable embedding pipeline:
* Computes embeddings for `users.notes`, `destinations.description`, `activities.information`, and `activities.requirements` that have no embeddings (`<text> IS NOT NULL AND embedding IS NULL`)
* Writes embeddings as additional VECTOR column to their corresponding Lakebase tables
* Can also be used after new users or destinations are entered in the UI

### Scheduled Job
`resources/ingest_destinations_attractions_embeddings.py` runs `02_scheduled_ingest.py` every 60 minutes consecutively.

## APIs

### Open-Meteo Geocoding API
Used when a destination is created to provide lat/lon.
* Example: `https://geocoding-api.open-meteo.com/v1/search?name=Amsterdam&count=1&language=en&format=json`

### Open-Meteo Weather API
Stores hourly conditions:
* `temperature`
* `precipitation`
* `rain`
* `weather_code`
* `wind_speed`
* Example: `https://api.open-meteo.com/v1/forecast?latitude=52.3676&longitude=4.9041&hourly=temperature_2m,precipitation,rain,weather_code,wind_speed_10m&timezone=Europe%2FAmsterdam` (Amsterdam)

### Open-Meteo Air Quality API
Stores:
* AQI (Air Quality Index)
* PM2.5
* PM10
* UV Index
* Pollen (alder, birch, grass, mugwort, ragweed)
* Example: `https://air-quality-api.open-meteo.com/v1/air-quality?latitude=52.3676&longitude=4.9041&hourly=european_aqi,pm2_5,pm10,uv_index,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen&timezone=Europe%2FAmsterdam` (Amsterdam)

### Wikimedia API
Provides unstructured content for embeddings (in addition to UI-entered user notes):
* **Destination descriptions**: `https://en.wikipedia.org/w/api.php?action=query&prop=extracts&exintro=true&explaintext=true&titles=Amsterdam&format=json`
* **Attraction names and descriptions**: `https://en.wikipedia.org/w/api.php?action=query&generator=geosearch&ggscoord=52.3676%7C4.9041&ggsradius=10000&ggslimit=50&ggsnamespace=0&prop=extracts%7Ccoordinates&exintro=true&explaintext=true&format=json` (Amsterdam lat/lon)
* **Requirements**: Derived with `ai_query()` (see prompt above)

## Step-by-Step Setup

### 1. Create a Lakebase instance and a native-password role

1. In your Databricks workspace, go to **Catalog** (left sidebar) and select the **Lakebase** tab (or search "Lakebase" in the workspace search bar).
2. Click **Create Lakebase instance** (sometimes labeled **Create database instance**).
   * Give it a name (e.g. `trip-planner-db`).
   * Choose the capacity/compute size and region appropriate for your workload (defaults are fine to start).
   * Click **Create** and wait for the instance to reach the **Available**/**Running** state.
3. Open the newly created instance, then go to the **Roles & Databases** tab (sometimes called **Permissions** or **Roles**).
4. **Enable native (password) authentication** for the instance if it isn't already on:
   * Look for an authentication setting such as **Native passwords** or **Password authentication** and toggle/enable it. By default some Lakebase instances only support OAuth/token-based auth — you need password auth enabled so the role below gets a static password instead of a short-lived token.
5. **Create a new role**:
   * Click **Add role** / **Create role**.
   * Choose **Password** as the authentication method (not OAuth).
   * Name the role (e.g. `trip_planner_app`) and let Databricks generate (or set) a password.
6. **Copy the connection URL** shown for the role. It will look like:

   ```
   postgresql://<role>:<password>@<host>.database.cloud.databricks.com:5432/databricks_postgres?sslmode=require
   ```

   Keep this URL — you'll paste it into `setup_secrets.py`'s prompt in the next step.

### 2. Store your Lakebase URL secret

Run the `setup_secrets.py` script once to store your Lakebase URL:

**Note**: No API key is required for this project.

1. Create a new notebook (or open the Git folder you'll create later, once it's cloned) and attach it to any running cluster.
2. In a cell, run:

   ```python
   %sh python setup_secrets.py
   ```

   or open a terminal from the notebook (**Run** > **Open terminal**, if enabled on your cluster) and run `python setup_secrets.py` there.

This prompts (via `getpass`, so nothing is echoed or written to disk/shell history) for:
* Your **Lakebase connection URL** (from step 1) → stored as secret `database/lakebase-url`

### 3. Run the seed script

Run `01_seed.py` once to create all Lakebase tables and populate them with sample data:

```python
%run ./01_seed.py
```

### 4. Deploy the MCP server as a Databricks App

1. **Create an MCP starter app** in Databricks:
   * In the Databricks workspace, navigate to **Apps** (under Compute in the sidebar).
   * Click **Create app** and choose **MCP Starter** template.
   * Give it a name (e.g. `trip-planner-mcp-server`).
   * Wait for the initial app to be created.

2. **Switch the source to your repo**:
   * Once the MCP starter app is created, go to its settings.
   * Change the source code location to point to the `mcp_server/` directory in this repository.
   * Deploy the app.

3. **Note the MCP server URL** for the next step.

For detailed MCP server implementation, see `mcp_server/README.md`.

### 5. Create the agent in Genie Playground

1. **Open Genie Playground**:
   * In Databricks, navigate to **Genie** or **AI Playground**.
   * Create a new agent.

2. **Configure the agent**:
   * Attach the MCP server (deployed in step 4) to the agent.
   * Configure the agent with the appropriate prompt and instructions for trip planning.
   * Test the agent in the playground to ensure it can search activities, retrieve context, and write changes to itinerary/packing data.

3. **Deploy the agent as a Databricks App**:
   * Once tested, deploy the agent from the playground as a Databricks App.
   * Note the agent app name/URL.

### 6. Copy files into the repo and customize the UI

1. **Copy the generated agent files** from the Genie deployment into this repository.
2. **Edit the UI files** in `templates/` to match your desired frontend design and integrate with the agent.
3. **Update `app.py`** to wire up the agent endpoints and UI routes.

**Note**: Endpoints are to be decided based on your specific requirements.

### 7. Configure environment variables (local dev)

Copy `.env.example` to `.env` and paste your Lakebase URL as `LAKEBASE_URL` for local runs:

```bash
cp .env.example .env
```

For deployment, `app.yaml` already pulls `LAKEBASE_URL` from the `database/lakebase-url` secret automatically — no manual editing needed there.

### 8. Install dependencies

```bash
pip install -r requirements.txt
```

### 9. Run locally

```bash
python app.py
```

### 10. Create a Git folder in Databricks and deploy the trip planner app

All of this is done through the Databricks workspace UI:

1. **Create a Git folder**:
   * In the Databricks workspace sidebar, click **Workspace** > **Create** > **Git folder** (in older UIs this is called **Repos** > **Add Repo**).
   * Paste the Git URL of this project's repository (e.g. your GitHub/GitLab remote for this codebase).
   * Choose a folder name and click **Create Git folder**. Databricks will clone the repo directly into your workspace — this becomes the source for your app.

2. **Create the Databricks App**:
   * In the sidebar, go to **Compute** > **Apps** (or search "Apps" in the workspace search bar).
   * Click **Create app**, then choose **Custom** (or "From scratch").
   * Give the app a name (e.g. `trip-planner-app`).

3. **Point the app at your Git folder**:
   * When prompted for the source code location, select **Workspace files** / **Git folder** and browse to the Git folder you created in step 1 (the folder containing `app.py` and `app.yaml`).
   * Databricks will read `app.yaml` from that folder automatically to configure the `command` and `env` (including the `LAKEBASE_URL` and secret scope/key references).

4. **Deploy**:
   * Click **Deploy** (or **Create and deploy**) in the Apps UI. Databricks will build and start the app using the Git folder's current contents — no `databricks` CLI commands are needed.
   * Whenever you update the code, pull the latest changes into the Git folder (**Git folder** > **Pull**, via the UI) and click **Deploy** again in the Apps UI to redeploy.

5. Once deployed, open the app's URL from the Apps UI to access the trip planner interface.

## Endpoints

**Note**: Endpoints are to be decided based on specific requirements. The following are placeholders:

* `GET /healthz` - Health check
* `GET /trips` - List trips for the current user
* `POST /trips` - Create a new trip
* `GET /trips/<trip_id>/itinerary` - Get itinerary for a specific trip and day
* `POST /trips/<trip_id>/itinerary` - Agent endpoint to add/update itinerary items
* `DELETE /trips/<trip_id>/itinerary/<item_id>` - Remove an itinerary item
* `GET /trips/<trip_id>/packing` - Get packing list for a specific trip
* `GET /destinations` - List available destinations
* `GET /weather/<location>/<date>` - Get weather snapshot for location and date

## Scheduling the Ingestion Notebook as a Databricks Workflow

`02_scheduled_ingest.py` is the main Spark data pipeline: it ensures the 10 Dutch destinations exist, fetches/updates destination descriptions and attractions from Wikimedia, generates activity requirements with `ai_query()`, and fetches/updates weather + air-quality snapshots from Open-Meteo. It then calls `03_compute_embeddings.py` to compute embeddings for any new or changed text.

You can schedule this notebook to run every 60 minutes using one of these two methods:

### Option A: Declarative Automation Bundle (CLI, version-controlled)

This repo already includes bundle config for this: `databricks.yml` + `resources/ingest_weather_alert_embeddings_job.yml`. This is the recommended path if you want the job definition tracked in version control.

1. Install the Databricks CLI: `pip install databricks-cli`
2. Configure authentication: `databricks configure`
3. Deploy the bundle:
   ```bash
   cd /path/to/databricks-lakebase-app-capstone
   databricks bundle deploy --target dev
   ```
4. The job will appear in your workspace under **Workflows** → **Jobs**, named according to the bundle config.
5. To run manually: `databricks bundle run ingest_weather_alert_embeddings --target dev`
6. To update the job after code changes, re-run `databricks bundle deploy --target dev`.

### Option B: Manual Job Creation (UI)

If you prefer not to use the CLI:

1. In Databricks, go to **Workflows** → **Jobs** → **Create job**.
2. Set the task:
   * **Type**: Notebook
   * **Path**: `/Users/<your-email>/databricks-lakebase-app-capstone/02_scheduled_ingest.py`
   * **Cluster**: Choose an existing cluster or configure a new job cluster (recommend a small single-node cluster with Databricks Runtime ML for `ai_query()` support)
3. Set the schedule:
   * **Schedule**: Every 60 minutes (or use cron: `0 * * * *` for hourly)
4. Save and enable the job.

## Database Schema

The `01_seed.py` script creates 7 tables in Lakebase:

1. **`users`**: User profiles with preferences/notes (VECTOR column for embeddings)
2. **`trips`**: Trips with user, location, start/end dates
3. **`destinations`**: Dutch cities with descriptions (VECTOR column for embeddings)
4. **`activities`**: Attractions with information and requirements (VECTOR columns for embeddings)
5. **`itinerary_items`**: Planned activities per user/date with reasoning
6. **`weather_snapshots`**: Hourly weather and air quality data per location/date
7. **`packing_items`**: Packing recommendations per user/date with reasoning

## MCP Server

The MCP (Model Context Protocol) server provides tools for the AI agent to:
* Search activities by semantic similarity (using vector embeddings)
* Retrieve contextual information (weather, user preferences, destination details)
* Write changes to itinerary and packing data
* Remove itinerary items upon user request

For detailed MCP server implementation and available tools, see [`mcp_server/README.md`](mcp_server/README.md).

## Development Workflow

This is how the app was originally created using Genie:

1. Created an MCP starter app in Databricks
2. Switched the MCP app source to this repo's `mcp_server/` directory
3. Created an agent in Genie Playground with that MCP server attached
4. Tested the agent's ability to search activities and write itinerary data
5. Deployed the agent as a Databricks App
6. Copied the generated files into this repo
7. Edited the UI templates and `app.py` to match the trip planner requirements

To continue development:
* Update `app.py` and templates in `templates/` for UI changes
* Update `mcp_server/` for agent tool changes
* Update data pipelines in `02_scheduled_ingest.py` and `03_compute_embeddings.py` for ingestion logic
* Re-deploy both the MCP server app and the main trip planner app after changes

## Lakebase Tables

All data is stored in Lakebase (Databricks-managed Postgres) with native vector support for semantic search:

* **Vector columns** use the `VECTOR` data type for pgvector embeddings
* **Unique constraints** enforce data integrity (e.g., user must be unique, trip name + user must be unique together)
* **Composite keys** ensure uniqueness (e.g., date + user + activity for itinerary items)

## Dutch Cities Supported

The app pre-loads and supports these 10 major Dutch cities:
1. Amsterdam
2. Rotterdam
3. The Hague
4. Utrecht
5. Maastricht
6. Delft
7. Haarlem
8. Leiden
9. Groningen
10. Eindhoven

Destination descriptions and attractions are automatically fetched from Wikimedia, and weather/air quality data is retrieved from Open-Meteo APIs.

## Limitations and future features

-   Currently, the UI is limited to an AI agent chat window. Future modifications should expand the UI and app that users can create a trip and specify dates.
-	There is a keyword filter on attractions found in 10km radius around Dutch city lat/lon, which is quite strict. This was added to keep manageable rowcounts for the capstone project. Remove this in later version and provide another way of filter out historical events and other non-activity results.
-	Update embeddings also when source text changes, with content_hash column
-	If in UI user changes preference → call embedding function immediately. Currently it is hourly updated. Defendable for capstone project.
-	Improve chunking by chunking on token length as chunk_size, not on string length.
-	Currently, chunk embeddings of single text are averaged which is appropriate for short texts such as requirements. However, destination descriptions or long attraction descriptions will improve by doing RAG on separate chunks, since different sections may cover different concepts.
-	Code hygiene, mainly DRY. Add ruff check, shorten embedding pipeline by reusing chunking & embedding code as class or function.
-	For the MCP, add middleware with tracing. 
-	The job_itinerary_ingest_and_compute_embeddings.yml is PAUSED for capstone. Unpause when deploying to prd.


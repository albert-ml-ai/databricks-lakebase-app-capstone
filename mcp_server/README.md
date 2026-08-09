# Weather MCP Server

A Model Context Protocol (MCP) server that provides comprehensive weather data and intelligent recommendations through Open-Meteo API. Built for Databricks Agent Bricks with no API key required.

## App URLS
Assignment requires reporting the app URLs:
MCP url: https://mcp-weather-server-7474660263427660.aws.databricksapps.com
Agent url: https://agent-weather-forecast-7474660263427660.aws.databricksapps.com

## Why Open-Meteo?

**Open-Meteo** was chosen for this implementation because:
- ✅ **No signup required** - Start using immediately
- ✅ **No API key needed** - Zero authentication friction
- ✅ **Generous free tier** - 10,000+ calls per day allowed
- ✅ **High-quality data** - Aggregates multiple weather models (NOAA, DWD, Météo-France)
- ✅ **Global coverage** - Worldwide weather data
- ✅ **No rate limiting** - For reasonable usage patterns

## Architecture

```
Databricks Agent Bricks
         |
         | (MCP tool calls)
         v
weather_mcp_server.py (FastMCP)
         |
         | (function calls)
         v
open_meteo_broker.py
         |
         | (HTTP requests)
         v
Open-Meteo API (https://api.open-meteo.com)
         |
         v
    Weather Data
```

### Components

1. **weather_mcp_server.py** - FastMCP server that exposes weather tools over MCP protocol
2. **open_meteo_broker.py** - Broker adapter that wraps Open-Meteo API calls
3. **test_weather_mcp** - Comprehensive test notebook validating all tools
4. **weather_agent_prompt.txt** - Recommended agent system prompt for natural conversations

## Available Tools

The server provides 7 weather-related tools:

### 1. `get_current_weather(location: str)`
Get current weather conditions for any location.

**Returns:** Temperature, humidity, wind speed, weather description, "feels like" temperature

### 2. `get_forecast(location: str, days: int = 7)`
Get multi-day weather forecast (1-16 days).

**Returns:** Daily temperature ranges, precipitation probability, weather descriptions, sunrise/sunset times

### 3. `get_rain_forecast(location: str, hours: int = 12)`
Get detailed hourly rain forecast to answer "will it rain?" questions.

**Returns:** Hour-by-hour precipitation, rain windows, total expected precipitation

### 4. `get_historical_weather(location: str, date: str)`
Retrieve historical weather data for a specific date (YYYY-MM-DD format).

**Returns:** Temperature ranges, precipitation, wind conditions for the specified date

### 5. `get_air_quality(location: str)`
Get current air quality information.

**Returns:** European AQI, AQI category, PM2.5, PM10, and pollutant levels

### 6. `get_best_time_outdoors(location: str, date: str)`
Find the optimal time window for outdoor activities on a given date.

**Returns:** Best time window with score (0-10), reasoning factors, and alternative windows

### 7. `get_travel_recommendation(location: str, date: str)`
Get comprehensive travel weather assessment for trip planning.

**Returns:** Go/Caution/Avoid recommendation, score (0-10), summary, risks, and suggestions

## Setup Steps

### Prerequisites
- Databricks workspace with Agent Bricks enabled
- Python 3.9+
- pip package manager

### 1. Install Dependencies

```bash
cd mcp_server
pip install -r requirements.txt
```

**Key dependencies:**
- `fastmcp` - MCP server framework
- `requests` - HTTP client for Open-Meteo API
- `pydantic` - Data validation (required by FastMCP)

### 2. Test Locally (Optional)

```bash
python weather_mcp_server.py
```

The server will start on `http://localhost:8000` (or configured port).

Test with MCP Inspector or curl:
```bash
curl http://localhost:8000/mcp/v1/tools
```

### 3. Deploy as Databricks App

1. **Create a Git folder** in Databricks workspace:
   - Connect your repo containing this project
   - Or upload files directly to workspace

2. **Deploy the app**:
   - Navigate to **Compute** > **Apps** > **Create App**
   - Select **Custom** app type
   - Name: `weather-mcp-server`
   - Point source to the `mcp_server/` folder
   - Deploy (Databricks will detect `app.yaml` and `requirements.txt`)

3. **Copy the app URL** - You'll need this for step 4

### 4. Register MCP Server in Databricks

1. Go to **AI Gateway** > **MCPs** > **Add MCP**
2. Paste your app URL as the server endpoint
3. Name it (e.g., `weather-assistant`)
4. Save - Databricks will introspect and list all 7 tools

### 5. Create an Agent with the MCP Tools

1. Go to **AI Gateway** > **Agents** > **Create Agent**
2. Select your registered MCP server
3. Use the prompt from `weather_agent_prompt.txt` (optional but recommended)
4. Test with example prompts below

## Example Prompts

These prompts demonstrate the natural language capabilities.
See *.png in example_prompt_screenshots/ folder.

### Basic Weather Queries
```
"Will it rain in Chicago tomorrow?"
```
Uses `get_rain_forecast()` to check hourly precipitation

### Travel Planning
```
"Should I bring a jacket to Austin this weekend?"
```
Uses `get_forecast()` + `get_current_weather()` for temperature assessment

### Activity Planning
```
"What is the best time for a hike in Seattle today?"
```
Uses `get_best_time_outdoors()` to find optimal windows

### Error Handling
```
"What is the weather in asdfasdfasdg tomorrow?"
```
Demonstrates graceful handling of invalid locations

## Testing

A comprehensive test notebook (`test_weather_mcp`) is included that validates:

- ✅ All 7 tools with real API calls
- ✅ Response structure validation
- ✅ Error handling (invalid locations, dates)
- ✅ Edge cases (future dates, historical data)

Run all cells in the test notebook to verify functionality.

## Authentication Method

**No authentication required!** 🎉

Open-Meteo provides free access without API keys for reasonable usage:
- No signup process
- No token management
- No secret storage needed
- Immediate development start

This makes it ideal for:
- Educational projects
- Prototyping
- Personal assistants
- Internal tools

## Files

```
mcp_server/
├── weather_mcp_server.py      # FastMCP server exposing 7 weather tools
├── open_meteo_broker.py       # Open-Meteo API wrapper with error handling
├── app.yaml                    # Databricks App configuration
├── requirements.txt            # Python dependencies
├── weather_agent_prompt.txt   # Recommended agent system prompt
├── test_weather_mcp           # Test notebook (9 tests)
└── README.md                   # This file
```

## Future Features

### Planned Enhancements

1. **Improve Agent LLM**
   - Fine-tune for more natural weather conversations
   - Better context awareness across multi-turn dialogs
   - More nuanced interpretation of ambiguous requests

2. **Add Tracing**
   - MLflow integration for observability
   - Track tool usage patterns
   - Monitor latency and error rates
   - Debug agent decision-making

3. **Middleware for Security**
   - Rate limiting per user/session
   - Prompt injection detection
   - Input sanitization
   - Audit logging

4. **Multi-Location Reasoning**
   - `compare_weather(locations: list, date: str)` - Compare conditions across cities
   - `find_best_destination(locations: list, preferences: dict)` - Recommend based on weather
   - Side-by-side forecast comparisons
   - Regional weather pattern analysis

5. **Additional Tools**
   - Severe weather alerts
   - UV index and sun protection recommendations
   - Pollen and allergy forecasts
   - Marine/beach conditions
   - Ski conditions and snow reports

## Troubleshooting

### Common Issues

**Location not found:**
- Open-Meteo uses geocoding - try major city names
- Use full names: "New York City" instead of "NYC"
- Check spelling

**Historical data unavailable:**
- Open-Meteo provides data from ~1940-present
- Future dates beyond 16 days not supported

**Slow responses:**
- First request may geocode location (cached afterward)
- Network latency varies by region
- Consider caching for repeated queries

## Contributing

Contributions welcome! Areas for improvement:
- Additional weather tools
- Better error messages
- Performance optimizations
- Documentation improvements

## License

This project uses Open-Meteo's free API, subject to their [terms of use](https://open-meteo.com/en/terms).

## Resources

- [Open-Meteo API Documentation](https://open-meteo.com/en/docs)
- [FastMCP Documentation](https://gofastmcp.com/)
- [Databricks MCP Integration Guide](https://docs.databricks.com/aws/en/agents/mcp-tools/)
- [Model Context Protocol Specification](https://modelcontextprotocol.io/)

---

**Built with ❤️ for Databricks Agent Bricks**
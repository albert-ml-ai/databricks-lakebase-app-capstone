# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "5"
# ///
# DBTITLE 1,Documentation
# MAGIC %md
# MAGIC # Lakebase Connection test

# COMMAND ----------

# DBTITLE 1,Imports and logging setup
# Databricks notebook source
import logging
import sys
import os
from datetime import datetime, timedelta
import base64
from urllib.parse import urlparse

import psycopg2
from psycopg2.extras import execute_values
from databricks.sdk import WorkspaceClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# COMMAND ----------

# DBTITLE 1,Get connection details from secret
# Databricks notebook source
# Get connection details from Databricks secret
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

# DBTITLE 1,Test connection header
# MAGIC %md
# MAGIC ## Test Connection
# MAGIC Run this cell first to verify the connection works before proceeding

# COMMAND ----------

# DBTITLE 1,Test connection
# Databricks notebook source
# Test the connection
try:
    test_conn = psycopg2.connect(
        host=db_host,
        port=db_port,
        dbname=db_name,
        user=db_user,
        password=db_password,
        sslmode='require'
    )
    test_cursor = test_conn.cursor()
    test_cursor.execute("SELECT version()")
    version = test_cursor.fetchone()[0]
    print(f"✅ Connection successful!")
    print(f"PostgreSQL version: {version}")
    test_cursor.close()
    test_conn.close()
except Exception as e:
    print(f"❌ Connection failed: {e}")
    raise
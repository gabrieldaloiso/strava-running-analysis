PY := .venv/bin/python

.PHONY: setup build ingest check privacy sql notebook refresh

# Create the virtual env and install the tools
setup:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

# Rebuild the staging layer and the DuckDB database from the raw export
build:
	$(PY) src/strava_env/build.py

# Download new Garmin runs and rebuild the Garmin staging files
ingest:
	$(PY) src/garmin/ingest.py

# Check your mission deliverables against the expected results
check:
	$(PY) checks/check.py

# Search the repo, its history and the exports for Strava names (report only)
privacy:
	$(PY) checks/privacy_audit.py

# Open the DuckDB web UI on the project database
sql:
	duckdb -ui data/strava.duckdb

notebook:
	.venv/bin/jupyter lab notebooks/

# Run the whole pipeline: ingest, build, SQL views, notebook, checks
refresh:
	$(PY) src/refresh.py

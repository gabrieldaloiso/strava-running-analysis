PY := .venv/bin/python

.PHONY: setup build ingest check test privacy sql notebook refresh publish sheets report schedule-install schedule-uninstall

AGENT := local.strava-running-analysis.refresh
AGENT_PLIST := $(HOME)/Library/LaunchAgents/$(AGENT).plist

# Create the virtual env and install the tools
setup:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
	.venv/bin/pip install -e .

# Download new Garmin runs and weather, then rebuild the staging files
ingest:
	$(PY) -m running.ingest.garmin
	$(PY) -m running.ingest.strava
	$(PY) -m running.ingest.weather

# Rebuild the DuckDB schemas staging, core and marts from the staging files, then run the models
build:
	$(PY) -m running.sql sql/10_staging.sql sql/20_core.sql
	$(PY) -m running.features.build
	$(PY) -m running.sql sql/21_efforts.sql sql/30_marts.sql
	$(PY) -m running.models

# Run the data checks on the database and the exports
check:
	$(PY) checks/check.py

# Run the linter and the unit tests (synthetic data only)
test:
	.venv/bin/ruff check .
	.venv/bin/pytest -q

# Search the repo, its history and the exports for Strava titles. Fails on a match outside the history
privacy:
	$(PY) checks/privacy_audit.py

# Open the DuckDB web UI on the project database
sql:
	duckdb -ui data/strava.duckdb

notebook:
	.venv/bin/jupyter lab notebooks/

# Run the whole pipeline: ingest, build, models, checks, publish, Google Sheets
refresh:
	$(PY) -m running.pipeline

# Write the result sections of the study sheets, their figures and docs/results.json
report:
	$(PY) -m running.report

# Copy the exports to PUBLISH_DIR (set in .env) for Power BI
publish:
	$(PY) -m running.publish

# Write the public subset to Google Sheets (GOOGLE_SA_KEY and PUBLIC_SHEET_ID in .env) for Tableau Public
sheets:
	$(PY) -m running.sheets

# Install the daily launchd agent (06:00 or the first wake or login after, once a day)
schedule-install:
	mkdir -p logs $(HOME)/Library/LaunchAgents
	sed 's|__REPO__|$(CURDIR)|g' config/launchd/refresh.plist.template > $(AGENT_PLIST)
	-launchctl bootout gui/$$(id -u)/$(AGENT) 2>/dev/null
	launchctl bootstrap gui/$$(id -u) $(AGENT_PLIST)

# Remove the daily launchd agent
schedule-uninstall:
	-launchctl bootout gui/$$(id -u)/$(AGENT) 2>/dev/null
	rm -f $(AGENT_PLIST)

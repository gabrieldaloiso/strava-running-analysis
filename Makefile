PY := .venv/bin/python

.PHONY: setup build ingest check privacy sql notebook refresh publish schedule-install schedule-uninstall

AGENT := local.strava-running-analysis.refresh
AGENT_PLIST := $(HOME)/Library/LaunchAgents/$(AGENT).plist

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

# Run the whole pipeline: ingest, build, SQL views, notebook, checks, publish
refresh:
	$(PY) src/refresh.py

# Copy the exports to PUBLISH_DIR (set in .env) for Power BI
publish:
	$(PY) src/publish.py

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

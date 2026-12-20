"""launchd wrapper: one failure notification per day. Python and osascript are fake."""

import os
import shutil
import subprocess
from datetime import date

from running import ROOT


def script(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/bash\n{body}\n")
    path.chmod(0o755)


def test_one_failure_notification_per_day(tmp_path):
    wrapper = tmp_path / "config" / "launchd" / "run_refresh.sh"
    wrapper.parent.mkdir(parents=True)
    shutil.copy(ROOT / "config" / "launchd" / "run_refresh.sh", wrapper)
    script(tmp_path / ".venv" / "bin" / "python", "echo 'refresh failed at step 1/11 (garmin), exit code 3'\nexit 3")
    script(tmp_path / "bin" / "osascript", f"echo shown >> '{tmp_path}/shown'")
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}

    def run():
        done = subprocess.run(["bash", str(wrapper)], env=env, capture_output=True, text=True)
        assert done.returncode == 3
        assert "refresh failed at step 1/11 (garmin)" in done.stderr
        return (tmp_path / "shown").read_text().count("shown")

    assert run() == 1
    assert run() == 1
    marker = tmp_path / "logs" / "last_failure_notified"
    assert marker.read_text().strip() == str(date.today())
    marker.write_text("2026-01-01\n")
    assert run() == 2

"""The worker and scheduler health check: a heartbeat file that must be recent."""

import os
from pathlib import Path

import pytest

from paynudge.heartbeat import beat, is_fresh, main


def test_a_fresh_beat_is_healthy_and_an_old_one_is_not(tmp_path: Path) -> None:
    path = str(tmp_path / "heartbeat")
    assert not is_fresh(path, 120)  # never beaten
    beat(path)
    assert is_fresh(path, 120)
    modified = Path(path).stat().st_mtime
    assert is_fresh(path, 120, now=modified + 120)
    assert not is_fresh(path, 120, now=modified + 121)


def test_the_health_check_command_reads_heartbeat_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "heartbeat"
    monkeypatch.setenv("HEARTBEAT_FILE", str(path))
    assert main(["120"]) == 1
    beat(str(path))
    assert main(["120"]) == 0
    assert main([]) == 0  # default maximum age
    old = path.stat().st_mtime - 500
    os.utime(path, (old, old))
    assert main(["120"]) == 1

"""machine_name() finds Common's resolver after Common moved off /mnt/d (2026-11-29)."""
from pathlib import Path

from tracker import deploy


def test_new_location_is_preferred_over_the_old_one():
    assert deploy.COMMON_LOCAL_CANDIDATES[0] == Path(
        "/opt/common/repo/tools/common-env/common_local.py")


def test_first_existing_candidate_wins(tmp_path, monkeypatch):
    missing, present, later = tmp_path / "a.py", tmp_path / "b.py", tmp_path / "c.py"
    present.write_text("")
    later.write_text("")
    monkeypatch.setattr(deploy, "COMMON_LOCAL_CANDIDATES", (missing, present, later))
    assert deploy.common_local() == present


def test_no_resolver_means_unknown_machine(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "COMMON_LOCAL_CANDIDATES", (tmp_path / "gone.py",))
    assert deploy.machine_name() is None

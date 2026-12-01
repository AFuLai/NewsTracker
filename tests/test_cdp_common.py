"""Common's per-project Chrome (ruling 20261201080408; NewsTracker = 9430).

With a Common checkout the program never starts Chrome itself: it asks
`cs.py doctor --project NewsTracker` for the endpoint, and a failing doctor
means "no browser", never a fallback to a self-started Chrome. Without Common
the standalone behaviour (own Chrome on settings.cdp_port) stays.
"""
from pathlib import Path

import pytest

import tracker.preflight as preflight
from tracker import cdp_common


@pytest.fixture
def with_common(tmp_path, monkeypatch):
    cs = tmp_path / "cs.py"
    cs.write_text("")
    monkeypatch.setattr(cdp_common, "CS_CANDIDATES", (tmp_path / "missing.py", cs))
    monkeypatch.setattr(cdp_common, "_cached", None)
    monkeypatch.setattr(cdp_common, "last_error", "")
    return cs


@pytest.fixture
def without_common(tmp_path, monkeypatch):
    monkeypatch.setattr(cdp_common, "CS_CANDIDATES", (tmp_path / "gone.py",))
    monkeypatch.setattr(cdp_common, "_cached", None)


def test_project_name_is_the_registered_one():
    assert cdp_common.PROJECT == "NewsTracker"


def test_first_existing_cs_wins(with_common):
    assert cdp_common.common_cs() == with_common


def test_no_cs_means_no_common(without_common):
    assert cdp_common.common_cs() is None


def test_doctor_command_from_wsl_goes_through_py_exe():
    cmd = cdp_common.doctor_cmd(Path("/opt/common/repo/tools/chromium-search/cs.py"),
                                posix=True, distro="Ubuntu")
    assert cmd[:2] == ["py.exe", "-3"]
    assert cmd[2] == r"\\wsl.localhost\Ubuntu\opt\common\repo\tools\chromium-search\cs.py"
    assert cmd[3:] == ["doctor", "--project", "NewsTracker"]


def test_doctor_command_maps_a_drive_mount():
    cmd = cdp_common.doctor_cmd(Path("/mnt/d/Claude/Common/repo/tools/chromium-search/cs.py"),
                                posix=True, distro="Ubuntu")
    assert cmd[2] == r"D:\Claude\Common\repo\tools\chromium-search\cs.py"


def test_doctor_command_on_windows_uses_the_path_as_is():
    cs = r"\\wsl.localhost\Ubuntu\opt\common\repo\tools\chromium-search\cs.py"
    cmd = cdp_common.doctor_cmd(cs, posix=False, distro="")
    assert cmd[-4:] == [cs, "doctor", "--project", "NewsTracker"]


def test_endpoint_comes_from_doctor(with_common, monkeypatch):
    calls = []
    monkeypatch.setattr(cdp_common, "_run_doctor",
                        lambda cs: calls.append(cs) or {"ok": True, "endpoint": "http://127.0.0.1:9430"})
    monkeypatch.setattr(cdp_common, "_alive", lambda base: False)
    assert cdp_common.endpoint() == "http://127.0.0.1:9430"
    assert calls == [with_common]


def test_a_live_endpoint_is_reused_without_rerunning_doctor(with_common, monkeypatch):
    calls = []
    monkeypatch.setattr(cdp_common, "_run_doctor",
                        lambda cs: calls.append(cs) or {"ok": True, "endpoint": "http://127.0.0.1:9430"})
    monkeypatch.setattr(cdp_common, "_alive", lambda base: True)
    cdp_common.endpoint()
    cdp_common.endpoint()
    assert len(calls) == 1


def test_an_idle_closed_chrome_reruns_doctor(with_common, monkeypatch):
    calls = []
    monkeypatch.setattr(cdp_common, "_run_doctor",
                        lambda cs: calls.append(cs) or {"ok": True, "endpoint": "http://127.0.0.1:9430"})
    monkeypatch.setattr(cdp_common, "_alive", lambda base: False)
    cdp_common.endpoint()
    cdp_common.endpoint()
    assert len(calls) == 2


@pytest.mark.parametrize("result", [
    {"ok": False, "endpoint": "http://127.0.0.1:9430", "profile_check": "PROFILE-MISMATCH"},
    {"ok": True},
    RuntimeError("doctor exit 1: PORT-BUSY"),
])
def test_a_failing_doctor_means_no_browser(with_common, monkeypatch, result):
    def run(cs):
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(cdp_common, "_run_doctor", run)
    assert cdp_common.endpoint() is None
    assert cdp_common.last_error


def test_find_browser_uses_doctor_when_common_is_present(with_common, monkeypatch):
    monkeypatch.setattr(cdp_common, "endpoint", lambda: "http://127.0.0.1:9430")
    monkeypatch.setattr(preflight.httpx, "get",
                        lambda *a, **k: pytest.fail("must not probe ports itself"))
    assert preflight.find_browser() == "http://127.0.0.1:9430"


def test_find_browser_failure_with_common_does_not_probe_other_ports(with_common, monkeypatch):
    monkeypatch.setattr(cdp_common, "endpoint", lambda: None)
    monkeypatch.setattr(preflight.httpx, "get",
                        lambda *a, **k: pytest.fail("must not fall back to port probing"))
    assert preflight.find_browser() is None


def test_find_browser_without_common_probes_the_standalone_port(without_common, monkeypatch):
    seen = []

    class R:
        status_code = 200
    monkeypatch.setattr(preflight.httpx, "get", lambda url, **k: seen.append(url) or R())
    assert preflight.find_browser() is not None
    assert seen and seen[0].endswith("/json/version")


def test_never_self_launch_when_common_is_present(with_common):
    assert preflight._may_self_launch() is False


def test_self_launch_only_on_windows_without_common(without_common):
    import os
    assert preflight._may_self_launch() is (os.name == "nt")


def test_gemini_never_falls_back_to_the_shared_9999_with_common(with_common, monkeypatch):
    # NewsTracker is registered (9430); the shared 9999 Chrome is not ours to use.
    from tracker.llm import gemini
    monkeypatch.delenv("TRACKER_CDP_URL", raising=False)
    monkeypatch.setattr(cdp_common, "endpoint", lambda: None)
    with pytest.raises(gemini.GeminiError):
        gemini._cdp_url()


def test_gemini_is_available_with_common_without_starting_chrome(with_common, monkeypatch):
    from tracker.llm import gemini
    monkeypatch.setattr(cdp_common, "_run_doctor",
                        lambda cs: pytest.fail("availability must not start Chrome"))
    assert gemini.available() is True

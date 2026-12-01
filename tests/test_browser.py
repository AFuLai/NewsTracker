"""Tests: BROWSER method canonicalization, fetcher registration + graceful
degradation, ensure_browser check (mocked)."""
from datetime import date

import tracker.preflight as preflight
from tracker.fetchers import REGISTRY, get_fetcher, Profile, DateWindow
from tracker.methods import canonical, BROWSER


def test_browser_is_canonical():
    assert canonical("BROWSER") == BROWSER
    assert canonical("chrome") == BROWSER
    assert "BROWSER" in REGISTRY


def test_browser_dispatch():
    assert type(get_fetcher("BROWSER")).method == "BROWSER"


def test_browser_fetch_no_cdp_returns_error():
    f = get_fetcher("BROWSER")
    p = Profile(domain="x.com", name="X", method="BROWSER", trackers=["security"])
    res = f.fetch(p, DateWindow(date(2026, 6, 1), date(2026, 6, 7)))
    assert res.error and "cdp_base" in res.error
    assert res.items == []


def test_ensure_browser_found(monkeypatch):
    monkeypatch.setattr(preflight, "find_browser", lambda **k: "http://localhost:9999")
    assert preflight.ensure_browser(interactive=False) == "http://localhost:9999"


def test_ensure_browser_not_found_noninteractive(monkeypatch):
    monkeypatch.setattr(preflight, "find_browser", lambda **k: None)
    # non-interactive → no prompt, returns None (skip browser sources)
    assert preflight.ensure_browser(interactive=False) is None


def test_program_chrome_starts_with_hardware_acceleration_off(tmp_path):
    # Common CDP notice 20261201080408: every Chrome a tool starts itself carries
    # --disable-gpu (user: 「chrome加速一律關閉」).
    from tracker.chrome import launch_args
    args = launch_args(tmp_path / "chrome.exe", port=9333, profile=tmp_path / "p", url=None)
    assert "--disable-gpu" in args
    assert "--disable-gpu-compositing" in args


def test_wsl_layout_uses_the_shared_chrome_and_never_starts_one(monkeypatch):
    # Unregistered projects keep the shared 9999 Chrome (same notice); on the WSL
    # layout NewsTracker only looks for it.
    from tracker import settings
    monkeypatch.setattr(settings, "home", lambda: None)
    assert preflight._cdp_port() == 9999


def test_candidate_cdp_bases_includes_localhost_and_host():
    bases = preflight._candidate_cdp_bases()
    assert any("localhost:9999" in b for b in bases)
    # at least the loopback candidates are always present
    assert any("127.0.0.1:9999" in b for b in bases)

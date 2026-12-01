"""The program's Chrome on a machine with Common: ask Common, never start one.

Common ruling 20261201080408 gives each registered project its own Chrome
(NewsTracker = 9430 in tools/chromium-search/cdp-ports.json), with its profile
under D:\\WSL\\chrome-profiles\\NewsTracker, hardware acceleration off, started
on demand and closed after 10 idle minutes -- all done by `cs.py doctor`. So
where a Common checkout exists the program only asks doctor for the endpoint.

A failing doctor (non-zero exit, ok=false, PORT-BUSY, PROFILE-MISMATCH, a
timeout, no interpreter) means "no browser this run": BROWSER sources are
skipped as when no debug Chrome is found. It never falls back to a Chrome the
program starts itself, so a Common machine cannot slip out of the scheme.

Without Common (no cs.py at any candidate) none of this applies and the
standalone behaviour in chrome.py / preflight.py stays.

No environment override for the cs.py location: the candidates are fixed.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path, PurePosixPath

PROJECT = "NewsTracker"
DOCTOR_TIMEOUT = 120.0

if os.name == "nt":
    CS_CANDIDATES: tuple = (
        Path(r"\\wsl.localhost\Ubuntu\opt\common\repo\tools\chromium-search\cs.py"),
        Path(r"D:\Claude\Common\repo\tools\chromium-search\cs.py"),   # pre-2026-11-29 layout
    )
else:
    CS_CANDIDATES = (
        Path("/opt/common/repo/tools/chromium-search/cs.py"),
        Path("/mnt/d/Claude/Common/repo/tools/chromium-search/cs.py"),
    )

#: The last endpoint doctor gave, reused while it still answers.
_cached: str | None = None
#: Why the last lookup found no browser ('' after a success), for messages.
last_error = ""


def common_cs() -> Path | None:
    """Common's cs.py, or None when this machine has no Common checkout."""
    for p in CS_CANDIDATES:
        try:
            if Path(p).is_file():
                return Path(p)
        except OSError:   # an unreachable \\wsl.localhost share
            continue
    return None


def _windows_path(p: PurePosixPath, distro: str) -> str:
    parts = p.parts
    if len(parts) > 2 and parts[1] == "mnt" and len(parts[2]) == 1:
        return parts[2].upper() + ":\\" + "\\".join(parts[3:])
    return f"\\\\wsl.localhost\\{distro}" + str(p).replace("/", "\\")


def doctor_cmd(cs, *, posix: bool | None = None, distro: str | None = None) -> list[str]:
    """The doctor command line. From WSL it runs on Windows through py.exe,
    as Common's notice gives it; on Windows through the py launcher."""
    if posix is None:
        posix = os.name != "nt"
    if posix:
        win = _windows_path(PurePosixPath(str(cs)), distro or os.environ.get("WSL_DISTRO_NAME") or "Ubuntu")
        return ["py.exe", "-3", win, "doctor", "--project", PROJECT]
    launcher = ["py", "-3"] if shutil.which("py") else ["python"]
    return [*launcher, str(cs), "doctor", "--project", PROJECT]


def _run_doctor(cs: Path) -> dict:
    """Run doctor and return its JSON; raise RuntimeError on any failure."""
    # No cwd override: never stat or chdir into the /mnt/c root (user rule
    # 2026-12-01: no whole-/mnt/c operations; they trigger drvfs EIO).
    try:
        proc = subprocess.run(doctor_cmd(cs), capture_output=True, text=True,
                              timeout=DOCTOR_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"cs.py doctor 無法執行：{exc}") from exc
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        data = None
    if proc.returncode != 0 or not isinstance(data, dict):
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or [""]
        raise RuntimeError(f"cs.py doctor exit {proc.returncode}：{tail[0][:200]}")
    return data


def _alive(base: str) -> bool:
    import httpx
    try:
        return httpx.get(f"{base}/json/version", timeout=1.5).status_code == 200
    except Exception:
        return False


def endpoint() -> str | None:
    """The CDP base of NewsTracker's Chrome via Common, or None (see last_error).

    Reuses the last endpoint while it answers; otherwise runs doctor, which
    starts the Chrome if it was idle-closed."""
    global _cached, last_error
    if _cached and _alive(_cached):
        return _cached
    _cached = None
    cs = common_cs()
    if cs is None:
        last_error = "找不到 Common 的 cs.py"
        return None
    try:
        data = _run_doctor(cs)
    except RuntimeError as exc:
        last_error = str(exc)
        return None
    ep = data.get("endpoint")
    if not data.get("ok") or not ep:
        why = data.get("profile_check") or (data.get("cdp") or {}).get("error") or data.get("error")
        last_error = f"cs.py doctor 回報失敗：{why or 'ok=false'}"
        return None
    _cached, last_error = ep, ""
    return ep

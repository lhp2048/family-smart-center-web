# MXOnePeer Packaging Alignment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Align `family-smart-center-web` pack scripts and install/upgrade so one zip works for both the Family Smart portal and MXOnePeer nodes per `docs/superpowers/specs/2026-12-02-mxonepeer-packaging-design.md`.

**Architecture:** Tighten the existing deploy kernel (`server/deploy/*`) to record-strict install/upgrade with backup/rollback and `sh`/`bat` action-only script calls; switch Unix packing to Python zip; make root `service.sh` POSIX-compatible while keeping internal `scripts/` helpers.

**Tech Stack:** Python 3.10+ / FastAPI, vanilla JS frontend, bash/`sh` / cmd service scripts, pytest

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-02-mxonepeer-packaging-design.md`
- External contract: MXOnePeer `packaging/安装包说明.md` (manifestVersion=1, zip ≤512MB, `/` paths, no `..`/absolute/drive/`\`/symlink)
- Unix invoke: `sh service.sh <action>` only — no `--port` / `--force`
- Windows invoke: `service.bat <action>` only
- Actions: `install` | `start` | `stop` | `restart` | `status` | `uninstall`
- Install iff no record; upgrade iff record exists; upgrade failure restores directory and does not change record
- Fresh install runs only `install` (not restart); upgrade runs `install` then `restart`
- Scope: this repo only (`family-smart-center-web`)
- Do not change marketing page, tunnel control, or admin password flows

## File map

| File | Responsibility |
| --- | --- |
| `server/deploy/zip_safety.py` | Validate zip member paths + optional size |
| `server/deploy/manifest.py` | Strict `resolve_action` from records; keep normalize |
| `server/deploy/service.py` | analyze/apply, backup/rollback, `sh` invocation, post-extract plan |
| `server/deploy/restart_service.py` | Maintenance actions without extra args |
| `scripts/make_zip.py` | Safe pack (skip junk, reject bad names if any) |
| `scripts/pack.sh` | Call `make_zip.py` instead of system `zip` |
| `scripts/validate_manifest.py` | Also require platform service scripts in dist |
| `deploy/service.sh` | POSIX `sh` entry; ignore unknown extra args; echo convention words |
| `deploy/service.bat` | Action-only; tolerate leftover args |
| `public/js/deploy.js` | Use server action; show rollback message |
| `tests/test_zip_safety.py` | Path safety |
| `tests/test_deploy_action.py` | Strict install/upgrade |
| `tests/test_deploy_apply.py` | Replace broken `post_extract_service_plan` tests |
| `tests/test_self_upgrade_runner.py` | No `--port`/`--force` |
| `scripts/README.md` | Point at MXOnePeer contract |

---

### Task 1: Zip member path safety

**Files:**
- Create: `server/deploy/zip_safety.py`
- Test: `tests/test_zip_safety.py`

**Interfaces:**
- Produces: `validate_zip_members(archive: zipfile.ZipFile) -> None` raises `ManifestError` on bad paths; `is_safe_zip_member(name: str) -> bool`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_zip_safety.py
from __future__ import annotations

import io
import zipfile

import pytest

from server.deploy.manifest import ManifestError
from server.deploy.zip_safety import is_safe_zip_member, validate_zip_members


def test_rejects_parent_segment() -> None:
    assert is_safe_zip_member("../evil") is False
    assert is_safe_zip_member("a/../../b") is False


def test_rejects_absolute_and_drive_and_backslash() -> None:
    assert is_safe_zip_member("/etc/passwd") is False
    assert is_safe_zip_member("C:/Windows/notepad.exe") is False
    assert is_safe_zip_member("foo\\bar") is False


def test_accepts_posix_relative() -> None:
    assert is_safe_zip_member("family-product.json") is True
    assert is_safe_zip_member("scripts/lib/x.sh") is True


def test_validate_zip_members_raises() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../x.txt", "x")
    buf.seek(0)
    with zipfile.ZipFile(buf) as zf:
        with pytest.raises(ManifestError, match="非法"):
            validate_zip_members(zf)
```

- [ ] **Step 2: Run tests — expect FAIL**

Run: `cd /Users/muxin/Desktop/family-smart/family-smart-center-web && python -m pytest tests/test_zip_safety.py -v`  
Expected: FAIL (module not found)

- [ ] **Step 3: Implement**

```python
# server/deploy/zip_safety.py
from __future__ import annotations

import zipfile

from server.deploy.manifest import ManifestError


def is_safe_zip_member(name: str) -> bool:
    if not name or name.endswith("/"):
        return True  # directory entries ok if name otherwise safe
    if "\\" in name:
        return False
    if name.startswith("/") or name.startswith("\\"):
        return False
    if len(name) >= 2 and name[1] == ":":
        return False
    parts = name.split("/")
    if any(part == ".." for part in parts):
        return False
    if any(part.startswith("/") for part in parts):
        return False
    return True


def validate_zip_members(archive: zipfile.ZipFile) -> None:
    for info in archive.infolist():
        name = info.filename
        if not is_safe_zip_member(name):
            raise ManifestError(f"压缩包含非法路径: {name}")
        # ZipInfo.external_attr high bits: symlink on Unix often 0o120000 << 16
        is_symlink = (info.external_attr >> 16) & 0o170000 == 0o120000
        if is_symlink:
            raise ManifestError(f"压缩包不允许符号链接: {name}")
```

- [ ] **Step 4: Run tests — expect PASS**

Run: `python -m pytest tests/test_zip_safety.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add server/deploy/zip_safety.py tests/test_zip_safety.py
git commit -m "feat(deploy): validate zip member paths for MXOnePeer contract"
```

---

### Task 2: Strict install/upgrade action from records

**Files:**
- Modify: `server/deploy/manifest.py`
- Test: `tests/test_deploy_action.py`

**Interfaces:**
- Produces: `resolve_action(record: dict | None) -> dict` with keys `action` (`install`|`upgrade`), `actionLabel`, `message`
- Deprecates heuristic `suggest_action(manifest, record, install_dir)` — replace callers with `resolve_action(record)` (keep thin wrapper that ignores dir if needed for one release, or delete and update all call sites in Task 3)

- [ ] **Step 1: Write failing tests**

```python
# tests/test_deploy_action.py
from server.deploy.manifest import resolve_action


def test_no_record_means_install() -> None:
    result = resolve_action(None)
    assert result["action"] == "install"
    assert result["actionLabel"] == "安装"


def test_record_means_upgrade() -> None:
    result = resolve_action({"id": "x", "version": "1.0.0"})
    assert result["action"] == "upgrade"
    assert result["actionLabel"] == "更新"
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python -m pytest tests/test_deploy_action.py -v`  
Expected: FAIL (`resolve_action` missing)

- [ ] **Step 3: Implement in `manifest.py`**

```python
def resolve_action(record: dict[str, Any] | None) -> dict[str, Any]:
    if record:
        return {
            "action": "upgrade",
            "actionLabel": "更新",
            "message": "已有安装记录，将执行更新（覆盖后 install，再 restart）。",
        }
    return {
        "action": "install",
        "actionLabel": "安装",
        "message": "无安装记录，将执行首次安装。",
    }


def suggest_action(
    manifest: dict[str, Any],
    record: dict[str, Any] | None,
    install_dir: Path,
) -> dict[str, Any]:
    # Compatibility shim — ignore install_dir / file heuristics
    return resolve_action(record)
```

- [ ] **Step 4: Run — expect PASS**

Run: `python -m pytest tests/test_deploy_action.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add server/deploy/manifest.py tests/test_deploy_action.py
git commit -m "feat(deploy): resolve install vs upgrade from install records only"
```

---

### Task 3: Script invocation + post-extract plan

**Files:**
- Modify: `server/deploy/service.py` (`_run_script`, `_install_args`, `_restart_args`, add `post_extract_service_plan`)
- Modify: `server/deploy/restart_service.py` (drop `--port` from stop/restart args)
- Test: `tests/test_deploy_apply.py` (replace broken imports)
- Test: `tests/test_self_upgrade_runner.py`

**Interfaces:**
- Produces:
  - `post_extract_service_plan(system: str, *, self_upgrade: bool, action: str) -> str`  
    returns one of: `"install"` | `"install_then_restart"` | `"schedule"`
  - `_run_script` uses `["sh", str(script), *args]` for `.sh`
  - `_install_args` / `_restart_args` return `["install"]` / `["restart"]` only when service mode

- [ ] **Step 1: Rewrite `tests/test_deploy_apply.py`**

```python
from server.deploy.service import post_extract_service_plan


def test_install_only_install() -> None:
    assert post_extract_service_plan("linux", self_upgrade=False, action="install") == "install"
    assert post_extract_service_plan("windows", self_upgrade=False, action="install") == "install"


def test_upgrade_install_then_restart() -> None:
    assert post_extract_service_plan("linux", self_upgrade=False, action="upgrade") == "install_then_restart"
    assert post_extract_service_plan("windows", self_upgrade=False, action="upgrade") == "install_then_restart"


def test_self_upgrade_schedules() -> None:
    assert post_extract_service_plan("darwin", self_upgrade=True, action="upgrade") == "schedule"
```

- [ ] **Step 2: Update `tests/test_self_upgrade_runner.py` expectations**

Change `build_unix_self_upgrade_script` call to use `install_args=["install"]`, `restart_args=["restart"]`, and assert script body contains `sh ` + script path (or whatever implementation chooses — see Step 3). Prefer asserting generated script does **not** contain `--force` or `--port`.

- [ ] **Step 3: Implement helpers in `service.py`**

```python
def post_extract_service_plan(system: str, *, self_upgrade: bool, action: str) -> str:
    if self_upgrade:
        return "schedule"
    if action == "upgrade":
        return "install_then_restart"
    return "install"


def _install_args(platform_cfg: dict[str, Any], service_port: int | None) -> list[str]:
    return ["install"] if _service_mode(platform_cfg) else []


def _restart_args(platform_cfg: dict[str, Any], service_port: int | None) -> list[str]:
    return ["restart"] if _service_mode(platform_cfg) else []


def _run_script(...):
    if script.suffix.lower() == ".bat":
        cmd = ["cmd", "/c", str(script), *args]
    else:
        cmd = ["sh", str(script), *args]
    ...
```

Update `build_unix_self_upgrade_script` to invoke with `sh` instead of `bash`:

```python
return (
    "#!/bin/sh\n"
    "set -eu\n"
    f"sleep {int(delay_sec)}\n"
    f"cd {_quote_posix(str(target))}\n"
    f"sh {install_cmd} || echo 'install failed, continue restart'\n"
    f"sh {restart_cmd}\n"
    f"rm -f {_quote_posix(str(runner))}\n"
)
```

Where `install_cmd` / `restart_cmd` are still quoted script path + args (without nesting an extra `sh` on the path twice — prefer: `sh '…/service.sh' install`).

In `apply_package`, after extract:

```python
plan = post_extract_service_plan(system, self_upgrade=self_upgrade, action=final_action)
if plan == "schedule":
    restarted = _schedule_self_upgrade_restart(...)
elif plan == "install_then_restart" and platform_cfg:
    # run install then restart on Unix AND Windows
    ...
elif plan == "install" and platform_cfg:
    # run install only (Unix AND Windows)
    ...
```

Remove the branch that only logs Windows instructions.

In `restart_service.py`, change `_stop_args` / any restart args builders to omit `--port`.

- [ ] **Step 4: Run tests**

Run:  
`python -m pytest tests/test_deploy_apply.py tests/test_self_upgrade_runner.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add server/deploy/service.py server/deploy/restart_service.py tests/test_deploy_apply.py tests/test_self_upgrade_runner.py
git commit -m "feat(deploy): invoke service scripts with sh/bat action-only args"
```

---

### Task 4: Upgrade backup / rollback + zip safety in analyze/apply

**Files:**
- Modify: `server/deploy/service.py` (`apply_package`, `_extract_zip` / analyze)
- Test: `tests/test_deploy_rollback.py`

**Interfaces:**
- Produces: internal helpers `_backup_install_dir(target: Path) -> Path | None`, `_restore_install_dir(target: Path, backup: Path) -> None`, `_remove_backup(backup: Path | None) -> None`
- On upgrade: backup before extract; on any failure after backup, restore and re-raise/return error without `upsert_record`
- Call `validate_zip_members` when opening zip in `find_manifest_in_zip` **or** at start of analyze/apply after open

- [ ] **Step 1: Write failing rollback test**

Use `tmp_path`, create a fake install dir with a marker file, stub `_run_script` to raise `DeployError` after extract, call `apply_package` with staged zip that has matching id record. Assert marker restored and record version unchanged.

Minimal sketch (adapt to existing staging/record helpers in `server/deploy/records.py`):

```python
# tests/test_deploy_rollback.py
from pathlib import Path
from unittest.mock import patch

# Build a tiny zip with family-product.json id=demo_svc, platforms, validateFiles=["family-product.json"]
# Write install record pointing at tmp install dir containing marker.txt
# Patch server.deploy.service._run_script to raise DeployError("boom")
# apply_package(... action="upgrade")
# assert (install_dir / "marker.txt").is_file()
```

Also add a unit test that `find_manifest_in_zip` / analyze rejects zip with `../x`.

- [ ] **Step 2: Run — expect FAIL**

- [ ] **Step 3: Implement backup/restore in `apply_package`**

```python
backup: Path | None = None
try:
    if final_action == "upgrade" and target.exists():
        backup = target.parent / f".{target.name}.bak-{new_staging_id()[:8]}"
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(target, backup, symlinks=False)
    # extract + scripts + upsert
    ...
    if backup:
        shutil.rmtree(backup, ignore_errors=True)
except Exception:
    if backup and backup.exists():
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        shutil.move(str(backup), str(target))
        _log(logs, "更新失败，已恢复原目录", job_writer)
    raise
```

Wire `validate_zip_members` into `find_manifest_in_zip` right after opening the archive (so all callers get it).

Reject mismatched `action` vs `resolve_action(record)["action"]` early in `apply_package`.

- [ ] **Step 4: Run tests — PASS**

Run: `python -m pytest tests/test_deploy_rollback.py tests/test_zip_safety.py tests/test_deploy_action.py -v`

- [ ] **Step 5: Commit**

```bash
git add server/deploy/service.py server/deploy/manifest.py tests/test_deploy_rollback.py
git commit -m "feat(deploy): backup and restore install dir on failed upgrade"
```

---

### Task 5: POSIX `service.sh` (+ bat tolerance)

**Files:**
- Modify: `deploy/service.sh`
- Modify: `deploy/service.bat` (ignore extra args after action if present)
- Optional smoke: run `sh deploy/service.sh` with bad action → exit 1

**Interfaces:**
- Entry must work under `sh service.sh install` (no bashisms: no `[[ ]]`, no `${BASH_SOURCE}`, no `pipefail` if avoiding bash)
- Still may `exec sh`/`bash` into existing `scripts/install_service_*.sh` (those can remain bash)
- Print `installed` / etc. when underlying script succeeds — either wrap or ensure child prints; minimal approach: after successful child, echo convention word if child did not

Recommended minimal POSIX wrapper:

```sh
#!/bin/sh
# MXOnePeer / portal: sh service.sh <action>
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
SCRIPTS="$ROOT/scripts"
ACTION=${1:-}
# ignore extra args intentionally
case "$(uname -s)" in
  Darwin) PLATFORM_SUFFIX=mac ;;
  Linux) PLATFORM_SUFFIX=linux ;;
  *) echo "Unsupported OS: $(uname -s)" >&2; exit 1 ;;
esac
case "$ACTION" in
  install)
    sh "$SCRIPTS/install_service_${PLATFORM_SUFFIX}.sh"
    echo "installed"
    ;;
  start)
    sh "$SCRIPTS/start_service_${PLATFORM_SUFFIX}.sh"
    echo "started"
    ;;
  # ... stop/restart/status/uninstall similarly
esac
```

Note: if child scripts are bash-only, invoke with `bash` **internally** while the **entry** remains `sh`-parseable. Spec requires the node to call `sh service.sh`; the file must parse under `sh`.

- [ ] **Step 1: Rewrite `deploy/service.sh` as POSIX**
- [ ] **Step 2: Smoke**

Run: `cd deploy && sh -n service.sh && sh service.sh 2>&1 | head`  
Expected: usage / exit non-zero without bash errors

- [ ] **Step 3: Adjust `service.bat` to use `%1` only**
- [ ] **Step 4: Commit**

```bash
git add deploy/service.sh deploy/service.bat
git commit -m "fix(deploy): make service.sh POSIX for MXOnePeer sh invocation"
```

---

### Task 6: Pack scripts use Python zip + validate platform scripts

**Files:**
- Modify: `scripts/pack.sh` (replace `zip -r` with `make_zip.py`)
- Modify: `scripts/make_zip.py` (skip `.DS_Store`; refuse writing unsafe arcnames if somehow present)
- Modify: `scripts/validate_manifest.py` (when `--dist`, require `platforms` service scripts exist as files)
- Modify: `scripts/README.md`

- [ ] **Step 1: Update `make_zip.py` skip list**

```python
SKIP_NAMES = {".DS_Store"}
# in loop: if file_path.name in SKIP_NAMES: continue
```

- [ ] **Step 2: Change `pack.sh` pack section to**

```bash
"${PYTHON}" "${SCRIPT_DIR}/make_zip.py" "${DIST}" "${ZIP_FILE}"
```

- [ ] **Step 3: Extend `validate_manifest.py`**

After validateFiles check, if `check_dist`:

```python
import platform
system = platform.system().lower()
key = "darwin" if system == "darwin" else "windows" if system == "windows" else "linux"
cfg = (manifest.get("platforms") or {}).get(key) or {}
script = cfg.get("serviceScript") or ("service.bat" if key == "windows" else "service.sh")
if not (check_dist / script).is_file():
    raise ManifestError(f"dist 缺少当前系统维护脚本: {script}")
```

- [ ] **Step 4: Update README** — document MXOnePeer contract, `sh service.sh <action>`, no `--force` in portal calls; link to design spec.

- [ ] **Step 5: Smoke pack** (optional if env allows)

Run: `./scripts/pack.sh`  
Expected: `Packed: .../dist_out/family_smart_center_web.zip`

- [ ] **Step 6: Commit**

```bash
git add scripts/pack.sh scripts/make_zip.py scripts/validate_manifest.py scripts/README.md
git commit -m "build: pack zip via Python and validate platform service scripts"
```

---

### Task 7: Frontend deploy UX copy

**Files:**
- Modify: `public/js/deploy.js`

- [ ] **Step 1: Ensure preview uses `actionLabel`「安装」/「更新」 from server (already mostly true)**
- [ ] **Step 2: On apply failure, if logs/error contain `已恢复原目录`, surface that in toast/log header**
- [ ] **Step 3: Confirm button always posts `previewState.action` from analyze (already does) — remove any UI that lets user flip install↔upgrade if present**
- [ ] **Step 4: Manual check in browser against running portal (if up): parse zip with/without record**
- [ ] **Step 5: Commit**

```bash
git add public/js/deploy.js
git commit -m "fix(ui): align deploy labels with record-strict install/upgrade"
```

---

### Task 8: Full regression

- [ ] **Step 1: Run full deploy-related tests**

```bash
cd /Users/muxin/Desktop/family-smart/family-smart-center-web
python -m pytest tests/test_zip_safety.py tests/test_deploy_action.py tests/test_deploy_apply.py tests/test_deploy_rollback.py tests/test_self_upgrade_runner.py -v
```

Expected: all PASS

- [ ] **Step 2: Fix any failures**
- [ ] **Step 3: Final commit if needed for leftovers**

```bash
git status
# commit any remaining intentional changes from this plan only
```

---

## Spec coverage checklist

| Spec item | Task |
| --- | --- |
| Python zip, `/` paths, skip junk | 6 |
| Zip path safety / no symlinks | 1, 4 |
| Strict install/upgrade from records | 2, 4 |
| Backup/rollback on upgrade failure | 4 |
| `sh` / `bat` action-only | 3, 5 |
| Install → install only; upgrade → install+restart | 3 |
| Windows auto-run scripts | 3 |
| Self-upgrade schedule without extra args | 3 |
| Frontend labels / rollback message | 7 |
| README + tests | 6, 8 |
| No marketing/tunnel/password changes | (out of scope) |

## Self-review notes

- No TBD placeholders left in task steps.
- `suggest_action` kept as shim in Task 2 so Task 3/4 call sites stay green until fully switched to `resolve_action`.
- `post_extract_service_plan` defined in Task 3 to fix currently broken `tests/test_deploy_apply.py`.

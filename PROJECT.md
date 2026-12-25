# StreamStrike — Project Architecture & Release Guide

**StreamStrike** is the desktop live-streaming, scene-composition, and gameplay-recording studio in the **PWDS Strike Suite**, built on the pinned **OBS Studio `33.0.3`** native C/C++ & Qt 6 broadcast engine (`obsproject/obs-studio@f2aa9ce69caa7239ef26660b5889de4f53d9880e`, `GPL-2.0-or-later`) with a hash-locked StreamStrike identity/isolation overlay, bounded `#![no_std]` Rust audio-fader modules inside `libobs`, and Windows x64 portable release packaging for `PWDS-Strike-Launcher`.

---

## 1. Architecture Overview

| Layer | Path | Responsibility |
| --- | --- | --- |
| **Pinned OBS `33.0.3` Lock** | `foundation/obs-source.lock.json`, `tools/obs_foundation.py` | Verifies clean upstream `obsproject/obs-studio@f2aa9ce69caa7239ef26660b5889de4f53d9880e` (`33.0.3`) and recursive submodules (including `plugins/obs-browser` `2.27.6` + CEF `7871` v2) against pinned SHA-256 hashes before any build executes. |
| **Hash-Locked Overlay** | `foundation/branding/overlay.json`, `tools/obs_branding.py` | Exports an immutable copy of the verified donor into `foundation/streamstrike-obs`, applying exact input/output SHA-256-verified edits for StreamStrike branding, `%APPDATA%\StreamStrike` profile isolation, single-instance lock separation, auto-updater suppression, and `libobs` Rust fader integration without mutating the donor tree. |
| **Windows Root Launcher** | `foundation/branding/win-launcher/` | Native Win32 GUI executable (`StreamStrike.exe`, `/SUBSYSTEM:WINDOWS`) at the portable root with embedded 7-size `StreamStrike.ico` and `33.0.3` PE `VERSIONINFO`. Resolves `bin\64bit\obs64.exe` with `bin\64bit` working directory and forwards CLI arguments via `CreateProcessW` (zero console flash, zero shell parsing) for `PWDS-Strike-Launcher` compatibility. |
| **`#![no_std]` Rust Fader Staticlib** | `foundation/rust-fader/iec.rs`, `StreamStrikeFader.cmake` | Implements all six OBS audio fader conversion bodies (`iec_def_to_db`, `iec_db_to_def`, `cubic_def_to_db`, `cubic_db_to_def`, `log_def_to_db`, `log_db_to_def`) in allocation-free `#![no_std]` Rust (`edition = 2024`), compiled to `streamstrike_fader.lib` (Windows MSVC) and `libstreamstrike-fader.a` (Linux GNU C with 200,000-case differential oracle) and linked directly into `libobs`. |
| **Compatibility Crate & Scalar Parity** | `Cargo.toml`, `src/` | Standalone `streamstrike` Rust library and CLI (`streamstrike-cli.exe` in Windows bundles) preserving `.streamstrike` JSON validation, atomic save/recovery sidecars, and `src/obs_scalar.rs` 3-tier settings resolution parity (`user` -> `default` -> `autoselect`). |
| **Launcher Metadata** | `strike-app.json` | Canonical Strike Suite manifest (`id: "streamstrike"`, `lane: "bucket_b"`, `binary_name: "StreamStrike.exe"`, `portable_zip_pattern: "StreamStrike-windows-x64.zip"`, `appdata_dir: "%APPDATA%\\StreamStrike"`). |

---

## 2. 2026 Dark-Studio Native Qt UI & Isolation Modernization

- **OBS `33.0.3` Dark-Studio Native Qt 6 Frontend:** Retains OBS Studio's dark Qt 6 broadcast interface (`Yami` dark theme with crisp vector SVG scene/source toolbars verified at pixel level by `StreamStrikeCapture::toolbarIconReadiness`) while retiring the early experimental custom `eframe` prototype.
- **StreamStrike Product & Tray Identity (`StreamStrikeBranding.hpp`, `obs.rc.in`):**
  - Embeds the approved StreamStrike geometric mark (`assets/branding/StreamStrike-logo.png`, SHA-256 `86acca5004fbe90a471230159b452d3eb4a3663db30dac5d26523f43f470d926`) and 7-size Windows `assets/branding/StreamStrike.ico` (16/24/32/48/64/128/256 px) across `StreamStrike.exe`, `obs64.exe`, Qt window/application icons, and `PWDS` / `StreamStrike` PE `VERSIONINFO`.
  - Sets window title to `StreamStrike - OBS 33.0.3-streamstrike`, desktop entry ID to `com.pwds.streamstrike`, and system tray tooltip/notifications to `StreamStrike` with distinct **Idle**, **Active** (red badge), and **Paused** (amber knock-out pause bars) tray states.
- **Strict Configuration & Process Coexistence (`StreamStrikeConfig.hpp`, `platform-windows.cpp`):**
  - Non-portable profiles, scene collections, logs, crash sentinels, and plugin configs resolve exclusively to `%APPDATA%\StreamStrike` on Windows (`$XDG_CONFIG_HOME/StreamStrike` on Linux, `~/Library/Application Support/StreamStrike` on macOS, or `STREAMSTRIKE_CONFIG_DIR`).
  - Windows single-instance mutexes use `StreamStrikeCore` / `StreamStrikePortable` (and `/com/pwds/streamstrike` on X11), guaranteeing zero collision with or modification of any existing stock OBS Studio installation.
  - Portable bundles include `portable_mode.txt` and `disable_updater.txt` at the root.
- **Zero Upstream Updater Leaks:**
  - `OBSApp::IsUpdaterDisabled()` unconditionally returns `true`, `EnableAutoUpdates` defaults to `false`, Windows builds pass `-DENABLE_UPDATER=OFF`, and release packaging verifies zero `updater.exe` binaries ship in the bundle.

---

## 3. Local Development & Testing

### Prerequisites

- **Rust `1.85+`** (`edition = 2024`, `x86_64-pc-windows-msvc` on Windows or `x86_64-unknown-linux-gnu` on Linux)
- **Python `3.11+`** and **Git** (configured with `core.autocrlf=false` and `core.symlinks=true` on Windows)
- **CMake `3.28+`**
- **Windows x64:** Visual Studio Build Tools with MSVC `14.44` (`v143` + ATL), Windows 11 SDK (`10.0.26100.0`), plus OBS prebuilt `obs-deps` (`2026-10-23`), `Qt6` (`2026-10-23`), and `CEF 7871` v2
- **Ubuntu 26.04 x86_64:** GCC, Ninja, Qt 6 Widgets/SVG plugins, Xvfb/Openbox/stalonetray (for native capture verification), and `CEF 7871` v2

### Preserved Compatibility Crate & Guardrail Tests

```powershell
# Rust manifest, unit tests, and 216-case OBS scalar/numeric parity suite
cargo metadata --no-deps --format-version 1
cargo test --locked --all-targets
cargo run --locked --bin streamstrike -- show docs/evidence/demo.streamstrike

# Cross-platform Python donor & capture contract tests
python -m unittest tests/test_obs_foundation.py tests/test_obs_capture.py -v
```

On Ubuntu 26.04 (with `gcc`, `readelf`, and `ldd` present), run the full ELF closure and 200,000-pattern C/Rust fader differential suite:

```sh
python3 -m unittest discover -s tests -p 'test_obs_*.py' -v
```

### Full Branded OBS `33.0.3` Build (Windows x64)

```powershell
git config --global core.autocrlf false
git config --global core.symlinks true

python tools/obs_foundation.py fetch
python tools/obs_foundation.py build --cef-root "$PWD\foundation\obs-studio\.deps\cef_binary_7871_windows_x64"
python tools/obs_branding.py prepare
python tools/obs_branding.py build
python tools/obs_branding.py evidence
```

`tools/obs_branding.py build` compiles `streamstrike_fader.lib` into `libobs`, configures `-DENABLE_UPDATER=OFF`, builds `bin/64bit/obs64.exe` and the root `StreamStrike.exe` launcher, verifies the runtime file inventory receipt, and outputs `StreamStrike-33.0.3-windows-x64-portable.zip` + `build-manifest.json` under `foundation/streamstrike-obs/build_x64/`.

---

## 4. Windows Release Workflow

[`.github/workflows/release-windows.yml`](.github/workflows/release-windows.yml) builds and packages the Windows x64 portable release on `windows-latest` via `workflow_dispatch` and `v*` tag pushes:

1. Enforces LF/symlink Git checkout fidelity (`core.autocrlf=false`, `core.symlinks=true`) and validates `strike-app.json` plus Python source/capture contracts.
2. Runs `cargo test --locked --all-targets` and builds the release compatibility CLI (`streamstrike-cli.exe`).
3. Checks out `obsproject/obs-studio@f2aa9ce69caa7239ef26660b5889de4f53d9880e` (`33.0.3`) with recursive submodules, verifies `foundation/obs-source.lock.json`, and prepares `foundation/streamstrike-obs` via `foundation/branding/overlay.json`.
4. Provisions `obs-deps`, `Qt6`, `CEF 7871` v2, and MSVC `14.44` ATL via upstream `build-obs`, then builds branded StreamStrike (`StreamStrike.exe`, `bin/64bit/obs64.exe`, `streamstrike_fader.lib` linked into `obs.dll`).
5. Verifies zero upstream `updater.exe` binaries exist, smoke-tests `StreamStrike.exe --streamstrike-launcher-check` and `streamstrike-cli.exe`, and emits:
   - `dist/StreamStrike-windows-x64.zip` (flat portable bundle with root `StreamStrike.exe`, `streamstrike-cli.exe`, `bin/64bit/obs64.exe`, `portable_mode.txt`, `disable_updater.txt`, `COPYING`, `ATTRIBUTION.md`, `PROJECT.md`, `strike-app.json`, and `build-manifest.json`)
   - `dist/StreamStrike-<version>-windows-x64-portable.zip`
   - `dist/build-manifest.json` (SHA-256 digests, version, commit, `binary_name`, `fader_staticlib_sha256`, and file inventory)
   - `dist/StreamStrike-windows-x64.zip.sha256` and `dist/SHA256SUMS.txt`
6. Uploads the `StreamStrike-windows-x64` workflow artifact and publishes a GitHub Release automatically on `v*` tags.

---

## 5. License & Attribution

StreamStrike's OBS Studio `33.0.3` foundation and derived `libobs` parity/fader modules are licensed under **`GPL-2.0-or-later`** ([`evidence/upstream/COPYING`](evidence/upstream/COPYING)). Every binary distribution bundles `COPYING`, `ATTRIBUTION.md`, `PROJECT.md`, and `strike-app.json`, and full source code plus deterministic overlay manifests (`foundation/branding/overlay.json`) and build tooling (`tools/`) are published in this repository. See [`ATTRIBUTION.md`](ATTRIBUTION.md) for complete upstream provenance.

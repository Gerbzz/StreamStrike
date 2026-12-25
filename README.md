<p align="center">
  <img src="assets/branding/StreamStrike-logo.png" alt="StreamStrike product logo" width="128" height="128">
</p>

<p align="center">
  <a href="https://prowebdevsolutions.com"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/PWDS-logo-orange.svg">
    <img src="assets/branding/PWDS-logo.png" alt="PWDS company logo" width="120">
  </picture></a>
</p>
<p align="center"><strong>Published by PWDS</strong></p>

<h1 align="center">StreamStrike</h1>

**StreamStrike** is PWDS's desktop live-streaming and gameplay recording studio built directly on the official **OBS Studio `33.0.3`** native C/C++ & Qt 6 engine (`obsproject/obs-studio@f2aa9ce69caa7239ef26660b5889de4f53d9880e`, upgraded +29 commits from `33.0.0`), paired with a hash-locked StreamStrike identity/isolation overlay and bounded `#![no_std]` Rust `libobs` module boundaries.

## Key Capabilities & 33.0.3 Upgrade Highlights

- **Pinned OBS `33.0.3` Foundation (`f2aa9ce69caa7239ef26660b5889de4f53d9880e`):**
  - Pulls all 29 stable `33.0.1`–`33.0.3` fixes over `33.0.0` (`72e86655`), including critical Windows startup and D3D11 stale vertex-buffer crash fixes, **WebGPU support on Windows for browser sources** (`obs-browser` `2.27.6` + CEF `7871` v2), Hybrid MP4 time-splitting fix, YouTube AutoStop fix, OAuth login navigation crash fix, DeckLink audio dropout fix, Windows VirtualCam DLL lock/thread-safety fixes, and MSVC `14.44` toolset support.
- **Isolated User Profiles & Coexistence (`%APPDATA%\StreamStrike`):**
  - Non-portable configuration, profiles, scene collections, logs, crash sentinels, and plugin settings resolve under `%APPDATA%\StreamStrike` on Windows (`$XDG_CONFIG_HOME/StreamStrike` on Linux, `~/Library/Application Support/StreamStrike` on macOS, or `STREAMSTRIKE_CONFIG_DIR`), with an isolated single-instance mutex (`StreamStrikeCore` / `/com/pwds/streamstrike`). Existing stock OBS Studio installations and profiles are never touched or clobbered.
  - Windows portable packaging bundles `portable_mode.txt` and `disable_updater.txt` alongside `COPYING` and `build-manifest.json` for `PWDS-Strike-Launcher`.
- **Upstream Auto-Updater Disabled:**
  - `OBSApp::IsUpdaterDisabled()` returns `true` and `EnableAutoUpdates` defaults to `false`, ensuring StreamStrike never queries `obsproject.com` update manifests or prompts users to overwrite StreamStrike with upstream OBS builds.
- **Cross-Platform Branded Qt & Windows PE Identity:**
  - Wires the approved StreamStrike geometric mark (`assets/branding/StreamStrike-logo.png` + 7-size Windows `assets/branding/StreamStrike.ico`) into the Qt application/window icon, `StreamStrike - OBS 33.0.3-streamstrike` title, Windows PE `VERSIONINFO`/icon resource (`obs.rc.in`), and idle/active/paused system tray icons.
- **Bounded Rust Runtime & Compatibility Modules:**
  - [`foundation/rust-fader/`](docs/OBS_REMAINING_FADERS.md) (`iec.rs`, `#![no_std]`): ports all six OBS fader conversion bodies (`iec`, `cubic`, `log` deflection↔dB) to Rust and links them into `libobs` on both Linux x86_64 (GNU C with 200,000-case FMA/separate build oracle) and Windows x86_64 (MSVC `streamstrike_fader.lib`). System `libm`/UCRT transcendental calls and C fader state remain transitional C/C++.
  - [`src/obs_scalar.rs`](docs/OBS_SCALAR_PARITY.md): verified Rust port of OBS boolean, UTF-8 string, and numeric settings tier resolution (`user` → `default` → `autoselect`).
  - Root `streamstrike` crate & CLI: preserves legacy `.streamstrike` JSON project validation, atomic storage, and recovery-sidecar protection.

## Verified Native OBS Frontend Baseline

![Actual StreamStrike-branded OBS frontend with original toolbar icons, in a safe-mode empty-scene fixture](assets/screenshots/streamstrike-obs-linux-20261024.png)

Historical Linux X11 native window capture from [`aa18f3bc`](https://github.com/Gerbzz/StreamStrike/commit/aa18f3bcb9cf696933e08e0116debc07bd15c18b) ([hosted run 40121353686](https://github.com/Gerbzz/StreamStrike/actions/runs/40121353686); [provenance sidecar](assets/screenshots/streamstrike-obs-linux-20261024.provenance.json)), verifying the native OBS Qt dark UI with StreamStrike window/tray branding and original SVG toolbar icons. Fresh `33.0.3` Ubuntu 26.04 and Windows Server 2025 builds execute in [`.github/workflows/obs-foundation.yml`](.github/workflows/obs-foundation.yml).

## Developer Build & Verification

### Windows x64 (MSVC 14.44 + CMake 3.28+ + Rust 1.85+/edition 2024)

With official OBS prebuilt dependencies (`obs-deps` `2026-10-23`, Qt6 `2026-10-23`, and CEF `7871` v2 per [`CMakePresets.json`](evidence/upstream/CMakePresets.json)) provisioned in `foundation/obs-studio`:

```powershell
python tools/obs_foundation.py fetch
python tools/obs_foundation.py build --cef-root "$PWD\foundation\obs-studio\.deps\cef_binary_7871_windows_x64"
python tools/obs_branding.py prepare
python tools/obs_branding.py build
python tools/obs_branding.py evidence
```

`tools/obs_branding.py build` on Windows compiles `foundation/streamstrike-obs` with `--preset windows-x64` (`-DENABLE_UPDATER=OFF`), embeds `StreamStrike.ico` and `StreamStrike` PE metadata, links `streamstrike_fader.lib` into `libobs`, builds the root `StreamStrike.exe` portable GUI launcher (`foundation/branding/win-launcher/`), and emits `StreamStrike-33.0.3-windows-x64-portable.zip` plus `build-manifest.json` under `foundation/streamstrike-obs/build_x64/`. Automated GitHub Release packaging (`StreamStrike-windows-x64.zip` + `build-manifest.json`) executes in [`.github/workflows/release-windows.yml`](.github/workflows/release-windows.yml) using [`strike-app.json`](strike-app.json); see [`PROJECT.md`](PROJECT.md) for full architecture and release details.

### Ubuntu 26.04 x86_64 (GCC + Ninja + Qt6 SVG plugins + CEF 7871 v2 + Rust)

```sh
python3 tools/obs_foundation.py fetch
python3 tools/obs_foundation.py build --cef-root "$PWD/foundation/obs-studio/.deps/cef_binary_7871_linux_x86_64"
python3 tools/obs_branding.py prepare
python3 tools/obs_branding.py build
python3 tools/verify_obs_fader.py
```

Before building on Ubuntu, retain `.deps/cef_binary_7871_linux_x86_64_v2.tar.xz` (SHA-256 `3f5c74f8c4c4b24dbbe9ff4cff7ba764aa4d0a72127b96976342e4360e435db3`) and its extracted `.deps/cef_binary_7871_linux_x86_64` directory inside the donor checkout so `tools/obs_components.py` can verify full ELF dependency ownership closure. See [`docs/OBS_BRANDING.md`](docs/OBS_BRANDING.md) and [`docs/OBS_FOUNDATION.md`](docs/OBS_FOUNDATION.md).

## Preserved Legacy `.streamstrike` CLI & Parity Tests

```sh
cargo test --locked --all-targets
cargo run --locked --bin streamstrike -- show PATH.streamstrike
```

The root CLI remains a standalone `.streamstrike` JSON compatibility utility (never opening capture devices or overwriting user files in place when recovery sidecars exist).

## License & Attribution

OBS Studio is licensed under **`GPL-2.0-or-later`** ([`evidence/upstream/COPYING`](evidence/upstream/COPYING)). See [`ATTRIBUTION.md`](ATTRIBUTION.md) for complete upstream commit provenance, license obligations, and PWDS/StreamStrike artwork details.

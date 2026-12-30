<p align="center">
  <a href="https://gerbzz.github.io/StreamStrike/"><strong>StreamStrike website</strong></a>
  &nbsp; · &nbsp; <a href="https://github.com/Gerbzz/StreamStrike/releases/latest">Windows download</a>
  &nbsp; · &nbsp; <a href="https://gerbzz.github.io/StreamStrike/#ch-timeline">Gallery</a>
</p>

<p align="center">
  <a href="https://gerbzz.github.io/StreamStrike/"><img src="assets/branding/StreamStrike-logo.png" width="112" height="112" alt="StreamStrike product logo" /></a>
</p>

<h1 align="center">StreamStrike</h1>

<p align="center">
  <strong>Desktop live-streaming and gameplay recording studio built on pinned OBS Studio <code>33.0.3</code> with bounded <code>#![no_std]</code> Rust audio faders, isolated profiles, and portable Windows releases.</strong>
</p>

<p align="center">
  OBS 33.0.3 + Bounded Rust &nbsp; · &nbsp; Windows x64 &amp; Linux &nbsp; · &nbsp; <a href="evidence/upstream/COPYING">GPL-2.0-or-later</a> &nbsp; · &nbsp; <a href="https://github.com/Gerbzz/StreamStrike/actions/workflows/release-windows.yml">Windows builds</a> &nbsp; · &nbsp; <a href="ATTRIBUTION.md">Attribution</a>
</p>

<p align="center">
  <a href="https://gerbzz.github.io/StreamStrike/"><img src="docs/screenshots/streamstrike-dark-studio-populated.png" width="100%" alt="Live Windows x64 capture of StreamStrike in PWDS Dark Studio showing Scenes, Sources, live Audio Mixer VU meters, Scene Transitions, and Broadcast Tally Controls" /></a>
</p>

<sub>Fresh Windows x64 live capture of StreamStrike (`33.0.7-streamstrike` on pinned OBS Studio `33.0.3`) running the committed **PWDS Dark Studio** (`PWDS_Dark_Studio.ovt`) theme with active stereo Audio Mixer meters, Broadcast Tally Controls, tabular monospace telemetry, and isolated portable config (verified by [`tests/e2e_windows_smoke.py`](tests/e2e_windows_smoke.py)). Companion **PWDS Light Studio** ([`docs/screenshots/streamstrike-light-studio.png`](docs/screenshots/streamstrike-light-studio.png)), **Studio Mode** ([`docs/screenshots/streamstrike-dark-studio-mode.png`](docs/screenshots/streamstrike-dark-studio-mode.png)), and **Live Recording** ([`docs/screenshots/streamstrike-dark-studio-recording.png`](docs/screenshots/streamstrike-dark-studio-recording.png)) captures are archived under [`docs/screenshots/`](docs/screenshots/).</sub>

## Quick Start

<p align="center">
  <img src="docs/assets/streamstrike-overview.svg" alt="OBS 33.0.3 native engine, bounded Rust audio faders, and isolated StreamStrike profiles." width="100%" />
</p>

1. Download the [latest Windows x64 portable ZIP](https://github.com/Gerbzz/StreamStrike/releases/latest) (`StreamStrike-windows-x64.zip`), extract it to any folder, and open `StreamStrike.exe`.
2. Verify your download in PowerShell against `StreamStrike-windows-x64.zip.sha256` or `SHA256SUMS.txt` attached to the same release:
   ```powershell
   Get-FileHash .\StreamStrike-windows-x64.zip -Algorithm SHA256
   ```
3. StreamStrike launches `bin\64bit\obs64.exe` with zero console flash and ships `portable_mode.txt` and `disable_updater.txt` alongside `COPYING` and `build-manifest.json` for `PWDS-Strike-Launcher`.
4. Non-portable profiles, scene collections, logs, crash sentinels, and plugin settings stay isolated under `%APPDATA%\StreamStrike` (or `$XDG_CONFIG_HOME/StreamStrike` on Linux, `~/Library/Application Support/StreamStrike` on macOS, or `STREAMSTRIKE_CONFIG_DIR`) with separate single-instance locks (`StreamStrikeCore` / `/com/pwds/streamstrike`). Existing stock OBS Studio installations and profiles are never touched.

## Inside the Studio

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/assets/streamstrike-studio-deck.png"><img src="docs/assets/streamstrike-studio-deck.png" width="100%" alt="Detail view of Sources, Properties, Filters, Audio Mixer, Scene Transitions, and Broadcast Controls" /></a>
      <br/><strong>OBS 33.0.3 + <code>#![no_std]</code> Rust audio faders</strong><br/>
      Pinned to <code>obsproject/obs-studio@f2aa9ce6</code> (+29 fixes over 33.0.0) with <code>obs-browser</code> 2.27.6 + CEF 7871 v2 (WebGPU on Windows), D3D11/VirtualCam/Hybrid MP4/DeckLink fixes, and all six <code>iec</code>/<code>cubic</code>/<code>log</code> audio fader conversion bodies linked into <code>libobs</code> from Rust.
    </td>
    <td width="50%" valign="top">
      <a href="docs/assets/streamstrike-controls-deck.png"><img src="docs/assets/streamstrike-controls-deck.png" width="100%" alt="Detail view of Scene Transitions, Start Streaming, Start Recording, Studio Mode, Settings, and live CPU/FPS status telemetry" /></a>
      <br/><strong>Isolated coexistence &amp; zero upstream updater leaks</strong><br/>
      <code>OBSApp::IsUpdaterDisabled()</code> returns <code>true</code>, <code>EnableAutoUpdates</code> defaults to <code>false</code>, Windows builds pass <code>-DENABLE_UPDATER=OFF</code>, and CI fails closed if any upstream <code>*updater*.exe</code> leaks into the bundle.
    </td>
  </tr>
</table>

- **PWDS Dark Studio & PWDS Light Studio Themes (`foundation/branding/themes/`):** Committed Qt 6 `.ovt` themes with pure Spotify Neutral Dark surfaces (`#000000` / `#121212` / `#181818` / `#242424` / `#282828`) and PWDS Strike Orange (`#F97316` / `#FB923C` / `#EA580C`) accents, WCAG 2.1 AA/AAA contrast (`>= 4.5:1` text, `>= 7.0:1` `#000000` on Strike Orange fills, `>= 3:1` borders/controls), high-visibility 2px keyboard focus rings, Broadcast Tally Controls hierarchy (PWDS Strike Orange primary Stream CTA, Crimson live Record, Broadcast Gold Studio Mode, Emerald auxiliary states), tabular monospace telemetry, and DPI-safe toolbar hit targets.
- **Cross-Platform Branded Qt, Help/About & Windows PE Identity:** Wires the approved v2 StreamStrike mark (`assets/branding/StreamStrike-logo.png` + 7-size Windows `assets/branding/StreamStrike.ico`) into Qt application/window icons, About dialog, clean product titles, brand-safe Help links (zero upstream `obsproject.com` log-upload/Discord leaks), Windows PE `VERSIONINFO`/icon resources (`obs.rc.in`), and distinct **Idle**, **Active** (red badge), and **Paused** (amber knockout bars) system tray states.
- **Native `.streamstrike` File Association & OBS Scene-Collection Bridge (`src/obs_bridge.rs`, `StreamStrikeLauncher.cpp`):** Opening a `.streamstrike` file with `StreamStrike.exe` converts scenes, sources, and audio gain/mute settings via `streamstrike-cli.exe install-obs` into the isolated StreamStrike profile without modifying the original `.streamstrike` file, then opens `obs64.exe` straight into that collection and active scene.
- **Bounded Rust Runtime & Compatibility Modules:**
  - [`foundation/rust-fader/`](docs/OBS_REMAINING_FADERS.md) (`iec.rs`, `#![no_std]`): ports all six OBS fader conversion bodies (`iec`, `cubic`, `log` deflection↔dB) to Rust and links them into `libobs` on both Linux x86_64 (GNU C with 200,000-case FMA/separate build oracle) and Windows x86_64 (MSVC `streamstrike_fader.lib`). System `libm`/UCRT transcendental calls and C fader state remain transitional C/C++.
  - [`src/obs_scalar.rs`](docs/OBS_SCALAR_PARITY.md): verified Rust port of OBS boolean, UTF-8 string, and numeric settings tier resolution (`user` → `default` → `autoselect`, 216-row C oracle).
  - Root `streamstrike` crate & `streamstrike-cli.exe`: preserves legacy `.streamstrike` JSON project validation, atomic `.tmp`/`.bak` storage, and recovery-sidecar protection.

## Development

<details>
<summary><strong>Workspace guide</strong> · Pinned donor, hash-locked overlay, Win32 launcher, and bounded Rust modules</summary>

| Path | What it does |
| --- | --- |
| [`foundation/obs-source.lock.json`](foundation/obs-source.lock.json) | Pins official `obsproject/obs-studio@f2aa9ce69caa7239ef26660b5889de4f53d9880e` (`33.0.3`) and SHA-256 source/build checksums. |
| [`foundation/branding/`](docs/OBS_BRANDING.md) | Hash-locked `overlay.json` plus `StreamStrikeBranding.hpp`, `StreamStrikeConfig.hpp`, and `StreamStrikeCapture.hpp`. |
| [`foundation/branding/win-launcher/`](foundation/branding/win-launcher/StreamStrikeLauncher.cpp) | Native Win32 GUI `StreamStrike.exe` portable root launcher (`/SUBSYSTEM:WINDOWS`, 7-size `.ico`, forwards args to `bin\64bit\obs64.exe`). |
| [`foundation/rust-fader/`](docs/OBS_REMAINING_FADERS.md) | `#![no_std]` Rust staticlib (`iec.rs`, `StreamStrikeFader.cmake`) implementing all six OBS audio fader conversion bodies inside `libobs`. |
| [`src/obs_scalar.rs`](docs/OBS_SCALAR_PARITY.md) | Owned Rust port of OBS three-tier scalar settings resolution (`user` → `default` → `autoselect`). |
| [`src/`](src/main.rs) | Preserved `.streamstrike` JSON compatibility CLI (`streamstrike-cli.exe`), schema validation, and crash-safe atomic storage (`src/storage.rs`). |
| [`tools/`](docs/OBS_FOUNDATION.md) | Donor fetch/verify (`obs_foundation.py`), hash-locked branding/build (`obs_branding.py`), ELF/CEF closure (`obs_components.py`, `obs_runtime.py`), and fader verification (`verify_obs_fader.py`). |
| [`strike-app.json`](strike-app.json) | Canonical PWDS Strike Suite manifest for `PWDS-Strike-Launcher` and Windows release packaging. |

</details>

<details>
<summary><strong>Build and verify on Windows &amp; Linux</strong></summary>

### Windows x64 (MSVC 14.44 + CMake 3.28+ + Rust 1.85+/edition 2024)

With official OBS prebuilt dependencies (`obs-deps` `2026-10-23`, Qt6 `2026-10-23`, and CEF `7871` v2 per [`CMakePresets.json`](evidence/upstream/CMakePresets.json)) provisioned in `foundation/obs-studio`:

```powershell
python tools/obs_foundation.py fetch
python tools/obs_foundation.py build --cef-root "$PWD\foundation\obs-studio\.deps\cef_binary_7871_windows_x64"
python tools/obs_branding.py prepare
python tools/obs_branding.py build
python tools/obs_branding.py evidence
```

`tools/obs_branding.py build` on Windows compiles `foundation/streamstrike-obs` with `--preset windows-x64` (`-DENABLE_UPDATER=OFF`), embeds `StreamStrike.ico` and `StreamStrike` PE metadata, links `streamstrike_fader.lib` into `libobs`, builds the root `StreamStrike.exe` portable GUI launcher, and emits `StreamStrike-33.0.7-windows-x64-portable.zip` plus `build-manifest.json` under `foundation/streamstrike-obs/build_x64/`. Automated GitHub Release packaging (`StreamStrike-windows-x64.zip`, `StreamStrike-<version>-windows-x64-portable.zip`, `SHA256SUMS.txt`, and `build-manifest.json`) executes in [`.github/workflows/release-windows.yml`](.github/workflows/release-windows.yml) using [`strike-app.json`](strike-app.json); see [`PROJECT.md`](PROJECT.md) for full architecture and release details.

### Ubuntu 26.04 x86_64 (GCC + Ninja + Qt6 SVG plugins + CEF 7871 v2 + Rust)

```sh
python3 tools/obs_foundation.py fetch
python3 tools/obs_foundation.py build --cef-root "$PWD/foundation/obs-studio/.deps/cef_binary_7871_linux_x86_64"
python3 tools/obs_branding.py prepare
python3 tools/obs_branding.py build
python3 tools/verify_obs_fader.py
```

Before building on Ubuntu, retain `.deps/cef_binary_7871_linux_x86_64_v2.tar.xz` (SHA-256 `3f5c74f8c4c4b24dbbe9ff4cff7ba764aa4d0a72127b96976342e4360e435db3`) and its extracted `.deps/cef_binary_7871_linux_x86_64` directory inside the donor checkout so `tools/obs_components.py` can verify full ELF dependency ownership closure. See [`docs/OBS_BRANDING.md`](docs/OBS_BRANDING.md) and [`docs/OBS_FOUNDATION.md`](docs/OBS_FOUNDATION.md).

### Preserved Legacy `.streamstrike` CLI & Parity Tests

```sh
cargo test --locked --all-targets
cargo run --locked --bin streamstrike -- show docs/evidence/demo.streamstrike
```

The root CLI remains a standalone `.streamstrike` JSON compatibility utility (never opening capture devices or overwriting user files in place when recovery sidecars exist).

</details>

## License, Attribution & Releases

<p align="center">
  <a href="https://prowebdevsolutions.com"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/PWDS-logo-orange.svg">
    <img src="assets/branding/PWDS-logo.png" alt="PWDS company logo" width="120">
  </picture></a>
</p>
<p align="center"><strong>Published independently by Pro Web Dev Solutions (PWDS)</strong></p>

OBS Studio and StreamStrike's derived `libobs` parity/fader modules are licensed under **`GPL-2.0-or-later`** ([`evidence/upstream/COPYING`](evidence/upstream/COPYING)). StreamStrike is **not** an official product of, endorsed by, or affiliated with the OBS Project. See [`ATTRIBUTION.md`](ATTRIBUTION.md) for complete upstream commit provenance, license obligations, and PWDS/StreamStrike artwork details, and [`PROJECT.md`](PROJECT.md) for architecture and Windows release signing (`Azure Artifact Signing` + `SHA256SUMS.txt` in [`.github/workflows/release-windows.yml`](.github/workflows/release-windows.yml)).

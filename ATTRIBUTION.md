# Attribution & Open-Source Provenance

## Upstream Application Foundation (`obsproject/obs-studio`)

StreamStrike's broadcast, capture, compositing, encoding, and native Qt desktop frontend foundation is derived from **OBS Studio**:

- **Upstream Repository:** `https://github.com/obsproject/obs-studio.git`
- **Pinned Release Tag & Commit:** `33.0.3` (`f2aa9ce69caa7239ef26660b5889de4f53d9880e`)
  - Upgraded from OBS `33.0.0` (`72e86655715d9a25d69ce446aa4dd44ba58e10d2`, +29 release commits on the `33.0.x` stable track; live `master` `1aa92f2402ef4ef79c867e412a57ddc2f344e276` is +110 commits ahead on `33.1.0-beta1`).
- **Pinned Browser Submodule (`plugins/obs-browser`):** `obsproject/obs-browser` `2.27.6` (`08a0ada1d77b7003735823ff07cf1be1fb427ac1`), paired with Chromium Embedded Framework (CEF) `7871` revision 2 (`_v2`).
- **License:** **GNU General Public License v2.0 or later (`GPL-2.0-or-later`)** — see verbatim upstream [`evidence/upstream/COPYING`](evidence/upstream/COPYING).
- **Affiliation Notice:** StreamStrike is published independently by **Pro Web Dev Solutions (PWDS)** and is **not** an official product of, endorsed by, or affiliated with the OBS Project.

All upstream copyright headers and GPL-2.0-or-later notices in [`evidence/upstream/`](evidence/upstream/), derived Rust parity/fader modules ([`src/obs_scalar.rs`](src/obs_scalar.rs), [`foundation/rust-fader/iec.rs`](foundation/rust-fader/iec.rs), [`foundation/rust-fader/oracle.c`](foundation/rust-fader/oracle.c)), and donor checkouts are preserved verbatim. Any binary distribution of StreamStrike must provide corresponding source code, overlay manifests (`foundation/branding/overlay.json`), build scripts (`tools/`), and third-party dependency notices (OBS Studio, Qt 6, FFmpeg, CEF, x264, MbedTLS, Detours, nlohmann_json) in accordance with GPL-2.0-or-later.

## StreamStrike First-Party Overlay & Rust Modules

- **`foundation/branding/` (`StreamStrikeBranding.hpp`, `StreamStrikeConfig.hpp`, `StreamStrikeCapture.hpp`, `overlay.json`):**
  - Hash-locked overlay applying StreamStrike window/tray/PE `.ico` identity (`StreamStrike - OBS 33.0.3-streamstrike`).
  - Isolates non-portable user configuration, profiles, scene collections, logs, crash sentinels, and plugin settings under `%APPDATA%\StreamStrike` on Windows (`$XDG_CONFIG_HOME/StreamStrike` on Linux, `~/Library/Application Support/StreamStrike` on macOS, or `STREAMSTRIKE_CONFIG_DIR` when set), and isolates the single-instance mutex (`StreamStrikeCore` / `/com/pwds/streamstrike`) so a user's existing OBS Studio installation and profiles are never modified.
  - Disables upstream OBS auto-updater network checks (`IsUpdaterDisabled() == true`, `EnableAutoUpdates = false`) so StreamStrike never prompts to overwrite itself with upstream OBS builds.
- **`foundation/rust-fader/` (`iec.rs`, `StreamStrikeFader.cmake`, `build_fader.py`, `oracle.c`):**
  - `#![no_std]` Rust staticlib implementing OBS's six fader conversion bodies (`iec_def_to_db`, `iec_db_to_def`, `cubic_def_to_db`, `cubic_db_to_def`, `log_def_to_db`, `log_db_to_def`) derived from `libobs/obs-audio-controls.c` (Copyright (C) 2014 Leonhard Oelke; 2023 Lain Bailey, `GPL-2.0-or-later`), linked into `libobs` on both Linux x86_64 (GNU C with 200,000-pattern build-time FMA/separate differential oracle) and Windows x86_64 (MSVC `streamstrike_fader.lib`).
- **Root Rust Crate (`Cargo.toml`, `src/`):**
  - Preserves legacy `.streamstrike` JSON validation, atomic storage, recovery-sidecar protection, and bounded `src/obs_scalar.rs` tier-precedence parity (`libobs/obs-data.c`, Copyright (C) 2023 Lain Bailey, `GPL-2.0-or-later`).

## Brand & Product Artwork

- **`assets/branding/StreamStrike-logo.svg` & `assets/branding/StreamStrike-logo.png`** (SHA-256 `86acca5004fbe90a471230159b452d3eb4a3663db30dac5d26523f43f470d926`) and derived multi-size Windows icon **`assets/branding/StreamStrike.ico`** (16/24/32/48/64/128/256 px): first-party StreamStrike geometric mark; creation provenance recorded in [`assets/branding/StreamStrike-logo.provenance.json`](assets/branding/StreamStrike-logo.provenance.json).
- **`assets/branding/PWDS-logo.png` & `assets/branding/PWDS-logo-orange.svg`**: official Pro Web Dev Solutions publisher marks.

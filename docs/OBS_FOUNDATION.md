# StreamStrike: OBS 33.0.3 source-first foundation

StreamStrike pins official OBS Studio `33.0.3` (`f2aa9ce69caa7239ef26660b5889de4f53d9880e`, upgraded +29 commits from `33.0.0` `72e86655715d9a25d69ce446aa4dd44ba58e10d2`).
The active media engine is C/C++ `libobs` (with bounded `#![no_std]` Rust fader conversions linked in) and the native desktop frontend is Qt 6.

## Reproducible source and build

`python3 tools/obs_foundation.py fetch` creates a clean `foundation/obs-studio` checkout with version tags/history at `f2aa9ce69caa7239ef26660b5889de4f53d9880e` (`33.0.3`) and initializes recursive submodules (including `plugins/obs-browser@08a0ada1d77b7003735823ff07cf1be1fb427ac1`).
It refuses to overwrite any existing directory. `verify` checks official origin, commit, version tags, clean tracked source, SHA-256 hashes of pinned build/license/source files in `foundation/obs-source.lock.json`, and presence of the original frontend.

`.github/workflows/obs-foundation.yml` executes both:
- `ubuntu-26.04` (`original-obs`): donor build, ELF runtime closure audit, Qt SVG/icon contracts, 3,000-case `libobs` Rust fader differential check, and native X11 window capture.
- `windows-2025` (`windows-obs`): donor Windows x64 MSVC 14.44 build, branded `obs64.exe` build with `StreamStrike.ico` + `streamstrike_fader.lib` + `%APPDATA%\StreamStrike` config isolation + disabled auto-updater, and portable ZIP packaging (`StreamStrike-33.0.3-windows-x64-portable.zip` + `build-manifest.json`).

## Preservation / removal map

| Existing path | Decision |
| --- | --- |
| `src/bin/editor.rs` | Retired from the active tree after the original OBS build passed. Recoverable in `archive/pre-20261225` / Git history; no replacement custom UI. |
| Root `Cargo.toml` | Legacy `.streamstrike` JSON compatibility CLI/library and `obs_scalar` parity tests retained. |
| `src/lib.rs`, `src/editor.rs`, `src/storage.rs`, `src/main.rs`, `src/obs_scalar.rs` | Preserve existing JSON models, validation, atomic storage, CLI, and scalar settings tier parity tests. |
| User OBS Studio & `.streamstrike` data | Existing `%APPDATA%\obs-studio` / `~/.config/obs-studio` profiles are isolated from StreamStrike (`%APPDATA%\StreamStrike` / `$XDG_CONFIG_HOME/StreamStrike` / `portable_mode.txt`). User `.streamstrike` JSON files are never overwritten when recovery sidecars exist. |
| Logos, notices, approved documentation | Preserve `StreamStrike-logo.svg`/`.png` unchanged, derive `StreamStrike.ico` from master PNG, and document provenance in `ATTRIBUTION.md`. |

## License and source integrity

OBS source retains upstream copyright and `GPL-2.0-or-later` notices (`evidence/upstream/COPYING`). Any binary distribution must provide corresponding source, overlay manifests, build scripts, and dependency notices in compliance with `GPL-2.0-or-later`.

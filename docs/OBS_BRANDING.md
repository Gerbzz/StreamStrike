# StreamStrike identity & isolation on the real OBS 33.0.3 frontend

This source slice applies the approved v2 StreamStrike product mark, PWDS Dark & Light Studio themes, brand-safe Help/About UI, Windows PE icon/metadata, isolated user configuration root, and upstream auto-updater suppression to the official OBS Studio `33.0.3` frontend (`f2aa9ce69caa7239ef26660b5889de4f53d9880e`, `GPL-2.0-or-later`). The master PNG is unchanged: SHA-256 `ea1db3fd552de57b80f36106a2188c48e0f06d1adbdd106ec3dda63c26ecd79a`, accompanied by the 7-size Windows `assets/branding/StreamStrike.ico` derived directly from that master PNG.

## Source and runtime boundary

`tools/obs_branding.py prepare` verifies the clean original donor (`obsproject/obs-studio@f2aa9ce69caa7239ef26660b5889de4f53d9880e`), all initialized submodule pins (including `plugins/obs-browser@08a0ada1d77b7003735823ff07cf1be1fb427ac1`, v2.27.6), tracked Git object bytes and modes, then exports them into `foundation/streamstrike-obs`. It refuses an existing destination. The donor checkout, Git history, notices, and resources remain untouched.

`foundation/branding/overlay.json` pins exact input/output SHA-256 hashes and deterministic text edits across donor files plus added branding, config-isolation, capture, and `#![no_std]` Rust fader files:

1. **Qt, PWDS Studio Themes & Windows PE Identity (`OBSApp.cpp`, `OBSBasic.cpp`, `OBSBasic_MainControls.cpp`, `OBSAbout.cpp`, `OBSAbout.ui`, `ui-config.h.in`, `PWDS_Dark_Studio.ovt`, `PWDS_Light_Studio.ovt`, `en-US.ini`, `obs.qrc`, `obs.rc.in`, `StreamStrike.ico`):**
   - Sets application/window icon, clean `StreamStrike 33.0.3` / `StreamStrike Studio 33.0.3` window title, `StreamStrike` tray tooltip/notifications, idle/active/paused tray icons, `com.pwds.StreamStrike` desktop file ID, PWDS Dark Studio (`com.pwds.StreamStrike.DarkStudio`) default theme + PWDS Light Studio companion theme, brand-safe About/Help links (hiding upstream `obsproject.com` Discord/log-upload/dead-updater items), and Windows `obs64.exe` icon (`StreamStrike.ico`) + `PWDS` / `StreamStrike` `VERSIONINFO`.
2. **Configuration & Single-Instance Isolation (`StreamStrikeConfig.hpp`, `OBSApp.cpp`, `platform-windows.cpp`, `platform-x11.cpp`):**
   - Routes non-portable `GetAppConfigPath` / `GetAppConfigPathPtr` calls under `%APPDATA%\StreamStrike` on Windows (`$XDG_CONFIG_HOME/StreamStrike` on Linux, `~/Library/Application Support/StreamStrike` on macOS, or `STREAMSTRIKE_CONFIG_DIR` override).
   - Isolates the single-instance lock (`StreamStrikeCore` / `StreamStrikePortable` on Windows; `/com/pwds/streamstrike` on Linux) so StreamStrike never collides with or modifies an existing OBS Studio installation.
   - Windows portable builds (`StreamStrike-33.0.3-windows-x64-portable.zip`) additionally include `portable_mode.txt`, `disable_updater.txt`, `COPYING`, and `build-manifest.json`.
3. **Auto-Updater Suppression (`OBSApp.cpp`):**
   - Sets `EnableAutoUpdates` default to `false` and returns `true` from `OBSApp::IsUpdaterDisabled()`, preventing background checks against upstream `obsproject.com` update endpoints.
4. **Cross-Platform Rust Fader Staticlib (`iec.rs`, `StreamStrikeFader.cmake`, `obs-audio-controls.c`, `libobs/CMakeLists.txt`):**
   - Routes all six `iec`/`cubic`/`log` fader conversions through `#![no_std]` Rust on both Linux x86_64 (GNU C with build-time differential oracle) and Windows x86_64 (MSVC `streamstrike_fader.lib`).

## Linux developer-runtime dependency closure

On Ubuntu 26.04, two hash-locked CMake edits append `$ORIGIN/../..` to module `INSTALL_RPATH` and `obs-browser`'s `INSTALL_RPATH` so `frontend-tools.so` and core plugins resolve shipped libraries cleanly without `LD_LIBRARY_PATH` overrides.

`tools/obs_components.py` validates the retained CEF `7871` revision 2 archive (`.deps/cef_binary_7871_linux_x86_64_v2.tar.xz`, SHA-256 `3f5c74f8c4c4b24dbbe9ff4cff7ba764aa4d0a72127b96976342e4360e435db3`) and verifies all six bundled ELF payloads against `.deps/cef_binary_7871_linux_x86_64` and the installed prefix before `tools/obs_runtime.py` audits every installed ELF with `readelf` and `ldd`.

## Acceptance gates

- **Ubuntu 26.04 (`original-obs` job in `.github/workflows/obs-foundation.yml`):** runs Python guardrail tests, builds donor OBS `33.0.3`, verifies Qt6 SVG/icon contracts (`tests/branding`), builds branded StreamStrike, runs the 3,000-case original-vs-migrated `libobs` public fader API check (`tools/verify_obs_fader.py`), and executes Xvfb + Openbox + stalonetray native framebuffer capture (`tools/obs_capture.sh` using isolated `$fixture/config/StreamStrike/obs-studio/user.ini`).
- **Windows Server 2025 (`windows-obs` job in `.github/workflows/obs-foundation.yml`):** verifies donor OBS `33.0.3`, prepares the hash-locked StreamStrike tree, runs upstream `build-obs` (`x64`, `RelWithDebInfo`, MSVC `14.44` ATL + CEF `7871` v2), builds branded Windows `obs64.exe` with `StreamStrike.ico` and `streamstrike_fader.lib`, and packages `StreamStrike-33.0.3-windows-x64-portable.zip` + `build-manifest.json`.

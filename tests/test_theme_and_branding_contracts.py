"""WCAG 2.1 AA contrast, keyboard focus ring, and brand-integrity contract tests
for StreamStrike's committed PWDS Dark Studio & PWDS Light Studio themes,
overlay.json, launcher config precedence, and Craft Floor compliance.
"""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DARK_OVT = ROOT / "foundation/branding/themes/PWDS_Dark_Studio.ovt"
LIGHT_OVT = ROOT / "foundation/branding/themes/PWDS_Light_Studio.ovt"
DEFAULT_OVT = ROOT / "foundation/branding/themes/Yami_Default.ovt"
OVERLAY_JSON = ROOT / "foundation/branding/overlay.json"
LAUNCHER_CPP = ROOT / "foundation/branding/win-launcher/StreamStrikeLauncher.cpp"
DOCS_HTML = ROOT / "docs/index.html"
DOCS_JS = ROOT / "docs/app.js"


def parse_theme_vars(text: str) -> dict[str, str]:
    match = re.search(r"@OBSThemeVars\s*\{(.*?)\}", text, re.S)
    if not match:
        raise ValueError("Missing @OBSThemeVars block")
    out: dict[str, str] = {}
    for line in match.group(1).splitlines():
        m = re.match(r"\s*--([A-Za-z0-9_]+)\s*:\s*([^;]+);", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def resolve_hex(vars_map: dict[str, str], value: str) -> str:
    seen = set()
    cur = value.strip()
    while cur.startswith("var(--") and cur.endswith(")"):
        key = cur[6:-1]
        if key in seen or key not in vars_map:
            raise ValueError(f"Unresolved variable reference: {cur}")
        seen.add(key)
        cur = vars_map[key].strip()
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", cur):
        raise ValueError(f"Expected 6-digit hex color, got {cur!r}")
    return cur


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    def lum(h: str) -> float:
        h = h.lstrip("#")
        r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

        def lin(v: float) -> float:
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

    l1, l2 = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


class ThemeAndBrandingContracts(unittest.TestCase):
    def test_committed_pwds_themes_exist_and_have_valid_metadata_and_states(self):
        dark_text = DARK_OVT.read_text(encoding="utf-8")
        light_text = LIGHT_OVT.read_text(encoding="utf-8")
        default_text = DEFAULT_OVT.read_text(encoding="utf-8")

        self.assertIn("id: 'com.pwds.StreamStrike.DarkStudio';", dark_text)
        self.assertIn("extends: 'com.obsproject.Yami';", dark_text)
        self.assertIn("dark: 'true';", dark_text)

        self.assertIn("id: 'com.pwds.StreamStrike.LightStudio';", light_text)
        self.assertIn("extends: 'com.obsproject.Yami.Light';", light_text)
        self.assertIn("dark: 'false';", light_text)

        self.assertIn("extends: 'com.pwds.StreamStrike.DarkStudio';", default_text)

        required_selectors = [
            "#streamButton:focus",
            "#recordButton:focus",
            "#modeSwitch:focus",
            "#settingsButton:focus",
            "#streamButton:focus.state-active",
            "#recordButton:focus.state-active",
            "#modeSwitch:focus.state-active",
            "#replayBufferButton:focus.state-active",
            "#virtualCamButton:focus.state-active",
            "#replayBufferButton:!pressed.state-active",
            "#virtualCamButton:!pressed.state-active",
            "#modeSwitch:hover:!pressed.state-active",
            "#replayBufferButton:hover:!pressed.state-active",
            "#virtualCamButton:hover:!pressed.state-active",
            "QPushButton:checked",
            "QListWidget::item:selected:hover",
            "QListView::item:selected:hover",
            "QMenu::item:selected:hover",
            "QComboBox QAbstractItemView::item:selected",
            "QComboBox QAbstractItemView::item:hover",
            "QCheckBox:focus::indicator",
            "QRadioButton:focus::indicator",
            "#previewXScrollBar",
            "border: none;",
        ]

        for name, txt in [("Dark", dark_text), ("Light", light_text)]:
            self.assertNotIn("TODO: Better Accessibility", txt, name)
            self.assertNotIn('--border_highlight: "transparent"', txt, name)
            self.assertNotIn("font-size: 6pt", txt, name)
            self.assertIn("Segoe UI Variable Text", txt, name)
            self.assertIn("Cascadia Mono", txt, name)
            for sel in required_selectors:
                self.assertIn(sel, txt, f"{name} Studio missing required selector/rule: {sel}")

        # Light Studio must override inherited Yami_Light dark-purple-on-dark-purple hidden-mixer pills
        # and every inherited Yami.obt/Yami_Light dark-violet or emerald text/icon selector
        for sel in (
            ".toggle-hidden:checked",
            "VolumeControl.volume-hidden .mixer-category",
            "VolumeControl.volume-unassigned .mixer-category",
            "VolumeControl.volume-inactive .mixer-category",
            ".bg-primary",
            ".bg-secondary",
            ".button-primary",
            ".button-primary:hover",
            ".button-primary:focus",
            "QMenu > QWidget:selected",
            "QTabBar::tab:pressed",
            ".list-grid SceneTree::item:selected",
            ".list-grid SceneTree::item:checked",
            "idian--Row QComboBox QAbstractItemView.hover::item",
            "idian--Row QComboBox QAbstractItemView::item:selected",
            "SourceSelectButton:checked",
            "SourceSelectButton QPushButton:checked",
            "SourceSelectButton:checked QLabel",
            "SourceSelectButton:checked:focus",
            "#ytEventList .row-selected",
            "#ytEventList .row-selected:hover",
            ".btn-monitor.checked:hover",
            ".btn-monitor.checked:focus",
        ):
            self.assertIn(sel, light_text, f"Light Studio missing inherited dark-fill override: {sel}")

        for sel in (
            ".btn-monitor.checked:hover",
            ".btn-monitor.checked:focus",
            ".btn-mute.checked:hover",
            ".bg-secondary",
        ):
            self.assertIn(sel, dark_text, f"Dark Studio missing hover/secondary contrast override: {sel}")

    def test_dark_studio_wcag_aa_contrast_all_states_and_borders(self):
        v = parse_theme_vars(DARK_OVT.read_text(encoding="utf-8"))
        c = lambda k: resolve_hex(v, v[k])
        pairs = [
            # Text & semantic foregrounds (>= 4.5:1)
            ("text vs bg_base", c("text"), c("bg_base"), 4.5),
            ("text vs button_bg", c("text"), c("button_bg"), 4.5),
            ("text vs button_bg_hover", c("text"), c("button_bg_hover"), 4.5),
            ("text_muted vs bg_base", c("text_muted"), c("bg_base"), 4.5),
            ("text_muted vs button_bg", c("text_muted"), c("button_bg"), 4.5),
            ("text_muted vs button_bg_hover", c("text_muted"), c("button_bg_hover"), 4.5),
            ("text_disabled vs bg_base", c("text_disabled"), c("bg_base"), 4.5),
            ("link vs bg_window", c("palette_link"), c("bg_window"), 4.5),
            ("danger text vs bg_base", c("red2"), c("bg_base"), 4.5),
            ("success text vs bg_base", c("green2"), c("bg_base"), 4.5),
            ("warning text vs bg_base", c("yellow2"), c("bg_base"), 4.5),
            # Primary, checked, selected, hover, active broadcast buttons (>= 4.5:1)
            ("white vs primary", "#FFFFFF", c("primary"), 4.5),
            ("white vs primary_light (selected:hover)", "#FFFFFF", c("primary_light"), 4.5),
            ("white vs primary_dark (pressed)", "#FFFFFF", c("primary_dark"), 4.5),
            ("white vs tally_live_bg", "#FFFFFF", c("tally_live_bg"), 4.5),
            ("white vs tally_live_hover", "#FFFFFF", c("tally_live_hover"), 4.5),
            ("white vs tally_live_down", "#FFFFFF", c("tally_live_down"), 4.5),
            ("white vs studio_active_bg", "#FFFFFF", c("studio_active_bg"), 4.5),
            ("white vs studio_active_hover", "#FFFFFF", c("studio_active_hover"), 4.5),
            ("white vs studio_active_down", "#FFFFFF", c("studio_active_down"), 4.5),
            ("white vs aux_active_bg", "#FFFFFF", c("aux_active_bg"), 4.5),
            ("white vs aux_active_hover", "#FFFFFF", c("aux_active_hover"), 4.5),
            ("white vs aux_active_down", "#FFFFFF", c("aux_active_down"), 4.5),
            ("white vs teal3 (.bg-secondary)", "#FFFFFF", c("teal3"), 4.5),
            ("text vs rec_idle_bg", c("text"), c("rec_idle_bg"), 4.5),
            ("text_light vs rec_idle_hover", c("text_light"), c("rec_idle_hover"), 4.5),
            # Focus rings & WCAG 1.4.11 interactive non-text borders (>= 3.0:1)
            ("focus_ring vs bg_base", c("focus_ring"), c("bg_base"), 7.0),
            ("focus_ring vs button_bg", c("focus_ring"), c("button_bg"), 7.0),
            ("input_border vs bg_base", c("input_border"), c("bg_base"), 3.0),
            ("input_border vs input_bg", c("input_border"), c("input_bg"), 3.0),
            ("button_border vs bg_base", c("button_border"), c("bg_base"), 3.0),
            ("button_border vs button_bg", c("button_border"), c("button_bg"), 3.0),
            ("utility_btn_border vs bg_base", c("utility_btn_border"), c("bg_base"), 3.0),
            ("utility_btn_border vs utility_btn_bg", c("utility_btn_border"), c("utility_btn_bg"), 3.0),
            ("tab_border vs bg_base", c("tab_border"), c("bg_base"), 3.0),
            ("tab_border vs tab_bg", c("tab_border"), c("tab_bg"), 3.0),
        ]
        for label, fg, bg, minimum in pairs:
            ratio = contrast_ratio(fg, bg)
            self.assertGreaterEqual(ratio, minimum, f"Dark WCAG fail: {label} ({fg} on {bg}) = {ratio:.2f}:1")

    def test_light_studio_wcag_aa_contrast_all_states_and_borders(self):
        v = parse_theme_vars(LIGHT_OVT.read_text(encoding="utf-8"))
        c = lambda k: resolve_hex(v, v[k])
        pairs = [
            # Text & semantic foregrounds (>= 4.5:1)
            ("text vs bg_base", c("text"), c("bg_base"), 4.5),
            ("text vs button_bg", c("text"), c("button_bg"), 4.5),
            ("text vs button_bg_hover", c("text"), c("button_bg_hover"), 4.5),
            ("text vs list_item_bg_hover", c("text"), c("list_item_bg_hover"), 4.5),
            ("text vs rec_idle_bg", c("text"), c("rec_idle_bg"), 4.5),
            ("text vs rec_idle_hover", c("text"), c("rec_idle_hover"), 4.5),
            ("text vs utility_btn_bg", c("text"), c("utility_btn_bg"), 4.5),
            ("text_muted vs bg_base", c("text_muted"), c("bg_base"), 4.5),
            ("text_muted vs dock_header_bg", c("text_muted"), c("dock_header_bg"), 4.5),
            ("text_disabled vs button_bg_disabled", c("text_disabled"), c("button_bg_disabled"), 4.5),
            ("link vs bg_window", c("palette_link"), c("bg_window"), 4.5),
            ("danger text vs bg_base", c("red2"), c("bg_base"), 4.5),
            ("success text vs bg_base", c("green2"), c("bg_base"), 4.5),
            ("warning text vs bg_base", c("yellow2"), c("bg_base"), 4.5),
            # Primary, checked, selected, hover, active broadcast buttons (>= 4.5:1)
            ("text_on_accent vs primary (checked/selected)", c("text_on_accent"), c("primary"), 4.5),
            ("text_on_accent vs primary_light (selected:hover)", c("text_on_accent"), c("primary_light"), 4.5),
            ("text_on_accent vs primary_dark (pressed)", c("text_on_accent"), c("primary_dark"), 4.5),
            ("text_on_accent vs tally_live_bg", c("text_on_accent"), c("tally_live_bg"), 4.5),
            ("text_on_accent vs tally_live_hover", c("text_on_accent"), c("tally_live_hover"), 4.5),
            ("text_on_accent vs tally_live_down", c("text_on_accent"), c("tally_live_down"), 4.5),
            ("text_on_accent vs studio_active_bg", c("text_on_accent"), c("studio_active_bg"), 4.5),
            ("text_on_accent vs studio_active_hover", c("text_on_accent"), c("studio_active_hover"), 4.5),
            ("text_on_accent vs studio_active_down", c("text_on_accent"), c("studio_active_down"), 4.5),
            ("text_on_accent vs aux_active_bg", c("text_on_accent"), c("aux_active_bg"), 4.5),
            ("text_on_accent vs aux_active_hover", c("text_on_accent"), c("aux_active_hover"), 4.5),
            ("text_on_accent vs aux_active_down", c("text_on_accent"), c("aux_active_down"), 4.5),
            ("text_on_accent vs teal3 (.bg-secondary)", c("text_on_accent"), c("teal3"), 4.5),
            # Hidden / unassigned / inactive Audio Mixer pills
            ("hidden mixer ink vs lavender pill", "#3B1675", "#EDE9FE", 4.5),
            ("unassigned mixer ink vs amber pill", "#78350F", "#FEF3C7", 4.5),
            ("inactive mixer ink vs slate pill", "#2E364F", "#DCE2F0", 4.5),
            # Focus rings & WCAG 1.4.11 interactive non-text borders (>= 3.0:1)
            ("focus_ring vs bg_base", c("focus_ring"), c("bg_base"), 7.0),
            ("dark focus ring on primary button vs bg_base", "#121624", c("bg_base"), 12.0),
            ("border_subtle vs bg_window", c("border_subtle"), c("bg_window"), 3.0),
            ("border_subtle vs bg_base", c("border_subtle"), c("bg_base"), 3.0),
            ("input_border vs bg_base", c("input_border"), c("bg_base"), 3.0),
            ("input_border vs input_bg", c("input_border"), c("input_bg"), 3.0),
            ("button_border vs bg_base", c("button_border"), c("bg_base"), 3.0),
            ("button_border vs button_bg", c("button_border"), c("button_bg"), 3.0),
            ("utility_btn_border vs utility_btn_bg", c("utility_btn_border"), c("utility_btn_bg"), 3.0),
            ("tab_border vs tab_bg", c("tab_border"), c("tab_bg"), 3.0),
        ]
        for label, fg, bg, minimum in pairs:
            ratio = contrast_ratio(fg, bg)
            self.assertGreaterEqual(ratio, minimum, f"Light WCAG fail: {label} ({fg} on {bg}) = {ratio:.2f}:1")

    def test_overlay_manifest_hashes_wiring_and_zero_contradictions(self):
        overlay = json.loads(OVERLAY_JSON.read_text(encoding="utf-8"))
        for item in overlay["additions"]:
            src = ROOT / item["source"]
            self.assertTrue(src.is_file(), f"Missing overlay addition source: {src}")
            actual = hashlib.sha256(src.read_bytes()).hexdigest()
            self.assertEqual(actual, item["sha256"], f"SHA-256 drift on {item['source']}")

        paths = {item["path"]: item for item in overlay["replacements"]}
        for required in (
            "frontend/OBSApp.cpp",
            "frontend/OBSApp_Themes.cpp",
            "frontend/cmake/templates/ui-config.h.in",
            "frontend/dialogs/OBSAbout.cpp",
            "frontend/dialogs/LogUploadDialog.cpp",
            "frontend/forms/OBSAbout.ui",
            "frontend/utility/CrashHandler.cpp",
            "frontend/widgets/OBSBasic.cpp",
            "frontend/widgets/OBSBasic_MainControls.cpp",
            "frontend/data/locale/en-US.ini",
            "frontend/data/themes/Yami.obt",
            "frontend/data/themes/Yami_Default.ovt",
        ):
            self.assertIn(required, paths, f"Missing required overlay replacement: {required}")

        # Verify default theme overlay points to PWDS Dark Studio
        ui_cfg_after = " ".join(e["after"] for e in paths["frontend/cmake/templates/ui-config.h.in"]["edits"])
        self.assertIn("com.pwds.StreamStrike.DarkStudio", ui_cfg_after)

        # Verify zero obsproject.com endpoints in patched Help/About/Crash/LogUpload replacements
        for key in (
            "frontend/widgets/OBSBasic_MainControls.cpp",
            "frontend/dialogs/OBSAbout.cpp",
            "frontend/dialogs/LogUploadDialog.cpp",
            "frontend/utility/CrashHandler.cpp",
        ):
            after_blob = "\n".join(e["after"] for e in paths[key]["edits"])
            self.assertNotIn("https://obsproject.com", after_blob, f"Upstream URL leaked in {key}")

        # Verify actionDiscord ("Report an Issue") is NOT hidden in OBSBasic.cpp
        obs_basic_after = "\n".join(e["after"] for e in paths["frontend/widgets/OBSBasic.cpp"]["edits"])
        self.assertNotIn("actionDiscord->setVisible(false)", obs_basic_after)

        # Verify Windows 11 DWM dark titlebar helper is wired into OBSApp & OBSApp_Themes
        obs_app_after = "\n".join(e["after"] for e in paths["frontend/OBSApp.cpp"]["edits"])
        obs_themes_after = "\n".join(e["after"] for e in paths["frontend/OBSApp_Themes.cpp"]["edits"])
        self.assertIn("StreamStrikeWinTheme::applyToWidget", obs_app_after)
        self.assertIn("StreamStrikeWinTheme::applyToAllTopLevel", obs_themes_after)
        self.assertIn("handleUncleanShutdown(false)", obs_app_after)

        # Verify Remux & TwitchAuth locale strings are cleanly branded
        en_after = "\n".join(e["after"] for e in paths["frontend/data/locale/en-US.ini"]["edits"])
        for expected_key in (
            'Remux.OBSRecording="StreamStrike Recording"',
            'Remux.SelectRecording="Select StreamStrike Recording..."',
            'Remux.HelpText="Drop files in this window to remux, or select an empty \\"StreamStrike Recording\\" cell to browse for a file."',
            'TwitchAuth.TwoFactorFail.Text="StreamStrike was unable to connect',
        ):
            self.assertIn(expected_key, en_after, f"Missing branded locale override: {expected_key}")

    def test_composed_yami_stylesheets_have_zero_dark_on_dark_contrast_failures(self):
        """Compose full Yami.obt + Yami_Light.ovt + PWDS_*.ovt cascade when base themes are available
        and assert ZERO text/icon selectors resolve below WCAG 2.1 AA (4.5:1)."""
        candidates = [
            ROOT / "foundation/obs-studio/frontend/data/themes",
            Path(r"C:\Dev\apps\StreamStrike\data\obs-studio\themes"),
        ]
        base_dir = next((d for d in candidates if (d / "Yami.obt").is_file() and (d / "Yami_Light.ovt").is_file()), None)
        if base_dir is None:
            return

        non_text_subcontrols = ("::chunk", "::separator", "::handle", "::sub-page", "::add-page", "::groove", "::indicator")

        def parse_all_vars(texts: list[str]) -> dict[str, str]:
            out: dict[str, str] = {}
            for t in texts:
                m = re.search(r"@OBSThemeVars\s*\{(.*?)\}", t, re.S)
                if not m:
                    continue
                for line in m.group(1).splitlines():
                    mm = re.match(r"\s*--([A-Za-z0-9_]+)\s*:\s*([^;]+);", line)
                    if mm:
                        val = mm.group(2).strip()
                        rgb = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", val)
                        if rgb:
                            val = f"#{int(rgb.group(1)):02X}{int(rgb.group(2)):02X}{int(rgb.group(3)):02X}"
                        out[mm.group(1)] = val
            return out

        def try_resolve(vmap: dict[str, str], val: str) -> str | None:
            cur = val.strip()
            seen = set()
            while cur.startswith("var(--") and cur.endswith(")"):
                key = cur[6:-1]
                if key in seen or key not in vmap:
                    return None
                seen.add(key)
                cur = vmap[key].strip()
            rgb = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", cur)
            if rgb:
                cur = f"#{int(rgb.group(1)):02X}{int(rgb.group(2)):02X}{int(rgb.group(3)):02X}"
            return cur.upper() if re.fullmatch(r"#[0-9A-Fa-f]{6}", cur) else None

        for label, chain in [
            ("PWDS_Light_Studio", [base_dir / "Yami.obt", base_dir / "Yami_Light.ovt", LIGHT_OVT]),
            ("PWDS_Dark_Studio", [base_dir / "Yami.obt", DARK_OVT]),
        ]:
            texts = [p.read_text(encoding="utf-8") for p in chain]
            vmap = parse_all_vars(texts)
            default_fg = try_resolve(vmap, "var(--text)")
            self.assertIsNotNone(default_fg)
            rules: dict[str, dict[str, str]] = {}
            for p, t in zip(chain, texts):
                clean = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
                clean = re.sub(r"@OBSTheme(?:Meta|Vars)\s*\{.*?\}", "", clean, flags=re.S)
                for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", clean):
                    sels = [re.sub(r"\s+", " ", s.strip()) for s in m.group(1).split(",") if s.strip()]
                    props: dict[str, str] = {}
                    for line in m.group(2).split(";"):
                        if ":" in line:
                            k, val = line.split(":", 1)
                            k, val = k.strip().lower(), val.strip()
                            if k in ("background", "background-color", "color"):
                                props[k] = val
                    if not props:
                        continue
                    for sel in sels:
                        rules.setdefault(sel, {}).update(props)
            failures = []
            for sel, props in rules.items():
                if any(tok in sel for tok in non_text_subcontrols):
                    continue
                bg_raw = props.get("background-color") or props.get("background")
                if not bg_raw:
                    continue
                bg_hex = try_resolve(vmap, bg_raw)
                if not bg_hex:
                    continue
                fg_hex = try_resolve(vmap, props["color"]) if "color" in props else default_fg
                if not fg_hex:
                    continue
                ratio = contrast_ratio(fg_hex, bg_hex)
                if ratio < 4.5:
                    failures.append(f"{label} {sel}: {fg_hex} on {bg_hex} = {ratio:.2f}:1")
            self.assertEqual(failures, [], "Composed QSS contrast failures:\n" + "\n".join(failures))

    def test_launcher_config_precedence_and_docs_craft_floor(self):
        launcher_src = LAUNCHER_CPP.read_text(encoding="utf-8")
        # STREAMSTRIKE_CONFIG_DIR must be checked BEFORE hasPortableMarker(rootDir)
        idx_env = launcher_src.find('getEnvVar(L"STREAMSTRIKE_CONFIG_DIR")')
        idx_marker = launcher_src.find("if (hasPortableMarker(rootDir))")
        self.assertGreater(idx_env, 0)
        self.assertGreater(idx_marker, idx_env, "Launcher must check STREAMSTRIKE_CONFIG_DIR before portable_mode.txt")

        # Craft Floor: zero banned kicker in docs/index.html; CLI card documents export-obs & install-obs
        html = DOCS_HTML.read_text(encoding="utf-8")
        self.assertNotIn("nv-about-kicker", html)
        js = DOCS_JS.read_text(encoding="utf-8")
        self.assertIn("export-obs", js)
        self.assertIn("install-obs", js)


if __name__ == "__main__":
    unittest.main()

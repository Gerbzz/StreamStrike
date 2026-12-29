"""WCAG 2.1 AA contrast, keyboard focus ring, and brand-integrity contract tests
for StreamStrike's committed PWDS Dark Studio & PWDS Light Studio themes and overlay.json.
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
    def test_committed_pwds_themes_exist_and_have_valid_metadata(self):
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

        # Ensure zero broken accessibility placeholders or tiny 6pt meter fonts
        for name, txt in [("Dark", dark_text), ("Light", light_text)]:
            self.assertNotIn("TODO: Better Accessibility", txt, name)
            self.assertNotIn('--border_highlight: "transparent"', txt, name)
            self.assertNotIn("font-size: 6pt", txt, name)
            self.assertIn("Segoe UI Variable Text", txt, name)
            self.assertIn("Cascadia Mono", txt, name)
            self.assertIn("#streamButton", txt, name)
            self.assertIn("#recordButton", txt, name)
            self.assertIn("#transitionAdd", txt, name)
            self.assertIn("QPushButton:focus", txt, name)

    def test_dark_studio_wcag_aa_contrast(self):
        v = parse_theme_vars(DARK_OVT.read_text(encoding="utf-8"))
        c = lambda k: resolve_hex(v, v[k])
        pairs = [
            ("text vs bg_base", c("text"), c("bg_base"), 4.5),
            ("text vs button_bg", c("text"), c("button_bg"), 4.5),
            ("text_muted vs bg_base", c("text_muted"), c("bg_base"), 4.5),
            ("text_muted vs button_bg", c("text_muted"), c("button_bg"), 4.5),
            ("text_muted vs button_bg_hover", c("text_muted"), c("button_bg_hover"), 4.5),
            ("text_disabled vs bg_base", c("text_disabled"), c("bg_base"), 4.5),
            ("white vs primary", "#FFFFFF", c("primary"), 4.5),
            ("white vs primary_light", "#FFFFFF", c("primary_light"), 4.5),
            ("link vs bg_window", c("palette_link"), c("bg_window"), 4.5),
            ("danger text vs bg_base", c("red2"), c("bg_base"), 4.5),
            ("success text vs bg_base", c("green2"), c("bg_base"), 4.5),
            ("warning text vs bg_base", c("yellow2"), c("bg_base"), 4.5),
            ("white vs tally_live_bg", "#FFFFFF", c("tally_live_bg"), 4.5),
            ("white vs studio_active_bg", "#FFFFFF", c("studio_active_bg"), 4.5),
            ("white vs aux_active_bg", "#FFFFFF", c("aux_active_bg"), 4.5),
            ("focus_ring vs bg_base", c("focus_ring"), c("bg_base"), 7.0),
            ("focus_ring vs button_bg", c("focus_ring"), c("button_bg"), 7.0),
            ("input_border vs bg_base", c("input_border"), c("bg_base"), 3.0),
        ]
        for label, fg, bg, minimum in pairs:
            ratio = contrast_ratio(fg, bg)
            self.assertGreaterEqual(ratio, minimum, f"Dark WCAG fail: {label} ({fg} on {bg}) = {ratio:.2f}:1")

    def test_light_studio_wcag_aa_contrast(self):
        v = parse_theme_vars(LIGHT_OVT.read_text(encoding="utf-8"))
        c = lambda k: resolve_hex(v, v[k])
        pairs = [
            ("text vs bg_base", c("text"), c("bg_base"), 4.5),
            ("text vs button_bg", c("text"), c("button_bg"), 4.5),
            ("text_muted vs bg_base", c("text_muted"), c("bg_base"), 4.5),
            ("text_muted vs dock_header_bg", c("text_muted"), c("dock_header_bg"), 4.5),
            ("text_disabled vs button_bg_disabled", c("text_disabled"), c("button_bg_disabled"), 4.5),
            ("white vs primary", "#FFFFFF", c("primary"), 4.5),
            ("link vs bg_window", c("palette_link"), c("bg_window"), 4.5),
            ("danger text vs bg_base", c("red2"), c("bg_base"), 4.5),
            ("success text vs bg_base", c("green2"), c("bg_base"), 4.5),
            ("warning text vs bg_base", c("yellow2"), c("bg_base"), 4.5),
            ("white vs tally_live_bg", "#FFFFFF", c("tally_live_bg"), 4.5),
            ("white vs studio_active_bg", "#FFFFFF", c("studio_active_bg"), 4.5),
            ("focus_ring vs bg_base", c("focus_ring"), c("bg_base"), 7.0),
            ("input_border vs bg_base", c("input_border"), c("bg_base"), 3.0),
        ]
        for label, fg, bg, minimum in pairs:
            ratio = contrast_ratio(fg, bg)
            self.assertGreaterEqual(ratio, minimum, f"Light WCAG fail: {label} ({fg} on {bg}) = {ratio:.2f}:1")

    def test_overlay_manifest_hashes_match_repo_assets_and_remove_obs_leaks(self):
        overlay = json.loads(OVERLAY_JSON.read_text(encoding="utf-8"))
        for item in overlay["additions"]:
            src = ROOT / item["source"]
            self.assertTrue(src.is_file(), f"Missing overlay addition source: {src}")
            actual = hashlib.sha256(src.read_bytes()).hexdigest()
            self.assertEqual(actual, item["sha256"], f"SHA-256 drift on {item['source']}")

        paths = {item["path"]: item for item in overlay["replacements"]}
        for required in (
            "frontend/cmake/templates/ui-config.h.in",
            "frontend/dialogs/OBSAbout.cpp",
            "frontend/forms/OBSAbout.ui",
            "frontend/widgets/OBSBasic_MainControls.cpp",
            "frontend/data/locale/en-US.ini",
            "frontend/data/themes/Yami.obt",
            "frontend/data/themes/Yami_Default.ovt",
        ):
            self.assertIn(required, paths, f"Missing required overlay replacement: {required}")

        # Verify default theme overlay points to PWDS Dark Studio
        ui_cfg_after = " ".join(e["after"] for e in paths["frontend/cmake/templates/ui-config.h.in"]["edits"])
        self.assertIn("com.pwds.StreamStrike.DarkStudio", ui_cfg_after)

        # Verify no new obsproject.com endpoints in MainControls or About replacements
        for key in ("frontend/widgets/OBSBasic_MainControls.cpp", "frontend/dialogs/OBSAbout.cpp"):
            after_blob = "\n".join(e["after"] for e in paths[key]["edits"])
            self.assertNotIn("https://obsproject.com", after_blob, f"Upstream URL leaked in {key}")


if __name__ == "__main__":
    unittest.main()

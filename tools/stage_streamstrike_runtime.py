"""Deterministically stage committed StreamStrike themes, locale overrides, and native binaries
onto a portable StreamStrike runtime directory.

Reused identically by local builds, E2E verification, and Windows release packaging so
every staged file traces back directly to hash-locked repository sources.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERLAY_PATH = ROOT / "foundation/branding/overlay.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def apply_overlay_text_file(target: Path, overlay_entry: dict) -> str:
    """Apply hash-locked text edits from overlay.json idempotently."""
    raw = target.read_bytes()
    current_hash = sha256_bytes(raw)
    if current_hash == overlay_entry["output_sha256"]:
        return "already-current"
    if current_hash != overlay_entry["input_sha256"]:
        raise ValueError(
            f"Refusing to patch {target}: sha256 {current_hash} matches neither "
            f"input_sha256 ({overlay_entry['input_sha256']}) nor output_sha256 ({overlay_entry['output_sha256']})"
        )
    text = raw.decode("utf-8")
    for edit in overlay_entry["edits"]:
        if text.count(edit["before"]) != edit["count"]:
            raise ValueError(f"Edit count mismatch while patching {target}")
        text = text.replace(edit["before"], edit["after"])
    out_bytes = text.encode("utf-8")
    if sha256_bytes(out_bytes) != overlay_entry["output_sha256"]:
        raise ValueError(f"Output hash mismatch while patching {target}")
    target.write_bytes(out_bytes)
    return "patched"


def stage_runtime(
    bundle_dir: Path,
    *,
    launcher_exe: Path | None = None,
    cli_exe: Path | None = None,
    strip_pdb: bool = False,
) -> dict:
    bundle_dir = bundle_dir.resolve()
    if not (bundle_dir / "data/obs-studio/themes").is_dir():
        raise ValueError(f"Not a StreamStrike runtime bundle: missing data/obs-studio/themes in {bundle_dir}")

    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    replacements = {item["path"]: item for item in overlay["replacements"]}
    additions = {item["path"]: item for item in overlay["additions"]}

    actions: dict[str, str] = {}

    # 1. Stage committed PWDS Dark Studio & PWDS Light Studio themes
    theme_dest_dir = bundle_dir / "data/obs-studio/themes"
    for overlay_rel in (
        "frontend/data/themes/PWDS_Dark_Studio.ovt",
        "frontend/data/themes/PWDS_Light_Studio.ovt",
    ):
        entry = additions[overlay_rel]
        src = ROOT / entry["source"]
        data = src.read_bytes()
        if sha256_bytes(data) != entry["sha256"]:
            raise ValueError(f"Theme asset hash mismatch for {src}")
        dest = theme_dest_dir / Path(overlay_rel).name
        dest.write_bytes(data)
        actions[str(dest.relative_to(bundle_dir).as_posix())] = "staged"

    # 2. Apply hash-locked replacements to staged Yami.obt, Yami_Default.ovt, and en-US.ini
    staged_patches = [
        ("frontend/data/themes/Yami.obt", bundle_dir / "data/obs-studio/themes/Yami.obt"),
        ("frontend/data/themes/Yami_Default.ovt", bundle_dir / "data/obs-studio/themes/Yami_Default.ovt"),
        ("frontend/data/locale/en-US.ini", bundle_dir / "data/obs-studio/locale/en-US.ini"),
    ]
    for overlay_rel, target in staged_patches:
        actions[str(target.relative_to(bundle_dir).as_posix())] = apply_overlay_text_file(
            target, replacements[overlay_rel]
        )

    # 3. Copy freshly compiled native binaries when provided
    if launcher_exe is not None:
        if not launcher_exe.is_file():
            raise ValueError(f"Missing launcher binary: {launcher_exe}")
        shutil.copyfile(launcher_exe, bundle_dir / "StreamStrike.exe")
        actions["StreamStrike.exe"] = f"updated:{sha256_bytes((bundle_dir / 'StreamStrike.exe').read_bytes())[:12]}"

    if cli_exe is not None:
        if not cli_exe.is_file():
            raise ValueError(f"Missing CLI binary: {cli_exe}")
        shutil.copyfile(cli_exe, bundle_dir / "streamstrike-cli.exe")
        actions["streamstrike-cli.exe"] = f"updated:{sha256_bytes((bundle_dir / 'streamstrike-cli.exe').read_bytes())[:12]}"

    # 4. Sync canonical metadata files
    for meta_file in ("strike-app.json", "PROJECT.md"):
        src = ROOT / meta_file
        if src.is_file():
            shutil.copyfile(src, bundle_dir / meta_file)
            actions[meta_file] = "synced"

    # 5. Optional debug-symbol cleanup for portable distribution hygiene
    removed_pdbs = 0
    if strip_pdb:
        for pdb in bundle_dir.rglob("*.pdb"):
            if pdb.is_file():
                pdb.unlink()
                removed_pdbs += 1
        actions["removed_pdb_count"] = str(removed_pdbs)

    return actions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_dir", type=Path, help="Path to staged StreamStrike portable directory")
    parser.add_argument("--launcher-exe", type=Path, default=None, help="Freshly built StreamStrike.exe")
    parser.add_argument("--cli-exe", type=Path, default=None, help="Freshly built streamstrike-cli.exe")
    parser.add_argument("--strip-pdb", action="store_true", help="Remove .pdb debug symbol files from bundle")
    args = parser.parse_args()
    result = stage_runtime(
        args.bundle_dir,
        launcher_exe=args.launcher_exe,
        cli_exe=args.cli_exe,
        strip_pdb=args.strip_pdb,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

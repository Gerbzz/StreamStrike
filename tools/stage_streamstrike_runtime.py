"""Deterministically stage committed StreamStrike themes, locale overrides, and native binaries
onto a portable StreamStrike runtime directory.

Reused identically by local builds, E2E verification, and Windows release packaging so
every staged file traces back directly to hash-locked repository sources.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERLAY_PATH = ROOT / "foundation/branding/overlay.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def apply_overlay_text_file(
    target: Path,
    overlay_entry: dict,
    *,
    donor_source: Path | None = None,
) -> str:
    """Apply hash-locked text edits from overlay.json idempotently."""
    raw = target.read_bytes()
    current_hash = sha256_bytes(raw)
    if current_hash == overlay_entry["output_sha256"]:
        return "already-current"
    if current_hash != overlay_entry["input_sha256"]:
        if donor_source is not None and donor_source.is_file():
            raw = donor_source.read_bytes()
            if sha256_bytes(raw) != overlay_entry["input_sha256"]:
                raise ValueError(
                    f"Donor source {donor_source} sha256 {sha256_bytes(raw)} != input_sha256 ({overlay_entry['input_sha256']})"
                )
        else:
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


def _git_head_sha() -> str | None:
    try:
        out = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL)
        return out.strip() or None
    except Exception:
        return None


def update_build_manifest(bundle_dir: Path) -> str:
    manifest_path = bundle_dir / "build-manifest.json"
    if not manifest_path.is_file():
        return "skipped-no-manifest"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    launcher_p = bundle_dir / "StreamStrike.exe"
    obs_p = bundle_dir / "bin/64bit/obs64.exe"
    obs_dll_p = bundle_dir / "bin/64bit/obs.dll"
    cli_p = bundle_dir / "streamstrike-cli.exe"

    if launcher_p.is_file():
        data = launcher_p.read_bytes()
        manifest["sha256"] = sha256_bytes(data)
        manifest["size_bytes"] = len(data)
    if obs_p.is_file():
        manifest["engine_sha256"] = sha256_bytes(obs_p.read_bytes())
    if obs_dll_p.is_file():
        manifest["libobs_sha256"] = sha256_bytes(obs_dll_p.read_bytes())
    if cli_p.is_file():
        manifest["cli_sha256"] = sha256_bytes(cli_p.read_bytes())

    files_list = []
    for rel in ("StreamStrike.exe", "bin/64bit/obs64.exe", "bin/64bit/obs.dll", "streamstrike-cli.exe"):
        p = bundle_dir / rel
        if p.is_file():
            data = p.read_bytes()
            files_list.append({"path": rel, "sha256": sha256_bytes(data), "size_bytes": len(data)})
    if files_list:
        manifest["files"] = files_list

    head = _git_head_sha()
    if head:
        manifest["commit"] = head
    manifest["ui_theme"] = "pwds-dark-studio"
    manifest["built_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return "updated"


def stage_runtime(
    bundle_dir: Path,
    *,
    launcher_exe: Path | None = None,
    obs_exe: Path | None = None,
    obs_dll: Path | None = None,
    cli_exe: Path | None = None,
    donor_root: Path | None = None,
    strip_pdb: bool = False,
    refresh_manifest: bool = False,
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
        donor_src = (donor_root / overlay_rel) if donor_root is not None else None
        actions[str(target.relative_to(bundle_dir).as_posix())] = apply_overlay_text_file(
            target, replacements[overlay_rel], donor_source=donor_src
        )

    # 3. Copy freshly compiled native binaries when provided
    if launcher_exe is not None:
        if not launcher_exe.is_file():
            raise ValueError(f"Missing launcher binary: {launcher_exe}")
        shutil.copyfile(launcher_exe, bundle_dir / "StreamStrike.exe")
        actions["StreamStrike.exe"] = f"updated:{sha256_bytes((bundle_dir / 'StreamStrike.exe').read_bytes())[:12]}"

    if obs_exe is not None:
        if not obs_exe.is_file():
            raise ValueError(f"Missing branded obs64.exe binary: {obs_exe}")
        dest_obs = bundle_dir / "bin/64bit/obs64.exe"
        shutil.copyfile(obs_exe, dest_obs)
        actions["bin/64bit/obs64.exe"] = f"updated:{sha256_bytes(dest_obs.read_bytes())[:12]}"

    if obs_dll is not None:
        if not obs_dll.is_file():
            raise ValueError(f"Missing branded obs.dll binary: {obs_dll}")
        dest_dll = bundle_dir / "bin/64bit/obs.dll"
        shutil.copyfile(obs_dll, dest_dll)
        actions["bin/64bit/obs.dll"] = f"updated:{sha256_bytes(dest_dll.read_bytes())[:12]}"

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

    # 6. Refresh build-manifest.json digests when requested
    if refresh_manifest:
        actions["build-manifest.json"] = update_build_manifest(bundle_dir)

    return actions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_dir", type=Path, help="Path to staged StreamStrike portable directory")
    parser.add_argument("--launcher-exe", type=Path, default=None, help="Freshly built StreamStrike.exe")
    parser.add_argument("--obs-exe", type=Path, default=None, help="Freshly built branded bin/64bit/obs64.exe")
    parser.add_argument("--obs-dll", type=Path, default=None, help="Freshly built branded bin/64bit/obs.dll")
    parser.add_argument("--cli-exe", type=Path, default=None, help="Freshly built streamstrike-cli.exe")
    parser.add_argument("--donor-root", type=Path, default=None, help="Optional pinned OBS 33.0.3 donor tree for re-patching modified overlay targets")
    parser.add_argument("--strip-pdb", action="store_true", help="Remove .pdb debug symbol files from bundle")
    parser.add_argument("--update-manifest", action="store_true", help="Refresh build-manifest.json digests and sizes")
    args = parser.parse_args()
    result = stage_runtime(
        args.bundle_dir,
        launcher_exe=args.launcher_exe,
        obs_exe=args.obs_exe,
        obs_dll=args.obs_dll,
        cli_exe=args.cli_exe,
        donor_root=args.donor_root,
        strip_pdb=args.strip_pdb,
        refresh_manifest=args.update_manifest,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

//! Deterministic converter bridging `.streamstrike` projects into OBS Studio 33.0.3
//! scene collection JSON files without mutating original `.streamstrike` user files.

use crate::{Project, Source, SourceKind, storage};
use serde::Serialize;
use serde_json::{Value, json};
use std::collections::HashMap;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum TargetPlatform {
    Windows,
    Linux,
    MacOS,
}

impl TargetPlatform {
    pub fn current() -> Self {
        if cfg!(target_os = "windows") {
            Self::Windows
        } else if cfg!(target_os = "macos") {
            Self::MacOS
        } else {
            Self::Linux
        }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct ObsInstallSummary {
    pub collection_name: String,
    pub active_scene: String,
    pub output_path: String,
    pub scene_count: usize,
    pub source_count: usize,
    pub audio_source_count: usize,
}

/// Converts a validated StreamStrike `Project` into an OBS Studio 33.0.3 scene
/// collection JSON document ready for `basic/scenes/<collection>.json`.
pub fn project_to_obs_collection(
    project: &Project,
    collection_name: &str,
    platform: TargetPlatform,
) -> Result<Value, String> {
    project.validate()?;
    let trimmed_name = collection_name.trim();
    if trimmed_name.is_empty() {
        return Err("collection name cannot be empty".into());
    }

    let active_scene = project
        .scenes
        .iter()
        .find(|s| s.id == project.active_scene_id)
        .ok_or("active scene does not exist")?
        .name
        .clone();

    let mut scene_order = Vec::with_capacity(project.scenes.len());
    let mut obs_sources: Vec<Value> = Vec::new();
    let mut seen_source_names: HashMap<String, String> = HashMap::new();

    for scene in &project.scenes {
        scene_order.push(json!({ "name": scene.name }));

        let mut items = Vec::with_capacity(scene.sources.len());
        for (idx, source) in scene.sources.iter().enumerate() {
            let unique_name = disambiguate_source_name(&mut seen_source_names, &scene.name, source);
            let source_uuid = deterministic_uuid(source.id, &unique_name);
            obs_sources.push(build_obs_source(source, &unique_name, &source_uuid, platform));

            items.push(json!({
                "name": unique_name,
                "source_uuid": source_uuid,
                "visible": source.visible,
                "locked": false,
                "rot": 0.0,
                "scale_ref": { "x": 1920.0, "y": 1080.0 },
                "align": 5,
                "bounds_type": 0,
                "bounds_align": 0,
                "bounds_crop": false,
                "crop_left": 0,
                "crop_top": 0,
                "crop_right": 0,
                "crop_bottom": 0,
                "id": (idx as u64) + 1,
                "group_item_backup": false,
                "pos": { "x": 0.0, "y": 0.0 },
                "scale": { "x": 1.0, "y": 1.0 },
                "bounds": { "x": 0.0, "y": 0.0 },
                "scale_filter": "disable",
                "blend_method": "default",
                "blend_type": "normal",
                "show_transition": { "duration": 0 },
                "hide_transition": { "duration": 0 },
                "private_settings": {}
            }));
        }

        let scene_uuid = deterministic_uuid(scene.id, &format!("scene:{}", scene.name));
        obs_sources.push(json!({
            "prev_ver": 553648128,
            "name": scene.name,
            "uuid": scene_uuid,
            "id": "scene",
            "versioned_id": "scene",
            "settings": {
                "id_counter": scene.sources.len() as u64,
                "custom_size": false,
                "items": items
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": true,
            "muted": false,
            "push-to-mute": false,
            "push-to-mute-delay": 0,
            "push-to-talk": false,
            "push-to-talk-delay": 0,
            "hotkeys": {},
            "deinterlace_mode": 0,
            "deinterlace_field_order": 0,
            "monitoring_type": 0,
            "private_settings": {}
        }));
    }

    Ok(json!({
        "current_scene": active_scene,
        "current_program_scene": active_scene,
        "scene_order": scene_order,
        "name": trimmed_name,
        "sources": obs_sources,
        "groups": [],
        "quick_transitions": [
            { "name": "Cut", "duration": 300, "hotkeys": [], "id": 1, "fade_to_black": false },
            { "name": "Fade", "duration": 300, "hotkeys": [], "id": 2, "fade_to_black": false }
        ],
        "transitions": [],
        "saved_projectors": [],
        "current_transition": "Fade",
        "transition_duration": 300,
        "preview_locked": false,
        "scaling_enabled": false,
        "scaling_level": 0,
        "scaling_off_x": 0.0,
        "scaling_off_y": 0.0,
        "modules": {
            "streamstrike_bridge": {
                "imported_from_version": project.version,
                "active_scene_id": project.active_scene_id
            }
        }
    }))
}

/// Converts a `.streamstrike` file and writes the resulting OBS scene collection JSON to `out_path`.
pub fn export_obs_collection_file(
    project_path: &Path,
    out_path: &Path,
    collection_name: Option<&str>,
) -> Result<ObsInstallSummary, String> {
    let project = storage::load(project_path)?;
    let name = resolve_collection_name(project_path, collection_name);
    let doc = project_to_obs_collection(&project, &name, TargetPlatform::current())?;

    if let Some(parent) = out_path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)
                .map_err(|e| format!("cannot create output directory {}: {e}", parent.display()))?;
        }
    }
    write_json_atomic(out_path, &doc)?;

    Ok(summarize(&project, &name, out_path))
}

/// Converts a `.streamstrike` file and installs the OBS scene collection directly under
/// `<config_dir>/obs-studio/basic/scenes/<safe_name>.json` so `obs64.exe --collection <name>` opens it cleanly.
pub fn install_to_obs_config(
    project_path: &Path,
    config_dir: &Path,
    collection_name: Option<&str>,
) -> Result<ObsInstallSummary, String> {
    let project = storage::load(project_path)?;
    let name = resolve_collection_name(project_path, collection_name);
    let safe_stem = obs_file_safe_name(&name);
    let scenes_dir = config_dir.join("obs-studio").join("basic").join("scenes");
    fs::create_dir_all(&scenes_dir)
        .map_err(|e| format!("cannot create OBS scenes directory {}: {e}", scenes_dir.display()))?;
    let out_path = scenes_dir.join(format!("{safe_stem}.json"));
    let doc = project_to_obs_collection(&project, &name, TargetPlatform::current())?;
    write_json_atomic(&out_path, &doc)?;

    Ok(summarize(&project, &name, &out_path))
}

/// Matches OBS `GetFileSafeName` conventions (replaces unsafe filename chars with `_`).
pub fn obs_file_safe_name(name: &str) -> String {
    let mut out = String::with_capacity(name.len());
    for ch in name.chars() {
        if ch.is_ascii_alphanumeric() || ch == '_' || ch == '-' {
            out.push(ch);
        } else {
            out.push('_');
        }
    }
    let trimmed = out.trim_matches('_');
    if trimmed.is_empty() {
        "StreamStrike_Project".to_string()
    } else {
        trimmed.to_string()
    }
}

fn resolve_collection_name(project_path: &Path, explicit: Option<&str>) -> String {
    if let Some(name) = explicit.map(str::trim).filter(|s| !s.is_empty()) {
        return name.to_string();
    }
    project_path
        .file_stem()
        .and_then(|s| s.to_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("StreamStrike Project")
        .to_string()
}

fn summarize(project: &Project, collection_name: &str, out_path: &Path) -> ObsInstallSummary {
    let active_scene = project
        .scenes
        .iter()
        .find(|s| s.id == project.active_scene_id)
        .map(|s| s.name.clone())
        .unwrap_or_else(|| project.scenes[0].name.clone());
    let source_count: usize = project.scenes.iter().map(|s| s.sources.len()).sum();
    let audio_source_count: usize = project
        .scenes
        .iter()
        .flat_map(|s| &s.sources)
        .filter(|src| matches!(src.kind, SourceKind::Microphone | SourceKind::DesktopAudio))
        .count();

    ObsInstallSummary {
        collection_name: collection_name.to_string(),
        active_scene,
        output_path: out_path.display().to_string(),
        scene_count: project.scenes.len(),
        source_count,
        audio_source_count,
    }
}

fn disambiguate_source_name(
    seen: &mut HashMap<String, String>,
    scene_name: &str,
    source: &Source,
) -> String {
    let key = source.name.to_lowercase();
    if !seen.contains_key(&key) {
        seen.insert(key, source.name.clone());
        return source.name.clone();
    }
    let candidate = format!("{} ({})", source.name, scene_name);
    let mut final_name = candidate.clone();
    let mut suffix = 2u32;
    while seen.contains_key(&final_name.to_lowercase()) {
        final_name = format!("{candidate} {suffix}");
        suffix += 1;
    }
    seen.insert(final_name.to_lowercase(), final_name.clone());
    final_name
}

fn build_obs_source(
    source: &Source,
    unique_name: &str,
    uuid: &str,
    platform: TargetPlatform,
) -> Value {
    let (id, settings, mixers, volume, muted) = match source.kind {
        SourceKind::Display => {
            let obs_id = match platform {
                TargetPlatform::Windows => "monitor_capture",
                TargetPlatform::MacOS => "display_capture",
                TargetPlatform::Linux => "xshm_input",
            };
            (
                obs_id,
                json!({
                    "capture_cursor": true,
                    "streamstrike_selector": source.selector
                }),
                0u32,
                1.0f64,
                false,
            )
        }
        SourceKind::Window => {
            let obs_id = match platform {
                TargetPlatform::Windows => "window_capture",
                TargetPlatform::MacOS => "window_capture",
                TargetPlatform::Linux => "xcomposite_input",
            };
            (
                obs_id,
                json!({
                    "cursor": true,
                    "window": source.selector,
                    "streamstrike_selector": source.selector
                }),
                0u32,
                1.0f64,
                false,
            )
        }
        SourceKind::Microphone => {
            let obs_id = match platform {
                TargetPlatform::Windows => "wasapi_input_capture",
                TargetPlatform::MacOS => "coreaudio_input_capture",
                TargetPlatform::Linux => "pulse_input_capture",
            };
            let device = if source.selector.eq_ignore_ascii_case("default") {
                "default"
            } else {
                source.selector.as_str()
            };
            (
                obs_id,
                json!({
                    "device_id": device,
                    "streamstrike_selector": source.selector
                }),
                255u32,
                db_to_mul(source.gain_db),
                source.muted,
            )
        }
        SourceKind::DesktopAudio => {
            let obs_id = match platform {
                TargetPlatform::Windows => "wasapi_output_capture",
                TargetPlatform::MacOS => "coreaudio_output_capture",
                TargetPlatform::Linux => "pulse_output_capture",
            };
            let device = if source.selector.eq_ignore_ascii_case("default") {
                "default"
            } else {
                source.selector.as_str()
            };
            (
                obs_id,
                json!({
                    "device_id": device,
                    "streamstrike_selector": source.selector
                }),
                255u32,
                db_to_mul(source.gain_db),
                source.muted,
            )
        }
    };

    json!({
        "prev_ver": 553648128,
        "name": unique_name,
        "uuid": uuid,
        "id": id,
        "versioned_id": id,
        "settings": settings,
        "mixers": mixers,
        "sync": 0,
        "flags": 0,
        "volume": volume,
        "balance": 0.5,
        "enabled": true,
        "muted": muted,
        "push-to-mute": false,
        "push-to-mute-delay": 0,
        "push-to-talk": false,
        "push-to-talk-delay": 0,
        "hotkeys": {},
        "deinterlace_mode": 0,
        "deinterlace_field_order": 0,
        "monitoring_type": 0,
        "private_settings": {}
    })
}

fn db_to_mul(db: f32) -> f64 {
    if !db.is_finite() || db <= -96.0 {
        0.0
    } else {
        10.0f64.powf(f64::from(db) / 20.0).clamp(0.0, 4.0)
    }
}

fn deterministic_uuid(id: u64, label: &str) -> String {
    // Stable FNV-1a 128-bit split formatted as RFC 4122 v4-shaped UUID
    let mut h1: u64 = 0xcbf29ce484222325 ^ id.wrapping_mul(0x9e3779b97f4a7c15);
    let mut h2: u64 = 0x84222325cbf29ce4 ^ id.rotate_left(17);
    for (i, byte) in label.as_bytes().iter().enumerate() {
        h1 ^= u64::from(*byte);
        h1 = h1.wrapping_mul(0x100000001b3);
        h2 ^= u64::from(*byte).wrapping_add(i as u64);
        h2 = h2.wrapping_mul(0x100000001b3);
    }
    let a = (h1 >> 32) as u32;
    let b = ((h1 >> 16) & 0xffff) as u16;
    let c = (((h1 & 0xffff) as u16) & 0x0fff) | 0x4000;
    let d = (((h2 >> 48) as u16) & 0x3fff) | 0x8000;
    let e = h2 & 0x0000_ffff_ffff_ffff;
    format!("{a:08x}-{b:04x}-{c:04x}-{d:04x}-{e:012x}")
}

fn write_json_atomic(path: &Path, value: &Value) -> Result<(), String> {
    let mut bytes = serde_json::to_vec_pretty(value).map_err(|e| e.to_string())?;
    bytes.push(b'\n');
    let tmp = path.with_extension("json.tmp");
    if tmp.exists() {
        let _ = fs::remove_file(&tmp);
    }
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)
        .map_err(|e| format!("cannot stage OBS scene collection {}: {e}", tmp.display()))?;
    file.write_all(&bytes)
        .map_err(|e| format!("cannot write staged OBS scene collection: {e}"))?;
    file.sync_all()
        .map_err(|e| format!("cannot sync staged OBS scene collection: {e}"))?;
    drop(file);
    if path.exists() {
        fs::remove_file(path)
            .map_err(|e| format!("cannot replace existing scene collection {}: {e}", path.display()))?;
    }
    fs::rename(&tmp, path)
        .map_err(|e| format!("cannot finalize OBS scene collection {}: {e}", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn converts_demo_project_with_audio_gain_and_active_scene() {
        let mut project = Project::new();
        let game = project.add_scene("Game").unwrap();
        project.select_scene(game).unwrap();
        project
            .add_source(game, "Monitor", SourceKind::Display, "primary")
            .unwrap();
        let mic = project
            .add_source(game, "Voice", SourceKind::Microphone, "default")
            .unwrap();
        project.set_audio(mic, false, -6.0).unwrap();

        let doc = project_to_obs_collection(&project, "Demo", TargetPlatform::Windows).unwrap();
        assert_eq!(doc["name"], "Demo");
        assert_eq!(doc["current_scene"], "Game");
        assert_eq!(doc["current_program_scene"], "Game");
        assert_eq!(doc["scene_order"].as_array().unwrap().len(), 2);

        let sources = doc["sources"].as_array().unwrap();
        let voice = sources.iter().find(|s| s["name"] == "Voice").unwrap();
        assert_eq!(voice["id"], "wasapi_input_capture");
        assert_eq!(voice["muted"], false);
        let vol = voice["volume"].as_f64().unwrap();
        assert!((vol - 0.501187).abs() < 0.001, "expected ~-6 dB gain, got {vol}");
    }

    #[test]
    fn file_safe_name_sanitizes_punctuation() {
        assert_eq!(obs_file_safe_name("My Show: Live / 2026!"), "My_Show__Live___2026");
        assert_eq!(obs_file_safe_name("   "), "StreamStrike_Project");
    }
}

use serde_json::Value;
use std::fs;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};
use streamstrike::obs_bridge::{export_obs_collection_file, install_to_obs_config};

fn temp_dir(label: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!(
        "streamstrike-{label}-{}-{}",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn export_and_install_preserve_original_streamstrike_file_and_emit_valid_obs_collection() {
    let root = temp_dir("bridge");
    let project_path = root.join("demo.streamstrike");
    let original_bytes = include_bytes!("../docs/evidence/demo.streamstrike");
    fs::write(&project_path, original_bytes).unwrap();

    let exported_path = root.join("out/demo.json");
    let exported = export_obs_collection_file(&project_path, &exported_path, Some("Demo Studio"))
        .expect("export should succeed");
    assert_eq!(exported.collection_name, "Demo Studio");
    assert_eq!(exported.active_scene, "Game");
    assert_eq!(exported.scene_count, 2);
    assert_eq!(exported.source_count, 2);
    assert_eq!(exported.audio_source_count, 1);

    let json: Value = serde_json::from_slice(&fs::read(&exported_path).unwrap()).unwrap();
    assert_eq!(json["name"], "Demo Studio");
    assert_eq!(json["current_scene"], "Game");
    assert_eq!(json["current_program_scene"], "Game");
    assert_eq!(json["current_transition"], "Fade");

    let config_root = root.join("isolated-config");
    let installed = install_to_obs_config(&project_path, &config_root, None)
        .expect("install_to_obs_config should succeed");
    assert_eq!(installed.collection_name, "demo");
    assert_eq!(installed.active_scene, "Game");
    assert!(
        config_root
            .join("obs-studio/basic/scenes/demo.json")
            .is_file()
    );

    // Original `.streamstrike` project file must remain byte-for-byte untouched.
    assert_eq!(fs::read(&project_path).unwrap(), original_bytes);

    fs::remove_dir_all(&root).unwrap();
}

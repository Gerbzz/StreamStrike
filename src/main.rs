use std::path::Path;
use streamstrike::obs_bridge::{export_obs_collection_file, install_to_obs_config};
use streamstrike::storage::{create, load, save};
use streamstrike::{Project, SourceKind};

fn main() {
    match run(std::env::args().skip(1).collect()) {
        Ok(message) => println!("{message}"),
        Err(message) => {
            eprintln!("StreamStrike: {message}");
            std::process::exit(1);
        }
    }
}

fn run(args: Vec<String>) -> Result<String, String> {
    let Some(command) = args.first().map(String::as_str) else {
        return Err(usage());
    };
    match (command, args.len()) {
        ("new", 2) => {
            let path = Path::new(&args[1]);
            create(path, &Project::new())?;
            Ok(format!("created {} with Scene 1 (ID 1)", path.display()))
        }
        ("show", 2) => {
            let project = load(Path::new(&args[1]))?;
            serde_json::to_string_pretty(&project).map_err(|error| error.to_string())
        }
        ("add-scene", 3) => {
            let path = Path::new(&args[1]);
            let mut project = load(path)?;
            let id = project.add_scene(&args[2])?;
            save(path, &project)?;
            Ok(format!("added scene ID {id}"))
        }
        ("select-scene", 3) => {
            let path = Path::new(&args[1]);
            let mut project = load(path)?;
            project.select_scene(parse_id(&args[2])?)?;
            save(path, &project)?;
            Ok(format!("active scene ID {}", project.active_scene_id))
        }
        ("add-source", 6) => {
            let path = Path::new(&args[1]);
            let mut project = load(path)?;
            let scene_id = parse_id(&args[2])?;
            let kind = SourceKind::parse(&args[4])
                .ok_or("kind must be display, window, microphone, or desktop_audio")?;
            let id = project.add_source(scene_id, &args[3], kind, &args[5])?;
            save(path, &project)?;
            Ok(format!(
                "added source ID {id} (ready for export-obs / StreamStrike.exe import)"
            ))
        }
        ("set-audio", 5) => {
            let path = Path::new(&args[1]);
            let mut project = load(path)?;
            let id = parse_id(&args[2])?;
            let muted = args[3]
                .parse::<bool>()
                .map_err(|_| "mute must be true or false")?;
            let gain_db = args[4]
                .parse::<f32>()
                .map_err(|_| "gain must be a number in dB")?;
            project.set_audio(id, muted, gain_db)?;
            save(path, &project)?;
            Ok(format!(
                "stored audio settings for source ID {id} (muted={muted}, gain={gain_db:.1} dB; ready for OBS import)"
            ))
        }
        ("export-obs", _) => run_export_obs(&args[1..]),
        ("install-obs", _) => run_install_obs(&args[1..]),
        _ => Err(usage()),
    }
}

fn run_export_obs(args: &[String]) -> Result<String, String> {
    if args.len() < 2 {
        return Err(usage());
    }
    let project_path = Path::new(&args[0]);
    let out_path = Path::new(&args[1]);
    let mut name: Option<String> = None;
    let mut as_json = false;
    let mut i = 2;
    while i < args.len() {
        match args[i].as_str() {
            "--name" if i + 1 < args.len() => {
                name = Some(args[i + 1].clone());
                i += 2;
            }
            "--json" => {
                as_json = true;
                i += 1;
            }
            _ => return Err(usage()),
        }
    }
    let summary = export_obs_collection_file(project_path, out_path, name.as_deref())?;
    if as_json {
        serde_json::to_string_pretty(&summary).map_err(|e| e.to_string())
    } else {
        Ok(format!(
            "exported OBS scene collection '{}' (active scene '{}', {} scenes, {} sources) -> {}",
            summary.collection_name,
            summary.active_scene,
            summary.scene_count,
            summary.source_count,
            summary.output_path
        ))
    }
}

fn run_install_obs(args: &[String]) -> Result<String, String> {
    if args.is_empty() {
        return Err(usage());
    }
    let project_path = Path::new(&args[0]);
    let mut config_dir: Option<String> = None;
    let mut name: Option<String> = None;
    let mut as_json = false;
    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "--config-dir" if i + 1 < args.len() => {
                config_dir = Some(args[i + 1].clone());
                i += 2;
            }
            "--name" if i + 1 < args.len() => {
                name = Some(args[i + 1].clone());
                i += 2;
            }
            "--json" => {
                as_json = true;
                i += 1;
            }
            _ => return Err(usage()),
        }
    }
    let dir = config_dir.ok_or("install-obs requires --config-dir DIR")?;
    let summary = install_to_obs_config(project_path, Path::new(&dir), name.as_deref())?;
    if as_json {
        serde_json::to_string_pretty(&summary).map_err(|e| e.to_string())
    } else {
        Ok(format!(
            "installed OBS scene collection '{}' (active scene '{}', {} scenes, {} sources) -> {}",
            summary.collection_name,
            summary.active_scene,
            summary.scene_count,
            summary.source_count,
            summary.output_path
        ))
    }
}

fn parse_id(text: &str) -> Result<u64, String> {
    let id = text
        .parse::<u64>()
        .map_err(|_| "ID must be a positive integer")?;
    if id == 0 {
        return Err("ID must be a positive integer".into());
    }
    Ok(id)
}

fn usage() -> String {
    "StreamStrike (project CLI & OBS scene-collection bridge)\nby PWDS\nusage:\n  streamstrike new PATH.streamstrike\n  streamstrike show PATH.streamstrike\n  streamstrike add-scene PATH.streamstrike NAME\n  streamstrike select-scene PATH.streamstrike SCENE_ID\n  streamstrike add-source PATH.streamstrike SCENE_ID NAME KIND SELECTOR\n  streamstrike set-audio PATH.streamstrike SOURCE_ID true|false GAIN_DB\n  streamstrike export-obs PATH.streamstrike OUT.json [--name NAME] [--json]\n  streamstrike install-obs PATH.streamstrike --config-dir DIR [--name NAME] [--json]\nKIND: display | window | microphone | desktop_audio".into()
}

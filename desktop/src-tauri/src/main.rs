//! narro in its own window: it asks the `narro` command for the editor's address and shows it.
//! Where narro was set up by hand, the command is "command" in narro's config file, because an app opened from the Dock or the Start menu has no shell PATH. Anywhere else it is the one inside the app, with all that it runs on.
#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]
#[cfg(windows)]
mod portable;

use std::net::TcpStream;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::{webview::NewWindowResponse, AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_opener::OpenerExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
/// The traffic lights stand on the centre line of the editor's top row, over the list (src/narro/web/app.css, --lights).
#[cfg(target_os = "macos")]
const TRAFFIC_LIGHTS: (f64, f64) = (13.0, 22.0);
/// The app's own page (../loading), at the address each system gives it.
const START_PAGE: &str = if cfg!(windows) { "http://tauri.localhost/index.html" } else { "tauri://localhost/index.html" };
const LOOK_EVERY: Duration = Duration::from_secs(3);
const ANSWER_WITHIN: Duration = Duration::from_secs(1);
const MOST_MISSES: u32 = 3;

struct Editor(Arc<Mutex<Option<Url>>>);

mod agent_door;
#[cfg(target_os = "macos")]
mod agent_menu;

#[derive(Clone)]
struct Narro {
    command: PathBuf,
    config: PathBuf,
    /// The one inside the app, which stops with it.
    own: bool,
}

impl Narro {
    fn run(&self, verb: &str) -> Result<String, String> {
        let mut command = Command::new(&self.command);
        command.arg(verb).env("NARRO_CONFIG", &self.config);
        // Other programs set PYTHONPATH for everybody on Windows, and narro's Python would load their modules.
        #[cfg(windows)]
        std::os::windows::process::CommandExt::creation_flags(command.env_remove("PYTHONPATH").env_remove("PYTHONHOME"), CREATE_NO_WINDOW);
        let output = command.output().map_err(|reason| format!("{} did not start: {reason}", self.command.display()))?;
        if !output.status.success() {
            return Err(String::from_utf8_lossy(&output.stderr).trim().to_string());
        }
        Ok(String::from_utf8_lossy(&output.stdout).trim().to_string())
    }

    fn address(&self) -> Result<Url, String> {
        let said = self.run("link")?;
        let last = said.lines().last().unwrap_or_default();
        let url = Url::parse(last).map_err(|_| format!("narro answered: {last}"))?;
        if url.host_str() != Some("127.0.0.1") {
            return Err("narro's address is not on this computer.".into());
        }
        Ok(url)
    }
}

fn read_config(path: &Path) -> Result<serde_json::Value, String> {
    let text = std::fs::read_to_string(path).map_err(|reason| format!("{} could not be read: {reason}", path.display()))?;
    serde_json::from_str(&text).map_err(|reason| format!("{} is not JSON: {reason}", path.display()))
}

fn find_narro(app: &AppHandle) -> Result<Narro, String> {
    let named = std::env::var_os("NARRO_CONFIG").map(PathBuf::from);
    let home = app.path().home_dir().map_err(|reason| reason.to_string())?;
    let config = named.clone().unwrap_or_else(|| home.join(".config/narro/config.json"));
    if named.is_none() && !config.exists() {
        return own_narro(app, &home);
    }
    let command = read_config(&config)?["command"].as_str().map(PathBuf::from).ok_or_else(|| format!("Add \"command\" to {}: the full path of the narro command.", config.display()))?;
    Ok(Narro { command, config, own: false })
}

/// Tauri writes a folder of Windows as \\?\C:\..., from which Node starts no script.
fn plain(path: PathBuf) -> PathBuf {
    match path.to_str().and_then(|text| text.strip_prefix(r"\\?\")) {
        Some(rest) if !rest.starts_with("UNC") => PathBuf::from(rest),
        _ => path,
    }
}

/// What narro runs on lies beside the app, or in the folder NARRO_PARTS names. The app may have been moved since it was last open, so the places inside it are written each time. What the person set stays.
fn own_narro(app: &AppHandle, home: &Path) -> Result<Narro, String> {
    let inside = plain(app.path().resource_dir().map_err(|reason| reason.to_string())?);
    let kept = app.path().app_config_dir().map_err(|reason| reason.to_string())?;
    let parts = std::env::var_os("NARRO_PARTS").map(PathBuf::from).unwrap_or_else(|| inside.join("narro"));
    if !parts.exists() {
        return Err(format!("narro is not set up yet: {} is missing.", home.join(".config/narro/config.json").display()));
    }
    let path = kept.join("config.json");
    let mut config = if path.exists() { read_config(&path)? } else { serde_json::json!({}) };
    let settings = config.as_object_mut().ok_or_else(|| format!("{} is not a JSON object.", path.display()))?;
    let videos = app.path().video_dir().unwrap_or_else(|_| home.join("Movies"));
    settings.entry("studio").or_insert_with(|| serde_json::json!(videos.join("narro")));
    settings.entry("workers").or_insert_with(|| serde_json::json!(2));
    let command = parts.join("bin").join(if cfg!(windows) { "narro.cmd" } else { "narro" });
    let (chrome, open, reveal) = if cfg!(windows) {
        (kept.join("chrome").join("chrome-headless-shell.exe"), vec!["rundll32", "url.dll,FileProtocolHandler"], vec!["explorer", "/select,"])
    } else {
        (kept.join("chrome"), vec!["open"], vec!["open", "-R"])
    };
    let places = serde_json::json!({
        "command": command,
        "engine": parts.join("engine"),
        "node_bin": parts.join("node").join("bin"),
        "ffmpeg_bin": parts.join("ffmpeg"),
        "chrome": chrome,
        "open_command": open,
        "reveal_command": reveal,
    });
    for (name, place) in places.as_object().unwrap() {
        settings.insert(name.clone(), place.clone());
    }
    if cfg!(target_os = "macos") {
        settings.insert("recorder".into(), serde_json::json!(inside.join("narro recorder.app")));
    } else {
        settings.remove("recorder");
    }
    let studio = PathBuf::from(settings["studio"].as_str().unwrap_or_default());
    let write = || -> std::io::Result<()> {
        std::fs::create_dir_all(&studio)?;
        std::fs::create_dir_all(&kept)?;
        std::fs::write(&path, serde_json::to_string_pretty(&config)?)
    };
    write().map_err(|reason| format!("narro could not set itself up: {reason}"))?;
    Ok(Narro { command, config: path, own: true })
}

#[tauri::command]
async fn open_editor(app: AppHandle) -> Result<Url, String> {
    let narro = find_narro(&app)?;
    agent_door::open(agent_door::Door {
        app: "narro",
        run: vec![narro.command.clone()],
        env: vec![("NARRO_CONFIG", narro.config.clone())],
        kept: narro.config.with_file_name("bin"),
    });
    let url = narro.address()?;
    *app.state::<Editor>().0.lock().unwrap() = Some(url.clone());
    if app.manage(narro.clone()) {
        // On Windows the editor asks first, when a video is drawn for the first time.
        if narro.own && cfg!(not(windows)) {
            let getting = narro.clone();
            std::thread::spawn(move || getting.run("setup"));
        }
        std::thread::spawn(move || keep_answering(app, narro));
    }
    Ok(url)
}

/// For the editor's own menu, as Windows has no menu bar for it.
#[tauri::command]
async fn agent_line() -> Result<String, String> {
    agent_door::line("narro").ok_or_else(|| "The narro command is not ready yet. Try again in a moment.".into())
}

fn show(app: &AppHandle, url: &Url) -> Result<(), String> {
    *app.state::<Editor>().0.lock().unwrap() = Some(url.clone());
    let window = app.get_webview_window("main").ok_or("The window is gone.")?;
    window.navigate(url.clone()).map_err(|reason| reason.to_string())
}

/// A server that has stopped is started again. The page finds it by itself, as the address stays the same. One that does not start gives way to the first page, which says why and offers to start it again.
fn keep_answering(app: AppHandle, narro: Narro) {
    let mut misses = 0;
    loop {
        std::thread::sleep(LOOK_EVERY);
        let Some(url) = app.state::<Editor>().0.lock().unwrap().clone() else { continue };
        let answers = url.socket_addrs(|| None).ok().and_then(|places| TcpStream::connect_timeout(&places[0], ANSWER_WITHIN).ok()).is_some();
        misses = if answers { 0 } else { misses + 1 };
        if misses < MOST_MISSES {
            continue;
        }
        misses = 0;
        match narro.address() {
            Ok(now) if now != url => drop(show(&app, &now)),
            Ok(_) => {}
            Err(_) => {
                *app.state::<Editor>().0.lock().unwrap() = None;
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.navigate(Url::parse(START_PAGE).unwrap());
                }
            }
        }
    }
}

fn open_window(app: &AppHandle) -> tauri::Result<()> {
    let editor = app.state::<Editor>().0.clone();
    let outside = app.clone();
    let elsewhere = app.clone();
    let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("narro")
        .inner_size(720.0, 480.0)
        .min_inner_size(720.0, 480.0)
        .center()
        .disable_drag_drop_handler()
        .on_navigation(move |url| {
            // Windows gives the app's own page this address.
            if (url.scheme() != "http" && url.scheme() != "https") || url.host_str() == Some("tauri.localhost") {
                return true;
            }
            if let Some(home) = editor.lock().unwrap().as_ref() {
                if url.host() == home.host() && url.port() == home.port() {
                    return true;
                }
            }
            let _ = outside.opener().open_url(url.as_str(), None::<&str>);
            false
        })
        .on_new_window(move |url, _| {
            let _ = elsewhere.opener().open_url(url.as_str(), None::<&str>);
            NewWindowResponse::Deny
        });
    #[cfg(target_os = "macos")]
    let window = window
        .title_bar_style(tauri::TitleBarStyle::Overlay)
        .hidden_title(true)
        .traffic_light_position(tauri::LogicalPosition::new(TRAFFIC_LIGHTS.0, TRAFFIC_LIGHTS.1));
    #[cfg(windows)]
    let window = window.decorations(false);
    window.build()?;
    Ok(())
}

fn main() {
    // The portable exe carries what narro runs on; own_narro finds it through NARRO_PARTS.
    #[cfg(windows)]
    if let Some(parts) = portable::folder("narro") {
        std::env::set_var("NARRO_PARTS", parts);
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_opener::init())
        .manage(Editor(Arc::new(Mutex::new(None))))
        .invoke_handler(tauri::generate_handler![open_editor, agent_line])
        .setup(|app| {
            #[cfg(target_os = "macos")]
            agent_menu::add(app.handle(), "narro", 2)?;
            Ok(open_window(app.handle())?)
        })
        .build(tauri::generate_context!())
        .expect("narro's window did not open")
        .run(|app, event| {
            if let (RunEvent::Exit, Some(narro)) = (event, app.try_state::<Narro>()) {
                if narro.own {
                    let _ = narro.run("stop");
                }
            }
        });
}

//! narro in its own window: it asks the installed `narro` command for the editor's address and shows it.
//! The command's place is "command" in narro's config file, because an app opened from the Dock has no shell PATH.
use std::path::PathBuf;
use std::process::Command;
use std::sync::{Arc, Mutex};
use tauri::{webview::NewWindowResponse, AppHandle, Manager, Url, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_opener::OpenerExt;

/// The traffic lights stand on the centre line of the editor's top row, over the list (src/narro/web/app.css, --lights).
const TRAFFIC_LIGHTS: (f64, f64) = (24.0, 41.0);

struct Editor(Arc<Mutex<Option<Url>>>);

fn config_path() -> PathBuf {
    match std::env::var_os("NARRO_CONFIG") {
        Some(path) => PathBuf::from(path),
        None => PathBuf::from(std::env::var_os("HOME").unwrap_or_default()).join(".config/narro/config.json"),
    }
}

fn editor_address() -> Result<Url, String> {
    let path = config_path();
    let text = std::fs::read_to_string(&path).map_err(|_| format!("narro is not set up yet: {} is missing.", path.display()))?;
    let config: serde_json::Value = serde_json::from_str(&text).map_err(|reason| format!("{} is not JSON: {reason}", path.display()))?;
    let command = config["command"].as_str().ok_or_else(|| format!("Add \"command\" to {}: the full path of the narro command.", path.display()))?;
    let output = Command::new(command).arg("link").output().map_err(|reason| format!("{command} did not start: {reason}"))?;
    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).trim().to_string());
    }
    let said = String::from_utf8_lossy(&output.stdout);
    let last = said.lines().last().unwrap_or_default().trim();
    let url = Url::parse(last).map_err(|_| format!("narro answered: {last}"))?;
    if url.host_str() != Some("127.0.0.1") {
        return Err("narro's address is not on this Mac.".into());
    }
    Ok(url)
}

#[tauri::command]
async fn open_editor(app: AppHandle) -> Result<(), String> {
    let url = editor_address()?;
    *app.state::<Editor>().0.lock().unwrap() = Some(url.clone());
    let window = app.get_webview_window("main").ok_or("The window is gone.")?;
    window.navigate(url).map_err(|reason| reason.to_string())
}

fn open_window(app: &AppHandle) -> tauri::Result<()> {
    let editor = app.state::<Editor>().0.clone();
    let outside = app.clone();
    let elsewhere = app.clone();
    WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("narro")
        .inner_size(1320.0, 860.0)
        .min_inner_size(760.0, 520.0)
        .center()
        .title_bar_style(tauri::TitleBarStyle::Overlay)
        .hidden_title(true)
        .traffic_light_position(tauri::LogicalPosition::new(TRAFFIC_LIGHTS.0, TRAFFIC_LIGHTS.1))
        .disable_drag_drop_handler()
        .on_navigation(move |url| {
            if url.scheme() != "http" && url.scheme() != "https" {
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
        })
        .build()?;
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_opener::init())
        .manage(Editor(Arc::new(Mutex::new(None))))
        .invoke_handler(tauri::generate_handler![open_editor])
        .setup(|app| Ok(open_window(app.handle())?))
        .run(tauri::generate_context!())
        .expect("narro's window did not open");
}

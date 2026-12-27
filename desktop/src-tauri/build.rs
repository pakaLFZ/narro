fn main() {
    let commands = tauri_build::AppManifest::new().commands(&["open_editor", "agent_line"]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(commands)).expect("the build script failed");
}

//! Offline launch contract. The user selects a world, never an executable or a path.
use std::{
    env,
    ffi::OsString,
    fs, io,
    path::{Path, PathBuf},
    process::{Child, Command},
};

pub const GAME_NAME: &str = if cfg!(windows) {
    "voxel-trail.exe"
} else {
    "voxel-trail"
};
pub const MAX_NAME: usize = 20;
pub const PRESETS: [(&str, &str); 3] = [
    ("ИСТОК", "trailhead"),
    ("КЕДР", "cedar"),
    ("КРЕМЕНЬ", "flint"),
];

pub fn allowed_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || matches!(c, 'А'..='я' | 'ё' | 'Ё' | ' ' | '-' | '_')
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct World {
    seed: String,
    filename: String,
}
impl World {
    pub fn preset(n: usize) -> Option<Self> {
        PRESETS.get(n).map(|&(_, seed)| Self {
            seed: seed.into(),
            filename: format!("{seed}.vt"),
        })
    }
    pub fn custom(s: &str) -> Option<Self> {
        let s = s.trim();
        if s.is_empty() || s.chars().count() > MAX_NAME || !s.chars().all(allowed_char) {
            return None;
        }
        // Encode bytes, not a platform-dependent filename. This also distinguishes case on Windows
        // and prevents collisions with presets, special Windows filenames and paths with separators.
        let key = s
            .as_bytes()
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>();
        Some(Self {
            seed: s.into(),
            filename: format!("custom-{key}.vt"),
        })
    }
    pub fn seed(&self) -> &str {
        &self.seed
    }
    pub fn save_path(&self, directory: &Path) -> PathBuf {
        directory.join(&self.filename)
    }
}

fn abs_env(key: &str) -> Option<PathBuf> {
    env::var_os(key)
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
}
pub fn world_dir() -> io::Result<PathBuf> {
    #[cfg(target_os = "windows")]
    let root = abs_env("LOCALAPPDATA")
        .or_else(|| abs_env("APPDATA"))
        .map(|d| d.join("VoxelTrail"));
    #[cfg(target_os = "macos")]
    let root = abs_env("HOME").map(|d| d.join("Library/Application Support/VoxelTrail"));
    #[cfg(not(any(target_os = "windows", target_os = "macos")))]
    let root = abs_env("XDG_DATA_HOME")
        .or_else(|| abs_env("HOME").map(|d| d.join(".local/share")))
        .map(|d| d.join("voxel-trail"));
    root.map(|d| d.join("worlds"))
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "user data directory missing"))
}

#[derive(Debug)]
pub enum LaunchError {
    NoLauncherPath,
    MissingGame,
    NotRegular,
    NoSaveDir,
    BadSave,
    Start(io::Error),
}
impl LaunchError {
    pub fn short_message(&self) -> &'static str {
        match self {
            Self::NoLauncherPath => "НЕ НАЙДЕНА ПАПКА ЛАУНЧЕРА",
            Self::MissingGame => "ПОЛОЖИ ФАЙЛ ИГРЫ РЯДОМ С ЛАУНЧЕРОМ",
            Self::NotRegular => "НУЖЕН ФАЙЛ ИГРЫ, А НЕ ПАПКА ИЛИ ССЫЛКА",
            Self::NoSaveDir => "НЕ УДАЛОСЬ ОТКРЫТЬ ПАПКУ СОХРАНЕНИЙ",
            Self::BadSave => "ПУТЬ СОХРАНЕНИЯ ЗАНЯТ ПАПКОЙ ИЛИ ССЫЛКОЙ",
            Self::Start(_) => "НЕ УДАЛОСЬ ЗАПУСТИТЬ ИГРУ",
        }
    }
}
impl std::fmt::Display for LaunchError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Start(e) => write!(f, "{}: {e}", self.short_message()),
            Self::MissingGame => write!(f, "{}: {GAME_NAME}", self.short_message()),
            _ => f.write_str(self.short_message()),
        }
    }
}
impl std::error::Error for LaunchError {}

fn plain_file(m: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if m.file_attributes() & 0x400 != 0 {
            return false;
        }
    }
    m.file_type().is_file()
}
/// Uses the launcher's absolute installation directory, never PATH, CWD, environment or user input.
pub fn sibling_game(launcher: &Path) -> Result<PathBuf, LaunchError> {
    if !launcher.is_absolute() {
        return Err(LaunchError::NoLauncherPath);
    }
    let directory = launcher.parent().ok_or(LaunchError::NoLauncherPath)?;
    let game = directory.join(GAME_NAME);
    let meta = fs::symlink_metadata(&game).map_err(|e| {
        if e.kind() == io::ErrorKind::NotFound {
            LaunchError::MissingGame
        } else {
            LaunchError::Start(e)
        }
    })?;
    if !plain_file(&meta) {
        return Err(LaunchError::NotRegular);
    }
    Ok(game)
}
pub fn installed_game() -> Result<PathBuf, LaunchError> {
    sibling_game(&env::current_exe().map_err(|_| LaunchError::NoLauncherPath)?)
}
fn spawn_command(game: &Path, world: &World, folder: &Path) -> Result<Command, LaunchError> {
    if !folder.is_absolute() {
        return Err(LaunchError::NoSaveDir);
    }
    fs::create_dir_all(folder).map_err(|_| LaunchError::NoSaveDir)?;
    let path = world.save_path(folder);
    match fs::symlink_metadata(&path) {
        Ok(m) if !plain_file(&m) => return Err(LaunchError::BadSave),
        Err(e) if e.kind() != io::ErrorKind::NotFound => return Err(LaunchError::NoSaveDir),
        _ => (),
    }
    let mut cmd = Command::new(game);
    // The game keeps its console subsystem for standalone CLI diagnostics. A launch from
    // this graphical app should show only the game window, never an extra terminal.
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd.current_dir(game.parent().ok_or(LaunchError::NoLauncherPath)?)
        .args([
            OsString::from("--seed"),
            OsString::from(world.seed()),
            OsString::from("--world"),
            path.into_os_string(),
        ]);
    Ok(cmd)
}
pub fn launch(world: &World) -> Result<Child, LaunchError> {
    let game = installed_game()?;
    let saves = world_dir().map_err(|_| LaunchError::NoSaveDir)?;
    spawn_command(&game, world, &saves)?
        .spawn()
        .map_err(LaunchError::Start)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicU64, Ordering};
    static NEXT: AtomicU64 = AtomicU64::new(0);
    struct Temp(PathBuf);
    impl Temp {
        fn new() -> Temp {
            let dir = env::temp_dir().join(format!(
                "ут тест {} {}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&dir).unwrap();
            Temp(dir)
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    #[test]
    fn safe_adjacent_lookup_in_unicode_path_with_spaces() {
        let t = Temp::new();
        let launcher = t.0.join("anything");
        let game = t.0.join(GAME_NAME);
        assert!(matches!(
            sibling_game(&launcher),
            Err(LaunchError::MissingGame)
        ));
        fs::create_dir(&game).unwrap();
        assert!(matches!(
            sibling_game(&launcher),
            Err(LaunchError::NotRegular)
        ));
        fs::remove_dir(&game).unwrap();
        fs::write(&game, b"fixture").unwrap();
        assert_eq!(sibling_game(&launcher).unwrap(), game);
        assert!(matches!(
            sibling_game(Path::new("relative")),
            Err(LaunchError::NoLauncherPath)
        ));
    }
    #[test]
    fn world_paths_are_stable_separate_and_never_chosen_by_user() {
        let t = Temp::new();
        for s in [
            "",
            "  ",
            "../world",
            "a/b",
            "a\\b",
            "x:y",
            ".",
            "too many characters to name this world",
            "bad\0",
        ] {
            assert!(World::custom(s).is_none(), "{s}");
        }
        let a = World::custom("  Мой мир  ").unwrap();
        let b = World::custom("Мой мир").unwrap();
        assert_eq!(a, b);
        assert_eq!(a.seed(), "Мой мир");
        assert_eq!(a.save_path(&t.0).parent(), Some(t.0.as_path()));
        assert_ne!(World::custom("CON"), World::custom("con"));
        assert_ne!(World::custom("cedar"), World::preset(1));
        assert_ne!(World::preset(0), World::preset(1));
        assert!(World::preset(PRESETS.len()).is_none());
    }
    #[test]
    fn arguments_are_passed_separately_and_save_parent_created() {
        let t = Temp::new();
        let game = t.0.join(GAME_NAME);
        let dir = t.0.join("save data");
        let w = World::custom("My seed").unwrap();
        let cmd = spawn_command(&game, &w, &dir).unwrap();
        assert!(dir.is_dir());
        let args: Vec<OsString> = cmd.get_args().map(OsString::from).collect();
        assert_eq!(cmd.get_program(), game);
        assert_eq!(cmd.get_current_dir(), game.parent());
        assert_eq!(
            args,
            [
                OsString::from("--seed"),
                OsString::from("My seed"),
                OsString::from("--world"),
                w.save_path(&dir).into_os_string()
            ]
        );
        fs::create_dir(w.save_path(&dir)).unwrap();
        assert!(matches!(
            spawn_command(&game, &w, &dir),
            Err(LaunchError::BadSave)
        ));
    }
    #[cfg(unix)]
    #[test]
    fn rejects_symlinks_for_game_and_save() {
        let t = Temp::new();
        let launcher = t.0.join("launcher");
        let actual = t.0.join("not-the-game");
        fs::write(&actual, b"fixture").unwrap();
        let link = t.0.join(GAME_NAME);
        std::os::unix::fs::symlink(&actual, &link).unwrap();
        assert!(matches!(
            sibling_game(&launcher),
            Err(LaunchError::NotRegular)
        ));
        let w = World::preset(0).unwrap();
        std::os::unix::fs::symlink(&actual, w.save_path(&t.0)).unwrap();
        assert!(matches!(
            spawn_command(&link, &w, &t.0),
            Err(LaunchError::BadSave)
        ));
    }
    #[cfg(unix)]
    #[test]
    fn can_spawn_adjacent_native_child() {
        let t = Temp::new();
        let game = t.0.join(GAME_NAME);
        fs::copy("/bin/true", &game).unwrap();
        let game = sibling_game(&t.0.join("launcher")).unwrap();
        assert!(spawn_command(&game, &World::preset(0).unwrap(), &t.0)
            .unwrap()
            .status()
            .unwrap()
            .success());
    }
}

mod ui;

use std::ffi::OsString;
use std::io::ErrorKind;
use std::path::{Path, PathBuf};

use macroquad::prelude::*;
use macroquad::miniquad::conf::{AppleGfxApi, Icon, LinuxBackend};
use voxel_trail::{
    player::{blocked, overlaps, Input, Player},
    render::{clouds, sky, Landscape, BLUE, HAZE},
    save,
    world::{raycast, seed_text, Block, World, DEFAULT_SEED, HEIGHT, HOTBAR, WIDTH},
};

const HELP: &str = "Voxel Trail 0.1.0 · a Rust voxel sandbox

Usage: voxel-trail [--seed NUMBER_OR_LABEL] [--world FILE]
  --world FILE       Open or create a local .vt world (default: ./voxel-world.vt).
  --seed SEED        Choose a seed for a new world. Without --world, uses world-<seed>.vt.
  --verify           Run an offline, no-window end-to-end simulation check.
  --screenshot FILE  Render the starting view to PNG and exit without saving.
  --help             Show this help.
  --version          Print the version.

Enter/click to play, WASD to move, mouse or arrows to look, Space to jump,
Shift to sprint, left mouse to break, right to place, 1-7 or wheel to select,
F3 for FPS, F5 to save, Esc to pause. Save & exit to close the game.
";

#[derive(Default)]
struct Options {
    world: Option<PathBuf>,
    seed: Option<u64>,
    screenshot: Option<(PathBuf, bool)>,
    verify: bool,
}

fn options() -> Result<Option<Options>, String> {
    let mut args = std::env::args_os().skip(1);
    let mut opts = Options::default();
    while let Some(a) = args.next() {
        let name = a.to_str().ok_or("option names must be valid Unicode")?;
        let next = |a: Option<OsString>| a.ok_or_else(|| format!("{name} needs a value"));
        match name {
            "--help" | "-h" => { print!("{HELP}"); return Ok(None); }
            "--version" | "-V" => { println!("voxel-trail {}", env!("CARGO_PKG_VERSION")); return Ok(None); }
            "--seed" => {
                let s = next(args.next())?;
                let s = s.to_str().filter(|s| !s.is_empty()).ok_or("seed must be nonempty Unicode")?;
                if opts.seed.replace(seed_text(s)).is_some() { return Err("--seed used twice".into()); }
            }
            "--world" | "--save" => {
                let p = PathBuf::from(next(args.next())?);
                if opts.world.replace(p).is_some() { return Err("--world used twice".into()); }
            }
            "--verify" | "--headless" => opts.verify = true,
            "--screenshot" | "--screenshot-menu" => {
                let p = PathBuf::from(next(args.next())?);
                if p.to_str().is_none() { return Err("screenshot file path must be valid Unicode".into()); }
                if opts.screenshot.replace((p, name == "--screenshot-menu")).is_some() {
                    return Err("screenshot option used twice".into());
                }
            }
            _ => return Err(format!("unknown option {name}; see --help")),
        }
    }
    Ok(Some(opts))
}

fn world_path(opts: &Options) -> PathBuf {
    opts.world.clone().unwrap_or_else(|| match opts.seed {
        Some(n) => PathBuf::from(format!("world-{n:016x}.vt")),
        None => PathBuf::from("voxel-world.vt"),
    })
}

fn open_world(opts: &Options, path: &Path) -> Result<(World, Player, usize, bool), String> {
    match save::load(path) {
        Ok((w, pose, slot)) => {
            if opts.seed.is_some_and(|s| s != w.seed) {
                return Err("the saved world has a different seed; choose another --world file".into());
            }
            let p = if blocked(&w, pose.feet) { Player::spawn(&w) } else { Player::from_pose(pose) };
            Ok((w, p, slot, true))
        }
        Err(e) if e.kind() == ErrorKind::NotFound => {
            let w = World::generate(opts.seed.unwrap_or(DEFAULT_SEED));
            let p = Player::spawn(&w);
            Ok((w, p, 0, false))
        }
        Err(e) => Err(format!("cannot open world {}: {e}; existing file not changed", path.display())),
    }
}

fn app_icon() -> Icon {
    // A pixel compass/voxel in a jade field, drawn from computed polygons.
    fn image<const N: usize>(size: usize) -> [u8; N] {
        let mut pixels = [0; N];
        for y in 0..size {
            for x in 0..size {
                let a = x as f32 * 16.0 / size as f32;
                let b = y as f32 * 16.0 / size as f32;
                let color = if a < 1.0 || b < 1.0 || a >= 15.0 || b >= 15.0 {
                    [9, 24, 28, 255]
                } else if (a - 8.0).abs() * 0.57 + (b - 6.0).abs() <= 3.4 {
                    [174, 231, 183, 255]
                } else if (3.0..13.0).contains(&a) && (5.0..=13.0).contains(&b)
                    && b <= 13.2 - (a - 8.0).abs() * 0.59
                {
                    if a < 8.0 { [53, 146, 113, 255] } else { [126, 181, 135, 255] }
                } else {
                    [21, 65, 66, 255]
                };
                pixels[(y * size + x) * 4..(y * size + x) * 4 + 4].copy_from_slice(&color);
            }
        }
        pixels
    }
    Icon { small: image(16), medium: image(32), big: image(64) }
}

fn config() -> macroquad::conf::Conf {
    macroquad::conf::Conf {
        miniquad_conf: Conf {
            window_title: "Voxel Trail".to_owned(),
            window_width: 1184,
            window_height: 720,
            window_resizable: true,
            high_dpi: true,
            sample_count: 1,
            icon: Some(app_icon()),
            platform: macroquad::miniquad::conf::Platform {
                apple_gfx_api: AppleGfxApi::OpenGl,
                linux_backend: LinuxBackend::X11Only,
                swap_interval: Some(1),
                ..Default::default()
            },
            ..Default::default()
        },
        ..Default::default()
    }
}

fn grab(enabled: bool) {
    set_cursor_grab(enabled);
    show_mouse(!enabled);
}
fn held(key: KeyCode) -> f32 { f32::from(is_key_down(key)) }

const NUMBERS: [KeyCode; 7] = [
    KeyCode::Key1, KeyCode::Key2, KeyCode::Key3, KeyCode::Key4,
    KeyCode::Key5, KeyCode::Key6, KeyCode::Key7,
];

fn write_save(path: &Path, w: &World, p: &Player, slot: usize) -> Result<(), ()> {
    save::store(path, w, p.pose, slot).map_err(|error| {
        eprintln!("Failed to save {}: {error}", path.display());
    })
}

async fn play(mut w: World, mut player: Player, mut slot: usize, resumed: bool, path: PathBuf, opts: Options) {
    let mut landscape = Landscape::new(&w);
    let screenshot = opts.screenshot;
    let mut start = !resumed;
    let mut paused = screenshot.as_ref().map(|(_, m)| *m).unwrap_or(true);
    let mut notice: Option<(&'static str, f64)> = None;
    let mut debug = false;
    let mut snapshot_frame = 0;
    grab(false);
    prevent_quit();

    loop {
        if is_quit_requested() && screenshot.is_none() {
            if write_save(&path, &w, &player, slot).is_ok() { break; }
            paused = true;
            grab(false);
            notice = Some(("Could not save. See console.", get_time() + 30.0));
            next_frame().await;
            continue;
        }

        let dt = get_frame_time().clamp(0.0, 0.10);
        let mut aim = None;
        if screenshot.is_none() && !paused && is_key_pressed(KeyCode::Escape) {
            paused = true;
            start = false;
            grab(false);
        } else if !paused && screenshot.is_none() {
            let delta = -mouse_delta_position();
            player.aim(
                delta.x * screen_width() * 0.5 + (held(KeyCode::Right) - held(KeyCode::Left)) * dt * 500.0,
                delta.y * screen_height() * 0.5 + (held(KeyCode::Down) - held(KeyCode::Up)) * dt * 420.0,
            );
            let input = Input {
                forward: held(KeyCode::W) - held(KeyCode::S),
                strafe: held(KeyCode::D) - held(KeyCode::A),
                jump: is_key_pressed(KeyCode::Space),
                swim_up: is_key_down(KeyCode::Space),
                sprint: is_key_down(KeyCode::LeftShift) || is_key_down(KeyCode::RightShift),
            };
            player.step(&w, &input, dt);
            if is_key_pressed(KeyCode::F3) { debug = !debug; }
            let wheel = mouse_wheel().1.signum() as i32;
            if wheel != 0 { slot = (slot as i32 - wheel).rem_euclid(HOTBAR.len() as i32) as usize; }
            if let Some(i) = NUMBERS.iter().position(|k| is_key_pressed(*k)) { slot = i; }
            if let Some(hit) = raycast(&w, player.eye(), player.look(), 6.0) {
                let block = w.at(hit.block);
                if is_mouse_button_pressed(MouseButton::Left) {
                    if w.edit(hit.block, Block::Air) {
                        landscape.rebuild_at(&w, hit.block);
                    } else {
                        notice = Some(("Foundation cannot be broken.", get_time() + 2.4));
                    }
                } else if is_mouse_button_pressed(MouseButton::Right) {
                    if overlaps(player.pose.feet, hit.against) {
                        notice = Some(("Step away to place a block.", get_time() + 1.8));
                    } else if hit.block != hit.against && !w.at(hit.against).solid()
                        && w.edit(hit.against, HOTBAR[slot])
                    {
                        landscape.rebuild_at(&w, hit.against);
                    }
                } else if is_mouse_button_pressed(MouseButton::Middle) {
                    if let Some(i) = HOTBAR.iter().position(|b| *b == block) { slot = i; }
                }
            }
            if is_key_pressed(KeyCode::F5) {
                let msg = if write_save(&path, &w, &player, slot).is_ok() {
                    "World saved."
                } else { "Could not save. See console." };
                notice = Some((msg, get_time() + 4.0));
            }
            aim = raycast(&w, player.eye(), player.look(), 6.0);
        }

        let eye = player.eye();
        let look = player.look();
        let submerged = w.at(eye.floor().as_ivec3()) == Block::Springs;
        let haze = if submerged { color_u8!(63, 135, 154, 255) } else { HAZE };
        let blue = if submerged { color_u8!(30, 79, 112, 255) } else { BLUE };
        clear_background(haze);
        set_default_camera();
        sky(player.pose.pitch, haze, blue);
        set_camera(&Camera3D {
            position: eye, target: eye + look, up: Vec3::Y,
            fovy: 1.16, z_near: 0.05, z_far: 130.0, ..Default::default()
        });
        landscape.draw(eye, look, haze);
        if !submerged {
            clouds(if screenshot.is_some() { 8.0 } else { get_time() as f32 });
        }
        if let Some(hit) = aim {
            let point = hit.block.as_vec3() + 0.5;
            draw_cube_wires(point, Vec3::splat(1.005), color_u8!(230, 245, 196, 255));
        }
        set_default_camera();
        if submerged {
            draw_rectangle(0.0, 0.0, screen_width(), screen_height(), Color::new(0.09, 0.43, 0.55, 0.26));
        }

        let hint = notice.filter(|n| n.1 > get_time()).map(|n| n.0);
        if paused {
            let action = ui::menu(start, &w, hint);
            if screenshot.is_none() {
                match action {
                    ui::MenuAction::None => (),
                    ui::MenuAction::Play => { paused = false; grab(true); }
                    ui::MenuAction::Save => {
                        let msg = if write_save(&path, &w, &player, slot).is_ok() { "World saved." }
                        else { "Could not save. See console." };
                        notice = Some((msg, get_time() + 4.0));
                    }
                    ui::MenuAction::Exit => {
                        if write_save(&path, &w, &player, slot).is_ok() { break; }
                        notice = Some(("Could not save. See console.", get_time() + 30.0));
                    }
                }
            }
        } else {
            ui::hud(ui::Hud {
                land: &landscape, player: &player, slot,
                target_name: aim.map(|a| w.at(a.block).name()), hint, debug, fps: get_fps(),
            });
        }

        if let Some((file, _)) = &screenshot {
            if snapshot_frame == 2 {
                get_screen_data().export_png(file.to_str().expect("checked Unicode path"));
                if !file.is_file() {
                    eprintln!("Could not write {}", file.display());
                    std::process::exit(1);
                }
                println!("{}", file.display());
                break;
            }
            snapshot_frame += 1;
        }
        next_frame().await;
    }
    grab(false);
}

fn verify(seed: u64) -> Result<(), &'static str> {
    let mut world = World::generate(seed);
    let mut p = Player::spawn(&world);
    for _ in 0..12 { p.step(&world, &Input::default(), 0.016); }
    if !p.grounded || blocked(&world, p.pose.feet) { return Err("spawn is not clear"); }
    let origin = p.eye();
    let hit = raycast(&world, origin, -Vec3::Y, 6.0).ok_or("cannot select terrain")?;
    let old = world.at(hit.block);
    if !world.edit(hit.block, Block::Air) || !world.edit(hit.block, Block::Cedar) {
        return Err("cannot edit terrain");
    }
    let data = save::encode(&world, p.pose, 4);
    let (loaded, pose, chosen) = save::decode(&data).map_err(|_| "roundtrip failed")?;
    if loaded.at(hit.block) != Block::Cedar || chosen != 4 || pose.feet != p.pose.feet || loaded.seed != seed {
        return Err("roundtrip did not preserve the game state");
    }
    println!("Voxel Trail: {WIDTH}x{HEIGHT}x{WIDTH}, seed={seed}; {:?} → Cedar, save/load OK.", old);
    Ok(())
}

fn main() {
    let result = (|| -> Result<(), String> {
        let Some(opts) = options()? else { return Ok(()); };
        if opts.verify {
            return verify(opts.seed.unwrap_or(DEFAULT_SEED)).map_err(str::to_owned);
        }
        let path = world_path(&opts);
        let (w, player, slot, resumed) = open_world(&opts, &path)?;
        macroquad::Window::from_config(config(), play(w, player, slot, resumed, path, opts));
        Ok(())
    })();
    if let Err(message) = result {
        eprintln!("Voxel Trail: {message}");
        std::process::exit(2);
    }
}

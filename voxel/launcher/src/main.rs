#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]
mod lettering;
use lettering::{fit, label, width};
use macroquad::prelude::*;
use std::{
    process::Child,
    time::{Duration, Instant},
};
use voxel_trail_launcher::{self as local, World, PRESETS};

const W: f32 = 820.;
const H: f32 = 540.;
const INK: Color = color_u8!(18, 38, 43, 255);
const PANEL: Color = color_u8!(236, 234, 216, 255);
const PAPER: Color = color_u8!(255, 251, 228, 255);
const MUTE: Color = color_u8!(64, 89, 85, 255);
const MINT: Color = color_u8!(139, 221, 169, 255);
const AMBER: Color = color_u8!(246, 188, 112, 255);
const DANGER: Color = color_u8!(143, 53, 43, 255);
const TABS: [&str; 4] = [PRESETS[0].0, PRESETS[1].0, PRESETS[2].0, "СВОЙ МИР"];
const TAB_Y: f32 = 313.;
const BTN: Rect = Rect::new(572., 433., 215., 62.);
fn tab_rect(i: usize) -> Rect {
    Rect::new(32. + i as f32 * 191., TAB_Y, 180., 46.)
}
// A small original trail marker, replacing the framework's default window icon.
fn emblem() -> macroquad::miniquad::conf::Icon {
    fn frame<const N: usize>(size: usize) -> [u8; N] {
        let mut pixels = [0; N];
        for y in 0..size {
            for x in 0..size {
                let px = x * 16 / size;
                let py = y * 16 / size;
                let tile = if (px + py) % 4 == 0 {
                    [29, 59, 61]
                } else {
                    [23, 52, 55]
                };
                let path = if (9..13).contains(&py) {
                    Some((3, 7))
                } else if (6..9).contains(&py) {
                    Some((6, 10))
                } else if (3..6).contains(&py) {
                    Some((9, 13))
                } else {
                    None
                };
                let color = if path.is_some_and(|(lo, hi)| px >= lo && px < hi) {
                    [247, 188, 112]
                } else {
                    tile
                };
                let i = (y * size + x) * 4;
                pixels[i..i + 3].copy_from_slice(&color);
                pixels[i + 3] = 255;
            }
        }
        pixels
    }
    macroquad::miniquad::conf::Icon {
        small: frame(16),
        medium: frame(32),
        big: frame(64),
    }
}
fn window_conf() -> Conf {
    Conf {
        window_title: "Voxel Trail | Лаунчер".into(),
        window_width: W as i32,
        window_height: H as i32,
        window_resizable: false,
        icon: Some(emblem()),
        high_dpi: false,
        sample_count: 1,
        ..Default::default()
    }
}

// Original pixel-art postcard, rendered from simple geometry. No imported assets.
fn landscape(t: f32) {
    draw_rectangle(0., 0., W, 248., color_u8!(43, 74, 85, 255));
    let bands = [
        (0., color_u8!(35, 60, 74, 255)),
        (50., color_u8!(45, 74, 85, 255)),
        (90., color_u8!(61, 92, 97, 255)),
        (124., color_u8!(86, 113, 106, 255)),
        (158., color_u8!(119, 134, 115, 255)),
    ];
    for (y, c) in bands {
        draw_rectangle(0., y, W, 42., c)
    }
    for i in 0..26 {
        let x = (i * 179 + 19) % 820;
        let y = (i * 53 + 23) % 100;
        let l = if i % 4 == 0 { 3. } else { 2. };
        draw_rectangle(x as f32, y as f32, l, l, color_u8!(189, 202, 175, 145));
    }
    for (i, len) in [22, 34, 40, 44, 44, 40, 34, 22].iter().enumerate() {
        draw_rectangle(
            680. - *len as f32 / 2.,
            40. + i as f32 * 5.,
            *len as f32,
            5.,
            AMBER,
        )
    }
    // Several ridges overlap in different values, leaving the title area quiet.
    for layer in 0..3 {
        let col = [
            color_u8!(103, 139, 131, 255),
            color_u8!(68, 110, 105, 255),
            color_u8!(44, 84, 86, 255),
        ][layer];
        for i in 0..84 {
            let x = i as f32 * 10.;
            let h = (x * (0.012 + layer as f32 * 0.002) + layer as f32 * 1.6).sin() * 15.
                + (x * 0.006 - layer as f32).cos() * 18.;
            let y = ((149. + layer as f32 * 17. + h) / 5.).round() * 5.;
            draw_rectangle(x, y, 10., 248. - y, col);
        }
    }
    let cloud_shift = (t * 1.4) % 68.;
    for (x, y, n) in [(508., 62., 38.), (712., 98., 49.), (608., 34., 24.)] {
        draw_rectangle(x + cloud_shift, y, n, 3., color_u8!(177, 192, 169, 160));
        draw_rectangle(
            x + cloud_shift + 7.,
            y - 3.,
            n * 0.4,
            3.,
            color_u8!(177, 192, 169, 130),
        );
    }
    for (x, y, s) in [
        (505., 202., 0.9),
        (556., 218., 1.4),
        (567., 221., 1.2),
        (742., 204., 1.1),
        (780., 212., 1.5),
        (812., 207., 1.3),
        (638., 209., 0.8),
    ] {
        pine(x, y, s);
    }
    draw_rectangle(0., 230., W, 18., INK);
    // Floating cutaway terrain: amber trail with a pair of tall cedars on the foreground ridge.
    let ax = 629.;
    let ay = 187.;
    for u in 0..6 {
        for v in 0..6 {
            let x = ax + (u - v) as f32 * 15.;
            let y = ay + (u + v) as f32 * 6.;
            let n = (u * 19 + v * 37) % 11;
            let h = if u <= 1 && v >= 3 { 10. } else { 0. };
            let y = y - h;
            let grass = if u + v == 5 || u + v == 6 {
                color_u8!(218, 170, 103, 255)
            } else if n < 4 {
                color_u8!(129, 178, 132, 255)
            } else {
                color_u8!(104, 159, 118, 255)
            };
            let d = 10. + n as f32 * 0.9;
            let p = [
                vec2(x, y - 6.),
                vec2(x + 15., y),
                vec2(x, y + 6.),
                vec2(x - 15., y),
            ];
            let q = [p[3], p[2], p[2] + vec2(0., d), p[3] + vec2(0., d)];
            quad(q, color_u8!(87, 98, 77, 255));
            let r = [p[2], p[1], p[1] + vec2(0., d), p[2] + vec2(0., d)];
            quad(r, color_u8!(69, 83, 70, 255));
            quad(p, grass);
            if u == 1 && v == 3 {
                pine(x, y, 1.15)
            }
            if u == 4 && v == 1 {
                pine(x, y, 0.78)
            }
        }
    }
    // Quiet blue-green label plate; both the logo and callout remain legible on a small screen.
    draw_rectangle(0., 0., 418., 248., color_u8!(20, 43, 53, 195));
}
fn quad(p: [Vec2; 4], c: Color) {
    draw_triangle(p[0], p[1], p[2], c);
    draw_triangle(p[0], p[2], p[3], c);
}
fn pine(x: f32, y: f32, s: f32) {
    draw_rectangle(
        x - 2. * s,
        y - 22. * s,
        4. * s,
        22. * s,
        color_u8!(83, 78, 58, 255),
    );
    for i in 0..3 {
        let h = (3 - i) as f32 * 6. * s;
        let by = y - (i * 9 + 7) as f32 * s;
        draw_triangle(
            vec2(x, by - 17. * s),
            vec2(x - h, by),
            vec2(x, by),
            color_u8!(60, 112, 93, 255),
        );
        draw_triangle(
            vec2(x, by - 17. * s),
            vec2(x, by),
            vec2(x + h, by),
            color_u8!(42, 87, 77, 255),
        );
    }
}
fn point() -> Vec2 {
    let (x, y) = mouse_position();
    vec2(
        x * W / screen_width().max(1.),
        y * H / screen_height().max(1.),
    )
}
fn cycle(i: usize, d: isize) -> usize {
    (i as isize + d).rem_euclid(TABS.len() as isize) as usize
}
fn choice(i: usize, custom: &str) -> Option<World> {
    if i < TABS.len() - 1 {
        World::preset(i)
    } else {
        World::custom(custom)
    }
}

async fn run() {
    let mut tab = 0;
    let mut custom = String::new();
    let mut error = String::new();
    let mut child: Option<(Child, Instant)> = None;
    let mut save_exists = false;
    let mut dirty = true;
    loop {
        let t = get_time() as f32;
        let mouse = point();
        let click = is_mouse_button_pressed(MouseButton::Left);
        if is_key_pressed(KeyCode::Escape) {
            return;
        }
        if let Some((proc, born)) = child.as_mut() {
            match proc.try_wait() {
                Ok(Some(s)) if s.success() => return,
                Ok(Some(s)) => {
                    error = s
                        .code()
                        .map(|n| format!("ИГРА ЗАКРЫЛАСЬ С ОШИБКОЙ: {n}"))
                        .unwrap_or_else(|| "ИГРА НЕ СМОГЛА ЗАПУСТИТЬСЯ".into());
                    child = None;
                }
                Err(_) => {
                    error = "НЕ УДАЛОСЬ ПРОВЕРИТЬ ЗАПУСК ИГРЫ".into();
                    child = None;
                }
                Ok(None) if born.elapsed() > Duration::from_secs(2) => return,
                _ => (),
            }
        }
        if child.is_none() {
            let old = tab;
            if is_key_pressed(KeyCode::Tab) {
                tab = cycle(
                    tab,
                    if is_key_down(KeyCode::LeftShift) || is_key_down(KeyCode::RightShift) {
                        -1
                    } else {
                        1
                    },
                )
            }
            if is_key_pressed(KeyCode::Left) {
                tab = cycle(tab, -1)
            }
            if is_key_pressed(KeyCode::Right) {
                tab = cycle(tab, 1)
            }
            if click {
                for i in 0..TABS.len() {
                    if tab_rect(i).contains(mouse) {
                        tab = i;
                    }
                }
            }
            if tab != old {
                dirty = true;
                error.clear()
            }
            if tab == TABS.len() - 1 && is_key_pressed(KeyCode::Backspace) && custom.pop().is_some()
            {
                dirty = true;
                error.clear()
            }
            while let Some(c) = get_char_pressed() {
                if tab == TABS.len() - 1
                    && local::allowed_char(c)
                    && custom.chars().count() < local::MAX_NAME
                {
                    custom.push(c);
                    dirty = true;
                    error.clear()
                }
            }
            if is_key_pressed(KeyCode::Enter)
                || is_key_pressed(KeyCode::KpEnter)
                || (click && BTN.contains(mouse))
            {
                match choice(tab, &custom) {
                    None => error = "ВВЕДИ ИМЯ ИЛИ ЧИСЛОВОЙ СИД".into(),
                    Some(w) => match local::launch(&w) {
                        Ok(c) => {
                            error.clear();
                            child = Some((c, Instant::now()));
                        }
                        Err(e) => error = e.short_message().into(),
                    },
                }
            }
        }
        if dirty {
            save_exists = choice(tab, &custom)
                .and_then(|w| local::world_dir().ok().map(|p| w.save_path(&p).is_file()))
                .unwrap_or(false);
            dirty = false;
        }
        set_camera(&Camera2D::from_display_rect(Rect::new(0., 0., W, H)));
        clear_background(PANEL);
        landscape(t);
        label("ЛОКАЛЬНАЯ ИГРА / 01", 32., 30., 2., MINT);
        label("VOXEL", 30., 73., 7., PAPER);
        label("TRAIL", 30., 134., 7., PAPER);
        label("ИССЛЕДУЙ И СТРОЙ", 33., 208., 2., AMBER);
        draw_rectangle(0., 247., W, 4., MINT);
        label("ВЫБЕРИ МИР", 32., 273., 3., INK);
        label("БЕЗ АККАУНТА И ИНТЕРНЕТА", 541., 281., 1.6, MUTE);
        for (i, title) in TABS.iter().enumerate() {
            let r = tab_rect(i);
            let selected = i == tab;
            let hovering = r.contains(mouse);
            draw_rectangle(
                r.x,
                r.y,
                r.w,
                r.h,
                if selected {
                    INK
                } else if hovering {
                    color_u8!(206, 219, 192, 255)
                } else {
                    color_u8!(219, 225, 204, 255)
                },
            );
            let number = format!("0{}", i + 1);
            label(
                &number,
                r.x + 10.,
                r.y + 17.,
                1.7,
                if selected { MINT } else { MUTE },
            );
            label(
                title,
                r.x + 42.,
                r.y + 15.,
                2.2,
                if selected { PAPER } else { INK },
            );
        }
        if tab == TABS.len() - 1 {
            draw_rectangle(32., 373., 756., 38., PAPER);
            let disp = if custom.is_empty() {
                "ИМЯ ИЛИ СИД..."
            } else {
                &custom
            };
            label(
                disp,
                45.,
                385.,
                2.,
                if custom.is_empty() { MUTE } else { INK },
            );
            if !custom.is_empty() && (t * 2.) as i32 % 2 == 0 {
                draw_rectangle(48. + width(disp, 2.), 384., 2., 17., INK)
            }
            label(
                &format!("{}/{}", custom.chars().count(), local::MAX_NAME),
                708.,
                386.,
                1.8,
                MUTE,
            );
        } else {
            label("СИД:", 32., 385., 2., MUTE);
            label(PRESETS[tab].1, 92., 385., 2., INK);
        }
        draw_rectangle(32., 418., 756., 1., color_u8!(171, 185, 168, 255));
        let ready = child.is_none() && (tab != 3 || !custom.trim().is_empty());
        let col = if !ready {
            color_u8!(160, 181, 160, 255)
        } else if BTN.contains(mouse) {
            color_u8!(132, 212, 159, 255)
        } else {
            color_u8!(105, 188, 143, 255)
        };
        draw_rectangle(
            BTN.x + 3.,
            BTN.y + 3.,
            BTN.w,
            BTN.h,
            color_u8!(139, 158, 138, 255),
        );
        draw_rectangle(BTN.x, BTN.y, BTN.w, BTN.h, col);
        let action = if child.is_some() {
            "ЗАПУСК"
        } else if save_exists {
            "ПРОДОЛЖИТЬ"
        } else {
            "ИГРАТЬ"
        };
        fit(action, BTN.x + 18., BTN.y + 21., 147., 2.9, INK);
        draw_triangle(
            vec2(BTN.x + 188., BTN.y + 23.),
            vec2(BTN.x + 197., BTN.y + 31.),
            vec2(BTN.x + 188., BTN.y + 39.),
            INK,
        );
        if !error.is_empty() {
            fit(&error, 32., 446., 521., 2.1, DANGER);
            label(local::GAME_NAME, 32., 474., 1.8, MUTE);
        } else {
            label(
                if save_exists {
                    "ЕСТЬ СОХРАНЕНИЕ"
                } else if tab == 3 && custom.trim().is_empty() {
                    "НАЗОВИ НОВЫЙ МИР"
                } else {
                    "НОВЫЙ МИР"
                },
                32.,
                444.,
                2.3,
                INK,
            );
            label(
                if child.is_some() {
                    "ОТКРЫВАЕМ ОКНО ИГРЫ..."
                } else {
                    "СОХРАНЕНИЯ НА ЭТОМ КОМПЬЮТЕРЕ"
                },
                32.,
                473.,
                1.7,
                MUTE,
            );
        }
        draw_rectangle(0., 509., W, 31., INK);
        label(
            "TAB: ВЫБОР    ENTER: СТАРТ    ESC: ВЫХОД",
            32.,
            520.,
            1.3,
            PANEL,
        );
        label("VT / 0.1", 716., 520., 1.5, MINT);
        next_frame().await;
    }
}
fn main() {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    if args.is_empty() {
        macroquad::Window::from_config(window_conf(), run());
        return;
    }
    if args.len() == 1 && args[0] == "--check-install" {
        match local::installed_game() {
            Ok(p) => {
                println!("{}", p.display());
                return;
            }
            Err(e) => {
                eprintln!("{e}");
                std::process::exit(1)
            }
        }
    }
    if args.len() == 1 && args[0] == "--version" {
        println!("voxel-trail-launcher {}", env!("CARGO_PKG_VERSION"));
        return;
    }
    if args.len() == 1 && args[0] == "--help" {
        println!("voxel-trail-launcher [--check-install | --version | --help]");
        return;
    }
    eprintln!("Unknown argument. Use --help.");
    std::process::exit(2);
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn keyboard_wraps_and_tabs_are_independent() {
        assert_eq!(cycle(0, -1), 3);
        assert_eq!(cycle(3, 1), 0);
        assert_ne!(choice(0, ""), choice(1, ""));
        assert!(choice(3, "").is_none());
        assert_eq!(choice(3, "Кедр").unwrap().seed(), "Кедр");
    }
    #[test]
    fn button_and_tabs_do_not_overlap_at_base_size() {
        for i in 0..TABS.len() {
            let r = tab_rect(i);
            assert!(r.x + r.w < W);
            assert!(r.y + r.h < BTN.y);
            if i > 0 {
                let prev = tab_rect(i - 1);
                assert!(prev.x + prev.w < r.x);
            }
        }
    }
}

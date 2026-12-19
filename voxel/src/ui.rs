use macroquad::prelude::*;
use voxel_trail::{
    player::Player,
    render::Landscape,
    world::{World, HOTBAR, WIDTH},
};

const PAPER: Color = Color::new(0.94, 0.96, 0.90, 1.0);
const INK: Color = Color::new(0.055, 0.108, 0.123, 1.0);
const MINT: Color = Color::new(0.63, 0.88, 0.71, 1.0);
const AMBER: Color = Color::new(0.97, 0.76, 0.46, 1.0);
const PALE: Color = Color::new(0.75, 0.83, 0.81, 1.0);
const FINE: Color = Color::new(0.49, 0.65, 0.63, 0.50);
const HUD: Color = Color::new(0.06, 0.13, 0.15, 0.91);

pub enum MenuAction { None, Play, Save, Exit }

fn label(text: &str, x: f32, y: f32, size: f32, color: Color) {
    draw_text(text, x, y, size, color);
}

fn center(text: &str, x: f32, y: f32, size: u16, color: Color) {
    let width = measure_text(text, None, size, 1.0).width;
    label(text, x - width / 2.0, y, size as f32, color);
}

fn panel(rect: Rect, color: Color) {
    draw_rectangle(rect.x + 3.0, rect.y + 4.0, rect.w, rect.h, Color::new(0.02, 0.07, 0.08, 0.35));
    draw_rectangle(rect.x, rect.y, rect.w, rect.h, color);
    draw_rectangle_lines(rect.x, rect.y, rect.w, rect.h, 1.0, FINE);
}

fn button(rect: Rect, text: &str, primary: bool) -> bool {
    let mouse = Vec2::from(mouse_position());
    let hover = rect.contains(mouse);
    let fill = if primary {
        if hover { Color::new(0.79, 0.98, 0.80, 1.0) } else { MINT }
    } else if hover {
        Color::new(0.19, 0.33, 0.32, 1.0)
    } else {
        Color::new(0.10, 0.19, 0.19, 1.0)
    };
    draw_rectangle(rect.x, rect.y, rect.w, rect.h, fill);
    if !primary { draw_rectangle_lines(rect.x, rect.y, rect.w, rect.h, 1.0, FINE); }
    center(text, rect.x + rect.w * 0.5, rect.y + rect.h * 0.5 + 6.0, 20, if primary { INK } else { PAPER });
    hover && is_mouse_button_pressed(MouseButton::Left)
}

pub fn menu(start: bool, world: &World, note: Option<&str>) -> MenuAction {
    let w = screen_width();
    let h = screen_height();
    draw_rectangle(0.0, 0.0, w, h, Color::new(0.040, 0.10, 0.095, 0.22));
    let sx = (w / 1120.0).clamp(0.76, 1.0);
    let x = 35.0 * sx;
    let width = (w - 2.0 * x).min(436.0);
    let height = 374.0;
    let y = ((h - height) / 2.0).max(15.0);
    let r = Rect::new(x, y, width, height);
    panel(r, INK);
    draw_rectangle(x, y, 3.0, height, MINT);
    draw_rectangle(x + 24.0, y + 22.0, 12.0, 12.0, MINT);
    draw_rectangle(x + 27.0, y + 25.0, 6.0, 6.0, INK);
    label("TRAIL / FIELD EDITION", x + 47.0, y + 33.0, 17.0, PALE);
    label(if start { "Voxel Trail" } else { "Take a breath" }, x + 23.0, y + 100.0, (width * 0.14).min(58.0), PAPER);
    label(if start { "Explore and build at your own pace." } else { "Your trail is still here." }, x + 25.0, y + 132.0, 21.0, PALE);
    draw_line(x + 25.0, y + 151.0, x + width - 25.0, y + 151.0, 1.0, FINE);
    for (i, (keys, description)) in [
        ("W A S D", "Move   /   mouse to look"),
        ("SPACE / SHIFT", "Jump   /   sprint"),
        ("LMB / RMB", "Break   /   place"),
        ("1 - 7 / WHEEL", "Choose a block"),
    ].into_iter().enumerate() {
        let row = y + 181.0 + i as f32 * 24.0;
        label(keys, x + 25.0, row, 17.0, MINT);
        label(description, x + 25.0 + width * 0.37, row, 17.0, PAPER);
    }
    let b0 = Rect::new(x + 25.0, y + 274.0, (width - 63.0) * 0.57, 48.0);
    let b1 = Rect::new(b0.x + b0.w + 10.0, b0.y, width - 50.0 - b0.w - 10.0, b0.h);
    let play = button(b0, if start { "Start exploring" } else { "Resume" }, true);
    let exit = button(b1, "Save & exit", false);
    let normal = format!("{WIDTH} x {WIDTH} tiles  /  seed {:08X}", world.seed as u32);
    label(note.unwrap_or(&normal), x + 25.0, y + 348.0, 16.0, if note.is_some() { AMBER } else { PALE });
    if play || is_key_pressed(KeyCode::Enter) { return MenuAction::Play; }
    if exit { return MenuAction::Exit; }
    if is_key_pressed(KeyCode::F5) { return MenuAction::Save; }
    MenuAction::None
}

pub struct Hud<'a> {
    pub land: &'a Landscape,
    pub player: &'a Player,
    pub slot: usize,
    pub target_name: Option<&'a str>,
    pub hint: Option<&'a str>,
    pub debug: bool,
    pub fps: i32,
}

pub fn hud(state: Hud<'_>) {
    let w = screen_width();
    let h = screen_height();
    let x = w * 0.5;
    let y = h * 0.5;
    for (x1, y1, x2, y2) in [
        (x - 11.0, y, x - 4.0, y), (x + 4.0, y, x + 11.0, y),
        (x, y - 11.0, x, y - 4.0), (x, y + 4.0, x, y + 11.0),
    ] {
        draw_line(x1, y1, x2, y2, 4.0, Color::new(0.02, 0.05, 0.05, 0.50));
        draw_line(x1, y1, x2, y2, 1.5, if state.target_name.is_some() { PAPER } else { PALE });
    }
    let loc = state.player.pose.feet.floor();
    let deg = (360.0 - state.player.pose.yaw.to_degrees()).rem_euclid(360.0);
    let compass = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][
        (((deg + 22.5) / 45.0).floor() as usize) % 8
    ];
    panel(Rect::new(20.0, 20.0, 199.0, 72.0), HUD);
    draw_rectangle(20.0, 20.0, 2.0, 72.0, MINT);
    label("VOXEL TRAIL", 33.0, 43.0, 19.0, PAPER);
    label(&format!("{}  /  {:.0}  {:.0}  {:.0}", compass, loc.x, loc.y, loc.z), 33.0, 68.0, 17.0, PALE);
    if state.debug {
        label(&format!("{} fps", state.fps), 33.0, 119.0, 21.0, INK);
    }
    if w >= 750.0 {
        panel(Rect::new(w - 181.0, 20.0, 161.0, 34.0), HUD);
        center("F5 SAVE   |   ESC MENU", w - 100.0, 42.0, 15, PALE);
    }

    let size = (w / 12.0).clamp(33.0, 53.0);
    let gap = 5.0;
    let total = HOTBAR.len() as f32 * (size + gap) - gap;
    let start = (w - total) * 0.5;
    let top = h - size - 31.0;
    for (i, block) in HOTBAR.iter().enumerate() {
        let sx = start + i as f32 * (size + gap);
        panel(Rect::new(sx, top, size, size), HUD);
        if state.slot == i {
            draw_rectangle_lines(sx - 1.0, top - 1.0, size + 2.0, size + 2.0, 2.0, MINT);
            draw_rectangle(sx + size - 11.0, top, 11.0, 3.0, AMBER);
        }
        let tex = (size * 0.51).floor();
        state.land.icon(*block, sx + (size - tex) * 0.56, top + (size - tex) * 0.54, tex, WHITE);
        label(&format!("{}", i + 1), sx + 4.0, top + 13.0, 14.0, if state.slot == i { MINT } else { PALE });
    }
    let item = HOTBAR[state.slot].name();
    let wide = measure_text(item, None, 18, 1.0).width + 22.0;
    draw_rectangle(x - wide * 0.5, top - 33.0, wide, 24.0, HUD);
    center(item, x, top - 16.0, 18, PAPER);
    if let Some(name) = state.target_name {
        let wide = measure_text(name, None, 14, 1.0).width + 14.0;
        draw_rectangle(x - wide * 0.5, y + 16.0, wide, 18.0, HUD);
        center(name, x, y + 28.0, 14, PAPER);
    }
    if let Some(text) = state.hint {
        let wide = measure_text(text, None, 17, 1.0).width + 24.0;
        panel(Rect::new(x - wide * 0.5, top - 67.0, wide, 28.0), HUD);
        center(text, x, top - 48.0, 17, AMBER);
    }
}

use crate::world::{chunk_id, dirty_chunks, sample, Block, World, CHUNK, CHUNKS, HEIGHT, WIDTH};
use macroquad::prelude::*;

pub const HAZE: Color = Color::new(0.69, 0.86, 0.83, 1.0);
pub const BLUE: Color = Color::new(0.26, 0.62, 0.78, 1.0);
const TILE: u16 = 16;
const TILE_COUNT: u16 = 13;
const MAX_FACES: usize = 760;
const FACE_LIT: [f32; 6] = [0.83, 0.72, 1.0, 0.59, 0.77, 0.90];
const DIRS: [[i32; 3]; 6] = [[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
const CORNERS: [[[i32; 3]; 4]; 6] = [
    [[1,0,1], [1,0,0], [1,1,0], [1,1,1]],
    [[0,0,0], [0,0,1], [0,1,1], [0,1,0]],
    [[0,1,1], [1,1,1], [1,1,0], [0,1,0]],
    [[0,0,0], [1,0,0], [1,0,1], [0,0,1]],
    [[0,0,1], [1,0,1], [1,1,1], [0,1,1]],
    [[1,0,0], [0,0,0], [0,1,0], [1,1,0]],
];

fn tile(block: Block, face: usize) -> u16 {
    match block {
        Block::Meadow => match face { 2 => 0, 3 => 2, _ => 1 },
        Block::Loam => 2,
        Block::Slate => 3,
        Block::AmberSand => 4,
        Block::Cedar => if face == 2 || face == 3 { 6 } else { 5 },
        Block::Needles => 7,
        Block::Opalstone => 8,
        Block::Springs => 9,
        Block::Foundation => 10,
        Block::Snow => if face == 2 { 11 } else if face == 3 { 3 } else { 12 },
        Block::Air => 10,
    }
}

fn shade(rgb: [i32; 3], n: i32) -> Color {
    let c = |x: i32| (x + n).clamp(0, 255) as u8;
    color_u8!(c(rgb[0]), c(rgb[1]), c(rgb[2]), 255)
}

fn pixel(id: u16, x: i32, y: i32) -> Color {
    let r = sample(0xcba91723, x, id as i32, y);
    let dot = (r % 29) as i32;
    let grit = ((r >> 8) % 17) as i32 - 8;
    let cluster = (sample(0xae5573, x / 2, 0, y / 2) % 13) as i32 - 6;
    match id {
        0 => {
            let hues = [[75, 141, 91], [88, 154, 95], [104, 168, 102], [127, 175, 103]];
            shade(hues[(dot as usize / 8).min(3)], grit + cluster)
        }
        1 => {
            let edge = 2 + (sample(763, x, 0, 0) % 4) as i32;
            if y < edge {
                shade(if y == edge - 1 { [60, 120, 71] } else { [88, 152, 84] }, grit)
            } else {
                shade(if dot < 4 { [155, 112, 78] } else { [125, 86, 59] }, grit + cluster)
            }
        }
        2 => shade(if dot < 5 { [156, 108, 76] } else { [127, 87, 67] }, grit * 2 + cluster),
        3 | 8 | 12 => {
            let ridge = (y + ((x + 1) / 4)) % 6;
            let shale = if ridge == 0 { [108, 135, 142] } else if ridge == 1 { [82, 103, 113] } else { [111, 130, 139] };
            let shard = (x - 5).abs() * 2 + (y - 11).abs() <= 5
                || (x - 11).abs() + (y - 4).abs() * 2 <= 5 || (x == 13 && y == 13);
            if id == 8 && shard {
                shade(if dot > 18 { [154, 238, 210] } else { [54, 199, 183] }, grit * 2)
            } else if id == 12 && y <= 2 + (x % 5 == 0) as i32 {
                shade([193, 224, 222], grit)
            } else {
                shade(shale, grit + cluster)
            }
        }
        4 => {
            let ripple = (y + x / 5) % 5;
            shade(if ripple == 0 { [225, 188, 130] } else { [217, 171, 109] }, grit + cluster / 2)
        }
        5 => {
            let bark = (x + ((y / 5) + x / 4) % 3) % 4;
            shade(match bark { 0 => [104, 66, 52], 1 => [144, 91, 61], _ => [173, 113, 70] }, grit + cluster)
        }
        6 => {
            let a = x * 2 - 15;
            let b = y * 2 - 15;
            let ring = ((a * a + b * b) as f32).sqrt() as i32;
            shade(if ring > 14 { [111, 73, 52] } else if ring % 4 == 2 { [163, 109, 65] } else { [198, 139, 86] }, grit)
        }
        7 => {
            let twig = y % 5 == (x / 3) % 5;
            shade(if twig { [80, 146, 97] } else if dot < 14 { [43, 107, 81] } else { [58, 124, 81] }, grit + cluster)
        }
        9 => {
            let streak = (y + 3 - x / 7) % 5 == 0 && x % 9 < 6;
            shade(if streak { [72, 172, 190] } else { [47, 133, 166] }, grit / 2 + cluster)
        }
        10 => shade(if dot < 11 { [49, 65, 75] } else { [62, 78, 89] }, grit + cluster),
        _ => shade(if dot < 5 { [182, 222, 222] } else { [213, 237, 228] }, grit),
    }
}

pub fn atlas_image() -> Image {
    let mut image = Image::gen_image_color(TILE * TILE_COUNT, TILE, BLACK);
    for id in 0..TILE_COUNT {
        for y in 0..TILE {
            for x in 0..TILE {
                image.set_pixel((id * TILE + x).into(), y.into(), pixel(id, x as i32, y as i32));
            }
        }
    }
    image
}

fn raw(n: [i32; 3]) -> IVec3 { ivec3(n[0], n[1], n[2]) }

fn face_shown(block: Block, other: Block) -> bool {
    if block == Block::Springs { other == Block::Air } else { !other.solid() }
}

fn light(world: &World, cell: IVec3, normal: IVec3, corner: IVec3) -> f32 {
    let mut u = IVec3::ZERO;
    let mut v = IVec3::ZERO;
    let mut found = false;
    for axis in 0..3 {
        if normal[axis] != 0 { continue; }
        let sign = corner[axis] * 2 - 1;
        if found { v[axis] = sign; } else { u[axis] = sign; found = true; }
    }
    let base = cell + normal;
    let a = world.at(base + u).solid();
    let b = world.at(base + v).solid();
    let c = world.at(base + u + v).solid();
    if a && b { 0.61 } else { 1.0 - 0.105 * (a as u8 + b as u8 + c as u8) as f32 }
}

fn append_face(mesh: &mut Mesh, world: &World, cell: IVec3, face: usize, block: Block) {
    let base = mesh.vertices.len() as u16;
    let tile = tile(block, face) as f32;
    let stride = TILE as f32;
    let (u0, u1) = ((tile * stride + 0.02) / (stride * TILE_COUNT as f32),
                    ((tile + 1.0) * stride - 0.02) / (stride * TILE_COUNT as f32));
    let uv = [vec2(u0, 1.0), vec2(u1, 1.0), vec2(u1, 0.0), vec2(u0, 0.0)];
    let base_brightness = FACE_LIT[face] * (0.90 + (sample(world.seed, cell.x, cell.y, cell.z) % 11) as f32 / 100.0);
    let mut ao = [1.0; 4];
    for i in 0..4 {
        let local = raw(CORNERS[face][i]);
        ao[i] = if block == Block::Springs { 1.0 } else { light(world, cell, raw(DIRS[face]), local) };
        let f = if block == Block::Opalstone { (base_brightness * ao[i] + 0.12).min(1.0) } else { base_brightness * ao[i] };
        let p = (cell + local).as_vec3();
        mesh.vertices.push(Vertex::new2(p, uv[i], Color::new(f, f, (f * 1.018).min(1.0), 1.0)));
    }
    let idx = if ao[0] + ao[2] > ao[1] + ao[3] { [0,1,3,1,2,3] } else { [0,1,2,0,2,3] };
    mesh.indices.extend(idx.map(|i| base + i));
}

fn chunk_meshes(world: &World, cx: i32, cz: i32, atlas: Option<&Texture2D>) -> Vec<Mesh> {
    let create = || Mesh { vertices: Vec::new(), indices: Vec::new(), texture: atlas.cloned() };
    let mut result = Vec::new();
    let mut mesh = create();
    for y in 0..HEIGHT {
        for z in cz * CHUNK..((cz + 1) * CHUNK).min(WIDTH) {
            for x in cx * CHUNK..((cx + 1) * CHUNK).min(WIDTH) {
                let cell = ivec3(x, y, z);
                let block = world.at(cell);
                if block == Block::Air { continue; }
                for (face, dir) in DIRS.iter().enumerate() {
                    if !(y == 0 && face == 3) && face_shown(block, world.at(cell + raw(*dir))) {
                        if mesh.indices.len() >= MAX_FACES * 6 {
                            result.push(std::mem::replace(&mut mesh, create()));
                        }
                        append_face(&mut mesh, world, cell, face, block);
                    }
                }
            }
        }
    }
    if !mesh.indices.is_empty() { result.push(mesh); }
    result
}

pub struct Landscape {
    atlas: Texture2D,
    meshes: Vec<Vec<Mesh>>,
    fog: Option<Material>,
}

impl Landscape {
    pub fn new(world: &World) -> Self {
        let atlas = Texture2D::from_image(&atlas_image());
        atlas.set_filter(FilterMode::Nearest);
        let mut meshes = Vec::new();
        for z in 0..CHUNKS {
            for x in 0..CHUNKS {
                meshes.push(chunk_meshes(world, x, z, Some(&atlas)));
            }
        }
        let fog = load_material(
            ShaderSource::Glsl { vertex: TERRAIN_VS, fragment: TERRAIN_FS },
            MaterialParams {
                pipeline_params: PipelineParams { depth_write: true, depth_test: Comparison::LessOrEqual, ..Default::default() },
                uniforms: vec![
                    UniformDesc::new("Eye", UniformType::Float3),
                    UniformDesc::new("Fog", UniformType::Float3),
                ],
                ..Default::default()
            },
        ).map_err(|error| eprintln!("optional shader not available: {error}")).ok();
        Self { atlas, meshes, fog }
    }

    pub fn rebuild_at(&mut self, world: &World, cell: IVec3) {
        for id in dirty_chunks(cell) {
            let x = id as i32 % CHUNKS;
            let z = id as i32 / CHUNKS;
            self.meshes[id] = chunk_meshes(world, x, z, Some(&self.atlas));
        }
    }

    pub fn draw(&self, eye: Vec3, look: Vec3, haze: Color) {
        if let Some(material) = &self.fog {
            material.set_uniform("Eye", eye);
            material.set_uniform("Fog", vec3(haze.r, haze.g, haze.b));
            gl_use_material(material);
        }
        for z in 0..CHUNKS {
            for x in 0..CHUNKS {
                let center = vec3((x * CHUNK + CHUNK / 2) as f32, eye.y, (z * CHUNK + CHUNK / 2) as f32);
                let d = center - eye;
                // Keep chunks intersecting the camera plane, even if their center is behind it.
                if d.length_squared() <= 105.0_f32.powi(2) && d.dot(look) > -19.0 {
                    for mesh in &self.meshes[chunk_id(x, z)] {
                        draw_mesh(mesh);
                    }
                }
            }
        }
        gl_use_default_material();
    }

    pub fn icon(&self, block: Block, x: f32, y: f32, size: f32, tint: Color) {
        draw_texture_ex(&self.atlas, x, y, tint, DrawTextureParams {
            dest_size: Some(Vec2::splat(size)),
            source: Some(Rect::new((tile(block, 2) * TILE) as f32, 0.0, TILE as f32, TILE as f32)),
            ..Default::default()
        });
    }
}

pub fn sky(pitch: f32, haze: Color, blue: Color) {
    let w = screen_width();
    let h = screen_height();
    let slices = 42;
    for i in 0..slices {
        let y = h * i as f32 / slices as f32;
        let elevation = (0.9 * (0.5 - y / h) + pitch).clamp(0.0, 0.8);
        let t = (elevation * 2.45).clamp(0.0, 1.0).sqrt();
        let col = Color::new(
            haze.r + (blue.r - haze.r) * t,
            haze.g + (blue.g - haze.g) * t,
            haze.b + (blue.b - haze.b) * t, 1.0,
        );
        draw_rectangle(0.0, y, w, h / slices as f32 + 1.0, col);
    }
}

pub fn clouds(time: f32) {
    for i in 0..12 {
        let n = sample(5634, i, 0, i * 7);
        let x = ((n % 132) as f32 + time * (0.8 + (i % 3) as f32 * 0.08)).rem_euclid(160.0) - 25.0;
        let z = ((n >> 9) % 133) as f32 - 12.0;
        let y = 42.0 + ((n >> 20) % 9) as f32;
        let p = vec3(x, y, z);
        let s = 5.0 + ((n >> 24) % 7) as f32;
        draw_cube(p, vec3(2.0 * s, 0.9, s * 0.64), None, color_u8!(215, 235, 230, 255));
        draw_cube(p + vec3(0.4 * s, 0.46, 0.82), vec3(s * 1.12, 0.68, s * 0.56), None, color_u8!(229, 241, 232, 255));
    }
}

const TERRAIN_VS: &str = r#"#version 100
precision highp float;
attribute vec3 position;
attribute vec2 texcoord;
attribute vec4 color0;
uniform mat4 Model;
uniform mat4 Projection;
varying vec3 worldPos;
varying vec2 uv;
varying vec4 tint;
void main() {
    vec4 world = Model * vec4(position,1.0);
    gl_Position = Projection * world;
    worldPos = world.xyz;
    uv = texcoord;
    tint = color0 / 255.0;
}
"#;

const TERRAIN_FS: &str = r#"#version 100
precision highp float;
uniform sampler2D Texture;
uniform vec3 Eye;
uniform vec3 Fog;
varying vec3 worldPos;
varying vec2 uv;
varying vec4 tint;
void main() {
    vec3 surface = texture2D(Texture, uv).rgb * tint.rgb;
    float fog = smoothstep(25.0, 89.0, length(Eye - worldPos));
    gl_FragColor = vec4(mix(surface, Fog, 0.88 * fog), 1.0);
}
"#;

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn mesher_omits_shared_faces_and_paginate_batches() {
        let mut w = World::empty(919);
        w.edit(ivec3(4, 4, 4), Block::Slate);
        w.edit(ivec3(5, 4, 4), Block::Slate);
        let m = chunk_meshes(&w, 0, 0, None);
        assert_eq!(m[0].indices.len(), 10 * 6);
        for z in 0..CHUNK {
            for y in 0..HEIGHT {
                for x in 0..CHUNK {
                    if (y + x + z) % 2 == 0 {
                        w.edit(ivec3(x, y, z), Block::Slate);
                    }
                }
            }
        }
        let m = chunk_meshes(&w, 0, 0, None);
        assert!(m.len() > 2);
        for piece in m {
            assert!(piece.indices.len() < 5000 && piece.vertices.len() < 10_000);
            assert!(piece.indices.iter().all(|i| (*i as usize) < piece.vertices.len()));
        }
    }

    #[test]
    fn atlas_is_opaque_and_original_tiles_have_variation() {
        let image = atlas_image();
        assert_eq!(image.bytes.len(), 4 * (TILE * TILE * TILE_COUNT) as usize);
        assert!(image.bytes.chunks_exact(4).all(|p| p[3] == 255));
        for id in 0..TILE_COUNT {
            let a = pixel(id, 0, 0);
            assert!((1..16).any(|x| pixel(id, x, x) != a));
        }
    }
}

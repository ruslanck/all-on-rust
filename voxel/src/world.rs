use macroquad::prelude::{ivec3, vec3, IVec3, Vec3};
pub const WIDTH: i32 = 112;
pub const HEIGHT: i32 = 48;
pub const CHUNK: i32 = 16;
pub const CHUNKS: i32 = WIDTH / CHUNK;
pub const VOLUME: usize = (WIDTH * HEIGHT * WIDTH) as usize;
pub const DEFAULT_SEED: u64 = 0x7d73_6e2b_51ae_3a09;
const LAKE: i32 = 13;
const START_X: i32 = 53;
const START_Z: i32 = 54;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[repr(u8)]
pub enum Block {
    Air = 0,
    Meadow,
    Loam,
    Slate,
    AmberSand,
    Cedar,
    Needles,
    Opalstone,
    Springs,
    Foundation,
    Snow,
}

impl Block {
    pub fn from_id(id: u8) -> Option<Self> {
        Some(match id {
            0 => Self::Air,
            1 => Self::Meadow,
            2 => Self::Loam,
            3 => Self::Slate,
            4 => Self::AmberSand,
            5 => Self::Cedar,
            6 => Self::Needles,
            7 => Self::Opalstone,
            8 => Self::Springs,
            9 => Self::Foundation,
            10 => Self::Snow,
            _ => return None,
        })
    }

    pub fn solid(self) -> bool {
        !matches!(self, Self::Air | Self::Springs)
    }

    pub fn name(self) -> &'static str {
        match self {
            Self::Air => "Air",
            Self::Meadow => "Meadow",
            Self::Loam => "Loam",
            Self::Slate => "Slate",
            Self::AmberSand => "Amber Sand",
            Self::Cedar => "Cedar",
            Self::Needles => "Pine Needles",
            Self::Opalstone => "Opalstone",
            Self::Springs => "Spring Water",
            Self::Foundation => "Foundation",
            Self::Snow => "Snow",
        }
    }
}

pub const HOTBAR: [Block; 7] = [
    Block::Meadow,
    Block::Loam,
    Block::Slate,
    Block::AmberSand,
    Block::Cedar,
    Block::Needles,
    Block::Opalstone,
];

pub struct World {
    pub seed: u64,
    pub revision: u64,
    blocks: Vec<Block>,
}

pub fn hash(mut v: u64) -> u64 {
    v ^= v >> 30;
    v = v.wrapping_mul(0xbf58_476d_1ce4_e5b9);
    v ^= v >> 27;
    v = v.wrapping_mul(0x94d0_49bb_1331_11eb);
    v ^ (v >> 31)
}

pub fn sample(seed: u64, x: i32, y: i32, z: i32) -> u64 {
    hash(seed
        ^ (x as u64).wrapping_mul(0x9e37_79b9_7f4a_7c15)
        ^ (y as u64).wrapping_mul(0x8c67_a4dd_37ad_9f53)
        ^ (z as u64).wrapping_mul(0xc2b2_ae3d_27d4_eb4f))
}

fn unit(seed: u64, x: i32, z: i32) -> f32 {
    (sample(seed, x, 0, z) >> 40) as f32 / 16_777_215.0
}

fn curve(t: f32) -> f32 {
    t * t * (3.0 - 2.0 * t)
}

fn noise(seed: u64, x: f32, z: f32) -> f32 {
    let a = x.floor() as i32;
    let b = z.floor() as i32;
    let (u, v) = (curve(x - a as f32), curve(z - b as f32));
    let n0 = unit(seed, a, b);
    let n1 = unit(seed, a, b + 1);
    let row_a = n0 + u * (unit(seed, a + 1, b) - n0);
    let row_b = n1 + u * (unit(seed, a + 1, b + 1) - n1);
    row_a + v * (row_b - row_a)
}

fn lobe(x: f32, z: f32, center_x: f32, center_z: f32, rx: f32, rz: f32) -> f32 {
    let dx = (x - center_x) / rx;
    let dz = (z - center_z) / rz;
    (1.0 - dx * dx - dz * dz).max(0.0)
}

fn terrain(seed: u64, x: i32, z: i32) -> i32 {
    let (xx, zz) = (x as f32, z as f32);
    let base = 17.0
        + (noise(seed ^ 910, xx / 28.0, zz / 28.0) - 0.5) * 9.0
        + (noise(seed ^ 51, xx / 12.0, zz / 12.0) - 0.5) * 3.8
        + (noise(seed ^ 43, xx / 5.5, zz / 5.5) - 0.5) * 1.6;
    let hills = lobe(xx, zz, 18.0, 77.0, 31.0, 34.0).powi(2) * 15.0
        + lobe(xx, zz, 88.0, 96.0, 30.0, 26.0).powi(2) * 20.0
        + lobe(xx, zz, 33.0, 26.0, 41.0, 31.0).powi(2) * 11.0
        + lobe(xx, zz, 80.0, 22.0, 27.0, 25.0).powi(2) * 12.0;
    let basin = lobe(xx, zz, 66.0, 79.0, 23.0, 19.0) * 11.5;
    let value = (base + hills - basin).clamp(7.0, 38.0);
    // Keep a small, level campsite clear regardless of seed.
    let safe = curve(((xx - START_X as f32).hypot(zz - START_Z as f32) / 8.0).clamp(0.0, 1.0));
    (16.0 + safe * (value - 16.0)).round() as i32
}

pub fn seed_text(text: &str) -> u64 {
    text.parse().unwrap_or_else(|_| {
        text.as_bytes().iter().fold(0xcbf2_9ce4_8422_2325, |n, &b| {
            (n ^ b as u64).wrapping_mul(0x0000_0100_0000_01b3)
        })
    })
}

pub fn chunk_id(x: i32, z: i32) -> usize {
    (x + CHUNKS * z) as usize
}

pub fn dirty_chunks(cell: IVec3) -> Vec<usize> {
    let mut ids = Vec::with_capacity(4);
    for z in [(cell.z - 1).max(0) / CHUNK, (cell.z + 1).min(WIDTH - 1) / CHUNK] {
        for x in [(cell.x - 1).max(0) / CHUNK, (cell.x + 1).min(WIDTH - 1) / CHUNK] {
            let id = chunk_id(x, z);
            if !ids.contains(&id) {
                ids.push(id);
            }
        }
    }
    ids
}

impl World {
    pub fn empty(seed: u64) -> Self {
        Self { seed, revision: 0, blocks: vec![Block::Air; VOLUME] }
    }

    pub fn generate(seed: u64) -> Self {
        let mut world = Self::empty(seed);
        let mut heights = vec![0; (WIDTH * WIDTH) as usize];
        for z in 0..WIDTH {
            for x in 0..WIDTH {
                let top = terrain(seed, x, z);
                heights[(z * WIDTH + x) as usize] = top;
                let cliff = (terrain(seed, x + 1, z) - top).abs() >= 3
                    || (terrain(seed, x, z + 1) - top).abs() >= 3;
                for y in 0..=top.max(LAKE) {
                    let block = if y == 0 {
                        Block::Foundation
                    } else if y > top {
                        Block::Springs
                    } else if top <= LAKE + 1 && y >= top - 2 {
                        Block::AmberSand
                    } else if y == top && top >= 33 {
                        Block::Snow
                    } else if y == top && !cliff && top < 29 {
                        Block::Meadow
                    } else if y >= top - 3 && !cliff && top < 29 {
                        Block::Loam
                    } else if y > 3 && y < top - 1 && sample(seed ^ 77, x, y, z) % 103 == 7 {
                        Block::Opalstone
                    } else {
                        Block::Slate
                    };
                    world.fill(ivec3(x, y, z), block);
                }
            }
        }

        for gz in (4..WIDTH - 7).step_by(5) {
            for gx in (4..WIDTH - 7).step_by(5) {
                let roll = sample(seed ^ 2204, gx, 4, gz);
                let x = gx + (roll % 4) as i32;
                let z = gz + ((roll >> 6) % 4) as i32;
                let top = heights[(z * WIDTH + x) as usize];
                let around_start = (x - START_X).pow(2) + (z - START_Z).pow(2) < 70;
                let grove = noise(seed ^ 691, x as f32 / 20.0, z as f32 / 20.0);
                if around_start
                    || !(LAKE + 2..=29).contains(&top)
                    || world.at(ivec3(x, top, z)) != Block::Meadow
                    || ((roll >> 19) & 255) as f32 > 44.0 + 112.0 * grove
                {
                    continue;
                }
                let base_y = top + 1;
                let height = 4 + ((roll >> 12) % 3) as i32;
                for y in base_y..base_y + height {
                    world.fill(ivec3(x, y, z), Block::Cedar);
                }
                for level in height.saturating_sub(3)..=height {
                    let radius: i32 = match height - level {
                        3 => 2,
                        2 => if roll & 1 == 0 { 1 } else { 2 },
                        1 => 1,
                        _ => 0,
                    };
                    let y = base_y + level;
                    for dz in -radius..=radius {
                        for dx in -radius..=radius {
                            if radius > 1 && dx.abs() == radius && dz.abs() == radius {
                                continue;
                            }
                            if radius == 1 && dx != 0 && dz != 0
                                && sample(roll, dx, y, dz) & 1 == 0
                            {
                                continue;
                            }
                            let cell = ivec3(x + dx, y, z + dz);
                            if world.at(cell) == Block::Air {
                                world.fill(cell, Block::Needles);
                            }
                        }
                    }
                }
            }
        }
        world
    }

    fn index(cell: IVec3) -> Option<usize> {
        if Self::contains(cell) {
            Some((cell.x + WIDTH * (cell.z + WIDTH * cell.y)) as usize)
        } else {
            None
        }
    }

    pub fn contains(cell: IVec3) -> bool {
        (0..WIDTH).contains(&cell.x) && (0..WIDTH).contains(&cell.z)
            && (0..HEIGHT).contains(&cell.y)
    }

    pub fn at(&self, cell: IVec3) -> Block {
        Self::index(cell).map(|p| self.blocks[p]).unwrap_or(Block::Air)
    }

    fn fill(&mut self, cell: IVec3, block: Block) {
        if let Some(i) = Self::index(cell) {
            self.blocks[i] = block;
        }
    }

    pub fn edit(&mut self, cell: IVec3, block: Block) -> bool {
        if !(1..HEIGHT).contains(&cell.y) || !Self::contains(cell) || self.at(cell) == block {
            return false;
        }
        self.fill(cell, block);
        self.revision = self.revision.wrapping_add(1);
        true
    }

    pub fn bytes(&self) -> impl Iterator<Item = u8> + '_ {
        self.blocks.iter().map(|b| *b as u8)
    }

    pub fn from_bytes(seed: u64, raw: &[u8]) -> Option<World> {
        if raw.len() != VOLUME {
            return None;
        }
        let blocks: Vec<_> = raw.iter().map(|&b| Block::from_id(b)).collect::<Option<_>>()?;
        if blocks[..(WIDTH * WIDTH) as usize].iter().any(|b| *b != Block::Foundation) {
            return None;
        }
        Some(Self { seed, revision: 0, blocks })
    }

    pub fn spawn(&self) -> Vec3 {
        for (x, z) in [(START_X, START_Z), (START_X - 4, START_Z), (START_X + 4, START_Z)] {
            if let Some(y) = (1..HEIGHT).rev().find(|&y| self.at(ivec3(x, y, z)).solid()) {
                return vec3(x as f32 + 0.5, y as f32 + 1.025, z as f32 + 0.5);
            }
        }
        vec3(START_X as f32 + 0.5, 2.0, START_Z as f32 + 0.5)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Hit {
    pub block: IVec3,
    pub against: IVec3,
}

pub fn raycast(world: &World, eye: Vec3, look: Vec3, reach: f32) -> Option<Hit> {
    if !eye.is_finite() || !look.is_finite() || !reach.is_finite() || reach < 0.0
        || look.length_squared() < 1e-8
    {
        return None;
    }
    let look = look.normalize();
    let mut cell = eye.floor().as_ivec3();
    let mut last = cell;
    let mut step = IVec3::ZERO;
    let mut next = Vec3::splat(f32::INFINITY);
    let mut interval = Vec3::splat(f32::INFINITY);
    for i in 0..3 {
        let d = look[i];
        if d.abs() > 0.000001 {
            step[i] = if d > 0.0 { 1 } else { -1 };
            let edge = (cell[i] + i32::from(d > 0.0)) as f32;
            next[i] = (edge - eye[i]) / d;
            interval[i] = 1.0 / d.abs();
        }
    }
    let mut t = 0.0;
    // The limit is a second safeguard for non-game callers with a huge reach.
    for _ in 0..4096 {
        if t > reach { break; }
        if world.at(cell).solid() {
            return Some(Hit { block: cell, against: last });
        }
        last = cell;
        let axis = if next.x <= next.y && next.x <= next.z {
            0
        } else if next.y <= next.z {
            1
        } else {
            2
        };
        t = next[axis];
        cell[axis] += step[axis];
        next[axis] += interval[axis];
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn generator_is_seeded_and_has_original_materials() {
        let w = World::generate(DEFAULT_SEED);
        assert!(w.bytes().eq(World::generate(DEFAULT_SEED).bytes()));
        assert!(w.bytes().ne(World::generate(34).bytes()));
        for b in [Block::Meadow, Block::Slate, Block::Springs, Block::Cedar, Block::Opalstone] {
            assert!(w.bytes().any(|x| x == b as u8), "{:?}", b);
        }
        let foot = w.spawn().floor().as_ivec3();
        assert_eq!(w.at(foot), Block::Air);
        assert!(w.at(foot - IVec3::Y).solid());
        assert_eq!(w.at(foot + IVec3::Y), Block::Air);
    }

    #[test]
    fn dirty_chunks_include_diagonal_ao_neighbors() {
        assert_eq!(dirty_chunks(ivec3(15, 5, 16)), vec![0, 1, 7, 8]);
        assert_eq!(dirty_chunks(ivec3(0, 1, 0)), vec![0]);
    }

    #[test]
    fn dda_hits_near_face_and_skips_water() {
        let mut w = World::empty(1);
        w.edit(ivec3(4, 3, 5), Block::Springs);
        w.edit(ivec3(4, 3, 7), Block::Slate);
        let eye = vec3(4.5, 3.5, 3.5);
        let hit = raycast(&w, eye, Vec3::Z, 5.0).unwrap();
        assert_eq!(hit.block, ivec3(4, 3, 7));
        assert_eq!(hit.against, ivec3(4, 3, 6));
        assert_eq!(raycast(&w, eye, Vec3::Z, 2.0), None);
        let hit = raycast(&w, vec3(4.5, 3.5, 9.0), -Vec3::Z, 4.0).unwrap();
        assert_eq!(hit.against, ivec3(4, 3, 8));
    }

    #[test]
    fn edit_refuses_world_boundary_and_foundation() {
        let mut w = World::generate(77);
        assert!(!w.edit(ivec3(1, 0, 1), Block::Air));
        assert!(!w.edit(ivec3(WIDTH, 4, 5), Block::Cedar));
        assert!(w.edit(ivec3(1, 40, 1), Block::Cedar));
        assert!(!w.edit(ivec3(1, 40, 1), Block::Cedar));
        assert_eq!(w.revision, 1);
    }
}

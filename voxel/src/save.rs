use crate::player::Pose;
use crate::world::{World, HEIGHT, HOTBAR, VOLUME, WIDTH};
use macroquad::prelude::vec3;
use std::fs::{File, OpenOptions};
use std::io::{self, Read, Write};
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

const MAGIC: &[u8; 8] = b"VTRAIL01";
const HEADER: usize = MAGIC.len() + 8 + 4 * 5 + 1;
const SIZE: usize = HEADER + VOLUME + 8;

struct Digest(u64);
impl Digest {
    fn new() -> Self { Self(0xcbf2_9ce4_8422_2325) }
    fn write(&mut self, bytes: &[u8]) {
        for &b in bytes {
            self.0 = (self.0 ^ b as u64).wrapping_mul(0x0000_0100_0000_01b3);
        }
    }
}

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

pub fn encode(w: &World, pose: Pose, selected: usize) -> Vec<u8> {
    let mut buf = Vec::with_capacity(SIZE);
    buf.extend_from_slice(MAGIC);
    buf.extend_from_slice(&w.seed.to_le_bytes());
    for v in [pose.feet.x, pose.feet.y, pose.feet.z, pose.yaw, pose.pitch] {
        buf.extend_from_slice(&v.to_le_bytes());
    }
    buf.push(selected.min(HOTBAR.len() - 1) as u8);
    buf.extend(w.bytes());
    let mut digest = Digest::new();
    digest.write(&buf);
    buf.extend_from_slice(&digest.0.to_le_bytes());
    buf
}

pub fn decode(bytes: &[u8]) -> io::Result<(World, Pose, usize)> {
    if bytes.len() != SIZE || &bytes[..MAGIC.len()] != MAGIC {
        return Err(invalid("wrong Voxel Trail save version or file length"));
    }
    let mut digest = Digest::new();
    digest.write(&bytes[..SIZE - 8]);
    if digest.0.to_le_bytes() != bytes[SIZE - 8..] {
        return Err(invalid("world file is damaged (checksum failed)"));
    }
    let seed = u64::from_le_bytes(bytes[8..16].try_into().unwrap());
    let get = |offset| f32::from_le_bytes(bytes[offset..offset+4].try_into().unwrap());
    let pose = Pose { feet: vec3(get(16), get(20), get(24)), yaw: get(28), pitch: get(32) };
    let slot = bytes[36] as usize;
    if !pose.feet.is_finite() || !pose.yaw.is_finite()
        || !(0.0..=std::f32::consts::TAU).contains(&pose.yaw)
        || !(-1.52..=1.52).contains(&pose.pitch)
        || !(0.0..=WIDTH as f32).contains(&pose.feet.x)
        || !(0.0..=WIDTH as f32).contains(&pose.feet.z)
        || !(0.0..=HEIGHT as f32 + 3.0).contains(&pose.feet.y)
        || slot >= HOTBAR.len()
    {
        return Err(invalid("player state in save file is out of bounds"));
    }
    let w = World::from_bytes(seed, &bytes[HEADER..SIZE - 8])
        .ok_or_else(|| invalid("invalid blocks or foundation in saved world"))?;
    Ok((w, pose, slot))
}

pub fn load(path: &Path) -> io::Result<(World, Pose, usize)> {
    let mut buf = Vec::with_capacity(SIZE);
    File::open(path)?.take(SIZE as u64 + 1).read_to_end(&mut buf)?;
    decode(&buf)
}

pub fn store(path: &Path, w: &World, pose: Pose, selected: usize) -> io::Result<()> {
    let name = path.file_name().ok_or_else(|| invalid("world path must name a file"))?;
    let mut temp = name.to_os_string();
    let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
    temp.push(format!(".{}.{nonce}.tmp", std::process::id()));
    let temp_path = path.with_file_name(temp);
    let mut f = OpenOptions::new().create_new(true).write(true).open(&temp_path)?;
    let result = f.write_all(&encode(w, pose, selected)).and_then(|_| f.sync_all());
    drop(f);
    let result = result.and_then(|_| std::fs::rename(&temp_path, path));
    if result.is_err() { let _ = std::fs::remove_file(&temp_path); }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{player::Player, world::Block};
    use macroquad::prelude::ivec3;

    #[test]
    fn codec_roundtrips_edits_and_rejects_bad_data() {
        let mut w = World::generate(613);
        let p = Player::spawn(&w).pose;
        let change = ivec3(54, 22, 54);
        assert!(w.edit(change, Block::Cedar));
        let mut buf = encode(&w, p, 4);
        let (decoded, dp, slot) = decode(&buf).unwrap();
        assert_eq!(decoded.seed, 613);
        assert_eq!(decoded.at(change), Block::Cedar);
        assert!(w.bytes().eq(decoded.bytes()));
        assert_eq!(dp.feet, p.feet);
        assert_eq!(slot, 4);
        buf[100] ^= 0x80;
        assert!(decode(&buf).is_err());
        assert!(decode(&buf[..buf.len()-1]).is_err());
    }

    #[test]
    fn file_is_created_and_replaced_without_leftover_staging_files() {
        let path = std::env::temp_dir().join(format!(
            "voxel-trail-test-{}-{}.vt", std::process::id(),
            SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()
        ));
        let mut w = World::generate(5);
        let p = Player::spawn(&w).pose;
        store(&path, &w, p, 1).unwrap();
        let change = ivec3(50, 23, 51);
        assert!(w.edit(change, Block::Opalstone));
        store(&path, &w, p, 2).unwrap();
        let (decoded, _, slot) = load(&path).unwrap();
        std::fs::remove_file(&path).unwrap();
        assert_eq!(decoded.at(change), Block::Opalstone);
        assert_eq!(slot, 2);
    }
}

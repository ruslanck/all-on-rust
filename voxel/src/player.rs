use crate::world::{Block, World, WIDTH};
use macroquad::prelude::{ivec3, vec2, vec3, IVec3, Vec2, Vec3};

const HALF: f32 = 0.30;
const BODY: f32 = 1.77;
const EYE: f32 = 1.62;
const G: f32 = 23.0;
const WALK: f32 = 4.65;
const RUN: f32 = 7.3;

#[derive(Clone, Copy, Debug)]
pub struct Pose {
    pub feet: Vec3,
    pub yaw: f32,
    pub pitch: f32,
}

pub struct Player {
    pub pose: Pose,
    pub grounded: bool,
    horizontal: Vec2,
    vertical: f32,
}

#[derive(Default)]
pub struct Input {
    pub strafe: f32,
    pub forward: f32,
    pub jump: bool,
    pub swim_up: bool,
    pub sprint: bool,
}

impl Player {
    pub fn spawn(world: &World) -> Self {
        Self::from_pose(Pose { feet: world.spawn(), yaw: 0.23, pitch: -0.035 })
    }

    pub fn from_pose(pose: Pose) -> Self {
        Self { pose, grounded: false, horizontal: Vec2::ZERO, vertical: 0.0 }
    }

    pub fn eye(&self) -> Vec3 {
        self.pose.feet + Vec3::Y * EYE
    }

    pub fn look(&self) -> Vec3 {
        let c = self.pose.pitch.cos();
        vec3(self.pose.yaw.sin() * c, self.pose.pitch.sin(), self.pose.yaw.cos() * c)
    }

    pub fn aim(&mut self, dx: f32, dy: f32) {
        if dx.is_finite() && dy.is_finite() {
            self.pose.yaw = (self.pose.yaw - dx * 0.0025).rem_euclid(std::f32::consts::TAU);
            self.pose.pitch = (self.pose.pitch - dy * 0.0025).clamp(-1.51, 1.51);
        }
    }

    pub fn swimming(&self, world: &World) -> bool {
        world.at((self.pose.feet + Vec3::Y * 0.85).floor().as_ivec3()) == Block::Springs
    }

    pub fn step(&mut self, world: &World, input: &Input, dt: f32) {
        let dt = dt.clamp(0.0, 0.10);
        if !dt.is_finite() || dt <= 0.0 {
            return;
        }
        let wish = vec2(input.strafe, input.forward).clamp_length_max(1.0);
        let (s, c) = self.pose.yaw.sin_cos();
        // +Z is initial forward. The camera's screen-right is -X.
        let plane = vec2(wish.y * s - wish.x * c, wish.y * c + wish.x * s);
        let mut jump = input.jump;
        let steps = (dt * 125.0).ceil() as usize;
        let h = dt / steps as f32;
        for _ in 0..steps {
            let wet = self.swimming(world);
            let max_speed = if wet { 2.45 } else if input.sprint { RUN } else { WALK };
            let goal = plane * max_speed;
            let response = if self.grounded || wet { 17.0 } else { 6.0 };
            self.horizontal = self.horizontal.lerp(goal, (response * h).min(1.0));

            if move_axis(world, &mut self.pose.feet, 0, self.horizontal.x * h) {
                self.horizontal.x = 0.0;
            }
            if move_axis(world, &mut self.pose.feet, 2, self.horizontal.y * h) {
                self.horizontal.y = 0.0;
            }

            if wet {
                let target = if input.swim_up { 4.5 } else { -1.05 };
                self.vertical += (target - self.vertical) * (8.0 * h).min(1.0);
            } else {
                if self.grounded && jump {
                    self.vertical = 7.55;
                    jump = false;
                }
                self.vertical = (self.vertical - G * h).max(-34.0);
            }

            let collided = move_axis(world, &mut self.pose.feet, 1, self.vertical * h);
            self.grounded = collided && self.vertical <= 0.0;
            if collided {
                self.vertical = 0.0;
            }
        }
    }
}

fn bounds(feet: Vec3) -> (Vec3, Vec3) {
    (feet - vec3(HALF, 0.0, HALF), feet + vec3(HALF, BODY, HALF))
}

pub fn overlaps(feet: Vec3, cell: IVec3) -> bool {
    let (a, b) = bounds(feet);
    let cell = cell.as_vec3();
    a.cmplt(cell + Vec3::ONE).all() && b.cmpgt(cell).all()
}

pub fn blocked(world: &World, feet: Vec3) -> bool {
    let (min, max) = bounds(feet);
    if !feet.is_finite()
        || min.x < 0.0 || min.z < 0.0 || max.x > WIDTH as f32 || max.z > WIDTH as f32
        || min.y < 0.0
    {
        return true;
    }
    let a = min.floor().as_ivec3();
    let b = (max - Vec3::splat(1e-5)).floor().as_ivec3();
    for y in a.y..=b.y {
        for z in a.z..=b.z {
            for x in a.x..=b.x {
                if world.at(ivec3(x, y, z)).solid() {
                    return true;
                }
            }
        }
    }
    false
}

fn move_axis(world: &World, feet: &mut Vec3, axis: usize, delta: f32) -> bool {
    if delta == 0.0 {
        return false;
    }
    let mut next = *feet;
    next[axis] += delta;
    if !blocked(world, next) {
        *feet = next;
        return false;
    }
    // Movement is substepped below a block; binary-search the contact so the
    // player can still slide along walls instead of moving back a full step.
    let mut low = 0.0;
    let mut high = 1.0;
    for _ in 0..10 {
        let center = (low + high) * 0.5;
        next[axis] = feet[axis] + delta * center;
        if blocked(world, next) { high = center; } else { low = center; }
    }
    feet[axis] += delta * low;
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    fn arena() -> World {
        let mut w = World::empty(9);
        for x in 3..10 {
            for z in 3..15 {
                w.edit(ivec3(x, 1, z), Block::Slate);
                if z == 8 {
                    w.edit(ivec3(x, 2, z), Block::Slate);
                    w.edit(ivec3(x, 3, z), Block::Slate);
                }
            }
        }
        w
    }
    #[test]
    fn falling_player_lands_and_does_not_cross_a_wall() {
        let w = arena();
        let mut p = Player::from_pose(Pose { feet: vec3(6.5, 6.0, 5.2), yaw: 0.0, pitch: 0.0 });
        for _ in 0..180 {
            p.step(&w, &Input { forward: 1.0, sprint: true, ..Default::default() }, 1.0 / 60.0);
        }
        assert!((p.pose.feet.y - 2.0).abs() < 0.005);
        assert!(p.grounded);
        assert!(p.pose.feet.z < 7.701);
        assert!(!blocked(&w, p.pose.feet));
    }
    #[test]
    fn jump_has_clearance_and_returns_to_ground() {
        let w = arena();
        let mut p = Player::from_pose(Pose { feet: vec3(6.5, 2.0, 5.0), yaw: 0.0, pitch: 0.0 });
        for _ in 0..15 { p.step(&w, &Input::default(), 0.016); }
        p.step(&w, &Input { jump: true, ..Default::default() }, 0.016);
        for _ in 0..18 { p.step(&w, &Input::default(), 0.016); }
        assert!(p.pose.feet.y > 3.05);
        for _ in 0..45 { p.step(&w, &Input::default(), 0.016); }
        assert!(p.grounded);
        assert!((p.pose.feet.y - 2.0).abs() < 0.005);
    }
    #[test]
    fn placement_rejects_cells_intersecting_player() {
        let feet = vec3(5.5, 9.0, 5.5);
        assert!(overlaps(feet, ivec3(5, 9, 5)));
        assert!(overlaps(feet, ivec3(5, 10, 5)));
        assert!(!overlaps(feet, ivec3(5, 8, 5)));
        assert!(!overlaps(feet, ivec3(6, 9, 5)));
    }
}

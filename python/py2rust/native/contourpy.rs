// Independent bounded marching-square contour, symmetric midpoint crossings only.
use super::py_rt::{fail, Pos};
#[derive(Clone, Copy)]
pub struct Lines(Option<[[f64; 2]; 2]>);
impl Lines {
    pub fn midpoint(z: [i64; 4], level_twice: i64, pos: Pos) -> Self {
        if !(-2_000_000..=2_000_000).contains(&level_twice) || z.iter().any(|v| !(-1_000_000..=1_000_000).contains(v)) {
            fail(pos, "contourpy: grid outside bounded subset");
        }
        let delta = z.map(|v| 2 * v - level_twice);
        let distance = delta[0].abs();
        if distance == 0 || delta.iter().any(|v| v.abs() != distance) {
            fail(pos, "contourpy: only strict symmetric midpoint cells are supported");
        }
        // Traverse the square counterclockwise. Enter where the boundary
        // changes high -> low, leave where it changes low -> high. Higher z
        // is on the left of the oriented contour, with exact edge midpoints.
        let edges = [(0,1,[0.5,0.0]), (1,3,[1.0,0.5]), (3,2,[0.5,1.0]), (2,0,[0.0,0.5])];
        let mut start = None;
        let mut end = None;
        for (u,v,point) in edges {
            if delta[u] > 0 && delta[v] < 0 {
                if start.replace(point).is_some() { fail(pos,"contourpy: ambiguous saddle cell is unsupported"); }
            } else if delta[u] < 0 && delta[v] > 0 {
                if end.replace(point).is_some() { fail(pos,"contourpy: ambiguous saddle cell is unsupported"); }
            }
        }
        match (start,end) {
            (None,None) => Self(None),
            (Some(a),Some(b)) => Self(Some([a,b])),
            _ => fail(pos,"contourpy: incomplete contour cell"),
        }
    }
    pub fn len(&self) -> i128 { if self.0.is_some() {1} else {0} }
    fn line(&self, n:i128, pos:Pos)->[[f64;2];2] {
        if n == 0 || n == -1 {
            if let Some(line)=self.0 {return line;}
        }
        fail(pos,"IndexError: list index out of range")
    }
    pub fn row_len(&self, n:i128, pos:Pos)->i128 { let _=self.line(n,pos); 2 }
    fn idx(n:i128, axis:usize, pos:Pos)->usize {
        match n { -2|0 => 0, -1|1 => 1, _=>fail(pos,&format!("IndexError: index {} is out of bounds for axis {} with size 2",n,axis)) }
    }
    pub fn at(&self, line:i128, row:i128, col:i128, line_pos:Pos, pos:Pos)->f64 {
        let points=self.line(line,line_pos);
        let r=Self::idx(row,0,pos);
        let c=Self::idx(col,1,pos);
        points[r][c]
    }
}

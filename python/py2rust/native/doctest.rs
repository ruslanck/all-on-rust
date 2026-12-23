// Bounded lexical parser; examples are inert text, never evaluated.
#[derive(Clone)]
pub struct Example {
    source: String,
    want: String,
    lineno: i128,
    indent: i128,
}

impl Example {
    pub fn source(&self) -> String { self.source.clone() }
    pub fn want(&self) -> String { self.want.clone() }
    pub fn lineno(&self) -> i128 { self.lineno }
    pub fn indent(&self) -> i128 { self.indent }
}

fn indent(s: &str) -> usize {
    s.bytes().take_while(|&b| b == b' ').count()
}

fn prompt(s: &str, marker: &str, n: usize) -> Option<String> {
    let tail = s.get(n..)?.strip_prefix(marker)?;
    if tail.is_empty() { Some(String::new()) }
    else { tail.strip_prefix(' ').map(str::to_owned) }
}

pub fn examples(input: &str) -> Option<Vec<Example>> {
    if input.len() > 65_536 || input.bytes().any(|b| b != b'\n' && !(32..=126).contains(&b))
        || input.contains("doctest:") || input.contains("Traceback (") { return None; }
    let lines: Vec<&str> = input.split('\n').collect();
    if lines.len() > 4096 { return None; }
    let mut out = Vec::new();
    let mut i = 0;
    let mut starts = 0;
    while i < lines.len() {
        let n = indent(lines[i]);
        if !lines[i][n..].starts_with(">>>") {
            i += 1;
            continue;
        }
        starts += 1;
        if starts > 256 { return None; }
        let lineno = i;
        let mut source = prompt(lines[i], ">>>", n)?;
        i += 1;
        // Immediate continuation lines have the same prompt indentation.
        while i < lines.len() && lines[i].trim_start_matches(' ').starts_with("...") {
            if indent(lines[i]) != n { return None; }
            source.push('\n');
            source.push_str(&prompt(lines[i], "...", n)?);
            i += 1;
        }
        let mut want = String::new();
        while i < lines.len() {
            let line = lines[i];
            let j = indent(line);
            if j == line.len() || line[j..].starts_with(">>>") { break; }
            if j < n { return None; }
            want.push_str(&line[n..]);
            want.push('\n');
            i += 1;
        }
        // CPython's blank/comment regex matches before one terminal newline.
        let candidate = source.strip_suffix('\n').unwrap_or(&source);
        let stripped = candidate.trim_start_matches(' ');
        if !candidate.contains('\n') && (stripped.is_empty() || stripped.starts_with('#')) { continue; }
        if !source.ends_with('\n') { source.push('\n'); }
        out.push(Example { source, want, lineno: lineno as i128, indent: n as i128 });
    }
    Some(out)
}

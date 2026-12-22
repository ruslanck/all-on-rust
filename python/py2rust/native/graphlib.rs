// Topological ordering for bounded literal string graphs, CPython 3.12.16.
// The dictionary and its predecessor sequences retain insertion order.
use std::collections::HashMap;

fn intern<'a>(name: &'a str, index: &mut HashMap<&'a str, usize>,
              names: &mut Vec<&'a str>, remaining: &mut Vec<usize>,
              successors: &mut Vec<Vec<usize>>) -> usize {
    if let Some(&id) = index.get(name) { return id; }
    let id = names.len();
    index.insert(name, id);
    names.push(name);
    remaining.push(0);
    successors.push(Vec::new());
    id
}

// Depth-first search in insertion order, with an active-stack marker.
// The compiler bounds graphs to 256 distinct nodes, so recursion is bounded.
fn cycle_from(node: usize, successors: &[Vec<usize>], visited: &mut [bool],
              active: &mut [Option<usize>], stack: &mut Vec<usize>) -> Option<Vec<usize>> {
    if let Some(start) = active[node] {
        let mut cycle = stack[start..].to_vec();
        cycle.push(node);
        return Some(cycle);
    }
    if visited[node] { return None; }
    visited[node] = true;
    active[node] = Some(stack.len());
    stack.push(node);
    for &next in &successors[node] {
        if let Some(cycle) = cycle_from(next, successors, visited, active, stack) {
            return Some(cycle);
        }
    }
    stack.pop();
    active[node] = None;
    None
}

pub fn static_order(graph: &[(&str, &[&str])]) -> Result<Vec<String>, Vec<String>> {
    // Python dictionaries update a repeated key without moving its position.
    let mut entries = Vec::<(&str, &[&str])>::new();
    let mut keys = HashMap::new();
    for &(node, deps) in graph {
        if let Some(&i) = keys.get(node) {
            entries[i] = (node, deps);
        } else {
            keys.insert(node, entries.len());
            entries.push((node, deps));
        }
    }
    let mut names = Vec::new();
    let mut index = HashMap::new();
    let mut remaining = Vec::new();
    let mut successors = Vec::new();
    for (node, deps) in entries {
        let id = intern(node, &mut index, &mut names, &mut remaining, &mut successors);
        remaining[id] += deps.len();
        for pred in deps {
            let from = intern(pred, &mut index, &mut names, &mut remaining, &mut successors);
            successors[from].push(id);
        }
    }
    // CPython detects cycles before yielding the first node, even when
    // unrelated components of the graph are acyclic.
    let mut visited = vec![false; names.len()];
    let mut active = vec![None; names.len()];
    let mut stack = Vec::new();
    for id in 0..names.len() {
        if let Some(cycle) = cycle_from(id, &successors, &mut visited, &mut active, &mut stack) {
            return Err(cycle.into_iter().map(|n| names[n].to_owned()).collect());
        }
    }

    // Process a whole ready batch before emitting the next one; successor
    // order, including repeated dependencies, determines when nodes unblock.
    let mut ready: Vec<usize> = (0..names.len()).filter(|&n| remaining[n] == 0).collect();
    let mut output = Vec::with_capacity(names.len());
    while !ready.is_empty() {
        let mut next = Vec::new();
        for node in ready {
            output.push(names[node].to_owned());
            for &target in &successors[node] {
                remaining[target] -= 1;
                if remaining[target] == 0 { next.push(target); }
            }
        }
        ready = next;
    }
    Ok(output)
}

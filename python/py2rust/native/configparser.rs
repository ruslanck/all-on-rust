// In-memory, strict ConfigParser(interpolation=None) for the front end's
// bounded literal INI grammar. Cloning the Python variable preserves identity.
use super::py_rt::{fail, Pos};
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};
use std::rc::Rc;

type Options = BTreeMap<String, String>;
#[derive(Clone)]
pub struct Parser(Rc<RefCell<BTreeMap<String, Options>>>);

impl Parser {
    pub fn new() -> Self {
        Self(Rc::new(RefCell::new(BTreeMap::from([("DEFAULT".into(), Options::new())]))))
    }

    pub fn len(&self) -> i128 { self.0.borrow().len() as i128 }

    // Only called with the restricted grammar checked by the translator.
    // The active section and duplicate sets are local to each source; options
    // and section values survive subsequent read_string calls.
    pub(super) fn read(&self, source: &str) -> Result<(), String> {
        let mut sections = self.0.borrow_mut();
        let mut seen_sections = BTreeSet::new();
        let mut seen_options = BTreeSet::new();
        let mut section: Option<&str> = None;
        for (i, raw) in source.lines().enumerate() {
            let line = raw.trim_matches([' ', '\t']);
            if line.is_empty() || line.starts_with([';', '#']) { continue; }
            let n = i + 1;
            if let Some(name) = line.strip_prefix('[').and_then(|s| s.strip_suffix(']')) {
                if name != "DEFAULT" && !seen_sections.insert(name) {
                    return Err(format!("configparser.DuplicateSectionError: While reading from '<string>' [line {n:>2}]: section '{name}' already exists"));
                }
                sections.entry(name.into()).or_default();
                section = Some(name);
            } else {
                let name = section.ok_or_else(|| "invalid unvalidated INI source".to_string())?;
                let (key, value) = line.split_once(['=', ':'])
                    .ok_or_else(|| "invalid unvalidated INI option".to_string())?;
                let key = key.trim_end_matches([' ', '\t']).to_ascii_lowercase();
                if !seen_options.insert((name, key.clone())) {
                    return Err(format!("configparser.DuplicateOptionError: While reading from '<string>' [line {n:>2}]: option '{key}' in section '{name}' already exists"));
                }
                sections.get_mut(name).expect("current section exists")
                    .insert(key, value.trim_matches([' ', '\t']).into());
            }
        }
        Ok(())
    }

    pub(super) fn lookup(&self, section: &str, option: &str) -> Result<String, String> {
        let sections = self.0.borrow();
        let options = sections.get(section)
            .ok_or_else(|| format!("configparser.NoSectionError: No section: '{section}'"))?;
        let key = option.to_ascii_lowercase();
        options.get(&key).or_else(|| sections["DEFAULT"].get(&key)).cloned()
            .ok_or_else(|| format!("configparser.NoOptionError: No option '{key}' in section: '{section}'"))
    }

    pub fn read_string(&self, source: &str, pos: Pos) {
        self.read(source).unwrap_or_else(|e| fail(pos, &e));
    }
    pub fn get(&self, section: &str, key: &str, pos: Pos) -> String {
        self.lookup(section, key).unwrap_or_else(|e| fail(pos, &e))
    }
}

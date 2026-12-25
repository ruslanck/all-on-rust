// Independently authored finite ordinary-English noun vocabulary.
// Inflect 7.6.0 is a reference-only behavioral oracle; this is not its
// general grammar, data, or configurable engine.
use super::py_rt::{fail, Pos};

pub fn plural_noun(word: &str) -> Option<String> {
    if word.len() > 16 { return None; }
    match word {
        // Regular +s, deliberately allowlisted rather than generalized.
        "cat" | "dog" | "book" | "pen" | "pencil" | "apple" | "banana" | "orange"
        | "car" | "train" | "plane" | "boat" | "chair" | "table" | "door" | "window"
        | "house" | "room" | "wall" | "floor" | "cup" | "bottle" | "spoon" | "fork"
        | "plate" | "bowl" | "tree" | "flower" | "bird" | "horse" | "cow" | "goat"
        | "pig" | "duck" | "rabbit" | "elephant" | "lion" | "tiger" | "bear" | "panda"
        | "turtle" | "snake" | "frog" | "bee" | "ant" | "shoe" | "sock" | "hat" | "coat"
        | "shirt" | "jacket" | "bag" | "computer" | "phone" | "keyboard" | "screen"
        | "picture" | "photo" | "piano" | "radio" | "video" | "robot" | "student"
        | "teacher" | "doctor" | "nurse" | "farmer" | "worker" | "friend" | "parent"
        | "sister" | "brother" | "river" | "mountain" | "lake" | "road" | "park"
        | "garden" | "school" | "shop" | "letter" | "card" | "clock" | "ball" | "toy"
        | "key" | "day" | "boy" | "monkey" => Some(format!("{word}s")),
        // Regular +es.
        "box" | "fox" | "bus" | "church" | "bench" | "watch" | "brush" | "dish"
        | "glass" | "class" | "wish" | "match" | "dress" | "potato" | "tomato"
        | "hero" => Some(format!("{word}es")),
        // Consonant-y, within the explicit vocabulary only.
        "baby" | "city" | "country" | "story" | "party" | "family" | "lady" | "puppy"
        | "cherry" | "library" | "butterfly" => Some(format!("{}ies", word.strip_suffix('y')?)),
        // Familiar irregular forms.
        "child" => Some("children".into()),
        "person" => Some("people".into()),
        "man" => Some("men".into()),
        "woman" => Some("women".into()),
        "mouse" => Some("mice".into()),
        "tooth" => Some("teeth".into()),
        "foot" => Some("feet".into()),
        "goose" => Some("geese".into()),
        "ox" => Some("oxen".into()),
        "leaf" => Some("leaves".into()),
        "knife" => Some("knives".into()),
        "wife" => Some("wives".into()),
        "wolf" => Some("wolves".into()),
        "life" => Some("lives".into()),
        "loaf" => Some("loaves".into()),
        "quiz" => Some("quizzes".into()),
        // Common same-form nouns.
        "deer" | "fish" | "sheep" | "moose" | "series" | "species" | "aircraft" =>
            Some(word.to_owned()),
        _ => None,
    }
}

pub fn plural(word: String, pos: Pos) -> String {
    plural_noun(&word).unwrap_or_else(|| fail(pos, "ValueError: outside supported inflect lowercase English noun vocabulary"))
}

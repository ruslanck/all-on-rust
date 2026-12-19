#!/usr/bin/env python3
"""Translate the documented, deliberately small telebot command-bot dialect to native Rust."""
import sys

# Adjacent source files such as ast.py are input data, not extensions to this CLI.
# CPython prepends the script's directory unless running with -I (or -P on 3.11+).
if __name__ == "__main__" and sys.path and not getattr(sys.flags, "safe_path", sys.flags.isolated):
    script_dir = sys.path.pop(0)
    sys.path[:] = [entry for entry in sys.path if entry != script_dir]

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path
import re
import tokenize
import warnings


class Unsupported(Exception):
    def __init__(self, node, message):
        self.line = getattr(node, "lineno", 1)
        self.col = getattr(node, "col_offset", 0) + 1
        super().__init__(message)


def require(ok, node, reason):
    if not ok:
        raise Unsupported(node, reason)


def path(node):
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        base = path(node.value)
        return base + [node.attr] if base is not None else None
    return None


def string(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


@dataclass(frozen=True)
class Handler:
    commands: tuple
    actions: tuple


def user_name(name):
    # A common handler name is "help". Shadowing an unused builtin has no effect
    # in this dialect because no generated expression resolves Python builtins.
    return not name.startswith("__")


def parse_handler(node, bot, names):
    require(user_name(node.name) and node.name not in names, node,
            "handler name would shadow a binding or reserved name")
    require(len(node.decorator_list) == 1, node, "expected exactly one message_handler decorator")
    dec = node.decorator_list[0]
    require(isinstance(dec, ast.Call) and path(dec.func) == [bot, "message_handler"] and
            not dec.args and len(dec.keywords) == 1 and dec.keywords[0].arg == "commands",
            dec, "expected @bot.message_handler(commands=[...])")
    seq = dec.keywords[0].value
    require(isinstance(seq, (ast.List, ast.Tuple)) and seq.elts, seq, "commands must be a non-empty literal list/tuple")
    cmds = []
    for arg in seq.elts:
        cmd = string(arg)
        require(cmd is not None and re.fullmatch(r"[a-z0-9_]{1,32}", cmd), arg,
                "command must be a literal lower-case Telegram command (1–32 ASCII letters, digits or underscores)")
        cmds.append(cmd)
    a = node.args
    require(len(a.args) == 1 and not (a.posonlyargs or a.kwonlyargs or a.kw_defaults or
            a.defaults or a.vararg or a.kwarg or a.args[0].annotation or node.returns or
            getattr(node, "type_params", [])), node, "handler must take exactly one unannotated message parameter")
    param = a.args[0].arg
    require(user_name(param) and param != bot, a.args[0], "message parameter shadows bot or a reserved name")
    actions = []
    for statement in node.body:
        require(isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call),
                statement, "handler permits only reply_to or send_message with a literal text")
        call = statement.value
        method = path(call.func)
        require(method in ([bot, "reply_to"], [bot, "send_message"]) and
                len(call.args) == 2 and not call.keywords, call, "unsupported handler call or arguments")
        reply = method == [bot, "reply_to"]
        require(path(call.args[0]) == ([param] if reply else [param, "chat", "id"]), call.args[0],
                "expected the message parameter (reply_to) or its chat.id (send_message)")
        text = string(call.args[1])
        require(text is not None and 1 <= len(text) <= 4096 and
                all(not 0xD800 <= ord(c) <= 0xDFFF for c in text), call.args[1],
                "reply text must be a literal Unicode string of 1–4096 characters")
        actions.append((reply, text))
    return Handler(tuple(cmds), tuple(actions))


def parse_source(src, filename):
    # compile() without execution checks scopes and syntax ast.parse alone can miss.
    # Do not let a compiler warning echo the original line (it may contain a token).
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        compile(src, filename, "exec", dont_inherit=True)
        tree = ast.parse(src, filename=filename)
    imports = set()
    names = set()
    bot = token_env = None
    handlers = []
    complete = False
    for statement in tree.body:
        st = statement
        require(not complete, st, "unexpected statement after infinity_polling()")
        if isinstance(st, (ast.Import, ast.ImportFrom)):
            require(bot is None, st, "imports must precede the bot constructor")
            if isinstance(st, ast.ImportFrom):
                require(st.level == 0 and st.module == "os" and len(st.names) == 1 and
                        st.names[0].name == "environ" and st.names[0].asname is None, st,
                        "only from os import environ is supported")
            for alias in st.names:
                require(isinstance(st, ast.ImportFrom) or
                        (alias.name in ("os", "telebot") and alias.asname is None), st,
                        "only import telebot, import os and from os import environ are supported")
                imports.add(alias.name)
                names.add(alias.name)
        elif isinstance(st, ast.Assign):
            require(bot is None and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name), st,
                    "only one top-level bot = telebot.TeleBot(...) assignment is supported")
            name = st.targets[0].id
            require(user_name(name) and name not in names, st, "bot name would shadow a binding or reserved name")
            call = st.value
            require("telebot" in imports and isinstance(call, ast.Call) and path(call.func) == ["telebot", "TeleBot"]
                    and len(call.args) == 1 and not call.keywords, st, "expected telebot.TeleBot(environment token)")
            sub = call.args[0]
            require(isinstance(sub, ast.Subscript) and
                    (("os" in imports and path(sub.value) == ["os", "environ"]) or
                     ("environ" in imports and path(sub.value) == ["environ"])),
                    sub, "read the token from os.environ['BOT_TOKEN']; literal tokens are refused")
            key = string(sub.slice)
            require(key is not None and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", key) and len(key) <= 128,
                    sub, "token variable must be named by a literal ASCII environment-variable name")
            bot, token_env = name, key
            names.add(name)
        elif isinstance(st, ast.FunctionDef):
            require(bot is not None, st, "construct bot before defining handlers")
            handlers.append(parse_handler(st, bot, names))
            names.add(st.name)
        elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
            call = st.value
            require(bot is not None and path(call.func) == [bot, "infinity_polling"] and
                    not call.args and not call.keywords, st, "expected bot.infinity_polling() without options")
            require(handlers, st, "at least one command handler must precede polling")
            complete = True
        else:
            raise Unsupported(st, "unsupported top-level statement; no code was generated")
    require(complete, tree.body[-1] if tree.body else tree, "missing final bot.infinity_polling()")
    return token_env, handlers


def rust_string(value):
    # Do not place Python/Rust/JSON escapes directly into generated Rust tokens.
    return '"' + ''.join(c if ' ' <= c <= '~' and c not in '"\\'
                         else '\\u{' + format(ord(c), 'x') + '}' for c in value) + '"'


CARGO = """[package]
name = "telebot_native"
version = "0.1.0"
edition = "2021"
publish = false

[dependencies]
serde_json = "1.0"
ureq = { version = "2.12", default-features = false, features = ["tls", "json"] }
"""


def source(token_env, handlers):
    lines = []
    for h in handlers:
        command_list = ", ".join(rust_string(c) for c in h.commands)
        action_list = ", ".join('(' + str(reply).lower() + ', ' + rust_string(text) + ')' for reply, text in h.actions)
        lines.append('    (&[' + command_list + '], &[' + action_list + ']),')
    return ('// Generated from checked telebot AST; no Python or token embedded.\n'
            'const TOKEN_ENV: &str = ' + rust_string(token_env) + ';\n'
            'type Handler = (&\'static [&\'static str], &\'static [(bool, &\'static str)]);\n'
            'const HANDLERS: &[Handler] = &[\n' + '\n'.join(lines) + '\n];\n' + RUNTIME)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("-o", "--out", "--output", "--out-dir", required=True, dest="out", type=Path,
                     help="new directory for generated Cargo project")
    opts = cli.parse_args(argv)
    try:
        # The recognised telebot library must not be a local namesake.
        for module in ("os", "telebot"):
            if ((opts.input.parent / (module + ".py")).exists() or
                    (opts.input.parent / module / "__init__.py").exists()):
                raise Unsupported(None, "local os/telebot implementation is not supported")
        with tokenize.open(opts.input) as f:
            src = f.read(1024 * 1024 + 1)
        require(len(src) <= 1024 * 1024, None, "source file too large (limit: 1 Mi characters)")
        manifest = parse_source(src, str(opts.input))
        generated = source(*manifest)
    except Unsupported as exc:
        print(f"{opts.input}:{exc.line}:{exc.col}: {exc}", file=sys.stderr)
        return 2
    except SyntaxError as exc:
        # SyntaxError.msg can include parts of literal secrets: never echo code or error message.
        print(f"{opts.input}:{exc.lineno or 1}:{exc.offset or 1}: invalid Python syntax/encoding", file=sys.stderr)
        return 2
    except (OSError, UnicodeError, RecursionError, ValueError):
        print(f"{opts.input}:1:1: cannot read or parse Python source", file=sys.stderr)
        return 2
    # Reserve output exclusively after validation; no overwrite, even with a pre-existing symlink.
    try:
        opts.out.mkdir()
    except OSError:
        print("output directory must be new and its parent must exist", file=sys.stderr)
        return 2
    srcdir = opts.out / "src"
    cargo = opts.out / "Cargo.toml"
    main_rs = srcdir / "main.rs"
    try:
        srcdir.mkdir()
        cargo.write_text(CARGO, encoding="utf-8")
        main_rs.write_text(generated, encoding="utf-8")
    except OSError:
        for p in (main_rs, cargo, srcdir, opts.out):
            try:
                p.rmdir() if p in (srcdir, opts.out) else p.unlink()
            except OSError:
                pass
        print("cannot write Cargo project", file=sys.stderr)
        return 2
    print(str(opts.out))
    return 0


RUNTIME = r'''
use serde_json::{json, Value};
use std::io::{self, BufRead};
use std::time::Duration;

fn command(text: &str) -> Option<&str> {
    let tail = text.strip_prefix('/')?;
    // str.split() in Python also treats ASCII file/group/record/unit separators as whitespace.
    let first = tail.split(|c: char| c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)).next()?;
    first.split('@').next()
}

fn dispatch(update: &Value) -> Vec<Value> {
    let Some(m) = update.get("message") else { return vec![]; };
    let Some(cmd) = m.get("text").and_then(Value::as_str).and_then(command) else { return vec![]; };
    let Some(chat_id) = m.pointer("/chat/id").and_then(Value::as_i64) else { return vec![]; };
    let Some(message_id) = m.get("message_id").and_then(Value::as_i64) else { return vec![]; };
    let Some((_, actions)) = HANDLERS.iter().find(|(cmds, _)| cmds.contains(&cmd)) else { return vec![]; };
    actions.iter().map(|(reply, text)| {
        let mut params = json!({"chat_id":chat_id, "text":text});
        if *reply { params["reply_parameters"] = json!({"message_id":message_id}); }
        json!({"method":"sendMessage", "params":params})
    }).collect()
}

#[derive(Clone, Copy)]
struct ApiError { code: u16 }

fn api(agent: &ureq::Agent, token: &str, method: &str, payload: &Value) -> Result<Value, ApiError> {
    // Method is only selected by this runtime; redirects disabled so a token never follows a redirect.
    let url = format!("https://api.telegram.org/bot{token}/{method}");
    loop {
        let response = match agent.post(&url).send_json(payload.clone()) {
            Ok(r) | Err(ureq::Error::Status(_, r)) => r,
            Err(ureq::Error::Transport(_)) => return Err(ApiError {code:0}),
        };
        let status = response.status();
        let body: Value = response.into_json().map_err(|_| ApiError {code:status})?;
        if (200..300).contains(&status) && body["ok"] == true {
            return body.get("result").cloned().ok_or(ApiError {code:status});
        }
        let code = body["error_code"].as_u64().and_then(|n| u16::try_from(n).ok()).unwrap_or(status);
        if code == 429 {
            // Telegram has explicitly rejected this request before sending, so retrying is safe.
            let wait = body.pointer("/parameters/retry_after").and_then(Value::as_u64).unwrap_or(3).max(1);
            std::thread::sleep(Duration::from_secs(wait));
            continue;
        }
        return Err(ApiError {code});
    }
}

fn valid_token(token: &str) -> bool {
    let Some((id, secret)) = token.split_once(':') else {return false;};
    !id.is_empty() && id.bytes().all(|c| c.is_ascii_digit()) && !secret.is_empty() &&
        secret.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_')
}

fn run() -> Result<(), &'static str> {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    if args.len() == 1 && args[0] == "--dry-run" {
        for line in io::stdin().lock().lines() {
            let line = line.map_err(|_| "Cannot read update from stdin")?;
            if line.trim().is_empty() { continue; }
            let update: Value = serde_json::from_str(&line).map_err(|_| "Invalid Telegram Update JSON")?;
            println!("{}", json!(dispatch(&update)));
        }
        return Ok(());
    }
    if !args.is_empty() {return Err("Usage: telebot_native [--dry-run] (no token on command line)");}
    let token = std::env::var(TOKEN_ENV).map_err(|_| "Missing token environment variable")?;
    if !valid_token(&token) {return Err("Invalid token format (value not shown)");}
    let agent = ureq::AgentBuilder::new().https_only(true).redirects(0)
        .timeout_connect(Duration::from_secs(10)).timeout_read(Duration::from_secs(40))
        .timeout_write(Duration::from_secs(10)).timeout(Duration::from_secs(50)).build();
    let mut offset: Option<i64> = None;
    let mut backoff = 1u64;
    loop {
        // Like infinity_polling() without options, do not overwrite the bot's server-side
        // allowed_updates subscription. Ignore unsupported update kinds in our dispatcher.
        let mut req = json!({"timeout":25});
        if let Some(n) = offset { req["offset"] = json!(n); }
        let result = match api(&agent, &token, "getUpdates", &req) {
            Ok(v) => {backoff = 1; v}
            Err(e) if matches!(e.code,400|401|403|404|409) => {
                eprintln!("getUpdates rejected ({}); check token, webhook and other bot processes", e.code);
                return Err("polling stopped");
            }
            Err(e) => {
                eprintln!("getUpdates failed (status {}; 0 = network error); retrying", e.code);
                std::thread::sleep(Duration::from_secs(backoff)); backoff = (2 * backoff).min(30);
                continue;
            }
        };
        for u in result.as_array().ok_or("Malformed getUpdates result")? {
            let id = u.get("update_id").and_then(Value::as_i64).ok_or("Invalid update_id")?;
            for action in dispatch(u) {
                if let Err(e) = api(&agent, &token, "sendMessage", &action["params"]) {
                    eprintln!("sendMessage failed (status {}; 0 = network error); update not resent", e.code);
                    if matches!(e.code,401|404) {return Err("Telegram authorization failed");}
                    // On transport failure the server may already have delivered this message.
                    // Do not duplicate it or run later actions from the failed handler.
                    break;
                }
            }
            offset = Some(id.checked_add(1).ok_or("Invalid update_id")?);
        }
    }
}

fn main() {
    if let Err(message) = run() {
        eprintln!("{message}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn command_rules() {
        assert_eq!(command("/abc@Bot_name payload"), Some("abc"));
        assert_eq!(command(" /abc"), None);
        assert_eq!(command("/ abc"), Some(""));
        assert_eq!(command("/abc\u{001f}more"), Some("abc"));
    }
    #[test]
    fn generated_handlers_dispatch_without_network() {
        let command = HANDLERS[0].0[0];
        let msg = json!({"message":{"message_id":7,"chat":{"id":-123},"text":format!("/{command}@Demo x")}});
        let actions = dispatch(&msg);
        assert_eq!(actions.len(), HANDLERS[0].1.len());
        for (request, (reply, text)) in actions.iter().zip(HANDLERS[0].1) {
            assert_eq!(request["method"], "sendMessage");
            assert_eq!(request["params"]["chat_id"], -123);
            assert_eq!(request["params"]["text"], *text);
            if *reply {assert_eq!(request["params"]["reply_parameters"]["message_id"], 7);}
            else {assert!(request["params"].get("reply_parameters").is_none());}
        }
        assert!(dispatch(&json!({"edited_message":msg["message"]})).is_empty());
    }
    #[test]
    fn network_endpoint_cannot_be_chosen_by_a_token() {
        assert!(valid_token("123:Offline_Test-x"));
        assert!(!valid_token("123:test@example.org/")); assert!(!valid_token("secret"));
    }
}
'''


if __name__ == "__main__":
    sys.exit(main())

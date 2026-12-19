"""Verify the separate telebot porter, including real native offline replies.

    python3 tests/smoke_telebot.py
    python3 tests/smoke_telebot.py --cargo /path/to/cargo --cargo-home /path/to/cache

The Cargo build uses only cached dependencies. No real Telegram credentials or
network requests are used. Synthetic updates are sent to the native --dry-run.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap


PORTER = Path(__file__).resolve().parents[1] / "telebot_to_rust.py"
SOURCE = r'''
import os
import telebot

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])

@bot.message_handler(commands=["start"])
def welcome(message):
    bot.reply_to(message, "Привет, мир!")

@bot.message_handler(commands=["help", "about"])
def explain(message):
    bot.send_message(message.chat.id, "Справка {demo} \"без сети\"")

bot.infinity_polling()
'''


def update(index, text):
    message = {
        "message_id": index + 10,
        "date": 0,
        "chat": {"id": -10012345, "type": "group"},
        "from": {"id": 42, "first_name": "Offline", "is_bot": False},
    }
    if text is not None:
        message["text"] = text
        if text.startswith("/"):
            message["entities"] = [
                {"type": "bot_command", "offset": 0, "length": len(text.split()[0])}
            ]
    return {"update_id": index, "message": message}


def main():
    argp = argparse.ArgumentParser(description=__doc__)
    argp.add_argument("--porter", type=Path, default=PORTER)
    argp.add_argument("--cargo", default="cargo")
    argp.add_argument("--cargo-home", type=Path)
    argp.add_argument("--target-dir", type=Path, help="optionally reuse a Cargo build cache")
    argp.add_argument("--conversion-only", action="store_true", help="skip native build and run")
    argp.add_argument("--timeout", type=int, default=180)
    options = argp.parse_args()
    if not __debug__:
        argp.error("run the test without Python's -O option")
    porter = options.porter.resolve()
    if not porter.is_file():
        argp.error(f"porter not found: {porter}")
    if options.timeout < 1:
        argp.error("--timeout must be positive")
    cargo = shutil.which(options.cargo)
    if not options.conversion_only and not cargo:
        argp.error("cargo not found; supply --cargo")

    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE",
                "BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TELOXIDE_TOKEN"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if options.cargo_home:
        env["CARGO_HOME"] = str(options.cargo_home.resolve())
    if cargo:
        env["PATH"] = str(Path(cargo).absolute().parent) + os.pathsep + env.get("PATH", "")

    def run(args, cwd, payload="", run_env=env):
        return subprocess.run([str(x) for x in args], cwd=cwd, env=run_env,
                              capture_output=True, input=payload, text=True,
                              encoding="utf-8", errors="replace", timeout=options.timeout)

    def failed_process(p):
        return f"exit={p.returncode}; stdout={p.stdout[-1200:]!r}; stderr={p.stderr[-1800:]!r}"

    failures = []

    def check(name, callback):
        try:
            answer = callback()
        except (AssertionError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}")
        else:
            print(f"PASS {name}")
            return answer

    with tempfile.TemporaryDirectory(prefix="telebot-port-smoke-") as work:
        root = Path(work)
        input_path = root / "input bot.py"
        project = root / "Rust output"
        source = textwrap.dedent(SOURCE).lstrip("\n")
        input_path.write_text(source, encoding="utf-8")

        def convert(path, out):
            return run([sys.executable, porter, path, "-o", out], cwd=root)

        def generate():
            good = convert(input_path, project)
            assert good.returncode == 0, failed_process(good)
            assert (project / "Cargo.toml").is_file(), "Cargo.toml is absent"
            assert (project / "src" / "main.rs").is_file(), "native entry point is absent"
            return True

        generated = check("generate Cargo project for two handler forms", generate)

        def rejects(bad_source, bad_line, must_hide=None):
            bad = root / "unsupported bot.py"
            bad.write_text(bad_source, encoding="utf-8")
            dst = root / "must not be generated"
            p = convert(bad, dst)
            assert p.returncode != 0, "unsupported Python was accepted"
            assert not dst.exists(), "failed conversion left project files"
            location = rf"{re.escape(bad.name)}:{bad_line}:[1-9][0-9]*(?![0-9])"
            assert re.search(location, p.stderr), failed_process(p)
            if must_hide:
                assert must_hide not in p.stdout + p.stderr, "literal token leaked through diagnostics"

        def reject_unsupported_handler():
            line = next(i for i, t in enumerate(source.splitlines(), 1) if "bot.reply_to" in t)
            return rejects(source.replace("bot.reply_to", "bot.send_photo", 1), line)

        check("unsupported handler reports source location without partial project",
              reject_unsupported_handler)

        def reject_existing():
            existing = root / "existing output"
            existing.mkdir()
            keep = existing / "keep.txt"
            keep.write_text("unchanged", encoding="utf-8")
            p = convert(input_path, existing)
            assert p.returncode != 0, "converter overwrote an existing project directory"
            assert [x.name for x in existing.iterdir()] == ["keep.txt"], "existing project directory changed"
            assert keep.read_text(encoding="utf-8") == "unchanged", "existing file changed"

        check("existing output directory is preserved", reject_existing)

        def reject_hardcoded():
            token = "123456:NOT_A_REAL_TELEGRAM_TOKEN"
            line = next(i for i, t in enumerate(source.splitlines(), 1) if "bot = " in t)
            return rejects(source.replace('os.environ["BOT_TOKEN"]', json.dumps(token)), line, must_hide=token)

        check("hardcoded token is rejected without echo", reject_hardcoded)

        def build_and_run():
            target = options.target_dir.resolve() if options.target_dir else root / "Cargo target"
            built = run([cargo, "build", "--offline", "--message-format=json",
                         "--manifest-path", project / "Cargo.toml", "--target-dir", target],
                        cwd=project)
            assert built.returncode == 0, failed_process(built)
            artifacts = [json.loads(line) for line in built.stdout.splitlines() if line.startswith("{")]
            bins = [m["executable"] for m in artifacts
                    if m.get("reason") == "compiler-artifact" and m.get("executable")
                    and Path(m.get("target", {}).get("src_path", "")).resolve()
                    == (project / "src" / "main.rs").resolve()]
            assert len(bins) == 1, f"expected one native executable, got {bins!r}"
            clean = root / "clean run dir"
            clean.mkdir()
            inputs = [update(i, t) for i, t in enumerate(
                ("/start", "/help", "/about", "/not_a_command", "ordinary text", None), 1)]
            offline_env = env.copy()
            offline_env["PATH"] = ""
            p = run([bins[0], "--dry-run"], cwd=clean, run_env=offline_env,
                    payload="".join(json.dumps(item, ensure_ascii=False) + "\n" for item in inputs))
            assert p.returncode == 0, failed_process(p)
            replies = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
            assert len(replies) == len(inputs), f"expected one response per update: {replies!r}"
            welcome = {
                "method": "sendMessage",
                "params": {"chat_id": -10012345, "text": "Привет, мир!",
                           "reply_parameters": {"message_id": 11}},
            }
            info = {"method": "sendMessage",
                    "params": {"chat_id": -10012345, "text": 'Справка {demo} "без сети"'}}
            assert replies == [[welcome], [info], [info], [], [], []], f"unexpected replies: {replies!r}"

        if options.conversion_only:
            print("SKIP native bot: requested --conversion-only")
        elif generated:
            check("native dry-run returns expected Telegram replies with no token", build_and_run)

    if failures:
        print(f"{len(failures)} checks failed.")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())

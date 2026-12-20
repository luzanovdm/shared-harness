"""Declarative command classification. Only recognize direct shell invocations."""
import re
from itertools import islice
import shlex
from pathlib import Path
from slot_args import parse

RUNNERS = {"xcodebuild":"ios", "gradlew":"android", "gradle":"android"}
SEPARATOR = re.compile(r"[;&|()\n]+")
DANGEROUS = (
    ("git", "reset", "--hard"), ("git", "worktree", "add"), ("git", "clean", "-fd"),
    ("rm", "-rf"), ("rm", "-fr"), ("git", "add", "."), ("git", "add", "-A"),
)


def review_signals(path, topics):
    if path.suffix == ".xlf" and "copy" in topics:
        return " (apply the product copy checks)"
    if not path.is_file() or path.stat().st_size > 512_000:
        return ""
    with path.open(errors="replace") as stream:
        sample = "".join(islice(stream,301))
    warnings = []
    if len(sample.splitlines()) > 300:
        warnings.append("review responsibility boundaries")
    if path.suffix == ".ts" and any(len(m.splitlines()) > 30 for m in re.findall(r"template\s*:\s*`([^`]*)`",sample)):
        warnings.append("extract inline template")
    return f" ({path.name}: {', '.join(warnings)})" if warnings else ""


def commands(text):
    tokens = shlex.shlex(text, posix=True, punctuation_chars=";&|()\n")
    tokens.whitespace = " \t\r"
    tokens.whitespace_split = True
    tokens.commenters = ""
    words = []
    for token in tokens:
        if SEPARATOR.fullmatch(token):
            if words:
                yield words
                words = []
        else:
            words.append(token)
    if words:
        yield words


def normalize(words):
    words = tuple(words)
    while words:
        name = Path(words[0]).name
        if name in ("rtk", "proxy", "env", "command") or re.match(r"^\w+=", words[0]):
            words = words[1:]
        elif name in ("timeout", "gtimeout"):
            words = words[2:]
        elif words[:2] in (("pnpm","exec"), ("pnpm","nx"), ("npx","nx")):
            words = words[2:] if words[1] == "exec" else words[1:]
        else:
            return (name, *words[1:])
    return ()


def lane(cmd):
    if cmd[:2] == ("swift", "test"):
        return "ios"
    if cmd[0] == "nx" and len(cmd)>1 and cmd[1] not in ("show", "help", "list", "graph", "--version", "--help"):
        return "platform"
    return RUNNERS.get(cmd[0])


def git_command(cmd):
    while cmd[:2] == ("git","--no-optional-locks") or (cmd[:2] == ("git","-C") and len(cmd)>2):
        cmd = ("git", *cmd[2 if cmd[1]=="--no-optional-locks" else 3:])
    return cmd


def diagnostic(cmd):
    if cmd[0] in ("cat", "ls", "pwd", "head", "tail", "rg"):
        return True
    if cmd[0] == "python3" and len(cmd)>1 and Path(cmd[1]).expanduser().resolve() == Path(__file__).with_name("context.py").resolve():
        return True
    return cmd[0] == "git" and len(cmd)>1 and cmd[1] in ("status","diff","rev-parse","log","show")


def violation(text, forbidden=(), self_locked=(), *, cwd=None, lookup=None):
    folder = Path(cwd or Path.cwd())
    config = None
    for words in commands(text):
        cmd = normalize(words)
        if not cmd:
            continue
        if cmd[0] == "cd" and len(cmd) == 2:
            folder = (folder / Path(cmd[1]).expanduser()).resolve()
            config = None
            continue
        cmd = git_command(cmd)
        if lookup and config is None:
            try:
                config = lookup(folder)
            except (OSError, RuntimeError, ValueError):
                if diagnostic(cmd):
                    continue
                raise
            forbidden = config.get("avoid_direct",())
            self_locked = config.get("self_locked",())
        slot = None
        if cmd[0] == "agent-slot":
            try:
                options, _ = parse(cmd[1:])
            except ValueError:
                return "Use agent-slot [--wait SECONDS] LANE SECONDS -- COMMAND"
            if options.mode != "run":
                continue
            slot, cmd = options.lane, normalize(options.argv)
            if not cmd or cmd[0] in ("agent-slot", *self_locked):
                return "Run a self-locking script directly."
            cmd = git_command(cmd)
        if any(cmd[:len(pattern)] == pattern for pattern in DANGEROUS):
            return "Preserve working data and use the approved scoped operation."
        if cmd[:2] == ("git","add") and {"-A","--all","."}.intersection(cmd[2:]):
            return "Stage explicit paths."
        if cmd[:2] in (("git","push"),("git","commit")) and set(cmd) & {"--force","-f","--no-verify"}:
            return "Keep Git safeguards enabled."
        if cmd[0] in forbidden or (cmd[0]=="npx" and len(cmd)>1 and cmd[1] in forbidden):
            return "Use the repository target declared in the project instructions."
        required = lane(cmd)
        if required and slot != required:
            return f"Use agent-slot {required} SECONDS -- for this task."
    return None

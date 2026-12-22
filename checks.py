"""Declarative command classification. Only recognize direct shell invocations."""
import re
from itertools import islice
import shlex
from pathlib import Path
from guards import refusal
from shell_text import executable
from slot_args import parse

RUNNERS = {"xcodebuild":"ios", "gradlew":"android", "gradle":"android"}
SEPARATOR = re.compile(r"[;&|()\n]+")
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{"}
# Short options that take the next word, for each command that starts another one.
WRAPPERS = {"rtk": "", "proxy": "", "nohup": "", "time": "", "env": "uCS", "exec": "a", "sudo": "ugh", "nice": "n",
            "caffeinate": "tw", "xargs": "nIPLsEJR", "timeout": "ks", "gtimeout": "ks"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
NESTING = 3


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
    tokens = shlex.shlex(executable(text), posix=True, punctuation_chars=";&|()\n")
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


def after_options(words, values):
    index = 0
    while index < len(words) and words[index].startswith("-"):
        if words[index] == "--":
            return words[index + 1:]
        index += 2 if words[index][-1] in values and not words[index].startswith("--") else 1
    return words[index:]


def normalize(words):
    words = tuple(words)
    while words:
        name = Path(words[0]).name
        if name in KEYWORDS or re.match(r"^\w+=", words[0]):
            words = words[1:]
        elif name == "command":
            words = () if words[1:2] and words[1] in ("-v", "-V") else words[1:]
        elif name in WRAPPERS:
            words = after_options(words[1:], WRAPPERS[name])[name.endswith("timeout"):]
        elif words[:2] in (("pnpm","exec"), ("pnpm","nx"), ("npx","nx")):
            words = words[2:] if words[1] == "exec" else words[1:]
        else:
            return (name, *words[1:])
    return ()


def nested(cmd):
    """Return shell text or a command that this command starts."""
    if cmd[0] == "eval":
        return " ".join(cmd[1:])
    if cmd[0] in SHELLS:
        index = 1
        while index < len(cmd) and cmd[index].startswith("-"):
            word = cmd[index]
            if not word.startswith("--") and "c" in word:
                return cmd[index + 1] if len(cmd) > index + 1 else None
            index += 2 if word[-1] in "oO" and not word.startswith("--") else 1
    return None


def invocations(text, depth=0):
    """Yield each command with wrappers removed, then the commands it starts."""
    for words in commands(text):
        cmd = git_command(normalize(words))
        if not cmd:
            continue
        yield cmd
        inner = nested(cmd)
        if inner and depth < NESTING:
            yield from invocations(inner, depth + 1)
        if cmd[0] == "find":
            for index, word in enumerate(cmd):
                if word in ("-exec", "-execdir") and cmd[index + 1:]:
                    yield git_command(normalize(cmd[index + 1:]))


def lane(cmd):
    if cmd[:2] == ("swift", "test"):
        return "ios"
    if cmd[0] == "nx" and len(cmd)>1 and cmd[1] not in ("show", "help", "list", "graph", "--version", "--help"):
        return "platform"
    return RUNNERS.get(cmd[0])


def git_command(cmd):
    return ("git", *after_options(cmd[1:], "Cc")) if cmd[:1] == ("git",) else cmd


def diagnostic(cmd):
    if cmd[0] in ("cat", "ls", "pwd", "head", "tail", "rg"):
        return True
    if cmd[0] == "python3" and len(cmd)>1 and Path(cmd[1]).expanduser().resolve() == Path(__file__).with_name("context.py").resolve():
        return True
    return cmd[0] == "git" and len(cmd)>1 and cmd[1] in ("status","diff","rev-parse","log","show")


def violation(text, forbidden=(), self_locked=(), *, cwd=None, lookup=None):
    folder = Path(cwd or Path.cwd())
    config = None
    for cmd in invocations(text):
        if cmd[0] == "cd" and len(cmd) == 2:
            folder = (folder / Path(cmd[1]).expanduser()).resolve()
            config = None
            continue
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
            if message := next(filter(None, map(refusal, invocations(nested(cmd) or ""))), None):
                return message
        if message := refusal(cmd):
            return message
        if cmd[0] in forbidden or (cmd[0]=="npx" and len(cmd)>1 and cmd[1] in forbidden):
            return "Use the repository target declared in the project instructions."
        required = lane(cmd)
        if required and slot != required:
            return f"Use agent-slot {required} SECONDS -- for this task."
    return None

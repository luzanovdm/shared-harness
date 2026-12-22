"""Install or check user-scoped adapters. Refuse unmanaged files and collisions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
from tempfile import NamedTemporaryFile, gettempdir

ROOT = Path(__file__).resolve().parent
BASE = ".config/shared-harness"
PLUGIN = ".gemini/config/plugins/shared-harness"
RULES = (".codex/AGENTS.md", ".claude/CLAUDE.md", ".gemini/AGENTS.md")
SKILLS = ("plan-change", "inspect-change", "coordinate-work")
RUNTIME = ("context.py", "events.py", "checks.py", "guards.py", "shell_text.py", "slot_args.py", "supervision.py",
           "shell_scope.py", "codex_hooks.py", "journal.py", "scope_list.py", "agent-slot")
EVENTS = (
    ("SessionStart", "start", None, None),
    ("PostToolUse", "read", "Read", "read_file|view_file"),
    ("PreToolUse", "before", "Edit|Write", "edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content"),
    ("PreToolUse", "command", "Bash", "run_command"),
    ("PostToolUse", "edit", "Edit|Write", "edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content"),
    ("Stop", "stop", None, None),
)
CLAUDE_EVENTS = (
    ("PreToolUse", "handoff", "Agent|SendMessage|mcp__ccd_session__start_session"),
    ("PreToolUse", "question", "AskUserQuestion|mcp__ccd_turn__wrap_up"),
    ("SubagentStop", "verdict", None),
)


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def digest(content):
    return hashlib.sha256(content.encode()).hexdigest()


def adapters(home):
    entry = shlex.quote(str(home / BASE / "current/events.py"))
    claude, agy = {}, {}
    for event, action, cm, gm in EVENTS:
        for client, groups, matcher in (("claude",claude,cm),("agy",agy,gm)):
            hook = {"type":"command", "command":f"python3 {entry} {client} {action}", "timeout":5}
            group = {"matcher":matcher, "hooks":[hook]} if matcher else {"hooks":[hook]}
            groups.setdefault(event,[]).append(hook if client=="agy" and not matcher else group)
    for event, action, matcher in CLAUDE_EVENTS:
        hook = {"type":"command", "command":f"python3 {entry} claude {action}", "timeout":5}
        claude.setdefault(event,[]).append({"matcher":matcher, "hooks":[hook]} if matcher else {"hooks":[hook]})
    return claude, {"shared-harness":{"enabled":True, **agy}}


def desired(home):
    for item in (*RUNTIME, *(f"skills/{skill}/SKILL.md" for skill in SKILLS)):
        source = ROOT/item
        if not source.is_file() or not source.stat().st_size:
            raise ValueError(f"Incomplete shared harness: {item}")
    personal = home / BASE / "local.md"
    policy = (ROOT / "policy.md").read_text()
    if personal.is_file():
        policy += "\n" + personal.read_text()
    hooks, plugin = adapters(home)
    files = {home / path:policy for path in RULES}
    files[home / PLUGIN / "plugin.json"] = encode({"name":"shared-harness","description":"Project context and change checks"})
    files[home / PLUGIN / "hooks.json"] = encode(plugin)
    links = {home / BASE / "current":ROOT, home / ".local/bin/agent-slot":ROOT / "agent-slot"}
    for folder in (".agents/skills", ".claude/skills"):
        for name in SKILLS:
            links[home / folder / name] = ROOT / "skills" / name
    return files, links, hooks


def merge_hooks(path, hooks):
    if path.is_symlink():
        raise ValueError(f"Unexpected settings link: {path}")
    config = load(path)
    if config.get("disableAllHooks"):
        raise ValueError(f"Hooks disabled in {path}")
    managed = {group["hooks"][0]["command"]:event for event,groups in hooks.items() for group in groups}
    for event, registered in config.get("hooks",{}).items():
        for group in registered:
            for entry in group.get("hooks",[]):
                command = entry.get("command","")
                if managed.get(command,event) != event:
                    raise ValueError(f"Unexpected harness command under {event}")
    for event, groups in hooks.items():
        target = config.setdefault("hooks",{}).setdefault(event,[])
        for group in groups:
            command = group["hooks"][0]["command"]
            found = [g for g in target for item in g.get("hooks",[]) if item.get("command")==command]
            if found and found != [group]:
                raise ValueError(f"Unexpected hook configuration for {event}")
            if not found:
                target.append(group)
    return config


def settings(home, hooks):
    claude = home / ".claude/settings.json"
    codex = home / ".codex/hooks.json"
    entry = shlex.quote(str(home / BASE / "current/codex_hooks.py"))
    codex_hooks = {}
    for event, matcher in (("PreToolUse", "^(Bash|apply_patch|mcp__codex_app__read_thread)$"),
                           ("UserPromptSubmit", None)):
        hook = {"type":"command", "command":f"python3 {entry} {event}", "timeout":5}
        group = {"hooks":[hook]}
        if matcher:
            group["matcher"] = matcher
        codex_hooks[event] = [group]
    agy = home / ".gemini/config/config.json"
    prefs = load(agy)
    prefs.setdefault("plugins",{}).setdefault("shared-harness",{})["enabled"] = True
    return {claude:merge_hooks(claude, hooks), agy:prefs, codex:merge_hooks(codex, codex_hooks)}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    # A supervised installer may replace a file without creating siblings.
    scratch = Path(gettempdir())
    directory = scratch if scratch.stat().st_dev == path.parent.stat().st_dev else path.parent
    stream = NamedTemporaryFile(dir=directory, delete=False)
    try:
        with stream:
            stream.write(text.encode())
            if path.is_file():
                os.fchmod(stream.fileno(), path.stat().st_mode & 0o777)
        os.replace(stream.name,path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def reconcile(home, apply=False):
    files, links, hooks = desired(home)
    manifest = home / BASE / "manifest.json"
    previous = load(manifest)
    updates = {}
    if (home/".codex/AGENTS.override.md").is_file():
        raise ValueError("Codex global override present")
    if not os.access(ROOT/"agent-slot", os.X_OK):
        raise ValueError("agent-slot requires executable mode")
    for path, text in files.items():
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        current = path.read_text() if path.is_file() else None
        if current == text:
            continue
        if current is not None and previous.get(str(path.relative_to(home))) != digest(current):
            raise ValueError(f"Preserve unmanaged changes: {path}")
        updates[path] = text
    for path, obj in settings(home,hooks).items():
        if path.is_symlink():
            raise ValueError(f"Unexpected settings link: {path}")
        if load(path) != obj:
            updates[path] = encode(obj)
    prior_links = previous.get("links", {})
    for path, target in links.items():
        if path.is_symlink() and path.resolve()==target:
            continue
        if path.is_symlink() and prior_links.get(str(path.relative_to(home))) == os.readlink(path):
            updates[path] = target
            continue
        if path.is_symlink() or path.exists():
            raise ValueError(f"Unmanaged path: {path}")
        updates[path] = target
    hashes = {str(f.relative_to(home)):digest(s) for f,s in files.items()}
    for entry in (*ROOT.glob("*.py"), ROOT/"agent-slot", *ROOT.glob("skills/*/SKILL.md")):
        hashes["source/"+str(entry.relative_to(ROOT))] = digest(entry.read_text())
    hashes["links"] = {str(p.relative_to(home)):str(target) for p,target in links.items()}
    if manifest.is_symlink():
        raise ValueError("Unexpected manifest link")
    if hashes != previous:
        updates[manifest] = encode(hashes)
    if apply:
        for path, content in updates.items():
            if isinstance(content,Path):
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_symlink():
                    path.unlink()
                path.symlink_to(content)
            else:
                write(path,content)
    return list(map(str,updates))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    args = cli.parse_args()
    changed = reconcile(Path.home(), not args.check)
    print(encode({"pending" if args.check else "changed":changed}))
    raise SystemExit(int(args.check and bool(changed)))

"""Read declarative project context, keeping source identity tied to the checkout."""
import json
import argparse
from pathlib import Path
import supervision
import subprocess
import sys

MAP = ".agents/context-map.json"
DOCS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".claude/CLAUDE.md")
PRIVATE = {".git", ".ssh", ".aws", ".gnupg", ".netrc", ".npmrc", "auth.json", "credentials.json"}
LISTS = {"read", "avoid_direct", "self_locked", "checks"}
GROUPS = {"areas", "topics"}


def local_docs(folder):
    home = Path.home()
    for name in DOCS:
        path = folder/name
        if path in (home/".claude/CLAUDE.md", home/".codex/AGENTS.md", home/".gemini/AGENTS.md"):
            continue
        if path.is_file() or path.is_symlink():
            yield path


def checkout(folder):
    lineage = (folder, *folder.parents)
    repo = next((p for p in lineage if (p/".git").exists()), None)
    if repo:
        return repo
    for parent in lineage:
        if parent == Path.home():
            break
        if (parent/MAP).is_file() or any(local_docs(parent)):
            return parent
    return folder


def main_tree(root):
    if not (root / ".git").is_file():
        return root
    result = subprocess.run(["git","-C",root,"rev-parse","--path-format=absolute","--git-common-dir"],
                            capture_output=True, text=True, timeout=3)
    common = Path(result.stdout.strip())
    if result.returncode or not result.stdout.strip():
        return None
    # Submodules and separate Git directories own their checkout, not the
    # directory above their metadata. Only ordinary linked worktrees inherit.
    return common.parent.resolve() if common.name == ".git" else root


def source(anchor, item):
    if not isinstance(item,str) or not item.strip() or Path(item).is_absolute() or ".." in Path(item).parts:
        raise ValueError("Expected a scoped relative reference")
    target = anchor / item
    canonical = target.resolve()
    for path in (target, canonical):
        if not path.is_relative_to(anchor):
            raise ValueError("Reference leaves its allowed project")
        for part in path.relative_to(anchor).parts:
            if part.casefold().startswith((".env", ".dev.vars")) or part.casefold() in PRIVATE:
                raise ValueError("Private files cannot be project instructions")
    return canonical


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate keys in project map")
    return obj


def read_map(path):
    if path.stat().st_size > 262144:
        raise ValueError("Oversized project map")
    config = json.loads(path.read_text(), object_pairs_hook=unique)
    if not isinstance(config,dict) or set(config) - LISTS - GROUPS - {"product", "topics_from"}:
        raise ValueError("Unknown project map structure")
    if not isinstance(config.get("product",""),str):
        raise ValueError("Invalid product label")
    if "topics_from" in config:
        owner = config["topics_from"]
        name = owner.removeprefix("../") if isinstance(owner,str) else ""
        if not name.strip() or name.startswith(".") or "/" in name:
            raise ValueError("Expected a child or sibling directory for topics")
    sequences = [config[key] for key in LISTS if key in config]
    for key in GROUPS:
        group = config.get(key,{})
        if not isinstance(group,dict):
            raise ValueError(f"Invalid {key} map")
        sequences.extend(group.values())
    for seq in sequences:
        if not isinstance(seq,list) or not all(isinstance(v,str) and v.strip() for v in seq):
            raise ValueError("Expected an array of nonempty strings")
    for area in config.get("areas",{}):
        if not area or Path(area).is_absolute() or ".." in Path(area).parts or str(Path(area))!=area:
            raise ValueError("Invalid project area")
    return config


def project(folder):
    root = checkout(folder)
    origin = main_tree(root)
    for base in dict.fromkeys([root,origin]):
        if base is None:
            continue
        candidate = base / MAP
        if candidate.is_file() or candidate.is_symlink():
            overlay = source(base,MAP)
            return root, origin, overlay, read_map(overlay)
    return root, origin, None, {}


def resolve(target):
    path = Path(target).expanduser().resolve()
    folder = next(p for p in (path, *path.parents) if p.is_dir())
    root, origin, overlay, config = project(folder)
    relative = path.relative_to(root)
    scopes = [root.joinpath(*relative.parts[:i]) for i in range(len(relative.parts)+1)]
    documents = [source(root,str(doc.relative_to(root))) for base in scopes for doc in local_docs(base)]
    owners = config.get("areas", {})
    match = max((area for area in owners if relative.is_relative_to(area)), key=lambda x:len(Path(x).parts),default=None)
    wanted = config.get("read", []) + (owners[match] if match else [])

    def reference(item):
        if not item.startswith("../"):
            return source(root,item)
        sibling, sep, ref = item[3:].partition("/")
        if not origin or not sep or sibling.startswith(".") or not sibling:
            raise ValueError("Cannot resolve sibling repository")
        base = source(origin.parent,sibling)
        if base.parent != origin.parent:
            raise ValueError("Invalid sibling directory")
        return source(base,ref)

    topics = {key:[str(reference(item)) for item in items] for key,items in config.get("topics",{}).items()}
    if "topics_from" in config:
        directory = reference(config["topics_from"] + "/.")
        shared = read_map(source(directory,MAP))
        if "topics_from" in shared or topics.keys() & shared.get("topics",{}).keys():
            raise ValueError("Nested or duplicate topic definitions")
        for key, items in shared.get("topics",{}).items():
            topics[key] = [str(source(directory,item)) for item in items]

    selected = dict.fromkeys(documents + [reference(item) for item in wanted])
    return dict(root=str(root), product=config.get("product"), map=str(overlay) if overlay else None,
                area=match, read=[str(p) for p in selected if p.is_file()],
                missing=[str(p) for p in selected if not p.is_file()],
                topics=topics,
                git_unavailable=origin is None, checks=config.get("checks",[]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", nargs="?", default=".")
    parser.add_argument("--key")
    parser.add_argument("--action", choices=("inspect","edit","prepare","present","request-choice"), default="edit")
    args = parser.parse_args()
    try:
        scope = supervision.read(supervision.current(args.key))
        result = resolve(args.target)
        if scope:
            result["supervision"] = scope
        refusal = supervision.restriction(scope, Path(args.target).expanduser(), args.action)
        if refusal:
            result["blocked"] = refusal
            print(json.dumps(result, ensure_ascii=False, indent=2))
            sys.exit(3)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"invalid_context":str(exc)}))
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(int(bool(result["missing"]) or result["git_unavailable"]))

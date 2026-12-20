"""Private, per-session limits while another session owns delivery."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


def session_key(client, identity):
    if not identity:
        return None
    return sha256(f"{client}/{identity}".encode()).hexdigest()


def current(key=None):
    native = session_key("codex", os.getenv("CODEX_THREAD_ID"))
    if native and key and key != native:
        raise ValueError("Session key differs from the active thread")
    return native or key


def location(key):
    if not re.fullmatch("[0-9a-f]{64}", key or ""):
        raise ValueError("Missing or invalid supervision session key")
    return Path.home()/".cache/shared-harness/supervision"/(key+".json")


def record(source, owner, paths):
    if not isinstance(source, str) or not isinstance(owner, str) or not source.strip() or not owner.strip():
        raise ValueError("Expected source and responsible session references")
    if not isinstance(paths, list) or not all(isinstance(p, str) and Path(p).is_absolute() for p in paths):
        raise ValueError("Use absolute process paths")
    return dict(source=source, owner=owner, paths=paths)


def read(key):
    if not key:
        return None
    try:
        with location(key).open() as source:
            raw = source.read(65537)
    except FileNotFoundError:
        return None
    if len(raw) > 65536:
        raise ValueError("Oversized supervision record")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.keys() != {"source","owner","paths"}:
        raise ValueError("Invalid private supervision record")
    return record(**data)


def restriction(scope, target, action):
    if not scope or action == "inspect":
        return None
    if action == "edit" and target is not None:
        canonical = Path(target).resolve()
        if any(canonical.is_relative_to(p) for p in scope["paths"]):
            return None
    return ("Supervision only. Leave delivery to " + scope["owner"] +
            ". Report the verified status or route the finding within your authority. Source " + scope["source"])


def save(key, scope, *, initial=False):
    """A concurrent discovery event must never replace a confirmed assignment."""
    path = location(key)
    payload = json.dumps(scope).encode()
    if len(payload) > 65536:
        raise ValueError("Oversized supervision record")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(payload)
    try:
        if initial:
            os.link(out.name, path)
        else:
            os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key")
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("--source", required=True)
    start.add_argument("--owner", required=True)
    start.add_argument("--write", action="append", default=[])
    start.add_argument("--replace-source")
    commands.add_parser("end")
    args = parser.parse_args()
    key = current(args.key)
    path = location(key)
    if args.command == "end":
        path.unlink(missing_ok=True)
        return
    if any(not p.strip() or not Path(p).expanduser().is_absolute() for p in args.write):
        raise ValueError("Specify absolute process paths")
    roots = sorted({str(Path(p).expanduser().resolve()) for p in args.write})
    if any(Path.home().is_relative_to(p) for p in roots):
        raise ValueError("Use narrow process paths")
    scope = record(args.source, args.owner, roots)
    prior = read(key)
    if prior == scope:
        return
    if prior and (args.replace_source != prior["source"] or prior["source"] == args.source):
        raise ValueError("Existing supervision limits differ. Check the original and new assignments.")
    save(key, scope, initial=prior is None)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None

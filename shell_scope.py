"""Constrain the whole supervised command, including subprocesses."""
from pathlib import Path
import os
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    # Isolated mode omits the script directory from the import path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import supervision


def prefix(key):
    return [sys.executable, "-I", "-B", str(Path(__file__).resolve()), key]


def lifecycle(key):
    return [*prefix(key)[:3], str(Path(supervision.__file__).resolve()), "--key", key]


def unwrap(text, key):
    """Only accept one directly quoted invocation. Never authorize a shell suffix."""
    try:
        parts = shlex.split(text)
    except ValueError:
        return None
    if not parts or shlex.join(parts) != text:
        return None
    if parts[:-1] == prefix(key):
        return parts[-1]
    control = lifecycle(key)
    if parts[:len(control)] == control and parts[len(control):][:1] in (["end"], ["start"]):
        return ""
    return None


def command(scope, scratch, text):
    roots = [Path(p) for p in scope["paths"]]
    if any(p.resolve() != p or Path.home().is_relative_to(p) for p in roots):
        raise ValueError("Process path changed. Reconcile the assignment.")
    shell = ["/bin/sh", "-c", text]
    if sys.platform == "darwin":
        writable = [Path("/dev/null"), scratch, *roots]
        params, filters = [], []
        for index, path in enumerate(writable):
            name = "P" + str(index)
            params.extend(["-D", name + "=" + str(path)])
            op = "subpath" if path.is_dir() else "literal"
            filters.append(f'({op} (param "{name}"))')
        policy = "(version 1)(allow default)(deny file-write*)(allow file-write* " + " ".join(filters) + ")"
        return ["/usr/bin/sandbox-exec", *params, "-p", policy, *shell]
    if sys.platform == "linux" and Path("/usr/bin/bwrap").is_file():
        cmd = ["/usr/bin/bwrap", "--die-with-parent", "--ro-bind", "/", "/", "--dev", "/dev"]
        for path in [scratch, *roots]:
            cmd.extend(["--bind", str(path), str(path)])
        return cmd + ["--", *shell]
    raise ValueError("No supported write sandbox. Use native inspection and scoped edit tools.")


def run(key, text):
    scope = supervision.read(supervision.current(key))
    if not scope:
        raise ValueError("No active supervision for this session")
    with TemporaryDirectory(prefix="shared-review-") as temp:
        scratch = Path(temp).resolve()
        env = dict(os.environ, TMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch))
        return subprocess.run(command(scope, scratch, text), env=env).returncode


if __name__ == "__main__":
    try:
        if len(sys.argv) == 1:
            key = supervision.current()
            if not supervision.read(key):
                raise ValueError("No current Codex assignment. Use the client session key.")
            print("Shell:", shlex.join(prefix(key)))
            print("Assignment:", shlex.join(lifecycle(key)))
            sys.exit(0)
        if len(sys.argv) != 3:
            raise ValueError("Expected the session key and one quoted command")
        sys.exit(run(*sys.argv[1:]))
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None

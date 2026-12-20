"""Codex adapter. Keep prompt text, patches and commands out of persisted state."""
import json
from pathlib import Path
import shlex
import sys

from events import shell_check
import shell_scope
import supervision


PATCH_PATHS = ("*** Add File: ", "*** Update File: ", "*** Delete File: ", "*** Move to: ")


def patch_check(scope, cwd, patch):
    found = False
    for line in patch.splitlines():
        if not line.startswith("***"):
            continue
        if line.strip() in ("*** Begin Patch", "*** End Patch", "*** End of File"):
            continue
        prefix = next((p for p in PATCH_PATHS if line.startswith(p)), None)
        if not prefix or not (name := line[len(prefix):].strip()):
            return "Cannot verify a supervised patch target."
        found = True
        target = cwd / name
        refusal = supervision.restriction(scope, target, "edit")
        if refusal or target.is_symlink():
            return refusal or "Use the canonical file path."
    if not found:
        return "Missing supervised patch targets."


def reminder(scope, key):
    notice = supervision.restriction(scope, None, "present")
    if scope["source"].startswith("pending-"):
        notice = ("Foreign thread opened. Read-only until you check the user's assignment. "
                  "For supervision register start with --replace-source " + scope["source"] +
                  ". For reference-only reading or your own work use end. ")
    return (notice + " A progress question does not transfer delivery. Do not present "
            "another session's work or collect its decision. Assignment controls: "
            + shlex.join(shell_scope.lifecycle(key)) + ". Scoped shell prefix: "
            + shlex.join(shell_scope.prefix(key)))


def evaluate(event, data):
    identity = data.get("session_id")
    key = supervision.session_key("codex", identity)
    if not key:
        raise ValueError("Missing session")
    scope = supervision.read(key)
    if event == "UserPromptSubmit":
        return None, reminder(scope, key) if scope else None
    name = data.get("tool_name", "")
    args = data.get("tool_input") or {}
    if name == "mcp__codex_app__read_thread":
        other = args.get("threadId")
        if not scope and other and other != identity:
            source = "pending-" + str(data.get("turn_id") or key)
            try:
                supervision.save(key, supervision.record(source, other, []), initial=True)
            except FileExistsError:
                pass
            scope = supervision.read(key)
        return None, reminder(scope, key) if scope else None
    if not scope:
        return None, None
    cwd = Path(data["cwd"])
    text = args.get("command", "")
    if name == "Bash":
        return shell_check(key, text, cwd), None
    if name == "apply_patch":
        return patch_check(scope, cwd, text), None
    return None, None


def response(event, data):
    try:
        deny, note = evaluate(event, data)
    except (KeyError, TypeError, AttributeError, ValueError, RuntimeError, OSError) as exc:
        message = f"Cannot verify supervision ({type(exc).__name__}). Check the session record."
        deny, note = (None, message) if event == "UserPromptSubmit" else (message, None)
    output = {"hookEventName": event}
    if deny:
        output.update(permissionDecision="deny", permissionDecisionReason=deny)
    elif note:
        output["additionalContext"] = note
    else:
        return {}
    return {"hookSpecificOutput": output}


if __name__ == "__main__":
    print(json.dumps(response(sys.argv[1], json.load(sys.stdin))))

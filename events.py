"""Native event adapters. No command or file contents persisted."""
import shlex
import shell_scope
import supervision
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from context import project, resolve
from subprocess import TimeoutExpired
from checks import violation, review_signals

CACHE = Path.home() / ".cache/shared-harness"
CODE = {".py",".js",".ts",".tsx",".jsx",".html",".scss",".css",".swift",".kt",".kts",
        ".rs",".go",".java",".mjs",".cjs",".rb",".sh",".c",".h",".cpp",".sql",".vue",".svelte",".xlf"}


def state(session, action, key=""):
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sqlite3.connect(CACHE / "events.db", timeout=1) as db:
        db.execute("CREATE TABLE IF NOT EXISTS work(id TEXT, tag TEXT, path TEXT, stamp REAL, PRIMARY KEY(id,tag,path))")
        db.execute("CREATE INDEX IF NOT EXISTS expire ON work(stamp)")
        db.execute("DELETE FROM work WHERE stamp < ?", (time.time()-604800,))
        if action == "stop":
            pending = [r[0] for r in db.execute("SELECT path FROM work WHERE id=? AND tag='edit'",(session,))]
            db.execute("DELETE FROM work WHERE id=? AND tag='edit'",(session,))
            return pending
        if action == "seen":
            return {r[0] for r in db.execute("SELECT path FROM work WHERE id=? AND tag='read'",(session,))}
        db.execute("INSERT OR REPLACE INTO work VALUES (?,?,?,?)",(session,action,key,time.time()))


def shell_check(session, text, location):
    if supervision.read(session):
        text = shell_scope.unwrap(text, session)
        if text is None:
            return ("Supervision is active. Use this exact prefix followed by one shell-quoted command: "
                    + shlex.join(shell_scope.prefix(session)) + ". For an assignment change only: "
                    + shlex.join(shell_scope.lifecycle(session)))
    return violation(text, cwd=location,lookup=lambda folder: project(folder)[3])


def evaluate(event, data, agy):
    if event in ("edit","read") and (data.get("error") or data.get("is_error")):
        return
    args = (data.get("toolCall",{}).get("args") if agy else data.get("tool_input")) or {}
    cwd = Path(data.get("cwd") or (data.get("workspacePaths") or [Path.cwd()])[0])
    identity = data.get("conversationId" if agy else "session_id") or str(cwd)
    session = supervision.session_key(agy, identity)
    if event == "stop":
        if data.get("stop_hook_active") or data.get("continuationActive") or data.get("terminationReason") not in (None,"","NO_TOOL_CALL"):
            return
        pending = state(session,"stop")
        if pending:
            return "Review the final diff and actual scoped check results once for " + ", ".join(pending) + ". Reuse valid results. State gaps."
        return
    if event == "command":
        location = cwd / Path(args.get("Cwd") or ".").expanduser()
        return shell_check(session, args.get("command") or args.get("CommandLine",""), location)
    raw = args.get("file_path") or args.get("TargetFile") or args.get("Path") or args.get("AbsolutePath")
    path = (cwd / raw).resolve() if raw else cwd
    if event == "before":
        refusal = supervision.restriction(supervision.read(session), path if raw else None, "edit")
        if refusal:
            return refusal
    if event == "read":
        if raw:
            state(session,"read",str(path))
        return
    if event == "edit":
        if raw and path.suffix in CODE:
            info = resolve(path)
            notices = review_signals(path, info.get("topics",{}))
            state(session, "edit", info["root"] + notices)
        return
    if event == "before" and (not raw or path.suffix not in CODE):
        return
    info = resolve(path)
    if event == "start":
        if data.get("conversationId" if agy else "session_id"):
            info["session_key"] = session
            if scope := supervision.read(session):
                info["supervision"] = scope
        return "Shared Harness · " + json.dumps({k:v for k,v in info.items() if k!="topics"},ensure_ascii=False)
    if event == "before":
        if info["git_unavailable"]:
            return "Git metadata is unavailable. Verify the assigned checkout before editing code."
        seen = state(session,"seen")
        missing = [name for name in info["read"] if name not in seen and name != str(path)]
        if info["missing"]:
            return "Check missing project sources or correct the map: " + ", ".join(info["missing"])
        if missing:
            return "Read these applicable project sources first: " + ", ".join(missing)
        parts = [args, *(args.get("Edits") or []), *(args.get("ReplacementChunks") or [])]
        keys = ("new_string","content","Replacement","Content","ReplacementContent","CodeContent")
        if path.suffix in (".css",".scss") and "no-deep" in info["checks"]:
            if any(re.search(r">>>|::ng-deep",part.get(k) or "") for part in parts for k in keys):
                return "Use the design system public API for styling."


def response(event, data, agy):
    try:
        message = evaluate(event, data, agy)
    except (ValueError, OSError, RuntimeError, TimeoutExpired, sqlite3.Error) as exc:
        message = f"Shared Harness could not verify project context ({type(exc).__name__}). Inspect the local map and checkout."
        if event in ("edit","read","stop"):
            print(message,file=sys.stderr)
            return {}
    if not message:
        return {}
    if event == "start":
        if agy:
            return {"injectSteps":[{"systemMessage":{"systemMessage":message}}]}
        return {"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":message}}
    if event == "stop":
        return {"decision":"continue" if agy else "block","reason":message}
    if agy:
        return {"decision":"deny","reason":message}
    return {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",
                                  "permissionDecisionReason":message}}


if __name__ == "__main__":
    print(json.dumps(response(sys.argv[2], json.load(sys.stdin), sys.argv[1]=="agy")))

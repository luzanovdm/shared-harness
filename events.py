"""Native event adapters. No command or file contents persisted."""
import shlex
import journal
import scope_list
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
from checks import invocations, violation, review_signals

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
        if action in ("seen", "signalled", "prompted"):
            tag = {"seen": "read", "signalled": "signal", "prompted": "prompt"}[action]
            return {r[0] for r in db.execute("SELECT path FROM work WHERE id=? AND tag=?",(session,tag))}
        db.execute("INSERT OR REPLACE INTO work VALUES (?,?,?,?)",(session,action,key,time.time()))


def shell_check(session, text, location):
    if supervision.read(session):
        text = shell_scope.unwrap(text, session)
        if text is None:
            return ("Supervision is active. Use this exact prefix followed by one shell-quoted command: "
                    + shlex.join(shell_scope.prefix(session)) + ". For an assignment change only: "
                    + shlex.join(shell_scope.lifecycle(session)))
    try:
        list(invocations(text))
    except ValueError as exc:
        return f"The command could not be parsed ({exc}). Balance its quotes, or save the script to a file and run that."
    return violation(text, cwd=location,lookup=lambda folder: project(folder)[3])


def handoff(key, args):
    data = scope_list.read(key)
    kind = args.get("subagent_type", "")
    text = args.get("prompt") or args.get("message") or ""
    if refusal := scope_list.review_refusal(key, data, kind, text):
        return refusal
    if text.startswith("Scope review ") or ("message" in args and len(text) < scope_list.SHORT_MESSAGE):
        return None
    if not data and kind not in scope_list.READ_ONLY and len(text) >= scope_list.SHORT_MESSAGE and "handoff" not in state(key, "prompted"):
        state(key, "prompt", "handoff")
        return scope_list.NO_LIST
    return scope_list.handoff_refusal(data, kind, text)


def question(key, args, path):
    """Return the owner's words once before a question. App buttons such as commit need no check."""
    buttons = args.get("actions") or []
    if not (args.get("ask") or args.get("questions")) or (buttons and all(b.get("action") for b in buttons)):
        return None
    words = journal.read(path)[1]
    mark = f"question {len(words)}"
    if not words or mark in state(key, "prompted"):
        return None
    state(key, "prompt", mark)
    return scope_list.BEFORE_QUESTION.format(words=journal.excerpt(words, 3000))


def reader_finished(key, data):
    path = data.get("agent_transcript_path")
    if not path or not scope_list.read(key):
        return
    scope_list.record_verdict(key, *journal.delegated(path))


def finish(key, data, agy):
    """Only an incomplete scope, or a file signal the client cannot show earlier, reopens a turn."""
    if agy:
        pending = state(key, "stop")
        return "Check once: " + ", ".join(pending) if pending else None
    scope = scope_list.read(key)
    if scope_list.reviewing(key, scope):
        return None
    notice, mark = scope_list.stop_notice(scope, data.get("last_assistant_message"))
    if notice:
        scope_list.save(key, dict(scope, told=mark))
    return notice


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
        return finish(session, data, agy)
    if event == "handoff":
        return handoff(session, args)
    if event == "question":
        return question(session, args, data.get("transcript_path"))
    if event == "verdict":
        return reader_finished(session, data)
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
            if notices and agy:
                state(session, "edit", info["root"] + notices)
            elif notices and str(path) not in state(session, "signalled"):
                state(session, "signal", str(path))
                return "Check once:" + notices
        return
    if event == "before" and (not raw or path.suffix not in CODE):
        return
    info = resolve(path)
    if event == "start":
        if data.get("conversationId" if agy else "session_id"):
            info["session_key"] = session
            if scope := supervision.read(session):
                info["supervision"] = scope
        notice = "Shared Harness · " + json.dumps({k:v for k,v in info.items() if k!="topics"},ensure_ascii=False)
        if data.get("source") == "compact" and not agy:
            words = journal.read(data.get("transcript_path"))[1]
            notice += "\n\n" + scope_list.after_compaction(scope_list.read(session), words)
        return notice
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
        if event in ("edit","read","stop","verdict"):
            print(message,file=sys.stderr)
            return {}
    if not message:
        return {}
    if event == "start":
        if agy:
            return {"injectSteps":[{"systemMessage":{"systemMessage":message}}]}
        return {"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":message}}
    if event == "edit":
        return {"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":message}}
    if event == "stop":
        return {"decision":"continue" if agy else "block","reason":message}
    if agy:
        return {"decision":"deny","reason":message}
    return {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",
                                  "permissionDecisionReason":message}}


if __name__ == "__main__":
    print(json.dumps(response(sys.argv[2], json.load(sys.stdin), sys.argv[1]=="agy")))

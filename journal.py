"""Read the owner's own words from a Claude Code journal. Nothing is copied to other storage."""
import json
import os
from pathlib import Path
import re

HUMAN = b'"kind":"human"'
NOTE = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
KICKOFF_LINES = 50


def locate(identity):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", identity or ""):
        return None
    root = Path.home() / ".claude/projects"
    return next(iter(root.glob(f"*/{identity}.jsonl")), None)


def current():
    return os.getenv("CLAUDE_CODE_SESSION_ID")


def content(entry):
    queued = entry.get("attachment") or {}
    if queued:
        return queued.get("origin"), queued.get("prompt") if queued.get("type") == "queued_command" else None
    return entry.get("origin"), (entry.get("message") or {}).get("content") if entry.get("type") == "user" else None


def plain(value):
    if isinstance(value, list):
        value = "\n".join(part.get("text", "") for part in value if part.get("type") == "text")
    return NOTE.sub("", value or "").strip()


def read(path):
    """Return the opening assignment and the messages a person typed, in order."""
    opening, words = "", []
    if not path or not Path(path).is_file():
        return opening, words
    with open(path, "rb") as stream:
        for number, line in enumerate(stream):
            early = number < KICKOFF_LINES and not opening and not words and b'"type":"user"' in line
            if HUMAN not in line and not early:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            origin, value = content(entry)
            text = plain(value)
            if not text or entry.get("isMeta") or entry.get("isCompactSummary") or entry.get("isSidechain"):
                continue
            if (origin or {}).get("kind") == "human":
                words.append(text)
            elif early and origin is None and not text.startswith("<"):
                opening = text
    return opening, words


def delegated(path):
    """Return the task a subagent received and its final report, sent as text or through the hand-back tool."""
    task = report = ""
    with open(path, "rb") as stream:
        for line in stream:
            entry = json.loads(line)
            value = (entry.get("message") or {}).get("content")
            if entry.get("type") == "user" and not task:
                task = plain(value)
            if entry.get("type") != "assistant" or not isinstance(value, list):
                continue
            for part in value:
                if part.get("type") == "text":
                    report = part["text"]
                elif part.get("type") == "tool_use" and part.get("name") == "SubagentHandback":
                    report = (part.get("input") or {}).get("message", "")
    return task, report


def squash(text):
    return " ".join(text.split()).casefold()


def said(words, quote):
    return len(squash(quote)) >= 8 and any(squash(quote) in squash(text) for text in words)


def excerpt(words, budget=5000, each=700):
    """Newest messages first within the budget, printed in their original order."""
    kept = []
    for text in reversed(words):
        line = "- " + (text if len(text) <= each else text[:each] + " […]").replace("\n", "\n  ")
        if budget < len(line):
            break
        budget -= len(line)
        kept.append(line)
    omitted = len(words) - len(kept)
    head = [f"({omitted} earlier messages are in the journal)"] if omitted else []
    return "\n".join([*head, *reversed(kept)])

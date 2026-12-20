"""Reproduce the same target under separate client sessions."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import events
import supervision


class Supervision(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        cache = patch.object(events, "CACHE", self.home / "cache")
        cache.start()
        self.addCleanup(cache.stop)
        self.process = self.home / "process"
        self.process.mkdir()
        self.output = self.home / "comparison.html"
        env = patch.dict(os.environ, HOME=str(self.home), CODEX_THREAD_ID="review")
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, program, *args, expected=0):
        script = Path(supervision.__file__).with_name(program + ".py")
        result = subprocess.run([sys.executable, script, *args], cwd=self.home,
                                text=True, capture_output=True, timeout=4)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return json.loads(result.stdout or "{}")

    def begin(self, *args):
        self.invoke("supervision", *args, "start", "--source", "request-1",
                    "--owner", "delivery", "--write", self.process)

    def test_status_does_not_transfer_delivery(self):
        self.begin()
        self.invoke("context", self.output, "--action", "inspect")
        refused = self.invoke("context", self.output, expected=3)
        self.assertIn("delivery", refused["blocked"])
        self.invoke("context", self.process / "policy.md")
        for action in ("prepare", "present", "request-choice"):
            self.invoke("context", self.process, "--action", action, expected=3)
        with patch.dict(os.environ, CODEX_THREAD_ID="delivery"):
            self.invoke("context", self.output)
            self.invoke("context", self.output, "--action", "request-choice")
        self.invoke("context", self.output, expected=3)
        self.invoke("supervision", "end")
        self.invoke("context", self.output)

    def test_path_escape_and_wrong_key(self):
        self.begin()
        alias = self.process / "linked"
        alias.symlink_to(self.home)
        self.invoke("context", alias / self.output.name, expected=3)
        self.invoke("context", self.home / "process-extra/file", expected=3)
        self.invoke("context", self.output, "--key", "0"*64, expected=2)

    def test_no_write_by_default(self):
        self.invoke("supervision", "start", "--source", "request-1", "--owner", "delivery")
        self.invoke("context", self.process / "notes.md", expected=3)

    def test_resume_cannot_silently_expand_assignment(self):
        self.begin()
        self.begin()
        change = ["--owner", "delivery", "--write", self.output]
        self.invoke("supervision", "start", "--source", "request-1", *change, expected=1)
        self.invoke("supervision", "start", "--source", "status", *change, expected=1)
        self.invoke("context", self.output, expected=3)
        self.invoke("supervision", "start", "--source", "request-2", "--replace-source",
                    "request-1", *change)
        self.invoke("context", self.output)
        self.invoke("context", self.process / "policy.md", expected=3)

    def test_native_adapters_bind_actual_session(self):
        with patch.dict(os.environ, CODEX_THREAD_ID=""):
            for agy in (False, True):
                field = "conversationId" if agy else "session_id"
                data = {field:"review", "cwd":str(self.home)}
                start = events.response("start", data, agy)
                raw = (start["injectSteps"][0]["systemMessage"]["systemMessage"] if agy
                       else start["hookSpecificOutput"]["additionalContext"])
                self.begin("--key", json.loads(raw.split(" · ", 1)[1])["session_key"])
                def edit(target, session):
                    payload = {**data, field:session, "tool_input":{"file_path":str(target)},
                               "toolCall":{"args":{"TargetFile":str(target)}}}
                    return events.response("before", payload, agy)
                self.assertIn("deny", json.dumps(edit(self.output, "review")))
                self.assertFalse(edit(self.output, "delivery"))
                self.assertFalse(edit(self.process / "policy.md", "review"))
                self.assertIn("deny", json.dumps(edit(self.home / "other.md", "review")))

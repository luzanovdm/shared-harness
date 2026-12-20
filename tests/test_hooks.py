"""Native hook dispatch, session separation and real child-process write limits."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import codex_hooks
import events
import install
import shell_scope
import supervision


class Hooks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.allowed = self.root / "assigned space"
        self.allowed.mkdir()
        self.outside = self.root / "comparison.html"
        env = patch.dict(os.environ, HOME=str(self.root), CODEX_THREAD_ID="reviewer")
        env.start()
        self.addCleanup(env.stop)
        self.key = supervision.current()
        self.scope = supervision.record("source", "owner", [str(self.allowed)])
        self.base = dict(cwd=str(self.root), session_id="reviewer", turn_id="one")

    def pre(self, name, args, **changes):
        payload = dict(self.base, tool_name=name, tool_input=args, **changes)
        return codex_hooks.response("PreToolUse", payload).get("hookSpecificOutput", {})

    def test_original_command_denied_without_context_lookup(self):
        supervision.save(self.key, self.scope)
        payload = {"command": "python3 - <<'PY'\nfrom pathlib import Path\n"
                   "Path('comparison.html').write_text('cards')\nPY"}
        self.assertEqual(self.pre("Bash", payload)["permissionDecision"], "deny")
        self.assertFalse(self.pre("Bash", payload, session_id="owner"))
        self.assertFalse(self.outside.exists())

    def test_cross_thread_defaults_to_inspection_and_survives_status(self):
        name = "mcp__codex_app__read_thread"
        self.assertFalse(self.pre(name, {"threadId":"reviewer"}))
        self.assertIn("additionalContext", self.pre(name, {"threadId":"owner"}))
        prior = supervision.read(self.key)
        self.assertEqual(prior["paths"], [])
        self.assertEqual(self.pre("Bash", {"command":"touch comparison.html"})["permissionDecision"], "deny")
        self.pre(name, {"threadId":"unrelated"})
        status = codex_hooks.response("UserPromptSubmit", dict(self.base, prompt="Progress?"))
        self.assertIn("additionalContext", status["hookSpecificOutput"])
        self.assertNotIn("Progress?", str(status))
        self.assertEqual(prior, supervision.read(self.key))
        start = [*shell_scope.lifecycle(self.key), "start", "--source", "request", "--owner",
                 "owner", "--replace-source", prior["source"], "--write", str(self.allowed)]
        self.assertFalse(self.pre("Bash", {"command":shlex.join(start)}))
        subprocess.run(start, check=True, timeout=3)
        self.assertEqual(supervision.read(self.key)["paths"], [str(self.allowed)])

    def test_whole_patch_checked_including_moves(self):
        supervision.save(self.key, self.scope)
        first = "*** Add File: assigned space/check.py\n+ok\n"
        def check(body):
            return self.pre("apply_patch", {"command":"*** Begin Patch\n"+body+"*** End Patch"})
        self.assertFalse(check(first))
        self.assertFalse(check(f"*** Update File: {self.allowed}/check.py\n@@\n-old\n+new\n"))
        self.assertEqual(check("*** Update File: ../../other\n")["permissionDecision"], "deny")
        for extra in ("*** Add File: comparison.html\n+Hi\n","*** Delete File: other\n",
                      "*** Move to: ../other\n","*** Unknown: other\n"):
            self.assertEqual(check(first + extra)["permissionDecision"], "deny")
        self.assertEqual(check("")["permissionDecision"], "deny")

    def test_wrapped_command_and_no_shell_suffix(self):
        supervision.save(self.key, self.scope)
        safe = shlex.join([*shell_scope.prefix(self.key), "cat 'file name'"])
        self.assertFalse(self.pre("Bash", {"command":safe}))
        for unsafe in (safe+"; touch other", safe+" > other",safe.replace(self.key,"0"*64),
                       shlex.join([*shell_scope.prefix(self.key), "git reset --hard"])):
            self.assertEqual(self.pre("Bash", {"command":unsafe})["permissionDecision"], "deny")

    def test_clients_use_same_shell_check(self):
        for agy in (True,False):
            key = supervision.session_key(agy, "probe")
            supervision.save(key, self.scope)
            def call(text):
                data = dict(self.base, session_id="probe", conversationId="probe",
                            tool_input={"command":text},toolCall={"args":{"CommandLine":text}})
                return events.response("command",data,agy)
            self.assertIn("deny",json.dumps(call("echo bad > comparison.html")))
            self.assertFalse(call(shlex.join([*shell_scope.prefix(key),"ls"])))

    @unittest.skipUnless(sys.platform == "darwin" or Path("/usr/bin/bwrap").is_file(),
                         "requires a native filesystem sandbox")
    def test_native_sandbox_blocks_shell_python_and_symlink_escape(self):
        supervision.save(self.key, self.scope)
        (self.allowed/"alias").symlink_to(self.root, target_is_directory=True)
        def run(text):
            cmd = [*shell_scope.prefix(self.key), text]
            self.assertFalse(self.pre("Bash", {"command":shlex.join(cmd)}))
            return subprocess.run(cmd,cwd=self.root,capture_output=True,timeout=6)
        good = run("echo checked > 'assigned space/result' && echo temp > \"$TMPDIR/file\"")
        self.assertEqual(good.returncode,0,good.stderr)
        self.assertEqual((self.allowed/"result").read_text(),"checked\n")
        for bad in ["echo bad > comparison.html", "sh -c 'touch comparison.html'",
                    "echo bad > 'assigned space/alias/comparison.html'",
                    "python3 - <<'PY'\nfrom pathlib import Path\nPath('comparison.html').write_text('cards')\nPY"]:
            result = run(bad)
            self.assertNotEqual(result.returncode,0,bad)
            self.assertFalse(self.outside.exists())

    def test_installed_codex_hook_preserves_user_entries(self):
        path = self.root / ".codex/hooks.json"
        path.parent.mkdir()
        old = {"matcher":"other","hooks":[{"type":"command","command":"other"}]}
        path.write_text(json.dumps({"hooks":{"PreToolUse":[old]}}))
        install.reconcile(self.root,True)
        self.assertFalse(install.reconcile(self.root))
        hooks = json.loads(path.read_text())["hooks"]
        self.assertEqual(hooks["PreToolUse"][0],old)
        supervision.save(self.key,self.scope)
        command = hooks["PreToolUse"][1]["hooks"][0]["command"]
        payload = dict(self.base,tool_name="Bash",tool_input={"command":"touch comparison.html"})
        reply = subprocess.run(shlex.split(command), input=json.dumps(payload),
                               capture_output=True,text=True,check=True,timeout=4)
        self.assertEqual(json.loads(reply.stdout)["hookSpecificOutput"]["permissionDecision"],"deny")

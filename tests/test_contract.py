from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import checks
import context
import events
import install


class Contract(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="test path ")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.cache = patch.object(events, "CACHE", self.dir / "cache")
        self.cache.start()
        self.addCleanup(self.cache.stop)

    def test_install(self):
        self.assertTrue(install.reconcile(self.dir,True))
        self.assertFalse(install.reconcile(self.dir))
        contents = [(self.dir / p).read_text() for p in install.RULES]
        self.assertEqual(len(set(contents)),1)
        for folder in (".claude", ".agents"):
            self.assertTrue((self.dir/folder/"skills/plan-change/SKILL.md").is_file())

    def test_collision_preflight(self):
        other = self.dir / ".claude/CLAUDE.md"
        other.parent.mkdir()
        other.write_text("mine")
        with self.assertRaises(ValueError):
            install.reconcile(self.dir,True)
        self.assertEqual(other.read_text(),"mine")
        self.assertFalse((self.dir/install.RULES[0]).exists())

    def test_external_settings(self):
        config = self.dir/".claude/settings.json"
        config.parent.mkdir()
        config.write_text('{"custom":42}')
        install.reconcile(self.dir,True)
        data = json.loads(config.read_text())
        self.assertEqual(data["custom"],42)
        del data["hooks"]["Stop"]
        config.write_text(json.dumps(data))
        self.assertEqual(install.reconcile(self.dir),[str(config)])
        install.reconcile(self.dir, True)
        self.assertFalse(install.reconcile(self.dir))

    def test_new_file_ownership(self):
        (self.dir/".git").mkdir()
        (self.dir/".agents").mkdir()
        config = {"areas":{"app":["app.md"],"app/data":["db.md"]}}
        (self.dir/context.MAP).write_text(json.dumps(config))
        target = self.dir/"app/data/new.sql"
        self.assertEqual(context.resolve(target)["missing"],[str(self.dir/"db.md")])
        (self.dir/"db.md").touch()
        self.assertEqual(context.resolve(target)["read"],[str(self.dir/"db.md")])
        self.assertIsNone(context.resolve(self.dir/"apps")["area"])

    def test_unmapped_directory(self):
        self.assertIsNone(context.resolve(self.dir)["product"])

    def test_guard(self):
        for bad in ("echo agent-slot && pnpm nx run a:test", "agent-slot ios 6 -- pnpm nx test a",
                    "agent-slot platform 60 -- pnpm nx test a && swift test", "git reset --hard",
                    "env X=abc ./gradlew test","pnpm exec nx affected -t lint"):
            self.assertTrue(checks.violation(bad),bad)
        for ok in ("pnpm nx show project a","agent-slot ios 10 -- swift test","echo 'swift test'"):
            self.assertIsNone(checks.violation(ok), ok)
        self.assertTrue(checks.violation("agent-slot ios 12 -- scripts/pkg-test.sh",(),["pkg-test.sh"]))

    def test_adapters(self):
        for agy in (True, False):
            info = dict(cwd=str(self.dir), session_id="aa", conversationId="bb")
            cmd = dict(info,tool_input={"command":"swift test"},toolCall={"args":{"CommandLine":"swift test"}})
            self.assertIn("deny",json.dumps(events.response("command",cmd,agy)))
            self.assertIn("Shared Harness",json.dumps(events.response("start",info,agy)))
            edit = dict(info,tool_input={"file_path":"main.ts"},toolCall={"args":{"Path":"main.ts"}})
            self.assertFalse(events.response("edit",edit,agy))
            self.assertFalse(events.response("stop",info,agy))
            (self.dir/"main.ts").write_text("\n"*303)
            shown = events.response("edit",edit,agy)
            self.assertEqual("responsibility" in json.dumps(shown), not agy)
            self.assertFalse(events.response("edit",edit,agy))
            self.assertEqual("decision" in events.response("stop",info,agy), agy)
            self.assertFalse(events.response("stop",info,agy))
            (self.dir/"main.ts").unlink()

    def test_before_edit(self):
        (self.dir / "AGENTS.md").touch()
        (self.dir / ".agents").mkdir()
        (self.dir / context.MAP).write_text('{"read":["spec.yaml"]}')
        (self.dir / "spec.yaml").touch()
        data = dict(cwd=str(self.dir),session_id="test",tool_input={"file_path":"example.ts","content":"Promise<Map<K, Set<V>>>"})
        self.assertIn("AGENTS.md", events.evaluate("before",data,False))
        events.evaluate("read",dict(data,tool_input={"file_path":"AGENTS.md"}),False)
        self.assertIn("spec.yaml", events.evaluate("before",data,False))
        events.evaluate("read",dict(data,tool_input={"file_path":"spec.yaml"}),False)
        self.assertIsNone(events.evaluate("before",data,False))

    def test_foreign_source(self):
        (self.dir / ".agents").mkdir()
        for value in ("/etc/passwd", "../../secret", ".env.local"):
            (self.dir / context.MAP).write_text(json.dumps({"read":[value]}))
            with self.assertRaises(ValueError):
                context.resolve(self.dir)

    def test_review_signals(self):
        path = self.dir / "view.ts"
        path.write_text("template: `" + "row\n" * 33 + "`" + "\n" * 303)
        signal = checks.review_signals(path,{})
        self.assertIn("template",signal)
        self.assertIn("responsibility",signal)
        self.assertIn("copy",checks.review_signals(self.dir/"a.xlf",{"copy":[]}))
        self.assertFalse(checks.review_signals(self.dir/"a.xlf",{}))

    def test_slot(self):
        binary = install.ROOT / "agent-slot"
        result = subprocess.run([binary,"general","3","--","printf","done"],env=dict(os.environ,HOME=str(self.dir)),
                                capture_output=True,timeout=5)
        self.assertEqual(result.stdout,b"done")
        self.assertEqual(result.returncode,0)

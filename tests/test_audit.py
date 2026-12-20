"""Boundary and adapter regressions from the independent audit."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import checks
import context
import events
import install


class Audit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.repo = self.home/"repo"
        self.repo.mkdir()
        self.mapping = self.repo/context.MAP
        self.mapping.parent.mkdir()
        self.payload = {"cwd":str(self.repo), "conversationId":"probe"}
        cache = patch.object(events, "CACHE", self.home/"cache")
        cache.start()
        self.addCleanup(cache.stop)

    def test_map_and_documents_verify_final_target(self):
        outside = self.home/"outside"
        outside.write_text("{}")
        for path in (self.mapping, self.repo/"AGENTS.md"):
            path.symlink_to(outside)
            with self.assertRaises(ValueError):
                context.resolve(self.repo)
            path.unlink()
        (self.repo/".env.private").touch()
        (self.repo/"spec.md").symlink_to(".env.private")
        self.mapping.write_text('{"read":["spec.md"]}')
        with self.assertRaises(ValueError):
            context.resolve(self.repo)

    def test_gitfile_reports_incomplete(self):
        (self.repo/".git").write_text("gitdir: missing")
        result = subprocess.run([sys.executable,context.__file__,self.repo],capture_output=True,timeout=5)
        self.assertTrue(json.loads(result.stdout)["git_unavailable"])
        self.assertNotEqual(result.returncode,0)

    def test_edited_target_in_another_repo(self):
        other = self.home/"other"
        (other/".agents").mkdir(parents=True)
        (other/context.MAP).write_text('{"avoid_direct":["tsc"]}')
        def run(**args):
            return events.evaluate("command", dict(self.payload,toolCall={"args":args}),True)
        self.assertIsNone(run(CommandLine="tsc"))
        self.assertTrue(run(CommandLine="tsc",Cwd=str(other)))
        self.assertTrue(run(CommandLine="cd ../other && pnpm exec tsc"))
        self.assertIsNone(run(CommandLine="cd ../other && cd ../repo && tsc"))

    def test_slot_syntax(self):
        self.assertTrue(checks.violation("PATH=/opt/bin:$PATH swift test"))
        self.assertTrue(checks.violation("agent-slot --mode run ios 20 -- pnpm nx test a"))
        self.assertIsNone(checks.violation("agent-slot --wait 1 ios 30 -- swift test"))
        self.assertTrue(checks.violation("agent-slot --mode run ios 30 -- git reset --hard"))
        self.assertIsNone(checks.violation("agent-slot --mode status ios 1"))
        self.assertTrue(checks.violation("git -C some-repo add --all"))

    def test_failed_events_and_alternate_inputs(self):
        doc=self.repo/"AGENTS.md"
        doc.touch()
        def fire(action, error="", **args):
            data=dict(self.payload, error=error, toolCall={"args":args})
            return events.evaluate(action,data,True)
        fire("read","missing",AbsolutePath=str(doc))
        self.assertTrue(fire("before",TargetFile="a.py"))
        fire("read",AbsolutePath=str(doc))
        self.assertIsNone(fire("before",TargetFile="a.py"))
        fire("edit","failed",TargetFile="a.py")
        self.assertIsNone(fire("stop"))
        self.mapping.write_text('{"checks":["no-deep"]}')
        self.assertTrue(fire("before",TargetFile="a.css",ReplacementChunks=[{"ReplacementContent":"::ng-deep"}]))
        self.assertTrue(fire("before",TargetFile="a.css",CodeContent=".x >>> .y"))
        self.assertTrue(fire("before",TargetFile="a.css",Edits=[{"Replacement":"::ng-deep"}]))
        self.assertIsNone(fire("before",TargetFile="a.ts",CodeContent="Promise<Map<A,Set<B>>>"))

    def test_duplicate_hook_with_extra_event(self):
        install.reconcile(self.home,True)
        path=self.home/".claude/settings.json"
        data=json.loads(path.read_text())
        data["hooks"]["Other"]=data["hooks"]["Stop"]
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            install.reconcile(self.home)

    def test_unknown_manifest_fields_are_diagnosed(self):
        for value in ['{"areas":{"../escape":[]}}','{"read":"spec"}','{"topics":null}','{"product":"x","read":[],"read":[]}']:
            self.mapping.write_text(value)
            with self.assertRaises(ValueError):
                context.resolve(self.repo)

    def test_home_policy_is_not_a_project(self):
        personal = self.home/".claude/CLAUDE.md"
        personal.parent.mkdir()
        personal.touch()
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(context.resolve(self.repo)["root"],str(self.repo))
            self.assertEqual(context.resolve(self.home)["read"],[])
            local = self.repo/".claude/CLAUDE.md"
            local.parent.mkdir()
            local.touch()
            self.assertEqual(context.resolve(self.repo/"child")["read"],[str(local)])

    def test_incomplete_bundle_cannot_be_installed(self):
        import shutil
        copy = self.home/"bundle"
        shutil.copytree(install.ROOT,copy,ignore=shutil.ignore_patterns("__pycache__"))
        (copy/"skills/plan-change/SKILL.md").unlink()
        with patch.object(install, "ROOT", copy), self.assertRaises(ValueError):
            install.reconcile(self.home, True)
        self.assertFalse((self.home/install.RULES[0]).exists())

    def test_invalid_map_is_repairable(self):
        self.mapping.write_text("{")
        def command(text):
            return events.response("command",dict(self.payload,tool_input={"command":text}),False)
        def write(path):
            return events.response("before",dict(self.payload,tool_input={"file_path":str(path)}),False)
        self.assertFalse(command("git status && cat .agents/context-map.json"))
        self.assertFalse(command("git --no-optional-locks -C . status"))
        self.assertFalse(command(f'python3 "{context.__file__}" .'))
        self.assertTrue(command("git status && git reset --hard"))
        self.assertTrue(command("swift test"))
        self.assertTrue(write("main.py"))
        self.assertFalse(write(self.mapping))
        self.mapping.write_text("{}")
        self.assertFalse(write("main.py"))

    def test_valid_separate_git_dir(self):
        separate = self.home/"owner/.git/modules/example"
        separate.parent.mkdir(parents=True)
        subprocess.run(["git","init","-q","--separate-git-dir",separate,self.repo],
                       check=True,timeout=5)
        self.assertEqual(context.main_tree(self.repo),self.repo)
        self.assertFalse(context.resolve(self.repo)["git_unavailable"])

    def test_single_topic_owner_is_scoped(self):
        owner = self.home/"docs"
        (owner/".agents").mkdir(parents=True)
        shared = owner/context.MAP
        shared.write_text('{"topics":{"copy":["style.md"]},"checks":["no-deep"]}')
        self.mapping.write_text('{"topics_from":"../docs","topics":{"work":["local.md"]}}')
        info=context.resolve(self.repo)
        self.assertEqual(info["topics"],{"copy":[str(owner/"style.md")],"work":[str(self.repo/"local.md")]})
        self.assertFalse(info["checks"])
        for invalid in ('{"topics":{"work":["a"]}}','{"topics_from":"../repo"}','{"topics":{"copy":["../private/a"]}}'):
            shared.write_text(invalid)
            with self.assertRaises(ValueError):
                context.resolve(self.repo)

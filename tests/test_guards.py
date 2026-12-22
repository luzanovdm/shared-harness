"""The same operation is refused in every spelling. Its harmless neighbour is accepted."""
import unittest

import checks


class Guards(unittest.TestCase):
    def test_every_spelling_is_refused(self):
        for bad in ("rm -r -f x", "rm -Rf x", "rm x -fr", "rm --recursive --force x", "/bin/rm -rfv x",
                    "git reset -q --hard", "git -c a=b reset --hard", "git --no-pager -C a reset --hard",
                    "git clean -xfd", "git clean -d --force", "git worktree add ../x", "git add -vA", "git add -- .",
                    "git push origin +main", "git push -uf origin main", "git push origin main --force",
                    "git commit -n -m x", "git commit -anm x", "git commit -m x --no-verify"):
            self.assertTrue(checks.violation(bad), bad)

    def test_wrapped_commands_are_refused(self):
        for bad in ("bash -c 'rm -rf x'", "bash -euo pipefail -c 'ls; git reset --hard'", "zsh -lc \"swift test\"",
                    "sh -c \"bash -c 'rm -rf x'\"", "eval 'rm -rf x'", "find . -name a -exec rm -rf {} +",
                    "ls | xargs -n 1 rm -rf", "for d in a b; do rm -rf $d; done", "if true; then swift test; fi",
                    "env -u A B=1 rm -rf x", "timeout -k 5 10 swift test", "nohup nice -n 5 swift test",
                    "command rm -rf x", "agent-slot general 5 -- rm -r -f x",
                    "agent-slot ios 5 -- bash -c 'rm -rf x'"):
            self.assertTrue(checks.violation(bad), bad)

    def test_neighbours_are_accepted(self):
        for ok in ("rm -r x", "rm -f x", "rm -- -rf", "git reset --soft HEAD~1", "git clean -nfd", "git clean -e f -n",
                   "git worktree list", "git add ./src/a.py", "git add .gitignore", "git push -u origin main",
                   "git commit -mnote", "git commit -uno -m x", "git commit -m '-n is a flag'", "git commit -m -n",
                   "git rm -rf --cached x", "command -v gradle", "bash -c 'ls -rf'", "bash run.sh -c 'rm -rf x'",
                   "echo rm -rf x", "find . -name '*.md' -exec cat {} +", "xargs -n 1 echo", "if true; then ls; fi",
                   "git --version", "agent-slot ios 60 -- bash -c 'swift test'"):
            self.assertIsNone(checks.violation(ok), ok)

    def test_unbalanced_inner_text_fails_closed(self):
        with self.assertRaises(ValueError):
            list(checks.invocations("bash -c \"echo it's\""))


if __name__ == "__main__":
    unittest.main()

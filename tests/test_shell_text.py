"""Documents and comments are text. Anything a shell may run stays checked."""
import unittest

import checks


class ShellText(unittest.TestCase):
    def test_inert_text_is_accepted(self):
        for ok in ("cat > a.md <<'E'\nit's fine\ngit reset --hard\nE\nls",
                   "python3 - <<\"E\"\nprint(\"it's\")\nE",
                   "git commit -F - <<E\nDon't run pnpm nx test a\nE",
                   "cat <<-E\n\tit's\n\tE",
                   "cat <<\\E\n$(it's)\nE",
                   "cat > a.py <<'E'\nprint(\"it's\")\nE\npython3 ./a.py",
                   "cat > run <<'E'\n#!/usr/bin/env python3\n# it's\nE\nchmod +x run; ./run",
                   "cat > a.md <<'E'\nit's rm -rf x\nE\n/usr/bin/grep it ./a.md",
                   "cat > a.md <<'E'\nit's\nE\ngit diff --stat -- docs/a.md",
                   "grep -r x . | head; cat > a.md <<'E'\nit's rm -rf x\nE\nfind . -name a",
                   "ls # it's a listing",
                   "cat <<A <<'B'\nit's\nA\ncan't\nB\npwd"):
            self.assertIsNone(checks.violation(ok), ok)

    def test_executed_text_stays_checked(self):
        for bad in ("cat > a <<'E'\nit's\nE\ngit reset --hard",
                    "bash <<'E'\ngit reset --hard\nE",
                    "cat <<'E' | sh\nrm -rf x\nE",
                    "cat > a.sh <<'E'\nrm -rf x\nE",
                    "cat <<E\n$(rm -rf x)\nE",
                    "cat > run <<'E'\nrm -rf x\nE\nchmod +x run; ./run",
                    "cat > run <<'E'\nrm -rf x\nE\nchmod 755 ./run",
                    "cat <<'E' > \"$D/run\"\nrm -rf x\nE\n\"$D/run\" now",
                    "tee /tmp/run <<'E'\n#!/bin/bash\ngit reset --hard\nE\ncd /tmp && A=1 ./run",
                    "cat > run <<'E'\nrm -rf x\nE\ntimeout 5 ./run",
                    "cat > run <<'E'\nrm -rf x\nE\n~/.local/bin/agent-slot general 5 -- ./run",
                    "cat > run <<'E'\nrm -rf x\nE\nif true; then . run; fi",
                    "echo '<<E'\nrm -rf x\nE",
                    "echo \"# note\"; rm -rf x",
                    "echo a#b; rm -rf x",
                    "cat <<<E\nrm -rf x\nE",
                    "echo $((1<<x))\nrm -rf y",
                    "ls # note\nswift test"):
            self.assertTrue(checks.violation(bad), bad)

    def test_unbalanced_code_fails_closed(self):
        with self.assertRaises(ValueError):
            list(checks.commands("echo it's"))


if __name__ == "__main__":
    unittest.main()

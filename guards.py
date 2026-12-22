"""Destructive operations as data. Flag order, grouping and spelling do not matter."""
import re
from typing import NamedTuple

DATA = "Preserve working data and use the approved scoped operation."
STAGE = "Stage explicit paths. git add -- PATHS also records deletions."
SAFEGUARDS = "Keep Git safeguards enabled."


class Guard(NamedTuple):
    command: tuple
    message: str
    flags: tuple = ()      # every group needs one of its spellings
    operand: str = ""      # or an operand that matches this pattern
    unless: tuple = ()
    values: str = ""       # short options that take the next word
    attached: str = ""     # short options with an optional attached value


COMMIT = {"values": "mFCct", "attached": "Su"}
GUARDS = (
    Guard(("rm",), DATA, flags=(("-r", "-R", "--recursive"), ("-f", "--force"))),
    Guard(("git", "reset"), DATA, flags=(("--hard",),)),
    Guard(("git", "clean"), DATA, flags=(("-f", "--force"),), unless=("-n", "--dry-run"), values="e"),
    Guard(("git", "worktree"), DATA, operand=r"add$"),
    Guard(("git", "add"), STAGE, flags=(("-A", "--all"),)),
    Guard(("git", "add"), STAGE, operand=r"\./?$"),
    Guard(("git", "push"), SAFEGUARDS, flags=(("-f", "--force", "--no-verify"),), values="o"),
    Guard(("git", "push"), SAFEGUARDS, operand=r"\+", values="o"),
    Guard(("git", "commit"), SAFEGUARDS, flags=(("-n", "--no-verify"),), **COMMIT),
)


def options(words, values="", attached=""):
    """Separate flags from operands, letter by letter for short ones."""
    flags, operands, index = set(), [], 0
    while index < len(words):
        word = words[index]
        if word == "--":
            operands += words[index + 1:]
            break
        if word.startswith("--"):
            flags.add(word.split("=", 1)[0])
        elif word.startswith("-") and len(word) > 1:
            for place, letter in enumerate(word[1:], 2):
                flags.add("-" + letter)
                if letter in values:
                    index += place == len(word)
                    break
                if letter in attached:
                    break
        else:
            operands.append(word)
        index += 1
    return flags, operands


def refusal(cmd):
    for guard in GUARDS:
        size = len(guard.command)
        if cmd[:size] != guard.command:
            continue
        flags, operands = options(cmd[size:], guard.values, guard.attached)
        if flags & set(guard.unless):
            continue
        if guard.flags and all(flags & set(group) for group in guard.flags):
            return guard.message
        if guard.operand and any(re.match(guard.operand, word) for word in operands):
            return guard.message
    return None

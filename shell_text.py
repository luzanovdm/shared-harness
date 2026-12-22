"""Separate shell code from inert text, so prose in a document is not read as commands."""
import re

HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_]\w*))")
SHELL = re.compile(r"\b(?:ba|z|da|k|c|tc|fi|s)?sh\b|\beval\b|\bsource\b")
SUBSTITUTION = re.compile(r"\$\(|`")
WORD = r"""((?:"[^"\n]*"|'[^'\n]*'|[^\s;&|()<>"'])+)"""
TARGET = re.compile(r"(?:>[>|]?[ \t]*|\btee[ \t]+(?:-a[ \t]+)?)" + WORD)
PREFIX = (r"(?:(?:\w+=\S*|env|exec|nohup|time|command|then|do|else|xargs|timeout[ \t]+\S+"
          r"|(?:\S*/)?agent-slot\b[^\n;&|]*?[ \t]--)[ \t]+)*")
STARTED = re.compile(r"(?:^|[\n;&|({])[ \t]*" + PREFIX + WORD)
DOT = re.compile(r"(?:^|[\n;&|({])[ \t]*" + PREFIX + r"\.[ \t]")
CHMOD = re.compile(r"\bchmod\b([^\n;&|]*)")
FOREIGN = re.compile(r"#!(?!.*\b(?:ba|z|da|k|c|tc|fi)?sh\b)")


def body(text, start, mark):
    """Return the span of a here-document, or None when it is not terminated."""
    dash, *names = mark.groups()
    word = next(name for name in names if name)
    position = start
    while position < len(text):
        end = text.find("\n", position)
        end = len(text) if end < 0 else end
        line = text[position:end]
        if (line.lstrip("\t") if dash else line) == word:
            return position, min(end + 1, len(text))
        position = end + 1
    return None


def split(text):
    """Return code without comments, and here-document bodies with their expansion flag."""
    code, bodies, waiting = [], [], []
    quote, fresh, index = "", True, 0
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'":
            code.append(text[index:index + 2])
            index, fresh = index + 2, False
            continue
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and fresh:
            end = text.find("\n", index)
            index = len(text) if end < 0 else end
            continue
        elif text.startswith("<<<", index):
            code.append("<<<")
            index += 3
            continue
        elif mark := HEREDOC.match(text, index):
            waiting.append(mark)
            code.append(mark.group())
            index, fresh = mark.end(), False
            continue
        elif char == "\n" and waiting:
            code.append(char)
            index += 1
            for mark in waiting:
                span = body(text, index, mark)
                if span is None:
                    return text, []
                expands = mark.group(4) is not None and "\\" not in mark.group()
                bodies.append((text[index:span[0]], expands))
                index = span[1]
            waiting, fresh = [], True
            continue
        code.append(char)
        fresh = not quote and char in " \t\n;&|()"
        index += 1
    return "".join(code), bodies


def name(word):
    return re.sub(r"[\"']", "", word).rsplit("/", 1)[-1]


def launched(code):
    """A saved document runs when its file is made executable or started by path."""
    saved = {name(word) for word in TARGET.findall(code)}
    started = {name(word) for word in STARTED.findall(code) if "/" in word}
    marked = {name(word) for words in CHMOD.findall(code) for word in words.split()}
    return bool(saved & (started | marked))


def executable(text):
    """Keep a document only when a shell may run it or its substitutions."""
    code, bodies = split(text)
    runs = bool(SHELL.search(code) or DOT.search(code))
    script = launched(code)
    kept = [content for content, expands in bodies if runs or (script and not FOREIGN.match(content))
            or (expands and SUBSTITUTION.search(content))]
    return "\n".join([code, *kept])

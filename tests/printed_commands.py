"""Find the commands in a text and let the real parsers read them. Used by the tests; it runs nothing.

A placeholder is <SOMETHING> or a word in capitals such as FILE. A parser accepts it in place of any value.
"""
import argparse
from collections.abc import Callable, Iterator
import importlib
from pathlib import Path
import re
import shlex
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(folder) for folder in (ROOT, ROOT / "tools", ROOT / "packaging") if str(folder) not in sys.path]

from archivist_harness import cli  # noqa: E402

GAP = "‹gap›"
OMITTED = {"...", "…"}
_BLOCK = re.compile(r"^[ \t]*```[^\n]*\n(.*?)^[ \t]*```", re.MULTILINE | re.DOTALL)
_START = r"(?:uvx\s+--from\s+\S+\s+)?(?:archivist(?=\s)|python3?\s+(?:-B\s+)?(?:-m\s+archivist_harness|tools/|packaging/))"
_COMMAND = re.compile(rf"(?:\$\s+)?({_START}.*)", re.DOTALL)
_PLACEHOLDER = re.compile(rf".*{GAP}.*|[A-Z][A-Z]+(?:[ ,-]+[A-Z]+)*", re.DOTALL)


def commands_in(text: str) -> Iterator[tuple[str, bool]]:
    """(command, complete). A command that is only named inside a sentence may leave out its options."""
    for block in _BLOCK.findall(text):
        for line in re.sub(r"\\\n\s*", " ", block).splitlines():
            spans = re.findall(r"`([^`]+)`", line)
            for part in spans or re.split(r"&&|\|\|", line):
                if found := _COMMAND.fullmatch(part.strip()):
                    yield found[1], not spans
    for span in re.findall(r"`([^`]+)`", _BLOCK.sub("", text)):
        for part in re.split(r"&&|\|\|", " ".join(span.split())):
            if found := _COMMAND.fullmatch(part.strip()):
                yield found[1], False


def words(command: str) -> list[str]:
    """The words as the shell sees them, without a comment and without what follows a pipe."""
    lexer = shlex.shlex(re.sub(r"<[^<>\n]+>", GAP, command), posix=True, punctuation_chars="|;<>&")
    lexer.whitespace_split, lexer.commenters = True, "#"
    out: list[str] = []
    for word in lexer:
        if word and set(word) <= set("|;<>&"):
            break
        out.append(word)
    return out[3:] if out[0] == "uvx" else out


class _Read(BaseException):
    """The parser accepted the command."""


class _Refused(BaseException):
    """The parser did not accept it."""


def program(parts: list[str]) -> tuple[Callable[[list[str]], int], list[str]]:
    """The function behind a command, and its arguments."""
    if parts[0] == "archivist":
        return cli.main, parts[1:]
    parts = [w for w in parts[1:] if w != "-B"]
    if parts[0] == "-m":
        return cli.main, parts[2:]
    if not (ROOT / parts[0]).is_file():
        raise _Refused(f"{parts[0]} does not exist")
    return importlib.import_module(Path(parts[0]).stem).main, parts[1:]


def problem_with(command: str, complete: bool = True) -> str:
    """Why the parser refuses this command, or "" when it accepts it."""
    parts = words(command)
    if parts[-1] == "mcp" or "tools/archivist_mcp.py" in parts:
        return ""  # a server without options
    complete = complete and not OMITTED & set(parts)
    keep_value, keep_check, keep_parse = argparse.ArgumentParser._get_value, argparse.ArgumentParser._check_value, argparse.ArgumentParser.parse_args

    def value(parser, action, text):
        return text if _PLACEHOLDER.fullmatch(text) else keep_value(parser, action, text)

    def check(parser, action, given):
        if not (isinstance(given, str) and _PLACEHOLDER.fullmatch(given)):
            keep_check(parser, action, given)

    def read_only(parser, *args, **kwargs):
        keep_parse(parser, *args, **kwargs)
        raise _Read

    def refuse(parser, message):
        raise _Refused(message)

    try:
        with mock.patch.multiple(argparse.ArgumentParser, _get_value=value, _check_value=check, parse_args=read_only, error=refuse):
            main, rest = program(parts)
            main([w for w in rest if w not in OMITTED and w != "--help"])
    except _Read:
        return ""
    except _Refused as exc:
        # argparse names missing options only after it has read all the others.
        needs_more = str(exc).startswith("the following arguments are required")
        return "" if GAP in str(exc) or needs_more and (not complete or "--help" in parts) else str(exc)
    return "no parser read it"

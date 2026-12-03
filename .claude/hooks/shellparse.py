"""Split shell commands into the commands they run, for the PreToolUse guards.

Shared by guard.py (raw data) and git_guard.py (branches, worktrees, dangerous
commands). It is a best-effort reader, not a full shell: anything it misses is
still caught by the GitHub checks. Commands wrapped in `bash -c '...'`
(or sh, zsh, dash, ksh, fish) and `eval` are read too (BUG-006,
decision 0007).
"""
import os
import re
import shlex
from pathlib import Path
from typing import Iterator

SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", ";;", "|&"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&"}
INPUT_OPERATORS = {"<", "<<", "<<-", "<<<"}
# Words that come before the real command: shell keywords and command wrappers.
PREFIXES = {"command", "nohup", "exec", "then", "do", "else", "elif", "if", "while", "until",
            "{", "}", "!", "builtin"}
# Wrappers whose options are skipped; options listed here also take a value.
WRAPPER_VALUE_OPTIONS = {
    "sudo": {"-u", "-g", "-U", "-C", "-h", "-p", "-r", "-t", "-D", "-R", "-T"},
    "env": {"-u", "-C", "-S"},
    "nice": {"-n"},
    "time": {"-f", "-o"},
    "ionice": {"-c", "-n", "-p"},
    "timeout": {"-s", "-k"},
}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
# Shell options that take a value, so the value is not mistaken for the -c command.
SHELL_VALUE_OPTIONS = {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}
FISH_VALUE_OPTIONS = {"-C", "--init-command", "-d", "--debug", "-o", "--debug-output"}
# How deep wrapped commands are read; a deeper one is judged as it stands.
MAX_WRAP_DEPTH = 8


GIT_BASH_DRIVE = re.compile(r"/([A-Za-z])(?=/|$)/?")


def from_git_bash(path_text: str, windows: bool | None = None) -> str:
    """A Git Bash drive path (/c/Users/me) as a Windows one (C:/Users/me); others unchanged.

    Git Bash, the shell behind Claude Code's Bash tool on Windows, writes drive
    paths that way, and pathlib on Windows would read /c/Users as C:\\c\\Users
    (BUG-004). Only done on Windows: on Linux /c is an ordinary folder.
    """
    if not (os.name == "nt" if windows is None else windows):
        return path_text
    drive = GIT_BASH_DRIVE.match(path_text)
    return f"{drive.group(1).upper()}:/{path_text[drive.end():]}" if drive else path_text


def absolute(base: Path, path_text: str, cwd: Path | None = None) -> Path:
    """path_text as a resolved absolute path, relative paths taken from cwd (default base)."""
    path = Path(from_git_bash(os.path.expanduser(path_text)))
    if not path.is_absolute():
        path = Path(cwd or base) / path
    return path.resolve(strict=False)


WORD_BREAKS = set(" \t\r\n;&|()<>")
DRIVE_PATH = re.compile(r"[A-Za-z]:\\")


def _keep_drive_backslashes(line: str) -> str:
    """Double the backslashes of unquoted Windows drive paths so shlex keeps them.

    In a POSIX shell an unquoted backslash escapes the next character, so shlex
    reads C:\\Users\\me as C:Usersme. Commands given on Windows use such paths
    (BUG-003), so in a word that starts with a drive letter ('C:\\', also after
    '=') a backslash is a path separator, except before whitespace, where it
    still escapes the space. Quoted text and every other word are left alone:
    shlex already keeps backslashes in quotes unless they escape a quote.
    """
    out, quote, in_path, i = [], None, False, 0
    while i < len(line):
        ch = line[i]
        if quote:
            if quote == '"' and ch == "\\" and i + 1 < len(line):
                out.append(line[i:i + 2])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in WORD_BREAKS:
            in_path = False
        elif ch == "\\":
            following = line[i + 1:i + 2]
            if in_path and following and not following.isspace():
                out.append("\\\\")
                i += 1
                continue
            out.append(line[i:i + 2])
            i += 2
            continue
        elif (i == 0 or line[i - 1] in WORD_BREAKS or line[i - 1] == "=") and DRIVE_PATH.match(line, i):
            in_path = True
        out.append(ch)
        i += 1
    return "".join(out)


def tokens(line: str) -> list[str]:
    """Shell words of one line. Like bash, '#' starts a comment only at the start of a word."""
    line = _keep_drive_backslashes(line)
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        found = list(lexer)
    except ValueError:
        found = line.split()
    for i, token in enumerate(found):
        if token.startswith("#"):
            return found[:i]
    return found


def _heredoc_end_word(line_tokens: list[str]) -> str | None:
    """The word that ends a heredoc started on this line (only an unquoted '<<' counts)."""
    for i, token in enumerate(line_tokens[:-1]):
        if token == "<<":
            return line_tokens[i + 1].lstrip("-") or None
    return None


def command_lines(command: str) -> list[list[str]]:
    """Tokens of each command line, with heredoc bodies left out (their text is data)."""
    lines = []
    ending = None
    for line in command.split("\n"):
        if ending is not None:
            if line.lstrip("\t") == ending:
                ending = None
            continue
        line_tokens = tokens(line)
        lines.append(line_tokens)
        ending = _heredoc_end_word(line_tokens)
    return lines


def segments(line_tokens: list[str]) -> list[list[str]]:
    """Split one line's tokens at ; && || | & ( ) into separate commands."""
    found, current = [], []
    for token in line_tokens:
        if token in SEPARATORS:
            found.append(current)
            current = []
        else:
            current.append(token)
    found.append(current)
    return [s for s in found if s]


def strip_prefixes(words: list[str]) -> list[str]:
    """Drop shell keywords, VAR=value settings and wrappers like sudo, keeping the real command."""
    while words:
        first = os.path.basename(words[0])
        if words[0] in PREFIXES or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            words = words[1:]
        elif first in WRAPPER_VALUE_OPTIONS:
            value_options = WRAPPER_VALUE_OPTIONS[first]
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[2:] if words[0] in value_options else words[1:]
            if first == "timeout" and words:
                words = words[1:]  # the duration
        else:
            break
    return words


def command_words(segment: list[str]) -> list[str]:
    """The words of one command with redirections and their targets removed, prefixes stripped."""
    words = []
    skip_next = False
    for token in segment:
        if skip_next:
            skip_next = False
        elif token in REDIRECTS or token in INPUT_OPERATORS:
            skip_next = True
        else:
            words.append(token)
    return strip_prefixes(words)


def redirect_targets(segment: list[str]) -> list[str]:
    """Files this command writes to with > or >>."""
    return [segment[i + 1] for i, token in enumerate(segment[:-1]) if token in REDIRECTS]


def wrapped_command(words: list[str]) -> str | None:
    """The command text a shell runs for `bash -c '<text>'` or `eval <words>`, else None.

    For a shell, `-c` (alone or in a group like `-lc`) means the first word after
    the options is a command to run; fish also takes `--command`.
    """
    if not words:
        return None
    name = os.path.basename(words[0]).lower().removesuffix(".exe")
    if name == "eval":
        return " ".join(words[1:]) or None
    if name not in SHELLS:
        return None
    value_options = FISH_VALUE_OPTIONS if name == "fish" else SHELL_VALUE_OPTIONS
    runs_text, args = False, words[1:]
    while args:
        arg = args[0]
        if arg == "--":
            args = args[1:]
            break
        if arg in value_options:
            args = args[2:]
            continue
        if arg.startswith("--command="):
            return arg.partition("=")[2] or None
        if arg == "--command" or (arg.startswith("-") and not arg.startswith("--") and "c" in arg[1:]):
            runs_text = True
        elif arg[:1] not in "-+" or arg in {"-", "+"}:
            break
        args = args[1:]
    return args[0] if runs_text and args else None


def iter_commands(project: Path, command: str,
                  start_cwd: Path | None = None) -> Iterator[tuple[list[str], list[str], Path | None]]:
    """Yield (segment tokens, command words, folder it runs in) for each command.

    `cd` commands are followed, so later commands are judged in the right folder;
    the `cd` itself is not yielded. A wrapped command (`bash -c '...'`, `eval ...`)
    is yielded, then each command inside it. A `cd` inside `eval` carries on to
    later commands, as in a shell; one inside `bash -c` stays in that shell.
    """
    yield from _walk(project, command, start_cwd, {"cwd": start_cwd, "stack": []}, 0)


def _walk(project: Path, command: str, start_cwd: Path | None, state: dict,
          depth: int) -> Iterator[tuple[list[str], list[str], Path | None]]:
    for line_tokens in command_lines(command):
        for segment in segments(line_tokens):
            words = command_words(segment)
            if words[:1] in (["cd"], ["pushd"]):
                if words[0] == "pushd":
                    state["stack"].append(state["cwd"])
                target = os.path.expandvars(words[1]) if len(words) > 1 else ""
                state["cwd"] = (absolute(project, target, state["cwd"])
                                if target and "$" not in target else start_cwd)
                continue
            if words[:1] == ["popd"]:
                state["cwd"] = state["stack"].pop() if state["stack"] else start_cwd
                continue
            yield segment, words, state["cwd"]
            inner = wrapped_command(words) if depth < MAX_WRAP_DEPTH else None
            if inner is not None:
                is_eval = os.path.basename(words[0]) == "eval"
                inner_state = state if is_eval else {"cwd": state["cwd"], "stack": []}
                yield from _walk(project, inner, start_cwd if is_eval else state["cwd"],
                                 inner_state, depth + 1)

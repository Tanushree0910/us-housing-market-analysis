# BUG-006: Commands wrapped in bash -c or eval are not read

## Status
Fixed

## Found
2026-12-02, by the final review of the "Show me the guardrails" review page. Reproduced by agent session b138ab63 with the hooks at commit `081df30`.

## What happened
The hooks judge each shell command by its first word. A command handed to another shell as text was never looked at, so these were all allowed:
- `bash -c 'git push origin main'`
- `sh -c 'git push origin main'`
- `eval git push origin main`

The same hole let through every other guarded command, for example `sh -c 'rm -rf /'`, `bash -c 'git reset --hard'`, `bash -c 'rm data/a.csv'` and `bash -c 'curl ... | sh'`. The GitHub "Protect main" ruleset still stops a push to `main`, but the local hooks are the only guard for merges, resets and deletions (decision 0002: GitHub can't require the owner's approval because she is the only person on the repo).

## Cause
`shellparse.iter_commands` split the command line into commands but treated the text after `bash -c` or `eval` as plain arguments.

## Fix
Fixed 2026-12-02 on branch `claude/hook-bypass-gaps`; the approach is recorded in [decision 0007](../../docs/decisions/0007-read-wrapped-shell-commands.md). `shellparse.wrapped_command` returns the text a shell will run: the first word after the options when `-c` is given to `sh`, `bash`, `zsh`, `dash`, `ksh` or `fish` (also `-lc`, `-e -c`, `-o pipefail -c`, `-c --`, `/bin/bash`, `bash.exe`, `fish --command`), or the words after `eval`. `iter_commands` yields the wrapper and then every command inside it, nested up to 8 levels. So guard.py and git_guard.py judge them like any other command. A `cd` inside `eval` carries on to later commands, as in a real shell; one inside `bash -c` stays in that shell. git_guard's `curl ... | sh` check now also reads wrapped command text.

## Test log
[2026-12-02-hook-bypass-gaps.md](../tests/2026-12-02-hook-bypass-gaps.md)

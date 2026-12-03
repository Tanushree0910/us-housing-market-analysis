# Test: Hooks catch shell writes to the constitution, wrapped commands and gh api merges

## What was tested
The fixes for three hook bypasses found by the "Show me the guardrails" review:
- [BUG-005](../bugs/BUG-005-shell-writes-to-constitution-not-caught.md): shell writes to `CONSTITUTION.md` (`.claude/hooks/guard.py`).
- [BUG-006](../bugs/BUG-006-wrapped-commands-not-read.md): commands wrapped in `bash -c` / `sh -c` / `eval` (`.claude/hooks/shellparse.py`, `.claude/hooks/git_guard.py`).
- [BUG-007](../bugs/BUG-007-gh-api-merge-not-caught.md): merges through `gh api` (`.claude/hooks/git_guard.py`).

Tested on the owner's Windows 11 PC (Python 3.12.10), in the worktree `.worktrees/hook-bypass-gaps` on branch `claude/hook-bypass-gaps`, based on `main` at `081df30`.

## How
1. Added 14 tests before changing any hook (commit `2aa10c1`). No existing test was changed.
   - `tests/test_hooks.py` `GuardConstitutionShellTests` (4 tests): 17 shell writes to `CONSTITUTION.md` ask, including `echo x >> CONSTITUTION.md`, `sed -i s/a/b/ CONSTITUTION.md`, `tee -a`, `cp`/`mv`/`rm`/`truncate`, `git rm`/`git mv`, `perl -pi`, `curl -o`, a path through `cd docs && ... ../CONSTITUTION.md`, the worktree copy and `sh -c '...'`. Reads, quoted mentions, `docs/CONSTITUTION.md` and a constitution outside the repo stay allowed. A raw-data deny wins over the ask. The reason cites Article 6.
   - `tests/test_hooks.py` `GuardWrappedCommandTests` (2 tests): `bash -c`, `sh -c`, `eval` and nested `bash -c "bash -c '...'"` raw-data deletes are denied; `bash -c 'head data/a.csv'`, `eval echo rm data/a.csv` and `bash script.sh` are allowed.
   - `tests/test_git_guard.py` `WrappedCommandTests` (5 tests): 15 wrapped forms of a push to `main` are denied (`bash -c`, `sh -c`, `zsh -c`, `eval` quoted and unquoted, `-lc`, `-e -c`, `-o pipefail -c`, `-c --`, `/bin/bash`, `sudo bash -c`, `env ... sh -c`, nested shells, `eval` inside `bash -c`, a force-push). Wrapped `rm -rf /`, `curl | sh`, `git filter-branch` and `gh repo delete` are denied. A wrapped commit in the main folder is denied, also through `cd` inside `bash -c` and `eval cd ...; git commit`. Wrapped `git reset --hard`, `rm -rf sql/old`, `git merge` and `gh pr merge` ask. Wrapped `git status`, `echo git push origin main`, a push of a feature branch, `bash script.sh`, `eval "$(ssh-agent -s)"`, bare `bash -c` and `eval`, and `bash -c 'cd <main>' && git commit` (the `cd` stays in the inner shell) are allowed.
   - `tests/test_git_guard.py` `GhApiMergeTests` (3 tests): 13 `gh api` merges ask: `PUT .../pulls/5/merge` (with `-X PUT`, `-XPUT`, `--method PUT`, `--method=PUT`, fields only, a full URL, a leading `/`, placeholders), `POST .../merges` (fields, `-X POST`, `--input`), the GraphQL mutations `mergePullRequest`, `enablePullRequestAutoMerge` and `mergeBranch`, and `bash -c 'gh api ... merge'`. Reads stay allowed: GET on `pulls/5/merge`, other PR endpoints, a PR title `PATCH`, a branch named `merge-fix`, GraphQL queries (also one reading `mergeable`), `gh pr view`. The reason cites Article 5.
2. Before the fix, `python -m unittest tests.test_hooks tests.test_git_guard`: 88 tests, 7 failures and 2 errors, all in the new tests. Each failure was the gap itself, for example `None != 'ask' : echo x >> CONSTITUTION.md`, `None != 'deny' : bash -c 'git push origin main'` and `None != 'ask' : gh api -X PUT repos/o/r/pulls/5/merge`. The new "stays allowed" tests already passed.
3. Applied the fixes, then `python -m unittest discover -s tests -t .`: 155 tests, all pass, 1 skipped (the symlink test from BUG-001).
4. End to end: fed each reproduction command as a PreToolUse payload to the real hook scripts (`python .claude/hooks/guard.py` and `git_guard.py`, with `CLAUDE_PROJECT_DIR` set to the worktree). Results:
   - `echo x >> CONSTITUTION.md` and `sed -i s/a/b/ CONSTITUTION.md` → ask;
   - `bash -c 'git push origin main'`, `sh -c 'git push origin main'` and `eval git push origin main` → deny;
   - `gh api -X PUT repos/o/r/pulls/5/merge` and `gh api repos/o/r/merges -f base=main -f head=x` → ask, like `gh pr merge 5`;
   - `bash -c 'git status'` and `gh api repos/o/r/pulls/5/merge` (GET) → allowed;
   - `echo x >> data/<raw file>.csv` → deny, unchanged.
5. `python tools/governance_check.py`: `OK: no governance problems`.

## Result
PASS

## Bugs
- [BUG-005](../bugs/BUG-005-shell-writes-to-constitution-not-caught.md) (fixed)
- [BUG-006](../bugs/BUG-006-wrapped-commands-not-read.md) (fixed)
- [BUG-007](../bugs/BUG-007-gh-api-merge-not-caught.md) (fixed)

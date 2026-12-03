# BUG-005: Shell writes to CONSTITUTION.md are not caught

## Status
Fixed

## Found
2026-12-02, by the final review of the "Show me the guardrails" review page, which runs the hooks live. Reproduced by agent session b138ab63 with the hooks at commit `081df30`.

## What happened
`guard.py` asks the owner before the Edit, Write, MultiEdit and NotebookEdit tools change `CONSTITUTION.md` (Article 6). Shell commands that change the same file were allowed without a prompt:
- `echo x >> CONSTITUTION.md` → allowed
- `sed -i s/a/b/ CONSTITUTION.md` → allowed

Raw data already gets this treatment for shell writes: `echo x >> data/<file>.csv` is denied.

## Cause
The Bash check in `guard.py` (`_writes_raw`) only looked for raw data files. Nothing compared shell write targets with `CONSTITUTION.md`.

## Fix
Fixed 2026-12-02 on branch `claude/hook-bypass-gaps`. `_writes_raw` became `_writes(..., protected=is_raw_data)`, which takes the file test as an argument. The new `is_constitution` test (top-level `CONSTITUTION.md` in the main folder or any worktree) is passed in for a second pass. Every shell write the raw-data check knows now asks the owner when it targets the constitution: `>`/`>>` redirects, `tee`, `sed -i`, `perl -i`, `cp`/`mv`/`rm`/`truncate`/`dd`, `git rm`/`git mv`, and `curl -o`/`wget -O`. Raw-data writes are still denied, and a deny wins over an ask. Reads (`cat`, `grep`, `cp CONSTITUTION.md /tmp/`, `sed -n`) and other files named `CONSTITUTION.md` (for example `docs/CONSTITUTION.md`) are still allowed. The `find ... -delete` check stays raw-data only: any `find` that could reach the constitution starts at the repo folder, which is already denied for raw data.

## Test log
[2026-12-02-hook-bypass-gaps.md](../tests/2026-12-02-hook-bypass-gaps.md)

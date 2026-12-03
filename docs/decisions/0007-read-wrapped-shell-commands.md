# 0007: Hooks read commands wrapped in bash -c and eval

## Date
2026-12-02

## Status
Accepted

## Decision
The hooks read the command inside `sh`/`bash`/`zsh`/`dash`/`ksh`/`fish -c '<text>'` and `eval <words>`, and judge each command inside exactly like a command typed directly (BUG-006). They do not ask the owner just because a wrapped command contains a guarded word such as `git push`.

The session that fixed the gap was asked to choose between these two approaches and record the choice. The owner reviews it with the pull request.

## Reason
Reading the inner command gives the same answer as the unwrapped command:
- `bash -c 'git push origin main'` is denied like `git push origin main`;
- `bash -c 'git push origin feature'` is allowed like `git push origin feature`;
- `sh -c 'echo git push origin main'` is allowed, because it only prints text.

That keeps false alarms low. Agents use `bash -c` for ordinary work (running tests, `cd` into a folder for one command), and an approval prompt for each one would teach the owner to click "yes" without reading. The shell reader already splits, unquotes and follows `cd`, so reusing it for wrapped text is a small change.

## Alternatives
- **Ask the owner whenever a wrapped command contains `git push`, `git commit`, `rm -r` or another guarded word:** rejected. It gives false alarms (`bash -c 'git push origin feature'`, `echo 'git push'`). It is also weaker: a blocked command such as `git push origin main` would only ask instead of being denied, and dangerous commands not on the word list would slip through.
- **Block `bash -c` and `eval` outright:** rejected. Too many ordinary commands use them.
- **Leave it to the GitHub ruleset:** rejected. The ruleset stops pushes to `main`, but nothing on GitHub stops a local `git reset --hard`, `rm -rf` or a merge without the owner's approval (decision 0002).

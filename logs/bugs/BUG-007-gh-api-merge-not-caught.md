# BUG-007: Merging through gh api is not caught

## Status
Fixed

## Found
2026-12-02, by the final review of the "Show me the guardrails" review page. Reproduced by agent session b138ab63 with the hooks at commit `081df30`.

## What happened
`gh pr merge` asks the owner (Article 5.5), but these merge without a prompt:
- `gh api -X PUT repos/<owner>/<repo>/pulls/<n>/merge` (merges a pull request)
- `gh api repos/<owner>/<repo>/merges -f base=main -f head=<branch>` (merges a branch)

GitHub can't require the owner's approval on merges because she is the only person on the repo (decision 0002), so the local hook is the only guard.

## Cause
`git_guard._check_other` only knew `gh pr merge`. `gh api` calls were not inspected.

## Fix
Fixed 2026-12-02 on branch `claude/hook-bypass-gaps`. The new `git_guard._gh_api_merges` reads the endpoint and HTTP method of a `gh api` call. It works out the method the way `gh` does: `-X`/`--method`, otherwise POST when fields (`-f`, `-F`, `--field`, `--raw-field`, `--input`) are given, otherwise GET. A merge is asked about when:
- a non-GET call goes to `.../pulls/<n>/merge` or `.../merges` (with or without a leading `/`, a full `https://api.github.com/...` URL, or `{owner}/{repo}` placeholders);
- a `gh api graphql` call contains `mergePullRequest`, `enablePullRequestAutoMerge` or `mergeBranch`.

A GET on `pulls/<n>/merge` only checks whether the pull request is merged, so it is still allowed, as are other `gh api` reads and edits.

## Test log
[2026-12-02-hook-bypass-gaps.md](../tests/2026-12-02-hook-bypass-gaps.md)

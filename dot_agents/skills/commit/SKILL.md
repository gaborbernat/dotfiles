---
name: commit
description: >-
  Creates git commits following Commitizen conventions. Use when asked to commit changes, create a commit, or
  prepare staged changes for commit.
---

# Commit

When creating a commit, first run `git diff --staged` to understand what's being committed. The commit message should
communicate the intent and reasoning behind the changes, not describe what the code does.

## Message Format

Follow Commitizen conventions with a relevant emoji:

```text
<emoji> <type>(<scope>)[!]: <subject>

<body>

<footer>
```

**Types**: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert

**Emoji by type**:

- ✨ feat - new feature
- 🐛 fix - bug fix
- 📝 docs - documentation
- 💄 style - formatting, no code change
- ♻️ refactor - code restructure
- ⚡ perf - performance improvement
- 🧪 test - adding tests
- 🔧 build/chore - tooling, config
- 👷 ci - CI/CD changes
- ⏪ revert - reverting changes

The table is a house convention, not gitmoji: tests take 🧪 where gitmoji uses ✅.

**Scope**: reuse a scope that `git log --oneline` already shows for the area; coin a new one only when no past commit
names it.

## Subject Line

- At most 50 characters, emoji included
- Imperative mood ("add" not "added" or "adds")
- No period at end
- Emoji at start, then type(scope): subject
- `!` after the scope when the change breaks callers, such as removing a parameter or a default

## Footer

- `BREAKING CHANGE: <what callers must change>` whenever the subject carries `!`
- `Fixes #N` for an issue the commit closes, `Refs #N` for one it relates to; never in the subject

## Body

A small, self-explanatory change gets a one-line commit. Add a body only when the subject and diff leave the why
unexplained, written in paragraphs wrapped at 80 characters. Focus on:

1. **Motivation**: What problem does this solve? Why was the change necessary?
2. **Approach**: Why this solution over alternatives? What trade-offs were considered?

**Avoid**:

- Describing what the code does line-by-line
- Adding Co-Authored-By with your own name
- Bullet lists of changed files
- Generic messages like "fix bug" or "update code"
- Routine validation reports, test counts, coverage totals, and CI status
- Lists of unchanged behavior, absent changes, or completed checklist items
- Conversation history
- Em dashes, and every AI-writing pattern `/no-slop` lists: run it on the message before committing

**Good example**:

```text
🐛 fix(auth): keep sessions alive during OAuth

Users with high-latency connections were getting logged out mid-authentication
because the session token expired before the OAuth provider responded.

Extended the token validity window for the OAuth handshake only. A token
leaked mid-handshake stays usable for that longer window; every other session
token keeps the short expiry.
```

**One-line example**:

```text
♻️ refactor(cli): inline single-use option parser
```

**Bad** (restates the diff):

```text
♻️ refactor(cache): change TTL from 60 to 300 and add lock

Changed the TTL constant from 60 to 300 seconds and wrapped refresh() in a
lock.
```

**Good** (says why):

```text
🐛 fix(cache): stop refresh stampede on expiry

Every worker refreshed the entry in the same second it expired, saturating
the upstream API. The lock lets one worker refresh while the others serve the
stale value, and the longer TTL cuts refreshes fivefold.
```

## Workflow

1. Run `git status` to see what's staged. If nothing is staged, stage only the files of the change the user asked to
   commit, by path; never `git add -A` or `git add .`, which sweep in unrelated work. Stop and ask when it is unclear
   which files belong
2. Run `git diff --staged` to review the actual changes
3. Identify the primary purpose (the "why"). If the staged diff mixes concerns, unstage it and commit each concern
   separately
4. Write subject line: emoji + type(scope): imperative summary
5. Write body paragraphs explaining motivation and approach
6. Write the message to a file, then commit with `git commit -F <file>`. Never pass it inline: `-m` hands backticks and
   `$(...)` to the shell as command substitution, and the heredoc workaround does not exist in every shell (fish has no
   heredocs at all)
7. If a pre-commit hook fails, the commit did not happen: fix what it reports, or stage the files it reformatted, and
   commit again with the same message. Never bypass hooks with `--no-verify`, and never `--amend` to recover, which
   would rewrite the previous commit

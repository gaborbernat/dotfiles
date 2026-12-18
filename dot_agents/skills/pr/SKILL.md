---
name: pr
description: >-
  Creates or updates a PR with title, description and labels. Use when asked to create a PR, update a PR,
  write or improve a PR title/description, or prepare a pull request for review.
---

# PR

Start from the full diff (see **Base**). The code documents itself, so the title and description do not explain it.
Write for a product owner: what changes for the people and systems that depend on this work, and why it was worth doing.
The only technical content is the architecture of the solution: which components take on which responsibility and how
they interact. Leave out which files change and how the code achieves it; a reviewer reads that in the diff.

## Base

Diff against the merge base with the default branch, using the `upstream` remote when it exists and `origin` otherwise.
Shell variables do not survive between tool calls, so resolve the base and read the diff and log in one call, and stop
when the base is empty or the diff has no changes:

```bash
remote=$(git remote | grep -qx upstream && echo upstream || echo origin)
git rev-parse -q --verify "$remote/HEAD" >/dev/null || git remote set-head "$remote" --auto
base=$(git rev-parse --abbrev-ref "$remote/HEAD")
[ -n "$base" ] || { echo "no default branch for $remote" >&2; exit 1; }
echo "base: $base"
git log --oneline "$base"..HEAD
git diff "$base"...HEAD
```

If the current branch is the default branch, or the log is empty, stop and tell the user there is nothing to open a PR
for.

## Title Format

Follow Commitizen conventions with 1-2 relevant emoji:

```text
<emoji> <type>(<scope>): <short summary>
```

**Types**: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert

**Examples**:

- `✨ feat(auth): add OAuth2 support for third-party logins`
- `🐛 fix(api): resolve race condition in request handler`
- `♻️ refactor(core): simplify state management flow`

Keep titles to at most 72 characters, emoji included. The emoji goes at the start; pick one that matches the change
type.

## Description Format

Keep it short and to the point: lead with the change and its effect, say each fact once, and cut filler, hedging,
restated context and decorative prose. A sentence that names no fact, link or example goes.

Include **Before** and **After** blocks only when the change affects what the tool writes to stdout or stderr, or what a
function or method returns. Otherwise omit the example. Skip output from commands used only to inspect the change or
verify it, such as a configuration query, a diff or a test run.

When the rule applies, show the setup and the command or call in one short `console` block. Run it on both versions and
show the actual output or return value for each. Mask local paths if needed. Leave the results unchanged otherwise.

Follow **Diagrams** below when several components, an ordering or a branch make the change hard to explain in prose.

Use plain words a newcomer follows and explain technical jargon instead of assuming it: spell out shorthand such as
`deps` or `TTL` (`dependencies`, `time to live`), and expand an acronym the reader may not know on first use. Link
generously: put a link on the words that name each issue, PR, upstream documentation page, standard, man page or tool at
its first mention, so most sentences carry one, and never collect links in a separate list.

Prefer paragraphs. When the content is a set of parallel items (rollout steps, open questions, options), distill it into
a short bullet list instead. Use rich formatting where it makes a paragraph easier to read: **bold** for the one term a
reader must not miss, _italics_ for a defined term, `>` quotes for upstream text you rely on, and indentation for nested
detail.

Do not start with a header. A long description separates its main topics (for example impact, architecture, rollout)
with `###` headings after the opening paragraph. Use 1-3 emoji sparingly throughout to highlight key points. Once the
title and body are drafted, run `/no-slop` on them before creating or updating the PR.

**Structure**:

1. **Opening paragraph**: State the motivation and the impact, from the product owner's point of view. What problem did
   users, operators or dependent teams have, and what can they do, or stop worrying about, once this merges?

2. **Architecture paragraph**: Describe the design at the level of components and responsibilities: what owns what, how
   the parts talk to each other, and the trade-off behind that shape. No file names, function names, or step-by-step
   mechanics.

3. **Impact paragraph** (if applicable): Note behavior changes someone outside the code would notice, and rollout or
   migration steps.

**Formatting**:

- Use backticks \`\` for quoting code, variables, file names, and technical terms (not double quotes "")
- Link each external repo, service, tool or standard at its first mention; put later mentions in backticks, and spell a
  project by its published name (`requests-oauthlib`, not `requests_oauthlib`). Mermaid labels follow the same naming
- Keep every paragraph under 100 words. When one grows past that, split it at a change of topic
- Never hard-wrap the body. Write each paragraph as one physical line: GitHub renders the markdown, so manual line
  breaks mid-paragraph show up as broken lines in the rendered PR
- Only state what the diff or a reference proves. Don't speculate about behavior, performance, or intent you can't back
  up
- Link every claim about context, or about how something outside this repo behaves, inside the sentence it supports, not
  in a footer. Look for the issue, ticket, design doc, spec, benchmark, prior PR or commit, and for the upstream
  dependency's own source (a permalink to the exact lines), documentation or release notes that show the behavior the
  change relies on. A reviewer should be able to check each statement in one click
- Set the body from a file: write it with the Write tool, then `gh pr create/edit --body-file <file>`. Never pass the
  body inline (`--body "..."` or a heredoc): the shell runs backticks and `$(...)` as command substitution and mangles
  every code span. A file avoids all shell escaping

**Avoid**:

- Mentioning tests or test coverage
- Explaining the code: what specific files, functions or methods do, or how the change is implemented step by step
- Adding yourself as co-author
- Starting with a header like "## Summary" (headings come after the opening paragraph, and only in long descriptions)
- Bullet-point lists of file changes
- Hard-wrapping paragraphs with manual mid-paragraph newlines
- Marketing or hype language, and any claim or assumption not grounded in the diff or a cited reference
- Em dashes, and every AI-writing pattern `/no-slop` lists

**Good example**:

```markdown
Google sign-ins ended on an error page whenever the provider answered after the session token expired, which hit users
on slow connections most ([#412](https://github.com/acme/app/issues/412)). 🔐 Once this merges, they finish signing in.

The session service now issues a longer-lived token only for the OAuth handshake, and the callback handler retries when
the provider is slow to answer. ✨ The trade-off: a token leaked mid-handshake stays usable for that longer window, while
every other session token keeps the short expiry.
```

## Diagrams

Diagrams belong with the architecture paragraph. Add a mermaid diagram when the design has enough moving parts that a
picture explains it faster than prose: components and who owns what, a request or data flow across them, state
transitions, or a before/after of the structure. Skip it for trivial or self-evident graphs (a couple of nodes, a linear
A→B→C flow), and never add one just to decorate; a PR with no meaningful graph has no diagram.

Color the diagram so it is easy on the eye and stays legible in both GitHub light and dark themes. Don't rely on default
theme colors; they wash out on one side. Set explicit fills with `classDef`, using soft mid-tone fills, a saturated
stroke, and dark text (`color:#...`) so contrast holds on both white and dark backgrounds. Use a small palette (2-3
classes) to group node types; keep fills muted, not neon.

```mermaid
flowchart LR
    Client --> Auth{Token valid?}
    Auth -- yes --> Handler[Request handler]
    Auth -- expired --> Retry[Backoff retry]
    Retry --> Auth
    classDef accent fill:#cfe4ff,stroke:#1f6feb,color:#0b1f3a;
    classDef warn fill:#ffe3a3,stroke:#d29200,color:#3a2c00;
    class Client,Handler accent;
    class Auth,Retry warn;
```

## Fresh-reader check

Once the title and body pass `/no-slop`, give a `opus-review` subagent only those two, never the diff, and ask it to
paraphrase in two to five sentences what changes, for whom, and how the parts fit, then to list what it had to infer
rather than read. Compare the paraphrase with the diff. Whatever it gets wrong, cannot say, or had to infer is a gap in
the body, not in the reader: fix the body, rerun `/no-slop`, and check again with a new subagent. Stop after three
rounds and show the user the remaining mismatch. A subagent that returns nothing did not check: retry it once, then tell
the user the check did not run.

## Labels

Pick applicable labels from `enhancement`, `bug`, `documentation` based on the change type:

- `feat`, `perf`, `refactor`, `style` → `enhancement`
- `fix` → `bug`
- `docs` → `documentation`
- Multiple labels are fine if the PR spans categories

## Workflow

### Creating a new PR

1. Run the **Base** block to read the commits and the full diff
2. Identify the primary purpose (what user/developer problem this solves)
3. Draft title following Commitizen format with emoji
4. Write description paragraphs: the impact and why, then the architecture
5. Run the **Fresh-reader check**
6. Determine labels from the change type, and keep only those the repository has (`gh label list`)
7. Push the branch if it has no upstream (`git push -u origin HEAD`), then create with:

```bash
gh pr create --title "..." --body-file <file> --label "<labels>"
```

### Updating an existing PR

1. Read the current title, body and labels (`gh pr view <number> --json title,body,labels`); keep what still holds and
   any links, checklists or notes the author added by hand
2. Run the **Base** block to read the commits and the full diff
3. Identify the primary purpose (what user/developer problem this solves)
4. Draft title following Commitizen format with emoji
5. Write description paragraphs: the impact and why, then the architecture
6. Run the **Fresh-reader check**
7. Determine labels from the change type, and keep only those the repository has (`gh label list`)
8. Update with `gh pr edit <number> --title "..." --body-file <file>` and add missing labels

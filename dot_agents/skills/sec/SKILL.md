---
name: sec
description: >-
  Triage a security report the user provides, or the repository's draft security advisories the user points
  to, validate each finding, open a private GitHub security advisory for every confirmed vulnerability and a public
  issue for every confirmed bug, then fix each through a PR driven to green after an adversarial review. Use when handed
  a scanner or researcher report to act on.
disable-model-invocation: true
---

# sec

Work in the repository the report concerns, or the current repository when none is named. The user provides the report
(a file, a pasted text, a URL, or an advisory); never go looking for reports on your own.

A report can also be a GitHub repository advisory in the `draft` or `triage` state: one the user names by GHSA ID or
URL, or all of them when the user asks to work from the repository's drafts
(`gh api --paginate "repos/{owner}/{repo}/security-advisories?state=draft&per_page=100"`, then `state=triage` for
privately reported ones; without `--paginate` the API stops at 30). Read each with
`gh api repos/{owner}/{repo}/security-advisories/{ghsa_id}`; its description and credits are the report, and its GHSA ID
is the report identifier unless the reporter gave their own. The same process applies; only filing differs, as
**Advisory** and **Issue** describe.

## Triage

1. Split the report into findings. Keep the reporter's identifier for each (for example `ANT-2026-UK90QC27`) and the
   version or commit it was tested against.
2. Before validating, search the repository's existing advisories in every state (draft, triage, published and closed;
   `gh api --paginate "repos/{owner}/{repo}/security-advisories?per_page=100"`), open and closed issues, and open PRs
   for each finding. Report a finding already tracked to the user with its link, and do not open it again. An advisory
   that is itself the report does not count as tracking its own finding.
3. Validate each finding against the code, never against the report's own narrative. Read the code path at the reported
   commit and at the default branch head, then reproduce the behavior in an isolated worktree: run the reporter's
   reproducer when one exists, otherwise write the smallest one that shows the claimed effect. Read a reporter's
   reproducer before running it, and run it in a disposable container by default; run it directly only when you have
   read it and it touches nothing outside the worktree, needs no root, and reaches no network. Use `winvm` for anything
   that only happens on Windows. Record the commands and their output; they become the evidence below.
4. Classify each finding:
   - **Invalid**: the reproducer does not show the claimed effect, the code path is unreachable, or the behavior is
     documented and intended. Report it to the user with the evidence and stop there; an advisory that reported it is
     closed as **Issue** describes.
   - **Bug**: the behavior is wrong, but an attacker gains nothing they did not already have, for example the
     precondition already grants the same access, or only the invoking user can trigger it against themselves.
   - **Security**: the behavior lets someone cross a trust boundary: read, write, execute or deny something they could
     not before. Name the attacker, what they must already control, and what they gain. A finding whose precondition
     already implies the gain is a bug, not a vulnerability.
5. Rate each valid finding on two axes, and give the reason for each rating:
   - **Reproducibility**: _easy_ (default options, one command, any platform), _moderate_ (a specific configuration,
     platform or version), or _hard_ (a race, a narrow timing window, or a setup that took several tries).
   - **Real-world exposure**: _common_ (users hit this in ordinary workflows, or an attacker can set up the precondition
     without help), _niche_ (an unusual but plausible setup, such as a shared machine or a reused directory), or
     _unlikely_ (needs a precondition few users have, or one that already grants most of what the attacker gains).
     Ground the rating in how the project is used: its documentation, issue history, and the defaults a typical user
     runs with.
6. Group the valid findings by root cause, across all reports and every existing advisory from step 2. Findings that one
   change fixes are one finding from here on, even when different reporters filed them separately; keep every reporter's
   identifier and credit with it. A finding that shows a published advisory's fix is incomplete stays its own finding
   and names that advisory.
7. Present the classification to the user, one line per finding with its verdict, both ratings, the deciding evidence,
   and the reports merged into it, before opening anything. Proceed without waiting unless the user asks to stop; a
   later disagreement reclassifies the finding.

Finish triage for every finding before filing anything, then work in three phases, each one complete for all findings
before the next starts: validate, file (an **Advisory** for each vulnerability, an **Issue** for each bug), then fix
through one **PR** per finding. A finding is a root cause after step 6, so one advisory, one issue and one PR can carry
several reports.

## Advisory

Open a draft repository advisory for each vulnerability. A draft stays private to the repository's maintainers and any
collaborators added to it until someone publishes it; never publish it or request a CVE yourself.

```bash
gh api -X POST repos/{owner}/{repo}/security-advisories --input advisory.json
```

`advisory.json` holds `summary` (one line, under 100 characters, the effect rather than the mechanism, for example
`Builtin creation follows linked environment directories`), `description` (the body below), `cvss_vector_string` (a CVSS
3.1 vector you justify metric by metric from the reproduction; when the evidence leaves a metric between two values,
pick the less severe one, so the score errs low rather than high), `cwe_ids`, and `vulnerabilities` with the package
`ecosystem` and `name`, the `vulnerable_version_range` you confirmed, and `patched_versions` left empty until a release
ships the fix.

When the finding came from an existing advisory, edit that advisory instead of opening a new one: PATCH it with the same
fields, rewriting `summary` and `description` into the structure below and keeping the reporter's material (their
reproducer, evidence and identifier) inside it. Keep its `credits`, and leave its state alone; never publish it.

Never leave two open advisories for one finding. When an open draft or triage advisory already covers the finding,
update it rather than opening another. When several advisories report the same finding, keep the one received first as
the canonical advisory: merge the others' reporter material, identifiers and `credits` into it, then close each of the
others with a comment `Duplicate of <canonical advisory URL>; the report and credit are merged there.`, posted and
closed as **Issue** describes. A finding that reopens a published advisory's flaw gets its own advisory that links the
published one as an incomplete fix.

Write the body to a file and pass it as JSON; never inline it in the shell. Once the fix PR exists, update the advisory
with `gh api -X PATCH repos/{owner}/{repo}/security-advisories/{ghsa_id} --input advisory.json` to add the fix paragraph
and PR link under **Versions tested**.

Structure the description after
[GHSA-cw65-gx24-rc82](https://github.com/pypa/virtualenv/security/advisories/GHSA-cw65-gx24-rc82), with these `##`
sections in this order:

01. **Summary**: the flaw and its effect in two or three sentences, then who reported it, the report identifier, and the
    date it was received.
02. **Affected area**: the feature or phase of operation, in one line.
03. **Attacker-controlled input**: what the attacker must already control, and what they do not need.
04. **Affected code**: permalinks pinned to the affected release's commit.
05. **Mechanism**: how the input reaches the effect, step by step, with links to the dependency source, documentation or
    man pages each step relies on. Name the narrow cases that stay out of scope.
06. **Reproduction and evidence**: what you ran, against which commit, and what it printed.
07. **Attack sequence**: a sequence diagram (see **Diagrams**).
08. **Reproducer files**: each file in full, in a fenced block under its bolded path, and how to run it.
09. **Impact**: what the attacker gains, what is not established, and how likely real users are to meet the precondition
    (the exposure rating), then `Severity:` with the CVSS score and vector.
10. **Versions tested**: the releases confirmed affected, without extrapolating to untested ones, and the fix in one
    paragraph with the PR link.
11. **Known mitigation**: what users can do before upgrading.
12. **Affected release**: a checked box per release that reproduces.
13. **Credits**: the reporter and identifier.

## Issue

Open a public issue for each bug with `gh issue create --label bug --body-file <file>`. The title states the wrong
behavior in plain words, without a Commitizen prefix. The body opens with the behavior and its effect in two or three
sentences, then uses these `###` sections:

1. **Affected code**: permalinks pinned to the commit you reproduced on.
2. **Mechanism**: how the input reaches the wrong behavior, with links to the dependency source, documentation or man
   pages each step relies on, and a diagram where it helps (see **Diagrams**).
3. **Reproduction**: the reproducer in full, the command, the commit, and the output, followed by the expected behavior.
4. **Impact**: who hits it, under which setup, and both ratings with their reasons.
5. **Credits**: the reporter and identifier.

An advisory whose finding is not a vulnerability gets closed with a comment saying why:

- **Bug**: file the issue first, then comment with the verdict and the issue link.
- **Invalid**: comment with the verdict and the deciding evidence, such as the reproducer output or the code line that
  rules the effect out.

Write the comment to a file and post it with
`gh api -X POST repos/{owner}/{repo}/security-advisories/{ghsa_id}/comments -F body=@<file>`; if that endpoint refuses,
add the same text to the description under `## Triage outcome` instead. Then close the advisory with
`gh api -X PATCH repos/{owner}/{repo}/security-advisories/{ghsa_id} -f state=closed`, and give its link, plus the issue
link for a bug, in the report. These closing comments, and the duplicate comments **Advisory** describes, are the only
comments the skill posts without asking. A bug merged from several advisories gets one issue, and each advisory's
closing comment links it.

## PR

After filing, fix each valid finding on its own branch from the default branch, so each PR carries one finding. Follow
the repository's instructions and conventions, add a test that fails before the fix and passes after, and update every
documentation page the fix makes inaccurate. Run `/simp` over the diff and the repository's checks, commit with
`/commit`, and push.

When the repository keeps its changelog as fragments (towncrier, `changelog.d/`, `news/`), file a vulnerability's fix
under the security type, such as `+<name>.security.rst`, and a bug's fix under the bug type. Release notes group entries
by type, so a vulnerability filed as a bug fix reaches users as a routine fix. Leave the advisory id out of the
fragment: the fragment is public before the advisory is.

Open one public PR per finding with `/pr`, and write its body the way `/pr` asks: from the product owner's point of
view, not the code's. The code documents itself; a reviewer reads the mechanism in the diff, and the full write-up lives
in the private advisory or the public issue. Leave out function names, line permalinks and step-by-step mechanics.
Follow `/pr` on brevity, short examples, inline links and diagrams:

1. **Opening paragraph**: who was affected, under which setup, and what they could suffer or another user could do to
   them, then what holds once this merges. Link the standard, upstream behavior or earlier PR each claim rests on. A
   vulnerability ends the paragraph with `This addresses [draft advisory <report id>](<advisory URL>).` A link to a
   draft advisory only works for people who can see it; that is intended. A bug ends it with `Fixes #<issue>.` so the
   merge closes the issue.
2. **Example**: as `/pr` asks, the layout commands and the triggering command, then separate **Before:** and **After:**
   output blocks captured by running the merge base and the PR head. Stand in for the other account with a folder or
   file the reader owns (or a container with two users), and show the symptom, not a weaponized payload.
3. **Architecture paragraph**: which component now takes on which responsibility, in a sentence or two, and how that
   matches an existing rule or an upstream tool's behavior (linked) where it does.
4. **Impact paragraph**: what users, callers and each platform observe now, including new errors, one-off costs such as
   a cache refresh, and the cases the fix does not cover.
5. **Closing line**: `Reported by <reporter>: <report id>.`, listing every reporter and identifier merged into the
   finding.

Keep exploit material out of the public PR: the reproducer files and step-by-step attack recipe stay in the private
advisory. The PR explains the flaw well enough to review the fix.

Labels: `security` and `bug` for a vulnerability, `bug` alone for a bug. If the repository has no `security` label, ask
the user before creating one.

## Diagrams

Use mermaid where a picture explains faster than prose: a flaw that crosses components, an ordering or race, or a branch
that differs by platform or input. Never draw a two-node or linear chain that one sentence states. A finding that needs
no picture gets none.

- An advisory's **Attack sequence** is always a sequence diagram, from the attacker's preparation to the effect.
- A PR follows `/pr`'s diagram rules: a picture only when the change moves responsibility between components.
- Sequence diagrams use activations (`+`/`-` on messages, or `activate`/`deactivate`) to show which participant holds
  control and for how long, and `rect` blocks to separate the harmful window from the fixed behavior.
- Colors must stay legible in GitHub's light and dark themes: soft fills, a saturated stroke, dark text. Use red for the
  harmful path and green for the fixed one, and keep to two or three classes.

```mermaid
sequenceDiagram
    participant H as handler
    participant L as link in the tree
    participant T as link target
    H->>+L: unlink fails, parent not writable
    rect rgb(255, 214, 214)
    L-->>H: lstat: mode 0777, the link's own
    H->>+T: chmod(path) follows the link
    T-->>-H: target is now 0777
    end
    deactivate L
    rect rgb(216, 243, 220)
    H-->>H: now: raise the original error, no chmod
    end
```

```mermaid
flowchart LR
    E[rmtree failure] --> P{platform}
    P -- before --> B[chmod by path: target gets 0777]
    P -- POSIX --> R[raise the original error]
    classDef bad fill:#ffd6d6,stroke:#c1121f,color:#5c0000;
    classDef ok fill:#d8f3dc,stroke:#2d6a4f,color:#1b4332;
    class B bad;
    class R ok;
```

## Prose

Apply every `/no-slop` rule to every advisory summary and body, issue title and body, PR title and body, commit message,
and the report to the user. Read `/no-slop` in full once per session and again after a compaction, with each reference
it points to (phrases, lexicon, structures, voice, code, examples), and check every sentence against each instruction
and listed pattern by hand. Run its scorer too, but a passing `GATE` does not end the pass: work through each `ADVISORY`
and `VOICE` finding and the patterns the scorer cannot check. After an edit, recheck the changed sentences against every
instruction and pattern, and rerun the scorer.

Write concise, factual text in a neutral register:

- State what happens, to whom, under which precondition, and cite the evidence. Leave out adjectives that rate the
  finding (`critical`, `serious`, `dangerous`, `trivially`), urgency, and alarm. Severity lives in the CVSS score and
  the two ratings.
- Claim only what the reproduction or a cited source shows. Name what is not established instead of implying it. A
  sentence nothing proves comes out.
- Prefer short declarative sentences with concrete subjects: the function, the file, the account, the command.
- Keep each text as short as its facts allow: say each fact once and cut filler and restated context. Show a real
  example from the reproduction (the input, the command, its output) instead of describing it, and a diagram only where
  **Diagrams** says it helps. Use plain words a newcomer follows and explain technical jargon instead of assuming it:
  spell out shorthand such as `deps` or `TTL` (`dependencies`, `time to live`), and expand an acronym the reader may not
  know on first use. Link what you mention where you mention it, on the words that name it (the issue, the code line,
  the upstream documentation), never in a separate list of links.

## Review and green

1. Review each PR adversarially with `/rev`, by number. It puts its fixes in one commit on top of the head and runs
   `/style` over the final diff. Its last step updates the PR with `/pr`; keep the advisory or `Fixes` line and the
   reporter line from **PR** above, and re-check the title and body against **PR** afterwards.
2. Drive each PR to green: watch its checks with `gh pr checks <n> --watch`, read the logs of every failure
   (`gh run view <id> --log-failed`), reproduce it locally or on `winvm`, fix the cause in a new commit, and push. Do
   not skip, disable or mark a check optional to make it pass. Retry a job only when its log shows an infrastructure
   failure, and say so. Stop and report when a failure is outside the PR's control.
3. Never post PR comments, review comments or reviews; findings become commits.

## Report

Finish with one line per finding: its report identifier, the verdict, both ratings, the advisory link for a
vulnerability or the issue link for a bug, the PR link and its check state, and anything left for the user, such as
publishing the advisory or requesting a CVE.

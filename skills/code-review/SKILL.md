---
name: code-review
description: Code review for one or more repos. Finds bugs, security issues, and performance problems. Fixes critical and warning issues. Optionally validates against spec artifacts and contracts if present. Supports multi-repo cross-compatibility checks. Use when reviewing code changes before pushing or merging.
argument-hint: "[repo...] [base-ref] [--thorough] [--cross-repo]"
---

You are performing a code review. You can review the current repo or one or more named repos. If spec artifacts exist (e.g., `domains/`, `.specify/`), you also validate implementation against specs, contracts, and tasks.

**CONSTRAINT: Do NOT commit, push, or merge any changes without explicit human approval. All fixes must be staged only. The human decides when to commit and push.**

**CONSTRAINT: Do NOT open, fetch, or browse any remote URLs (GitHub, GitLab, etc.). This skill works entirely with local git state. If a git command fails due to authentication or network issues, report the error and suggest the user fix it — do not attempt to authenticate, open a browser, or access remote services.**

## Help

If `$ARGUMENTS` contains `--help`, print the following and STOP (do not execute any other steps):

```
/code-review — Code review with optional spec validation

Usage:
  /code-review                       Review current repo (diff against HEAD~1)
  /code-review main                  Diff against main branch
  /code-review my-service            Review a named repo in the workspace
  /code-review svc-a svc-b           Review multiple repos + cross-repo checks
  /code-review my-service HEAD~3     Diff against specific ref
  /code-review --thorough            Adversarial multi-agent review (requires subagent support)
  /code-review my-service --cross-repo  Force cross-repo checks for single repo

What it does:
  1. Gathers code diffs for the target repo(s)
  2. Reviews for: correctness, security, performance, style
  3. If spec artifacts exist: validates contract compliance, task coverage, plan adherence
  4. Multi-repo: checks API compatibility, dependency alignment, breaking changes
  5. Fixes critical and warning issues, reports nits

Modes:
  Fast (default)   — single-pass review, fixes critical/warning issues
  Thorough         — adversarial reviewer + developer agents (2 rounds max, requires subagent support)
```

## Step 1: Determine Context

1. **Parse `$ARGUMENTS`:**
   - If args look like repo names (not git refs or flags): treat as target repos
   - `base-ref`: git ref to diff against (default: `HEAD~1` for single repo, `origin/<branch>` for named repos)
   - `--thorough`: force multi-agent adversarial mode
   - `--cross-repo`: explicitly enable cross-repo compatibility checks (auto-enabled when multiple repos are provided)

2. **If no repo names provided**, review the current repository.

3. **If repo names provided**, discover their paths by scanning parent directories or the workspace:
   ```bash
   find <workspace-root> -maxdepth 2 -name "<repo-name>" -type d
   ```
   If a repo isn't found, ask the user for the path.

4. **Detect spec artifacts** (optional — enhance the review if present):
   - Check for `domains/` and `.specify/` directories in the current repo or a related specs repo
   - If found, determine the active feature scope from the current git branch name
     (branch name matches a spec directory under `domains/*/specs/<branch-name>/`)
   - Read available spec artifacts:
     - `business/spec.md` — what was intended
     - `engineering/plan.md` — how it was planned
     - `engineering/tasks.md` — task breakdown with completion status
     - `engineering/contracts/*.md` — per-repo API and implementation contracts
     - `.specify/memory/constitution.md` — project principles
   - If the branch maps to a sub-spec, also read the parent spec for full context

5. **Load review configuration (team overrides):**
   - Check for `.codereview/` directory in the project root
   - If `.codereview/review-checklist.md` exists → use it **instead of** the default `review-checklist.md`
   - If `.codereview/severity-guide.md` exists → use it **instead of** the default `severity-guide.md`
   - If neither exists → use the generic defaults from this skill's directory

## Step 2: Gather Diffs

For each target repo:

```bash
cd <repo-path>
BRANCH=$(git rev-parse --abbrev-ref HEAD)
```

**Verify the base-ref exists locally before diffing:**
```bash
git rev-parse --verify <base-ref> 2>&1
```
If the base-ref doesn't exist (e.g., `origin/<branch>` has no local tracking branch), fall back to `HEAD~1`. Do NOT run `git fetch` — that may trigger authentication prompts or SSO redirects. Tell the user:
```
Base ref '<base-ref>' not found locally. Falling back to HEAD~1.
To diff against the remote branch, run: git fetch origin <branch>
```

Then gather the diff:
```bash
git diff <base-ref> --stat
git diff <base-ref>
git log --oneline -5
```

Read the full contents of all changed files (not just the diff — need surrounding context for review).

## Step 3: Review Each Repo

For each repo, perform these checks:

### 3a. Code Quality (always)

For each changed file, evaluate against the loaded checklist (project-level `.codereview/review-checklist.md` if it exists, otherwise the default). The default categories are:

1. **Correctness** — logic errors, edge cases, missing error handling
2. **Security** — secrets, debug mode, injection, input validation
3. **Performance** — timeouts, blocking calls, unbounded cardinality
4. **Style** — naming, dead code, consistency with codebase conventions

Before flagging thread-safety or race conditions, verify the library's internal behavior. Many libraries handle thread-safety internally via locks.

### 3b. Contract Compliance (when contract files exist)

If `engineering/contracts/<repo-name>-contract.md` exists, compare the code changes against it:

1. **API signatures** — do endpoint implementations match the contract's definitions?
2. **Service logic** — does the implementation follow the contract's described flow?
3. **DTOs / models** — do field names, types, and annotations match?
4. **Test coverage** — does the contract specify test cases that are missing?
5. **Missing implementation** — are there contract requirements not addressed in the code?

### 3c. Task Compliance (when tasks.md exists)

Cross-reference changes against `engineering/tasks.md`:

1. **Completed tasks** — do the code changes implement what the tasks describe?
2. **Missing tasks** — are there completed tasks in `tasks.md` that have no corresponding code?
3. **Extra changes** — are there code changes that don't map to any task?

### 3d. Plan Adherence (when plan.md exists)

Compare against `engineering/plan.md`:

1. **Architecture** — does the implementation follow the planned structure?
2. **Data model** — are schemas, fields, and relationships as planned?
3. **Dependencies** — are the right libraries/clients being used?

For each issue found:
```
[critical|warning|nit] <repo>:<file>:<lines> -- description. Suggestion: fix.
```

## Step 4: Cross-Repo Compatibility (multi-repo or --cross-repo)

When reviewing multiple repos, or when `--cross-repo` is specified, additionally check:

### API Contract Consistency
- Do service interfaces match between producer and consumer?
- Are request/response schemas compatible across repos?
- Do endpoint paths in the consumer match what the provider exposes?
- Are API versions aligned?

### Dependency Alignment
- Are shared dependencies on compatible versions?
- Check dependency manifests (`pom.xml`, `package.json`, `go.mod`, `Cargo.toml`, etc.) across repos for conflicts
- Verify the dependency chain: if repo A depends on a library that repo B also changed, are they compatible?

### Breaking Changes
- Does a change in one repo break consumers in another?
- Are there removed/renamed endpoints, fields, or DTOs?
- Are schema changes compatible with all consumers?

### Deployment Compatibility
- Can these repos be deployed independently or must they go together?
- Is there a required deployment order?

## Step 5: Mode Selection

**Choose mode based on arguments:**

### Fast Mode (Default)

Do NOT spawn subagents. Perform the review yourself in one pass. Execute Steps 3 and 4 directly, then go to Step 6.

### Fix

Fix all critical and warning issues directly. For each fix, state what you changed in one line. Run tests after all fixes.

### Thorough Mode (--thorough)

Spawn two subagents that discuss and resolve issues before presenting to the human.

**Reviewer Agent** (`subagent_explore` — read-only):
Senior engineer. Adversarial. No knowledge of developer intent.
Receives: diff, changed file contents, severity guide, and spec artifacts (if available).

For each issue:
```
COMMENT:
  repo: <repo-name>
  file: <path>
  lines: <start>-<end>
  severity: critical | warning | nit
  category: correctness | security | performance | style | contract-compliance | spec-compliance
  description: <what's wrong>
  suggestion: <how to fix it>
```
End with verdict: `APPROVE` or `REQUEST_CHANGES`.

**Developer Agent** (`subagent_general` — full access):
For each comment: `FIXED` (make the change) or `WONT_FIX` (justify why).
Run tests after fixes. Summarize changes.

**Loop (max 2 rounds):**

Round N:
1. Spawn Reviewer with diff, file contents, and spec context (if available).
   Round 2: include Developer's responses from round 1; send only updated diff.
2. If verdict is `APPROVE` → go to summary.
3. Spawn Developer with Reviewer's comments.
   Round 2: note settled items.
4. Get fresh diff, continue to next round.

Stop when: Reviewer approves, 2 rounds done, or no new issues.

## Step 6: Summary

Present to the human:

**Mode:** Fast | Thorough | **Rounds:** N | **Repos:** list | **Diff:** N lines, M files
**Spec context:** Yes (`<domain>/<feature>`) | No | **Verdict:** APPROVE | REQUEST_CHANGES

### Issues
| # | Repo | File | Severity | Category | Issue | Resolution |
|---|------|------|----------|----------|-------|------------|

### Contract Compliance (if spec artifacts present)
| Repo | Contract Requirement | Status | Notes |
|------|---------------------|--------|-------|

### Task Coverage (if spec artifacts present)
| Task ID | Description | Repo | Status | Notes |
|---------|-------------|------|--------|-------|

### Cross-Repo Compatibility (if multi-repo)
| # | Type | Repos Affected | Severity | Description | Suggestion |
|---|------|----------------|----------|-------------|------------|

### Plan Drift (if spec artifacts present)

Compare the implementation against `engineering/plan.md` and `engineering/tasks.md`.
List any changes that **materially deviate** from the plan — not every code-level
adjustment, only changes that affect architecture, data model, API contracts, component
boundaries, or task scope.

For each deviation:
```
DRIFT:
  area: <plan section affected>
  description: <what the code does differently from what the plan says>
  impact: low | medium | high
  sync-action: <suggested update to sync plan with implementation>
```

Exclude from this section:
- Style or naming differences that don't affect architecture
- Bug fixes that don't change the planned approach
- Test additions that don't alter the contract

If no material drift is detected, state: "No plan drift detected."

### Unresolved (thorough only)
Both perspectives for the human to decide.

### Changes Made
Concise diff summary per repo.

### Recommendation
Safe to merge? Remaining risks? Deployment order? Follow-ups?

**The human decides. Do not merge, commit, or push.**

## Gotchas

- **Thorough mode requires subagent support.** It needs multi-agent orchestration capabilities (e.g., spawning read-only and full-access subagents). Platforms without subagent support will fall through to fast mode when `--thorough` is specified.
- **Thread-safety false positives.** Many libraries (e.g., Go's `sync.Map`, Java's `ConcurrentHashMap`, Python's `queue.Queue`) handle thread-safety internally. Always verify the library's concurrency model before flagging race conditions.
- **Spec artifact detection depends on directory naming.** The skill looks for `domains/*/specs/<branch-name>/`. If your branch name doesn't match a spec directory exactly, spec validation is silently skipped. Check that your branch name matches the spec directory.
- **Cross-repo review discovers repos by scanning parent directories.** If repos are in non-standard locations, the `find` command may miss them. The skill will ask the user for the path in that case, but the first scan may appear to fail.
- **The `.codereview/` override is per-repo, not per-skill.** If you override `review-checklist.md` in one repo, other repos in a multi-repo review still use their own overrides (or the default). Each repo is checked independently.
- **Base ref defaults differ.** Single-repo review defaults to `HEAD~1` (last commit). Named-repo review defaults to `origin/<branch>` (unpushed changes). This can cause confusion if you expect the same diff in both modes.
- **Never fetch or access remote URLs.** This skill works entirely with local git state. If `origin/<branch>` doesn't exist locally, the skill falls back to `HEAD~1` instead of fetching. If the user's environment has SSO/Okta authentication on their git remote, any `git fetch` or URL access will trigger a browser redirect that the agent cannot handle. Always tell the user to fetch manually.

## Example

### Input

```
/code-review main
```

The user has made changes on a feature branch and wants a review against `main`.

### Example Output (Fast Mode)

```
Mode: Fast | Repos: current | Diff: 47 lines, 3 files
Spec context: No | Verdict: REQUEST_CHANGES

Issues
| # | Repo | File               | Severity | Category    | Issue                                              | Resolution |
|---|------|--------------------|----------|-------------|----------------------------------------------------|------------|
| 1 |  .   | src/api/handler.go | critical | security    | User input passed directly to SQL query on line 42  | FIXED      |
| 2 |  .   | src/api/handler.go | warning  | performance | No timeout on HTTP client call on line 58           | FIXED      |
| 3 |  .   | src/api/handler.go | nit      | style       | Exported function missing doc comment               | Reported   |
| 4 |  .   | src/models/user.go | warning  | correctness | Nil pointer dereference possible when Email is nil  | FIXED      |

Changes Made
- src/api/handler.go: Parameterized SQL query, added 30s timeout to HTTP client
- src/models/user.go: Added nil check before accessing Email field

Recommendation
Two critical/warning issues were fixed. One nit remains (doc comment) — non-blocking.
Safe to merge after verifying tests pass.
```

### Example Output (Multi-Repo with Cross-Repo Checks)

```
Mode: Fast | Repos: my-api, my-gateway | Diff: 112 lines, 7 files
Spec context: No | Verdict: REQUEST_CHANGES

Issues
| # | Repo       | File                    | Severity | Category    | Issue                                      | Resolution |
|---|------------|-------------------------|----------|-------------|--------------------------------------------|------------|
| 1 | my-api     | src/routes/users.go     | warning  | correctness | New field `role` not validated on input     | FIXED      |
| 2 | my-gateway | src/proxy/users.go      | warning  | style       | Dead code — old endpoint handler on line 89 | FIXED      |

Cross-Repo Compatibility
| # | Type              | Repos Affected       | Severity | Description                                           | Suggestion                           |
|---|-------------------|----------------------|----------|-------------------------------------------------------|--------------------------------------|
| 1 | Breaking change   | my-api, my-gateway   | critical | my-api renamed /users to /v2/users but my-gateway still calls /users | Update my-gateway proxy config       |
| 2 | Dependency        | my-api, my-gateway   | warning  | my-api uses shared-models v2.1 but my-gateway pins v2.0              | Align to v2.1 in both repos         |

Recommendation
Cross-repo breaking change detected — my-gateway will fail at runtime if deployed
with the current my-api changes. Fix the endpoint path before merging.
Deploy together or my-api first, then my-gateway.
```

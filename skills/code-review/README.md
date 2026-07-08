# code-review

> **Note:** This skill is also published to [AgentOps](https://eos2git.cec.lab.emc.com/SolutionPlatform/AgentOps) as the canonical version for the organization. If you're using AgentOps, install from there. This copy is maintained here for teams using agent-toolkit directly.

Code review for one or more repos. Finds bugs, security issues, and performance
problems. Fixes critical and warning issues. Optionally validates against spec
artifacts and contracts if present. Supports multi-repo cross-compatibility checks.
Use when reviewing code changes before pushing or merging.

## Usage

```
/code-review                           # review current repo (diff against HEAD~1)
/code-review main                      # diff against main branch
/code-review my-service                # review a named repo in the workspace
/code-review svc-a svc-b               # review multiple repos + cross-repo checks
/code-review my-service HEAD~3         # diff against specific ref
/code-review --thorough                # adversarial multi-agent review (requires subagent support)
/code-review my-service --cross-repo   # force cross-repo checks for single repo
```

## Modes

| Mode | Trigger | Behavior |
|---|---|---|
| **Fast** (default) | `/code-review` | Single agent reviews and fixes in one pass |
| **Thorough** | `/code-review --thorough` | Two agents debate: Reviewer finds issues, Developer fixes them, up to 2 rounds |

Thorough mode uses subagents and requires **multi-agent orchestration support**. On platforms
without subagent capabilities, `--thorough` falls through to fast mode.

## What It Checks

### Code Quality (always)

The review evaluates each changed file against the loaded checklist (see
[Customization](#customization) below). The default checklist covers:

1. **Correctness** -- logic errors, edge cases, missing error handling
2. **Security** -- secrets, injection, auth, input validation
3. **Performance** -- timeouts, blocking calls, unbounded cardinality
4. **Style & Maintainability** -- naming, dead code, consistency
5. **Testing** -- coverage, determinism, edge cases
6. **API & Integration** -- backward compatibility, schema validation
7. **Data & State** -- migrations, scoping, atomicity
8. **Configuration** -- hardcoded values, defaults, feature flags

Each issue is classified as `critical`, `warning`, or `nit` per the severity guide.
Critical and warning issues are fixed automatically. Nits are reported but don't block.

### Spec Validation (when spec artifacts exist)

When `domains/` and `.specify/` artifacts are present, the review additionally checks:

- **Contract compliance** -- code matches `engineering/contracts/<repo>-contract.md`
- **Task coverage** -- changes implement what `engineering/tasks.md` describes
- **Plan adherence** -- architecture follows `engineering/plan.md`
- **Plan drift** -- flags material deviations from the plan

### Cross-Repo Compatibility (multi-repo or --cross-repo)

When reviewing multiple repos, or with `--cross-repo`:

- **API contract consistency** -- do service interfaces match between producer and consumer?
- **Dependency alignment** -- shared dependencies on compatible versions?
- **Breaking changes** -- does a change in one repo break consumers in another?
- **Deployment compatibility** -- can repos be deployed independently?

## Customization

The skill ships with generic defaults. Teams can override them by placing project-specific
files in the repo root -- no need to fork or modify the skill itself.

### Override Files

At the start of every review, the skill checks for a `.codereview/` directory in the
project root:

| Project file | What it replaces |
|---|---|
| `.codereview/review-checklist.md` | Default `review-checklist.md` in this directory |
| `.codereview/severity-guide.md` | Default `severity-guide.md` in this directory |

If a project file exists, it is used **instead of** the default. If not, the generic
default applies. You can override one without overriding the other.

### Setup

```bash
mkdir -p .codereview

# Start from defaults and customize
cp <path-to-skill>/review-checklist.md .codereview/review-checklist.md
cp <path-to-skill>/severity-guide.md   .codereview/severity-guide.md
# Edit to match your team's standards...
```

Commit `.codereview/` to your repo so the whole team gets the same review standards.

### Custom Checklist Format

A Markdown file with `## Section` headings and `- [ ] Item` entries. Structure it
however you want. Common additions teams make:

- **Domain-specific rules** -- HIPAA compliance, PCI-DSS, GDPR data handling
- **Architecture enforcement** -- microservices boundaries, monorepo conventions
- **Testing policy** -- TDD requirements, coverage thresholds, contract testing
- **Infrastructure** -- Terraform plan review, K8s manifest validation

### Custom Severity Guide Format

Define what counts as `critical`, `warning`, and `nit` for your team. See the default
`severity-guide.md` for the expected format.

## Spec Integration

When `domains/` and `.specify/` artifacts exist in the repo or workspace, the review
automatically reads:

- **`business/spec.md`** -- validates that implementation matches requirements
- **`engineering/plan.md`** -- checks that architecture follows the plan
- **`engineering/tasks.md`** -- verifies all tasks are addressed
- **`engineering/contracts/*.md`** -- compares code against per-repo API contracts
- **`.specify/memory/constitution.md`** -- ensures code follows project principles

The active spec is determined from the current Git branch name (branch maps to a spec
directory under `domains/*/specs/<branch-name>/`).

The summary includes **Contract Compliance**, **Task Coverage**, and **Plan Drift**
sections when spec artifacts are present.

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Main skill prompt (the review workflow) |
| `review-checklist.md` | Default checklist -- what to look for (generic, any project) |
| `severity-guide.md` | Default severity definitions and token optimization rules |

## Requirements

- **Git** -- for diff, log, branch detection
- **Subagent support** -- required only for `--thorough` mode (any platform with multi-agent orchestration)

## Example

Running `/code-review main` on a feature branch produces:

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

Critical and warning issues are fixed automatically. Nits are reported but don't block.

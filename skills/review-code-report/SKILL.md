---
name: review-code-report
description: Comprehensive code review skill that analyzes GitHub repositories and pull requests for security vulnerabilities, code quality issues, bugs, performance problems, and integrated scan results from bd-scan (grype) and prisma-scan (checkov). Fetches real data from GitHub API and optionally clones repositories to run local vulnerability, IaC, and secrets scans. Reports are generated in directory structure: code-review-report/{Org}/{Repo}/{date}/security-code-report.md with summary at code-review-report/{Org}-summary-report.md. Workflow guides located at agent-toolkit/workflows/security-code-report/.
---

# Review Code Report

## When to use this skill

Use this skill when you need to perform a comprehensive code review of GitHub repositories and pull requests at the organization level, specifically for the eos2git.cec.lab.emc.com GitHub Enterprise instance. This skill is triggered when a user requests code quality analysis, vulnerability scanning, or security reviews for non-archived repositories within a specific organization (e.g., DCM).

This skill integrates with:
- **bd-scan** (grype) — Dependency vulnerability scanning (CVEs, license issues, SCA)
- **prisma-scan** (checkov) — IaC misconfiguration and secrets detection

## Instructions

### Input

- **organization**: The GitHub organization name (e.g., "DCM")
- **github_url**: Base GitHub Enterprise URL (default: https://eos2git.cec.lab.emc.com/)
- **repositories**: Optional list of specific repositories to review (if not provided, must specify with --repo or --repos)
- **review_prs**: Boolean flag to include pull request reviews (default: true)
- **clone**: Boolean flag to clone repos locally and run grype + checkov scans (default: false)
- **scan_path**: Optional path to an already-cloned local repository to scan
- **no_verify_ssl**: Boolean flag to disable SSL verification for self-signed certificates

### Steps

1. **Initialize Review Context**
   - Connect to GitHub Enterprise instance at the specified URL
   - Authenticate using available credentials
   - Verify organization access and permissions

2. **Discover Repositories**
   - List all repositories in the specified organization
   - Filter out archived repositories
   - If specific repositories are provided, validate they exist and are accessible
   - Identify the primary programming languages for each repository

3. **Perform Source Code Analysis**
   - For each repository, analyze files based on priority languages:
     - **Golang**: Check for goroutine leaks, incorrect error handling, race conditions, resource cleanup
     - **Python**: Check for memory leaks, circular references, unused imports, security issues
     - **Java**: Check for memory leaks, resource leaks, thread safety issues, null pointer exceptions
     - **Shell scripts (.sh)**: Check for security vulnerabilities, proper error handling, hardcoded secrets
     - **Markdown (.md)**: Check for broken links, outdated documentation, security-sensitive information
     - **YAML (.yaml/.yml)**: Check for syntax errors, hardcoded secrets, configuration issues
   - Analyze code quality metrics (cyclomatic complexity, code duplication, maintainability)
   - Identify performance bottlenecks and inefficient patterns
   - Detect common code bugs and anti-patterns

4. **Review Pull Requests**
   - List all open pull requests for each repository
   - Analyze PR changes for:
     - Security vulnerabilities (SQL injection, XSS, command injection, etc.)
     - Code quality issues (naming conventions, code structure, documentation)
     - Bugs and logic errors
     - Performance regressions
     - Memory leak risks
   - Review PR descriptions and commit messages for completeness

5. **Run Local Security Scans** (when `--clone` or `--scan-path` is used)
   - **grype (bd-scan)**: Scan dependencies for CVEs, license issues, and policy violations
     - Auto-detects package managers (Go, npm, pip, Maven, Ruby, .NET, etc.)
     - Reports vulnerability ID, severity, affected package, fix versions, and remediation commands
   - **checkov (prisma-scan)**: Scan for IaC misconfigurations and hardcoded secrets
     - Checks Dockerfiles, Kubernetes manifests, and secret patterns
     - Reports check ID, severity, file location, and fix guidance
   - Clone repository locally (shallow clone with `--depth 1`) if `--clone` is specified
   - Merge all scan findings into the security analysis with severity counts
   - Clean up cloned repository after scanning

6. **Generate Comprehensive Report**
   - Organize findings by category:
     - **Security Vulnerabilities**: Critical, High, Medium, Low severity
     - **Code Quality Issues**: Maintainability, readability, technical debt
     - **Bugs**: Logic errors, null pointer exceptions, race conditions
     - **Performance Issues**: Memory leaks, resource leaks, inefficient algorithms
     - **Scan Results**: grype (bd-scan) dependency CVEs, checkov (prisma-scan) IaC/secrets findings
   - Provide actionable recommendations with **step-by-step fix instructions** per finding
   - Include file paths, line numbers, "Why it matters" explanations, and exact remediation commands
   - Prioritize issues by severity and impact in a dynamic **Prioritized Action Plan**
   - Generate summary statistics per repository and across the organization

7. **Format and Deliver Output**
   - Reports generated at `code-review-report/{Org}/{Repo}/{date}/security-code-report.md` and `.json`
   - Summary report at `code-review-report/{Org}-summary-report.md`
   - Include executive summary with risk rating (🔴 CRITICAL / 🟠 HIGH / 🟡 MEDIUM / 🟢 LOW)
   - Provide detailed technical findings with per-finding fix steps for developers
   - Dynamic prioritized action plan customized to actual findings

### Output

- **Executive Summary**: High-level overview of findings across all repositories
- **Repository-Level Reports**: Detailed findings for each repository including:
  - Repository name and URL
  - Primary languages and file count
  - Security vulnerabilities (by severity)
  - Code quality metrics
  - Bug count and types
  - Performance issues identified
  - Memory leak risks
  - grype (bd-scan) dependency vulnerability findings with CVE IDs, packages, fix versions
  - checkov (prisma-scan) IaC and secrets findings with check IDs, file locations, remediation
- **Pull Request Review**: Summary of open PRs with identified issues
- **Recommendations**: Prioritized actionable items with remediation guidance
- **Statistics**: Aggregate metrics across the organization including scan tool finding counts

## Gotchas

- **grype** must be installed locally for bd-scan integration (`curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin`)
- **checkov** must be installed locally for prisma-scan integration (`pip install checkov`)
- Use `--no-verify-ssl` for GitHub Enterprise instances with self-signed certificates
- Use `--clone` to enable local scanning — the script will shallow-clone, scan, and clean up automatically
- grype first-run downloads a ~200MB vulnerability database; subsequent runs use the cached copy
- checkov requires Python 3.7+
- Large repositories may require pagination or time-boxed analysis to avoid timeouts (5 min timeout per scan tool)
- Private repositories require appropriate access permissions via GITHUB_TOKEN
- Rate limiting may apply to GitHub API calls - implement appropriate delays
- Memory leak detection in interpreted languages (Python) may require runtime analysis or specialized tools
- Some vulnerabilities may only be detectable through dynamic analysis or runtime testing
- For **autonomous, scheduled** scanning with auto-fix PRs, use the [`security-report-agent`](../../agents/security-report-agent/)

## Examples

### Example Input

```bash
# Workflow runner — single command (recommended)
python3 scripts/run_workflow.py --org DCM --repo auto-onboarding-service-dtmi

# Direct script — GitHub API only (no scanning)
python3 scripts/run_review.py --org DCM --repo my-repo --no-verify-ssl

# Direct script — full scan
python3 scripts/run_review.py --org DCM --repo my-repo --clone --no-verify-ssl
```

### Example Output

```
╔══════════════════════════════════════════════════════════════╗
║           Review Code Report — Workflow Runner               ║
║    Integrated: bd-scan (grype) + prisma-scan (checkov)       ║
╚══════════════════════════════════════════════════════════════╝

Phase 1: Pre-flight Checks
──────────────────────────────────────────────────
✓ Python 3.10.12
✓ git available
✓ GITHUB_TOKEN is set (40 chars)
✓ Python dependencies OK
✓ grype (bd-scan) — installed
✓ checkov (prisma-scan) — 3.2.510

Phase 2: Running Code Review + Security Scans
──────────────────────────────────────────────────
Analyzing repository: auto-onboarding-service-dtmi (REAL DATA)
  � Deep security analysis (file content + PR diffs)...
  📥 Cloning auto-onboarding-service-dtmi for local scanning...
  🔍 Running grype dependency vulnerability scan (bd-scan)...
  🔍 Running checkov IaC + secrets scan (prisma-scan)...
  ✓ Generated report for auto-onboarding-service-dtmi → code-review-report/DCM/auto-onboarding-service-dtmi/2026-04-21/

Phase 3: Report Summary
──────────────────────────────────────────────────
✓ Summary report:  code-review-report/DCM-summary-report.md
✓ auto-onboarding-service-dtmi:
    Markdown: code-review-report/DCM/auto-onboarding-service-dtmi/2026-04-21/security-code-report.md
    Security: 3 Critical, 19 High, 18 Medium, 5 Low
    Quality:  A (98/100)
    grype:    37 dependency vulnerabilities
    checkov:  2 IaC/secrets findings
    JSON:     code-review-report/DCM/auto-onboarding-service-dtmi/2026-04-21/security-code-report.json

✓ Workflow complete
```

### Example Report Content

Each finding includes **"Why it matters"** + **step-by-step fix instructions**, grouped cleanly by severity:

```markdown
### 1. 🟠 Sensitive File — High

**Description:** Environment file may contain secrets: `.env`
**File:** `.env`
**Why it matters:** Environment files often contain database passwords, API keys...
**Suggested Fix:**
  Steps to fix:
  1. Add .env to .gitignore: echo ".env" >> .gitignore
  2. Remove from tracking: git rm --cached .env
  3. Create .env.example with placeholder values
  4. Rotate any credentials that were in the committed .env
  5. Use CI/CD secrets injection for deployment environments

---

## Dependency Vulnerability Scan (grype / bd-scan)

**Total Findings:** 5

| Severity | Count |
|----------|-------|
| Critical | 1 |
| High | 2 |
| Medium | 2 |

### 🔴 Critical Severity Dependencies

#### 1. GHSA-p77j-4mvh-x3m3 — `google.golang.org/grpc@v1.64.1`

**Description:** gRPC-Go has an authorization bypass via missing leading slash in :path

**Fix Version(s):** 1.64.2, 1.65.0

**Suggested Fix:**
```
Upgrade google.golang.org/grpc from v1.64.1 → 1.64.2
Steps:
1. Run: go get google.golang.org/grpc@v1.64.2
2. Run: go mod tidy
3. Run: go build ./... (verify compilation)
4. Run: go test ./... (verify no regressions)
5. Review CHANGELOG for breaking changes
```

**Reference:** https://github.com/advisories/GHSA-p77j-4mvh-x3m3

---

## IaC & Secrets Scan (checkov / prisma-scan)

**Total Findings:** 2

| Severity | Count |
|----------|-------|
| High | 2 |

### 🟠 High Severity Configurations

#### 1. CKV_DOCKER_2 — IaC Misconfiguration

**File:** `/Dockerfile`

**Check:** Ensure that HEALTHCHECK instructions have been added to container images

**Suggested Fix:**
```
🟠 HIGH — Dockerfile missing HEALTHCHECK instruction.
Steps to fix:
1. Add HEALTHCHECK to your Dockerfile:
   HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
     CMD curl -f http://localhost:8080/health || exit 1
2. If curl is not available, use a lightweight alternative:
   HEALTHCHECK CMD wget -q --spider http://localhost:8080/health || exit 1
Verify: docker inspect --format='{{.State.Health.Status}}' <container>
```
```

# bd-scan

Comprehensive local dependency vulnerability scanning using grype:
- **Multi-language support**: Go, npm, pip, Maven, Ruby, .NET, PHP, Rust, and more
- **Vulnerability detection**: CVEs from NVD, GitHub Security Advisories, etc.
- **License detection**: Identifies component licenses for compliance
- **SBOM generation**: Creates software bill of materials

Shows prioritized findings, investigates specific CVEs, recommends remediation.
No server connection or credentials needed -- all scanning is done locally.

## Quick Start (For Beginners)

**Just run the skill - it will auto-install everything needed:**

```bash
/bd-scan --repo /path/to/your/repo
```

That's it! On first run, it will:
- ✅ Auto-install grype if not found (~30 seconds)
- ✅ Scan your repository for vulnerabilities
- ✅ Show prioritized findings with remediation steps

**Subsequent runs are instant** - no re-installation needed.

## Daily Usage (After First Run)

Once dependencies are installed, daily usage is simple:

```bash
# Scan current repository
/bd-scan

# Scan a specific repository
/bd-scan --repo /path/to/repo

# Get detailed report with remediation
/bd-scan --report
```

**Output includes:**
- Prioritized vulnerability list (Critical → Low)
- Exact file locations
- Specific upgrade commands for each vulnerability
- CVSS scores and severity ratings
- Reference links for more information

## Usage

```
/bd-scan                                        # scan current repo for vulnerabilities
/bd-scan --repo /path/to/repo                   # scan a specific repository
/bd-scan --file path/to/file.go                 # scan dependencies in a specific file
/bd-scan --severity Critical                    # filter by severity
/bd-scan --report                               # generate markdown vulnerability report
/bd-scan --limit 20                             # show up to 20 results (default: 10)
```

## Capabilities

| Capability | What it does | Trigger |
|---|---|---|
| **Scan Repository** | Runs grype locally, detects dependencies, checks for vulns | Initial invocation, "scan this repo" |
| **Investigate Vulnerability** | Full CVE details from NVD: description, CVSS, affected code, remediation | Pick a number or provide CVE ID |
| **Component Analysis** | Lists detected components, cross-references with codebase | "what components are affected" |
| **Generate Report** | Compiles findings into a markdown summary report | "generate report", `--report` |
| **Scan Specific File** | Extracts dependencies from a file and checks for vulns | `--file`, "scan this file" |

## Setup

**No setup required!** The skill will auto-install grype on first run if it's not found.

### First Run (What to Expect)

When you run `/bd-scan` for the first time:
1. The skill checks if grype is installed
2. If not found, it auto-installs grype (takes ~30 seconds)
3. After installation, the scan runs normally
4. Subsequent runs are instant (no re-installation needed)

**Example first-run output:**
```
grype not found. Installing...
Installing grype binary to ~/.local/bin...
✓ grype installed successfully: grype 0.111.0

Scanning: /home/user/my-service
...
```

### Manual Installation (Optional)

If you prefer to install manually:

```bash
# macOS
brew install grype

# Linux
curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin

# Or use the provided install script:
bash skills/bd-scan/scripts/install-grype.sh

# Verify:
grype version
```

No server credentials needed -- all scanning is local.

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Main skill prompt (capabilities, API calls, output formats) |
| `skill.yaml` | Catalog metadata (version, author, tags) |
| `README.md` | This file -- human-facing documentation |
| `scripts/install-grype.sh` | Auto-install script for grype (optional) |

## Requirements

- **grype** -- single binary, no Java/Python needed (Apache 2.0 licensed)
- **Internet access** -- for downloading vulnerability database (first run)
- **python3** -- for parsing JSON output (optional, can use jq instead)
- **Git** -- for repo detection, PR file diffing, branch info
- **GitHub CLI (`gh`)** -- for PR scanning (optional, falls back to git diff)
- **Any AI agent platform** that supports skill loading and shell execution
- **No server credentials needed** -- all scanning is local

## Example

```
/bd-scan
```

```
grype version: 0.74.x

Scanning: /home/user/my-service
Running grype (local mode, no server upload)...

grype Scan Results (local):

| #  | Severity | CVE ID          | Component           | Version  | CVSS | Remediation       |
|----|----------|-----------------|---------------------|----------|------|-------------------|
| 1  | CRITICAL | CVE-2024-22262  | spring-web          | 5.3.27   | 9.1  | Upgrade to 5.3.34 |
| 2  | HIGH     | CVE-2024-29025  | netty-codec-http    | 4.1.100  | 7.5  | Upgrade to 4.1.108|
| 3  | HIGH     | CVE-2024-25710  | commons-compress    | 1.24.0   | 7.1  | Upgrade to 1.26.1 |
| 4  | MEDIUM   | CVE-2024-22257  | spring-security     | 5.8.8    | 5.4  | Upgrade to 5.8.11 |
| 5  | LOW      | CVE-2024-22259  | spring-web          | 5.3.27   | 3.7  | Upgrade to 5.3.34 |

5 vulnerabilities found (1 Critical, 2 High, 1 Medium, 1 Low).
Pick a number to investigate, or ask for more details.
```

### Investigate a vulnerability

```
/bd-scan  (then pick #1)
```

```
=== CVE-2024-22262: Spring Framework URL Parsing Vulnerability ===

Severity:      CRITICAL (CVSS: 9.1)
Component:     spring-web 5.3.27 → Fix: 5.3.34
Source:        NVD

Description:
  Open redirect / SSRF via UriComponentsBuilder with external input.

Affected code:
  - src/main/java/com/example/controller/RedirectController.java:34
  - src/main/java/com/example/service/ApiClient.java:78

Recommended fix:
  1. Upgrade spring-web to 5.3.34 in pom.xml
  2. Run mvn dependency:resolve

Apply this fix? Say "fix it" to upgrade.
```

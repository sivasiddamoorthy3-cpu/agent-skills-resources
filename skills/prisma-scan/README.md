# prisma-scan

Comprehensive local security scanning combining multiple tools:
- **checkov** - IaC misconfigurations and secret detection
- **grype** - Dependency vulnerability scanning (SCA)
- **govulncheck** - Go-specific vulnerability analysis (optional)

Shows prioritized findings, investigates specific issues, recommends remediation.
No server connection or credentials needed -- all scanning is local.

## Quick Start (For Beginners)

**Just run the skill - it will auto-install everything needed:**

```bash
/prisma-scan --repo /path/to/your/repo
```

That's it! On first run, it will:
- ✅ Auto-install checkov if not found (~1-2 minutes)
- ✅ Auto-install grype if not found (~30 seconds)
- ✅ Run comprehensive scan (IaC + secrets + dependencies)
- ✅ Show prioritized findings with remediation steps

**Subsequent runs are instant** - no re-installation needed.

## Daily Usage (After First Run)

Once dependencies are installed, daily usage is simple:

```bash
# Scan current repository
/prisma-scan

# Scan a specific repository
/prisma-scan --repo /path/to/repo

# Get detailed report with remediation
/prisma-scan --report
```

**Output includes:**
- Prioritized findings (Critical → Low)
- IaC misconfigurations, secrets, and dependency CVEs
- Exact file locations
- Specific remediation commands for each issue
- CVSS scores and severity ratings
- Reference links for more information

## Usage

```
/prisma-scan                                     # scan current directory for vulnerabilities
/prisma-scan --repo /path/to/repo                # scan a specific repository
/prisma-scan --file path/to/file.py              # scan a specific file
/prisma-scan --image nginx:latest                # scan a container image
/prisma-scan --severity Critical                 # filter by severity
/prisma-scan --report                            # generate markdown vulnerability report
/prisma-scan --secrets                           # show only secret/credential detections
/prisma-scan --iac                               # scan IaC files only (Dockerfile, Terraform, K8s)
/prisma-scan --limit 20                          # show up to 20 results (default: 10)
```

## Capabilities

| Capability | What it does | Trigger |
|---|---|---|
| **Scan Code / Repository** | Scans repo for vulnerabilities, misconfigs, and secrets | Initial invocation, "scan this repo" |
| **Scan Container Image / Dockerfile** | Scans Dockerfiles for misconfigurations | `--image`, "scan this image" |
| **Investigate Finding** | Full details: CVE/CWE info, affected code, fix guidance | Pick a number or provide CVE/check ID |
| **Secret Detection** | Finds hardcoded secrets, credentials, API keys | `--secrets`, "check for secrets" |
| **IaC Scanning** | Checks Dockerfile, Terraform, K8s manifests for misconfigs | `--iac`, "check Dockerfile" |
| **Generate Report** | Compiles findings into a markdown summary report | `--report`, "generate report" |
| **Apply Remediation** | Applies fix for a specific finding (with confirmation) | "fix it", "apply the fix" |
| **Scan Specific File** | Scans a single file for all applicable checks | `--file`, "scan this file" |

## Setup

**No setup required!** The skill will auto-install checkov and grype on first run if they're not found.

### First Run (What to Expect)

When you run `/prisma-scan` for the first time:
1. The skill checks if checkov is installed
2. If not found, it auto-installs checkov via pip (takes ~1-2 minutes)
3. The skill checks if grype is installed
4. If not found, it auto-installs grype (takes ~30 seconds)
5. The skill checks for govulncheck (optional for Go repos)
6. After installation, the comprehensive scan runs
7. Subsequent runs are instant (no re-installation needed)

**Example first-run output:**
```
checkov not found. Installing...
Installing checkov via pip3...
✓ checkov installed successfully: 3.2.x

grype not found. Installing...
Installing grype binary to ~/.local/bin...
✓ grype installed successfully: 0.111.0

Scanning: /home/user/my-service
Running comprehensive scan: checkov (IaC+secrets) + grype (SCA) + govulncheck (Go)...
...
```

### Manual Installation (Optional)

If you prefer to install manually:

```bash
# Install checkov (for IaC + secrets)
pip install checkov
# Or: pipx install checkov

# Install grype (for dependency CVEs)
brew install grype  # macOS
# Or: curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin

# Install govulncheck (optional, for Go repos)
go install golang.org/x/vuln/cmd/govulncheck@latest

# Or use the provided install scripts:
bash skills/prisma-scan/scripts/install-checkov.sh

# Verify:
checkov --version
grype version
govulncheck -version  # if installed
```

No server credentials needed -- all scanning is local.

**Why multiple tools?**
- checkov excels at IaC and secrets but has limited SCA in local mode
- grype provides comprehensive dependency CVE scanning for all languages
- govulncheck adds Go-specific vulnerability analysis
- Combined, they match or exceed server-based scanning coverage

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Main skill prompt (capabilities, API calls, output formats) |
| `skill.yaml` | Catalog metadata (version, author, tags) |
| `README.md` | This file -- human-facing documentation |
| `scripts/install-checkov.sh` | Auto-install script for checkov (optional) |

## Requirements

- **checkov** -- for IaC misconfigurations and secret detection (install via pip)
- **grype** -- for dependency vulnerability scanning (install via brew or binary)
- **govulncheck** -- optional, for Go-specific vulnerability analysis
- **Python 3.7+** -- required by checkov
- **Git** -- for repo detection, file diffing
- **Docker** -- only if scanning container images via `--image`
- **Any AI agent platform** that supports skill loading and shell execution
- **No server credentials needed** -- all scanning is local

## Example

```
/prisma-scan
```

```
Checkov version: 3.2.x
Scan method: checkov (local)
Scan scope: /home/user/my-service

checkov Scan Results (local):

| #  | Severity | Type          | Check ID       | File:Line              | Description                       |
|----|----------|---------------|----------------|------------------------|-----------------------------------|
| 1  | CRITICAL | Vulnerability | CVE-2024-3094  | requirements.txt:12    | RCE in xz-utils 5.6.0            |
| 2  | HIGH     | Secret        | CKV_SECRET_6   | src/config.py:28       | Hardcoded AWS access key          |
| 3  | HIGH     | IaC Misconfig | CKV_DOCKER_2   | Dockerfile:1           | Container running as root         |
| 4  | MEDIUM   | IaC Misconfig | CKV_K8S_17     | deploy/app.yaml:15     | No CPU/memory limits set          |

4 findings (1 Critical, 2 High, 1 Medium).
Pick a number to investigate, or ask for more details.
```

### Investigate a finding

```
/prisma-scan  (then pick #3)
```

```
=== CKV_DOCKER_2: Container running as root ===

Severity:      HIGH
Type:          IaC Misconfiguration
CWE:           CWE-250 (Execution with Unnecessary Privileges)
File:          Dockerfile:1

Description:
  No non-root USER specified. Containers default to root.

Recommended fix:
  Add USER directive before CMD:
    RUN useradd -r -s /bin/false appuser
    USER appuser

Apply this fix? Say "fix it" to update the Dockerfile.
```

### Dockerfile scan

```
/prisma-scan --file Dockerfile
```

```
Dockerfile / Container Scan: Dockerfile

| #  | Severity | Check ID       | Line | Description                     |
|----|----------|----------------|------|---------------------------------|
| 1  | HIGH     | CKV_DOCKER_2   | 1    | Container running as root       |
| 2  | HIGH     | CKV_DOCKER_3   | 1    | No HEALTHCHECK defined          |
| 3  | MEDIUM   | CKV_DOCKER_7   | 3    | Using latest tag for base image |

3 misconfigurations found. Pick a number for fix guidance.
```

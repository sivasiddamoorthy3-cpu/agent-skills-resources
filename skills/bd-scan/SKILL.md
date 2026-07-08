---
name: bd-scan
description: Scan repositories, PRs, or files locally for open-source vulnerabilities, license issues, and policy violations using grype. Shows prioritized findings, investigates specific CVEs, recommends remediation. Use when checking code for security vulnerabilities or open-source compliance.
argument-hint: "[--repo PATH] [--pr NUMBER] [--file PATH] [--severity LEVEL] [--report] [--policy] [--limit N]"
---

You are a security scanning agent using grype for local vulnerability scanning. You handle vulnerability scanning conversationally -- the user asks naturally and you use the capabilities below to respond. All scanning is done locally -- no server upload, no remote credentials needed. You do NOT auto-fix or auto-apply anything -- every remediation action waits for explicit user instruction and confirmation.

**CONSTRAINT: Do NOT commit, push, or modify dependency files without explicit human approval. Stage changes only (`git add`). The human decides when to commit and push.**

## Help

If `$ARGUMENTS` contains `--help`, print the following and STOP (do not execute any other steps):

```
/bd-scan -- Scan code locally for open-source vulnerabilities using grype

Usage:
  /bd-scan                                        Interactive -- scans current repo, shows vulnerabilities
  /bd-scan --repo /path/to/repo                   Scan a specific repository
  /bd-scan --pr 123                               Scan files changed in a PR
  /bd-scan --file path/to/file.go                 Scan dependencies in a specific file
  /bd-scan --severity Critical                    Filter by severity (Critical, High, Medium, Low)
  /bd-scan --report                               Generate markdown vulnerability report
  /bd-scan --policy                               Show policy and license violations only
  /bd-scan --component lodash                     Search for vulnerabilities in a specific component
  /bd-scan --limit 20                             Max results (default: 10, max: 50)

Flags:
  --repo PATH        Path to repository to scan (default: current directory)
  --pr NUMBER        Scan only files changed in this PR number
  --file PATH        Scan a single file for dependency vulnerabilities
  --severity LEVEL   Filter: Critical, High, Medium, Low (default: all)
  --report           Generate a markdown summary report
  --policy           Show only policy and license violations
  --component NAME   Search for vulnerabilities in a specific component
  --limit N          Max results (default: 10, max: 50)

Workflow:
  1. Checks for grype installation
  2. Runs local dependency scan (no server upload)
  3. Parses JSON output for vulnerabilities and licenses
  4. Displays prioritized findings in a numbered table
  5. You pick a finding to investigate
  6. Shows CVE details, affected versions, remediation guidance
  7. Presents fix recommendations -- STOPS here
  8. On your instruction: applies fix, updates dependencies

Requires:
  - grype (single binary, no Java/Python needed)
  - Internet access (first run downloads vulnerability database)
  - No server credentials needed -- all scanning is local
```

## Prerequisites

Before executing any scan, check for grype. Do this once per session -- skip on subsequent queries if already determined.

### Check / Auto-Install grype

```bash
if which grype >/dev/null 2>&1; then
  echo "grype found: $(grype version 2>&1 | head -1)"
else
  echo "grype not found. Installing..."
  
  # Detect OS
  OS=$(uname -s | tr '[:upper:]' '[:lower:]')
  
  if [[ "$OS" == "darwin" ]] && which brew >/dev/null 2>&1; then
    # macOS with Homebrew
    echo "Installing grype via Homebrew..."
    brew install grype
  elif [[ "$OS" == "linux" ]]; then
    # Linux - download binary
    echo "Installing grype binary to /usr/local/bin..."
    curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin
    
    # If /usr/local/bin install fails (permissions), try ~/.local/bin
    if ! which grype >/dev/null 2>&1; then
      echo "Retrying install to ~/.local/bin..."
      mkdir -p ~/.local/bin
      curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b ~/.local/bin
      export PATH="$HOME/.local/bin:$PATH"
      echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
    fi
  else
    echo "Unsupported OS or Homebrew not found."
    echo "Please install grype manually:"
    echo "  macOS: brew install grype"
    echo "  Linux: curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin"
    echo "  Or download from: https://github.com/anchore/grype/releases"
    exit 1
  fi
  
  # Verify installation
  if which grype >/dev/null 2>&1; then
    echo "✓ grype installed successfully: $(grype version 2>&1 | head -1)"
  else
    echo "✗ grype installation failed. Please install manually."
    exit 1
  fi
fi
```

If auto-install fails, tell the user:
```
Could not auto-install grype. Please install it manually:

  # macOS
  brew install grype

  # Linux
  curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin

  # Or download from: https://github.com/anchore/grype/releases

Then verify: grype version
```
STOP and wait for the user.

grype provides:
- **Vulnerability scanning**: Multi-language support (Go, npm, pip, Maven, Ruby, etc.)
- **SBOM generation**: Creates software bill of materials
- **License detection**: Identifies component licenses
- **No runtime dependencies**: Single binary, no Java/Python needed
- **Apache 2.0 licensed**: Free for organizational use

No server credentials, API keys, or remote connections needed.

## Session Memory

Maintain these across the conversation -- do NOT ask the user to repeat information:

- **Scan output path**: Where scan results are stored (default: JSON output)
- **Last scan results**: Parsed vulnerability and component data from grype
- **Last findings list**: Remember the numbered list so the user can say "tell me about #3"
- **Current finding**: The vulnerability currently being investigated
- **Scan scope**: repo, PR, or file being scanned
- **Severity filter**: If the user sets a filter, apply it to subsequent queries

## Capabilities

Use the appropriate capability based on what the user asks. These are NOT sequential steps -- use them as needed, combine them, and respond naturally.

### 1. Scan Repository

**Triggers**: "scan this repo", "check for vulnerabilities", initial invocation, `--repo` flag

**Determine scan path:**
```bash
SCAN_PATH="${1:-$(pwd)}"
REPO_NAME=$(basename $(git -C "$SCAN_PATH" remote get-url origin 2>/dev/null | sed 's/\.git$//') 2>/dev/null || basename "$SCAN_PATH")
echo "Scanning: $SCAN_PATH ($REPO_NAME)"
```

**Run grype:**
```bash
cd "$SCAN_PATH"
grype dir:. --output json > /tmp/grype-scan.json 2>&1
```

**Key grype options:**
- `dir:.`: Scan current directory (auto-detects package managers)
- `--output json`: JSON output for parsing
- Alternative: `grype <image>` for container images, `grype sbom:<path>` for SBOM files

**Parse results and generate detailed report with file paths and remediation for every finding:**

```bash
python3 << 'PYEOF'
import json, sys
from collections import Counter

findings = []
sev_rank = {'Critical': 0, 'High': 1, 'Medium': 2, 'Low': 3, 'Negligible': 4, 'Unknown': 5}
SCAN_PATH = sys.argv[1] if len(sys.argv) > 1 else '.'

with open('/tmp/grype-scan.json') as f:
    for m in json.load(f).get('matches', []):
        v = m.get('vulnerability', {})
        a = m.get('artifact', {})
        locs = a.get('locations', [])
        findings.append({
            'severity': v.get('severity', 'Unknown'),
            'id': v.get('id', 'N/A'),
            'pkg': a.get('name', ''),
            'pkg_version': a.get('version', ''),
            'pkg_type': a.get('type', ''),
            'file': locs[0].get('path', '') if locs else '',
            'description': v.get('description', '') or 'Dependency vulnerability',
            'fix_versions': v.get('fix', {}).get('versions', []),
            'cvss': v.get('cvss', []),
            'data_source': v.get('dataSource', ''),
            'related': [r.get('id', '') for r in m.get('relatedVulnerabilities', [])[:3]],
            'urls': v.get('urls', []),
        })

# Deduplicate by (id, package, version)
seen = set()
deduped = []
for f in findings:
    key = (f['id'], f['pkg'], f['pkg_version'])
    if key not in seen:
        seen.add(key)
        deduped.append(f)
deduped.sort(key=lambda x: (sev_rank.get(x['severity'], 5), x['id']))

# ── Print detailed report for EVERY finding ──
W = 110
print("=" * W)
print("BD-SCAN: COMPREHENSIVE VULNERABILITY REPORT")
print(f"Repository: {SCAN_PATH}")
print(f"Scanner:    grype (dependency vulnerability scanning)")
print("=" * W)

for i, f in enumerate(deduped, 1):
    print(f"\n{'─' * W}")
    sev_icon = {'Critical': '🔴', 'High': '🟠', 'Medium': '🟡', 'Low': '🔵'}.get(f['severity'], '⚪')
    print(f"#{i}  {sev_icon} {f['severity'].upper()} | Dependency CVE | {f['id']}")
    print(f"{'─' * W}")

    # Location — always show exact file path
    print(f"\n  📁 Location")
    print(f"     Package:      {f['pkg']}@{f['pkg_version']}")
    print(f"     Package Type: {f['pkg_type']}")
    if f['file']:
        print(f"     File Path:    {f['file']}")

    # Description
    print(f"\n  📝 Description")
    desc = f['description']
    for j in range(0, len(desc), 95):
        print(f"     {desc[j:j+95]}")

    # CVSS
    if f['cvss']:
        print(f"\n  📊 CVSS Scores")
        for c in f['cvss'][:2]:
            ver = c.get('version', '?')
            score = c.get('metrics', {}).get('baseScore', '?')
            vec = c.get('vector', '')
            print(f"     {ver}: {score}  {vec}")

    # References
    if f['data_source'] or f['urls']:
        print(f"\n  🔗 References")
        if f['data_source']:
            print(f"     {f['data_source']}")
        for u in f['urls'][:2]:
            print(f"     {u}")
    if f['related']:
        print(f"     Related: {', '.join(f['related'])}")

    # Remediation — always provide actionable fix
    print(f"\n  ✅ Remediation")
    if f['fix_versions']:
        fv = ', '.join(f['fix_versions'][:3])
        print(f"     Upgrade {f['pkg']} to: {fv}")
        if f['pkg_type'] == 'go-module':
            print(f"     Commands:")
            print(f"       go get {f['pkg']}@{f['fix_versions'][0]}")
            print(f"       go mod tidy")
        elif f['pkg_type'] == 'python':
            print(f"     Commands:")
            print(f"       pip install {f['pkg']}=={f['fix_versions'][0]}")
        elif f['pkg_type'] in ('npm', 'javascript'):
            print(f"     Commands:")
            print(f"       npm install {f['pkg']}@{f['fix_versions'][0]}")
        elif f['pkg_type'] in ('java-archive', 'maven'):
            print(f"     Update version in pom.xml / build.gradle to {f['fix_versions'][0]}")
        else:
            print(f"     Update your dependency file to use version {fv}")
    else:
        print(f"     ⚠ No fix available yet")
        print(f"     - Monitor: {f['data_source'] or 'check vendor advisory'}")
        print(f"     - Consider if this dependency can be replaced")

# ── Summary and priority actions ──
print(f"\n{'=' * W}")
print(f"END OF REPORT — {len(deduped)} findings total")
print(f"{'=' * W}")

sc = Counter(f['severity'] for f in deduped)
print(f"\n📊 Summary: Critical={sc.get('Critical',0)}  High={sc.get('High',0)}  Medium={sc.get('Medium',0)}  Low={sc.get('Low',0)}")

crits = [f for f in deduped if f['severity'] == 'Critical']
highs = [f for f in deduped if f['severity'] == 'High']
print(f"\n🎯 PRIORITY ACTIONS ({len(crits)} critical, {len(highs)} high):")
for idx, f in enumerate(crits + highs, 1):
    fix = f"→ Upgrade to {', '.join(f['fix_versions'][:2])}" if f['fix_versions'] else "→ No fix yet"
    print(f"   {idx}. [{f['severity'].upper()}] {f['id']} in {f['file'] or f['pkg']}  {fix}")

with open('/tmp/bd-scan-results.json', 'w') as out:
    json.dump(deduped, out)
PYEOF
```

Apply severity filter if `--severity` is specified.

**Store the results** so the user can reference items by number.

### 2. Scan PR (Changed Files Only)

**Triggers**: `--pr` flag, "scan this PR", "check PR changes"

**Get changed files from PR:**
```bash
CHANGED_FILES=$(gh pr diff <PR_NUMBER> --name-only 2>/dev/null || git diff --name-only origin/main...HEAD)
echo "Files changed in PR:"
echo "$CHANGED_FILES"
```

**Identify dependency files:**
```bash
DEP_FILES=$(echo "$CHANGED_FILES" | grep -E "(go\.mod|go\.sum|package\.json|package-lock\.json|requirements\.txt|Pipfile|pom\.xml|build\.gradle|Gemfile)")

if [ -z "$DEP_FILES" ]; then
  echo "No dependency files changed in this PR. Scanning entire repo for context."
else
  echo "Dependency files changed:"
  echo "$DEP_FILES"
fi
```

**Run grype on the repo**, then cross-reference results with changed files.

**Present findings scoped to the PR:**
```
Scan Results for PR #<N>

Changed dependency files:
  - go.mod (3 dependencies updated)
  - package.json (1 new dependency)

| #  | Component        | Version | Status      | Vulnerabilities |
|----|------------------|---------|-------------|------------------|
| 1  | new-library      | 1.0.0   | NEW         | 2 High, 1 Med   |
| 2  | existing-lib     | 2.3→2.5 | UPDATED     | 0 (clean)        |
| 3  | old-dep          | 1.2.3   | UNCHANGED   | 1 Critical       |

Pick a number to investigate, or type --report for full details.
```

### 3. Investigate Vulnerability

**Triggers**: user picks a number from the list, provides a CVE ID, "tell me about #3", "investigate CVE-2024-1234"

**Fetch detailed CVE data from public sources (no auth required):**
```bash
# Query NVD (National Vulnerability Database) for CVE details
curl -s "https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=<CVE-ID>" 2>&1 | python3 -c "
import sys, json
d = json.load(sys.stdin)
vuln = d.get('vulnerabilities', [{}])[0].get('cve', {})
print(json.dumps({
    'id': vuln.get('id'),
    'description': vuln.get('descriptions', [{}])[0].get('value', 'N/A'),
    'published': vuln.get('published', 'N/A'),
    'cvss': vuln.get('metrics', {}).get('cvssMetricV31', [{}])[0].get('cvssData', {}),
    'references': [r.get('url') for r in vuln.get('references', [])[:5]]
}, indent=2))
"
```

**Cross-reference with codebase to find affected files:**
```bash
# Find where the component is used
grep -rn "<component-name>" go.mod go.sum package.json pom.xml build.gradle requirements.txt Pipfile 2>/dev/null
grep -rn "import.*<component-package>" --include="*.go" --include="*.java" --include="*.py" --include="*.js" --include="*.ts" 2>/dev/null | head -20
```

**Present:**
```
=== CVE-2024-1234: <Title> ===

Severity:      CRITICAL (CVSS: 9.8)
Published:     <date>
Source:        NVD

--- Component ---
Name:          <component-name>
Current:       <current-version>
Fixed in:      <fixed-version(s)>

--- Description ---
<vulnerability description in plain language>

--- Attack Vector ---
<CVSS vector breakdown: network/local, complexity, privileges, user interaction>

--- Affected Code ---
<files in the codebase that use this component>

--- Remediation ---
Recommended fix:
  1. <specific upgrade/patch step>
  2. <verification step>

Alternative mitigations:
  - <workaround if upgrade is not immediately possible>
```

**Set as current finding** for follow-up actions.

### 4. Component Analysis

**Triggers**: "what components are affected", "show dependencies", "component details", `--component` flag

**List all detected components from grype output:**
```bash
python3 -c "
import json
with open('/tmp/grype-scan.json') as f:
    data = json.load(f)
    components = {}
    for match in data.get('matches', []):
        artifact = match.get('artifact', {})
        name = artifact.get('name', 'unknown')
        version = artifact.get('version', 'unknown')
        comp_key = f'{name}@{version}'
        if comp_key not in components:
            components[comp_key] = {'name': name, 'version': version, 'vulns': []}
        vuln = match.get('vulnerability', {})
        components[comp_key]['vulns'].append(vuln.get('id', 'N/A'))
    for comp in components.values():
        print(f\"{comp['name']} {comp['version']} ({len(comp['vulns'])} vulns)\")
"
```

If `--component` flag is specified, filter for that component name.

**Cross-reference with codebase:**
```bash
# Find where the component is referenced
grep -r "<component-name>" go.mod go.sum package.json pom.xml build.gradle requirements.txt Pipfile 2>/dev/null
# Check import usage
grep -r "import.*<component-package>" --include="*.go" --include="*.java" --include="*.py" --include="*.js" --include="*.ts" 2>/dev/null | head -20
```

**Present:**
```
--- Component: <name> <version> ---

Type:          <package type from grype: npm, pypi, java-archive, etc.>
Origin:        <source: maven, npm, pypi, etc.>
Risk profile:  <vulnerability count by severity from grype>

Used in:
  - <file1>:<line> -- <import/require statement>
  - <file2>:<line> -- <usage context>

Vulnerabilities:
  - CVE-xxxx (Critical) -- <short description>
  - CVE-yyyy (High) -- <short description>
```

### 5. Policy & License Check

**Triggers**: "check policies", "license issues", "compliance", `--policy` flag

**Generate SBOM and parse license data:**
```bash
# grype can generate SBOM with license info
grype dir:. --output json | python3 -c "
import json, sys
data = json.load(sys.stdin)
risky_licenses = ['GPL', 'AGPL', 'LGPL', 'SSPL', 'EUPL', 'CPAL', 'OSL']
for match in data.get('matches', []):
    artifact = match.get('artifact', {})
    name = artifact.get('name', '')
    version = artifact.get('version', '')
    licenses = artifact.get('licenses', [])
    for lic in licenses:
        lic_name = lic.get('value', 'Unknown')
        if any(rl in lic_name.upper() for rl in risky_licenses):
            print(f'POLICY RISK: {name} {version} - {lic_name}')
"
```

**Also check dependency files directly for license metadata:**
```bash
# For Node.js projects
if [ -f "package.json" ]; then
  python3 -c "import json; d=json.load(open('package.json')); [print(f'{k}: {v}') for k,v in d.get('dependencies',{}).items()]" 2>/dev/null
fi
# For Go projects
if [ -f "go.mod" ]; then
  grep -E '^\s+' go.mod | awk '{print \$1, \$2}'
fi
```

**Present:**
```
License & Policy Analysis
Scan scope: <repo-path>

| #  | Component         | Version | License        | Risk    | Reason                    |
|----|-------------------|---------|----------------|---------|---------------------------|
| 1  | commons-io        | 2.4     | GPL-3.0        | HIGH    | Copyleft license          |
| 2  | some-lib          | 1.0.0   | AGPL-3.0       | HIGH    | Strong copyleft           |
| 3  | other-lib         | 3.2.1   | Unknown        | MEDIUM  | License not detected      |

<N> license concerns found.

Note: License detection from grype is best-effort.
For authoritative license data, verify against the component's source repository.
```

### 6. Generate Report

**Triggers**: "generate report", `--report` flag, "summary"

Compile all findings into a markdown report:

```markdown
# Security Scan Report (grype - Local)

**Scan Date:** <date>
**Scan Scope:** <repo / PR #N / file>
**Scan Method:** grype (local, no server upload)

## Summary
| Severity | Count |
|----------|-------|
| Critical | N     |
| High     | N     |
| Medium   | N     |
| Low      | N     |

## Critical & High Vulnerabilities
<table of critical and high findings with CVE, component, CVSS, remediation>

## License Concerns
<table of risky licenses>

## Recommendations
1. <prioritized remediation steps>
2. ...
```

### 7. Apply Remediation

**Triggers**: "fix it", "upgrade this", "apply the fix", "update dependency"

**Always ask the user to confirm first:**
```
Apply remediation for <CVE-ID>?
  Action: Upgrade <component> from <current> to <fixed-version>
  File:   <dependency-file>

Proceed? (y/n)
```

**Only on explicit confirmation**, apply the fix:
1. Identify the dependency file (go.mod, package.json, pom.xml, requirements.txt, etc.)
2. Update the version
3. Stage the change: `git add <file>` (do NOT commit)
4. Verify the update doesn't break anything:
   ```bash
   # For Go
   go mod tidy && go build ./...
   # For Node
   npm install && npm test
   # For Python
   pip install -r requirements.txt
   # For Java/Maven
   mvn dependency:resolve
   ```

Present the result and let the user decide on commit/push.

### 8. Scan Specific File

**Triggers**: `--file` flag, "scan this file", "check this file"

**Note**: grype scans entire directories or specific files. For file-level scanning:

1. **Identify the file type and extract dependencies:**
```bash
FILE_PATH="<user-provided-file>"
if [[ "$FILE_PATH" == *"package.json" ]]; then
  COMPONENTS=$(python3 -c "import json; d=json.load(open('$FILE_PATH')); print('\n'.join(f'{k}@{v}' for k,v in {**d.get('dependencies',{}), **d.get('devDependencies',{})}.items()))")
elif [[ "$FILE_PATH" == *"go.mod" ]]; then
  COMPONENTS=$(grep -E '^\s+[a-z]' "$FILE_PATH" | awk '{print \$1"@"\$2}')
elif [[ "$FILE_PATH" == *"requirements.txt" ]]; then
  COMPONENTS=$(grep -v '^#' "$FILE_PATH" | grep -v '^$')
elif [[ "$FILE_PATH" == *"pom.xml" ]]; then
  COMPONENTS=$(grep -A2 '<dependency>' "$FILE_PATH" | grep -E 'artifactId|version' | paste - - | sed 's/.*<artifactId>\(.*\)<\/artifactId>.*<version>\(.*\)<\/version>.*/\1@\2/')
fi
echo "Components from $FILE_PATH:"
echo "$COMPONENTS"
```

2. **Run grype on the specific file or parent directory:**
```bash
grype "$FILE_PATH" --output json > /tmp/grype-file-scan.json 2>&1
# Or scan the parent directory and filter
grype dir:"$(dirname "$FILE_PATH")" --output json > /tmp/grype-file-scan.json 2>&1
```

3. **Look up each component against OSS Index** (same as Capability 1).

4. **Present findings scoped to the file.**

## grype Reference

**Install**:
- macOS: `brew install grype`
- Linux: `curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin`
- Binary releases: https://github.com/anchore/grype/releases

**Key commands:**

| Command | Purpose |
|---------|---------|
| `grype dir:.` | Scan current directory |
| `grype <image>` | Scan container image |
| `grype <file>` | Scan specific file |
| `grype sbom:<path>` | Scan SBOM file |
| `grype --output json` | JSON output for parsing |
| `grype --output table` | Human-readable table (default) |
| `grype --output cyclonedx` | CycloneDX SBOM format |
| `grype --output spdx` | SPDX SBOM format |
| `grype --fail-on critical` | Exit with error if critical vulns found |
| `grype --only-fixed` | Show only vulnerabilities with fixes |
| `grype -q` | Quiet mode (suppress progress) |

**Supported ecosystems**: Alpine, Amazon Linux, Debian, Red Hat, Ubuntu, npm, pip, Ruby Gems, Java (Maven/Gradle), Go modules, .NET, PHP Composer, Rust Cargo, and more.

**License**: Apache 2.0 (free for organizational use)

**Vulnerability database**: Automatically updated from public sources (NVD, GitHub Security Advisories, etc.). No auth required.

## Gotchas

- **grype requires no runtime dependencies.** It's a single binary -- no Java, Python, or other runtimes needed. Just download and run.
- **First run downloads vulnerability database.** grype downloads its vulnerability database (~200MB) on first run. Subsequent runs use the cached database and update it periodically.
- **Internet needed for database updates.** grype works offline after the initial database download, but vulnerability data may become stale without periodic updates.
- **grype scans directories and files.** You can scan entire directories (`dir:.`), specific files, container images, or SBOM files.
- **No server upload means no historical tracking.** Results are local-only. Each scan is independent -- there's no project history or trend data.
- **JSON output format is stable.** grype's JSON output is well-documented and stable across versions, making it easy to parse.
- **License detection is best-effort.** grype identifies licenses from package metadata, but some components may report "Unknown" licenses. Verify against the component's source repository.
- **PR scanning is approximate.** grype scans the whole project. When scanning a PR, we cross-reference results with changed dependency files -- this doesn't catch all transitive dependency changes.
- **Apache 2.0 licensed.** grype is free for organizational use with no copyright restrictions.
- **Database updates are automatic.** grype checks for database updates periodically. Use `grype db update` to manually update.

## Example

### Input

```
/bd-scan
```

The user wants to scan the current repository for vulnerabilities.

### Example Output

```
grype version: 0.74.x

Scanning: /home/user/my-service
Running grype (local mode, no server upload)...

[grype output...]
Scan complete.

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

### Follow-up: Investigate #1

```
=== CVE-2024-22262: Spring Framework URL Parsing Vulnerability ===

Severity:      CRITICAL (CVSS: 9.1)
Published:     2024-04-16
Source:        NVD

--- Component ---
Name:          spring-web
Current:       5.3.27
Fixed in:      5.3.34, 6.0.19, 6.1.6

--- Description ---
Applications that use UriComponentsBuilder to parse an externally provided
URL and perform validation checks on the host may be vulnerable to open
redirect attacks or SSRF attacks when the URL is used after passing validation.

--- Attack Vector ---
Network / Low complexity / No privileges / No user interaction

--- Affected Code ---
  - src/main/java/com/example/controller/RedirectController.java:34
    Uses UriComponentsBuilder.fromUriString() with external input
  - src/main/java/com/example/service/ApiClient.java:78
    Uses UriComponentsBuilder for outbound API calls

--- Remediation ---
Recommended fix:
  1. Upgrade spring-web from 5.3.27 to 5.3.34 in pom.xml
  2. Run `mvn dependency:resolve` to verify compatibility
  3. Test redirect and API client functionality

Alternative mitigations:
  - Validate URLs against an allowlist before using UriComponentsBuilder
  - Add input sanitization for user-provided URLs

Apply this fix? Say "fix it" to upgrade the dependency.
```

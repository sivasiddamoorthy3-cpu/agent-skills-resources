#!/usr/bin/env python3
"""
Review Code Report - Executable script for the review-code-report skill

This script performs comprehensive code reviews of GitHub repositories and pull requests
for security vulnerabilities, code quality issues, bugs, performance problems, and scan results.
It uses actual GitHub API calls to fetch real data.

Usage:
    python run_review.py --org DCM --repo connectivity-reporting-service

Example:
    python run_review.py --org DCM --repo connectivity-reporting-service --github-url https://eos2git.cec.lab.emc.com/
"""

import argparse
import json
import os
import sys
import subprocess
import shutil
import tempfile
import requests
import urllib3
from datetime import datetime
from typing import Dict, List, Any, Optional
import re
from collections import Counter


class GitHubAPIClient:
    """Client for GitHub API interactions"""
    
    def __init__(self, github_url: str, token: str = None, verify_ssl: bool = True):
        self.github_url = github_url.rstrip('/')
        self.token = token or os.environ.get('GITHUB_TOKEN')
        self.verify_ssl = verify_ssl
        
        # Disable SSL warnings if verify_ssl is False
        if not verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        self.session = requests.Session()
        if self.token:
            self.session.headers.update({'Authorization': f'token {self.token}'})
        self.session.headers.update({'Accept': 'application/vnd.github.v3+json'})
        self.session.verify = verify_ssl
    
    def get_repository_files(self, org: str, repo: str, path: str = '') -> List[Dict]:
        """Get repository files and directories"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/contents/{path}"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching files: {e}")
            return []
    
    def get_pull_requests(self, org: str, repo: str, state: str = 'open') -> List[Dict]:
        """Get pull requests"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/pulls?state={state}"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching PRs: {e}")
            return []
    
    def get_commits(self, org: str, repo: str, per_page: int = 10) -> List[Dict]:
        """Get recent commits"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/commits?per_page={per_page}"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching commits: {e}")
            return []
    
    def get_file_content(self, org: str, repo: str, path: str) -> str:
        """Get file content"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/contents/{path}"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            data = response.json()
            if 'content' in data:
                import base64
                return base64.b64decode(data['content']).decode('utf-8')
        except requests.exceptions.RequestException as e:
            print(f"Error fetching file content: {e}")
        return ""

    def get_repo_languages(self, org: str, repo: str) -> Dict:
        """Get language breakdown (bytes per language)"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/languages"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException:
            return {}

    def get_repo_tree(self, org: str, repo: str, sha: str = 'HEAD') -> List[Dict]:
        """Get full recursive file tree"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/git/trees/{sha}?recursive=1"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json().get('tree', [])
        except requests.exceptions.RequestException:
            return []

    def get_pr_files(self, org: str, repo: str, pr_number: int) -> List[Dict]:
        """Get files changed in a pull request"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}/pulls/{pr_number}/files"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException:
            return []

    def get_repo_info(self, org: str, repo: str) -> Dict:
        """Get repository metadata"""
        url = f"{self.github_url}/api/v3/repos/{org}/{repo}"
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException:
            return {}


class GrypeScanner:
    """Local dependency vulnerability scanner using grype (bd-scan integration)"""

    SEV_RANK = {'Critical': 0, 'High': 1, 'Medium': 2, 'Low': 3, 'Negligible': 4, 'Unknown': 5}

    @staticmethod
    def is_available() -> bool:
        """Check if grype is installed"""
        return shutil.which('grype') is not None

    @staticmethod
    def scan(scan_path: str) -> List[Dict]:
        """Run grype scan on a local path and return parsed findings"""
        if not GrypeScanner.is_available():
            print("  ⚠ grype not installed. Skipping dependency vulnerability scan.")
            print("    Install: curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin")
            return []

        print("  🔍 Running grype dependency vulnerability scan (bd-scan)...")
        try:
            result = subprocess.run(
                ['grype', f'dir:{scan_path}', '--output', 'json', '-q'],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode != 0 and not result.stdout:
                print(f"  ⚠ grype scan failed: {result.stderr[:200]}")
                return []

            data = json.loads(result.stdout)
            return GrypeScanner._parse_results(data, scan_path)
        except subprocess.TimeoutExpired:
            print("  ⚠ grype scan timed out (5 min limit)")
            return []
        except (json.JSONDecodeError, Exception) as e:
            print(f"  ⚠ Error parsing grype results: {e}")
            return []

    @staticmethod
    def _parse_results(data: Dict, scan_path: str) -> List[Dict]:
        """Parse grype JSON output into normalized findings"""
        findings = []
        seen = set()

        for m in data.get('matches', []):
            v = m.get('vulnerability', {})
            a = m.get('artifact', {})
            locs = a.get('locations', [])
            vuln_id = v.get('id', 'N/A')
            pkg_name = a.get('name', '')
            pkg_version = a.get('version', '')

            key = (vuln_id, pkg_name, pkg_version)
            if key in seen:
                continue
            seen.add(key)

            fix_versions = v.get('fix', {}).get('versions', [])
            findings.append({
                'source': 'grype',
                'type': 'Dependency CVE',
                'id': vuln_id,
                'severity': v.get('severity', 'Unknown'),
                'package': pkg_name,
                'package_version': pkg_version,
                'package_type': a.get('type', ''),
                'file': locs[0].get('path', '') if locs else '',
                'description': v.get('description', '') or 'Dependency vulnerability',
                'fix_versions': fix_versions,
                'cvss': v.get('cvss', []),
                'data_source': v.get('dataSource', ''),
                'urls': v.get('urls', []),
                'remediation': GrypeScanner._get_remediation(pkg_name, pkg_version, a.get('type', ''), fix_versions)
            })

        findings.sort(key=lambda x: (GrypeScanner.SEV_RANK.get(x['severity'], 5), x['id']))
        return findings

    @staticmethod
    def _get_remediation(pkg: str, version: str, pkg_type: str, fix_versions: List[str]) -> str:
        """Generate detailed step-by-step remediation for a grype finding"""
        if not fix_versions:
            return (
                f"No fix available yet for {pkg}@{version}.\n"
                f"  Steps:\n"
                f"  1. Check vendor advisory page for updates\n"
                f"  2. Consider replacing with an alternative library if risk is Critical/High\n"
                f"  3. Add a security exception with justification if risk is accepted\n"
                f"  4. Monitor NVD/GitHub Security Advisories for future patches"
            )
        fv = fix_versions[0]
        if pkg_type == 'go-module':
            return (
                f"Upgrade {pkg} from {version} → {fv}\n"
                f"  Steps:\n"
                f"  1. Run: go get {pkg}@v{fv}\n"
                f"  2. Run: go mod tidy\n"
                f"  3. Run: go build ./... (verify compilation)\n"
                f"  4. Run: go test ./... (verify no regressions)\n"
                f"  5. Review CHANGELOG of {pkg} for breaking changes"
            )
        elif pkg_type == 'python':
            return (
                f"Upgrade {pkg} from {version} → {fv}\n"
                f"  Steps:\n"
                f"  1. Update requirements.txt: {pkg}=={fv}\n"
                f"  2. Run: pip install {pkg}=={fv}\n"
                f"  3. Run test suite to verify no regressions\n"
                f"  4. If using Pipfile: pipenv update {pkg}\n"
                f"  5. Review release notes at https://pypi.org/project/{pkg}/{fv}/"
            )
        elif pkg_type in ('npm', 'javascript'):
            return (
                f"Upgrade {pkg} from {version} → {fv}\n"
                f"  Steps:\n"
                f"  1. Run: npm install {pkg}@{fv} (or yarn add {pkg}@{fv})\n"
                f"  2. Run: npm audit fix (to resolve transitive deps)\n"
                f"  3. Run: npm test (verify no regressions)\n"
                f"  4. Check package CHANGELOG for breaking changes\n"
                f"  5. Update package-lock.json: npm install"
            )
        elif pkg_type in ('java-archive', 'maven'):
            return (
                f"Upgrade {pkg} from {version} → {fv}\n"
                f"  Steps:\n"
                f"  1. Update pom.xml: <version>{fv}</version> (or build.gradle)\n"
                f"  2. Run: mvn clean install (or gradle build)\n"
                f"  3. Run: mvn test (verify no regressions)\n"
                f"  4. Check for transitive dependency conflicts: mvn dependency:tree\n"
                f"  5. Review release notes for breaking API changes"
            )
        elif pkg_type in ('gem', 'ruby'):
            return (
                f"Upgrade {pkg} from {version} → {fv}\n"
                f"  Steps:\n"
                f"  1. Update Gemfile: gem '{pkg}', '~> {fv}'\n"
                f"  2. Run: bundle update {pkg}\n"
                f"  3. Run: bundle exec rspec (verify tests pass)"
            )
        return (
            f"Upgrade {pkg} from {version} → {', '.join(fix_versions[:3])}\n"
            f"  Steps:\n"
            f"  1. Locate {pkg} in your dependency manifest and update the version\n"
            f"  2. Rebuild the project and run all tests\n"
            f"  3. Review the package changelog for breaking changes"
        )


class CheckovScanner:
    """Local IaC and secrets scanner using checkov (prisma-scan integration)"""

    SEV_RANK = {'Critical': 0, 'High': 1, 'Medium': 2, 'Low': 3, 'Unknown': 5}

    @staticmethod
    def is_available() -> bool:
        """Check if checkov is installed"""
        return shutil.which('checkov') is not None

    @staticmethod
    def scan(scan_path: str) -> List[Dict]:
        """Run checkov scan on a local path and return parsed findings"""
        if not CheckovScanner.is_available():
            print("  ⚠ checkov not installed. Skipping IaC/secrets scan.")
            print("    Install: pip install checkov")
            return []

        print("  🔍 Running checkov IaC + secrets scan (prisma-scan)...")
        try:
            result = subprocess.run(
                ['checkov', '-d', scan_path, '--framework', 'dockerfile,secrets,kubernetes',
                 '--output', 'json', '--compact', '--quiet'],
                capture_output=True, text=True, timeout=300
            )
            # checkov returns non-zero if it finds issues, so we still parse stdout
            if not result.stdout.strip():
                if result.stderr:
                    print(f"  ⚠ checkov produced no output: {result.stderr[:200]}")
                return []

            data = json.loads(result.stdout)
            return CheckovScanner._parse_results(data)
        except subprocess.TimeoutExpired:
            print("  ⚠ checkov scan timed out (5 min limit)")
            return []
        except (json.JSONDecodeError, Exception) as e:
            print(f"  ⚠ Error parsing checkov results: {e}")
            return []

    @staticmethod
    def _parse_results(data) -> List[Dict]:
        """Parse checkov JSON output into normalized findings"""
        findings = []

        # checkov can return a list (multi-framework) or a dict (single framework)
        frameworks = data if isinstance(data, list) else [data]

        for fw in frameworks:
            for chk in fw.get('results', {}).get('failed_checks', []):
                cid = chk.get('check_id', '')
                # Determine severity based on check type
                if 'SECRET_2' in cid:
                    severity = 'Critical'
                elif 'SECRET' in cid:
                    severity = 'High'
                elif 'DOCKER_2' in cid or 'DOCKER_3' in cid:
                    severity = 'High'
                elif 'DOCKER' in cid or 'K8S' in cid:
                    severity = 'Medium'
                else:
                    severity = 'Medium'

                finding_type = 'Secret' if 'SECRET' in cid else 'IaC Misconfiguration'
                line_range = chk.get('file_line_range', [0, 0])

                findings.append({
                    'source': 'checkov',
                    'type': finding_type,
                    'id': cid,
                    'severity': severity,
                    'package': '',
                    'package_version': '',
                    'package_type': '',
                    'file': chk.get('file_path', ''),
                    'line_range': line_range,
                    'description': chk.get('check_name', ''),
                    'resource': chk.get('resource', ''),
                    'guideline': chk.get('guideline', ''),
                    'fix_versions': [],
                    'cvss': [],
                    'data_source': '',
                    'urls': [chk.get('guideline', '')] if chk.get('guideline') else [],
                    'remediation': CheckovScanner._get_remediation(cid, chk.get('check_name', ''))
                })

        findings.sort(key=lambda x: (CheckovScanner.SEV_RANK.get(x['severity'], 5), x['id']))
        return findings

    @staticmethod
    def _get_remediation(check_id: str, check_name: str) -> str:
        """Generate detailed step-by-step remediation for a checkov finding"""
        if 'SECRET_2' in check_id:
            return (
                "🔴 CRITICAL — Hardcoded credential detected.\n"
                "  Why it matters: Secrets in source code are exposed to anyone with repo access and persist in git history.\n"
                "  Steps to fix:\n"
                "  1. IMMEDIATELY rotate/revoke the exposed credential\n"
                "  2. Remove the hardcoded value from source code\n"
                "  3. Store secrets using one of these approaches:\n"
                "     - Kubernetes Secrets: kubectl create secret generic my-secret --from-literal=key=value\n"
                "     - HashiCorp Vault: vault kv put secret/myapp key=value\n"
                "     - Environment variables injected at deploy time\n"
                "  4. Reference the secret in code: os.Getenv(\"MY_SECRET\") or os.environ[\"MY_SECRET\"]\n"
                "  5. Add the file pattern to .gitignore to prevent future commits\n"
                "  6. Audit git history: git log --all -p -S 'THE_SECRET' to verify removal\n"
                "  Verify: Run checkov again and confirm check passes"
            )
        elif 'SECRET' in check_id:
            return (
                "🟠 HIGH — Secret or token detected in source.\n"
                "  Why it matters: Hardcoded tokens can be leaked via logs, error messages, or repo clones.\n"
                "  Steps to fix:\n"
                "  1. Replace hardcoded value with environment variable reference\n"
                "  2. Store in .env file (add .env to .gitignore!) or external secrets manager\n"
                "  3. Example fix (Python): token = os.environ.get('API_TOKEN')\n"
                "  4. Example fix (Go): token := os.Getenv(\"API_TOKEN\")\n"
                "  5. Rotate the exposed token/key immediately\n"
                "  Verify: grep -r 'token=' . --include='*.py' should return no hardcoded values"
            )
        elif 'DOCKER_2' in check_id:
            return (
                "🟠 HIGH — Container runs as root user.\n"
                "  Why it matters: If the container is compromised, the attacker has root access to the host kernel.\n"
                "  Steps to fix:\n"
                "  1. Add these lines near the end of your Dockerfile (before CMD):\n"
                "     RUN groupadd -r appgroup && useradd -r -g appgroup -s /bin/false appuser\n"
                "     USER appuser\n"
                "  2. Ensure the app directory has correct ownership:\n"
                "     COPY --chown=appuser:appgroup . /app\n"
                "  3. If the app needs to bind to port <1024, use a reverse proxy or capabilities:\n"
                "     RUN setcap 'cap_net_bind_service=+ep' /app/mybin\n"
                "  Verify: docker run --rm <image> whoami → should output 'appuser'"
            )
        elif 'DOCKER_3' in check_id:
            return (
                "🟠 HIGH — Dockerfile missing HEALTHCHECK instruction.\n"
                "  Why it matters: Without HEALTHCHECK, orchestrators cannot detect if the app inside the container is unhealthy.\n"
                "  Steps to fix:\n"
                "  1. Add HEALTHCHECK to your Dockerfile:\n"
                "     HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \\\n"
                "       CMD curl -f http://localhost:8080/health || exit 1\n"
                "  2. If curl is not available, use a lightweight alternative:\n"
                "     HEALTHCHECK CMD wget -q --spider http://localhost:8080/health || exit 1\n"
                "  3. For non-HTTP services, check the process:\n"
                "     HEALTHCHECK CMD pgrep myprocess || exit 1\n"
                "  Verify: docker inspect --format='{{.State.Health.Status}}' <container>"
            )
        elif 'DOCKER_7' in check_id:
            return (
                "🟡 MEDIUM — Base image uses 'latest' tag.\n"
                "  Why it matters: 'latest' is mutable — builds are not reproducible and may introduce unexpected changes.\n"
                "  Steps to fix:\n"
                "  1. Find the current digest: docker inspect <image>:latest --format='{{.RepoDigests}}'\n"
                "  2. Pin to a specific version: FROM golang:1.21-alpine (not FROM golang:latest)\n"
                "  3. For even stronger pinning, use SHA digest:\n"
                "     FROM golang:1.21-alpine@sha256:abc123...\n"
                "  4. Set up Dependabot/Renovate to auto-update base image versions\n"
                "  Verify: grep 'FROM.*:latest' Dockerfile → should return nothing"
            )
        elif 'DOCKER_1' in check_id:
            return (
                "🟡 MEDIUM — COPY uses wildcard or copies too many files.\n"
                "  Why it matters: Copying unnecessary files increases image size and may include secrets.\n"
                "  Steps to fix:\n"
                "  1. Use .dockerignore to exclude unnecessary files (.git, node_modules, *.md)\n"
                "  2. Use multi-stage builds to only copy build artifacts\n"
                "  3. Be explicit: COPY go.mod go.sum ./ instead of COPY . .\n"
                "  Verify: docker history <image> — check COPY layer size is reasonable"
            )
        elif 'K8S' in check_id:
            k8s_fixes = {
                'resource_limits': (
                    "  Steps to fix:\n"
                    "  1. Add resource limits to your container spec:\n"
                    "     resources:\n"
                    "       limits:\n"
                    "         cpu: '500m'\n"
                    "         memory: '256Mi'\n"
                    "       requests:\n"
                    "         cpu: '100m'\n"
                    "         memory: '128Mi'\n"
                    "  2. Right-size based on actual usage: kubectl top pod <pod>\n"
                    "  Verify: kubectl describe pod <pod> → should show Limits/Requests"
                ),
                'privileged': (
                    "  Steps to fix:\n"
                    "  1. Set securityContext.privileged to false:\n"
                    "     securityContext:\n"
                    "       privileged: false\n"
                    "       runAsNonRoot: true\n"
                    "       readOnlyRootFilesystem: true\n"
                    "  2. Use specific capabilities instead of privileged mode:\n"
                    "     securityContext:\n"
                    "       capabilities:\n"
                    "         add: ['NET_BIND_SERVICE']\n"
                    "  Verify: kubectl get pod <pod> -o jsonpath='{.spec.containers[0].securityContext}'"
                ),
            }
            # Match sub-type
            cn_lower = check_name.lower()
            if 'limit' in cn_lower or 'resource' in cn_lower:
                detail = k8s_fixes['resource_limits']
            elif 'privileged' in cn_lower or 'root' in cn_lower:
                detail = k8s_fixes['privileged']
            else:
                detail = (
                    f"  Steps to fix:\n"
                    f"  1. Review the checkov documentation for {check_id}\n"
                    f"  2. Update your Kubernetes manifest YAML according to the guideline\n"
                    f"  3. Apply changes: kubectl apply -f <manifest>.yaml\n"
                    f"  4. Verify: kubectl describe <resource> — confirm the setting is applied"
                )
            return (
                f"🟡 Kubernetes misconfiguration: {check_name}\n"
                f"  Why it matters: Misconfigured K8s workloads can lead to privilege escalation, resource exhaustion, or data exposure.\n"
                f"{detail}"
            )
        return (
            f"Review and fix: {check_name}\n"
            f"  Steps:\n"
            f"  1. Read the checkov guideline for {check_id}\n"
            f"  2. Apply the recommended configuration change\n"
            f"  3. Re-run: checkov -f <file> --check {check_id}\n"
            f"  4. Confirm the check passes after the fix"
        )


class CodeReviewAnalyzer:
    """Main analyzer for code review functionality using real GitHub data with integrated scanning"""

    def __init__(self, org: str, github_url: str, token: str = None, verify_ssl: bool = True):
        self.org = org
        self.github_url = github_url.rstrip('/')
        self.github_client = GitHubAPIClient(github_url, token, verify_ssl)
        self.results = {
            'organization': org,
            'scan_date': datetime.now().isoformat(),
            'repositories': [],
            'summary': {
                'total_repos': 0,
                'total_files': 0,
                'critical_vulnerabilities': 0,
                'high_severity_issues': 0,
                'medium_severity_issues': 0,
                'low_severity_issues': 0,
                'code_quality_score': 0,
                'memory_leak_risks': 0,
                'pull_requests_reviewed': 0,
                'grype_findings': 0,
                'checkov_findings': 0
            }
        }

    def analyze_repository(self, repo_name: str, review_prs: bool = True, verify_ssl: bool = True,
                           scan_path: Optional[str] = None, run_scans: bool = False,
                           clone_repo: bool = False) -> Dict[str, Any]:
        """Analyze a single repository using real GitHub data with optional local scanning"""
        print(f"Analyzing repository: {repo_name} (REAL DATA)")
        
        # Update SSL verification if needed
        self.github_client.session.verify = verify_ssl
        if not verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        # Fetch real data from GitHub API
        repo_info = self.github_client.get_repo_info(self.org, repo_name)
        files = self.github_client.get_repository_files(self.org, repo_name)
        prs = self.github_client.get_pull_requests(self.org, repo_name) if review_prs else []
        commits = self.github_client.get_commits(self.org, repo_name, per_page=30)
        languages = self.github_client.get_repo_languages(self.org, repo_name)
        
        # Get full file tree for accurate file count
        tree = self.github_client.get_repo_tree(self.org, repo_name)
        files_count = sum(1 for t in tree if t.get('type') == 'blob') if tree else self._count_files(files)
        
        # Detect language from GitHub API language breakdown + files
        language = self._detect_language(languages, files)
        
        # Analyze file structure from full tree
        structure = self._analyze_structure_deep(files, tree)
        
        # Parse dependencies for ALL detected languages
        dependencies = self._parse_all_dependencies(self.org, repo_name, structure.get('key_files', []))
        
        # Get scan configuration files
        scan_configs = self._get_scan_configs(files, self.org, repo_name)
        
        # Deep security analysis: scan file content + PR diffs for patterns
        print(f"  🔎 Deep security analysis (file content + PR diffs)...")
        security_issues = self._analyze_security_deep(files, prs, commits, self.org, repo_name, tree)
        
        # Improved code quality scoring using repo metadata
        code_quality = self._analyze_code_quality_deep(files, commits, structure, repo_info, languages, prs)
        
        # Run local scans if requested
        grype_findings = []
        checkov_findings = []
        cloned_dir = None

        if run_scans or clone_repo:
            effective_scan_path = scan_path
            # Clone repo if requested and no scan_path provided
            if clone_repo and not scan_path:
                effective_scan_path = self._clone_repository(repo_name, verify_ssl)
                cloned_dir = effective_scan_path

            if effective_scan_path and os.path.isdir(effective_scan_path):
                print(f"  📂 Scan path: {effective_scan_path}")
                grype_findings = GrypeScanner.scan(effective_scan_path)
                checkov_findings = CheckovScanner.scan(effective_scan_path)

                # Merge scan findings into security_issues
                for f in grype_findings + checkov_findings:
                    sev = f['severity']
                    if sev == 'Critical':
                        security_issues['critical'] += 1
                    elif sev == 'High':
                        security_issues['high'] += 1
                    elif sev == 'Medium':
                        security_issues['medium'] += 1
                    elif sev == 'Low':
                        security_issues['low'] += 1
                    security_issues['findings'].append({
                        'type': f'{f["source"]}: {f["type"]}',
                        'severity': sev,
                        'description': f'{f["id"]} - {f["description"][:120]}'
                    })

                # Update scan_configs to reflect scans that actually ran
                if grype_findings is not None:
                    scan_configs['bd_scan'] = True
                if checkov_findings is not None:
                    scan_configs['prisma_scan'] = True

                # Cleanup cloned directory
                if cloned_dir and os.path.isdir(cloned_dir):
                    shutil.rmtree(cloned_dir, ignore_errors=True)
            elif effective_scan_path:
                print(f"  ⚠ Scan path not found: {effective_scan_path}")

        repo_result = {
            'name': repo_name,
            'url': f"{self.github_url}/{self.org}/{repo_name}",
            'language': language,
            'language_breakdown': languages,
            'files_count': files_count,
            'total_size_bytes': structure.get('total_size_bytes', 0),
            'default_branch': repo_info.get('default_branch', 'main'),
            'description': repo_info.get('description', ''),
            'structure': structure,
            'dependencies': dependencies,
            'scan_configs': scan_configs,
            'security_issues': security_issues,
            'code_quality': code_quality,
            'pull_requests': self._format_prs(prs),
            'commits': self._format_commits(commits),
            'contributors': self._extract_contributors(commits),
            'grype_findings': grype_findings,
            'checkov_findings': checkov_findings
        }
        
        return repo_result

    def _clone_repository(self, repo_name: str, verify_ssl: bool = True) -> Optional[str]:
        """Clone a repository to a temporary directory for scanning"""
        clone_url = f"{self.github_url}/{self.org}/{repo_name}.git"
        clone_dir = os.path.join(tempfile.gettempdir(), f'review-scan-{repo_name}')

        # Clean up if exists
        if os.path.isdir(clone_dir):
            shutil.rmtree(clone_dir, ignore_errors=True)

        print(f"  📥 Cloning {repo_name} for local scanning...")
        try:
            env = os.environ.copy()
            if not verify_ssl:
                env['GIT_SSL_NO_VERIFY'] = '1'

            token = self.github_client.token
            if token:
                # Use token in clone URL for auth
                parsed = self.github_url.split('://')
                auth_url = f"{parsed[0]}://oauth2:{token}@{parsed[1]}/{self.org}/{repo_name}.git"
            else:
                auth_url = clone_url

            result = subprocess.run(
                ['git', 'clone', '--depth', '1', auth_url, clone_dir],
                capture_output=True, text=True, timeout=120, env=env
            )
            if result.returncode == 0:
                print(f"  ✓ Cloned to {clone_dir}")
                return clone_dir
            else:
                print(f"  ⚠ Clone failed: {result.stderr[:200]}")
                return None
        except subprocess.TimeoutExpired:
            print("  ⚠ Clone timed out (2 min limit)")
            return None
        except Exception as e:
            print(f"  ⚠ Clone error: {e}")
            return None
    
    def _detect_language_from_files(self, files: List[Dict]) -> str:
        """Detect language from actual file extensions"""
        go_files = sum(1 for f in files if isinstance(f, dict) and f.get('name', '').endswith('.go'))
        py_files = sum(1 for f in files if isinstance(f, dict) and f.get('name', '').endswith('.py'))
        java_files = sum(1 for f in files if isinstance(f, dict) and f.get('name', '').endswith('.java'))
        js_files = sum(1 for f in files if isinstance(f, dict) and f.get('name', '').endswith(('.js', '.jsx', '.ts', '.tsx')))
        has_go_mod = any(f.get('name') == 'go.mod' for f in files if isinstance(f, dict))
        if has_go_mod or go_files > max(py_files, java_files, js_files):
            return 'Golang'
        elif py_files > max(go_files, java_files, js_files):
            return 'Python'
        elif java_files > max(go_files, py_files, js_files):
            return 'Java'
        elif js_files > 0:
            return 'JavaScript/TypeScript'
        return 'Mixed'

    def _detect_language(self, languages: Dict, files: List[Dict]) -> str:
        """Detect primary language using GitHub API language breakdown + file heuristics"""
        if languages:
            primary = max(languages, key=languages.get)
            lang_map = {'Go': 'Golang', 'Python': 'Python', 'Java': 'Java',
                        'JavaScript': 'JavaScript', 'TypeScript': 'TypeScript',
                        'Shell': 'Shell', 'Ruby': 'Ruby', 'C#': 'C#', 'Rust': 'Rust'}
            return lang_map.get(primary, primary)
        return self._detect_language_from_files(files)

    def _analyze_structure_deep(self, files: List[Dict], tree: List[Dict]) -> Dict[str, Any]:
        """Analyze repository structure using full recursive tree"""
        directories = set()
        file_types = {}
        key_files = []
        total_size = 0
        all_paths = []

        KEY_FILE_NAMES = {
            'Dockerfile', 'Jenkinsfile', 'Makefile', 'go.mod', 'go.sum',
            'pom.xml', 'build.gradle', 'package.json', 'requirements.txt',
            'Pipfile', 'Cargo.toml', 'Gemfile', '.golangci.yml', '.golangci.yaml',
            'sonar-project.properties', '.eslintrc.js', '.eslintrc.json',
            'pytest.ini', 'setup.py', 'setup.cfg', 'pyproject.toml',
            'docker-compose.yml', 'docker-compose.yaml', '.github',
            'LICENSE', 'README.md', 'CHANGELOG.md', '.gitignore', 'CODEOWNERS'
        }

        # Use full tree for accurate stats
        if tree:
            for item in tree:
                path = item.get('path', '')
                if item.get('type') == 'blob':
                    all_paths.append(path)
                    total_size += item.get('size', 0)
                    name = os.path.basename(path)
                    ext = name.rsplit('.', 1)[-1] if '.' in name else 'no-ext'
                    file_types[ext] = file_types.get(ext, 0) + 1
                    if name in KEY_FILE_NAMES:
                        key_files.append(path)
                elif item.get('type') == 'tree':
                    parts = path.split('/')
                    if len(parts) == 1:
                        directories.add(parts[0])
        else:
            # Fallback to root-level contents
            for file in files:
                if isinstance(file, dict):
                    if file.get('type') == 'dir':
                        directories.add(file.get('name'))
                    elif file.get('type') == 'file':
                        name = file.get('name', '')
                        ext = name.rsplit('.', 1)[-1] if '.' in name else 'no-ext'
                        file_types[ext] = file_types.get(ext, 0) + 1
                        if name in KEY_FILE_NAMES:
                            key_files.append(name)

        # Detect test directories
        test_dirs = [p for p in all_paths if '/test' in p.lower() or p.lower().startswith('test')]
        doc_files = [p for p in all_paths if p.lower().endswith('.md') or '/doc' in p.lower()]

        return {
            'directories': sorted(list(directories)),
            'file_types': file_types,
            'key_files': sorted(list(set(key_files))),
            'total_files': len(all_paths),
            'total_size_bytes': total_size,
            'has_readme': any('README' in os.path.basename(p).upper() for p in all_paths),
            'has_license': any('LICENSE' in os.path.basename(p).upper() for p in all_paths),
            'has_dockerfile': any('Dockerfile' in os.path.basename(p) for p in all_paths),
            'has_ci_cd': any(n in [os.path.basename(p) for p in all_paths]
                           for n in ['Jenkinsfile', 'Makefile', '.gitlab-ci.yml'])
                        or any('.github/workflows' in p for p in all_paths),
            'has_tests': len(test_dirs) > 0,
            'test_file_count': len(test_dirs),
            'doc_file_count': len(doc_files)
        }

    def _parse_all_dependencies(self, org: str, repo: str, key_files: List[str]) -> List[Dict]:
        """Parse dependency files for multiple languages"""
        all_deps = []
        dep_files_parsed = []

        for kf in key_files:
            name = os.path.basename(kf)
            if name == 'go.mod':
                content = self.github_client.get_file_content(org, repo, kf)
                if content:
                    all_deps.extend(self._parse_go_mod(content))
                    dep_files_parsed.append(('go.mod', 'Go'))
            elif name == 'requirements.txt':
                content = self.github_client.get_file_content(org, repo, kf)
                if content:
                    all_deps.extend(self._parse_requirements_txt(content))
                    dep_files_parsed.append(('requirements.txt', 'Python'))
            elif name == 'package.json':
                content = self.github_client.get_file_content(org, repo, kf)
                if content:
                    all_deps.extend(self._parse_package_json(content))
                    dep_files_parsed.append(('package.json', 'JavaScript'))
            elif name == 'pom.xml':
                content = self.github_client.get_file_content(org, repo, kf)
                if content:
                    all_deps.extend(self._parse_pom_xml(content))
                    dep_files_parsed.append(('pom.xml', 'Java'))

        # Tag deps with source
        for d in all_deps:
            if 'source' not in d:
                d['source'] = 'unknown'

        return all_deps

    def _parse_requirements_txt(self, content: str) -> List[Dict]:
        """Parse Python requirements.txt"""
        deps = []
        for line in content.split('\n'):
            line = line.strip()
            if not line or line.startswith('#') or line.startswith('-'):
                continue
            # Handle ==, >=, ~= etc.
            for sep in ['==', '>=', '<=', '~=', '!=', '>']:
                if sep in line:
                    parts = line.split(sep, 1)
                    deps.append({'name': parts[0].strip(), 'version': sep + parts[1].strip(), 'source': 'requirements.txt'})
                    break
            else:
                deps.append({'name': line.strip(), 'version': 'any', 'source': 'requirements.txt'})
        return deps

    def _parse_package_json(self, content: str) -> List[Dict]:
        """Parse JavaScript package.json"""
        deps = []
        try:
            data = json.loads(content)
            for section in ['dependencies', 'devDependencies']:
                for name, version in data.get(section, {}).items():
                    deps.append({'name': name, 'version': version, 'source': 'package.json'})
        except json.JSONDecodeError:
            pass
        return deps

    def _parse_pom_xml(self, content: str) -> List[Dict]:
        """Parse Java pom.xml (basic regex-based)"""
        deps = []
        # Simple regex to extract groupId/artifactId/version from dependencies
        dep_blocks = re.findall(r'<dependency>(.*?)</dependency>', content, re.DOTALL)
        for block in dep_blocks:
            gid = re.search(r'<groupId>(.*?)</groupId>', block)
            aid = re.search(r'<artifactId>(.*?)</artifactId>', block)
            ver = re.search(r'<version>(.*?)</version>', block)
            if aid:
                name = f"{gid.group(1)}:{aid.group(1)}" if gid else aid.group(1)
                version = ver.group(1) if ver else 'managed'
                deps.append({'name': name, 'version': version, 'source': 'pom.xml'})
        return deps
    
    def _count_files(self, files: List[Dict], count: int = 0) -> int:
        """Recursively count files"""
        for item in files:
            if isinstance(item, dict):
                if item.get('type') == 'file':
                    count += 1
                elif item.get('type') == 'dir':
                    # Would need to recursively fetch directory contents
                    count += 1  # Count directory itself
        return count
    
    def _analyze_structure(self, files: List[Dict]) -> Dict[str, Any]:
        """Analyze repository structure"""
        directories = set()
        file_types = {}
        key_files = []
        
        for file in files:
            if isinstance(file, dict):
                if file.get('type') == 'dir':
                    directories.add(file.get('name'))
                elif file.get('type') == 'file':
                    name = file.get('name', '')
                    ext = name.split('.')[-1] if '.' in name else 'no-ext'
                    file_types[ext] = file_types.get(ext, 0) + 1
                    
                    # Track key files
                    if name in ['Dockerfile', 'Jenkinsfile', 'Makefile', 'go.mod', 'go.sum', 
                               'pom.xml', 'build.gradle', 'package.json', 'requirements.txt']:
                        key_files.append(name)
        
        return {
            'directories': sorted(list(directories)),
            'file_types': file_types,
            'key_files': key_files
        }
    
    def _parse_go_mod(self, content: str) -> List[Dict]:
        """Parse go.mod file for dependencies"""
        dependencies = []
        lines = content.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('require ') and not line.startswith('require ('):
                # Parse require line
                parts = line.replace('require', '').strip().split()
                if len(parts) >= 2:
                    dependencies.append({
                        'name': parts[0],
                        'version': parts[1]
                    })
        
        return dependencies
    
    def _get_scan_configs(self, files: List[Dict], org: str, repo: str) -> Dict[str, Any]:
        """Get scan tool configurations from repo files.
        
        Naming convention:
        - bd_scan (tool: grype) — dependency vulnerability / SCA scanning
        - prisma_scan (tool: checkov) — IaC misconfiguration + secrets detection
        
        Flags are also updated after scans actually run in analyze_repository().
        """
        configs = {
            'sonarqube': False,
            'bd_scan': False,       # grype — dependency CVE scanning
            'prisma_scan': False,   # checkov — IaC + secrets scanning
            'trivy': False
        }
        
        file_names = [f.get('name', '') for f in files if isinstance(f, dict)]
        
        if 'sonar-project.properties' in file_names:
            configs['sonarqube'] = True
        if any('blackduck' in name.lower() or 'black-duck' in name.lower() or 'grype' in name.lower() for name in file_names):
            configs['bd_scan'] = True
        if any('prisma' in name.lower() or 'checkov' in name.lower() for name in file_names):
            configs['prisma_scan'] = True
        if 'trivy.yaml' in file_names or 'trivy.yml' in file_names:
            configs['trivy'] = True
        
        return configs
    
    def _analyze_security_issues(self, files: List[Dict], prs: List[Dict], commits: List[Dict]) -> Dict[str, Any]:
        """Analyze security issues based on actual data (legacy, kept for compat)"""
        return self._analyze_security_deep(files, prs, commits, self.org, '', [])

    def _analyze_security_deep(self, files: List[Dict], prs: List[Dict], commits: List[Dict],
                               org: str, repo: str, tree: List[Dict]) -> Dict[str, Any]:
        """Deep security analysis: file content patterns + PR diffs + commit messages"""
        issues = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0, 'findings': []}

        # ── 1. Sensitive files in repo tree ──
        # Each: pattern → (severity, description, explanation, fix_steps)
        sensitive_patterns = {
            '.env': ('High', 'Environment file may contain secrets',
                     'Environment files often contain database passwords, API keys, and other credentials that should never be in version control.',
                     'Steps to fix:\n'
                     '  1. Add .env to .gitignore: echo ".env" >> .gitignore\n'
                     '  2. Remove from tracking: git rm --cached .env\n'
                     '  3. Create .env.example with placeholder values for developers\n'
                     '  4. Rotate any credentials that were in the committed .env\n'
                     '  5. Use CI/CD secrets injection for deployment environments'),
            '.pem': ('Critical', 'Private key file committed to repo',
                     'PEM files contain private keys or certificates. If this is a private key, anyone with repo access can impersonate the identity.',
                     'Steps to fix:\n'
                     '  1. IMMEDIATELY revoke/rotate the key pair\n'
                     '  2. Remove from repo: git rm --cached <file>.pem\n'
                     '  3. Add *.pem to .gitignore\n'
                     '  4. Store keys in a secrets manager or certificate management system\n'
                     '  5. Purge from git history: git filter-repo --path <file>.pem --invert-paths'),
            '.key': ('Critical', 'Private key file committed to repo',
                     'Key files contain cryptographic private keys. Exposure allows full impersonation and decryption of protected data.',
                     'Steps to fix:\n'
                     '  1. IMMEDIATELY revoke/rotate the key\n'
                     '  2. Remove from repo: git rm --cached <file>.key\n'
                     '  3. Add *.key to .gitignore\n'
                     '  4. Use a certificate/key management service (Vault, AWS KMS)\n'
                     '  5. Purge from git history to remove all traces'),
            '.p12': ('Critical', 'Certificate store committed to repo',
                     'PKCS#12 files contain certificates and private keys, often password-protected but still a significant exposure risk.',
                     'Steps to fix:\n'
                     '  1. Remove from repo: git rm --cached <file>.p12\n'
                     '  2. Add *.p12 to .gitignore\n'
                     '  3. Rotate the certificate if the .p12 password was also in the repo\n'
                     '  4. Store in a secure certificate management system'),
            'id_rsa': ('Critical', 'SSH private key committed to repo',
                     'SSH private keys grant remote shell access to servers. This is one of the most severe secret leaks.',
                     'Steps to fix:\n'
                     '  1. IMMEDIATELY remove from authorized_keys on all servers\n'
                     '  2. Generate a new SSH key: ssh-keygen -t ed25519\n'
                     '  3. Remove from repo: git rm --cached id_rsa\n'
                     '  4. Add id_rsa, id_ed25519, *.pem to .gitignore\n'
                     '  5. Purge from git history and force-push\n'
                     '  6. Audit server access logs for unauthorized use'),
            'credentials': ('High', 'Credentials file in repository',
                     'Credentials files may contain usernames, passwords, or connection strings used to access databases or services.',
                     'Steps to fix:\n'
                     '  1. Remove from repo: git rm --cached <file>\n'
                     '  2. Add to .gitignore\n'
                     '  3. Move credentials to environment variables or secrets manager\n'
                     '  4. Rotate all credentials that were stored in the file'),
            '.htpasswd': ('High', 'Password file committed to repo',
                     'htpasswd files contain hashed passwords for HTTP Basic Authentication. Even hashed, they can be brute-forced.',
                     'Steps to fix:\n'
                     '  1. Remove from repo: git rm --cached .htpasswd\n'
                     '  2. Add .htpasswd to .gitignore\n'
                     '  3. Regenerate with new passwords: htpasswd -c /etc/apache2/.htpasswd user\n'
                     '  4. Consider migrating to a stronger auth mechanism (OAuth, SSO)'),
        }
        all_paths = [t.get('path', '') for t in tree if t.get('type') == 'blob']
        if not all_paths:
            all_paths = [f.get('name', '') for f in files if isinstance(f, dict)]

        for path in all_paths:
            basename = os.path.basename(path).lower()
            for pattern, (sev, desc, explanation, fix_steps) in sensitive_patterns.items():
                if pattern in basename:
                    issues['findings'].append({
                        'type': 'Sensitive File',
                        'severity': sev,
                        'description': f"{desc}: `{path}`",
                        'file': path,
                        'explanation': explanation,
                        'fix': fix_steps
                    })
                    issues[sev.lower()] += 1

        # ── 2. Scan key source files for security patterns ──
        # Each pattern: (regex, severity, short_desc, explanation, fix_steps)
        SECURITY_PATTERNS = [
            (r'password\s*=\s*["\'][^"\']+["\']', 'High', 'Hardcoded password',
             'Passwords in source code are visible to anyone with repo access and persist in git history even after deletion.',
             'Steps to fix:\n'
             '  1. Remove the hardcoded password from source code\n'
             '  2. Use environment variables: password = os.environ.get("DB_PASSWORD")\n'
             '  3. Or use a secrets manager (Vault, AWS Secrets Manager, K8s Secrets)\n'
             '  4. Rotate the exposed password immediately\n'
             '  5. Add pre-commit hooks to prevent future secret commits (e.g., detect-secrets)'),
            (r'api[_-]?key\s*=\s*["\'][^"\']+["\']', 'High', 'Hardcoded API key',
             'API keys in source code can be extracted and misused for unauthorized access to services.',
             'Steps to fix:\n'
             '  1. Revoke the exposed API key and generate a new one\n'
             '  2. Store in environment variable: api_key = os.environ["API_KEY"]\n'
             '  3. For local dev, use .env file (add .env to .gitignore)\n'
             '  4. For deployment, inject via CI/CD secrets or secrets manager\n'
             '  5. Implement API key rotation policy'),
            (r'secret\s*=\s*["\'][^"\']+["\']', 'High', 'Hardcoded secret',
             'Hardcoded secrets in code can be leaked through logs, error messages, or repository access.',
             'Steps to fix:\n'
             '  1. Remove the secret from source code\n'
             '  2. Use environment variables or a secrets manager\n'
             '  3. Rotate the exposed secret immediately\n'
             '  4. Audit git history: git log --all -p -S "secret=" to find all occurrences\n'
             '  5. Consider using git-filter-repo to purge from history if needed'),
            (r'token\s*=\s*["\'][A-Za-z0-9_\-\.]{20,}["\']', 'High', 'Hardcoded token',
             'Long tokens in source code are likely authentication credentials that grant access to services.',
             'Steps to fix:\n'
             '  1. Revoke the token and issue a new one\n'
             '  2. Replace with: token = os.environ.get("AUTH_TOKEN")\n'
             '  3. Use short-lived tokens where possible (OAuth2, JWT with expiry)\n'
             '  4. Store in secrets manager for production deployments'),
            (r'BEGIN\s+(RSA|DSA|EC|OPENSSH)\s+PRIVATE\s+KEY', 'Critical', 'Embedded private key',
             'Private keys in source code grant full cryptographic identity — this is the most severe secret leak.',
             'Steps to fix:\n'
             '  1. IMMEDIATELY revoke/rotate the key pair\n'
             '  2. Generate a new key: ssh-keygen -t ed25519 -C "user@example.com"\n'
             '  3. Never commit private keys — add *.pem, *.key, id_rsa to .gitignore\n'
             '  4. Use SSH agent or key management service\n'
             '  5. Purge from git history: git filter-repo --path <keyfile> --invert-paths\n'
             '  6. Force-push and notify all collaborators to re-clone'),
            (r'exec\s*\(', 'Medium', 'Dynamic code execution (exec)',
             'exec() executes arbitrary code at runtime, which can be exploited for Remote Code Execution (RCE) if user input reaches it.',
             'Steps to fix:\n'
             '  1. Replace exec() with safer alternatives (e.g., importlib, ast.literal_eval)\n'
             '  2. If dynamic evaluation is required, use a strict allowlist of permitted operations\n'
             '  3. Never pass user-controlled input to exec()\n'
             '  4. Use sandboxing if dynamic execution is truly needed'),
            (r'eval\s*\(', 'Medium', 'Dynamic code execution (eval)',
             'eval() parses and executes a string as code, enabling injection attacks if input is untrusted.',
             'Steps to fix:\n'
             '  1. Replace eval() with ast.literal_eval() for safe literal parsing\n'
             '  2. For JSON: use json.loads() instead of eval()\n'
             '  3. For math expressions: use a safe expression evaluator library\n'
             '  4. Never evaluate user-supplied strings directly'),
            (r'subprocess\.call\s*\(.*shell\s*=\s*True', 'High', 'Shell injection risk (shell=True)',
             'shell=True passes the command through the system shell, enabling injection if any argument contains user input.',
             'Steps to fix:\n'
             '  1. Remove shell=True and pass command as a list:\n'
             '     subprocess.run(["ls", "-la", path], shell=False)\n'
             '  2. Use shlex.quote() if shell=True is absolutely required\n'
             '  3. Validate and sanitize all inputs that become command arguments\n'
             '  4. Prefer Python stdlib (os, shutil, pathlib) over shell commands'),
            (r'os\.system\s*\(', 'Medium', 'OS command execution',
             'os.system() runs commands through the shell and is vulnerable to command injection.',
             'Steps to fix:\n'
             '  1. Replace with subprocess.run() with shell=False:\n'
             '     subprocess.run(["command", "arg1"], check=True)\n'
             '  2. Use Python stdlib equivalents (os.makedirs, shutil.copy, etc.)\n'
             '  3. Validate inputs if external data is used in commands'),
            (r'SELECT\s+.*\s+FROM\s+.*\s+WHERE.*%s', 'Medium', 'Possible SQL injection (string formatting)',
             'String formatting in SQL queries allows attackers to inject malicious SQL if user input is interpolated.',
             'Steps to fix:\n'
             '  1. Use parameterized queries: cursor.execute("SELECT * FROM t WHERE id=%s", (user_id,))\n'
             '  2. Use an ORM (SQLAlchemy, Django ORM) which auto-parameterizes\n'
             '  3. Never concatenate or format user input into SQL strings\n'
             '  4. Apply input validation as defense-in-depth'),
            (r'INSERT\s+INTO.*\+.*\+', 'Medium', 'Possible SQL injection (concatenation)',
             'String concatenation in SQL INSERT statements allows injection of malicious values.',
             'Steps to fix:\n'
             '  1. Use parameterized queries with placeholders\n'
             '  2. Use an ORM for insert operations\n'
             '  3. Validate input types and lengths before use'),
            (r'http://', 'Low', 'Unencrypted HTTP URL',
             'HTTP transmits data in plaintext, making it vulnerable to eavesdropping and man-in-the-middle attacks.',
             'Steps to fix:\n'
             '  1. Replace http:// with https:// where possible\n'
             '  2. For internal services, configure TLS certificates\n'
             '  3. Use HSTS headers to enforce HTTPS in web applications\n'
             '  4. Exception: localhost URLs (http://localhost) are generally safe'),
            (r'verify\s*=\s*False', 'Medium', 'SSL verification disabled',
             'Disabling SSL verification makes connections vulnerable to man-in-the-middle attacks.',
             'Steps to fix:\n'
             '  1. Remove verify=False and use proper CA certificates\n'
             '  2. If using self-signed certs: requests.get(url, verify="/path/to/ca-bundle.crt")\n'
             '  3. Set REQUESTS_CA_BUNDLE env var for system-wide custom CA\n'
             '  4. Never disable verification in production code'),
            (r'AllowAllHostnameVerifier', 'High', 'SSL hostname verification disabled (Java)',
             'Disabling hostname verification allows connections to any server regardless of certificate subject.',
             'Steps to fix:\n'
             '  1. Remove AllowAllHostnameVerifier and use default hostname verification\n'
             '  2. If using custom trust stores, configure them properly with correct hostnames\n'
             '  3. For testing only: isolate the skip to test configurations\n'
             '  4. Use HttpsURLConnection.setDefaultHostnameVerifier() only with proper verifier'),
            (r'InsecureSkipVerify:\s*true', 'High', 'TLS verification disabled (Go)',
             'Setting InsecureSkipVerify to true in Go TLS config disables all certificate validation.',
             'Steps to fix:\n'
             '  1. Remove InsecureSkipVerify: true from tls.Config\n'
             '  2. Add custom CA: tls.Config{RootCAs: caCertPool}\n'
             '  3. For self-signed certs, add them to the CA pool\n'
             '  4. Never ship InsecureSkipVerify: true to production'),
            (r'chmod\s+777', 'Medium', 'World-writable permissions',
             'chmod 777 makes files readable, writable, and executable by all users on the system.',
             'Steps to fix:\n'
             '  1. Use least-privilege permissions: chmod 755 for directories, chmod 644 for files\n'
             '  2. For executables: chmod 750 (owner+group execute)\n'
             '  3. For sensitive files: chmod 600 (owner-only read/write)\n'
             '  4. Review ownership: chown appuser:appgroup <file>'),
        ]

        # Scan a sample of source files via API (limit to avoid rate limiting)
        scannable_exts = {'.go', '.py', '.java', '.js', '.ts', '.sh', '.yaml', '.yml', '.json', '.xml', '.tf'}
        files_to_scan = [p for p in all_paths
                         if any(p.endswith(ext) for ext in scannable_exts)
                         and '/vendor/' not in p and '/node_modules/' not in p][:15]  # limit

        for fpath in files_to_scan:
            content = self.github_client.get_file_content(org, repo, fpath) if repo else ''
            if not content:
                continue
            for pattern, sev, desc, explanation, fix_steps in SECURITY_PATTERNS:
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    issues['findings'].append({
                        'type': 'Code Pattern',
                        'severity': sev,
                        'description': f"{desc} in `{fpath}` ({len(matches)} occurrence{'s' if len(matches) > 1 else ''})",
                        'file': fpath,
                        'explanation': explanation,
                        'fix': fix_steps
                    })
                    issues[sev.lower()] += 1

        # ── 3. PR analysis ──
        for pr in prs:
            title = pr.get('title', '').lower()
            pr_num = pr.get('number', 0)
            # Security-related PRs
            if any(kw in title for kw in ['security', 'cve', 'vulnerability', 'exploit']):
                issues['findings'].append({
                    'type': 'Security PR',
                    'severity': 'Medium',
                    'description': f"PR #{pr_num}: {pr.get('title')}"
                })
                issues['medium'] += 1
            # Dependency updates
            elif 'dependabot' in title or 'bump' in title or 'upgrade' in title:
                issues['findings'].append({
                    'type': 'Dependency Update PR',
                    'severity': 'Low',
                    'description': f"PR #{pr_num}: {pr.get('title')}"
                })
                issues['low'] += 1

            # Analyze PR changed files for risky changes
            if repo and pr_num:
                pr_files = self.github_client.get_pr_files(org, repo, pr_num)
                risky_files = [f for f in pr_files
                               if any(f.get('filename', '').endswith(ext)
                                      for ext in ['.env', '.pem', '.key', '.secret'])]
                if risky_files:
                    issues['findings'].append({
                        'type': 'Risky PR File',
                        'severity': 'High',
                        'description': f"PR #{pr_num} modifies sensitive file(s): {', '.join(f['filename'] for f in risky_files[:3])}"
                    })
                    issues['high'] += 1

        # ── 4. Commit message analysis for security keywords ──
        for commit in commits[:20]:
            msg = commit.get('commit', {}).get('message', '').lower()
            if any(kw in msg for kw in ['fix vuln', 'security fix', 'cve-', 'patch secret', 'remove password']):
                issues['findings'].append({
                    'type': 'Security Commit',
                    'severity': 'Low',
                    'description': f"Commit {commit.get('sha', '')[:7]}: {commit.get('commit', {}).get('message', '')[:80]}"
                })
                issues['low'] += 1

        return issues
    
    def _analyze_code_quality(self, files: List[Dict], commits: List[Dict], structure: Dict) -> Dict[str, Any]:
        """Analyze code quality based on actual data (legacy, kept for compat)"""
        return self._analyze_code_quality_deep(files, commits, structure, {}, {}, [])

    def _analyze_code_quality_deep(self, files: List[Dict], commits: List[Dict],
                                   structure: Dict, repo_info: Dict,
                                   languages: Dict, prs: List[Dict]) -> Dict[str, Any]:
        """Improved code quality scoring using repo metadata, structure, and activity"""
        score = 50  # Start at 50, earn points for good practices
        details = {}
        key_files = [os.path.basename(p) for p in structure.get('key_files', [])]
        directories = structure.get('directories', [])

        # ── README & documentation (+10) ──
        has_readme = structure.get('has_readme', False)
        has_license = structure.get('has_license', False)
        doc_count = structure.get('doc_file_count', 0)
        if has_readme:
            score += 5
        if has_license:
            score += 2
        if doc_count >= 3:
            score += 3
        details['documentation'] = {'readme': has_readme, 'license': has_license, 'doc_files': doc_count}

        # ── CI/CD (+10) ──
        has_ci = structure.get('has_ci_cd', False)
        if has_ci:
            score += 10
        details['ci_cd'] = has_ci

        # ── Tests (+10) ──
        has_tests = structure.get('has_tests', False)
        test_count = structure.get('test_file_count', 0)
        total_files = structure.get('total_files', 1)
        test_ratio = test_count / max(total_files, 1)
        if has_tests:
            score += 5
        if test_ratio > 0.1:
            score += 5  # >10% test files
        details['testing'] = {'has_tests': has_tests, 'test_files': test_count, 'test_ratio': round(test_ratio * 100, 1)}

        # ── Linting / code style (+5) ──
        lint_files = [f for f in key_files if any(k in f.lower() for k in ['lint', 'eslint', 'golangci', 'pylint', 'flake8'])]
        if lint_files:
            score += 5
        details['linting'] = {'configured': len(lint_files) > 0, 'config_files': lint_files}

        # ── Containerization (+5) ──
        has_dockerfile = structure.get('has_dockerfile', False)
        has_compose = any('docker-compose' in f for f in key_files)
        if has_dockerfile:
            score += 3
        if has_compose:
            score += 2
        details['containerization'] = {'dockerfile': has_dockerfile, 'compose': has_compose}

        # ── Commit activity (+5) ──
        commit_count = len(commits)
        unique_authors = len(set(c.get('author', {}).get('login', '') for c in commits if c.get('author')))
        if commit_count >= 10:
            score += 3
        if unique_authors >= 2:
            score += 2
        details['activity'] = {'recent_commits': commit_count, 'unique_authors': unique_authors}

        # ── PR practices (+5) ──
        labeled_prs = sum(1 for p in prs if p.get('labels'))
        if len(prs) > 0 and labeled_prs / max(len(prs), 1) > 0.3:
            score += 2
        if len(prs) > 0:
            score += 3
        details['pr_practices'] = {'open_prs': len(prs), 'labeled_prs': labeled_prs}

        # ── Repo metadata from API ──
        repo_size = repo_info.get('size', 0)
        default_branch = repo_info.get('default_branch', 'main')
        is_archived = repo_info.get('archived', False)
        stars = repo_info.get('stargazers_count', 0)
        forks = repo_info.get('forks_count', 0)

        # Cap at 100
        score = min(score, 100)

        # Determine grade
        if score >= 90:
            grade = 'A'
        elif score >= 80:
            grade = 'B'
        elif score >= 70:
            grade = 'C'
        elif score >= 60:
            grade = 'D'
        else:
            grade = 'F'

        return {
            'score': score,
            'grade': grade,
            'files_count': len(files),
            'directories_count': len(directories),
            'total_files': structure.get('total_files', len(files)),
            'total_size_bytes': structure.get('total_size_bytes', 0),
            'has_ci_cd': has_ci,
            'has_tests': has_tests,
            'has_linting': len(lint_files) > 0,
            'has_readme': has_readme,
            'has_license': has_license,
            'has_dockerfile': has_dockerfile,
            'default_branch': default_branch,
            'is_archived': is_archived,
            'stars': stars,
            'forks': forks,
            'language_breakdown': languages,
            'details': details
        }
    
    def _format_prs(self, prs: List[Dict]) -> List[Dict]:
        """Format pull request data"""
        formatted_prs = []
        for pr in prs:
            formatted_prs.append({
                'number': pr.get('number'),
                'title': pr.get('title'),
                'state': pr.get('state'),
                'author': pr.get('user', {}).get('login'),
                'created_at': pr.get('created_at'),
                'updated_at': pr.get('updated_at'),
                'labels': [label.get('name') for label in pr.get('labels', [])],
                'head_ref': pr.get('head', {}).get('ref'),
                'base_ref': pr.get('base', {}).get('ref'),
                'url': pr.get('html_url')
            })
        return formatted_prs
    
    def _format_commits(self, commits: List[Dict]) -> List[Dict]:
        """Format commit data"""
        formatted_commits = []
        for commit in commits:
            formatted_commits.append({
                'sha': commit.get('sha')[:7],  # Short SHA
                'message': commit.get('commit', {}).get('message'),
                'author': commit.get('commit', {}).get('author', {}).get('name'),
                'author_login': commit.get('author', {}).get('login') if commit.get('author') else 'Unknown',
                'date': commit.get('commit', {}).get('author', {}).get('date'),
                'url': commit.get('html_url')
            })
        return formatted_commits
    
    def _extract_contributors(self, commits: List[Dict]) -> List[str]:
        """Extract unique contributors from commits"""
        contributors = set()
        for commit in commits:
            login = commit.get('author', {}).get('login')
            if login:
                contributors.add(login)
        return sorted(list(contributors))

    def generate_report(self, repos: List[str], review_prs: bool = True, output_dir: str = 'code-review-report',
                        verify_ssl: bool = True, scan_path: Optional[str] = None,
                        run_scans: bool = False, clone_repo: bool = False) -> str:
        """Generate a comprehensive code review report using real data with optional scanning"""
        print(f"\nStarting code review for organization: {self.org}")
        print(f"GitHub URL: {self.github_url}")
        print(f"Repositories to review: {len(repos)}")

        # Print scan tool availability
        if run_scans or clone_repo:
            print(f"Local scanning: ENABLED")
            print(f"  grype (bd-scan):     {'✓ Available' if GrypeScanner.is_available() else '✗ Not installed'}")
            print(f"  checkov (prisma-scan): {'✓ Available' if CheckovScanner.is_available() else '✗ Not installed'}")
        else:
            print(f"Local scanning: DISABLED (use --clone or --scan-path to enable)")

        print("-" * 80)
        
        # Create output directory structure
        org_dir = os.path.join(output_dir, self.org)
        os.makedirs(org_dir, exist_ok=True)
        
        # Analyze each repository
        for repo in repos:
            try:
                repo_result = self.analyze_repository(
                    repo, review_prs, verify_ssl,
                    scan_path=scan_path, run_scans=run_scans, clone_repo=clone_repo
                )
                
                self.results['repositories'].append(repo_result)
                
                # Update summary
                sec_issues = repo_result['security_issues']
                self.results['summary']['critical_vulnerabilities'] += sec_issues['critical']
                self.results['summary']['high_severity_issues'] += sec_issues['high']
                self.results['summary']['medium_severity_issues'] += sec_issues['medium']
                self.results['summary']['low_severity_issues'] += sec_issues['low']
                self.results['summary']['total_files'] += repo_result['files_count']
                self.results['summary']['pull_requests_reviewed'] += len(repo_result['pull_requests'])
                self.results['summary']['grype_findings'] += len(repo_result.get('grype_findings', []))
                self.results['summary']['checkov_findings'] += len(repo_result.get('checkov_findings', []))
                
                # Generate individual repository report
                self._generate_repo_report(repo_result, org_dir)
                
            except Exception as e:
                print(f"Error analyzing {repo}: {e}")
                continue
        
        self.results['summary']['total_repos'] = len(repos)
        
        # Calculate average code quality score
        if self.results['repositories']:
            avg_score = sum(r['code_quality']['score'] for r in self.results['repositories']) / len(repos)
            self.results['summary']['code_quality_score'] = round(avg_score, 1)
        
        # Generate summary report
        summary_report = self._format_markdown_report()
        summary_path = os.path.join(output_dir, f'{self.org}-summary-report.md')
        with open(summary_path, 'w') as f:
            f.write(summary_report)
        
        print(f"\n✅ Summary report generated: {summary_path}")
        print(f"📊 Individual repository reports generated in: {org_dir}")
        
        return summary_report

    def _generate_repo_report(self, repo_result: Dict[str, Any], org_dir: str):
        """Generate individual repository report in {org}/{repo}/{date}/ structure"""
        repo_name = repo_result['name']
        date_str = datetime.now().strftime('%Y-%m-%d')
        
        # Create date-based directory: {org_dir}/{repo}/{date}/
        repo_date_dir = os.path.join(org_dir, repo_name, date_str)
        os.makedirs(repo_date_dir, exist_ok=True)
        
        # Generate markdown report
        md_content = self._format_repo_markdown(repo_result)
        md_path = os.path.join(repo_date_dir, 'security-code-report.md')
        with open(md_path, 'w') as f:
            f.write(md_content)
        
        # Generate JSON report
        json_path = os.path.join(repo_date_dir, 'security-code-report.json')
        with open(json_path, 'w') as f:
            json.dump(repo_result, f, indent=2)
        
        print(f"  ✓ Generated report for {repo_name} → {repo_date_dir}/")

    def _format_repo_markdown(self, repo_result: Dict[str, Any]) -> str:
        """Format individual repository report as markdown"""
        repo_name = repo_result['name']
        
        sec = repo_result['security_issues']
        cq = repo_result['code_quality']
        total_sec = sec['critical'] + sec['high'] + sec['medium'] + sec['low']
        grype_count = len(repo_result.get('grype_findings', []))
        checkov_count = len(repo_result.get('checkov_findings', []))
        desc = repo_result.get('description', '') or 'No description'

        # Risk rating
        if sec['critical'] > 0:
            risk = '🔴 CRITICAL'
        elif sec['high'] > 2:
            risk = '🟠 HIGH'
        elif sec['high'] > 0 or sec['medium'] > 3:
            risk = '🟡 MEDIUM'
        else:
            risk = '🟢 LOW'

        report = f"""# Code Review Report: {repo_name}

**Organization:** {self.org}
**Repository URL:** {repo_result['url']}
**Description:** {desc}
**Primary Language:** {repo_result['language']}
**Default Branch:** {repo_result.get('default_branch', 'main')}
**Total Files:** {repo_result['files_count']}
**Generated:** {self.results['scan_date']}
**Data Source:** Real GitHub API + Local Scans

---

## Executive Summary

| Metric | Value |
|--------|-------|
| **Overall Risk** | {risk} |
| **Security Findings** | {total_sec} ({sec['critical']} Critical, {sec['high']} High, {sec['medium']} Medium, {sec['low']} Low) |
| **Code Quality** | Grade **{cq['grade']}** — Score {cq['score']}/100 |
| **Dependency Vulns (grype)** | {grype_count} |
| **IaC/Secrets (checkov)** | {checkov_count} |
| **Open Pull Requests** | {len(repo_result['pull_requests'])} |
| **Recent Commits** | {len(repo_result['commits'])} |
| **Contributors** | {len(repo_result['contributors'])} |
| **Dependencies** | {len(repo_result['dependencies'])} |

---

## Repository Structure

### Directories
"""
        
        for directory in repo_result['structure']['directories']:
            report += f"- `{directory}/`\n"
        
        report += "\n### Key Files\n"
        
        for key_file in repo_result['structure']['key_files']:
            report += f"- `{key_file}`\n"
        
        report += "\n### File Types\n"
        
        for ext, count in sorted(repo_result['structure']['file_types'].items()):
            report += f"- .{ext}: {count} files\n"
        
        report += "\n---\n\n"
        
        report += """## Security Analysis

### Severity Breakdown
- **Critical:** {critical}
- **High:** {high}
- **Medium:** {medium}
- **Low:** {low}

### Security Findings
""".format(
            critical=repo_result['security_issues']['critical'],
            high=repo_result['security_issues']['high'],
            medium=repo_result['security_issues']['medium'],
            low=repo_result['security_issues']['low']
        )
        
        if repo_result['security_issues']['findings']:
            for i, finding in enumerate(repo_result['security_issues']['findings'], 1):
                sev_icon = {'Critical': '🔴', 'High': '🟠', 'Medium': '🟡', 'Low': '🟢'}.get(finding['severity'], '⚪')
                report += f"### {i}. {sev_icon} {finding['type']} — {finding['severity']}\n\n"
                report += f"**Description:** {finding['description']}\n\n"
                if finding.get('file'):
                    report += f"**File:** `{finding['file']}`\n\n"
                if finding.get('explanation'):
                    report += f"**Why it matters:** {finding['explanation']}\n\n"
                if finding.get('fix'):
                    report += f"**Suggested Fix:**\n```\n{finding['fix']}\n```\n\n"
                report += "---\n\n"
        else:
            report += "No security issues detected in recent activity.\n\n"
        
        report += "---\n\n## Code Quality Metrics\n\n"

        report += f"**Overall Score: {cq['score']}/100 (Grade {cq['grade']})**\n\n"
        report += "| Practice | Status | Impact |\n"
        report += "|----------|--------|--------|\n"
        report += f"| README / Documentation | {'✅' if cq.get('has_readme') else '❌'} | +5 pts |\n"
        report += f"| LICENSE file | {'✅' if cq.get('has_license') else '❌'} | +2 pts |\n"
        report += f"| CI/CD Pipeline | {'✅' if cq.get('has_ci_cd') else '❌'} | +10 pts |\n"
        report += f"| Tests Present | {'✅' if cq.get('has_tests') else '❌'} | +5-10 pts |\n"
        report += f"| Linting Configured | {'✅' if cq.get('has_linting') else '❌'} | +5 pts |\n"
        report += f"| Dockerfile | {'✅' if cq.get('has_dockerfile') else '❌'} | +3 pts |\n"

        # Language breakdown
        lang_data = repo_result.get('language_breakdown', {})
        if lang_data:
            total_bytes = sum(lang_data.values())
            report += "\n### Language Breakdown\n\n"
            report += "| Language | Bytes | % |\n|----------|-------|---|\n"
            for lang, bytes_val in sorted(lang_data.items(), key=lambda x: x[1], reverse=True)[:10]:
                pct = round(bytes_val / max(total_bytes, 1) * 100, 1)
                report += f"| {lang} | {bytes_val:,} | {pct}% |\n"

        report += "\n---\n\n## Dependencies\n\n"
        
        if repo_result['dependencies']:
            for dep in repo_result['dependencies'][:10]:  # Show first 10
                report += f"- {dep['name']} {dep['version']}\n"
            if len(repo_result['dependencies']) > 10:
                report += f"... and {len(repo_result['dependencies']) - 10} more dependencies\n"
        else:
            report += "No dependencies found or unable to parse.\n"
        
        report += "\n---\n\n"
        
        report += """## Pull Requests

"""
        
        if repo_result['pull_requests']:
            for pr in repo_result['pull_requests']:
                report += f"""### PR #{pr['number']}: {pr['title']}
- **Status:** {pr['state']}
- **Author:** {pr['author']}
- **Created:** {pr['created_at']}
- **Branch:** {pr['head_ref']} → {pr['base_ref']}
- **Labels:** {', '.join(pr['labels']) if pr['labels'] else 'None'}
- **URL:** {pr['url']}

"""
        else:
            report += "No open pull requests found.\n\n"
        
        report += "---\n\n## Recent Commits\n\n"
        
        for commit in repo_result['commits']:
            report += f"""### {commit['sha']} - {commit['message'][:80]}...
- **Author:** {commit['author']} ({commit['author_login']})
- **Date:** {commit['date']}
- **URL:** {commit['url']}

"""
        
        report += "---\n\n## Contributors\n\n"
        
        for contributor in repo_result['contributors']:
            report += f"- {contributor}\n"
        
        report += "\n---\n\n"
        
        # Grype (bd-scan) findings section
        grype_findings = repo_result.get('grype_findings', [])
        if grype_findings:
            report += "---\n\n## Dependency Vulnerability Scan (grype / bd-scan)\n\n"
            report += f"**Total Findings:** {len(grype_findings)}\n\n"

            sev_counts = Counter(f['severity'] for f in grype_findings)
            report += "| Severity | Count |\n|----------|-------|\n"
            for sev in ['Critical', 'High', 'Medium', 'Low']:
                if sev_counts.get(sev, 0) > 0:
                    report += f"| {sev} | {sev_counts[sev]} |\n"
            report += "\n"

            # Group findings by severity
            grouped_grype = {'Critical': [], 'High': [], 'Medium': [], 'Low': [], 'Negligible': [], 'Unknown': []}
            for f in grype_findings:
                sev = f.get('severity', 'Unknown')
                if sev in grouped_grype:
                    grouped_grype[sev].append(f)
                else:
                    grouped_grype['Unknown'].append(f)

            # Detailed finding + remediation per item grouped by severity
            finding_num = 1
            for sev in ['Critical', 'High', 'Medium', 'Low', 'Negligible', 'Unknown']:
                findings_in_sev = grouped_grype[sev]
                if findings_in_sev:
                    sev_icon = {'Critical': '🔴', 'High': '🟠', 'Medium': '🟡', 'Low': '🟢'}.get(sev, '⚪')
                    report += f"### {sev_icon} {sev} Severity Dependencies\n\n"
                    for f in findings_in_sev:
                        report += f"#### {finding_num}. {f['id']} — `{f['package']}@{f['package_version']}`\n\n"
                        if f.get('description') and f['description'] != 'Dependency vulnerability':
                            report += f"**Description:** {f['description']}\n\n"
                        fix = ', '.join(f['fix_versions']) if f['fix_versions'] else 'No fix available'
                        report += f"**Fix Version(s):** {fix}\n\n"
                        report += f"**Suggested Fix:**\n```\n{f['remediation']}\n```\n\n"
                        if f.get('urls'):
                            report += f"**Reference:** {f['urls'][0]}\n\n"
                        finding_num += 1
            report += "---\n\n"

        # Checkov (prisma-scan) findings section
        checkov_findings = repo_result.get('checkov_findings', [])
        if checkov_findings:
            report += "## IaC & Secrets Scan (checkov / prisma-scan)\n\n"
            report += f"**Total Findings:** {len(checkov_findings)}\n\n"

            sev_counts = Counter(f['severity'] for f in checkov_findings)
            report += "| Severity | Count |\n|----------|-------|\n"
            for sev in ['Critical', 'High', 'Medium', 'Low']:
                if sev_counts.get(sev, 0) > 0:
                    report += f"| {sev} | {sev_counts[sev]} |\n"
            report += "\n"

            # Group findings by severity
            grouped_checkov = {'Critical': [], 'High': [], 'Medium': [], 'Low': []}
            for f in checkov_findings:
                sev = f.get('severity', 'Low')
                if sev in grouped_checkov:
                    grouped_checkov[sev].append(f)
                else:
                    grouped_checkov['Low'].append(f)

            # Detailed finding + remediation per item grouped by severity
            finding_num = 1
            for sev in ['Critical', 'High', 'Medium', 'Low']:
                findings_in_sev = grouped_checkov[sev]
                if findings_in_sev:
                    sev_icon = {'Critical': '🔴', 'High': '🟠', 'Medium': '🟡', 'Low': '🟢'}.get(sev, '⚪')
                    report += f"### {sev_icon} {sev} Severity Configurations\n\n"
                    for f in findings_in_sev:
                        line_info = f" (lines {f.get('line_range', [0,0])[0]}-{f.get('line_range', [0,0])[1]})" if f.get('line_range', [0,0]) != [0,0] else ''
                        report += f"#### {finding_num}. {f['id']} — {f['type']}\n\n"
                        report += f"**File:** `{f['file']}`{line_info}\n\n"
                        report += f"**Check:** {f['description']}\n\n"
                        if f.get('resource'):
                            report += f"**Resource:** `{f['resource']}`\n\n"
                        report += f"**Suggested Fix:**\n```\n{f['remediation']}\n```\n\n"
                        if f.get('guideline'):
                            report += f"**Reference:** {f['guideline']}\n\n"
                        finding_num += 1
            report += "---\n\n"

        # ── Dynamic recommendations based on actual findings ──
        report += "---\n\n## Prioritized Action Plan\n\n"

        priority_num = 0

        # Critical/High security findings
        crit_high = sec['critical'] + sec['high']
        if crit_high > 0:
            priority_num += 1
            report += f"### {priority_num}. 🔴 Fix {crit_high} Critical/High Security Finding(s) — IMMEDIATE\n\n"
            report += "These findings represent active security risks that should be addressed before any other work.\n\n"
            for f in repo_result['security_issues']['findings']:
                if f['severity'] in ('Critical', 'High'):
                    report += f"- **{f['type']}**: {f['description']}\n"
            report += "\n"

        # Grype critical/high CVEs
        grype_urgent = [f for f in grype_findings if f['severity'] in ('Critical', 'High')]
        if grype_urgent:
            priority_num += 1
            report += f"### {priority_num}. 🟠 Patch {len(grype_urgent)} Critical/High Dependency CVE(s) — HIGH PRIORITY\n\n"
            report += "Vulnerable dependencies can be exploited remotely. Upgrade packages with known fixes:\n\n"
            for f in grype_urgent[:5]:
                fix = ', '.join(f['fix_versions'][:2]) if f['fix_versions'] else 'no fix yet'
                report += f"- `{f['package']}@{f['package_version']}` → {fix} ({f['id']})\n"
            if len(grype_urgent) > 5:
                report += f"- ... and {len(grype_urgent) - 5} more\n"
            report += "\n"

        # Checkov critical/high
        checkov_urgent = [f for f in checkov_findings if f['severity'] in ('Critical', 'High')]
        if checkov_urgent:
            priority_num += 1
            report += f"### {priority_num}. 🟠 Resolve {len(checkov_urgent)} Critical/High IaC/Secret Issue(s) — HIGH PRIORITY\n\n"
            for f in checkov_urgent[:3]:
                report += f"- **{f['id']}**: {f['description']} in `{f['file']}`\n"
            report += "\n"

        # Code quality improvements
        missing_practices = []
        if not cq.get('has_readme'):
            missing_practices.append(('Add a README.md', 'Describe what the project does, how to install, run, and contribute. (+5 pts)'))
        if not cq.get('has_license'):
            missing_practices.append(('Add a LICENSE file', 'Clarify usage rights. Use choosealicense.com. (+2 pts)'))
        if not cq.get('has_ci_cd'):
            missing_practices.append(('Set up CI/CD pipeline', 'Add Jenkinsfile, .github/workflows, or .gitlab-ci.yml for automated builds and tests. (+10 pts)'))
        if not cq.get('has_tests'):
            missing_practices.append(('Add tests', 'Create a test/ directory with unit tests. Use go test, pytest, jest, etc. (+5-10 pts)'))
        if not cq.get('has_linting'):
            missing_practices.append(('Configure linting', 'Add .golangci.yml, .eslintrc, .flake8, or pylintrc for code style enforcement. (+5 pts)'))
        if not cq.get('has_dockerfile'):
            missing_practices.append(('Add Dockerfile', 'Containerize the application for consistent deployment. (+3 pts)'))

        if missing_practices:
            priority_num += 1
            potential_pts = sum(int(p[1].split('+')[1].split(' ')[0].replace('-10', '10')) for p in missing_practices if '+' in p[1])
            report += f"### {priority_num}. 📈 Improve Code Quality Score — MEDIUM PRIORITY\n\n"
            report += f"Current score: **{cq['score']}/100 (Grade {cq['grade']})**. "
            report += f"Potential improvement: **+{potential_pts} points** by adding missing practices:\n\n"
            for title, detail in missing_practices:
                report += f"- **{title}**: {detail}\n"
            report += "\n"

        # Medium/Low security findings
        med_low = sec['medium'] + sec['low']
        if med_low > 0 and crit_high == 0:
            priority_num += 1
            report += f"### {priority_num}. 🟡 Review {med_low} Medium/Low Finding(s) — STANDARD PRIORITY\n\n"
            report += "These findings represent best-practice improvements and informational items.\n\n"

        # Dependency hygiene
        if len(repo_result['dependencies']) > 0:
            priority_num += 1
            report += f"### {priority_num}. 📦 Dependency Maintenance — ONGOING\n\n"
            report += f"The project has {len(repo_result['dependencies'])} dependencies.\n\n"
            report += "**Steps:**\n"
            report += "1. Enable Dependabot or Renovate for automated dependency updates\n"
            report += "2. Run `grype` regularly to catch new CVEs\n"
            report += "3. Review and merge dependency update PRs promptly\n"
            report += "4. Pin dependency versions to avoid unexpected breaking changes\n\n"

        # CI/CD integration
        if not cq.get('has_ci_cd') or not repo_result['scan_configs'].get('sonarqube'):
            priority_num += 1
            report += f"### {priority_num}. 🔄 Integrate Security Scanning in CI/CD — LONG-TERM\n\n"
            report += "**Steps:**\n"
            report += "1. Add grype scan step to CI pipeline:\n"
            report += "   ```yaml\n"
            report += "   - name: Dependency Scan\n"
            report += "     run: grype dir:. --fail-on high\n"
            report += "   ```\n"
            report += "2. Add checkov scan step:\n"
            report += "   ```yaml\n"
            report += "   - name: IaC Scan\n"
            report += "     run: checkov -d . --framework dockerfile,secrets,kubernetes\n"
            report += "   ```\n"
            report += "3. Set up SonarQube for continuous code quality analysis\n"
            report += "4. Configure branch protection rules requiring passing scans\n\n"

        if priority_num == 0:
            report += "No issues found — the repository follows security and quality best practices.\n\n"

        # Notes section
        report += "---\n\n## Report Methodology\n\n"
        report += "This report was generated using multiple data sources for comprehensive analysis:\n\n"
        report += "| Source | Data Collected |\n"
        report += "|--------|----------------|\n"
        report += "| **GitHub API** | Repository metadata, file tree, PRs, commits, contributors, languages |\n"
        report += "| **Code Pattern Analysis** | Source file scanning for 16 security anti-patterns (secrets, injection, etc.) |\n"
        report += "| **Dependency Parsing** | go.mod, requirements.txt, package.json, pom.xml |\n"
        if grype_findings:
            report += "| **grype (bd-scan)** | Dependency CVE scanning against NVD/GitHub Advisory Database |\n"
        if checkov_findings:
            report += "| **checkov (prisma-scan)** | Dockerfile, Kubernetes, and secrets scanning |\n"
        report += "\n"
        report += "*Report generated by review-code-report skill v2.0.0 (integrated with bd-scan + prisma-scan)*\n"
        
        return report

    def _format_markdown_report(self) -> str:
        """Format the results as a markdown summary report"""
        summary = self.results['summary']
        
        # Overall risk for org
        total_crit = summary['critical_vulnerabilities']
        total_high = summary['high_severity_issues']
        total_grype = summary.get('grype_findings', 0)
        total_checkov = summary.get('checkov_findings', 0)
        if total_crit > 0:
            org_risk = '🔴 CRITICAL'
        elif total_high > 3:
            org_risk = '🟠 HIGH'
        elif total_high > 0:
            org_risk = '🟡 MEDIUM'
        else:
            org_risk = '🟢 LOW'

        report = f"""# Code Review Summary Report for {self.org} Organization

**Generated:** {self.results['scan_date']}
**GitHub URL:** {self.github_url}
**Data Source:** Real GitHub API + Local Scans (grype, checkov)

---

## Executive Summary

| Metric | Value |
|--------|-------|
| **Overall Risk** | {org_risk} |
| **Repositories Analyzed** | {summary['total_repos']} |
| **Total Files Reviewed** | {summary['total_files']} |
| **Critical Vulnerabilities** | {total_crit} |
| **High Severity Issues** | {total_high} |
| **Medium Severity Issues** | {summary['medium_severity_issues']} |
| **Low Severity Issues** | {summary['low_severity_issues']} |
| **Dependency CVEs (grype)** | {total_grype} |
| **IaC/Secrets (checkov)** | {total_checkov} |
| **Avg Code Quality Score** | {summary['code_quality_score']}/100 |
| **Pull Requests Reviewed** | {summary['pull_requests_reviewed']} |

---

## Repository Overview

| Repository | Language | Files | Critical | High | grype | checkov | Quality | PRs |
|------------|----------|-------|----------|------|-------|---------|---------|-----|
"""

        for repo in self.results['repositories']:
            g_count = len(repo.get('grype_findings', []))
            c_count = len(repo.get('checkov_findings', []))
            report += (
                f"| [{repo['name']}]({self.org}/{repo['name']}/security-code-report.md) "
                f"| {repo['language']} | {repo['files_count']} "
                f"| {repo['security_issues']['critical']} | {repo['security_issues']['high']} "
                f"| {g_count} | {c_count} "
                f"| {repo['code_quality']['grade']} ({repo['code_quality']['score']}) "
                f"| {len(repo['pull_requests'])} |\n"
            )

        report += "\n---\n\n"

        # Per-repo key actions summary
        report += "## Key Actions Per Repository\n\n"
        for repo in self.results['repositories']:
            sec_r = repo['security_issues']
            cq_r = repo['code_quality']
            ch = sec_r['critical'] + sec_r['high']
            report += f"### {repo['name']}\n\n"
            if ch > 0:
                report += f"- 🔴 **{ch} Critical/High security findings** — review detailed report for fix steps\n"
            g_crit = sum(1 for f in repo.get('grype_findings', []) if f['severity'] in ('Critical', 'High'))
            if g_crit > 0:
                report += f"- 🟠 **{g_crit} Critical/High dependency CVEs** — upgrade packages (see grype section)\n"
            c_crit = sum(1 for f in repo.get('checkov_findings', []) if f['severity'] in ('Critical', 'High'))
            if c_crit > 0:
                report += f"- 🟠 **{c_crit} Critical/High IaC/secret issues** — fix configurations (see checkov section)\n"
            if cq_r['score'] < 70:
                report += f"- 📈 **Code quality: Grade {cq_r['grade']} ({cq_r['score']}/100)** — see improvement suggestions in report\n"
            if ch == 0 and g_crit == 0 and c_crit == 0 and cq_r['score'] >= 70:
                report += "- ✅ No critical issues — review medium/low findings at standard priority\n"
            report += "\n"

        report += "---\n\n"

        report += f"""## Detailed Repository Reports

Each repository has a detailed report with:
- Executive summary with risk rating and severity counts
- Security analysis with file-level findings, explanations, and **step-by-step fix instructions**
- Code quality scoring breakdown (README, CI/CD, tests, linting, Docker)
- Language breakdown from GitHub API
- Dependency vulnerability details with **upgrade commands per package manager**
- IaC/secrets findings with **configuration fix examples**
- Prioritized action plan customized to the repository's actual findings

### Report Files

"""

        for repo in self.results['repositories']:
            date_str = datetime.now().strftime('%Y-%m-%d')
            report += f"- **{repo['name']}**: `{self.org}/{repo['name']}/{date_str}/security-code-report.md` | `{self.org}/{repo['name']}/{date_str}/security-code-report.json`\n"

        report += "\n---\n\n"
        
        report += """## Security Vulnerability Summary

### Critical Vulnerabilities by Repository

"""
        
        critical_repos = [r for r in self.results['repositories'] if r['security_issues']['critical'] > 0]
        if critical_repos:
            for repo in critical_repos:
                report += f"- **{repo['name']}:** {repo['security_issues']['critical']} critical vulnerabilities\n"
        else:
            report += "No critical vulnerabilities found.\n"
        
        report += "\n---\n\n"
        
        # Scan findings summary if available
        total_grype = summary.get('grype_findings', 0)
        total_checkov = summary.get('checkov_findings', 0)
        if total_grype > 0 or total_checkov > 0:
            report += "## Local Scan Results Summary\n\n"
            report += "| Scanner | Skill | Findings |\n"
            report += "|---------|-------|----------|\n"
            report += f"| grype | bd-scan | {total_grype} dependency vulnerabilities |\n"
            report += f"| checkov | prisma-scan | {total_checkov} IaC/secrets findings |\n"
            report += f"| **Total** | | **{total_grype + total_checkov}** |\n\n"
            report += "See individual repository reports for detailed scan findings.\n\n"
            report += "---\n\n"

        report += """## Notes

This report is generated from **actual GitHub API data**.
"""
        if total_grype > 0 or total_checkov > 0:
            report += """
**Local scan data** from integrated tools:
- **grype** (bd-scan): Dependency vulnerability scanning via Anchore grype
- **checkov** (prisma-scan): IaC misconfiguration and secrets detection via Prisma Cloud checkov
"""

        report += "\n*Summary report generated by review-code-report skill v2.0.0 (integrated with bd-scan + prisma-scan)*\n"
        
        return report


def main():
    """Main entry point for the script"""
    parser = argparse.ArgumentParser(
        description='Run comprehensive code review on GitHub repositories using real data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Review a specific repository (GitHub API only)
  python run_review.py --org DCM --repo connectivity-reporting-service --no-verify-ssl

  # Review with full local scanning (clone + grype + checkov)
  python run_review.py --org DCM --repo connectivity-reporting-service --clone --no-verify-ssl

  # Review with local scanning on an already-cloned repo
  python run_review.py --org DCM --repo connectivity-reporting-service --scan-path /path/to/local/repo --no-verify-ssl

  # Review multiple repositories with scanning
  python run_review.py --org DCM --repos repo1,repo2 --clone --no-verify-ssl

  # Review without checking pull requests
  python run_review.py --org DCM --repo connectivity-reporting-service --no-prs --no-verify-ssl

  # Use custom output directory
  python run_review.py --org DCM --repo connectivity-reporting-service --output-dir my-reports --no-verify-ssl
        """
    )
    
    parser.add_argument('--org', required=True, help='GitHub organization name')
    parser.add_argument('--github-url',
                       default='https://eos2git.cec.lab.emc.com',
                       help='GitHub Enterprise base URL (default: https://eos2git.cec.lab.emc.com)')
    parser.add_argument('--repo',
                       help='Single repository to review')
    parser.add_argument('--repos',
                       help='Comma-separated list of specific repositories to review')
    parser.add_argument('--no-prs',
                       action='store_true',
                       help='Skip pull request reviews')
    parser.add_argument('--output-dir', '-o',
                       default='code-review-report',
                       help='Output directory for reports (default: code-review-report)')
    parser.add_argument('--token',
                       help='GitHub personal access token (or set GITHUB_TOKEN env var)')
    parser.add_argument('--no-verify-ssl',
                       action='store_true',
                       help='Disable SSL certificate verification (useful for self-signed certificates)')
    parser.add_argument('--clone',
                       action='store_true',
                       help='Clone repositories locally and run grype + checkov scans (bd-scan + prisma-scan)')
    parser.add_argument('--scan-path',
                       help='Path to a local repository to scan with grype + checkov (implies --clone behavior without cloning)')
    
    args = parser.parse_args()
    
    # Determine repositories to analyze
    if args.repo:
        repositories = [args.repo]
    elif args.repos:
        repositories = [r.strip() for r in args.repos.split(',')]
    else:
        print("Error: Must specify either --repo or --repos")
        parser.print_help()
        sys.exit(1)
    
    # Create analyzer and generate report
    verify_ssl = not args.no_verify_ssl
    run_scans = bool(args.scan_path or args.clone)
    analyzer = CodeReviewAnalyzer(args.org, args.github_url, args.token, verify_ssl)
    
    analyzer.generate_report(
        repositories,
        review_prs=not args.no_prs,
        output_dir=args.output_dir,
        verify_ssl=verify_ssl,
        scan_path=args.scan_path,
        run_scans=run_scans,
        clone_repo=args.clone
    )
    
    print(f"\n📊 Analyzed {len(repositories)} repositories")
    print(f"📁 Reports generated in: {args.output_dir}/")
    print(f"   - Summary: {args.output_dir}/{args.org}-summary-report.md")
    print(f"   - Individual reports: {args.output_dir}/{args.org}/{{repo}}/{{date}}/security-code-report.{{md,json}}")


if __name__ == '__main__':
    main()

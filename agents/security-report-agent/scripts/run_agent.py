#!/usr/bin/env python3
"""
Security Report Agent — Autonomous Security Monitor

Continuously monitors GitHub repositories for PRs, scans them with
grype (bd-scan) and checkov (prisma-scan), reports vulnerabilities
grouped by severity, and optionally auto-fixes dependency issues
by raising fix PRs for human review.

Human-in-the-loop: The agent NEVER auto-merges. All fix PRs require
human review and approval before merging.

Usage:
    python3 run_agent.py --config config.yaml
    python3 run_agent.py --config config.yaml --once
    python3 run_agent.py --config config.yaml --once --dry-run
    python3 run_agent.py --org DCM --repos repo1,repo2 --once
"""

import argparse
import json
import os
import sys
import subprocess
import shutil
import tempfile
import time
import base64
import re
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from collections import Counter
import requests
import urllib3

# ─── Resolve paths ───────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
AGENT_DIR = os.path.dirname(SCRIPT_DIR)
TOOLKIT_DIR = os.path.dirname(os.path.dirname(AGENT_DIR))
SKILL_SCRIPTS_DIR = os.path.join(TOOLKIT_DIR, 'skills', 'review-code-report', 'scripts')

# Import scanners from the review-code-report skill (reuse, not duplicate)
if os.path.isdir(SKILL_SCRIPTS_DIR):
    sys.path.insert(0, SKILL_SCRIPTS_DIR)

try:
    from run_review import GrypeScanner, CheckovScanner
except ImportError:
    GrypeScanner = None
    CheckovScanner = None


# ─── ANSI colors ─────────────────────────────────────────────────────────────
class C:
    BOLD = '\033[1m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    CYAN = '\033[96m'
    MAGENTA = '\033[95m'
    DIM = '\033[2m'
    RESET = '\033[0m'


# ─── Default Configuration ───────────────────────────────────────────────────
DEFAULT_CONFIG = {
    'agent': {
        'name': 'security-report-agent',
        'version': '1.0.0',
    },
    'github': {
        'url': 'https://eos2git.cec.lab.emc.com',
        'token_env': 'GITHUB_TOKEN',
        'verify_ssl': False,
    },
    'monitoring': {
        'org': '',
        'repos': [],
        'schedule_minutes': 60,
        'pr_states': ['open', 'closed'],
        'scan_merged_within_hours': 24,
    },
    'scanning': {
        'clone': True,
        'tools': {'grype': True, 'checkov': True},
    },
    'auto_fix': {
        'enabled': True,
        'max_prs_per_cycle': 3,
        'severity_threshold': 'High',
        'supported_ecosystems': ['go-module', 'python', 'npm'],
        'branch_prefix': 'security-fix/',
    },
    'guardrails': {
        'require_human_approval': True,
        'max_file_changes_per_pr': 5,
        'never_modify': ['*.md', 'Makefile', 'Jenkinsfile'],
        'dry_run': False,
    },
    'reporting': {
        'output_dir': 'code-review-report',
        'post_pr_comments': True,
        'comment_severity_threshold': 'Medium',
    },
}


def _deep_merge(base: dict, override: dict):
    """Recursively merge override into base dict"""
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v


def load_config(config_path: str) -> Dict[str, Any]:
    """Load config from YAML or JSON file, merged with defaults"""
    import copy
    config = copy.deepcopy(DEFAULT_CONFIG)

    if not os.path.isfile(config_path):
        print(f"{C.RED}✗ Config file not found: {config_path}{C.RESET}")
        sys.exit(1)

    with open(config_path) as f:
        content = f.read()

    # Try YAML first (more readable), fall back to JSON
    user_config = None
    try:
        import yaml
        user_config = yaml.safe_load(content)
    except ImportError:
        pass
    if user_config is None:
        try:
            user_config = json.loads(content)
        except json.JSONDecodeError:
            print(f"{C.RED}✗ Cannot parse config (install PyYAML for YAML support: pip install pyyaml){C.RESET}")
            sys.exit(1)

    if user_config:
        _deep_merge(config, user_config)
    return config


# ═════════════════════════════════════════════════════════════════════════════
#  GitHub API Client (Extended for agent operations)
# ═════════════════════════════════════════════════════════════════════════════

class AgentGitHubClient:
    """GitHub API client with PR monitoring and fix-PR creation capabilities"""

    def __init__(self, github_url: str, token: str, verify_ssl: bool = False):
        self.github_url = github_url.rstrip('/')
        self.api_base = f"{self.github_url}/api/v3"
        self.token = token
        self.verify_ssl = verify_ssl

        if not verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'token {self.token}',
            'Accept': 'application/vnd.github.v3+json',
        })
        self.session.verify = verify_ssl

    def _get(self, path: str, params: dict = None) -> Any:
        r = self.session.get(f"{self.api_base}{path}", params=params)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, data: dict) -> Any:
        r = self.session.post(f"{self.api_base}{path}", json=data)
        r.raise_for_status()
        return r.json()

    def _put(self, path: str, data: dict) -> Any:
        r = self.session.put(f"{self.api_base}{path}", json=data)
        r.raise_for_status()
        return r.json()

    # ── Repository ──────────────────────────────────────────────────────────

    def get_repo_info(self, org: str, repo: str) -> Dict:
        return self._get(f"/repos/{org}/{repo}")

    def get_default_branch(self, org: str, repo: str) -> str:
        return self.get_repo_info(org, repo).get('default_branch', 'main')

    # ── Pull Requests ───────────────────────────────────────────────────────

    def list_prs(self, org: str, repo: str, state: str = 'all',
                 per_page: int = 30) -> List[Dict]:
        return self._get(f"/repos/{org}/{repo}/pulls",
                         {'state': state, 'per_page': per_page,
                          'sort': 'updated', 'direction': 'desc'})

    def get_pr(self, org: str, repo: str, pr_number: int) -> Dict:
        return self._get(f"/repos/{org}/{repo}/pulls/{pr_number}")

    def get_pr_files(self, org: str, repo: str, pr_number: int) -> List[Dict]:
        return self._get(f"/repos/{org}/{repo}/pulls/{pr_number}/files")

    def add_pr_comment(self, org: str, repo: str, pr_number: int,
                       body: str) -> Dict:
        return self._post(f"/repos/{org}/{repo}/issues/{pr_number}/comments",
                          {'body': body})

    # ── Branches & Commits ──────────────────────────────────────────────────

    def get_ref(self, org: str, repo: str, ref: str) -> Dict:
        return self._get(f"/repos/{org}/{repo}/git/refs/heads/{ref}")

    def create_branch(self, org: str, repo: str, branch_name: str,
                      from_sha: str) -> Dict:
        return self._post(f"/repos/{org}/{repo}/git/refs",
                          {'ref': f'refs/heads/{branch_name}', 'sha': from_sha})

    def get_file_content(self, org: str, repo: str, path: str,
                         ref: str = None) -> Dict:
        params = {'ref': ref} if ref else {}
        return self._get(f"/repos/{org}/{repo}/contents/{path}", params)

    def update_file(self, org: str, repo: str, path: str, content: str,
                    message: str, sha: str, branch: str) -> Dict:
        encoded = base64.b64encode(content.encode()).decode()
        return self._put(f"/repos/{org}/{repo}/contents/{path}", {
            'message': message, 'content': encoded,
            'sha': sha, 'branch': branch,
        })

    def create_pr(self, org: str, repo: str, title: str, body: str,
                  head: str, base_branch: str) -> Dict:
        return self._post(f"/repos/{org}/{repo}/pulls", {
            'title': title, 'body': body,
            'head': head, 'base': base_branch,
        })

    # ── Clone ───────────────────────────────────────────────────────────────

    def clone_repo(self, org: str, repo: str, branch: str = None,
                   target_dir: str = None) -> str:
        """Shallow-clone a repository. Returns path to clone directory."""
        if not target_dir:
            target_dir = tempfile.mkdtemp(prefix=f'agent-scan-{repo}-')

        clone_url = f"{self.github_url}/{org}/{repo}.git"
        # Embed token for authentication
        clone_url_auth = clone_url.replace('://', f'://x-access-token:{self.token}@')

        cmd = ['git']
        if not self.verify_ssl:
            cmd += ['-c', 'http.sslVerify=false']
        cmd += ['clone', '--depth', '1']
        if branch:
            cmd += ['--branch', branch]
        cmd += [clone_url_auth, target_dir]

        env = os.environ.copy()
        env['GIT_TERMINAL_PROMPT'] = '0'

        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=120, env=env)
        if result.returncode != 0:
            err = result.stderr.replace(self.token, '***')[:300]
            raise RuntimeError(f"Clone failed: {err}")
        return target_dir


# ═════════════════════════════════════════════════════════════════════════════
#  State Management
# ═════════════════════════════════════════════════════════════════════════════

class AgentState:
    """Persistent state: tracks scanned PRs and created fix PRs"""

    def __init__(self, state_file: str):
        self.state_file = state_file
        self.state = self._load()

    def _load(self) -> Dict:
        if os.path.isfile(self.state_file):
            try:
                with open(self.state_file) as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {'scanned_prs': {}, 'fix_prs_created': {}, 'last_full_scan': {}}

    def save(self):
        os.makedirs(os.path.dirname(self.state_file) or '.', exist_ok=True)
        with open(self.state_file, 'w') as f:
            json.dump(self.state, f, indent=2, default=str)

    def is_pr_scanned(self, repo: str, pr_number: int, head_sha: str) -> bool:
        key = f"{repo}#{pr_number}"
        entry = self.state['scanned_prs'].get(key)
        return entry is not None and entry.get('head_sha') == head_sha

    def mark_pr_scanned(self, repo: str, pr_number: int, head_sha: str,
                        findings_count: int):
        self.state['scanned_prs'][f"{repo}#{pr_number}"] = {
            'head_sha': head_sha,
            'scanned_at': datetime.now().isoformat(),
            'findings_count': findings_count,
        }
        self.save()

    def is_fix_pr_created(self, repo: str, pr_number: int,
                          finding_key: str) -> bool:
        return f"{repo}#{pr_number}#{finding_key}" in self.state['fix_prs_created']

    def mark_fix_pr_created(self, repo: str, pr_number: int,
                            finding_key: str, fix_pr_number: int):
        self.state['fix_prs_created'][f"{repo}#{pr_number}#{finding_key}"] = {
            'fix_pr_number': fix_pr_number,
            'created_at': datetime.now().isoformat(),
        }
        self.save()

    def set_last_full_scan(self, repo: str):
        self.state['last_full_scan'][repo] = datetime.now().isoformat()
        self.save()


# ═════════════════════════════════════════════════════════════════════════════
#  Auto-Fix Engine
# ═════════════════════════════════════════════════════════════════════════════

class AutoFixEngine:
    """Generates and applies dependency version fixes"""

    SEV_RANK = {'Critical': 0, 'High': 1, 'Medium': 2, 'Low': 3}

    @staticmethod
    def get_fixable_findings(grype_findings: List[Dict], severity_threshold: str,
                             supported_ecosystems: List[str]) -> List[Dict]:
        """Filter findings that can be auto-fixed (have fix versions + supported ecosystem)"""
        threshold_rank = AutoFixEngine.SEV_RANK.get(severity_threshold, 1)
        fixable = []
        for f in grype_findings:
            sev_rank = AutoFixEngine.SEV_RANK.get(f.get('severity', 'Unknown'), 99)
            if sev_rank > threshold_rank:
                continue
            if not f.get('fix_versions'):
                continue
            if f.get('package_type', '') not in supported_ecosystems:
                continue
            fixable.append(f)
        return fixable

    @staticmethod
    def get_dep_file_for_ecosystem(ecosystem: str) -> Optional[str]:
        return {
            'go-module': 'go.mod',
            'python': 'requirements.txt',
            'npm': 'package.json',
            'javascript': 'package.json',
        }.get(ecosystem)

    @staticmethod
    def apply_fix(content: str, ecosystem: str, package: str,
                  fix_version: str) -> Optional[str]:
        """Apply a version bump to the dependency file content. Returns new content or None."""
        if ecosystem == 'go-module':
            return AutoFixEngine._fix_go_mod(content, package, fix_version)
        elif ecosystem == 'python':
            return AutoFixEngine._fix_requirements(content, package, fix_version)
        elif ecosystem in ('npm', 'javascript'):
            return AutoFixEngine._fix_package_json(content, package, fix_version)
        return None

    @staticmethod
    def _fix_go_mod(content: str, package: str, fix_version: str) -> Optional[str]:
        pattern = re.compile(
            rf'^(\s*{re.escape(package)}\s+)v[\d\.\-\w+]+(.*)$', re.MULTILINE)
        if pattern.search(content):
            new = pattern.sub(rf'\g<1>v{fix_version}\g<2>', content)
            return new if new != content else None
        return None

    @staticmethod
    def _fix_requirements(content: str, package: str, fix_version: str) -> Optional[str]:
        pattern = re.compile(
            rf'^({re.escape(package)})==[\d\.\-\w]+(.*)$',
            re.MULTILINE | re.IGNORECASE)
        if pattern.search(content):
            new = pattern.sub(rf'\g<1>=={fix_version}\g<2>', content)
            return new if new != content else None
        return None

    @staticmethod
    def _fix_package_json(content: str, package: str, fix_version: str) -> Optional[str]:
        try:
            data = json.loads(content)
            changed = False
            for section in ('dependencies', 'devDependencies'):
                deps = data.get(section, {})
                if package in deps:
                    data[section][package] = fix_version
                    changed = True
            if changed:
                return json.dumps(data, indent=2) + '\n'
        except json.JSONDecodeError:
            pass
        return None


# ═════════════════════════════════════════════════════════════════════════════
#  Report Formatter
# ═════════════════════════════════════════════════════════════════════════════

class ReportFormatter:
    """Format scan findings for PR comments, fix-PR bodies, and JSON reports"""

    SEV_ICON = {'Critical': '🔴', 'High': '🟠', 'Medium': '🟡', 'Low': '🟢'}

    @staticmethod
    def _remediation_note(finding: Dict) -> str:
        """Generate a concise, actionable remediation note for a grype finding."""
        pkg = finding.get('package', '?')
        cur = finding.get('package_version', '?')
        fixes = finding.get('fix_versions', [])
        eco = finding.get('package_type', '')

        if fixes:
            fix_ver = fixes[0]
            dep_file = AutoFixEngine.get_dep_file_for_ecosystem(eco) or 'dependency file'
            return f"Upgrade `{pkg}` from {cur} to {fix_ver} in `{dep_file}`."
        return f"No patched version available yet. Monitor upstream releases for `{pkg}`."

    @staticmethod
    def _checkov_remediation(finding: Dict) -> str:
        """Generate a concise remediation note for a checkov finding."""
        check_type = finding.get('type', '').lower()
        file_path = finding.get('file', '')
        desc = finding.get('description', '')

        if 'secret' in check_type or 'secret' in desc.lower():
            return f"Remove or rotate the exposed secret in `{file_path}`. Store secrets in a vault."
        if 'encrypt' in desc.lower():
            return f"Enable encryption at rest for the resource defined in `{file_path}`."
        if 'logging' in desc.lower() or 'log' in check_type:
            return f"Enable access logging for the resource in `{file_path}`."
        if 'public' in desc.lower():
            return f"Restrict public access on the resource in `{file_path}`."
        return f"Review and remediate the misconfiguration in `{file_path}`. See checkov docs for {finding.get('id', 'this check')}."

    @staticmethod
    def format_pr_comment(repo: str, pr_number: int,
                          grype_findings: List[Dict],
                          checkov_findings: List[Dict],
                          scan_duration: float) -> str:
        """Format scan results as a collapsible GitHub PR comment"""
        total = len(grype_findings) + len(checkov_findings)
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M')

        comment = "## Security Scan Report\n\n"
        comment += (f"**Agent:** security-report-agent | "
                    f"**Scanned:** {now_str} | "
                    f"**Duration:** {scan_duration:.1f}s\n\n")

        if total == 0:
            comment += "**No security findings detected.** All checks passed.\n"
            return comment

        # ── Summary table ──
        all_findings = grype_findings + checkov_findings
        sev_counts = Counter(f.get('severity', 'Unknown') for f in all_findings)
        comment += "### Summary\n\n"
        comment += "| Severity | Count |\n|----------|-------|\n"
        for sev in ('Critical', 'High', 'Medium', 'Low'):
            cnt = sev_counts.get(sev, 0)
            if cnt:
                icon = ReportFormatter.SEV_ICON.get(sev, '')
                comment += f"| {icon} {sev} | {cnt} |\n"
        comment += f"\n**Total Findings:** {total}\n\n"

        # ── Grype findings (collapsible, grouped by severity) ──
        if grype_findings:
            comment += "### Dependency Vulnerabilities (grype)\n\n"
            grouped: Dict[str, List[Dict]] = {}
            for f in grype_findings:
                grouped.setdefault(f.get('severity', 'Unknown'), []).append(f)

            for sev in ('Critical', 'High', 'Medium', 'Low'):
                items = grouped.get(sev, [])
                if not items:
                    continue
                icon = ReportFormatter.SEV_ICON.get(sev, '')
                comment += (f"<details>\n<summary>{icon} <b>{sev}</b> "
                            f"({len(items)})</summary>\n\n")
                comment += "| CVE | Package | Version | Fix | Remediation |\n"
                comment += "|-----|---------|---------|-----|-------------|\n"
                for f in items:
                    fix = ', '.join(f.get('fix_versions', [])[:2]) or 'None'
                    note = ReportFormatter._remediation_note(f)
                    comment += (f"| {f['id']} | `{f['package']}` | "
                                f"{f['package_version']} | {fix} | {note} |\n")
                comment += "\n</details>\n\n"

        # ── Checkov findings (collapsible, grouped by severity) ──
        if checkov_findings:
            comment += "### IaC and Secrets (checkov)\n\n"
            grouped_ck: Dict[str, List[Dict]] = {}
            for f in checkov_findings:
                grouped_ck.setdefault(f.get('severity', 'Unknown'), []).append(f)

            for sev in ('Critical', 'High', 'Medium', 'Low'):
                items = grouped_ck.get(sev, [])
                if not items:
                    continue
                icon = ReportFormatter.SEV_ICON.get(sev, '')
                comment += (f"<details>\n<summary>{icon} <b>{sev}</b> "
                            f"({len(items)})</summary>\n\n")
                comment += "| Check | Type | File | Remediation |\n"
                comment += "|-------|------|------|-------------|\n"
                for f in items:
                    note = ReportFormatter._checkov_remediation(f)
                    comment += (f"| {f['id']} | {f['type']} | "
                                f"`{f.get('file', '')}` | {note} |\n")
                comment += "\n</details>\n\n"

        comment += "---\n"
        comment += ("_Auto-generated by security-report-agent. "
                    "Fix PRs (if created) require human review before merging._\n")
        return comment

    @staticmethod
    def format_unified_fix_pr_body(applied_per_file: Dict[str, List[Dict]]) -> str:
        """Format the body of the unified fix PR with accurate per-file breakdown."""
        total = sum(len(v) for v in applied_per_file.values())

        body = "## Automated Security Fixes\n\n"
        body += (f"This PR upgrades **{total} vulnerable dependencies** across "
                 f"**{len(applied_per_file)} file(s)** to their nearest patched "
                 f"versions as reported by grype.\n\n")

        for dep_file, findings in applied_per_file.items():
            body += f"### `{dep_file}`\n\n"
            body += "| Severity | CVE | Package | Vulnerable | Patched |\n"
            body += "|----------|-----|---------|------------|--------|\n"
            for f in findings:
                icon = ReportFormatter.SEV_ICON.get(f['severity'], '')
                fix = f['fix_versions'][0] if f.get('fix_versions') else '?'
                body += (f"| {icon} {f['severity']} | {f['id']} | "
                         f"`{f['package']}` | {f['package_version']} | {fix} |\n")
            body += "\n"

        body += "### Review Checklist\n\n"
        body += "Before merging, please verify:\n\n"
        body += "- [ ] Dependency version bumps are compatible with your codebase\n"
        body += "- [ ] CI/CD pipeline passes (unit tests, integration tests)\n"
        body += "- [ ] No breaking changes in the upgraded package changelogs\n"
        body += "- [ ] No new vulnerabilities introduced by the upgrades\n\n"
        body += "### Guardrails Verified\n\n"
        body += "- Only dependency manifest files were modified\n"
        body += "- All version bumps target the nearest patched release from grype advisory data\n"
        body += "- No application source code was changed\n"
        body += "- This PR will **not** be auto-merged\n\n"
        body += "---\n"
        body += "_Auto-generated by security-report-agent (human-in-the-loop enabled)_\n"
        return body


# ═════════════════════════════════════════════════════════════════════════════
#  Agent Core
# ═════════════════════════════════════════════════════════════════════════════

class SecurityReportAgent:
    """Main agent: orchestrates monitoring, scanning, reporting, and auto-fixing"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.org = config['monitoring']['org']
        self.repos = config['monitoring']['repos']

        token = os.environ.get(config['github']['token_env'])
        if not token:
            print(f"{C.RED}✗ {config['github']['token_env']} not set{C.RESET}")
            sys.exit(1)

        self.client = AgentGitHubClient(
            github_url=config['github']['url'],
            token=token,
            verify_ssl=config['github'].get('verify_ssl', False),
        )

        state_dir = os.path.join(config['reporting']['output_dir'], '.agent-state')
        self.state = AgentState(os.path.join(state_dir, 'state.json'))
        self.dry_run = config['guardrails'].get('dry_run', False)

    # ── Banner ──────────────────────────────────────────────────────────────

    def banner(self):
        print(f"""
{C.CYAN}{C.BOLD}╔══════════════════════════════════════════════════════════════╗
║         Security Report Agent — Autonomous Scanner          ║
║    bd-scan (grype) + prisma-scan (checkov) + Auto-Fix       ║
║    Human-in-the-loop: fix PRs require manual approval       ║
╚══════════════════════════════════════════════════════════════╝{C.RESET}
""")

    # ── Pre-flight ──────────────────────────────────────────────────────────

    def preflight(self) -> bool:
        """Validate prerequisites"""
        print(f"{C.BOLD}Pre-flight Checks{C.RESET}")
        print("─" * 50)
        ok = True

        # Token
        token_env = self.config['github']['token_env']
        if os.environ.get(token_env):
            print(f"{C.GREEN}✓ {token_env} is set{C.RESET}")
        else:
            print(f"{C.RED}✗ {token_env} not set{C.RESET}")
            ok = False

        # Git
        if shutil.which('git'):
            print(f"{C.GREEN}✓ git available{C.RESET}")
        else:
            print(f"{C.RED}✗ git not found{C.RESET}")
            ok = False

        # Grype
        if GrypeScanner and GrypeScanner.is_available():
            print(f"{C.GREEN}✓ grype (bd-scan) available{C.RESET}")
        else:
            print(f"{C.YELLOW}⚠ grype not available — dependency scanning disabled{C.RESET}")

        # Checkov
        if CheckovScanner and CheckovScanner.is_available():
            print(f"{C.GREEN}✓ checkov (prisma-scan) available{C.RESET}")
        else:
            print(f"{C.YELLOW}⚠ checkov not available — IaC/secrets scanning disabled{C.RESET}")

        # Repos
        if self.repos:
            print(f"{C.GREEN}✓ Monitoring {len(self.repos)} repo(s): "
                  f"{', '.join(self.repos)}{C.RESET}")
        else:
            print(f"{C.RED}✗ No repos configured{C.RESET}")
            ok = False

        # Config summary
        sched = self.config['monitoring']['schedule_minutes']
        auto_fix = self.config['auto_fix']['enabled']
        print(f"\n{C.DIM}Schedule: every {sched} min | "
              f"Auto-fix: {'ON' if auto_fix else 'OFF'} | "
              f"Dry-run: {'ON' if self.dry_run else 'OFF'}{C.RESET}")
        print()
        return ok

    # ── Main loop ───────────────────────────────────────────────────────────

    def run(self, once: bool = False):
        """Start the agent: run cycles on the configured schedule"""
        self.banner()

        if not self.preflight():
            print(f"{C.RED}{C.BOLD}✗ Pre-flight failed. Fix errors above.{C.RESET}")
            sys.exit(1)

        sched_min = self.config['monitoring']['schedule_minutes']

        while True:
            self.run_cycle()

            if once:
                print(f"\n{C.GREEN}{C.BOLD}✓ Single cycle complete.{C.RESET}\n")
                break

            next_run = datetime.now() + timedelta(minutes=sched_min)
            print(f"\n{C.DIM}Next scan at {next_run.strftime('%H:%M:%S')} "
                  f"(in {sched_min} min). Ctrl+C to stop.{C.RESET}\n")
            try:
                time.sleep(sched_min * 60)
            except KeyboardInterrupt:
                print(f"\n{C.YELLOW}{C.BOLD}Agent stopped by user.{C.RESET}\n")
                break

    # ── Single cycle ────────────────────────────────────────────────────────

    def run_cycle(self):
        """Execute one complete monitoring + scanning cycle across all repos"""
        cycle_start = datetime.now()
        print(f"\n{C.BOLD}{'═' * 60}{C.RESET}")
        print(f"{C.BOLD}Scan Cycle — "
              f"{cycle_start.strftime('%Y-%m-%d %H:%M:%S')}{C.RESET}")
        print(f"{'═' * 60}")

        total_findings = 0
        total_fix_prs = 0

        for repo in self.repos:
            try:
                findings, fix_prs = self._scan_repo(repo)
                total_findings += findings
                total_fix_prs += fix_prs
            except Exception as e:
                print(f"{C.RED}✗ Error scanning {repo}: {e}{C.RESET}")

        elapsed = (datetime.now() - cycle_start).total_seconds()
        print(f"\n{C.BOLD}Cycle Summary{C.RESET}")
        print("─" * 50)
        print(f"  Repos scanned:   {len(self.repos)}")
        print(f"  Total findings:  {total_findings}")
        print(f"  Fix PRs created: {total_fix_prs}")
        print(f"  Duration:        {elapsed:.1f}s")

    # ── Repo scan ───────────────────────────────────────────────────────────

    def _scan_repo(self, repo: str) -> Tuple[int, int]:
        """Scan a single repo: PR monitoring + full repo scan"""
        print(f"\n{C.CYAN}{C.BOLD}Repository: {self.org}/{repo}{C.RESET}")
        print("─" * 40)

        total_findings = 0
        total_fix_prs = 0

        # ── Step 1: Monitor PRs ──
        prs_to_scan = self._get_prs_to_scan(repo)
        print(f"  📋 {len(prs_to_scan)} PR(s) to scan")

        for pr in prs_to_scan:
            pr_number = pr['number']
            head_sha = pr.get('head', {}).get('sha', '')
            head_ref = pr.get('head', {}).get('ref', '')

            if self.state.is_pr_scanned(repo, pr_number, head_sha):
                continue

            print(f"\n  🔍 PR #{pr_number}: {pr.get('title', '')[:60]}")
            print(f"     Branch: {head_ref} | SHA: {head_sha[:8]}")

            try:
                findings, fix_count = self._scan_pr(repo, pr)
                total_findings += findings
                total_fix_prs += fix_count
                self.state.mark_pr_scanned(repo, pr_number, head_sha, findings)
            except Exception as e:
                print(f"     {C.RED}✗ Scan failed: {e}{C.RESET}")

        # ── Step 2: Full repo scan (via run_workflow.py) ──
        print(f"\n  📊 Running full repository scan...")
        try:
            full_findings, grype_findings = self._run_full_scan(repo)
            total_findings += full_findings
            self.state.set_last_full_scan(repo)
            
            # ── Step 3: Auto-fix default branch ──
            if self.config['auto_fix']['enabled'] and grype_findings:
                fix_prs = self._auto_fix_repo(repo, grype_findings)
                total_fix_prs += fix_prs
                
        except Exception as e:
            print(f"  {C.RED}✗ Full scan / Auto-fix failed: {e}{C.RESET}")

        return total_findings, total_fix_prs

    def _get_prs_to_scan(self, repo: str) -> List[Dict]:
        """Fetch PRs that match monitoring criteria"""
        # Fetch PRs based on the config. Since we want only open PRs, we can use state='open'
        try:
            prs = self.client.list_prs(self.org, repo, state='open', per_page=50)
        except Exception as e:
            print(f"  {C.RED}✗ Failed to fetch PRs: {e}{C.RESET}")
            return []

        pr_states = self.config['monitoring']['pr_states']

        result = []
        for pr in prs:
            state = pr.get('state', '')

            if state == 'open' and 'open' in pr_states:
                result.append(pr)
        return result

    # ── PR scan ─────────────────────────────────────────────────────────────

    def _scan_pr(self, repo: str, pr: Dict) -> Tuple[int, int]:
        """Clone a PR branch, run scans, post comment, attempt auto-fix"""
        pr_number = pr['number']
        head_ref = pr.get('head', {}).get('ref', '')
        scan_start = time.time()

        grype_findings: List[Dict] = []
        checkov_findings: List[Dict] = []
        clone_dir = None

        try:
            clone_dir = self.client.clone_repo(self.org, repo, branch=head_ref)
            print(f"     ✓ Cloned branch: {head_ref}")

            if (GrypeScanner and GrypeScanner.is_available()
                    and self.config['scanning']['tools'].get('grype')):
                grype_findings = GrypeScanner.scan(clone_dir)
                print(f"     grype: {len(grype_findings)} findings")

            if (CheckovScanner and CheckovScanner.is_available()
                    and self.config['scanning']['tools'].get('checkov')):
                checkov_findings = CheckovScanner.scan(clone_dir)
                print(f"     checkov: {len(checkov_findings)} findings")
        finally:
            if clone_dir and os.path.isdir(clone_dir):
                shutil.rmtree(clone_dir, ignore_errors=True)

        scan_duration = time.time() - scan_start
        total_findings = len(grype_findings) + len(checkov_findings)

        # ── Post PR comment ──
        fix_prs_created = 0
        if (self.config['reporting'].get('post_pr_comments')
                and total_findings > 0):
            comment = ReportFormatter.format_pr_comment(
                repo, pr_number, grype_findings, checkov_findings, scan_duration)
            if not self.dry_run:
                try:
                    self.client.add_pr_comment(self.org, repo, pr_number, comment)
                    print(f"     ✓ Posted scan results to PR #{pr_number}")
                except Exception as e:
                    print(f"     {C.YELLOW}⚠ Could not post comment: {e}{C.RESET}")
            else:
                print(f"     {C.DIM}[DRY RUN] Would post comment to "
                      f"PR #{pr_number}{C.RESET}")

        # Note: Auto-fix is now performed once per repo on the default branch,
        # instead of creating duplicate fix PRs for every monitored PR.

        # ── Save PR scan JSON ──
        self._save_pr_report(repo, pr_number, grype_findings,
                             checkov_findings, scan_duration)

        return total_findings, fix_prs_created

    # ── Auto-fix Repo (Single PR per repo) ──────────────────────────────────

    def _auto_fix_repo(self, repo: str, grype_findings: List[Dict]) -> int:
        """Create a single fix PR for the default branch containing all dependency fixes"""
        if self.dry_run:
            print(f"  {C.DIM}[DRY RUN] Would attempt auto-fix on default branch{C.RESET}")
            return 0

        default_branch = self.client.get_default_branch(self.org, repo)
        
        fixable = AutoFixEngine.get_fixable_findings(
            grype_findings,
            self.config['auto_fix']['severity_threshold'],
            self.config['auto_fix']['supported_ecosystems'],
        )
        if not fixable:
            return 0

        print(f"  🔧 {len(fixable)} auto-fixable finding(s) on {default_branch}")

        # Group by dependency file
        by_file: Dict[str, List[Dict]] = {}
        for f in fixable:
            dep_file = AutoFixEngine.get_dep_file_for_ecosystem(
                f.get('package_type', ''))
            if dep_file:
                by_file.setdefault(dep_file, []).append(f)

        never_modify = self.config['guardrails'].get('never_modify', [])
        
        # Filter out never_modify files
        valid_files = {}
        for dep_file, findings in by_file.items():
            if any(dep_file.endswith(p.replace('*', '')) for p in never_modify):
                continue
            valid_files[dep_file] = findings
            
        if not valid_files:
            return 0
            
        # Check if we've already created a PR for these exact findings
        finding_key = "repo_fix:" + ",".join(f['id'] for findings in valid_files.values() for f in findings[:2])
        # We use a dummy PR number '0' to track repo-level fixes
        if self.state.is_fix_pr_created(repo, 0, finding_key):
            return 0

        try:
            fix_pr_num = self._create_single_fix_pr(repo, default_branch, valid_files)
            if fix_pr_num:
                self.state.mark_fix_pr_created(repo, 0, finding_key, fix_pr_num)
                print(f"  ✓ Created unified fix PR #{fix_pr_num} for {len(valid_files)} files")
                return 1
        except Exception as e:
            print(f"  {C.YELLOW}⚠ Unified Fix PR failed: {e}{C.RESET}")

        return 0

    def _create_single_fix_pr(self, repo: str, base_branch: str,
                              files_to_fix: Dict[str, List[Dict]]) -> Optional[int]:
        """Create a single branch with all dependency fixes and open one PR"""
        # Get base SHA
        ref_data = self.client.get_ref(self.org, repo, base_branch)
        base_sha = ref_data['object']['sha']

        # Create fix branch
        ts = datetime.now().strftime('%Y%m%d-%H%M%S')
        prefix = self.config['auto_fix']['branch_prefix']
        fix_branch = f"{prefix}all-deps-{ts}"
        self.client.create_branch(self.org, repo, fix_branch, base_sha)

        # Track which findings were actually applied per file
        applied_per_file: Dict[str, List[Dict]] = {}

        # Apply fixes to each file sequentially on the new branch
        for dep_file, findings in files_to_fix.items():
            try:
                file_data = self.client.get_file_content(
                    self.org, repo, dep_file, ref=fix_branch)
                content = base64.b64decode(file_data['content']).decode('utf-8')
                file_sha = file_data['sha']

                updated = content
                applied_for_file = []

                for f in findings:
                    if not f.get('fix_versions'):
                        continue
                    result = AutoFixEngine.apply_fix(
                        updated, f.get('package_type', ''),
                        f['package'], f['fix_versions'][0])
                    if result:
                        updated = result
                        applied_for_file.append(f)

                if applied_for_file and updated != content:
                    cve_ids = ', '.join(f['id'] for f in applied_for_file[:3])
                    extra = f' +{len(applied_for_file) - 3} more' if len(applied_for_file) > 3 else ''
                    msg = f"security({dep_file}): fix {len(applied_for_file)} CVEs ({cve_ids}{extra})"
                    self.client.update_file(self.org, repo, dep_file, updated,
                                            msg, file_sha, fix_branch)
                    applied_per_file[dep_file] = applied_for_file
            except Exception as e:
                print(f"     {C.YELLOW}⚠ Skipping {dep_file}: {e}{C.RESET}")

        if not applied_per_file:
            return None

        total_fixes = sum(len(v) for v in applied_per_file.values())
        title = f"security: fix {total_fixes} dependency vulnerabilities"
        body = ReportFormatter.format_unified_fix_pr_body(applied_per_file)

        pr_data = self.client.create_pr(
            self.org, repo, title, body,
            head=fix_branch, base_branch=base_branch)
        return pr_data.get('number')

    # ── Full repo scan ──────────────────────────────────────────────────────

    def _run_full_scan(self, repo: str) -> Tuple[int, List[Dict]]:
        """Delegate full repo scan to run_workflow.py"""
        workflow_script = os.path.join(SKILL_SCRIPTS_DIR, 'run_workflow.py')
        if not os.path.isfile(workflow_script):
            print(f"  {C.YELLOW}⚠ run_workflow.py not found, "
                  f"skipping full scan{C.RESET}")
            return 0, []

        output_dir = self.config['reporting']['output_dir']
        skill_dir = os.path.join(TOOLKIT_DIR, 'skills', 'review-code-report')

        cmd = [
            sys.executable, workflow_script,
            '--org', self.org,
            '--repo', repo,
            '--github-url', self.config['github']['url'],
            '--output-dir', output_dir,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=600, cwd=skill_dir)
        if result.returncode != 0:
            stderr_safe = result.stderr[:300] if result.stderr else ''
            print(f"  {C.YELLOW}⚠ Full scan exited with code "
                  f"{result.returncode}: {stderr_safe}{C.RESET}")

        # Parse generated JSON report
        date_str = datetime.now().strftime('%Y-%m-%d')
        json_path = os.path.join(output_dir, self.org, repo, date_str,
                                 'security-code-report.json')
        if os.path.isfile(json_path):
            with open(json_path) as f:
                data = json.load(f)
            grype_findings = data.get('grype_findings', [])
            grype_n = len(grype_findings)
            checkov_n = len(data.get('checkov_findings', []))
            sec = data.get('security_issues', {})
            print(f"  ✓ Full scan: {sec.get('critical', 0)}C "
                  f"{sec.get('high', 0)}H {sec.get('medium', 0)}M "
                  f"{sec.get('low', 0)}L | grype: {grype_n} | "
                  f"checkov: {checkov_n}")
            return (grype_n + checkov_n), grype_findings
        return 0, []

    # ── Save PR report ──────────────────────────────────────────────────────

    def _save_pr_report(self, repo: str, pr_number: int,
                        grype_findings: List[Dict],
                        checkov_findings: List[Dict],
                        scan_duration: float):
        """Save individual PR scan results as JSON"""
        output_dir = self.config['reporting']['output_dir']
        date_str = datetime.now().strftime('%Y-%m-%d')
        pr_dir = os.path.join(output_dir, self.org, repo, date_str, 'pr-scans')
        os.makedirs(pr_dir, exist_ok=True)

        report = {
            'agent': 'security-report-agent',
            'repo': f"{self.org}/{repo}",
            'pr_number': pr_number,
            'scanned_at': datetime.now().isoformat(),
            'scan_duration_seconds': round(scan_duration, 1),
            'grype_findings': grype_findings,
            'checkov_findings': checkov_findings,
            'summary': {
                'total': len(grype_findings) + len(checkov_findings),
                'grype': len(grype_findings),
                'checkov': len(checkov_findings),
                'by_severity': dict(Counter(
                    f.get('severity', 'Unknown')
                    for f in grype_findings + checkov_findings)),
            },
        }

        path = os.path.join(pr_dir, f'pr-{pr_number}-scan.json')
        with open(path, 'w') as f:
            json.dump(report, f, indent=2, default=str)


# ═════════════════════════════════════════════════════════════════════════════
#  CLI
# ═════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description='Security Report Agent — Autonomous security scanner',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
{C.BOLD}Examples:{C.RESET}
  # Continuous mode (runs on schedule)
  python3 run_agent.py --config config.yaml

  # Single scan cycle
  python3 run_agent.py --config config.yaml --once

  # Dry run — scan and report but don't create fix PRs
  python3 run_agent.py --config config.yaml --once --dry-run

  # Override org/repos via CLI
  python3 run_agent.py --config config.yaml --org DCM --repos repo1,repo2 --once
        """)

    parser.add_argument('--config', '-c', default='config.yaml',
                        help='Path to agent config file (default: config.yaml)')
    parser.add_argument('--once', action='store_true',
                        help='Run a single scan cycle and exit')
    parser.add_argument('--dry-run', action='store_true',
                        help='Scan and report only — no PRs or comments')
    parser.add_argument('--org', help='Override org from config')
    parser.add_argument('--repo', help='Single repo override')
    parser.add_argument('--repos', help='Comma-separated repos override')

    args = parser.parse_args()

    # Resolve config path (check agent dir if relative)
    config_path = args.config
    if not os.path.isabs(config_path):
        agent_cfg = os.path.join(AGENT_DIR, config_path)
        if os.path.isfile(agent_cfg):
            config_path = agent_cfg

    config = load_config(config_path)

    # CLI overrides
    if args.org:
        config['monitoring']['org'] = args.org
    if args.repo:
        config['monitoring']['repos'] = [args.repo]
    elif args.repos:
        config['monitoring']['repos'] = [r.strip() for r in args.repos.split(',')]
    if args.dry_run:
        config['guardrails']['dry_run'] = True

    agent = SecurityReportAgent(config)
    agent.run(once=args.once)


if __name__ == '__main__':
    main()

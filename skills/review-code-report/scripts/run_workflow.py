#!/usr/bin/env python3
"""
Review Code Report — Executable Workflow Runner

One-shot orchestrator that:
1. Checks and auto-installs missing tools (grype, checkov)
2. Validates GITHUB_TOKEN
3. Clones repository, runs grype (bd-scan) + checkov (prisma-scan)
4. Fetches GitHub API data (files, PRs, commits, contributors)
5. Performs deep code analysis (security patterns, dependency parsing, quality scoring)
6. Generates comprehensive reports with accurate findings

Usage:
    python3 run_workflow.py --org DCM --repo connectivity-reporting-service

This replaces running install-scan-tools + review-scan workflows separately.
"""

import argparse
import json
import os
import subprocess
import shutil
import sys
import time


SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


# ─── ANSI colors ────────────────────────────────────────────────────────────
class C:
    BOLD = '\033[1m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    CYAN = '\033[96m'
    DIM = '\033[2m'
    RESET = '\033[0m'


def banner():
    print(f"""
{C.CYAN}{C.BOLD}╔══════════════════════════════════════════════════════════════╗
║           Review Code Report — Workflow Runner               ║
║    Integrated: bd-scan (grype) + prisma-scan (checkov)       ║
╚══════════════════════════════════════════════════════════════╝{C.RESET}
""")


# ─── Phase 1: Pre-flight checks ─────────────────────────────────────────────

def check_python():
    """Verify Python and pip are available"""
    v = sys.version_info
    if v.major < 3 or (v.major == 3 and v.minor < 7):
        print(f"{C.RED}✗ Python 3.7+ required (found {v.major}.{v.minor}){C.RESET}")
        return False
    print(f"{C.GREEN}✓ Python {v.major}.{v.minor}.{v.micro}{C.RESET}")
    return True


def check_git():
    """Verify git is available"""
    if shutil.which('git'):
        print(f"{C.GREEN}✓ git available{C.RESET}")
        return True
    print(f"{C.RED}✗ git not found — required for cloning repositories{C.RESET}")
    return False


def check_token():
    """Verify GITHUB_TOKEN is set"""
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        print(f"{C.GREEN}✓ GITHUB_TOKEN is set ({len(token)} chars){C.RESET}")
        return True
    print(f"{C.RED}✗ GITHUB_TOKEN not set{C.RESET}")
    print(f"  {C.DIM}export GITHUB_TOKEN=your_github_personal_access_token{C.RESET}")
    return False


def check_python_deps():
    """Verify required Python packages are installed"""
    missing = []
    for pkg in ['requests', 'urllib3']:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if not missing:
        print(f"{C.GREEN}✓ Python dependencies OK (requests, urllib3){C.RESET}")
        return True

    print(f"{C.YELLOW}⚠ Missing Python packages: {', '.join(missing)}{C.RESET}")
    return False


def install_python_deps():
    """Install Python dependencies from requirements.txt"""
    req_file = os.path.join(SCRIPT_DIR, 'requirements.txt')
    if not os.path.isfile(req_file):
        print(f"{C.RED}✗ requirements.txt not found at {req_file}{C.RESET}")
        return False

    print(f"{C.CYAN}→ Installing Python dependencies...{C.RESET}")
    result = subprocess.run(
        [sys.executable, '-m', 'pip', 'install', '-q', '-r', req_file],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print(f"{C.GREEN}✓ Python dependencies installed{C.RESET}")
        return True
    print(f"{C.RED}✗ pip install failed: {result.stderr[:300]}{C.RESET}")
    return False


def check_grype():
    """Check if grype is installed"""
    if shutil.which('grype'):
        try:
            r = subprocess.run(['grype', 'version'], capture_output=True, text=True, timeout=10)
            ver = r.stdout.strip().split('\n')[0] if r.stdout else 'unknown'
            print(f"{C.GREEN}✓ grype (bd-scan) — {ver}{C.RESET}")
            return True
        except Exception:
            pass
    print(f"{C.YELLOW}⚠ grype not installed{C.RESET}")
    return False


def install_grype():
    """Auto-install grype"""
    print(f"{C.CYAN}→ Installing grype (bd-scan dependency scanner)...{C.RESET}")
    try:
        result = subprocess.run(
            ['bash', '-c', 'curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin'],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0 and shutil.which('grype'):
            print(f"{C.GREEN}✓ grype installed successfully{C.RESET}")
            return True
        # Try alternate location
        result2 = subprocess.run(
            ['bash', '-c', 'curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b $HOME/.local/bin'],
            capture_output=True, text=True, timeout=120
        )
        local_bin = os.path.expanduser('~/.local/bin')
        if result2.returncode == 0 and os.path.isfile(os.path.join(local_bin, 'grype')):
            os.environ['PATH'] = f"{local_bin}:{os.environ['PATH']}"
            print(f"{C.GREEN}✓ grype installed to {local_bin}{C.RESET}")
            return True
    except subprocess.TimeoutExpired:
        pass
    print(f"{C.YELLOW}⚠ Could not auto-install grype. Install manually:{C.RESET}")
    print(f"  {C.DIM}curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin{C.RESET}")
    return False


def check_checkov():
    """Check if checkov is installed"""
    if shutil.which('checkov'):
        try:
            r = subprocess.run(['checkov', '--version'], capture_output=True, text=True, timeout=15)
            ver = r.stdout.strip() or r.stderr.strip() or 'unknown'
            print(f"{C.GREEN}✓ checkov (prisma-scan) — {ver}{C.RESET}")
            return True
        except Exception:
            pass
    print(f"{C.YELLOW}⚠ checkov not installed{C.RESET}")
    return False


def install_checkov():
    """Auto-install checkov"""
    print(f"{C.CYAN}→ Installing checkov (prisma-scan IaC/secrets scanner)...{C.RESET}")
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'pip', 'install', '-q', 'checkov'],
            capture_output=True, text=True, timeout=180
        )
        if result.returncode == 0 and shutil.which('checkov'):
            print(f"{C.GREEN}✓ checkov installed successfully{C.RESET}")
            return True
    except subprocess.TimeoutExpired:
        pass
    print(f"{C.YELLOW}⚠ Could not auto-install checkov. Install manually:{C.RESET}")
    print(f"  {C.DIM}pip install checkov{C.RESET}")
    return False


def preflight(auto_install: bool = True) -> dict:
    """Run all pre-flight checks; returns status dict"""
    print(f"{C.BOLD}Phase 1: Pre-flight Checks{C.RESET}")
    print("─" * 50)

    status = {
        'python': check_python(),
        'git': check_git(),
        'token': check_token(),
    }

    # Python deps
    if not check_python_deps():
        if auto_install:
            status['python_deps'] = install_python_deps()
        else:
            status['python_deps'] = False
    else:
        status['python_deps'] = True

    # grype
    if not check_grype():
        if auto_install:
            status['grype'] = install_grype()
        else:
            status['grype'] = False
    else:
        status['grype'] = True

    # checkov
    if not check_checkov():
        if auto_install:
            status['checkov'] = install_checkov()
        else:
            status['checkov'] = False
    else:
        status['checkov'] = True

    print()
    return status


# ─── Phase 2: Run the review ────────────────────────────────────────────────

def run_review(org: str, repos: list, github_url: str, token: str = None,
               no_verify_ssl: bool = True, clone: bool = True,
               scan_path: str = None, no_prs: bool = False,
               output_dir: str = 'code-review-report') -> int:
    """Execute run_review.py with full scanning enabled"""
    print(f"{C.BOLD}Phase 2: Running Code Review + Security Scans{C.RESET}")
    print("─" * 50)

    script = os.path.join(SCRIPT_DIR, 'run_review.py')
    if not os.path.isfile(script):
        print(f"{C.RED}✗ run_review.py not found at {script}{C.RESET}")
        return 1

    cmd = [sys.executable, script, '--org', org, '--github-url', github_url, '--output-dir', output_dir]

    if len(repos) == 1:
        cmd += ['--repo', repos[0]]
    else:
        cmd += ['--repos', ','.join(repos)]

    if no_verify_ssl:
        cmd.append('--no-verify-ssl')

    if scan_path:
        cmd += ['--scan-path', scan_path]
    elif clone:
        cmd.append('--clone')

    if no_prs:
        cmd.append('--no-prs')

    if token:
        cmd += ['--token', token]

    print(f"{C.DIM}$ {' '.join(cmd)}{C.RESET}\n")

    start = time.time()
    result = subprocess.run(cmd, cwd=SKILL_DIR)
    elapsed = time.time() - start

    print(f"\n{C.DIM}Completed in {elapsed:.1f}s{C.RESET}")
    return result.returncode


# ─── Phase 3: Report summary ────────────────────────────────────────────────

def show_report_summary(org: str, repos: list, output_dir: str):
    """Show final report paths and key findings"""
    from datetime import datetime as _dt
    date_str = _dt.now().strftime('%Y-%m-%d')

    print(f"\n{C.BOLD}Phase 3: Report Summary{C.RESET}")
    print("─" * 50)

    summary_path = os.path.join(output_dir, f'{org}-summary-report.md')
    if os.path.isfile(summary_path):
        print(f"{C.GREEN}✓ Summary report:{C.RESET}  {summary_path}")
    else:
        print(f"{C.YELLOW}⚠ Summary report not found{C.RESET}")

    org_dir = os.path.join(output_dir, org)
    for repo in repos:
        # New path: {output_dir}/{org}/{repo}/{date}/security-code-report.{md,json}
        repo_date_dir = os.path.join(org_dir, repo, date_str)
        md = os.path.join(repo_date_dir, 'security-code-report.md')
        js = os.path.join(repo_date_dir, 'security-code-report.json')
        if os.path.isfile(md):
            size = os.path.getsize(md)
            print(f"{C.GREEN}✓ {repo}:{C.RESET}")
            print(f"    Markdown: {md} ({size:,} bytes)")
            if os.path.isfile(js):
                # Parse JSON to show key metrics
                try:
                    with open(js) as f:
                        data = json.load(f)
                    sec = data.get('security_issues', {})
                    cq = data.get('code_quality', {})
                    grype_count = len(data.get('grype_findings', []))
                    checkov_count = len(data.get('checkov_findings', []))
                    print(f"    Security: {sec.get('critical', 0)} Critical, {sec.get('high', 0)} High, {sec.get('medium', 0)} Medium, {sec.get('low', 0)} Low")
                    print(f"    Quality:  {cq.get('grade', '?')} ({cq.get('score', 0)}/100)")
                    print(f"    grype:    {grype_count} dependency vulnerabilities")
                    print(f"    checkov:  {checkov_count} IaC/secrets findings")
                    print(f"    JSON:     {js}")
                except Exception:
                    print(f"    JSON:     {js}")
        else:
            print(f"{C.YELLOW}⚠ {repo}: report not found{C.RESET}")

    print(f"\n{C.CYAN}{C.BOLD}To view full report:{C.RESET}")
    print(f"  cat {summary_path}")
    if repos:
        repo_date_dir = os.path.join(org_dir, repos[0], date_str)
        print(f"  cat {os.path.join(repo_date_dir, 'security-code-report.md')}")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description='Review Code Report — One-shot workflow runner (installs tools + runs full scan)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
{C.BOLD}Examples:{C.RESET}
  # Full workflow: install tools + clone + scan + report
  python3 run_workflow.py --org DCM --repo connectivity-reporting-service

  # Multiple repos
  python3 run_workflow.py --org DCM --repos repo1,repo2,repo3

  # Scan already-cloned local repo
  python3 run_workflow.py --org DCM --repo my-repo --scan-path /path/to/repo

  # Skip auto-install (tools must already be present)
  python3 run_workflow.py --org DCM --repo my-repo --no-auto-install

  # Custom GitHub URL and output dir
  python3 run_workflow.py --org DCM --repo my-repo --github-url https://github.example.com --output-dir my-reports
        """
    )

    parser.add_argument('--org', required=True, help='GitHub organization name')
    parser.add_argument('--repo', help='Single repository to review')
    parser.add_argument('--repos', help='Comma-separated list of repositories')
    parser.add_argument('--github-url', default='https://eos2git.cec.lab.emc.com',
                        help='GitHub Enterprise base URL (default: eos2git.cec.lab.emc.com)')
    parser.add_argument('--output-dir', '-o', default='code-review-report',
                        help='Output directory for reports (default: code-review-report)')
    parser.add_argument('--token', help='GitHub personal access token (or set GITHUB_TOKEN)')
    parser.add_argument('--scan-path', help='Path to already-cloned local repository')
    parser.add_argument('--no-prs', action='store_true', help='Skip pull request reviews')
    parser.add_argument('--no-auto-install', action='store_true',
                        help='Skip auto-installation of missing tools')
    parser.add_argument('--verify-ssl', action='store_true',
                        help='Enable SSL verification (disabled by default for GHE)')
    parser.add_argument('--preflight-only', action='store_true',
                        help='Run pre-flight checks only, do not start review')

    args = parser.parse_args()

    # Determine repos
    if args.repo:
        repos = [args.repo]
    elif args.repos:
        repos = [r.strip() for r in args.repos.split(',')]
    else:
        print(f"{C.RED}Error: Must specify --repo or --repos{C.RESET}")
        parser.print_help()
        sys.exit(1)

    banner()

    # ── Phase 1 ──
    status = preflight(auto_install=not args.no_auto_install)

    # Hard requirements
    if not status['python'] or not status['git'] or not status['python_deps']:
        print(f"{C.RED}{C.BOLD}✗ Cannot proceed — fix the errors above{C.RESET}")
        sys.exit(1)

    if not status['token'] and not args.token:
        print(f"{C.RED}{C.BOLD}✗ Cannot proceed — GITHUB_TOKEN is required{C.RESET}")
        print(f"  export GITHUB_TOKEN=your_token  OR  pass --token <token>")
        sys.exit(1)

    # Soft requirements (grype/checkov)
    scan_tools_ok = status.get('grype', False) and status.get('checkov', False)
    if not scan_tools_ok:
        print(f"{C.YELLOW}⚠ Some scan tools missing — review will run with available tools{C.RESET}")

    if args.preflight_only:
        print(f"\n{C.GREEN}{C.BOLD}Pre-flight complete. All checks passed.{C.RESET}")
        sys.exit(0)

    # ── Phase 2 ──
    print()
    clone = not args.scan_path  # clone by default unless scan_path given
    rc = run_review(
        org=args.org,
        repos=repos,
        github_url=args.github_url,
        token=args.token,
        no_verify_ssl=not args.verify_ssl,
        clone=clone,
        scan_path=args.scan_path,
        no_prs=args.no_prs,
        output_dir=args.output_dir
    )

    if rc != 0:
        print(f"\n{C.RED}{C.BOLD}✗ Review failed (exit code {rc}){C.RESET}")
        sys.exit(rc)

    # ── Phase 3 ──
    show_report_summary(args.org, repos, args.output_dir)

    print(f"\n{C.GREEN}{C.BOLD}✓ Workflow complete{C.RESET}\n")


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
Stale Branch & PR Auditor — Repository Hygiene Tool
====================================================
Scans GitHub Enterprise repositories for ALL open pull requests and ALL
branches. Classifies each item by age severity, presents a clean summary
table, and interactively asks the user what to keep or remove.

Supports:
  - Single repo scan (--repo ORG/REPO)
  - Org-wide scan   (--org ORG  or  --org ORG --all-repos)
  - Multi-repo scan (--org ORG --repos r1,r2,r3)
  - Dry-run / report-only mode (--dry-run)
  - Configurable stale threshold (--stale-days, default 180)
  - JSON report export (--report-json PATH)

GitHub Enterprise URL: https://eos2git.cec.lab.emc.com  (override with --url)
Authentication: GITHUB_TOKEN environment variable (PAT)
"""

import argparse
import json
import logging
import os
import sys
import requests
import urllib3
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

log = logging.getLogger("stale-auditor")

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ═══════════════════════════════════════════════════════════════════════
#  Constants & Helpers
# ═══════════════════════════════════════════════════════════════════════

AGE_BUCKETS = [
    (365 * 2, "2+ years",   "CRITICAL"),
    (365,     "1–2 years",  "HIGH"),
    (180,     "6–12 months","MEDIUM"),
    (90,      "3–6 months", "LOW"),
    (30,      "1–3 months", "RECENT"),
    (0,       "<1 month",   "FRESH"),
]

SEVERITY_ICONS = {
    "CRITICAL": "\U0001f534",   # red circle
    "HIGH":     "\U0001f7e0",   # orange circle
    "MEDIUM":   "\U0001f7e1",   # yellow circle
    "LOW":      "\U0001f535",   # blue circle
    "RECENT":   "\U0001f7e2",   # green circle
    "FRESH":    "\u2705",       # checkmark
}


def age_days(iso_date: str) -> int:
    """Return the number of days elapsed since *iso_date* (ISO-8601)."""
    dt = datetime.strptime(iso_date, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    return (datetime.now(timezone.utc) - dt).days


def classify_age(days: int) -> Tuple[str, str]:
    """Return (bucket_label, severity) for a given age in days."""
    for threshold, label, severity in AGE_BUCKETS:
        if days >= threshold:
            return label, severity
    return "<1 month", "FRESH"


def human_age(days: int) -> str:
    """Pretty-print an age in days as 'X years, Y months, Z days'."""
    years, rem = divmod(days, 365)
    months, d = divmod(rem, 30)
    parts = []
    if years:
        parts.append(f"{years}y")
    if months:
        parts.append(f"{months}m")
    parts.append(f"{d}d")
    return " ".join(parts)


def truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "\u2026"


def table_row(*cols: str, widths: List[int]) -> str:
    """Format a fixed-width table row."""
    cells = []
    for col, w in zip(cols, widths):
        cells.append(truncate(str(col), w).ljust(w))
    return "  " + " | ".join(cells)


def table_sep(widths: List[int]) -> str:
    return "  " + "-+-".join("-" * w for w in widths)


def confirm(prompt: str) -> str:
    """Read a single-char answer from stdin (safe for piped input)."""
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return "n"


# ═══════════════════════════════════════════════════════════════════════
#  GitHub Enterprise API Client  (pagination-aware)
# ═══════════════════════════════════════════════════════════════════════

MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds
RATE_LIMIT_THRESHOLD = 50  # pause when remaining calls drop below this


class GHEClient:
    """Thin wrapper around GHE v3 REST API with automatic pagination,
    rate-limit awareness, and retry-with-backoff."""

    def __init__(self, token: str, base_url: str, verify_ssl: bool = False):
        self.api = f"{base_url.rstrip('/')}/api/v3"
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
        })
        self.s.verify = verify_ssl

    # ── preflight ────────────────────────────────────────────────────

    def validate_token(self) -> bool:
        """Verify the token is valid and print rate-limit info."""
        try:
            resp = self.s.get(f"{self.api}/rate_limit")
            if resp.status_code == 401:
                print("  [!] GITHUB_TOKEN is invalid or expired.")
                return False
            resp.raise_for_status()
            data = resp.json()
            core = data.get("resources", {}).get("core", {})
            remaining = core.get("remaining", "?")
            limit = core.get("limit", "?")
            print(f"  [+] Token validated. API rate limit: {remaining}/{limit} remaining.")
            return True
        except Exception as e:
            print(f"  [!] Token validation failed: {e}")
            return False

    # ── generic helpers ──────────────────────────────────────────────

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        """Execute an HTTP request with retry and rate-limit awareness."""
        import time
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = self.s.request(method, url, **kwargs)
                self._check_rate_limit(resp)
                if resp.status_code >= 500 and attempt < MAX_RETRIES:
                    wait = BACKOFF_BASE ** attempt
                    log.warning("Server error %s, retrying in %ds...", resp.status_code, wait)
                    time.sleep(wait)
                    continue
                return resp
            except requests.exceptions.ConnectionError:
                if attempt < MAX_RETRIES:
                    wait = BACKOFF_BASE ** attempt
                    log.warning("Connection error, retrying in %ds...", wait)
                    time.sleep(wait)
                else:
                    raise
        return resp  # type: ignore[possibly-undefined]

    @staticmethod
    def _check_rate_limit(resp: requests.Response):
        """Pause if we are close to exhausting the API rate limit."""
        import time
        remaining = resp.headers.get("X-RateLimit-Remaining")
        if remaining is not None and int(remaining) < RATE_LIMIT_THRESHOLD:
            reset_ts = int(resp.headers.get("X-RateLimit-Reset", "0"))
            wait = max(reset_ts - int(time.time()), 1)
            print(f"  [!] Rate limit low ({remaining} remaining). Pausing {wait}s...")
            time.sleep(wait)

    def _paginate(self, url: str, params: Optional[Dict] = None) -> List[Dict]:
        """Follow 'next' links until exhausted."""
        params = params or {}
        params.setdefault("per_page", "100")
        out: List[Dict] = []
        while url:
            resp = self._request("GET", url, params=params)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                out.extend(data)
            else:
                out.append(data)
            url = None
            params = {}
            link = resp.headers.get("Link", "")
            for part in link.split(","):
                if 'rel="next"' in part:
                    url = part.split("<")[1].split(">")[0]
        return out

    # ── org / repo ───────────────────────────────────────────────────

    def list_org_repos(self, org: str) -> List[Dict]:
        """Return non-archived repos (full objects) for *org*."""
        repos = self._paginate(f"{self.api}/orgs/{org}/repos")
        return [r for r in repos if not r.get("archived")]

    def get_repo_info(self, owner: str, repo: str) -> Dict:
        resp = self._request("GET", f"{self.api}/repos/{owner}/{repo}")
        resp.raise_for_status()
        return resp.json()

    def has_push_access(self, owner: str, repo: str) -> bool:
        """Check if the authenticated user has push (write) access to the repository."""
        try:
            info = self.get_repo_info(owner, repo)
            permissions = info.get("permissions", {})
            return permissions.get("push", False)
        except Exception:
            return False

    def list_dcm_active_repos(self) -> List[str]:
        """Fetch active repos from DCM repo-manifest.json."""
        try:
            url = f"{self.api}/repos/DCM/dcm-workspace/contents/specs/architecture/repo-manifest.json"
            resp = self._request("GET", url)
            resp.raise_for_status()
            content_data = resp.json()
            if content_data.get("encoding") == "base64":
                import base64
                raw_bytes = base64.b64decode(content_data["content"])
                manifest = json.loads(raw_bytes.decode("utf-8"))
                repos = []
                # Active repositories are listed under the 'repos' list key (exactly 101 repos)
                for r in manifest.get("repos", []):
                    name = r.get("name")
                    if name:
                        repos.append(name)
                return sorted(list(set(repos)))
        except Exception as e:
            log.warning("Failed to fetch DCM repo-manifest.json: %s", e)
        return []

    # ── PRs ──────────────────────────────────────────────────────────

    def get_open_prs(self, owner: str, repo: str) -> List[Dict]:
        return self._paginate(
            f"{self.api}/repos/{owner}/{repo}/pulls",
            {"state": "open"},
        )

    def close_pr(self, owner: str, repo: str, number: int) -> bool:
        r = self._request(
            "PATCH",
            f"{self.api}/repos/{owner}/{repo}/pulls/{number}",
            json={"state": "closed"},
        )
        return r.ok

    # ── branches ─────────────────────────────────────────────────────

    def get_branches(self, owner: str, repo: str) -> List[Dict]:
        return self._paginate(f"{self.api}/repos/{owner}/{repo}/branches")

    def get_commit(self, owner: str, repo: str, sha: str) -> Dict:
        r = self._request("GET", f"{self.api}/repos/{owner}/{repo}/commits/{sha}")
        r.raise_for_status()
        return r.json()

    def delete_branch(self, owner: str, repo: str, branch: str) -> bool:
        r = self._request(
            "DELETE",
            f"{self.api}/repos/{owner}/{repo}/git/refs/heads/{branch}",
        )
        return r.ok


# ═══════════════════════════════════════════════════════════════════════
#  Audit Engine
# ═══════════════════════════════════════════════════════════════════════

class AuditEngine:
    """Scans a single repository and returns structured findings."""

    def __init__(self, client: GHEClient, owner: str, repo: str,
                 stale_days: int = 180):
        self.client = client
        self.owner = owner
        self.repo = repo
        self.stale_days = stale_days

    # ── PR audit ─────────────────────────────────────────────────────

    def audit_prs(self) -> List[Dict]:
        """Return enriched list of ALL open PRs with age metadata."""
        prs = self.client.get_open_prs(self.owner, self.repo)
        results = []
        for pr in prs:
            created_days = age_days(pr["created_at"])
            activity_days = age_days(pr["updated_at"])
            bucket, severity = classify_age(created_days)
            results.append({
                "number":        pr["number"],
                "title":         pr["title"],
                "author":        pr["user"]["login"],
                "branch":        pr["head"]["ref"],
                "created_at":    pr["created_at"],
                "updated_at":    pr["updated_at"],
                "age_days":      created_days,
                "age_human":     human_age(created_days),
                "activity_days": activity_days,
                "activity_human": human_age(activity_days),
                "bucket":        bucket,
                "severity":      severity,
                "is_stale":      created_days >= self.stale_days,
                "url":           pr.get("html_url", ""),
            })
        # sort oldest first
        results.sort(key=lambda x: -x["age_days"])
        return results

    # ── branch audit ─────────────────────────────────────────────────

    def audit_branches(self, open_prs: Optional[List[Dict]] = None) -> List[Dict]:
        """Return enriched list of ALL non-default branches with age.
        
        If open_prs is provided, checks if the branch has an open pull request.
        """
        info = self.client.get_repo_info(self.owner, self.repo)
        default_branch = info.get("default_branch", "main")

        # Map head refs to PR numbers if open_prs is provided
        pr_map = {}
        if open_prs:
            for pr in open_prs:
                # Store the PR number associated with the branch
                pr_map[pr["branch"]] = pr["number"]

        branches = self.client.get_branches(self.owner, self.repo)
        results = []
        for b in branches:
            name = b["name"]
            if name == default_branch:
                continue

            sha = b["commit"]["sha"]
            try:
                commit = self.client.get_commit(self.owner, self.repo, sha)
                date_str = commit["commit"]["committer"]["date"]
                author = commit["commit"]["author"]["name"]
                message = commit["commit"]["message"].split("\n")[0]
            except Exception:
                date_str = datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )
                author = "unknown"
                message = ""

            days = age_days(date_str)
            bucket, severity = classify_age(days)
            results.append({
                "name":          name,
                "author":        author,
                "last_commit":   date_str,
                "commit_msg":    message,
                "age_days":      days,
                "age_human":     human_age(days),
                "bucket":        bucket,
                "severity":      severity,
                "is_stale":      days >= self.stale_days,
                "associated_pr": pr_map.get(name),
            })

        results.sort(key=lambda x: -x["age_days"])
        return results


# ═══════════════════════════════════════════════════════════════════════
#  Presentation Layer
# ═══════════════════════════════════════════════════════════════════════

PR_WIDTHS  = [5, 40, 14, 12, 10, 8]
PR_HEADERS = ["PR#", "Title", "Author", "Age", "Severity", "Stale?"]

BR_WIDTHS  = [36, 18, 12, 10, 8, 36]
BR_HEADERS = ["Branch", "Author", "Age", "Severity", "Stale?", "Last Commit"]


def print_banner(repo: str):
    print()
    print("=" * 80)
    print(f"  REPOSITORY AUDIT: {repo}")
    print("=" * 80)


def print_pr_table(prs: List[Dict]):
    print()
    print("  OPEN PULL REQUESTS")
    print(table_row(*PR_HEADERS, widths=PR_WIDTHS))
    print(table_sep(PR_WIDTHS))
    for p in prs:
        icon = SEVERITY_ICONS.get(p["severity"], "")
        stale = "YES" if p["is_stale"] else "no"
        print(table_row(
            f"#{p['number']}", p["title"], f"@{p['author']}",
            p["age_human"], f"{icon} {p['severity']}", stale,
            widths=PR_WIDTHS,
        ))


def print_branch_table(branches: List[Dict]):
    print()
    print("  BRANCHES")
    print(table_row(*BR_HEADERS, widths=BR_WIDTHS))
    print(table_sep(BR_WIDTHS))
    for b in branches:
        icon = SEVERITY_ICONS.get(b["severity"], "")
        stale = "YES" if b["is_stale"] else "no"
        print(table_row(
            b["name"], b["author"], b["age_human"],
            f"{icon} {b['severity']}", stale, b["commit_msg"],
            widths=BR_WIDTHS,
        ))


def print_summary(repo: str, prs: List[Dict], branches: List[Dict],
                   stale_days: int):
    stale_prs = [p for p in prs if p["is_stale"]]
    stale_br  = [b for b in branches if b["is_stale"]]
    print()
    print("-" * 80)
    print(f"  SUMMARY for {repo}")
    print(f"    Open PRs:      {len(prs):>4}  (stale >{stale_days}d: {len(stale_prs)})")
    print(f"    Branches:      {len(branches):>4}  (stale >{stale_days}d: {len(stale_br)})")

    # severity breakdown
    for label in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "RECENT", "FRESH"):
        pr_cnt = sum(1 for p in prs if p["severity"] == label)
        br_cnt = sum(1 for b in branches if b["severity"] == label)
        if pr_cnt or br_cnt:
            icon = SEVERITY_ICONS.get(label, "")
            print(f"    {icon} {label:<10}  PRs: {pr_cnt:>3}  |  Branches: {br_cnt:>3}")
    print("-" * 80)


# ═══════════════════════════════════════════════════════════════════════
#  Interactive Action Loop  (human-in-the-loop)
# ═══════════════════════════════════════════════════════════════════════

def interactive_pr_actions(client: GHEClient, owner: str, repo: str,
                           prs: List[Dict], dry_run: bool):
    """Walk through PRs and ask user what to do."""
    stale_prs = [p for p in prs if p["is_stale"]]
    fresh_prs = [p for p in prs if not p["is_stale"]]

    if not prs:
        return

    # Notify about stale PRs
    if stale_prs:
        print(f"\n  \U0001f6a8 {len(stale_prs)} STALE PR(s) detected (open longer than threshold):")
        for p in stale_prs:
            print(f"     {SEVERITY_ICONS[p['severity']]} PR #{p['number']} "
                  f"by @{p['author']} — {p['age_human']} old — {p['title']}")

    if fresh_prs:
        print(f"\n  \u2139\ufe0f  {len(fresh_prs)} recent PR(s) (within threshold) also listed above.")

    if dry_run:
        print("\n  [DRY RUN] Skipping interactive prompts.")
        return

    # Batch prompt first
    print()
    ans = confirm("  Review PRs one-by-one for close/keep decisions? [y/N]: ")
    if ans not in ("y", "yes"):
        print("  Skipping PR actions.")
        return

    for p in prs:
        icon = SEVERITY_ICONS.get(p["severity"], "")
        stale_tag = " ** STALE **" if p["is_stale"] else ""
        print(f"\n  {icon} PR #{p['number']}: {p['title']}{stale_tag}")
        activity_note = f"  |  Last activity: {p['activity_human']} ago" if p.get("activity_human") else ""
        print(f"     Author: @{p['author']}  |  Age: {p['age_human']}  |  Branch: {p['branch']}{activity_note}")

        choice = confirm(
            "     Action? [k]eep / [c]lose / [b]oth (close PR + delete branch) / [s]kip: "
        )
        if choice in ("c", "close"):
            if client.close_pr(owner, repo, p["number"]):
                print(f"     \u2713 Closed PR #{p['number']}")
            else:
                print(f"     \u2717 Failed to close PR #{p['number']}")
        elif choice in ("b", "both"):
            if client.close_pr(owner, repo, p["number"]):
                print(f"     \u2713 Closed PR #{p['number']}")
                if client.delete_branch(owner, repo, p["branch"]):
                    print(f"     \u2713 Deleted branch '{p['branch']}'")
                else:
                    print(f"     \u2717 Failed to delete branch '{p['branch']}'")
            else:
                print(f"     \u2717 Failed to close PR #{p['number']}")
        else:
            print(f"     \u2022 Keeping PR #{p['number']} open.")


def interactive_branch_actions(client: GHEClient, owner: str, repo: str,
                                branches: List[Dict], dry_run: bool):
    """Walk through branches and ask user what to do."""
    stale_br = [b for b in branches if b["is_stale"]]
    fresh_br = [b for b in branches if not b["is_stale"]]

    if not branches:
        return

    if stale_br:
        print(f"\n  \U0001f6a8 {len(stale_br)} STALE branch(es) detected:")
        for b in stale_br:
            pr_warn = f" (HAS OPEN PR #{b['associated_pr']})" if b.get("associated_pr") else ""
            print(f"     {SEVERITY_ICONS[b['severity']]} {b['name']} "
                  f"by {b['author']} — {b['age_human']} old{pr_warn}")

    if fresh_br:
        print(f"\n  \u2139\ufe0f  {len(fresh_br)} recent branch(es) (within threshold) also listed above.")

    if dry_run:
        print("\n  [DRY RUN] Skipping interactive prompts.")
        return

    print()
    ans = confirm("  Review branches one-by-one for delete/keep decisions? [y/N]: ")
    if ans not in ("y", "yes"):
        print("  Skipping branch actions.")
        return

    for b in branches:
        icon = SEVERITY_ICONS.get(b["severity"], "")
        stale_tag = " ** STALE **" if b["is_stale"] else ""
        print(f"\n  {icon} Branch: {b['name']}{stale_tag}")
        print(f"     Author: {b['author']}  |  Age: {b['age_human']}  "
              f"|  Commit: {truncate(b['commit_msg'], 50)}")
        
        if b.get("associated_pr"):
            print(f"     \u26a0\ufe0f  WARNING: This branch has an active open PR #{b['associated_pr']}!")

        choice = confirm("     Action? [d]elete / [k]eep / [s]kip: ")
        if choice in ("d", "delete"):
            if b.get("associated_pr"):
                warn_ans = confirm(f"     Branch has active PR #{b['associated_pr']}. Are you sure you want to delete? [y/N]: ")
                if warn_ans not in ("y", "yes"):
                    print("     \u2022 Keeping branch.")
                    continue
            if client.delete_branch(owner, repo, b["name"]):
                print(f"     \u2713 Deleted branch '{b['name']}'")
            else:
                print(f"     \u2717 Failed to delete branch '{b['name']}'")
        else:
            print(f"     \u2022 Keeping branch '{b['name']}'.")


# ═══════════════════════════════════════════════════════════════════════
#  Main Entry Point
# ═══════════════════════════════════════════════════════════════════════

def scan_single_repo(client: GHEClient, owner: str, repo: str,
                     stale_days: int, dry_run: bool,
                     only_stale: bool = False) -> Dict:
    """Audit one repository. Returns structured report dict."""
    print_banner(f"{owner}/{repo}")

    # 1. Preflight Write Access Check
    has_write = client.has_push_access(owner, repo)
    if has_write:
        print("  [+] WRITE access verified. Interactive actions will be available.")
    else:
        print("  [!] READ-ONLY access. You do not have push/write access to this repository.")
        print("      No interactive close/delete actions will be prompted for this repository.")

    engine = AuditEngine(client, owner, repo, stale_days)

    print("\n  Scanning open pull requests...")
    prs = engine.audit_prs()
    display_prs = [p for p in prs if p["is_stale"]] if only_stale else prs
    print(f"  Found {len(prs)} open PR(s)." +
          (f" (showing {len(display_prs)} stale)" if only_stale else ""))
    if display_prs:
        print_pr_table(display_prs)

    print("\n  Scanning branches...")
    branches = engine.audit_branches(open_prs=prs)
    display_br = [b for b in branches if b["is_stale"]] if only_stale else branches
    print(f"  Found {len(branches)} branch(es) (excluding default)." +
          (f" (showing {len(display_br)} stale)" if only_stale else ""))
    if display_br:
        print_branch_table(display_br)

    print_summary(f"{owner}/{repo}", prs, branches, stale_days)

    # Interactive actions — operate on displayed set only if we have write access and are not dry-running
    effective_dry_run = dry_run or not has_write
    if not has_write and not dry_run:
        print("\n  [!] Skipping interactive prompts because you lack write (push) access to this repo.")

    interactive_pr_actions(client, owner, repo, display_prs, effective_dry_run)
    interactive_branch_actions(client, owner, repo, display_br, effective_dry_run)

    return {
        "repo": f"{owner}/{repo}",
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "stale_threshold_days": stale_days,
        "prs": prs,
        "branches": branches,
        "has_write_access": has_write,
    }


def resolve_targets(client: GHEClient, args, owner: str) -> List[str]:
    """Resolve which repositories to scan based on CLI arguments."""
    targets: List[str] = []

    # If the user specified DCM as the organization, fetch active repos from repo-manifest.json
    manifest_repos: Optional[List[str]] = None
    if owner.upper() == "DCM":
        print("\n  [+] Loading actively used repositories from DCM repo-manifest.json...")
        manifest_repos = client.list_dcm_active_repos()
        if manifest_repos:
            print(f"      Loaded {len(manifest_repos)} active repositories.")
        else:
            print("      [!] Unable to load manifest. Falling back to all organization repositories.")

    if args.repos:
        targets = [r.strip() for r in args.repos.split(",") if r.strip()]
    elif args.all_repos:
        if manifest_repos:
            targets = manifest_repos
            print(f"  Using {len(targets)} active repositories from manifest.")
        else:
            print(f"\n  Listing all repos in '{owner}'...")
            repos = client.list_org_repos(owner)
            targets = [r["name"] for r in repos]
            print(f"  Found {len(targets)} non-archived repo(s).")
    else:
        if manifest_repos:
            names = manifest_repos
        else:
            print(f"\n  Listing repos in '{owner}'...")
            repos = client.list_org_repos(owner)
            if not repos:
                print(f"  [!] No repos found in '{owner}'.")
                sys.exit(1)
            names = [r["name"] for r in repos]

        print(f"  Found {len(names)} repo(s):\n")
        for i, n in enumerate(names, 1):
            print(f"    {i:>3}) {n}")
        sel = input(
            "\n  Enter repo number(s) to scan (comma-sep, or 'all'): "
        ).strip()
        if sel.lower() == "all":
            targets = names
        else:
            for s in sel.split(","):
                try:
                    idx = int(s.strip()) - 1
                    if 0 <= idx < len(names):
                        targets.append(names[idx])
                except ValueError:
                    pass

    return targets


def print_org_summary(owner: str, all_reports: List[Dict]):
    """Print aggregate org-level summary for multi-repo scans."""
    total_prs = sum(len(r["prs"]) for r in all_reports)
    total_br  = sum(len(r["branches"]) for r in all_reports)
    stale_prs = sum(
        sum(1 for p in r["prs"] if p["is_stale"]) for r in all_reports
    )
    stale_br = sum(
        sum(1 for b in r["branches"] if b["is_stale"])
        for r in all_reports
    )
    sep = "=" * 80
    print(f"\n{sep}")
    print(f"  ORG-LEVEL SUMMARY: {owner}")
    print(f"  Repos scanned:    {len(all_reports)}")
    print(f"  Total open PRs:   {total_prs}  (stale: {stale_prs})")
    print(f"  Total branches:   {total_br}  (stale: {stale_br})")
    print(sep)


def main():
    parser = argparse.ArgumentParser(
        description="Stale Branch & PR Auditor — Repository Hygiene Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
  python run.py --repo DCM/connectivity-reporting-service
  python run.py --org DCM --all-repos --dry-run
  python run.py --org DCM --repos svc-a,svc-b --stale-days 90
  python run.py --org DCM --report-json audit.json
  python run.py --repo DCM/my-service --only-stale
""",
    )
    parser.add_argument("--org", help="GitHub Enterprise organization")
    parser.add_argument("--repo",
                        help="Single repo (ORG/REPO or just REPO if --org set)")
    parser.add_argument("--repos",
                        help="Comma-separated list of repo names (requires --org)")
    parser.add_argument("--all-repos", action="store_true",
                        help="Scan ALL non-archived repos in the org")
    parser.add_argument("--stale-days", type=int, default=180,
                        help="Days after which a PR/branch is flagged stale "
                             "(default: 180)")
    parser.add_argument("--only-stale", action="store_true",
                        help="Show only items exceeding the stale threshold")
    parser.add_argument("--dry-run", action="store_true",
                        help="Report only — skip interactive prompts")
    parser.add_argument("--report-json",
                        help="Export full audit report to a JSON file")
    parser.add_argument("--url", default="https://eos2git.cec.lab.emc.com",
                        help="GitHub Enterprise base URL")

    args = parser.parse_args()

    # ── Logging ──
    logging.basicConfig(
        level=logging.WARNING,
        format="  [%(levelname)s] %(message)s",
    )

    # ── Auth ──
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("\n  [!] GITHUB_TOKEN is not set. Export it before running.")
        sys.exit(1)

    client = GHEClient(token, args.url)

    # ── Preflight: validate token ──
    if not client.validate_token():
        sys.exit(1)

    # ── Resolve org ──
    owner = args.org
    targets: List[str] = []

    if args.repo:
        if "/" in args.repo:
            owner, repo_name = args.repo.split("/", 1)
            targets = [repo_name]
        else:
            targets = [args.repo]

    if not owner:
        owner = input("  Enter GHE Organization (e.g. DCM): ").strip()
        if not owner:
            print("  [!] Organization is required.")
            sys.exit(1)

    # ── Resolve repos ──
    if not targets:
        targets = resolve_targets(client, args, owner)

    if not targets:
        print("  [!] No repos selected.")
        sys.exit(1)

    # ── Banner ──
    mode_parts = []
    if args.dry_run:
        mode_parts.append("DRY RUN")
    else:
        mode_parts.append("INTERACTIVE")
    if args.only_stale:
        mode_parts.append("STALE-ONLY")
    mode = " | ".join(mode_parts)
    sep = "=" * 80
    print(f"\n{sep}")
    print("  Stale Branch & PR Auditor")
    print(f"  Org:       {owner}")
    print(f"  Repos:     {', '.join(targets)}")
    print(f"  Threshold: {args.stale_days} days")
    print(f"  Mode:      {mode}")
    print(sep)

    # ── Scan ──
    all_reports: List[Dict] = []
    errors = 0
    for repo_name in targets:
        try:
            report = scan_single_repo(
                client, owner, repo_name, args.stale_days,
                args.dry_run, args.only_stale,
            )
            all_reports.append(report)
        except Exception as e:
            errors += 1
            print(f"\n  [!] Error scanning {owner}/{repo_name}: {e}")

    # ── Org-level summary ──
    if len(targets) > 1:
        print_org_summary(owner, all_reports)

    # ── Export JSON ──
    if args.report_json:
        with open(args.report_json, "w") as f:
            json.dump(all_reports, f, indent=2, default=str)
        print(f"\n  [+] Report saved to {args.report_json}")

    print("\n  [+] Audit complete.\n")
    sys.exit(1 if errors > 0 else 0)


if __name__ == "__main__":
    main()

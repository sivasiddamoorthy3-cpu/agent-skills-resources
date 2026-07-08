#!/usr/bin/env python3
"""
DCM Capability Updates Summary Script

Monitors the DCM workspace repository for changes since the last run,
tracks new PRs, branches, and merges, analyzes Markdown file changes,
and sends a detailed summary to a Teams webhook.
"""

import os
import sys
import json
import argparse
import requests
import urllib3
import time
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional
from pathlib import Path
import re
import shutil

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class Config:
    """Configuration management from environment variables."""
    
    def __init__(self, env_file: Optional[str] = None):
        """Load configuration from environment variables and optional .env file."""
        # Load from .env file if provided
        if env_file and Path(env_file).exists():
            self.load_env_file(env_file)
        
        self.github_token = os.getenv('GITHUB_TOKEN')
        if not self.github_token:
            raise ValueError("GITHUB_TOKEN environment variable is required")
        
        self.teams_webhook_url = os.getenv('TEAMS_WEBHOOK_URL')
        if not self.teams_webhook_url:
            raise ValueError("TEAMS_WEBHOOK_URL environment variable is required")
        
        self.github_api_base = os.getenv('GITHUB_API_BASE', 'https://eos2git.cec.lab.emc.com')
        self.github_repo = os.getenv('GITHUB_REPO', 'DCM/dcm-workspace')
        self.state_file_path = os.getenv('STATE_FILE_PATH', './config/state.json')
        self.timezone = os.getenv('TIMEZONE', 'UTC')
        self.verify_ssl = os.getenv('VERIFY_SSL', 'true').lower() == 'true'
        self.first_run_window_days = int(os.getenv('FIRST_RUN_WINDOW_DAYS', '7'))
        self.max_prs = int(os.getenv('MAX_PRS', '100'))
        self.max_branches = int(os.getenv('MAX_BRANCHES', '50'))
        self.max_commits = int(os.getenv('MAX_COMMITS', '200'))
        self.max_markdown_files = int(os.getenv('MAX_MARKDOWN_FILES', '50'))
        self.api_retry_attempts = int(os.getenv('API_RETRY_ATTEMPTS', '3'))
        self.api_retry_delay = int(os.getenv('API_RETRY_DELAY', '2'))
        self.display_limit_prs = int(os.getenv('DISPLAY_LIMIT_PRS', '50'))
        self.display_limit_branches = int(os.getenv('DISPLAY_LIMIT_BRANCHES', '50'))
        self.display_limit_markdown = int(os.getenv('DISPLAY_LIMIT_MARKDOWN', '100'))
        
        # Disable SSL warnings if verification is disabled
        if not self.verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    def load_env_file(self, env_file: str):
        """Load environment variables from a .env file."""
        with open(env_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key.strip()] = value.strip()


class StateManager:
    """Manages state persistence between runs."""
    
    def __init__(self, state_file_path: str):
        self.state_file_path = state_file_path
        self.state = self.load_state()
    
    def load_state(self) -> Dict[str, Any]:
        """Load state from file or initialize new state."""
        if Path(self.state_file_path).exists():
            try:
                with open(self.state_file_path, 'r') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Warning: Could not load state file: {e}. Initializing new state.")
                return self.initialize_state()
        else:
            return self.initialize_state()
    
    def initialize_state(self) -> Dict[str, Any]:
        """Initialize new state with default values."""
        return {
            'last_run': None,
            'last_run_timestamp': None,
            'tracked_prs': {},
            'tracked_branches': {},
            'tracked_commits': {}
        }
    
    def save_state(self):
        """Save current state to file with backup."""
        Path(self.state_file_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Create backup if state file exists
        if Path(self.state_file_path).exists():
            backup_path = f"{self.state_file_path}.backup"
            try:
                shutil.copy2(self.state_file_path, backup_path)
                logger.debug(f"Created state file backup: {backup_path}")
            except Exception as e:
                logger.warning(f"Failed to create state file backup: {e}")
        
        with open(self.state_file_path, 'w') as f:
            json.dump(self.state, f, indent=2, default=str)
        logger.debug(f"State saved to {self.state_file_path}")
    
    def update_last_run(self, timestamp: str):
        """Update the last run timestamp."""
        self.state['last_run'] = timestamp
        self.state['last_run_timestamp'] = datetime.now(timezone.utc).isoformat()
        self.save_state()
    
    def get_since_timestamp(self) -> Optional[str]:
        """Get the timestamp to query changes since."""
        return self.state.get('last_run')


class GitHubClient:
    """GitHub Enterprise API client."""
    
    def __init__(self, config: Config):
        self.config = config
        self.api_base = config.github_api_base
        self.token = config.github_token
        self.repo = config.github_repo
        self.headers = {
            'Authorization': f'token {self.token}',
            'Accept': 'application/vnd.github.v3+json'
        }
    
    def make_request(self, endpoint: str, params: Optional[Dict] = None) -> Dict:
        """Make a request to the GitHub API with retry logic."""
        url = f"{self.api_base}/api/v3/{endpoint}"
        
        for attempt in range(self.config.api_retry_attempts):
            try:
                response = requests.get(url, headers=self.headers, params=params, verify=self.config.verify_ssl)
                response.raise_for_status()
                return response.json()
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 403 and 'rate limit' in str(e.response.content).lower():
                    if attempt < self.config.api_retry_attempts - 1:
                        wait_time = self.config.api_retry_delay * (attempt + 1)
                        logger.warning(f"Rate limit hit. Waiting {wait_time}s before retry {attempt + 1}/{self.config.api_retry_attempts}")
                        time.sleep(wait_time)
                        continue
                raise
            except requests.exceptions.RequestException as e:
                if attempt < self.config.api_retry_attempts - 1:
                    wait_time = self.config.api_retry_delay * (attempt + 1)
                    logger.warning(f"Request failed: {e}. Retrying in {wait_time}s (attempt {attempt + 1}/{self.config.api_retry_attempts})")
                    time.sleep(wait_time)
                    continue
                raise
        
        raise Exception(f"Failed after {self.config.api_retry_attempts} attempts")
    
    def get_pull_requests(self, state: str = 'all', since: Optional[str] = None) -> List[Dict]:
        """Get pull requests with optional filtering and limits."""
        params = {'state': state, 'per_page': 100}
        # Note: GitHub API doesn't support 'since' parameter for PRs, we'll filter client-side
        
        all_prs = []
        page = 1
        while True:
            params['page'] = page
            prs = self.make_request(f'repos/{self.repo}/pulls', params)
            if not prs:
                break
            all_prs.extend(prs)
            page += 1
            # Stop if we've reached the max limit
            if len(all_prs) >= self.config.max_prs:
                logger.info(f"Reached max PRs limit ({self.config.max_prs})")
                all_prs = all_prs[:self.config.max_prs]
                break
        
        # Filter by timestamp if provided
        if since:
            all_prs = [pr for pr in all_prs if pr['updated_at'] >= since or pr['created_at'] >= since]
        
        return all_prs
    
    def get_branches(self) -> List[Dict]:
        """Get all branches with limits."""
        all_branches = []
        page = 1
        while True:
            branches = self.make_request(f'repos/{self.repo}/branches', {'page': page, 'per_page': 100})
            if not branches:
                break
            all_branches.extend(branches)
            page += 1
            # Stop if we've reached the max limit
            if len(all_branches) >= self.config.max_branches:
                logger.info(f"Reached max branches limit ({self.config.max_branches})")
                all_branches = all_branches[:self.config.max_branches]
                break
        
        return all_branches
    
    def get_commits(self, since: Optional[str] = None) -> List[Dict]:
        """Get commits since a timestamp with limits."""
        params = {'per_page': 100}
        if since:
            params['since'] = since
        
        all_commits = []
        page = 1
        while True:
            params['page'] = page
            commits = self.make_request(f'repos/{self.repo}/commits', params)
            if not commits:
                break
            all_commits.extend(commits)
            page += 1
            # Stop if we've reached the max limit
            if len(all_commits) >= self.config.max_commits:
                logger.info(f"Reached max commits limit ({self.config.max_commits})")
                all_commits = all_commits[:self.config.max_commits]
                break
        
        return all_commits
    
    def get_file_content(self, path: str, ref: str = 'main') -> str:
        """Get the content of a file."""
        data = self.make_request(f'repos/{self.repo}/contents/{path}', {'ref': ref})
        if data.get('encoding') == 'base64':
            import base64
            return base64.b64decode(data['content']).decode('utf-8')
        return data.get('content', '')


class MarkdownAnalyzer:
    """Analyzes Markdown files to understand changes."""
    
    @staticmethod
    def analyze_markdown(content: str) -> Dict[str, Any]:
        """Analyze Markdown content and extract key information."""
        analysis = {
            'title': '',
            'headings': [],
            'sections': {},
            'code_blocks': [],
            'tables': [],
            'lists': []
        }
        
        lines = content.split('\n')
        current_section = 'Introduction'
        
        for line in lines:
            # Extract headings
            if line.startswith('#'):
                heading = line.lstrip('#').strip()
                level = len(line) - len(line.lstrip('#'))
                analysis['headings'].append({'level': level, 'text': heading})
                
                if level == 1 and not analysis['title']:
                    analysis['title'] = heading
                else:
                    current_section = heading
                    analysis['sections'][current_section] = []
            
            # Extract code blocks
            elif line.startswith('```'):
                analysis['code_blocks'].append(line)
            
            # Extract tables
            elif '|' in line:
                analysis['tables'].append(line)
            
            # Extract list items
            elif line.strip().startswith(('- ', '* ', '+ ')) or re.match(r'^\d+\.', line):
                analysis['lists'].append(line.strip())
            
            # Add content to current section
            elif current_section and line.strip():
                if current_section not in analysis['sections']:
                    analysis['sections'][current_section] = []
                analysis['sections'][current_section].append(line.strip())
        
        return analysis
    
    @staticmethod
    def compare_markdown(old_content: str, new_content: str) -> Dict[str, Any]:
        """Compare two Markdown contents and identify changes."""
        old_analysis = MarkdownAnalyzer.analyze_markdown(old_content) if old_content else {}
        new_analysis = MarkdownAnalyzer.analyze_markdown(new_content) if new_content else {}
        
        changes = {
            'title_changed': old_analysis.get('title') != new_analysis.get('title'),
            'new_headings': [],
            'removed_headings': [],
            'new_sections': [],
            'modified_sections': [],
            'summary': ''
        }
        
        # Compare headings
        old_headings = {h['text'] for h in old_analysis.get('headings', [])}
        new_headings = {h['text'] for h in new_analysis.get('headings', [])}
        
        changes['new_headings'] = list(new_headings - old_headings)
        changes['removed_headings'] = list(old_headings - new_headings)
        
        # Compare sections
        old_sections = set(old_analysis.get('sections', {}).keys())
        new_sections = set(new_analysis.get('sections', {}).keys())
        
        changes['new_sections'] = list(new_sections - old_sections)
        
        for section in old_sections & new_sections:
            old_text = '\n'.join(old_analysis['sections'][section])
            new_text = '\n'.join(new_analysis['sections'][section])
            if old_text != new_text:
                changes['modified_sections'].append(section)
        
        # Generate human-readable summary
        summary_parts = []
        
        if changes['title_changed']:
            summary_parts.append(f"Title changed from '{old_analysis.get('title', 'N/A')}' to '{new_analysis.get('title', 'N/A')}'")
        
        if changes['new_headings']:
            summary_parts.append(f"Added {len(changes['new_headings'])} new heading(s): {', '.join(changes['new_headings'][:3])}")
        
        if changes['removed_headings']:
            summary_parts.append(f"Removed {len(changes['removed_headings'])} heading(s): {', '.join(changes['removed_headings'][:3])}")
        
        if changes['new_sections']:
            summary_parts.append(f"Added {len(changes['new_sections'])} new section(s): {', '.join(changes['new_sections'][:3])}")
        
        if changes['modified_sections']:
            summary_parts.append(f"Modified {len(changes['modified_sections'])} section(s): {', '.join(changes['modified_sections'][:3])}")
        
        changes['summary'] = '; '.join(summary_parts) if summary_parts else 'No significant changes detected'
        
        return changes


class ChangeTracker:
    """Tracks and categorizes changes in the repository."""
    
    def __init__(self, github_client: GitHubClient, state_manager: StateManager):
        self.github = github_client
        self.state = state_manager
        self.changes = {
            'new_prs': [],
            'merged_prs': [],
            'updated_prs': [],
            'new_branches': [],
            'markdown_changes': []
        }
    
    def track_changes(self, since: Optional[str] = None):
        """Track all changes since the given timestamp."""
        if not since:
            print("No previous run found. Tracking all activity...")
            since = "1970-01-01T00:00:00Z"
        
        print(f"Tracking changes since {since}...")
        
        # Track PRs
        self._track_pull_requests(since)
        
        # Track branches
        self._track_branches(since)
        
        # Track commits and Markdown changes
        self._track_commits_and_markdown(since)
    
    def _track_pull_requests(self, since: str):
        """Track pull request changes."""
        logger.info("Tracking pull requests...")
        all_prs = self.github.get_pull_requests(state='all', since=since)
        logger.info(f"Fetched {len(all_prs)} pull requests")
        
        tracked_prs = self.state.state.get('tracked_prs', {})
        
        for pr in all_prs:
            pr_id = str(pr['number'])
            pr_updated = pr['updated_at']
            
            # Check if PR is new
            if pr_id not in tracked_prs:
                if pr['state'] == 'open':
                    self.changes['new_prs'].append({
                        'number': pr['number'],
                        'title': pr['title'],
                        'author': pr['user']['login'],
                        'created_at': pr['created_at'],
                        'url': pr['html_url'],
                        'body': (pr.get('body') or '')[:500]  # Truncate long descriptions
                    })
            else:
                # Check if PR was merged
                if pr['state'] == 'closed' and pr.get('merged_at'):
                    if not tracked_prs[pr_id].get('merged'):
                        self.changes['merged_prs'].append({
                            'number': pr['number'],
                            'title': pr['title'],
                            'author': pr['user']['login'],
                            'merged_at': pr['merged_at'],
                            'url': pr['html_url']
                        })
                        tracked_prs[pr_id]['merged'] = True
                # Check if PR was updated
                elif pr_updated > tracked_prs[pr_id].get('last_updated', ''):
                    self.changes['updated_prs'].append({
                        'number': pr['number'],
                        'title': pr['title'],
                        'author': pr['user']['login'],
                        'updated_at': pr_updated,
                        'url': pr['html_url']
                    })
            
            # Update tracked PRs
            tracked_prs[pr_id] = {
                'last_updated': pr_updated,
                'state': pr['state'],
                'merged': pr.get('merged_at') is not None
            }
        
        self.state.state['tracked_prs'] = tracked_prs
    
    def _track_branches(self, since: str):
        """Track branch changes."""
        logger.info("Tracking branches...")
        all_branches = self.github.get_branches()
        logger.info(f"Fetched {len(all_branches)} branches")
        
        tracked_branches = self.state.state.get('tracked_branches', {})
        
        for branch in all_branches:
            branch_name = branch['name']
            if branch_name == 'main':
                continue
            
            # Get branch commit info
            commit_info = self.github.make_request(f'repos/{self.github.repo}/branches/{branch_name}')
            commit_date = commit_info['commit']['commit']['committer']['date']
            
            # Check if branch is new
            if branch_name not in tracked_branches:
                if commit_date >= since:
                    self.changes['new_branches'].append({
                        'name': branch_name,
                        'commit': commit_info['commit']['sha'][:7],
                        'author': commit_info['commit']['commit']['author']['name'],
                        'created_at': commit_date,
                        'message': commit_info['commit']['commit']['message'][:100]
                    })
            
            tracked_branches[branch_name] = {
                'last_updated': commit_date,
                'commit': commit_info['commit']['sha']
            }
        
        self.state.state['tracked_branches'] = tracked_branches
    
    def _track_commits_and_markdown(self, since: str):
        """Track commits and analyze Markdown file changes."""
        logger.info("Tracking commits and Markdown changes...")
        commits = self.github.get_commits(since=since)
        logger.info(f"Fetched {len(commits)} commits")
        
        tracked_commits = self.state.state.get('tracked_commits', {})
        markdown_files = set()
        markdown_change_count = 0
        
        for commit in commits:
            commit_sha = commit['sha']
            
            if commit_sha in tracked_commits:
                continue
            
            # Get commit details to see which files changed
            try:
                commit_detail = self.github.make_request(f'repos/{self.github.repo}/commits/{commit_sha}')
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 403:
                    print(f"Warning: Insufficient permissions to get commit details for {commit_sha[:7]}. Skipping detailed file analysis.")
                    # Still track the commit without detailed analysis
                    tracked_commits[commit_sha] = {
                        'timestamp': commit['commit']['committer']['date'],
                        'author': commit['commit']['author']['name'],
                        'skipped_analysis': True
                    }
                    continue
                else:
                    raise
            
            for file in commit_detail.get('files', []):
                if file['filename'].endswith('.md'):
                    # Check if we've reached the max markdown files limit
                    if markdown_change_count >= self.github.config.max_markdown_files:
                        logger.info(f"Reached max markdown files limit ({self.github.config.max_markdown_files}). Skipping remaining files.")
                        break
                    
                    markdown_files.add(file['filename'])
                    markdown_change_count += 1
                    
                    # Analyze the Markdown change
                    try:
                        if file['status'] == 'added':
                            try:
                                new_content = self.github.get_file_content(file['filename'], commit_sha)
                                analysis = MarkdownAnalyzer.analyze_markdown(new_content)
                                summary = f"New Markdown file added: {analysis.get('title', file['filename'])}"
                            except requests.exceptions.HTTPError as e:
                                if e.response.status_code == 403:
                                    summary = f"New Markdown file added: {file['filename']} (content analysis skipped due to permissions)"
                                else:
                                    raise
                            
                            self.changes['markdown_changes'].append({
                                'file': file['filename'],
                                'status': 'added',
                                'commit': commit_sha[:7],
                                'author': commit['commit']['author']['name'],
                                'timestamp': commit['commit']['committer']['date'],
                                'summary': summary,
                                'details': {}
                            })
                        
                        elif file['status'] == 'modified':
                            try:
                                # Get old and new content
                                old_content = self.github.get_file_content(file['filename'], commit_detail['parents'][0]['sha']) if commit_detail.get('parents') else ''
                                new_content = self.github.get_file_content(file['filename'], commit_sha)
                                comparison = MarkdownAnalyzer.compare_markdown(old_content, new_content)
                                summary = comparison['summary']
                            except requests.exceptions.HTTPError as e:
                                if e.response.status_code == 403:
                                    summary = f"Markdown file modified: {file['filename']} (content analysis skipped due to permissions)"
                                else:
                                    raise
                            
                            self.changes['markdown_changes'].append({
                                'file': file['filename'],
                                'status': 'modified',
                                'commit': commit_sha[:7],
                                'author': commit['commit']['author']['name'],
                                'timestamp': commit['commit']['committer']['date'],
                                'summary': summary,
                                'details': {}
                            })
                        
                        elif file['status'] == 'removed':
                            self.changes['markdown_changes'].append({
                                'file': file['filename'],
                                'status': 'removed',
                                'commit': commit_sha[:7],
                                'author': commit['commit']['author']['name'],
                                'timestamp': commit['commit']['committer']['date'],
                                'summary': f"Markdown file removed: {file['filename']}",
                                'details': {}
                            })
                    
                    except Exception as e:
                        print(f"Warning: Could not analyze file {file['filename']}: {e}")
            
            tracked_commits[commit_sha] = {
                'timestamp': commit['commit']['committer']['date'],
                'author': commit['commit']['author']['name']
            }
        
        self.state.state['tracked_commits'] = tracked_commits


class TeamsNotifier:
    """Sends notifications to Microsoft Teams via webhook."""
    
    def __init__(self, webhook_url: str, config: Config):
        self.webhook_url = webhook_url
        self.config = config
    
    def send_message(self, message: Dict[str, Any], dry_run: bool = False) -> bool:
        """Send a message to Teams webhook."""
        if dry_run:
            print("\n=== DRY RUN: Would send to Teams ===")
            print(json.dumps(message, indent=2))
            print("=== END DRY RUN ===\n")
            return True
        
        try:
            response = requests.post(self.webhook_url, json=message, headers={'Content-Type': 'application/json'})
            response.raise_for_status()
            print(f"Successfully sent message to Teams: {response.status_code}")
            return True
        except requests.exceptions.RequestException as e:
            print(f"Failed to send message to Teams: {e}")
            return False
    
    def _format_pr_item(self, pr: Dict[str, Any]) -> List[str]:
        """Format a single PR item."""
        return [
            f"**#{pr['number']}**",
            f"├─ {pr['title']}",
            f"└─ by @{pr['author']}",
            ""
        ]
    
    def _format_branch_item(self, branch: Dict[str, Any]) -> List[str]:
        """Format a single branch item."""
        return [
            f"**{branch['name']}**",
            f"└─ {branch['message'][:80]}",
            f"   by {branch['author']}",
            ""
        ]
    
    def _format_markdown_item(self, change: Dict[str, Any]) -> List[str]:
        """Format a single Markdown file change item."""
        status_emoji = {
            'added': '➕',
            'modified': '✏️',
            'removed': '🗑️'
        }.get(change['status'], '📝')
        
        return [
            f"{status_emoji} **{change['file']}**",
            f"   {change['summary'][:200]}",
            ""
        ]
    
    def _format_pr_section(self, prs: List[Dict[str, Any]], title: str, emoji: str) -> Optional[Dict[str, str]]:
        """Format a PR section (new, merged, or updated)."""
        if not prs:
            return None
        
        items = []
        for pr in prs[:self.config.display_limit_prs]:
            items.extend(self._format_pr_item(pr))
        
        text = '\n'.join(items)
        if len(prs) > self.config.display_limit_prs:
            text += f"\n*... and {len(prs) - self.config.display_limit_prs} more PRs*"
        
        return {
            'title': f'{emoji} {title} ({len(prs)})',
            'text': text
        }
    
    def _format_branch_section(self, branches: List[Dict[str, Any]]) -> Optional[Dict[str, str]]:
        """Format the branches section."""
        if not branches:
            return None
        
        items = []
        for branch in branches[:self.config.display_limit_branches]:
            items.extend(self._format_branch_item(branch))
        
        text = '\n'.join(items)
        if len(branches) > self.config.display_limit_branches:
            text += f"\n*... and {len(branches) - self.config.display_limit_branches} more branches*"
        
        return {
            'title': f'🌿 New Branches ({len(branches)})',
            'text': text
        }
    
    def _format_markdown_section(self, changes: List[Dict[str, Any]]) -> Optional[Dict[str, str]]:
        """Format the Markdown changes section."""
        if not changes:
            return None
        
        items = []
        for change in changes[:self.config.display_limit_markdown]:
            items.extend(self._format_markdown_item(change))
        
        text = '\n'.join(items)
        if len(changes) > self.config.display_limit_markdown:
            text += f"\n*... and {len(changes) - self.config.display_limit_markdown} more files*"
        
        return {
            'title': f'� Markdown File Changes ({len(changes)})',
            'text': text
        }
    
    def format_summary(self, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Format changes into a Teams-friendly message with improved readability."""
        
        # Build the message
        facts = [
            {'name': 'New PRs', 'value': str(len(changes['new_prs']))},
            {'name': 'Merged PRs', 'value': str(len(changes['merged_prs']))},
            {'name': 'Updated PRs', 'value': str(len(changes['updated_prs']))},
            {'name': 'New Branches', 'value': str(len(changes['new_branches']))},
            {'name': 'Markdown Changes', 'value': str(len(changes['markdown_changes']))}
        ]
        
        # Build sections for each type of change
        sections = [{
            'activityTitle': 'DCM Capability Updates Summary',
            'activitySubtitle': f'Generated at {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}',
            'facts': facts
        }]
        
        # Add PR sections
        new_prs_section = self._format_pr_section(changes['new_prs'], 'New Pull Requests', '🆕')
        if new_prs_section:
            sections.append(new_prs_section)
        
        merged_prs_section = self._format_pr_section(changes['merged_prs'], 'Merged Pull Requests', '✅')
        if merged_prs_section:
            sections.append(merged_prs_section)
        
        updated_prs_section = self._format_pr_section(changes['updated_prs'], 'Updated Pull Requests', '�')
        if updated_prs_section:
            sections.append(updated_prs_section)
        
        # Add branches section
        branches_section = self._format_branch_section(changes['new_branches'])
        if branches_section:
            sections.append(branches_section)
        
        # Add Markdown changes section
        markdown_section = self._format_markdown_section(changes['markdown_changes'])
        if markdown_section:
            sections.append(markdown_section)
        
        message = {
            '@type': 'MessageCard',
            '@context': 'https://schema.org/extensions',
            'summary': 'DCM Capability Updates Summary',
            'themeColor': '0078D4',
            'sections': sections
        }
        
        return message


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='DCM Capability Updates Summary')
    parser.add_argument('--repo', help='Repository in format ORG/REPO (default: from env or DCM/dcm-workspace)')
    parser.add_argument('--since', help='ISO timestamp to query changes since (overrides state file)')
    parser.add_argument('--state-file', help='Path to state file (default: from env or ./config/state.json)')
    parser.add_argument('--env-file', help='Path to .env file (default: ./config/.env)')
    parser.add_argument('--dry-run', action='store_true', help='Print summary without sending to Teams')
    args = parser.parse_args()
    
    try:
        # Load configuration
        env_file = args.env_file or './config/.env'
        if not Path(env_file).exists():
            env_file = str(Path(__file__).parent.parent / 'config' / '.env')
        
        config = Config(env_file=env_file)
        
        # Override config with CLI args if provided
        if args.repo:
            config.github_repo = args.repo
        if args.state_file:
            config.state_file_path = args.state_file
        
        # Initialize components
        state_manager = StateManager(config.state_file_path)
        github_client = GitHubClient(config)
        change_tracker = ChangeTracker(github_client, state_manager)
        teams_notifier = TeamsNotifier(config.teams_webhook_url, config)
        
        # Determine timestamp
        since = args.since or state_manager.get_since_timestamp()
        
        if not since:
            # First run: use a reasonable time window instead of 1970
            from datetime import timedelta
            window_start = datetime.now(timezone.utc) - timedelta(days=config.first_run_window_days)
            since = window_start.strftime('%Y-%m-%dT%H:%M:%SZ')
            print(f"No previous run found. Tracking changes from the last {config.first_run_window_days} days ({since})...")
        
        # Track changes
        change_tracker.track_changes(since=since)
        
        # Check if there are any changes
        total_changes = (
            len(change_tracker.changes['new_prs']) +
            len(change_tracker.changes['merged_prs']) +
            len(change_tracker.changes['updated_prs']) +
            len(change_tracker.changes['new_branches']) +
            len(change_tracker.changes['markdown_changes'])
        )
        
        if total_changes == 0:
            print("No changes detected since last run.")
            return
        
        print(f"\nDetected {total_changes} changes:")
        print(f"  - New PRs: {len(change_tracker.changes['new_prs'])}")
        print(f"  - Merged PRs: {len(change_tracker.changes['merged_prs'])}")
        print(f"  - Updated PRs: {len(change_tracker.changes['updated_prs'])}")
        print(f"  - New Branches: {len(change_tracker.changes['new_branches'])}")
        print(f"  - Markdown Changes: {len(change_tracker.changes['markdown_changes'])}")
        
        # Format and send summary
        message = teams_notifier.format_summary(change_tracker.changes)
        success = teams_notifier.send_message(message, dry_run=args.dry_run)
        
        if success:
            # Update state with current timestamp
            current_timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            state_manager.update_last_run(current_timestamp)
            print("\nState updated successfully.")
        else:
            print("\nWarning: Failed to send to Teams. State not updated.")
            sys.exit(1)
    
    except ValueError as e:
        print(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()

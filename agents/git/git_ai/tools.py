"""
PR client abstraction Git AI uses to open pull requests. Same injection pattern
as providers/provider.py + providers/claude.py: real GitHub REST client in
production, a fake in tests — because opening a real PR requires network
access and a GitHub token this sandbox doesn't have, and tests shouldn't
depend on either.
"""
import os
from abc import ABC, abstractmethod


class PRClient(ABC):
    @abstractmethod
    def create_pr(self, repo: str, branch: str, base: str, title: str, body: str) -> dict:
        """Returns at minimum {'number': int, 'url': str}."""
        raise NotImplementedError


class GitHubPRClient(PRClient):
    """
    Real GitHub REST API client. Structurally correct, genuine integration code —
    but untested against a live GitHub API in this sandbox (no token available
    here). Test against a real repo before relying on it:
        GITHUB_TOKEN=... python3 -c "
            from agents.git.git_ai.tools import GitHubPRClient
            c = GitHubPRClient(repo='you/your-repo')
            print(c.create_pr(branch='test-branch', base='main', title='t', body='b'))
        "
    """
    def __init__(self, repo: str, token: str = None):
        self.repo = repo
        self.token = token or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise ValueError("No GitHub token found. Set GITHUB_TOKEN in .env, or pass token= explicitly.")

    def create_pr(self, branch: str, base: str, title: str, body: str, repo: str = None) -> dict:
        import httpx
        repo = repo or self.repo
        response = httpx.post(
            f"https://api.github.com/repos/{repo}/pulls",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
            },
            json={"title": title, "head": branch, "base": base, "body": body},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        return {"number": data["number"], "url": data["html_url"]}

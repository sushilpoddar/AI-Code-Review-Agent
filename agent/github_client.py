"""GitHub API integration using PyGithub."""

from __future__ import annotations

import re
from dataclasses import dataclass

from github import Auth, Github, GithubException

from config import settings


@dataclass
class PRInfo:
    owner: str
    repo: str
    number: int
    title: str
    author: str
    base_branch: str
    head_branch: str
    diff: str
    url: str


def _parse_pr_url(url: str) -> tuple[str, str, int]:
    """Return (owner, repo, pr_number) from a GitHub PR URL."""
    pattern = r"github\.com/([^/]+)/([^/]+)/pull/(\d+)"
    match = re.search(pattern, url)
    if not match:
        raise ValueError(
            f"Cannot parse PR URL: {url!r}\n"
            "Expected format: https://github.com/owner/repo/pull/123"
        )
    return match.group(1), match.group(2), int(match.group(3))


def _get_github_client() -> Github:
    if not settings.GITHUB_TOKEN:
        raise ValueError(
            "GITHUB_TOKEN is not set.\n"
            "Add it to your .env file or export it as an env variable.\n"
            "Create a token at: https://github.com/settings/tokens"
        )
    return Github(auth=Auth.Token(settings.GITHUB_TOKEN))


def fetch_pr_diff(pr_url: str) -> PRInfo:
    """Fetch the unified diff and metadata for a GitHub PR."""
    owner, repo_name, pr_number = _parse_pr_url(pr_url)
    gh = _get_github_client()

    try:
        repo = gh.get_repo(f"{owner}/{repo_name}")
        pr = repo.get_pull(pr_number)
    except GithubException as exc:
        raise RuntimeError(f"GitHub API error: {exc.data.get('message', str(exc))}") from exc

    # PyGithub doesn't expose the raw diff directly — use the requester
    _, diff_bytes = gh._Github__requester.requestBlobAndCheck(  # type: ignore[attr-defined]
        "GET",
        pr.url,
        headers={"Accept": "application/vnd.github.v3.diff"},
        input=None,
    )
    raw_diff = diff_bytes.decode("utf-8", errors="replace")

    return PRInfo(
        owner=owner,
        repo=repo_name,
        number=pr_number,
        title=pr.title,
        author=pr.user.login,
        base_branch=pr.base.ref,
        head_branch=pr.head.ref,
        diff=raw_diff,
        url=pr_url,
    )


def post_pr_comment(pr_url: str, body: str) -> str:
    """Post a review comment to a GitHub PR. Returns the comment URL."""
    owner, repo_name, pr_number = _parse_pr_url(pr_url)
    gh = _get_github_client()

    try:
        repo = gh.get_repo(f"{owner}/{repo_name}")
        pr = repo.get_pull(pr_number)
        comment = pr.create_issue_comment(body)
        return comment.html_url
    except GithubException as exc:
        raise RuntimeError(f"Failed to post comment: {exc.data.get('message', str(exc))}") from exc

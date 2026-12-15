"""Generate the GitHub profile README (README.md) for this account.

This repository is named after the account, so GitHub shows its README.md on
the profile page. It is also a fork of another project, so the README ends
with a pointer to the upstream project's own README.

The featured list is the account's public, non-fork, non-archived repos,
ranked by number of commits (ties: most recently pushed first).

Usage (from the repo root; GITHUB_TOKEN is optional but avoids rate limits):

    python3 .github/scripts/profile_readme.py > README.md
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from urllib.error import HTTPError

API = "https://api.github.com"
FEATURED = 6
# Repos never featured: forks are skipped automatically; these are listed by hand.
EXCLUDE = {
    "wsb-tracker-legacy",  # older copy of wsb-tracker
}
INTRO = """\
I build software around data, finance and the web: stock-sentiment trackers,
election poll analysis, browser-based developer tools and, lately, local AI
pipelines.

🌐 [liamensbey.com](https://liamensbey.com)"""


def api(path: str, raw: bool = False) -> tuple[object, dict[str, str]]:
    """GET a GitHub API path; return the decoded body and response headers."""
    request = urllib.request.Request(f"{API}{path}")
    request.add_header("Accept", "application/vnd.github.raw" if raw else "application/vnd.github+json")
    if token := os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8", errors="replace")
        return (body if raw else json.loads(body)), dict(response.headers)


def commit_count(full_name: str) -> int:
    """Count commits on the default branch, from the last page of a 1-per-page listing."""
    try:
        commits, headers = api(f"/repos/{full_name}/commits?per_page=1")
    except HTTPError as error:
        if error.code == 409:  # empty repository
            return 0
        raise
    match = re.search(r'[?&]page=(\d+)>; rel="last"', headers.get("Link", ""))
    return int(match.group(1)) if match else len(commits)


def plain(text: str, limit: int = 110) -> str:
    """Markdown to one line of plain text, cut at a word boundary."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", " ".join(text.split()))
    text = re.sub(r"[`*_]", "", text).replace("|", "\\|")
    if len(text) > limit:
        text = text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return text


def description(repo: dict) -> str:
    """The repo's GitHub description, else the first paragraph of its README."""
    if repo.get("description"):
        return plain(repo["description"])
    try:
        readme, _ = api(f"/repos/{repo['full_name']}/readme", raw=True)
    except HTTPError:
        return ""
    for paragraph in str(readme).split("\n\n"):
        paragraph = " ".join(line.strip() for line in paragraph.splitlines()).strip()
        if paragraph and not paragraph.startswith(("#", "!", "[", "<", "---", "```", "|", ">")):
            return plain(paragraph)
    return ""


def featured(user: str) -> list[dict]:
    """The account's most important public repos, most commits first."""
    repos, _ = api(f"/users/{user}/repos?type=owner&per_page=100")
    candidates = [
        r for r in repos
        if not (r["fork"] or r["archived"] or r["private"] or r.get("is_template"))
        and r["name"] not in EXCLUDE and r["name"].lower() != user.lower()
    ]
    for repo in candidates:
        repo["commits"] = commit_count(repo["full_name"])
    candidates.sort(key=lambda r: (r["commits"], r["pushed_at"] or ""), reverse=True)
    return candidates[:FEATURED]


def readme(user: str) -> str:
    """Build the full profile README."""
    profile, _ = api(f"/users/{user}")
    first_name = (profile.get("name") or user).split()[0]
    this_repo, _ = api(f"/repos/{user}/{user}")
    rows = [
        f"| [**{r['name']}**]({r['html_url']}) | {description(r) or '—'} | {r.get('language') or '—'} |"
        for r in featured(user)
    ]
    # Absolute link: relative links resolve against the profile URL, not the repo.
    script = f"{this_repo['html_url']}/blob/{this_repo['default_branch']}/.github/scripts/profile_readme.py"
    footer = f"<sub>Generated daily by [`profile_readme.py`]({script})."
    if parent := this_repo.get("parent"):
        footer += (
            f" This repository is also a fork of [{parent['full_name']}]({parent['html_url']});"
            " see there for that project's own README."
        )
    return "\n".join([
        f"# Hi, I'm {first_name} 👋",
        "",
        INTRO,
        "",
        "## Featured projects",
        "",
        "| Project | What it is | Language |",
        "|---|---|---|",
        *rows,
        "",
        f"[All public repositories →](https://github.com/{user}?tab=repositories)",
        "",
        footer + "</sub>",
        "",
    ])


if __name__ == "__main__":
    print(readme(os.environ.get("GITHUB_REPOSITORY_OWNER", "liam-e")), end="")

"""Generate the GitHub stats cards (github-stats.svg and github-stats-dark.svg).

由 .github/workflows/snake.yml 每天运行一次，生成的两张图和贪吃蛇一起发布到 output 分支，
README 直接引用那里的文件，所以数字最多晚一天，不再受第三方服务缓存影响。

本地运行（需要一个能读公开数据的 GitHub token）：
    GITHUB_TOKEN=xxx python tools/github_stats.py dist Awes0meE

统计口径：
- Total Stars Earned：你名下所有公开仓库（含 fork）收到的 star 之和，不含组织仓库和私有仓库。
  想排除某些仓库，把仓库名加进下面的 EXCLUDE_REPOS。
- Total Commits (last year)：过去一年的公开 commit 贡献数，和主页贡献图同一口径。
- Total PRs / Total Issues：你发起的 PR 和 issue 总数（只算公开仓库）。
"""
import datetime
import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

EXCLUDE_REPOS = set()  # ✏️ 不计入 star 的仓库名，例如 {"Bilibili-thread-ripper"}

# 配色和 README 原来的卡片保持一致
THEMES = {
    "github-stats.svg": dict(bg="#FFFFFF", border="#E5E7EB", title="#2563EB", icon="#38BDF8", text="#1E3A8A", muted="#64748B"),
    "github-stats-dark.svg": dict(bg="#11110F", border=None, title="#FF7400", icon="#66CCFF", text="#FAFAFA", muted="#9A9A9A"),
}

# GitHub Octicons (MIT)
ICONS = {
    "star": "M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25zm0 2.445L6.615 5.5a.75.75 0 01-.564.41l-3.097.45 2.24 2.184a.75.75 0 01.216.664l-.528 3.084 2.769-1.456a.75.75 0 01.698 0l2.77 1.456-.53-3.084a.75.75 0 01.216-.664l2.24-2.183-3.096-.45a.75.75 0 01-.564-.41L8 2.694v.001z",
    "commit": "M1.643 3.143L.427 1.927A.25.25 0 000 2.104V5.75c0 .138.112.25.25.25h3.646a.25.25 0 00.177-.427L2.715 4.215a6.5 6.5 0 11-1.18 4.458.75.75 0 10-1.493.154 8.001 8.001 0 101.6-5.684zM7.75 4a.75.75 0 01.75.75v2.992l2.028.812a.75.75 0 01-.557 1.392l-2.5-1A.75.75 0 017 8.25v-3.5A.75.75 0 017.75 4z",
    "pr": "M7.177 3.073L9.573.677A.25.25 0 0110 .854v4.792a.25.25 0 01-.427.177L7.177 3.427a.25.25 0 010-.354zM3.75 2.5a.75.75 0 100 1.5.75.75 0 000-1.5zm-2.25.75a2.25 2.25 0 113 2.122v5.256a2.251 2.251 0 11-1.5 0V5.372A2.25 2.25 0 011.5 3.25zM11 2.5h-1V4h1a1 1 0 011 1v5.628a2.251 2.251 0 101.5 0V5A2.5 2.5 0 0011 2.5zm1 10.25a.75.75 0 111.5 0 .75.75 0 01-1.5 0zM3.75 12a.75.75 0 100 1.5.75.75 0 000-1.5z",
    "issue": "M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM0 8a8 8 0 1116 0A8 8 0 010 8zm9 3a1 1 0 11-2 0 1 1 0 012 0zm-.25-6.25a.75.75 0 00-1.5 0v3.5a.75.75 0 001.5 0v-3.5z",
}

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    name
    login
    contributionsCollection { totalCommitContributions }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC) {
      nodes { name stargazerCount }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


def graphql(token, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors") or not (body.get("data") or {}).get("user"):
        raise SystemExit(f"GitHub API error: {body.get('errors') or body}")
    return body["data"]["user"]


def fetch(token, login):
    user, stars, after = None, 0, None
    while True:
        page = graphql(token, {"login": login, "after": after})
        user = user or page
        repos = page["repositories"]
        stars += sum(r["stargazerCount"] for r in repos["nodes"] if r["name"] not in EXCLUDE_REPOS)
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]
    return {
        "name": user["name"] or user["login"],
        "stars": stars,
        "commits": user["contributionsCollection"]["totalCommitContributions"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
    }


def render(stats, theme, updated):
    rows = [
        ("star", "Total Stars Earned:", stats["stars"]),
        ("commit", "Total Commits (last year):", stats["commits"]),
        ("pr", "Total PRs:", stats["prs"]),
        ("issue", "Total Issues:", stats["issues"]),
    ]
    body = []
    for i, (icon, label, value) in enumerate(rows):
        body.append(
            f'<g class="row" style="animation-delay:{450 + 150 * i}ms" transform="translate(25, {55 + 25 * i})">'
            f'<svg class="icon" viewBox="0 0 16 16" width="16" height="16"><path fill-rule="evenodd" d="{ICONS[icon]}"/></svg>'
            f'<text class="stat" x="25" y="12.5">{label}</text>'
            f'<text class="stat" x="254" y="12.5" text-anchor="end">{value:,}</text></g>'
        )
    border = f' stroke="{theme["border"]}"' if theme["border"] else ""
    title = escape(f"{stats['name']}'s GitHub Stats")
    desc = escape(", ".join(f"{label} {value}" for _, label, value in rows))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="304" height="170" viewBox="0 0 304 170" fill="none" role="img" aria-labelledby="desc">
<title>{title}</title>
<desc id="desc">{desc}</desc>
<style>
.header {{ font: 600 18px 'Segoe UI', Ubuntu, sans-serif; fill: {theme["title"]}; animation: fade .8s ease-in-out forwards; }}
.stat {{ font: 700 14px 'Segoe UI', Ubuntu, "Helvetica Neue", sans-serif; fill: {theme["text"]}; }}
.updated {{ font: 400 10px 'Segoe UI', Ubuntu, sans-serif; fill: {theme["muted"]}; }}
.icon {{ fill: {theme["icon"]}; }}
.row {{ opacity: 0; animation: fade .3s ease-in-out forwards; }}
@supports (-moz-appearance: auto) {{ .header {{ font-size: 15.5px; }} .stat {{ font-size: 12px; }} }}
@keyframes fade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
</style>
<rect x="0.5" y="0.5" rx="4.5" width="303" height="169" fill="{theme["bg"]}"{border}/>
<text class="header" x="25" y="35">{title}</text>
{chr(10).join(body)}
<text class="updated" x="279" y="160" text-anchor="end">updated {updated}</text>
</svg>
"""


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    login = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("GITHUB_REPOSITORY_OWNER")
    token = os.environ.get("GITHUB_TOKEN")
    if not (login and token):
        raise SystemExit("usage: GITHUB_TOKEN=... python tools/github_stats.py [out_dir] <username>")
    stats = fetch(token, login)
    updated = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    out.mkdir(parents=True, exist_ok=True)
    for filename, theme in THEMES.items():
        (out / filename).write_text(render(stats, theme, updated), encoding="utf-8")
    print(json.dumps(stats))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""List the pull requests GH_USER opened on other people's repositories.

Rewrites the block between the OPEN-SOURCE markers in README.md. Merged and open
pull requests are listed, grouped by repository and sorted by the repository's
stars. Closed, unmerged ones are left out.
"""
import json, os, re, sys, urllib.parse, urllib.request

START, END = "<!-- OPEN-SOURCE:START -->", "<!-- OPEN-SOURCE:END -->"
MAX_REPOS, MAX_PRS = 8, 3


def get(path, token):
    req = urllib.request.Request(
        "https://api.github.com/" + path,
        headers={"Authorization": f"bearer {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": "profile-readme"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search(q, token):
    return get("search/issues?" + urllib.parse.urlencode({"q": q, "per_page": 100, "sort": "updated"}), token)


def stars(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def build(user, token):
    items = search(f"is:pr author:{user} -user:{user}", token)["items"]
    repos = {}
    for it in items:
        merged = bool(it["pull_request"].get("merged_at"))
        if it["state"] == "closed" and not merged:
            continue
        name = it["repository_url"].split("/repos/", 1)[1]
        title = re.sub(r":[a-z0-9_+-]+:\s*", "", it["title"]).strip()
        repos.setdefault(name, []).append((merged, title, it["html_url"]))
    info = {name: get(f"repos/{name}", token) for name in repos}
    order = sorted(repos, key=lambda n: (-info[n]["stargazers_count"], n.lower()))
    total = sum(len(v) for v in repos.values())
    reviews = search(f"is:pr reviewed-by:{user} -author:{user} -user:{user}", token)["total_count"]
    issues = search(f"is:issue author:{user} -user:{user}", token)["total_count"]
    q = lambda s: "https://github.com/search?" + urllib.parse.urlencode({"q": s, "type": "pullrequests" if "is:pr" in s else "issues"})
    lines = [
        f"[{total} pull requests]({q(f'is:pr author:{user} -user:{user}')}), "
        f"[{reviews} reviewed pull requests]({q(f'is:pr reviewed-by:{user} -author:{user} -user:{user}')}) and "
        f"[{issues} issues]({q(f'is:issue author:{user} -user:{user}')}) on other people's projects.",
        "",
    ]
    for name in order[:MAX_REPOS]:
        prs = sorted(repos[name], key=lambda p: not p[0])  # merged first
        lines.append(f"**[{name}](https://github.com/{name})** ({stars(info[name]['stargazers_count'])} stars)")
        lines.append("")
        for merged, title, url in prs[:MAX_PRS]:
            lines.append(f"- [{title}]({url}) ({'merged' if merged else 'open'})")
        if len(prs) > MAX_PRS:
            lines.append(f"- and {len(prs) - MAX_PRS} more")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    user, token = os.environ["GH_USER"], os.environ["GH_TOKEN"]
    path = sys.argv[1] if len(sys.argv) > 1 else "README.md"
    text = open(path).read()
    if START not in text or END not in text:
        sys.exit(f"{path}: markers {START} and {END} not found")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    open(path, "w").write(f"{head}{START}\n{build(user, token)}{END}{tail}")
    print("updated", path)

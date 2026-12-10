#!/usr/bin/env python3
"""Render the GitHub contribution calendar as an SVG.

Reads GH_TOKEN and GH_USER from the environment and writes assets/contributions.svg.
With a personal access token that has read:user, private contributions are included
when the profile setting "Private contributions" is on.
"""
import json, os, sys, urllib.request
from datetime import date, datetime

QUERY = """query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}"""
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
LIGHT = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]
DARK = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
CELL, GAP, LEFT, TOP = 11, 3, 34, 30


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "contrib-graph"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body or not body.get("data", {}).get("user"):
        sys.exit(f"GraphQL error: {body.get('errors') or 'user not found'}")
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def render(cal):
    weeks = cal["weeks"]
    width = LEFT + len(weeks) * (CELL + GAP) + 10
    height = TOP + 7 * (CELL + GAP) + 34
    css = ["svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}",
           ".t{font-size:10px;fill:#57606a}.h{font-size:12px;fill:#24292f}"]
    css += [f".l{i}{{fill:{c}}}" for i, c in enumerate(LIGHT)]
    css += ["@media (prefers-color-scheme:dark){.t{fill:#8b949e}.h{fill:#e6edf3}"
            + "".join(f".l{i}{{fill:{c}}}" for i, c in enumerate(DARK)) + "}"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{cal["totalContributions"]} contributions in the last year">',
           f"<style>{''.join(css)}</style>",
           f'<text class="h" x="{LEFT}" y="14">{cal["totalContributions"]:,} contributions in the last year</text>']
    last_month = None
    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            d = datetime.strptime(day["date"], "%Y-%m-%d").date()
            if d > date.today():
                continue
            y = TOP + ((d.weekday() + 1) % 7) * (CELL + GAP)
            cx = LEFT + x * (CELL + GAP)
            lvl = LEVELS[day["contributionLevel"]]
            n = day["contributionCount"]
            out.append(f'<rect class="l{lvl}" x="{cx}" y="{y}" width="{CELL}" height="{CELL}" rx="2"><title>{n} contribution{"s" if n != 1 else ""} on {day["date"]}</title></rect>')
        first = datetime.strptime(week["contributionDays"][0]["date"], "%Y-%m-%d").date()
        if first.month != last_month and (x == 0 or first.day <= 7) and x < len(weeks) - 2:
            out.append(f'<text class="t" x="{LEFT + x * (CELL + GAP)}" y="{TOP - 6}">{first.strftime("%b")}</text>')
        last_month = first.month
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        out.append(f'<text class="t" x="0" y="{TOP + row * (CELL + GAP) + 9}">{label}</text>')
    ly = TOP + 7 * (CELL + GAP) + 10
    lx = width - 10 - 5 * (CELL + 3) - 62
    out.append(f'<text class="t" x="{lx}" y="{ly + 9}">Less</text>')
    for i in range(5):
        out.append(f'<rect class="l{i}" x="{lx + 28 + i * (CELL + 3)}" y="{ly}" width="{CELL}" height="{CELL}" rx="2"/>')
    out.append(f'<text class="t" x="{lx + 32 + 5 * (CELL + 3)}" y="{ly + 9}">More</text>')
    out.append("</svg>")
    return "\n".join(out)


def streaks(cal):
    days = [(datetime.strptime(d["date"], "%Y-%m-%d").date(), d["contributionCount"])
            for w in cal["weeks"] for d in w["contributionDays"]]
    days = [(d, n) for d, n in days if d <= date.today()]
    best = (0, None, None); run = 0; start = None
    for d, n in days:
        if n > 0:
            run = run + 1 if run else 1
            start = start if run > 1 else d
            if run > best[0]:
                best = (run, start, d)
        else:
            run = 0
    cur = (0, None, None)
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1
    end = days[i][0] if i >= 0 else None
    n = 0
    while i >= 0 and days[i][1] > 0:
        n += 1; i -= 1
    if n:
        cur = (n, days[i + 1][0], end)
    return best, cur


def fmt(a, b):
    if not a:
        return "No streak yet"
    f = lambda d: f"{d.strftime('%b')} {d.day}"
    return f(a) if a == b else f"{f(a)} - {f(b)}"


def render_stats(cal):
    best, cur = streaks(cal)
    cols = [(f"{cal['totalContributions']:,}", "Total contributions", "Last 12 months"),
            (str(cur[0]), "Current streak", fmt(cur[1], cur[2])),
            (str(best[0]), "Longest streak", fmt(best[1], best[2]))]
    css = (".v{font-size:28px;font-weight:600;fill:#24292f}.k{font-size:13px;fill:#24292f}.s{font-size:11px;fill:#57606a}"
           ".b{stroke:#d0d7de}@media (prefers-color-scheme:dark){.v,.k{fill:#e6edf3}.s{fill:#8b949e}.b{stroke:#30363d}}")
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="786" height="110" viewBox="0 0 786 110" role="img" '
           f'aria-label="{cal["totalContributions"]} contributions, current streak {cur[0]}, longest streak {best[0]}">',
           f"<style>svg{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}}{css}</style>"]
    w = 786 / 3
    for i, (v, k, sub) in enumerate(cols):
        cx = w * i + w / 2
        if i:
            out.append(f'<line class="b" x1="{w * i:.0f}" y1="20" x2="{w * i:.0f}" y2="90"/>')
        out.append(f'<text class="v" x="{cx:.0f}" y="42" text-anchor="middle">{v}</text>')
        out.append(f'<text class="k" x="{cx:.0f}" y="66" text-anchor="middle">{k}</text>')
        out.append(f'<text class="s" x="{cx:.0f}" y="86" text-anchor="middle">{sub}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    user, token = os.environ["GH_USER"], os.environ["GH_TOKEN"]
    path = sys.argv[1] if len(sys.argv) > 1 else "assets/contributions.svg"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cal = fetch(user, token)
    open(path, "w").write(render(cal))
    stats = os.path.join(os.path.dirname(path) or ".", "stats.svg")
    open(stats, "w").write(render_stats(cal))
    print("wrote", path, stats)

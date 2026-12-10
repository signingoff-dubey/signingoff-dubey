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


if __name__ == "__main__":
    user, token = os.environ["GH_USER"], os.environ["GH_TOKEN"]
    path = sys.argv[1] if len(sys.argv) > 1 else "assets/contributions.svg"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    open(path, "w").write(render(fetch(user, token)))
    print("wrote", path)

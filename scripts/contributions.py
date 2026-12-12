#!/usr/bin/env python3
"""Render the GitHub contribution calendar as an animated 3D SVG, plus a stats card.

Reads GH_TOKEN and GH_USER from the environment and writes assets/contributions.svg
and assets/stats.svg.
With a personal access token that has read:user, private contributions are included
when the profile setting "Private contributions" is on.
"""
import json, os, sys, urllib.request
from datetime import date, datetime

QUERY = """query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}"""
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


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
    coll = body["data"]["user"]["contributionsCollection"]
    cal = coll["contributionCalendar"]
    cal["counts"] = {k: coll[k] for k in ("totalPullRequestContributions",
                     "totalPullRequestReviewContributions", "totalIssueContributions")}
    return cal


# Three shades per level: top face, left face, right face.
LIGHT3 = [("#ebedf0", "#d5d8dc", "#c4c8cd"), ("#9be9a8", "#7fcf8d", "#6cb97a"),
          ("#40c463", "#33a852", "#2a9346"), ("#30a14e", "#268641", "#1f7036"),
          ("#216e39", "#1a5a2e", "#144a25")]
DARK3 = [("#21262d", "#191d23", "#14171c"), ("#0e4429", "#0a3520", "#082a19"),
         ("#006d32", "#005727", "#00461f"), ("#26a641", "#1e8634", "#186b2a"),
         ("#39d353", "#2db043", "#248e36")]
WV = (12.0, 3.0)   # screen step for one week
DV = (-6.0, 7.0)   # screen step for one weekday
MAXH = 70          # tallest bar in px


def render(cal):
    """Isometric-style 3D calendar: one prism per day, height from the day's count."""
    weeks = cal["weeks"]
    nw = len(weeks)
    peak = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=1) or 1
    bar = lambda n: 2 if n == 0 else 4 + (n / peak) ** 0.5 * (MAXH - 4)
    # Lift the floor only as far as the tallest bar reaches above row 0's top edge.
    rise = max((bar(d["contributionCount"]) - x * WV[1] - ((datetime.strptime(d["date"], "%Y-%m-%d").date().weekday() + 1) % 7) * DV[1]
                for x, w in enumerate(weeks) for d in w["contributionDays"]), default=0)
    ox, oy = 20 - 7 * DV[0], 40 + max(rise, 0)
    width = int(ox + nw * WV[0] + 20)
    height = int(oy + nw * WV[1] + 7 * DV[1] + 34)
    css = ["svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}",
           ".h{font-size:13px;fill:#24292f}.m{font-size:11px;fill:#57606a}",
           ".g{transform-box:fill-box;transform-origin:50% 100%;animation:rise .9s cubic-bezier(.2,.8,.2,1) both}",
           "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}",
           "@media (prefers-reduced-motion:reduce){.g{animation:none}}"]
    for i, (t, l, r) in enumerate(LIGHT3):
        css.append(f".t{i}{{fill:{t}}}.a{i}{{fill:{l}}}.c{i}{{fill:{r}}}")
    dark = "".join(f".t{i}{{fill:{t}}}.a{i}{{fill:{l}}}.c{i}{{fill:{r}}}" for i, (t, l, r) in enumerate(DARK3))
    css.append("@media (prefers-color-scheme:dark){.h{fill:#e6edf3}.m{fill:#8b949e}" + dark + "}")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{cal["totalContributions"]} contributions in the last year, drawn as a 3D calendar">',
           f"<style>{''.join(css)}</style>",
           f'<text class="h" x="20" y="22">{cal["totalContributions"]:,} contributions in the last year</text>']
    cells = []
    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            d = datetime.strptime(day["date"], "%Y-%m-%d").date()
            if d > date.today():
                continue
            cells.append((x + (d.weekday() + 1) % 7, x, (d.weekday() + 1) % 7, day))
    cells.sort()  # paint back to front

    def pts(*ps):
        return " ".join(f"{px:.1f},{py:.1f}" for px, py in ps)

    for _, x, y, day in cells:
        n = day["contributionCount"]
        lvl = LEVELS[day["contributionLevel"]]
        h = bar(n)
        p = (ox + x * WV[0] + y * DV[0], oy + x * WV[1] + y * DV[1])
        pw = (p[0] + WV[0], p[1] + WV[1])
        pd = (p[0] + DV[0], p[1] + DV[1])
        pwd = (pw[0] + DV[0], pw[1] + DV[1])
        up = lambda q: (q[0], q[1] - h)
        front = pts(up(pd), up(pwd), pwd, pd)
        side = pts(up(pw), up(pwd), pwd, pw)
        top = pts(up(p), up(pw), up(pwd), up(pd))
        attr = f' class="g" style="animation-delay:{x * 22 + y * 8}ms"' if n else ""
        out.append(f'<g{attr}><title>{n} contribution{"s" if n != 1 else ""} on {day["date"]}</title>'
                   f'<polygon class="a{lvl}" points="{front}"/><polygon class="c{lvl}" points="{side}"/>'
                   f'<polygon class="t{lvl}" points="{top}"/></g>')
    first = datetime.strptime(weeks[0]["contributionDays"][0]["date"], "%Y-%m-%d").date()
    out.append(f'<text class="m" x="{ox + 7 * DV[0]:.0f}" y="{oy + 7 * DV[1] + 26:.0f}">{first.strftime("%b %Y")}</text>')
    ex, ey = ox + nw * WV[0] + 7 * DV[0], oy + nw * WV[1] + 7 * DV[1] + 18
    out.append(f'<text class="m" x="{ex:.0f}" y="{ey:.0f}" text-anchor="end">{date.today().strftime("%b %Y")}</text>')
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
    c = cal["counts"]
    rows = [[(f"{cal['totalContributions']:,}", "Total contributions", "Last 12 months"),
             (str(cur[0]), "Current streak", fmt(cur[1], cur[2])),
             (str(best[0]), "Longest streak", fmt(best[1], best[2]))],
            [(f"{c['totalPullRequestContributions']:,}", "Pull requests", "Opened, last 12 months"),
             (f"{c['totalPullRequestReviewContributions']:,}", "Code reviews", "Submitted, last 12 months"),
             (f"{c['totalIssueContributions']:,}", "Issues", "Opened, last 12 months")]]
    css = (".v{font-size:28px;font-weight:600;fill:#24292f}.k{font-size:13px;fill:#24292f}.s{font-size:11px;fill:#57606a}"
           ".b{stroke:#d0d7de}@media (prefers-color-scheme:dark){.v,.k{fill:#e6edf3}.s{fill:#8b949e}.b{stroke:#30363d}}")
    W, RH = 786, 100
    H = RH * len(rows) + 10
    label = ", ".join(f"{k.lower()} {v}" for row in rows for v, k, _ in row)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{label}">',
           f"<style>svg{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}}{css}</style>"]
    w = W / 3
    for r, row in enumerate(rows):
        y0 = r * RH
        if r:
            out.append(f'<line class="b" x1="40" y1="{y0 + 5}" x2="{W - 40}" y2="{y0 + 5}"/>')
        for i, (v, k, sub) in enumerate(row):
            cx = w * i + w / 2
            if i:
                out.append(f'<line class="b" x1="{w * i:.0f}" y1="{y0 + 20}" x2="{w * i:.0f}" y2="{y0 + 90}"/>')
            out.append(f'<text class="v" x="{cx:.0f}" y="{y0 + 42}" text-anchor="middle">{v}</text>')
            out.append(f'<text class="k" x="{cx:.0f}" y="{y0 + 66}" text-anchor="middle">{k}</text>')
            out.append(f'<text class="s" x="{cx:.0f}" y="{y0 + 86}" text-anchor="middle">{sub}</text>')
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

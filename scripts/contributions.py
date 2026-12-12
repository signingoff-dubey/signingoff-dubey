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


import math

# Top-face colour per level; side faces are the same colour darkened.
LIGHT_TOP = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]
DARK_TOP = ["#21262d", "#0e4429", "#006d32", "#26a641", "#39d353"]
LIGHT_BASE, DARK_BASE = ("#d0d7de", "#bcc3ca"), ("#1c2128", "#161b22")
WV = (12.0, 3.0)   # screen step for one week
DV = (-6.0, 7.0)   # screen step for one weekday
MAXH, SLAB = 64, 7  # tallest bar, base thickness (px)


def shade(hex_, f):
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(round(c * f) for c in (r, g, b))


def palette_css(tops, base):
    css = "".join(f".t{i}{{fill:{c}}}.a{i}{{fill:{shade(c, .78)}}}.c{i}{{fill:{shade(c, .6)}}}" for i, c in enumerate(tops))
    return css + f".bf{{fill:{base[0]}}}.bs{{fill:{base[1]}}}"


def render(cal):
    """3D calendar: one prism per day. Height and colour use a log scale of the
    day's count, so ordinary days spread over all levels instead of one."""
    weeks = cal["weeks"]
    nw = len(weeks)
    days = []
    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            d = datetime.strptime(day["date"], "%Y-%m-%d").date()
            if d <= date.today():
                days.append((x, (d.weekday() + 1) % 7, d, day["contributionCount"]))
    peak = max((n for *_, n in days), default=1) or 1
    scale = lambda n: math.log1p(n) / math.log1p(peak)
    bar = lambda n: 2 if n == 0 else 4 + scale(n) ** 1.8 * (MAXH - 4)  # flatter for ordinary days
    level = lambda n: 0 if n == 0 else min(4, 1 + int(scale(n) * 4))
    rise = max((bar(n) - x * WV[1] - y * DV[1] for x, y, _, n in days), default=0)
    ox, oy = 24 - 7 * DV[0], 44 + max(rise, 0)
    width = int(ox + nw * WV[0] + 24)
    height = int(oy + nw * WV[1] + 7 * DV[1] + SLAB + 30)
    css = ["svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}",
           ".h{font-size:14px;font-weight:600;fill:#24292f}.m{font-size:10px;fill:#57606a}",
           ".g{transform-box:fill-box;transform-origin:50% 100%;animation:rise .9s cubic-bezier(.2,.8,.2,1) both}",
           "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}",
           "@media (prefers-reduced-motion:reduce){.g{animation:none}}",
           palette_css(LIGHT_TOP, LIGHT_BASE),
           "@media (prefers-color-scheme:dark){.h{fill:#e6edf3}.m{fill:#8b949e}" + palette_css(DARK_TOP, DARK_BASE) + "}"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{cal["totalContributions"]} contributions in the last year, drawn as a 3D calendar">',
           f"<style>{''.join(css)}</style>",
           f'<text class="h" x="24" y="24">{cal["totalContributions"]:,} contributions in the last year</text>']

    def at(x, y, up=0.0):
        return (ox + x * WV[0] + y * DV[0], oy + x * WV[1] + y * DV[1] - up)

    def pts(*ps):
        return " ".join(f"{px:.1f},{py:.1f}" for px, py in ps)

    # Base slab under the whole grid.
    a0, a1, a2, a3 = at(0, 0), at(nw, 0), at(nw, 7), at(0, 7)
    down = lambda q: (q[0], q[1] + SLAB)
    out.append(f'<polygon class="bf" points="{pts(a3, a2, down(a2), down(a3))}"/>')
    out.append(f'<polygon class="bs" points="{pts(a1, a2, down(a2), down(a1))}"/>')
    out.append(f'<polygon class="t0" points="{pts(a0, a1, a2, a3)}"/>')

    for x, y, d, n in sorted(days, key=lambda c: (c[0] + c[1], c[0])):  # back to front
        lvl, h = level(n), bar(n)
        p, pw, pd, pwd = at(x, y, h), at(x + 1, y, h), at(x, y + 1, h), at(x + 1, y + 1, h)
        fd, fwd, fw = at(x, y + 1), at(x + 1, y + 1), at(x + 1, y)
        attr = f' class="g" style="animation-delay:{x * 22 + y * 8}ms"' if n else ""
        out.append(f'<g{attr}><title>{n} contribution{"s" if n != 1 else ""} on {d.isoformat()}</title>'
                   f'<polygon class="a{lvl}" points="{pts(pd, pwd, fwd, fd)}"/>'
                   f'<polygon class="c{lvl}" points="{pts(pw, pwd, fwd, fw)}"/>'
                   f'<polygon class="t{lvl}" points="{pts(p, pw, pwd, pd)}"/></g>')

    # Month names printed along the slab's front edge.
    angle = math.degrees(math.atan2(WV[1], WV[0]))
    starts = [x for x, w in enumerate(weeks)
              if x and datetime.strptime(w["contributionDays"][0]["date"], "%Y-%m-%d").date().day <= 7 and x < nw - 2]
    if not starts or starts[0] >= 5:
        starts.insert(0, 0)  # label the first week only when it has room
    for x in starts:
        first = datetime.strptime(weeks[x]["contributionDays"][0]["date"], "%Y-%m-%d").date()
        lx, ly = at(x, 7)
        name = first.strftime("%b %Y" if first.month == 1 or x == 0 else "%b")
        out.append(f'<text class="m" transform="translate({lx + 2:.1f},{ly + SLAB + 13:.1f}) rotate({angle:.1f})">{name}</text>')

    # Legend.
    lx, ly = width - 24 - 5 * 15 - 58, 24
    out.append(f'<text class="m" x="{lx}" y="{ly - 4}">Less</text>')
    for i in range(5):
        cx = lx + 28 + i * 15
        s_ = 4 + i * 2
        out.append(f'<polygon class="a{i}" points="{pts((cx, ly - s_), (cx + 5, ly - s_ + 2), (cx + 5, ly + 2), (cx, ly))}"/>'
                   f'<polygon class="c{i}" points="{pts((cx + 5, ly - s_ + 2), (cx + 10, ly - s_), (cx + 10, ly), (cx + 5, ly + 2))}"/>'
                   f'<polygon class="t{i}" points="{pts((cx, ly - s_), (cx + 5, ly - s_ - 2), (cx + 10, ly - s_), (cx + 5, ly - s_ + 2))}"/>')
    out.append(f'<text class="m" x="{lx + 28 + 5 * 15}" y="{ly - 4}">More</text>')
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

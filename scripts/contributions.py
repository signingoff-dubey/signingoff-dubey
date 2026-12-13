#!/usr/bin/env python3
"""Render the GitHub contribution calendar as an animated 3D SVG, plus a stats card.

Reads GH_TOKEN and GH_USER from the environment and writes assets/contributions.svg
and assets/stats.svg.
With a personal access token that has read:user, private contributions are included
when the profile setting "Private contributions" is on.
"""
import json, os, sys, urllib.request
from datetime import date, datetime, timedelta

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

# Empty day, then eight greens from quiet to busiest.
LIGHT_TOP = ["#ebedf0", "#d3f3da", "#a6e4b3", "#74d08a", "#47b968", "#2b9c4f", "#1f7f3f", "#166231", "#0d4522"]
DARK_TOP = ["#1f242c", "#0b3a20", "#0f572c", "#147a3a", "#1ea048", "#2ec459", "#4cdc70", "#7cee95", "#b3ffc3"]
LIGHT_BASE, DARK_BASE = ("#d8dee4", "#c4ccd4", "#b1bac4"), ("#1b2028", "#151a21", "#0f1318")
NL = len(LIGHT_TOP)
WV = (12.0, 3.0)    # screen step for one week
DV = (-6.0, 7.0)    # screen step for one weekday
MAXH, SLAB = 64, 8  # tallest bar, base thickness (px)
GAP = 0.09          # gap between blocks, in cells


def shade(hex_, f):
    """Darken (f < 1) or lighten (f > 1, towards white) a colour."""
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    if f <= 1:
        return "#%02x%02x%02x" % tuple(round(c * f) for c in (r, g, b))
    t = f - 1
    return "#%02x%02x%02x" % tuple(round(c + (255 - c) * t) for c in (r, g, b))


def theme_css(tops, base, edge_alpha):
    """Colours as CSS so one SVG serves light and dark: gradient stops, edges, base."""
    out = []
    for i, c in enumerate(tops):
        out.append(f".u{i}{{stop-color:{shade(c, 1.18)}}}.v{i}{{stop-color:{c}}}"           # top face
                   f".w{i}{{stop-color:{shade(c, .84)}}}.x{i}{{stop-color:{shade(c, .64)}}}"  # front face
                   f".y{i}{{stop-color:{shade(c, .62)}}}.z{i}{{stop-color:{shade(c, .44)}}}"  # side face
                   f".e{i}{{stroke:{shade(c, 1.35)}}}")
    out.append(f".bt{{fill:{base[0]}}}.bf{{fill:{base[1]}}}.bs{{fill:{base[2]}}}.ed{{stroke-opacity:{edge_alpha}}}")
    return "".join(out)


def render(cal, wv=WV, dv=DV, maxh=MAXH):
    """3D calendar: one prism per day. Height and colour follow a log scale of the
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
    bar = lambda n: 2 if n == 0 else 4 + scale(n) ** 1.8 * (maxh - 4)  # flatter for ordinary days
    level = lambda n: 0 if n == 0 else min(NL - 1, 1 + int(scale(n) * (NL - 1)))
    rise = max((bar(n) - x * wv[1] - y * dv[1] for x, y, _, n in days), default=0)
    ox, oy = 24 - 7 * dv[0], 46 + max(rise, 0)
    width = int(ox + nw * wv[0] + 24)
    height = int(oy + nw * wv[1] + 7 * dv[1] + SLAB + 34)

    css = ["svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}",
           ".h{font-size:18px;font-weight:600;fill:#24292f}.m{font-size:13px;fill:#57606a}",
           ".ed{fill:none;stroke-width:.7;stroke-linejoin:round}.sh{fill:#1f2328;opacity:.16}",
           ".glow{filter:none}",
           ".g{transform-box:fill-box;transform-origin:50% 100%;animation:rise .6s cubic-bezier(.2,.8,.2,1) both}",
           "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}",
           "@media (prefers-reduced-motion:reduce){.g{animation:none}}",
           "".join(f".f{i}{{fill:url(#gt{i})}}.l{i}{{fill:url(#ga{i})}}.r{i}{{fill:url(#gc{i})}}" for i in range(NL)),
           theme_css(LIGHT_TOP, LIGHT_BASE, .55),
           "@media (prefers-color-scheme:dark){.h{fill:#e6edf3}.m{fill:#8b949e}.sh{fill:#000;opacity:.55}"
           ".glow{filter:url(#glow)}" + theme_css(DARK_TOP, DARK_BASE, .35) + "}"]
    defs = ['<filter id="soft" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="9"/></filter>',
            '<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur in="SourceGraphic" stdDeviation="2.5" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>']
    for i in range(NL):  # per-level gradients; stop colours come from the theme CSS
        defs.append(f'<linearGradient id="gt{i}" x1="0" y1="0" x2="1" y2="1"><stop class="u{i}" offset="0"/><stop class="v{i}" offset="1"/></linearGradient>'
                    f'<linearGradient id="ga{i}" x1="0" y1="0" x2="0" y2="1"><stop class="w{i}" offset="0"/><stop class="x{i}" offset="1"/></linearGradient>'
                    f'<linearGradient id="gc{i}" x1="0" y1="0" x2="0" y2="1"><stop class="y{i}" offset="0"/><stop class="z{i}" offset="1"/></linearGradient>')
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{cal["totalContributions"]} contributions in the last year, drawn as a 3D calendar">',
           f"<style>{''.join(css)}</style>", f"<defs>{''.join(defs)}</defs>",
           ]  # the total is on the stats card; a title here would be unreadably small on phones

    def at(x, y, up=0.0):
        return (ox + x * wv[0] + y * dv[0], oy + x * wv[1] + y * dv[1] - up)

    def pts(*ps):
        return " ".join(f"{px:.1f},{py:.1f}".replace(".0,", ",").removesuffix(".0") for px, py in ps)

    # Shadow and base slab under the whole grid.
    a0, a1, a2, a3 = at(0, 0), at(nw, 0), at(nw, 7), at(0, 7)
    down = lambda q, k=SLAB: (q[0], q[1] + k)
    out.append(f'<polygon class="sh" filter="url(#soft)" points="{pts(down(a0, 14), down(a1, 14), down(a2, 16), down(a3, 16))}"/>')
    out.append(f'<polygon class="bf" points="{pts(a3, a2, down(a2), down(a3))}"/>')
    out.append(f'<polygon class="bs" points="{pts(a1, a2, down(a2), down(a1))}"/>')
    out.append(f'<polygon class="bt" points="{pts(a0, a1, a2, a3)}"/>')

    for x, y, d, n in sorted(days, key=lambda c: (c[0] + c[1], c[0])):  # back to front
        lvl, h = level(n), bar(n)
        x0, y0, x1, y1 = x + GAP, y + GAP, x + 1 - GAP, y + 1 - GAP
        p, pw, pd, pwd = at(x0, y0, h), at(x1, y0, h), at(x0, y1, h), at(x1, y1, h)
        fd, fwd, fw = at(x0, y1), at(x1, y1), at(x1, y0)
        cls = "g" + (" glow" if lvl >= NL - 2 else "")
        attr = f' class="{cls}" style="animation-delay:{x * 8 + y * 4}ms"' if n else ""
        body = (f'<path class="l{lvl}" d="M{pts(pd, pwd, fwd, fd)}z"/><path class="r{lvl}" d="M{pts(pw, pwd, fwd, fw)}z"/>'
                f'<path class="f{lvl}" d="M{pts(p, pw, pwd, pd)}z"/><path class="ed e{lvl}" d="M{pts(pd, p, pw)}"/>')
        out.append(f'<g{attr}>{body}</g>' if n else body)

    # Month names printed along the slab's front edge.
    angle = math.degrees(math.atan2(wv[1], wv[0]))
    starts = [x for x, w in enumerate(weeks)
              if x and datetime.strptime(w["contributionDays"][0]["date"], "%Y-%m-%d").date().day <= 7 and x < nw - 2]
    if not starts or starts[0] >= 5:
        starts.insert(0, 0)  # label the first week only when it has room
    for x in starts:
        first = datetime.strptime(weeks[x]["contributionDays"][0]["date"], "%Y-%m-%d").date()
        lx, ly = at(x, 7)
        name = first.strftime("%b")
        out.append(f'<text class="m" transform="translate({lx + 2:.1f},{ly + SLAB + 13:.1f}) rotate({angle:.1f})">{name}</text>')

    # Legend: one small block per level.
    step = 13
    lx, ly = width - 24 - NL * step - 58, 26
    out.append(f'<text class="m" x="{lx}" y="{ly - 6}">Less</text>')
    for i in range(NL):
        cx, s_ = lx + 28 + i * step, 3 + i * 1.6
        out.append(f'<polygon fill="url(#ga{i})" points="{pts((cx, ly - s_), (cx + 4.5, ly - s_ + 2), (cx + 4.5, ly + 2), (cx, ly))}"/>'
                   f'<polygon fill="url(#gc{i})" points="{pts((cx + 4.5, ly - s_ + 2), (cx + 9, ly - s_), (cx + 9, ly), (cx + 4.5, ly + 2))}"/>'
                   f'<polygon fill="url(#gt{i})" points="{pts((cx, ly - s_), (cx + 4.5, ly - s_ - 2), (cx + 9, ly - s_), (cx + 4.5, ly - s_ + 2))}"/>')
    out.append(f'<text class="m" x="{lx + 28 + NL * step + 2}" y="{ly - 6}">More</text>')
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


PANEL = (".bx{fill:#ffffff;stroke:#d0d7de}.k{font-size:13px;fill:#57606a}.v{font-size:26px;font-weight:600;fill:#1f2328}"
         ".s{font-size:12px;fill:#57606a}.rule{stroke:#d0d7de}"
         "@media (prefers-color-scheme:dark){.bx{fill:#0d1117;stroke:#30363d}.k,.s{fill:#8b949e}.v{fill:#e6edf3}.rule{stroke:#30363d}}")
FONT = "svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}"


def render_stats(cal):
    """400 px panel, so it sits beside the Doing now card on desktop and fills a phone screen."""
    best, cur = streaks(cal)
    c = cal["counts"]
    cells = [(f"{cal['totalContributions']:,}", "Contributions"), (str(cur[0]), "Day streak"), (str(best[0]), "Best streak"),
             (f"{c['totalPullRequestContributions']:,}", "Pull requests"), (f"{c['totalPullRequestReviewContributions']:,}", "Code reviews"),
             (f"{c['totalIssueContributions']:,}", "Issues")]
    W, H = 400, 176
    label = ", ".join(f"{k.lower()} {v}" for v, k in cells)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{label}">',
           f"<style>{FONT}{PANEL}</style>",
           f'<rect class="bx" x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="16"/>',
           '<text class="k" x="20" y="31">Last 12 months</text>',
           f'<text class="k" x="{W - 20}" y="31" text-anchor="end">{fmt(cur[1], cur[2]) if cur[0] else ""}</text>']
    cw = (W - 40) / 3
    for i, (v, k) in enumerate(cells):
        x, y = 20 + (i % 3) * cw, 72 + (i // 3) * 64
        out.append(f'<text class="v" x="{x:.0f}" y="{y}">{v}</text>')
        out.append(f'<text class="s" x="{x:.0f}" y="{y + 20}">{k}</text>')
    out.append(f'<line class="rule" x1="20" y1="108" x2="{W - 20}" y2="108"/>')
    out.append("</svg>")
    return "\n".join(out)


def fetch_year(login, token, year):
    """Calendar of one calendar year (Jan 1 to Dec 31)."""
    q = """query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) { contributionsCollection(from: $from, to: $to) {
        contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } } } }"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"login": login, "from": f"{year}-01-01T00:00:00Z",
                                                    "to": f"{year}-12-31T23:59:59Z"}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "contrib-graph"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def render_years(years):
    """Several calendar years as stadium tiers: each older year sits behind the
    newer one and raised by the tallest bar, so no wall in front can hide it.
    One colour and height scale for all years, so they compare honestly.
    years: [(year, calendar)], oldest first."""
    wv, dv, maxh = (12.0, 2.2), (-5.5, 5.6), 46
    tier = 7 * dv[1] + maxh + 10          # vertical step from one year to the one behind it
    nw = max(len(c["weeks"]) for _, c in years)
    days = []
    for t, (year, cal) in enumerate(reversed(years)):     # t = 0 is the newest (front)
        for x, week in enumerate(cal["weeks"]):
            for day in week["contributionDays"]:
                d = datetime.strptime(day["date"], "%Y-%m-%d").date()
                if d.year == year and d <= date.today():
                    days.append((t, x, (d.weekday() + 1) % 7, d, day["contributionCount"]))
    peak = max((n for *_, n in days), default=1) or 1
    scale = lambda n: math.log1p(n) / math.log1p(peak)
    bar = lambda n: 2 if n == 0 else 4 + scale(n) ** 1.6 * (maxh - 4)
    level = lambda n: 0 if n == 0 else min(NL - 1, 1 + int(scale(n) * (NL - 1)))
    ntier = len(years)
    ox = 70 - 7 * dv[0]
    oy0 = 14 + (ntier - 1) * tier + maxh  # front tier's top-left floor corner
    width = int(ox + nw * wv[0] + 24)
    height = int(oy0 + nw * wv[1] + 7 * dv[1] + SLAB + 34)

    def at(t, x, y, up=0.0):
        return (ox + x * wv[0] + y * dv[0], oy0 - t * tier + x * wv[1] + y * dv[1] - up)

    def pts(*ps):
        return " ".join(f"{px:.1f},{py:.1f}".replace(".0,", ",").removesuffix(".0") for px, py in ps)

    total = sum(c["totalContributions"] for _, c in years)
    css = ["svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}",
           ".m{font-size:13px;fill:#57606a}.yr{font-size:15px;font-weight:700;fill:#1f2328}.yc{font-size:11px;fill:#57606a}",
           ".ed{fill:none;stroke-width:.7;stroke-linejoin:round}.sh{fill:#1f2328;opacity:.14}",
           ".g{transform-box:fill-box;transform-origin:50% 100%;animation:rise .45s cubic-bezier(.2,.8,.2,1) both}",
           "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}",
           "@media (prefers-reduced-motion:reduce){.g{animation:none}}",
           "".join(f".f{i}{{fill:url(#gt{i})}}.l{i}{{fill:url(#ga{i})}}.r{i}{{fill:url(#gc{i})}}" for i in range(NL)),
           theme_css(LIGHT_TOP, LIGHT_BASE, .55),
           "@media (prefers-color-scheme:dark){.m,.yc{fill:#8b949e}.yr{fill:#f0f6fc}.sh{fill:#000;opacity:.5}"
           + theme_css(DARK_TOP, DARK_BASE, .35) + "}"]
    defs = ['<filter id="soft" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="8"/></filter>']
    for i in range(NL):
        defs.append(f'<linearGradient id="gt{i}" x1="0" y1="0" x2="1" y2="1"><stop class="u{i}" offset="0"/><stop class="v{i}" offset="1"/></linearGradient>'
                    f'<linearGradient id="ga{i}" x1="0" y1="0" x2="0" y2="1"><stop class="w{i}" offset="0"/><stop class="x{i}" offset="1"/></linearGradient>'
                    f'<linearGradient id="gc{i}" x1="0" y1="0" x2="0" y2="1"><stop class="y{i}" offset="0"/><stop class="z{i}" offset="1"/></linearGradient>')
    label = ", ".join(f"{y}: {c['totalContributions']}" for y, c in years)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{total} contributions, by year as 3D calendars ({label})">',
           f"<style>{''.join(css)}</style>", f"<defs>{''.join(defs)}</defs>"]
    down = lambda q, k=SLAB: (q[0], q[1] + k)
    for t in reversed(range(ntier)):       # back (oldest) tier first
        year, cal = list(reversed(years))[t]
        n_weeks = len(cal["weeks"])
        a0, a1, a2, a3 = at(t, 0, 0), at(t, n_weeks, 0), at(t, n_weeks, 7), at(t, 0, 7)
        out.append(f'<polygon class="sh" filter="url(#soft)" points="{pts(down(a0, 12), down(a1, 12), down(a2, 14), down(a3, 14))}"/>')
        out.append(f'<polygon class="bf" points="{pts(a3, a2, down(a2), down(a3))}"/>')
        out.append(f'<polygon class="bs" points="{pts(a1, a2, down(a2), down(a1))}"/>')
        out.append(f'<polygon class="bt" points="{pts(a0, a1, a2, a3)}"/>')
        lx, ly = at(t, 0, 7)
        out.append(f'<text class="yr" x="{lx - 10:.0f}" y="{ly - 2:.0f}" text-anchor="end">{year}</text>')
        out.append(f'<text class="yc" x="{lx - 10:.0f}" y="{ly + 13:.0f}" text-anchor="end">{cal["totalContributions"]:,}</text>')
        tier_days = sorted((d for d in days if d[0] == t), key=lambda c: (c[1] + c[2], c[1]))
        for _, x, y, d, n in tier_days:
            lvl, h = level(n), bar(n)
            g = 0.09
            x0, y0, x1, y1 = x + g, y + g, x + 1 - g, y + 1 - g
            p, pw, pd, pwd = at(t, x0, y0, h), at(t, x1, y0, h), at(t, x0, y1, h), at(t, x1, y1, h)
            fd, fwd, fw = at(t, x0, y1), at(t, x1, y1), at(t, x1, y0)
            body = (f'<path class="l{lvl}" d="M{pts(pd, pwd, fwd, fd)}z"/><path class="r{lvl}" d="M{pts(pw, pwd, fwd, fw)}z"/>'
                    f'<path class="f{lvl}" d="M{pts(p, pw, pwd, pd)}z"/><path class="ed e{lvl}" d="M{pts(pd, p, pw)}"/>')
            if n:
                out.append(f'<g class="g" style="animation-delay:{(ntier - 1 - t) * 90 + x * 3}ms">{body}</g>')
            else:  # an empty day is just a flat tile on the slab
                out.append(f'<path class="f0" d="M{pts(at(t, x0, y0), at(t, x1, y0), at(t, x1, y1), at(t, x0, y1))}z"/>')
    # Month names along the front tier.
    angle = math.degrees(math.atan2(wv[1], wv[0]))
    front = years[-1][1]
    for x, week in enumerate(front["weeks"]):
        firsts = [datetime.strptime(d["date"], "%Y-%m-%d").date() for d in week["contributionDays"]]
        m1 = [d for d in firsts if d.day == 1]
        if m1:
            px, py = at(0, x, 7)
            out.append(f'<text class="m" transform="translate({px + 2:.1f},{py + SLAB + 15:.1f}) rotate({angle:.1f})">{m1[0].strftime("%b")}</text>')
    out.append("</svg>")
    return "\n".join(out)


def fetch_languages(login, token):
    """Bytes of code per language across the user's own public, non-fork repos."""
    def get(path):
        req = urllib.request.Request("https://api.github.com/" + path, headers={
            "Authorization": f"bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "contrib-graph"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    totals = {}
    for page in range(1, 6):
        repos = get(f"users/{login}/repos?type=owner&per_page=100&page={page}")
        for repo in repos:
            if repo["fork"] or repo["archived"]:
                continue
            for lang, n in get(f"repos/{repo['full_name']}/languages").items():
                totals[lang] = totals.get(lang, 0) + n
        if len(repos) < 100:
            break
    return totals


SHORT = {"Jupyter Notebook": "Jupyter", "TypeScript": "TS", "JavaScript": "JS"}


def render_languages(totals, top=6):
    """Top languages as 3D bars on a slab, same palette and shading as the calendar."""
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    whole = sum(totals.values()) or 1
    bars = ranked[:top]
    rest = sum(n for _, n in ranked[top:])
    if rest:
        bars.append(("Other", rest))
    k = len(bars)
    wv, dv, gap = (44.0, 8.0), (-16.0, 16.0), 0.2
    maxh = 112
    peak = max(n for _, n in bars)
    maxh = 120
    ox, oy = 36 - dv[0], 74 + maxh
    width, height = 400, 290

    def at(x, y, up=0.0):
        return (ox + x * wv[0] + y * dv[0], oy + x * wv[1] + y * dv[1] - up)

    def pts(*ps):
        return " ".join(f"{px:.1f},{py:.1f}" for px, py in ps)

    css = ["svg{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}",
           PANEL, ".m{font-size:12px;fill:#57606a}.p{font-size:12px;font-weight:600;fill:#1f2328}",
           ".ed{fill:none;stroke-width:.8;stroke-linejoin:round}.sh{fill:#1f2328;opacity:.16}",
           ".g{transform-box:fill-box;transform-origin:50% 100%;animation:rise .7s cubic-bezier(.2,.8,.2,1) both}",
           "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}",
           "@media (prefers-reduced-motion:reduce){.g{animation:none}}",
           "".join(f".f{i}{{fill:url(#gt{i})}}.l{i}{{fill:url(#ga{i})}}.r{i}{{fill:url(#gc{i})}}" for i in range(NL)),
           theme_css(LIGHT_TOP, LIGHT_BASE, .55),
           "@media (prefers-color-scheme:dark){.p{fill:#e6edf3}.m{fill:#8b949e}.sh{fill:#000;opacity:.55}"
           + theme_css(DARK_TOP, DARK_BASE, .35) + "}"]
    defs = ['<filter id="soft" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="9"/></filter>']
    for i in range(NL):
        defs.append(f'<linearGradient id="gt{i}" x1="0" y1="0" x2="1" y2="1"><stop class="u{i}" offset="0"/><stop class="v{i}" offset="1"/></linearGradient>'
                    f'<linearGradient id="ga{i}" x1="0" y1="0" x2="0" y2="1"><stop class="w{i}" offset="0"/><stop class="x{i}" offset="1"/></linearGradient>'
                    f'<linearGradient id="gc{i}" x1="0" y1="0" x2="0" y2="1"><stop class="y{i}" offset="0"/><stop class="z{i}" offset="1"/></linearGradient>')
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Languages: '
           + ", ".join(f"{name} {n / whole:.0%}" for name, n in bars) + '">',
           f"<style>{''.join(css)}</style>", f"<defs>{''.join(defs)}</defs>",
           f'<rect class="bx" x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="16"/>',
           '<text class="k" x="20" y="31">Languages in my repositories</text>']
    a0, a1, a2, a3 = at(0, 0), at(k, 0), at(k, 1), at(0, 1)
    down = lambda q, d=SLAB: (q[0], q[1] + d)
    out.append(f'<polygon class="sh" filter="url(#soft)" points="{pts(down(a0, 14), down(a1, 14), down(a2, 16), down(a3, 16))}"/>')
    out.append(f'<polygon class="bf" points="{pts(a3, a2, down(a2), down(a3))}"/>')
    out.append(f'<polygon class="bs" points="{pts(a1, a2, down(a2), down(a1))}"/>')
    out.append(f'<polygon class="bt" points="{pts(a0, a1, a2, a3)}"/>')
    for x, (name, n) in enumerate(bars):
        share = n / whole
        h = 6 + (n / peak) * (maxh - 6)
        lvl = max(2, NL - 1 - x) if name != "Other" else 1
        x0, y0, x1, y1 = x + gap, gap, x + 1 - gap, 1 - gap
        p, pw, pd, pwd = at(x0, y0, h), at(x1, y0, h), at(x0, y1, h), at(x1, y1, h)
        fd, fwd, fw = at(x0, y1), at(x1, y1), at(x1, y0)
        out.append(f'<g class="g" style="animation-delay:{x * 70}ms">'
                   f'<path class="l{lvl}" d="M{pts(pd, pwd, fwd, fd)}z"/><path class="r{lvl}" d="M{pts(pw, pwd, fwd, fw)}z"/>'
                   f'<path class="f{lvl}" d="M{pts(p, pw, pwd, pd)}z"/><path class="ed e{lvl}" d="M{pts(pd, p, pw)}"/></g>')
        cx, cy = at(x + .5, .5, h)
        out.append(f'<text class="p" x="{cx:.1f}" y="{cy - 10:.1f}" text-anchor="middle">{share:.0%}</text>' if share >= .005 else "")
        lx, ly = at(x + .5, 1)
        out.append(f'<text class="m" x="{lx:.1f}" y="{ly + SLAB + 17:.1f}" text-anchor="middle">{SHORT.get(name, name)}</text>')
    out.append("</svg>")
    return "\n".join(out)



# Areas of work from public GitHub activity: each own public repo's commits in the
# last 12 months are split across areas by that repo's language bytes.
AREA_OF_LANG = {
    "Python": "Python & ML", "Jupyter Notebook": "Python & ML",
    "TypeScript": "Web", "JavaScript": "Web", "HTML": "Web", "CSS": "Web", "Vue": "Web", "Svelte": "Web",
    "Kotlin": "Android", "Java": "Android", "Dart": "Android",
    "Swift": "Apple platforms", "Objective-C": "Apple platforms",
    "TeX": "Research",
    "C": "Systems", "C++": "Systems", "Rust": "Systems", "Go": "Systems", "Shell": "Systems", "Batchfile": "Systems",
    "PowerShell": "Systems", "Assembly": "Systems",
}
SECURITY_HINTS = ("vuln", "ctf", "security", "pentest", "exploit", "malware", "forensic")
AREA_TOOLS = {
    "Python & ML": "PyTorch, scikit-learn, OpenCV",
    "Web": "TypeScript, React, Node.js",
    "Android": "Kotlin, Compose, Flutter",
    "Apple platforms": "Swift, SwiftUI, Xcode",
    "Research": "LaTeX",
    "Systems": "C, Shell, Windows tooling",
    "Security": "RAG, vulnerability detection",
}


def fetch_areas(login, token):
    def get(path):
        req = urllib.request.Request("https://api.github.com/" + path, headers={
            "Authorization": f"bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "contrib-graph"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    since = (date.today() - timedelta(days=365)).isoformat() + "T00:00:00Z"
    totals = {}
    for page in range(1, 6):
        repos = get(f"users/{login}/repos?type=owner&per_page=100&page={page}")
        for repo in repos:
            if repo["fork"] or repo["archived"] or repo["private"]:
                continue
            commits = 0
            for cpage in range(1, 11):
                got = get(f"repos/{repo['full_name']}/commits?author={login}&since={since}&per_page=100&page={cpage}")
                commits += len(got)
                if len(got) < 100:
                    break
            if not commits:
                continue
            name = (repo["name"] + " " + " ".join(repo.get("topics") or [])).lower()
            if any(h in name for h in SECURITY_HINTS):
                totals["Security"] = totals.get("Security", 0) + commits
                continue
            langs = get(f"repos/{repo['full_name']}/languages")
            mapped = {}
            for lang, n in langs.items():
                area = AREA_OF_LANG.get(lang)
                if area:
                    mapped[area] = mapped.get(area, 0) + n
            whole = sum(mapped.values())
            if not whole:
                continue
            for area, n in mapped.items():
                totals[area] = totals.get(area, 0) + commits * n / whole
        if len(repos) < 100:
            break
    return dict(sorted(totals.items(), key=lambda kv: -kv[1]))


def xesc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render_areas(totals):
    """Polar chart in the style of a listening clock: one wedge per area, sized by commits."""
    whole = sum(totals.values()) or 1
    entries = [(k, v) for k, v in totals.items() if v / whole >= 0.01][:6]  # hide areas under 1%
    total = sum(v for _, v in entries) or 1
    W, H, top, row = 400, 290, 58, 36
    cx, cy, r0, r1 = 96, top + 86, 28, 80
    peak = max([v for _, v in entries] or [1])
    n = max(len(entries), 1)
    step = 360 / n

    def pt(r, deg):
        a = math.radians(deg - 90)
        return cx + r * math.cos(a), cy + r * math.sin(a)

    def sector(ra, rb, a0, a1):
        big = 1 if a1 - a0 > 180 else 0
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pt(ra, a0), pt(rb, a0), pt(rb, a1), pt(ra, a1)
        return (f"M{x0:.1f},{y0:.1f}L{x1:.1f},{y1:.1f}A{rb},{rb} 0 {big} 1 {x2:.1f},{y2:.1f}"
                f"L{x3:.1f},{y3:.1f}A{ra},{ra} 0 {big} 0 {x0:.1f},{y0:.1f}z")

    css = (FONT + PANEL + ".n{font-size:14px;font-weight:600;fill:#1f2328}.p{font-size:14px;font-weight:600;fill:#1a7f37}"
           ".t{font-size:11px;fill:#57606a}.bg{fill:#eaeef2}.dial{fill:#1f2328}.dt{font-size:10px;font-weight:600;fill:#fff}"
           ".g0{fill:#116329}.g1{fill:#1a7f37}.g2{fill:#2da44e}.g3{fill:#4ac26b}.g4{fill:#6fdd8b}.g5{fill:#aceebb}"
           ".w{animation:in .6s ease-out both}@keyframes in{from{opacity:0}to{opacity:1}}"
           "@media (prefers-reduced-motion:reduce){.w{animation:none}}"
           "@media (prefers-color-scheme:dark){.n{fill:#e6edf3}.p{fill:#3fb950}.t{fill:#8b949e}.bg{fill:#21262d}.dial{fill:#0d1117}"
           ".g0{fill:#aff5b4}.g1{fill:#7ee787}.g2{fill:#56d364}.g3{fill:#3fb950}.g4{fill:#2ea043}.g5{fill:#238636}}")
    label = ", ".join(f"{k} {100 * v / total:.0f}%" for k, v in entries)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Areas of work: {xesc(label)}">',
           f"<style>{css}</style>",
           f'<rect class="bx" x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="16"/>',
           '<text class="k" x="20" y="31">Areas of work</text>',
           f'<text class="k" x="{W - 20}" y="31" text-anchor="end">Share of commits, 12 months</text>']
    for i, (name, v) in enumerate(entries):
        a0, a1 = i * step + 1.5, (i + 1) * step - 1.5
        out.append(f'<path class="bg" d="{sector(r0 + 4, r1, a0, a1)}"/>')
        r = r0 + 4 + (r1 - r0 - 4) * math.sqrt(v / peak)
        out.append(f'<path class="g{i} w" style="animation-delay:{i * 80}ms" d="{sector(r0 + 4, r, a0, a1)}"/>')
    out.append(f'<circle class="dial" cx="{cx}" cy="{cy}" r="{r0}"/>')
    out.append(f'<text class="dt" x="{cx}" y="{cy}" text-anchor="middle">{round(total)}</text>')
    out.append(f'<text class="dt" x="{cx}" y="{cy + 11}" text-anchor="middle" font-size="8" font-weight="400">commits</text>')
    lx = 196
    y0 = top + (6 - len(entries)) * row / 2
    for i, (name, v) in enumerate(entries):
        y = y0 + i * row
        out.append(f'<rect class="g{i}" x="{lx}" y="{y + 3:.0f}" width="8" height="8" rx="2"/>')
        out.append(f'<text class="n" x="{lx + 16}" y="{y + 12:.0f}">{xesc(name)}</text>')
        out.append(f'<text class="p" x="{W - 20}" y="{y + 12:.0f}" text-anchor="end">{100 * v / total:.0f}%</text>')
        out.append(f'<text class="t" x="{lx + 16}" y="{y + 27:.0f}">{xesc(AREA_TOOLS.get(name, ""))}</text>')
    out.append("</svg>")
    return "\n".join(out)


BUTTONS = [("resume", "Resume"), ("portfolio", "Portfolio"), ("linkedin", "LinkedIn"), ("email", "Email"), ("website", "Website")]


def render_button(label):
    w = 28 + int(len(label) * 8.2)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="36" viewBox="0 0 {w} 36" role="img" aria-label="{label}">'
            f"<style>{FONT}.b{{fill:#f6f8fa;stroke:#d0d7de}}.t{{font-size:14px;font-weight:600;fill:#1a7f37}}"
            "@media (prefers-color-scheme:dark){.b{fill:#161b22;stroke:#30363d}.t{fill:#3fb950}}</style>"
            f'<rect class="b" x=".5" y=".5" width="{w - 1}" height="35" rx="18"/>'
            f'<text class="t" x="{w / 2}" y="23" text-anchor="middle">{label}</text></svg>')


if __name__ == "__main__":
    user, token = os.environ["GH_USER"], os.environ["GH_TOKEN"]
    path = sys.argv[1] if len(sys.argv) > 1 else "assets/contributions.svg"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cal = fetch(user, token)
    this_year = date.today().year
    years = [(y, fetch_year(user, token, y)) for y in range(this_year - 2, this_year + 1)]
    open(path, "w").write(render_years(years))
    # Phones get the last 26 weeks with bigger blocks instead of a shrunken year.
    recent = {**cal, "weeks": cal["weeks"][-26:]}
    open(os.path.join(os.path.dirname(path) or ".", "contributions-compact.svg"), "w").write(
        render(recent, wv=(13.0, 3.4), dv=(-6.5, 7.6), maxh=58))
    open(os.path.join(os.path.dirname(path) or ".", "stats.svg"), "w").write(render_stats(cal))
    langs = os.path.join(os.path.dirname(path) or ".", "languages.svg")
    open(langs, "w").write(render_languages(fetch_languages(user, token)))
    open(os.path.join(os.path.dirname(path) or ".", "areas.svg"), "w").write(render_areas(fetch_areas(user, token)))
    for key, label in BUTTONS:
        open(os.path.join(os.path.dirname(path) or ".", f"btn-{key}.svg"), "w").write(render_button(label))
    print("wrote", path, langs)
